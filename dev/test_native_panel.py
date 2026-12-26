"""Exercise the actual 1.0.4 Scaleform action bytes with a simulated Steam peer.

Requires the local source movie used by native_panel. No game or Steam launch.
"""
from menu_vm import State, decode, h, tag_seq
from native_panel import new, panel, local_movie


def decode_movie():
    sprites = {h(new, s): tag_seq(new, s+4, e)
               for code, s, e in tag_seq(new, 21, len(new))
               if code == 39 and h(new, s) in (363, 381)}
    main = decode(new, *sprites[381][0][1:])
    tag, start, end = sprites[363][-3]
    assert tag == 12
    chapter = decode(new, start, end)
    generated = panel(local_movie())
    split = 3 + h(generated, 1)
    assert new[start:start+split] == generated[:split]
    assert new[end-2-len(generated[split:]):end-2] == generated[split:]
    return main, chapter, decode(generated, 0, len(generated))


class Session(State):
    def __init__(self, programs, ru, coop=True):
        super().__init__(ru, coop, *programs)
        self.screen['chapterInfo']='chapterInfo'
        self.me['String'] = 'String'
        self.preview=[]
        # Execute the shipped main-menu insertion and button identity dispatch.
        def has(row,key):
            return row[1]==150 and any(t in (8,9) and row[4][v]==key for t,v in row[2])
        main=programs[0]
        start=next(i for i,row in enumerate(main) if has(row,'oldButtons'))
        buttons=[{'label':'Continue'},{'label':'Campaign'}]
        self.me.update(btnArray=buttons,coopBtn_mc={'label':'КООПЕРАТИВ' if ru else 'CO-OP'},thisMenu=self.main)
        self.run(main[start+8:start+18],{})
        assert [b['label'] for b in buttons]==['Continue',self.me['coopBtn_mc']['label'],'Campaign']
        dispatch=next(row[2][1] for row in main if row[1]==142 and any(has(z,'fcBrowse') for z in row[2][1]))
        self.g['fcBrowse']=not coop
        self.run(dispatch[55:80],{9:{'buttonMC':buttons[1 if coop else 2]}})
        assert self.g['fcBrowse']==coop and self.main['fcBrowse']==coop
        target=dispatch[84][2]
        route=[row for row in dispatch if row[0]>=target]
        end=next(i for i,row in enumerate(route) if row[1]==153)
        assert any(has(row,'campaignMenuLoader_mc') for row in route[:end])
        assert not any(has(row,'openMultiplayerMenu') for row in route[:end])

        from menu_vm import Clip
        self.invoke(self.me,'attachMovie',['fcRosterPanel','fcRoster',5])
        for name in ['cancel','logs']:
            self.panel[name]=Clip(_parent=self.panel,glow=Clip(),caption={})
        self.load()

    def invoke(self, obj, method, args):
        if method=='splice' and obj is self.me['btnArray']:
            assert args[:2]==[1,0]
            obj.insert(1,args[2])
            return []
        if obj=='chapterInfo' and method in ('updateMenuSelection','updatePanelInfo'):
            self.preview.append((method,args[0]))
            return None
        if obj == 'String' and method == 'fromCharCode':
            return ''.join(chr(n) for n in args)
        assert obj != 'online' and method != 'loadClip', (obj, method)
        return super().invoke(obj, method, args)

    def poll(self, state, count=0, chapter=0, pending=0, slot=0, nick='', ready=0, ping=-1, share=0, kick=0, failed=0, difficulty=-1, play=1):
        header, code = self.g['fcSteam']
        assert header[:6] == bytes([0, 30, 0, 33, 0x29, 0])
        assert header[6:] == b''.join(bytes([i])+('v%d'%i).encode()+b'\0' for i in range(2, 32))
        args = [state, count, chapter, pending, slot] + [ord(c) for c in nick[:16].ljust(16, '\0')]
        args.extend([ready,ping,ready,share,kick,failed,difficulty,play,0])
        result = self.run(code, {1: self.g, **dict(enumerate(args, 2))})
        self.frame(50)
        return result

    def press(self, name):
        self.invoke(self.panel[name], 'onRelease', [])


def verify(programs, ru):
    solo = Session(programs, ru, False)
    assert 'fcSteam' not in solo.g and not solo.panel['_visible']
    assert solo.screen['_xscale'] == 100

    s = Session(programs, ru)
    assert s.screen['_xscale'] == 65 and s.panel['_visible']
    # Neither old entry point may call the stock multiplayer lobby.
    s.invoke(s.g, 'fcPick', [])
    s.run(s.me['openCoop'][1], {})
    assert not s.log
    s.click()
    assert s.poll(0) == 4100
    s.click()
    s.press('join')  # competing requests before a poll must not replace the first
    assert s.poll(0) == 4101
    assert s.poll(1, 1, nick='Игрок') == 4100
    assert s.values()['who0'] == 'Игрок'
    s.press('slot0')
    assert s.poll(1, 1) == 4100
    for i in (1, 2, 3):
        s.press('slot'+str(i))
        assert s.poll(1, 1) == 4104
    assert s.poll(1, 4, slot=3, nick='Друг') == 4100
    assert s.values()['who3'] == 'Друг'
    s.press('slot3')
    assert s.poll(1, 4) == 4163
    s.choose(0, stale=True)
    assert s.panel['candidate'] == 0
    s.screen['mapAvailabilityArr'][1] = 'locked'
    s.choose(1)
    assert s.panel['candidate'] == 0
    s.screen['mapAvailabilityArr'][1] = 'unlocked'
    for n in range(1, 14):
        s.choose(n-1)
        assert s.poll(1, 2) == 4100
        assert s.panel['candidate'] == n
        s.click()
        assert s.poll(1, 2) == 4110+n
        s.click()
        assert s.poll(1, 2, n) == 4100
        assert s.values()['caption'] == ('ИГРАТЬ' if ru else 'PLAY')
        s.click()
        assert s.poll(1, 2, n) == 4140+n
    s.press('cancel')
    assert s.poll(1,1) == 4110
    s.screen['gameDifficulty']=2
    s.choose(0)
    s.click()
    assert s.poll(1,1,1,difficulty=2) == 4241
    s.click()
    assert s.poll(1,1,1,difficulty=2) == 4141
    s.poll(1,2,1,slot=1,ready=1,ping=82,play=0)
    assert '82' in s.values()['role1']
    s.click()
    assert s.poll(1,2,1) == 4100
    s.frame(2501)
    s.click()
    assert s.poll(1, 2, 13) == 4100
    s.press('join')
    assert s.poll(1, 2, 13) == 4105
    assert not s.log

    guest = Session(programs, ru)
    guest.poll(0)
    guest.press('join')
    assert guest.poll(7) == 4102
    guest.click()
    assert guest.poll(7, pending=1) == 4100
    guest.click()
    assert guest.poll(2, 2, 5) == 4103
    assert ('updatePanelInfo',4) in guest.preview
    guest.press('slot2')
    guest.choose(7)
    guest.click()
    assert guest.poll(2, 2, 5, ready=1) == 4106
    guest.click()
    assert guest.poll(2, 2, 5) == 4107
    guest.press('logs')
    assert guest.poll(2, 2, 5) == 4100
    guest.press('logs')
    assert guest.poll(2, 2, 5, share=1) == 4108
    guest.press('logs')
    assert guest.poll(2, 2, 5) == 4109
    assert not guest.log
    guest.g['fcBrowse'] = False
    assert guest.poll(2, 2) == 0 and not guest.panel['_visible']


if __name__ == '__main__':
    programs = decode_movie()
    for lang in (True, False):
        verify(programs, lang)
    print('PASS: Scaleform host and guest, 13 chapters, roster, Cyrillic, stale relay, solo isolation')

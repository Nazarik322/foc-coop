"""Rehearse the generated AVM1 against synthetic data. No live Steam access."""
from test_panel import *
from diagnose import phases, process_events

def press(s,n):
    s.invoke(s.panel['slot'+str(n)],'onRelease',[])

def launch(s):
    s.invoke(s.panel['launch'],'onRelease',[])

def party(ru,idx=0,size=2):
    s=State(ru)
    live(s,range(size))
    s.screen['mapList_mc']['selectedIndex']=idx
    s.states.update({'<CurrentGame:CanHostRequestGameStart>':True,
                     '<CurrentGame:IsCountingDown>':False,
                     '<CurrentGame:SelectedMapID>':s.map_ids[idx]})
    s.load()
    s.answers=[True]
    return s

def simulate():
    cases=Counter()
    def record(s,name):
        assert len(list(phases(('\n'.join(s.traces)).encode())))==len(s.traces)
        cases[name]+=1
        return dict(source='simulation',scenario=name,actions=s.log,events=s.traces)
    for ru in (False,True):
        for case in ('guest','cancel','denied','error','timeout','busy','stale','other','unmounted','late'):
            s=State(ru);s.load()
            button=s.panel['join']
            assert button['_visible'] and button['caption']['text']==('К ДРУГУ' if ru else 'JOIN FRIEND')
            s.answers=[case!='denied']
            if case=='busy':s.panel['until']=s.timer+5000
            if case=='stale':live(s,[0,1])
            if case=='other':s.states['<CurrentGame:GameTeamStatus>']='GTS_TeamGame'
            if case=='unmounted':s.g['fcBrowse']=False
            s.invoke(button,'onRelease',[])
            if case in ('busy','stale','other','unmounted','denied'):
                assert s.log==(['check'] if case=='denied' else [])
                assert 'fcFriendsHost' not in s.root
                if case=='denied':
                    s.frame()
                    assert s.values()['hint']==('Сеть недоступна' if ru else 'Online play unavailable')
            else:
                picker=s.root['fcFriendsHost']
                assert picker['joining'] and '[FOCQA] join_picker' in s.traces
                s.invoke(button,'onRelease',[]);s.click();s.choose(0)
                assert s.log==['check','friends']
                if case=='error':s.invoke(picker,'onLoadError',[])
                elif case=='timeout':
                    s.timer+=8100;s.invoke(picker,'onEnterFrame',[])
                else:
                    if case=='late':
                        live(s,[1,0]);s.states['<CurrentGame:IsHost>']=False
                        s.invoke(picker,'onEnterFrame',[])
                    s.invoke(picker,'onLoadComplete',[])
                    if case!='late':
                        assert picker['onlineFriendsMenu_mc']['allowInvites'] is False
                        assert s.screen['_alpha']==0
                        if case=='guest':
                            live(s,[1,0]);s.states['<CurrentGame:IsHost>']=False
                            s.invoke(picker,'onEnterFrame',[])
                            assert s.log[-1]=='focus_restored'
                        else:
                            s.screen['_alpha']=100;s.invoke(picker,'removeMovieClip',[])
                    if case in ('guest','late'):
                        s.frame()
                        assert '[FOCQA] campaign_seen' in s.traces and '[FOCQA] guest' in s.traces
                        assert not button['_visible'] and not s.panel['allow']
                assert 'fcFriendsHost' not in s.root and s.screen['_alpha']==100
                assert s.log==['check','friends']+(['focus_restored'] if case=='guest' else [])
            yield record(s,'join_'+case)
        counting='<CurrentGame:IsCountingDown>'
        permission='<CurrentGame:CanHostRequestGameStart>'
        for size in (2,3,4):
            for idx in range(13):
                s=party(ru,idx,size)
                assert s.panel['launch']['_visible']
                launch(s);launch(s)
                assert not s.log and '[FOCQA] start_armed' in s.traces
                s.frame();launch(s);launch(s)
                assert s.log==['check','countdown_request']
                s.frame();s.choose(idx);launch(s)
                assert not s.sent_maps and '[FOCQA] countdown' not in s.traces
                s.states[counting]=True
                s.frame();s.frame();launch(s)
                assert s.traces.count('[FOCQA] countdown')==1
                assert s.traces.count('[FOCQA] host_countdown')==1
                assert s.log==['check','countdown_request']
                s.states[counting]=False;s.frame()
                assert s.panel['launch']['_visible'] and not s.panel['confirmUntil']
                yield record(s,'countdown_'+str(size))
        for idx in range(13):
            s=State(ru)
            live(s,[1,0])
            s.states.update({'<CurrentGame:IsHost>':False,permission:True,counting:False,
                             '<CurrentGame:SelectedMapID>':s.map_ids[idx]})
            s.load()
            assert s.panel['seenChapter']==idx+1
            launch(s)
            s.states[counting]=True
            s.frame();launch(s);s.choose(idx);s.frame()
            assert not s.log and not s.sent_maps
            assert s.traces.count('[FOCQA] guest_countdown')==1
            assert '[FOCQA] host_countdown' not in s.traces
            s.states[counting]=False;s.frame()
            assert not s.panel['launch']['_visible'] and not s.panel['allow']
            yield record(s,'guest_countdown')
        for event in ('alone','missing','denied','unknown','busy','guest','map','locked',
                      'swap','connecting','invalid','expired','offline','timeout','duplicate'):
            s=party(ru)
            launch(s)
            if event=='alone':s.players.pop()
            if event=='missing':del s.states[permission]
            if event=='denied':s.states[permission]=False
            if event=='unknown':del s.states[counting]
            if event=='busy':s.states[counting]=True
            if event=='guest':s.states['<CurrentGame:IsHost>']=False
            if event=='map':s.states['<CurrentGame:SelectedMapID>']=s.map_ids[1]
            if event=='locked':s.screen['mapAvailabilityArr'][0]='locked'
            if event=='swap':s.players[1]=connected('p3')
            if event=='duplicate':s.players.append(connected('p1'))
            if event=='connecting':s.players[1]['IsConnecting']=True
            if event=='invalid':
                old=s.players;s.players=[];s.frame();s.players=old
            if event=='offline':s.answers=[False]
            s.frame(6100 if event=='expired' else 1201)
            launch(s)
            if event=='timeout':
                s.frame(10001);s.frame()
                assert s.log==['check','countdown_request']
                assert s.traces.count('[FOCQA] start_timeout')==1
                assert '[FOCQA] countdown' not in s.traces
            elif event=='offline':assert s.log==['check']
            else:assert not s.log,event
            yield record(s,'start_'+event)
        for idx in range(13):
            for case in ('ack','guest','locked','stale','denied','host_change','wrong_reply','offline','solo'):
                s=State(ru,case!='solo')
                if case not in ('offline','solo'):live(s,[0,1])
                if case=='guest':s.states['<CurrentGame:IsHost>']=False
                if case=='locked':s.screen['mapAvailabilityArr'][idx]='locked'
                s.load()
                if case=='host_change':s.states['<CurrentGame:IsHost>']=False
                s.answers=[case!='denied',True]
                s.choose(idx,stale=case=='stale')
                if case in ('ack','wrong_reply'):
                    expect=int(s.map_ids[idx])
                    assert s.sent_maps==[expect] and s.log==['check','map']
                    s.choose(idx)
                    assert s.sent_maps==[expect]
                    assert '[FOCQA] map_ack' not in s.traces
                    if case=='ack':
                        guest=State(ru);live(guest,[1,0])
                        guest.states['<CurrentGame:IsHost>']=False
                        guest.load()
                        for client in (s,guest):
                            client.states['<CurrentGame:SelectedMapID>']=str(expect)
                            client.frame();client.frame()
                            assert client.panel['seenId']==expect
                            assert client.panel['seenChapter']==idx+1
                            assert client.traces.count('[FOCQA] map_seen')==1
                        assert s.traces.count('[FOCQA] map_ack')==1
                        assert not guest.sent_maps and '[FOCQA] map_ack' not in guest.traces
                        assert guest.values()['count']==s.values()['count']=='2 / 4'
                        assert not guest.panel['canInvite'] and not guest.panel['rosterVerified']
                    else:
                        s.states['<CurrentGame:SelectedMapID>']=expect+1
                        s.frame(8200)
                        assert '[FOCQA] map_timeout' in s.traces and '[FOCQA] map_ack' not in s.traces
                else:
                    assert not s.sent_maps
                    assert s.log=={'solo':['solo'],'offline':['check','check','lobby'],'denied':['check']}.get(case,[])
                yield record(s,'map_'+case)
        for case in ('late','current','duplicate','unknown','leave'):
            s=State(ru);live(s,[0]);key='<CurrentGame:SelectedMapID>'
            if case=='duplicate':s.map_ids[1]=s.map_ids[0]
            if case!='late':s.states[key]=s.map_ids[0] if case!='unknown' else '99999'
            s.load();s.answers=[True]
            if case=='late':
                s.choose(0);s.states[key]=s.map_ids[0];s.frame(8500)
                assert '[FOCQA] map_timeout' in s.traces and '[FOCQA] map_ack' not in s.traces
            elif case=='current':
                s.choose(0)
                assert not s.sent_maps and '[FOCQA] map_current' in s.traces
            else:
                if case=='leave':s.states.clear();s.frame()
                assert s.panel.get('seenChapter') is None
            yield record(s,'map_'+case)
        for invalid in (None,True,False,-1,0,1.2,'','015','15x','1e4',2147483648):
            s=State(ru);live(s,[0]);s.load();s.map_ids[0]=invalid
            s.choose(0)
            assert not s.sent_maps and not s.log
            yield record(s,'map_invalid_id')
        for delay in (1201,2100,7999,8000):
            s=State(ru);s.load();s.answers=[True,True,True];s.click()
            live(s,[0]);s.frame(delay)
            assert s.panel['canInvite']
            s.click();s.click()
            assert s.log==['check','check','lobby','check','friends']
            yield record(s,'friends_after_confirmation')
        s=State(ru);live(s,[0]);s.load();s.states.clear();s.click()
        assert not s.log
        yield record(s,'lost_lobby_before_click')
        s=State(ru);live(s,[0]);s.load()
        live(s,[0,1]);press(s,1)
        assert not s.log and 'fcFriendsHost' not in s.root
        yield record(s,'slot_taken_before_click')
        s=State(ru);live(s,[0]);s.load();s.answers=[True];s.click()
        host=s.root['fcFriendsHost']
        s.invoke(host,'onLoadComplete',[])
        live(s,[0,1,2,3]);s.frame()
        s.invoke(host,'onEnterFrame',[])
        assert s.log[-1]=='focus_restored' and s.screen['_alpha']==100
        yield record(s,'full_while_open')
        for n in range(1,4):
            for action in ('complete','error','timeout','lost_host','leave','offline','full','connecting','denied','guest','duplicate'):
                s=State(ru);live(s,[0]);s.load()
                s.answers=[action!='denied']
                if action=='full':live(s,[0,1,2,3])
                if action=='connecting':
                    live(s,[0,1,2,3]);s.players[3]['IsConnecting']=True
                if action=='guest':s.states['<CurrentGame:IsHost>']=False
                if action=='duplicate':live(s,[0,0])
                press(s,n)
                if action in ('full','connecting','denied','guest','duplicate'):
                    assert 'fcFriendsHost' not in s.root and 'friends' not in s.log
                else:
                    host=s.root['fcFriendsHost']
                    assert s.log==['check','friends']
                    s.frame(2400);s.click()
                    assert s.log==['check','friends']
                    if action=='complete':
                        s.invoke(host,'onLoadComplete',[])
                        ui=host['onlineFriendsMenu_mc']
                        assert ui['parentMenu'] is s.screen and ui['hideContainer'] is s.panel
                        assert ui['allowInvites'] is True and s.screen['_alpha']==0
                        s.timer+=8500;s.invoke(host,'onEnterFrame',[])
                        assert 'fcFriendsHost' in s.root
                        # The stock movie restores its parent then removes its loader.
                        ui['hideContainer']['_parent']['_alpha']=100
                        s.invoke(host,'removeMovieClip',[])
                    elif action=='error':s.invoke(host,'onLoadError',[])
                    else:
                        if action=='lost_host':s.states['<CurrentGame:IsHost>']=False
                        if action=='leave':s.g['fcBrowse']=False
                        if action=='offline':s.states.clear()
                        if action=='timeout':s.timer+=8100
                        s.invoke(host,'onEnterFrame',[])
                    assert 'fcFriendsHost' not in s.root and s.screen['_alpha']==100
                    s.invoke(host,'onLoadComplete',[])
                    assert s.screen['_alpha']==100
                yield record(s,'friends_'+action)
        for idx in range(13):
            for event in ('launch','defer','locked','changed','expired','guest','network','mismatch','bounce','closed'):
                s=State(ru);s.load();s.screen['mapList_mc']['selectedIndex']=idx
                press(s,0);assert not s.log
                s.answers=[False];s.click()
                s.frame(4000);press(s,0);s.frame(4200)
                assert s.log==['check','login']
                press(s,0)
                if event=='guest':live(s,[0,1]);s.states['<CurrentGame:IsHost>']=False
                if event=='network':s.states['<CurrentGame:GameTeamStatus>']='GTS_TeamGame'
                if event=='locked':s.screen['mapAvailabilityArr'][idx]='locked'
                if event=='changed':s.screen['mapList_mc']['selectedIndex']=(idx+1)%13
                if event=='mismatch':s.maps[idx]='different'
                if event=='closed':s.g['fcBrowse']=False
                if event=='defer':s.login_pending=True
                s.timer+=100 if event=='bounce' else 6100 if event=='expired' else 1200
                press(s,0)
                if event in ('launch','defer'):
                    assert s.screen['LaunchURL']==s.maps[idx]
                    assert s.log[-1]==('solo' if event=='launch' else 'deferred')
                    press(s,0);assert len(s.log)==3
                else:assert s.log==['check','login']
                yield record(s,'chapter_'+event)
        for first in (False,True):
            s=State(ru);s.load();s.answers=[first]+([True] if first else [])
            s.click();s.frame();s.frame()
            assert s.traces.count('[FOCQA] waiting')==1
            s.frame(6200);s.frame()
            assert s.traces.count('[FOCQA] timeout')==1
            s.answers=[True];s.click()
            assert s.log[-1]=='campaign'
            s.frame(8100);s.answers=[False];s.click()
            assert s.log[-1]=='login'
            yield record(s,'retry')
    print('SCENARIOS',sum(cases.values()))

def check_logs():
    data=(b'[2026-01-01 01:00:00] AppID 213120 adding PID 22 as a tracked process "private"\n'
          b'[2026-01-01 01:00:01] AppID 2131200 no longer tracking PID 22, exit code 1\n'
          b'[2026-01-01 01:00:04] AppID 213120 no longer tracking PID 22, exit code -1\n')
    rows=list(process_events(data))
    assert len(rows)==2 and rows[-1]['seconds']==4 and rows[-1]['exit_code']==-1
    assert 'private' not in str(rows)
    assert list(phases(b'[FOCQA] secret\n[FOCQA] friends_ready\n'))==['friends_ready']
    print('LOG FILTER OK')

if __name__=='__main__':
    check_logs()
    out=Path(__file__).parent/'local';out.mkdir(exist_ok=True)
    rows=list(simulate())
    (out/'simulated.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows),'utf8')

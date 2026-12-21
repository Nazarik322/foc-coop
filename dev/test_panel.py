from menu_vm import *

def inspect_panel(m,new):
    first=tag_seq(m,21,len(m))
    edited=tag_seq(new,21,len(new))
    badge,=[v for v in edited if v[0]==37 and h(new,v[1])==637]
    assert new[badge[1]:badge[2]].endswith(b'FoC Party UI  DEV\0')
    edited.remove(badge)
    extras=[v for v in edited if (v[0] in (32,37,39) and (620<=h(new,v[1])<=636 or h(new,v[1])==638))
            or (v[0]==56 and new[v[1]+4:v[2]]==b'fcRosterPanel\0')]
    assert len(extras)==19
    assert {h(new,s) for k,s,e in extras if k!=56}==set(range(620,637))|{638}
    regular=[v for v in edited if v not in extras]
    assert len(regular)==len(first)
    changed=[]
    for (c,s,e),(k,t,u1) in zip(first,regular):
        assert c==k
        if m[s:e]!=new[t:u1]:
            assert c==39 and h(m,s)==h(new,t)
            sid=h(new,t)
            changed.append(sid)
            orig=tag_seq(m,s+4,e)
            tags=tag_seq(new,t+4,u1)
            if sid==363:
                assert tags[-4][0]==26 and h(new,tags[-4][1]+3)==636 and h(new,tags[-4][1]+1)==175
                code=decode(new,*tags[-3][1:])
                pc=panel_code(m);split=3+h(pc,1)
                assert new[tags[-3][1]:tags[-3][2]]==pc[:split]+chapter_actions(m)+pc[split:-1]+m[100311:100313]
                del orig[-3];del tags[-4:-2]
            elif sid==381:
                orig_rows=decode(m,*orig[0][1:])
                main_rows=decode(new,*tags[0][1:])
                assert len(orig_rows)==len(main_rows)
                assert [x.replace('  /  DEV','') for x in main_rows[0][2][:len(orig_rows[0][2])]]==list(orig_rows[0][2])
                assert tags[-3][0]==26 and h(new,tags[-3][1]+3)==637
                del tags[-3]
                for i,(a,opx,d,b,p) in enumerate(orig_rows):
                    if opx in (142,155):
                        aa,cc,dd,bb,pp=main_rows[i]
                        assert opx==cc
                        if a not in (116901,119179):assert m[a:b]==new[aa:bb]
                        else:
                            assert new[bb-34:bb]==m[b-34:b]
                            assert m[a:a+16]==new[aa:aa+16]
                del orig[0];del tags[0]
            assert len(tags)==len(orig)
            for x,y in zip(orig,tags):
                assert x[0]==y[0] and m[x[1]:x[2]]==new[y[1]:y[2]]
    assert changed==[363,381]
    print('unchanged root tags',len(first)-2,'added tags',len(extras),'changed',changed)
    return extras

def read_graphic(m,extras):
    art={}
    def w16(i):return int.from_bytes(m[i:i+2],'little')
    class Cursor:
        def __init__(self,pos):self.b=pos*8
        def get(self,n,sgn=False):
            v=0
            for _ in range(n):
                v=(v<<1)|((m[self.b//8]>>(7-self.b%8))&1)
                self.b+=1
            if sgn and n and v>>n-1:v-=1<<n
            return v
        def vec(self,n):
            width=self.get(5)
            return [self.get(width,True)/20 for _ in range(n)]
        def off(self):return (self.b+7)//8
    for code,start,end in extras:
        if code==56:
            assert w16(start)==1 and w16(start+2)==636
            continue
        sid=w16(start)
        entry=art[sid]={}
        if code==39:
            kids=entry['children']=[]
            deps=set()
            for c,i,j in tag_seq(m,start+4,end):
                if c!=26:assert c in (0,1);continue
                depth=w16(i+1);child=w16(i+3)
                assert child in art and depth not in deps
                deps.add(depth)
                b=Cursor(i+5);assert b.get(2)==0
                x,y=b.vec(2)
                name=m[b.off():j].strip(b'\0').decode('ascii')
                kids.append([child,depth,x,y,name])
            continue
        b=Cursor(start+2)
        x,width,y,height=b.vec(4)
        assert x==y==0
        entry.update(w=width,h=height)
        pos=b.off()
        if code==37:
            assert m[pos:pos+2]==b'\x0d\x31' and w16(pos+2)==93
            assert end==pos+20 and m[end-1]==0
            entry.update(font=w16(pos+2),size=w16(pos+4)/20,rgb=m[pos+6:pos+9].hex(),align=m[pos+10])
            continue
        n=m[pos];pos+=1
        fills=[]
        for _ in range(n):
            assert m[pos]==0
            fills.append(m[pos+1:pos+5].hex());pos+=5
        assert m[pos]==0 and m[pos+1]&15==0
        nbit=m[pos+1]>>4
        b=Cursor(pos+2)
        shapes=entry['shapes']=[]
        while True:
            typ=b.get(6)
            if typ==0:break
            assert typ==5
            x,y=b.vec(2)
            fill=b.get(nbit)
            assert 0<fill<=len(fills)
            pts=[[x,y]]
            while True:
                assert b.get(2)==3
                sz=b.get(4)+2
                assert b.get(1)==1
                x+=b.get(sz,True)/20;y+=b.get(sz,True)/20
                assert 0<=x<=width and 0<=y<=height
                if [x,y]==pts[0]:break
                pts.append([x,y])
            shapes.append((fills[fill-1],pts))
        assert b.off()==end
    return art

data=(BASE/(FRONT+'.foc-preview03.previous.084d889c25b0')).read_bytes()
m=bytes(unpack(data)[5543301:5543301+389492])
new=add_roster(m)
extra=inspect_panel(m,new)
art=read_graphic(new,extra)
assert len(art)==18
print('MOVIE',len(new),digest(new))

m2=main_guard(m)
main=decode(m2,16,16+u(m2,12))
pc=panel_code(m)
panel=decode(pc,0,len(pc))
combined=pc[:3+h(pc,1)]+chapter_actions(m)+m[100311:100313]
chapter=decode(combined,0,len(combined))

from menu_vm import State as MenuState
class State(MenuState):
    def __init__(self,ru=True,enable=True):
        super().__init__(ru,enable,main,chapter,panel)

tested=Counter()
for ru in (True,False):
    for g,p0 in [(False,False),(False,True)]:
        s=State(ru,g)
        s.main['fcBrowse']=p0;s.load()
        assert not s.panel['_visible'] and s.screen['_x']==0 and s.screen['_xscale']==100
        tested['ordinary route']+=1
    s=State(ru);s.attach=False;s.load()
    assert s.screen['_xscale']==65
    tested['missing asset']+=1
    s=State(ru);s.load()
    assert s.values()['heading']==('ОТРЯД' if ru else 'SQUAD')
    assert s.values()['count']=='1 / 4'
    assert s.values()['caption']==('ОТКРЫТЬ ЛОББИ' if ru else 'OPEN LOBBY')
    for _ in range(10):
        target=s.panel;s.load()
        assert s.panel is target
        assert (s.panel['_x'],s.panel['_y'])==(563,-183)
        assert tuple(s.screen[k] for k in ('_x','_y','_xscale','_yscale'))==(-188,69,65,65)
        tested['repeat']+=1
    for action,alpha in [('onRollOver',88),('onRollOut',0),('onRollOver',88),('onReleaseOutside',0)]:
        s.invoke(s.panel['enter'],action,[])
        assert s.panel['enter']['glow']['_alpha']==alpha
        tested['hover']+=1
    for i in range(13):
        for state in ('unlocked','locked','pending'):
            for verdict in ([False],[True,False],[True,True]):
                s=State(ru)
                s.load()
                s.answers=verdict[:]
                s.screen['mapList_mc']['selectedIndex']=i
                s.screen['mapAvailabilityArr'][i]=state
                s.g['fcRow']=404
                s.click()
                assert s.g['fcRow']==(15+i if state=='unlocked' else None)
                expected=['check']*len(verdict)+['lobby' if all(verdict) else 'login']
                assert s.log==expected and s.answers==[]
                assert s.traces[-1]==('[FOCQA] party' if all(verdict) else '[FOCQA] login')
                s.click();s.invoke(s.g,'fcPick',[])
                s.frame(7999);s.click()
                assert s.log==expected
                s.answers=verdict[:];s.frame(1);s.click()
                assert s.log==expected*2
                tested['entry and debounce']+=1
    for i in [None,-1,13,99,'0',True,1.5]:
        s=State(ru)
        s.load();s.screen['mapList_mc']['selectedIndex']=i
        s.answers=[True,True];s.click()
        assert s.g['fcRow'] is None and s.log==['check','check','lobby']
        tested['invalid index']+=1
    for seq in ([0],[0,1],[1,0,2],[3,2,1,0],[0,2,2,1],[0,0],[1,2],[0,1,2,3,4],list(range(17))):
        s=State(ru);live(s,seq);s.load()
        ok=seq.count(0)==1 and len(set(seq))<=4
        expected=min(len(set(seq)),4) if ok else 1
        assert s.values()['count']==str(expected)+' / 4',(seq,s.values())
        if ok:assert s.values()['who0']=='Test0'
        seen=calls['data reads']
        s.frame(1100)
        assert seen==calls['data reads']
        s.states.clear();s.frame(201)
        assert s.values()['count']=='1 / 4' and all('Test' not in x for x in s.values().values())
        tested['roster refresh']+=1
    for flags in [(False,True),(True,False),(True,True),(None,False),(False,None),(0,False)]:
        s=State(ru);live(s,[0,1,2])
        s.players[2].update(IsConnecting=flags[0],IsInviteFriendToPartyPRI=flags[1])
        s.load()
        pending=flags[0] is True and flags[1] is False
        assert s.values()['count']=='2 / 4'
        assert (s.values()['who2'] in ('ПОДКЛЮЧЕНИЕ','CONNECTING'))==pending
        tested['pending or placeholder']+=1
    s=State(ru);live(s,[1,0,1,2,3])
    s.players[0].update(IsConnecting=True)
    s.players[3].update(IsInviteFriendToPartyPRI=True)
    s.names['p3']=s.names['p1']='same display'
    s.load()
    v=s.values()
    assert v['count']=='3 / 4' and v['who1']==v['who2']=='same display'
    assert v['who3'] in ('OPEN SLOT','СВОБОДНО')
    s.names['p1']='p1';s.names['p3']='X'*60;s.frame()
    assert s.values()['who1'] in ('PLAYER','ИГРОК') and s.values()['who2']=='X'*15
    s.states['<CurrentGame:IsHost>']=False;s.click()
    assert not s.log
    s.frame();s.click()
    assert s.panel['allow'] is False and s.panel['enter']['_alpha']==45 and not s.log
    s.states['<CurrentGame:IsHost>']=True;s.frame()
    assert s.panel['allow'] is True and s.panel['enter']['_alpha']==100
    s.g['fcBrowse']=False;s.click()
    assert not s.log
    tested['reconnect, aliases, host change']+=1
    s=State(ru);s.load();s.g['fcBrowse']=False;s.frame()
    assert not s.panel['_visible']
    for i in range(1,4):
        s=State(ru);s.load();s.answers=[True,True]
        slot=s.panel['slot'+str(i)]
        s.invoke(slot,'onRelease',[])
        assert s.log==['check','check','lobby']
        s.frame(8010)
        assert s.panel['retry'] and s.values()['caption'] in ('RETRY','ПОВТОРИТЬ')
        s.answers=[True];s.click()
        assert s.log[-2:]==['check','campaign']
        s.frame(8010);assert not s.panel['retry']
        live(s,[0,1,2,3]);s.frame()
        assert not slot['_visible']
        s.invoke(slot,'onRelease',[])
        assert s.log[-1]=='campaign'
        tested['slot and campaign retry']+=1
print(tested,'total',sum(tested.values()),calls)

for ru in [True,False]:
    s=State(ru);s.main.pop('fcBrowse');s.load()
    assert s.panel['version']['text']=='FoC Party UI  DEV' and s.screen['_xscale']==65
    s.answers=[True,True];s.click()
    assert s.log==['check','check','lobby']
    s.g['fcBrowse']=False;s.frame()
    assert not s.panel['_visible']
    print('late parent OK')


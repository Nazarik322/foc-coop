"""QA against the bytes read by the native menu. All datastore answers are controlled test inputs."""
from foc_panel import *
if not __debug__:raise RuntimeError('Assertions required')
from collections import Counter
import math
stats=Counter()

def vec(blob):
    # Independent decoder. Numeric +0 must retain value. Negative zero is distinct.
    i=0
    got=[]
    while i<len(blob):
        kind=blob[i];i+=1
        if kind==0:
            end=blob.index(0,i)
            v=blob[i:end].decode();i=end+1
        else:
            width=[0,4,0,0,1,1,8,4,1,2][kind]
            part=blob[i:i+width]
            assert len(part)==width
            i+=width
            if kind in (1,6):
                v=unpack_from('<f' if kind==1 else '<d',part if kind==1 else part[4:]+part[:4])[0]
                if math.isnan(v):v=('nan',part)
                if v==0 and math.copysign(1,v)<0:v='-0'
            elif kind in (2,3):v=None
            elif kind==5:v=bool(part[0])
            else:v=int.from_bytes(part,'little',signed=kind==7)
        got.append((kind,v))
    return got

def decode(b,start,end,pool=()):
    seq=[]
    i=start
    while i<end:
        addr=i
        code=b[i];i+=1
        n=0
        if code>=128:
            n=int.from_bytes(b[i:i+2],'little');i+=2
        data=b[i:i+n];i+=n
        assert i<=end
        if code==136:
            pool=tuple(x.decode() for x in data[2:].split(b'\0')[:-1])
            assert len(pool)==int.from_bytes(data[:2],'little') and data[-1]==0
            data=pool
        elif code==150:
            data=vec(data)
            assert all(kind not in (8,9) or val<len(pool) for kind,val in data)
        elif code in (153,157):
            assert n==2
            data=i+int.from_bytes(data,'little',signed=True)
        elif code in (142,155):
            finish=i+int.from_bytes(data[-2:],'little')
            assert finish<=end
            data=(data[:-2],decode(b,i,finish,pool))
            i=finish
        elif code==0:
            assert i==end,('early end',addr,end)
        seq.append((addr,code,data,i,pool))
    assert i==end
    dest={x[0] for x in seq}|{end}
    assert all(c not in (153,157) or d in dest for a,c,d,z,p in seq)
    return seq

def tag_seq(b,start,end):
    tags=[]
    i=start
    while i<end:
        code,n=divmod(int.from_bytes(b[i:i+2],'little'),64);i+=2
        if n==63:
            n=int.from_bytes(b[i:i+4],'little');i+=4
        tags.append((code,i,i+n))
        i+=n
        if code==0:break
    assert i==end
    return tags

def single(row):
    a,c,d,z,p=row
    if c==150 and len(d)==1 and d[0][0] in (8,9):return p[d[0][1]]
    return None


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
                assert new[tags[-3][1]:tags[-3][2]]==pc[:split]+m[89932+h(m,89930):100311]+pc[split:-1]+m[100311:100313]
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
chapter=decode(m,89929,100313)

def single_fn(rows,label):
    return next(rows[i+1][2] for i,r in enumerate(rows[:-1]) if single(r)==label and rows[i+1][1] in (142,155))

class Clip(dict):pass
def typeof(x):
    if x is None:return 'undefined'
    if isinstance(x,Clip):return 'movieclip'
    if isinstance(x,tuple):return 'function'
    if isinstance(x,str):return 'string'
    if type(x)==bool:return 'boolean'
    if type(x) in (int,float):return 'number'
    return 'object'
def mem(obj,key):
    if isinstance(obj,dict):return obj.get(key)
    if type(obj) in (str,list):
        if key=='length':return len(obj)
        if type(key) in (int,float) and 0<=key<len(obj) and int(key)==key:return obj[int(key)]
    return None

def equal(x,y):
    if isinstance(x,dict) or isinstance(y,dict):return x is y
    return typeof(x)==typeof(y) and x==y

def num(x):
    try:return float(x)
    except (ValueError,TypeError):return float('nan')

def string(x):
    if type(x)==float and x.is_integer():return str(int(x))
    return str(x)
calls=Counter()
class State:
    def __init__(self,ru=True,enable=True):
        self.timer=20000
        self.states={}
        self.players=[]
        self.names={}
        self.log=[]
        self.traces=[]
        self.root=Clip(inputHandler={})
        self.login_pending=False
        self.maps=['TestMap'+str(i) for i in range(13)]
        self.answers=[]
        self.attach=True
        self.main=Clip(fcBrowse=enable)
        self.screen=Clip(_x=0,_y=0,_xscale=100,_yscale=100,parentMenu=self.main,mapList_mc=Clip(selectedIndex=0),
                     DLC_Data=[dict(mapDataStoreRow=15+i) for i in range(13)],
                     mapAvailabilityArr=['unlocked']*13)
        self.me=Clip(campaignMenu_mc=self.screen,parentMenu=self.main)
        self.g=dict(fcBrowse=enable,fcTitle='КООПЕРАТИВ' if ru else 'CO-OP',
                    fcPick=single_fn(main,'onCoopSelected'),invokeCoop=single_fn(main,'invokeCoop'))
        self.me.update(_global=self.g,_root=self.root,HmExternalInterface={'DataStores':'ds','Online':'online'},
                       flash={'external':{'ExternalInterface':'bridge'}},openCoop=single_fn(main,'openCoop'))
        self.me['this']=self.screen
        self.me['HmExternalInterface']['Game']='game'
        self.g['invokeLoadCampaign']=single_fn(chapter,'invokeLoadCampaign')
        self.screen['initiateLoadCampaignWaitForLogin']=single_fn(chapter,'initiateLoadCampaignWaitForLogin')
        self.screen['mapList_mc']['dataProvider']=[dict(mapfilename=x) for x in self.maps]
    def invoke(self,obj,method,args):
        if method=='giveInput':
            assert obj is self.root['inputHandler'] and args[0] is self.screen
            self.log.append('focus_restored')
            return None
        if method=='createEmptyMovieClip':
            obj[args[0]]=Clip(_parent=obj)
            return obj[args[0]]
        if method=='addListener':
            assert args[0] is self.root['fcFriendsHost']
            obj['listener']=args[0]
            return True
        if method=='loadClip':
            assert args[0]=='../OnlineFriends/OnlineFriendsMenu.swf'
            assert args[1] is obj['listener']['onlineFriendsMenu_mc']
            self.log.append('friends')
            return True
        if method=='substr':return obj[args[0]:args[0]+args[1]]
        if method=='getNextHighestDepth':
            assert (obj is self.me or obj is self.root) and not args
            return 5
        if method=='removeMovieClip':
            if obj is self.root.get('fcFriendsHost'):
                del self.root['fcFriendsHost']
                return None
            assert obj is self.panel and not args
            self.me.pop('fcRoster',None)
            return None
        if method=='attachMovie':
            assert obj is self.me and args==['fcRosterPanel','fcRoster',5]
            if not self.attach:return None
            self.panel=Clip(_parent=self.screen)
            self.screen['fcRoster']=self.panel
            for key in ['heading','count','hint','status','version']+[k+str(j) for k in ('no','who','role') for j in range(4)]:
                self.panel[key]={}
            self.panel['enter']=Clip(_parent=self.panel,glow=Clip(),caption={})
            for i in range(4):self.panel['slot'+str(i)]=Clip(_parent=self.panel)
            return self.panel
        if obj=='ds':
            calls['data reads']+=1
            if method in ('ReadValue','ReadBoolValue'):return self.states.get(args[0])
            if args[:2]==['<TnMenuItems:Maps>','MapFilename']:
                assert method=='ReadCollectionValue'
                return self.maps[args[2]-15]
            assert args[0]=='<CurrentGame:Players>'
            if method=='GetCollectionRowCount':return len(self.players)
            assert method in ('ReadCollectionValue','ReadCollectionBoolValue')
            return self.players[args[2]].get(args[1])
        if obj=='bridge' and method=='call':
            if args==['Account.IsLoggingIn']:return self.login_pending
            if args==['Account.LoadCampaignWaitForLogin']:
                self.log.append('deferred')
                return None
            if args[0]=='Debug.Trace':
                assert len(args)==2 and args[1].startswith('[FOCQA] ')
                self.traces.append(args[1])
                return None
            if args==['Online.OpenCampaignGameLobby']:
                self.log.append('campaign')
                return None
            if args[0]=='Online.SteamPersonaName':return self.names.get(args[1])
            assert args==['Account.OpenPartyLobbyBlockOnLogin','GTS_CampaignGame']
            self.log.append('login')
            return None
        if obj=='game':
            assert method=='StartChapter' and args==[self.screen['LaunchURL']]
            self.log.append('solo')
            return None
        if obj=='online':
            if method=='CheckCanPlayOnlineModes':
                assert not args
                self.log.append('check')
                return self.answers.pop(0)
            assert method=='OpenPartyLobby' and args==['GTS_CampaignGame']
            self.log.append('lobby')
            return None
        if obj is None and method=='openCoop':return self.run(self.me[method][1],{})
        fn=mem(obj,method)
        if type(fn)!=tuple:raise AssertionError(method)
        if len(fn[0])>=6:
            flags=int.from_bytes(fn[0][4:6],'little')
            assert flags in (0x29,0x12a)
            return self.run(fn[1],{1:self.g if flags==0x12a else obj})
        return self.run(fn[1],{})
    def load(self):
        if not hasattr(self,'panel'): self.invoke(self.me,'attachMovie',['fcRosterPanel','fcRoster',5])
        self.run(panel,{})
    def frame(self,ms=1201):
        self.timer+=ms
        self.invoke(self.panel,'onEnterFrame',[])
    def click(self):
        self.invoke(self.panel['enter'],'onRelease',[])
    def values(self):
        v={k:d['text'] for k,d in self.panel.items() if isinstance(d,dict) and 'text' in d}
        v['caption']=self.panel['enter']['caption']['text']
        return v
    def run(self,rows,regs):
        pc={r[0]:r for r in rows}
        a=rows[0][0];end=rows[-1][3]
        stack=[];pop=stack.pop;push=stack.append
        returned=None
        n=0
        while a!=end:
            n+=1
            assert n<12000
            addr,k,d,a,p=pc[a]
            if k==0:break
            elif k==136:continue
            elif k==150:
                for t,v in d:push(p[v] if t in (8,9) else regs.get(v) if t==4 else v)
            elif k==23:pop()
            elif k==28:
                key=pop();push(self.me.get(key,self.screen.get(key)))
            elif k==52:push(self.timer)
            elif k==64:
                assert pop()=='MovieClipLoader' and pop()==0
                push({})
            elif k==68:push(typeof(pop()))
            elif k==78:
                key=pop();push(mem(pop(),key))
            elif k==79:
                val=pop();key=pop();obj=pop()
                if type(obj)==list and key==len(obj):obj.append(val)
                else:obj[key]=val
            elif k in (11,16,17,63,71,72,73,102,103):
                y=pop();x=pop()
                if k==11:z=num(x)-num(y)
                if k==16:z=bool(x and y)
                if k==17:z=bool(x or y)
                if k==63:z=num(x)%num(y)
                if k==71:z=string(x)+string(y) if type(x)==str or type(y)==str else x+y
                if k==72:z=num(x)<num(y)
                if k==73:z=x==y
                if k==102:z=equal(x,y)
                if k==103:z=num(x)>num(y)
                push(z)
            elif k==80:push(pop()+1)
            elif k==18:push(not pop())
            elif k==157:
                if pop():a=d
            elif k==153:a=d
            elif k==135:regs[d[0]]=stack[-1]
            elif k==66:push([pop() for _ in range(pop())])
            elif k==67:
                pairs={}
                for _ in range(pop()):
                    v=pop();pairs[pop()]=v
                push(pairs)
            elif k in (142,155):push(d)
            elif k==62:
                returned=pop();break
            elif k in (61,82):
                method=pop();obj=pop() if k==82 else None;args=[pop() for _ in range(int(pop()))]
                push(self.invoke(obj,method,args))
            else:raise ValueError((addr,k))
        assert not stack,(addr,len(stack))
        calls['instructions']+=n;calls['handlers']+=1
        return returned

def connected(key):
    return {'PlayerName':key,'IsConnecting':False,'IsInviteFriendToPartyPRI':False}
def live(s,nums):
    s.states={'<CurrentGame:GameTeamStatus>':'GTS_CampaignGame','<CurrentGame:IsHost>':True,'<PlayerOwner:PlayerName>':'p0'}
    s.players=[connected('p'+str(i)) for i in nums]
    s.names={'p'+str(i):'Test'+str(i) for i in range(6)}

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


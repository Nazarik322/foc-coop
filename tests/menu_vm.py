"""QA against the bytes read by the native menu. All datastore answers are controlled test inputs."""
from struct import unpack_from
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
    def __init__(self,ru,enable,main,chapter,panel):
        self.program=panel
        self.launch=single_fn(chapter,'launchMap')[1]
        self.timer=20000
        self.states={}
        self.players=[]
        self.names={}
        self.log=[]
        self.traces=[]
        self.root=Clip(inputHandler={})
        self.login_pending=False
        self.maps=['TestMap'+str(i) for i in range(13)]
        self.map_ids=[str(1500+i*7) for i in range(13)]
        self.sent_maps=[]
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
        self.me['HmExternalInterface']['Sound']='sound'
        self.me['chapterInfo']={'bigLock':'lock'}
        self.g['invokeLoadCampaign']=single_fn(chapter,'invokeLoadCampaign')
        self.screen['initiateLoadCampaignWaitForLogin']=single_fn(chapter,'initiateLoadCampaignWaitForLogin')
        self.screen['mapList_mc']['dataProvider']=[dict(mapfilename=x) for x in self.maps]
    def invoke(self,obj,method,args):
        if obj=='sound' and method=='PlaySound':return None
        if obj=='lock' and method=='gotoAndPlay':return None
        if obj is None and method=='initiateLoadCampaignWaitForLogin':
            return self.invoke(self.screen,method,[])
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
            self.panel['launch']=Clip(_parent=self.panel)
            self.panel['join']=Clip(_parent=self.panel,glow=Clip(),caption={})
            return self.panel
        if obj=='ds':
            calls['data reads']+=1
            if method in ('ReadValue','ReadBoolValue'):return self.states.get(args[0])
            if args[:2]==['<TnMenuItems:Maps>','MapFilename']:
                assert method=='ReadCollectionValue'
                return self.maps[args[2]-15]
            if args[:2]==['<TnMenuItems:Maps>','MapId']:
                assert method=='ReadCollectionValue'
                return self.map_ids[args[2]-15]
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
            if method=='BeginLobbyExitCountdown':
                assert not args
                self.log.append('countdown_request')
                return None
            if method=='SetSelectedMapID':
                assert len(args)==1
                self.sent_maps.append(args[0])
                self.log.append('map')
                return None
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
        self.run(self.program,{})
    def frame(self,ms=1201):
        self.timer+=ms
        self.invoke(self.panel,'onEnterFrame',[])
    def click(self):
        self.invoke(self.panel['enter'],'onRelease',[])
    def choose(self,index,stale=False):
        menu=self.screen['mapList_mc']
        menu['selectedIndex']=index
        event={'target':menu,'item':menu['dataProvider'][(index+int(stale))%13]}
        self.run(self.launch,{2:event})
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
            elif k in (7,136):continue
            elif k==150:
                for t,v in d:push(p[v] if t in (8,9) else regs.get(v) if t==4 else v)
            elif k==23:pop()
            elif k==28:
                key=pop();push(self.me.get(key,self.screen.get(key)))
            elif k==29:
                val=pop();key=pop()
                assert key=='LaunchURL'
                self.screen[key]=val
            elif k==52:push(self.timer)
            elif k==64:
                assert pop()=='MovieClipLoader' and pop()==0
                push({})
            elif k==68:push(typeof(pop()))
            elif k==74:push(num(pop()))
            elif k==78:
                key=pop();push(mem(pop(),key))
            elif k==79:
                val=pop();key=pop();obj=pop()
                if type(obj)==list and key==len(obj):obj.append(val)
                else:obj[key]=val
            elif k in (11,13,16,17,63,71,72,73,102,103):
                y=pop();x=pop()
                if k==11:z=num(x)-num(y)
                if k==13:z=num(x)/num(y)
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


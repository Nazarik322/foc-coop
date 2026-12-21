"""FoC development build. Input: verified 0.4.0 front end.
The sole resource edited here is the front-end movie. No network service is replaced.
"""
from pathlib import Path
import os
import zlib, hashlib, json
from struct import pack,unpack_from
BASE=Path(r'C:\Program Files (x86)\Steam\steamapps\common\Transformers Fall of Cybertron\TransGame\CookedPC')
BASE=Path(os.environ.get('FOC_COOKED',BASE))
FRONT='UI_FrontEnd_m.xxx'
ACTIVE='084d889c25b01347a0a882e08d9a69d473d37b9d21d8b7eb23b7f46d371525db'
ORIGINAL='1b6f4a98771b3c45ade052a62ab7c5a45b062b1cf3e535a366df0e22a4c676b2'
MOVIE4='c79999261b34ea672aded44ad67de65c758bef8be7b5c1f19a4f542f46bb4a15'
MAGIC = bytes.fromhex("c1832a9e4e03b500")
BLOCK = 131072

def require(cond, msg):
    if not cond:
        raise ValueError(msg)

def u(b, pos):
    return unpack_from("<I", b, pos)[0]

def i32(b, pos):
    return unpack_from("<i", b, pos)[0]

def w(n):
    return pack("<I", n)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def chunks(raw):
    require(raw[:8] == MAGIC and u(raw, 117)==1, "unexpected file")
    count = u(raw, 121)
    require(0<count<=256, "chunk count")
    physical, logical = 129+count*16, 129
    for i in range(count):
        record = 125+16*i
        start, size, offset, length = unpack_from("<4I", raw, record)
        require(start==logical and 0<size<=1048576, "logical span")
        require(offset==physical and length>=24 and offset+length<=len(raw), "physical span")
        chunk = raw[offset:offset+length]
        require(chunk[:4]==MAGIC[:4] and u(chunk,4)==BLOCK, "block geometry")
        n = (size+BLOCK-1)//BLOCK
        require(u(chunk,12)==size and u(chunk,8)+16+8*n==length, "block totals")
        yield record, start, size, chunk
        physical += length
        logical += size
    require(physical==len(raw), "trailing package data")

def unpack(raw):
    out = bytearray(raw[:129])
    for _, start, size, chunk in chunks(raw):
        n = (size+BLOCK-1)//BLOCK
        pos = 16+8*n
        for bi in range(n):
            zlen, plain = unpack_from("<II", chunk, 16+bi*8)
            require(plain==min(size-bi*BLOCK, BLOCK) and 0<zlen<=len(chunk)-pos, "block extent")
            z = zlib.decompressobj()
            block = z.decompress(chunk[pos:pos+zlen], plain+1)
            require(z.eof and len(block)==plain and not z.unused_data and not z.unconsumed_tail, "incomplete block")
            out.extend(block)
            pos += zlen
        require(pos==len(chunk) and len(out)==start+size, "chunk end")
    return out

def repack(raw, before, after):
    """Preserve every original logical address. Only the last chunk may grow."""
    count = u(raw,121)
    out = bytearray(raw[:129+count*16])
    require(len(after)>=len(before) and after[:129]==before[:129], "unexpected shrink")
    for record,start,old_size,chunk in chunks(raw):
        last = start+old_size==len(before)
        size = len(after)-start if last else old_size
        require(0<size<=1048576, "last chunk overflow")
        if old_size!=size or before[start:start+size]!=after[start:start+size]:
            blocks = []
            entries = bytearray()
            for pos in range(start,start+size,BLOCK):
                b = after[pos:min(pos+BLOCK,start+size)]
                z = zlib.compress(b, 9)
                entries.extend(pack("<II",len(z),len(b)))
                blocks.append(z)
            payload = b"".join(blocks)
            chunk = MAGIC[:4]+pack("<III",BLOCK,len(payload),size)+entries+payload
        out[record:record+16] = pack("<4I",start,size,len(out),len(chunk))
        out.extend(chunk)
    return bytes(out)

class Package:
    def __init__(self, data):
        self.data = t = data
        self.names = []
        p = u(t,49)
        for _ in range(u(t,45)):
            n = i32(t,p)
            length = n if n>0 else -2*n
            p += 4
            require(0<length<65536 and p+length<=len(t), "name length")
            self.names.append(t[p:p+length].decode("latin1" if n>0 else "utf-16le").rstrip("\0"))
            p += length+8
        self.imports = u(t,61)
        self.exports = u(t,53)
        require(p==u(t,65) and p+28*self.imports==u(t,57), "table boundary")
        p = u(t,57)
        self.offsets = [None]
        spans = []
        for j in range(1,self.exports+1):
            cl, parent, owner, key = unpack_from("<iiiI", t, p)
            require(key<len(self.names) and min(cl,parent,owner)>=-self.imports
                    and max(cl,parent,owner)<=self.exports, "invalid reference")
            size, start = unpack_from("<II", t, p+32)
            require(start+size<=len(t), "export span")
            if size:
                require(start>=u(t,69), "invalid export position")
                spans.append((start,start+size))
            self.offsets.append(p)
            require(t[p+44] in (0,1), "export metadata")
            p += 45+(24+u(t,p+45)*4 if t[p+44] else 0)
        require(p==u(t,69), "export table boundary")
        spans.sort()
        require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), "overlap")
        require(spans[-1][1]==len(t), "unexpected trailer")

    def name(self, idx):
        if idx==0:
            return ""
        require(-self.imports<=idx<=self.exports, "reference out of range")
        p = self.offsets[idx]+12 if idx>0 else u(self.data,65)+28*(-1-idx)+20
        return self.names[u(self.data,p)]

    def one(self, key, exported=True):
        indexes = range(1,self.exports+1) if exported else range(-self.imports,0)
        ids = [idx for idx in indexes if self.name(idx)==key]
        require(len(ids)==1, "expected unique "+key+" "+str(ids[:4]))
        return ids[0]

    def class_ref(self, key, local):
        idx = self.one(key,local)
        if local:
            p = self.offsets[idx]
            require(i32(self.data,p)==0, "not a local class")
            outer = i32(self.data,p+8)
        else:
            p = u(self.data,65)+28*(-1-idx)
            require(self.names[u(self.data,p+8)]=="Class", "not a class")
            outer = i32(self.data,p+16)
        require(self.name(outer)=="TransContent","wrong class owner")
        return idx

    def of_type(self, key):
        return [j for j in range(1,self.exports+1)
                if self.name(i32(self.data,self.offsets[j]))==key]

    def obj(self, idx):
        require(idx>0, "not exported")
        size, start = unpack_from("<II",self.data,self.offsets[idx]+32)
        return bytes(self.data[start:start+size])

    def props(self, idx):
        """Only for the verified CDO and WorldInfo objects below."""
        b = self.obj(idx)
        p = 30 if u(self.data,self.offsets[idx]+28)&0x02000000 else 4
        ret = {}
        while p<len(b):
            key = self.names[u(b,p)]
            if key=="None":
                require(p+8==len(b) and u(b,p+4)==0, "native tail, refusing relocation")
                return ret
            kind = self.names[u(b,p+8)]
            n = u(b,p+16)
            value = p+24+(8 if kind=="StructProperty" else 0)
            end = value+(4 if kind=="BoolProperty" else n)
            require(end<=len(b) and kind.endswith("Property"), "property bounds")
            ret.setdefault(key,[]).append((kind,p,value,end))
            p = end
        raise ValueError("no terminator")


from struct import pack, unpack_from
import hashlib

def ensure(cond, label):
    if not cond:
        raise ValueError(label)

def h(b,p):
    return unpack_from('<H', b, p)[0]

def u(b,p):
    return unpack_from('<I', b, p)[0]

def short(v):
    return pack('<H',v)

def op(v,payload=b''):
    return bytes([v])+(short(len(payload))+payload if v>=128 else b'')

def swf_tag(k,b):
    return pack('<HI',k*64+63,len(b))+b

class Asm:
    def __init__(self,m,start):
        ensure(m[start]==136,'missing constant pool')
        end=start+3+h(m,start+1)
        self.pool=m[start+5:end].split(b'\0')[:-1]
        ensure(len(self.pool)==h(m,start+3),'pool length')
    def bytes(self):
        return short(len(self.pool))+b''.join(x+b'\0' for x in self.pool)
    def val(self,v):
        if type(v) is bool: return bytes([5,int(v)])
        if type(v) is int: return b'\x07'+pack('<i',v)
        if v is None: return b'\x03'
        if type(v) is bytes: return v
        raw=v.encode()
        if raw not in self.pool:
            self.pool.append(raw)
        i=self.pool.index(raw)
        return bytes([8,i]) if i<256 else b'\x09'+short(i)
    def p(self,*vs):
        return op(150,b''.join(self.val(v) for v in vs))
    def var(self,k):
        return self.p(k)+op(28)
    def member(self,obj,k):
        return obj+self.p(k)+op(78)
    def set(self,obj,k,expr):
        return obj+self.p(k)+expr+op(79)
    def call(self,obj,k,*args):
        return b''.join(reversed(args))+self.p(len(args))+obj+self.p(k)+op(82)

def reg(i):
    return bytes([4,i])

def store(i):
    return op(135,bytes([i]))+op(23)

def iff(test,yes,no=b''):
    skip=op(153,pack('<h',len(no))) if no else b''
    return test+op(18)+op(157,short(len(yes+skip)))+yes+skip+no

def loop(test,body):
    back=-(len(test)+6+len(body)+5)
    return iff(test,body+op(153,pack('<h',back)))


def px(n):
    return int(round(n*20))

def nsign(*xs):
    return max(1,max(abs(i).bit_length()+1 for i in xs))

class Bits:
    def __init__(self):self.parts=[]
    def add(self,value,size):
        assert size>0 and -(1<<(size-1))<=value<1<<size
        self.parts.append(format(value&((1<<size)-1),'0'+str(size)+'b'))
        return self
    def coords(self,*nums):
        width=nsign(*nums)
        self.add(width,5)
        for v in nums:self.add(v,width)
        return self
    def data(self):
        val=''.join(self.parts)
        bits=(len(val)+7)//8
        return int(val.ljust(8*bits,'0'),2).to_bytes(bits,'big')

def rgba(v,a=255):
    return v.to_bytes(3,'big')+bytes([a])

def rect(wd,ht):
    return Bits().coords(0,px(wd),0,px(ht)).data()

def place(symbol,depth,x,y,name=''):
    matrix=Bits().add(0,2).coords(px(x),px(y)).data()
    return swf_tag(26,bytes([38 if name else 6])+short(depth)+short(symbol)+matrix+
                   (name.encode()+b'\0' if name else b''))

def edit(sid,width,height,size,color,align=0,font=93):
    # Use the same imported typefaces as the original chapter and menu controls.
    flags=bytes([0x0d,0x31])
    layout=bytes([align])+bytes(8)
    return swf_tag(37,short(sid)+rect(width,height)+flags+short(font)+short(px(size))+
                   rgba(color)+layout+b'\0')

def polygon(x,y,w,h,cut=0):
    return [(x,y),(x+w-cut,y),(x+w,y+cut),(x+w,y+h),(x+cut,y+h),(x,y+h-cut)] if cut else [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]

def plate(sid,wid,hei,polygons):
    colors=list(dict.fromkeys(c for c,pts in polygons))
    nb=len(colors).bit_length()
    data=bytes([len(colors)])+b''.join(b'\0'+c for c in colors)+bytes([0,nb<<4])
    b=Bits()
    for color,points in polygons:
        pts=[(px(x),px(y)) for x,y in points]
        b.add(5,6).coords(*pts[0]).add(colors.index(color)+1,nb)
        for (x,y),(nx,ny) in zip(pts,pts[1:]+pts[:1]):
            dx,dy=nx-x,ny-y
            k=max(2,nsign(dx,dy))
            assert k<=17 and (dx or dy)
            b.add(3,2).add(k-2,4).add(1,1).add(dx,k).add(dy,k)
    return swf_tag(32,short(sid)+rect(wid,hei)+data+b.add(0,6).data())

STOP=short(64)+short(0)
def sprite(sid,body):
    return swf_tag(39,short(sid)+short(1)+body+STOP)

def geometry():
    cyan=0x94ffff
    gold=0xffd05b
    pale=0xd7f8ff
    dim=0x99baca
    bg=plate(620,314,496,[
        (rgba(0x05131e,241),polygon(0,0,314,496,16)),
        (rgba(0x0d2f3e),polygon(1,2,311,63,14)),
        (rgba(cyan),polygon(0,0,128,3)),(rgba(0x3e7782),polygon(130,0,164,1)),
        (rgba(0x2a5263),polygon(17,368,280,1)),
        (rgba(cyan),polygon(286,493,28,3))])
    lead=plate(621,280,65,[(rgba(0x153844),polygon(0,0,280,65,8)),
            (rgba(gold),polygon(0,0,3,52)),(rgba(0x295666),polygon(51,11,1,43))])
    guest=plate(622,280,65,[(rgba(0x0e2534),polygon(0,0,280,65,8)),
            (rgba(0x4c879a),polygon(0,0,2,52)),(rgba(0x234454),polygon(51,11,1,43))])
    action=plate(623,280,51,[(rgba(0x103841),polygon(0,0,280,51,8)),
            (rgba(0x48aebf),polygon(8,50,272,1)),(rgba(cyan),polygon(0,0,3,40))])
    over=plate(624,280,51,[(rgba(0x328096),polygon(0,0,280,51,8))])
    fields=[(625,196,40,28,cyan),(626,72,29,20,pale,1),
            (627,39,33,22,gold,2),(628,39,33,21,dim,2),
            (629,210,29,20,pale),(630,210,23,14,gold),
            (631,210,23,14,dim),(632,260,32,21,cyan,2),
            (633,282,27,15,dim,2),(634,280,25,15,cyan,0)]
    objs=bg+lead+guest+action+over+b''.join(edit(*v) for v in fields)
    objs+=sprite(635,place(623,1,0,0)+place(624,2,0,0,'glow')+place(632,3,10,9,'caption'))
    objs+=sprite(638,place(622,1,0,0))
    body=place(620,1,0,0)+place(625,2,17,11,'heading')+place(626,3,221,17,'count')
    for i in range(4):
        y=78+72*i
        row=10+4*i
        body+=place(622 if i else 621,row,17,y)
        body+=place(628 if i else 627,row+1,24,y+17,'no'+str(i))
        body+=place(629,row+2,79,y+5,'who'+str(i))
        body+=place(631 if i else 630,row+3,79,y+34,'role'+str(i))
        body+=place(638,33+i,17,y,'slot'+str(i))
    body+=place(638,37,17,78,'launch')
    body+=place(635,38,17,7,'join')
    body+=place(634,29,17,374,'status')
    body+=place(635,30,17,405,'enter')
    body+=place(633,31,16,463,'hint')
    body+=place(634,32,-366,463,'version')
    objs+=sprite(636,body)
    return objs+swf_tag(56,short(1)+short(636)+b'fcRosterPanel\0')

def fn(body,registers=16):
    # AS2 method. r1 is the receiver, with arguments and super suppressed.
    header=b'\0'+short(0)+bytes([registers])+short(0x29)
    return op(142,header+short(len(body)))+body

def trace(a,phase):
    bridge=a.member(a.member(a.var('flash'),'external'),'ExternalInterface')
    return a.call(bridge,'call',a.p('Debug.Trace'),a.p('[FOCQA] '+phase))+op(23)

def chapter_dispatch(a):
    return a.call(a.var('fcRoster'),'selectChapter')+op(23)

def chapter_actions(m):
    # Redirect the unlocked itemClick only. Preserve the stock solo branch and
    # relocate the two forward branches that span the old fcPick call.
    a=Asm(m,89929)
    dispatch=chapter_dispatch(a)
    delta=len(dispatch)-27
    start=89932+h(m,89930)
    body=bytearray(m[start:100049])
    require(m[100049:100076].hex()=='960500070000000096020008e31c9608000066635069636b005217','chapter callback')
    for pos,dest in ((99939,100081),(100002,100076)):
        require(m[pos]==157 and pos+5+h(m,pos+3)==dest,'chapter branch')
        body[pos+3-start:pos+5-start]=short(dest-pos-5+delta)
    require(h(m,99743)==100108-99745,'launchMap length')
    body[99743-start:99745-start]=short(100108-99745+delta)
    return bytes(body)+dispatch+m[100076:100311]

def panel_code(m):
    # Reuse the loader's short pool in a new self-contained DoAction.
    a=Asm(m,89929)
    chapter_dispatch(a)  # allocate the same two constant slots as chapter_actions
    p=a.p
    get=a.member
    setv=a.set
    call=a.call
    r=lambda i:p(reg(i))
    eq=lambda x,y:x+y+op(102)
    ne=lambda x,y:eq(x,y)+op(18)
    add=lambda x,y:x+y+op(71)
    inc=lambda i:r(i)+op(80)+store(i)
    void=p(None)+op(62)
    reject=lambda test:iff(test+op(18),void)
    typed=lambda x,t:eq(x+op(68),p(t))
    valid=lambda x:typed(x,'string')+get(x,'length')+p(0)+op(103)+op(16)+get(x,'length')+p(128)+op(103)+op(18)+op(16)
    def choice(test,yes,no):return iff(test,yes,no)
    def loc(obj,ru,en):return choice(get(obj,'ru'),p(ru),p(en))
    def field(obj,key,val):return setv(get(obj,key),'text',val)
    def row(obj,key,n,val):return setv(obj+add(p(key),n)+op(78),'text',val)
    this=a.var('this')
    attached=get(this,'fcRoster')
    panel=r(1)
    chap=r(2)
    global_=a.var('_global')
    # Both the current menu and the click dispatch must carry the coop flag.
    guard=get(global_,'fcBrowse')
    transform=(setv(this,'_x',p(-188))+setv(this,'_y',p(69))+
               setv(this,'_xscale',p(65))+setv(this,'_yscale',p(65)))
    setup=(setv(panel,'_x',p(563))+setv(panel,'_y',p(-183))+
           setv(panel,'_xscale',p(154))+setv(panel,'_yscale',p(154))+
           setv(panel,'ru',eq(get(global_,'fcTitle'),p('КООПЕРАТИВ'))))
    setup+=trace(a,'panel')+field(panel,'version',p('FoC Party UI  DEV'))
    setup+=field(panel,'heading',loc(panel,'ОТРЯД','SQUAD'))
    setup+=field(panel,'hint',loc(panel,'Приглашения в лобби','Invites in the lobby'))
    for i in range(4):setup+=field(panel,'no'+str(i),p('0'+str(i+1)))
    button=get(panel,'enter')
    glow=lambda alpha:setv(get(r(1),'glow'),'_alpha',p(alpha))
    setup+=field(button,'caption',loc(panel,'ОТКРЫТЬ ЛОББИ','OPEN LOBBY'))
    setup+=setv(get(button,'glow'),'_alpha',p(0))
    setup+=setv(button,'onRollOver',fn(glow(88)))+setv(button,'onRollOut',fn(glow(0)))
    setup+=setv(button,'onReleaseOutside',get(button,'onRollOut'))
    # A party is independent of progress. Never request a locked chapter.
    # Only the existing authorized party route is used. It never calls StartChapter.
    now=op(52)
    par=get(r(1),'_parent')
    screen=get(par,'_parent')
    ix=get(get(r(2),'mapList_mc'),'selectedIndex')
    available=get(r(2),'mapAvailabilityArr')+r(4)+op(78)
    pick=get(r(2),'DLC_Data')+r(4)+op(78)+p('mapDataStoreRow')+op(78)
    ds=get(a.var('HmExternalInterface'),'DataStores')
    online=eq(call(ds,'ReadValue',p('<CurrentGame:GameTeamStatus>')),p('GTS_CampaignGame'))
    host=eq(call(ds,'ReadBoolValue',p('<CurrentGame:IsHost>')),p(True))
    caption=lambda obj,ru,en:field(get(obj,'enter'),'caption',loc(obj,ru,en))
    bridge=get(get(a.var('flash'),'external'),'ExternalInterface')
    checked=call(get(a.var('HmExternalInterface'),'Online'),'CheckCanPlayOnlineModes')
    retry=(setv(global_,'fcLastRequest',now)+setv(par,'retry',p(False))+trace(a,'campaign')+
           setv(global_,'fcCampaignTry',p(True))+
           call(bridge,'call',p('Online.OpenCampaignGameLobby'))+op(23)+void)
    # Mount the game's PC friends screen only after an explicit click. No send/join
    # calls here. The stock movie owns friend selection and its own close handler.
    root=a.var('_root')
    container=get(root,'fcFriendsHost')
    clip=get(r(1),'onlineFriendsMenu_mc')
    loader=get(r(1),'loader')
    owner=get(r(1),'owner')
    current=get(owner,'_parent')
    active=eq(get(global_,'fcBrowse'),p(True))+online+op(16)+host+op(16)
    offline=(eq(call(ds,'GetCollectionRowCount',p('<CurrentGame:Players>')),p(0))+
             call(ds,'ReadValue',p('<CurrentGame:GameTeamStatus>'))+op(18)+op(16))
    joining=get(r(1),'joining')
    mounted=guard+eq(container,r(1))+op(16)+eq(get(current,'fcRoster'),owner)+op(16)
    mount_ok=mounted+choice(joining,offline,active+eq(get(owner,'canInvite'),p(True))+op(16))+op(16)
    drop=(reject(eq(container,r(1)))+setv(owner,'nextPoll',p(0))+setv(owner,'friendError',add(now,p(5000)))+
          iff(get(r(1),'ready')+guard+op(16),call(get(root,'inputHandler'),'giveInput',current)+op(23))+
          setv(current,'_alpha',p(100))+trace(a,'friends_error')+
          call(r(1),'removeMovieClip')+op(23)+void)
    loaded=(iff(mount_ok+op(18),drop)+setv(clip,'parentMenu',current)+
            setv(clip,'hideContainer',owner)+setv(clip,'allowInvites',joining+op(18))+
            setv(r(1),'ready',p(True))+trace(a,'friends_ready')+setv(current,'_alpha',p(0)))
    watchdog=(iff(mounted+joining+op(16)+online+op(16),
                  setv(owner,'nextPoll',p(0))+setv(current,'_alpha',p(100))+
                  iff(get(r(1),'ready'),call(get(root,'inputHandler'),'giveInput',current)+op(23))+
                  trace(a,'campaign_seen')+call(r(1),'removeMovieClip')+op(23)+void)+
              iff(mount_ok+op(18),drop)+
              iff(get(r(1),'ready')+op(18)+now+get(r(1),'deadline')+op(103)+op(16),drop))
    # Recheck the roster synchronously. An occupied row cannot become an invitation
    # target between polls, and a guest cannot open a host-only picker.
    def disarm(obj):
        return setv(obj,'confirmUntil',p(0))+setv(obj,'confirmKeys',p(None))
    def picker(guest):
        return (reject(typed(container,'movieclip')+op(18))+
          reject(get(par,'friendsUntil')+now+op(103)+op(18))+
          iff(checked+op(18),setv(par,'deniedUntil',add(now,p(5000)))+
              setv(par,'nextPoll',p(0))+trace(a,'denied')+void)+reject(guard)+reject(offline if guest else active)+
          reject(typed(get(root,'inputHandler'),'object')+typed(get(root,'inputHandler'),'movieclip')+op(17))+
          setv(par,'deniedUntil',p(0))+setv(par,'friendError',p(0))+
          setv(par,'friendsUntil',add(now,p(2000)))+trace(a,'join_picker' if guest else 'friends_open')+
          call(root,'createEmptyMovieClip',p('fcFriendsHost'),call(root,'getNextHighestDepth'))+op(23)+
          container+store(6)+reject(typed(r(6),'movieclip'))+
          setv(r(6),'joining',p(guest))+
          setv(r(6),'owner',par)+setv(r(6),'deadline',add(now,p(8000)))+
          setv(r(6),'onLoadComplete',fn(loaded))+setv(r(6),'onLoadError',fn(drop))+
          setv(r(6),'onEnterFrame',fn(watchdog))+
          call(r(6),'createEmptyMovieClip',p('onlineFriendsMenu_mc'),p(1))+op(23)+
          setv(r(6),'loader',p(0,'MovieClipLoader')+op(64))+
          call(get(r(6),'loader'),'addListener',r(6))+op(23)+
          call(get(r(6),'loader'),'loadClip',p('../OnlineFriends/OnlineFriendsMenu.swf'),get(r(6),'onlineFriendsMenu_mc'))+op(23)+void)
    open_friends=(reject(active)+disarm(par)+reject(eq(get(par,'canInvite'),p(True)))+
          setv(par,'nextPoll',p(0))+call(par,'onEnterFrame')+op(23)+
          iff(get(par,'clickedSlot'),reject(get(get(par,'clickedSlot'),'_visible')))+
          reject(eq(get(par,'canInvite'),p(True)))+picker(False))
    join=get(panel,'join')
    setup+=field(join,'caption',loc(panel,'К ДРУГУ','JOIN FRIEND'))+setv(get(join,'glow'),'_alpha',p(0))
    for key in ('onRollOver','onRollOut','onReleaseOutside'):
        setup+=setv(join,key,get(button,key))
    setup+=setv(join,'onRelease',fn(glow(0)+reject(guard)+reject(get(r(1),'_visible'))+
          reject(offline)+reject(get(par,'until')+now+op(103)+op(18))+
          setv(par,'armedUntil',p(0))+picker(True)))
    click=(glow(0)+reject(eq(get(global_,'fcBrowse'),p(True)))+
          reject(typed(container,'movieclip')+op(18))+
          reject(eq(get(par,'allow'),p(True)))+
          reject(typed(get(global_,'fcPick'),'function'))+
          reject(online+op(18)+host+op(17))+
          trace(a,'click')+iff(online,open_friends)+
          reject(get(par,'canInvite')+op(18))+
          reject(get(par,'until')+now+op(103)+op(18))+
          screen+store(2)+reject(typed(r(2),'movieclip'))+
          setv(global_,'fcRow',p(None))+ix+store(4)+
          iff(typed(r(4),'number')+p(reg(4),-1)+op(103)+op(16)+
              p(reg(4),13)+op(72)+op(16)+p(reg(4),1)+op(63)+p(0)+op(102)+op(16),
              iff(eq(available,p('unlocked')),setv(global_,'fcRow',pick)))+
          setv(par,'until',add(now,p(8000)))+
          setv(par,'nextPoll',p(0))+
          caption(par,'ПОДКЛЮЧЕНИЕ','CONNECTING')+
          iff(get(par,'retry')+online+op(18)+op(16),iff(checked,retry))+
          call(global_,'fcPick')+op(23))
    setup+=setv(button,'onRelease',fn(click))
    setup+=setv(button,'onPress',fn(glow(40)))+setv(button,'useHandCursor',p(True))
    for i in range(4):
        slot=get(panel,'slot'+str(i))
        setup+=setv(slot,'_alpha',p(0))+setv(slot,'useHandCursor',p(True))
        setup+=setv(slot,'onRollOver',fn(setv(r(1),'_alpha',p(22))))
        setup+=setv(slot,'onRollOut',fn(setv(r(1),'_alpha',p(0))))
        setup+=setv(slot,'onReleaseOutside',get(slot,'onRollOut'))
        setup+=setv(slot,'onRelease',fn(setv(r(1),'_alpha',p(0))+
              reject(get(r(1),'_visible'))+trace(a,'slot')+setv(par,'clickedSlot',r(1))+
              call(get(par,'enter'),'onRelease')+op(23)+setv(par,'clickedSlot',p(None))))
    setup+=setv(panel,'until',p(0))+setv(panel,'friendsUntil',p(0))+setv(panel,'nextPoll',p(0))
    # Read only actual bindings also used by the stock PlayerList movie.
    ds=get(a.var('HmExternalInterface'),'DataStores')
    read=lambda kind,*xs:p(*reversed(xs),len(xs),reg(2),kind)+op(82)
    value=lambda key:read('ReadValue','<CurrentGame:'+key+'>')
    host=eq(read('ReadBoolValue','<CurrentGame:IsHost>'),p(True))
    campaign=eq(value('GameTeamStatus'),p('GTS_CampaignGame'))
    owners=read('ReadValue','<PlayerOwner:PlayerName>')
    tab='<CurrentGame:Players>'
    count=read('GetCollectionRowCount',tab)
    at=lambda key:read('ReadCollectionValue',tab,key,reg(5))
    flag=lambda key:read('ReadCollectionBoolValue',tab,key,reg(5))
    # Optional one-copy smoke test. Never fall back to a solo start from an
    # online action. Require two intentional clicks on the explicitly named row.
    own=get(panel,'slot0')
    picked=get(get(r(2),'mapList_mc'),'dataProvider')+r(4)+op(78)
    mapfile=get(picked,'mapfilename')
    same=eq(get(par,'armedChapter'),r(4))+eq(get(par,'armedFile'),mapfile)+op(16)
    arm=(setv(par,'armedChapter',r(4))+setv(par,'armedFile',mapfile)+
         setv(par,'armedUntil',add(now,p(6000)))+setv(par,'confirmAfter',add(now,p(900)))+
         field(par,'role0',loc(par,'ПОДТВЕРДИТЬ СОЛО','CONFIRM SOLO'))+trace(a,'selected')+void)
    solo=(reject(get(r(1),'_visible'))+reject(guard)+reject(offline)+
          reject(typed(container,'movieclip')+op(18))+
          reject(get(par,'until')+now+op(103)+op(18))+screen+store(2)+
          ix+store(4)+reject(typed(r(4),'number')+p(reg(4),-1)+op(103)+op(16)+
              p(reg(4),13)+op(72)+op(16)+p(reg(4),1)+op(63)+p(0)+op(102)+op(16))+
          reject(eq(available,p('unlocked')))+reject(valid(mapfile))+
          reject(eq(call(ds,'ReadCollectionValue',p('<TnMenuItems:Maps>'),p('MapFilename'),pick),mapfile))+
          iff(same+get(par,'armedUntil')+now+op(103)+op(16)+op(18),arm)+
          reject(get(par,'confirmAfter')+now+op(103)+op(18))+
          reject(typed(get(r(2),'initiateLoadCampaignWaitForLogin'),'function'))+
          setv(par,'armedUntil',p(0))+setv(par,'until',add(now,p(8000)))+
          setv(r(1),'_visible',p(False))+setv(r(2),'LaunchURL',mapfile)+
          trace(a,'solo_start')+call(r(2),'initiateLoadCampaignWaitForLogin')+op(23))
    setup+=setv(own,'onRelease',fn(solo))
    # MapId is a datastore value, not the list index or mapDataStoreRow.
    # Only an explicit validated launchMap event can send a host selection.
    def integer(x,low,high):
        return (typed(x,'number')+x+p(low-1)+op(103)+op(16)+
                x+p(high)+op(103)+op(18)+op(16)+x+p(1)+op(63)+p(0)+op(102)+op(16))
    def map_column(key,index):
        return call(ds,'ReadCollectionValue',p('<TnMenuItems:Maps>'),p(key),index)
    selected_id=call(ds,'ReadValue',p('<CurrentGame:SelectedMapID>'))
    pending_id=get(panel,'pendingId')
    clear_map=setv(panel,'pendingId',p(None))+setv(panel,'mapDeadline',p(0))
    def canonical(raw):
        return (typed(raw,'number')+typed(raw,'string')+op(17)+
                eq(add(p(''),raw),add(p(''),raw+op(74)))+op(16)+integer(raw+op(74),1,2147483647)+op(16))
    def game_flag(key):
        return call(ds,'ReadBoolValue',p('<CurrentGame:'+key+'>'))
    counting=game_flag('IsCountingDown')
    permission=game_flag('CanHostRequestGameStart')
    def busy(obj):
        return eq(counting,p(True))+get(obj,'startDeadline')+now+op(103)+op(17)
    request=(reject(guard)+reject(get(panel,'_visible'))+reject(busy(panel)+op(18))+disarm(panel)+
             reject(typed(container,'movieclip')+op(18))+
             iff(online+op(18),call(global_,'fcPick')+op(23)+void)+
             reject(active)+reject(get(panel,'rosterVerified'))+
             reject(get(panel,'mapDeadline')+now+op(103)+op(18))+
             get(panel,'_parent')+store(2)+ix+store(4)+reject(integer(r(4),0,12))+
             reject(eq(available,p('unlocked')))+reject(eq(get(global_,'fcRow'),pick))+
             reject(integer(pick,0,65535))+reject(valid(mapfile))+
             reject(eq(map_column('MapFilename',pick),mapfile))+
             map_column('MapId',pick)+store(5)+reject(canonical(r(5)))+
             r(5)+op(74)+store(6)+reject(checked)+reject(active)+
             reject(eq(get(panel,'verifiedOwner'),call(ds,'ReadValue',p('<PlayerOwner:PlayerName>'))))+
             reject(eq(map_column('MapId',pick),r(5)))+
             selected_id+store(7)+iff(canonical(r(7))+eq(r(7)+op(74),r(6))+op(16),trace(a,'map_current')+void)+
             reject(active)+
             setv(panel,'pendingId',r(6))+setv(panel,'mapDeadline',add(now,p(8000)))+
             setv(panel,'nextPoll',p(0))+trace(a,'map_request')+
             call(get(a.var('HmExternalInterface'),'Online'),'SetSelectedMapID',r(6))+op(23))
    setup+=setv(panel,'selectChapter',fn(request))+clear_map

    # Stock Lobby's startGame_mc requests a countdown. This is separate from
    # StartChapter: it must never fall back to solo or manufacture ready flags.
    launch=get(panel,'launch')
    def chain(*conditions):
        return conditions[0]+b''.join(x+op(16) for x in conditions[1:])
    def can_start():
        return chain(active,eq(permission,p(True)),eq(counting,p(False)),
                     typed(container,'movieclip')+op(18))
    def match_party(obj):
        current=get(obj,'partyKeys')
        saved=get(obj,'confirmKeys')
        return chain(eq(get(obj,'confirmMap'),get(obj,'seenId')),
                     eq(get(obj,'confirmOwner'),get(obj,'verifiedOwner')),
                     *(eq(current+p(j)+op(78),saved+p(j)+op(78)) for j in range(3)))
    ready=(reject(can_start())+reject(get(panel,'rosterVerified'))+
           reject(get(panel,'partyComplete'))+reject(typed(pending_id,'number')+op(18))+
           reject(typed(get(panel,'seenChapter'),'number'))+
           get(panel,'_parent')+store(2)+ix+store(4)+reject(integer(r(4),0,12))+
           reject(eq(r(4)+op(80),get(panel,'seenChapter')))+
           reject(eq(available,p('unlocked')))+reject(integer(pick,0,65535))+
           reject(valid(mapfile))+reject(eq(map_column('MapFilename',pick),mapfile))+
           map_column('MapId',pick)+store(5)+reject(canonical(r(5)))+
           reject(eq(r(5)+op(74),get(panel,'seenId')))+
           setv(launch,'_visible',p(True))+
           iff(chain(get(panel,'confirmUntil')+now+op(103),match_party(panel)),
               field(panel,'role0',loc(panel,'ПОДТВЕРДИТЬ СТАРТ','CONFIRM START')),
               disarm(panel)+field(panel,'role0',loc(panel,'СТАРТ ГРУППЫ','START PARTY'))))
    setup+=setv(panel,'checkStart',fn(ready))
    arm_group=(setv(par,'confirmKeys',get(par,'partyKeys'))+
               setv(par,'confirmMap',get(par,'seenId'))+
               setv(par,'confirmOwner',get(par,'verifiedOwner'))+
               setv(par,'confirmUntil',add(now,p(6000)))+
               setv(par,'startAfter',add(now,p(900)))+
               field(par,'role0',loc(par,'ПОДТВЕРДИТЬ СТАРТ','CONFIRM START'))+
               trace(a,'start_armed')+void)
    refresh=setv(par,'nextPoll',p(0))+call(par,'onEnterFrame')+op(23)
    start=(reject(get(r(1),'_visible'))+reject(guard)+refresh+
           reject(get(r(1),'_visible'))+
           iff(get(par,'confirmUntil')+now+op(103)+op(18),arm_group)+
           reject(get(par,'startAfter')+now+op(103)+op(18))+
           iff(checked+op(18),disarm(par)+trace(a,'denied')+void)+
           refresh+reject(get(r(1),'_visible'))+reject(match_party(par))+
           reject(get(par,'confirmUntil')+now+op(103))+reject(can_start())+
           disarm(par)+setv(par,'startDeadline',add(now,p(10000)))+
           setv(r(1),'_visible',p(False))+setv(par,'nextPoll',p(0))+
           trace(a,'start_request')+
           call(get(a.var('HmExternalInterface'),'Online'),'BeginLobbyExitCountdown')+op(23))
    setup+=setv(launch,'_alpha',p(0))+setv(launch,'_visible',p(False))
    for key in ('onRollOver','onRollOut','onReleaseOutside'):
        setup+=setv(launch,key,get(own,key))
    setup+=setv(launch,'onRelease',fn(start))+setv(panel,'startDeadline',p(0))+disarm(panel)
    # Observe the engine's value independently on each client. Never infer a
    # successful selection from the return value of SetSelectedMapID.
    txt=lambda name,ru,en:field(r(1),name,loc(r(1),ru,en))
    # Resolve the shared ID against this client's own chapter table. Multiple
    # chapters can use a single map; never guess a chapter in that case.
    chapter_row=get(get(panel,'_parent'),'DLC_Data')+r(4)+op(78)+p('mapDataStoreRow')+op(78)
    resolve=(setv(panel,'seenChapter',p(None))+p(0)+store(4)+p(0)+store(5)+
             loop(r(4)+p(13)+op(72),chapter_row+store(6)+
                  iff(integer(r(6),0,65535),map_column('MapId',r(6))+store(7)+
                      iff(canonical(r(7))+eq(r(7)+op(74),r(3))+op(16),inc(5)+r(4)+op(80)+store(8)))+inc(4))+
             iff(eq(r(5),p(1)),setv(panel,'seenChapter',r(8))))
    observed=(selected_id+store(3)+
              iff(canonical(r(3)),r(3)+op(74)+store(3),p(None)+store(3))+
              iff(ne(get(panel,'seenId'),r(3)),setv(panel,'seenId',r(3))+
                  setv(panel,'seenChapter',p(None))+iff(typed(r(3),'number'),trace(a,'map_seen')+resolve))+
              iff(typed(get(panel,'seenChapter'),'number'),
                  field(panel,'hint',add(loc(panel,'ГЛАВА ЛОББИ  ','LOBBY CHAPTER  '),get(panel,'seenChapter'))))+
              iff(typed(pending_id,'number'),
                  iff(get(panel,'mapDeadline')+now+op(103),
                      iff(eq(pending_id,r(3)),clear_map+trace(a,'map_ack'),txt('hint','ОЖИДАНИЕ КАРТЫ','WAITING FOR MAP')),
                      clear_map+trace(a,'map_timeout')+txt('hint','КАРТА НЕ ПОДТВЕРЖДЕНА','MAP NOT CONFIRMED'))))
    # Keep numerical IDs private. Only use an already available display alias.
    bridge=get(get(a.var('flash'),'external'),'ExternalInterface')
    alias=lambda name:call(bridge,'call',p('Online.SteamPersonaName'),name)
    cut=lambda name:call(name,'substr',p(0),p(15))
    defaults=(setv(r(1),'allow',p(True))+setv(get(r(1),'enter'),'_alpha',p(100))+field(r(1),'count',p('1 / 4'))+
              txt('who0','ВЫ','YOU')+txt('role0','ВЕДУЩИЙ','HOST')+
              txt('status','ЛОКАЛЬНАЯ ГРУППА','LOCAL GROUP')+
              p(1)+store(5)+loop(p(reg(5),4)+op(72),
               row(r(1),'who',r(5),loc(r(1),'СВОБОДНО','OPEN SLOT'))+
               row(r(1),'role',r(5),loc(r(1),'ДРУГ','FRIEND'))+inc(5)))
    hold=setv(r(1),'allow',p(False))+setv(get(r(1),'enter'),'_alpha',p(45))+txt('role0','УЧАСТНИК','PLAYER')+txt('status','ВЫБИРАЕТ ВЕДУЩИЙ','HOST SELECTS')
    # Keep connecting players separate. Placeholders never occupy a connected slot.
    # De-duplicate records by the roster key, never by the display alias.
    def unseen(array,count,body):
        return (p(0)+store(14)+p(False)+store(15)+
            loop(p(reg(14),reg(count))+op(72),iff(eq(p(reg(array),reg(14))+op(78),r(6)),p(True)+store(15))+inc(14))+
            iff(r(15)+op(18),body))
    def append(array,count):
        return unseen(array,count,p(reg(array),reg(count),reg(6))+op(79)+inc(count))
    collect=(at('PlayerName')+store(6)+iff(eq(flag('IsInviteFriendToPartyPRI'),p(False))+valid(r(6))+op(16),
             flag('IsConnecting')+store(10)+
             iff(eq(r(10),p(False)),iff(eq(r(6),r(3)),inc(7),append(9,8)))+
             iff(eq(r(10),p(True))+ne(r(6),r(3))+op(16),append(12,13)))+inc(5))
    display=(r(9)+r(5)+op(78)+store(6)+alias(r(6))+store(11)+
             row(r(1),'who',r(5)+op(80),choice(valid(r(11))+ne(r(11),r(6))+op(16),cut(r(11)),loc(r(1),'ИГРОК','PLAYER')))+
             row(r(1),'role',r(5)+op(80),loc(r(1),'В ГРУППЕ','IN PARTY'))+inc(5))
    pending=(p(reg(12),reg(5))+op(78)+store(6)+unseen(9,8,
             row(r(1),'who',r(10),loc(r(1),'ПОДКЛЮЧЕНИЕ','CONNECTING'))+
             row(r(1),'role',r(10),loc(r(1),'ОЖИДАНИЕ','WAITING'))+inc(10))+inc(5))
    last=get(global_,'fcLastRequest')
    elapsed=now+last+op(11)
    defaults+=caption(panel,'ОТКРЫТЬ ЛОББИ','OPEN LOBBY')+setv(panel,'retry',p(False))
    defaults+=txt('hint','Нажми на свободное место','Click any open slot')
    def slots(available):
        return b''.join(setv(get(panel,'slot'+str(i)),'_visible',available) for i in range(1,4))
    defaults+=slots(p(False))+setv(panel,'canInvite',p(False))+setv(own,'_visible',p(False))
    wait=txt('status','ОЖИДАНИЕ ЛОББИ','WAITING FOR LOBBY')+caption(panel,'ПОДКЛЮЧЕНИЕ','CONNECTING')
    failed=(txt('status','НЕТ ОТВЕТА ЛОББИ','LOBBY NOT CONFIRMED')+
            caption(panel,'ПОВТОРИТЬ','RETRY')+
            iff(get(global_,'fcCampaignTry'),txt('hint','Повторить вход в группу','Retry party login'),
                setv(panel,'retry',p(True))+txt('hint','Открыть лобби кампании','Try campaign lobby')))
    def transition(key):
        return iff(ne(get(panel,'phase'),p(key)),setv(panel,'phase',p(key))+trace(a,key))
    wait+=transition('waiting')+slots(p(False))
    failed+=transition('timeout')
    failed+=iff(offline+get(panel,'until')+now+op(103)+op(18)+op(16),
        setv(own,'_visible',p(True))+
        iff(get(panel,'armedUntil')+now+op(103),txt('role0','ПОДТВЕРДИТЬ СОЛО','CONFIRM SOLO'),
            txt('role0','ТЕСТ СОЛО','SOLO TEST')))
    picker_feedback=(iff(get(panel,'friendError')+now+op(103),txt('hint','Список друзей недоступен','Friends menu unavailable'))+
                     iff(get(panel,'deniedUntil')+now+op(103),txt('hint','Сеть недоступна','Online play unavailable')))
    feedback=setv(join,'_visible',offline+get(panel,'until')+now+op(103)+op(18)+op(16))+slots(p(True))+iff(typed(last,'number'),iff(elapsed+p(0)+op(72)+op(18),
        iff(elapsed+p(8000)+op(72),wait,failed)))
    feedback+=picker_feedback
    freeze=(slots(p(False))+setv(panel,'canInvite',p(False))+setv(panel,'allow',p(False))+
            disarm(panel)+setv(get(panel,'enter'),'_alpha',p(45)))
    countdown_role=choice(get(panel,'localHost'),p('host_countdown'),p('guest_countdown'))
    monitor=(iff(eq(counting,p(True)),freeze+setv(panel,'startDeadline',p(0))+
                 iff(ne(get(panel,'countdownRole'),countdown_role),
                     setv(panel,'countdownRole',countdown_role)+
                     iff(get(panel,'localHost'),trace(a,'host_countdown'),trace(a,'guest_countdown')))+
                 transition('countdown')+txt('status','ИДЁТ ОТСЧЁТ','COUNTDOWN')+
                 caption(panel,'ПОДГОТОВКА','STARTING')+void)+
             setv(panel,'countdownRole',p(None))+
             iff(get(panel,'startDeadline')+now+op(103),freeze+
                 txt('status','ОЖИДАНИЕ ОТСЧЁТА','WAITING FOR COUNTDOWN')+
                 caption(panel,'ЗАПРОС СТАРТА','START REQUESTED')+void)+
             iff(get(panel,'startDeadline')+p(0)+op(103),
                 setv(panel,'startDeadline',p(0))+trace(a,'start_timeout')+
                 txt('hint','НЕТ ОТВЕТА','NO COUNTDOWN RESPONSE')))
    poll=(reject(get(r(1),'nextPoll')+now+op(103)+op(18))+
          setv(r(1),'nextPoll',add(now,p(1200)))+
          # An early return on an incomplete roster must invalidate confirmation.
          setv(panel,'previousUntil',get(panel,'confirmUntil'))+setv(panel,'confirmUntil',p(0))+
          setv(launch,'_visible',p(False))+
          setv(join,'_visible',p(False))+
          defaults+setv(panel,'rosterVerified',p(False))+ds+store(2)+
          iff(campaign+op(18),disarm(panel)+setv(panel,'countdownRole',p(None))+setv(panel,'startDeadline',p(0))+clear_map+setv(panel,'seenId',p(None))+setv(panel,'seenChapter',p(None))+feedback+void)+
          txt('hint','Список игроков','Player list')+setv(panel,'localHost',host)+
          iff(get(panel,'localHost'),caption(panel,'ПРОВЕРКА','CHECKING ROSTER'),
              disarm(panel)+clear_map+caption(panel,'ВЕДУЩИЙ','HOST ONLY')+hold)+
          owners+store(3)+reject(valid(r(3)))+count+store(4)+
          reject(typed(r(4),'number')+p(reg(4),0)+op(103)+op(16)+p(reg(4),16)+op(103)+op(18)+op(16)
                 +p(reg(4),1)+op(63)+p(0)+op(102)+op(16))+
          p(0)+store(5)+p(0)+store(7)+p(0)+store(8)+p(0)+op(66)+store(9)+
          p(0)+op(66)+store(12)+p(0)+store(13)+
          loop(p(reg(5),reg(4))+op(72),collect)+
          reject(eq(r(7),p(1))+p(reg(8),4)+op(72)+op(16))+
          reject(campaign+eq(host,get(panel,'localHost'))+op(16)+eq(owners,r(3))+op(16)+eq(count,r(4))+op(16))+
          iff(get(panel,'localHost'),
              setv(panel,'partyKeys',r(9))+
              setv(panel,'partyComplete',chain(r(8)+p(0)+op(103),eq(r(13),p(0)),eq(r(4),r(8)+op(80))))+
              setv(panel,'rosterVerified',p(True))+setv(panel,'verifiedOwner',r(3))+
              txt('status','ЛОББИ КАМПАНИИ','CAMPAIGN LOBBY')+
              txt('hint','Выбор друга в меню игры','Select a friend in game')+
              caption(panel,'ДРУЗЬЯ','FRIENDS'))+
          field(r(1),'count',add(r(8)+op(80),p(' / 4')))+
          alias(r(3))+store(11)+iff(valid(r(11))+ne(r(11),r(3))+op(16),field(r(1),'who0',cut(r(11))))+
          p(0)+store(5)+loop(p(reg(5),reg(8))+op(72),display)+
          r(8)+op(80)+store(10)+p(0)+store(5)+
          loop(p(reg(5),reg(13))+op(72)+p(reg(10),4)+op(72)+op(16),pending)+
          observed+monitor+iff(get(panel,'localHost')+op(18),transition('guest')+void)+
          b''.join(setv(get(panel,'slot'+str(i)),'_visible',r(10)+p(i)+op(103)+op(18)) for i in range(1,4))+
          iff(r(10)+p(4)+op(72),setv(panel,'canInvite',p(True))+transition('host'),
              transition('full')+caption(panel,'ОТРЯД ПОЛОН','SQUAD FULL')+txt('hint','Нет свободных мест','No open slots'))+
          setv(panel,'confirmUntil',get(panel,'previousUntil'))+call(panel,'checkStart')+op(23)+
          picker_feedback)
    init=setup+setv(panel,'prepared',p(True))
    tick=(iff(guard+op(18),disarm(panel)+setv(panel,'_visible',p(False))+void)+
          iff(get(panel,'prepared')+op(18),init)+poll+
          iff(get(launch,'_visible')+op(18),disarm(panel)))
    mount=(setv(attached,'_visible',p(True))+setv(attached,'onEnterFrame',fn(tick))+
           call(attached,'onEnterFrame')+op(23))
    code=iff(guard,transform+iff(ne(attached,p(None)),mount),setv(attached,'_visible',p(False)))+op(0)
    return op(136,a.bytes())+code

def main_guard(m):
    # Mouse on a slot and keyboard confirmation of a chapter share one cooldown.
    # No stock branch spans the function header. Function-relative offsets stay put.
    require(m[116901:116919]==bytes.fromhex('8e0f00000100032a01006576656e74006400'),'coop callback')
    a=Asm(m,110517)
    g=a.var('_global')
    last=a.member(g,'fcLastRequest')
    ds=a.member(a.var('HmExternalInterface'),'DataStores')
    campaign=a.call(ds,'ReadValue',a.p('<CurrentGame:GameTeamStatus>'))+a.p('GTS_CampaignGame')+op(102)
    host=a.call(ds,'ReadBoolValue',a.p('<CurrentGame:IsHost>'))+a.p(True)+op(102)
    ret=a.p(None)+op(62)
    elapsed=op(52)+last+op(11)
    recent=(last+op(68)+a.p('number')+op(102)+elapsed+a.p(0)+op(72)+op(18)+op(16)+
            elapsed+a.p(8000)+op(72)+op(16))
    guard=(iff(recent,ret)+iff(campaign,ret)+
           a.set(g,'fcCampaignTry',a.p(False))+a.set(g,'fcLastRequest',op(52)))
    # Keep the original account and party calls, with branch-specific diagnostics.
    # 116957: If login; 116980: Jump end. The second online check is in openCoop.
    require(m[116957:116962]==bytes.fromhex('9d02001700') and
            m[116980:116985]==bytes.fromhex('9902002200'),'login branches')
    login=trace(a,'login')+m[116985:117019]
    ready=trace(a,'online')+m[116962:116980]
    body=guard+m[116919:116957]+op(157,short(len(ready)+5))+ready+op(153,short(len(login)))+login
    require(m[119235:119240]==bytes.fromhex('9d02001f00') and
            m[119266:119271]==bytes.fromhex('9902002200'),'party branches')
    party=trace(a,'party')+m[119240:119266]
    blocked=trace(a,'login')+m[119271:119305]
    second=m[119197:119235]+op(157,short(len(party)+5))+party+op(153,short(len(blocked)))+blocked
    for label in ('Campaign lobby','Лобби кампании'):
        if label.encode() in a.pool:a.pool[a.pool.index(label.encode())]+=b'  /  DEV'
    start=110520+h(m,110518)
    action=(op(136,a.bytes())+m[start:116917]+short(len(body))+body+
            m[117019:119195]+short(len(second))+second+m[119305:120596])
    return swf_tag(39,m[110507:110511]+swf_tag(12,action)+m[120596:124488]+place(637,36,-595,104,'fcBuild')+m[124488:124492])

def add_roster(m):
    require(digest(m)==MOVIE4 and u(m,4)==len(m),'wrong source menu')
    require(h(m,6532)==39*64+63 and h(m,6538)==72 and m[6702:6706]==STOP,'stock loader')
    require(h(m,124492)>>6==56 and u(m,124494)==14 and m[124502:124512]==b'menu_Main\0','symbol position')
    pc=panel_code(m)
    split=3+h(pc,1)
    require(m[100311:100313]==bytes([7,0]),'chapter stop')
    original=chapter_actions(m)
    action=pc[:split]+original+pc[split:-1]+m[100311:100313]
    chapter=swf_tag(39,m[87095:89923]+place(636,175,563,-183,'fcRoster')+swf_tag(12,action)+STOP)
    badge=edit(637,228,26,15,0x98ecfa).replace(bytes([13,49])+short(93),bytes([141,49])+short(93))
    badge=swf_tag(37,badge[6:]+b'FoC Party UI  DEV\0')
    result=(m[:87089]+geometry()+chapter+m[100331:110501]+badge+main_guard(m)+
            m[124492:])
    return result[:4]+w(len(result))+result[8:]

def build_panel(raw):
    require(digest(raw)==ACTIVE,'verify 0.4.0 before applying the roster')
    data=unpack(raw)
    pkg=Package(data)
    idx=pkg.one('FrontEnd_GFX')
    require(idx==317 and pkg.name(i32(data,pkg.offsets[idx]))=='SwfMovie','resource identity')
    props=pkg.props(idx)
    require(props['RawData']==[('ArrayProperty',200,224,389720)],'movie boundaries')
    obj=pkg.obj(idx)
    m=obj[228:389720]
    require(u(obj,224)==len(m) and u(obj,216)==len(m)+4,'raw size')
    fresh=add_roster(m)
    updated=obj[:216]+w(len(fresh)+4)+obj[220:224]+w(len(fresh))+fresh+obj[389720:]
    # Append only this self-contained export. There is no native tail or BulkData.
    post=data.copy()
    pos=pkg.offsets[idx]+32
    post[pos:pos+8]=pack('<II',len(updated),len(data))
    post.extend(updated)
    raw_new=repack(raw,data,post)
    copy=unpack(raw_new)
    require(copy==post,'invalid compression')
    out=Package(copy)
    require(out.obj(idx)==updated and len(out.props(idx))==len(props),'updated export')
    require(out.exports==pkg.exports and out.imports==pkg.imports,'object count')
    for j in range(1,pkg.exports+1):
        if j!=idx:require(pkg.obj(j)==out.obj(j),'untargeted export changed')
    require(data[:pos]==copy[:pos] and data[pos+8:]==copy[pos+8:len(data)],'old layout')
    return raw_new

if __name__=='__main__':
    raw=(BASE/FRONT).read_bytes()
    result=build_panel(raw)
    print('front',len(result),digest(result))
    print('logical',len(unpack(result)),digest(unpack(result)))
    print('movie',digest(Package(unpack(result)).obj(317)[228:][:u(Package(unpack(result)).obj(317),224)]))
    require(digest((BASE/FRONT).read_bytes())==ACTIVE,'installation changed')

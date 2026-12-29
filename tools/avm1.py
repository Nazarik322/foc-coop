"""AVM1 instructions and geometry used by the Co-op panel."""
from struct import pack, unpack_from

def ensure(cond, label):
    if not cond:
        raise ValueError(label)

def h(b,p):
    return unpack_from('<H', b, p)[0]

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
    # Both ActionIf and ActionJump use signed 16-bit offsets.
    ensure(len(no)<=32767 and len(yes)+(5 if no else 0)<=32767,'AVM1 branch exceeds its signed offset')
    skip=op(153,pack('<h',len(no))) if no else b''
    return test+op(18)+op(157,short(len(yes+skip)))+yes+skip+no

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

def fn(body,registers=16):
    # AS2 method. r1 is the receiver, with arguments and super suppressed.
    header=b'\0'+short(0)+bytes([registers])+short(0x29)
    return op(142,header+short(len(body)))+body

def chapter_dispatch(a):
    return a.call(a.var('fcRoster'),'selectChapter')+op(23)

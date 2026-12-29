"""Read FoC cooked mission export tables. No game content is copied or modified."""
from pathlib import Path
import collections,json,re,sys,zlib
from struct import unpack_from
MAGIC = bytes.fromhex("c1832a9e4e03b500")
BLOCK = 131072

def require(cond, msg):
    if not cond:
        raise ValueError(msg)

def u(b, pos):
    return unpack_from("<I", b, pos)[0]

def i32(b, pos):
    return unpack_from("<i", b, pos)[0]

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


def exports(f):
    v=bytearray()
    raw=f.read_bytes()
    v.extend(raw[:129])
    for _,start,size,chunk in chunks(raw):
        count=(size+131071)//131072
        pos=16+8*count
        for bi in range(count):
            length=u(chunk,16+bi*8)
            data=zlib.decompress(chunk[pos:pos+length])
            if len(data)!=u(chunk,20+bi*8):raise ValueError("block")
            v.extend(data)
            pos+=length
        if len(v)>=u(v,69):break
    names=[]
    i=u(v,49)
    for _ in range(u(v,45)):
        k=i32(v,i)
        if not 0<=k<=2048: raise ValueError("name size")
        names.append(v[i+4:i+4+k].decode('ascii','replace'))
        i+=12+k
    if i!=u(v,65):raise ValueError("names")
    a=u(v,57)
    entries=[]
    for j in range(u(v,53)):
        x=i32(v,a)
        entries.append((x,names[u(v,a+12)]))
        a+=45+(24+4*u(v,a+45) if v[a+44] else 0)
    if a!=u(v,69): raise ValueError("export length")
    return [names[u(v,u(v,65)+28*(-x-1)+20)] if x<0 else entries[x-1][1] for x,_ in entries if x]

def audit(root):
    counts=collections.defaultdict(collections.Counter)
    missed=[]
    for f in root.glob('L[0-9][0-9]*_m.xxx'):
        if '_LOC_' in f.name:continue
        try:items=exports(f)
        except Exception as e:
            missed.append((f.name,str(e)))
            continue
        key=f.name.split('_')[0]
        counts[key].update(i for i in items if re.search('Pickup|Ammo|GiveInventory|DestroyInventory|Checkpoint|Interact|TogglePlayerActions|ObjectiveMarker|ChangeCollision|Teleport|LevelStreaming|StreamIn|SeqEvent_LOS',i,re.I))
        counts[key]['packages']+=1
    return dict(counts=counts,missed=missed)

if __name__=='__main__':
    if len(sys.argv)!=2 or not Path(sys.argv[1]).is_dir():
        raise SystemExit("Pass a local directory of mission fixtures")
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))

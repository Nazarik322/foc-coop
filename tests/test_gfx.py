"""Compile the texture routines with synthetic objects. No game, DLL loading or network."""
from support import vcvars
from pathlib import Path
import subprocess
import sys
import tempfile

HARNESS = r'''
#include <winsock2.h>
#include <windows.h>
#include <cassert>
#include <cstring>
#include <cstdio>
struct TickObjs { int npc, ngame; };
struct TArr { BYTE** Data; int Num; };
struct SyncPeer { sockaddr_in addr; DWORD seen; };
static BYTE* objects[50000];
static TArr arr = {objects,50000};
static DWORD clockMs;
static char mapName[96] = "L01";
static int visits, packets, mapReads, worldReads, failures;
static volatile LONG g_syncGeneration;
static int g_guestLoadedEpoch=1, g_readyEpoch=1;
static bool blocked;
static bool StoryLoadBlocked(){return blocked;}
static void check(bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}}
static bool g_texSync = true, g_syncOn = true;
static SOCKET g_syncSock = 1;
static int g_syncNPeers = 1;
static SyncPeer g_syncPeers[8];
static CRITICAL_SECTION g_syncCs;
static bool tickAtLock;
static void takeLock(CRITICAL_SECTION* cs) {
    EnterCriticalSection(cs);
    if(tickAtLock){++clockMs;tickAtLock=false;}
}
#define EnterCriticalSection takeLock
static void Log(const char*, ...) {}
static bool g_netSpeed;
struct MirrorProp { int off; unsigned mask; bool done; DWORD retry; };
static bool MirrorPropFind(const char*,const char*,MirrorProp& p) {p.off=0x18;return true;}
static void ObjLabel(BYTE*,char* name,size_t n){strcpy_s(name,n,"driver");}
static void MapName(const TickObjs&, char* out, size_t n) { ++mapReads; strcpy_s(out,n,mapName); }
static unsigned ClassIdByName(const char* type) { return !strcmp(type,"Texture2D")?12:13; }
static bool IsObjFast(BYTE*) { ++visits; return true; }
static bool Rd(BYTE*,int) { return true; }
static TArr* GObj() { ++worldReads;return &arr; }
static bool ObjNameStr(BYTE*,char* name,size_t n,unsigned* num) {
    strcpy_s(name,n,"metal"); *num = 17; return true;
}
static bool legacySkippedTag, plainHeader;
static int o_sendto(SOCKET,const char* data,int n,int,const sockaddr*,int) {
    assert(n<=1000 && !strncmp(data,"FOCT1\n@map L02\n",15)); ++packets;
    // Exercise the 1.1.0 line parser on the actual host packet, including
    // the line immediately after the optional header.
    char copy[1100],name[96];unsigned number;
    memcpy(copy,data,n);copy[n]=0;
    char* q=copy+15;
    if(g_readyEpoch==123 && !strncmp(q,"@load=123\n",10)) {
        char* next=strchr(q,'\n');*next++=0;
        assert(sscanf_s(q,"%95s %u",name,(unsigned)sizeof(name),&number)!=2);
        legacySkippedTag=true;q=next;
    }
    if(!g_readyEpoch && !strncmp(q,"metal 17\n",9))plainHeader=true;
    char* end=strchr(q,'\n');assert(end);*end=0;
    assert(sscanf_s(q,"%95s %u",name,(unsigned)sizeof(name),&number)==2);
    assert(!strcmp(name,"metal") && number==17);
    return n;
}
#define GetTickCount() clockMs
// TEXTURE_CODE
void enqueue(const char* line) { TexSyncQueue(line,(int)strlen(line)); }
int main() {
    setvbuf(stdout,nullptr,_IONBF,0);
    InitializeCriticalSection(&g_syncCs);
    TickObjs guest = {1,0}, host = {2,1};
    alignas(4) BYTE texture[160] = {}, other[160] = {};
    *(unsigned*)(texture+0x14) = 12;
    for (auto& obj : objects) obj = other;
    for (int i=0;i<80;i++) enqueue("FOCT1\n@map L01\nmetal 17\n");
    assert(g_texCount==1);
    for (int i=0;i<10;i++) {
        visits=0; TickGfxSync(guest); assert(visits<=kTexScan); clockMs+=200;
    }
    assert(g_texPending==1 && !g_texCount && !g_texDropped);
    objects[49999]=texture;
    for (int i=0;i<12;i++) { TickGfxSync(guest); clockMs+=200; }
    assert(TexIsForced(texture) && !g_texPending);
    *(unsigned*)(texture+0x7c)=0;
    enqueue("FOCT1\n@map L01\nmetal 17\n");
    TickGfxSync(guest);
    enqueue("FOCT1\n@map L02\narriving 42\n");
    strcpy_s(mapName,"L02"); TickGfxSync(guest);
    assert(g_texPending==1 && TexFind("arriving",42,false,clockMs)>=0);
    clockMs+=31000;
    enqueue("FOCT1\n@map L01\nmetal 17\n");
    for (int i=0;i<12;i++) { TickGfxSync(guest); clockMs+=200; }
    assert(!TexIsForced(texture) && !g_texPending);
    enqueue("FOCT1\nabsent 8\n"); TickGfxSync(guest);
    assert(!g_texPending);
    enqueue("FOCT1\n@map L02\nabsent 8\n");TickGfxSync(guest);assert(g_texPending==1);
    clockMs+=31000;
    for (int i=0;i<12;i++) { TickGfxSync(guest); clockMs+=200; }
    assert(!g_texPending);
    mapReads=0;
    for(int i=0;i<120;++i) TickGfxSync(guest);
    printf("Idle guest, 120 ticks: %d map lookups\n",mapReads);
    check(!mapReads,"idle texture queue still reads the map");
    // Disconnect and reconnect on the same map, with one already parsed
    // request and a second packet waiting for the game thread.
    enqueue("FOCT1\n@map L02\nprevious 12\n");TickGfxSync(guest);
    enqueue("FOCT1\n@map L02\nmissed 13\n");
    ++g_syncGeneration;
    enqueue("FOCT1\n@map L02\nfresh 14\n");TickGfxSync(guest);
    check(g_texPending==1 && TexFind("fresh",14,false,clockMs)>=0,"reconnect retained old pending names or packets");
    enqueue("FOCT1\n@map L02\nold_epoch 15\n");
    ++g_guestLoadedEpoch;blocked=true;mapReads=visits=worldReads=0;
    TickGfxSync(guest);
    objects[0]=texture;
    enqueue("FOCT1\n@map L02\nmetal 17\n");
    for(int i=0;i<6;i++) {clockMs+=500;TickGfxSync(guest);}
    check(!TexIsForced(texture) && !visits && !mapReads && !worldReads,"guest touched world objects during a load barrier");
    blocked=false;TickGfxSync(guest);
    check(TexIsForced(texture) && !g_texPending,"reload discarded current data or kept previous epoch");
    *(unsigned*)(texture+0x7c)=0;
    enqueue("FOCT1\n@map L02\nmetal 17\n");clockMs+=31000;TickGfxSync(guest);
    check(!TexIsForced(texture) && !g_texPending,"packet became fresh after 31s waiting in the receive queue");
    enqueue("FOCT1\n@map L02\nmetal 17\n");clockMs+=31000;
    enqueue("FOCT1\n@map L02\nmetal 17\n");TickGfxSync(guest);
    check(TexIsForced(texture),"identical refresh inherited the old packet's expiry");
    *(unsigned*)(texture+0x7c)=0;
    // An identical refresh from a new connection must survive deduplication.
    enqueue("FOCT1\n@map L02\nmetal 17\n");++g_syncGeneration;
    enqueue("FOCT1\n@map L02\nmetal 17\n");clockMs+=500;TickGfxSync(guest);
    check(TexIsForced(texture),"deduplication discarded a current-generation packet");
    *(unsigned*)(texture+0x7c)=0;
    ++g_syncGeneration;blocked=true;TickGfxSync(guest);
    enqueue("FOCT1\n@map L02\nmetal 17\n");
    ++g_guestLoadedEpoch;TickGfxSync(guest);blocked=false;TickGfxSync(guest);
    check(TexIsForced(texture),"new socket packet lost while waiting for a delayed load epoch");
    enqueue("FOCT1\n@map L03\narriving 42\n");++g_guestLoadedEpoch;
    strcpy_s(mapName,"L03");TickGfxSync(guest);
    check(g_texPending==1 && TexFind("arriving",42,false,clockMs)>=0,"cross-map travel discarded the new map");
    strcpy_s(mapName,"L02");++g_syncGeneration;g_guestLoadedEpoch=122;
    *(unsigned*)(texture+0x7c)=0;
    enqueue("FOCT1\n@map L02\n@load=121\nmetal 17\n");TickGfxSync(guest);
    check(!TexIsForced(texture) && !g_texPending,"late same-map packet from old epoch applied");
    const char* invalid[]={"@","@loa","@load","@load ","@load=","@load=0","@load=+1","@load=-1","@load=001"," @load=8",
        "@load=122x","@load=122 0","@load=2147483648","@load=122\n@load=123","metal 17\n@load=122"};
    for (auto tag:invalid) {
        char msg[160];sprintf_s(msg,"FOCT1\n@map L02\n%s\nmetal 17\n",tag);enqueue(msg);
    }
    enqueue("FOCT1\n@map L02\n@load=122");
    check(!g_texCount,"malformed load tags entered the receive queue");
    *(unsigned*)(texture+0x7c)=0;
    for (int i=0;i<16;++i) {
        char msg[160];sprintf_s(msg,"FOCT1\n@map L02\n@load=123\nfuture %d\n",i);enqueue(msg);
    }
    enqueue("FOCT1\n@map L02\n@load=122\nmetal 17\n");clockMs+=500;TickGfxSync(guest);
    check(TexIsForced(texture) && !g_texPending && g_texCount==16,"early packets blocked current load");
    mapReads=0;
    for(int i=0;i<120;++i)TickGfxSync(guest);
    check(!mapReads && g_texCount==16,"idle future packets cycled through the queue");
    ++g_guestLoadedEpoch;TickGfxSync(guest);TickGfxSync(guest);
    check(!g_texCount && g_texPending==16 && TexFind("future",15,false,clockMs)>=0,"early packet lost on same-map release");
    *(unsigned*)(texture+0x7c)=0;
    enqueue("FOCT1\n@map L02\n@load=124\nmetal 17\n");TickGfxSync(guest);clockMs+=31000;
    ++g_guestLoadedEpoch;TickGfxSync(guest);
    check(!g_texPending && !g_texCount && !TexIsForced(texture),"expired future texture became current");
    enqueue("FOCT1\n@map L02\n@load=125\nmetal 17\n");++g_guestLoadedEpoch;TickGfxSync(guest);
    check(TexIsForced(texture),"packet queued immediately before release was discarded");
    // Parking shares the original receive limit and expires even if the
    // guest never advances. Exercise wrapped indices and an arriving refresh.
    *(unsigned*)(texture+0x7c)=0;
    for (int i=0;i<kTexQueue;++i){
        char msg[160];sprintf_s(msg,"FOCT1\n@map L02\n@load=2147483647\nfuture %d\n",i);enqueue(msg);
    }
    TickGfxSync(guest);check(g_texParked==kTexQueue,"future queue not bounded by the original ring");
    clockMs+=500;enqueue("FOCT1\n@map L02\n@load=125\nmetal 17\n");TickGfxSync(guest);
    check(TexIsForced(texture) && g_texParked==kTexQueue-1 && g_texCount==g_texParked,
          "full future queue blocked current packet");
    clockMs+=kTexLifetime;TickGfxSync(guest);
    check(!g_texParked && !g_texCount,"future queue did not expire while idle");
    // Taking a current packet out of the ring can move an earlier future
    // packet behind a more recent refresh of the same name.
    enqueue("FOCT1\n@map L02\n@load=126\nshared 7\n");TickGfxSync(guest);
    clockMs+=1200;DWORD refreshed=clockMs;
    enqueue("FOCT1\n@map L02\n@load=126\nshared 7\nother 2\n");
    enqueue("FOCT1\n@map L02\n@load=125\nmetal 17\n");TickGfxSync(guest);
    ++g_guestLoadedEpoch;TickGfxSync(guest);
    int shared=TexFind("shared",7,false,clockMs);
    check(shared>=0 && g_texWanted[shared].at==refreshed,"ring order shortened the last refresh's TTL");
    printf("Tagged FOCT1: 16 future packets parked, 120 idle ticks, full ring and expiry checked\n");
    g_readyEpoch=123;
    TexForce(texture);
    for (int i=0;i<1600;i++) objects[i]=texture;
    strcpy_s(mapName,"L02");blocked=true;worldReads=visits=0;g_syncPeers[0].seen=clockMs;
    TickGfxSync(host);
    check(!packets && !visits && !worldReads,"host scanned or sent while waiting for release");
    blocked=false;
    for (int i=0;i<10;i++) {
        int previous=packets; visits=0; g_syncPeers[0].seen=clockMs;
        if(!i){g_syncPeers[0].seen=clockMs+1;tickAtLock=true;}
        TickGfxSync(host);
        if(!i) check(packets>previous,"host ignored peer updated while acquiring the lock");
        assert(packets-previous<=kTexPackets && visits<=kTexScan);
        clockMs+=200;
    }
    assert(packets>5);
    for(int i=0;i<80;i++){g_syncPeers[0].seen=clockMs;TickGfxSync(host);clockMs+=200;}
    TexZoneChanged();int before=packets;
    for(int i=0;i<9;i++){g_syncPeers[0].seen=clockMs;TickGfxSync(host);clockMs+=200;}
    assert(packets>before);
    check(legacySkippedTag,"1.1.0 compatibility was not exercised on a tagged host packet");
    g_readyEpoch=0;g_syncPeers[0].seen=clockMs;TickGfxSync(host);
    check(plainHeader,"load=0 changed the legacy packet");
    // A replacement connection on the same map with the same player count
    // still needs its own rate pass after the 60 s initial scan window.
    g_texSync=false;g_netSpeed=true;arr.Num=1;objects[0]=other;
    *(unsigned*)(other+0x14)=13;
    int& rate=*(int*)(other+0x18);rate=12000;
    TickGfxSync(guest);assert(rate==kNetSpeed);
    clockMs+=61000;rate=18000;TickGfxSync(guest);
    assert(rate==18000);
    ++g_syncGeneration;blocked=true;TickGfxSync(guest);assert(rate==18000);
    blocked=false;TickGfxSync(guest);
    check(rate==kNetSpeed,"same-map reconnect missed its rate pass");
    worldReads=0;
    for(int i=0;i<120;++i) TickGfxSync(guest);
    check(!worldReads,"rate cooldown still touches the object array");
    clockMs+=61000;rate=18000;++g_guestLoadedEpoch;TickGfxSync(guest);
    check(rate==kNetSpeed,"same-map reload missed its rate pass");
    DeleteCriticalSection(&g_syncCs);
    if(failures)return 1;
    puts("PASS gfx: 1.1.0 parser, tagged and plain loads, reconnect, barriers, expiry, rates and budgets");
}
'''

if __name__ == '__main__':
    root = Path(sys.argv[1] if len(sys.argv)>1 else '.')
    source = (root/'src/proxy_dinput8/gfxsync.inc').read_text(encoding='utf8')
    vc = vcvars()
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'gfx.cpp').write_text(HARNESS.replace('// TEXTURE_CODE',source),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc gfx.cpp',shell=True,cwd=d,check=True)
        subprocess.run([Path(d)/'gfx.exe'],cwd=d,check=True,timeout=10)

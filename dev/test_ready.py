"""Build the real ready sender, parser and wait gate with local dummy controllers."""
from pathlib import Path
import subprocess, sys, tempfile

HARNESS = r'''
#include <winsock2.h>
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
static DWORD clockMs=10000, g_movieEnd=0;
#define GetTickCount() clockMs
static CRITICAL_SECTION g_syncCs;
static int expected=2, g_waitGuestSec=30;
static char level[96]="L01_Test";
static bool movie=false, spawned=true;
static BYTE objects[6][1024];
struct TickObjs { int npc,ngame,nuworld,nworld; BYTE *pc[3], *uworld[1], *world[1]; };
static TickObjs host={2,1,1,1,{objects[0],objects[1],objects[2]},{objects[3]},{objects[4]}};
static BYTE** pauser=(BYTE**)(objects[4]+0x394);
static BYTE* localPC=objects[0];
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool IsLocalPC(BYTE* p){return p==localPC;}
static BYTE* PawnOf(BYTE* p){return spawned?p:nullptr;}
static int PriPlayerId(BYTE* pc){return pc[0];}
static bool MoviePlaying(){return movie;}
static void Log(const char*,...){}
static int ExpectedStoryGuests(){return expected;}
static void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,level);}
struct Peer { sockaddr_in addr; DWORD seen; };
static Peer g_syncPeers[1];
static SOCKET g_syncSock=1;
static int g_syncNPeers=1;
static char packet[144];
static void o_sendto(SOCKET,const char* data,int n,int,const sockaddr*,int){
    assert(n>0 && n<144);memcpy(packet,data,n);packet[n]=0;
}
// PRODUCTION
static void report(int who, const char* map=level,int epoch=0){
    localPC=objects[who];
    g_syncPeers[0].seen=clockMs;
    packet[0]=0;
    SendReady(host,map,epoch?epoch:g_readyEpoch);
    assert(!strncmp(packet,"FOCR1\n",6));
    RecordReady(packet,(int)strlen(packet));
    localPC=objects[0];
    clockMs+=250;
}
static void step(bool paused){
    TickWaitGuest(host);
    assert((*pauser!=nullptr)==paused);
    assert((g_waitingGuest!=0)==paused);
}
int main(){
    InitializeCriticalSection(&g_syncCs);
    *(BYTE**)(objects[0]+0x1d4)=objects[5];
    objects[1][0]=11;objects[2][0]=22;
    step(true);
    for(int i=0;i<5;i++){report(1);step(true);} // still one controller short
    host.npc=3;
    RecordReady("FOCR1\n",6);
    report(2,"L02_Test");report(1);step(true);
    clockMs+=2100; report(2);step(true); // first guest stale
    report(1);step(true);clockMs+=500;step(false);
    int old=g_readyEpoch;
    host.uworld[0]=objects[5];step(true);
    assert(g_readyEpoch!=old);
    for(int i=0;i<2;++i){report(1,level,old);report(2,level,old);step(true);}
    spawned=false;
    for(int i=0;i<6;++i){report(1);report(2);step(true);}
    report(1);report(2);step(false); // every guest ready continuously for 3s
    strcpy_s(level,"L02_Test");spawned=true;step(true);
    objects[2][0]=11;report(1);report(2);step(true);clockMs+=600;step(true);
    objects[2][0]=22;report(1);report(2);step(true);
    movie=true;clockMs+=600;step(true);
    movie=false;step(true);clockMs+=500;step(false);
    strcpy_s(level,"L03_Test");step(true);
    clockMs+=30000;step(false);
    strcpy_s(level,"L04_Test");g_lobbyGuest=1;step(false);
    DeleteCriticalSection(&g_syncCs);
    puts("PASS readiness: multi-guest, map/reload, stale, pre-spawn, duplicate ID, movie, timeout, guest");
}
'''

def main(root):
    s=(root/'src/proxy_dinput8/sync.inc').read_text(encoding='utf8')
    code = '\n'.join(s[s.index(start):s.index(end,s.index(start))] for start,end in [
        ('struct GuestReady','static void TexSyncQueue'),
        ('static void SendReady','// ---------------------------------------------------------------- Escalation:'),
        ('static volatile LONG g_waitingGuest','// ---------------------------------------------------------------- calling script')])
    vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'ready.cpp').write_text(HARNESS.replace('// PRODUCTION',code),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc ready.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'ready.exe'],cwd=d,check=True,timeout=10)

if __name__=='__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())

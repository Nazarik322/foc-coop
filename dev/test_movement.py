"""Compile the production movement rules with dummy actors. Never load the game."""
from pathlib import Path
import subprocess, sys, tempfile

HARNESS = r'''
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <limits>
#include "movement.h"
struct TickObjs { int npc,ngame; BYTE *pc[2],*game[1]; };
static BYTE objects[4][1024];
static TickObjs g_to={2,1,{objects[0],objects[1]},{objects[0]}};
static DWORD clockMs=10000;
#define GetTickCount() clockMs
static bool g_gpCsInit=false, g_rescue=true, g_tpSync=true, g_reconcile=true, blocked=true;
struct Focus {bool busy;bool focused(DWORD){return busy;}} storyActivity;
static bool g_waitingGuest=false,g_loadFailed=false,g_streamGuard=true;
static bool PawnDowned(BYTE* p){return p[8]!=0;}
static int corrections=0, moves=0;
static CRITICAL_SECTION g_gpCs;
struct GuestPos { int pid; float p[3]; char st[48]; int cine; DWORD at; };
static GuestPos g_gp[8];
static bool Rd(BYTE* p,int){return p!=nullptr;}
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool IsLocalPC(BYTE* p){return p==objects[0];}
static BYTE* PawnOf(BYTE* p){return objects[IsLocalPC(p)?2:3];}
static int PriPlayerId(BYTE* p){return IsLocalPC(p)?1:2;}
static float* LocOf(BYTE* p){return (float*)(p+0xe4);}
static bool InList(BYTE* p,BYTE* const* list,int n){while(n--)if(list[n]==p)return true;return false;}
static void Log(const char*,...){}
static bool SceneScripted(BYTE* p){return p[0x360]!=0;}
static bool TpNativeSetLocation(BYTE* p,float* dest){
    ++moves;
    if(blocked)return false;
    memcpy(LocOf(p),dest,12);return true;
}
// PRODUCTION
static void SceneClientMove(BYTE*,BYTE* p){
    ++corrections;
    TpFind(p)->trail.resetAfterMove(clockMs);
    TpFind(p)->drift={};
}
int main(){
    InitializeCriticalSection(&g_gpCs);g_gpCsInit=true;
    BYTE* host=objects[2]; BYTE* guest=objects[3];
    auto h=LocOf(host), g=LocOf(guest);
    h[2]=g[2]=-64000;
    g_gp[0].pid=2;
    for(int i=0;i<50;++i){
        clockMs+=200;h[0]+=60;g[2]-=150;g_gp[0].pid=2;g_gp[0].at=clockMs;memcpy(g_gp[0].p,g,12);
        TpSample(g_to);TickRescue(g_to);
    }
    assert(moves>0 && corrections==0 && g[2]==-71500);
    assert(*(float*)(guest+0x134)==0);
    blocked=false;
    // Reproduce the long fall with desync=-1: no more position reports.
    g_gp[0].at=0;
    // Stop injecting falls as soon as the engine accepts a landing.
    for(int i=0;i<5 && corrections==0;++i){
        clockMs+=200;h[0]+=60;g[2]-=150;
        TpSample(g_to);TickRescue(g_to);
    }
    assert(corrections==1 && fabs(g[2]-h[2])<100);
    assert(!TpGuestNear(host,guest,nullptr,"cooldown"));
    for(int i=0;i<35;++i){clockMs+=200;TpSample(g_to);}
    g_gp[0].at=clockMs;g_gp[0].pid=3;
    GuestPos report;
    assert(!TpGuestReport(guest,&report));
    g_gp[0].pid=2;
    assert(TpGuestReport(guest,&report));
    int before=moves;
    for(int i=0;i<15;++i){clockMs+=200;TpSample(g_to);TickReconcile(g_to);}
    assert(corrections==1);
    for(int i=0;i<14;++i){
        clockMs+=200;g_gp[0].at=clockMs;TpSample(g_to);TickReconcile(g_to);
    }
    assert(corrections==2 && moves==before && g[2]<-63000);
    for(int i=0;i<40;++i){clockMs+=200;h[0]+=60;TpSample(g_to);}
    assert(!TpGuestNear(host,guest,nullptr,"stale"));
    assert(!TpGuestNear(host,guest,nullptr,"rescue"));
    g_gp[0].at=clockMs;memcpy(g_gp[0].p,g,12);
    g_gp[0].cine=1;assert(!TpGuestNear(host,guest,nullptr,"movie"));g_gp[0].cine=0;
    guest[8]=1;assert(!TpGuestNear(host,guest,nullptr,"downed"));guest[8]=0;
    storyActivity.busy=true;assert(!TpGuestNear(host,guest,nullptr,"rally"));storyActivity.busy=false;
    assert(TpGuestNear(host,guest,nullptr,"trail"));
    assert(h[0]-g[0]==360 && g[2]==h[2]+20);
    clockMs+=7000;TpSample(g_to);
    assert(!TpStable(host));
    for(int i=0;i<8;++i){clockMs+=200;h[2]-=120;TpSample(g_to);}
    assert(!TpGuestNear(host,guest,nullptr,"falling"));
    h[2]=std::numeric_limits<float>::quiet_NaN();
    assert(!Movement::Valid(h));
    g_to.ngame=0;TpSample(g_to);assert(!TpFind(guest));
    // Guest is the activator. Host waits until the guest's position is fresh.
    g_to.ngame=1;h[0]=0;g[0]=800;h[2]=g[2]=100;
    for(int i=0;i<12;i++){clockMs+=200;g[0]+=60;TpSample(g_to);}
    TpPrefer(g_to.pc[1]);TpStreamGuard("interaction");TpStreamGuard("SeqAct_ChangeCollision");
    for(int i=0;i<4;i++){clockMs+=200;TpSample(g_to);}
    TickRally(g_to);assert(h[0]==0 && g[0]==1520);
    clockMs+=400;TpSample(g_to);
    g_gp[0].pid=2;g_gp[0].at=clockMs;memcpy(g_gp[0].p,g,12);
    TickRally(g_to);assert(h[0]==0 && g[0]==1520); // all trail points precede the collision
    auto step=[&](bool fresh=true) {
        clockMs+=200;TpSample(g_to);
        if(fresh){g_gp[0].pid=2;g_gp[0].at=clockMs;memcpy(g_gp[0].p,g,12);}
    };
    auto door=[&](int actor,bool trigger,bool panel) {
        g_to.ngame=0;TpSample(g_to);g_to.ngame=1;
        float* lead=actor?g:h;float* tail=actor?h:g;
        lead[0]=200;tail[0]=0;
        for(int i=0;i<8;i++)step();
        if(panel){TpPrefer(g_to.pc[actor]);TpStreamGuard("interaction");}
        TpStreamGuard(trigger?"SeqAct_ChangeCollision":"SeqAct_SetActiveCheckpoint");
        for(int i=0;i<10;i++){lead[0]+=90;step();}
    };
    before=moves;
    door(1,false,true);TickRally(g_to);assert(moves==before);
    door(1,true,false);TickRally(g_to);assert(moves==before);
    door(1,true,true);
    g_gp[0].at-=500;TickRally(g_to);assert(moves==before);
    step();step();g_gp[0].p[0]-=240;TickRally(g_to);assert(moves==before);
    step();step();h[0]=130;TickRally(g_to);assert(moves==before);
    door(1,true,true);TickRally(g_to);assert(h[0]>=500 && g[0]==1100 && moves==before+1);
    door(0,true,true);TickRally(g_to);assert(g[0]>=500 && h[0]==1100 && moves==before+2);
    door(0,true,true);guest[8]=1;TickRally(g_to);guest[8]=0;assert(moves==before+2);
    door(1,true,true);g_waitingGuest=true;TickRally(g_to);g_waitingGuest=false;assert(moves==before+2);
    door(1,true,true);TpStreamGuard("SeqAct_Teleport");TickRally(g_to);assert(moves==before+2);
    door(1,true,true);clockMs+=800;step();for(int i=0;i<8;i++)step();
    assert(!doorAnchor);TickRally(g_to);assert(moves==before+2);
    door(1,true,true);for(int i=0;i<52;i++)step();
    assert(TpLeaderActive(g_to,clockMs));TickRally(g_to);assert(moves==before+2);
    DeleteCriticalSection(&g_gpCs);
    puts("PASS movement: refused landing, deep fall, cooldown, PID, stale reports, correction, trail, travel, host/guest doors");
}
'''

def main(root):
    source=root/'src/proxy_dinput8'
    tp=(source/'tp.inc').read_text(encoding='utf8')
    tick=(source/'gametick.inc').read_text(encoding='utf8')
    parts=[tp[tp.index('static int g_tpVelOff'):tp.index('static bool TpNativeSetLocation')],
           tp[tp.index('static float TpDist'):tp.index('static float TpGuestDesync')],
           tp[tp.index('static BYTE* TpHostPawn'):tp.index('static void TpGuestCommand')],
           tp[tp.index('static void TickRally'):tp.index('static void TickLeash')],
           tp[tp.index('static void TpStreamGuard'):],
           tp[tp.index('static void TickReconcile'):tp.index('// streamguard (ini')],
           tick[tick.index('static const int kRescueFallSec'):tick.index('static bool TpGuestNear')],
           tick[tick.index('static void TickRescue'):tick.index('// ---------------------------------------------------------------- spawn helper')]]
    vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'movement.cpp').write_text(HARNESS.replace('// PRODUCTION','\n'.join(parts)),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{source}" movement.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'movement.exe'],cwd=d,check=True,timeout=10)

if __name__=='__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())

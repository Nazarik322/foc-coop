"""Compile the production movement rules with dummy actors. Never load the game."""
from support import vcvars
from pathlib import Path
import subprocess, sys, tempfile

HARNESS = r'''
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <limits>
static unsigned pointReads;
#include "movement.h"
struct TickObjs { int npc,ngame; BYTE *pc[4],*game[2]; };
static BYTE objects[8][1024];
static TickObjs g_to={2,1,{objects[0],objects[1]},{objects[0]}};
static DWORD clockMs=10000;
#define GetTickCount() clockMs
static bool g_gpCsInit=false, g_rescue=true, g_tpSync=true, g_reconcile=true, blocked=true;
struct Focus {bool busy;bool focused(DWORD){return busy;}} storyActivity;
static bool g_waitingGuest=false,g_loadFailed=false,g_streamGuard=true;
static bool StoryLoadBlocked(){return g_waitingGuest || g_loadFailed;}
static bool g_tpFollow=true,g_leash=true;
static int g_readyEpoch=1;
static LONG g_syncGeneration=1;
static bool PawnDowned(BYTE* p){return p[8]!=0;}
static int corrections=0, moves=0;
static CRITICAL_SECTION g_gpCs;
static bool tickAtLock;
static void takeLock(CRITICAL_SECTION* cs) {
    EnterCriticalSection(cs);
    if(tickAtLock){++clockMs;tickAtLock=false;}
}
#define EnterCriticalSection takeLock
struct GuestPos { int pid; float p[3]; char st[48]; int cine; DWORD at; };
static GuestPos g_gp[8];
static bool Rd(BYTE* p,int){return p!=nullptr;}
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool overlap,secondLocal,missingId;
static bool IsLocalPC(BYTE* p){return p==objects[0] || (secondLocal && p==objects[4]);}
static BYTE* PawnOf(BYTE* p){return p==objects[4]?objects[overlap?3:5]:p==objects[6]?objects[7]:objects[IsLocalPC(p)?2:3];}
static bool PawnAlive(BYTE* p){return !p[1] && !PawnDowned(PawnOf(p));}
static int pidReads;
static int PriPlayerId(BYTE* p){++pidReads;return missingId && p==objects[1]?-1:p==objects[4]?3:p==objects[6]?4:IsLocalPC(p)?1:2;}
static float* LocOf(BYTE* p){return (float*)(p+0xe4);}
static bool InList(BYTE* p,BYTE* const* list,int n){while(n--)if(list[n]==p)return true;return false;}
static void Log(const char*,...){}
static int scriptReads;
static bool SceneScripted(BYTE* p){++scriptReads;return p[0x360]!=0;}
static bool replaceOnMove,partialMove,loadOnMove,reconnectOnMove;
static bool TpNativeSetLocation(BYTE* p,float* dest){
    ++moves;
    if(loadOnMove){g_waitingGuest=true;return false;}
    if(reconnectOnMove)++g_syncGeneration;
    if(partialMove){LocOf(p)[0]+=25;return false;}
    if(blocked)return false;
    if(replaceOnMove)++p[0x18];
    memcpy(LocOf(p),dest,12);return true;
}
// PRODUCTION
static void SceneClientMove(BYTE*,BYTE* p){
    ++corrections;
    TpFind(p)->afterMove(clockMs);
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
    g_gp[0].at=clockMs+1;tickAtLock=true;
    if(!TpGuestReport(guest,&report)){puts("FAIL: fresh position arrived while acquiring the lock");return 1;}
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
    // A real interaction sets a 4 s focus lock. A stopped leader must
    // retain the post-door route while the input lock is active.
    before=moves;
    door(1,true,true);storyActivity.busy=true;
    for(int i=0;i<17;i++){step();TickRally(g_to);}
    assert(moves==before);
    storyActivity.busy=false;step();step();TickRally(g_to);
    assert(moves==before+1 && h[0]>=500 && g[0]==1100);
    // Kismet's table order is not always activation order.
    door(0,false,false);
    TpStreamGuard("SeqAct_ChangeCollision");TpPrefer(g_to.pc[0]);TpStreamGuard("interaction");
    h[0]=1100;g[0]=900;
    for(int i=0;i<10;i++){h[0]+=90;step();}
    TickRally(g_to);assert(moves==before+2 && g[0]>=1400);
    // Cut off old routes at physical changes and map reload, even if a
    // checkpoint reuses the same game and controller object addresses.
    door(0,true,true);before=moves;
    TpStreamGuard("SeqAct_FlushLevelStreaming");
    for(int i=0;i<8;i++)step();
    assert(!TpGuestNear(host,guest,nullptr,"rally") && moves==before);
    door(1,true,true);++g_readyEpoch;step(false);
    assert(!rallyPending && !TpGuestReport(guest,&report) && !TpStable(host));
    for(int i=0;i<8;i++)step();TickRally(g_to);assert(moves==before);
    // No stale client correction while the barrier is active, timed out,
    // or the guest is unable to stand.
    int repaired=corrections;
    for(int stage=0;stage<3;stage++){
        g_waitingGuest=stage==0;g_loadFailed=stage==1;guest[8]=stage==2;
        for(int i=0;i<16;i++){step();g_gp[0].p[0]-=4000;TickReconcile(g_to);}
        assert(corrections==repaired);
    }
    guest[8]=0;
    // A checkpoint is not a reason to interrupt active exploration. Wait
    // for a stationary straggler while the leader's last route is still good.
    door(0,false,false);before=moves;
    for(int i=0;i<12;i++){h[0]+=90;g[0]-=80;step();TickRally(g_to);}
    assert(moves==before);
    for(int i=0;i<13;i++){step();TickRally(g_to);}
    assert(moves==before+1 && TpDist(h,g)<1100);
    before=moves;
    // Rescue when the other player stops moving for longer than 2.4 s.
    door(0,false,false);
    for(int i=0;i<22;i++){g[2]-=150;step();TickRescue(g_to);if(moves>before)break;}
    assert(moves==before+1 && fabs(g[2]-h[2])<100);
    TpTrack* saved=TpFind(guest);assert(saved->trail.cooling(clockMs));
    g_to.pc[0]=objects[1];g_to.pc[1]=objects[0];step();
    assert(TpFind(guest)->trail.cooling(clockMs));
    g_to.pc[0]=objects[0];g_to.pc[1]=objects[1];step();
    // A host rescue must not trigger follow and pull other players back.
    door(1,false,false);rallyPending=false;
    TickTpFollow(g_to);h[0]=-5000;SceneClientMove(objects[0],host);
    TickTpFollow(g_to);assert(!rallyPending);
    // Discard the held route once it gets old, or if both players fall.
    door(0,false,false);before=moves;
    for(int i=0;i<55;i++)step();
    g[2]-=6000;step();
    assert(!TpGuestNear(host,guest,nullptr,"rescue"));
    for(int i=0;i<20;i++){g[2]-=500;h[2]-=500;step();TickRescue(g_to);}
    assert(moves==before);
    // Third and fourth players: the highest anchor never moved, so its
    // trail has no eligible destination. Two rescued players may not overlap.
    g_to.ngame=0;TpSample(g_to);
    g_to.ngame=1;g_to.npc=3;g_to.pc[2]=objects[4];
    h[0]=10000;h[2]=800;g[0]=0;g[2]=200;
    float* third=LocOf(objects[5]);float* fourth=LocOf(objects[7]);
    third[2]=fourth[2]=-5500;
    for(int i=0;i<18;i++) {g[0]+=90;step();}
    before=moves;
    assert(TpGuestNear(host,objects[5],nullptr,"rescue"));
    assert(g[0]-third[0]==360 && third[2]==220);
    g_to.npc=4;g_to.pc[3]=objects[4];g_to.pc[2]=objects[1];g_to.pc[1]=objects[0];g_to.pc[0]=objects[6];
    step();
    assert(TpFind(objects[5])->trail.cooling(clockMs));
    assert(TpGuestNear(host,objects[7],nullptr,"rescue"));
    assert(fourth[2]==220 && TpDist(third,fourth)>=265 && moves==before+2);
    g_to.npc=2;g_to.pc[0]=objects[0];g_to.pc[1]=objects[1];
    for(int vertical=0;vertical<2;++vertical){
        h[2]=1000;g[2]=vertical?100:1000;
        door(0,false,false);before=moves;
        g[0]=vertical?-900:-3900;
        for(int i=0;i<10;++i){h[0]+=90;g[0]+=90;step();}
        TickRally(g_to);assert(moves==before);
        for(int i=0;i<10;++i){step();TickRally(g_to);}
        assert(moves==before+1);
    }
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    // Streaming a second GameInfo may change table order without travel.
    h[2]=g[2]=0;door(1,true,true);
    g_to.ngame=2;g_to.game[0]=objects[4];g_to.game[1]=objects[0];step(false);
    check(TpStable(host) && TpLeaderActive(g_to,clockMs) && doorAnchor==guest,
          "reordering GameInfo lost the crossing and the activator");
    g_to.ngame=1;g_to.game[0]=objects[0];
    door(1,true,true);
    ++guest[0x18];step(false);
    check(!TpStable(guest) && !TpLeaderActive(g_to,clockMs) && !doorAnchor,
          "replacement pawn inherited route or activator");
    check(!TpGuestReport(guest,&report),"replacement pawn inherited previous position report");
    door(0,true,true);++objects[0][4];step(false);
    check(!TpStable(guest) && !rallyPending && !TpGuestReport(guest,&report),
          "replacement game retained previous rally and guest state");
    door(0,true,true);
    clockMs+=20;h[0]+=3000;TpSample(g_to);
    check(!TpStable(host) && !doorAnchor,"sub-100ms teleport retained an unsafe route");
    door(0,true,true);repaired=corrections;replaceOnMove=true;
    bool relocated=TpGuestNear(host,guest,nullptr,"rally");
    replaceOnMove=false;
    check(!relocated && corrections==repaired,"client correction sent to a replacement pawn");
    door(0,true,true);++g_syncGeneration;step(false);
    check(!TpStable(host) && !rallyPending && !TpGuestReport(guest,&report),
          "same-load reconnect kept a prior route");
    door(0,false,false);rallyPending=false;
    TickTpFollow(g_to);++host[0x18];h[0]+=3000;step();TickTpFollow(g_to);
    check(!rallyPending,"new host identity interpreted as teleport");
    door(0,false,false);before=moves;partialMove=true;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before+1 &&
          TpFind(guest)->trail.cooling(clockMs),"retried after partial engine movement");
    partialMove=false;
    door(0,false,false);before=moves;loadOnMove=true;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before+1,
          "retried a landing after a load started inside the move");
    loadOnMove=g_waitingGuest=false;
    door(0,false,false);before=moves;repaired=corrections;reconnectOnMove=true;
    *(float*)(guest+g_tpVelOff)=17.f;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before+1 &&
          corrections==repaired && *(float*)(guest+g_tpVelOff)==17.f,
          "velocity or correction crossed a reconnect inside a move");
    reconnectOnMove=false;
    h[2]=g[2]=0;door(0,false,false);before=moves;TickRescue(g_to);
    for(int k=0;k<10;++k){g[2]-=150;step();TickRescue(g_to);}
    TpStreamGuard("SeqAct_Teleport");
    for(int k=0;k<5;++k){g[2]-=150;h[0]+=90;step();TickRescue(g_to);}
    check(moves==before,"fall timer carried across scripted teleport");
    h[2]=g[2]=0;door(0,false,false);rallyPending=false;g[0]=-5000;before=moves;
    for(int k=0;k<56;++k){
        g_to.pc[0]=objects[k%2];g_to.pc[1]=objects[1-k%2];
        h[0]+=50;step();TickLeash(g_to);
    }
    check(moves==before+1,"controller reorder kept resetting leash");
    g_to.pc[0]=objects[0];g_to.pc[1]=objects[1];
    door(0,false,false);rallyPending=false;g[0]=-5000;before=moves;
    for(int k=0;k<50;++k){h[0]+=50;step();TickLeash(g_to);}
    ++guest[0x18];h[0]+=50;step();TickLeash(g_to);
    check(moves==before,"replacement guest inherited a stationary leash timer");
    door(0,false,false);pidReads=0;
    for(int k=0;k<40;++k)assert(TpStable(host));
    printf("MEASURE: repeated route stability %d PlayerID lookups\n",pidReads);
    check(pidReads==0,"read PlayerID repeatedly during stable-route check");
    // A report can arrive while a caller is acquiring the position lock.
    // Its timestamp must be compared to the clock after the read.
    door(0,false,false);g_gp[0].at=clockMs+1;tickAtLock=true;
    check(TpTravelReady(TpFind(guest),clockMs),"travel rejected a just-arrived report");
    g_gp[0].at=clockMs+1;tickAtLock=true;
    check(TpCloseReady(TpFind(guest),clockMs),"door rejected a just-arrived report");
    // A new controller can point at the previous controller's pawn for
    // a frame. Neither side owns the move until possession is unambiguous.
    g_to.npc=3;g_to.pc[2]=objects[4];third[0]=11000;third[2]=0;
    h[2]=g[2]=0;door(0,false,false);overlap=true;step();before=moves;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before,
          "shared pawn received a relocation during possession transfer");
    overlap=false;door(0,false,false);secondLocal=true;step();before=moves;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before,
          "two simultaneous local controllers allowed a relocation");
    secondLocal=false;door(0,false,false);
    check(TpGuestNear(host,guest,nullptr,"rally"),"normal relocation after possession transfer failed");
    missingId=true;step(false);missingId=false;step();before=moves;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before,
          "temporary PlayerID loss cancelled a completed relocation cooldown");
    // Missing coordinates between one-second samples must break a fall.
    g_to.npc=4;g_to.pc[3]=objects[6];fourth[0]=13000;fourth[2]=0;
    h[2]=g[2]=0;door(0,false,false);before=moves;TickRescue(g_to);
    for(int k=0;k<10;++k){g[2]-=150;h[0]+=90;step();TickRescue(g_to);}
    g[2]=std::numeric_limits<float>::quiet_NaN();step(false);TickRescue(g_to);
    g[2]=-1650;g_to.npc=3;
    for(int k=0;k<4;++k){g[2]-=150;h[0]+=90;step();TickRescue(g_to);}
    check(moves==before,"invalid position between samples still counted as continuous fall");
    for(int k=0;k<17 && moves==before;++k){g[2]-=150;h[0]+=90;step();TickRescue(g_to);}
    check(moves==before+1 && fabs(g[2]-h[2])<100,"confirmed fall after roster shrink was ignored");
    g_to.npc=4;h[2]=g[2]=0;door(0,false,false);
    memset(g_gp,0,sizeof(g_gp));pidReads=scriptReads=0;
    for(int k=0;k<100;++k)TickReconcile(g_to);
    printf("MEASURE: 100 idle four-player reconciliations, pid=%d scripted=%d\n",pidReads,scriptReads);
    check(!pidReads && !scriptReads,"idle reconciliation repeatedly queried actors without reports");
    g_to.npc=2;
    // A vertical void fall can exceed the trail's height threshold every
    // sample. Only an observation gap or XY discontinuity breaks the fall.
    for(int discontinuity=0;discontinuity<3;++discontinuity) {
        h[2]=g[2]=0;door(0,false,false);before=moves;TickRescue(g_to);
        for(int k=0;k<5;++k){g[2]-=150;h[0]+=90;step();TickRescue(g_to);}
        if(discontinuity==1) g[0]+=1500;
        if(discontinuity==2) clockMs+=400;
        for(int k=0;k<5;++k){g[2]-=900;h[0]+=160;step();}
        TickRescue(g_to);
        if(!discontinuity) check(moves==before+1,"sustained rapid vertical descent was not rescued");
        else check(moves==before,discontinuity==1?"two drops linked across a lateral jump":
                                                   "two drops linked across an observation gap");
    }
    h[2]=g[2]=0;
    // A held leader and repeated, blocked landing point used to trigger a
    // complete scan per candidate. Count production trail reads, not wall time.
    door(0,false,false);blocked=true;h[0]=0;g[0]=4000;
    for(int k=0;k<128;k++) {
        clockMs+=100;h[0]=k<90?0.f:600.f;
        TpSample(g_to);g_gp[0].at=clockMs;memcpy(g_gp[0].p,g,12);
    }
    before=moves;pointReads=0;
    check(!TpGuestNear(host,guest,nullptr,"rally") && moves==before+1,
          "duplicate landing point retried or all candidate points missed");
    printf("MEASURE: held-route lookup %u point reads\n",pointReads);
    check(pointReads>0 && pointReads<=640,"held-route search exceeded a linear read budget");
    DeleteCriticalSection(&g_gpCs);
    if(failures)return 1;
    puts("PASS movement: refused landing, deep fall, cooldown, PID, stale reports, correction, trail, travel, host/guest doors, loading, held routes, four players");
}
'''

def main(root):
    source=root/'src/proxy_dinput8'
    tp=(source/'tp.inc').read_text(encoding='utf8')
    tick=(source/'gametick.inc').read_text(encoding='utf8')
    parts=[tick[tick.index('struct StoryObject'):tick.index('// Offsets discovered')],
           tick[tick.index('static const int kRescueFallSec'):tick.index('static bool TpGuestNear')],
           tp[tp.index('static int g_tpVelOff'):tp.index('static bool TpNativeSetLocation')],
           tp[tp.index('static float TpDist'):tp.index('static void TpGuestCommand')],
           tp[tp.index('static const float kFollowJump'):tp.index('static void TickReconcile')],
           tp[tp.index('static void TpStreamGuard'):],
           tp[tp.index('static void TickReconcile'):tp.index('// streamguard (ini')]]
    vc=vcvars()
    with tempfile.TemporaryDirectory() as d:
        movement=(source/'movement.h').read_text(encoding='utf8')
        (Path(d)/'movement.h').write_text(movement.replace('return samples[','++pointReads; return samples['),encoding='utf8')
        (Path(d)/'movement.cpp').write_text(HARNESS.replace('// PRODUCTION','\n'.join(parts)),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{source}" movement.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'movement.exe'],cwd=d,check=True,timeout=10)

if __name__=='__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())

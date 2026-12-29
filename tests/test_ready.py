"""Build the real ready sender, parser and wait gate with local dummy controllers."""
from support import vcvars
from pathlib import Path
import subprocess, sys, tempfile

HARNESS = r'''
#include <winsock2.h>
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
static bool g_allDown=true; static DWORD g_scriptDownAt=1;
static void ClearDeathTimers(){}
static DWORD clockMs=10000, g_movieEnd=0;
#define GetTickCount() clockMs
static CRITICAL_SECTION g_syncCs;
static bool tickAtLock;
static void takeLock(CRITICAL_SECTION* cs) {
    EnterCriticalSection(cs);
    if(tickAtLock){++clockMs;tickAtLock=false;}
}
#define EnterCriticalSection takeLock
static int expected=2, launch=2, g_waitGuestSec=60, aborts=0;
static int StoryLaunchGuestCount(){return launch;}
static int positionEpoch;
static void SetPositionLoad(int epoch){positionEpoch=epoch;}
static void QueueCommand(const char* c){assert(!strcmp(c,"disconnect"));++aborts;}
static char guestWorldMap[96];
static char level[96]="L01_Test";
static bool movie=false, spawned=true;
static BYTE objects[10][1024];
struct TickObjs { int npc,ngame,nuworld,nworld; BYTE *pc[4], *uworld[1], *world[1], *game[2]; };
static TickObjs host={2,1,1,1,{objects[0],objects[1],objects[2]},{objects[3]},{objects[4]},{objects[6]}};
static BYTE** pauser=(BYTE**)(objects[4]+0x394);
static BYTE* localPC=objects[0];
static BYTE* unavailable;
static const void* missingField;
static bool Rd(const void* ptr,size_t){return ptr && ptr!=missingField;}
static bool IsObjFast(BYTE* p){return p && p!=unavailable;}
static bool IsLocalPC(BYTE* p){return p==localPC;}
static bool noLocal;
static bool sharedPawn,exchangePawns;
static BYTE* PawnOf(BYTE* p){
    if(!spawned || (noLocal && p==localPC)) return nullptr;
    if(exchangePawns && (p==objects[0] || p==objects[1])) return p==objects[0]?objects[1]:objects[0];
    return sharedPawn && p==objects[2]?objects[1]:p;
}
static bool noId=false,viaSteam=false;
static int PriPlayerId(BYTE* pc){return noId ? -1 : pc[0];}
static const char* GuestMissionMap(){return level;}
static void ClassNameOf(BYTE*,char* out,size_t n){strcpy_s(out,n,"TnPlayerControllerCampaign");}
static bool PartyLoaded(int epoch,int required){return viaSteam && epoch>0 && required==2;}
static bool originalParty=true;
static bool PartyLaunchCurrent(int){return originalParty;}
static bool MoviePlaying(){return movie;}
static float position[3]={10.f,20.f,30.f};
static float* LocOf(BYTE*){return position;}
static void StateName(BYTE*,char* name,size_t n){strcpy_s(name,n,"Idle");}
namespace Movement {static bool Valid(float* p){return p!=nullptr;}}
static void Log(const char*,...){}
struct TArr {void** Data; int Num,Max;};
static bool StoryMapNow(const TickObjs&){return true;}
static BYTE* ObjectiveManager(const TickObjs&){return nullptr;}
static bool SceneScripted(BYTE*){return false;}
static bool PawnDowned(BYTE*){return false;}
static bool AbilityProps(){return false;}
static unsigned ReadActions(BYTE*){return 0;}
static int frames;
static void RelayCommand(const char*){++frames;}
static int ExpectedStoryGuests(){return expected;}
static void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,level);}
static bool PcMapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,level);return true;}
struct Peer { sockaddr_in addr; DWORD seen; };
static Peer g_syncPeers[1];
static SOCKET g_syncSock=1;
static int g_syncNPeers=1;
static char packet[144];
static int o_sendto(SOCKET,const char* data,int n,int,const sockaddr*,int){
    assert(n>0 && n<144);memcpy(packet,data,n);packet[n]=0;return n;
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
    // A guest before release and an aborted host stay blocked even though
    // neither owns a fresh countdown in the local WorldInfo.
    assert(StoryLoadBlocked()==(paused || g_lobbyGuest || g_loadFailed));
    if(paused)assert(!positionEpoch);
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
    g_guestLoadedAt=0;packet[0]=0;
    SendReady(host,"L02_Test",g_readyEpoch);
    assert(!packet[0] && !StoryGuestLoaded());
    report(1);assert(StoryGuestLoaded());
    clockMs--;SendReady(host,level,g_readyEpoch+1);assert(!StoryGuestLoaded());clockMs++;
    step(true);
    clockMs+=2100;assert(!StoryGuestLoaded());report(2);step(true); // first guest stale
    report(1);step(true);clockMs+=500;step(false);
    assert(g_releaseEpoch==g_readyEpoch);int old=g_readyEpoch;
    host.uworld[0]=objects[5];step(false); // streamed sublevel, no new load
    host.ngame=2;host.game[0]=objects[7];host.game[1]=objects[6];step(false);
    assert(g_readyEpoch==old && g_releaseEpoch==old);
    host.ngame=1;step(true); // actual same-map restart
    assert(g_readyEpoch!=old && g_releaseEpoch==0);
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
    old=g_readyEpoch;
    report(1);report(2);step(true);
    clockMs+=58500;host.game[0]=objects[8];step(true);
    assert(g_readyEpoch!=old && g_loadReady==0);
    *(BYTE**)(objects[0]+0x1d4)=objects[9];step(true);assert(*pauser==objects[9]);
    clockMs+=499;report(1);step(true);
    assert(g_waitingGuest==1 && g_loadReady==1 && g_loadMissingIds[0]==22);
    clockMs+=251;TickWaitGuest(host);
    assert(*pauser && !g_waitingGuest && g_loadFailed && aborts==1 && !g_releaseEpoch);
    report(2);TickWaitGuest(host);clockMs+=500;TickWaitGuest(host);
    assert(*pauser && aborts==1 && !g_releaseEpoch);
    strcpy_s(level,"UI_FrontEnd");TickWaitGuest(host);assert(!*pauser);
    assert(g_loadFailed && !StoryGuestLoaded());
    strcpy_s(level,"L04_Test");g_lobbyGuest=1;step(false);
    g_lobbyGuest=0;launch=0;host.npc=1;step(false); // solo
    launch=2;expected=2;step(true);assert(g_loadExpected==2 && !g_loadFailed);
    assert(g_loadMissingIds[0]==-1 && g_loadMissingIds[1]==-1);
    // A disconnected guest must not shrink a quorum that was agreed at Play.
    expected=1;launch=1;host.npc=2;report(1);step(true);clockMs+=1000;step(true);
    assert(g_loadExpected==2 && g_loadReady==1 && !g_releaseEpoch);
    expected=2;host.npc=3;report(1);report(2);step(true);clockMs+=500;step(false);
    assert(g_releaseEpoch==g_readyEpoch && !g_loadFailed);
    // An empty roster still times out even if no replicated guest ever existed.
    strcpy_s(level,"L05_Test");launch=2;expected=0;host.npc=1;step(true);
    clockMs+=60000;TickWaitGuest(host);
    assert(*pauser && aborts==2 && g_loadFailed && g_loadReady==0 && !g_releaseEpoch);
    strcpy_s(level,"UI_FrontEnd");TickWaitGuest(host);assert(!*pauser);
    // Never unpause a world the player had already paused.
    strcpy_s(level,"L06_Test");*pauser=objects[9];expected=2;host.npc=3;step(true);
    report(1);report(2);step(true);clockMs+=500;TickWaitGuest(host);
    assert(!g_waitingGuest && g_releaseEpoch==g_readyEpoch && *pauser==objects[9]);
    *pauser=nullptr;strcpy_s(level,"L07_Test");step(true);
    clockMs+=350;localPC=objects[1];noId=true;packet[0]=0;
    SendReady(host,level,g_readyEpoch);
    assert(!packet[0] && StoryGuestLoaded());
    noId=false;localPC=objects[0];
    step(true);clockMs+=3300;step(true); // no proof of receipt
    viaSteam=true;spawned=false;step(true);
    clockMs+=3001;step(false);assert(g_releaseEpoch==g_readyEpoch);
    spawned=true;step(false);old=g_readyEpoch;
    objects[2][4]++;step(false);assert(g_readyEpoch==old);
    noLocal=true;objects[1][4]++;objects[2][4]++;step(false);
    clockMs+=500;objects[0][4]++;noLocal=false;
    g_allDown=true;g_scriptDownAt=clockMs;
    viaSteam=false;step(true);assert(g_readyEpoch!=old && !g_releaseEpoch && !g_loadReady);
    assert(!g_allDown && !g_scriptDownAt);
    report(1,level,old);report(2,level,old);step(true);assert(!g_loadReady);
    report(1);report(2);step(true);clockMs+=500;step(false);
    puts("PASS: delayed local PlayerID, Steam quorum, same-map checkpoint, stale restart reports");
    int failures=0;
    localPC=objects[1];g_syncPeers[0].seen=clockMs;
    SendReady(host,level,g_readyEpoch);assert(StoryGuestLoaded());
    clockMs+=50;packet[0]=0;
    localPC=objects[8];SendReady(host,level,g_readyEpoch);
    if(StoryGuestLoaded() || packet[0]) {puts("FAIL: stale guest ready during controller gap"); ++failures;}
    localPC=objects[1];clockMs+=250;
    SendReady(host,level,g_readyEpoch);assert(StoryGuestLoaded());
    clockMs+=50;SendReady(host,"L08_Test",g_readyEpoch);
    if(StoryGuestLoaded()) {puts("FAIL: stale guest ready after map mismatch"); ++failures;}
    clockMs+=250;SendReady(host,level,g_readyEpoch);assert(GuestAckReady(host));
    objects[1][4]++; // address reused with a new packed FName
    assert(!GuestAckReady(host) && !StoryGuestLoaded());
    clockMs+=250;SendReady(host,level,g_readyEpoch);assert(GuestAckReady(host));
    objects[1][0]=42;
    assert(!GuestAckReady(host));objects[1][0]=11;
    clockMs+=250;SendReady(host,level,g_readyEpoch);assert(GuestAckReady(host));
    ++g_syncGeneration;assert(!GuestAckReady(host));
    localPC=objects[0];clockMs+=250;
    // A transitioning world can expose the local PC twice. A full guest
    // roster alone must not release an ambiguous world.
    strcpy_s(level,"L08_Test");step(true);
    host.pc[3]=objects[0];host.npc=4;
    report(1);report(2);TickWaitGuest(host);clockMs+=600;TickWaitGuest(host);
    if(!g_waitingGuest || g_releaseEpoch) {puts("FAIL: released with duplicate local controller"); ++failures;}
    host.npc=3;host.pc[3]=nullptr;
    if(failures) return 1;
    report(1);report(2);step(true);clockMs+=500;step(false);
    strcpy_s(level,"L09_Test");step(true);
    objects[0][0]=11;report(1);report(2);step(true);clockMs+=500;step(true);
    objects[0][0]=0;report(1);report(2);step(true);clockMs+=500;step(false);
    puts("PASS: controller loss, map mismatch, ambiguous local roster and recovery");
    // A streamed WorldInfo may temporarily disappear from the bounded list.
    // Forgetting our pauser here strands a released host on the pause screen.
    LoadPause(host,objects[5],true); assert(*pauser==objects[5]);
    host.nworld=0; LoadPause(host,nullptr,true);
    host.nworld=1; LoadPause(host,objects[5],true); LoadPause(host,nullptr,false);
    if(*pauser) {puts("FAIL: pauser forgotten while world was missing");++failures;}
    *pauser=nullptr;
    LoadPause(host,objects[5],true);objects[4][4]++;
    LoadPause(host,nullptr,false);
    if(!*pauser) {puts("FAIL: unpaused a replacement world at the same address");++failures;}
    *pauser=nullptr;
    // While waiting for the next release, a previous epoch's cached
    // audit must never suppress the new guest's independent load ack.
    g_guestLoadedEpoch=102;
    progressStamp={101,90,1,g_syncGeneration,clockMs,true};
    if(CampaignMetrics(host,5,true) || frames) {puts("FAIL: stale guest metrics consumed new load ack");++failures;}
    progressStamp.epoch=102;frames=0;
    assert(CampaignMetrics(host,5,true) && frames==1);
    progressStamp.guest=false;progressStamp.epoch=g_readyEpoch-1;
    if(CampaignMetrics(host,5,false)) {puts("FAIL: old host epoch tagged with new mission");++failures;}
    progressStamp.epoch=g_readyEpoch;assert(CampaignMetrics(host,5,false));
    // Streaming can reuse a GameInfo slot without changing the map or
    // the pointer. Neither the old release nor incoming old acks are valid.
    old=g_readyEpoch;
    ++host.game[0][0x18];
    TickWaitGuest(host);
    if(g_readyEpoch==old || g_releaseEpoch || !g_waitingGuest) {
        puts("FAIL: reused GameInfo kept an earlier release");++failures;
    } else {
        report(1,level,old);report(2,level,old);step(true);
        assert(!g_loadReady);
        report(1);report(2);step(true);clockMs+=500;step(false);
    }
    // Closing a socket clears guest positions even if the same world is
    // still live. The new connection needs its own release to enable them.
    old=g_readyEpoch;++g_syncGeneration;SetPositionLoad(0);TickWaitGuest(host);
    if(g_readyEpoch==old || g_releaseEpoch || !g_waitingGuest || positionEpoch) {
        puts("FAIL: connection replaced in a released world without renewing readiness");++failures;
    } else {
        report(1,level,old);report(2,level,old);step(true);
        assert(!g_loadReady && !positionEpoch);
        report(1);report(2);
        for(auto& report:g_ready) if(report.epoch==g_readyEpoch) report.at=clockMs+1;
        tickAtLock=true;step(true);
        if(g_loadReady!=2){puts("FAIL: ready arrived between tick start and lock");return 1;}
        clockMs+=500;step(false);
        assert(positionEpoch==g_readyEpoch && g_releaseEpoch==g_readyEpoch);
        puts("PASS: new host socket requires fresh reports and reopens positions on release");
    }
    localPC=objects[1];clockMs+=250;report(1);
    localPC=objects[1];++objects[1][0x18];
    if(GuestAckReady(host)) {puts("FAIL: changed controller index retained a guest ack");++failures;}
    localPC=objects[0];
    LoadPause(host,objects[5],true);++objects[4][0x18];LoadPause(host,nullptr,false);
    if(!*pauser) {puts("FAIL: unpaused another world with the same name");++failures;}
    *pauser=nullptr;
    host.ngame=0;g_lobbyGuest=1;g_guestLoadedEpoch=42;
    g_guestLoadedAt=clockMs;g_loadedGeneration=g_syncGeneration;
    g_guestReleaseEpoch=0;assert(StoryLoadBlocked());
    g_guestReleaseEpoch=41;assert(StoryLoadBlocked());
    g_guestReleaseEpoch=42;assert(!StoryLoadBlocked());
    g_orderedPositions=true;
    int stationary=0,moving=0;
    for(int tick=0;tick<160;++tick) {
        clockMs+=125;
        g_syncPeers[0].seen=clockMs;packet[0]=0;
        if(tick>=80)position[0]+=10;
        SendPos(host);
        if(packet[0])++(tick<80?stationary:moving);
    }
    assert(strstr(packet," 42:120\n"));
    printf("PASS: position reports in 10 s: stationary=%d moving=%d\n",stationary,moving);
    if(stationary!=40 || moving!=80){puts("FAIL: redundant stationary position messages or missed movement");++failures;}
    assert(StoryLoadBlocked());
    host.ngame=1;g_lobbyGuest=0;
    // A replacement may retain the same replicated PlayerID. Neither its
    // predecessor's report nor its 500 ms settling interval may be reused.
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    auto start=[&](const char* map){
        strcpy_s(level,"UI_FrontEnd");TickWaitGuest(host);
        strcpy_s(level,map);launch=expected=2;TickWaitGuest(host);
        report(1);report(2);TickWaitGuest(host);
        assert(g_waitingGuest && g_loadReady==2 && !g_releaseEpoch);
    };
    start("L10_Test");
    old=g_readyEpoch;
    clockMs+=500;++objects[1][0x18];TickWaitGuest(host);
    check(g_readyEpoch!=old && g_waitingGuest && !g_releaseEpoch && !g_loadReady,
          "guest replacement inherited its previous PlayerID vote");
    report(1,level,old);report(2,level,old);TickWaitGuest(host);
    check(g_waitingGuest && !g_releaseEpoch,"late reports released a replacement");
    report(1);report(2);TickWaitGuest(host);clockMs+=500;TickWaitGuest(host);
    check(!g_waitingGuest && g_releaseEpoch==g_readyEpoch,"new controllers could not recover");
    start("L11_Test");
    old=g_readyEpoch;clockMs+=500;++objects[0][0x14];TickWaitGuest(host);
    check(g_readyEpoch!=old && !g_releaseEpoch && g_waitingGuest,"replacement host inherited readiness");
    start("L12_Test");
    old=g_readyEpoch;clockMs+=500;host.pc[1]=objects[2];host.pc[2]=objects[1];TickWaitGuest(host);
    check(g_releaseEpoch==old && !g_waitingGuest,"controller order restarted the settle timer");
    host.pc[1]=objects[1];host.pc[2]=objects[2];
    start("L13_Test");
    sharedPawn=true;clockMs+=500;TickWaitGuest(host);
    check(g_waitingGuest && !g_releaseEpoch,"two guests shared one pawn at release");
    sharedPawn=false;TickWaitGuest(host);clockMs+=500;TickWaitGuest(host);
    check(!g_waitingGuest && g_releaseEpoch==g_readyEpoch,"distinct pawns could not recover");
    // A blank map sample is not a return to the main menu. It cannot grant
    // a second minute, release the pause or lower the launch quorum.
    start("L14_Test");
    old=g_readyEpoch;clockMs+=58000;level[0]=0;TickWaitGuest(host);
    check(g_waitingGuest && *pauser,"unidentified world cancelled the load");
    strcpy_s(level,"L14_Test");TickWaitGuest(host);
    check(g_readyEpoch==old && g_waitingGuest<=2,"briefly missing map restarted countdown");
    int beforeAborts=aborts;
    clockMs+=1500;TickWaitGuest(host);
    check(aborts==beforeAborts+1 && g_loadFailed,"map gap extended the 60 s deadline");
    start("L15_Test");launch=0;TickWaitGuest(host);
    check(!g_waitingGuest && !*pauser && !g_releaseEpoch,"leaving the party kept the old load paused");
    strcpy_s(level,"UI_FrontEnd");TickWaitGuest(host);
    LoadPause(host,objects[5],true);unavailable=objects[4];
    LoadPause(host,nullptr,false);clockMs+=150;unavailable=nullptr;TickWaitGuest(host);
    check(!*pauser,"temporarily unreadable WorldInfo leaked the owned pause");
    *pauser=nullptr;
    LoadPause(host,objects[5],true);unavailable=objects[4];
    LoadPause(host,nullptr,false);clockMs+=150;unavailable=nullptr;++objects[4][0x18];TickWaitGuest(host);
    check(*pauser==objects[5],"delayed cleanup unpaused a different WorldInfo");
    *pauser=nullptr;
    // Unreal can reuse a pawn slot with its packed name unchanged.
    PartyRespawn change={};
    change.observe(host,2,clockMs);
    noLocal=true;change.observe(host,2,clockMs);noLocal=false;
    for(int i=0;i<3;i++) ++objects[i][0x18];
    check(change.observe(host,2,clockMs+500),"full respawn missed recycled pawn indices");
    PartyRespawn duplicated={};
    duplicated.observe(host,2,clockMs);
    noLocal=true;duplicated.observe(host,2,clockMs);noLocal=false;
    for(int i=0;i<3;i++) ++objects[i][4];
    sharedPawn=true;
    check(!duplicated.observe(host,2,clockMs+500),"shared pawn counted as full checkpoint replacement");
    sharedPawn=false;
    PartyRespawn exchanged={};
    host.npc=2;exchanged.observe(host,1,clockMs);
    noLocal=true;exchanged.observe(host,1,clockMs);noLocal=false;
    exchangePawns=true;
    check(!exchanged.observe(host,1,clockMs+500),"exchanging existing pawns triggered a checkpoint");
    exchangePawns=false;host.npc=3;
    missingField=pauser;LoadPause(host,objects[5],true);
    check(!*pauser,"wrote through an unreadable pause field");
    missingField=nullptr;LoadPause(host,objects[5],true);
    missingField=pauser;LoadPause(host,nullptr,false);
    check(*pauser==objects[5],"cleared a pause in an unreadable field");
    missingField=nullptr;TickWaitGuest(host);
    check(!*pauser,"did not retry a temporarily unreadable pause field");
    originalParty=false;start("L16_Test");
    clockMs+=600;TickWaitGuest(host);
    check(g_waitingGuest && !g_releaseEpoch,"controller reports released a different party of the same size");
    originalParty=true;TickWaitGuest(host);clockMs+=500;TickWaitGuest(host);
    check(!g_waitingGuest && g_releaseEpoch==g_readyEpoch,"original launch party could not recover");
    if(failures) return 1;
    puts("PASS: readiness ownership, stable ordering, respawn identity, original deadline and pause cleanup");
    puts("PASS: transient world omission, pointer reuse and epoch-scoped progress reports");
    DeleteCriticalSection(&g_syncCs);
    puts("PASS readiness: multi-guest, map/reload, stale, pre-spawn, duplicate ID, movie, 60s abort, dropped peer, release, guest, solo");
}
'''

def main(root):
    s=(root/'src/proxy_dinput8/sync.inc').read_text(encoding='utf8')
    gameplay=(root/'src/proxy_dinput8/gametick.inc').read_text(encoding='utf8')
    identities=gameplay[gameplay.index('struct StoryObject'):gameplay.index('// Offsets discovered')]
    code = identities+'\n'.join(s[s.index(start):s.index(end,s.index(start))] for start,end in [
        ('struct GuestReady','static void TexSyncQueue'),
        ('static void SendPos','// ---------------------------------------------------------------- Escalation:'),
        ('static volatile LONG g_waitingGuest','// ---------------------------------------------------------------- calling script'),
        ('struct ProgressStamp','struct ReceivedSnapshot')])
    trace=(root/'src/proxy_dinput8/trace.inc').read_text(encoding='utf8')
    code+='\n'+trace[trace.index('static bool CampaignMetrics('):trace.index('static void ExitStoryScene(')]
    vc=vcvars()
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'ready.cpp').write_text(HARNESS.replace('// PRODUCTION',code),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc ready.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'ready.exe'],cwd=d,check=True,timeout=10)

if __name__=='__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve())

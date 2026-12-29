"""Pass production host snapshots through the receiver and the guest game tick."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import vcvars


STUB = r'''
#include <winsock2.h>
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <initializer_list>
#include "movement.h"
static DWORD clockMs=10000,g_movieEnd;
#define GetTickCount() clockMs
static bool g_syncOn=true, g_ptrace=true;
static void Log(const char*,...) {}
static bool MoviePlaying(){return false;}
static void TexSyncQueue(const char*,int) {}
static void KMirrorQueue(const char*,int) {}
static bool IsObjFast(const void* p){return p!=nullptr;}
static bool Rd(const void* p,size_t){return p!=nullptr;}
static bool rotate;
static void replaceSocket();
static int PriPlayerId(BYTE*){if(rotate){rotate=false;replaceSocket();}return 10;}
static BYTE player[1024],manager[256];
struct TickObjs { int ngame,npc; BYTE* pc[1]; };
static TickObjs guest={0,0,{player}};
static bool IsLocalPC(BYTE* p){return p==player;}
static BYTE* PawnOf(BYTE* pc){return pc;}
static float pos[3]={10,20,30};
static float* LocOf(BYTE*){return pos;}
static void StateName(BYTE*,char* state,size_t n){strcpy_s(state,n,"Idle");}
static char guestWorldMap[96]="L01_Test";
static const char* GuestMissionMap(){return guestWorldMap;}
static void MapName(const TickObjs&,char* dst,size_t n){strcpy_s(dst,n,guestWorldMap);}
static bool PcMapName(const TickObjs& t,char* dst,size_t n){MapName(t,dst,n);return true;}
static void ClassNameOf(BYTE*,char* dst,size_t n){strcpy_s(dst,n,"ControllerCampaign");}
static int sentReady,attempts,positions,failNext,accepted,waiting,applications,observed;
static SOCKET lastSocket;
static int o_sendto(SOCKET s,const char* data,int n,int,const sockaddr*,int){
    if(n>=6 && !memcmp(data,"FOCR1\n",6)) {
        ++attempts;
        if(failNext){--failNext;return SOCKET_ERROR;}
        ++sentReady;lastSocket=s;
    }else if(n>=6 && !memcmp(data,"FOCP1\n",6)) ++positions;
    else assert(false);
    return n;
}
static void TickEscalationRules(const TickObjs&) {}
static void TickCinematic(const TickObjs&) {}
static void TickNames(const TickObjs&) {}
static void PostKey(UINT){assert(false);}
static BYTE* deathRequester;
static DWORD confirmAt,g_gameOverAt;
static bool g_setNames,g_autoRestart;
static bool DeathRequestCurrent(const TickObjs&){return false;}
static void TutorialActions(const TickObjs&,int,int){}
static BYTE* ObjectiveManager(const TickObjs&){return manager;}
static void ApplyObjective(BYTE*,int){++applications;}
struct MarkerObservation {};
static const char* CompleteMarkers(const char* body,int,LONG){return body;}
static void ApplyMarkers(BYTE*,const char*,int,int,MarkerObservation*){}
static void ObserveGuestHud(BYTE*,int,int,LONG,int,int,const MarkerObservation&,DWORD){++observed;}
static void ChapterApply(const TickObjs&,const char*){}
static void MirrorApply(const TickObjs&,const char*){}
struct StoryActivity {int revision,counts[5];};
static StoryActivity storyActivity;
static int g_storyActions=-1;
static int ChapterSnap(const TickObjs&,char*,size_t){return 0;}
static int MirrorSnap(const TickObjs&,char*,size_t){return 0;}
static int MarkerPacket(BYTE*,char* out,size_t n,bool){strcpy_s(out,n,"mkdone=1\n");return 9;}
static void PacketAudit(const char* role,const char*,int,unsigned,unsigned) {
    if(!strcmp(role,"guest_accepted"))++accepted;
    if(!strcmp(role,"guest_wait"))++waiting;
}
'''

CHECKS = r'''
static sockaddr_in address;
static void connectLocal(SOCKET s) {
    SyncNoteOut(s);
    address.sin_family=AF_INET;
    address.sin_port=7790;
    assert(!SyncFilterIn(s,"game",4,(const sockaddr*)&address));
}
static void replaceSocket(){
    SOCKET next=g_syncSock+1; SyncClosed(g_syncSock);connectLocal(next);
}
static void snapshot(int seq,int epoch,bool released,const char* map="L01_Test"){
    char frame[1000];
    g_readyEpoch=epoch;g_releaseEpoch=released?epoch:0;
    int bytes=StoryPacket(guest,map,storyActivity,-1,seq,false,frame);
    assert(SyncFilterIn(g_syncSock,frame,bytes,(const sockaddr*)&address));
    TickSync(guest);
}
static void tick(DWORD elapsed){clockMs+=elapsed;TickSync(guest);}
int main() {
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    SyncInit();connectLocal(70);g_lobbyGuest=1;
    for(const char* body:{"\nactions=12oops\n","\nactions=12.5\n","\nactions=1\nactions=4\n",
                          "\nactions=99999999999\n","\nactions=+12\n","\nactions=12"}) {
        check(SyncGetInt(body,"actions",-1)==-1,"malformed action field changed permissions");
    }
    check(SyncGetInt("\nobj=-1\n","obj",-2)==-1 && SyncGetInt("\nactions=0\n","actions",-1)==0,
          "legitimate zero or cleared objective rejected");
    check(SyncGetInt("\nactivity=22,1,2,3,4,5\n","activity",-1)==22 &&
          SyncGetInt("\nactivity=22,1,2,3,4,5x\n","activity",-1)==-1 &&
          SyncGetInt("\nactivity=22,1,2,3,4\n","activity",-1)==-1,"invalid activity counters looked complete");
    for(const char* duplicate:{"seq=2","map=L02_Test","load=50","release=51","obj=3"}) {
        char frame[160];
        int bytes=sprintf_s(frame,"FOCS1\nseq=800\nmap=L01_Test\nload=51\nrelease=0\nobj=-1\n%s\n",duplicate);
        unsigned seq,epoch;
        check(!SnapshotHeader(frame,bytes,seq,epoch),"duplicate snapshot header accepted");
    }
    snapshot(31,51,false);
    assert(!sentReady && StoryLoadBlocked() && waiting==1);
    guest.npc=1;tick(249);
    check(!sentReady,"retry ignored the rate limit");
    tick(1);
    check(sentReady==1 && !accepted && !positions && StoryLoadBlocked(),"no ready after late controller");
    tick(500);
    check(sentReady==2 && waiting==1 && !applications,"no retry while waiting for release or duplicate audit");
    snapshot(32,51,true);
    check(accepted==1 && applications==1 && !StoryLoadBlocked(),"fresh release not applied");
    int active=accepted,initial=sentReady;
    for(int i=0;i<60;++i)tick(10);
    check(applications==active && sentReady==initial && observed==active,"repeated game tick applied a released snapshot twice");
    // seq and time can coincide during a reload. The load number must
    // independently invalidate the previously consumed snapshot.
    snapshot(33,51,true);active=accepted;
    snapshot(33,52,false);
    check(g_guestLoadedEpoch==52 && StoryLoadBlocked() && !g_guestReleaseEpoch,"same-tick epoch hidden by identical seq");
    tick(250);
    check(g_guestLoadedEpoch==52 && StoryGuestLoaded() && accepted==active,"new load did not recover from the send throttle");
    clockMs+=300;failNext=1;
    snapshot(34,53,true);
    check(StoryLoadBlocked() && accepted==active,"failed ready released the guest");
    int tries=attempts;
    tick(249);check(tries==attempts,"early retransmission");
    tick(1);
    check(!StoryLoadBlocked() && attempts==tries+1 && accepted==active+1,"lost release after transient send failure");
    snapshot(34,53,true);tick(250);
    check(applications==active+1 && observed==active+1,"duplicate replay after recovery");
    active=accepted;initial=sentReady;
    snapshot(35,54,true,"L02_Test");tick(400);
    check(sentReady==initial && accepted==active && StoryLoadBlocked(),"wrong map acknowledged");
    strcpy_s(guestWorldMap,"L02_Test");tick(1);
    check(accepted==active+1 && !StoryLoadBlocked(),"map became current without another packet");
    strcpy_s(guestWorldMap,"L01_Test");
    clockMs+=300;guest.npc=0;snapshot(36,55,true);
    active=accepted;initial=sentReady;
    guest.npc=1;tick(2000);
    check(accepted==active && sentReady==initial && StoryLoadBlocked(),"expired release reused after late spawn");
    // Reentrant socket close between reading the snapshot and sending the
    // guest report must not deliver an old epoch on the replacement route.
    rotate=true;snapshot(37,56,true);
    check(!rotate && sentReady==initial && accepted==active && StoryLoadBlocked(),"ack crossed to a new route");
    clockMs+=300;snapshot(1,1,true);
    check(lastSocket==71 && !StoryLoadBlocked() && g_guestReleaseEpoch==1 && accepted==active+1,
          "fresh connection could not restart at a lower epoch");
    ++player[0x18];tick(5);
    check(StoryLoadBlocked(),"replacement local player inherited old release");
    active=accepted;tick(300);
    check(StoryLoadBlocked() && accepted==active,"old applied packet released a new controller");
    snapshot(2,1,true);
    check(!StoryLoadBlocked() && accepted==active+1 && observed==applications,"fresh controller never recovered");
    clockMs+=500;guest.npc=0;snapshot(3,2,true);
    tries=attempts;initial=waiting;active=accepted;
    for(int i=0;i<220;++i) tick(10);
    check(waiting==initial && attempts==tries && accepted==active && StoryLoadBlocked(),"missing controller generated duplicate evidence");
    if(!failures) puts("PASS: host packet to guest tick, late spawn, loss, release, epoch, socket rotation and replay");
    return !!failures;
}
'''


def main(root):
    inc = root / "src/proxy_dinput8"
    sync = (inc / "sync.inc").read_text(encoding="utf-8")
    gameplay = (inc / "gametick.inc").read_text(encoding="utf-8")
    identity = gameplay[gameplay.index("struct StoryObject"):gameplay.index("static BYTE* StoryGame(")]
    parts = [
        ("static const char kSyncMagic", "typedef void* (__fastcall* PFN_GRealloc"),
        ("static bool NewStorySnapshot", "// A streamed instance"),
        ("static void SendPos", "// ---------------------------------------------------------------- Escalation:"),
        ("static volatile LONG g_waitingGuest", "static int g_loadMissingIds"),
        ("static int SyncGetInt(", "static void PostKey("),
        ("static int StoryPacket(", "static void PacketAudit("),
    ]
    code = "\n".join(sync[sync.index(a):sync.index(b,sync.index(a))] for a,b in parts)
    program = STUB + identity + code + sync[sync.index("struct ProgressStamp"):] + CHECKS
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        (path / "session.cpp").write_text(program, encoding="utf-8")
        subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" session.cpp',
                       cwd=path, shell=True, check=True, timeout=60)
        subprocess.run([path / "session.exe"], cwd=path, check=True, timeout=15)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve())

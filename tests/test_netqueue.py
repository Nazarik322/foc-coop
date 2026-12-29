"""Loopback queue regression. Compile real receiver and snapshot filter with deterministic datagrams."""
from support import vcvars
from pathlib import Path
import tempfile,subprocess,sys
src=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
cpp=(src/'dinput8.cpp').read_text(encoding="utf8")
sync=(src/'sync.inc').read_text(encoding="utf8")
start=cpp.index("static int WSAAPI h_recvfrom(SOCKET s, char* buf")
code=r"""
#include <winsock2.h>
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include "movement.h"
static bool g_syncOn=true;
static LONG g_recvfromCalls,g_recvfromErr,g_recvfromOk,g_netLines;
void Log(const char*,...){}
static int textures,impulses;
static bool MoviePlaying(){return false;}
static DWORD clockMs=15000;
#define GetTickCount() clockMs
static void TexSyncQueue(const char*,int){++textures;}
static void KMirrorQueue(const char*,int){++impulses;}
static std::deque<std::string> input;
static int o_recvfrom(SOCKET,char* dest,int len,int flags,sockaddr* from,int* size){
    if(input.empty()){WSASetLastError(WSAEWOULDBLOCK);return SOCKET_ERROR;}
    auto data=input.front();
    if(!(flags&MSG_PEEK))input.pop_front();
    assert(len>=(int)data.size());memcpy(dest,data.data(),data.size());
    sockaddr_in* peer=(sockaddr_in*)from;peer->sin_family=AF_INET;
    peer->sin_addr.s_addr=htonl(INADDR_LOOPBACK);peer->sin_port=htons(7778);
    *size=sizeof(*peer);return (int)data.size();
}
"""+sync[sync.index("static const char kSyncMagic"):sync.index("static void TexSyncQueue")]+sync[sync.index("struct GuestPos"):sync.index("static int PriPlayerId")]+sync[sync.index("static void SyncInit() {"):sync.index("typedef void* (__fastcall* PFN_GRealloc")]+sync[sync.index("struct ReceivedSnapshot"):sync.index("static void TickSync(const TickObjs& t) {")]+cpp[start:cpp.index("\n}",start)+2]+r"""
static std::string snapshot(int seq, int epoch=20) {
    return "FOCS1\nseq="+std::to_string(seq)+"\nmap=L01_TheExodus_BASE_m\nload="+std::to_string(epoch)
        +"\nrelease="+std::to_string(epoch)+"\nobj=3\nactivity=1,0,0,0,1,0\nmkdone=1\n";
}
static void BenchmarkReads(int fps) {
    AppliedSnapshot applied={};
    int copies=0,bytes=0;
    constexpr int seconds=30;
    constexpr int snapshots=4*seconds;
    int slot=-1;
    strcpy_s(g_syncRx,snapshot(1).c_str());
    g_syncRxSize=(int)strlen(g_syncRx)+1;
    for(int frame=0;frame<fps*seconds;++frame) {
        DWORD now=frame*1000u/fps;
        clockMs=now;
        if((int)(now/250)!=slot) {
            slot=now/250;
            g_syncRxAt=now;
            g_syncRxSeq=slot+1;
        }
        ReceivedSnapshot received;
        char output[sizeof(g_syncRx)]={};
        auto result=ReadGuestSnapshot(now,true,"L01",applied,received,output);
        if(result==SnapshotRead::fresh) {
            ++copies;
            bytes+=g_syncRxSize;
            assert(!strcmp(output,g_syncRx));
            applied.stamp=received;
            strcpy_s(applied.map,"L01");
        } else {
            assert(result==SnapshotRead::unchanged && !output[0]);
        }
    }
    assert(copies==snapshots);
    assert(bytes < copies*(int)sizeof(g_syncRx));
    printf("PASS: %d Hz, %d s, %d snapshots: %u -> %u bytes copied\n",fps,seconds,
           copies,(unsigned)(copies*sizeof(g_syncRx)),(unsigned)bytes);
    ReceivedSnapshot received;
    char output[sizeof(g_syncRx)]={};
    // Let the caller inspect the map again after a local transition.
    assert(ReadGuestSnapshot(g_syncRxAt+1,true,"L02",applied,received,output)==SnapshotRead::fresh);
    assert(ReadGuestSnapshot(g_syncRxAt+1,false,"L01",applied,received,output)==SnapshotRead::fresh);
    assert(ReadGuestSnapshot(g_syncRxAt+2000,true,"L01",applied,received,output)==SnapshotRead::unavailable);
    ++g_syncGeneration;
    assert(ReadGuestSnapshot(g_syncRxAt+1,true,"L01",applied,received,output)==SnapshotRead::fresh);
    --g_syncGeneration;
    ++g_syncRxAt;
    assert(ReadGuestSnapshot(g_syncRxAt+1,true,"L01",applied,received,output)==SnapshotRead::fresh);
}
int main(){
    SyncInit();char data[2048];sockaddr_in addr={};int len=sizeof(addr);
    auto next=[&](int flags){return h_recvfrom(9,data,sizeof(data),flags,(sockaddr*)&addr,&len);};
    for(int i=0;i<65;++i)input.push_back("FOCT1\n@map L01\nx 1\n");
    input.push_back(snapshot(17));input.push_back(snapshot(15));
    input.push_back("FOCS1\nseq=99999999999999\n");input.push_back("game");
    assert(next(0)==SOCKET_ERROR && WSAGetLastError()==WSAEWOULDBLOCK && textures==32);
    assert(next(0)==SOCKET_ERROR && textures==64);
    assert(next(MSG_PEEK)==4 && textures==65 && input.size()==1 && g_syncRxSeq==17);
    assert(next(0)==4 && !memcmp(data,"game",4) && g_syncNPeers==1);
    // A long wait may leave control packets as the only traffic.
    auto feed=[&](std::string msg){return SyncFilterIn(9,msg.data(),(int)msg.size(),(sockaddr*)&addr);};
    SyncPeer& peer=g_syncPeers[0];SetPositionLoad(20);
    DWORD stale=GetTickCount()-15000;peer.seen=stale;
    addr.sin_port=htons(7779);
    assert(feed("FOCR1\n0 20 L01\n") && g_syncNPeers==1 && peer.seen==stale && !g_ready[0].epoch);
    addr.sin_port=htons(7778);
    assert(feed("FOCR1\n3 20 L01 extra\n") && peer.seen==stale);
    assert(feed("FOCR1\n3 20 L01\n") && GetTickCount()-peer.seen<1000 && g_ready[0].epoch==20);
    peer.seen=stale;
    assert(feed("FOCP1\n"+std::string(220,'0')) && !g_gp[0].at && peer.seen==stale);
    assert(feed("FOCP1\n2 1 80000000 Idle 0 3\n") && peer.seen==stale);
    assert(feed("FOCP1\n2 1 3 Idle 0 3 garbage\n") && peer.seen==stale);
    assert(feed("FOCP1\n2 1 3 Idle 0 3\n") && GetTickCount()-peer.seen<1000 && g_gp[0].pid==3);
    peer.seen=stale;
    assert(feed("FOCS1\nseq=18\npartial") && g_syncRxSeq==17 && peer.seen==stale);
    assert(feed(snapshot(18)) && g_syncRxSeq==18 && GetTickCount()-peer.seen<1000);
    DWORD preserved=g_syncRxAt;
    assert(feed("FOCS1\nseq=18\nlate=1\n") && g_syncRxAt==preserved && !strstr(g_syncRx,"late"));
    // Skip 19, then deliver 21 before 20. The mailbox keeps the newest.
    assert(feed(snapshot(21)) && g_syncRxSeq==21);
    assert(feed(snapshot(20)) && g_syncRxSeq==21);
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    peer.seen=stale;
    assert(feed("FOCR1\n3 21 L01"));
    check(peer.seen==stale,"truncated ready report refreshed the route");
    peer.seen=stale;
    assert(feed("FOCR1\n+3 21 L01\n"));
    check(peer.seen==stale,"signed player ID accepted");
    assert(feed("FOCP1\n67 20 3 Idle 0 3 20:2"));
    check(g_gp[0].p[0]==2,"truncated position applied");
    assert(feed("FOCP1\n68 20 3 Idle 0 3 20:4294967302\n"));
    check(g_gp[0].p[0]==2,"out-of-range position sequence accepted");
    ++clockMs;
    assert(feed("FOCS1\nseq=22\nmap=L01\n"));
    check(g_syncRxSeq==21,"a truncated snapshot with a complete final line displaced the last usable snapshot");
    assert(feed("FOCS1\nseq=23\nmap=L01\nload=20\nrelease=19\nobj=0\n"));
    check(g_syncRxSeq==21,"a release from a different epoch replaced the active snapshot");
    assert(feed(snapshot(24,19)));
    check(g_syncRxSeq==21,"older load with a higher sequence displaced the active snapshot");
    addr.sin_port=htons(7779);
    assert(feed(snapshot(25)));
    check(g_syncRxSeq==21,"unregistered port replaced an active relay route");
    assert(feed("FOCK1\nToggle_1 0 L01 20:1\n") && feed("FOCT1\n@map L01\nx 1\n"));
    check(textures==65 && !impulses,"visuals from another endpoint entered the active queue");
    addr.sin_port=htons(7778);
    textures=impulses=0;
    assert(feed("FOCK1\nToggle_1 0 L01 20:1\n") && feed("FOCT1\n@map L01\nx 1\n"));
    check(textures==1 && impulses==1,"registered relay route lost visual messages");
    assert(feed(snapshot(26)));
    assert(feed("FOCP1\n100 20 3 Idle 0 3 20:10\n"));
    check(g_gp[0].p[0]==100,"ordered position report discarded");
    ++clockMs;
    assert(feed("FOCP1\n90 20 3 Idle 0 3 20:9\n"));
    assert(feed("FOCP1\n81 20 3 Idle 0 3 19:99\n"));
    assert(feed("FOCP1\n82 20 3 Idle 0 3 20:10\n"));
    assert(feed("FOCP1\n88 20 3 Idle 0 3\n"));
    check(g_gp[0].p[0]==100 && g_gp[0].at==clockMs-1,"late or legacy position overwrote a newer ordered sample");
    assert(feed("FOCP1\n110 20 3 Idle 0 3 20:11\n"));
    check(g_gp[0].p[0]==110,"next ordered position not accepted");
    g_gp[0]={}; // pawn replacement invalidates the usable sample, but this is the same load
    assert(feed("FOCP1\n105 20 3 Idle 0 3 20:10\n"));
    check(!g_gp[0].at,"retired report revived after an actor change");
    assert(feed("FOCP1\n120 20 3 Idle 0 3 20:12\n"));
    check(g_gp[0].p[0]==120,"new report not accepted after an actor change");
    SetPositionLoad(0);
    assert(feed("FOCP1\n120 20 3 Idle 0 3 20:12\n") && !g_gp[0].at);
    SetPositionLoad(21);
    assert(feed("FOCP1\n120 20 3 Idle 0 3 20:12\n") && !g_gp[0].at);
    assert(feed("FOCP1\n10 20 3 Idle 0 3 21:1\n") && g_gp[0].p[0]==10);
    // The game samples the clock before taking the receive lock. A network
    // thread can publish a millisecond later, while this tick is still running.
    ReceivedSnapshot race={};AppliedSnapshot empty={};
    char fresh[sizeof(g_syncRx)];memset(fresh,0x4a,sizeof(fresh));
    check(ReadGuestSnapshot(clockMs-1,true,"L01",empty,race,fresh)==SnapshotRead::fresh,
          "concurrent receive looked two seconds old");
    assert(ReadGuestSnapshot(clockMs,true,"L01",empty,race,fresh)==SnapshotRead::fresh);
    check(fresh[snapshot(26).size()+1]==0x4a,"copied unused mailbox tail");
    // A returning guest can keep the PlayerID and host socket but acquire
    // a new local relay port and restart its position counter.
    assert(feed("FOCP1\n120 20 3 Idle 0 3 21:12\n"));
    clockMs+=1000;addr.sin_port=htons(7790);
    assert(!feed("guest four") && feed("FOCP1\n400 20 3 Idle 0 4 21:55\n"));
    assert(feed("FOCP1\n999 20 3 Idle 0 3 21:99\n"));
    check(g_gp[0].p[0]==120,"another live route claimed a guest's position");
    clockMs+=9500;addr.sin_port=htons(7799);
    assert(!feed("guest three returns"));
    check(!g_gp[0].at && g_gp[1].p[0]==400,"route replacement retired the wrong guest");
    assert(feed("FOCR1\n3 21 L01\n") && feed("FOCP1\n200 20 3 Idle 0 3 21:1\n"));
    check(g_gp[0].p[0]==200,"returning guest blocked by previous connection's sequence");
    addr.sin_port=htons(7790);
    assert(feed("FOCP1\n390 20 3 Idle 0 4 21:54\n"));
    check(g_gp[1].p[0]==400,"route replacement lost a different guest's sequence");
    assert(feed("FOCP1\n410 20 3 Idle 0 4 21:56\n"));
    check(g_gp[1].p[0]==410,"other active route stopped receiving positions");
    g_gp[0]={}; // controller reset, but the order slot must stay reserved
    addr.sin_port=htons(7794);
    assert(!feed("guest five") && feed("FOCP1\n500 20 3 Idle 0 5 21:3\n"));
    addr.sin_port=htons(7799);
    assert(feed("FOCP1\n190 20 3 Idle 0 3 21:1\n") && feed("FOCP1\n200 20 3 Idle 0 3 21:2\n"));
    check(g_gp[0].p[0]==200 && g_gp[2].p[0]==500,"respawn split position slots from their ordering history");
    addr.sin_port=htons(7778);
    assert(feed("FOCP1\n990 20 3 Idle 0 3 21:100\n"));
    check(g_gp[0].p[0]==200,"packet from retired port changed a live guest");
    // A rapid reconnect may have registered its separate route while the
    // previous one was still alive. Do not lose that guest indefinitely.
    assert(!feed("guest three changes endpoint"));
    assert(feed("FOCP1\n220 20 3 Idle 0 3 21:3\n"));
    check(g_gp[0].p[0]==200,"registered port replaced an active position owner");
    clockMs+=10001;
    assert(!feed("game again") && feed("FOCR1\n3 21 L01\n"));
    assert(feed("FOCP1\n230 20 3 Idle 0 3 21:1\n"));
    check(g_gp[0].p[0]==230,"rapid reconnect never recovered after the previous route expired");
    addr.sin_port=htons(7799);
    assert(feed("FOCP1\n999 20 3 Idle 0 3 21:101\n"));
    check(g_gp[0].p[0]==230,"late packet from an old registered route changed a returning guest");
    addr.sin_port=htons(7778);
    clockMs+=10001;assert(!feed("same endpoint"));
    assert(feed("FOCP1\n240 20 3 Idle 0 3 21:1\n"));
    check(g_gp[0].p[0]==230,"a quiet period reset ordering on the same connection");
    g_guestLoadedAt=GetTickCount();assert(StoryGuestLoaded());
    SyncClosed(8);assert(g_syncSock==9 && g_gp[0].pid==3 && !g_syncGeneration);
    SyncClosed(9);assert(g_syncSock==INVALID_SOCKET && !g_syncRxSeq && !g_syncNPeers && !g_syncRx[0]);
    assert(g_syncGeneration==1 && !StoryGuestLoaded() && !g_gp[0].pid && !g_ready[0].epoch);
    input.push_back(snapshot(1));input.push_back("new");
    assert(next(0)==3 && g_syncRxSeq==1 && !memcmp(data,"new",3));
    BenchmarkReads(60);
    BenchmarkReads(144);
    if(failures)return 1;
    puts("PASS: queue saturation, peek, stale/truncated/foreign snapshots, receive race, socket reuse");
}
"""
vc=vcvars()
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'queue.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{src}" queue.cpp ws2_32.lib',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'queue.exe'],cwd=work,check=True,timeout=10)

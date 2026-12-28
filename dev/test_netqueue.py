"""Loopback queue regression. Compile real receiver and snapshot filter with deterministic datagrams."""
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
static int textures;
static bool MoviePlaying(){return false;}
static void TexSyncQueue(const char*,int){++textures;}
static void KMirrorQueue(const char*,int){}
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
static void BenchmarkReads(int fps) {
    AppliedSnapshot applied={};
    int copies=0;
    constexpr int seconds=30;
    constexpr int snapshots=4*seconds;
    int slot=-1;
    strcpy_s(g_syncRx,"FOCS1\nseq=1\n");
    for(int frame=0;frame<fps*seconds;++frame) {
        DWORD now=frame*1000u/fps;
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
            assert(!strcmp(output,g_syncRx));
            applied.stamp=received;
            strcpy_s(applied.map,"L01");
        } else {
            assert(result==SnapshotRead::unchanged && !output[0]);
        }
    }
    assert(copies==snapshots);
    printf("%d Hz, %d s: %d -> %d copies, %u -> %u bytes\n",fps,seconds,
           fps*seconds,copies,(unsigned)(fps*seconds*sizeof(g_syncRx)),(unsigned)(copies*sizeof(g_syncRx)));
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
    input.push_back("FOCS1\nseq=17\n");input.push_back("FOCS1\nseq=15\n");
    input.push_back("FOCS1\nseq=99999999999999\n");input.push_back("game");
    assert(next(0)==SOCKET_ERROR && WSAGetLastError()==WSAEWOULDBLOCK && textures==32);
    assert(next(0)==SOCKET_ERROR && textures==64);
    assert(next(MSG_PEEK)==4 && textures==65 && input.size()==1 && g_syncRxSeq==17);
    assert(next(0)==4 && !memcmp(data,"game",4) && g_syncNPeers==1);
    // A long wait may leave control packets as the only traffic.
    auto feed=[&](std::string msg){return SyncFilterIn(9,msg.data(),(int)msg.size(),(sockaddr*)&addr);};
    SyncPeer& peer=g_syncPeers[0];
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
    assert(feed("FOCS1\nseq=18\n") && g_syncRxSeq==18 && GetTickCount()-peer.seen<1000);
    DWORD preserved=g_syncRxAt;
    assert(feed("FOCS1\nseq=18\nlate=1\n") && g_syncRxAt==preserved && !strstr(g_syncRx,"late"));
    // Skip 19, then deliver 21 before 20. The mailbox keeps the newest.
    assert(feed("FOCS1\nseq=21\n") && g_syncRxSeq==21);
    assert(feed("FOCS1\nseq=20\n") && g_syncRxSeq==21);
    g_guestLoadedAt=GetTickCount();assert(StoryGuestLoaded());
    SyncClosed(8);assert(g_syncSock==9 && g_gp[0].pid==3 && !g_syncGeneration);
    SyncClosed(9);assert(g_syncSock==INVALID_SOCKET && !g_syncRxSeq && !g_syncNPeers && !g_syncRx[0]);
    assert(g_syncGeneration==1 && !StoryGuestLoaded() && !g_gp[0].pid && !g_ready[0].epoch);
    input.push_back("FOCS1\nseq=1\n");input.push_back("new");
    assert(next(0)==3 && g_syncRxSeq==1 && !memcmp(data,"new",3));
    BenchmarkReads(60);
    BenchmarkReads(144);
    puts("PASS: queue saturation, peek, stale snapshots, socket reuse");
}
"""
vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'queue.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{src}" queue.cpp ws2_32.lib',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'queue.exe'],cwd=work,check=True,timeout=10)

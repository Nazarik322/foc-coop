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
static void RecordReady(const char*,int){}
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
"""+sync[sync.index("static const char kSyncMagic"):sync.index("struct GuestReady")]+sync[sync.index("struct GuestPos"):sync.index("static int PriPlayerId")]+sync[sync.index("static void SyncInit() {"):sync.index("typedef void* (__fastcall* PFN_GRealloc")]+cpp[start:cpp.index("\n}",start)+2]+r"""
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
    SyncClosed(8);assert(g_syncSock==9);
    SyncClosed(9);assert(g_syncSock==INVALID_SOCKET && !g_syncRxSeq && !g_syncNPeers && !g_syncRx[0]);
    input.push_back("FOCS1\nseq=1\n");input.push_back("new");
    assert(next(0)==3 && g_syncRxSeq==1 && !memcmp(data,"new",3));
    puts("PASS: queue saturation, peek, stale snapshots, socket reuse");
}
"""
vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'queue.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{src}" queue.cpp ws2_32.lib',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'queue.exe'],cwd=work,check=True,timeout=10)

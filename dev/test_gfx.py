"""Compile the texture routines with synthetic objects. No game, DLL loading or network."""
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
static int visits, packets;
static bool g_texSync = true, g_syncOn = true;
static SOCKET g_syncSock = 1;
static int g_syncNPeers = 1;
static SyncPeer g_syncPeers[8];
static CRITICAL_SECTION g_syncCs;
static void Log(const char*, ...) {}
static void TickNetSpeed(const TickObjs&) {}
static void MapName(const TickObjs&, char* out, size_t n) { strcpy_s(out,n,mapName); }
static unsigned ClassIdByName(const char*) { return 12; }
static bool IsObjFast(BYTE*) { ++visits; return true; }
static bool Rd(BYTE*,int) { return true; }
static TArr* GObj() { return &arr; }
static bool ObjNameStr(BYTE*,char* name,size_t n,unsigned* num) {
    strcpy_s(name,n,"metal"); *num = 17; return true;
}
static int o_sendto(SOCKET,const char* data,int n,int,const sockaddr*,int) {
    assert(n<=1000 && !strncmp(data,"FOCT1\n@map L02\n",15)); ++packets;return n;
}
#define GetTickCount() clockMs
// TEXTURE_CODE
void enqueue(const char* line) { TexSyncQueue(line,(int)strlen(line)); }
int main() {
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
    TexForce(texture);
    for (int i=0;i<1600;i++) objects[i]=texture;
    for (int i=0;i<10;i++) {
        int previous=packets; visits=0; g_syncPeers[0].seen=clockMs;
        TickGfxSync(host);
        assert(packets-previous<=kTexPackets && visits<=kTexScan);
        clockMs+=200;
    }
    assert(packets>5);
    for(int i=0;i<80;i++){g_syncPeers[0].seen=clockMs;TickGfxSync(host);clockMs+=200;}
    TexZoneChanged();int before=packets;
    for(int i=0;i<9;i++){g_syncPeers[0].seen=clockMs;TickGfxSync(host);clockMs+=200;}
    assert(packets>before);
    DeleteCriticalSection(&g_syncCs);
    puts("PASS gfx: backlog, deduplication, delayed loads, map change, expiry, scan and send budgets");
}
'''

if __name__ == '__main__':
    root = Path(sys.argv[1] if len(sys.argv)>1 else '.')
    source = (root/'src/proxy_dinput8/gfxsync.inc').read_text(encoding='utf8')
    snippet = source[source.index('static const int kTexForcedBit'):]
    vc = Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'gfx.cpp').write_text(HARNESS.replace('// TEXTURE_CODE',snippet),encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc gfx.cpp',shell=True,cwd=d,check=True)
        subprocess.run([Path(d)/'gfx.exe'],cwd=d,check=True,timeout=10)

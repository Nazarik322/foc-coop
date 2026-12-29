"""Compile only the guest Kismet queue against fake objects. No game or Steam."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

STUB = r'''
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <unordered_map>
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
struct TickObjs { int ngame, npc; BYTE* pc[1]; };
struct TArr { int Num; void** Data; };
struct Obj { const char* name; const char* cls; };
static void* slots[16390];
static TArr data = {16385, slots};
static DWORD clockMs;
#define GetTickCount() clockMs
static const char* chapter = "L01";
static bool g_syncOn = true, g_kMirror = true, spawned = false, accept = true;
static CRITICAL_SECTION g_syncCs;
static int accepted, lastInput, scanned;
static int g_guestLoadedEpoch=1;
static LONG g_syncGeneration=0;
static bool IsObjFast(BYTE* p) { return p != nullptr; }
static bool IsLocalPC(BYTE*) { return true; }
static bool PawnOf(BYTE*) { return spawned; }
static bool TraceIsSeqOp(BYTE*) { ++scanned; return true; }
static TArr* GObj() { return &data; }
static void ObjLabel(BYTE* o, char* s, size_t n) { strcpy_s(s, n, ((Obj*)o)->name); }
static bool ClassNameOf(BYTE* o, char* s, size_t n) { strcpy_s(s, n, ((Obj*)o)->cls); return true; }
static void MapName(const TickObjs&, char* s, size_t n) { strcpy_s(s, n, chapter); }
static bool KpImpulse(BYTE*, int i, const char*) {
    if (!accept) return false;
    ++accepted; lastInput = i; return true;
}
static void Log(const char*, ...) {}
'''
TEST = r'''
static void send(const char* body) {
    std::string msg = std::string("FOCK1\n") + body + "\n";
    KMirrorQueue(msg.c_str(), (int)msg.size());
}
static void tick(DWORD elapsed=300) {
    clockMs += elapsed;
    TickObjs t = {0, 1, {(BYTE*)&data}};
    TickKMirrorGuest(t);
}
int main() {
    InitializeCriticalSection(&g_syncCs);
    Obj toggle = {"Toggle_1", "SeqAct_ToggleHidden"};
    Obj tex = {"Texture_2", "SeqAct_ForceActorMipsResident"};
    Obj shake = {"Shake_3", "SeqAct_CameraShake"};
    Obj other = {"Unrelated_1", "SeqAct_SetMaterial"};
    for (auto& slot : slots) slot = &other;
    slots[16384] = &toggle;
    send("Toggle_1 0 L01"); tick();
    send("Toggle_1 1 L01"); tick();
    assert(!scanned && !accepted);
    spawned = true; tick();
    assert(scanned == 8192 && !accepted);
    tick(); tick();
    assert(accepted == 1 && lastInput == 1);
    send("Texture_2 0 L01"); tick();
    slots[3] = &tex;
    int before = scanned;
    for (int i=0; i<10; ++i) tick(10);
    assert(scanned == before);
    accept = false; tick(1800); tick(); tick();
    assert(accepted == 1);
    accept = true; tick();
    assert(accepted == 2 && lastInput == 0);
    slots[3] = &other;
    send("Texture_2 0 L01"); tick();
    assert(accepted == 2);
    chapter = "L02"; slots[3] = &tex;
    tick(2000); tick(); tick();
    assert(accepted == 2);
    send("Texture_2 0 L03"); tick();
    chapter = "L03"; tick(); tick(); tick();
    assert(accepted == 3);
    send("Shake_3 0 L03"); tick();
    slots[1] = &shake; tick(2000); tick(); tick();
    assert(accepted == 3);
    send("Texture_2 0 L04"); tick();
    tick(31000); chapter = "L04"; tick();
    assert(accepted == 3);
    for (int i=0; i<300; ++i) send("Toggle_1 1 L04");
    assert(g_kmHead - g_kmTail == 256);
    ++g_guestLoadedEpoch;tick();
    assert(g_kmHead==g_kmTail && accepted==3);
    Obj duplicate = {"Toggle_1", "SeqAct_ToggleHidden"};
    slots[1] = &duplicate;
    send("Toggle_1 0 L04"); tick();
    assert(accepted==3); // partial scan has seen only the first copy
    tick(); tick();
    assert(accepted==3); // both packages contain this label
    slots[1] = &other;
    tick(1800); tick(); tick();
    assert(accepted==4 && lastInput==0);
    // A second streamed package may occupy an existing slot after the
    // first successful match. No map, epoch or array size has changed.
    slots[1] = &duplicate;
    send("Toggle_1 1 L04"); tick(); tick(); tick();
    if(accepted!=4) {puts("FAIL: cached visual label reused after duplicate streamed in");return 1;}
    slots[1] = &other; tick(1800); tick(); tick();
    assert(accepted==5 && lastInput==1);
    puts("PASS: revalidate a previously unique label after slot reuse");
    // Streaming can grow GObjects for several consecutive ticks. Keep
    // advancing through the old range and check the appended slots too.
    send("Toggle_1 0 L04"); tick();
    int start=scanned;
    slots[data.Num++] = &duplicate; tick();
    slots[data.Num++] = &other; tick();
    assert(accepted==5 && scanned-start==8195);
    data.Num=16385;tick();tick();tick();
    assert(accepted==6 && lastInput==0);
    puts("PASS: scan growth, a duplicate in the new tail and recovery after shrink");
    DeleteCriticalSection(&g_syncCs);
}
'''

def main(root):
    source = (root/'src/proxy_dinput8/kmirror.inc').read_text(encoding='utf8')
    queue = source[source.index('struct KmPacket '):]
    vs = Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio'
    vc = subprocess.check_output([vs/'Installer/vswhere.exe', '-latest', '-products', '*',
                                  '-find', r'VC\Auxiliary\Build\vcvars32.bat'], text=True).strip()
    if not vc:
        raise RuntimeError('Visual C++ x86 Build Tools required')
    with tempfile.TemporaryDirectory() as work:
        (Path(work)/'stream.cpp').write_text(STUB+queue+TEST, encoding='utf8')
        (Path(work)/'test.cmd').write_text(
            f'@echo off\ncall "{vc}" >nul || exit /b 1\n'
            'cl /nologo /EHsc /utf-8 /W3 stream.cpp || exit /b 1\nstream.exe\n')
        subprocess.run(['cmd.exe','/d','/c','test.cmd'], cwd=work, check=True, timeout=60)
    print('PASS: sublevel retry, duplicate labels, load gating, slot reuse, map changes, TTL, bounded queue')

if __name__ == '__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.'))

"""Compile only the guest Kismet queue against fake objects. No game or Steam."""
from pathlib import Path
from support import vcvars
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
static int slotsRead;
struct SlotTable {
    void** values;
    explicit operator bool() const {return values!=nullptr;}
    void* operator[](int index)const {++slotsRead;return values[index];}
};
struct TArr { int Num; SlotTable Data; };
struct Obj {
    const char* name; unsigned packed; const char* cls;
    Obj(const char* label,const char* type,unsigned number=0):name(label),packed(number),cls(type){}
};
static void* slots[16390];
static TArr data = {16385, slots};
static DWORD clockMs;
#define GetTickCount() clockMs
static const char* chapter = "L01";
static bool g_syncOn = true, g_kMirror = true, spawned = false, accept = true;
static CRITICAL_SECTION g_syncCs;
static int accepted, lastInput, scanned, labels;
static bool loading;
static bool StoryLoadBlocked(){return loading;}
static int g_guestLoadedEpoch=1;
static LONG g_syncGeneration=0,g_loadedGeneration=0;
static bool IsObjFast(BYTE* p) { return p != nullptr; }
static bool IsLocalPC(BYTE*) { return true; }
static bool PawnOf(BYTE*) { return spawned; }
static bool TraceIsSeqOp(BYTE*) { ++scanned; return true; }
static TArr* GObj() { return &data; }
static void ObjLabel(BYTE* o, char* s, size_t n) { ++labels;strcpy_s(s, n, ((Obj*)o)->name); }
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
static int syncCalls;
static void TickSync(const TickObjs&){++syncCalls;loading=true;++g_guestLoadedEpoch;}
static void TickKMirror(const TickObjs& t){if(!t.ngame) TickKMirrorGuest(t);}
static void TimedPart(const char*,void(*run)(const TickObjs&),const TickObjs& t){run(t);}
static void frame(const TickObjs& t) {
    // Insert the actual snapshot/mirror dispatch in production order.
}
int main() {
    InitializeCriticalSection(&g_syncCs);
    Obj toggle = {"Toggle_1", "SeqAct_ToggleHidden"};
    Obj tex = {"Texture_2", "SeqAct_ForceActorMipsResident"};
    Obj shake = {"Shake_3", "SeqAct_CameraShake"};
    Obj other = {"Unrelated_8999", "SeqAct_SetMaterial",9000};
    for (auto& slot : slots) slot = &other;
    slots[16384] = &toggle;
    send("Toggle_1 0 L01"); tick();
    send("Toggle_1 1 L01"); tick();
    assert(!slotsRead && !scanned && !accepted);
    spawned = true; tick();
    assert(slotsRead == 8192 && !accepted);
    tick(); tick();
    assert(accepted == 1 && lastInput == 1);
    int baselineCalls=labels,baselineClasses=scanned;
    send("Texture_2 0 L01"); tick();
    tick(10); tick(10); // finish its first lookup with the asset still absent
    slots[3] = &tex;
    int before = slotsRead;
    for (int i=0; i<10; ++i) tick(10);
    assert(slotsRead == before);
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
    int start=slotsRead;
    slots[data.Num++] = &duplicate; tick();
    slots[data.Num++] = &other; tick();
    assert(accepted==5 && slotsRead-start==8195);
    data.Num=16385;tick();tick();tick();
    assert(accepted==6 && lastInput==0);
    puts("PASS: scan growth, a duplicate in the new tail and recovery after shrink");
    int failed=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failed;}};
    printf("Label reads for one requested op among 16385 objects: %d\n",baselineCalls);
    printf("Class checks for one requested op among 16385 objects: %d\n",baselineClasses);
    check(baselineClasses<=3,"checked every unrelated class before its packed name");
    check(baselineCalls<=3,"looked up every unrelated operation label");
    auto drain=[](){tick(1700);tick(10);tick(10);tick(300);};
    int old=accepted;
    send("Toggle_1 1 L04 2:12");send("Toggle_1 0 L04 2:11");drain();
    check(accepted==old+1 && lastInput==1,"reordered toggle replaced the newer state");
    old=accepted;
    send("Toggle_1 1 L04 2:12");drain();
    check(accepted==old,"applied duplicate visual impulse twice");
    old=accepted;send("Toggle_1 0 L04 1:55");drain();
    check(accepted==old,"old load applied after a checkpoint on the same map");
    old=accepted;send("Toggle_1 0 L04 3:1");drain();
    check(accepted==old,"future load applied before its own ready state");
    // Streaming can briefly hide the map name before the next snapshot.
    chapter="";tick(300);chapter="L04";
    loading=true;++g_guestLoadedEpoch;drain();
    check(accepted==old,"guest visual changed while still loading");
    loading=false;drain();
    check(accepted==old+1 && lastInput==0,"early packet lost when the new snapshot arrived");
    old=accepted;
    send("Toggle_1 1 L04 3:2");++g_syncGeneration;g_loadedGeneration=g_syncGeneration;send("Toggle_1 0 L04 3:1");
    drain();
    check(accepted==old+1 && lastInput==0,"socket rotation discarded the new connection's first message");
    slots[1]=&shake; old=accepted;
    send("Shake_3 0 L04 3:2");tick(10);tick(10);tick(10);
    check(accepted==old+1,"short-lived shake blocked by an unrelated missing-label cooldown");
    send("Shake_3 0 L04 3:2");drain();
    check(accepted==old+1,"duplicate or missing shake after a fresh scan");
    old=accepted;
    send("Toggle_1 1 L04 3:2 extra");send("Toggle_1 1 L04 bogus");
    send("Toggle_1 1 L04 3:4294967298");send("Toggle_1 +1 L04 3:2");drain();
    check(accepted==old,"malformed suffix treated as a valid impulse");
    // The final scan slice coincides with the new unreleased checkpoint.
    // Old visual work must not run while the new world is being populated.
    send("Toggle_1 0 L04 3:3");tick(10);tick(10);
    frame({0,1,{(BYTE*)&data}});
    check(syncCalls==1 && accepted==old && loading,"guest applied the old impulse before its new load");
    frame({1,1,{(BYTE*)&data}});
    check(syncCalls==2,"host must also dispatch sync exactly once");
    // The new connection's first state can arrive before its snapshot.
    // Its epoch may be lower than the old host's final epoch.
    old=accepted;
    ++g_syncGeneration;loading=true;
    send("Toggle_1 1 L04 1:1");tick(10);tick(10);
    check(accepted==old,"applied new connection state before its load was known");
    g_guestLoadedEpoch=1;g_loadedGeneration=g_syncGeneration;loading=false;drain();
    check(accepted==old+1 && lastInput==1,"early lower epoch was compared against a previous connection");
    // One dispatch may consume 16 valid tagged records and leave an old
    // untagged one in the same queue. It still belongs to the old load.
    old=accepted;
    for(int i=1;i<=16;++i)send(("Toggle_1 0 L04 2:"+std::to_string(i)).c_str());
    send("Toggle_1 1 L04");
    g_guestLoadedEpoch=2;
    drain();drain();
    check(accepted==old+1 && lastInput==0,"untagged tail crossed the 16-record load boundary");
    old=accepted;loading=true;
    send("Toggle_1 1 L04 2:17");tick();
    chapter="";tick();chapter="L05";tick();
    chapter="L04";loading=false;drain();
    check(accepted==old,"blank frame hid a real chapter departure and revived an old impulse");
    if(failed)return 1;
    puts("PASS: bounded label reads, order, duplicate, early arrival, release, epoch and connection validation");
    DeleteCriticalSection(&g_syncCs);
}
'''

def main(root):
    source = (root/'src/proxy_dinput8/kmirror.inc').read_text(encoding='utf8')
    sync = (root/'src/proxy_dinput8/sync.inc').read_text(encoding='utf8')
    names = sync[sync.index("struct StoryLabelFilter"):sync.index("struct StoryActivity")]
    fields = sync[sync.index("template<size_t N,size_t M>"):sync.index("static bool RecordReady")]
    queue = names + fields + source[source.index('struct KmPacket '):]
    tick=(root/'src/proxy_dinput8/gametick.inc').read_text(encoding="utf-8")
    dispatch="\n".join(line for line in tick.splitlines() if 'TimedPart("TickSync"' in line or 'TimedPart("TickKMirror"' in line)
    test=TEST.replace('// Insert the actual snapshot/mirror dispatch in production order.',dispatch)
    vc = vcvars()
    with tempfile.TemporaryDirectory() as work:
        (Path(work)/'stream.cpp').write_text(STUB+queue+test, encoding='utf8')
        (Path(work)/'test.cmd').write_text(
            f'@echo off\ncall "{vc}" >nul || exit /b 1\n'
            'cl /nologo /EHsc /utf-8 /W3 stream.cpp || exit /b 1\nstream.exe\n')
        subprocess.run(['cmd.exe','/d','/c','test.cmd'], cwd=work, check=True, timeout=60)
    print('PASS: sublevel retry, duplicate labels, load gating, slot reuse, map changes, TTL, bounded queue')

if __name__ == '__main__':
    main(Path(sys.argv[1] if len(sys.argv)>1 else '.'))

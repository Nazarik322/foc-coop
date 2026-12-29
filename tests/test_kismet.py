"""Replay streamed UE3 sequence slots and fuse telemetry on dummy objects."""
from pathlib import Path
import subprocess
import sys
import tempfile

from support import vcvars

STUB = r"""
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>
static DWORD clockMs=10000;
#define GetTickCount() clockMs
static LONG g_syncGeneration=1;
static int g_readyEpoch=10,g_guestLoadedEpoch=10;
static bool g_ptrace=true,g_kMirror=true,g_chapterSync=true;
static DWORD g_scriptDownAt;
static int g_chapSeq,g_chapNum,ncrates;
static unsigned crateClass;
static bool fuseActorClass[8192];
static BYTE data[9][512]={};
struct TickObjs {int ngame,npc; BYTE* pc[1];BYTE* game[2];};
struct TArr {void** Data; int Num;};
static void* slots[3]={data[0],data[1],data[2]};
static TArr table={slots,3};
static TArr* GObj(){return &table;}
static std::string logText;
static int fired;
static void Log(const char* fmt,...){
    char row[1024]={};va_list args;va_start(args,fmt);vsprintf_s(row,fmt,args);va_end(args);
    logText+=row;logText+='\n';
}
static bool has(const char* value){return logText.find(value)!=std::string::npos;}
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool ProbeObject(BYTE* p){return IsObjFast(p);}
static bool Rd(const void* p,int){return p!=nullptr;}
static bool IsLocalPC(BYTE*){return true;}
static BYTE* PawnOf(BYTE*){return data[4];}
static bool TraceIsSeqOp(BYTE* p){return p!=data[2];}
static int TraceCount(BYTE* p){return p[0];}
static unsigned traceVersion;
static unsigned TraceVersion(BYTE*){return traceVersion;}
static void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,"L01_TheExodus_BASE_m");}
static bool ClassNameOf(BYTE* p,char* out,size_t n){
    return strcpy_s(out,n,p==data[2]?"TnInteractFuseBox":p==data[6]?"TnWeaponFuse":
        *(unsigned*)(p+4)==3286?"SeqAct_GiveInventory":"SeqAct_DestroyInventoryWeapons")==0;
}
static bool ObjNameStr(BYTE* p,char* out,size_t n){return ClassNameOf(p,out,n);}
static void ObjLabel(BYTE* p,char* out,size_t n){ClassNameOf(p,out,n);}
static unsigned ClassIdByName(const char*){return 0;}
static int fields;
static int InventoryObjectField(const char*,const char* key){
    ++fields;
    return !strcmp(key,"InvManager")?256:!strcmp(key,"InventoryChain")?260:264;
}
static void WatchCrate(BYTE*){}
static void TickCrates(const TickObjs&,DWORD,bool){}
static int KMirrorInput(BYTE*,const char*){return -1;}
static void KMirrorHostOp(BYTE*,const char*){++fired;}
static void SceneNoteOp(const TickObjs&,BYTE*,const char*){}
struct Activity {void note(const char*){}};
static Activity storyActivity,previewEvents;
"""

CLASS_TEST = r"""
namespace types {
static BYTE* g_classObjById[8192];
static int g_classNameById[8192];
static const char* typeName;
static int names;
static bool registered=true;
static bool RegisteredClassCurrent(unsigned cid){return registered && g_classObjById[cid]!=nullptr;}
static bool ClassNameOf(BYTE*,char* label,size_t n){++names;return strcpy_s(label,n,typeName)==0;}
struct Prop {int off;};
static Prop g_tpTrigCount;
static bool MirrorPropFind(const char*,const char*,Prop&){return false;}
// Insert the production sequence classifier here.
template<class Check> void run(Check check) {
    BYTE op[256]={}, cls[2]={};
    *(unsigned*)(op+0x14)=17;*(int*)(op+0x70)=3;*(int*)(op+0x84)=12;
    g_classObjById[17]=cls;g_classNameById[17]=12;typeName="SeqAct_SetCurrentObjective";
    check(TraceIsSeqOp(op) && TraceCount(op)==3,"initial sequence action");
    for(int i=0;i<20000;++i) TraceIsSeqOp(op);
    check(names==1,"resolved the same class name for every operation");
    typeName="TnInteractFuseBox";++g_classNameById[17];
    check(!TraceIsSeqOp(op) && fuseActorClass[17],"class reused for a fuse box");
    typeName="SeqEvent_Touch";++g_classNameById[17];
    check(!TraceIsSeqOp(op) && !fuseActorClass[17],"stale event offset used before reflection arrived");
    g_tpTrigCount.off=0x84;
    check(TraceIsSeqOp(op) && TraceCount(op)==12,"late TriggerCount was not observed");
    registered=false;
    check(!TraceIsSeqOp(op),"retired class still considered executable");
    registered=true;typeName="SeqAct_Interp";g_classObjById[17]=cls+1;
    check(TraceIsSeqOp(op) && TraceCount(op)==3,"class pointer changed but retained event offset");
}
}
"""

CASES = r"""
int main(){
    TickObjs t={1,1,{data[3]},{data[7]}};
    *(unsigned*)(data[0]+4)=*(unsigned*)(data[1]+4)=3286;
    *(unsigned*)(data[0]+0x18)=1;*(unsigned*)(data[1]+0x18)=2;
    *(unsigned*)(data[2]+0x14)=11;fuseActorClass[11]=true;
    *(BYTE**)(data[4]+256)=data[5];*(BYTE**)(data[5]+260)=data[6];
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    types::run(check);
    progressStamp={9,91,1,1,clockMs,false};
    TickKismetLog(t);
    check(!has("epoch=10 seq=91") && has("fuse mode=host epoch=10 seq=0"),"previous load stamped on fuse baseline");
    check(has("watch=1") && has("watch=2"),"same-label operations cannot be distinguished");
    check(has("boxes=1 hidden=0") && !fired,"baseline replayed or missing box");
    progressStamp={10,92,1,1,clockMs,false};
    logText.clear();
    clockMs+=250;
    // The slot and address survive, but the object is different.
    *(unsigned*)(data[0]+4)=6929;data[0][0]=4;
    TickKismetLog(t);
    check(fired==0,"previous occupant's activation count fired a replacement script");
    check(has("baseline=1 op=SeqAct_DestroyInventoryWeapons_6928"),"new occupant has no baseline");
    logText.clear();fired=0;
    ++data[0][0];clockMs+=250;TickKismetLog(t);
    check(fired==1 && has("epoch=10 seq=92 baseline=0"),"genuine activation was lost");
    // Reordering streamed game objects must not reset the running baseline.
    fired=0;logText.clear();++data[0][0];t.ngame=2;t.game[1]=data[7];t.game[0]=data[8];
    clockMs+=250;TickKismetLog(t);
    check(fired==1 && !has("baseline=1"),"streamed GameInfo order suppressed an activation");
    t.ngame=1;t.game[0]=data[7];t.game[1]=nullptr;
    fired=0;logText.clear();
    *(unsigned*)(data[1]+0x18)=27;data[1][0]=5;clockMs+=250;TickKismetLog(t);
    check(fired==0,"changed UE3 object index reused stale activation count");
    logText.clear();clockMs+=6000;TickKismetLog(t);
    check(!has("epoch=10 seq=92"),"expired sequence recorded as current");
    clockMs+=6000;TickKismetLog(t);
    check(has("carried=1 fields=1"),"inventory chain unreadable after property discovery");
    logText.clear();t.ngame=0;TickKismetLog(t);
    check(has("fuse mode=guest epoch=10 seq=0"),"role change hidden by sampling throttle");
    t.ngame=1;g_readyEpoch=11;logText.clear();clockMs+=250;
    progressStamp={11,12,1,0,clockMs,false};TickKismetLog(t);
    check(!has("epoch=11 seq=12"),"previous connection stamped on new fuse event");
    // Sequence capacity must not prevent counting an actor after the last operation.
    fired=0;++traceVersion;++data[0][0];clockMs+=250;TickKismetLog(t);
    check(!fired,"old counter replayed when the sequence class was reloaded");
    std::vector<std::vector<BYTE>> many(12000,std::vector<BYTE>(64));
    std::vector<void*> crowded;
    for(auto& obj:many)crowded.push_back(obj.data());
    crowded.back()=data[2];table={crowded.data(),(int)crowded.size()};
    logText.clear();++g_readyEpoch;clockMs+=250;TickKismetLog(t);
    check(has("at_limit=0"),"incomplete observation below the tracking limit");
    crowded.back()=many.back().data();crowded.push_back(data[2]);
    table={crowded.data(),(int)crowded.size()};
    logText.clear();clockMs+=250;TickKismetLog(t);
    check(has("at_limit=1"),"hitting the tracking limit without changing box count was not reported");
    check(has("boxes=1 hidden=0"),"sequence cap hid the remaining fuse actors");
    if(failures)return 1;
    puts("PASS: Kismet class and slot reuse, late TriggerCount, bounded tracking and fresh fuse sequences");
}
"""


def main(root):
    src = root / "src/proxy_dinput8"
    sync = (src / "sync.inc").read_text(encoding="utf-8")
    trace = (src / "trace.inc").read_text(encoding="utf-8")
    gameplay = (src / "gametick.inc").read_text(encoding="utf-8")
    objects = gameplay[gameplay.index("struct StoryObject"):gameplay.index("// Offsets discovered")]
    stamp = sync[sync.index("struct ProgressStamp"):sync.index("struct ReceivedSnapshot")]
    tracker = trace[trace.index("struct FuseFields"):trace.index("// ---", trace.index("static void TickKismetLog"))]
    classifier=trace[trace.index("// ---",trace.index("static void KMirrorHostOp")):trace.index("// Host-only sharing")]
    types=CLASS_TEST.replace("// Insert the production sequence classifier here.",classifier)
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / "tracker.cpp").write_text(STUB+objects+stamp+tracker+types+CASES, encoding="utf-8")
        subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc tracker.cpp',
                       cwd=work, shell=True, check=True, timeout=60)
        subprocess.run([Path(work)/"tracker.exe"], cwd=work, check=True, timeout=10)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve())

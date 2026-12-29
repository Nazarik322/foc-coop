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
static const void* missing;
static bool Rd(const void* p,int){return p && p!=missing;}
static bool local=true,cutscene=false,worldReady=true,title=false;
static bool IsLocalPC(BYTE*){return local;}
static bool SceneScripted(BYTE*){return cutscene;}
static bool AbilityProps(){return true;}
static unsigned ReadActions(BYTE*){return 17;}
static bool cold=false,partial=false,unknownClass=false;
static int weaponLookups;
static int PawnWeaponField(){++weaponLookups;return cold?0:272;}
static BYTE* PawnOf(BYTE*){return data[4];}
static bool TraceIsSeqOp(BYTE* p){return p!=data[2];}
static int TraceCount(BYTE* p){return missing==p+0x70?-1:p[0];}
static unsigned traceVersion;
static unsigned TraceVersion(BYTE*){return traceVersion;}
static void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,worldReady?"L01_TheExodus_BASE_m":"");}
static bool ClassNameOf(BYTE* p,char* out,size_t n){
    if(unknownClass && p==data[6])return false;
    if(title && p==data[1])return strcpy_s(out,n,"TnSeqAct_SetChapter")==0;
    return strcpy_s(out,n,p==data[2]?"TnInteractFuseBox":p==data[6]?"TnWeaponFuse":
        *(unsigned*)(p+4)==3286?"SeqAct_GiveInventory":"SeqAct_DestroyInventoryWeapons")==0;
}
static bool ObjNameStr(BYTE* p,char* out,size_t n){return ClassNameOf(p,out,n);}
static void ObjLabel(BYTE* p,char* out,size_t n){ClassNameOf(p,out,n);}
static unsigned ClassIdByName(const char*){return 0;}
static int fields;
static int InventoryObjectField(const char*,const char* key){
    ++fields;
    if(cold && (!partial || !strcmp(key,"InventoryChain")))return 0;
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
static BYTE fields[2][80];
static void* rows[]={fields[0],fields[1]};
static TArr metadata={rows,2};
static TArr* GObj(){return &metadata;}
static int visits;
static const unsigned kGNamesRva=0;
static bool NameCandidate(const TArr*,BYTE* p,const char*,int){++visits;return p[0]==1;}
static bool MirrorOuterIs(BYTE* p,const char*){return p[1]==1;}
static bool ObjNameStr(BYTE*,char* label,size_t n,unsigned* index){
    *index=0;return strcpy_s(label,n,"TriggerCount")==0;
}
static bool ClassNameOf(BYTE* p,char* label,size_t n){
    if(p==fields[0] || p==fields[1])return strcpy_s(label,n,p[2]?"BoolProperty":"IntProperty")==0;
    ++names;return strcpy_s(label,n,typeName)==0;
}
// Insert the production metadata resolver here.
static MirrorProp g_tpTrigCount;
// Insert the production sequence classifier here.
template<class Check> void run(Check check) {
    BYTE op[256]={}, cls[2]={};
    *(unsigned*)(op+0x14)=17;*(int*)(op+0x70)=3;*(int*)(op+0x84)=12;
    g_classObjById[17]=cls;g_classNameById[17]=12;typeName="SeqAct_SetCurrentObjective";
    check(TraceIsSeqOp(op) && TraceCount(op)==3,"initial sequence action");
    *(int*)(op+0x70)=-7;
    check(TraceCount(op)==-1,"malformed activation count not marked unavailable");
    *(int*)(op+0x70)=3;
    SYSTEM_INFO system;GetSystemInfo(&system);
    // Keep the object header readable across a gap in its counter page.
    BYTE* pages=(BYTE*)VirtualAlloc(nullptr,2*system.dwPageSize,MEM_RESERVE,PAGE_NOACCESS);
    if(!pages || !VirtualAlloc(pages,system.dwPageSize,MEM_COMMIT,PAGE_READWRITE)) {
        check(false,"could not allocate synthetic counter pages");return;
    }
    BYTE* edge=pages+system.dwPageSize-0x70;
    *(unsigned*)(edge+0x14)=17;
    int observed=0;
    __try {observed=TraceCount(edge);}
    __except(EXCEPTION_EXECUTE_HANDLER){observed=-2;}
    check(observed==-1,"unreadable counter escaped the observation");
    VirtualFree(pages,0,MEM_RELEASE);
    for(int i=0;i<20000;++i) TraceIsSeqOp(op);
    check(names==1,"resolved the same class name for every operation");
    typeName="TnInteractFuseBox";++g_classNameById[17];
    check(!TraceIsSeqOp(op) && fuseActorClass[17],"class reused for a fuse box");
    typeName="SeqEvent_Touch";++g_classNameById[17];
    DWORD before=clockMs;
    check(!TraceIsSeqOp(op) && !fuseActorClass[17],"stale event offset used before reflection arrived");
    for(int i=0;i<20000;++i)TraceIsSeqOp(op);
    clockMs+=4999;TraceIsSeqOp(op);
    check(visits==2,"missing metadata scanned more than once per retry interval");
    ++clockMs;fields[0][0]=1;*(unsigned*)(fields[0]+0x30)=0x90u<<20;
    check(!TraceIsSeqOp(op) && visits==4,"unrelated TriggerCount accepted");
    fields[0][1]=fields[0][2]=1;clockMs+=5000;
    check(!TraceIsSeqOp(op),"non-integer TriggerCount accepted");
    fields[0][2]=0;
    for(unsigned off:{0x70u,0x85u}){
        *(unsigned*)(fields[0]+0x30)=off<<20;clockMs+=5000;
        check(!TraceIsSeqOp(op),"overlapping or unaligned counter accepted");
    }
    *(unsigned*)(fields[0]+0x30)=0x90u<<20;
    fields[1][0]=fields[1][1]=1;*(unsigned*)(fields[1]+0x30)=0x84u<<20;
    clockMs+=5000;check(!TraceIsSeqOp(op),"conflicting owner fields picked the larger offset");
    *(unsigned*)(fields[0]+0x30)=0x84u<<20;missing=fields[1]+0x30;
    clockMs+=5000;check(!TraceIsSeqOp(op),"unreadable duplicate treated as agreement");
    missing=nullptr;clockMs+=5000;
    check(TraceIsSeqOp(op) && TraceCount(op)==12,"late TriggerCount was not observed");
    check(visits==14,"metadata was cached before validation or repeatedly scanned");
    clockMs=before;
    registered=false;
    check(!TraceIsSeqOp(op),"retired class still considered executable");
    registered=true;typeName="SeqAct_Interp";g_classObjById[17]=cls+1;
    check(TraceIsSeqOp(op) && TraceCount(op)==3,"class pointer changed but retained event offset");
}
}
"""

CASES = r"""
int main(int argc,char**){
    TickObjs t={1,1,{data[3]},{data[7]}};
    *(unsigned*)(data[0]+4)=*(unsigned*)(data[1]+4)=3286;
    *(unsigned*)(data[0]+0x18)=1;*(unsigned*)(data[1]+0x18)=2;
    *(unsigned*)(data[2]+0x14)=11;fuseActorClass[11]=true;
    *(BYTE**)(data[4]+256)=data[5];*(BYTE**)(data[5]+260)=data[6];
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    if(argc>1) {
        cold=true;partial=argc>2;
        for(int i=0;i<3;++i){AuditEquipment(t);TickKismetLog(t);clockMs+=200;}
        check(fields==3 && weaponLookups==1,"unexpected reflection calls on cold start");
        cold=false;++g_readyEpoch;logText.clear();
        for(int i=0;i<3;++i){AuditEquipment(t);TickKismetLog(t);clockMs+=200;}
        check(fields==(partial?4:6) && has("carried=1 fields=1"),"wrong fuse discovery budget after restart");
        check(weaponLookups==2 && has("weapon=none"),"cold lookup delayed equipment after restart");
        int previousFields=fields,previousLookups=weaponLookups;
        ++g_readyEpoch;AuditEquipment(t);TickKismetLog(t);
        check(fields==previousFields && weaponLookups==previousLookups,"successful reflection repeated on restart");
        return failures?1:0;
    }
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
    check(fields==3 && has("carried=1 fields=1"),"cold inventory discovery missed first half-second");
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
    // A missing map name between scans must neither erase the baseline nor
    // guess that an operation belongs to the last known map.
    worldReady=false;logText.clear();++data[0][0];clockMs+=250;TickKismetLog(t);
    check(!fired && !has("kismet: new map"),"temporary map gap discarded active counters");
    worldReady=true;clockMs+=250;TickKismetLog(t);
    check(fired==1,"same-world event lost during an empty map frame");
    title=true;
    for(float number:{0.f,1.5f,14.f,1.e29f}) {
        *(float*)(data[1]+0x8c)=number;
        ++data[1][0];clockMs+=250;TickKismetLog(t);
    }
    missing=data[1]+0x8c;*(float*)(data[1]+0x8c)=9;
    ++data[1][0];clockMs+=250;TickKismetLog(t);
    check(!g_chapSeq,"out-of-range or unreadable chapter escaped into a snapshot");
    missing=nullptr;++data[1][0];clockMs+=250;TickKismetLog(t);
    check(g_chapSeq==1 && g_chapNum==9,"valid replacement chapter was suppressed");
    title=false;
    logText.clear();++g_readyEpoch;clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(has("epoch=12 seq=0") && has("weapon=none"),"wrong equipment baseline before first snapshot");
    progressStamp={12,44,1,1,clockMs,false};
    logText.clear();clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(has("fuse mode=host epoch=12 seq=44") && has("equipment role=host index=0 epoch=12 seq=44"),
          "first fresh snapshot had no current observation");
    logText.clear();++data[4][0x18];clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(has("fuse mode=host") && has("equipment role=host"),"new pawn at old address hidden");
    logText.clear();++data[3][4];clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(has("fuse mode=host") && has("equipment role=host"),"new controller at old address hidden");
    logText.clear();local=false;cutscene=true;clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(has("local=0 pawn=1 carried=1") && has("actions=17 scene=1"),"local or scene change hidden");
    logText.clear();missing=data[4]+272;clockMs+=300;AuditEquipment(t);
    check(has("weapon=unknown"),"missing weapon field looked like no weapon");
    logText.clear();missing=nullptr;clockMs+=300;AuditEquipment(t);
    check(has("weapon=none"),"readable empty weapon field hidden");
    *(BYTE**)(data[4]+272)=data[6];unknownClass=true;
    logText.clear();clockMs+=300;AuditEquipment(t);
    check(has("weapon=unknown"),"unresolved weapon class looked like an empty field");
    logText.clear();clockMs+=300;AuditEquipment(t);
    check(!has("equipment role="),"unresolved class spammed equipment observations");
    unknownClass=false;clockMs+=300;AuditEquipment(t);
    check(has("weapon=TnWeaponFuse"),"late weapon class hidden until heartbeat");
    logText.clear();++data[6][4];clockMs+=300;AuditEquipment(t);
    check(has("weapon=TnWeaponFuse"),"replacement weapon at same address hidden");
    logText.clear();clockMs+=300;TickKismetLog(t);AuditEquipment(t);
    check(!has("fuse mode=") && !has("equipment role=") && fields==3,"unchanged observations spammed or rescanned");
    logText.clear();++g_syncGeneration;TickKismetLog(t);AuditEquipment(t);
    check(has("fuse mode=host epoch=12 seq=0") && has("equipment role=host index=0 epoch=12 seq=0"),
          "same-frame reconnect kept a stale equipment sample");
    fired=0;logText.clear();missing=data[0]+0x70;clockMs+=250;TickKismetLog(t);
    check(!has("count=-1"),"unreadable counter became a sampled activation");
    missing=nullptr;data[0][0]=0;clockMs+=250;TickKismetLog(t);
    check(!fired && has("baseline=1"),"invalid counter recovery replayed a script");
    fired=0;++data[0][0];clockMs+=250;TickKismetLog(t);
    check(fired==1,"first actual rise after counter recovery was lost");
    ++g_readyEpoch;fired=0;logText.clear();missing=data[0]+0x70;clockMs+=250;TickKismetLog(t);
    check(!has("count=-1"),"unreadable initial counter became a checkpoint baseline");
    missing=nullptr;++data[0][0];clockMs+=250;TickKismetLog(t);
    check(!fired,"unreadable initial counter replayed on recovery");
    std::vector<void*> shrinking(20015,nullptr);
    shrinking[19000]=data[2];table={shrinking.data(),(int)shrinking.size()};
    logText.clear();++g_readyEpoch;clockMs+=250;TickKismetLog(t);
    check(!has("fuse_scan"),"partial scan announced as complete");
    table.Num=1;clockMs+=250;TickKismetLog(t);
    check(has("boxes=0 hidden=0") && !has("boxes=1 hidden=0"),"retired actors counted in a smaller world");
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
    mirror = (src / "mirror.inc").read_text(encoding="utf-8")
    gameplay = (src / "gametick.inc").read_text(encoding="utf-8")
    objects = gameplay[gameplay.index("struct StoryObject"):gameplay.index("// Offsets discovered")]
    stamp = sync[sync.index("struct ProgressStamp"):sync.index("struct ReceivedSnapshot")]
    tracker = trace[trace.index("static void AuditEquipment"):trace.index("// ---", trace.index("static void TickKismetLog"))]
    classifier=trace[trace.index("// ---",trace.index("static void KMirrorHostOp")):trace.index("// Host-only sharing")]
    resolver=mirror[mirror.index("struct MirrorProp"):mirror.index("static MirrorProp g_mpAll")]
    resolver+=mirror[mirror.index("static bool MirrorPropFind("):mirror.index("// `propat")]
    types=CLASS_TEST.replace("// Insert the production metadata resolver here.",resolver)
    types=types.replace("// Insert the production sequence classifier here.",classifier)
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / "tracker.cpp").write_text(STUB+objects+stamp+tracker+types+CASES, encoding="utf-8")
        subprocess.run(f'call "{vcvars()}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc tracker.cpp',
                       cwd=work, shell=True, check=True, timeout=60)
        subprocess.run([Path(work)/"tracker.exe"], cwd=work, check=True, timeout=10)
        subprocess.run([Path(work)/"tracker.exe","cold"], cwd=work, check=True, timeout=10)
        subprocess.run([Path(work)/"tracker.exe","cold","partial"], cwd=work, check=True, timeout=10)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve())

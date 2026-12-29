"""Measure production property and class lookup in an isolated synthetic UE3 table."""
from support import vcvars
from pathlib import Path
import subprocess,sys,tempfile
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
d=root/'src/proxy_dinput8'
cpp=(d/'dinput8.cpp').read_text(encoding="utf8")
tick=(d/'gametick.inc').read_text(encoding="utf8")
mirror=(d/'mirror.inc').read_text(encoding="utf8")
scene=(d/'scene.inc').read_text(encoding="utf8")
def func(src,head):
    a=src.index(head)
    return src[a:src.index("\n}",a)+2]+"\n"
code=r"""
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <chrono>
#undef assert
#define assert(x) do {if(!(x)){printf("failed %s line %d\n",#x,__LINE__);return 2;}} while(0)
static int probes,candidates;
static const void* guardedField;
static DWORD clockMs=10000;
#define GetTickCount() clockMs
static bool ObjNameStr(BYTE*,char*,size_t,unsigned* = nullptr);
static void Log(const char*,...){}
"""+func(cpp,"static bool Rd(").replace("if (!p)", "++probes; if (!p || p==guardedField)")+r"""
struct TArr { void** Data; int Num,Max; };
static TArr names,objects;
static TArr* GObj(){return &objects;}
static BYTE* g_classObjById[8192];
static int objectReads;
static bool live;
static const void* missing;
static bool IsObjFast(const void* p){++objectReads;return live && p && p!=missing;}
static BYTE g_kindById[8192];
static int g_classNameById[8192];
static int NameIdxOf(const BYTE* obj){return *(const unsigned*)(obj+4)>>14;}
"""+func((d/'gametick.inc').read_text(encoding="utf8"),'static bool ProbeObject(')+r"""
static const unsigned kGNamesRva=0, kGObjRva=0;
#define GetModuleHandleW(x) (&::names)
"""+func(cpp,'static bool NameAt(')+func(cpp,'static bool ObjNameStr(BYTE* obj, char* out, size_t n, unsigned* number) {')+func(cpp,'static bool ClassNameOf(BYTE* obj, char* out, size_t n) {')+(
func(cpp,'static bool NameCandidate(').replace("__try {","++candidates; __try {") if 'static bool NameCandidate(' in cpp else '')+func(cpp,'static unsigned ClassIdByName(').replace('(TArr*)((BYTE*)GetModuleHandleW(nullptr) + kGObjRva)','GObj()')+mirror[mirror.index("struct MirrorProp"):mirror.index("static void HdrProbeCommand")]+func(mirror,'static bool MirrorPropFind(')+r"""
"""+tick[tick.index("enum : BYTE"):tick.index("static TickObjs g_to")]+tick[tick.index("static BYTE ClassKind"):tick.index("static bool InList")]+r"""
static void MapName(const TickObjs&,char* s,size_t n){strcpy_s(s,n,"L01");}
"""+func(mirror,'static void TickAllPlayers(')+r"""
static BYTE store[108221][144], strings[13][112],actors[8][1200];
static void* obj[108221], *entries[13];
static bool g_cineHide=true,loadBlocked;
static bool StoryLoadBlocked(){return loadBlocked;}
static bool StoryMapNow(const TickObjs&){return true;}
static bool IsLocalPC(BYTE* p){return p==actors[0];}
static BYTE* PawnOf(BYTE* pc){return IsLocalPC(pc)?actors[2]:actors[3];}
static BYTE KindOf(BYTE* p){return p==actors[3]?K_PAWN:K_NONE;}
"""+tick[tick.index("struct StoryObject"):tick.index("static BYTE* StoryGame")]+func(tick,"static bool InList(").splitlines()[0]+r"""
"""+func(scene,"static unsigned SceneMeshClass(")+scene[scene.index("static bool g_cineHideOn"):scene.index("static void TickPartShow")]+r"""
int main(){
    BYTE* blocked=(BYTE*)VirtualAlloc(nullptr,4096,MEM_COMMIT | MEM_RESERVE,PAGE_NOACCESS);
    assert(blocked && !ProbeObject(blocked) && !ProbeObject((BYTE*)0xfffffffc));
    assert(!objectReads && !ProbeObject(store[0]) && objectReads==1);
    VirtualFree(blocked,0,MEM_RELEASE);
    const char* labels[]={"Other","HiddenGame","BoolProperty","HiddenGameExtra","Texture2D","Class","SeqVar_Player","Missing","bAllPlayers","TnPlayerPawn","SkeletalMeshComponent","StaticMeshComponent","bNeedsReattach"};
    for(int j=0;j<13;++j){entries[j]=strings[j];strcpy_s((char*)strings[j]+8,104,labels[j]);}
    names={entries,13,13};objects={obj,108221,108221};
    for(int i=0;i<108221;i++){
        BYTE* o=store[i];obj[i]=o;
        *(unsigned*)(o+0x14)=(i%5==0)?5:6;
        *(unsigned*)(o+4)=(i%5==0)?3<<14:0;
    }
    auto set=[](int i,int cid,int idx,int offset){
        *(unsigned*)(store[i]+0x14)=cid;
        *(unsigned*)(store[i]+4)=idx<<14;
        *(unsigned*)(store[i]+0x30)=offset<<20;
        *(unsigned*)(store[i]+0x40)=4;
    };
    set(1,3,2,0);set(2,3,5,0);
    g_classObjById[5]=store[1];g_classObjById[6]=store[2];
    set(5,5,1,0x100);set(10,5,1,0x11c);set(15,5,1,0x123);store[15][4]=1;
    set(20,6,1,0x200);set(25,5,7,0x300);
    set(108219,3,4,0);*(unsigned*)(store[108219]+0x84)=901;
    int peak=0;
    for(int run=0;run<3;++run){
        probes=0;
        auto at=std::chrono::steady_clock::now();
        MirrorProp prop={},other={};
        assert(MirrorPropFind("PrimitiveComponent","HiddenGame",prop));
        assert(prop.off==0x11c && prop.mask==4);
        assert(!MirrorPropFind("PrimitiveComponent","Hidden",other));
        assert(ClassIdByName("Texture2D")==902 && !ClassIdByName("Texture"));
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-at).count();
        printf("table=108221 lookups=4 VirtualQuery=%d elapsed=%.3f ms\n",probes,ms);
        if(probes>peak)peak=probes;
    }
    live=true;
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    BYTE* cls=store[108219];TickObjs tick={};
    set(108219,3,6,0);RegisterClassObj(cls);
    set(3,902,0,0);store[3][4]=1;
    auto flags=(unsigned*)(store[3]+0x50);
    TickAllPlayers(tick);candidates=0;
    for(int k=0;k<200;++k){++clockMs;TickAllPlayers(tick);}
    check(!candidates,"missing property rescanned every frame");
    set(4,5,8,0x50);clockMs+=5500;TickAllPlayers(tick);
    check(*flags==4,"missing first property prevented later discovery");
    // Make the remaining checks independent of earlier discovery failures.
    g_mpAll.off=0x50;g_mpAll.mask=4;g_mpAll.done=true;
    *flags=0;set(108219,3,9,0);RegisterClassObj(cls);
    for(int k=0;k<7;++k){clockMs+=50;TickAllPlayers(tick);}
    check(!*flags,"all-players mask written to a reused class ID");
    set(108220,3,6,0);*(unsigned*)(store[108220]+0x84)=904;
    RegisterClassObj(store[108220]);
    set(7,905,0,0);store[7][4]=1;clockMs+=5500;
    for(int k=0;k<7;++k){clockMs+=50;TickAllPlayers(tick);}
    check(*(unsigned*)(store[7]+0x50)==4,"replacement player class missed updates");
    probes=candidates=0;
    for(int k=0;k<5000;++k) RegisterClassObj(cls);
    check(!probes && !candidates,"stable class performed redundant lookups");
    set(108219,3,7,0);entries[7]=nullptr;
    TickObjs transitioned={};TickCollect(GObj(),transitioned);
    check(!transitioned.npawn,"stale class collected before replacement was seen");
    check(g_kindById[902]==K_NONE && !g_classObjById[902],"missing name retained stale class");
    set(108217,3,10,0);set(108218,3,11,0);
    set(22,5,12,0x120);
    *(unsigned*)(store[108217]+0x84)=908;
    *(unsigned*)(store[108218]+0x84)=909;
    RegisterClassObj(store[108217]);RegisterClassObj(store[108218]);
    tick.npc=1;tick.pc[0]=actors[0];tick.pc[1]=actors[1];
    *(DWORD*)(actors[0]+0x360)=0x20000;
    obj[31]=actors[4];*(unsigned*)(actors[4]+0x14)=909;*(BYTE**)(actors[4]+0x3c)=actors[3];
    DWORD* visible=(DWORD*)(actors[4]+0x11c);
    TickCineHide(tick);candidates=0;
    for(int k=0;k<8;++k){clockMs+=250;TickCineHide(tick);}
    printf("MEASURE: camera scene without another possessed pawn, class candidates %d\n",candidates);
    check(!candidates && !*visible,"empty cinematic roster performed class scans");
    tick.npc=2;clockMs+=250;TickCineHide(tick);
    check(*visible==4,"remote pawn mesh was not hidden");
    candidates=0;
    for(int k=0;k<8;++k){clockMs+=250;TickCineHide(tick);}
    printf("MEASURE: cinematic class candidates after initial lookup %d\n",candidates);
    check(!candidates,"stable scene rescanned class table");
    *(BYTE**)(actors[0]+0x378)=actors[3];clockMs+=250;TickCineHide(tick);
    check(!*visible,"previously hidden remote became view target and stayed invisible");
    *(BYTE**)(actors[0]+0x378)=nullptr;clockMs+=250;TickCineHide(tick);
    ++actors[4][0x18];TickCineHide(tick,true);
    check(*visible==4,"restored a replacement mesh at the same address");
    *visible=0;clockMs+=250;TickCineHide(tick);++actors[3][0x18];TickCineHide(tick,true);
    check(*visible==4,"restored a mesh belonging to a replaced pawn");
    *visible=0;loadBlocked=true;clockMs+=250;TickCineHide(tick);
    check(!*visible,"hid a remote mesh before load release");
    loadBlocked=false;clockMs+=250;TickCineHide(tick);TickCineHide(tick,true);
    check(!*visible,"did not restore the original remote mesh");
    clockMs+=250;TickCineHide(tick);assert(*visible==4);
    missing=actors[4];TickCineHide(tick,true);missing=nullptr;
    clockMs+=250;TickCineHide(tick,true);
    check(!*visible,"temporary mesh lookup failure lost visibility cleanup");
    *visible=0;clockMs+=250;TickCineHide(tick);assert(*visible==4);
    missing=actors[3];TickCineHide(tick,true);missing=nullptr;
    ++actors[3][0x18];clockMs+=250;TickCineHide(tick,true);
    check(*visible==4,"deferred cleanup modified a replacement owner");
    int fields[]={0x3c,0x11c,0x120};
    for(int offset:fields) {
        *visible=0;clockMs+=250;TickCineHide(tick);assert(*visible==4);
        guardedField=actors[4]+offset;TickCineHide(tick,true);
        check(*visible==4,"mesh cleanup proceeded with an unreadable field");
        guardedField=nullptr;clockMs+=250;TickCineHide(tick,true);
        check(!*visible,"mesh cleanup was not retried on readable fields");
    }
    printf("MEASURE: class/property cache, missed checks %d\n",failures);
    if(failures) return 1;
    return peak<128?0:1;
}
"""
vc=vcvars()
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'sample.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc sample.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'sample.exe'],cwd=work,check=True,timeout=30)
print('PASS: bounded property and class lookup, exact names and offsets')

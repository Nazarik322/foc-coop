"""Measure production property and class lookup in an isolated synthetic UE3 table."""
from pathlib import Path
import subprocess,sys,tempfile
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
d=root/'src/proxy_dinput8'
cpp=(d/'dinput8.cpp').read_text(encoding="utf8")
mirror=(d/'mirror.inc').read_text(encoding="utf8")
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
static int probes;
static bool ObjNameStr(BYTE*,char*,size_t,unsigned* = nullptr);
static void Log(const char*,...){}
"""+func(cpp,"static bool Rd(").replace("if (!p)", "++probes; if (!p)")+r"""
struct TArr { void** Data; int Num,Max; };
static TArr names,objects;
static TArr* GObj(){return &objects;}
static BYTE* g_classObjById[8192];
static int objectReads;
static bool IsObjFast(void*){++objectReads;return false;}
"""+func((d/'gametick.inc').read_text(encoding="utf8"),'static bool ProbeObject(')+r"""
static const unsigned kGNamesRva=0, kGObjRva=0;
#define GetModuleHandleW(x) (&::names)
"""+func(cpp,'static bool NameAt(')+func(cpp,'static bool ObjNameStr(BYTE* obj, char* out, size_t n, unsigned* number) {')+func(cpp,'static bool ClassNameOf(BYTE* obj, char* out, size_t n) {')+(
func(cpp,'static bool NameCandidate(') if 'static bool NameCandidate(' in cpp else '')+func(cpp,'static unsigned ClassIdByName(').replace('(TArr*)((BYTE*)GetModuleHandleW(nullptr) + kGObjRva)','GObj()')+mirror[mirror.index("struct MirrorProp"):mirror.index("static void HdrProbeCommand")]+func(mirror,'static bool MirrorPropFind(')+r"""
static BYTE store[108221][144], strings[6][112];
static void* obj[108221], *entries[6];
int main(){
    BYTE* blocked=(BYTE*)VirtualAlloc(nullptr,4096,MEM_COMMIT | MEM_RESERVE,PAGE_NOACCESS);
    assert(blocked && !ProbeObject(blocked) && !ProbeObject((BYTE*)0xfffffffc));
    assert(!objectReads && !ProbeObject(store[0]) && objectReads==1);
    VirtualFree(blocked,0,MEM_RELEASE);
    const char* labels[]={"Other","HiddenGame","BoolProperty","HiddenGameExtra","Texture2D","Class"};
    for(int j=0;j<6;++j){entries[j]=strings[j];strcpy_s((char*)strings[j]+8,104,labels[j]);}
    names={entries,6,6};objects={obj,108221,108221};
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
    return peak<128?0:1;
}
"""
vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'sample.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc sample.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'sample.exe'],cwd=work,check=True,timeout=30)
print('PASS: bounded property and class lookup, exact names and offsets')

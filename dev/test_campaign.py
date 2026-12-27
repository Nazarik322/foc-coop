"""Replay campaign transitions with real mod functions and fake local UE3 objects."""
from pathlib import Path
import subprocess,sys,tempfile
src=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
def section(name,start,end):
    code=(src/(name+'.inc')).read_text(encoding="utf8")
    a=code.index(start)
    return code[a:code.index(end,a)]
code=r"""
#include <windows.h>
#include <cstdio>
#include <cassert>
#include <cstring>
static DWORD clockMs=10000;
#define GetTickCount() clockMs
struct TickObjs { int npc,ngame,nuworld; BYTE *pc[4], *game[1], *uworld[3]; };
static BYTE data[10][2048];
static char mission[]="L01_TheExodus_BASE_m";
static int g_urlOff=32;
static bool menu=false,g_cineSync=true,g_allDown=false,ok=true;
static int delivered,mode,reported=-1;
static bool Rd(BYTE* p,int){return p!=nullptr;}
static const char* GuestMissionMap(){return mission;}
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool IsLocalPC(BYTE* p){return p==data[0];}
static bool WideIs(BYTE*,const wchar_t*){return true;}
static void FStrAscii(BYTE* f,char* o,size_t n){strcpy_s(o,n,f==data[3]+60?mission:"UI_FrontEnd_m");}
static void ClassNameOf(BYTE*,char* o,size_t n){strcpy_s(o,n,menu?"TnPlayerControllerFrontEnd":"TnPlayerControllerCampaign");}
static bool InList(BYTE* p,BYTE* const* a,int n){while(n--)if(a[n]==p)return true;return false;}
static void Log(const char*,...){}
static bool StoryGuestCine(BYTE*,int* c){*c=reported;return reported>=0;}
static int refills;
static bool CallScript(BYTE*,const char* name,void* raw,int cap){
    if (!strcmp(name,"FillReserveAmmo")) {assert(cap==0);refills++;return true;}
    DWORD* p=(DWORD*)raw;
    assert(!strcmp(name,"ClientSetCinematicMode"));assert(p[1] && p[2] && p[3] && p[4]);++delivered;mode=p[0];return ok;
}
struct MirrorProp {int off;unsigned mask;};
static int g_readyEpoch=1,g_storyActions=-1;
static BYTE* wounded;
static bool MirrorPropFind(const char*,const char* name,MirrorProp& p){
    if(!strcmp(name,"_bGodMode")) {p={128,4};return true;}
    if(!strcmp(name,"bForceNetUpdate")) {p={156,1};return true;}
    p={144,!strcmp(name,"_ShootingEnabled")?1u:!strcmp(name,"_TransformingEnabled")?2u:!strcmp(name,"_WeaponEquipEnabled")?4u:8u};return true;
}
static BYTE* PawnOf(BYTE* p){return p;}
static bool PawnDowned(BYTE* p){return p==wounded;}
static bool SceneScripted(BYTE*){return false;}
static void ObjLabel(BYTE*,char* s,size_t){*s=0;}
"""+section("gametick","static char guestWorldMap","static bool KnownMapName")+section("sync","struct StoryActivity","static bool NewStorySnapshot")+section("sync","static void TickCinematic(const TickObjs& t) {","static char g_relayPersona")+section("scene","static MirrorProp g_spGod","static void TickScene(")+r"""
static BYTE* g_classObjById[8192];
static bool g_waitingGuest,g_loadFailed,cut;
static bool TpAnyCinematic(){return cut;}
static bool PawnAlive(BYTE* p){return !PawnDowned(p);}
static float* LocOf(BYTE* p){return (float*)(p+512);}
namespace Movement { bool Valid(float*){return true;} }
static float TpDist(float* p,float* q){return (p[0]>q[0]?p[0]-q[0]:q[0]-p[0]);}
static int PawnWeaponField(){return 400;}
static unsigned ClassIdByName(const char*){return 11;}
static bool ClassIsA(BYTE*,BYTE*){return true;}
static bool visible;
static void StateName(BYTE*,char* name,size_t n){strcpy_s(name,n,visible?"Pickup":"Sleeping");}
"""+section("trace","struct CrateSample","static void WatchCrate")+section("trace","static void ShareReserve","static void TickKismetLog")+r"""
int main(){
    TickObjs t={1,0,3,{data[0],data[1]},{data[2]},{data[4],data[3],data[5]}};
    ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    *(BYTE**)(data[0]+0x1d4)=data[6];
    ResolveGuestWorld(t);assert(!strcmp(guestWorldMap,mission));
    t.uworld[2]=data[7]; ResolveGuestWorld(t);assert(!strcmp(guestWorldMap,mission));
    t.uworld[1]=data[4];ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    t.uworld[1]=data[3];menu=true;ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    menu=false;t.ngame=1;t.npc=2;
    TickCinematic(t);assert(!delivered);
    *(DWORD*)(data[0]+0x360)=0x20000;ok=false;TickCinematic(t);assert(delivered==1 && mode);
    ok=true;clockMs+=500;TickCinematic(t);assert(delivered==1);
    clockMs+=500;TickCinematic(t);assert(delivered==2 && mode);
    t.pc[1]=data[8];TickCinematic(t);assert(delivered==3 && mode);
    *(DWORD*)(data[0]+0x360)=0;TickCinematic(t);assert(delivered==4 && !mode);
    reported=1;clockMs+=1000;TickCinematic(t);assert(delivered==5 && !mode);
    reported=0;clockMs+=1000;TickCinematic(t);assert(delivered==5);
    t.pc[1]=data[1];reported=-1;clockMs+=500;TickCinematic(t);assert(delivered==5);
    reported=1;clockMs+=500;TickCinematic(t);assert(delivered==6 && !mode);
    t.pc[1]=data[8];clockMs+=7000;TickCinematic(t);assert(delivered==6);
    t.npc=3;t.pc[2]=data[7];TickAbilities(t);
    wounded=data[8];data[0][144]=1;TickAbilities(t);
    assert(data[7][144]==1 && !data[8][144]);
    wounded=nullptr;TickAbilities(t);
    assert(data[8][144]==1 && data[8][156]);
    data[8][144]=0;TickAbilities(t);assert(!data[8][144]);
    ++g_readyEpoch;TickAbilities(t);assert(data[8][144]==1);
    t.npc=2;
    storyActivity.note("SeqAct_TogglePseudoGodMode"); TickProtect(t);
    assert(data[8][128]==4 && !data[0][128]);
    clockMs+=8000;TickProtect(t);assert(!data[8][128]);
    data[8][128]=4;storyActivity.note("SeqAct_TogglePseudoGodMode");TickProtect(t);
    clockMs+=8000;TickProtect(t);assert(data[8][128]==4);
    data[0][144]=8; TutorialActions(t,7,73);clockMs+=500;TutorialActions(t,7,73);
    assert(data[0][144]==15);
    TutorialActions(t,7,0);clockMs+=500;TutorialActions(t,8,0);assert(data[0][144]==15);
    clockMs+=500;TutorialActions(t,8,0);assert(data[0][144]==8);
    TutorialActions(t,8,-1);clockMs+=500;TutorialActions(t,8,73);assert(data[0][144]==8);
    t.npc=4;t.pc[2]=data[6];t.pc[3]=data[7];
    for(int i=0;i<4;i++){LocOf(t.pc[i])[0]=500.f*i;*(BYTE**)(t.pc[i]+400)=data[9];}
    crateClass=1;ncrates=1;crates[0].obj=data[5];*(unsigned*)(data[5]+0x14)=1;
    auto edge=[&](bool show,int ms=200){visible=show;clockMs+=ms;TickCrates(t,clockMs);};
    visible=true;TickCrates(t,clockMs,true);visible=false;clockMs+=200;TickCrates(t,clockMs,true);
    edge(false);assert(!refills);
    edge(true);edge(false);edge(false);assert(refills==3);
    LocOf(data[5])[0]=500.f;wounded=data[7];edge(true);edge(false);assert(refills==5);
    edge(true);edge(false,1000);assert(refills==5);
    edge(true);cut=true;edge(false);cut=false;edge(false);assert(refills==5);
    LocOf(data[5])[0]=3000.f;edge(true);edge(false);assert(refills==5);
    puts("PASS: ammo host/guest, no repeats, stale, downed, cinematic, distant");
    puts("PASS: weapon/transform permissions, revive and HUD replacement");
    puts("PASS: mixed FrontEnd and campaign worlds, controller swap, failed RPC, camera unlock retry, bounded guest protection");
}
"""
vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'campaign.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc campaign.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'campaign.exe'],cwd=work,check=True,timeout=10)

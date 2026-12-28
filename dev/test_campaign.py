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
static bool activeHost=false;
static const char* HostMissionMap(){return activeHost ? mission : nullptr;}
static BYTE fuseItem[512],staleItem[512];
static bool ProbeObject(BYTE* p){return p && p!=staleItem;}
static bool ClassNameOf(BYTE* p,char* o,size_t n){
    if(p==fuseItem) strcpy_s(o,n,"TnWeaponFuse");
    else strcpy_s(o,n,p==data[2]?"TnCampaignGame":menu?"TnPlayerControllerFrontEnd":"TnPlayerControllerCampaign");
    return true;
}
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
static BYTE* scripted;
static bool SceneScripted(BYTE* pc){return pc==scripted;}
static bool g_sceneTp=true, anchor;
static BYTE *g_sceneActPc,*g_sceneActGame,*preferred;
static int g_sceneForced=-1,g_sceneActLoad=-1,groups,guards;
static DWORD g_sceneActAt;
static const char g_sceneActWhy[]="test";
static bool StoryMapNow(const TickObjs&){return !menu;}
static bool TpCanAnchor(BYTE* p){return p && anchor;}
static void TpPrefer(BYTE* pc){preferred=pc;}
static void SceneGather(const TickObjs&,BYTE* pc,const char*){assert(pc==preferred && anchor);++groups;}
static void TpStreamGuard(const char*){++guards;}
static void ObjLabel(BYTE*,char* s,size_t){*s=0;}
"""+section("gametick","static char guestWorldMap","static bool KnownMapName")+section("sync","struct StoryActivity","static bool NewStorySnapshot")+section("sync","static void TickCinematic(const TickObjs& t) {","static char g_relayPersona")+section("scene","static MirrorProp g_spGod","static void SceneCommand(")+r"""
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
"""+section("trace","struct CrateSample","static void WatchCrate")+section("trace","static void ShareReserve","static void AuditEquipment")+section("trace","struct FuseFields","static void AuditFuse")+r"""
static void TestFuseInventory(){
    BYTE host[512]={},guest[512]={},manager[512]={},weapon[512]={};
    FuseFields fields={256,260,264};
    assert(fields.carried(host)==-1);
    *(BYTE**)(host+256)=manager;
    assert(fields.carried(host)==0);
    *(BYTE**)(manager+260)=weapon;
    *(BYTE**)(weapon+264)=fuseItem;
    assert(fields.carried(host)==1 && fields.carried(guest)==-1);
    *(BYTE**)(weapon+264)=weapon;
    assert(fields.carried(host)==-1);
    *(BYTE**)(weapon+264)=staleItem;
    assert(fields.carried(host)==-1);
    *(BYTE**)(weapon+264)=nullptr;
    assert(fields.carried(host)==0);
    fields.next=0;
    assert(fields.carried(host)==-1);
    puts("PASS: fuse in inventory, missing manager, stale link, cycle and unknown metadata");
}
static int requested,loadHud=1,g_syncGeneration=1;
static bool g_chapterSync=true;
static bool MoviePlaying(){return false;}
static int SyncGetInt(const char*,const char* field,int){return !strcmp(field,"load")?loadHud:1;}
static bool ShowChapterHud(const TickObjs&,float num,int){++requested;return num==1;}
"""+section("story_title","static void ChapterApply(const TickObjs& t, const char* body) {","\n}")+r"""
}
int main(){
    TestFuseInventory();
    TickObjs t={1,0,3,{data[0],data[1]},{data[2]},{data[4],data[3],data[5]}};
    *(BYTE**)(data[0]+0x3b4)=data[5]; scripted=data[0];
    ChapterApply(t,"");clockMs+=1800;ChapterApply(t,"");assert(!requested);
    scripted=nullptr;ChapterApply(t,"");clockMs+=550;ChapterApply(t,"");ChapterApply(t,"");assert(requested==1);
    loadHud++;ChapterApply(t,"");clockMs+=550;ChapterApply(t,"");assert(requested==2);
    ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    *(BYTE**)(data[0]+0x1d4)=data[6];
    ResolveGuestWorld(t);assert(!strcmp(guestWorldMap,mission));
    t.uworld[2]=data[7]; ResolveGuestWorld(t);assert(!strcmp(guestWorldMap,mission));
    t.uworld[1]=data[4];ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    t.uworld[1]=data[3];menu=true;ResolveGuestWorld(t);assert(!guestWorldMap[0]);
    menu=false;t.ngame=1;t.npc=2;
    ResolveGuestWorld(t);assert(!hostWorldMap[0]);
    activeHost=true;ResolveGuestWorld(t);assert(!strcmp(hostWorldMap,mission) && !guestWorldMap[0]);
    menu=true;ResolveGuestWorld(t);assert(!hostWorldMap[0]);menu=false;
    t.game[0]=data[6];ResolveGuestWorld(t);assert(!hostWorldMap[0]);t.game[0]=data[2];
    t.uworld[1]=data[4];ResolveGuestWorld(t);assert(!hostWorldMap[0]);t.uworld[1]=data[3];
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
    // A guest script, or a script on the host, may override only one pawn.
    data[8][128]=0; data[0][144]=0; data[8][144]=1;
    scripted=data[0]; TickAbilities(t);
    assert(g_storyActions==-1 && data[8][144]==1);
    data[0][144]=1;data[8][144]=0;scripted=nullptr;TickAbilities(t);
    assert(data[8][144]==1 && g_storyActions==8);
    scripted=data[8]; data[0][144]=0; TickAbilities(t);
    assert(data[8][144]==1);
    scripted=nullptr;TickAbilities(t);assert(!data[8][144]);
    // The host may be protected while the last guest is scripted. It
    // must lose only our own bit on return to solo, even if a scene is active.
    data[0][128]=32;scripted=data[8];TickScene(t);assert(data[0][128]==36);
    t.npc=1;TickScene(t);assert(data[0][128]==32);
    t.npc=2;TickScene(t);assert(data[0][128]==36);
    g_allDown=true;TickScene(t);assert(data[0][128]==32);
    g_allDown=false;scripted=nullptr;TickScene(t);
    // Consume previous end timer before tracking an actual interaction.
    clockMs+=1800;TickScene(t);guards=0;
    g_sceneActPc=data[8];g_sceneActGame=t.game[0];g_sceneActLoad=g_readyEpoch;
    g_sceneActAt=clockMs;scripted=data[0];TickScene(t);
    t.uworld[0]=data[6];TickScene(t);scripted=nullptr;TickScene(t);
    clockMs+=1600;TickScene(t);assert(!groups && !guards);
    anchor=true;clockMs+=500;TickScene(t);assert(groups==1 && guards==1 && preferred==data[8]);
    clockMs+=500;TickScene(t);assert(groups==1 && guards==1);
    g_sceneActPc=data[8];g_sceneActAt=clockMs;scripted=data[0];TickScene(t);
    scripted=nullptr;TickScene(t);++g_readyEpoch;clockMs+=1600;TickScene(t);
    assert(groups==1 && guards==1);
    g_sceneActPc=data[8];g_sceneActAt=clockMs;scripted=data[0];TickScene(t);
    scripted=nullptr;TickScene(t);clockMs+=5600;TickScene(t);
    assert(groups==1 && guards==1);
    puts("PASS: scripted permissions, protection cleanup, streamed scene, slow anchor and cancelled travel");
    t.ngame=0;
    data[0][144]=8; TutorialActions(t,7,73);clockMs+=500;TutorialActions(t,7,73);
    assert(data[0][144]==15);
    TutorialActions(t,7,0);clockMs+=500;TutorialActions(t,8,0);assert(data[0][144]==15);
    clockMs+=500;TutorialActions(t,8,0);assert(data[0][144]==8);
    TutorialActions(t,8,-1);clockMs+=500;TutorialActions(t,8,73);assert(data[0][144]==8);
    // Separate timers for the three tutorial controls. Unrelated jumps
    // and a changing equip flag must not block shooting or transform.
    data[0][144]=8; TutorialActions(t,9,9);clockMs+=450;TutorialActions(t,9,75);
    assert(data[0][144]==11);
    clockMs+=400;TutorialActions(t,9,73);assert(data[0][144]==15);
    TutorialActions(t,9,0);clockMs+=200;scripted=data[0];TutorialActions(t,9,0);
    scripted=nullptr;clockMs+=500;TutorialActions(t,9,0);assert(data[0][144]==15);
    clockMs+=1400;TutorialActions(t,9,0);assert(data[0][144]==15);
    t.ngame=1;clockMs+=400;TutorialActions(t,9,0);assert(data[0][144]==15);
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

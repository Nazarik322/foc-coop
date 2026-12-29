"""Replay campaign transitions with real mod functions and fake local UE3 objects."""
from support import vcvars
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
#include <initializer_list>
static DWORD clockMs=10000;
#define GetTickCount() clockMs
struct TickObjs { int npc,ngame,nuworld; BYTE *pc[4], *game[2], *uworld[3]; int npawn; BYTE* pawn[48]; };
static BYTE data[10][2048];
static char mission[]="L01_TheExodus_BASE_m";
static int g_urlOff=32;
static bool menu=false,g_cineSync=true,g_allDown=false,ok=true;
static int delivered,mode,reported=-1;
static BYTE *missingObject,*unreadableField,*extraLocal;
static bool Rd(BYTE* p,int n){
    return p && (!unreadableField || (UINT_PTR)unreadableField-(UINT_PTR)p>=(UINT_PTR)n);
}
static TickObjs g_to;
static const char* GuestMissionMap(){return mission;}
static bool IsObjFast(BYTE* p){return p && p!=missingObject;}
static bool IsLocalPC(BYTE* p){return p==data[0] || p==extraLocal;}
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
static LONG g_syncGeneration=1;
static bool loadBlocked;
static bool StoryLoadBlocked(){return loadBlocked;}
static BYTE* wounded;
static bool MirrorPropFind(const char*,const char* name,MirrorProp& p){
    if(!strcmp(name,"_bGodMode")) {p={128,4};return true;}
    if(!strcmp(name,"_MatineeAnimationEnabled")) {p={176,4};return true;}
    if(!strcmp(name,"bForceNetUpdate")) {p={156,1};return true;}
    p={144,!strcmp(name,"_ShootingEnabled")?1u:!strcmp(name,"_TransformingEnabled")?2u:!strcmp(name,"_WeaponEquipEnabled")?4u:8u};return true;
}
static BYTE* PawnOf(BYTE* p){return p;}
static bool PawnDowned(BYTE* p){return p==wounded;}
static BYTE* scripted;
static int stateQueries;
static bool SceneScripted(BYTE* pc){++stateQueries;return pc==scripted;}
static bool g_sceneTp=true, anchor;
static BYTE *preferred;
static int g_sceneForced=-1,groups,guards;
static bool StoryMapNow(const TickObjs&){return !menu;}
static bool TpCanAnchor(BYTE* p){return p && anchor;}
static void TpPrefer(BYTE* pc){preferred=pc;}
static void SceneGather(const TickObjs&,BYTE* pc,const char*){assert(pc==preferred && anchor);++groups;}
static void TpStreamGuard(const char*){++guards;}
static void ObjLabel(BYTE*,char* s,size_t){*s=0;}
"""+section("gametick","struct StoryObject","// Offsets discovered")+section("gametick","struct StoryFlagChanges","static bool StoryCoopRunning")+section("gametick","static char g_pendingMap","static int g_outerOff")+section("sync","struct StoryActivity","static bool NewStorySnapshot")+section("sync","static void TickCinematic(const TickObjs& t) {","static char g_relayPersona")+section("scene","struct SceneCue","static int g_sceneForced")+section("scene","static MirrorProp g_spGod","static void SceneCommand(")+r"""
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
static bool g_camView=true;
static int cameraCalls;
static BYTE* targets[10];
static MirrorProp g_mpMatAnim;
static bool MirrorSetView(BYTE* pc,BYTE* target,const char*){
    for(int i=0;i<10;++i) if(pc==data[i]) {
        targets[i]=target;++cameraCalls;return true;
    }
    assert(false);return false;
}
"""+section("mirror","static int g_mirrorMatAnim","static void TickCamView(const TickObjs& t);")+section("mirror","static void TickCamView(const TickObjs& t) {","\n}")+r"""
}
static bool ObjNameStr(BYTE*,char* name,size_t n){strcpy_s(name,n,"TnAmmoCratePickupFactory");return true;}
"""+section("trace","struct CrateSample","static int InventoryObjectField")+section("trace","static void ShareReserve","static void AuditEquipment")+section("trace","struct FuseFields","static void AuditFuse")+r"""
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
static int requested,loadHud=1;
static bool g_chapterSync=true;
static bool MoviePlaying(){return false;}
"""+section("sync","static int SyncGetInt(const char* snap,","static void SyncGetStr(")+r"""
static bool ShowChapterHud(const TickObjs&,float num,int){++requested;return num==1;}
"""+section("story_title","static void ChapterApply(const TickObjs& t, const char* body) {","\n}")+r"""
}
// Exercise the real session boundary without the window, lobby or network.
static bool bleedCleanupPending,g_cineHideOn;
static void TpLeave(){}
static void TickDowned(const TickObjs&,bool){}
static void TickCineHide(const TickObjs&,bool){}
static void ExitStoryScene(const TickObjs& t){TickProtect(t,false);TickAbilities(t,false);}
"""+section("scene","static void RetrySceneCleanup(","\n}")+r"""
}
static void session(const TickObjs& t,bool coop){
"""+section("gametick","    static bool wasCoop=false;","    if(coop && !StoryRoleCurrent(t))")+r"""
}
int main(){
    TestFuseInventory();
    TickObjs t={1,0,3,{data[0],data[1]},{data[2]},{data[4],data[3],data[5]}};
    *(BYTE**)(data[0]+0x3b4)=data[5]; scripted=data[0];
    auto chapter=[&](){
        char body[80];sprintf_s(body,"\nload=%d\nchap=1\nchapseq=1\n",loadHud);
        ChapterApply(t,body);
    };
    chapter();clockMs+=1800;chapter();assert(!requested);
    scripted=nullptr;
    for(const char* body:{
        "\nload=1\nchap=1.5\nchapseq=5q\n", "\nload=1\nchap=1\nchapseq=+5\n",
        "\nload=1\nchap=1\nchapseq=2147483648\n", "\nload=1\nchap=1\nchapseq=5",
        "\nload=1\nchap=1\nchap=2\nchapseq=5\n", "\nload=1\nchap=1\nchapseq=5\nchapseq=6\n",
        "\nload=1\nload=2\nchap=1\nchapseq=5\n", "\nload=1x\nchap=1\nchapseq=5\n",
        "\nload=1\nchap=0\nchapseq=5\n", "\nload=1\nchap=14\nchapseq=5\n"
    }){
        ChapterApply(t,body);clockMs+=550;ChapterApply(t,body);
        if(requested){puts("FAIL: malformed chapter consumed a valid title sequence");return 1;}
    }
    chapter();clockMs+=550;chapter();chapter();assert(requested==1);
    loadHud++;chapter();clockMs+=550;chapter();assert(requested==2);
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
    // A streamed GameInfo can move ahead of the actual campaign game
    // exactly as the cinematic ends. The guest still needs the unlock.
    t.ngame=2;t.game[0]=data[6];t.game[1]=data[2];
    *(DWORD*)(data[0]+0x360)=0;TickCinematic(t);assert(delivered==4 && !mode);
    t.ngame=1;t.game[0]=data[2];
    reported=1;clockMs+=1000;TickCinematic(t);assert(delivered==5 && !mode);
    reported=0;clockMs+=1000;TickCinematic(t);assert(delivered==5);
    t.pc[1]=data[1];reported=-1;clockMs+=500;TickCinematic(t);assert(delivered==5);
    reported=1;clockMs+=500;TickCinematic(t);assert(delivered==6 && !mode);
    t.pc[1]=data[8];clockMs+=7000;TickCinematic(t);assert(delivered==6);
    // Never inherit a previous object's successful delivery or retry budget.
    reported=-1;*(DWORD*)(data[0]+0x360)=0x20000;
    TickCinematic(t);assert(delivered==7 && mode);
    ++data[8][0x18];TickCinematic(t);TickCinematic(t);assert(delivered==8 && mode);
    ++data[2][0x18];TickCinematic(t);assert(delivered==9 && mode);
    ++g_readyEpoch;TickCinematic(t);assert(delivered==10 && mode);
    ++g_syncGeneration;TickCinematic(t);assert(delivered==11 && mode);
    *(DWORD*)(data[0]+0x360)=0;TickCinematic(t);TickCinematic(t);
    assert(delivered==12 && !mode);
    ++data[8][4];TickCinematic(t);assert(delivered==12);
    puts("PASS: cinematic unlock across GameInfo reorder, owner reuse, reload and reconnect");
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
    RememberScene(t,data[8]);scripted=data[0];TickScene(t);
    t.uworld[0]=data[6];TickScene(t);scripted=nullptr;TickScene(t);
    clockMs+=1600;TickScene(t);assert(!groups && !guards);
    anchor=true;clockMs+=500;TickScene(t);assert(groups==1 && guards==1 && preferred==data[8]);
    clockMs+=500;TickScene(t);assert(groups==1 && guards==1);
    RememberScene(t,data[8]);scripted=data[0];TickScene(t);
    scripted=nullptr;TickScene(t);++g_readyEpoch;clockMs+=1600;TickScene(t);
    assert(groups==1 && guards==1);
    RememberScene(t,data[8]);scripted=data[0];TickScene(t);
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
    crateClass=1;*(unsigned*)(data[5]+0x14)=1;WatchCrate(data[5]);assert(ncrates==1);
    auto edge=[&](bool show,int ms=200){visible=show;clockMs+=ms;TickCrates(t,clockMs);};
    visible=true;TickCrates(t,clockMs,true);visible=false;clockMs+=200;TickCrates(t,clockMs,true);
    edge(false);assert(!refills);
    edge(true);edge(false);edge(false);assert(refills==3);
    LocOf(data[5])[0]=500.f;wounded=data[7];edge(true);edge(false);assert(refills==5);
    edge(true);edge(false,1000);assert(refills==5);
    edge(true);cut=true;edge(false);cut=false;edge(false);assert(refills==5);
    LocOf(data[5])[0]=3000.f;edge(true);edge(false);assert(refills==5);
    LocOf(data[5])[0]=500.f;edge(true);++data[5][0x18];edge(false);
    if(refills!=5){puts("FAIL: replacement crate inherited the previous pickup");return 1;}
    WatchCrate(data[5]);edge(true);++data[5][4];WatchCrate(data[5]);edge(false);
    assert(refills==5);edge(true);edge(false);assert(refills==7);
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    t.npc=2;t.pc[1]=data[8];wounded=scripted=nullptr;menu=false;
    data[8][128]=0;data[0][144]=1;data[8][144]=0;
    ++g_readyEpoch;TickScene(t);assert(data[8][144]==1);
    data[8][144]=0;t.ngame=2;t.game[0]=data[6];t.game[1]=data[2];
    TickScene(t);check(!data[8][144],"secondary game reorder overwrote a local ability");
    t.ngame=1;t.game[0]=data[2];TickScene(t);
    data[8][144]=0;++data[8][0x18];TickScene(t);
    check(data[8][144]==1,"replacement guest missed initial host permissions");
    data[8][144]=0;++data[2][0x18];TickScene(t);
    check(data[8][144]==1,"replacement game missed initial host permissions");
    stateQueries=0;TickScene(t);
    printf("MEASURE: scene state queries for two players %d\n",stateQueries);
    check(stateQueries==2,"repeated scripted state checks on a single tick");
    loadBlocked=true;data[8][144]=0;++g_readyEpoch;TickScene(t);
    check(!data[8][144] && g_storyActions<0,"permissions propagated before release");
    loadBlocked=false;TickScene(t);
    scripted=data[0];TickScene(t);assert(data[8][128]==4);
    t.npc=1;TickScene(t);
    check(!data[8][128],"lost controller kept temporary protection");
    t.npc=2;TickScene(t);++data[8][0x18];scripted=nullptr;TickScene(t);
    check(data[8][128]==4,"old controller cleanup cleared new controller protection");
    data[8][128]=0;clockMs+=1800;TickScene(t);
    int baseline=groups;
    auto cue=[&](){
        RememberScene(t,data[8]);scripted=data[0];TickScene(t);
        scripted=nullptr;TickScene(t);clockMs+=1600;
    };
    cue();++data[8][0x18];TickScene(t);
    check(groups==baseline,"scene gathered at a recycled controller");
    baseline=groups;cue();++data[2][0x18];TickScene(t);
    check(groups==baseline,"scene from a previous game fired after replacement");
    baseline=groups;cue();t.ngame=2;t.game[0]=data[6];t.game[1]=data[2];TickScene(t);
    check(groups==baseline+1,"secondary game reorder cancelled queued scene");
    t.ngame=0;data[0][144]=8;TutorialActions(t,11,73);clockMs+=500;
    ++data[0][0x18];TutorialActions(t,11,73);
    check(data[0][144]==8,"recycled pawn accepted an earlier tutorial observation");
    data[0][144]=8;TutorialActions(t,12,73);clockMs+=500;++g_syncGeneration;
    TutorialActions(t,12,73);
    check(data[0][144]==8,"reconnected tutorial reused the first observation");
    ++loadHud;chapter();clockMs+=600;++data[5][0x18];chapter();
    check(requested==2,"HUD replacement skipped visibility delay");
    clockMs+=600;chapter();check(requested==3,"stable replacement HUD did not receive title");
    ++loadHud;unreadableField=data[0]+0x3b4;
    chapter();clockMs+=600;chapter();
    check(requested==3,"chapter attempted despite an unreadable HUD reference");
    unreadableField=nullptr;chapter();clockMs+=600;chapter();
    check(requested==4,"chapter lost after recovery of HUD reference");
    char map[96]={};
    g_to=t;g_to.ngame=0;NoteTravel("open L01_A?listen");
    t.ngame=1;t.game[0]=data[2];
    check(KnownMapName(t,map,sizeof(map)) && !strcmp(map,"L01_A"),"initial known map unresolved");
    t.ngame=2;t.game[1]=data[6];g_to=t;NoteTravel("open L02_B?listen");
    t.game[0]=data[6];t.game[1]=data[2];
    check(KnownMapName(t,map,sizeof(map)) && !strcmp(map,"L01_A"),"table reorder committed pending travel");
    t.ngame=1;t.game[0]=data[2];++data[2][0x18];
    check(KnownMapName(t,map,sizeof(map)) && !strcmp(map,"L02_B"),"same-address world replacement missed travel");
    ++data[2][0x18];
    check(!KnownMapName(t,map,sizeof(map)),"recycled world inherited previous map");
    g_to=t;NoteTravel("open L03_C?listen");clockMs+=121000;t.game[0]=data[6];
    check(!KnownMapName(t,map,sizeof(map)),"expired command marked next world as pending map");
    // One of four player slots may disappear from the object table for a
    // single frame. A temporarily missing owner is not a new identity.
    t.ngame=1;t.game[0]=data[2];t.npc=4;
    t.pc[0]=data[0];t.pc[1]=data[1];t.pc[2]=data[6];t.pc[3]=data[7];
    *(DWORD*)(data[0]+0x360)=0x20000;*(BYTE**)(data[0]+0x378)=data[9];
    TickCamView(t);
    check(targets[1]==data[9] && targets[6]==data[9] && targets[7]==data[9],
          "four-player camera setup failed");
    t.npc=3;missingObject=data[6];clockMs+=50;TickCamView(t);
    missingObject=nullptr;*(DWORD*)(data[0]+0x360)=0;t.npc=4;clockMs+=50;TickCamView(t);
    check(targets[1]==data[1] && targets[6]==data[6] && targets[7]==data[7],
          "temporary controller gap lost camera restoration");
    *(DWORD*)(data[0]+0x360)=0x20000;clockMs+=1000;TickCamView(t);
    int calls=cameraCalls;missingObject=data[9];clockMs+=16;TickCamView(t);
    missingObject=nullptr;clockMs+=16;TickCamView(t);
    check(cameraCalls==calls,"transient camera gap unlocked and relocked the view");
    *(BYTE**)(data[0]+0x378)=data[8];unreadableField=data[0]+0x378;
    TickCamView(t);
    check(cameraCalls==calls,"unreadable view target changed guest cameras");
    calls=cameraCalls;unreadableField=data[0]+0x360;*(DWORD*)(data[0]+0x360)=0;
    TickCamView(t);
    check(cameraCalls==calls,"unreadable cinematic flag forced camera restoration");
    g_camView=false;TickCamView(t);unreadableField=nullptr;
    check(targets[1]==data[1] && targets[6]==data[6] && targets[7]==data[7],
          "disabled scene camera did not restore owned views");
    g_camView=true;*(DWORD*)(data[0]+0x360)=0;TickCamView(t);
    scripted=data[0];data[1][128]=32;data[6][128]=64;data[7][128]=12;
    TickProtect(t);assert(data[1][128]==36 && data[6][128]==68 && data[7][128]==12);
    t.npc=1;scripted=nullptr;missingObject=data[1];unreadableField=data[6]+128;
    TickProtect(t,false);clockMs+=100;missingObject=unreadableField=nullptr;
    TickProtect(t,false);
    check(data[1][128]==32 && data[6][128]==64 && data[7][128]==12,
          "temporary unreadability leaked protection or removed a native bit");
    t.npc=4;extraLocal=data[7];data[0][176]=data[7][176]=4;
    data[1][176]=0;g_mirrorMatAnim=-1;TickMatAnim(t);
    check(!data[1][176] && g_mirrorMatAnim==-1,"ambiguous local controllers wrote a Matinee lock");
    extraLocal=nullptr;unreadableField=data[0]+176;TickMatAnim(t);
    check(g_mirrorMatAnim==-1 && !data[1][176],"Matinee sync used an unreadable source flag");
    data[1][176]=0;unreadableField=data[1]+176;TickMatAnim(t);
    check(!data[1][176],"Matinee sync wrote an unreadable guest flag");
    unreadableField=nullptr;TickMatAnim(t);
    check(data[1][176]==4 && g_mirrorMatAnim==1,"unique local controller did not resume Matinee sync");
    // At co-op exit the original presentation and input state should
    // survive. A native lock, an external change or a new owner takes priority.
    session(t,true);
    data[0][144]=0;data[1][144]=5;data[6][144]=0;data[7][144]=5;
    ++g_readyEpoch;TickAbilities(t);
    check(data[1][144]==0 && data[7][144]==0,"host restrictions were not applied");
    data[1][144]|=2;data[6][176]=0;++data[7][0x18];
    session(t,false);
    check(data[1][144]==7 && !data[6][144] && !data[7][144],
          "exit leaked a host input lock or changed a native/replacement pawn");
    check(!data[1][176] && !data[6][176] && data[7][176]==4,
          "exit leaked Matinee state or overwrote a native flag");
    t.ngame=0;t.npc=1;session(t,true);data[0][144]=7;
    TutorialActions(t,30,0);clockMs+=500;TutorialActions(t,30,0);assert(!data[0][144]);
    unreadableField=data[0]+144;session(t,false);unreadableField=nullptr;
    clockMs+=100;session(t,false);
    check(data[0][144]==7,"local guest kept a tutorial lock after leaving");
    session(t,true);data[0][144]=7;
    TutorialActions(t,31,0);clockMs+=500;TutorialActions(t,31,0);
    data[0][144]=3;session(t,false);
    check(data[0][144]==7,"exit discarded unrelated input state");
    session(t,true);TutorialActions(t,32,0);clockMs+=500;TutorialActions(t,32,0);
    check(data[0][144]==0,"new guest session did not acquire the temporary lock");
    unreadableField=data[0]+144;session(t,false);clockMs+=50;session(t,true);
    unreadableField=nullptr;clockMs+=50;session(t,true);
    check(data[0][144]==7,"rapid rejoin abandoned pending control restoration");
    session(t,false);session(t,true);
    data[0][144]=7;TutorialActions(t,33,0);clockMs+=500;
    unreadableField=data[0]+144;TutorialActions(t,33,0);unreadableField=nullptr;
    check(data[0][144]==7,"guest control correction wrote an unreadable field");
    session(t,false);
    if(failures)return 1;
    puts("PASS: transient view and protection gaps, four-player roster, ambiguous local controllers");
    puts("PASS: ammo host/guest, no repeats, stale, downed, cinematic, distant");
    puts("PASS: weapon/transform permissions, revive and HUD replacement");
    puts("PASS: mixed FrontEnd and campaign worlds, controller swap, failed RPC, camera unlock retry, bounded guest protection");
}
"""
# Run the mod's state machine on dummy objects only. Native instrumentation
# and every actual UE3 call stay out of this executable.
death=r"""
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <initializer_list>
static DWORD clockMs=10000;
#define GetTickCount() clockMs
struct TickObjs { int npc,ngame,npawn,nhelper; BYTE *pc[4],*game[2],*pawn[4],*helper[1]; };
struct TArr { void** Data; int Num,Max; };
struct Entry { BYTE* pc; int state; };
static BYTE buf[12][3072];
static TickObjs g_to={2,1,2,1,{buf[0],buf[1]},{buf[2]},{buf[3],buf[4]},{buf[5]}};
static bool g_coopDeath=true,blocked,solo,scene;
static signed char g_spawnState[16];
static void ClassNameOf(BYTE*,char* name,size_t){*name=0;}
static const void* unreadable;
static int queries;
static DWORD g_cdSkippedAt,g_gameOverAt;
static BYTE* g_cdSkippedObj;
static LONG g_cdRespawns,g_cdSkipped;
static int g_downedSec,forced;
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool Rd(const void* p,size_t){++queries;return p && p!=unreadable;}
static bool IsLocalPC(BYTE* p){return p==buf[0];}
static bool StoryMapNow(const TickObjs&){return true;}
static bool StoryCoopRunning(){return !solo;}
static bool StoryLoadBlocked(){return blocked;}
static bool ScriptedMomentNow(const TickObjs&){return scene;}
static bool InList(BYTE* p,BYTE* const* list,int n){while(n--)if(list[n]==p)return true;return false;}
static BYTE* PawnOf(BYTE* p){return *(BYTE**)(p+0x1d0);}
static bool PawnDowned(BYTE* p){return p && p[9];}
static bool PawnDead(BYTE* pc){return !PawnOf(pc) || PawnOf(pc)[8];}
static bool PawnAlive(BYTE* pc){return !PawnDead(pc) && !PawnDowned(PawnOf(pc));}
static void ObjLabel(BYTE*,char* name,size_t){*name=0;}
static void StateName(BYTE*,char* name,size_t){*name=0;}
static void Log(const char*,...){}
static bool GotoStateNamed(BYTE*,const char*){++forced;return true;}
"""+section("gametick","struct StoryObject","// Offsets discovered")+section("gametick","static int g_shGameOff","static void SafeAscii")+section("gametick","struct RespawnWatch","    static bool armed = false;")+section("gametick","    if (t.ngame < 1) return;   // respawning","        if (!g_rpAddr)")+section("gametick","        InterlockedIncrement(&g_cdRespawns);","// ---------------------------------------------------------------- chardiag")+r"""
int main(){
    Entry slots[2]={{buf[0],3},{buf[1],3}};
    g_shGameOff=0x100;g_shPlayersOff=0x20;
    *(BYTE**)(buf[2]+g_shGameOff)=buf[5];
    *(TArr*)(buf[5]+g_shPlayersOff)={(void**)slots,2,2};
    *(BYTE**)(buf[0]+0x1d0)=buf[3];
    *(BYTE**)(buf[1]+0x1d0)=buf[4];
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    TickSpawnHelper(g_to);assert(g_spawnState[1]==3);
    g_to.ngame=2;g_to.game[0]=buf[6];g_to.game[1]=buf[2];queries=0;
    TickSpawnHelper(g_to);
    check(g_spawnState[1]==3,"game reorder lost spawn helper");
    printf("MEASURE: helper queries across table order %d\n",queries);
    check(queries<=4,"cached helper triggered another full search");
    g_to.ngame=1;g_to.game[0]=buf[2];
    unreadable=slots;check(!PlayersArrayAt(buf[5],g_shPlayersOff,g_to),"unreadable helper payload accepted");
    unreadable=buf[5]+g_shPlayersOff;
    check(!PlayersArrayAt(buf[5],g_shPlayersOff,g_to),"unreadable helper header accepted");
    unreadable=nullptr;
    DeathScope(g_to,true);
    buf[4][8]=1;assert(CoopDeathSkip(buf[0]));
    g_to.ngame=2;g_to.game[0]=buf[6];g_to.game[1]=buf[2];DeathScope(g_to,true);
    check(g_cdSkippedObj==buf[0],"table reorder cancelled pending death");
    g_to.ngame=1;g_to.game[0]=buf[2];DeathScope(g_to,true);
    assert(CoopDeathSkip(buf[0]));++buf[2][0x18];DeathScope(g_to,true);
    check(!g_cdSkippedObj,"new world inherited a pending failure");
    ClearDeathTimers();assert(CoopDeathSkip(buf[0]));++buf[0][0x18];clockMs+=15100;TickCoopDeath(g_to);
    check(!forced && !g_gameOverAt,"request delivered to replacement controller");
    ClearDeathTimers();forced=0;assert(CoopDeathSkip(buf[0]));
    g_to.pc[0]=buf[7];clockMs+=15100;TickCoopDeath(g_to);
    check(!forced,"removed controller retained pending game-over ownership");g_to.pc[0]=buf[0];
    ClearDeathTimers();forced=0;assert(CoopDeathSkip(buf[0]));++buf[4][0x18];clockMs+=15100;TickCoopDeath(g_to);
    check(!forced,"replacement dead pawn inherited prior rescue deadline");
    ClearDeathTimers();forced=0;assert(CoopDeathSkip(buf[0]));buf[4][8]=0;TickCoopDeath(g_to);
    buf[3][8]=1;clockMs+=15100;TickCoopDeath(g_to);
    check(!forced,"different death consumed a recovered player's timer");
    ClearDeathTimers();forced=0;buf[3][8]=0;buf[4][8]=1;
    assert(CoopDeathSkip(buf[0]));scene=true;clockMs+=15100;TickCoopDeath(g_to);
    check(!forced,"scripted moment interrupted by stale game over");
    ClearDeathTimers();forced=0;scene=false;assert(CoopDeathSkip(buf[0]));
    clockMs+=15100;TickCoopDeath(g_to);check(forced==1,"sustained death lost");
    ClearDeathTimers();forced=0;
    *(BYTE**)(buf[1]+0x1d0)=buf[4];slots[1].state=3;
    TickCoopDeath(g_to);clockMs+=4100;ClearDeathTimers();TickCoopDeath(g_to);
    check(PawnOf(buf[1])==buf[4] && slots[1].state==3,"old respawn timer survived restart");
    *(BYTE**)(buf[1]+0x1d0)=buf[4];slots[1].state=3;
    TickCoopDeath(g_to);clockMs+=4100;++buf[1][0x18];TickCoopDeath(g_to);
    check(PawnOf(buf[1])==buf[4] && slots[1].state==3,"replacement controller inherited dead duration");
    *(BYTE**)(buf[1]+0x1d0)=buf[4];slots[1].state=3;
    TickCoopDeath(g_to);clockMs+=4100;TickCoopDeath(g_to);
    check(!PawnOf(buf[1]) && slots[1].state==0,"normal respawn was not attempted");
    *(BYTE**)(buf[1]+0x1d0)=buf[4];slots[1].state=3;
    blocked=true;check(!CoopDeathSkip(buf[0]),"load barrier allowed game-over override");blocked=false;
    solo=true;check(!CoopDeathSkip(buf[0]),"old coop handler changed a solo mission");solo=false;
    buf[4][8]=0;
    for(auto p:{buf[3],buf[4]}) {*(float*)(p+0x84c)=300;*(float*)(p+0x850)=10;}
    TickDowned(g_to);check(*(float*)(buf[3]+0x84c)>1000,"downed protection not installed");
    g_to.npc=1;TickDowned(g_to);
    check(*(float*)(buf[3]+0x84c)==300 && *(float*)(buf[3]+0x850)==10,
          "last guest left permanent bleed-out override");
    g_to.npc=2;TickDowned(g_to);
    buf[3][9]=buf[4][9]=1;TickDowned(g_to);
    clockMs+=5100;TickDowned(g_to);
    check(*(float*)(buf[3]+0x84c)==400 && *(float*)(buf[3]+0x850)==400,
          "all down did not trigger bleed-out");
    buf[3][9]=buf[4][9]=0;TickDowned(g_to);
    check(*(float*)(buf[3]+0x84c)>1000,"reviving did not restore co-op mode");
    *(float*)(buf[3]+0x850)=15;TickDowned(g_to);
    ++buf[4][0x18];TickDowned(g_to,false);
    check(*(float*)(buf[3]+0x84c)==300 && *(float*)(buf[3]+0x850)==15,
          "cleanup overwrote scripted drain");
    check(*(float*)(buf[4]+0x84c)>1000,"cleanup changed a replacement pawn");
    slots[1].pc=buf[0];
    check(!PlayersArrayAt(buf[5],g_shPlayersOff,g_to),"duplicate helper controller accepted");
    slots[1].pc=buf[1];slots[1].state=9;
    check(!PlayersArrayAt(buf[5],g_shPlayersOff,g_to),"malformed helper entry accepted");
    g_to.npc=4;g_to.pc[2]=buf[7];g_to.pc[3]=buf[8];
    *(BYTE**)(buf[7]+0x1d0)=buf[9];*(BYTE**)(buf[8]+0x1d0)=buf[10];
    for(auto p:{buf[3],buf[4],buf[9],buf[10]}) {
        p[8]=0;p[9]=1;*(float*)(p+0x84c)=300;*(float*)(p+0x850)=10;
    }
    TickDowned(g_to);clockMs+=4900;
    g_to.npc=3;TickDowned(g_to);clockMs+=200;TickDowned(g_to);
    check(!g_allDown,"shrinking roster inherited earlier bleed-out deadline");
    clockMs+=4700;++buf[1][0x18];TickDowned(g_to);
    clockMs+=200;TickDowned(g_to);
    check(!g_allDown,"new controller inherited earlier bleed-out deadline");
    clockMs+=3000;g_to.pc[1]=buf[7];g_to.pc[2]=buf[1];TickDowned(g_to);
    clockMs+=2000;TickDowned(g_to);
    check(g_allDown,"reordered roster cancelled a continuous bleed-out");
    buf[3][9]=0;TickDowned(g_to);assert(!g_allDown);
    unreadable=buf[3]+0x84c;TickDowned(g_to,false);
    unreadable=nullptr;clockMs+=100;TickDowned(g_to,false);
    check(*(float*)(buf[3]+0x84c)==300 && *(float*)(buf[3]+0x850)==10,
          "unreadable bleed-out fields lost their original values");
    g_to.npc=2;g_to.pc[1]=buf[1];*(BYTE**)(buf[1]+0x1d0)=buf[3];buf[3][9]=1;
    TickDowned(g_to);clockMs+=5100;TickDowned(g_to);
    check(!g_allDown && *(float*)(buf[3]+0x84c)==300,
          "two controllers sharing one downed pawn triggered party defeat");
    if(failures)return 1;
    puts("PASS: game identity, death ownership, respawn timer, load/solo gates and downed cleanup");
}
"""
vc=vcvars()
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'death.cpp').write_text(death,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc death.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'death.exe'],cwd=work,check=True,timeout=10)
    (Path(work)/'campaign.cpp').write_text(code,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc campaign.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'campaign.exe'],cwd=work,check=True,timeout=10)

"""Exercise the actual progress, marker and camera code with simulated UE3 objects."""
from support import vcvars
from pair_logs import compare, parse
import subprocess,sys,tempfile
from pathlib import Path
src=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
sync=(src/'sync.inc').read_text(encoding="utf8")
mirror=(src/'mirror.inc').read_text(encoding="utf8")
trace=(src/"trace.inc").read_text(encoding="utf8")
gameplay=(src/"gametick.inc").read_text(encoding="utf8")
identity=gameplay[gameplay.index("struct StoryObject"):gameplay.index("static BYTE* StoryGame(")]
program=r"""
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
struct TArr {void** Data;int Num,Max;};
DWORD clockMs=100;
#define GetTickCount() clockMs
BYTE obj[13][1024]={};
bool loaded=false,duplicateDoor=false;
char logged[2048];
void Log(const char* fmt,...){va_list args;va_start(args,fmt);vsnprintf(logged,sizeof(logged),fmt,args);va_end(args);}
bool IsObjFast(BYTE* p){return p!=nullptr;}
namespace Movement { bool Valid(const float* p){return p && p[0]>=-10000000 && p[0]<=10000000;} }
static int locationReads, classReads, tableReads, labelChecks, typeWalks;
static float* LocOf(BYTE* p){++locationReads;return (float*)(p+0xe4);}
static unsigned ClassIdByName(const char* s){++classReads;return !strcmp(s,"TargetPoint") ? 17u:0;}
static void* actors[4]={obj[2],obj[6],obj[7],obj[8]};
static TArr all={actors,3,3};
static TArr* GObj(){++tableReads;return &all;}
static constexpr unsigned kGNamesRva=0;
static bool NameCandidate(const TArr*,const BYTE* p,const char* label,unsigned,unsigned number=0) {
    ++labelChecks;
    return !number && ((loaded && (p==obj[2] || (p==obj[8] && duplicateDoor)) && !strcmp(label,"Door_1")) ||
            (p==obj[7] && !strcmp(label,"Door_2")));
}
BYTE* FindInstanceOfClass(const char*,BYTE** cls){++typeWalks;*cls=obj[3];return obj[4];}
const char* markerType="TnObjectiveMarkerTypeGoal";
const char* ownerType="TnPanel";
void ClassNameOf(BYTE* p,char* s,size_t n){strcpy_s(s,n,p==obj[2]?ownerType:markerType);}
void ObjLabel(BYTE* p,char* s,size_t n){strcpy_s(s,n,p==obj[7]?"Door_2":"Door_1");}
void* GameRealloc(void*,int){return nullptr;}
struct FStr {wchar_t* Data;int Num,Max;};
const void* unreadable;
bool Rd(const void* ptr,size_t){return ptr && ptr!=unreadable;}
struct TickObjs {int ngame,npc; BYTE* pc[4];};
bool g_camView=true;
bool IsLocalPC(BYTE* p){return p==obj[5];}
bool InList(BYTE* p,BYTE* const* a,int n){while(n--)if(a[n]==p)return true;return false;}
BYTE* PawnOf(BYTE* pc){return pc+48;}
void StateName(BYTE*,char* s,size_t){*s=0;}
int views=0;
bool MirrorSetView(BYTE* pc,BYTE* target,const char*){
    assert(target==((*(DWORD*)(obj[5]+0x360))?obj[9]:PawnOf(pc)));
    ++views;return true;
}
int g_readyEpoch=21,g_releaseEpoch=21,g_guestLoadedEpoch=21,extra=0;
LONG g_syncGeneration=0;
""" +identity+sync[sync.index("static bool SetFStr("):sync.index("// ---",sync.index("static bool SetFStr("))]+sync[sync.index("static const wchar_t* BankStr("):sync.index("static BYTE* FindObjByLabel(")]+sync[sync.index("struct StoryLabelFilter"):sync.index("static void TpMarkerCommand")]+mirror[mirror.index("static void TickCamView(const TickObjs& t) {"):mirror.index("//",mirror.index("\n}",mirror.index("static void TickCamView(const TickObjs& t) {"))+2)]+r"""
static BYTE* MarkerActor(const char* label,const char* anchor,int x,int y,int z,int& ambiguous) {
    MarkerQuery q={};
    strcpy_s(q.label,label);strcpy_s(q.anchor,anchor);
    q.target[0]=(float)x;q.target[1]=(float)y;q.target[2]=(float)z;
    ResolveMarkerActors(&q,1);
    return q.result(ambiguous);
}
const char kSyncMagic[]="FOCS1\n";
BYTE* ObjectiveManager(const TickObjs&){return obj[0];}
int MirrorSnap(const TickObjs&,char*,size_t){++extra;return 0;}
int ChapterSnap(const TickObjs&,char*,size_t){++extra;return 0;}
void TickTrace(const TickObjs&){}
void TickKismetLog(const TickObjs&,bool solo){assert(solo);}
StoryActivity previewEvents;
int PawnWeaponField(){return 0;}
void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,"L01_TheExodus_BASE_m");}
bool AbilityProps(){return true;}
bool PawnDowned(BYTE*){return false;}
bool SceneScripted(BYTE*){return false;}
bool Rd(BYTE*,int){return true;}
int ReadActions(BYTE*){return 73;}
"""+sync[sync.index("static int SyncGetInt(const"):sync.index("static void PostKey(",sync.index("static int SyncGetInt(const"))]+sync[sync.index("static int StoryPacket("):sync.index("struct ReceivedSnapshot")]+trace[trace.index("static void TickSoloAudit("):trace.index("static void TickTraceAll(")]+r"""
int main(){
    for(auto c:{"SeqEvent_LOS","SeqEvent_PickupStatusChange","TnSeqEvent_Interact","SeqEvent_Touch","SeqAct_SetActiveCheckpoint","TnSeqAct_AiUseInteract","SeqAct_SetWeaponAmmo"})storyActivity.note(c);
    assert(storyActivity.revision==5 && storyActivity.focused(4099) && !storyActivity.focused(4100));
    storyActivity.note("SeqAct_TnObjectiveMarker");
    storyActivity.note("SeqAct_TnSetCurrentObjective");
    assert(storyActivity.revision==7);
    for(int count:storyActivity.counts)assert(count==1);
    assert(!storyActivity.scriptedShield(100));
    storyActivity.note("SeqAct_TogglePseudoGodMode");
    assert(storyActivity.scriptedShield(8099) && !storyActivity.scriptedShield(8100));
    assert(NewStorySnapshot(22,4,10)&&!NewStorySnapshot(22,4,11)&&!NewStorySnapshot(22,3,12));
    assert(NewStorySnapshot(23,1,13)&&!NewStorySnapshot(22,5,14));
    assert(NewStorySnapshot(5,1,15,1)&&!NewStorySnapshot(5,1,16,1));
    // A bank can exist before its localized strings or the deferred HUD buffer.
    FStr captions[2]={};wchar_t label[]=L"Follow",deferred[16]={};
    *(TArr*)(obj[0]+0x48)={(void**)captions,2,2};
    ApplyObjective(obj[0],1);assert(!*(int*)(obj[0]+0x3c));
    captions[1]={label,7,7};ApplyObjective(obj[0],1);assert(!*(int*)(obj[0]+0x3c));
    *(FStr*)(obj[0]+0x54)={deferred,0,16};ApplyObjective(obj[0],1);
    assert(*(int*)(obj[0]+0x3c)==1 && !wcscmp(deferred,label));
    TArr* a=(TArr*)(obj[0]+0x28);a->Max=4;a->Data=(void**)obj[1];
    const char* text="\nmk=Door_1,TnObjectiveMarkerTypeGoal,5\nmkdone=1\n";
    ApplyMarkers(obj[0],text,22,1);assert(a->Num==0);
    loaded=true;clockMs+=800;ApplyMarkers(obj[0],text,22,1);assert(a->Num==1);
    a->Num=0;ApplyMarkers(obj[0],text,22,1);assert(a->Num==1);
    *(BYTE**)(obj[1]+0xc)=obj[12]; // stale but still live object in a mirrored row
    ApplyMarkers(obj[0],text,22,1);assert(*(BYTE**)(obj[1]+0xc)==obj[2]);
    char out[200]; assert(HostMarkers(obj[0],out,5)<0);
    int ambiguous=0;
    for(int k:{2,6}) {*(unsigned*)(obj[k]+0x14)=17;LocOf(obj[k])[0]=1500.f;}
    assert(!MarkerActor("Door_2","TargetPoint",1501,0,0,ambiguous) && ambiguous==1);
    int failures=0;
    if(MarkerActor("Door_1","TargetPoint",1501,0,0,ambiguous)) {
        puts("FAIL: first duplicate exact marker selected"); ++failures;
    }
    *(unsigned*)(obj[7]+0x14)=17;LocOf(obj[7])[0]=1500.f;
    if(MarkerActor("Door_2","TargetPoint",1501,0,0,ambiguous)!=obj[7]) {
        puts("FAIL: unique exact marker hidden by two earlier nearby actors"); ++failures;
    }
    *(unsigned*)(obj[7]+0x14)=0;
    LocOf(obj[6])[0]=1900.f;
    assert(MarkerActor("Door_2","TargetPoint",1501,0,0,ambiguous)==obj[2]);
    assert(!MarkerActor("Door_2","TnPlayerPawn",1501,0,0,ambiguous));
    assert(!MarkerActor("Door_2","TargetPoint",2500,0,0,ambiguous));
    ownerType="TargetPoint";assert(HostMarkers(obj[0],out,sizeof(out))>0 && strstr(out,",TargetPoint,1500,0,0"));
    ownerType="TnPanel";
    alignas(4) BYTE many[64*0x1c]={};
    for(int i=0;i<64;i++) memcpy(many+i*0x1c,obj[1],0x1c);
    TArr saved=*a; *a={(void**)many,64,64};
    ownerType="TargetPoint";
    char parts[22][801]={},original[kMarkerBytes]={};
    int target=HostMarkers(obj[0],original,sizeof(original));assert(target>1000);
    int pages=(target+kMarkerPage-1)/kMarkerPage;
    for(int i=0;i<pages;++i){
        parts[i][0]='\n';
        int size=MarkerPacket(obj[0],parts[i]+1,800,false);
        assert(size>0 && size<800 && strstr(parts[i],"\nmkpage="));
    }
    assert(!CompleteMarkers("\nmkpage=1,29,400:bad\n",22,0));
    assert(!CompleteMarkers("\nmkpage=1,0,576:bad\n",22,0));
    // Lost first page, out-of-order receive, then socket replacement.
    for(int i=pages-1;i>0;--i) assert(!CompleteMarkers(parts[i],22,0));
    assert(!CompleteMarkers(parts[0],22,1));
    for(int i=pages-1;i>1;--i) assert(!CompleteMarkers(parts[i],22,1));
    const char* whole=CompleteMarkers(parts[1],22,1);
    assert(whole && !strcmp(whole+1,original));
    assert(!CompleteMarkers(parts[1],23,1));
    *a=saved;ownerType="TnPanel";
    assert(MarkerPacket(obj[0],out,sizeof(out),false)>0 && strstr(out,"mkdone=1\n"));
    puts("PASS: delayed objective, marker pages, loss, reordering, reconnect and live actor replacement");
    markerType="TnObjectiveMarkerTypeTransformerCampaign";
    assert(HostMarkers(obj[0],out,sizeof(out))>0);
    ownerType="TnPlayerPawnCampaign";assert(HostMarkers(obj[0],out,sizeof(out))==0);
    markerType="TnObjectiveMarkerTypeDownedAlly";assert(HostMarkers(obj[0],out,sizeof(out))==0);
    markerType="TnObjectiveMarkerTypeGoal";
    *(int*)(obj[1]+0x10)=17;
    ApplyMarkers(obj[0],text,22,1);assert(a->Num==1 && *(int*)(obj[1]+0x10)==17);
    *(BYTE**)(obj[1]+0xc)=obj[12];
    ApplyMarkers(obj[0],text,22,1);assert(a->Num==2);
    a->Num=0;
    ApplyMarkers(obj[0],text,22,1);assert(a->Num==1 && *(int*)(obj[1]+0x10)==1005);
    ApplyMarkers(obj[0],"\nmkdone=1\n",22,2);assert(a->Num==0);
    loaded=false;
    a->Num=1;memset(a->Data,0,0x1c);
    *(int*)(obj[1]+0x10)=17;
    ApplyMarkers(obj[0],"\nmk=Door_1,TnObjectiveMarkerTypeGoal,5\nmk=Door_2,TnObjectiveMarkerTypeGoal,6\n",22,3);
    assert(a->Num==2 && *(int*)(obj[1]+0x10)==17);
    ApplyMarkers(obj[0],"\nmkdone=1\n",22,3);
    if(a->Num!=1) {puts("FAIL: pending lookup blocked a newer clear in the same revision");++failures;}
    ApplyMarkers(obj[0],"\nmkdone=1\n",22,4);assert(a->Num==1);
    // Native IDs are not reserved for us. Even an empty host update must
    // preserve a native row, including when a mirrored wire ID collides.
    loaded=true;
    *(int*)(obj[1]+0x10)=1005;
    *(BYTE**)(obj[1]+0xc)=obj[12];
    ApplyMarkers(obj[0],text,22,5);
    if(a->Num!=2 || *(int*)(obj[1]+0x10)!=1005 || *(int*)(obj[1]+0x1c+0x10)==1005) {
        puts("FAIL: local marker lost or ID reused on collision"); ++failures;
    }
    ApplyMarkers(obj[0],"\nmkdone=1\n",22,6);
    if(a->Num!=1 || *(BYTE**)(obj[1]+0xc)!=obj[12]) {
        puts("FAIL: empty host update removed a native marker"); ++failures;
    }
    a->Num=0;
    ApplyMarkers(obj[0],text,22,7);assert(a->Num==1);
    loaded=false;++obj[2][4]; // same address, now another object
    ApplyMarkers(obj[0],text,22,7);
    if(a->Num) {puts("FAIL: marker survived reuse of the actor address");++failures;}
    loaded=true;--obj[2][4];
    ApplyMarkers(obj[0],text,22,8);assert(a->Num==1);
    for(auto invalid:{
        "\nmk=Door_1,TnObjectiveMarkerTypeGoal,11oops\n",
        "\nmk=Door_1,TnObjectiveMarkerTypeGoal,11,TargetPoint,1500,0,0,7\n",
        "\nmk=Door_1,TnObjectiveMarkerTypeGoal,11\nmk=Door_2,TnObjectiveMarkerTypeGoal,11\n",
        "\nmk=Door_1,TnObjectiveMarkerTypeGoal,11\nmk=Door_2,TnObjectiveMarkerTypeGoal,12",
    }) {
        ApplyMarkers(obj[0],invalid,22,8);
        if(a->Num!=1 || *(int*)(obj[1]+0x10)!=1005) {
            puts("FAIL: malformed marker set replaced active rows");++failures;
        }
        clockMs+=800;ApplyMarkers(obj[0],text,22,8);
    }
    // All 64 rows refer to the same landmark. Cache the class and load each
    // candidate position once, while still checking for later duplicates.
    *a={(void**)many,0,64};
    classReads=tableReads=locationReads=0;
    ApplyMarkers(obj[0],whole,23,9);
    printf("Marker batch of 64: table=%d class=%d locations=%d\n",tableReads,classReads,locationReads);
    if(a->Num!=1 || tableReads>1 || classReads>1 || locationReads>2) {
        puts("FAIL: repeated table walks per marker or incorrect target count");++failures;
    }
    *a=saved;
    a->Num=0;
    ApplyMarkers(obj[0],text,24,10);assert(a->Num==1);
    // A native marker inserted in front has the same ID, class and type
    // as our row. The original actor is still in the second row.
    memcpy(obj[1]+0x1c,obj[1],0x1c);a->Num=2;
    *(BYTE**)(obj[1]+0xc)=obj[12];
    ApplyMarkers(obj[0],"\nmkdone=1\n",24,11);
    if(a->Num!=1 || *(BYTE**)(obj[1]+0xc)!=obj[12]) {
        puts("FAIL: kept the mirror and removed a native row inserted before it");++failures;
    }
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    a->Num=0;
    MarkerObservation result;
    ApplyMarkers(obj[0],text,25,12,&result);
    check(a->Num==1,"unique actor was not applied");
    check(result.mirrored==1 && !result.pending && !result.ambiguous,"missing mirror observation");
    duplicateDoor=true;all.Num=all.Max=4;clockMs+=800;
    ApplyMarkers(obj[0],text,25,12,&result);
    check(a->Num==0,"new streamed duplicate kept the old marker on the wrong door");
    check(!result.mirrored && result.pending==1 && result.ambiguous==1,"ambiguous mirror was reported as applied");
    ApplyMarkers(obj[0],text,25,12,&result);
    check(!result.mirrored && result.pending==1 && result.ambiguous==1,"cached observation lost its ambiguity");
    duplicateDoor=false;all.Num=all.Max=3;clockMs+=800;
    ApplyMarkers(obj[0],text,25,12);
    check(a->Num==1,"marker did not recover after the duplicate left");
    labelChecks=typeWalks=0;
    for(int tick=0;tick<40;tick++){clockMs+=15;ApplyMarkers(obj[0],text,25,12);}
    check(!labelChecks && !typeWalks,"unchanged marker set rescanned on a short frame");
    // A streamed object can take an empty slot without growing GObjects.
    actors[1]=obj[8];duplicateDoor=true;
    for(int tick=0;tick<5;tick++){clockMs+=250;ApplyMarkers(obj[0],text,25,12,&result);}
    check(!a->Num && result.ambiguous==1 && result.pending==1,"same-size slot reuse left a false target");
    actors[1]=obj[6];duplicateDoor=false;clockMs+=800;
    ApplyMarkers(obj[0],text,25,12,&result);
    check(a->Num==1 && result.mirrored==1,"same-size unique target did not recover");
    const char* anchored="\nmk=Door_1,TnObjectiveMarkerTypeGoal,5,TargetPoint,1500,0,0\nmkdone=1\n";
    ApplyMarkers(obj[0],anchored,25,13,&result);
    check(a->Num==1 && result.mirrored==1,"anchor missing before movement");
    LocOf(obj[2])[0]=1700;
    clockMs+=1100;ApplyMarkers(obj[0],anchored,25,13,&result);
    check(!a->Num && result.pending==1,"landmark outside the requested radius still shown");
    LocOf(obj[2])[0]=1500;
    ApplyMarkers(obj[0],text,25,14);
    // New storage with a native row that happens to reuse a mirror's ID.
    // Exact actor matches may travel with a reallocation, guesses may not.
    alignas(4) BYTE replacement[0x1c*3]={};
    for(int replaceType=0;replaceType<2;replaceType++){
        memcpy(replacement,obj[1],0x1c);
        *(BYTE**)(replacement+0xc)=obj[12];
        if(replaceType)++obj[4][4];
        *a={(void**)replacement,1,3};
        ApplyMarkers(obj[0],"\nmkdone=1\n",25,15);
        check(a->Num==1 && *(BYTE**)(replacement+0xc)==obj[12],"cleared unrelated native marker in replacement array");
        *a={(void**)obj[1],0,4};ApplyMarkers(obj[0],text,25,14);
    }
    memcpy(replacement,obj[1],0x1c);
    *a={(void**)replacement,1,3};
    ApplyMarkers(obj[0],"\nmkdone=1\n",25,15);
    check(a->Num==0,"mirror survived relocation of an otherwise identical array");
    *(int*)(replacement+0x10)=17;
    *(BYTE**)(replacement+0x18)=nullptr;
    a->Num=1;ApplyMarkers(obj[0],text,25,16,&result);
    check(a->Num==2 && result.mirrored==1 && *(int*)(replacement+0x10)==17,"incomplete native row hid a valid host marker");
    *(BYTE**)(replacement+0x18)=obj[4];
    ApplyMarkers(obj[0],text,25,16,&result);
    check(a->Num==1 && result.mirrored==0 && *(int*)(replacement+0x10)==17,"native type recovery left a second marker");
    // A readable object can occupy the old type address with a different
    // class. Keep the native row but do not count it as a valid replacement.
    *(unsigned*)(obj[4]+0x14)=18;
    *(unsigned*)(obj[11]+0x14)=37;
    *(BYTE**)(replacement+0x18)=obj[11];
    ApplyMarkers(obj[0],text,25,16,&result);
    check(a->Num==2 && result.mirrored==1,"unrelated live object passed as an objective marker type");
    *(unsigned*)(obj[11]+0x14)=18;
    ApplyMarkers(obj[0],text,25,16,&result);
    check(a->Num==1 && !result.mirrored,"different instance of correct marker class was rejected");
    *a={(void**)obj[1],0,4};
    void* population[512]={obj[2],obj[6],obj[7]};
    for(int k=3;k<512;k++)population[k]=obj[11];
    all={population,400,512};clockMs+=1100;
    ApplyMarkers(obj[0],text,25,17);
    labelChecks=typeWalks=0;
    for(int tick=0;tick<40;++tick){++all.Num;clockMs+=250;ApplyMarkers(obj[0],text,25,17);}
    printf("Marker growth, 40 updates: labels=%d type searches=%d\n",labelChecks,typeWalks);
    check(a->Num==1 && !typeWalks && labelChecks<10000,"growth repeated full actor and type searches");
    population[all.Num++]=obj[8];duplicateDoor=true;clockMs+=50;
    ApplyMarkers(obj[0],text,25,17,&result);
    check(!a->Num && result.ambiguous==1,"new duplicate in appended tail was ignored");
    duplicateDoor=false;all={actors,3,3};clockMs+=800;
    ApplyMarkers(obj[0],text,25,12);
    unreadable=a->Data;
    check(HostMarkers(obj[0],out,sizeof(out))<0,"unavailable host rows became a complete set");
    ApplyMarkers(obj[0],"\nmkdone=1\n",25,13);
    check(a->Num==1,"guest wrote to unavailable marker storage");
    unreadable=nullptr;
    *(FStr*)(obj[0]+0x54)={deferred,17,16};
    check(!SetFStr(obj[0]+0x54,L"Changed"),"invalid deferred objective storage was overwritten");
    *(FStr*)(obj[0]+0x54)={deferred,0,16};unreadable=deferred;
    check(!SetFStr(obj[0]+0x54,L"Changed"),"unavailable deferred caption was overwritten");
    unreadable=nullptr;
    check(!CompleteMarkers("\nmkdone=1\nmk=Door_1,TnObjectiveMarkerTypeGoal,5\n",25,0),
          "accepted marker data after a completion flag");
    check(!CompleteMarkers("\nmkdone=1\nmkdone=1\n",25,0),"accepted duplicate marker completion");
    markerType="TnObjectiveMarkerTypeGoal";loaded=true;
    MarkerQuery repeats[64]={};
    for(auto& q:repeats)strcpy_s(q.label,"Door_1");
    labelChecks=0;
    ResolveMarkerActors(repeats,64);
    int unresolved=0;
    for(auto& q:repeats) if(q.result(unresolved)!=obj[2]) ++unresolved;
    printf("Marker names repeated 64 times: comparisons=%d\n",labelChecks);
    check(!unresolved && labelChecks<=6,"identical actor queries repeated lookups");
    if(!failures) puts("PASS: 64 landmarks in one scan, actor reuse, malformed sets and clear during retry");
    if(failures) return 1;
    puts("PASS: native marker ownership, ID collision and order-independent landmark matches");
    TickObjs t={1,2,{obj[5],obj[6],obj[7],obj[8]}};
    a->Num=0;
    previewEvents.note("SeqEvent_PickupStatusChange");
    TickSoloAudit(t);
    assert(!extra && strstr(logged,"audit=solo_preview") && strstr(logged,"epoch=0 release=0") &&
           strstr(logged,"actions=73") && strstr(logged,"counts=1,0,1,0,0,0") && strstr(logged,"attemptedMask=0 acceptedMask=0"));
    char packet[1000];
    int bytes=StoryPacket(t,"L01_TheExodus_BASE_m",previewEvents,73,71,false,packet);
    assert(extra==2 && (int)strlen(packet)==bytes);
    PacketAudit("host",packet,bytes,7,5);
    assert(strstr(logged,"audit=host seq=71 epoch=21 release=21") && strstr(logged,"attemptedMask=7 acceptedMask=5"));
    puts(logged);
    PacketAudit("guest_accepted",packet,bytes,0,0);
    assert(strstr(logged,"audit=guest_accepted seq=71"));
    puts(logged);
    ApplyMarkers(obj[0],"\nmkdone=1\n",21,previewEvents.revision,&result);
    ObserveGuestHud(obj[0],21,71,0,1,previewEvents.revision,result,clockMs);
    assert(strstr(logged,"hud_apply epoch=21 seq=71 target=1 obj=1 markers=0 mirrored=0 pending=0 ambiguous=0 revision=1"));
    puts(logged);
    logged[0]=0;
    ObserveGuestHud(obj[0],21,72,0,1,1,result,clockMs+4999);
    assert(!logged[0]);
    ObserveGuestHud(obj[0],21,73,0,1,1,result,clockMs+5000);
    assert(strstr(logged,"seq=73 "));
    ObserveGuestHud(nullptr,21,74,0,1,1,{},clockMs+5100);
    assert(strstr(logged,"target=1 obj=-2 markers=-1 mirrored=-1 pending=-1 ambiguous=-1"));
    ObserveGuestHud(obj[0],21,75,0,0,1,{},clockMs+5200);
    assert(strstr(logged,"target=0 obj=1 markers=0 mirrored=-1"));
    ObserveGuestHud(obj[0],21,76,1,0,1,{},clockMs+5300);
    assert(strstr(logged,"seq=76 "));
    puts("PASS: solo observation, packet contents, partial sends and guest correlation");
    TickCamView(t);assert(!views);
    *(DWORD*)(obj[5]+0x360)=0x20000;*(BYTE**)(obj[5]+0x378)=obj[9];
    TickCamView(t);assert(views==1);t.npc=4;TickCamView(t);assert(views==3);
    ++obj[6][0x18];TickCamView(t);assert(views==4);
    ++obj[9][0x18];TickCamView(t);TickCamView(t);assert(views==7);
    ++g_readyEpoch;TickCamView(t);assert(views==10);
    ++g_syncGeneration;TickCamView(t);assert(views==13);
    *(DWORD*)(obj[5]+0x360)=0;TickCamView(t);TickCamView(t);assert(views==16);
    *(DWORD*)(obj[5]+0x360)=0x20000;TickCamView(t);assert(views==19);
    // The local controller and one guest are replaced on the same tick
    // the camera ends. Only the two surviving guests need their own view.
    ++obj[5][0x18];++obj[6][4];*(DWORD*)(obj[5]+0x360)=0;
    TickCamView(t);TickCamView(t);assert(views==21);
    *(DWORD*)(obj[5]+0x360)=0x20000;TickCamView(t);assert(views==24);
    ++obj[5][0x18];TickCamView(t);TickCamView(t);assert(views==27);
    *(DWORD*)(obj[5]+0x360)=0;TickCamView(t);assert(views==30);
    puts("PASS: activities, stale snapshots, marker reload, late cameras and own view");
}
"""
vc=vcvars()
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'activity.cpp').write_text('#include <initializer_list>\n'+program,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc activity.cpp',cwd=work,shell=True,check=True)
    result=subprocess.run([Path(work)/'activity.exe'],cwd=work,stdout=subprocess.PIPE,timeout=10)
    sample=result.stdout
    if result.returncode:
        print(sample.decode("utf8",errors="replace"))
        result.check_returncode()
    events=[line for line in sample.splitlines() if line.startswith(b"sync: audit=")]
    hud, = (line for line in sample.splitlines() if line.startswith(b"sync: hud_apply "))
    events[1]+=b"\n"+hud
    host,guest=[parse({"game.log":line+b"\n"},role) for role,line in zip(("host","guest"),events,strict=True)]
    comparison=compare(host,guest,1)["epochs"][0]
    assert comparison["equal"]==1 and not comparison["incomplete_or_ambiguous"]
    applied=comparison["guest_hud_apply"]
    assert applied["observations"]==applied["with_logged_accept"]==applied["objective_matches"]==1
    print("\n".join(line.decode() for line in sample.splitlines() if line.startswith((b"PASS:",b"Marker "))))
    print("PASS: actual StoryPacket, PacketAudit and post-update HUD -> paired report")

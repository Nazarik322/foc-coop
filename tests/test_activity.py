"""Exercise the actual progress, marker and camera code with simulated UE3 objects."""
from support import vcvars
from pair_logs import compare, parse
import subprocess,sys,tempfile
from pathlib import Path
src=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
sync=(src/'sync.inc').read_text(encoding="utf8")
mirror=(src/'mirror.inc').read_text(encoding="utf8")
trace=(src/"trace.inc").read_text(encoding="utf8")
program=r"""
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <cstring>
struct TArr {void** Data;int Num,Max;};
DWORD clockMs=100;
#define GetTickCount() clockMs
BYTE obj[13][1024]={};
bool loaded=false;
char logged[2048];
void Log(const char* fmt,...){va_list args;va_start(args,fmt);vsnprintf(logged,sizeof(logged),fmt,args);va_end(args);}
bool IsObjFast(BYTE* p){return p!=nullptr;}
namespace Movement { bool Valid(const float* p){return p && p[0]>=-10000000 && p[0]<=10000000;} }
static float* LocOf(BYTE* p){return (float*)(p+0xe4);}
static unsigned ClassIdByName(const char* s){return !strcmp(s,"TargetPoint") ? 17u:0;}
static void* actors[3]={obj[2],obj[6],obj[7]};
static TArr all={actors,3,3};
static TArr* GObj(){return &all;}
BYTE* FindObjByLabel(const char* s,bool unique){assert(unique);return loaded || !strcmp(s,"Door_2")?obj[2]:nullptr;}
BYTE* FindInstanceOfClass(const char*,BYTE** cls){*cls=obj[3];return obj[4];}
const char* markerType="TnObjectiveMarkerTypeGoal";
const char* ownerType="TnPanel";
void ClassNameOf(BYTE* p,char* s,size_t n){strcpy_s(s,n,p==obj[2]?ownerType:markerType);}
void ObjLabel(BYTE* p,char* s,size_t n){strcpy_s(s,n,p==obj[7]?"Door_2":"Door_1");}
void* GameRealloc(void*,int){return nullptr;}
struct FStr {wchar_t* Data;int Num,Max;};
bool Rd(const void* ptr,size_t){return ptr!=nullptr;}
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
""" +sync[sync.index("static bool SetFStr("):sync.index("// ---",sync.index("static bool SetFStr("))]+sync[sync.index("static const wchar_t* BankStr("):sync.index("static BYTE* FindObjByLabel(")]+sync[sync.index("struct StoryActivity"):sync.index("static void TpMarkerCommand")]+mirror[mirror.index("static void TickCamView(const TickObjs& t) {"):mirror.index("//",mirror.index("\n}",mirror.index("static void TickCamView(const TickObjs& t) {"))+2)]+r"""
const char kSyncMagic[]="FOCS1\n";
int g_readyEpoch=21,g_releaseEpoch=21,g_guestLoadedEpoch=21,extra=0;
LONG g_syncGeneration=0;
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
    *a=saved;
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
    puts("PASS: solo observation, packet contents, partial sends and guest correlation");
    TickCamView(t);assert(!views);
    *(DWORD*)(obj[5]+0x360)=0x20000;*(BYTE**)(obj[5]+0x378)=obj[9];
    TickCamView(t);assert(views==1);t.npc=4;TickCamView(t);assert(views==3);
    *(DWORD*)(obj[5]+0x360)=0;TickCamView(t);TickCamView(t);assert(views==6);
    puts("PASS: activities, stale snapshots, marker reload, late cameras and own view");
}
"""
vc=vcvars()
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'activity.cpp').write_text('#include <initializer_list>\n'+program,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc activity.cpp',cwd=work,shell=True,check=True)
    sample=subprocess.check_output([Path(work)/'activity.exe'],cwd=work,timeout=10)
    events=[line for line in sample.splitlines() if line.startswith(b"sync: audit=")]
    host,guest=[parse({"game.log":line+b"\n"},role) for role,line in zip(("host","guest"),events,strict=True)]
    comparison=compare(host,guest,1)["epochs"][0]
    assert comparison["equal"]==1 and not comparison["incomplete_or_ambiguous"]
    print("\n".join(line.decode() for line in sample.splitlines() if line.startswith(b"PASS:")))
    print("PASS: actual StoryPacket and PacketAudit -> paired report")

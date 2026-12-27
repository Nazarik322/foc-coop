"""Exercise the actual progress, marker and camera code with simulated UE3 objects."""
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
BYTE* FindObjByLabel(const char* s){return loaded || !strcmp(s,"Door_2")?obj[2]:nullptr;}
BYTE* FindInstanceOfClass(const char*,BYTE** cls){*cls=obj[3];return obj[4];}
const char* markerType="TnObjectiveMarkerTypeGoal";
const char* ownerType="TnPanel";
void ClassNameOf(BYTE* p,char* s,size_t n){strcpy_s(s,n,p==obj[2]?ownerType:markerType);}
void ObjLabel(BYTE*,char* s,size_t n){strcpy_s(s,n,"Door_1");}
void* GameRealloc(void*,int){assert(false);return nullptr;}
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
""" +sync[sync.index("struct StoryActivity"):sync.index("static void TpMarkerCommand")]+mirror[mirror.index("static void TickCamView(const TickObjs& t) {"):mirror.index("//",mirror.index("\n}",mirror.index("static void TickCamView(const TickObjs& t) {"))+2)]+r"""
const char kSyncMagic[]="FOCS1\n";
int g_readyEpoch=21,g_releaseEpoch=21,extra=0;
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
"""+sync[sync.index("static int SyncGetInt(const"):sync.index("static void PostKey(",sync.index("static int SyncGetInt(const"))]+sync[sync.index("static int StoryPacket("):sync.index("static void TickSync(const TickObjs& t) {")]+trace[trace.index("static void TickSoloAudit("):trace.index("static void TickTraceAll(")]+r"""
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
    TArr* a=(TArr*)(obj[0]+0x28);a->Max=4;a->Data=(void**)obj[1];
    const char* text="\nmk=Door_1,TnObjectiveMarkerTypeGoal,5\nmkdone=1\n";
    ApplyMarkers(obj[0],text,22,1);assert(a->Num==0);
    loaded=true;clockMs+=800;ApplyMarkers(obj[0],text,22,1);assert(a->Num==1);
    a->Num=0;ApplyMarkers(obj[0],text,22,1);assert(a->Num==1);
    char out[200]; assert(HostMarkers(obj[0],out,5)<0);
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
    PacketAudit("guest_accepted",packet,bytes,0,0);
    assert(strstr(logged,"audit=guest_accepted seq=71"));
    puts("PASS: solo observation, packet contents, partial sends and guest correlation");
    TickCamView(t);assert(!views);
    *(DWORD*)(obj[5]+0x360)=0x20000;*(BYTE**)(obj[5]+0x378)=obj[9];
    TickCamView(t);assert(views==1);t.npc=4;TickCamView(t);assert(views==3);
    *(DWORD*)(obj[5]+0x360)=0;TickCamView(t);TickCamView(t);assert(views==6);
    puts("PASS: activities, stale snapshots, marker reload, late cameras and own view");
}
"""
vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'activity.cpp').write_text('#include <initializer_list>\n'+program,encoding="utf8")
    subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc activity.cpp',cwd=work,shell=True,check=True)
    subprocess.run([Path(work)/'activity.exe'],cwd=work,check=True,timeout=10)

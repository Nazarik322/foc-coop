"""Compile the actual campaign panel with simulated buttons, no Steam or game."""
from pathlib import Path
import subprocess, sys, tempfile

STUB = r'''
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <string>
struct ImVec2 {float x,y; ImVec2(float a=0,float b=0):x(a),y(b){}};
struct ImVec4 {ImVec4(float,float,float,float){}};
struct ImGuiIO {float FontGlobalScale; ImVec2 DisplaySize;};
enum {ImGuiCond_Always,ImGuiWindowFlags_NoDecoration,ImGuiWindowFlags_AlwaysAutoResize,
      ImGuiWindowFlags_NoSavedSettings,ImGuiWindowFlags_NoFocusOnAppearing};
static std::string action,command,travel;
static bool UiButton(const char* label,ImVec2={}){if(action!=label)return false;action.clear();return true;}
namespace ImGui {
void SameLine(){} void SetNextWindowPos(ImVec2,int,ImVec2){} void SetNextWindowBgAlpha(float){}
void Begin(const char*,void*,int){} void TextDisabled(const char*){} void End(){}
void TextUnformatted(const char*){} void BeginChild(const char*,ImVec2,bool){}
float GetTextLineHeightWithSpacing(){return 20;} void TextWrapped(const char*,...){}
void PushID(int){} void PopID(){} void EndChild(){} void Separator(){}
void TextColored(ImVec4,const char*,...){} void Text(const char*,...){}
void BulletText(const char*,...){} bool BeginCombo(const char*,const char*){return true;}
void EndCombo(){} bool Selectable(const char* s,bool){return UiButton(s);}
}
#define FOC_VERSION "test"
#define ClipCursor(x) ((void)0)
#define GetTickCount() 20000u
static volatile LONG g_storyStarting;
static int g_lobbyRole,g_lobbyType,g_lobbyMax,g_relayMemberN,g_relayPeers,storyChapter;
static int g_hostMapStory,g_menuOpen,g_hostBoundPort,g_captureBind,g_hosting,g_hostMax;
static char g_relayMembers[8][64],g_relayState[160],g_relayRole[16],g_relayGo[128];
static char g_lobbyPw[32],g_lobbyJoinId[24],pendingName[128],inviteResult[32],g_hostTitle[96],g_hostModeName[32];
static unsigned long long pendingLobby,g_relayLobby;
static DWORD storyStatusAt=20000;
struct MapEntry {const char* title;const char* map;};
static MapEntry kChapters[]={{"First","L01_Test"},{"Second","L02_Test"}};
static void LobbyCreateThread(void*){g_lobbyRole=1;}
static void LobbyJoinThread(void*){g_lobbyRole=2;}
static void LobbyLeave(){g_lobbyRole=0;}
static bool StoryRelayLive(){return true;}
static void RelayDir(wchar_t* out){out[0]='.';out[1]=0;}
static void RelayCommand(const char* text){command=text;}
static void QueueCommand(const char* text){travel=text;}
static unsigned long long storyPlayLobby;
static bool g_langRu=false, g_storyFront=true;
static const char* Tr(const char* en,const char* ru){return g_langRu?ru:en;}
static const char* StateText(const char* s){return s;}
#include "party.inc"
static void choose(const char* s){action=s;DrawSteamParty();}
static void started(){for(int i=0;i<200 && g_storyStarting;i++) Sleep(5);assert(!g_storyStarting);}
int main(){
    ImGuiIO io={};action="Co-op";DrawSteamEntry(io);assert(g_menuOpen);
    choose("RU");assert(g_langRu);
    choose(u8"Получить приглашение Steam");started();
    assert(g_lobbyRole==2 && !strcmp(g_lobbyJoinId,"wait"));
    strcpy_s(g_relayRole,"join"); pendingLobby=1234;
    choose(u8"Играть");assert(travel.empty()&&command.empty());
    choose(u8"Принять приглашение");assert(command=="accept 1234");
    command.clear();choose(u8"Выйти из лобби");choose(u8"Создать закрытое лобби");started();
    assert(g_lobbyRole==1 && g_lobbyType==2 && g_lobbyMax==4);
    g_relayLobby=2345;strcpy_s(g_relayRole,"host");
    g_relayMemberN=1;
    choose(u8"Пригласить через Steam");assert(command=="invite");
    choose("Second");assert(g_hostMapStory==0);
    choose(u8"Отмена");assert(g_hostMapStory==0);
    choose("Second");choose(u8"Подтвердить");assert(g_hostMapStory==1 && travel.empty());
    choose(u8"Играть");assert(travel.empty());
    storyChapter=2;choose(u8"Играть");assert(travel.empty());
    g_relayMemberN=2;g_relayPeers=1;
    storyChapter=2;choose(u8"Играть");
    assert(travel=="open L02_Test?Game=TransContent.TnCampaignGame?listen?MaxPlayers=4");
    g_storyFront=false;travel.clear();choose("First");choose(u8"Играть");assert(travel.empty());
    puts("PASS: entry, private lobby, explicit invite and acceptance, guest restrictions, chapter gating");
}
'''

if __name__=='__main__':
    inc=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
    vc=Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars32.bat')
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'friends.txt').write_text('123|TestGuest\n',encoding='ascii')
        (Path(d)/'panel.cpp').write_text(STUB,encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" panel.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'panel.exe'],cwd=d,check=True,timeout=10)

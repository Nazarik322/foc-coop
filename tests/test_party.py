"""Compile the actual campaign panel with simulated buttons, no Steam or game."""
from support import vcvars
from pathlib import Path
import subprocess, sys, tempfile

STUB = r'''
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <string>
#define FOC_PARTY_TEST
static std::string command,travel;
static void Log(const char*,...){}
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
static bool g_storyFront=true;
static int selfSlot=0,partyDifficulty=-1,readyMask=0;
static unsigned storyChapterRev=7;
static int loadedMask=0,storyAckEpoch[4];
static unsigned long long partyIds[8]={10,20,40,50};
#include "party.inc"
static void choose(int cmd){PartyAction(cmd,20000);}
static void started(){for(int i=0;i<200 && g_storyStarting;i++) Sleep(5);assert(!g_storyStarting);}
int main(){
    g_storyFront=false;choose(1);assert(!g_lobbyRole && !g_storyStarting);
    g_storyFront=true;choose(2);started();
    assert(g_lobbyRole==2 && !strcmp(g_lobbyJoinId,"wait"));
    strcpy_s(g_relayRole,"join");pendingLobby=1234;
    choose(42);choose(4);assert(command.empty()&&travel.empty());
    choose(3);assert(command=="accept 1234");
    g_relayLobby=1234;g_relayMemberN=2;storyChapter=1;selfSlot=1;
    choose(6);assert(command=="ready 1 1234 7");
    storyChapterRev++;choose(7);assert(command=="ready 0 1234 8");
    selfSlot=0;storyChapter=0;command.clear();choose(5);choose(1);started();
    assert(g_lobbyRole==1 && g_lobbyType==2 && g_lobbyMax==4);
    g_relayLobby=2345;strcpy_s(g_relayRole,"host");
    g_relayMemberN=1;
    choose(4);assert(command=="invite" && PartyHint(1,20000)==-1);command.clear();
    choose(4);assert(command.empty());
    choose(13);assert(partyChoice==0);
    choose(12);assert(g_hostMapStory==1 && partyChoice==2 && travel.empty());
    storyChapter=2;choose(42);assert(travel.empty());
    g_relayMemberN=2;g_relayPeers=1;
    storyStatusAt=0;choose(42);assert(travel.empty());
    storyStatusAt=20000;storyChapter=1;choose(42);assert(travel.empty());
    storyChapter=2;choose(42);assert(travel.empty());
    readyMask=1;assert(PartyHint(1,24000)==2);
    g_relayPeers=0;assert(PartyHint(1,24000)==-2);g_relayPeers=1;
    readyMask=3;assert(!PartyHint(1,24000));choose(41);assert(travel.empty());
    partyIds[1]=0;choose(42);assert(travel.empty());
    partyIds[1]=10;choose(42);assert(travel.empty());
    partyIds[1]=20;choose(42);
    assert(travel=="open L02_Test?Game=TransContent.TnCampaignGame?listen?MaxPlayers=4");
    travel.clear();choose(42);assert(travel.empty());
    storyStatusAt=GetTickCount();loadedMask=3;storyAckEpoch[1]=110;
    assert(PartyLoaded(110,1) && !PartyLoaded(109,1));
    partyIds[1]=30;assert(!PartyLoaded(110,1));partyIds[1]=20;
    storyStatusAt-=3100;assert(!PartyLoaded(110,1));storyStatusAt=20000;
    assert(!PartyReturned(true,false,21000));
    assert(!PartyReturned(false,true,21500));
    assert(!PartyReturned(true,false,22500)); // transient front end
    assert(!PartyReturned(false,true,23000));
    assert(!PartyReturned(false,true,25999));
    assert(PartyReturned(false,true,26000));
    assert(!PartyReturned(false,true,29000)); // only once
    assert(!PartyReturned(true,false,30000));
    g_relayLobby=3456;assert(!PartyReturned(false,true,34000)); // new party
    assert(!PartyReturned(false,true,40000));
    choose(42);assert(travel.empty());
    choose(8);assert(command=="metrics on");
    choose(9);assert(command=="metrics off");
    choose(61);assert(command=="metrics off");partyIds[1]=30;
    choose(61);assert(command=="metrics off");choose(61);assert(command=="kick 1 30");
    choose(101);assert(partyChoice==1 && selectedLevel==0);
    storyChapter=1;partyDifficulty=0;choose(41);assert(travel.empty() && removing==30);
    partyDifficulty=-1;
    choose(10);assert(partyChoice==0);
    choose(12);storyChapter=2;g_relayMemberN=1;g_relayPeers=0;readyMask=1;
    choose(42);assert(travel=="open L02_Test" && StoryLaunchGuestCount()==0 && !storyPlayLobby && !g_hostBoundPort && !g_hosting && !g_captureBind);
    puts("PASS: native Scaleform commands, private lobby, invitations, guest isolation, launch gating");
    return mission::run();
}
'''

MISSION = r'''
namespace mission {
struct TickObjs {int ngame;BYTE* game[2];};
static bool IsObjFast(BYTE* p){return p!=nullptr;}
// Insert object identity code.
static volatile LONG g_storyFront,g_lobbyGuest;
static DWORD g_lobbyClosedAt;
static bool g_lobbyInMenu,g_exec=true;
static char g_lobbyStatus[180],g_lobbyGoDone[128],g_relayPersona[32],g_playerName[32];
static int notices;
static const char* level="L01_Test";
static bool solo;
static void TickWindowSlot(){}
static void FindExec(){}
static void MapName(const TickObjs&,char* out,size_t n){strcpy_s(out,n,level);}
static void TickPartyUI(const TickObjs&){}
static void ReadRelayStatus(){}
static const char* Tr(const char* en,const char*){return en;}
static void ClassNameOf(BYTE*,char* out,size_t n){strcpy_s(out,n,solo?"TnGameSolo":"TnGame");}
static bool WriteMission(unsigned long long,int seq,int,const char* map){
    ++notices;sprintf_s(g_relayGo,"%d|%s",seq,map);return true;
}
static int RelayLocalPort(){return 7790;}
// Insert lobby tick.
static int run() {
    BYTE game[64]={},other[64]={};
    TickObjs t={1,{game,nullptr}};
    storyPlayLobby=g_relayLobby=129;g_lobbyRole=1;g_hostBoundPort=7778;
    strcpy_s(g_relayRole,"host");g_relayGo[0]=0;
    int failures=0;
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++failures;}};
    auto tick=[&](){TickLobby(t);TickLobby(t);};
    tick();check(notices==1,"mission not acknowledged once");
    t.ngame=2;t.game[0]=other;t.game[1]=game;tick();
    check(notices==1,"reordered worlds republished the mission");
    t.ngame=0;level="";tick();
    check(!StoryRoleCurrent(t),"host could enter guest path without GameInfo");
    t.ngame=1;t.game[0]=game;level="L01_Test";tick();
    check(notices==1,"one absent world sample caused a new launch");
    int previous=notices;
    ++game[4];tick();
    check(notices==previous+1,"same-address world replacement did not publish");
    previous=notices;++g_hostBoundPort;tick();
    check(notices==previous+1,"new port skipped");
    previous=notices;level="L02_Test";tick();
    check(notices==previous+1 && StoryRoleCurrent(t),"new map skipped");
    solo=true;++game[4];previous=notices;tick();
    check(notices==previous,"solo mission published");
    solo=false;g_lobbyRole=2;strcpy_s(g_relayState,"joined");tick();
    check(!StoryRoleCurrent(t),"guest with old GameInfo entered host path");
    t.ngame=0;tick();check(StoryRoleCurrent(t),"connected guest blocked");
    if(!failures) puts("PASS: mission publication, same-map reload, transient worlds, port, map and role gating");
    return failures?1:0;
}
}
'''

if __name__=='__main__':
    inc=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()/'src/proxy_dinput8'
    vc=vcvars()
    code=(inc/'gametick.inc').read_text(encoding='utf8')
    classifier=code[code.index('enum : BYTE'):code.index('struct TickObjs')] + code[code.index('static BYTE ClassKind'):code.index('static void RegisterClassObj')]
    checks="""assert(ClassKind("TnMoviePlayer")==K_MENU_MOVIE);
    assert(ClassKind("HmMoviePlayer")==K_MENU_MOVIE);
    assert(ClassKind("GFxMoviePlayer")==K_MENU_MOVIE);
    assert(ClassKind("SeqAct_MoviePlayer")==K_NONE);
    assert(ClassKind("TnMoviePlayerOther")==K_NONE);"""
    lobby=(inc/'lobby.inc').read_text(encoding='utf8')
    objects=code[code.index('struct StoryObject'):code.index('// Offsets discovered')]
    launch=lobby[lobby.index('static bool StoryCoopRunning()'):lobby.index('// ---',lobby.index('static void TickLobby('))]
    mission=MISSION.replace('// Insert object identity code.',objects).replace('// Insert lobby tick.',launch)
    STUB=STUB.replace('int main(){',classifier+mission+'int main(){'+checks)
    assert checks in STUB
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'panel.cpp').write_text(STUB,encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" panel.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'panel.exe'],cwd=d,check=True,timeout=10)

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
static bool rejectCommand;
static bool RelayCommand(const char* text){if(rejectCommand)return false;command=text;return true;}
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
    g_storyStarting=1;
    assert(PartyState(15000)==3 && PartyHint(3,15000)==-5);
    g_storyStarting=0;
    g_storyFront=false;choose(1);assert(!g_lobbyRole && !g_storyStarting);
    g_storyFront=true;choose(2);started();
    assert(g_lobbyRole==2 && !strcmp(g_lobbyJoinId,"wait"));
    strcpy_s(g_relayRole,"join");pendingLobby=1234;
    choose(42);choose(4);assert(command.empty()&&travel.empty());
    rejectCommand=true;choose(3);assert(command.empty() && pendingLobby==1234);rejectCommand=false;
    choose(3);assert(command=="accept 1234" && !pendingLobby);
    g_relayLobby=1234;g_relayMemberN=2;storyChapter=1;selfSlot=1;
    choose(6);assert(command=="ready 1 1234 7");
    storyChapterRev++;choose(7);assert(command=="ready 0 1234 8");
    selfSlot=0;storyChapter=0;command.clear();choose(5);choose(1);started();
    assert(g_lobbyRole==1 && g_lobbyType==2 && g_lobbyMax==4);
    g_relayLobby=2345;strcpy_s(g_relayRole,"host");
    g_relayMemberN=1;
    rejectCommand=true;choose(4);assert(!partyInvite && command.empty());rejectCommand=false;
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
    assert(PartyLaunchCurrent(1) && PartyLoaded(110,1) && !PartyLoaded(109,1));
    partyIds[0]=29;assert(!PartyLaunchCurrent(1) && !PartyLoaded(110,1));partyIds[0]=10;
    partyIds[1]=30;assert(!PartyLaunchCurrent(1) && !PartyLoaded(110,1));partyIds[1]=20;
    storyStatusAt-=3100;assert(!PartyLaunchCurrent(1) && !PartyLoaded(110,1));storyStatusAt=20000;
    strcpy_s(g_relayRole,"join");assert(!PartyLaunchCurrent(1));strcpy_s(g_relayRole,"host");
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
    choose(61);assert(command=="metrics off");
    rejectCommand=true;choose(61);assert(!removing && kickTarget==30);rejectCommand=false;
    choose(61);assert(command=="kick 1 30");
    choose(101);assert(partyChoice==1 && selectedLevel==0);
    storyChapter=1;partyDifficulty=0;choose(41);assert(travel.empty() && removing==30);
    partyDifficulty=-1;
    choose(10);assert(partyChoice==0);
    choose(12);storyChapter=2;g_relayMemberN=1;g_relayPeers=0;readyMask=1;
    choose(42);assert(travel=="open L02_Test" && StoryLaunchGuestCount()==0 && !storyPlayLobby && !g_hostBoundPort && !g_hosting && !g_captureBind);
    puts("PASS: native Scaleform commands, private lobby, invitations, guest isolation, launch gating");
    return mission::run() || panel::run() || bridge::run();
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

PANEL = r'''
namespace panel {
using mission::StoryObject;
static DWORD clockMs=21000;
#undef GetTickCount
#define GetTickCount() clockMs
#define FOC_VERSION "fixture"
struct TickObjs { int npc, nmovies; BYTE* movies[16]; };
static volatile LONG g_loadFailed;
static LONG g_recvfromCalls,g_recvfromOk,g_recvfromErr,g_waitingGuest;
static int g_guestLoadedEpoch,g_readyEpoch,partyMetrics,called,linked;
static BYTE* unreadable;
static bool Rd(const void* p,size_t){return p && p!=unreadable;}
static bool IsObjFast(BYTE* p){return p!=nullptr;}
static bool StoryCoopRunning(){return false;}
static bool StoryMapNow(const TickObjs&){return false;}
static bool GuestAckReady(const TickObjs&){return false;}
static void ReadRelayStatus(){}
static bool CampaignMetrics(const TickObjs&,int,bool){return false;}
static int queued,shownSlot=-1;
static int PollPartyMovie(BYTE* movie,int,int slot,bool){
    ++called;
    if(!movie[0]) RaiseException(0xe0000001,0,0,nullptr);
    ++linked;shownSlot=slot;
    int result=queued;queued=0;return result;
}
// Insert party tick.
static int run(){
    BYTE one[100]={},two[100]={};
    *(DWORD*)(one+0x30)=*(DWORD*)(two+0x30)=1;
    TickObjs t={0,2,{one,two}};
    g_lobbyRole=0;g_storyFront=true;
    int errors=0;
    auto tick=[&](DWORD ms=150){clockMs+=ms;TickPartyUI(t);};
    auto check=[&](bool ok,const char* why){if(!ok){printf("FAIL: %s\n",why);++errors;}};
    tick();tick();
    check(called==2,"two invalid menu movies kept retrying every poll");
    t.movies[0]=two;t.movies[1]=one;tick();
    check(called==2,"movie order defeated cooldown");
    t.nmovies=0;tick();t.nmovies=1;t.movies[0]=one;called=0;
    tick();tick(2000);tick(2000);
    check(called==2,"repeated failure was not isolated");
    one[0]=1;++one[0x18];tick();
    check(linked==1,"reused movie address disabled the replacement panel");
    one[0]=0;tick();tick(2000);one[0]=1;++one[0x30];tick();
    check(linked==2,"new Scaleform instance inherited old failures");
    t.nmovies=0;tick();t.nmovies=1;unreadable=one+0x30;called=0;tick();
    check(!called,"queried unavailable movie handle");
    unreadable=nullptr;tick();
    check(called==1,"panel could not recover after streaming");
    if(!errors)puts("PASS: independent movie retries, slot and handle reuse, delayed field recovery");

    // The movie returns a click on the previous display in the same call
    // that receives the new relay status. Only one name updates per poll.
    auto pulse=[&](int action){
        queued=action;storyStatusAt=clockMs;tick();
        check(!queued,"panel did not consume the pending action");
    };
    g_relayGo[0]=0;command.clear();g_lobbyRole=2;strcpy_s(g_relayRole,"join");
    g_relayLobby=61;g_relayMemberN=2;g_relayPeers=1;selfSlot=1;
    partyIds[0]=10;partyIds[1]=20;storyChapter=1;storyChapterRev=7;readyMask=1;
    pulse(0);
    storyChapter=2;storyChapterRev=8;pulse(6);
    check(command.empty(),"Ready moved to a different chapter");
    command.clear();pulse(6);
    check(command=="ready 1 61 8","fresh Ready was lost");
    command.clear();readyMask=3;pulse(0);
    ++storyChapterRev;pulse(7);
    check(command.empty(),"Unready moved to a different revision of the same chapter");
    command.clear();pulse(7);
    check(command=="ready 0 61 9","fresh Unready was lost");

    command.clear();g_relayLobby=0;g_relayMemberN=0;selfSlot=-1;pendingLobby=71;
    pulse(0);pendingLobby=72;pulse(3);
    check(command.empty() && pendingLobby==72,"accepted an unseen replacement invitation");
    command.clear();pulse(3);
    check(command=="accept 72","fresh invitation could not be accepted");

    command.clear();g_lobbyRole=1;strcpy_s(g_relayRole,"host");
    g_relayLobby=88;storyChapter=0;selfSlot=0;g_relayMemberN=2;
    auto showMember=[&](){
        for(int i=0;i<4;i++){pulse(0);if(shownSlot==1)return;}
        check(false,"member slot was never displayed");
    };
    showMember();partyIds[1]=40;pulse(61);
    check(command.empty() && !kickTarget && !removing,"an unseen replacement inherited a kick request");
    if(shownSlot!=1)showMember();
    command.clear();pulse(61);
    check(command.empty() && kickTarget==40,"first click on a visible replacement did not arm confirmation");
    pulse(61);
    check(command.empty(),"accepted a double click before showing the kick confirmation");
    pulse(0);
    pulse(61);
    check(command=="kick 1 40","confirmed visible replacement could not be removed");

    // A replacement may already have the same Ready bit as the old member.
    g_relayLobby=90;g_relayPeers=1;partyDifficulty=-1;travel.clear();
    pulse(0);pulse(12);storyChapter=2;++storyChapterRev;readyMask=3;
    for(int i=0;i<4;i++)pulse(0);
    partyIds[1]=50;pulse(42);
    check(travel.empty(),"Play included an unseen replacement with the same Ready bit");
    for(int i=0;i<4;i++)pulse(0);
    pulse(42);
    check(!travel.empty() && launchIds[1]==50,"Play failed after showing the new roster");
    if(!errors)puts("PASS: queued readiness, invitations, kicks and Play stay with their displayed targets");
    return errors;
}
#undef FOC_VERSION
#undef GetTickCount
#define GetTickCount() 20000u
}
'''


# Exercise the exact numeric payload and result checks without accessing a movie.
BRIDGE = r'''
namespace bridge {
static int partyMetrics=1,partyPing[4]={-1,38,5,6};
static float fields[30],reply=4101;
static DWORD replyType=2;
template<class Value>
static void capture(DWORD output,DWORD method,DWORD input){
    auto name=(DWORD*)(UINT_PTR)method;
    assert(!wcscmp((wchar_t*)(UINT_PTR)name[0],L"_global.fcSteam"));
    auto array=(DWORD*)(UINT_PTR)input;
    assert(array[1]==_countof(fields) && array[2]==array[1]);
    auto data=(Value*)(UINT_PTR)array[0];
    for(int i=0;i<30;i++){assert(data[i].type==2);fields[i]=data[i].value;}
    auto out=(Value*)(UINT_PTR)output;
    out->type=replyType;out->value=reply;
}
static int poll(int state,int slot){
    const bool report=false;
    const char cn[]="Fixture";
#define CallThis3(fn,object,out,name,array) capture<decltype(result)>(out,name,array)
    // Insert numeric exchange.
#undef CallThis3
}
static std::wstring alias(){
    std::wstring text;
    for(int i=5;i<21 && fields[i];i++) text+=(wchar_t)fields[i];
    return text;
}
static int run(){
    g_lobbyRole=2;storyChapter=4;g_relayMemberN=4;
    loadedMask=2;readyMask=4;selfSlot=2;
    strcpy_s(g_relayMembers[1],u8"Кириллица&S");
    assert(poll(2,1)==1);
    assert(alias()==L"Кириллица&S");
    assert(fields[0]==2 && fields[1]==4 && fields[2]==4 && fields[4]==1);
    assert(fields[21]==0 && fields[23]==1 && fields[22]==38 && fields[29]==1);
    assert(fields[24]==1);
    // Sixteen UTF-16 units fit. Never split the final surrogate pair.
    strcpy_s(g_relayMembers[1],u8"123456789012345\U0001F680");
    poll(2,1);assert(alias()==L"123456789012345");
    strcpy_s(g_relayMembers[1],u8"12345678901234\U0001F680");
    poll(2,1);assert(alias()==L"12345678901234\U0001F680");
    strcpy_s(g_relayMembers[1],u8"Игрок&Игра");poll(5,1);assert(alias()==L"Игрок&Игра");
    strcpy_s(pendingName,u8"Друг");pendingLobby=90;poll(7,3);
    assert(alias()==L"Друг" && fields[3]==1);
    pendingLobby=0;poll(7,3);assert(alias().empty() && fields[3]==0);
    for(float x:{4100.5f,4099.f,4274.f,-1.f,0.f,900000.f}){reply=x;assert(poll(2,1)<0);}
    replyType=0;reply=4107;assert(poll(2,1)<0);
    replyType=2;reply=4273;assert(poll(2,1)==173);
    puts("PASS: native panel fields, UTF-16 names, invitations, readiness and numeric result checks");
    return 0;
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
    party=(inc/'party.inc').read_text(encoding='utf8')
    poll=party[party.index('static void TickPartyUI(const TickObjs& t) {'):party.rindex('#endif')]
    panel=PANEL.replace('// Insert party tick.',poll)
    begin=party.index('static wchar_t method[]',party.index('static int PollPartyMovie('))
    bridge=BRIDGE.replace('// Insert numeric exchange.',party[begin:party.index('\n}',begin)])
    STUB=STUB.replace('int main(){',classifier+mission+panel+bridge+'int main(){'+checks)
    assert checks in STUB
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'panel.cpp').write_text(STUB,encoding='utf8')
        subprocess.run(f'call "{vc}" >nul && cl /nologo /utf-8 /O2 /MT /EHsc /I"{inc}" panel.cpp',cwd=d,shell=True,check=True)
        subprocess.run([Path(d)/'panel.exe'],cwd=d,check=True,timeout=10)

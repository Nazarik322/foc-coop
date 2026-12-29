/* FoCRelay: moves the game's UDP packets over Steam (AppID 213120), so friends join without IPs or port
 * forwarding. Pattern from coop-anything playbook/networking-steam-spacewar.md (HXCoop).
 *
 *   FoCRelay.exe host <gamePort|0> [max] [mode] [map] [public|friends|private] [pwhash]
 *                                                create a lobby tagged foccoop=1 (name, mode, map in the
 *                                                lobby data); every player in it gets a local UDP socket connected
 *                                                to 127.0.0.1:<gamePort> (the hosting game)
 *   FoCRelay.exe list                            lobby browser for the Join page: every 3 s writes lobbies.txt
 *                                                (lobby|owner|name|mode|map|members|max|friend); stops on "quit" in
 *                                                list.cmd or when no game runs
 *   FoCRelay.exe join wait <localPort>            wait for overlay acceptance or an explicit "accept <pendingLobby>"
 *   FoCRelay.exe join <lobbyId|auto> <localPort> join a lobby (auto = a friend who hosts foc-coop); the guest game
 *                                                connects to 127.0.0.1:<localPort>
 *
 * steam_api.dll (32-bit, flat API) lives next to this exe, never next to TFOC.exe (the game has
 * its own Steam_api.dll). Status for the in-game menu and tests: relay.status next to the exe, rewritten every second.
 * The relay exits when no TFOC.exe has run from the parent folder for 60 s, on "quit" in relay.cmd, or on Ctrl+C.
 * Lobby without a map (owner 2026-10-20): the host relay may start with game port 0; relay.cmd "port <n>" sets the game
 * port later (peer sockets are re-pointed), "go <map>" tells the lobby the mission started (lobby data go=<seq>|<map>),
 * the join relay reports it in relay.status (go=...) and the guest game connects then. A password is kept as a hash
 * in the lobby data "pw" (checked by the game before it joins). */
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>

typedef unsigned char bool8;
#pragma pack(push, 8)
typedef struct { int32_t hSteamUser; int32_t callback; uint8_t* param; int32_t param_size; } CallbackMsg_t;
typedef struct { uint64_t call; int32_t callback; uint32_t param_size; } SteamAPICallCompleted_t;
typedef struct { int32_t result; uint64_t lobby; } LobbyCreated_t;
typedef struct { uint64_t lobby; uint32_t perms; uint8_t locked; uint32_t response; } LobbyEnter_t;
typedef struct { uint64_t lobby; uint64_t user_changed; uint64_t making_change; uint32_t state_change; } LobbyChatUpdate_t;
typedef struct { uint64_t lobby; uint64_t friend_id; } GameLobbyJoinRequested_t;
typedef struct { uint64_t gameID; uint32_t ip; uint16_t port, qport; uint64_t lobby; } FriendGameInfo_t;
typedef struct { uint32_t count; } LobbyMatchList_t;
#pragma pack(pop)
typedef struct { uint8_t raw[160]; } NetIdentity;   /* SteamNetworkingIdentity is 136 bytes; opaque */

/* flat API */
static HMODULE g_api;
#define F(ret, name, args) typedef ret (__cdecl* t_##name) args; static t_##name name;
#define FOC_APP_ID 213120u
F(void*, SteamAPI_SteamUtils_v010, (void))
F(void*, SteamAPI_SteamApps_v009, (void))
F(uint32_t, SteamAPI_ISteamUtils_GetAppID, (void*))
F(bool8, SteamAPI_ISteamUser_BLoggedOn, (void*))
F(bool8, SteamAPI_ISteamApps_BIsSubscribedApp, (void*, uint32_t))
F(int, SteamAPI_InitFlat, (char*))
F(bool8, SteamAPI_IsSteamRunning, (void))
F(void, SteamAPI_Shutdown, (void))
F(int32_t, SteamAPI_GetHSteamPipe, (void))
F(void, SteamAPI_ManualDispatch_Init, (void))
F(void, SteamAPI_ManualDispatch_RunFrame, (int32_t))
F(bool8, SteamAPI_ManualDispatch_GetNextCallback, (int32_t, CallbackMsg_t*))
F(void, SteamAPI_ManualDispatch_FreeLastCallback, (int32_t))
F(bool8, SteamAPI_ManualDispatch_GetAPICallResult, (int32_t, uint64_t, void*, int, int, bool8*))
F(void*, SteamAPI_SteamUser_v023, (void))
F(uint64_t, SteamAPI_ISteamUser_GetSteamID, (void*))
F(void*, SteamAPI_SteamMatchmaking_v009, (void))
F(uint64_t, SteamAPI_ISteamMatchmaking_CreateLobby, (void*, int, int))
F(uint64_t, SteamAPI_ISteamMatchmaking_JoinLobby, (void*, uint64_t))
F(void, SteamAPI_ISteamMatchmaking_LeaveLobby, (void*, uint64_t))
F(bool8, SteamAPI_ISteamMatchmaking_SetLobbyData, (void*, uint64_t, const char*, const char*))
F(const char*, SteamAPI_ISteamMatchmaking_GetLobbyData, (void*, uint64_t, const char*))
F(uint64_t, SteamAPI_ISteamMatchmaking_GetLobbyOwner, (void*, uint64_t))
F(int, SteamAPI_ISteamMatchmaking_GetNumLobbyMembers, (void*, uint64_t))
F(uint64_t, SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex, (void*, uint64_t, int))
F(void, SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter, (void*, const char*, const char*, int))
F(void, SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter, (void*, int))
F(void, SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter, (void*, int))
F(uint64_t, SteamAPI_ISteamMatchmaking_RequestLobbyList, (void*))
F(uint64_t, SteamAPI_ISteamMatchmaking_GetLobbyByIndex, (void*, int))
F(void*, SteamAPI_SteamFriends_v018, (void))
F(bool8, SteamAPI_ISteamFriends_SetRichPresence, (void*, const char*, const char*))
F(void, SteamAPI_ISteamFriends_ClearRichPresence, (void*))
F(void, SteamAPI_ISteamFriends_ActivateGameOverlayInviteDialog, (void*, uint64_t))
F(int, SteamAPI_ISteamFriends_GetFriendCount, (void*, int))
F(uint64_t, SteamAPI_ISteamFriends_GetFriendByIndex, (void*, int, int))
F(bool8, SteamAPI_ISteamFriends_GetFriendGamePlayed, (void*, uint64_t, FriendGameInfo_t*))
F(const char*, SteamAPI_ISteamFriends_GetFriendPersonaName, (void*, uint64_t))
F(const char*, SteamAPI_ISteamFriends_GetPersonaName, (void*))
F(void*, SteamAPI_SteamNetworkingMessages_SteamAPI_v002, (void))
F(int, SteamAPI_ISteamNetworkingMessages_SendMessageToUser, (void*, const NetIdentity*, const void*, uint32_t, int, int))
F(int, SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel, (void*, int, void**, int))
F(bool8, SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser, (void*, const NetIdentity*))
F(bool8, SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser, (void*, const NetIdentity*))
F(void, SteamAPI_SteamNetworkingIdentity_SetSteamID64, (NetIdentity*, uint64_t))
F(uint64_t, SteamAPI_SteamNetworkingIdentity_GetSteamID64, (NetIdentity*))
F(void, SteamAPI_SteamNetworkingMessage_t_Release, (void*))
F(void*, SteamAPI_SteamNetworkingUtils_SteamAPI_v004, (void))
F(bool8, SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32, (void*, int, int32_t))
F(void, SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess, (void*))
/* optional (svc mode; missing in old builds of the mock) */
F(bool8, SteamAPI_ISteamMatchmaking_InviteUserToLobby, (void*, uint64_t, uint64_t))
F(int, SteamAPI_ISteamFriends_GetFriendPersonaState, (void*, uint64_t))
#undef F

static int LoadApi(void) {
    char p[MAX_PATH]; GetModuleFileNameA(NULL, p, MAX_PATH);
    char* s = strrchr(p, '\\'); if (s) strcpy(s + 1, "steam_api.dll");
    g_api = LoadLibraryA(p);
    if (!g_api) return 0;
    int ok = 1;
#define L(name) if (!(name = (t_##name)GetProcAddress(g_api, #name))) { printf("missing export %s\n", #name); ok = 0; }
    L(SteamAPI_SteamUtils_v010) L(SteamAPI_SteamApps_v009) L(SteamAPI_ISteamUtils_GetAppID)
    L(SteamAPI_ISteamUser_BLoggedOn) L(SteamAPI_ISteamApps_BIsSubscribedApp)
    L(SteamAPI_InitFlat) L(SteamAPI_IsSteamRunning) L(SteamAPI_Shutdown) L(SteamAPI_GetHSteamPipe)
    L(SteamAPI_ManualDispatch_Init) L(SteamAPI_ManualDispatch_RunFrame) L(SteamAPI_ManualDispatch_GetNextCallback)
    L(SteamAPI_ManualDispatch_FreeLastCallback) L(SteamAPI_ManualDispatch_GetAPICallResult)
    L(SteamAPI_SteamUser_v023) L(SteamAPI_ISteamUser_GetSteamID) L(SteamAPI_SteamMatchmaking_v009)
    L(SteamAPI_ISteamMatchmaking_CreateLobby) L(SteamAPI_ISteamMatchmaking_JoinLobby) L(SteamAPI_ISteamMatchmaking_LeaveLobby)
    L(SteamAPI_ISteamMatchmaking_SetLobbyData) L(SteamAPI_ISteamMatchmaking_GetLobbyData) L(SteamAPI_ISteamMatchmaking_GetLobbyOwner)
    L(SteamAPI_ISteamMatchmaking_GetNumLobbyMembers) L(SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex)
    L(SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter) L(SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter)
    L(SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter) L(SteamAPI_ISteamMatchmaking_RequestLobbyList)
    L(SteamAPI_ISteamMatchmaking_GetLobbyByIndex)
    L(SteamAPI_SteamFriends_v018) L(SteamAPI_ISteamFriends_SetRichPresence) L(SteamAPI_ISteamFriends_ClearRichPresence)
    L(SteamAPI_ISteamFriends_ActivateGameOverlayInviteDialog) L(SteamAPI_ISteamFriends_GetFriendCount)
    L(SteamAPI_ISteamFriends_GetFriendByIndex) L(SteamAPI_ISteamFriends_GetFriendGamePlayed)
    L(SteamAPI_ISteamFriends_GetFriendPersonaName) L(SteamAPI_ISteamFriends_GetPersonaName)
    L(SteamAPI_SteamNetworkingMessages_SteamAPI_v002) L(SteamAPI_ISteamNetworkingMessages_SendMessageToUser)
    L(SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel) L(SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser)
    L(SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser) L(SteamAPI_SteamNetworkingIdentity_SetSteamID64)
    L(SteamAPI_SteamNetworkingIdentity_GetSteamID64) L(SteamAPI_SteamNetworkingMessage_t_Release)
    L(SteamAPI_SteamNetworkingUtils_SteamAPI_v004) L(SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32)
    L(SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess)
#undef L
#define O(name) name = (t_##name)GetProcAddress(g_api, #name);
    O(SteamAPI_ISteamMatchmaking_InviteUserToLobby) O(SteamAPI_ISteamFriends_GetFriendPersonaState)
#undef O
    return ok;
}

/* ------------------------------------------------------------------ state */
enum { CH_GAME = 0, CH_CTRL = 1, CH_SVC = 2 };
enum { SEND_UNRELIABLE_NONAGLE = 1, SEND_RELIABLE_NONAGLE = 9 };
#define MAXPEERS 8
/* A roster slot is a display position. An ACK and consent belong to this
   connection, even when a lower numbered guest leaves and the slots move. */
typedef struct {
    int mission, epoch, consent, runSent;
    DWORD loadedAt, consentAt;
    uint32_t sampleMission, sampleEpoch, sampleSeq;
    DWORD writtenAt;
} PeerMetrics;
enum { EVENT_CAPACITY=32, EVENT_TTL_MS=250, EVENT_RETRY_MS=10 };
typedef struct { DWORD at; int size; char data[240]; } ScriptEvent;
typedef struct { ScriptEvent items[EVENT_CAPACITY]; int first, count; DWORD lastTry; } EventQueue;
typedef struct {
    uint64_t id; SOCKET s; DWORD seen, pingAt, vote;
    DWORD firstProbe, probes[5]; unsigned nextProbe;
    int ready, ping; unsigned long long tx, rx;
    PeerMetrics metrics;
    EventQueue events;
} Peer;
static Peer g_peers[MAXPEERS]; static int g_npeers;
static void *g_user, *g_mm, *g_fr, *g_nm, *g_nu;
static int32_t g_pipe;
static uint64_t g_me, g_lobby, g_hostId;
static int g_isHost, g_isList, g_gamePort, g_localPort, g_inLobby, g_maxPlayers = 5;
static int g_lobbyType = 2;   /* 2 public, 1 friends only, 0 private (invite only) */
static char g_pwHash[24] = "", g_go[128] = ""; static int g_goSeq;
static char g_mode[32] = "", g_map[96] = "";
static int g_listPending; static DWORD g_listAsked;
static char g_state[128] = "starting";
static char g_dir[MAX_PATH];
static SOCKET g_cs = INVALID_SOCKET;          /* join: socket the guest game talks to */
static struct sockaddr_in g_gameAddr; static int g_haveGame;
static DWORD g_hostSeen; static unsigned long long g_tx, g_rx;
static unsigned long long g_sendDrops, g_localDrops;
enum { LOCAL_BATCH = 32 };
static int g_backlog;
static volatile LONG g_quit; static char g_stopWhy[64];
/* svc mode (2026-10-21, Escalation through the game's menus): one relay per game, started by the DLL. A local UDP
 * control socket (port in relay.status "svcport=") talks to the DLL:
 *   DLL -> relay  'P' flags(1) to(8) payload   message to a Steam user (flags bit 0: reliable), channel CH_SVC
 *                 'L' text                      command: create <type> <max> | join <lobby> | leave | data <k> <v> |
 *                                               list | invite <id> | overlay | friends | gameport <n> |
 *                                               connect <hostId> <localPort> | disconnect | quit
 *   relay -> DLL  'M' from(8) payload           message from a Steam user
 *                 'E' text                      event: hello <me> <persona> | created <lobby> | joined <lobby> <owner> |
 *                                               joinfail | member+ <id> | member- <id> | lobby <id> <owner> <n>
 *                                               <max> <name> | listend | friend <id> <state> <lobby> <name> |
 *                                               friendsend | invite <from> <lobby> | joinrequest <lobby> <from>
 * Game traffic keeps the host/join tunnel: "gameport" makes this relay forward CH_GAME packets from anybody to the
 * hosting game; "connect" opens the local port the joining game connects to. */
static int g_isSvc; static SOCKET g_svc = INVALID_SOCKET; static int g_svcPort;
static struct sockaddr_in g_dllAddr; static int g_haveDll;
static uint64_t g_members[16]; static int g_nmembers;
static int g_waitInvite, g_storySession;
static uint64_t g_pendingLobby, g_joining;
static int g_storyChapter, g_storyDifficulty=-1;
static DWORD g_pendingSince, g_joiningSince;
static char g_pendingName[64];
static const char* g_inviteResult = "";
static uint64_t g_listed[4096];
static int g_listedCount;

/* Preserve UTF-8 boundaries and keep each display name on exactly one line. */
static void DisplayName(char out[64], const char* name) {
    if (!name || !*name) name = "?";
    size_t n = strlen(name);
    if (n > 63) {
        n = 63;
        while (n && ((unsigned char)name[n] & 0xC0) == 0x80) n--;
    }
    memcpy(out, name, n); out[n] = 0;
    for (size_t i = 0; i < n; ++i)
        if ((unsigned char)out[i] < 32 || out[i] == 127 || out[i] == '|') out[i] = ' ';
}


/* Party control uses only the Steam message sender and current owner/members.
   Format fixed to little-endian Windows x86 on both ends. */
#pragma pack(push,1)
typedef struct {
    char type;  /* S snapshot/probe, P pong, R ready, X remove */
    uint64_t lobby;
    unsigned revision;
    DWORD probe;
    int chapter, difficulty, mask;
    uint64_t id[4];
    int ping[4];
} PartyMsg;
#pragma pack(pop)
static PartyMsg g_snapshot;
static DWORD g_snapshotAt;
static unsigned g_chapterRev;
static int CurrentSnapshot(DWORD now){
    return g_snapshot.lobby && now-g_snapshotAt<5000 && g_snapshot.lobby==g_lobby &&
           g_snapshot.id[0]==g_hostId && g_snapshot.revision==g_chapterRev;
}
static uint64_t g_removed[16];
static int g_removedCount;
static int Removed(uint64_t id) {
    for(int i=0;i<g_removedCount;i++) if(g_removed[i]==id) return 1;
    return 0;
}
static int StoryMembers(uint64_t ids[4]) {
    if(!g_inLobby || !g_lobby || !g_hostId || g_isSvc) return 0;
    int n=SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm,g_lobby);
    if(n<1 || n>4 || SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm,g_lobby)!=g_hostId) return 0;
    int count=1, owner=0,self=0;
    ids[0]=g_hostId;
    for(int i=0;i<n;i++) {
        uint64_t id=SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex(g_mm,g_lobby,i);
        if(!id) return 0;
        if(id==g_me)++self;
        if(id==g_hostId){owner++;continue;}
        if(Removed(id)) continue;
        if(count>=4) return 0;
        int j=count++;
        while(j>1 && ids[j-1]>id) { ids[j]=ids[j-1]; j--; }
        ids[j]=id;
    }
    for(int i=1;i<count;i++) if(ids[i]==ids[i-1]) return 0;
    // During join/leave Steam can briefly report the other members only.
    // Never publish nonempty slots with selfSlot=-1.
    return owner==1 && self==1 ? count:0;
}
static int StorySlot(uint64_t id) {
    uint64_t ids[4]; int n=StoryMembers(ids);
    for(int i=0;i<n;i++) if(ids[i]==id) return i;
    return -1;
}
static Peer* FindPeer(uint64_t sid);
static int PrivateStory(void);
static void MetricsStatus(FILE* f, const uint64_t ids[4], int n);
static void MetricsDropPeer(uint64_t sid);
static int Snapshot(PartyMsg* m) {
    memset(m,0,sizeof(*m));
    m->type='S'; m->lobby=g_lobby; m->revision=g_chapterRev;
    m->chapter=g_storyChapter; m->difficulty=g_storyDifficulty; m->probe=GetTickCount();
    for(int i=0;i<4;i++) m->ping[i]=-1;
    int n=StoryMembers(m->id);
    if(!n) return 0;
    if(g_isHost){
        if(m->chapter) m->mask=1;
        for(int i=1;i<n;i++){
            Peer* p=FindPeer(m->id[i]);
            if(!p) continue;
            if(p->ready && m->chapter && m->probe-p->seen<6000) m->mask|=1<<i;
            if(p->pingAt && m->probe-p->pingAt<5000) m->ping[i]=p->ping;
        }
    } else if(CurrentSnapshot(m->probe) && !memcmp(g_snapshot.id,m->id,sizeof(m->id))){
        m->mask=g_snapshot.mask;
        memcpy(m->ping,g_snapshot.ping,sizeof(m->ping));
    }
    return n;
}
static void Status(void) {
    if (g_isList) return;   /* the lobby browser must not overwrite the session relay's status */
    char p[MAX_PATH], t[MAX_PATH];
    if(_snprintf_s(p,sizeof(p),_TRUNCATE,"%s\\%s",g_dir,g_isSvc?"relay_svc.status":"relay.status")<0 ||
       _snprintf_s(t,sizeof(t),_TRUNCATE,"%s.tmp",p)<0)return;
    FILE* f = fopen(t, "w"); if (!f) return;
    fprintf(f, "role=%s\nstate=%s\nme=%llu\nlobby=%llu\nhost=%llu\npeers=%d\ntx=%llu\nrx=%llu\ngamePort=%d\nlocalPort=%d\npid=%lu\n",
            g_isSvc ? "svc" : g_isHost ? "host" : "join", g_state, g_me, g_lobby, g_hostId, g_isHost ? g_npeers : (g_hostId ? 1 : 0), g_tx, g_rx,
            g_gamePort, g_localPort, GetCurrentProcessId());
    fprintf(f,"writtenAt=%lu\n",GetTickCount());
    fprintf(f, "go=%s\nlobbytype=%d\n", g_go, g_lobbyType);
    fprintf(f, "pendingLobby=%llu\npendingName=%s\ninviteResult=%s\n", g_pendingLobby, g_pendingName, g_inviteResult);
    fprintf(f, "chapter=%d\ndifficulty=%d\n", g_storyChapter,g_storyDifficulty);
    fprintf(f, "steamGameDrops=%llu\nlocalGameDrops=%llu\n", g_sendDrops, g_localDrops);
    if (g_isSvc) fprintf(f, "svcport=%d\n", g_svcPort);
    for (int i = 0; i < g_npeers; i++) fprintf(f, "peer=%llu tx=%llu rx=%llu\n", g_peers[i].id, g_peers[i].tx, g_peers[i].rx);
    if (g_fr) { char pn[64]; DisplayName(pn, SteamAPI_ISteamFriends_GetPersonaName(g_fr)); fprintf(f, "persona=%s\n", pn); }
    if (!g_isSvc && g_inLobby && g_mm && g_fr) {
        PartyMsg m; int n=Snapshot(&m), self=-1;
        for(int i=0;i<n;i++){
            uint64_t id=m.id[i];
            if(id==g_me) self=i;
            char c[64]; DisplayName(c,SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr,id));
            fprintf(f,"member=%llu %s\n",id,c);
        }
        fprintf(f,"readyMask=%d\nselfSlot=%d\nchapterRev=%u\n",m.mask,self,g_chapterRev);
        for(int i=0;i<4;i++) fprintf(f,"ping%d=%d\n",i,m.ping[i]);
        MetricsStatus(f,m.id,n);
    }
    int failed=ferror(f);
    if(fclose(f) || failed || !MoveFileExA(t,p,MOVEFILE_REPLACE_EXISTING))DeleteFileA(t);
}
static void SetState(const char* s) { if (strcmp(s, g_state)) { strncpy(g_state, s, sizeof(g_state) - 1); printf("state: %s\n", s); Status(); } }

static void Ident(NetIdentity* id, uint64_t sid) { memset(id, 0, sizeof(*id)); SteamAPI_SteamNetworkingIdentity_SetSteamID64(id, sid); }
static int SendTo(uint64_t sid, const void* d, int n, int flags, int ch) {
    NetIdentity id; Ident(&id, sid);
    for (int tries = 0; tries < 5; tries++) {
        int r = SteamAPI_ISteamNetworkingMessages_SendMessageToUser(g_nm, &id, d, (uint32_t)n, flags, ch);
        if (r == 1 /* k_EResultOK */) return 1;
        if (!(flags & 8) || ch == CH_GAME) break;
        /* Periodic messages retry on the next tick. Avoid blocking every
           other player when a peer cannot accept a refresh. */
        if (ch == CH_CTRL && ((n == 1 && *(const char*)d == 'K') ||
                             (n == sizeof(PartyMsg) && *(const char*)d == 'R') ||
                             (n >= 2 && *(const char*)d == 'M'))) break;
        if (tries < 4) Sleep(5);
    }
    return 0;
}
/* A failed submission is not retried by the transport. Keep only the
   one-shot script operations, per peer, in original order. Other traffic
   always bypasses the queue. Count a drop only when the item is discarded. */
static int SendGame(Peer* p,const char* data,int n,int flags){
    if(!SendTo(p->id,data,n,flags,CH_GAME))return 0;
    p->tx+=n;g_tx+=n;return 1;
}
static void ForwardGame(Peer* p,const char* data,int n){
    EventQueue* q=&p->events;
    if(n<6 || n>=(int)sizeof(q->items[0].data) || memcmp(data,"FOCK1\n",6)){
        if(!SendGame(p,data,n,SEND_UNRELIABLE_NONAGLE))++g_sendDrops;
        return;
    }
    if(!q->count && SendGame(p,data,n,SEND_RELIABLE_NONAGLE))return;
    DWORD now=GetTickCount();
    if(!q->count)q->lastTry=now;
    if(q->count==EVENT_CAPACITY){
        q->first=(q->first+1)%EVENT_CAPACITY;
        --q->count;++g_sendDrops;
    }
    ScriptEvent* item=&q->items[(q->first+q->count)%EVENT_CAPACITY];
    memcpy(item->data,data,n);item->size=n;item->at=now;++q->count;
}
static void FlushEvents(Peer* p){
    EventQueue* q=&p->events;
    if(!q->count)return;
    DWORD now=GetTickCount();
    for(int budget=4;budget && q->count;--budget){
        ScriptEvent* item=&q->items[q->first];
        if(now-item->at>=EVENT_TTL_MS)++g_sendDrops;
        else {
            if(now-q->lastTry<EVENT_RETRY_MS)return;
            if(!SendGame(p,item->data,item->size,SEND_RELIABLE_NONAGLE)){
                q->lastTry=now;return;
            }
        }
        q->first=(q->first+1)%EVENT_CAPACITY;--q->count;
    }
}
static void DiscardEvents(Peer* p){
    g_sendDrops+=p->events.count;p->events.count=0;
}
static int IsLobbyMember(uint64_t sid) {
    if (!sid || sid==g_me || Removed(sid) || !g_inLobby) return 0;
    int n = SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm, g_lobby);
    for (int i = 0; i < n; i++) if (SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex(g_mm, g_lobby, i) == sid) return 1;
    return 0;
}
static Peer* FindPeer(uint64_t sid) { for (int i = 0; i < g_npeers; i++) if (g_peers[i].id == sid) return &g_peers[i]; return NULL; }
static SOCKET GameSocket(void) {
    SOCKET s=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    int target=256*1024;
    if(s!=INVALID_SOCKET) {
        int opts[]={SO_RCVBUF,SO_SNDBUF};
        for(int i=0;i<2;++i){
            int size=0,len=sizeof(size);
            if(!getsockopt(s,SOL_SOCKET,opts[i],(char*)&size,&len) && size<target &&
               setsockopt(s,SOL_SOCKET,opts[i],(const char*)&target,sizeof(target)))
                printf("socket buffer unchanged: %d\n",WSAGetLastError());
        }
    }
    return s;
}
static SOCKET PeerSocket(int port) {
    SOCKET s = GameSocket();
    struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = 0;
    if (s == INVALID_SOCKET) return INVALID_SOCKET;
    u_long nb = 1;
    if (bind(s, (struct sockaddr*)&a, sizeof(a)) || ioctlsocket(s, FIONBIO, &nb)) {
        closesocket(s); return INVALID_SOCKET;
    }
    a.sin_port = htons((u_short)port);
    if (port && connect(s, (struct sockaddr*)&a, sizeof(a))) {
        closesocket(s); return INVALID_SOCKET;
    }
    return s;
}
static Peer* AddPeer(uint64_t sid) {
    if (g_npeers >= MAXPEERS) return NULL;
    SOCKET s=PeerSocket(g_gamePort);
    if (s==INVALID_SOCKET) return NULL;
    Peer* p = &g_peers[g_npeers++]; memset(p, 0, sizeof(*p)); p->id = sid; p->s = s; p->seen = GetTickCount();
    printf("peer %llu (%s) connected, local socket -> 127.0.0.1:%d\n", sid, SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, sid), g_gamePort);
    return p;
}
static void DropPeer(int i, const char* why) {
    printf("peer %llu dropped: %s\n", g_peers[i].id, why);
    MetricsDropPeer(g_peers[i].id);
    DiscardEvents(&g_peers[i]);
    NetIdentity id; Ident(&id, g_peers[i].id); SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser(g_nm, &id);
    closesocket(g_peers[i].s); g_peers[i] = g_peers[--g_npeers];
}

/* ------------------------------------------------------------------ lobby browser (list mode) */
static int IsFriend(uint64_t id) {
    int n = SteamAPI_ISteamFriends_GetFriendCount(g_fr, 4);
    for (int i = 0; i < n; i++) if (SteamAPI_ISteamFriends_GetFriendByIndex(g_fr, i, 4) == id) return 1;
    return 0;
}
static int PrivateStory(void) {
    return g_isHost && !g_isSvc && g_lobbyType == 0 && !strcmp(g_mode, "Story");
}
static uint64_t ParseId(const char* s) {
    uint64_t id = 0;
    if (*s == '0') return 0;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9') return 0;
        unsigned digit = *s - '0';
        if (id > (UINT64_MAX - digit) / 10) return 0;
        id = id * 10 + digit;
    }
    return id;
}
static void RefreshFriends(void) {
    static DWORD last;
    DWORD now = GetTickCount();
    if (!PrivateStory() || !g_inLobby || (last && now-last < 3000)) return;
    last = now;
    g_listedCount = 0;
    /* A single roster snapshot is enough to render the friend picker.
       SendSelectedInvite still checks live membership on the actual click. */
    uint64_t ids[4];
    int members=StoryMembers(ids);
    FILE* f = fopen("friends.txt.tmp", "wb");
    if (!f) return;
    int n = members ? SteamAPI_ISteamFriends_GetFriendCount(g_fr, 4 /* immediate */) : 0;
    for (int i = 0; i < n && g_listedCount < (int)_countof(g_listed); ++i) {
        uint64_t id = SteamAPI_ISteamFriends_GetFriendByIndex(g_fr, i, 4);
        if (!id || id == g_me || Removed(id)) continue;
        int j=0;
        while(j<members && ids[j]!=id) ++j;
        if(j<members) continue;
        char name[64]; DisplayName(name, SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, id));
        if (fprintf(f, "%llu|%s\n", id, name) < 0) break;
        g_listed[g_listedCount++] = id;
    }
    int failed = ferror(f);
    if (fclose(f) || failed || !MoveFileExA("friends.txt.tmp", "friends.txt", MOVEFILE_REPLACE_EXISTING)) {
        g_listedCount = 0; DeleteFileA("friends.txt.tmp");
    }
}
static void SendSelectedInvite(uint64_t id) {
    g_inviteResult = "failed";
    if (id && !Removed(id) && PrivateStory() && g_inLobby && g_lobby && SteamAPI_ISteamMatchmaking_InviteUserToLobby &&
        SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, g_lobby) == g_me &&
        SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm, g_lobby) < g_maxPlayers) {
        for (int i=0; i<g_listedCount; ++i) if (g_listed[i] == id) {
            if (IsFriend(id) && !IsLobbyMember(id) && SteamAPI_ISteamMatchmaking_InviteUserToLobby(g_mm, g_lobby, id))
                g_inviteResult = "sent";
            break;
        }
    }
    Status();
}
static void ClearPending(void) {
    g_pendingLobby = 0; g_pendingName[0] = 0;
}
static void AcceptStory(uint64_t id) {
    if (!g_waitInvite || !id || g_inLobby || g_joining) return;
    ClearPending();
    if (!SteamAPI_ISteamMatchmaking_JoinLobby(g_mm, id)) {
        SetState("joining the lobby failed"); return;
    }
    g_joining = id; g_joiningSince = GetTickCount();
    SetState("joining lobby");
}
static void Clean(char* s) { for (; *s; s++) if (*s == '|' || *s == '\n' || *s == '\r') *s = ' '; }
static void CopyData(char* out, int n, uint64_t l, const char* key) {
    const char* v = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, l, key); strncpy(out, v ? v : "", n - 1); out[n - 1] = 0; Clean(out);
}
static void WriteLobbyList(uint32_t count) {
    char p[MAX_PATH], t[MAX_PATH]; sprintf(p, "%s\\lobbies.txt", g_dir); sprintf(t, "%s.tmp", p);
    FILE* f = fopen(t, "w"); if (!f) return;
    uint64_t seen[64]; int ns = 0;
    for (uint32_t i = 0; i < count && ns < 64; i++) {
        uint64_t l = SteamAPI_ISteamMatchmaking_GetLobbyByIndex(g_mm, (int)i); if (!l) continue;
        char name[64], mode[32], map[96], own[32], max[16];
        CopyData(name, 64, l, "name"); CopyData(mode, 32, l, "mode"); CopyData(map, 96, l, "map"); CopyData(own, 32, l, "owner"); CopyData(max, 16, l, "max");
        uint64_t owner = _strtoui64(own, NULL, 10);
        /* 2026-10-24 real test: only real story lobbies of somebody else whose host is still in them. Skipped: our own
           lobby (the host pressed Join on it and killed its own game), Escalation party lobbies (focesc), and lobbies
           the host left - Steam gives them to a guest, and joining that "host" ended in an empty screen. */
        char esc[8]; CopyData(esc, 8, l, "focesc");
        uint64_t realOwner = SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, l);
        char closed[8]; CopyData(closed, 8, l, "closed");
        if (esc[0] == '1' || closed[0] == '1' || owner == g_me || (owner && realOwner && realOwner != owner)) continue;
        char pw[24], go[128]; CopyData(pw, 24, l, "pw"); CopyData(go, 128, l, "go");
        fprintf(f, "%llu|%llu|%s|%s|%s|%d|%d|%d|%s|%d\n", l, owner, name, mode, map, SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm, l), atoi(max), owner && IsFriend(owner), pw[0] ? pw : "-", go[0] != 0);
        seen[ns++] = l;
    }
    /* friends in a foc-coop lobby the search did not return (an older host: friends-only lobby) */
    int n = SteamAPI_ISteamFriends_GetFriendCount(g_fr, 4);
    for (int i = 0; i < n; i++) {
        uint64_t fid = SteamAPI_ISteamFriends_GetFriendByIndex(g_fr, i, 4); FriendGameInfo_t gi; memset(&gi, 0, sizeof(gi));
        if (!SteamAPI_ISteamFriends_GetFriendGamePlayed(g_fr, fid, &gi) || (gi.gameID & 0xffffff) != FOC_APP_ID || !gi.lobby) continue;
        int dup = 0; for (int k = 0; k < ns; k++) if (seen[k] == gi.lobby) dup = 1;
        if (dup) continue;
        char esc[8], own[32]; CopyData(esc, 8, gi.lobby, "focesc"); CopyData(own, 32, gi.lobby, "owner");
        uint64_t o = _strtoui64(own, NULL, 10), ro = SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, gi.lobby);
        if (esc[0] == '1' || o == g_me || (o && ro && ro != o)) continue;   /* Escalation party / ours / host left */
        char name[64]; const char* fn = SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, fid); strncpy(name, fn ? fn : "?", 63); name[63] = 0; Clean(name);
        fprintf(f, "%llu|%llu|%s|?|?|0|0|1|0|0\n", gi.lobby, fid, name);
    }
    fclose(f);
    MoveFileExA(t, p, MOVEFILE_REPLACE_EXISTING);
}
static void RequestList(void) {
    SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter(g_mm, "foccoop", "1", 0 /* equal */);
    SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter(g_mm, 3 /* worldwide */);
    SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter(g_mm, 50);
    SteamAPI_ISteamMatchmaking_RequestLobbyList(g_mm);
    g_listPending = 1; g_listAsked = GetTickCount();
}

/* ------------------------------------------------------------------ svc mode: DLL control socket */
static void SvcRaw(char type, uint64_t id, const void* d, int n) {
    if (!g_haveDll || g_svc == INVALID_SOCKET || n < 0 || n > 1400) return;
    char buf[1500]; int k = 0; buf[k++] = type;
    if (type == 'M') { memcpy(buf + k, &id, 8); k += 8; }
    memcpy(buf + k, d, n); k += n;
    sendto(g_svc, buf, k, 0, (struct sockaddr*)&g_dllAddr, sizeof(g_dllAddr));
}
static void SvcEvent(const char* fmt, ...) {
    char t[1024]; va_list a; va_start(a, fmt); vsnprintf(t, sizeof(t), fmt, a); va_end(a);
    printf("event: %s\n", t); SvcRaw('E', 0, t, (int)strlen(t));
}
static void SvcMembers(void) {   /* lobby member changes -> member+/member- (polled: the mock sends no LobbyChatUpdate) */
    uint64_t now[16]; int n = 0;
    if (g_inLobby && g_lobby) { int c = SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm, g_lobby); for (int i = 0; i < c && n < 16; i++) now[n++] = SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex(g_mm, g_lobby, i); }
    for (int i = 0; i < n; i++) { int had = 0; for (int k = 0; k < g_nmembers; k++) if (g_members[k] == now[i]) had = 1; if (!had && now[i] != g_me) SvcEvent("member+ %llu", now[i]); }
    for (int k = 0; k < g_nmembers; k++) { int has = 0; for (int i = 0; i < n; i++) if (g_members[k] == now[i]) has = 1; if (!has && g_members[k] != g_me) SvcEvent("member- %llu", g_members[k]); }
    memcpy(g_members, now, sizeof(uint64_t) * n); g_nmembers = n;
}
static void SvcFriends(void) {
    int n = SteamAPI_ISteamFriends_GetFriendCount(g_fr, 4);
    for (int i = 0; i < n; i++) {
        uint64_t f = SteamAPI_ISteamFriends_GetFriendByIndex(g_fr, i, 4); FriendGameInfo_t gi; memset(&gi, 0, sizeof(gi));
        int st = SteamAPI_ISteamFriends_GetFriendPersonaState ? SteamAPI_ISteamFriends_GetFriendPersonaState(g_fr, f) : 1;
        uint64_t lobby = (SteamAPI_ISteamFriends_GetFriendGamePlayed(g_fr, f, &gi) && (gi.gameID & 0xffffff) == FOC_APP_ID) ? (gi.lobby ? gi.lobby : 1) : 0;
        const char* nm = SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, f); char name[64]; strncpy(name, nm ? nm : "?", 63); name[63] = 0; Clean(name);
        SvcEvent("friend %llu %d %llu %s", f, st, lobby, name);
    }
    SvcEvent("friendsend");
}
static void SvcLeave(void) {
    if (g_lobby) SteamAPI_ISteamMatchmaking_LeaveLobby(g_mm, g_lobby);
    g_lobby = 0; g_inLobby = 0; g_nmembers = 0; g_isHost = 0;
}
static void SvcCommand(const char* c) {
    printf("svc: %s\n", c);
    if (!strncmp(c, "create ", 7)) {
        int type = 2, max = 4; sscanf(c + 7, "%d %d", &type, &max);
        SvcLeave(); g_lobbyType = type; g_maxPlayers = max; g_isHost = 1;
        SteamAPI_ISteamMatchmaking_CreateLobby(g_mm, type, max);
    } else if (!strncmp(c, "join ", 5)) {
        SvcLeave(); SteamAPI_ISteamMatchmaking_JoinLobby(g_mm, _strtoui64(c + 5, NULL, 10));
    } else if (!strcmp(c, "leave")) SvcLeave();
    else if (!strncmp(c, "data ", 5) && g_lobby && g_isHost) {
        char k[64] = "", v[256] = ""; if (sscanf(c + 5, "%63s %255[^\n]", k, v) >= 1) SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, k, v);
    } else if (!strcmp(c, "list")) {
        SteamAPI_ISteamMatchmaking_AddRequestLobbyListStringFilter(g_mm, "focesc", "1", 0);
        SteamAPI_ISteamMatchmaking_AddRequestLobbyListDistanceFilter(g_mm, 3);
        SteamAPI_ISteamMatchmaking_AddRequestLobbyListResultCountFilter(g_mm, 50);
        SteamAPI_ISteamMatchmaking_RequestLobbyList(g_mm); g_listPending = 1; g_listAsked = GetTickCount();
    } else if (!strncmp(c, "invite ", 7) && g_lobby && SteamAPI_ISteamMatchmaking_InviteUserToLobby) {
        SteamAPI_ISteamMatchmaking_InviteUserToLobby(g_mm, g_lobby, _strtoui64(c + 7, NULL, 10));
    } else if (!strcmp(c, "overlay") && g_lobby) SteamAPI_ISteamFriends_ActivateGameOverlayInviteDialog(g_fr, g_lobby);
    else if (!strcmp(c, "friends")) SvcFriends();
    else if (!strncmp(c, "gameport ", 9)) {
        g_gamePort = atoi(c + 9);
        struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = htons((u_short)g_gamePort);
        for (int i = 0; i < g_npeers; i++) connect(g_peers[i].s, (struct sockaddr*)&a, sizeof(a));
        Status();
    } else if (!strncmp(c, "connect ", 8)) {
        uint64_t h = 0; int port = 7790; sscanf(c + 8, "%llu %d", &h, &port);
        if (g_cs == INVALID_SOCKET || port != g_localPort) {
            if (g_cs != INVALID_SOCKET) closesocket(g_cs);
            g_cs = GameSocket();
            struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = htons((u_short)port);
            if (bind(g_cs, (struct sockaddr*)&a, sizeof(a))) { SvcEvent("connectfail port %d busy", port); closesocket(g_cs); g_cs = INVALID_SOCKET; return; }
            u_long nb = 1; ioctlsocket(g_cs, FIONBIO, &nb);
        }
        g_hostId = h; g_localPort = port; g_haveGame = 0; g_hostSeen = GetTickCount();
        SendTo(g_hostId, "H", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
        SvcEvent("connecting %llu %d", h, port); Status();
    } else if (!strcmp(c, "disconnect")) {
        if (g_hostId) SendTo(g_hostId, "B", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
        g_hostId = 0; g_haveGame = 0;
    } else if (!strcmp(c, "ping")) SvcEvent("hello %llu %s", g_me, SteamAPI_ISteamFriends_GetPersonaName(g_fr));
    else if (!strcmp(c, "quit")) g_quit = 1;
}
static void PumpSvc(void) {
    char buf[1500]; struct sockaddr_in from; int fl = sizeof(from), n;
    for (int i = 0; i < LOCAL_BATCH && (n = recvfrom(g_svc, buf, sizeof(buf), 0, (struct sockaddr*)&from, &fl)) > 0; i++) {
        if (i + 1 == LOCAL_BATCH) g_backlog = 1;
        fl = sizeof(from);
        int first = !g_haveDll; g_dllAddr = from; g_haveDll = 1;
        if (first) SvcEvent("hello %llu %s", g_me, SteamAPI_ISteamFriends_GetPersonaName(g_fr));
        if (buf[0] == 'P' && n >= 10) {
            uint64_t to; memcpy(&to, buf + 2, 8);
            SendTo(to, buf + 10, n - 10, (buf[1] & 1) ? SEND_RELIABLE_NONAGLE : SEND_UNRELIABLE_NONAGLE, CH_SVC);
        } else if (buf[0] == 'L') { buf[n < (int)sizeof(buf) ? n : (int)sizeof(buf) - 1] = 0; SvcCommand(buf + 1); }
    }
}

/* ------------------------------------------------------------------ callbacks */
static void OnLobbyEntered(uint64_t lobby, uint32_t response) {
    if (g_waitInvite) {
        if (!g_joining || lobby != g_joining) {
            if (response == 1 && lobby) SteamAPI_ISteamMatchmaking_LeaveLobby(g_mm, lobby);
            return;
        }
        g_joining = 0;
    }
    if (response != 1) { SetState("joining the lobby failed"); return; }
    if (!g_isHost) {
        const char* tag = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, lobby, "foccoop");
        int valid = tag && !strcmp(tag, "1");
        const char* mode = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, lobby, "mode");
        g_storySession = mode && !strcmp(mode,"Story");
        if (g_waitInvite) valid = valid && g_storySession;
        if (!valid) {
            SteamAPI_ISteamMatchmaking_LeaveLobby(g_mm, lobby);
            SetState("incompatible lobby"); return;
        }
    }
    g_lobby = lobby; g_inLobby = 1;
    if (g_isHost) {
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "foccoop", "1");
        char v[64]; sprintf(v, "%d", g_gamePort); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "port", v);
        sprintf(v, "%llu", g_me); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "owner", v);
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "name", SteamAPI_ISteamFriends_GetPersonaName(g_fr));
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "mode", g_mode);
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "map", g_map);
        sprintf(v, "%d", g_maxPlayers); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "max", v);
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "pw", g_pwHash);
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, lobby, "go", "");
        char c[64]; sprintf(c, "+connect_lobby %llu", lobby);
        SteamAPI_ISteamFriends_SetRichPresence(g_fr, "connect", c);
        SteamAPI_ISteamFriends_SetRichPresence(g_fr, "status", "Hosting Fall of Cybertron co-op");
        g_hostId = g_me;
        SetState("hosting: lobby open, waiting for friends");
    } else {
        g_hostId = SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, lobby);
        const char* own = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, lobby, "owner");
        uint64_t creator = own ? _strtoui64(own, NULL, 10) : 0;
        const char* cl = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, lobby, "closed");
        if ((creator && creator != g_hostId) || (cl && cl[0] == '1')) {   /* the host left; Steam made a guest the owner (2026-10-24 real test) */
            printf("lobby %llu: its host %llu left (owner now %llu)\n", lobby, creator, g_hostId);
            SetState("host left the lobby"); strcpy(g_stopWhy, "stopped: host left the lobby"); g_quit = 1; return;
        }
        g_hostSeen = GetTickCount();
        SendTo(g_hostId, "H", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);   /* hello: lets the host accept our session */
        SetState("joined: waiting for the game to connect");
    }
    printf("lobby %llu, host %llu\n", g_lobby, g_hostId);
}

static void SvcDispatch(int cb, uint8_t* data) {
    if (cb == 513) {                                         /* LobbyCreated (twice on real Steam) */
        LobbyCreated_t* lc = (LobbyCreated_t*)data;
        if (g_inLobby) return;
        if (lc->result != 1) { SvcEvent("createfail %d", lc->result); g_isHost = 0; return; }
        g_lobby = lc->lobby; g_inLobby = 1; g_hostId = 0;
        char v[64];
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "foccoop", "1");
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "focesc", "1");
        sprintf(v, "%llu", g_me); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "owner", v);
        SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "name", SteamAPI_ISteamFriends_GetPersonaName(g_fr));
        sprintf(v, "%d", g_maxPlayers); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "max", v);
        sprintf(v, "+connect_lobby %llu", g_lobby); SteamAPI_ISteamFriends_SetRichPresence(g_fr, "connect", v);
        SteamAPI_ISteamFriends_SetRichPresence(g_fr, "status", "Fall of Cybertron Escalation");
        SetState("svc: lobby open"); SvcEvent("created %llu", g_lobby); SvcMembers();
    } else if (cb == 504) {                                  /* LobbyEnter */
        LobbyEnter_t* le = (LobbyEnter_t*)data;
        if (g_isHost || g_inLobby) return;
        if (le->response != 1) { SvcEvent("joinfail %u", le->response); return; }
        g_lobby = le->lobby; g_inLobby = 1;
        SetState("svc: in a lobby");
        { char chan[32]; CopyData(chan, 32, g_lobby, "chan");   /* the owner's party channel */
          SvcEvent("joined %llu %llu %s", g_lobby, SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, g_lobby), chan[0] ? chan : "0"); }
        SvcMembers();
    } else if (cb == 1251) {                                 /* SessionRequest: anybody may talk to us (public matchmaking) */
        NetIdentity* id = (NetIdentity*)data; printf("session request from %llu: accepted\n", SteamAPI_SteamNetworkingIdentity_GetSteamID64(id));
        SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser(g_nm, id);
    } else if (cb == 510) {                                  /* LobbyMatchList */
        uint32_t count = ((LobbyMatchList_t*)data)->count; g_listPending = 0;
        for (uint32_t i = 0; i < count && i < 50; i++) {
            uint64_t l = SteamAPI_ISteamMatchmaking_GetLobbyByIndex(g_mm, (int)i); if (!l) continue;
            char name[64], own[32], max[16]; CopyData(name, 64, l, "name"); CopyData(own, 32, l, "owner"); CopyData(max, 16, l, "max");
            SvcEvent("lobby %llu %s %d %s %s", l, own[0] ? own : "0", SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(g_mm, l), max[0] ? max : "0", name);
        }
        SvcEvent("listend");
    } else if (cb == 503) {                                  /* LobbyInvite: user, lobby, game id */
        uint64_t* v = (uint64_t*)data; SvcEvent("invite %llu %llu", v[0], v[1]);
    } else if (cb == 333) {                                  /* GameLobbyJoinRequested (accepted in the overlay) */
        GameLobbyJoinRequested_t* j = (GameLobbyJoinRequested_t*)data; SvcEvent("joinrequest %llu %llu", j->lobby, j->friend_id);
    }
}
static void Dispatch(void) {
    CallbackMsg_t m;
    SteamAPI_ManualDispatch_RunFrame(g_pipe);
    while (SteamAPI_ManualDispatch_GetNextCallback(g_pipe, &m)) {
        int cb = m.callback; uint8_t* data = m.param; uint8_t* buf = NULL;
        if (cb == 703) {
            SteamAPICallCompleted_t* d = (SteamAPICallCompleted_t*)m.param; bool8 failed = 0;
            buf = (uint8_t*)malloc(d->param_size + 16);
            if (SteamAPI_ManualDispatch_GetAPICallResult(g_pipe, d->call, buf, d->param_size, d->callback, &failed) && !failed) { cb = d->callback; data = buf; }
            else cb = 0;
        }
        if (g_isSvc) SvcDispatch(cb, data);
        else if (cb == 513 && g_isHost && !g_inLobby) {      /* LobbyCreated (arrives twice on real Steam) */
            LobbyCreated_t* lc = (LobbyCreated_t*)data;
            if (lc->result != 1) { printf("CreateLobby failed: %d\n", lc->result); SetState("creating the lobby failed"); }
            else OnLobbyEntered(lc->lobby, 1);
        } else if (cb == 504 && !g_isHost && !g_inLobby) {   /* LobbyEnter */
            LobbyEnter_t* le = (LobbyEnter_t*)data; OnLobbyEntered(le->lobby, le->response);
        } else if (cb == 1251) {                             /* SessionRequest: identity first */
            NetIdentity* id = (NetIdentity*)data; uint64_t sid = SteamAPI_SteamNetworkingIdentity_GetSteamID64(id);
            int ok = g_isHost ? IsLobbyMember(sid) : (sid == g_hostId);
            printf("session request from %llu: %s\n", sid, ok ? "accepted" : "refused (not in the lobby)");
            if (ok) SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser(g_nm, id);
        } else if (cb == 510 && g_isList) {                  /* LobbyMatchList */
            WriteLobbyList(((LobbyMatchList_t*)data)->count); g_listPending = 0;
        } else if (cb == 506 && g_isHost) {                  /* LobbyChatUpdate: someone left */
            LobbyChatUpdate_t* u = (LobbyChatUpdate_t*)data;
            if (u->lobby==g_lobby && (u->state_change & (2 | 4 | 8 | 16)))
                for (int i = 0; i < g_npeers; i++) if (g_peers[i].id == u->user_changed) { DropPeer(i, "left the lobby"); break; }
        } else if (cb == 503 && g_waitInvite && !g_inLobby && !g_joining) {
            /* LobbyInvite is notification only, never consent. */
            uint64_t* v = (uint64_t*)data;
            if (v[0] && v[0] != g_me && v[1] && (v[2] & 0xffffff) == FOC_APP_ID) {
                g_pendingLobby = v[1]; g_pendingSince = GetTickCount();
                DisplayName(g_pendingName, SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, v[0]));
                SetState("invitation pending"); Status();
            }
        } else if (cb == 333 && !g_isHost && !g_isList && !g_inLobby) {
            GameLobbyJoinRequested_t* j = (GameLobbyJoinRequested_t*)data;
            if (g_waitInvite) AcceptStory(j->lobby);
            else SteamAPI_ISteamMatchmaking_JoinLobby(g_mm, j->lobby);
        }
        if (buf) free(buf);
        SteamAPI_ManualDispatch_FreeLastCallback(g_pipe);
    }
}

/* ------------------------------------------------------------------ packet pumps */

#include "story_metrics.inc"
static void PartyTick(void){
    if(!g_inLobby || g_isSvc) return;
    PartyMsg m={0}; int n=0;
    if(PrivateStory()){
        n=Snapshot(&m);
        for(int i=1;i<n;i++){
            Peer* p=FindPeer(m.id[i]);
            if(!p) continue;
            // A dropped ping reply must not stall chapter and Ready updates.
            if(SendTo(p->id,&m,sizeof(m),SEND_UNRELIABLE_NONAGLE,CH_CTRL)){
                if(!p->nextProbe)p->firstProbe=m.probe;
                p->probes[p->nextProbe++ % _countof(p->probes)]=m.probe;
            }
        }
    }
    MetricsTick(m.id,n);
}
typedef struct {int count;uint64_t ids[4];} PartyRoster;
static int BatchSlot(PartyRoster* roster,uint64_t id){
    if(roster->count<0)roster->count=StoryMembers(roster->ids);
    for(int i=0;i<roster->count;i++)if(roster->ids[i]==id)return i;
    return -1;
}
static void PartyReceiveBatch(PartyRoster* roster,uint64_t sid,Peer* p,const char *data,int size) {
    if(!g_inLobby || !sid || size<=0 || g_isSvc) return;
    // Neither a queued vote nor a load/consent refresh may initialize a
    // returning peer. The host must first offer it a new party snapshot.
    if(p && !p->nextProbe)return;
    if(data[0]=='M'){
        int slot=BatchSlot(roster,sid);
        if((p && slot>0) || (!p && slot==0)) MetricsRecv(sid,p,slot,data,size);
        return;
    }
    if(size!=sizeof(PartyMsg)) return;
    PartyMsg m; memcpy(&m,data,sizeof(m));
    if(m.lobby!=g_lobby) return;
    if(p){
        if(!PrivateStory() || p->id!=sid || BatchSlot(roster,sid)<1) return;
        if(m.type=='P' && m.probe) {
            DWORD now=GetTickCount();
            for(int i=0;i<_countof(p->probes);++i) if(p->probes[i]==m.probe){
                p->probes[i]=0;
                if(now-m.probe<5000 && (!p->pingAt || now-p->pingAt>=5000 ||
                   (LONG)(m.probe-(p->pingAt-p->ping))>0)){
                    p->ping=(int)(now-m.probe);p->pingAt=now;
                }
                break;
            }
        }
        if(m.type=='R' && !g_goSeq && g_storyChapter && m.chapter==g_storyChapter &&
           m.revision==g_chapterRev && (m.mask==0 || m.mask==1) &&
           (m.probe ? (LONG)(m.probe-p->firstProbe)>=0 &&
                      (!p->vote || (LONG)(m.probe-p->vote)>0) : !p->vote)){
            // Legacy guests use zero. New votes use the host's probe clock,
            // so a delayed click from a previous connection stays stale.
            p->ready=m.mask;p->vote=m.probe;
        }
        return;
    }
    if(g_isHost || sid!=g_hostId || SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm,g_lobby)!=sid) return;
    if(m.type=='X' && m.id[0]==g_me) {
        strcpy(g_stopWhy,"stopped: removed by host");g_quit=1;return;
    }
    if(m.type!='S' || m.difficulty < -1 || m.difficulty>3 || m.chapter<0 || m.chapter>13 || m.revision<g_chapterRev ||
       m.mask<0 || m.mask>15 || m.id[0]!=sid) return;
    /* A delayed snapshot must not relight Ready after it was cancelled. */
    if(g_snapshot.lobby && g_snapshot.lobby==m.lobby && m.revision==g_snapshot.revision &&
       (LONG)(m.probe-g_snapshot.probe)<=0) return;
    g_snapshot=m;g_snapshotAt=GetTickCount();
    g_storyChapter=m.chapter;g_storyDifficulty=m.difficulty;g_chapterRev=m.revision;
    m.type='P';
    SendTo(sid,&m,sizeof(m),SEND_UNRELIABLE_NONAGLE,CH_CTRL);
}
// A rejected reliable submission is not queued by Steam. Retry only the
// latest user choice, at command-poll cadence, in the same chapter and room.
static struct {PartyMsg msg;uint64_t host;DWORD since;} pendingVote;
static void FlushVote(void){
    if(!pendingVote.host)return;
    DWORD now=GetTickCount();
    PartyMsg* m=&pendingVote.msg;
    if(!g_inLobby || g_isHost || g_hostId!=pendingVote.host || g_lobby!=m->lobby ||
       g_go[0] || m->chapter!=g_storyChapter || m->revision!=g_chapterRev ||
       !CurrentSnapshot(now) || now-pendingVote.since>=1500 ||
       SendTo(g_hostId,m,sizeof(*m),SEND_RELIABLE_NONAGLE,CH_CTRL))pendingVote.host=0;
}
static void PartyCommand(const char* c) {
    if(!g_inLobby || g_isSvc) return;
    if(!strncmp(c,"metrics ",8)){ MetricsCommand(c); return; }
    PartyMsg m; memset(&m,0,sizeof(m)); m.lobby=g_lobby;
    if(!g_isHost && g_storyChapter && !g_go[0] && CurrentSnapshot(GetTickCount()) &&
       !strncmp(c,"ready ",6)){
        /* The guest clicked on the chapter shown by the UI. Never apply
           the click to a different difficulty or a newer selection. */
        int vote; unsigned long long lobby; unsigned rev; char tail;
        if(sscanf(c+6,"%1d %20llu %10u %c",&vote,&lobby,&rev,&tail)!=3 ||
           (vote!=0 && vote!=1) || lobby!=g_lobby || rev!=g_chapterRev) {
            printf("party: ignored stale ready command\n"); return;
        }
        DWORD now=GetTickCount();
        const PartyMsg* last=&pendingVote.msg;
        m.type='R'; m.mask=vote; m.revision=rev; m.chapter=g_storyChapter;
        m.probe=g_snapshot.probe;
        if(last->lobby==m.lobby && last->revision==rev && (LONG)(m.probe-last->probe)<=0)
            m.probe=last->probe+1;
        if(!m.probe)m.probe=1;
        pendingVote.msg=m;pendingVote.host=g_hostId;pendingVote.since=now;
        FlushVote();
    }
    if(PrivateStory() && !strncmp(c,"kick ",5) && g_removedCount<16) {
        int slot; unsigned long long id; char extra;
        if(sscanf(c+5,"%1d %20llu %c",&slot,&id,&extra)!=2 || slot<1 || slot>3 || StorySlot(id)!=slot) return;
        m.type='X';m.id[0]=id;
        SendTo(id,&m,sizeof(m),SEND_RELIABLE_NONAGLE,CH_CTRL);
        g_removed[g_removedCount++]=id;
        for(int i=0;i<g_npeers;i++)if(g_peers[i].id==id){DropPeer(i,"removed by host");break;}
        Status();
    }
}

static void PumpSteam(void) {
    void* msgs[64];
    for (int ch = 0; ch < (g_isSvc ? 3 : 2); ch++) {
        int n = SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel(g_nm, ch, msgs, 64);
        if(n<=0)continue;
        // One receive operation is one arrival time. Roster queries are
        // lazy, local to this batch, and invalidated on a peer transition.
        DWORD received=GetTickCount();
        int sawHost=0;
        PartyRoster roster;
        roster.count=-1;
        if (n == 64) g_backlog = 1;
        for (int i = 0; i < n; i++) {
            uint8_t* m = (uint8_t*)msgs[i];
            const char* data = *(const char**)m; int size = *(int*)(m + 4);
            uint64_t sid = SteamAPI_SteamNetworkingIdentity_GetSteamID64((NetIdentity*)(m + 16));
            if (!sid) sid = SteamAPI_SteamNetworkingIdentity_GetSteamID64((NetIdentity*)(m + 12));
            /* svc: CH_SVC goes to the DLL; game traffic from our host goes to the joining game, from anybody else to
               the hosting game (when it has a port) */
            int hosting = g_isSvc ? (g_gamePort > 0 && sid != g_hostId) : g_isHost;
            if (ch == CH_SVC) { SvcRaw('M', sid, data, size); }
            else if (hosting) {
                Peer* p = FindPeer(sid);
                if (!p) {
                    int hello=ch==CH_GAME || (size==1 && (*data=='H' || *data=='K'));
                    if(g_isSvc || ((hello || !PrivateStory()) && IsLobbyMember(sid))){
                        p=AddPeer(sid);roster.count=-1;
                    }
                }
                if (p) {
                    p->seen=received;
                    if (ch == CH_GAME) {
                        if (send(p->s, data, size, 0) == size) { p->rx += size; g_rx += size; }
                        else g_localDrops++;
                    }
                    else if (size == 1 && data[0] == 'B') {
                        DropPeer((int)(p-g_peers),"said goodbye");roster.count=-1;
                    }
                    else PartyReceiveBatch(&roster,sid,p,data,size);
                }
            } else if (sid && sid == g_hostId) {
                if(!sawHost){
                    sawHost=1;g_hostSeen=received;
                    if (!strcmp(g_state,"host silent for 20 s"))
                        SetState(g_haveGame?"connected: game traffic flows through Steam":"joined: waiting for the game to connect");
                }
                if (ch == CH_CTRL) PartyReceiveBatch(&roster,sid,NULL,data,size);
                if (ch == CH_GAME) {
                    if (g_haveGame && sendto(g_cs, data, size, 0, (struct sockaddr*)&g_gameAddr, sizeof(g_gameAddr)) == size) g_rx += size;
                    else g_localDrops++;
                }
            }
            SteamAPI_SteamNetworkingMessage_t_Release(m);
        }
    }
}
static void PumpLocal(void) {
    /* One reusable buffer for the largest IPv4 UDP payload. A short buffer
       discards the whole datagram on WSAEMSGSIZE, before send accounting. */
    static char buf[65507];
    static unsigned cursor;
    if (g_isHost || g_isSvc) {
        unsigned first=g_npeers ? cursor++ % g_npeers : 0;
        for (int turn=0;turn<g_npeers;turn++) {
            int i=(int)((first+turn)%g_npeers);
            int n;
            FlushEvents(&g_peers[i]);
            for (int j = 0; j < LOCAL_BATCH && (n = recv(g_peers[i].s, buf, sizeof(buf), 0)) > 0; j++) {
                ForwardGame(&g_peers[i],buf,n);
                if (j + 1 == LOCAL_BATCH) g_backlog = 1;
            }
        }
    }
    if ((!g_isHost || g_isSvc) && g_cs != INVALID_SOCKET) {
        struct sockaddr_in from; int fl = sizeof(from), n;
        for (int j = 0; j < LOCAL_BATCH && (n = recvfrom(g_cs, buf, sizeof(buf), 0, (struct sockaddr*)&from, &fl)) > 0; j++) {
            // A listener can receive late local traffic before accepting
            // an invitation. Do not retain that endpoint for the next host.
            if(g_hostId && (g_isSvc || g_inLobby) && !g_quit){
                if (!g_haveGame || from.sin_port != g_gameAddr.sin_port) {
                    g_gameAddr = from; g_haveGame = 1;
                    SetState("connected: game traffic flows through Steam");
                }
                if(SendTo(g_hostId,buf,n,SEND_UNRELIABLE_NONAGLE,CH_GAME))g_tx+=n;
                else ++g_sendDrops;
            } else ++g_sendDrops;
            if (j + 1 == LOCAL_BATCH) g_backlog = 1;
            fl = sizeof(from);
        }
    }
}

/* the relay belongs to the game copy in the parent folder; stop when no TFOC.exe from there runs any more */
static int GameRunning(void) {
    char parent[MAX_PATH]; strcpy(parent, g_dir); char* s = strrchr(parent, '\\'); if (s) *s = 0;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0); PROCESSENTRY32 pe = {sizeof(pe)}; int found = 0;
    if (Process32First(snap, &pe)) do {
        if (_stricmp(pe.szExeFile, "TFOC.exe")) continue;
        HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pe.th32ProcessID); char path[MAX_PATH]; DWORD n = MAX_PATH;
        if (h && QueryFullProcessImageNameA(h, 0, path, &n)) { char* q = strrchr(path, '\\'); if (q) *q = 0; if (!_stricmp(path, parent)) found = 1; }
        if (h) CloseHandle(h);
    } while (!found && Process32Next(snap, &pe));
    CloseHandle(snap); return found;
}
static BOOL WINAPI OnCtrl(DWORD t) { (void)t; g_quit = 1; return TRUE; }

static uint64_t FindHostingFriend(void) {
    int n = SteamAPI_ISteamFriends_GetFriendCount(g_fr, 4 /* immediate */);
    for (int i = 0; i < n; i++) {
        uint64_t f = SteamAPI_ISteamFriends_GetFriendByIndex(g_fr, i, 4); FriendGameInfo_t gi; memset(&gi, 0, sizeof(gi));
        if (SteamAPI_ISteamFriends_GetFriendGamePlayed(g_fr, f, &gi) && (gi.gameID & 0xffffff) == FOC_APP_ID && gi.lobby) {
            printf("friend %s hosts lobby %llu\n", SteamAPI_ISteamFriends_GetFriendPersonaName(g_fr, f), gi.lobby);
            return gi.lobby;
        }
    }
    return 0;
}

/* Keep the producer's path intact until a complete read. Readers allowing
 * delete sharing can stay open; an active writer defers the whole batch. */
static int TakeInput(const char* path,char* buf,DWORD capacity){
    HANDLE file=CreateFileA(path,GENERIC_READ|DELETE,FILE_SHARE_READ,
                            NULL,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
    if(file==INVALID_HANDLE_VALUE)return 0;
    BY_HANDLE_FILE_INFORMATION info;
    DWORD got=0;
    if(!GetFileInformationByHandle(file,&info) || (info.dwFileAttributes&FILE_ATTRIBUTE_READONLY)){
        CloseHandle(file);return 0;
    }
    int ok=info.nNumberOfLinks==1 && !(info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) &&
           !info.nFileSizeHigh && info.nFileSizeLow>0 && info.nFileSizeLow<capacity;
    if(ok && (!ReadFile(file,buf,info.nFileSizeLow,&got,NULL) || got!=info.nFileSizeLow)){
        CloseHandle(file);return 0;
    }
    // Rename the open object, not whatever might next occupy its path.
    // A competing receiver cannot claim the same input while we hold DELETE.
    static DWORD serial;
    enum { CLAIM_PATH=MAX_PATH+48 };
    union {FILE_RENAME_INFO info;BYTE storage[sizeof(FILE_RENAME_INFO)+CLAIM_PATH*sizeof(WCHAR)];} target={0};
    WCHAR* name=target.info.FileName;
    DWORD len=GetFinalPathNameByHandleW(file,name,CLAIM_PATH,FILE_NAME_OPENED);
    if(!len || len>=CLAIM_PATH ||
       _snwprintf_s(name+len,CLAIM_PATH-len,_TRUNCATE,L".read.%lx.%lx",GetCurrentProcessId(),++serial)<0){
        CloseHandle(file);return 0;
    }
    target.info.FileNameLength=(DWORD)(wcslen(name)*sizeof(WCHAR));
    if(!SetFileInformationByHandle(file,FileRenameInfo,&target.info,sizeof(target))){
        CloseHandle(file);return 0;
    }
    FILE_DISPOSITION_INFO disposition={TRUE};
    BOOL removed=SetFileInformationByHandle(file,FileDispositionInfo,&disposition,sizeof(disposition));
    BOOL closed=CloseHandle(file);
    if(!removed)DeleteFileW(name);
    if(!closed || !ok || memchr(buf,0,got))return 0;
    buf[got]=0;
    return 1;
}
// A producer that collides with a rename can wait for this PID's claim.
// The relay never waits for a writer. Release before interpreting commands.
static HANDLE g_relayReadGate;
static int TakeCommandBatch(const char* path,char* buf,DWORD capacity){
    if(!g_relayReadGate){
        WCHAR name[64];
        swprintf_s(name,_countof(name),L"Local\\FoCCoop-RelayCmd-%lu",GetCurrentProcessId());
        g_relayReadGate=CreateMutexW(NULL,FALSE,name);
    }
    if(!g_relayReadGate)return TakeInput(path,buf,capacity);
    DWORD state=WaitForSingleObject(g_relayReadGate,0);
    if(state!=WAIT_OBJECT_0 && state!=WAIT_ABANDONED)return 0;
    int ok=TakeInput(path,buf,capacity);
    ReleaseMutex(g_relayReadGate);
    return ok;
}
static int RelayCommand(const char* c){
    if(!strcmp(c,"quit"))return 1;
    if(!strncmp(c,"stop ",5))return ParseId(c+5)==GetCurrentProcessId();
    PartyCommand(c);
    if(!strncmp(c,"send ",5) && PrivateStory())SendSelectedInvite(ParseId(c+5));
    if(!strncmp(c,"accept ",7) && g_waitInvite && g_pendingLobby && ParseId(c+7)==g_pendingLobby)
        AcceptStory(g_pendingLobby);
    if(!strcmp(c,"invite") && PrivateStory() && g_inLobby && g_lobby)
        SteamAPI_ISteamFriends_ActivateGameOverlayInviteDialog(g_fr,g_lobby);
    if(!strncmp(c,"port ",5) && !PrivateStory() && g_isHost) {
        g_gamePort=atoi(c+5);
        char v[16];sprintf(v,"%d",g_gamePort);
        if(g_lobby)SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"port",v);
        struct sockaddr_in a={0};a.sin_family=AF_INET;a.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        a.sin_port=htons((u_short)g_gamePort);
        for(int i=0;i<g_npeers;i++)connect(g_peers[i].s,(struct sockaddr*)&a,sizeof(a));
        printf("game port %d\n",g_gamePort);Status();
    }
    if(!strncmp(c,"go ",3) && !PrivateStory() && g_isHost && g_lobby) {
        strncpy(g_map,c+3,sizeof(g_map)-1);SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"map",g_map);
        sprintf(g_go,"%d|%s",++g_goSeq,g_map);SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"go",g_go);
        printf("go: %s\n",g_go);Status();
    }
    return 0;
}
static int ReadCommands(void){
    char cp[MAX_PATH],batch[4097];
    const char* name=g_isList?"list.cmd":g_isSvc?"relay_svc.cmd":"relay.cmd";
    if(_snprintf_s(cp,sizeof(cp),_TRUNCATE,"%s\\%s",g_dir,name)<0 ||
       !TakeCommandBatch(cp,batch,sizeof(batch)))return 0;
    char* line=batch;
    while(*line){
        char* next=strchr(line,'\n');
        // Legacy producers write a single command without a final newline.
        // A partial tail of a multi-command batch must never be executed.
        if(!next && line!=batch)break;
        char* end=next?next:line+strlen(line);
        if(end>line && end[-1]=='\r')--end;
        if(end>line && end-line<160 && !memchr(line,'\r',end-line)){
            *end=0;
            if(RelayCommand(line))return 1;
        }
        if(!next)break;
        line=next+1;
    }
    return 0;
}
static void ChapterPreview(void) {
    if (!g_inLobby || !g_lobby || g_isSvc) return;
    if (PrivateStory()) {
        FILE* file = fopen("chapter.cmd", "r");
        if (!file) return;
        unsigned long long lobby=0;
        int chapter=0,difficulty=-1; char extra;
        int fields=fscanf(file,"%20llu %2d %2d %c",&lobby,&chapter,&difficulty,&extra);
        if(fields==2 && fscanf(file," %c",&extra)==1) fields=0;
        fclose(file);
        if((fields!=2 && fields!=3) || lobby!=g_lobby || chapter<0 || chapter>13 ||
           difficulty < -1 || difficulty>3 || g_goSeq) return;
        if(!chapter) difficulty=-1;
        if(chapter==g_storyChapter && difficulty==g_storyDifficulty) return;
        char number[8]; sprintf(number,"%d",chapter);
        if (SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"chapter",number)){
            g_storyChapter=chapter;g_storyDifficulty=difficulty;g_chapterRev++;
            for(int i=0;i<g_npeers;i++) {g_peers[i].ready=0;g_peers[i].vote=0;}
        }
    }
}
static void GuestMission(const char* go){
    if(!go || !strcmp(go,g_go))return;
    if(g_storySession){
        int seq;char map[96],extra;
        if(go[0]<'1' || go[0]>'9' || sscanf(go,"%9d|%95[A-Za-z0-9_]%c",&seq,map,&extra)!=2 ||
           seq<=g_goSeq || map[0]!='L' || map[1]<'0' || map[1]>'9')return;
        g_goSeq=seq;
    }
    strncpy_s(g_go,sizeof(g_go),go,_TRUNCATE);
    printf("go: %s\n",g_go);
    Status();
}
/* A failed publication must not route already connected players to the
   attempted mission. Preserve their local socket ports whenever possible. */
static void RestorePeerPorts(int changed){
    struct sockaddr_in old={0};
    old.sin_family=AF_INET;
    old.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    old.sin_port=htons((u_short)g_gamePort);
    for(int i=changed-1;i>=0;i--){
        if(g_gamePort && !connect(g_peers[i].s,(struct sockaddr*)&old,sizeof(old)))continue;
        SOCKET replacement=PeerSocket(g_gamePort);
        if(replacement==INVALID_SOCKET){DropPeer(i,"cannot restore mission socket");continue;}
        closesocket(g_peers[i].s);g_peers[i].s=replacement;
    }
}
/* A mission is one operation. Retry with the same sequence if metadata publication
 * fails or relay.status is delayed. Never announce a map before the local port. */
static void ReadMission(void) {
    if (!g_isHost || g_isSvc || !g_lobby || !g_inLobby) return;
    char line[192] = "", map[96], extra;
    if(!TakeInput("mission.cmd",line,sizeof(line)))return;
    unsigned long long lobby;
    int seq, port;
    if (sscanf(line, "%20llu %9d %5d %95[A-Za-z0-9_] %c", &lobby, &seq, &port, map, &extra) != 4 ||
        lobby != g_lobby || seq <= g_goSeq || port <= 0 || port > 65535 ||
        map[0] != 'L' || map[1] < '0' || map[1] > '9') return;
    if(PrivateStory() && !g_goSeq){
        PartyMsg m; int members=Snapshot(&m);
        if(!members || members!=g_npeers+1 || m.mask!=(1<<members)-1 || !g_storyChapter) {
            printf("mission rejected: party not ready\n"); return;
        }
    }
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    a.sin_port = htons((u_short)port);
    int changed=0;
    while(port!=g_gamePort && changed<g_npeers){
        if (connect(g_peers[changed].s, (struct sockaddr*)&a, sizeof(a))) {
            printf("mission: peer socket error %d\n", WSAGetLastError());
            RestorePeerPorts(changed);
            return;
        }
        ++changed;
    }
    char portText[16], go[128];
    sprintf(portText, "%d", port);
    sprintf(go, "%d|%s", seq, map);
    int portSet=SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"port",portText);
    int mapSet=portSet && SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"map",map);
    if (!mapSet || !SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"go",go)) {
        RestorePeerPorts(changed);
        sprintf(portText,"%d",g_gamePort);
        if(mapSet && !SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"map",g_map))
            printf("mission: map rollback failed\n");
        if(portSet && !SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm,g_lobby,"port",portText))
            printf("mission: port rollback failed\n");
        printf("mission: metadata rejected\n");
        return;
    }
    for(int i=0;i<g_npeers;i++)DiscardEvents(&g_peers[i]);
    g_gamePort = port;
    g_goSeq = seq;
    strcpy(g_map, map);
    strcpy(g_go, go);
    printf("mission published: %s port %d\n", go, port);
    Status();
}

int main(int argc, char** argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    GetModuleFileNameA(NULL, g_dir, MAX_PATH); { char* s = strrchr(g_dir, '\\'); if (s) *s = 0; }
    g_isList = argc >= 2 && !strcmp(argv[1], "list");
    g_isSvc = argc >= 2 && !strcmp(argv[1], "svc");
    {   /* log next to the exe (relay.log, relay_list.log), started fresh above 2 MB */
        char lp[MAX_PATH]; sprintf(lp, "%s\\%s", g_dir, g_isList ? "relay_list.log" : g_isSvc ? "relay_svc.log" : "relay.log");
        WIN32_FILE_ATTRIBUTE_DATA fa; if (GetFileAttributesExA(lp, GetFileExInfoStandard, &fa) && fa.nFileSizeLow > 2000000) DeleteFileA(lp);
        if (freopen(lp, "a", stdout)) setvbuf(stdout, NULL, _IONBF, 0);
        SYSTEMTIME st; GetLocalTime(&st); printf("\n==== %04d-%02d-%02d %02d:%02d:%02d FoCRelay", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
        for (int i = 1; i < argc; i++) printf(" %s", argv[i]);
        printf("\n");
    }
    if (!g_isList && !g_isSvc && (argc < 3 || (strcmp(argv[1], "host") && strcmp(argv[1], "join")))) { printf("usage: FoCRelay host <gamePort> [max] [mode] [map] | join <lobbyId|auto> <localPort> | list | svc\n"); return 2; }
    g_isHost = !strcmp(argv[1], "host");
    if (g_isHost) {
        g_gamePort = atoi(argv[2]);
        if (argc > 3) g_maxPlayers = atoi(argv[3]);
        if (argc > 4) strncpy(g_mode, argv[4], sizeof(g_mode) - 1);
        if (argc > 5) strncpy(g_map, argv[5], sizeof(g_map) - 1);
        if (argc > 6) g_lobbyType = !strcmp(argv[6], "friends") ? 1 : !strcmp(argv[6], "private") ? 0 : 2;
        if (argc > 7 && strcmp(argv[7], "-")) strncpy(g_pwHash, argv[7], sizeof(g_pwHash) - 1);
        if (g_maxPlayers < 2 || g_maxPlayers > 8) g_maxPlayers = 5;
    } else if (!g_isList && !g_isSvc) g_localPort = argc > 3 ? atoi(argv[3]) : 7790;
    SetConsoleCtrlHandler(OnCtrl, TRUE);
    if (GetFileAttributesA("steam_appid.txt") != INVALID_FILE_ATTRIBUTES) {
        SetState("unexpected steam_appid.txt"); return 7;
    }
    SetCurrentDirectoryA(g_dir);
    g_waitInvite = !g_isHost && !g_isList && !g_isSvc && !strcmp(argv[2], "wait");
    /* A command left over from an earlier process must never invite or join. */
    if (PrivateStory() || g_waitInvite) {
        if (!DeleteFileA("relay.cmd") && GetLastError() != ERROR_FILE_NOT_FOUND) return 6;
        if (PrivateStory()) DeleteFileA("friends.txt");
    }
    WSADATA wd; WSAStartup(MAKEWORD(2, 2), &wd);
    if (!LoadApi()) { SetState("steam_api.dll missing or too old (needs the flat API)"); return 3; }
    char err[1024] = "";
    int ir = SteamAPI_InitFlat(err);
    if (ir) { char s[200]; sprintf(s, "Steam init failed (%d: %s) - is Steam running and logged in?", ir, err); SetState(s); return 4; }
    SteamAPI_ManualDispatch_Init(); g_pipe = SteamAPI_GetHSteamPipe();
    g_user = SteamAPI_SteamUser_v023(); g_mm = SteamAPI_SteamMatchmaking_v009(); g_fr = SteamAPI_SteamFriends_v018();
    g_nm = SteamAPI_SteamNetworkingMessages_SteamAPI_v002(); g_nu = SteamAPI_SteamNetworkingUtils_SteamAPI_v004();
    void* utils = SteamAPI_SteamUtils_v010();
    void* apps = SteamAPI_SteamApps_v009();
    const char* failure = NULL;
    if (!utils || !apps || !g_user || !g_mm || !g_fr || !g_nm || !g_nu) failure = "Steam interface unavailable";
    else if (SteamAPI_ISteamUtils_GetAppID(utils) != FOC_APP_ID) failure = "wrong Steam AppID";
    else if (!SteamAPI_ISteamUser_BLoggedOn(g_user) || !(g_me = SteamAPI_ISteamUser_GetSteamID(g_user))) failure = "Steam offline";
    else if (!SteamAPI_ISteamApps_BIsSubscribedApp(apps, FOC_APP_ID)) failure = "Steam license unavailable";
    if (failure) {
        g_fr = NULL; SetState(failure); SteamAPI_Shutdown(); return 7;
    }
    puts("Steam AppID 213120: logged in, subscription verified");
    SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess(g_nu);
    printf("Steam OK as %s (%llu)\n", SteamAPI_ISteamFriends_GetPersonaName(g_fr), g_me);
    if (g_isSvc) {
        g_svc = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = 0;
        bind(g_svc, (struct sockaddr*)&a, sizeof(a)); int al = sizeof(a); getsockname(g_svc, (struct sockaddr*)&a, &al);
        g_svcPort = ntohs(a.sin_port); u_long nb = 1; ioctlsocket(g_svc, FIONBIO, &nb);
        printf("svc control port %d\n", g_svcPort); SetState("svc: ready"); Status();
    } else if (g_isHost) {
        SteamAPI_ISteamMatchmaking_CreateLobby(g_mm, g_lobbyType /* 2 public, 1 friends only, 0 private */, g_maxPlayers);
        SetState("creating lobby");
    } else if (g_isList) {
        RequestList();
    } else {
        g_cs = GameSocket();
        struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = htons((u_short)g_localPort);
        if (bind(g_cs, (struct sockaddr*)&a, sizeof(a))) { SetState("local port busy"); return 5; }
        u_long nb = 1; ioctlsocket(g_cs, FIONBIO, &nb);
        uint64_t lobby = strcmp(argv[2], "auto") ? _strtoui64(argv[2], NULL, 10) : 0;
        SetState(g_waitInvite ? "waiting for invitation" : lobby ? "joining lobby" : "looking for a friend who hosts");
        if (lobby) SteamAPI_ISteamMatchmaking_JoinLobby(g_mm, lobby);
    }
    DWORD lastStatus = 0, lastKeep = 0, lastSearch = 0, lastGame = GetTickCount();
    /* Sleep(1) can cost a scheduler tick at each of the four relay hops.
       Keep the high-resolution timer private to this process and game traffic. */
    HANDLE timer = g_isList ? NULL : CreateWaitableTimerExW(NULL, NULL, 0x2 /* CREATE_WAITABLE_TIMER_HIGH_RESOLUTION */, TIMER_MODIFY_STATE | SYNCHRONIZE);
    printf("relay timer: %s\n", timer ? "high resolution" : "standard");
    while (!g_quit) {
        g_backlog = 0;
        Dispatch(); if (!g_isList) { PumpSteam(); PumpLocal(); }
        if (g_isSvc) PumpSvc();
        DWORD now = GetTickCount();
        if (g_isList && now - g_listAsked > (g_listPending ? 15000u : 3000u)) RequestList();
        if (!g_isHost && !g_isList && !g_isSvc && !g_inLobby && !strcmp(argv[2], "auto") && now - lastSearch > 2000) {   /* list mode has no argv[2] */
            lastSearch = now; uint64_t l = FindHostingFriend(); if (l) { SetState("joining lobby"); SteamAPI_ISteamMatchmaking_JoinLobby(g_mm, l); }
        }
        if (g_isSvc && now - lastKeep > 500) {      /* svc: lobby member changes, keepalives for the game tunnel */
            lastKeep = now; SvcMembers();
            static DWORD lastK; if (now - lastK > 1000) {
                lastK = now;
                for (int i = 0; i < g_npeers; i++) SendTo(g_peers[i].id, "K", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
                for (int i = g_npeers - 1; i >= 0; i--) if (now - g_peers[i].seen > 20000) DropPeer(i, "silent for 20 s");
                if (g_hostId) SendTo(g_hostId, "K", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
            }
        } else if (!g_isSvc && now - lastKeep > 1000 && g_inLobby) {
            lastKeep = now;
            if (g_isHost) {
                for (int i = 0; i < g_npeers; i++) SendTo(g_peers[i].id, "K", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
                for (int i = g_npeers - 1; i >= 0; i--) if (now - g_peers[i].seen > 20000) DropPeer(i, "silent for 20 s");
                SetState(g_npeers ? "hosting: friends connected" : "hosting: lobby open, waiting for friends");
            } else if (g_hostId) {
                SendTo(g_hostId, "K", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
                GuestMission(SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, g_lobby, "go"));
                if (now - g_hostSeen > 20000) SetState("host silent for 20 s");
                uint64_t owner = SteamAPI_ISteamMatchmaking_GetLobbyOwner(g_mm, g_lobby);
                const char* closed = SteamAPI_ISteamMatchmaking_GetLobbyData(g_mm, g_lobby, "closed");   /* set by the host on exit */
                if ((closed && closed[0] == '1') || !owner) owner = 1;   /* closed, or the lobby is gone (mock deletes it) */
                if (owner && owner != g_hostId) { printf("host %llu left the lobby (owner now %llu)\n", g_hostId, owner); SetState("host left the lobby"); strcpy(g_stopWhy, "stopped: host left the lobby"); break; }
            }
        }
        if (now - lastStatus > 1000) {
            lastStatus = now; ChapterPreview(); ReadMission(); RefreshFriends(); PartyTick();
            if (g_pendingLobby && now - g_pendingSince > 60000) {
                ClearPending(); SetState("waiting for invitation");
            }
            if (g_joining && now - g_joiningSince > 20000) {
                g_joining = 0; SetState("joining the lobby failed");
            }
            Status();
            if (GameRunning()) lastGame = now; else if (now - lastGame > 60000) { printf("no game running for 60 s, exiting\n"); break; }
        }
        static DWORD lastCommand;
        if(now-lastCommand>=100){
            lastCommand=now;
            if(ReadCommands())break;
            if(pendingVote.host && GetTickCount()-pendingVote.since>=100)FlushVote();
        }
        if (g_backlog) { SwitchToThread(); continue; }
        if (timer && (g_hostId || g_npeers || (g_isSvc && g_haveDll))) {
            LARGE_INTEGER due;
            due.QuadPart = -10000; /* one millisecond relative */
            if (SetWaitableTimer(timer, &due, 0, NULL, NULL, FALSE) &&
                WaitForSingleObject(timer, 10) != WAIT_FAILED) continue;
        }
        Sleep(1);
    }
    if (timer) CloseHandle(timer);
    if (g_relayReadGate) CloseHandle(g_relayReadGate);
    for(int i=0;i<g_npeers;i++)DiscardEvents(&g_peers[i]);
    if (g_isHost) for (int i = 0; i < g_npeers; i++) SendTo(g_peers[i].id, "B", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
    else if (g_hostId) SendTo(g_hostId, "B", 1, SEND_RELIABLE_NONAGLE, CH_CTRL);
    if (g_isHost && !g_isSvc && g_lobby) { SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "go", ""); SteamAPI_ISteamMatchmaking_SetLobbyData(g_mm, g_lobby, "closed", "1"); }   /* a closed lobby: no stale start for a late joiner */
    if (g_lobby) SteamAPI_ISteamMatchmaking_LeaveLobby(g_mm, g_lobby);
    g_inLobby=0;  /* The final status must not query or expose a departed roster. */
    SteamAPI_ISteamFriends_ClearRichPresence(g_fr);
    SetState(g_stopWhy[0] ? g_stopWhy : "stopped");
    if (PrivateStory()) DeleteFileA("friends.txt");
    SteamAPI_Shutdown();
    return 0;
}

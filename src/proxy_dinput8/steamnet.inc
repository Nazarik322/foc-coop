// steamnet.inc (2026-10-21): Escalation through the game's own menus over Steam (Spacewar 480).
// 1) Relay client: the DLL starts Binaries\foc_relay_109\FoCRelay.exe svc once and talks to it over a local UDP control
//    socket (relay_svc.status "svcport="). The relay is a pipe: P2P messages to any Steam ID, Steam lobby, friends and
//    invite commands, and the game traffic tunnel (relay/focrelay.c, svc mode).
// 2) SteamChat: the subsystem's OnlineChatInterface (ghidra vtable 0x1511fc0), which the party channel
//    (ReservationBeaconConnectionDemonware) is built on, is replaced by channels kept here. A channel belongs to the
//    player who created it; its id is the owner's Steam ID with the top byte 0x80|seq (owner = top byte 0x01, real
//    and mock Steam IDs both start with 0x01). Members talk to the owner; the owner forwards channel messages.
//    Messages (relay 'M' payloads): 'S' ch = subscribe, 'A' ch ok members... = subscribe answer, 'X' ch = leave,
//    'J' ch id / 'Q' ch id = member joined / left, 'C' ch from data = channel message, 'W' ch from data = whisper.
// 3) The local player's UniqueNetId is the Steam ID of the relay (PlayerInterface slot 22 GetUniquePlayerId), so
//    chat members, registrants and PRI ids all match.
// Listeners are the game's 16-byte records {object, function name, native this, native handler}, called on the
// game thread (thiscall on record[2]), see ESCALATION-MENU.md.
static SOCKET g_sn = INVALID_SOCKET; static int g_snPort = 0;
static unsigned long long g_snMe = 0; static char g_snPersona[64] = "";
static DWORD g_snStartAt = 0, g_snPingAt = 0, g_snStatusAt = 0;
static volatile bool g_snWanted = false;   // svc relay only in the Escalation / Multiplayer menus (TickSteamChat)

static void SnStatusRead() {
    wchar_t dir[MAX_PATH]; RelayDir(dir); wchar_t p[MAX_PATH]; _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.status", dir);
    FILE* f = nullptr; _wfopen_s(&f, p, L"r"); if (!f) return;
    char line[200]; int port = 0; DWORD pid = 0;
    while (fgets(line, sizeof(line), f)) {
        if (!strncmp(line, "svcport=", 8)) port = atoi(line + 8);
        else if (!strncmp(line, "pid=", 4)) pid = strtoul(line + 4, nullptr, 10);
    }
    fclose(f);
    if (port && pid) {   // a status left by a relay that is gone does not count
        HANDLE h = OpenProcess(SYNCHRONIZE, FALSE, pid); DWORD w = h ? WaitForSingleObject(h, 0) : WAIT_OBJECT_0; if (h) CloseHandle(h);
        if (w != WAIT_TIMEOUT) port = 0;
    }
    if (port != g_snPort) { Log("steamnet: relay control port %d", port); g_snPort = port; g_snMe = 0; }
}
static void SnStart() {
    wchar_t dir[MAX_PATH]; RelayDir(dir);
    wchar_t p[MAX_PATH]; _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.status", dir); DeleteFileW(p);
    _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.cmd", dir); DeleteFileW(p);
    wchar_t cmd[MAX_PATH + 40]; _snwprintf_s(cmd, _TRUNCATE, L"\"%s\\FoCRelay.exe\" svc", dir);
    STARTUPINFOW si = {sizeof(si)}; PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(nullptr, cmd, nullptr, nullptr, FALSE, CREATE_NO_WINDOW | DETACHED_PROCESS, nullptr, dir, &si, &pi)) {
        Log("steamnet: cannot start %ls (%lu)", cmd, GetLastError()); return;
    }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess); Log("steamnet: started %ls", cmd);
}
// B48: stop the svc relay (quit command, read once a second by the relay; killed after 10 s) so a story relay is the
// only process of this Steam user that receives P2P messages. Waits up to 10 s: called from StartRelay or its own thread, which runs off
// the game thread. g_snMe stays: the local UniqueNetId keeps the Steam ID meanwhile.
static void SnStopSvc(const char* why) {
    wchar_t dir[MAX_PATH]; RelayDir(dir); wchar_t p[MAX_PATH]; _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.status", dir);
    DWORD pid = 0; FILE* f = nullptr; _wfopen_s(&f, p, L"r");
    if (f) { char line[200]; while (fgets(line, sizeof(line), f)) if (!strncmp(line, "pid=", 4)) pid = strtoul(line + 4, nullptr, 10); fclose(f); }
    g_snPort = 0;
    HANDLE h = pid ? OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid) : nullptr;
    if (!h) return;   // no svc relay running
    // a status left by a relay that is gone may name a pid Windows gave to another process (2026-10-24: the test's own
    // PowerShell was killed): only our FoCRelay.exe counts
    wchar_t img[MAX_PATH]; DWORD n = MAX_PATH; wchar_t want[MAX_PATH]; _snwprintf_s(want, _TRUNCATE, L"%s\\FoCRelay.exe", dir);
    if (!QueryFullProcessImageNameW(h, 0, img, &n) || _wcsicmp(img, want)) { CloseHandle(h); Log("steamnet: svc status pid %lu is not our relay, ignored", pid); return; }
    _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.cmd", dir); f = nullptr; _wfopen_s(&f, p, L"w"); if (f) { fputs("quit", f); fclose(f); }
    bool quit = WaitForSingleObject(h, 10000) == WAIT_OBJECT_0;   // a clean SteamAPI_Shutdown; a kill confused Steam
    if (!quit) TerminateProcess(h, 0);
    CloseHandle(h);
    _snwprintf_s(p, _TRUNCATE, L"%s\\relay_svc.status", dir); DeleteFileW(p);
    Log("steamnet: svc relay %lu stopped (%s) - %s", pid, quit ? "quit" : "killed", why);
}
static void SnSendRaw(const void* d, int n) {
    if (g_sn == INVALID_SOCKET || !g_snPort) return;
    sockaddr_in a = {}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = htons((u_short)g_snPort);
    sendto(g_sn, (const char*)d, n, 0, (sockaddr*)&a, sizeof(a));
}
static void SnCmd(const char* text) { char b[600]; b[0] = 'L'; strncpy_s(b + 1, sizeof(b) - 1, text, _TRUNCATE); SnSendRaw(b, 1 + (int)strlen(b + 1)); }
static void SnSendTo(unsigned long long to, const void* d, int n, bool reliable) {
    if (n < 0 || n > 1380) { Log("steamnet: message of %d bytes dropped", n); return; }
    char b[1400]; b[0] = 'P'; b[1] = reliable ? 1 : 0; memcpy(b + 2, &to, 8); memcpy(b + 10, d, n); SnSendRaw(b, 10 + n);
}

// ---------------------------------------------------------------- SteamChat listeners
struct ChatListener { DWORD w[4]; };
enum { CL_CREATE, CL_SUBSCRIBE, CL_UNSUBSCRIBE, CL_SENDDONE, CL_CHANGE, CL_MESSAGE, CL_KINDS };
static ChatListener g_chatL[CL_KINDS][16]; static int g_chatN[CL_KINDS];
static void ChatAdd(int k, const DWORD* d) {
    for (int i = 0; i < g_chatN[k]; i++) if (!memcmp(g_chatL[k][i].w, d, 16)) return;
    if (g_chatN[k] < 16) memcpy(g_chatL[k][g_chatN[k]++].w, d, 16);
}
static void ChatClear(int k, const DWORD* d) {
    for (int i = 0; i < g_chatN[k]; i++) if (!memcmp(g_chatL[k][i].w, d, 16)) { g_chatL[k][i] = g_chatL[k][--g_chatN[k]]; return; }
}
#define CHAT_ADDCLEAR(K) \
    static void __fastcall ChatAdd##K(void*, void*, const DWORD* d) { ChatAdd(K, d); } \
    static void __fastcall ChatClear##K(void*, void*, const DWORD* d) { ChatClear(K, d); }
CHAT_ADDCLEAR(CL_CREATE) CHAT_ADDCLEAR(CL_SUBSCRIBE) CHAT_ADDCLEAR(CL_UNSUBSCRIBE) CHAT_ADDCLEAR(CL_SENDDONE)
CHAT_ADDCLEAR(CL_CHANGE) CHAT_ADDCLEAR(CL_MESSAGE)
typedef void(__thiscall* ChatOkFn)(DWORD self, DWORD ok, const DWORD* channel);
// member is a pointer to the UniqueNetId (the beacon's member-joined code, ghidra 0xadf950, reads it through the
// pointer; passing the id by value faulted there, 2026-10-22); the third argument is unused by the beacon handler.
// The last argument is 1 for a member that LEFT (OnChatChange 0x8a2050: 1 -> delegate +0x38 -> 0xadf950, which adds
// the id to PlayersThatHaveLeftTheChannel and drops its pending registrant), 0 for a member that joined.
typedef void(__thiscall* ChatChangeFn)(DWORD self, const DWORD* channel, const DWORD* member, DWORD unk, BYTE left);
typedef void(__thiscall* ChatMsgFn)(DWORD self, const DWORD* channel, const DWORD* sender, DWORD unk, const void* data, int size);
// handlers may add or clear listeners while we call them: work on a copy
static int ChatCopy(int k, ChatListener* out) { int n = g_chatN[k]; memcpy(out, g_chatL[k], sizeof(ChatListener) * n); return n; }
// listener faults: log exception code, faulting address and the handler (ghidra VAs) so the cause can be found
static int ChatFault(EXCEPTION_POINTERS* ep, const char* what, DWORD handler) {
    static LONG n = 0;
    if (InterlockedIncrement(&n) <= 40) {
        DWORD* sp = (DWORD*)(UINT_PTR)ep->ContextRecord->Esp; DWORD r0 = 0, r1 = 0;
        __try { r0 = sp[0]; r1 = sp[1]; } __except (EXCEPTION_EXECUTE_HANDLER) {}
        Log("steamchat: %s listener fault %08lx at %lx (handler %lx, ecx %08lx, [esp] %lx %lx)", what, ep->ExceptionRecord->ExceptionCode,
            ExeVa(ep->ExceptionRecord->ExceptionAddress), ExeVa((void*)(UINT_PTR)handler), ep->ContextRecord->Ecx, ExeVa((void*)(UINT_PTR)r0), ExeVa((void*)(UINT_PTR)r1));
    }
    return EXCEPTION_EXECUTE_HANDLER;
}
static void ChatFireOk(int k, bool ok, unsigned long long ch) {
    DWORD id[2] = { (DWORD)ch, (DWORD)(ch >> 32) }; ChatListener l[16]; int n = ChatCopy(k, l);
    for (int i = 0; i < n; i++) {
        __try { ((ChatOkFn)(UINT_PTR)l[i].w[3])(l[i].w[2], ok ? 1 : 0, id); } __except (ChatFault(GetExceptionInformation(), "ok", l[i].w[3])) {}
    }
}
static void ChatFireChange(unsigned long long ch, unsigned long long member, bool joined) {
    DWORD id[2] = { (DWORD)ch, (DWORD)(ch >> 32) }; ChatListener l[16]; int n = ChatCopy(CL_CHANGE, l);
    Log("steamchat: %016llx member %llu %s", ch, member, joined ? "joined" : "left");
    for (int i = 0; i < n; i++) {
        DWORD mid[2] = { (DWORD)member, (DWORD)(member >> 32) };
        __try { ((ChatChangeFn)(UINT_PTR)l[i].w[3])(l[i].w[2], id, mid, 0, joined ? 0 : 1); }
        __except (ChatFault(GetExceptionInformation(), "change", l[i].w[3])) {}
    }
}
static void ChatFireMsg(unsigned long long ch, unsigned long long from, const void* data, int size) {
    DWORD id[2] = { (DWORD)ch, (DWORD)(ch >> 32) }, sid[2] = { (DWORD)from, (DWORD)(from >> 32) };
    ChatListener l[16]; int n = ChatCopy(CL_MESSAGE, l);
    for (int i = 0; i < n; i++) {
        __try { ((ChatMsgFn)(UINT_PTR)l[i].w[3])(l[i].w[2], id, sid, 0, data, size); }
        __except (ChatFault(GetExceptionInformation(), "message", l[i].w[3])) {}
    }
}

// ---------------------------------------------------------------- SteamChat channels
// id = the channel on the wire; local = the id the game uses for it (the same, except a game channel that reached a
// member as 0: Demonware carried the game session's channel in its own session data, we do not; the owner announces
// its newest channel to its members ('N' old new) and a subscribe to 0 goes there).
struct SnChan { unsigned long long id, local, owner, mem[16]; int n; int state; DWORD asked; BYTE st[64]; int stn; DWORD subAt; DWORD rxAt; unsigned long long rxFrom[8]; BYTE rxSt[8][48]; int rxN[8]; };   // state 1 subscribing, 2 in
// st: the owner's last broadcast RMT_ConnectionStatus (0x16), replayed to members that subscribe later (see 'S')
// Lobby spinners (2026-10-23, owner: the host saw a friend "connecting" forever; then: the others still see them):
// TnPlayerReplicationInfo.IsConnecting = the registrant's BeaconConnectionStatus is 0 (EBCS_Traveling). Every player
// broadcasts status 1 when it enters a lobby, but a beacon created later (the game channel) answers each new
// channel member with a whisper "16 00" - status 0 - host and members alike, and that is the last word. g_myStatus =
// our last broadcast 0x16; a whispered status 0 while our broadcast says otherwise is sent as that broadcast.
// The statuses we receive on a channel we do not own (rxFrom/rxSt, last per
// sender) are fired again 3 and 8 s after the newest one arrived: they come before the joined session has those
// registrants and are lost - members showed spinners at the host and the other members (status 0 in `sessions`).
static BYTE g_myStatus[64]; static int g_myStatusN = 0;
static unsigned long long g_announcedCh = 0;   // newest channel announced by the owner of a channel we are in
static SnChan g_chans[8]; static int g_nchans; static unsigned g_chanSeq = 0;
static int g_chatPendingCreate = 0; static DWORD g_chatCreateAt = 0;
struct ChatEvt { int kind; bool ok; unsigned long long ch; };   // completions fired from the tick, not inside the call
static ChatEvt g_chatEvts[16]; static int g_nChatEvts;
static unsigned long long ChanOwner(unsigned long long ch) { return (ch & 0x00ffffffffffffffull) | 0x0100000000000000ull; }
static SnChan* ChanFind(unsigned long long ch) { for (int i = 0; i < g_nchans; i++) if (g_chans[i].id == ch) return &g_chans[i]; return nullptr; }
static SnChan* ChanFindLocal(unsigned long long ch) { for (int i = 0; i < g_nchans; i++) if (g_chans[i].local == ch) return &g_chans[i]; return nullptr; }
static SnChan* ChanAdd(unsigned long long ch) {
    SnChan* c = ChanFind(ch); if (c) return c;
    if (g_nchans >= 8) { Log("steamchat: too many channels"); return nullptr; }
    c = &g_chans[g_nchans++]; memset(c, 0, sizeof(*c)); c->id = ch; c->local = ch; c->owner = ChanOwner(ch); return c;
}
static void ChanRemove(unsigned long long ch) { for (int i = 0; i < g_nchans; i++) if (g_chans[i].id == ch) { g_chans[i] = g_chans[--g_nchans]; return; } }
static bool ChanHas(SnChan* c, unsigned long long m) { for (int i = 0; i < c->n; i++) if (c->mem[i] == m) return true; return false; }
static void ChanAddMember(SnChan* c, unsigned long long m) { if (!ChanHas(c, m) && c->n < 16) c->mem[c->n++] = m; }
static void ChanDelMember(SnChan* c, unsigned long long m) { for (int i = 0; i < c->n; i++) if (c->mem[i] == m) { c->mem[i] = c->mem[--c->n]; return; } }
static void ChatQueue(int kind, bool ok, unsigned long long ch) { if (g_nChatEvts < 16) g_chatEvts[g_nChatEvts++] = { kind, ok, ch }; }
static void SnPkt(unsigned long long to, char type, unsigned long long ch, const unsigned long long* extra, int nextra, const void* data, int size) {
    char b[1400]; int k = 0; b[k++] = type; memcpy(b + k, &ch, 8); k += 8;
    for (int i = 0; i < nextra; i++) { memcpy(b + k, &extra[i], 8); k += 8; }
    if (size > 0) { if (k + size > (int)sizeof(b)) return; memcpy(b + k, data, size); k += size; }
    SnSendTo(to, b, k, true);
}

static DWORD __fastcall ChatCreate(void*, void*) { g_chatPendingCreate = 1; g_chatCreateAt = GetTickCount(); Log("steamchat: CreateChatChannel"); return 1; }
static DWORD __fastcall ChatSubscribe(void*, void*, const DWORD* id) {
    unsigned long long local = id ? ((unsigned long long)id[1] << 32 | id[0]) : 0, ch = local;
    if (!ch && g_announcedCh) { ch = g_announcedCh; Log("steamchat: subscribe to channel 0 -> announced %016llx", ch); }
    SnChan* c = ChanAdd(ch); if (!c) { ChatQueue(CL_SUBSCRIBE, false, local); return 1; }
    c->local = local;
    Log("steamchat: SubscribeToChatChannel %016llx (owner %llu)", ch, c->owner);
    if (c->owner == g_snMe) { c->state = 2; ChanAddMember(c, g_snMe); ChatQueue(CL_SUBSCRIBE, true, local); }
    else { c->state = 1; c->asked = GetTickCount(); SnPkt(c->owner, 'S', ch, nullptr, 0, nullptr, 0); }
    return 1;
}
static DWORD __fastcall ChatUnsubscribe(void*, void*, const DWORD* id) {
    unsigned long long ch = id ? ((unsigned long long)id[1] << 32 | id[0]) : 0;
    Log("steamchat: UnsubscribeFromChatChannel %016llx", ch);
    if (SnChan* c = ChanFindLocal(ch)) {
        unsigned long long w = c->id;
        if (c->owner == g_snMe) { for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe) SnPkt(c->mem[i], 'Q', w, &g_snMe, 1, nullptr, 0); }
        else SnPkt(c->owner, 'X', w, nullptr, 0, nullptr, 0);
        ChanRemove(w);
    }
    ChatQueue(CL_UNSUBSCRIBE, true, ch);
    return 1;
}
static LONG g_chatLogN = 0;   // first channel messages are logged (type, size, first bytes)
static void ChatLogMsg(const char* what, unsigned long long ch, unsigned long long peer, const void* data, int size) {
    if (InterlockedIncrement(&g_chatLogN) > 5000) return;
    char hex[64] = ""; const BYTE* b = (const BYTE*)data;
    for (int i = 0; i < size && i < 16; i++) _snprintf_s(hex + 2 * i, sizeof(hex) - 2 * i, _TRUNCATE, "%02x", b[i]);
    Log("steamchat: %s %016llx %llu %d bytes %s", what, ch, peer, size, hex);
    if (size > 16 && (b[0] == 0x02 || b[0] == 0x04 || b[0] == 0x03)) {   // reservation replies / members / teams in full
        char full[1300]; int m = size < 600 ? size : 600;
        for (int i = 0; i < m; i++) _snprintf_s(full + 2 * i, sizeof(full) - 2 * i, _TRUNCATE, "%02x", b[i]);
        Log("steamchat:   full %s", full);
    }
}
// Owner: rxFrom/rxSt keep every member's last status. A member's status whispered to us is passed on to the other
// members, and a new subscriber gets everybody's (members did not see each other: status 0 in the game session).
static void NoteRxStatus(SnChan* c, unsigned long long from, const char* d, int n, bool whisper) {
    if (!c || n < 2 || (BYTE)d[0] != 0x16 || n > 48 || from == g_snMe) return;
    int k = 0; while (k < 8 && c->rxFrom[k] && c->rxFrom[k] != from) k++;
    if (k == 8) return;
    c->rxFrom[k] = from; memcpy(c->rxSt[k], d, n); c->rxN[k] = n;
    if (c->owner != g_snMe) { c->rxAt = GetTickCount() | 1; return; }
    if (whisper) for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe && c->mem[i] != from) SnPkt(c->mem[i], 'C', c->id, &from, 1, d, n);
}
static void SendMemberStatuses(SnChan* c, unsigned long long to) {
    for (int k = 0; k < 8; k++) if (c->rxFrom[k] && c->rxN[k] && c->rxFrom[k] != to && ChanHas(c, c->rxFrom[k])) {
        SnPkt(to, 'C', c->id, &c->rxFrom[k], 1, c->rxSt[k], c->rxN[k]);
        ChatLogMsg("member status to new member", c->id, c->rxFrom[k], c->rxSt[k], c->rxN[k]);
    }
}
static void TickStatusReplay() {
    DWORD now = GetTickCount();
    for (int i = 0; i < g_nchans; i++) {
        SnChan* c = &g_chans[i];
        if (c->state != 2 || c->owner == g_snMe || !c->rxAt) continue;
        LONG age = (LONG)(now - c->rxAt); static const LONG at[2] = { 3000, 8000 };
        int step = -1; for (int k = 0; k < 2; k++) if (age >= at[k] && age < at[k] + 400) step = k;
        if (step < 0) continue;
        if (step == 1) c->rxAt = 0; else c->rxAt -= 400;   // fire each step once
        for (int k = 0; k < 8; k++) if (c->rxFrom[k] && c->rxN[k]) {
            ChatLogMsg("status replay from", c->id, c->rxFrom[k], c->rxSt[k], c->rxN[k]);
            ChatFireMsg(c->local, c->rxFrom[k], c->rxSt[k], c->rxN[k]);
        }
    }
}
static DWORD __fastcall ChatSend(void*, void*, const DWORD* chp, const void* data, int size) {
    unsigned long long ch = chp ? ((unsigned long long)chp[1] << 32 | chp[0]) : 0;
    ChatLogMsg("send", ch, 0, data, size);
    // beacon message 0x17 = RMT_LostConnection <member id> (EReservationMessageType, IpDrv ReservationBeacon.uc): the
    // host saw no heartbeat from that member. It used to be held back here (misread as host migration, 2026-10-21);
    // since member heartbeats arrive (whispers to id 0 -> owner, status replay) it is forwarded like any message.
    if (size >= 1 && ((const BYTE*)data)[0] == 0x17) Log("steamchat: host reports a lost connection");
    // our status is noted even when the channel is not there yet: the party host broadcasts status 1 before its party
    // channel exists, and whispered "16 00" to every member afterwards (host spinner in members' party lobby)
    if (size >= 2 && size <= (int)sizeof(g_myStatus) && ((const BYTE*)data)[0] == 0x16) { memcpy(g_myStatus, data, size); g_myStatusN = size; }
    SnChan* c = ChanFindLocal(ch); if (!c || c->state != 2) return 0;
    if (c->owner == g_snMe && size >= 1 && size <= (int)sizeof(c->st) && ((const BYTE*)data)[0] == 0x16) { memcpy(c->st, data, size); c->stn = size; }
    if (c->owner == g_snMe) { for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe) SnPkt(c->mem[i], 'C', c->id, &g_snMe, 1, data, size); }
    else SnPkt(c->owner, 'C', c->id, &g_snMe, 1, data, size);
    return 1;
}
static DWORD __fastcall ChatWhisper(void*, void*, const DWORD* chp, const DWORD* user, const void* data, int size) {
    unsigned long long ch = chp ? ((unsigned long long)chp[1] << 32 | chp[0]) : 0, to = user ? ((unsigned long long)user[1] << 32 | user[0]) : 0;
    SnChan* c = ChanFindLocal(ch);
    // a member's game session holds the host as a registrant with id 0 (2026-10-22 `sessions` dump): its heartbeats
    // and status whispers go to 0 - deliver them to the channel owner
    if (!to && c && c->owner != g_snMe) { to = c->owner; static LONG n0 = 0; if (InterlockedIncrement(&n0) <= 3) Log("steamchat: whisper to id 0 -> channel owner %llu", to); }
    if (!to || to == g_snMe) return 0;
    if (c) ch = c->id;
    if (size == 2 && ((const BYTE*)data)[0] == 0x16 && ((const BYTE*)data)[1] == 0 && (!g_myStatusN || g_myStatus[1] != 0)) {
        // no broadcast at all yet: the party host's status 1 went out before its beacon existed - ConnectedToLobby
        // in the members' form (status, empty address)
        static const BYTE kLobby[6] = { 0x16, 0x01, 0, 0, 0, 0 };
        const void* rep = g_myStatusN ? (const void*)g_myStatus : (const void*)kLobby; int rn = g_myStatusN ? g_myStatusN : 6;
        ChatLogMsg("status 0 whisper sent as our broadcast", ch, to, rep, rn);
        data = rep; size = rn;
    }
    ChatLogMsg("whisper to", ch, to, data, size);
    SnPkt(to, 'W', ch, &g_snMe, 1, data, size);
    return 1;
}
static const VtPatch kChatPatches[] = {
    { "Chat.CreateChatChannel",      0x1511fc0,  1, 0xc4ff70, (void*)ChatCreate },
    { "Chat.AddChatCreate",          0x1511fc0,  2, 0x6bc780, (void*)ChatAddCL_CREATE },
    { "Chat.ClearChatCreate",        0x1511fc0,  3, 0x64b700, (void*)ChatClearCL_CREATE },
    { "Chat.Subscribe",              0x1511fc0,  4, 0xd14fc0, (void*)ChatSubscribe },
    { "Chat.AddChatSubscribe",       0x1511fc0,  5, 0xaf6420, (void*)ChatAddCL_SUBSCRIBE },
    { "Chat.ClearChatSubscribe",     0x1511fc0,  6, 0x7d0aa0, (void*)ChatClearCL_SUBSCRIBE },
    { "Chat.Unsubscribe",            0x1511fc0,  7, 0x4d46a0, (void*)ChatUnsubscribe },
    { "Chat.AddChatUnsubscribe",     0x1511fc0,  8, 0x42c310, (void*)ChatAddCL_UNSUBSCRIBE },
    { "Chat.ClearChatUnsubscribe",   0x1511fc0,  9, 0xc3c500, (void*)ChatClearCL_UNSUBSCRIBE },
    { "Chat.SendChatMessage",        0x1511fc0, 10, 0xbd42d0, (void*)ChatSend },
    { "Chat.SendChatWhisperMessage", 0x1511fc0, 11, 0xc79ba0, (void*)ChatWhisper },
    { "Chat.AddChatSendComplete",    0x1511fc0, 12, 0x694ba0, (void*)ChatAddCL_SENDDONE },
    { "Chat.ClearChatSendComplete",  0x1511fc0, 13, 0xb73760, (void*)ChatClearCL_SENDDONE },
    { "Chat.AddChatChange",          0x1511fc0, 14, 0xc80c90, (void*)ChatAddCL_CHANGE },
    { "Chat.ClearChatChange",        0x1511fc0, 15, 0xa60760, (void*)ChatClearCL_CHANGE },
    { "Chat.AddChatMessage",         0x1511fc0, 16, 0xbad600, (void*)ChatAddCL_MESSAGE },
    { "Chat.ClearChatMessage",       0x1511fc0, 17, 0xb37890, (void*)ChatClearCL_MESSAGE },
};
const VtPatch* const g_chatPatchList = kChatPatches; const size_t g_chatPatchCount = sizeof(kChatPatches) / sizeof(kChatPatches[0]);

// PlayerInterface slot 22 GetUniquePlayerId(byte LocalUserNum, out UniqueNetId) -> the relay's Steam ID
typedef DWORD(__thiscall* GetUidFn)(void* self, DWORD num, DWORD* out);
static GetUidFn g_origGetUid = nullptr;
static DWORD __fastcall SnGetUid(void* self, void*, DWORD num, DWORD* out) {
    if (g_snMe && out && g_onlineCtx) { out[0] = (DWORD)g_snMe; out[1] = (DWORD)(g_snMe >> 32); return 1; }
    return g_origGetUid ? g_origGetUid(self, num, out) : 0;
}
// PlayerInterface slot 23 GetPlayerNickname(byte) -> FString by value (thiscall(FString* ret, byte num), returns ret):
// the name members see in the lobby lists (registrant NickName). Outside the story: ini playername (test copies) or
// the relay's Steam persona; else the original (Demonware: the game's Steam name, the same in every test copy).
typedef FStr*(__thiscall* NickFn)(void* self, FStr* ret, DWORD num);
static NickFn g_origNick = nullptr;
static FStr* __fastcall SnNickname(void* self, void*, FStr* ret, DWORD num) {
    const char* want = g_pendingPlayerName[0] ? g_pendingPlayerName : g_snPersona;
    if (!g_onlineCtx || !want[0] || !ret) return g_origNick(self, ret, num);
    wchar_t w[64]; int n = MultiByteToWideChar(CP_UTF8, 0, want, -1, w, 64); if (n <= 0) return g_origNick(self, ret, num);
    ret->Data = nullptr; ret->Num = 0; ret->Max = 0;
    void* d = GameRealloc(nullptr, n * 2); if (!d) return g_origNick(self, ret, num);
    memcpy(d, w, n * 2); ret->Data = (wchar_t*)d; ret->Num = n; ret->Max = n;
    return ret;
}
static void SnInstallUid() {
    static bool done = false; if (done) return; done = true;
    void** slot = (void**)((BYTE*)GetModuleHandleW(nullptr) + (0x168ec38 - 0x400000)) + 22;
    if (ExeVa(*slot) != 0x7bfd40) { Log("steamnet: GetUniquePlayerId slot holds %lx - not patched", ExeVa(*slot)); return; }
    g_origGetUid = (GetUidFn)*slot;
    DWORD old = 0; VirtualProtect(slot, 4, PAGE_READWRITE, &old); *slot = (void*)SnGetUid; VirtualProtect(slot, 4, old, &old);
    Log("steamnet: Player.GetUniquePlayerId patched (Steam ID)");
    void** ns = (void**)((BYTE*)GetModuleHandleW(nullptr) + (0x168ec38 - 0x400000)) + 23;
    if (ExeVa(*ns) == 0x9101b0) {
        g_origNick = (NickFn)*ns;
        VirtualProtect(ns, 4, PAGE_READWRITE, &old); *ns = (void*)SnNickname; VirtualProtect(ns, 4, old, &old);
        Log("steamnet: Player.GetPlayerNickname patched");
    }
}

// ---------------------------------------------------------------- Steam lobby: friends join a party through Steam
// The party host keeps a friends-only Steam lobby whose data "chan" is its party channel; a friend who presses "Join
// game" in Steam (GameLobbyJoinRequested -> relay "joinrequest") joins that lobby and then the party, the way the
// game joins an accepted invite (invite.inc InviteJoinChannel). Invites sent from the game are Steam lobby invites;
// with ini escautoaccept=1 (test copies, mock Steam has no overlay) an invite is accepted at once.
static unsigned long long g_invitedBy[8]; static int g_nInvitedBy = 0;   // friends who invited us (friends screen)
static unsigned long long g_steamLobby = 0, g_partyChan = 0; static bool g_lobbyCreating = false, g_joinViaLobby = false;
static bool InviteJoinChannel(unsigned long long ch);   // invite.inc
static void SnPartyChannel(unsigned long long ch) {
    g_partyChan = ch;
    if (g_steamLobby) { char c[64]; _snprintf_s(c, _TRUNCATE, "data chan %016llx", ch); SnCmd(c); }
    else if (!g_lobbyCreating) { g_lobbyCreating = true; SnCmd("create 1 8"); }
}
static void SnSteamLobbyEvent(const char* e) {
    unsigned long long a = 0, b = 0, c = 0; char chan[32] = "";
    if (sscanf_s(e, "created %llu", &a) == 1) {
        g_steamLobby = a; g_lobbyCreating = false;
        if (g_partyChan) { char cmd[64]; _snprintf_s(cmd, _TRUNCATE, "data chan %016llx", g_partyChan); SnCmd(cmd); }
    } else if (sscanf_s(e, "joinrequest %llu %llu", &a, &b) == 2) {
        Log("steamnet: Steam asks to join lobby %llu (friend %llu)", a, b);
        g_joinViaLobby = true; char cmd[64]; _snprintf_s(cmd, _TRUNCATE, "join %llu", a); SnCmd(cmd);
    } else if (sscanf_s(e, "invite %llu %llu", &a, &b) == 2) {
        Log("steamnet: %llu invited us to lobby %llu%s", a, b, g_escAutoAccept ? " (accepted: escautoaccept)" : "");
        if (g_nInvitedBy < 8) g_invitedBy[g_nInvitedBy++] = a;
        if (g_escAutoAccept) { g_joinViaLobby = true; char cmd[64]; _snprintf_s(cmd, _TRUNCATE, "join %llu", b); SnCmd(cmd); }
    } else if (sscanf_s(e, "joined %llu %llu %31s", &a, &b, chan, (unsigned)sizeof(chan)) >= 2) {
        if (b != g_snMe) g_steamLobby = 0;   // we are in someone else's lobby now
        c = _strtoui64(chan, nullptr, 16);
        if (g_joinViaLobby && c && b != g_snMe) { g_joinViaLobby = false; Log("steamnet: joining the party %016llx of %llu", c, b); InviteJoinChannel(c); }
    }
}

// ---------------------------------------------------------------- incoming
static void FriendsEvent(const char* e); static void TickFriends(); static void TickZeroRegistrant(); static void TickTeamType(const TickObjs& t); static void TickPhantomPri(const TickObjs& t); static void TeamTypeRestore();   // invite.inc
static void SnEvent(const char* e) {
    if (strncmp(e, "friend", 6)) Log("steamnet: event %s", e);
    FriendsEvent(e);
    SnSteamLobbyEvent(e);
    if (!strncmp(e, "hello ", 6)) {
        char name[64] = ""; unsigned long long me = 0;
        if (sscanf_s(e + 6, "%llu %63[^\n]", &me, name, (unsigned)sizeof(name)) >= 1) { g_snMe = me; strncpy_s(g_snPersona, name, _TRUNCATE); }
    }
}
static unsigned long long Rd64(const char* p) { unsigned long long v; memcpy(&v, p, 8); return v; }
// Travel to the match (2026-10-22): the member got the host's "travel to game" (0x0c) but the game never resolved the
// host address (the handler is native; Demonware session data). The DLL connects instead, over the relay: the host's
// relay forwards its game port ("gameport", the newest bind in 7777..7800 while hosting a TnSurvivalGame), the member's
// relay opens a local port ("connect <host> <port>") and the game opens 127.0.0.1:<port>.
static unsigned long long g_travelHost = 0; static DWORD g_travelAt = 0, g_resolvedAt = 0;
static void SnChatMsg(unsigned long long from, const char* d, int n) {
    if (n < 9) return;
    char t = d[0]; unsigned long long ch = Rd64(d + 1); SnChan* c = ChanFind(ch);
    switch (t) {
    case 'S': {   // subscribe request to the channel we own
        bool ok = c && c->owner == g_snMe && c->state == 2;
        unsigned long long reply[17]; int nr = 0;
        if (ok) { ChanAddMember(c, from); for (int i = 0; i < c->n && nr < 16; i++) reply[nr++] = c->mem[i]; }
        char b[1 + 8 + 1 + 8 * 16]; int k = 0; b[k++] = 'A'; memcpy(b + k, &ch, 8); k += 8; b[k++] = ok ? 1 : 0;
        memcpy(b + k, reply, 8 * nr); k += 8 * nr; SnSendTo(from, b, k, true);
        Log("steamchat: %llu subscribes to %016llx: %s", from, ch, ok ? "ok" : "refused");
        if (ok) { for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe && c->mem[i] != from) SnPkt(c->mem[i], 'J', ch, &from, 1, nullptr, 0); ChatFireChange(c->local, from, true); }
        // the host broadcasts its connection status (0x16, carries its address) when it creates the game channel,
        // before anyone is in it; members that never got it keep the host at BeaconConnectionStatus 0 and send no
        // heartbeats, so the host drops them with RMT_LostConnection (2026-10-22). Replay it to the new member.
        if (ok && c->stn) { SnPkt(from, 'C', ch, &g_snMe, 1, c->st, c->stn); ChatLogMsg("replay status to", ch, from, c->st, c->stn); }
        else if (ok && g_myStatusN) { SnPkt(from, 'C', ch, &g_snMe, 1, g_myStatus, g_myStatusN); ChatLogMsg("replay our status to", ch, from, g_myStatus, g_myStatusN); }
        if (ok) SendMemberStatuses(c, from);
        break; }
    case 'A': {
        if (!c || c->state != 1 || n < 10) break;
        bool ok = d[9] != 0; unsigned long long local = c->local;
        if (ok) { c->state = 2; c->n = 0; c->subAt = GetTickCount(); for (int k = 10; k + 8 <= n; k += 8) ChanAddMember(c, Rd64(d + k)); ChanAddMember(c, g_snMe); }
        else ChanRemove(ch);
        Log("steamchat: subscribed to %016llx: %s", ch, ok ? "ok" : "refused");
        ChatFireOk(CL_SUBSCRIBE, ok, local);
        if (ok && (c = ChanFind(ch)) != nullptr) { unsigned long long m[16]; int nm = c->n; memcpy(m, c->mem, 8 * nm); for (int i = 0; i < nm; i++) if (m[i] != g_snMe) ChatFireChange(local, m[i], true); }
        break; }
    case 'X':
        if (c && c->owner == g_snMe) { ChanDelMember(c, from); for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe) SnPkt(c->mem[i], 'Q', ch, &from, 1, nullptr, 0); ChatFireChange(c->local, from, false); }
        break;
    case 'J': if (c && n >= 17) { unsigned long long m = Rd64(d + 9); ChanAddMember(c, m); ChatFireChange(c->local, m, true); } break;
    case 'Q': if (c && n >= 17) { unsigned long long m = Rd64(d + 9); ChanDelMember(c, m); ChatFireChange(c->local, m, false); } break;
    case 'N': if (n >= 17) { g_announcedCh = Rd64(d + 9); Log("steamchat: %llu announces channel %016llx", from, g_announcedCh); } break;
    case 'C':
        if (c && c->state == 2 && n >= 17) {
            unsigned long long src = Rd64(d + 9);
            if (c->owner == g_snMe) for (int i = 0; i < c->n; i++) if (c->mem[i] != g_snMe && c->mem[i] != src) SnPkt(c->mem[i], 'C', ch, &src, 1, d + 17, n - 17);
            ChatLogMsg("received", ch, src, d + 17, n - 17);
            if (n - 17 == 1 && (BYTE)d[17] == 0x0c && c->owner != g_snMe) { g_travelHost = c->owner; g_travelAt = GetTickCount(); Log("steamnet: host %llu says travel to game", c->owner); }
            NoteRxStatus(c, src, d + 17, n - 17, false);
            ChatFireMsg(c->local, src, d + 17, n - 17);
        }
        break;
    case 'W': if (n >= 17) { ChatLogMsg("whisper from", ch, Rd64(d + 9), d + 17, n - 17); NoteRxStatus(c, Rd64(d + 9), d + 17, n - 17, true); ChatFireMsg(c ? c->local : ch, Rd64(d + 9), d + 17, n - 17); } break;
    }
}
static void SnPoll() {
    char buf[1500]; sockaddr_in from; int fl = sizeof(from), n;
    while ((n = recvfrom(g_sn, buf, sizeof(buf) - 1, 0, (sockaddr*)&from, &fl)) > 0) {
        fl = sizeof(from);
        if (buf[0] == 'E') { buf[n] = 0; SnEvent(buf + 1); }
        else if (buf[0] == 'M' && n >= 9) SnChatMsg(Rd64(buf + 1), buf + 9, n - 9);
    }
}

// ---------------------------------------------------------------- tick (game thread, via TickEscLogin)
static void InstallInvitePatches();   // invite.inc
static void SnInstallBandwidth();
// The local player's PRI got its UniqueId at login in the front end, before the relay told us the Steam ID: 0. The
// party then registered members with id 0 (host's Party session empty, 2026-10-21). Outside the story every local
// PRI carries the Steam ID (PRI.UniqueId +0x230).
static void SnFixLocalIds(const TickObjs& t) {
    if (!g_snMe || !g_onlineCtx) return;
    for (int i = 0; i < t.npc; i++) {
        BYTE* pc = t.pc[i]; if (!IsObjFast(pc) || !IsLocalPC(pc)) continue;
        BYTE* pri = *(BYTE**)(pc + 0x1d4); if (!IsObjFast(pri) || !Rd(pri + 0x230, 8)) continue;
        unsigned long long* id = (unsigned long long*)(pri + 0x230);
        if (*id == g_snMe) continue;
        char nm[64] = ""; ObjNameStr(pri, nm, sizeof(nm));
        Log("steamnet: %s UniqueId %llu -> Steam ID %llu", nm, *id, g_snMe);
        *id = g_snMe;
    }
}
// Demonware's account service makes every UniqueNetId (registrants, session owner) from the Steam ID string it logged
// in with (ghidra 0x45e210, thiscall(byte num, out UniqueNetId*), RET 8; also called directly, not only through the
// vtable). Without the Demonware login that string is empty -> id 0, the party registered members with id 0 (host's
// Party session empty, 2026-10-21; writing the string did not stick). Inline hook: outside the story the relay's
// Steam ID, else the original (first 7 bytes push -1 / push imm32 moved to a trampoline).
typedef void(__thiscall* AccIdFn)(void* self, DWORD num, unsigned long long* out);
static AccIdFn g_accIdOrig = nullptr;
static void __fastcall SnAccountId(void* self, void*, DWORD num, unsigned long long* out) {
    if (g_snMe && g_onlineCtx && out) { *out = g_snMe; return; }
    g_accIdOrig(self, num, out);
}
static void SnHookAccountId() {
    static bool done = false; if (done) return; done = true;
    BYTE* f = (BYTE*)GetModuleHandleW(nullptr) + (0x45e210 - 0x400000);
    static const BYTE want[3] = { 0x6a, 0xff, 0x68 };
    if (memcmp(f, want, 3)) { Log("steamnet: account id function has unexpected bytes - not hooked"); return; }
    BYTE* tr = (BYTE*)VirtualAlloc(nullptr, 32, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!tr) return;
    memcpy(tr, f, 7); tr[7] = 0xe9; LONG rel = (LONG)((f + 7) - (tr + 12)); memcpy(tr + 8, &rel, 4);
    g_accIdOrig = (AccIdFn)tr;
    DWORD old = 0; VirtualProtect(f, 7, PAGE_EXECUTE_READWRITE, &old);
    f[0] = 0xe9; rel = (LONG)((BYTE*)SnAccountId - (f + 5)); memcpy(f + 1, &rel, 4); f[5] = 0x90; f[6] = 0x90;
    VirtualProtect(f, 7, old, &old); FlushInstructionCache(GetCurrentProcess(), f, 7);
    Log("steamnet: account id function hooked (Steam ID outside the story)");
}
static void TickSteamTravel(const TickObjs& t) {
    DWORD now = GetTickCount();
    // host: our relay forwards game traffic to the port the match listens on
    static LONG sentPort = 0;
    bool hosting = false;
    // Second sign for every Escalation map (owner 2026-10-23 "all maps like Ark"): we were the game lobby host
    // (TnLobbyGame GameHost) and an ESC_ map is loaded. The class check alone missed TnSurvivalGame on ESC_Gladiator in
    // the first real 2-PC test (stale class table), the friend's packets went nowhere.
    static bool wasGameHost = false;
    for (int g = 0; g < t.ngame; g++) {
        char cn[80] = ""; if (!IsObjFast(t.game[g]) || !ClassNameOf(t.game[g], cn, sizeof(cn))) continue;
        if (!strcmp(cn, "TnSurvivalGame")) hosting = true;
        char st[80]; if (!strcmp(cn, "TnLobbyGame") && CurrentStateName(t.game[g], st, sizeof(st))) wasGameHost = !strcmp(st, "GameHost");
    }
    char map[96]; MapName(t, map, sizeof(map));
    const char* why = hosting ? "TnSurvivalGame" : "game lobby host on an ESC_ map";
    if (!hosting && wasGameHost && !_strnicmp(map, "ESC_", 4)) hosting = true;
    if (hosting && g_lastGameBind && g_lastGameBind != sentPort && g_snPort) {
        sentPort = g_lastGameBind; char c[32]; _snprintf_s(c, _TRUNCATE, "gameport %ld", sentPort); SnCmd(c);
        Log("steamnet: hosting the match on port %ld (relay forwards it; %s, map %s)", sentPort, why, map);
    }
    // member: the host started the match and the game did not connect by itself
    if (g_travelHost && (LONG)(now - g_travelAt) > 1500) {
        unsigned long long host = g_travelHost; g_travelHost = 0;
        if ((LONG)(g_resolvedAt - g_travelAt) >= 0) { Log("steamnet: the game resolved the host itself"); return; }
        // the member's relay opens this local port; copies on one PC once picked the same one (pid % 40, B and C on
        // 7822, 2026-10-23) - take the first free one from there
        int port = 7790 + (int)(GetCurrentProcessId() % 40);
        for (int i = 0; i < 40; i++) {
            int p = 7790 + (port - 7790 + i) % 40;
            SOCKET t = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP); if (t == INVALID_SOCKET) break;
            sockaddr_in sa = {}; sa.sin_family = AF_INET; sa.sin_port = htons((u_short)p); sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            int r = o_bind(t, (sockaddr*)&sa, sizeof(sa)); closesocket(t);
            if (r == 0) { port = p; break; }
        }
        char c[64]; _snprintf_s(c, _TRUNCATE, "connect %llu %d", host, port); SnCmd(c);
        char o[96]; _snprintf_s(o, _TRUNCATE, "open 127.0.0.1:%d", port);
        Log("steamnet: joining the match of %llu through the relay (%s)", host, o);
        QueueCommand(o);
    }
}
static void TickSteamChat(const TickObjs& t) {
    if (!g_escOnline) return;
    if (g_onlineCtx) { TickSteamTravel(t); TickStatusReplay(); }
    SnInstallUid();
    SnInstallBandwidth();
    InstallInvitePatches();
    SnFixLocalIds(t);
    TickFriends();
    if (g_onlineCtx) { TickZeroRegistrant(); TickTeamType(t); TickPhantomPri(t); } else TeamTypeRestore();
    SnHookAccountId();
    DWORD now = GetTickCount();
    if (g_sn == INVALID_SOCKET) {
        g_sn = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        sockaddr_in a = {}; a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); a.sin_port = 0;
        bind(g_sn, (sockaddr*)&a, sizeof(a)); u_long nb = 1; ioctlsocket(g_sn, FIONBIO, &nb);
    }
    // B48 (owner 2026-10-24: "only when the ESCALATION button is pressed, and kill it when you go back to the menu"):
    // the svc relay runs only in the Escalation / Multiplayer lobby menus and their maps. Back in the main menu, on a
    // story map or while an F10 story relay runs it is stopped and stays off, so the story relay alone owns Steam
    // networking (two relays of one Steam user: Steam handed the friend's messages to the wrong one, and the svc relay
    // killed and restarted around every F10 join broke the joins on real Steam).
    {
        char map[96]; MapName(t, map, sizeof(map));
        bool escCtx = !_strnicmp(map, "UI_Lobby", 8) || !_strnicmp(map, "ESC_", 4);
        if (escCtx && !g_snWanted && !StoryRelayLive()) { g_snWanted = true; g_snStartAt = 0; Log("steamnet: %s - svc relay on", map); }
        if (g_snWanted && (!escCtx && map[0] || StoryRelayLive())) {
            g_snWanted = false; Log("steamnet: %s - svc relay off", StoryRelayLive() ? "story relay running" : map);
            CreateThread(nullptr, 0, [](LPVOID) -> DWORD { SnStopSvc("left the Escalation menus"); return 0; }, nullptr, 0, nullptr);
        }
        if (!g_snWanted) { g_snPort = 0; return; }
    }
    if ((LONG)(now - g_snStatusAt) >= 0) { g_snStatusAt = now + (g_snPort ? 5000 : 1000); SnStatusRead(); }
    if (!g_snPort && (!g_snStartAt || now - g_snStartAt > 20000)) { g_snStartAt = now; SnStart(); }
    if (g_snPort && !g_snMe && (LONG)(now - g_snPingAt) >= 0) { g_snPingAt = now + 1000; SnCmd("ping"); }
    if (g_snPort) SnPoll();
    // completions queued by the interface calls
    ChatEvt ev[16]; int ne = g_nChatEvts; memcpy(ev, g_chatEvts, sizeof(ChatEvt) * ne); g_nChatEvts = 0;
    for (int i = 0; i < ne; i++) ChatFireOk(ev[i].kind, ev[i].ok, ev[i].ch);
    if (g_chatPendingCreate && g_snMe) {
        g_chatPendingCreate = 0;
        unsigned long long ch = (g_snMe & 0x00ffffffffffffffull) | ((unsigned long long)(0x80 | (++g_chanSeq & 0x7f)) << 56);
        SnChan* c = ChanAdd(ch);
        if (c) { c->state = 2; c->n = 0; ChanAddMember(c, g_snMe); }
        Log("steamchat: channel %016llx created", ch);
        bool gameChannel = false;
        for (int i = 0; i < g_nchans; i++) if (g_chans[i].id != ch && g_chans[i].owner == g_snMe && g_chans[i].n > 1) gameChannel = true;
        if (!gameChannel) SnPartyChannel(ch);
        for (int i = 0; i < g_nchans; i++) {   // members of our other channels (the party) learn the new one
            SnChan* o = &g_chans[i]; if (o->id == ch || o->owner != g_snMe) continue;
            for (int k = 0; k < o->n; k++) if (o->mem[k] != g_snMe) SnPkt(o->mem[k], 'N', o->id, &ch, 1, nullptr, 0);
        }
        ChatFireOk(CL_CREATE, c != nullptr, ch);
    } else if (g_chatPendingCreate && (LONG)(now - g_chatCreateAt) > 15000) {
        g_chatPendingCreate = 0; Log("steamchat: no Steam relay - channel not created"); ChatFireOk(CL_CREATE, false, 0);
    }
    for (int i = g_nchans - 1; i >= 0; i--)   // owner did not answer the subscribe
        if (g_chans[i].state == 1 && (LONG)(now - g_chans[i].asked) > 10000) { unsigned long long ch = g_chans[i].id, local = g_chans[i].local; ChanRemove(ch); Log("steamchat: subscribe to %016llx timed out", ch); ChatFireOk(CL_SUBSCRIBE, false, local); }
}

// The lobby picks the "best host" from the members' registrant data (HostMigrator: bandwidth tier higher wins, then
// NAT type, then hosting quality) and migrated the host away (3+ players lost the host, 2026-10-22). Registrants
// carry SystemInterface.GetBandwidthTier (table 0x14c0d70 slot 40 = 0xb6ab70, no arguments): 4 while we own our
// party (host or alone), 1 while we are a member of someone else's channel - the owner always stays the best host.
typedef DWORD(__thiscall* BwFn)(void* self);
static void* g_origBw = nullptr;
static DWORD __fastcall SnBandwidthTier(void* self, void*) {
    if (!g_onlineCtx) return ((BwFn)g_origBw)(self);
    for (int i = 0; i < g_nchans; i++) if (g_chans[i].owner != g_snMe && g_chans[i].state >= 1) return 1;
    return 4;
}
static void SnInstallBandwidth() {
    static bool done = false; if (done) return; done = true;
    void** slot = (void**)((BYTE*)GetModuleHandleW(nullptr) + (0x14c0d70 - 0x400000)) + 40;
    if (ExeVa(*slot) != 0xb6ab70) { Log("steamnet: GetBandwidthTier slot holds %lx - not patched", ExeVa(*slot)); return; }
    g_origBw = *slot; DWORD old = 0; VirtualProtect(slot, 4, PAGE_READWRITE, &old); *slot = (void*)SnBandwidthTier; VirtualProtect(slot, 4, old, &old);
    Log("steamnet: System.GetBandwidthTier patched (party owner = best host)");
}

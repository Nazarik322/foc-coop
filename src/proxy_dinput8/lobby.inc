// Only a confirmed Play action may publish a mission to guests.
// Ordinary solo chapter travel is never converted into a listen server.
static unsigned long long storyPlayLobby=0;
static bool WriteMission(unsigned long long lobby, int seq, int port, const char* map) {
    wchar_t dir[MAX_PATH], path[MAX_PATH], tmp[MAX_PATH];
    RelayDir(dir);
    if (_snwprintf_s(path, _TRUNCATE, L"%s\\mission.cmd", dir) < 0 ||
        _snwprintf_s(tmp, _TRUNCATE, L"%s.tmp", path) < 0) return false;
    FILE* f = nullptr;
    if (_wfopen_s(&f, tmp, L"w")) return false;
    bool ok = fprintf(f, "%llu %d %d %s\n", lobby, seq, port, map) > 0;
    if (fclose(f) || !ok || !MoveFileExW(tmp, path, MOVEFILE_REPLACE_EXISTING)) {
        DeleteFileW(tmp);
        return false;
    }
    return true;
}
static int g_lobbyRole = 0;            // 0 none, 1 host, 2 guest
static volatile LONG g_storyStarting = 0;
static volatile LONG g_storyFront = 0;
static int g_lobbyType = 1;            // 0 public, 1 friends only, 2 private (invite only)
static char g_lobbyPw[32] = "";
static int g_lobbyMax = 4;
static char g_lobbyGoDone[128] = "";   // guest: the go value already acted on
static char g_lobbyJoinId[24] = "", g_lobbyJoinHash[24] = "";
static char g_lobbyStatus[160] = "";
static volatile bool g_lobbyInMenu = true;   // not on a mission map: the lobby banner (overlay) is shown
static DWORD g_lobbyClosedAt = 0;             // when the relay of our lobby ended (the banner shows why for 20 s)
static void LobbyHash(const char* pw, char* out, size_t n) {   // FNV-1a, 8 hex digits ("-" = no password)
    if (!pw[0]) { strncpy_s(out, n, "-", _TRUNCATE); return; }
    unsigned h = 2166136261u; for (const char* c = pw; *c; c++) { h ^= (unsigned char)*c; h *= 16777619u; }
    _snprintf_s(out, n, _TRUNCATE, "%08x", h);
}
static void LobbyStopRelays() {   // the join relay of an earlier try kept port 7790 busy (2026-10-20: 13 relays)
    RelayCommand("quit"); ListRelayStop();
    for (int i = 0; i < 30; i++) { Sleep(100); ReadRelayStatus(); if (!strncmp(g_relayState, "stopped", 7) || !g_relayState[0]) break; }
    // the old status must not be read as the new lobby (a test took a lobby id from the previous session)
    wchar_t dir[MAX_PATH]; RelayDir(dir); wchar_t st[MAX_PATH]; _snwprintf_s(st, _TRUNCATE, L"%s\\relay.status", dir); DeleteFileW(st);
    g_relayState[0] = 0; g_relayLobby = 0;
}
static DWORD WINAPI LobbyCreateThread(LPVOID) {
    LobbyStopRelays();
    char hash[24]; LobbyHash(g_lobbyPw, hash, sizeof(hash));
    static const char* types[] = {"public", "friends", "private"};
    char a[200]; _snprintf_s(a, _TRUNCATE, "host 0 %d Story - %s %s", g_lobbyMax, types[g_lobbyType], hash);
    g_relayState[0] = 0; g_relayGo[0] = 0;
    if (StartRelay(a)) { g_lobbyRole = 1; strcpy_s(g_lobbyStatus, "lobby open: start the mission from the game's menu"); Log("lobby: created (%s, max %d, %s)", types[g_lobbyType], g_lobbyMax, g_lobbyPw[0] ? "password" : "no password"); }
    return 0;
}
static DWORD WINAPI LobbyJoinThread(LPVOID) {
    LobbyStopRelays();
    char a[96]; _snprintf_s(a, _TRUNCATE, "join %s %d", g_lobbyJoinId, RelayLocalPort());
    g_relayState[0] = 0; g_relayGo[0] = 0; g_lobbyGoDone[0] = 0;
    if (StartRelay(a)) { g_lobbyRole = 2; strcpy_s(g_lobbyStatus, "in the lobby: waiting for the host to start the mission"); Log("lobby: joining %s", g_lobbyJoinId); }
    return 0;
}
static void LobbyCreate() { g_hosting = 0; CreateThread(nullptr, 0, LobbyCreateThread, nullptr, 0, nullptr); }
static bool LobbyJoin(const char* id, const char* hash, const char* pw) {
    if (hash && hash[0] && strcmp(hash, "-") && strcmp(hash, "0")) {
        char h[24]; LobbyHash(pw ? pw : "", h, sizeof(h));
        if (strcmp(h, hash)) { strcpy_s(g_lobbyStatus, Tr("wrong password", u8"неверный пароль")); return false; }
    }
    strncpy_s(g_lobbyJoinId, id, _TRUNCATE);
    CreateThread(nullptr, 0, LobbyJoinThread, nullptr, 0, nullptr);
    return true;
}
// The game's disconnect goes first and the relay quits 3 s later: the close message to the host travels through the
// relay; with both at once the host only noticed the guest's leave by timeout and kept its controller (B24, 2026-10-21).
static DWORD WINAPI LobbyRelayQuitLater(LPVOID target) {
    DWORD pid = (DWORD)(ULONG_PTR)target;
    Sleep(3000);
    if (pid && StoryRelayLive() && GetProcessId(g_storyRelayProc) == pid) {
        char command[32]; sprintf_s(command, "stop %lu", pid);
        RelayCommand(command);
    }
    return 0;
}
static void LobbyLeave() {
    Log("lobby: left (role %d)", g_lobbyRole);
    storyPlayLobby=0; g_lobbyRole = 0; g_lobbyStatus[0] = 0;
    char map[96]; MapName(g_to, map, sizeof(map));
    if ((map[0] == 'L' && map[1] >= '0' && map[1] <= '9') || !_strnicmp(map, "ESC_", 4)) QueueCommand("disconnect");
    DWORD pid = g_storyRelayProc ? GetProcessId(g_storyRelayProc) : 0;
    if (pid) {
        HANDLE worker = CreateThread(nullptr, 0, LobbyRelayQuitLater, (LPVOID)(ULONG_PTR)pid, 0, nullptr);
        if (worker) CloseHandle(worker);
        else {
            char command[32]; sprintf_s(command, "stop %lu", pid);
            RelayCommand(command);
        }
    }
}

// ---------------------------------------------------------------- per tick
static const char* GuestMissionMap() {
    if (g_lobbyRole!=2 || !g_relayLobby || !StoryRelayLive()) return nullptr;
    const char* sep=strchr(g_relayGo,'|');
    return sep && sep[1]=='L' && sep[2]>='0' && sep[2]<='9' ? sep+1 : nullptr;
}
static const char* HostMissionMap() {
    if(g_lobbyRole!=1 || !storyPlayLobby || storyPlayLobby!=g_relayLobby ||
       strcmp(g_relayRole,"host") || !StoryRelayLive()) return nullptr;
    const char* sep=strchr(g_relayGo,'|');
    return sep && sep[1]=='L' && sep[2]>='0' && sep[2]<='9' ? sep+1 : nullptr;
}
static bool StoryCoopRunning() {
    return (g_lobbyRole==1 && storyPlayLobby) || (g_lobbyRole==2 && g_relayGo[0]);
}
// Travel can leave the solo GameInfo on a guest for a frame, or temporarily
// remove the host's GameInfo. Neither case transfers control of the mission.
static bool StoryRoleCurrent(const TickObjs& t) {
    return (g_lobbyRole==1 && t.ngame>0) || (g_lobbyRole==2 && !t.ngame);
}
static void TickWindowSlot();
static void TickPartyUI(const TickObjs& t);
static void TickLobby(const TickObjs& t) {
    TickWindowSlot();
    if (!g_exec) FindExec();

    char map[96]; MapName(t, map, sizeof(map));
    bool story = map[0] == 'L' && map[1] >= '0' && map[1] <= '9';
    InterlockedExchange(&g_storyFront, !_strnicmp(map,"UI_FrontEnd",11));
    g_lobbyInMenu = !story && _strnicmp(map, "ESC_", 4) != 0;
    TickPartyUI(t);
    // the lobby's relay ended (the host left - Steam would hand its lobby to a guest -, or it stopped): out of the lobby
    if (g_lobbyRole && !StoryRelayLive()) {
        ReadRelayStatus(); // read final Steam failure even on immediate process exit
        bool hostLeft = strstr(g_relayState, "host left") != nullptr;
        Log("lobby: relay gone (role %d, state '%s')", g_lobbyRole, g_relayState);
        strcpy_s(g_lobbyStatus, hostLeft ? Tr("The host closed the lobby", u8"Хост закрыл лобби") : Tr("Lobby closed", u8"Лобби закрыто"));
        // The relay can disappear while the game still ticks a replicated
        // world. Hand it back to the normal front end instead of stranding
        // the guest in an orphaned checkpoint or in the downed state.
        if (story && StoryCoopRunning()) QueueCommand("disconnect");
        storyPlayLobby=0; g_relayGo[0]=g_lobbyGoDone[0]=0;
        g_lobbyRole = 0; g_lobbyClosedAt = GetTickCount();
    }
    g_lobbyGuest = g_lobbyRole == 2;
    if (!g_lobbyRole) return;
    DWORD now = GetTickCount();
    if (g_lobbyRole == 1) {
        if (!storyPlayLobby || storyPlayLobby!=g_relayLobby) return;
        // A new lobby, listen port or map invalidates the previous acknowledgement.
        static unsigned long long lobby = 0;
        static int seq = 0, port = 0, attempts = 0;
        static char sentMap[96] = "";
        static StoryObject game;
        static int stage = 0; static DWORD stageAt = 0;
        if(lobby!=g_relayLobby || (!story && map[0])) {
            game={};stage=0;lobby=g_relayLobby;
        }
        if(!story) return;
        BYTE* g=StoryGame(t,game);
        if(!g) return;
        char gcls[80] = ""; ClassNameOf(g, gcls, sizeof(gcls));
        bool solo = strstr(gcls, "Solo") != nullptr;
        if (!gcls[0] || solo || !g_hostBoundPort) return;
        if (!lobby || strcmp(g_relayRole, "host")) return;
        if (!stage || !game.matches(g) || port != g_hostBoundPort || strcmp(sentMap, map)) {
            game=StoryObject::capture(g);
            port = g_hostBoundPort; strcpy_s(sentMap, map);
            ++seq; stage = 1; attempts = 0;
        }
        if (stage != 1) return;
        char expected[128]; sprintf_s(expected, "%d|%s", seq, sentMap);
        if (!strcmp(g_relayGo, expected)) {
            stage = 2;
            strcpy_s(g_lobbyStatus, Tr("Mission published", u8"Миссия опубликована"));
            Log("lobby: mission acknowledged %s", expected);
        } else if (!attempts || now - stageAt >= 2500) {
            if (attempts >= 5) {
                stage = 3;
                strcpy_s(g_lobbyStatus, Tr("No relay confirmation", u8"Нет ответа от ретранслятора"));
                Log("lobby: mission timeout %s", expected);
                return;
            }
            ++attempts; stageAt = now;
            bool written = WriteMission(lobby, seq, port, sentMap);
            strcpy_s(g_lobbyStatus, Tr("Publishing mission", u8"Публикация миссии"));
            Log("lobby: mission %s port %d attempt %d written %d", expected, port, attempts, written);
        }
    } else if (g_lobbyRole == 2) {
        // a guest that started a mission itself (single player, it owns a GameInfo) also goes to the host; a guest that
        // is already a client of the host stays (2026-10-21: the guest window got clicks during a test and loaded L01 solo)
        bool own = story && t.ngame > 0;
        if ((story && !own) || !g_relayGo[0] || !strcmp(g_relayGo, g_lobbyGoDone)) return;
        if (strncmp(g_relayState, "joined", 6) && strncmp(g_relayState, "connected", 9)) return;
        strncpy_s(g_lobbyGoDone, g_relayGo, _TRUNCATE);
        char name[64]; strncpy_s(name, g_relayPersona[0] ? g_relayPersona : g_playerName, _TRUNCATE);
        for (char* c = name; *c; c++) if (*c == '?' || *c == '=' || *c == ' ' || *c == '"' || *c == ',' || *c == '#' || (unsigned char)*c < 0x20) *c = '_';
        char cmd[160]; _snprintf_s(cmd, _TRUNCATE, "open 127.0.0.1:%d?Name=%s", RelayLocalPort(), name);
        strcpy_s(g_lobbyStatus, Tr("the host started the mission: joining", u8"хост запустил миссию: входим"));
        Log("lobby: host started (%s)",g_relayGo);
        QueueCommand(cmd);
    }
}

// ---------------------------------------------------------------- F10 parts
static void DrawLobbyHostPart() {
    ImGui::Spacing(); ImGui::Separator();
    ImGui::TextUnformatted(Tr("LOBBY - friends join first, then you start the mission from the game's own menu", u8"ЛОББИ - сначала заходят друзья, потом вы запускаете миссию из меню игры"));
    if (g_lobbyRole == 1) {
        ImGui::TextColored(ImVec4(0.5f, 1.f, 0.5f, 1.f), "%s", g_lobbyStatus);
        ImGui::Text(Tr("Steam: %s   players in lobby: %d", u8"Steam: %s   игроков в лобби: %d"), StateText(g_relayState), g_relayPeers + 1);
        if (UiButton(Tr("Close lobby", u8"Закрыть лобби"))) LobbyLeave();
        return;
    }
    ImGui::RadioButton(Tr("Friends only", u8"Только друзья"), &g_lobbyType, 1); ImGui::SameLine();
    ImGui::RadioButton(Tr("Public", u8"Открытое"), &g_lobbyType, 0); ImGui::SameLine();
    ImGui::RadioButton(Tr("Private (invite)", u8"Закрытое (по приглашению)"), &g_lobbyType, 2);
    ImGui::SetNextItemWidth(180); ImGui::InputText(Tr("Password (optional)", u8"Пароль (необязательно)"), g_lobbyPw, sizeof(g_lobbyPw), ImGuiInputTextFlags_Password);
    ImGui::SetNextItemWidth(180); ImGui::SliderInt(Tr("Players", u8"Игроки"), &g_lobbyMax, 2, 5);
    if (UiButton(Tr("Create lobby", u8"Создать лобби"))) { LobbyCreate(); g_menuOpen = 0; }
    ImGui::SameLine(); ImGui::TextDisabled("%s", Tr("(no map loads; the game is not restarted)", u8"(карта не загружается, игра не перезапускается)"));
}

// ---------------------------------------------------------------- test copies: keep the window in its slot
// Owner 2026-10-20: the two test windows ended on top of each other again (the game moves its window when a map loads).
// Only for E:\FoC-coop\<letter>\ copies: A at the left, B to the right of it, C/D below; checked every 2 s.
static void TickWindowSlot() {
    static int slot = -2; static DWORD last = 0;
    if (slot == -1 || !g_gameWnd || g_borderless || GetTickCount() - last < 2000) return;   // borderless: the window fills the monitor
    last = GetTickCount();
    if (slot == -2) {
        wchar_t exe[MAX_PATH]; GetModuleFileNameW(nullptr, exe, MAX_PATH);
        const wchar_t* p = wcsstr(exe, L"\\FoC-coop\\");
        slot = (p && p[10] >= L'A' && p[10] <= L'D' && p[11] == L'\\') ? p[10] - L'A' : -1;
        if (slot < 0) return;
    }
    RECT r; if (!GetWindowRect(g_gameWnd, &r)) return;
    int x = (slot % 2) * 980, y = (slot / 2) * 590;
    if (r.left != x || r.top != y) SetWindowPos(g_gameWnd, nullptr, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
}

// `pcprobe` (test command): the local controller's header words +0x00..+0x3c as object pointers and as GObjects
// indexes (also the low/high 16 bits and >>13), with the names they lead to, twice up the chain - to find the Outer.
static void PcProbeName(DWORD w, char* out, size_t n) {
    TArr* go = GObj(); out[0] = 0; char a[64];
    if (IsObjFast((BYTE*)(UINT_PTR)w) && ObjNameStr((BYTE*)(UINT_PTR)w, a, sizeof(a))) { _snprintf_s(out, n, _TRUNCATE, "ptr:%s", a); return; }
    DWORD cand[4] = {w, w & 0xffff, w >> 16, w >> 13};
    for (int c = 0; c < 4; c++) if (cand[c] > 0 && (int)cand[c] < go->Num && go->Data[cand[c]] && ObjNameStr((BYTE*)go->Data[cand[c]], a, sizeof(a))) { _snprintf_s(out, n, _TRUNCATE, "idx%d:%s", c, a); return; }
}
static void PcProbeCommand() {
    BYTE* pc = nullptr; for (int a = 0; a < g_to.npc; a++) if (IsObjFast(g_to.pc[a]) && IsLocalPC(g_to.pc[a])) pc = g_to.pc[a];
    if (!pc) { Log("pcprobe: no local controller"); return; }
    for (int off = 0; off <= 0x3c; off += 4) {
        DWORD w = *(DWORD*)(pc + off); char nm[96]; PcProbeName(w, nm, sizeof(nm));
        Log("pcprobe: +%02x %08lx %s", off, w, nm);
    }
}

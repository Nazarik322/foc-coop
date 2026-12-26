// In-game campaign panel. A host creates a private Steam lobby. A guest
// starts an invitation listener, never a search for the first available game.
static DWORD WINAPI StartStoryParty(LPVOID mode) {
    if (mode) LobbyCreateThread(nullptr); else LobbyJoinThread(nullptr);
    InterlockedExchange(&g_storyStarting,0);
    return 0;
}
static void BeginStoryParty(bool host) {
    if (g_lobbyRole || InterlockedCompareExchange(&g_storyStarting,1,0)) return;
    storyPlayLobby=0;
    g_lobbyType=2; // local types[2] is "private"
    g_lobbyMax=4; g_lobbyPw[0]=0;
    g_relayLobby=0; g_relayMemberN=0; g_relayPeers=0;
    g_relayState[0]=g_relayRole[0]=g_relayGo[0]=0;
    pendingLobby=0; pendingName[0]=inviteResult[0]=0; storyChapter=0;
    if (!host) strcpy_s(g_lobbyJoinId,"wait");
    HANDLE worker=CreateThread(nullptr,0,StartStoryParty,(LPVOID)(ULONG_PTR)host,0,nullptr);
    if (worker) CloseHandle(worker);
    else InterlockedExchange(&g_storyStarting,0);
}
static void DrawSteamEntry(ImGuiIO& io) {
    float s=io.DisplaySize.y/800.f;
    if (s<0.92f) s=0.92f;
    io.FontGlobalScale=s;
    ImGui::SetNextWindowPos(ImVec2(20*s,io.DisplaySize.y-32*s),ImGuiCond_Always,ImVec2(0,1));
    ImGui::SetNextWindowBgAlpha(.9f);
    ImGui::Begin("##storyEntry",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_AlwaysAutoResize|
                 ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoFocusOnAppearing);
    if (UiButton(pendingLobby && g_lobbyRole==2 ? Tr("Co-op / Invite",u8"Кооператив / Войти") : Tr("Co-op",u8"Кооператив"),ImVec2(225*s,42*s))) {
        g_menuOpen=1; ClipCursor(nullptr);
    }
    ImGui::TextDisabled("FoC Co-op  " FOC_VERSION);
    ImGui::End();
}
static void PreviewChapter() {
    static DWORD last=0;
    if (storyChapter==g_hostMapStory+1 || GetTickCount()-last<750) return;
    last=GetTickCount();
    wchar_t dir[MAX_PATH], file[MAX_PATH], tmp[MAX_PATH]; RelayDir(dir);
    if (_snwprintf_s(file,_TRUNCATE,L"%s\\chapter.cmd",dir)<0 ||
        _snwprintf_s(tmp,_TRUNCATE,L"%s.tmp",file)<0) return;
    FILE* f=nullptr;
    if (_wfopen_s(&f,tmp,L"w")) return;
    bool ok=fprintf(f,"%llu %d\n",g_relayLobby,g_hostMapStory+1)>0;
    if (fclose(f) || !ok || !MoveFileExW(tmp,file,MOVEFILE_REPLACE_EXISTING)) DeleteFileW(tmp);
}
static void DrawSteamParty() {
    static DWORD launchAt=0, inviteAt=0;
    static unsigned long long session=0;
    static int candidate=-1, confirmed=-1;
    if (session!=g_relayLobby || !g_lobbyRole) {
        session=g_relayLobby; candidate=confirmed=-1; launchAt=inviteAt=0;
    }
    ImGui::TextColored(ImVec4(.4f,1.f,1.f,1.f),"%s",Tr(u8"Campaign  2–4 players",u8"Кампания  2–4 игрока"));
    ImGui::SameLine();
    if (UiButton(g_langRu?"EN":"RU")) g_langRu=!g_langRu;
    ImGui::Separator();
    if (g_storyStarting) ImGui::TextUnformatted(Tr("Connecting to Steam...",u8"Подключение к Steam..."));
    else if (!g_lobbyRole) {
        if (UiButton(Tr("Create private lobby",u8"Создать закрытое лобби"),ImVec2(-1,0))) BeginStoryParty(true);
        if (UiButton(Tr("Receive Steam invite",u8"Получить приглашение Steam"),ImVec2(-1,0))) BeginStoryParty(false);
        if (g_relayState[0]) ImGui::TextWrapped("Steam: %s",StateText(g_relayState));
    } else {
        const bool host=g_lobbyRole==1;
        const DWORD now=GetTickCount();
        const bool live=StoryRelayLive() && now-storyStatusAt<4000 && !strcmp(g_relayRole,host?"host":"join");
        ImGui::TextWrapped("Steam: %s",live?StateText(g_relayState):Tr("Waiting for status...",u8"Ожидание данных..."));
        if (live && session) {
            const bool edit=host && g_storyFront && !g_relayGo[0] && (!launchAt || now-launchAt>30000);
            const float line=ImGui::GetTextLineHeightWithSpacing();
            ImGui::BeginChild("##chapters",ImVec2(line*13,line*15),true);
            ImGui::TextUnformatted(Tr("Chapters",u8"Главы"));
            for (int i=0;i<(int)_countof(kChapters);++i)
                if (ImGui::Selectable(kChapters[i].title,storyChapter==i+1) && edit) candidate=i;
            ImGui::EndChild();
            ImGui::SameLine();
            ImGui::BeginChild("##squad",ImVec2(0,line*15),true);
            ImGui::Text("%s  %d / 4",Tr("Squad",u8"Отряд"),g_relayMemberN);
            for (int i=0;i<4;i++) {
                ImGui::PushID(i);
                if (i<g_relayMemberN) ImGui::TextWrapped("%s%s",i?"":Tr("Host: ",u8"Хост: "),g_relayMembers[i]);
                else if (host && g_relayMemberN>0) {
                    if (UiButton(Tr("Invite via Steam",u8"Пригласить через Steam"),ImVec2(-1,0)) && (!inviteAt || now-inviteAt>1500)) {
                        RelayCommand("invite"); inviteAt=now;
                    }
                } else ImGui::TextDisabled(Tr("Open slot",u8"Свободное место"));
                ImGui::PopID();
            }
            if (inviteAt && now-inviteAt<10000)
                ImGui::TextWrapped("%s",Tr("If no dialog opens, check Steam Overlay.",u8"Если окно не появилось, проверьте оверлей Steam."));
            ImGui::Separator();
            if (storyChapter>0 && storyChapter<=(int)_countof(kChapters))
                ImGui::TextWrapped("%s: %s",Tr("Selected",u8"Выбрано"),kChapters[storyChapter-1].title);
            if (edit && candidate>=0) {
                ImGui::TextWrapped("%s %s?",Tr("Select",u8"Выбрать"),kChapters[candidate].title);
                if (UiButton(Tr("Confirm",u8"Подтвердить"))) {
                    confirmed=g_hostMapStory=candidate; candidate=-1;
                }
                ImGui::SameLine();
                if (UiButton(Tr("Cancel",u8"Отмена"))) candidate=-1;
            } else if (edit) {
                if (confirmed>=0) PreviewChapter();
                if (confirmed<0) ImGui::TextWrapped("%s",Tr("Choose a chapter",u8"Выберите главу"));
                else if (storyChapter!=confirmed+1) ImGui::TextWrapped("%s",Tr("Syncing chapter...",u8"Синхронизация главы..."));
                else if (g_relayPeers<1 || g_relayMemberN!=g_relayPeers+1 || g_relayMemberN>4)
                    ImGui::TextWrapped("%s",Tr("Waiting for friends",u8"Ждём подключения друзей"));
                else if (UiButton(Tr("Play",u8"Играть"),ImVec2(-1,0))) {
                    const MapEntry& m=kChapters[confirmed];
                    char cmd[256];
                    sprintf_s(cmd,"open %s?Game=TransContent.TnCampaignGame?listen?MaxPlayers=4",m.map);
                    g_hostBoundPort=0; g_captureBind=1; g_hosting=1; g_hostMax=4;
                    strncpy_s(g_hostTitle,m.title,_TRUNCATE); strcpy_s(g_hostModeName,"Story");
                    storyPlayLobby=session; launchAt=now; g_menuOpen=0; QueueCommand(cmd);
                }
            } else if (!host) ImGui::TextWrapped("%s",Tr("You will join when the host starts.",u8"Когда хост начнёт главу, вы подключитесь автоматически."));
            else if (g_storyFront) ImGui::TextUnformatted(Tr("Loading...",u8"Загрузка..."));
            ImGui::EndChild();
        } else if (live && !host) {
            if (pendingLobby) {
                ImGui::TextWrapped(Tr("Invite from %s",u8"Приглашение от %s"),pendingName);
                if (UiButton(Tr("Accept invite",u8"Принять приглашение"))) {
                    char cmd[64]; sprintf_s(cmd,"accept %llu",pendingLobby);
                    RelayCommand(cmd); pendingLobby=0;
                }
            } else ImGui::TextWrapped("%s",Tr("Wait for the host. Accept here or in Steam.",u8"Ждите приглашения от хоста. Примите его здесь или в Steam."));
        }
        if (g_storyFront && UiButton(Tr("Leave lobby",u8"Выйти из лобби"))) LobbyLeave();
    }
    if (UiButton(Tr("Back",u8"Назад"))) g_menuOpen=0;
}

// In-game campaign panel. A host creates a private Steam lobby. A guest
// starts an invitation listener, never a search for the first available game.
static DWORD WINAPI StartStoryParty(LPVOID mode) {
    if (mode) LobbyCreateThread(nullptr); else LobbyJoinThread(nullptr);
    InterlockedExchange(&g_storyStarting,0);
    return 0;
}
static void BeginStoryParty(bool host) {
    if (g_lobbyRole || InterlockedCompareExchange(&g_storyStarting,1,0)) return;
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
    if (UiButton(pendingLobby && g_lobbyRole==2 ? u8"CO-OP   /   ПРИГЛАШЕНИЕ" : "CO-OP   /   STEAM",ImVec2(225*s,42*s))) {
        g_menuOpen=1; ClipCursor(nullptr);
    }
    ImGui::TextDisabled("FoC Co-op  " FOC_VERSION);
    ImGui::End();
}
struct PartyFriend { unsigned long long id; char name[160]; };
static void DrawPartyFriends() {
    static PartyFriend friends[512], selected={};
    static int count=0;
    static DWORD readAt=0, sentAt=0;
    static unsigned long long lobby=0;
    DWORD now=GetTickCount();
    if (lobby!=g_relayLobby) {
        count=0; readAt=sentAt=0; selected.id=0; lobby=g_relayLobby;
    }
    if (!readAt || now-readAt>2000) {
        readAt=now;
        wchar_t dir[MAX_PATH], file[MAX_PATH]; RelayDir(dir);
        _snwprintf_s(file,_TRUNCATE,L"%s\\friends.txt",dir);
        FILE* f=nullptr;
        if (!_wfopen_s(&f,file,L"rb")) {
            char line[512]; count=0;
            bool present=false;
            while (count<512 && fgets(line,sizeof(line),f)) {
                line[strcspn(line,"\r\n")]=0;
                char* next=nullptr;
                unsigned long long id=_strtoui64(line,&next,10);
                if (!id || !next || *next!='|' || !next[1]) continue;
                PartyFriend& entry=friends[count++];
                entry.id=id; strncpy_s(entry.name,next+1,_TRUNCATE);
                if (id==selected.id && !strcmp(entry.name,selected.name)) present=true;
            }
            if (!present) selected.id=0;
            fclose(f);
        }
    }
    ImGui::TextUnformatted(u8"ДРУЗЬЯ STEAM");
    ImGui::BeginChild("##friends",ImVec2(0,ImGui::GetTextLineHeightWithSpacing()*5),true);
    if (!count) ImGui::TextWrapped(u8"Список пуст. Проверьте подключение к Steam.");
    for (int i=0;i<count;++i) {
        ImGui::PushID(i);
        if (ImGui::Selectable(friends[i].name,selected.id==friends[i].id)) selected=friends[i];
        ImGui::PopID();
    }
    ImGui::EndChild();
    if (selected.id) {
        ImGui::TextWrapped(u8"Выбран друг: %s",selected.name);
        if ((!sentAt || now-sentAt>3500) && UiButton(u8"Отправить приглашение Steam")) {
            char cmd[64]; sprintf_s(cmd,"send %llu",selected.id);
            RelayCommand(cmd); sentAt=now; selected.id=0; inviteResult[0]=0;
        }
    }
    if (sentAt && now-sentAt<12000)
        ImGui::TextUnformatted(!strcmp(inviteResult,"sent") ? u8"Steam принял приглашение к отправке" :
            !strcmp(inviteResult,"failed") ? u8"Steam отклонил запрос" : u8"Ожидание ответа Steam");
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
    ImGui::TextColored(ImVec4(.4f,1.f,1.f,1.f),"CO-OP    /    STEAM");
    ImGui::Separator();
    static DWORD launchAt=0;
    if (g_storyStarting) ImGui::TextUnformatted(u8"Подключение к Steam...");
    else if (!g_lobbyRole) {
        launchAt=0;
        ImGui::TextWrapped(u8"Кампания для 2–4 игроков. Каждый участник запускает свою игру и открывает CO-OP.");
        if (UiButton(u8"Создать закрытое лобби",ImVec2(-1,0))) BeginStoryParty(true);
        if (UiButton(u8"Получить приглашение Steam",ImVec2(-1,0))) BeginStoryParty(false);
        if (g_relayState[0]) ImGui::TextWrapped("Steam: %s",g_relayState);
    } else {
        bool host=g_lobbyRole==1;
        bool live=StoryRelayLive() && GetTickCount()-storyStatusAt<4000 &&
                  !strcmp(g_relayRole,host?"host":"join");
        ImGui::Text("%s     %d / 4",host?u8"ВЕДУЩИЙ":u8"ГОСТЬ",live?g_relayMemberN:0);
        if (live) for (int i=0;i<g_relayMemberN;i++) ImGui::BulletText("%s",g_relayMembers[i]);
        ImGui::TextWrapped("Steam: %s",live?g_relayState:"...");
        if (live && host && g_relayLobby) {
            if (g_relayMemberN<4) DrawPartyFriends();
            ImGui::Separator();
            if (ImGui::BeginCombo(u8"Глава",kChapters[g_hostMapStory].title)) {
                for (int i=0;i<(int)_countof(kChapters);i++)
                    if (ImGui::Selectable(kChapters[i].title,g_hostMapStory==i)) g_hostMapStory=i;
                ImGui::EndCombo();
            }
            PreviewChapter();
            if (storyChapter!=g_hostMapStory+1) ImGui::TextUnformatted(u8"Синхронизация главы...");
            else if (g_relayPeers<1 || g_relayMemberN!=g_relayPeers+1 || g_relayMemberN>4)
                ImGui::TextUnformatted(u8"Ждём подключения друзей");
            else if (launchAt && GetTickCount()-launchAt<10000) ImGui::TextUnformatted(u8"Загрузка главы...");
            else if (UiButton(u8"Начать кампанию",ImVec2(-1,0))) {
                const MapEntry& m=kChapters[g_hostMapStory];
                char cmd[256];
                sprintf_s(cmd,"open %s?Game=TransContent.TnCampaignGame?listen?MaxPlayers=4",m.map);
                g_hostBoundPort=0; g_captureBind=1; g_hosting=1; g_hostMax=4;
                strncpy_s(g_hostTitle,m.title,_TRUNCATE); strcpy_s(g_hostModeName,"Story");
                launchAt=GetTickCount(); g_menuOpen=0;
                QueueCommand(cmd); // keep this lobby's relay alive through travel
            }
        } else if (live && !host) {
            if (g_relayLobby && storyChapter>=1 && storyChapter<=(int)_countof(kChapters))
                ImGui::TextColored(ImVec4(.4f,1.f,1.f,1.f),"%s",kChapters[storyChapter-1].title);
            if (pendingLobby && !g_relayLobby) {
                ImGui::TextWrapped(u8"Приглашение от %s",pendingName);
                if (UiButton(u8"Принять приглашение")) {
                    char cmd[64]; sprintf_s(cmd,"accept %llu",pendingLobby);
                    RelayCommand(cmd); pendingLobby=0;
                }
            } else ImGui::TextWrapped(g_relayLobby ? u8"Когда ведущий начнёт главу, вы подключитесь автоматически." :
                u8"Ждите приглашения от ведущего. Его можно принять здесь или в Steam.");
        }
        if (UiButton(u8"Выйти из лобби")) LobbyLeave();
    }
    if (UiButton(u8"Назад")) g_menuOpen=0;
}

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
static int partyChoice=0, selectedLevel=-1, expectedMembers=0, failedSlots=0;
static unsigned long long launchIds[4], kickTarget;
static DWORD kickAt;
static int kickSlot;
static unsigned long long removing;
static DWORD removalAt;
// Arm only after entering the requested co-op map. Front-end movies and
// worlds can briefly reappear during streaming, so require a stable return.
static bool PartyReturned(bool playing,bool front,DWORD now) {
    static unsigned long long entered=0;
    static DWORD backAt=0;
    if(!g_lobbyRole || !g_relayLobby || entered!=g_relayLobby) { entered=0; backAt=0; }
    if(playing && g_lobbyRole && g_relayLobby) entered=g_relayLobby;
    if(!entered || !front || playing) { backAt=0; return false; }
    if(!backAt) backAt=now;
    if(now-backAt<3000) return false;
    entered=0; backAt=0;
    return true;
}
static int StoryLaunchGuestCount(){return storyPlayLobby && g_lobbyRole==1 ? expectedMembers : 0;}
static void PreviewChapter(bool force=false) {
    static DWORD last=0;
    if (!force && GetTickCount()-last<750) return;
    last=GetTickCount();
    wchar_t dir[MAX_PATH], file[MAX_PATH], tmp[MAX_PATH]; RelayDir(dir);
    if (_snwprintf_s(file,_TRUNCATE,L"%s\\chapter.cmd",dir)<0 ||
        _snwprintf_s(tmp,_TRUNCATE,L"%s.tmp",file)<0) return;
    FILE* f=nullptr;
    if (_wfopen_s(&f,tmp,L"w")) return;
    bool ok=fprintf(f,"%llu %d %d\n",g_relayLobby,partyChoice,selectedLevel)>0;
    if (fclose(f) || !ok || !MoveFileExW(tmp,file,MOVEFILE_REPLACE_EXISTING)) DeleteFileW(tmp);
}

// No screen coordinates or simulated input. The private movie method returns a
// number from a fixed command set; it cannot provide console text or map paths.
static unsigned long long partySession=0;
static DWORD partyLaunch=0, partyInvite=0;
static int PartyState(DWORD now) {
    if (!g_lobbyRole || partySession!=g_relayLobby) {
        partyChoice=0; selectedLevel=-1; kickTarget=removing=0; partyLaunch=partyInvite=0; partySession=g_relayLobby;
    }
    if (kickTarget && (kickSlot<1 || kickSlot>=g_relayMemberN || kickSlot>=4 ||
        partyIds[kickSlot]!=kickTarget || now-kickAt>=4500)) kickTarget=0;
    if (removing) {
        bool present=false;
        for(int i=1;i<g_relayMemberN && i<4;i++) if(partyIds[i]==removing) present=true;
        if(!present || now-removalAt>=4500) removing=0;
    }
    if (g_storyStarting) return 3;
    if (!g_lobbyRole && failedSlots) return 8;
    if (!g_lobbyRole) return g_relayState[0] && strncmp(g_relayState,"stopped",7) ? 4 : 0;
    if (!StoryRelayLive() || !storyStatusAt || now-storyStatusAt>=4000 || strcmp(g_relayRole,g_lobbyRole==1?"host":"join")) return 3;
    if (g_lobbyRole==2) return g_relayLobby ? 2 : 7;
    if (!g_relayLobby) return 3;
    if (partyLaunch && now-partyLaunch<30000) return 5;
    if (storyChapter!=partyChoice || (partyChoice && selectedLevel!=partyDifficulty)) PreviewChapter();
    return 1;
}
// Host and guest never use the timeout field while in the active roster.
// A positive bitset identifies missing slots. Negative values are local UI hints.
static bool PartyRoster() {
    if(g_relayMemberN<1 || g_relayMemberN>4 || g_relayPeers!=g_relayMemberN-1 || removing) return false;
    for(int i=0;i<g_relayMemberN;++i) {
        if(!partyIds[i]) return false;
        for(int j=0;j<i;++j) if(partyIds[j]==partyIds[i]) return false;
    }
    return true;
}
// Both readiness paths require the same live roster that accepted Play.
// The relay sorts guest slots, independently of UE3 controller order.
static bool PartyLaunchCurrent(int required) {
    if(g_lobbyRole!=1 || !storyPlayLobby || storyPlayLobby!=g_relayLobby || !PartyRoster() ||
       !storyStatusAt || GetTickCount()-storyStatusAt>=3000 || selfSlot!=0 || strcmp(g_relayRole,"host") ||
       required<1 || required>3 || required!=expectedMembers || required+1!=g_relayMemberN) return false;
    for(int i=0;i<=required;i++) if(partyIds[i]!=launchIds[i]) return false;
    return true;
}
// One member cannot cast a second vote by also sending a PlayerID.
static bool PartyLoaded(int epoch,int required) {
    if(!PartyLaunchCurrent(required) || epoch<=0 || !(loadedMask&1)) return false;
    for(int i=1;i<=required;i++)
        if(!(loadedMask&(1<<i)) || storyAckEpoch[i]!=epoch) return false;
    return true;
}
static bool PartyCanPlay(int state) {
    return state==1 && partySession && !g_relayGo[0] && selfSlot==0 && partyChoice>0 &&
        !kickTarget && PartyRoster() && readyMask==(1<<g_relayMemberN)-1 &&
        storyChapter==partyChoice && selectedLevel==partyDifficulty;
}
static int PartyHint(int state,DWORD now) {
    if(state==3 && (g_storyStarting || !g_lobbyRole)) return -5;
    if(state!=1 && state!=2) return failedSlots;
    if(g_relayGo[0]) return -4;
    if(state==2) return 0;
    if(partyInvite && now-partyInvite<3500) return -1;
    if(!PartyRoster()) return -2;
    if(storyChapter!=partyChoice || (partyChoice && partyDifficulty!=selectedLevel)) return -3;
    return partyChoice ? (((1<<g_relayMemberN)-1)&~readyMask&14) : 0;
}
static void PartyAction(int command,DWORD now) {
    if (!g_storyFront || !command) return;
    int state=PartyState(now);
    Log("partyui: action=%d state=%d members=%d chapter=%d",command,state,g_relayMemberN,storyChapter);
    if (state==0 || state==4 || state==8) {
        if (command==1 || command==2) failedSlots=0;
        if (command==1 || command==2) BeginStoryParty(command==1);
        return;
    }
    if (command==5 && !g_storyStarting && g_lobbyRole && state!=5) { LobbyLeave(); return; }
    if (state==7 && command==3 && pendingLobby) {
        char cmd[64]; sprintf_s(cmd,"accept %llu",pendingLobby);
        if(RelayCommand(cmd)) pendingLobby=0;
        return;
    }
    if ((state==1 || state==2) && (command==8 || command==9)) {
        RelayCommand(command==8?"metrics on":"metrics off"); return;
    }
    if (state==2 && (command==6 || command==7) && storyChapter && !g_relayGo[0]){
        if(selfSlot<=0 || selfSlot>=g_relayMemberN || selfSlot>=4 || !partyIds[selfSlot]) return;
        char ready[72];
        sprintf_s(ready,"ready %d %llu %u",command==6?1:0,partySession,storyChapterRev);
        RelayCommand(ready); return;
    }
    if (state!=1 || !partySession || g_relayGo[0]) return;
    if (command==4 && g_relayMemberN>0 && g_relayMemberN<4 && (!partyInvite || now-partyInvite>1500)) {
        if(RelayCommand("invite")) partyInvite=now;
        return;
    }
    if (command>=61 && command<=63) {
        int i=command-60;
        if (i>=g_relayMemberN || !partyIds[i])return;
        if(kickSlot==i && kickTarget==partyIds[i] && now-kickAt<4500) {
            char k[72]; sprintf_s(k,"kick %d %llu",i,kickTarget);
            if(RelayCommand(k)) { removing=kickTarget; removalAt=now; kickTarget=0; }
        } else {kickSlot=i; kickTarget=partyIds[i]; kickAt=now;}
        return;
    }
    if (command==10){partyChoice=0;selectedLevel=-1;PreviewChapter(true);return;}
    int level=-1;
    if (command>=101 && command<=173) {
        level=(command-101)/20;
        command=11+(command-101)%20;
    }
    if (command>=11 && command<=10+(int)_countof(kChapters)) {
        selectedLevel=level;
        partyChoice=command-10; g_hostMapStory=partyChoice-1; PreviewChapter(true); return;
    }
    if (command!=40+partyChoice || !PartyCanPlay(state)) return;
    expectedMembers=g_relayMemberN-1; memcpy(launchIds,partyIds,sizeof(launchIds));
    const MapEntry& m=kChapters[partyChoice-1];
    char cmd[256];
    // Single-member Play is local travel. Never publish a port for a standalone world.
    if (!expectedMembers) {
        sprintf_s(cmd,"open %s",m.map);
        storyPlayLobby=0; partyLaunch=now;
        g_hostBoundPort=0; g_captureBind=0; g_hosting=0; g_hostMax=1;
        Log("partyui: Play standalone chapter=%d difficulty=%d members=1",partyChoice,selectedLevel);
        QueueCommand(cmd);
        return;
    }
    Log("partyui: Play listen chapter=%d difficulty=%d members=%d",partyChoice,selectedLevel,expectedMembers+1);
    sprintf_s(cmd,"open %s?Game=TransContent.TnCampaignGame?listen?MaxPlayers=4",m.map);
    g_hostBoundPort=0; g_captureBind=1; g_hosting=1; g_hostMax=4;
    strncpy_s(g_hostTitle,m.title,_TRUNCATE); strcpy_s(g_hostModeName,"Story");
    storyPlayLobby=partySession; partyLaunch=now;
    QueueCommand(cmd);
}
#ifndef FOC_PARTY_TEST
// Same Build 12831 number-only ASValue ABI as ShowChapterHud. Never return an
// engine-owned FString. A nonmatching or unloaded movie must not issue actions.
static int PollPartyMovie(BYTE* movie,int state,int slot,bool report) {
    BYTE* base=(BYTE*)GetModuleHandleW(nullptr);
    if (!IsObjFast(movie) || KindOf(movie)!=K_MENU_MOVIE || !*(DWORD*)(movie+0x30) ||
        !*(DWORD*)(base+(0x1a0f728-0x400000))) return -1;
    char cn[80]={};
    ClassNameOf(movie,cn,sizeof(cn));
    if (ClassKind(cn)!=K_MENU_MOVIE) return -1;
    static wchar_t method[]=L"_global.fcSteam";
    DWORD fstr[3]={(DWORD)(UINT_PTR)method,_countof(method),_countof(method)};
    struct Number { DWORD type,unused; float value; DWORD empty[3]; };
    static_assert(sizeof(Number)==24,"ASValue layout");
    Number args[30]={}, result={};
    for (auto& x:args) x.type=2;
    args[0].value=(float)state; args[1].value=(float)g_relayMemberN;
    args[2].value=(float)storyChapter; args[3].value=pendingLobby?1.f:0.f;
    args[4].value=(float)slot;
    wchar_t name[65]={};
    if(state==7 && pendingLobby)
        MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,pendingName,-1,name,_countof(name));
    else if (slot<g_relayMemberN && (state==1 || state==2 || state==5))
        MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,g_relayMembers[slot],-1,name,_countof(name));
    for (int i=0;i<16 && name[i];i++) {
        if (i==15 && name[i]>=0xd800 && name[i]<=0xdbff) break;
        args[i+5].value=(float)name[i];
    }
    args[21].value=(float)((readyMask>>slot)&1);
    args[22].value=(float)partyPing[slot];
    args[23].value=(selfSlot>0 && selfSlot<4 && (readyMask&(1<<selfSlot)))?1.f:0.f;
    args[24].value=(float)partyMetrics;
    args[25].value=(float)((kickTarget && GetTickCount()-kickAt<4500)?kickSlot:0);
    args[26].value=(float)PartyHint(state,GetTickCount());
    args[27].value=(float)partyDifficulty;
    args[28].value=PartyCanPlay(state)?1.f:0.f;
    args[29].value=(float)((loadedMask>>slot)&1);
    DWORD arr[3]={(DWORD)(UINT_PTR)args,_countof(args),_countof(args)};
    CallThis3(base+(0x452ed0-0x400000),movie,(DWORD)(UINT_PTR)&result,(DWORD)(UINT_PTR)fstr,(DWORD)(UINT_PTR)arr);
    if (report) Log("partyui: class=%s replyType=%u",cn,result.type&255);
    if ((result.type&255)!=2 || !(result.value>=4100.f && result.value<=4273.f) || result.value!=(int)result.value) return -1;
    return (int)result.value-4100;
}
static bool CampaignMetrics(const TickObjs&,int,bool);
static void TickPartyUI(const TickObjs& t) {
    static DWORD poll=0, readAt=0, diagnostic=0;
    static int slot=0;
    static bool connected=false;
    struct Failure {StoryObject owner; DWORD handle,at; bool repeated;};
    static Failure failed[_countof(t.movies)];
    static int failures;
    // fcSteam returns input queued on the previous frame. Retain the data
    // actually shown, including each name's independently refreshed slot.
    struct Presented {
        StoryObject movie;
        DWORD handle,at;
        unsigned long long lobby,invitation,members[4],kick;
        unsigned chapterRevision;
        int state,role,count,chapter,difficulty,self,ready,stats;
        bool accepts(int cmd,int current) const {
            if(current!=state || role!=g_lobbyRole || lobby!=g_relayLobby) return false;
            if(cmd==3) return invitation && invitation==pendingLobby;
            if(cmd==8 || cmd==9) return stats==partyMetrics;
            if(cmd==4) return count==g_relayMemberN && count<4;
            if(cmd>=61 && cmd<=63) {
                int i=cmd-60;
                if(i>=count || i>=g_relayMemberN || !members[i] || members[i]!=partyIds[i]) return false;
                return kickTarget!=members[i] || kick==kickTarget;
            }
            if(cmd==6 || cmd==7 || (cmd>=41 && cmd<=53)) {
                if(chapterRevision!=storyChapterRev || chapter!=storyChapter || difficulty!=partyDifficulty) return false;
                if(cmd<=7) return self>0 && self<4 && self==selfSlot && !((ready^readyMask)&(1<<self));
                if(count!=g_relayMemberN || count<1 || count>4 || ready!=readyMask) return false;
                for(int i=0;i<count;++i) if(members[i]!=partyIds[i]) return false;
            }
            return true;
        }
    };
    static Presented shown;
    DWORD now=GetTickCount();
    if (!g_storyStarting && g_lobbyRole && now-readAt>=500) { readAt=now; ReadRelayStatus(); now=GetTickCount(); }
    bool playing=!g_storyFront && StoryCoopRunning() && StoryMapNow(t);
    if(PartyReturned(playing,!!g_storyFront,now) && !g_loadFailed) {
        Log("partyui: campaign ended, clearing completed session");
        LobbyLeave();
        g_relayGo[0]=g_relayState[0]=0;
        g_relayLobby=0; g_relayMemberN=g_relayPeers=0;
        readyMask=loadedMask=0; selfSlot=-1; failedSlots=0;
    }
    if (g_loadFailed && storyPlayLobby && g_lobbyRole==1) {
        failedSlots=0;
        for(int i=1;i<=expectedMembers && i<4;i++){
            int found=0;
            for(int j=1;j<g_relayMemberN && j<4;j++) if(partyIds[j]==launchIds[i] && (loadedMask&(1<<j)) && storyAckEpoch[j]==g_readyEpoch)found=1;
            if(!found)failedSlots|=1<<i;
        }
        if(!failedSlots)failedSlots=1;
        Log("partyui: timeout missingMask=%d",failedSlots);
        LobbyLeave(); InterlockedExchange(&g_loadFailed,0);
    }
    if (!g_storyFront) {
        static DWORD netAt=0;
        if(g_lobbyRole && now-netAt>=5000) {
            netAt=now;
            Log("partyui: game role=%d udpPoll=%ld udpReceived=%ld udpErrors=%ld players=%d loadedMask=%d wait=%ld",
              g_lobbyRole,g_recvfromCalls,g_recvfromOk,g_recvfromErr,t.npc,loadedMask,g_waitingGuest);
        }
        connected=false; failures=0;
        static DWORD sentAt=0;
        if (g_relayGo[0] && now-sentAt>1500) {
            bool guest=g_lobbyRole==2 && GuestAckReady(t);
            int seq=atoi(g_relayGo);
            if(seq>0 && (guest || g_lobbyRole==1)) {
                if(!(partyMetrics && CampaignMetrics(t,seq,guest)) && guest) {
                    char c[64];sprintf_s(c,"metrics loaded %d %d",seq,g_guestLoadedEpoch);RelayCommand(c);
                }
                sentAt=now;
            }
        }
        return;
    }
    if (now-poll<150) return;
    poll=now;
    int state=PartyState(now);
    if(connected && (state==1 || state==2 || state==5)) {
        // Prioritize a moved or newly occupied slot over an unchanged one.
        for(int i=0;i<g_relayMemberN && i<4;i++) if(shown.members[i]!=partyIds[i]) {slot=i;break;}
    }
    // Two failing movies must not keep cancelling each other's cooldown.
    // Retire a failure when that instance leaves the list or is replaced.
    for(int j=failures-1;j>=0;--j) {
        int i=0;
        while(i<t.nmovies && t.movies[i]!=failed[j].owner.object) ++i;
        if(i==t.nmovies) failed[j]=failed[--failures];
    }
    for (int i=t.nmovies-1;i>=0;i--) {
        BYTE* movie=t.movies[i];
        if(!IsObjFast(movie) || !Rd(movie+0x30,sizeof(DWORD))) continue;
        DWORD handle=*(DWORD*)(movie+0x30);
        if(!handle) continue;
        int j=0;
        while(j<failures && failed[j].owner.object!=movie) ++j;
        if(j<failures && (failed[j].handle!=handle || !failed[j].owner.matches(movie))) {
            failed[j]=failed[--failures];j=failures;
        }
        if(j<failures && (failed[j].repeated || now-failed[j].at<2000)) continue;
        StoryObject owner=StoryObject::capture(movie);
        int cmd=-1;
        __try {
            cmd=PollPartyMovie(movie,state,slot,now-diagnostic>=15000);
        } __except(EXCEPTION_EXECUTE_HANDLER) {
            bool again=j<failures;
            if(!again && failures<_countof(failed)) ++failures;
            if(j<failures) failed[j]={owner,handle,now,again};
            Log("partyui: skipped unavailable movie error=%08lx",GetExceptionCode());
            continue;
        }
        if(cmd<0 || !IsObjFast(movie) || !owner.matches(movie) || !Rd(movie+0x30,sizeof(DWORD)) ||
           handle!=*(DWORD*)(movie+0x30)) continue;
        if(j<failures) failed[j]=failed[--failures];
        bool same=connected && shown.movie.matches(movie) && shown.handle==handle && now-shown.at<2400;
        if(cmd && (!same || !shown.accepts(cmd,state))) {
            Log("partyui: ignored stale action=%d",cmd);
            cmd=0;
        }
        if(!same || shown.lobby!=g_relayLobby || shown.role!=g_lobbyRole || shown.count>g_relayMemberN ||
           (shown.state!=state && !(shown.state==1 && state==5))) memset(shown.members,0,sizeof(shown.members));
        shown.movie=owner; shown.handle=handle; shown.at=now;
        shown.lobby=g_relayLobby; shown.invitation=pendingLobby; shown.kick=kickTarget;
        shown.chapterRevision=storyChapterRev; shown.chapter=storyChapter; shown.difficulty=partyDifficulty;
        shown.state=state; shown.role=g_lobbyRole; shown.count=g_relayMemberN;
        shown.ready=readyMask; shown.self=selfSlot; shown.stats=partyMetrics;
        shown.members[slot]=slot<g_relayMemberN ? partyIds[slot] : 0;
        if (!connected) Log("partyui: Scaleform linked version=" FOC_VERSION);
        connected=true; slot=(slot+1)%4;
        PartyAction(cmd,now); return;
    }
    if (connected) Log("partyui: panel closed");
    connected=false;
    if (now-diagnostic>=15000) { diagnostic=now; Log("partyui: waiting for panel movies=%d",t.nmovies); }
}
#endif

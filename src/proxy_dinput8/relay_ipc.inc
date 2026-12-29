// The relay replaces a complete status file. Keep the last good view until
// its own timestamp expires. A partial read must never splice two rosters.
static bool RelayFile(HANDLE file, DWORD limit, DWORD& size) {
    BY_HANDLE_FILE_INFORMATION info;
    if(GetFileType(file)!=FILE_TYPE_DISK || !GetFileInformationByHandle(file,&info) ||
       (info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)) ||
       info.nNumberOfLinks!=1 || info.nFileSizeHigh || info.nFileSizeLow>limit) return false;
    size=info.nFileSizeLow;
    return true;
}

template<typename T>
static bool RelayNumber(const char* p,T& value,unsigned long long limit,bool unknown=false) {
    if(!p || !*p) return false;
    if(unknown && !strcmp(p,"-1")) {value=(T)-1;return true;}
    unsigned long long number=0;
    for(;*p;++p) {
        unsigned digit=(unsigned)(*p-'0');
        if(digit>9 || digit>limit || number>(limit-digit)/10) return false;
        number=number*10+digit;
    }
    value=(T)number;
    return true;
}

struct RelayFields {
    char *keys[64], *values[64], *members[4];
    int count, slots;
    const char* get(const char* key) const {
        for(int i=0;i<count;++i) if(!strcmp(keys[i],key)) return values[i];
        return nullptr;
    }
    bool parse(char* text) {
        while(*text) {
            char* end=strchr(text,'\n');
            if(!end || end-text>511) return false;
            *end=0;
            if(end>text && end[-1]=='\r') end[-1]=0;
            char* eq=strchr(text,'=');
            if(!eq || eq==text || strchr(text,'\r')) return false;
            *eq++=0;
            if(!strcmp(text,"member")) {
                if(slots==4) return false;
                members[slots++]=eq;
            } else if(strcmp(text,"peer")) {
                if(count==_countof(keys) || get(text)) return false;
                keys[count]=text; values[count++]=eq;
            }
            text=end+1;
        }
        return true;
    }
    template<size_t N>
    bool copy(const char* key,char (&dst)[N],bool optional=false) const {
        const char* p=get(key);
        if(!p) return optional;
        if(strlen(p)>=N) return false;
        strcpy_s(dst,p);
        return true;
    }
};

struct RelayView {
    char role[16],state[160],go[128],persona[64],names[8][64],pending[128],invite[32];
    unsigned long long host,lobby,ids[8],invitation;
    DWORD written;
    unsigned revision;
    int peers,count,chapter,difficulty=-1,ready,loaded,self=-1,metrics,ping[4]={-1,-1,-1,-1},ack[4];

    bool parse(char* text,DWORD owner) {
        RelayFields f={};
        DWORD pid;
        unsigned long long me;
        if(!owner || !f.parse(text) || !RelayNumber(f.get("pid"),pid,0xffffffffu) || pid!=owner ||
           !RelayNumber(f.get("writtenAt"),written,0xffffffffu) || GetTickCount()-written>=10000 ||
           !f.copy("role",role) || (strcmp(role,"host") && strcmp(role,"join")) ||
           !f.copy("state",state) || !state[0] || !f.copy("go",go) || !f.copy("persona",persona,true) ||
           !f.copy("pendingName",pending) || !f.copy("inviteResult",invite) ||
           !RelayNumber(f.get("me"),me,~0ull) || !RelayNumber(f.get("host"),host,~0ull) ||
           !RelayNumber(f.get("lobby"),lobby,~0ull) || !RelayNumber(f.get("pendingLobby"),invitation,~0ull) ||
           !RelayNumber(f.get("peers"),peers,8) || !RelayNumber(f.get("chapter"),chapter,13) ||
           !RelayNumber(f.get("difficulty"),difficulty,3,true) || !f.get("localGameDrops")) return false;
        if(go[0]) {
            const char* sep=strchr(go,'|');
            if(!sep || sep==go || sep-go>9 || go[0]=='0' || !sep[1] ||
               strspn(go,"0123456789")!=(size_t)(sep-go)) return false;
        }
        count=f.slots;
        // A listener or terminal state has no roster. An active snapshot
        // includes all the following fields even if Steam is between rosters.
        if(!count && !f.get("readyMask") && !f.get("loadedMask"))
            return !lobby || !strncmp(state,"stopped",7);
        const int valid=(1<<count)-1;
        if(!RelayNumber(f.get("readyMask"),ready,valid) || !RelayNumber(f.get("loadedMask"),loaded,valid) ||
           !RelayNumber(f.get("selfSlot"),self,3,true) || !RelayNumber(f.get("metrics"),metrics,1) ||
           !RelayNumber(f.get("chapterRev"),revision,0xffffffffu)) return false;
        for(int i=0;i<4;i++) {
            char key[16];
            sprintf_s(key,"ping%d",i);
            if(!RelayNumber(f.get(key),ping[i],0x7fffffff,true)) return false;
            sprintf_s(key,"ackEpoch%d",i);
            if(f.get(key) && (!i || !(loaded&(1<<i)) || !RelayNumber(f.get(key),ack[i],0x7fffffff))) return false;
            if(i && (loaded&(1<<i)) && !f.get(key)) return false;
        }
        for(int i=0;i<count;++i) {
            char* name=strchr(f.members[i],' ');
            if(!name || !name[1] || strlen(name+1)>=sizeof(names[i])) return false;
            *name++=0;
            if(!RelayNumber(f.members[i],ids[i],~0ull) || !ids[i]) return false;
            for(int j=0;j<i;++j) if(ids[i]==ids[j]) return false;
            strcpy_s(names[i],name);
        }
        // Slot numbers, readiness, latency and ACKs all use the same order.
        if(!count) return self==-1;
        return lobby && ids[0]==host && self>=0 && self<count && ids[self]==me &&
               ((self==0)==!strcmp(role,"host"));
    }

    void publish() const {
        strcpy_s(g_relayRole,role); strcpy_s(g_relayState,state); strcpy_s(g_relayGo,go);
        strcpy_s(g_relayPersona,persona); strcpy_s(pendingName,pending); strcpy_s(inviteResult,invite);
        g_relayLobby=lobby; g_relayHost=host; g_relayPeers=peers; pendingLobby=invitation;
        storyChapter=chapter; storyChapterRev=revision; partyDifficulty=difficulty;
        readyMask=ready; loadedMask=loaded; selfSlot=self; partyMetrics=metrics;
        memcpy(partyIds,ids,sizeof(ids)); memcpy(g_relayMembers,names,sizeof(names));
        memcpy(partyPing,ping,sizeof(ping)); memcpy(storyAckEpoch,ack,sizeof(ack));
        g_relayMemberN=count; storyStatusAt=written;
    }
};

static void ReadRelayStatus() {
    wchar_t dir[MAX_PATH],path[MAX_PATH]; RelayDir(dir);
    if(!g_storyRelayProc || _snwprintf_s(path,_TRUNCATE,L"%s\\relay.status",dir)<0) return;
    DWORD writer=GetProcessId(g_storyRelayProc);
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                            nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
    if(file==INVALID_HANDLE_VALUE) return;
    char text[8193];
    DWORD bytes=0,size=0;
    bool ok=RelayFile(file,sizeof(text)-1,size) && size && ReadFile(file,text,size,&bytes,nullptr) && bytes==size;
    CloseHandle(file);
    if(!ok || memchr(text,0,size)) return;
    text[size]=0;
    RelayView view={};
    if(view.parse(text,writer) && g_storyRelayProc && writer==GetProcessId(g_storyRelayProc)) view.publish();
}

// Each command is one append. During the write the relay cannot claim the
// file by rename. The next writer either joins this batch or opens a new one.
static bool RelayCommand(const char* c) {
    if(!c || !*c || strlen(c)>159) return false;
    for(const char* p=c;*p;++p) if(*p<' ' || *p>'~') return false;
    wchar_t dir[MAX_PATH],path[MAX_PATH]; RelayDir(dir);
    if(_snwprintf_s(path,_TRUNCATE,L"%s\\relay.cmd",dir)<0) return false;
    char line[162];
    DWORD bytes=(DWORD)sprintf_s(line,"\n%s\n",c),written=0,size=0;
    static SRWLOCK writers=SRWLOCK_INIT;
    AcquireSRWLockExclusive(&writers);
    HANDLE file=INVALID_HANDLE_VALUE,claim=nullptr;
    for(int attempt=0;attempt<3;++attempt) {
        file=CreateFileW(path,FILE_APPEND_DATA|FILE_READ_ATTRIBUTES,FILE_SHARE_READ|FILE_SHARE_WRITE,
                         nullptr,OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        if(file!=INVALID_HANDLE_VALUE || claim || attempt==2) break;
        DWORD reason=GetLastError();
        if(reason!=ERROR_SHARING_VIOLATION && reason!=ERROR_DELETE_PENDING) break;
        // A successful open already protects the batch from rename. Only a
        // collision with the relay needs to wait for its current claim.
        DWORD pid=g_storyRelayProc ? GetProcessId(g_storyRelayProc) : 0;
        if(pid) {
            wchar_t name[64];
            swprintf_s(name,L"Local\\FoCCoop-RelayCmd-%lu",pid);
            claim=OpenMutexW(SYNCHRONIZE|MUTEX_MODIFY_STATE,FALSE,name);
        }
        if(!claim) { SwitchToThread(); continue; }
        DWORD result=WaitForSingleObject(claim,16);
        if(result!=WAIT_OBJECT_0 && result!=WAIT_ABANDONED) {
            CloseHandle(claim);
            claim=nullptr;
            break;
        }
    }
    if(claim) { ReleaseMutex(claim); CloseHandle(claim); }
    bool ok=false;
    if(file!=INVALID_HANDLE_VALUE) {
        ok=RelayFile(file,4096-bytes,size) && WriteFile(file,line,bytes,&written,nullptr) && written==bytes;
        CloseHandle(file);
    }
    ReleaseSRWLockExclusive(&writers);
    if(!ok) Log("partyui: command write failed");
    return ok;
}

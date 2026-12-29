// Co-op sync channel (host -> guest). Included from dinput8.cpp after gametick.inc.
//
// Kismet runs only on the host, so everything it drives is host-local: the current objective, objective markers,
// chapter title, cutscenes, streaming. The host's DLL sends a small state snapshot to every guest four times a second
// and the guest's DLL applies it with memory writes. Transport: the game's own UDP socket. Snapshot datagrams start with
// the magic "FOCS1\n" and are taken out in recvfrom before the game sees them, so the channel works wherever the game
// connection works (LAN, VPN, the Steam relay). A snapshot holds the full state (no deltas), so a lost one is harmless.
//
// Snapshot: lines "key=value". v1 keys: seq, map, obj (host TnObjectiveManager.CurrentObjective, -1 = none).

static const char kSyncMagic[] = "FOCS1\n";
static CRITICAL_SECTION g_syncCs;
static SOCKET g_syncSock = INVALID_SOCKET;   // the game's UDP socket (last one used by sendto)
struct SyncPeer { sockaddr_in addr; DWORD seen; };
static SyncPeer g_syncPeers[8]; static int g_syncNPeers = 0;
static DWORD g_syncRxAt;
static char g_syncRx[1200]; static volatile LONG g_syncRxSeq = 0;   // last snapshot received (guest)
static volatile LONG g_syncTx = 0, g_syncRxCount = 0;
// Network thread writes under g_syncCs. A ready report is scoped to one
// controller and one load of one map, including reloads of the same chapter.
struct GuestReady { int pid, epoch; DWORD at; char map[96]; };
static GuestReady g_ready[8];
static int g_readyEpoch, g_releaseEpoch;
static bool MoviePlaying();
static DWORD g_guestLoadedAt;
static int g_guestLoadedEpoch;
static volatile LONG g_syncGeneration;
static LONG g_loadedGeneration;
static bool StoryGuestLoaded() {
    return g_loadedGeneration==g_syncGeneration && g_guestLoadedAt && GetTickCount()-g_guestLoadedAt<2000 && !MoviePlaying();
}
static bool RecordReady(const char* buf, int len) {
    if (len <= 6 || len >= 144 || memchr(buf,0,len)) return false; // consume legacy anonymous ready packets without counting them
    char text[144], extra;
    memcpy(text,buf,len); text[len]=0;
    GuestReady r={};
    if (sscanf_s(text+6,"%d %d %95s %c",&r.pid,&r.epoch,r.map,(unsigned)sizeof(r.map),&extra,1u)!=3 ||
        r.pid<0 || r.epoch<=0 || r.map[0]!='L' || r.map[1]<'0' || r.map[1]>'9') return false;
    r.at=GetTickCount();
    EnterCriticalSection(&g_syncCs);
    int slot=0;
    for (int i=0;i<8;i++) {
        if (g_ready[i].epoch==r.epoch && g_ready[i].pid==r.pid) { slot=i; break; }
        if (g_ready[slot].epoch && (!g_ready[i].epoch || r.at-g_ready[i].at>r.at-g_ready[slot].at)) slot=i;
    }
    g_ready[slot]=r;
    LeaveCriticalSection(&g_syncCs);
    return true;
}
static void TexSyncQueue(const char* buf, int len);   // gfxsync.inc
static void KMirrorQueue(const char* buf, int len);   // kmirror.inc
// host: where the guest sees its own pawn (FOCP1 datagram, 4 per second): owner 2026-10-20, the guest's pawn on the
// server and on the guest drifted 40000 uu apart after a scene the guest played only locally.
// Only use a fresh position associated with a specific player.
struct GuestPos { int pid; float p[3]; char st[48]; int cine; DWORD at; };
static GuestPos g_gp[8]; static CRITICAL_SECTION g_gpCs; static bool g_gpCsInit = false;
static int PriPlayerId(BYTE* pc);   // scene.inc

static void SyncInit() { InitializeCriticalSection(&g_syncCs); InitializeCriticalSection(&g_gpCs); g_gpCsInit = true; }

// sendto hook: remember the game's socket
static void SyncClosed(SOCKET s) {
    if (!g_gpCsInit) return;
    EnterCriticalSection(&g_syncCs);
    if (s==g_syncSock) {
        g_syncSock=INVALID_SOCKET; g_syncNPeers=0; g_syncRx[0]=0;
        g_syncRxAt=0; g_syncRxSeq=0;
        InterlockedIncrement(&g_syncGeneration);
        memset(g_ready,0,sizeof(g_ready));
        EnterCriticalSection(&g_gpCs);
        memset(g_gp,0,sizeof(g_gp));
        LeaveCriticalSection(&g_gpCs);
    }
    LeaveCriticalSection(&g_syncCs);
}
static void SyncNoteOut(SOCKET s) {
    if (!g_syncOn || !g_gpCsInit || s==g_syncSock) return;
    EnterCriticalSection(&g_syncCs);
    if (g_syncSock==INVALID_SOCKET) g_syncSock=s;
    LeaveCriticalSection(&g_syncCs);
}

// recvfrom hook: true = our snapshot (consumed, the game must not see it). Other datagrams register their sender as a
// peer (on the host these are the guests).
// Caller holds g_syncCs. A valid control message can keep an already
// registered relay endpoint alive while gameplay traffic is paused. Never
// create a route from a control message.
static SyncPeer* SyncExisting(const sockaddr* from) {
    if (!from || from->sa_family!=AF_INET) return nullptr;
    const sockaddr_in& src=*(const sockaddr_in*)from;
    for (int i=0;i<g_syncNPeers;++i) {
        SyncPeer& peer=g_syncPeers[i];
        if (peer.addr.sin_addr.s_addr==src.sin_addr.s_addr && peer.addr.sin_port==src.sin_port) return &peer;
    }
    return nullptr;
}
static bool SyncFilterIn(SOCKET sock, const char* buf, int len, const sockaddr* from) {
    if (!g_syncOn || !g_gpCsInit) return false;
    if (sock!=g_syncSock) return false;
    if (len >= 6 && !memcmp(buf, "FOCR1\n", 6)) {
        EnterCriticalSection(&g_syncCs);
        SyncPeer* peer=SyncExisting(from);
        if (peer && sock==g_syncSock && RecordReady(buf,len)) peer->seen=GetTickCount();
        LeaveCriticalSection(&g_syncCs);
        return true;
    }
    if (len >= 6 && !memcmp(buf, "FOCT1\n", 6)) { TexSyncQueue(buf, len); return true; }   // host -> guest: forced texture names (gfxsync.inc)
    if (len >= 6 && !memcmp(buf, "FOCK1\n", 6)) { KMirrorQueue(buf, len); return true; }   // host -> guest: Kismet op to run (kmirror.inc)
    if (len >= 6 && !memcmp(buf, "FOCP1\n", 6)) {
        if (len>=200 || memchr(buf,0,len)) return true;
        char extra;   // guest -> host: its own pawn position
        char tmp[200]; memcpy(tmp, buf, len); tmp[len] = 0; float x=0, y=0, z=0; char st[48] = ""; int c = 0, pid = -1;
        int got = sscanf_s(tmp + 6, "%f %f %f %47s %d %d %c", &x, &y, &z, st, (unsigned)sizeof(st), &c, &pid, &extra, 1u);
        float position[3]={x,y,z};
        if (got==6 && pid>=0 && g_gpCsInit && Movement::Valid(position) && (c==0 || c==1)) {
            EnterCriticalSection(&g_syncCs);
            SyncPeer* peer=SyncExisting(from);
            if (!peer || sock!=g_syncSock) { LeaveCriticalSection(&g_syncCs); return true; }
            DWORD tick=peer->seen=GetTickCount();
            EnterCriticalSection(&g_gpCs);
            int k=0;
            for (int i=0;i<8;i++) {
                if (g_gp[i].at && g_gp[i].pid==pid) { k=i; break; }
                if (g_gp[k].at && (!g_gp[i].at || tick-g_gp[i].at>tick-g_gp[k].at)) k=i;
            }
            GuestPos& e=g_gp[k];
            e.pid=pid; memcpy(e.p,position,sizeof(position)); strncpy_s(e.st,st,_TRUNCATE);
            e.cine=c; e.at=tick;
            LeaveCriticalSection(&g_gpCs);
            LeaveCriticalSection(&g_syncCs);
        }
        return true;
    }
    if (len >= (int)sizeof(kSyncMagic) - 1 && !memcmp(buf, kSyncMagic, sizeof(kSyncMagic) - 1)) {
        if (len>=sizeof(g_syncRx) || len<12 || buf[len-1]!='\n' || memchr(buf,0,len) || memcmp(buf+6,"seq=",4)) return true;
        unsigned seq=0; int i=10;
        while(i<len && buf[i]>='0' && buf[i]<='9'){
            if(seq>214748364u) return true;
            seq=10*seq+unsigned(buf[i++]-'0');
        }
        if(!seq || seq>2147483647u || i>=len || buf[i]!='\n') return true;
        DWORD now=GetTickCount();
        EnterCriticalSection(&g_syncCs);
        if (sock==g_syncSock && (seq>(unsigned)g_syncRxSeq || now-g_syncRxAt>=10000)) {
            SyncPeer* peer=SyncExisting(from);
            if (peer) peer->seen=now;
            memcpy(g_syncRx,buf,len); g_syncRx[len]=0; g_syncRxAt=now; g_syncRxSeq=seq;
        }
        LeaveCriticalSection(&g_syncCs);
        InterlockedIncrement(&g_syncRxCount);
        return true;
    }
    if (from && from->sa_family == AF_INET) {
        const sockaddr_in* in = (const sockaddr_in*)from;
        EnterCriticalSection(&g_syncCs);
        int i = 0;
        for (; i < g_syncNPeers; i++) if (g_syncPeers[i].addr.sin_addr.s_addr == in->sin_addr.s_addr && g_syncPeers[i].addr.sin_port == in->sin_port) break;
        DWORD now=GetTickCount();
        if (i==g_syncNPeers) {
            for(int j=0;j<g_syncNPeers;j++) if(now-g_syncPeers[j].seen>=10000){i=j;break;}
            if (i==g_syncNPeers && i<8) ++g_syncNPeers;
            if (i<8) g_syncPeers[i].addr=*in;
        }
        if (i<8) g_syncPeers[i].seen=now;
        LeaveCriticalSection(&g_syncCs);
    }
    return false;
}

// ---------------------------------------------------------------- engine strings (FString) through the game allocator
// GMalloc (ghidra global 0x19117b8), vtable slot 3 = Realloc(ptr, size, alignment) (thiscall; called as fastcall with
// a dummy edx). Strings the game later frees or reassigns must come from this allocator.
typedef void* (__fastcall* PFN_GRealloc)(void* self, void* edx, void* p, DWORD size, DWORD align);
static void* GameRealloc(void* p, DWORD size) {
    void* gm = *(void**)((BYTE*)GetModuleHandleW(nullptr) + (0x19117b8 - 0x400000));
    if (!gm || !Rd(gm, 4)) return nullptr;
    PFN_GRealloc fn = (PFN_GRealloc)(*(void***)gm)[3];
    return fn(gm, nullptr, p, size, 8);
}
static bool SetFStr(BYTE* at, const wchar_t* s) {
    FStr* f = (FStr*)at;
    int n = s && *s ? (int)wcslen(s) + 1 : 0;
    if (n == 0) { f->Num = 0; return true; }
    if (!f->Data || f->Max < n) {
        void* d = GameRealloc(f->Data, n * 2);
        if (!d) return false;
        f->Data = (wchar_t*)d; f->Max = n;
    }
    memcpy(f->Data, s, n * 2); f->Num = n;
    return true;
}

// ---------------------------------------------------------------- objectives
// TnWorldInfo +0x5d0 _ObjectiveManager (TnObjectiveManager): +0x3c CurrentObjective, +0x40 LastCompletedObjective,
// +0x44 LastObjective, +0x48 ObjectiveBank (TArray<FString>), +0x54 DeferredAddObjective, +0x60 DeferredCompleteObjective.
// The HUD calls Manager.Update every frame, which shows DeferredAddObjective as NEW OBJECTIVE and clears it.
static BYTE* ObjectiveManager(const TickObjs& t) {
    for (int i = 0; i < t.nworld; i++) {
        BYTE* w = t.world[i];
        if (!Rd(w + 0x5d0, 4)) continue;
        BYTE* m = *(BYTE**)(w + 0x5d0);
        if (!IsObjFast(m) || !Rd(m + 0x70, 4)) continue;
        TArr* bank = (TArr*)(m + 0x48);
        if (bank->Num>0 && bank->Num<200 && bank->Num<=bank->Max &&
            bank->Data && Rd(bank->Data,bank->Num*sizeof(FStr))) return m;
    }
    return nullptr;
}
static const wchar_t* BankStr(BYTE* m, int i) {
    TArr* bank = (TArr*)(m + 0x48);
    if (i < 0 || i >= bank->Num) return nullptr;
    FStr* f = (FStr*)((BYTE*)bank->Data + i * 12);
    if(f->Num<=0 || f->Num>f->Max || f->Num>8192 || !f->Data ||
       !Rd(f->Data,f->Num*sizeof(wchar_t)) || f->Data[f->Num-1]!=0) return nullptr;
    return f->Data;
}
// the guest-side copy of TnObjectiveManager.ClientSetCurrentObjective
static void ApplyObjective(BYTE* m, int cur) {
    int* curObj = (int*)(m + 0x3c); int* lastDone = (int*)(m + 0x40); int* last = (int*)(m + 0x44);
    if (*curObj == cur) return;
    TArr* bank = (TArr*)(m + 0x48);
    if (cur >= bank->Num) return;
    const wchar_t* add = cur >= 0 ? BankStr(m, cur) : nullptr;
    const wchar_t* prev = *last >= 0 ? BankStr(m, *last) : nullptr;
    // The objective index can arrive before localization has streamed in.
    // Leave the previous objective active so the next snapshot can retry it.
    if (cur>=0 && (!add || !*add)) return;
    if (!SetFStr(m+0x54,add)) return;
    if (prev && (!add || wcscmp(prev, add)!=0)) SetFStr(m+0x60,prev);
    *lastDone = cur >= 0 ? cur - 1 : *last;
    *last = cur; *curObj = cur;
    char a8[200] = ""; if (add) WideCharToMultiByte(CP_UTF8, 0, add, -1, a8, sizeof(a8), nullptr, nullptr);
    Log("sync: objective -> %d '%s'", cur, a8);
}

// ---------------------------------------------------------------- objective markers
// TnObjectiveManager +0x28 LocalObjectiveMarkers: TArray<ObjectiveMarkerData>, 0x1c bytes each: +0 Description
// (FString), +0xc MarkerBase (Actor), +0x10 MarkerId, +0x14 MarkerTypeClass, +0x18 MarkerType (an instance of that
// class; the HUD only calls its functions). Host sends "mk=<base actor>,<type class>,<id>" per marker; level actors
// can share a label across streamed packages. Only replace rows we emitted.
static BYTE* FindObjByLabel(const char* label, bool unique=false) {
    TArr* go = GObj();
    BYTE* match=nullptr;
    const TArr* names=(TArr*)((BYTE*)GetModuleHandleW(nullptr)+kGNamesRva);
    char stem[96];strncpy_s(stem,label,_TRUNCATE);
    unsigned number=0;
    char* suffix=strrchr(stem,'_');
    if(suffix && suffix[1]) {
        char* end=nullptr;
        unsigned long parsed=strtoul(suffix+1,&end,10);
        if (!*end && parsed<16383) {number=parsed+1;*suffix=0;}
    }
    for (int i = 0; i < go->Num; i++) {
        BYTE* o=(BYTE*)go->Data[i];
        if (!o) continue;
        if (!NameCandidate(names,o,stem,0,number) &&
            (!number || !NameCandidate(names,o,label,0))) continue;
        char l[96]; ObjLabel(o, l, sizeof(l));
        if (strcmp(l, label)) continue;
        if (!unique) return o;
        if (!IsObjFast(o)) continue;
        if (match) return nullptr;
        match=o;
    }
    return match;
}
static BYTE* FindInstanceOfClass(const char* cls, BYTE** clsObj) {
    unsigned cid = ClassIdByName(cls);
    *clsObj = cid ? g_classObjById[cid] : nullptr;
    if (!cid) return nullptr;
    TArr* go = GObj(); BYTE* def = nullptr;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        if (*(unsigned*)(o + 4) & 0x3fff) return o;   // a live instance
        def = o;                                        // Default__ object
    }
    return def;
}
// Replicate progress, never replay a pickup, camera input, switch or checkpoint.
struct StoryActivity {
    int revision, counts[5];
    DWORD focusAt, shieldAt;
    bool scriptedShield(DWORD now) const {return shieldAt && now-shieldAt<8000;}
    bool focused(DWORD now) const {return focusAt && now-focusAt<4000;}
    void note(const char* cls) {
        if (!strcmp(cls,"SeqAct_TnObjectiveMarker") || !strcmp(cls,"SeqAct_TnSetCurrentObjective")) {
            if (revision<10000000) ++revision;
        }
        if (!strcmp(cls,"SeqAct_SetWeaponAmmo") || !strcmp(cls,"TnSeqAct_TogglePlayerActions"))
            Log("activity: script=%s rev=%d",cls,revision);
        if (!strcmp(cls,"SeqAct_TogglePseudoGodMode")) {
            shieldAt=GetTickCount();
            Log("activity: scripted low-health guard armed");
        }
        if (!strcmp(cls,"TnSeqAct_LookInversionTutorial")) focusAt=GetTickCount();
        const char* names[]={"SeqEvent_LOS","SeqEvent_PickupStatusChange","TnSeqEvent_Interact",
            "SeqEvent_Touch","SeqAct_SetActiveCheckpoint"};
        for (int i=0;i<5;i++) if (!strcmp(cls,names[i])) {
            if (i<3) focusAt=GetTickCount();
            if (counts[i]<1000000) ++counts[i];
            if (revision<10000000) ++revision;
            Log("activity: rev=%d %s total=%d",revision,cls,counts[i]);
        }
    }
};
static StoryActivity storyActivity;
static bool NewStorySnapshot(int epoch,int sequence,DWORD now,LONG generation=0) {
    static LONG connection=0;
    static int current=0,previous=0;
    static DWORD stamp=0;
    if(epoch<=0 || sequence<=0) return false;
    if(connection==generation && current && now-stamp<10000 && (epoch<current || (epoch==current && sequence<=previous))) return false;
    connection=generation; current=epoch; previous=sequence; stamp=now; return true;
}
// A streamed instance may have a different numeric suffix on the guest.
// Only stationary map objects with an unambiguous spatial match qualify.
// Never guess a dynamic pawn, a moving vehicle, a different class or origin.
static bool MarkerLandmark(const char* cls) {
    return !strcmp(cls,"Trigger") || !strcmp(cls,"TargetPoint") || !strcmp(cls,"Note") ||
        !strcmp(cls,"StaticMeshActor") || strstr(cls,"PickupFactory") ||
        strstr(cls,"ObjectivePoint") || strstr(cls,"InteractPoint");
}
static BYTE* MarkerActor(const char* label,const char* cls,int x,int y,int z,int& ambiguous) {
    if(!cls[0]) return FindObjByLabel(label,true);
    if(!MarkerLandmark(cls) || (!x && !y && !z)) return nullptr;
    float target[3]={(float)x,(float)y,(float)z};
    if(!Movement::Valid(target)) return nullptr;
    unsigned cid=ClassIdByName(cls);
    if(!cid) return nullptr;
    TArr* all=GObj();
    BYTE *match=nullptr,*exact=nullptr;
    bool multiple=false;
    for(int i=0;i<all->Num;++i) {
        BYTE* actor=(BYTE*)all->Data[i];
        if(!actor || (*(unsigned*)(actor+0x14)&0x1fff)!=cid || !IsObjFast(actor)) continue;
        float* loc=LocOf(actor);
        if(!Rd(loc,12) || !Movement::Valid(loc)) continue;
        float a=loc[0]-target[0], b=loc[1]-target[1], c=loc[2]-target[2];
        if(a*a+b*b+c*c>48.f*48.f) continue;
        char actual[96]={}; ObjLabel(actor,actual,sizeof(actual));
        if(!actual[0] || !strncmp(actual,"Default__",9)) continue;
        if(!strcmp(actual,label)) {
            if(exact) { ++ambiguous; return nullptr; }
            exact=actor;
        }
        if(match) multiple=true;
        match=actor;
    }
    if(exact) return exact;
    if(multiple) {++ambiguous;return nullptr;}
    return match;
}
static int HostMarkers(BYTE* m, char* out, size_t n) {
    TArr* a = (TArr*)(m + 0x28); int k = 0;
    if (a->Num<0 || a->Num>64 || a->Num>a->Max || (a->Num && !a->Data)) return -1;
    for (int i = 0; i < a->Num; i++) {
        BYTE* e = (BYTE*)a->Data + i * 0x1c;
        BYTE* base = *(BYTE**)(e + 0xc); BYTE* type = *(BYTE**)(e + 0x18);
        if (!IsObjFast(base) || !IsObjFast(type)) continue;
        char bl[96]={}, tc[80]={}; ObjLabel(base, bl, sizeof(bl)); ClassNameOf(type, tc, sizeof(tc));
        if (strpbrk(bl,",\n\r") || strpbrk(tc,",\n\r")) continue;
        if (!strcmp(tc,"TnObjectiveMarkerTypeDownedAlly")) continue;
        char ownerClass[96]={};
        ClassNameOf(base,ownerClass,sizeof(ownerClass));
        if (!strcmp(tc,"TnObjectiveMarkerTypeTransformerCampaign")) {
            if (!ownerClass[0] || !strncmp(ownerClass,"TnPlayerPawn",12)) continue;
        }
        if (!bl[0] || strncmp(tc,"TnObjectiveMarkerType",21)) continue;
        // The wire ID is local to this complete snapshot. Engine IDs need
        // not fit our private 1000..1999 range and can be negative.
        int wrote=0;
        float* loc=LocOf(base);
        if(MarkerLandmark(ownerClass) && !strpbrk(ownerClass,",\r\n") && Rd(loc,12) &&
           Movement::Valid(loc) && ((int)loc[0] || (int)loc[1] || (int)loc[2]))
            wrote=_snprintf_s(out+k,n-k,_TRUNCATE,"mk=%s,%s,%d,%s,%.0f,%.0f,%.0f\n",
                              bl,tc,i,ownerClass,loc[0],loc[1],loc[2]);
        else wrote=_snprintf_s(out+k,n-k,_TRUNCATE,"mk=%s,%s,%d\n",bl,tc,i);
        if(wrote<=0) return -1;
        k+=wrote;
    }
    return k;
}
// Keep each UDP snapshot below the existing datagram limit. Small sets
// stay wire-compatible. Large sets repeat in pages so a lost packet never
// clears the client's last complete set or its locally owned markers.
static constexpr unsigned kMarkerBytes=64*320, kMarkerPage=576;
static int MarkerPacket(BYTE* manager,char* out,size_t space,bool preview) {
    struct Pages { char previous[kMarkerBytes]; unsigned serial,cursor; };
    static Pages host[2];
    Pages& pages=host[preview?1:0];
    static char rows[kMarkerBytes];
    int count=HostMarkers(manager,rows,sizeof(rows));
    if(count<0) return 0;
    rows[count]=0;
    if((size_t)count+10<=space) {
        pages.previous[0]=0;
        memcpy(out,rows,count); memcpy(out+count,"mkdone=1\n",10);
        return count+9;
    }
    if(space<kMarkerPage+48) return 0;
    if(strcmp(rows,pages.previous)) {
        strcpy_s(pages.previous,rows);
        pages.serial=pages.serial>=2147483647u?1:pages.serial+1;
        pages.cursor=0;
    }
    unsigned offset=pages.cursor*kMarkerPage;
    unsigned take=(unsigned)count-offset;
    if(take>kMarkerPage) take=kMarkerPage;
    int n=_snprintf_s(out,space,_TRUNCATE,"mkpage=%u,%u,%d:",pages.serial,pages.cursor,count);
    if(n<=0 || n+take+2>space) return 0;
    memcpy(out+n,rows+offset,take);
    out[n+take]='\n'; out[n+take+1]=0;
    pages.cursor=offset+take==(unsigned)count ? 0 : pages.cursor+1;
    return n+take+1;
}
static const char* CompleteMarkers(const char* body,int epoch,LONG generation) {
    static char rows[kMarkerBytes+2];
    static unsigned serial=0,total=0;
    static unsigned long long mask=0;
    static int load=-1;
    static LONG connection=-1;
    static DWORD stamp=0;
    const char* page=strstr(body,"\nmkpage=");
    if(!page) {
        if(!strstr(body,"\nmkdone=1\n")) return nullptr;
        mask=0; return body;
    }
    page+=8;
    const char* sep=strchr(page,':');
    if(!sep || sep-page>33 || strspn(page,"0123456789,")!=(size_t)(sep-page)) return nullptr;
    unsigned set=0,index=0,bytes=0; char delim=0;
    if(sscanf_s(page,"%10u,%2u,%5u%c",&set,&index,&bytes,&delim,1u)!=4 || delim!=':' ||
       !set || !bytes || bytes>=kMarkerBytes || index>=(bytes+kMarkerPage-1)/kMarkerPage) return nullptr;
    const unsigned offset=index*kMarkerPage;
    const unsigned take=bytes-offset>kMarkerPage?kMarkerPage:bytes-offset;
    if(strlen(sep+1)!=take+1 || sep[take+1]!='\n') return nullptr;
    DWORD now=GetTickCount();
    if(load!=epoch || connection!=generation || serial!=set || total!=bytes || now-stamp>10000) {
        mask=0; serial=set; total=bytes; load=epoch; connection=generation;
    }
    stamp=now;
    memcpy(rows+1+offset,sep+1,take); mask|=1ull<<index;
    if(mask!=(1ull<<((bytes+kMarkerPage-1)/kMarkerPage))-1ull) return nullptr;
    rows[0]='\n'; rows[1+bytes]=0;
    if(rows[bytes]!='\n' || strncmp(rows+1,"mk=",3)) return nullptr;
    return rows;
}
static void ApplyMarkers(BYTE* m, const char* body,int epoch,int revision) {
    static BYTE* owner=nullptr;
    static int sentCount=0;
    static int lastEpoch=-1,lastRevision=-1,expected=-1;
    static DWORD retry=0;
    DWORD now=GetTickCount();
    if (owner!=m || epoch!=lastEpoch || revision!=lastRevision) {
        if(owner!=m) sentCount=0;
        owner=m; lastEpoch=epoch; lastRevision=revision; expected=-1;retry=0;
    }
    if (retry && now-retry<750) return;
    retry=0;
    static char applied[kMarkerBytes] = "\x01";
    static char want[kMarkerBytes]; want[0]=0; size_t w = 0; unsigned entries=0;
    for (const char* p = strstr(body, "\nmk="); p; p = strstr(p + 1, "\nmk=")) {
        const char* e = strchr(p + 1, '\n'); size_t L = e ? (size_t)(e - p) : strlen(p);
        if (w+L>=sizeof(want) || ++entries>64) return;
        memcpy(want+w,p,L); w+=L; want[w]=0;
    }
    TArr* a = (TArr*)(m + 0x28);
    if (a->Num<0 || a->Num>64 || a->Num>a->Max || (a->Max && !a->Data)) return;
    // Keep native local objectives, teammate and revive markers. The old
    // implementation erased them even when the host sent an empty list.
    alignas(4) static BYTE tmp[64 * 0x1c];
    struct Shadow { BYTE *actor,*cls,*type; int id; };
    static Shadow sent[64];
    bool claimed[64]={};
    int n=0,present=0;
    bool same=true;
    for (int i=0;i<a->Num;i++) {
        BYTE* e=(BYTE*)a->Data+i*0x1c;
        int id=*(int*)(e+0x10);
        // Native IDs may overlap the preferred wire range. The mod creates
        // rows with an empty description and records the actual assigned ID
        // and type. Actor references can change underneath a streamed row.
        int owned=-1;
        if(id>=1000 && id<2000 && !*(void**)e && !*(int*)(e+4) && !*(int*)(e+8))
            for(int j=0;j<sentCount;++j) if(!claimed[j] && sent[j].id==id &&
                sent[j].cls==*(BYTE**)(e+0x14) && sent[j].type==*(BYTE**)(e+0x18)) {
                owned=j;break;
            }
        if(owned>=0) {
            claimed[owned]=true;
            const Shadow& old=sent[owned];
            if (owned!=present || old.actor!=*(BYTE**)(e+0xc) ||
                !IsObjFast(old.actor) || !IsObjFast(old.type)) same=false;
            ++present;
        } else memcpy(tmp+0x1c*n++,e,0x1c);
    }
    // A native marker may temporarily hide a matching host marker. When its
    // actor/class changes, re-evaluate even if the host snapshot is identical.
    struct LocalKey {BYTE* actor; BYTE* cls; int id;};
    static LocalKey previous[64];
    static int previousCount=-1;
    LocalKey keys[64];
    const int locals=n;
    for(int i=0;i<locals;++i) {
        BYTE* row=tmp+i*0x1c;
        keys[i]={*(BYTE**)(row+0xc),*(BYTE**)(row+0x14),*(int*)(row+0x10)};
    }
    if (same && present==expected && present+n==a->Num && !strcmp(want,applied) &&
        previousCount==locals && !memcmp(previous,keys,sizeof(LocalKey)*locals)) return;
    retry=now;
    int mirrored=0, pending=0, unresolved=0, missingType=0, ambiguous=0;
    struct Kind { char name[80]; BYTE* cls; BYTE* type; };
    Kind kinds[64]; int used=0;
    for (const char* p = strstr(want, "\nmk="); p; p = strstr(p + 1, "\nmk=")) {
        if (n>=64) return;
        char base[96] = "", cls[80] = ""; int id = 0;
        if (sscanf_s(p + 4, "%95[^,],%79[^,],%d", base, (unsigned)sizeof(base), cls, (unsigned)sizeof(cls), &id) != 3 || id<0 || id>=1000 || strncmp(cls,"TnObjectiveMarkerType",21)) return;
        char anchorClass[96]={};
        int x=0,y=0,z=0;
        const char* tail=strchr(p+4,',');
        tail=tail?strchr(tail+1,','):nullptr;
        if(!tail) return;
        const char* metadata=tail+1+strspn(tail+1,"0123456789");
        if(*metadata==',' && sscanf_s(metadata,",%95[^,],%d,%d,%d",anchorClass,
            (unsigned)sizeof(anchorClass),&x,&y,&z)!=4) return;
        BYTE* actor=MarkerActor(base,anchorClass,x,y,z,ambiguous);
        if(!actor) {++pending;++unresolved;continue;}
        int k=0;
        while(k<used && strcmp(kinds[k].name,cls)) ++k;
        if(k==used) {
            ++used; strcpy_s(kinds[k].name,cls); kinds[k].cls=nullptr;
            kinds[k].type=FindInstanceOfClass(cls,&kinds[k].cls);
        }
        BYTE* clsObj=kinds[k].cls; BYTE* type=kinds[k].type;
        if (!type || !clsObj) {++pending;++missingType;continue;}
        bool exists=false;
        for(int i=0;i<n;++i) {
            BYTE* row=tmp+i*0x1c;
            if (*(BYTE**)(row+0xc)==actor && *(BYTE**)(row+0x14)==clsObj) {exists=true;break;}
        }
        if (exists) continue;
        // At most 63 other rows occupy the 1000 candidate IDs.
        int assigned=1000+id;
        for(int i=0;i<n;++i) if(*(int*)(tmp+0x1c*i+0x10)==assigned) {
            assigned=assigned==1999?1000:assigned+1;
            i=-1;
        }
        BYTE* e = tmp + 0x1c * n++; memset(e, 0, 0x1c);
        *(BYTE**)(e + 0xc) = actor; *(int*)(e + 0x10) = assigned; *(BYTE**)(e + 0x14) = clsObj; *(BYTE**)(e + 0x18) = type;
        mirrored++;
    }
    if (n > a->Max) { void* d = GameRealloc(a->Data, n * 0x1c); if (!d) return; a->Data = (void**)d; a->Max = n; }
    if (n) memcpy(a->Data, tmp, n * 0x1c);
    a->Num = n;
    expected=pending?-1:mirrored;
    // A partial resolution still inserted real rows. Retain ownership on retry.
    sentCount=mirrored;
    for(int i=0;i<mirrored;++i) {
        BYTE* row=tmp+(locals+i)*0x1c;
        sent[i]={*(BYTE**)(row+0xc),*(BYTE**)(row+0x14),*(BYTE**)(row+0x18),*(int*)(row+0x10)};
    }
    if(!pending) {
        retry=0; strcpy_s(applied,want);
        previousCount=locals;
        memcpy(previous,keys,sizeof(LocalKey)*locals);
    }
    static DWORD logged;
    if(!pending || now-logged>5000) {
        logged=now;
        Log("sync: markers mirrored=%d pending=%d total=%d revision=%d actor=%d type=%d ambiguous=%d",mirrored,pending,n,revision,unresolved,missingType,ambiguous);
    }
}

// `tpmarker [dist]` (foc_cmd.txt, either side, game thread): put the local pawn `dist` uu (default 300) short of the
// first objective marker (tests of objective triggers and level streaming).
static void TpMarkerCommand(const char* args) {
    float dist = 300; if (args && *args) dist = (float)atof(args);
    TickObjs& t = g_to;
    BYTE* m = ObjectiveManager(t); BYTE* pawn = nullptr;
    for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) pawn = PawnOf(t.pc[a]);
    if (!m || !pawn) { Log("tpmarker: no objective manager or no pawn"); return; }
    TArr* a = (TArr*)(m + 0x28);
    for (int i = 0; i < a->Num; i++) {
        BYTE* e = (BYTE*)a->Data + i * 0x1c; BYTE* base = *(BYTE**)(e + 0xc); BYTE* type = *(BYTE**)(e + 0x18);
        if (!IsObjFast(base) || !IsObjFast(type)) continue;
        char tc[80]; ClassNameOf(type, tc, sizeof(tc));
        if (!strcmp(tc,"TnObjectiveMarkerTypeDownedAlly") || !strcmp(tc, "TnObjectiveMarkerTypeTransformerCampaign")) continue;
        float* to = LocOf(base); float* p = LocOf(pawn);
        float dx = p[0] - to[0], dy = p[1] - to[1], d = sqrtf(dx * dx + dy * dy); if (d < 1) d = 1;
        float n[3] = {to[0] + dx / d * dist, to[1] + dy / d * dist, to[2] + 150};
        char bl[96]; ObjLabel(base, bl, sizeof(bl));
        Log("tpmarker: pawn (%.0f,%.0f,%.0f) -> (%.0f,%.0f,%.0f), %0.f uu from marker %s", p[0], p[1], p[2], n[0], n[1], n[2], dist, bl);
        memcpy(p, n, 12); memcpy(pawn + 0x134, n, 12);
        return;
    }
    Log("tpmarker: no objective marker");
}

// ---------------------------------------------------------------- full-screen movies (Bink)
// The game plays its intro and loading videos (TransGame\Movies\*.bik) through binkw32.dll. Hooking BinkOpen and
// BinkClose in the import table tells whether such a movie is playing; in-level Bink textures come from packages, not
// from the Movies folder, and are ignored.
typedef void* (__stdcall* PFN_BinkOpen)(const char* name, unsigned flags);
typedef void(__stdcall* PFN_BinkClose)(void* bink);
static PFN_BinkOpen o_BinkOpen; static PFN_BinkClose o_BinkClose;
static void* volatile g_movies[8]; static volatile DWORD g_movieEnd = 0;
static bool MoviePlaying() { for (int i = 0; i < 8; i++) if (g_movies[i]) return true; return false; }
static void* __stdcall h_BinkOpen(const char* name, unsigned flags) {
    void* b = o_BinkOpen(name, flags);
    if (b && name && (strstr(name, "Movies\\") || strstr(name, "Movies/") || strstr(name, ".bik"))) {
        for (int i = 0; i < 8; i++) if (!g_movies[i]) { g_movies[i] = b; break; }
        Log("movie: open %s", name);
    }
    return b;
}
static void __stdcall h_BinkClose(void* b) {
    for (int i = 0; i < 8; i++) if (g_movies[i] == b) { g_movies[i] = nullptr; g_movieEnd = GetTickCount(); Log("movie: closed"); }
    o_BinkClose(b);
}
static void SyncInstallBink() {
    o_BinkOpen = (PFN_BinkOpen)Resolve("binkw32.dll", "_BinkOpen@8");
    o_BinkClose = (PFN_BinkClose)Resolve("binkw32.dll", "_BinkClose@4");
    int a = PatchIat((void*)o_BinkOpen, (void*)h_BinkOpen), b = PatchIat((void*)o_BinkClose, (void*)h_BinkClose);
    Log("movie: Bink hooks open=%d close=%d", a, b);
}

// ---------------------------------------------------------------- guest -> host "ready"
// SendReady echoes the current host load identifier only on a matching story map.
// guest -> host: "FOCP1\nx y z controllerState cine" four times a second while the guest has a pawn (host: reconcile)
static void SendPos(const TickObjs& t) {
    static DWORD last = 0; if (t.ngame > 0 || GetTickCount() - last < 125 || g_syncSock == INVALID_SOCKET) return;
    BYTE* pc = nullptr; for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) pc = t.pc[a];
    BYTE* pw = pc ? PawnOf(pc) : nullptr; if (!pw) return;
    last = GetTickCount();
    char st[48] = "-"; StateName(pc, st, sizeof(st)); if (!st[0]) strcpy_s(st, "-");
    float* l = LocOf(pw); char msg[160];
    if (!l || !Movement::Valid(l) || PriPlayerId(pc)<0) return;
    int n = _snprintf_s(msg, _TRUNCATE, "FOCP1\n%.0f %.0f %.0f %s %d %d\n", l[0], l[1], l[2], st, (*(unsigned*)(pc + 0x360) & 0x20000) ? 1 : 0, PriPlayerId(pc));
    if (n<=0) return;
    EnterCriticalSection(&g_syncCs);
    for (int i = 0; i < g_syncNPeers; i++) if (GetTickCount() - g_syncPeers[i].seen < 10000) o_sendto(g_syncSock, msg, n, 0, (const sockaddr*)&g_syncPeers[i].addr, sizeof(sockaddr_in));
    LeaveCriticalSection(&g_syncCs);
}
// The 250 ms throttle applies to sending, never to revoking readiness. UE3
// can replace a local controller while both the map and epoch still match.
static BYTE* GuestLoadController(const TickObjs& t,const char* map) {
    if (map[0]!='L' || map[1]<'0' || map[1]>'9' || MoviePlaying() ||
        GetTickCount()-g_movieEnd<=2000 || g_syncSock==INVALID_SOCKET) return nullptr;
    // A hint in the host snapshot alone is not proof of local travel.
    char localMap[96]={};
    if (_stricmp(guestWorldMap,map) && (!PcMapName(t,localMap,sizeof(localMap)) || _stricmp(localMap,map))) return nullptr;
    // A paused host may not create pawns until after the intro. Require a replicated ID, not a pawn.
    BYTE* pc=nullptr;
    for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
        if(pc) return nullptr;
        pc=t.pc[i];
    }
    return pc;
}
// Pointers and names can both be reused across a same-map restart. Callers
// validate the live object before reading its header. A saved pointer alone
// is never evidence that a world, controller or script still owns a slot.
struct StoryObject {
    BYTE* object;
    unsigned name,cls,index;
    static StoryObject capture(BYTE* p) {
        return {p,*(unsigned*)(p+4),*(unsigned*)(p+0x14)&0x1fff,*(unsigned*)(p+0x18)&0x3ffff};
    }
    bool matches(BYTE* p) const {
        return p && p==object && name==*(unsigned*)(p+4) &&
            cls==(*(unsigned*)(p+0x14)&0x1fff) && index==(*(unsigned*)(p+0x18)&0x3ffff);
    }
};
static BYTE* StoryGame(const TickObjs& t,const StoryObject& previous) {
    BYTE* first=nullptr;
    for(int i=0;i<t.ngame;++i) {
        BYTE* p=t.game[i];
        if(!IsObjFast(p)) continue;
        if(previous.matches(p)) return p;
        if(!first) first=p;
    }
    return first;
}
struct GuestLoadOwner {
    StoryObject pc;
    int pid;
    char map[96];
    bool matches(BYTE* current,const char* level) const {
        return pc.matches(current) && pid==PriPlayerId(current) && !_stricmp(level,map);
    }
};
static GuestLoadOwner guestLoadOwner;
static bool GuestAckReady(const TickObjs& t) {
    if(!StoryGuestLoaded()) return false;
    char map[96]={}; MapName(t,map,sizeof(map));
    if(!guestLoadOwner.matches(GuestLoadController(t,map),map)) g_guestLoadedAt=0;
    return g_guestLoadedAt!=0;
}
static void SendReady(const TickObjs& t, const char* map, int epoch) {
    static DWORD last = 0;
    if (epoch!=g_guestLoadedEpoch || g_loadedGeneration!=g_syncGeneration) {
        g_guestLoadedAt=0; g_guestLoadedEpoch=epoch; g_loadedGeneration=g_syncGeneration;
    }
    BYTE* pc=epoch>0 ? GuestLoadController(t,map) : nullptr;
    if(!guestLoadOwner.matches(pc,map)) g_guestLoadedAt=0;
    if(!pc || GetTickCount()-last<250) return;
    int pid=PriPlayerId(pc);
    guestLoadOwner.pc=StoryObject::capture(pc);
    guestLoadOwner.pid=pid; strcpy_s(guestLoadOwner.map,map);
    if(pid<0) {
        // A campaign controller may wait for its PlayerID until after the
        // opening scene. Require the selected Steam mission and local world.
        // Never put a negative or synthesized PlayerID on the gameplay wire.
        char cls[96]={}; ClassNameOf(pc,cls,sizeof(cls));
        const char* mission=GuestMissionMap();
        if(!mission || _stricmp(mission,map) || !strstr(cls,"ControllerCampaign")) {
            g_guestLoadedAt=0;return;
        }
        last=GetTickCount();
        if(!g_guestLoadedAt || last-g_guestLoadedAt>=2000)
            Log("ready: waiting for PlayerID, Steam load ack epoch=%d",epoch);
        g_guestLoadedAt=last;
        return;
    }
    char msg[144];
    int n=_snprintf_s(msg,_TRUNCATE,"FOCR1\n%d %d %s\n",pid,epoch,map);
    if (n<=0) return;
    last = GetTickCount();
    bool delivered=false;
    EnterCriticalSection(&g_syncCs);
    for (int i=0;i<g_syncNPeers;i++) if (GetTickCount()-g_syncPeers[i].seen<10000 &&
        o_sendto(g_syncSock,msg,n,0,(const sockaddr*)&g_syncPeers[i].addr,sizeof(sockaddr_in))==n) delivered=true;
    LeaveCriticalSection(&g_syncCs);
    if (delivered) {
        if (!g_guestLoadedAt || last-g_guestLoadedAt>=2000)
            Log("sync: guest load confirmed epoch=%d pid=%d map=%s",epoch,pid,map);
        g_guestLoadedAt=last;
    }
}

// ---------------------------------------------------------------- Escalation: the second scoring rule (host)
// The game's lobby starts Escalation with GameRules "TnGameRules_CompetitiveScoring,TnGameRules_TrackKills", but a
// comma in a command-line URL breaks the map load, so the URL carries only CompetitiveScoring (points, money). This adds
// TnGameRules_TrackKills (kills on the TAB board, kill streaks) once: native spawn through the Actor spawn wrapper
// ghidra 0x54a8f0 (thiscall on the spawning actor: Class, Owner, int* tag, &Location, &Rotation, Template,
// bNoCollisionFail, FString* out; the game's own callers, e.g. ghidra 0x41de60, pass 0, 0, &0, loc, rot, 0, 0, &{0,0,0})
// with the game as spawner, then appended to GameInfo+0x280 GameRulesModifiers ->
// GameRules+0x1d0 NextGameRules (offsets from `props`). ini killrules=0 turns it off.
typedef BYTE* (__fastcall* PFN_SpawnWrap)(void* self, void* edx, BYTE* cls, BYTE* owner, int* tag, float* loc, int* rot, BYTE* tmpl, int noCollFail, int* outStr);
static void TickEscalationRules(const TickObjs& t) {
    static BYTE* doneFor = nullptr;
    if (!g_killRules || t.ngame < 1 || t.nuworld < 1 || doneFor == t.uworld[0]) return;
    BYTE* game = t.game[0];
    char gc[80] = ""; ClassNameOf(game, gc, sizeof(gc));
    if (strcmp(gc, "TnSurvivalGame") != 0) return;
    BYTE* first = *(BYTE**)(game + 0x280);
    if (!IsObjFast(first)) return;   // rules not there yet (or none: an old URL)
    unsigned tkId = ClassIdByName("TnGameRules_TrackKills");
    BYTE* tkCls = tkId ? g_classObjById[tkId] : nullptr;
    if (!tkCls) return;
    doneFor = t.uworld[0];
    BYTE* last = first;
    for (int i = 0; i < 16; i++) {
        if ((*(unsigned*)(last + 0x14) & 0x1fff) == tkId) { Log("killrules: TnGameRules_TrackKills already in the chain"); return; }
        BYTE* nx = *(BYTE**)(last + 0x1d0);
        if (!IsObjFast(nx)) break;
        last = nx;
    }
    int tag = 0; int rot[3] = {0, 0, 0}; float loc[3]; memcpy(loc, LocOf(game), 12);
    PFN_SpawnWrap spawn = (PFN_SpawnWrap)((BYTE*)GetModuleHandleW(nullptr) + (0x54a8f0 - 0x400000));
    BYTE* r = nullptr;
    int outStr[3] = {0, 0, 0};
    __try { r = spawn(game, nullptr, tkCls, nullptr, &tag, loc, rot, nullptr, 0, outStr); }
    __except (EXCEPTION_EXECUTE_HANDLER) { Log("killrules: spawn raised %08lx", GetExceptionCode()); return; }
    if (!IsObjFast(r)) { Log("killrules: spawn returned %p", r); return; }
    *(BYTE**)(last + 0x1d0) = r;
    char rn[96]; ObjLabel(r, rn, sizeof(rn)); char ln[96]; ObjLabel(last, ln, sizeof(ln));
    Log("killrules: spawned %s, chained after %s", rn, ln);
}

// Host-only campaign barrier. Freeze the number requested at Play. The
// Steam relay's live count may fall during loading, but cannot lower quorum.
// The host world remains paused on timeout until disconnect replaces it.
static volatile LONG g_waitingGuest = 0;
static volatile LONG g_lobbyGuest = 0;
static volatile LONG g_loadFailed=0, g_loadExpected=0, g_loadReady=0;
static int g_loadMissingIds[8]; // local game PlayerIDs, -1 if a controller never arrived
static int ExpectedStoryGuests();
static int StoryLaunchGuestCount();
static bool PartyLoaded(int epoch,int required);
static void QueueCommand(const char* cmd);
// Own only the pauses installed here. Drop bookkeeping for unloaded worlds
// without touching their memory. A respawn can replace the host's PRI.
static void LoadPause(const TickObjs& t, BYTE* pri, bool hold) {
    struct Owned { StoryObject world,by; };
    static Owned owned[16];
    // TickCollect has a bounded world list. A missing entry need not mean
    // the object was destroyed. Revalidate the identity before any write.
    for (auto& saved:owned) {
        BYTE* world=saved.world.object;
        if(!world) continue;
        if(!IsObjFast(world) || !saved.world.matches(world) ||
           (IsObjFast(saved.by.object) && !saved.by.matches(saved.by.object))) {
            saved={}; continue;
        }
        BYTE** field=(BYTE**)(world+0x394);
        if(*field!=saved.by.object) {saved={};continue;}
        if(!hold) { *field=nullptr; saved={}; continue; }
        if(pri && pri!=saved.by.object) for(int i=0;i<t.nworld;++i) if(t.world[i]==world) {
            *field=pri; saved.by=StoryObject::capture(pri); break;
        }
    }
    if(!hold || !pri) return;
    for (int i=0;i<t.nworld;++i) {
        BYTE* world=t.world[i];
        if(!IsObjFast(world)) continue;
        BYTE** field=(BYTE**)(world+0x394);
        if(*field) continue;  // already held by us, the player or the game
        for(auto& saved:owned) if(!saved.world.object) {
            saved={StoryObject::capture(world),StoryObject::capture(pri)};
            *field=pri;
            break;
        }
    }
}
// Restart Checkpoint may keep both GameInfo and the map name. Require
// the local pawn to have actually disappeared and the whole roster to have
// been replaced before beginning another load. Never trigger on a guest's
// individual death or a different order of the controller array.
struct PartyRespawn {
    BYTE* pc[4]; BYTE* pawn[4]; unsigned name[4];
    int count; DWORD gap; bool replacing;
    bool observe(const TickObjs& t,int required,DWORD now) {
        if(required<1 || required>3 || t.npc!=required+1) return false;
        int local=0,live=0,replaced=0;
        BYTE* next[4]={};
        for(int i=0;i<t.npc;i++) {
            if(!IsObjFast(t.pc[i])) return false;
            for(int j=0;j<i;++j) if(t.pc[j]==t.pc[i]) return false;
            BYTE* p=next[i]=PawnOf(t.pc[i]);
            if(IsLocalPC(t.pc[i])) {
                ++local;
                if(count && !p && !replacing) {replacing=true;gap=now;}
            }
            if(!IsObjFast(p)) continue;
            ++live;
            for(int j=0;j<count;++j) if(pc[j]==t.pc[i] &&
                (pawn[j]!=p || name[j]!=*(unsigned*)(p+4))) ++replaced;
        }
        if(replacing && now-gap>6000) replacing=false;
        if(live!=t.npc || local!=1) return false;
        bool restart=replacing && count==live && replaced==live;
        if(replacing && !restart && now-gap<1200) return false;
        replacing=false; count=live;
        for(int i=0;i<count;++i) {
            pc[i]=t.pc[i]; pawn[i]=next[i]; name[i]=*(unsigned*)(pawn[i]+4);
        }
        return restart;
    }
};
static void TickWaitGuest(const TickObjs& t) {
    static StoryObject gameSeen;
    static PartyRespawn respawn={};
    static DWORD since=0, readySince=0;
    static bool active=false, aborted=false;
    static char previousMap[96];
    static int previousIds[8], previousCount=0, previousReady=-1, previousExpected=-1;
    static int required=0;
    char map[96]={}; MapName(t,map,sizeof(map));
    const bool story=map[0]=='L' && map[1]>='0' && map[1]<='9';
    if (!story || t.ngame>0) g_guestLoadedAt=0;
    int launch=StoryLaunchGuestCount();
    if (!story || g_lobbyGuest || (!active && launch<=0)) {
        if (active) LoadPause(t,nullptr,false);
        g_waitingGuest=0; gameSeen={}; active=false; aborted=false; respawn={};
        if (!g_loadFailed) {g_loadReady=0; g_loadExpected=0;}
        return;
    }
    if (aborted) return;
    DWORD now=GetTickCount();
    // UWorld order changes during streaming, even after a successful release.
    // Keep an existing GameInfo while present. A real replacement requires new
    // reports, but must never extend the original deadline or shrink quorum.
    BYTE* game=t.nuworld ? StoryGame(t,gameSeen) : nullptr;
    bool sameGame=gameSeen.matches(game);
    bool sameMap=!_stricmp(map,previousMap);
    bool checkpoint=!active && sameMap && sameGame && respawn.observe(t,launch,now);
    if (game && (checkpoint || !sameGame || !sameMap)) {
        bool replaced=sameMap && gameSeen.object && !sameGame;
        respawn={};
        if (!active) { since=now; required=launch; }
        gameSeen=StoryObject::capture(game); strcpy_s(previousMap,map); active=true;
        readySince=0; previousCount=0; previousReady=previousExpected=-1;
        g_loadFailed=0; g_releaseEpoch=0;
        ClearDeathTimers(); g_allDown=false; g_scriptDownAt=0;
        g_readyEpoch=g_readyEpoch>0 && g_readyEpoch<2147483647 ? g_readyEpoch+1 : 1+(int)(since & 0x3fffffff);
        EnterCriticalSection(&g_syncCs);
        memset(g_ready,0,sizeof(g_ready));
        LeaveCriticalSection(&g_syncCs);
        if(checkpoint) Log("waitguest: full party respawn, renewing checkpoint barrier load=%d map=%s",g_readyEpoch,map);
        if(replaced) Log("waitguest: game replaced load=%d map=%s",g_readyEpoch,map);
        Log("waitguest: %s load=%d waiting for %d guests (max %d s)",map,g_readyEpoch,required,g_waitGuestSec);
    }
    if (!active || aborted) return;
    BYTE* host=nullptr;
    int localCount=0;
    for (int i=0;i<t.npc;i++) if (IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
        host=t.pc[i]; ++localCount;
    }
    BYTE* pri=host ? *(BYTE**)(host+0x1d4) : nullptr;
    bool canPause=false;
    if (IsObjFast(pri)) for (int i=0;i<t.nworld;i++) if (IsObjFast(t.world[i])) {canPause=true;break;}
    GuestReady reports[8];
    EnterCriticalSection(&g_syncCs); memcpy(reports,g_ready,sizeof(reports)); LeaveCriticalSection(&g_syncCs);
    int ids[8]={}, count=0, confirmed=0, missing=0;
    int live=ExpectedStoryGuests();
    bool complete=localCount==1 && canPause && gameSeen.matches(game) && !_stricmp(map,previousMap) && live==required;
    const int hostId=host ? PriPlayerId(host) : -1;
    bool guestPawns=true;
    for (int& id:g_loadMissingIds) id=-1;
    for (int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if (!IsObjFast(pc)) { complete=false; continue; }
        if (IsLocalPC(pc)) continue;
        if (!IsObjFast(PawnOf(pc))) guestPawns=false;
        int id=PriPlayerId(pc);
        if (id<0 || id==hostId || count==8) {complete=false; continue;}
        bool duplicate=false;
        for (int k=0;k<count;k++) if (ids[k]==id) duplicate=true;
        if (duplicate) {complete=false; continue;}
        int pos=count++;
        while (pos && ids[pos-1]>id) { ids[pos]=ids[pos-1]; --pos; }
        ids[pos]=id;
        bool seen=false;
        for (const GuestReady& report:reports) {
            if (report.pid==id && report.epoch==g_readyEpoch && now-report.at<2000 &&
                !_stricmp(report.map,map)) {seen=true; break;}
        }
        if (seen) ++confirmed; else g_loadMissingIds[missing++]=id;
    }
    // A complete, independently authenticated roster is an alternative
    // to the per-controller reports, never an additional vote.
    if(complete && count==required && confirmed<required && PartyLoaded(g_readyEpoch,required)) {
        if(previousReady!=required) Log("waitguest: Steam roster confirmed load=%d members=%d",g_readyEpoch,required);
        confirmed=required;
        for(int& id:g_loadMissingIds) id=-1;
    }
    g_loadExpected=required; g_loadReady=confirmed;
    if (previousReady!=confirmed || previousExpected!=required) {
        Log("waitguest: %d/%d ready on %s",confirmed,required,map);
        previousReady=confirmed; previousExpected=required;
    }
    if (previousCount!=count || memcmp(ids,previousIds,sizeof(ids))) {
        previousCount=count; memcpy(previousIds,ids,sizeof(ids)); readySince=0;
    }
    bool ready=complete && count==required && confirmed==count && !MoviePlaying() && now-g_movieEnd>2000;
    if (!ready) readySince=0; else if (!readySince) readySince=now;
    // Spawning may be deferred until the host resumes. In that case every
    // guest still has to report the correct local map and replicated ID for 3s.
    bool timeout=now-since>=(DWORD)g_waitGuestSec*1000u;
    bool release=!timeout && ready && now-readySince >= (guestPawns ? 500u : 3000u);
    LoadPause(t,canPause?pri:nullptr,!release);
    if (timeout) {
        aborted=true; g_loadFailed=1; g_waitingGuest=0;
        Log("waitguest: abort load=%d ready=%d/%d peers=%d controllers=%d missing=%d,%d,%d (unknown=-1)",
            g_readyEpoch,confirmed,required,live,count,g_loadMissingIds[0],g_loadMissingIds[1],g_loadMissingIds[2]);
        QueueCommand("disconnect");
    } else if (release) {
        active=false; g_releaseEpoch=g_readyEpoch; g_waitingGuest=0;
        Log("waitguest: host released load=%d ready=%d/%d",g_readyEpoch,confirmed,required);
    } else g_waitingGuest=(LONG)(g_waitGuestSec-(now-since)/1000);
}

// ---------------------------------------------------------------- calling script functions (game thread only)
// Found through UObject::ScriptConsoleExec (ghidra 0xbf1f70): FName from a string = ghidra 0xcc13e0 (thiscall on the
// 4-byte packed FName, args: name, 0, 1), FindFunction = object vtable +0xC8 (thiscall: FName, global=0),
// ProcessEvent = ghidra 0x728c60 (thiscall: UFunction*, void* Parms, void* Result). UFunction +0x5e = ParmsSize.
// The calls run with every register and the stack pointer saved around them (the conventions are taken from the
// decompiler, not verified).
static DWORD __declspec(noinline) CallThis3(void* fn, void* self, DWORD a1, DWORD a2, DWORD a3) {
    DWORD r = 0, savedEsp = 0;
    __asm {
        pushad
        mov savedEsp, esp
        mov ecx, self
        push a3
        push a2
        push a1
        call fn
        mov esp, savedEsp
        mov r, eax
        popad
    }
    return r;
}
// UStruct::SuperStruct offset, calibrated on the pair Pawn -> Actor
static int SuperOffset() {
    static int off = -1;
    if (off >= 0) return off;
    unsigned pid = ClassIdByName("Pawn"), aid = ClassIdByName("Actor");
    BYTE* p = pid && pid < 8192 ? g_classObjById[pid] : nullptr; BYTE* a = aid && aid < 8192 ? g_classObjById[aid] : nullptr;
    if (!IsObjFast(p) || !IsObjFast(a)) return -1;
    // Pawn -> HmActor -> ... -> Actor in this build: walk the chain along each candidate offset (SuperStruct is +0x28)
    for (int k = 0x28; k < 0x100 && off < 0; k += 4) {
        BYTE* c = p;
        for (int i = 0; i < 16 && IsObjFast(c); i++) { if (c == a) { off = k; break; } c = *(BYTE**)(c + k); }
    }
    Log("call: SuperStruct at +0x%x", off);
    return off;
}
static bool ClassIsA(BYTE* cls, BYTE* want) {
    int off = SuperOffset();
    for (int i = 0; i < 64 && IsObjFast(cls); i++) {
        if (cls == want) return true;
        if (off < 0) return false;
        cls = *(BYTE**)(cls + off);
    }
    return false;
}
static BYTE* FindScriptFunction(BYTE* obj, const char* name) {
    if (!IsObjFast(obj)) return nullptr;
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    wchar_t w[96]; MultiByteToWideChar(CP_ACP, 0, name, -1, w, 96);
    DWORD fname = 0;
    DWORD ret = CallThis3(base + (0xcc13e0 - 0x400000), &fname, (DWORD)(UINT_PTR)w, 0, 1);
    void* findFn = (*(void***)obj)[0xC8 / 4];
    BYTE* f = fname ? (BYTE*)(UINT_PTR)CallThis3(findFn, obj, fname, 0, 0) : nullptr;
    (void)ret;
    if (!IsObjFast(f)) {
        // FindFunction finds nothing on the native-only game class (TnCampaignGame): take the Function object with that
        // name from GObjects (the one whose +0x28 word is not another Function, i.e. not a nested copy) whose class (or
        // state's class) is the object's class or one of its superclasses: another class's function of the same name
        // (TnWeapon.SetHidden for a pawn) must not run on this object
        unsigned fid = ClassIdByName("Function"); TArr* go = GObj();
        BYTE* own = g_classObjById[*(unsigned*)(obj + 0x14) & 0x1fff];
        for (int i = 0; i < go->Num && !f; i++) {
            BYTE* o = (BYTE*)go->Data[i];
            if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != fid) continue;
            char nm[96]; if (!ObjNameStr(o, nm, sizeof(nm)) || strcmp(nm, name)) continue;
            BYTE* w28 = *(BYTE**)(o + 0x28);
            if (IsObjFast(w28) && (*(unsigned*)(w28 + 0x14) & 0x1fff) == fid) continue;
            if (!ClassIsA(own, w28) && !(IsObjFast(w28) && ClassIsA(own, *(BYTE**)(w28 + 0x28)))) continue;
            f = o;
        }
        if (f) Log("call: %s taken from GObjects (FindFunction found nothing)", name);
    }
    return IsObjFast(f) ? f : nullptr;
}
// UObject::GotoState (ghidra 0x70df30, thiscall: FName State, FName Label, bForceEvents, bKeepStack); returns false
// when the state name is unknown to the name table
static bool GotoStateNamed(BYTE* obj, const char* state) {
    if (!IsObjFast(obj)) return false;
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    wchar_t w[64]; MultiByteToWideChar(CP_ACP, 0, state, -1, w, 64);
    DWORD fname = 0; CallThis3(base + (0xcc13e0 - 0x400000), &fname, (DWORD)(UINT_PTR)w, 0, 1);
    if (!fname) return false;
    __try { CallThis3(base + (0x70df30 - 0x400000), obj, fname, 0, 0); }
    __except (EXCEPTION_EXECUTE_HANDLER) { Log("gotostate: raised %08lx", GetExceptionCode()); return false; }
    return true;
}
// The campaign game's RestartPlayer (vtable +0x2b0 of TnCampaignGame) is an empty function (ghidra 0x803d20, ret 8),
// so a dead player is never spawned again. The base GameInfo::RestartPlayer is ghidra 0x7c2ee0 (thiscall on the game,
// arg: the controller's +0x10 subobject); it spawns only when Controller.Pawn is null.
static bool NativeRestartPlayer(BYTE* game, BYTE* pc) {
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    __try { CallThis3(base + (0x7c2ee0 - 0x400000), game, (DWORD)(UINT_PTR)(pc + 0x10), 0, 0); return true; }
    __except (EXCEPTION_EXECUTE_HANDLER) { Log("restartplayer: raised %08lx", GetExceptionCode()); return false; }
}
// parms: buffer of at least the function's ParmsSize (zero-filled by the caller); returns false when not found
static bool CallScript(BYTE* obj, const char* name, void* parms, int parmsCap) {
    BYTE* f = FindScriptFunction(obj, name);
    if (!f) { Log("call: %s not found on the object", name); return false; }
    int size = *(unsigned short*)(f + 0x5e);
    if (size > parmsCap) { Log("call: %s needs %d bytes of parameters", name, size); return false; }
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    __try { CallThis3(base + (0x728c60 - 0x400000), obj, (DWORD)(UINT_PTR)f, (DWORD)(UINT_PTR)parms, 0); }
    __except (EXCEPTION_EXECUTE_HANDLER) { Log("call: %s raised %08lx", name, GetExceptionCode()); return false; }
    return true;
}

// ---------------------------------------------------------------- cutscenes (B14, host, ini cinesync)
// Kismet puts only the host's controller into cinematic mode, so during a cutscene the guest kept its HUD and could
// move. When the host's PlayerController.bCinematicMode (+0x360 bit 0x20000) changes, the host calls the client RPC
// ClientSetCinematicMode(bInCinematicMode, bAffectsMovement, bAffectsTurning, bAffectsHUD, bAffectsButtons) on every
// remote controller (PlayerController.SetCinematicMode has no Function object in this build). The affects flags stay 1
// so that "off" brings the HUD back. Tested (cine3): guest cine=1 during the host's cutscene, HUD gone, back after.
// Not done: hiding the guest's pawn. Actor.SetHidden / TnPawn.SetHidden have no Function objects either, and writing
// Actor.bHidden (+0x84 bit 4) does not change what is drawn (the components are not updated).
static bool StoryGuestCine(BYTE* pc,int* cine);
static void TickCinematic(const TickObjs& t) {
    // Delivery and controller lifetime are independent for each guest.
    struct Delivery { BYTE* pc; int desired, attempts; DWORD last; bool done; };
    static Delivery clients[16];
    static BYTE* world;
    static DWORD unlocked;
    static bool wasCine;
    BYTE* active=t.ngame && g_cineSync ? t.game[0] : nullptr;
    if (active!=world) { memset(clients,0,sizeof(clients)); world=active; unlocked=0; wasCine=false; }
    if (!active) return;
    BYTE* host=nullptr;
    for(int i=0;i<t.npc;i++) if (IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) host=t.pc[i];
    for(auto& d:clients) if (d.pc && !InList(d.pc,t.pc,t.npc)) d={};
    if (!host) return;
    int cine=(*(unsigned*)(host+0x360)&0x20000)!=0;
    DWORD now=GetTickCount();
    if(wasCine && !cine) unlocked=now;
    wasCine=cine!=0;
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if(!IsObjFast(pc) || IsLocalPC(pc)) continue;
        Delivery* slot=nullptr;
        for(auto& d:clients) if(d.pc==pc) slot=&d;
        if(!slot) for(auto& d:clients) if(!d.pc) {slot=&d;d={pc,0,0,now,true};break;}
        if(!slot) continue;
        if(slot->desired!=cine) *slot={pc,cine,0,0,false};
        if(slot->attempts>=4 || (slot->attempts && now-slot->last<900)) continue;
        if(slot->done) {
            int reported;
            if((!slot->attempts && (!unlocked || now-unlocked>6500)) || now-slot->last>6500 || !StoryGuestCine(pc,&reported) || reported==cine) continue;
        }
        DWORD parms[16]={(DWORD)cine,1,1,1,1};
        slot->last=now; ++slot->attempts;
        slot->done=CallScript(pc,"ClientSetCinematicMode",parms,sizeof(parms));
        Log("cinesync: target=%d mode=%d attempt=%d ok=%d",i,cine,slot->attempts,(int)slot->done);
    }
}
static char g_relayPersona[64] = "";   // the player's Steam name (relay.status persona=, read by overlay.inc)
typedef BOOL(__fastcall* PFN_SCE)(void* self, void* edx, const wchar_t* str, void* ar, void* executor);
static void* g_sceOut[2];   // an FOutputDevice whose vtable entries do nothing (set up in TickNames)
static void __fastcall SceOutStub(void*, void*, const wchar_t*, int) {}
static void* g_sceVt[32];
// Name source (owner 2026-10-21: TAB showed "Default" at the start, and with 4 players the three guests looked like one):
// ini `playername` (test copies get invented names) > the Steam name (relay persona) > ?Name= of the command line.
// SetName as soon as the controller has its PlayerReplicationInfo (Escalation spawns the pawn only after the character
// pick), and again whenever the game puts another name back (checked every 5 s, no try limit).
static void TickNames(const TickObjs& t) {
    static DWORD last = 0;
    if (t.nuworld < 1 || GetTickCount() - last < 5000) return;
    char want[64] = "";
    if (g_pendingPlayerName[0]) strncpy_s(want, g_pendingPlayerName, _TRUNCATE);   // ini playername
    else if (g_relayPersona[0]) strncpy_s(want, g_relayPersona, _TRUNCATE);
    else {
        const char* url = CmdlineUrl(); const char* n = strstr(url, "?Name=");
        if (n) { n += 6; size_t i = 0; while (n[i] && n[i] != '?' && i + 1 < sizeof(want)) { want[i] = n[i]; i++; } want[i] = 0; }
    }
    for (char* c = want; *c; c++) if (*c == ' ' || *c == '"' || *c == '?' || *c == '=' || *c == ',' || (unsigned char)*c < 0x20) *c = '_';
    if (!want[0]) return;
    BYTE* pc = nullptr; for (int a = 0; a < t.npc; a++) if (IsLocalPC(t.pc[a])) pc = t.pc[a];
    if (!pc) return;
    BYTE* pri = *(BYTE**)(pc + 0x1d4); if (!IsObjFast(pri)) return;
    char have[64] = ""; FStrAscii(pri + 0x1e0, have, sizeof(have));
    if (!strcmp(have, want)) return;
    last = GetTickCount();
    if (!g_sceVt[0]) { for (int i = 0; i < 32; i++) g_sceVt[i] = (void*)SceOutStub; g_sceOut[0] = g_sceVt; }
    wchar_t cmd[96]; _snwprintf_s(cmd, _TRUNCATE, L"SetName %hs", want);
    PFN_SCE fn = (PFN_SCE)((BYTE*)GetModuleHandleW(nullptr) + (0xbf1f70 - 0x400000));
    BOOL r = FALSE;
    __try { r = fn(pc, nullptr, cmd, g_sceOut, nullptr); } __except (EXCEPTION_EXECUTE_HANDLER) { Log("names: SetName raised %08lx", GetExceptionCode()); last = GetTickCount() + 55000; return; }
    Log("names: '%s' -> SetName %s (%s)", have, want, r ? "ok" : "not handled");
}

// ---------------------------------------------------------------- tick (game thread)
static int SyncGetInt(const char* snap, const char* key, int def) {
    char k[40]; _snprintf_s(k, _TRUNCATE, "\n%s=", key);
    const char* p = strstr(snap, k);
    return p ? atoi(p + strlen(k)) : def;
}
static void SyncGetStr(const char* snap, const char* key, char* out, size_t n) {
    char k[40]; _snprintf_s(k, _TRUNCATE, "\n%s=", key); out[0] = 0;
    const char* p = strstr(snap, k); if (!p) return;
    p += strlen(k); size_t i = 0; while (p[i] && p[i] != '\n' && i + 1 < n) { out[i] = p[i]; i++; } out[i] = 0;
}

static void PostKey(UINT vk);   // overlay.inc
static int ChapterSnap(const TickObjs& t, char* out, size_t n);   // story_title.inc (host: chap= lines)
static void ChapterApply(const TickObjs& t, const char* body);     // story_title.inc (guest)
static int MirrorSnap(const TickObjs& t, char* out, size_t n);    // mirror.inc (host: matanim=)
static void MirrorApply(const TickObjs& t, const char* body);      // mirror.inc (guest)
static int g_storyActions=-1;
static void TutorialActions(const TickObjs&,int,int);
// Solo uses the same objective, marker and permission serializer. It has no
// transport, release decision, chapter RPC or animation state.
static int StoryPacket(const TickObjs& t,const char* map,const StoryActivity& events,int permissions,
                       LONG seq,bool preview,char (&snap)[1000]) {
        BYTE* m = ObjectiveManager(t);
        int n=0;
        n += _snprintf_s(snap + n, sizeof(snap) - n, _TRUNCATE, "%sseq=%ld\nmap=%s\nload=%d\nrelease=%d\nobj=%d\n", kSyncMagic, seq, map, preview?0:g_readyEpoch, preview?0:g_releaseEpoch, m ? *(int*)(m + 0x3c) : -2);
        const int* counts=events.counts;
        n+=_snprintf_s(snap+n,sizeof(snap)-n,_TRUNCATE,"activity=%d,%d,%d,%d,%d,%d\n",events.revision,
            counts[0],counts[1],counts[2],counts[3],counts[4]);
        if(!_stricmp(map,"L01_TheExodus_BASE_m") && permissions>=0)
            n+=_snprintf_s(snap+n,sizeof(snap)-n,_TRUNCATE,"actions=%d\n",permissions);
        if(!preview) n += ChapterSnap(t, snap + n, sizeof(snap) - n);
        if(!preview) n += MirrorSnap(t, snap + n, sizeof(snap) - n);
        if(m && n>0 && n+16<(int)sizeof(snap)) {
            n+=MarkerPacket(m,snap+n,sizeof(snap)-n,preview);
        }
        snap[n]=0;
        return n;
}
static void PacketAudit(const char* role,const char* snap,int bytes,unsigned attempted,unsigned accepted) {
    int markers=strstr(snap,"\nmkdone=1\n")?0:strstr(snap,"\nmkpage=")?-2:-1;
    if(markers==0) for(const char* p=snap;(p=strstr(p,"\nmk="))!=nullptr;++p) ++markers;
    const char* body=snap+sizeof(kSyncMagic)-2;
    char counts[96]={};SyncGetStr(body,"activity",counts,sizeof(counts));
    if(strspn(counts,"0123456789,")!=strlen(counts)) counts[0]=0;
    Log("sync: audit=%s seq=%d epoch=%d release=%d obj=%d markers=%d actions=%d chapter=%d anim=%d counts=%s bytes=%d attemptedMask=%x acceptedMask=%x",
        role,SyncGetInt(body,"seq",0),SyncGetInt(body,"load",0),SyncGetInt(body,"release",0),
        SyncGetInt(body,"obj",-2),markers,SyncGetInt(body,"actions",-1),SyncGetInt(body,"chap",-1),
        SyncGetInt(body,"matanim",-1),counts,bytes,attempted,accepted);
}
// Populated on the game thread. No names, addresses, text or input values.
struct ProgressStamp {
    int epoch,sequence,released;
    LONG connection;
    DWORD at;
    bool guest;
};
static ProgressStamp progressStamp;

// Zero means the event has no fresh snapshot for this role and load.
// In particular, TickTraceAll can run before TickSync on a restart frame.
static int ProgressSequence(bool guest) {
    const ProgressStamp& p=progressStamp;
    return p.guest==guest && p.epoch>0 && p.epoch==(guest?g_guestLoadedEpoch:g_readyEpoch) &&
           p.connection==g_syncGeneration && p.sequence>0 && GetTickCount()-p.at<2000 ? p.sequence : 0;
}

struct ReceivedSnapshot {
    LONG generation;
    LONG sequence;
    DWORD at;
};

struct AppliedSnapshot {
    ReceivedSnapshot stamp;
    char map[96];
    bool matches(const ReceivedSnapshot& current,const char* gameMap) const {
        return current.sequence==stamp.sequence && current.generation==stamp.generation &&
               current.at==stamp.at && !_stricmp(gameMap,map);
    }
};

enum class SnapshotRead { unavailable, unchanged, fresh };
static SnapshotRead ReadGuestSnapshot(DWORD now,bool lobbyGuest,const char* map,
                                      const AppliedSnapshot& applied,ReceivedSnapshot& stamp,char* out) {
    SnapshotRead result=SnapshotRead::unavailable;
    EnterCriticalSection(&g_syncCs);
    stamp={g_syncGeneration,g_syncRxSeq,g_syncRxAt};
    if(g_syncRx[0] && now-stamp.at<2000) {
        if(lobbyGuest && applied.matches(stamp,map)) result=SnapshotRead::unchanged;
        else {
            memcpy(out,g_syncRx,sizeof(g_syncRx));
            result=SnapshotRead::fresh;
        }
    }
    LeaveCriticalSection(&g_syncCs);
    return result;
}

static void TickSync(const TickObjs& t) {
    TickEscalationRules(t);
    if (!g_waitingGuest && !g_loadFailed) TickCinematic(t);
    // B11: everybody is down and the host shows MISSION FAILED: its first item is "Restart From Last Checkpoint";
    // press Enter for the host after 4 s (window message, no focus needed). Tested: the level restarts, the guest stays.
    // A second Enter 1.5 s later confirms "Load Checkpoint - all unsaved progress will be lost" (Continue is selected).
    if(g_gameOverAt || confirmAt) {
        char state[64]={};
        if(g_autoRestart && t.ngame && t.game[0]==deathWorld && IsObjFast(deathRequester)
           && !g_waitingGuest && !g_loadFailed) StateName(deathRequester,state,sizeof(state));
        DWORD age=GetTickCount()-g_gameOverAt;
        if(!g_autoRestart || g_waitingGuest || g_loadFailed || !t.ngame || t.game[0]!=deathWorld ||
           (g_gameOverAt && age>9000) || (confirmAt && (LONG)(GetTickCount()-confirmAt)>2000) ||
           ((confirmAt || age>4000) && strcmp(state,"CampaignGameOver"))) {
            confirmAt=g_gameOverAt=0; Log("autorestart: cancelled stale or unconfirmed game over");
        }
    }
    if (g_autoRestart && g_gameOverAt && GetTickCount() - g_gameOverAt > 4000) { g_gameOverAt = 0; PostKey(VK_RETURN); confirmAt = GetTickCount() + 1500; Log("autorestart: Enter on the game-over menu (restart from the last checkpoint)"); }
    if (confirmAt && (LONG)(GetTickCount() - confirmAt) >= 0) { confirmAt = 0; PostKey(VK_RETURN); Log("autorestart: Enter on the Load Checkpoint confirmation"); }
    if (g_setNames) TickNames(t);
    if (!g_syncOn) return;
    static DWORD last = 0, lastLog = 0; DWORD now = GetTickCount();
    char map[96]; MapName(t, map, sizeof(map));
    if (now - lastLog > 10000) { lastLog = now; Log("sync: %s sent=%ld received=%ld peers=%d", t.ngame ? "host" : "guest", g_syncTx, g_syncRxCount, g_syncNPeers); }
    if (t.ngame >= 1) {   // host: send the snapshot (only in a game with guests, not in the front end)
        static int sentRevision=-1;
        if ((now-last<250 && (sentRevision==storyActivity.revision || now-last<50)) || g_syncSock == INVALID_SOCKET || t.npc < 2) return;
        last = now; sentRevision=storyActivity.revision;
        char snap[1000];static LONG seq;
        int n=StoryPacket(t,map,storyActivity,g_storyActions,++seq,false,snap);
        unsigned attempted=0,accepted=0;
        EnterCriticalSection(&g_syncCs);
        for (int i = 0; i < g_syncNPeers; i++) {
            if (now - g_syncPeers[i].seen > 10000) continue;
            attempted|=1u<<i;
            if(o_sendto(g_syncSock,snap,n,0,(const sockaddr*)&g_syncPeers[i].addr,sizeof(sockaddr_in))==n) {
                accepted|=1u<<i; InterlockedIncrement(&g_syncTx);
            }
        }
        LeaveCriticalSection(&g_syncCs);
        progressStamp={g_readyEpoch,(int)seq,g_releaseEpoch==g_readyEpoch,g_syncGeneration,now,false};
        if(g_ptrace) PacketAudit("host",snap,n,attempted,accepted);
        return;
    }
    // guest: tell the host when ready, apply the latest snapshot
    SendPos(t);
    static AppliedSnapshot applied={};
    ReceivedSnapshot received;
    char snap[sizeof(g_syncRx)];
    SnapshotRead read=ReadGuestSnapshot(now,g_lobbyGuest,map,applied,received,snap);
    if(read==SnapshotRead::unavailable) { g_guestLoadedAt=0; return; }
    if(read==SnapshotRead::unchanged) return;
    char hmap[96]; SyncGetStr(snap + sizeof(kSyncMagic) - 2, "map", hmap, sizeof(hmap));
    if (_stricmp(hmap, map) != 0) {
        static DWORD mismatch;
        if(g_ptrace && now-mismatch>2000) {mismatch=now; Log("sync: drop=wrong_map seq=%d",SyncGetInt(snap,"seq",0));}
        g_guestLoadedAt=0; return;
    }   // still loading, or another map
    const char* body = snap + sizeof(kSyncMagic) - 2;   // starts at the '\n' that ends the magic
    int epoch=SyncGetInt(body,"load",0);
    LONG generation=received.generation;
    if (generation!=g_syncGeneration || (g_lobbyGuest && !NewStorySnapshot(epoch,received.sequence,now,generation))) return;
    if(g_lobbyGuest) {
        applied.stamp=received;
        strcpy_s(applied.map,map);
    }
    SendReady(t,map,epoch);
    // The host repeats its release decision in every snapshot. Lost snapshots
    // cannot strand a guest and a release for another load cannot be reused.
    if (g_lobbyGuest && (epoch<=0 || SyncGetInt(body,"release",0)!=epoch || !StoryGuestLoaded())) {
        if(g_ptrace) PacketAudit("guest_wait",snap,(int)strlen(snap),0,0);
        return;
    }
    progressStamp={epoch,received.sequence,1,generation,now,true};
    if(g_ptrace) PacketAudit("guest_accepted",snap,(int)strlen(snap),0,0);
    if(g_lobbyGuest && !_stricmp(map,"L01_TheExodus_BASE_m"))
        TutorialActions(t,epoch,SyncGetInt(body,"actions",-1));
    int obj = SyncGetInt(body, "obj", -2);
    BYTE* m = ObjectiveManager(t);
    if (m && obj >= -1) ApplyObjective(m, obj);
    int rev=SyncGetInt(body,"activity",0);
    static int seen=-1, seenLoad=-1;
    if (epoch!=seenLoad || seen!=rev) {
        char stats[96]={}; SyncGetStr(body,"activity",stats,sizeof(stats));
        int a,b,c,e,f,v;
        if (sscanf_s(stats,"%d,%d,%d,%d,%d,%d",&v,&a,&b,&c,&e,&f)==6)
            Log("activity: host revision=%d sight=%d pickup=%d interact=%d touch=%d checkpoint=%d",v,a,b,c,e,f);
        seenLoad=epoch; seen=rev;
    }
    if (m) {
        const char* markers=CompleteMarkers(body,epoch,generation);
        if (markers) ApplyMarkers(m,markers,epoch,rev);
    }
    ChapterApply(t, body);
    MirrorApply(t, body);
}

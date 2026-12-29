// gfxsync.inc (owner 2026-10-20: scripted characters without textures and jerky NPC animation on the guest only).
// netspeed (ini, default 1, both sides): UE3 gives a connection 10-20 KB/s by default, too little for a story level
// full of NPCs, so their moves arrive seldom. The net driver's MaxClientRate / MaxInternetClientRate and every
// connection's CurrentNetSpeed are raised to kNetSpeed (checked every 5 s).
// texsync (ini, default 1): on the host the character texture loaders keep the textures of scripted characters fully
// resident (Texture2D +0x7c bit 3, +0x88 = 0, NOTES "UpdateTransformer"); the guest has no such loaders for them. The
// host sends names in bounded passes, every 5 s or every 1.25 s during warm-up.
// g_netSpeed, g_texSync are declared in dinput8.cpp
static const int kNetSpeed = 100000;
static MirrorProp g_mpMaxClient = {}, g_mpMaxInet = {}, g_mpNetSpeed = {};
static void NetSpeedRaise(BYTE* o, MirrorProp& p, const char* what) {
    if (p.off <= 0 || p.off > 0x2000 || !Rd(o + p.off, 4)) return;
    int* v = (int*)(o + p.off);
    if (*v >= kNetSpeed || *v < 1000) return;   // only a plausible net rate (a wrong offset must not be written)
    char on[96]; ObjLabel(o, on, sizeof(on));
    Log("netspeed: %s %s %d -> %d", on, what, *v, kNetSpeed);
    *v = kNetSpeed;
}
static void TickNetSpeed(const TickObjs& t) {
    if (!g_netSpeed) return;
    static DWORD last, mapAt;
    static unsigned cDrv, cDrv2, cConn;
    static int cursor,end,lastNpc=-1;
    static char lastMap[96];
    static int lastEpoch;
    static LONG connection;
    DWORD now=GetTickCount();
    int epoch=t.ngame?g_readyEpoch:g_guestLoadedEpoch;
    if(connection!=g_syncGeneration || epoch!=lastEpoch){
        connection=g_syncGeneration;lastEpoch=epoch;
        end=0;lastNpc=-1;mapAt=now;
    }
    if (!end && now-last<5000 && t.npc==lastNpc) return;
    TArr* go=GObj();
    if (!go || !go->Data) return;
    if (!end) {
        last=now;
        char m[96]; MapName(t,m,sizeof(m));
        if (strcmp(m,lastMap)) {strncpy_s(lastMap,m,_TRUNCATE); mapAt=now;}
        if (now-mapAt>60000 && t.npc==lastNpc) return;
        lastNpc=t.npc;
        if (!cDrv) cDrv=ClassIdByName("TcpNetDriver");
        if (!cDrv2) cDrv2=ClassIdByName("IpNetDriver");
        if (!cConn) cConn=ClassIdByName("TcpipConnection");
        MirrorPropFind("NetDriver","MaxClientRate",g_mpMaxClient);
        MirrorPropFind("NetDriver","MaxInternetClientRate",g_mpMaxInet);
        MirrorPropFind("NetConnection","CurrentNetSpeed",g_mpNetSpeed);
        cursor=0; end=go->Num;
    }
    int budget=8192;
    while (cursor<end && cursor<go->Num && budget-->0) {
        BYTE* o=(BYTE*)go->Data[cursor++]; if(!o) continue;
        unsigned c = *(unsigned*)(o + 0x14) & 0x1fff;
        if (c && (c == cDrv || c == cDrv2)) { NetSpeedRaise(o, g_mpMaxClient, "MaxClientRate"); NetSpeedRaise(o, g_mpMaxInet, "MaxInternetClientRate"); }
        else if (c && c == cConn) NetSpeedRaise(o, g_mpNetSpeed, "CurrentNetSpeed");
    }
    if (cursor>=end || cursor>=go->Num) end=0;
}

// ---------------------------------------------------------------- texsync
static const int kTexForcedBit = 8;   // Texture2D +0x7c bit 3
static bool TexIsForced(BYTE* o) { return (*(unsigned*)(o + 0x7c) & kTexForcedBit) != 0; }
static void TexForce(BYTE* o) { *(unsigned*)(o + 0x7c) |= kTexForcedBit; *(DWORD*)(o + 0x88) = 0; }
// Keep only names across ticks. GObjects can change during streaming and GC.
static const int kTexScan = 12288, kTexPackets = 3, kTexQueue = 128;
static const DWORD kTexPeriod = 5000, kTexLifetime = 30000;
static DWORD texWarmAt;
static bool texWarm;
static void TexZoneChanged() {texWarmAt=GetTickCount();texWarm=true;}
static SRWLOCK g_texLock = SRWLOCK_INIT;
struct TexPacket { LONG generation; DWORD at; int size,epoch; char data[1100]; };
static TexPacket g_texRx[kTexQueue];
static unsigned g_texFirst, g_texCount, g_texDropped, g_texParked;
static DWORD g_texOldest;
// Legacy packets have no load line. If a tag is present, accept only the
// canonical positive decimal form directly after @map, never a partial tag.
static int TexLoadTag(const char* buf,int len) {
    const char* end=buf+len;
    const char* mapEnd=(const char*)memchr(buf+11,'\n',len-11);
    if(!mapEnd || mapEnd==buf+11 || mapEnd-buf-11>=96 || mapEnd+1==end)return -1;
    const char* p=mapEnd+1;
    int epoch=0;
    if(*p=='@'){
        if(end-p<8 || memcmp(p,"@load=",6) || p[6]<'1' || p[6]>'9')return -1;
        p+=6;
        while(p<end && *p>='0' && *p<='9'){
            int digit=*p++-'0';
            if(epoch>(2147483647-digit)/10)return -1;
            epoch=epoch*10+digit;
        }
        if(p==end || *p++!='\n' || p==end)return -1;
    }
    // A misplaced second tag must not turn a partial packet into legacy data.
    while((p=(const char*)memchr(p,'@',end-p))!=nullptr){
        if(p[-1]=='\n' || p[-1]==' ' || p[-1]=='\t')return -1;
        ++p;
    }
    return epoch;
}
static void TexSyncQueue(const char* buf, int len) {
    if (!g_texSync || len <= 11 || len >= 1100 || memcmp(buf+6,"@map ",5) || memchr(buf,0,len)) return;
    const LONG generation=g_syncGeneration;
    int epoch=TexLoadTag(buf,len);
    if(epoch<0)return;
    AcquireSRWLockExclusive(&g_texLock);
    DWORD now=GetTickCount();
    if (g_texCount) {
        TexPacket& last=g_texRx[(g_texFirst+g_texCount-1)%kTexQueue];
        if (last.generation==generation && last.size==len && !memcmp(last.data,buf,len)) {
            last.at=now;
            ReleaseSRWLockExclusive(&g_texLock);return;
        }
    }
    if (g_texCount == kTexQueue) {
        g_texDropped++;
        g_texFirst = (g_texFirst + 1) % kTexQueue;
        if(g_texParked)--g_texParked;
        --g_texCount;
    }
    TexPacket& slot = g_texRx[(g_texFirst + g_texCount++) % kTexQueue];
    slot.at=now;slot.generation=generation;slot.size=len;slot.epoch=epoch;
    memcpy(slot.data, buf, len); slot.data[len] = 0;
    ReleaseSRWLockExclusive(&g_texLock);
}
static bool TexPop(char* line,DWORD& at,LONG generation) {
    AcquireSRWLockExclusive(&g_texLock);
    DWORD now=GetTickCount();
    if(g_texParked && now-g_texOldest>=kTexLifetime)g_texParked=0;
    bool ok=false;
    // Park future loads at the front of the same bounded ring. Skip this
    // prefix until a load change or expiry, even as current packets arrive.
    while(g_texParked<g_texCount && generation==g_syncGeneration) {
        TexPacket& packet=g_texRx[(g_texFirst+g_texParked)%kTexQueue];
        if(packet.generation==generation && now-packet.at<kTexLifetime) {
            if(packet.epoch>g_guestLoadedEpoch){
                if(!g_texParked || now-packet.at>now-g_texOldest)g_texOldest=packet.at;
                ++g_texParked;continue;
            }
            if(!packet.epoch || packet.epoch==g_guestLoadedEpoch){
                at=packet.at;
                memcpy(line,packet.data,packet.size+1);ok=true;
            }
        }
        if(g_texParked)packet=g_texRx[g_texFirst];
        g_texFirst = (g_texFirst + 1) % kTexQueue;
        --g_texCount;
        if(ok)break;
    }
    unsigned dropped = g_texDropped; g_texDropped = 0;
    ReleaseSRWLockExclusive(&g_texLock);
    if (dropped) Log("texsync: dropped %u old packets during backlog", dropped);
    return ok;
}
// A positively tagged future load may also be travelling to a different
// map. Only untagged traffic needs the old same-map boundary heuristic.
static void TexFilter(LONG connection,const char* map,bool exclude) {
    size_t len=strlen(map);
    AcquireSRWLockExclusive(&g_texLock);
    if(connection!=g_syncGeneration){ReleaseSRWLockExclusive(&g_texLock);return;}
    unsigned keep=0;
    for (unsigned i=0;i<g_texCount;++i) {
        const TexPacket& packet=g_texRx[(g_texFirst+i)%kTexQueue];
        const char* tag=packet.data+11;
        bool matches=(int)(11+len)<packet.size && tag[len]=='\n' && !memcmp(tag,map,len);
        if(packet.generation!=connection || (packet.epoch && packet.epoch<g_guestLoadedEpoch))continue;
        if(packet.epoch<=g_guestLoadedEpoch && (exclude ? !packet.epoch && matches : !matches))continue;
        if(keep!=i)g_texRx[(g_texFirst+keep)%kTexQueue]=packet;
        ++keep;
    }
    g_texCount=keep;g_texParked=0;
    ReleaseSRWLockExclusive(&g_texLock);
}
struct TexWanted { char name[96]; unsigned number; DWORD at; };
static TexWanted g_texWanted[8192];
static int g_texPending;
static int TexFind(const char* name, unsigned number, bool insert, DWORD now) {
    unsigned hash = 2166136261u ^ number;
    for (const char* q = name; *q; ++q) hash = (hash ^ (unsigned char)*q) * 16777619u;
    int slot = -1;
    // Deletions can leave holes. Check the entire bucket before reusing one.
    for (int i = 0; i < 32; ++i) {
        int k = (hash + i) & 8191;
        TexWanted& w = g_texWanted[k];
        if (!w.name[0]) { if (slot < 0) slot = k; }
        else if (w.number == number && !strcmp(w.name, name)) {
            // Parked packets may be visited out of arrival order.
            if (insert && (LONG)(now-w.at)>0) w.at = now;
            return k;
        }
    }
    if (insert && slot >= 0) {
        TexWanted& w = g_texWanted[slot];
        strcpy_s(w.name, name); w.number = number; w.at = now; ++g_texPending;
        return slot;
    }
    return -1;
}
static void TexForget(TexWanted& w) { w.name[0] = 0; --g_texPending; }

static void TexHostBatch(const TickObjs& t, const char* map, unsigned cls, bool reset, DWORD now) {
    static DWORD completed;
    static int cursor, end, players, total;
    TArr* go = GObj();
    if (reset || players != t.npc) { TexZoneChanged(); end = 0; completed = now - kTexPeriod; players = t.npc; }
    if (g_syncSock == INVALID_SOCKET || !go || !go->Data) return;
    if (!end) {
        if(texWarm && now-texWarmAt>9000) texWarm=false;
        if (now-completed < (texWarm?1250u:kTexPeriod)) return;
        cursor = total = 0; end = go->Num;
    }
    SyncPeer peers[8]; int count = 0;
    EnterCriticalSection(&g_syncCs);
    const DWORD peerTime=GetTickCount();
    const LONG generation=g_syncGeneration;
    const SOCKET socket=g_syncSock;
    for (int i = 0; i < g_syncNPeers && i < 8; ++i)
        if (peerTime - g_syncPeers[i].seen < 10000) peers[count++] = g_syncPeers[i];
    LeaveCriticalSection(&g_syncCs);
    if (!count) { cursor = total = end = 0; return; }
    // 1.1.0 reads each line as "name number". A single @load=N token
    // produces only one conversion, so its parser skips this line.
    char msg[1100]; int header = g_readyEpoch>0 ?
        _snprintf_s(msg,_TRUNCATE,"FOCT1\n@map %s\n@load=%d\n",map,g_readyEpoch) :
        _snprintf_s(msg,_TRUNCATE,"FOCT1\n@map %s\n",map);
    if (header < 0) return;
    int n = header, packets = 0;
    auto flush = [&]() {
        if (n == header) return;
        static unsigned attempts,accepted,bytes;
        static DWORD report;
        EnterCriticalSection(&g_syncCs);
        for (int i=0;i<count && generation==g_syncGeneration && socket==g_syncSock;++i) {
            ++attempts;
            if(o_sendto(socket,msg,n,0,(const sockaddr*)&peers[i].addr,sizeof(sockaddr_in))==n) {
                ++accepted; bytes+=n;
            }
        }
        LeaveCriticalSection(&g_syncCs);
        if(now-report>=5000 || accepted!=attempts) {
            Log("texsync: local sends=%u accepted=%u bytes=%u",attempts,accepted,bytes);
            attempts=accepted=bytes=0; report=now;
        }
        ++packets; n = header;
    };
    int budget = kTexScan;
    while (cursor < end && cursor < go->Num && budget-- > 0) {
        BYTE* o = (BYTE*)go->Data[cursor++];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cls || !IsObjFast(o) ||
            !Rd(o + 0x7c, 0x10) || !TexIsForced(o)) continue;
        char nm[96], entry[112]; unsigned num = 0;
        if (!ObjNameStr(o, nm, sizeof(nm), &num)) continue;
        int len = _snprintf_s(entry, _TRUNCATE, "%s %u\n", nm, num);
        if (len <= 0) continue;
        if (n + len > 1000) {
            flush();
            if (packets == kTexPackets) { --cursor; return; }
        }
        memcpy(msg + n, entry, len); n += len; ++total;
    }
    flush();
    if (cursor >= end || cursor >= go->Num) {
        static int previous = -1;
        if (previous != total) { Log("texsync: host %d forced textures", total); previous = total; }
        completed = now; end = 0;
    }
}
static void TexGuestBatch(const char* map, unsigned cls, bool reset, DWORD now, LONG generation) {
    static int cursor, end;
    static DWORD completed;
    if (reset) { cursor = end = 0; completed = now - 1000; }
    char line[1100]; int overflow = 0;
    DWORD at;
    for (int j = 0; j < 8 && TexPop(line,at,generation); ++j) {
        char* q = line + 6;
        if (strncmp(q,"@map ",5)) continue;
        {
            char* next = strchr(q, '\n'); if (!next) continue;
            *next = 0; if (strcmp(q + 5, map)) continue;
            q = next + 1;
        }
        if(*q=='@')q=strchr(q,'\n')+1; // TexLoadTag validated the complete line.
        while (*q) {
            char* next = strchr(q, '\n'); if (!next) break;
            *next = 0;
            char name[96]; unsigned num;
            if (sscanf_s(q, "%95s %u", name, (unsigned)sizeof(name), &num) == 2 &&
                TexFind(name, num, true, at) < 0) ++overflow;
            q = next + 1;
        }
    }
    if (overflow) Log("texsync: %d names over cache limit", overflow);
    if (!g_texPending) { cursor = end = 0; return; }
    now=GetTickCount(); // A packet may have arrived after the tick began.
    TArr* go = GObj(); if (!go || !go->Data) return;
    if (!end) {
        if (now - completed < 450) return;
        cursor = 0; end = go->Num;
        for (auto& w : g_texWanted) if (w.name[0] && now - w.at >= kTexLifetime) TexForget(w);
    }
    int budget = kTexScan;
    while (g_texPending && cursor < end && cursor < go->Num && budget-- > 0) {
        BYTE* o = (BYTE*)go->Data[cursor++];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cls || !IsObjFast(o) || !Rd(o + 0x7c, 0x10)) continue;
        char nm[96]; unsigned num = 0;
        if (!ObjNameStr(o, nm, sizeof(nm), &num)) continue;
        int k = TexFind(nm, num, false, now);
        if (k < 0) continue;
        if (generation!=g_syncGeneration) return;
        if (now - g_texWanted[k].at < kTexLifetime && !TexIsForced(o)) TexForce(o);
        TexForget(g_texWanted[k]);
    }
    if (!g_texPending || cursor >= end || cursor >= go->Num) { completed = now; end = 0; }
}
static void TickGfxSync(const TickObjs& t) {
    bool blocked=StoryLoadBlocked();
    if(!blocked) TickNetSpeed(t);
    if (!g_texSync || !g_syncOn) return;
    static char lastMap[96] = "";
    static int lastRole = -1;
    static unsigned cls;
    static int lastEpoch;
    static LONG connection;
    static bool restart;
    LONG generation=g_syncGeneration;
    int epoch=t.ngame?g_readyEpoch:g_guestLoadedEpoch;
    if(connection!=generation || epoch!=lastEpoch) {
        // A new socket may receive current packets before its first load
        // announcement. Do not compare that announcement to the old socket.
        if(!restart && lastEpoch && connection==generation && lastRole==2)TexFilter(generation,lastMap,true);
        restart=true;
    }
    connection=generation;lastEpoch=epoch;
    if(blocked)return;
    if(!t.ngame && !g_texPending) {
        AcquireSRWLockShared(&g_texLock);
        bool idle=!g_texCount || (!restart && g_texCount==g_texParked && GetTickCount()-g_texOldest<kTexLifetime);
        ReleaseSRWLockShared(&g_texLock);
        if(idle)return;
    }
    char map[96] = ""; if (t.npc) MapName(t, map, sizeof(map));
    int role = !map[0] ? 0 : t.ngame ? (t.npc >= 2 ? 1 : 0) : 2;
    bool reset = restart || role != lastRole || strcmp(map, lastMap);
    if (reset) {
        if (role==1) {
            AcquireSRWLockExclusive(&g_texLock);
            if(generation==g_syncGeneration)g_texCount=g_texParked=0;
            ReleaseSRWLockExclusive(&g_texLock);
        } else if (role==2) TexFilter(generation,map,false);
        if (g_texPending) { memset(g_texWanted, 0, sizeof(g_texWanted)); g_texPending = 0; }
        cls = 0;
    }
    if (role && !cls) { cls = ClassIdByName("Texture2D"); if (!cls) return; }
    lastRole = role; strcpy_s(lastMap, map);restart=false;
    DWORD now = GetTickCount();
    if (role == 1) TexHostBatch(t, map, cls, reset, now);
    if (role == 2) TexGuestBatch(map, cls, reset, now, generation);
}

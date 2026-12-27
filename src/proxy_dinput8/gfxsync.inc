// gfxsync.inc (owner 2026-10-20: scripted characters without textures and jerky NPC animation on the guest only).
// netspeed (ini, default 1, both sides): UE3 gives a connection 10-20 KB/s by default, too little for a story level
// full of NPCs, so their moves arrive seldom. The net driver's MaxClientRate / MaxInternetClientRate and every
// connection's CurrentNetSpeed are raised to kNetSpeed (checked every 5 s).
// texsync (ini, default 1): on the host the character texture loaders keep the textures of scripted characters fully
// resident (Texture2D +0x7c bit 3, +0x88 = 0, NOTES "UpdateTransformer"); the guest has no such loaders for them. The
// host sends the names of forced textures in bounded passes with a 10 s pause between passes.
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
    DWORD now=GetTickCount();
    TArr* go=GObj();
    if (!go || !go->Data) return;
    if (!end) {
        if (now-last<5000 && t.npc==lastNpc) return;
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
static char g_texRx[kTexQueue][1100];
static unsigned g_texFirst, g_texCount, g_texDropped;
static void TexSyncQueue(const char* buf, int len) {
    if (!g_texSync || len <= 6 || len >= 1100) return;
    AcquireSRWLockExclusive(&g_texLock);
    if (g_texCount) {
        char* last=g_texRx[(g_texFirst+g_texCount-1)%kTexQueue];
        if (last[len]==0 && !memcmp(last,buf,len)) {ReleaseSRWLockExclusive(&g_texLock);return;}
    }
    if (g_texCount == kTexQueue) {
        g_texDropped++;
        g_texFirst = (g_texFirst + 1) % kTexQueue;
        --g_texCount;
    }
    char* slot = g_texRx[(g_texFirst + g_texCount++) % kTexQueue];
    memcpy(slot, buf, len); slot[len] = 0;
    ReleaseSRWLockExclusive(&g_texLock);
}
static bool TexPop(char* line) {
    AcquireSRWLockExclusive(&g_texLock);
    bool ok = g_texCount != 0;
    if (ok) {
        memcpy(line, g_texRx[g_texFirst], 1100);
        g_texFirst = (g_texFirst + 1) % kTexQueue;
        --g_texCount;
    }
    unsigned dropped = g_texDropped; g_texDropped = 0;
    ReleaseSRWLockExclusive(&g_texLock);
    if (dropped) Log("texsync: dropped %u old packets during backlog", dropped);
    return ok;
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
            if (insert) w.at = now;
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
    for (int i = 0; i < g_syncNPeers && i < 8; ++i)
        if (now - g_syncPeers[i].seen < 10000) peers[count++] = g_syncPeers[i];
    LeaveCriticalSection(&g_syncCs);
    if (!count) { cursor = total = end = 0; return; }
    // Older guests ignore the non-numeric header. Current guests reject late packets from another map.
    char msg[1100]; int header = _snprintf_s(msg, _TRUNCATE, "FOCT1\n@map %s\n", map);
    if (header < 0) return;
    int n = header, packets = 0;
    auto flush = [&]() {
        if (n == header) return;
        static unsigned attempts,accepted,bytes;
        static DWORD report;
        for (int i=0;i<count;++i) {
            ++attempts;
            if(o_sendto(g_syncSock,msg,n,0,(const sockaddr*)&peers[i].addr,sizeof(sockaddr_in))==n) {
                ++accepted; bytes+=n;
            }
        }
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
static void TexGuestBatch(const char* map, unsigned cls, bool reset, DWORD now) {
    static int cursor, end;
    static DWORD completed;
    if (reset) { cursor = end = 0; completed = now - 1000; }
    char line[1100]; int overflow = 0;
    for (int j = 0; j < 8 && TexPop(line); ++j) {
        char* q = line + 6;
        if (strncmp(q,"@map ",5)) continue;
        {
            char* next = strchr(q, '\n'); if (!next) continue;
            *next = 0; if (strcmp(q + 5, map)) continue;
            q = next + 1;
        }
        while (*q) {
            char* next = strchr(q, '\n'); if (!next) break;
            *next = 0;
            char name[96]; unsigned num;
            if (sscanf_s(q, "%95s %u", name, (unsigned)sizeof(name), &num) == 2 &&
                TexFind(name, num, true, now) < 0) ++overflow;
            q = next + 1;
        }
    }
    if (overflow) Log("texsync: %d names over cache limit", overflow);
    if (!g_texPending) { cursor = end = 0; return; }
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
        if (now - g_texWanted[k].at < kTexLifetime && !TexIsForced(o)) TexForce(o);
        TexForget(g_texWanted[k]);
    }
    if (!g_texPending || cursor >= end || cursor >= go->Num) { completed = now; end = 0; }
}
static void TickGfxSync(const TickObjs& t) {
    TickNetSpeed(t);
    if (!g_texSync || !g_syncOn) return;
    static char lastMap[96] = "";
    static int lastRole = -1;
    static unsigned cls;
    char map[96] = ""; if (t.npc) MapName(t, map, sizeof(map));
    int role = !map[0] ? 0 : t.ngame ? (t.npc >= 2 ? 1 : 0) : 2;
    bool reset = role != lastRole || strcmp(map, lastMap);
    if (reset) {
        if (lastRole >= 0) {
            AcquireSRWLockExclusive(&g_texLock);
            // The network can see the new map before the game thread. Keep
            // tagged packets during travel, discard legacy packets at the boundary.
            unsigned keep = 0;
            for (unsigned i=0; role!=1 && i<g_texCount; ++i) {
                char* packet = g_texRx[(g_texFirst+i)%kTexQueue];
                if (strncmp(packet+6, "@map ", 5)) continue;
                const char* tag = packet+11;
                size_t len = strcspn(tag,"\n");
                if (role==2 && (strlen(map)!=len || memcmp(tag,map,len))) continue;
                if (keep!=i) memcpy(g_texRx[(g_texFirst+keep)%kTexQueue],packet,1100);
                ++keep;
            }
            g_texCount = keep;
            ReleaseSRWLockExclusive(&g_texLock);
        }
        if (g_texPending) { memset(g_texWanted, 0, sizeof(g_texWanted)); g_texPending = 0; }
        cls = 0;
    }
    if (role && !cls) { cls = ClassIdByName("Texture2D"); if (!cls) return; }
    lastRole = role; strcpy_s(lastMap, map);
    DWORD now = GetTickCount();
    if (role == 1) TexHostBatch(t, map, cls, reset, now);
    if (role == 2) TexGuestBatch(map, cls, reset, now);
}

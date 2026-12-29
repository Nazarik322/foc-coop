// kmirror.inc (owner 2026-10-20, "mirror the script"): the guest runs the same Kismet ops the host runs, found by
// object name in its own copy of the level. Step 1: `kimpulse <OpName_N> [input]` queues an op the way UE3's
// USequence::QueueSequenceOp does: InputLinks[input].bHasImpulse = 1 and the op appended to its parent sequence's
// ActiveSequenceOps; the engine runs it on its next Kismet update. The log tells whether ActivateCount (+0x70) grew.
// Offsets come from reflection (mirror.inc MirrorPropFind); the input link stride is measured from the LinkDesc FStrings.
static MirrorProp g_kpInputs = {}, g_kpParent = {}, g_kpActive = {};
static int g_kpStride = 0;
static bool KpFStr(BYTE* p, char* out, size_t n) {   // FString {wchar_t* Data, int Num, int Max} -> ascii
    out[0] = 0;
    if (!Rd(p, 12)) return false;
    wchar_t* d = *(wchar_t**)p; int num = *(int*)(p + 4), mx = *(int*)(p + 8);
    if (num < 1 || num > 64 || mx < num || !d || !Rd(d, num * 2)) return false;
    size_t k = 0; for (int i = 0; i < num - 1 && k + 1 < n; i++) { if (d[i] < 32 || d[i] > 126) return false; out[k++] = (char)d[i]; }
    out[k] = 0; return d[num - 1] == 0;
}
static bool KpSetup() {
    MirrorPropFind("SequenceOp", "InputLinks", g_kpInputs);
    MirrorPropFind("SequenceObject", "ParentSequence", g_kpParent);
    MirrorPropFind("Sequence", "ActiveSequenceOps", g_kpActive);
    return g_kpInputs.off > 0 && g_kpParent.off > 0 && g_kpActive.off > 0;
}
// stride of SeqOpInputLink: the smallest step at which every entry starts with a readable FString
static int KpStride(TArr* in) {
    if (g_kpStride) return g_kpStride;
    if (in->Num < 2) return 0;
    for (int s = 0x10; s <= 0x60; s += 4) {
        bool ok = true; char t[64];
        for (int i = 0; i < in->Num && ok; i++) ok = KpFStr((BYTE*)in->Data + i * s, t, sizeof(t));
        if (ok) { g_kpStride = s; Log("kmirror: SeqOpInputLink stride 0x%x", s); return s; }
    }
    return 0;
}
static BYTE* KpFindOp(const char* label) {   // "SeqAct_Interp_5373" = name + number
    char want[96]; strncpy_s(want, label, _TRUNCATE);
    char* us = strrchr(want, '_'); if (!us) return nullptr;
    unsigned wantNum = (unsigned)atoi(us + 1) + 1; *us = 0;   // the label shows the internal number - 1 (ObjLabel)
    TArr* go = GObj();
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue;
        char nm[96]; unsigned num = 0;
        if (ObjNameStr(o, nm, sizeof(nm), &num) && num == wantNum && !strcmp(nm, want)) return o;
    }
    return nullptr;
}
// queue `op` with an impulse on input `idx`; returns false when the layout does not check out
static bool KpImpulse(BYTE* op, int idx, const char* why) {
    if (!KpSetup()) { Log("kmirror: offsets not found (InputLinks %d ParentSequence %d ActiveSequenceOps %d)", g_kpInputs.off, g_kpParent.off, g_kpActive.off); return false; }
    TArr* in = (TArr*)(op + g_kpInputs.off);
    if (!Rd(in, 12) || in->Num < 1 || in->Num > 16 || idx < 0 || idx >= in->Num) { Log("kmirror: %s input %d of %d invalid", why, idx, in->Num); return false; }
    int s = in->Num >= 2 ? KpStride(in) : (g_kpStride ? g_kpStride : 0);
    char desc[64] = "?";
    if ((!s && idx != 0) || !in->Data || !KpFStr((BYTE*)in->Data + idx * s, desc, sizeof(desc))) return false;
    BYTE* link = (BYTE*)in->Data + idx * (s ? s : 0);
    BYTE* parent = *(BYTE**)(op + g_kpParent.off);
    if (!IsObjFast(parent)) { Log("kmirror: %s has no parent sequence", why); return false; }
    TArr* act = (TArr*)(parent + g_kpActive.off);
    if (!Rd(act, 12) || act->Num < 0 || act->Num > 4096 || act->Max < act->Num ||
        (act->Max && !act->Data) || (act->Num && !Rd(act->Data, act->Num * sizeof(void*))) ||
        !Rd(link, 16)) return false;
    bool queued = false; for (int i = 0; i < act->Num; i++) if (act->Data[i] == op) queued = true;
    if (!queued) {
        if (act->Num >= act->Max) { void* d = GameRealloc(act->Data, (act->Max + 8) * 4); if (!d) return false; act->Data = (void**)d; act->Max += 8; }
        act->Data[act->Num++] = op;
    }
    *(DWORD*)(link + 0x0c) |= 1;   // Publish only after queue insertion succeeds.
    char on[96]; ObjLabel(op, on, sizeof(on));
    Log("kmirror: %s impulse %s input %d '%s' (count %d, %s)", why, on, idx, desc, *(int*)(op + 0x70), queued ? "already queued" : "queued");
    return true;
}
static BYTE* g_kpWatch = nullptr; static int g_kpWatchCount = 0; static DWORD g_kpWatchAt = 0;
static void KImpulseCommand(const char* args) {
    char name[96] = ""; int idx = 0;
    if (sscanf_s(args, "%95s %d", name, (unsigned)sizeof(name), &idx) < 1) { Log("kimpulse: usage kimpulse <OpName_N> [input]"); return; }
    BYTE* op = KpFindOp(name);
    if (!op) { Log("kimpulse: no object %s", name); return; }
    g_kpWatch = op; g_kpWatchCount = *(int*)(op + 0x70); g_kpWatchAt = GetTickCount();
    KpImpulse(op, idx, "kimpulse");
}
static void TickKMirrorGuest(const TickObjs& t);
static void TickKMirror(const TickObjs& t) {
    TickKMirrorGuest(t);
    if (g_kpWatch && GetTickCount() - g_kpWatchAt > 1000) {
        char on[96]; ObjLabel(g_kpWatch, on, sizeof(on));
        int c = IsObjFast(g_kpWatch) ? *(int*)(g_kpWatch + 0x70) : -1;
        Log("kimpulse: %s ActivateCount %d -> %d (%s)", on, g_kpWatchCount, c, c > g_kpWatchCount ? "RAN" : "did not run");
        g_kpWatch = nullptr;
    }
}

// ---------------------------------------------------------------- the mirror (ini kmirror, default 1)
// Host: every op activation the Kismet tracker sees (trace.inc) is offered to KMirrorHostOp; ops of a whitelisted class
// with a known input are sent to the guests at once ("FOCK1\n<OpLabel> <input> <map>\n"). The input that fired is not kept by
// the engine, so it is inferred: ToggleHidden from the first target's bHidden after the op (hidden = "Hide" 0, else
// "Show" 1); single-input classes use 0. Guest: queued by the network thread, run on the game thread with KpImpulse
// on the op of the same name in its own copy of the level (map label -> op built once per map).
// Not mirrored (logged once per class on the host): everything else, e.g. matinee (already replicated), spawns,
// damage, objectives (server state).
#include <string>
#include <unordered_map>
static int KMirrorInput(BYTE* op, const char* cls) {
    // ForceActorMipsResident: the level keeps the textures of scripted characters fully loaded before a scene; on the
    // server only, so the guest saw them low-res (owner 2026-10-20)
    if (!strcmp(cls, "SeqAct_SetMaterial") || !strcmp(cls, "SeqAct_CameraShake") || !strcmp(cls, "SeqAct_ForceActorMipsResident")) return 0;
    if (!strcmp(cls, "SeqAct_ToggleHidden")) {
        TArr* tg = (TArr*)(op + 0x80);   // SequenceAction.Targets
        if (!Rd(tg, 12) || tg->Num < 1 || tg->Num > 256 || !Rd(tg->Data,4)) return -1;
        BYTE* a = (BYTE*)tg->Data[0]; if (!IsObjFast(a)) return -1;
        return (*(unsigned*)(a + 0x84) & 4) ? 0 : 1;   // Actor.bHidden
    }
    return -1;
}
static void KMirrorHostOp(BYTE* op, const char* cls) {   // trace.inc TickKismetLog, host, game thread
    if (strstr(cls,"Streaming") || !strcmp(cls,"SeqAct_ChangeCollision") || !strcmp(cls,"SeqAct_SetActiveCheckpoint") || !strcmp(cls,"SeqAct_Teleport")) {TexZoneChanged(); TpStreamGuard(cls);}   // SeqAct_SetStreamingState, SeqAct_LevelStreaming, ...
    if (!g_kMirror || g_syncSock == INVALID_SOCKET) return;
    int in = KMirrorInput(op, cls);
    if (in < 0) {
        static char seen[64][48]; static int ns = 0; bool known = false;
        for (int i = 0; i < ns && !known; i++) known = !strcmp(seen[i], cls);
        if (!known && ns < 64) { strncpy_s(seen[ns++], cls, _TRUNCATE); Log("kmirror: host op class %s not mirrored", cls); }
        return;
    }
    char lab[96]; ObjLabel(op, lab, sizeof(lab));
    char map[96]; MapName(g_to, map, sizeof(map));
    if (!lab[0] || map[0] != 'L' || map[1] < '0' || map[1] > '9') return;
    static int sequence;
    sequence=sequence>=2147483647?1:sequence+1;
    char msg[240];
    int n = g_readyEpoch>0 ?
        _snprintf_s(msg,_TRUNCATE,"FOCK1\n%s %d %s %d:%d\n",lab,in,map,g_readyEpoch,sequence) :
        _snprintf_s(msg,_TRUNCATE,"FOCK1\n%s %d %s\n",lab,in,map);
    if (n <= 0) return;
    unsigned attempts=0,ok=0;
    EnterCriticalSection(&g_syncCs);
    for (int i=0;i<g_syncNPeers;i++) if (GetTickCount()-g_syncPeers[i].seen<10000) {
        attempts|=1u<<i;
        if(o_sendto(g_syncSock,msg,n,0,(const sockaddr*)&g_syncPeers[i].addr,sizeof(sockaddr_in))==n) ok|=1u<<i;
    }
    LeaveCriticalSection(&g_syncCs);
    Log("kmirror: host op=%s input=%d attemptedMask=%x acceptedMask=%x",lab,in,attempts,ok);
}
// Network thread validates the text without touching game objects. The game
// thread owns the pending set and the per-label sequence history.
// Never retain a UObject pointer while streamed levels can be unloaded.
struct KmPacket {
    DWORD at; LONG generation;
    char label[96],map[96];
    int input,epoch,sequence;
};
struct KmPending : KmPacket { bool needsScan; };
static KmPacket g_kmRx[256];
static unsigned g_kmHead, g_kmTail;
static void KMirrorQueue(const char* buf, int len) {
    if(!g_kMirror) return;
    char text[240],*fields[4];
    KmPacket pkt={};
    int n=SyncFields(buf,len,text,fields);
    if(n<2 || strlen(fields[0])>=sizeof(pkt.label) || !SyncNatural(fields[1],pkt.input) || pkt.input>1) return;
    strcpy_s(pkt.label,fields[0]);
    if(n>=3) {
        if(strlen(fields[2])>=sizeof(pkt.map)) return;
        strcpy_s(pkt.map,fields[2]);
    }
    if(n>=3 && (pkt.map[0]!='L' || pkt.map[1]<'0' || pkt.map[1]>'9')) return;
    if(n==4 && !SyncOrder(fields[3],pkt.epoch,pkt.sequence)) return;
    EnterCriticalSection(&g_syncCs);
    if (g_kmHead - g_kmTail == 256) ++g_kmTail;
    pkt.at=GetTickCount();pkt.generation=g_syncGeneration;
    g_kmRx[g_kmHead++ % 256]=pkt;
    LeaveCriticalSection(&g_syncCs);
}
static bool KmSameTarget(const KmPacket& a,const KmPacket& b) {
    return a.epoch==b.epoch && !strcmp(a.map,b.map) && !strcmp(a.label,b.label);
}
static bool KmCurrent(const KmPending& p,const char* map) {
    return (!p.epoch || p.epoch==g_guestLoadedEpoch) && !strcmp(p.map,map);
}
static bool KmMatches(BYTE* obj, const KmPending& p) {
    if (!IsObjFast(obj) || !TraceIsSeqOp(obj)) return false;
    char actual[96] = "";
    ObjLabel(obj, actual, sizeof(actual));
    return !strcmp(actual, p.label);
}
static bool KmAllowed(BYTE* obj, const KmPending& p, DWORD now) {
    char cls[96] = "";
    if (!ClassNameOf(obj, cls, sizeof(cls))) return false;
    if (!strcmp(cls, "SeqAct_ToggleHidden")) return p.input == 0 || p.input == 1;
    return p.input == 0 && (!strcmp(cls, "SeqAct_SetMaterial") || !strcmp(cls, "SeqAct_ForceActorMipsResident") ||
        (!strcmp(cls, "SeqAct_CameraShake") && now - p.at <= 1000));
}
static void TickKMirrorGuest(const TickObjs& t) {
    static std::unordered_map<std::string, int> ops;
    static StoryLabelFilter names;
    static char indexedMap[96] = "";
    static KmPending pending[256];
    static KmPacket latest[256];
    static unsigned nextLatest;
    static int count, cursor, end;
    static int indexedSize;
    static DWORD scannedAt, lastTry;
    static int appliedLoad;
    static LONG connection;
    const LONG generation=g_syncGeneration;
    // The first impulse can beat the first snapshot on a new socket. Keep
    // the bounded queue intact until that connection supplies its own epoch.
    if(g_syncOn && g_kMirror && !t.ngame && g_loadedGeneration!=generation) return;
    const bool reconnect=connection!=generation;
    const bool reset=reconnect || (appliedLoad>0 && appliedLoad!=g_guestLoadedEpoch);
    if(reset) {
        int keep=0;
        if(!reconnect) for(int i=0;i<count;++i)
            if(pending[i].epoch && pending[i].epoch>=g_guestLoadedEpoch) pending[keep++]=pending[i];
        count=keep; cursor=end=indexedSize=0; scannedAt=lastTry=0; indexedMap[0]=0; ops.clear();
        if(reconnect) {nextLatest=0;memset(latest,0,sizeof(latest));}
    }
    connection=generation;appliedLoad=g_guestLoadedEpoch;
    KmPacket batch[16]; int received = 0;
    EnterCriticalSection(&g_syncCs);
    if (!g_syncOn || !g_kMirror || t.ngame > 0) g_kmTail = g_kmHead;
    // Invalidate untagged traffic across the entire old batch, including
    // entries beyond this frame's 16-message dispatch budget.
    if(reset && generation==g_syncGeneration) for(unsigned i=g_kmTail;i!=g_kmHead;++i) {
        KmPacket& pkt=g_kmRx[i%256];
        if(!pkt.epoch) pkt.label[0]=0;
    }
    while (g_kmTail != g_kmHead && received < 16 && generation==g_syncGeneration) {
        const KmPacket& pkt=g_kmRx[g_kmTail++ % 256];
        if(pkt.generation!=generation || !pkt.label[0] ||
           (pkt.epoch && pkt.epoch<g_guestLoadedEpoch)) continue;
        batch[received++]=pkt;
    }
    LeaveCriticalSection(&g_syncCs);
    if (!g_syncOn || !g_kMirror || t.ngame > 0) {
        count = end = 0; indexedMap[0] = 0;
        return;
    }
    if (!received && !count) return;
    DWORD now = GetTickCount();
    if (!received && !end && now - lastTry < 250) return;
    char map[96]; MapName(t, map, sizeof(map));
    bool story = map[0] == 'L' && map[1] >= '0' && map[1] <= '9';
    if (strcmp(map, indexedMap)) {
        // A streaming frame may have no map name. Invalidate object lookups,
        // but retire old requests only after the next map is known. A future
        // epoch can already be queued for a later load of the same chapter.
        if(map[0]) {
            int keep = 0;
            for (int i = 0; i < count; ++i)
                if (pending[i].epoch>g_guestLoadedEpoch || strcmp(pending[i].map,indexedMap))
                    pending[keep++] = pending[i];
            count = keep;
            strncpy_s(indexedMap, map, _TRUNCATE);
        }
        ops.clear(); end = 0; scannedAt = now - 1500;
    }
    bool ready = false;
    for (int i = 0; story && !StoryLoadBlocked() && i < t.npc; ++i)
        if (IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i]) && PawnOf(t.pc[i])) { ready = true; break; }
    for (int i = 0; i < received; ++i) {
        KmPending p={};
        static_cast<KmPacket&>(p)=batch[i];
        if(!p.map[0]) {
            if(!ready) continue;
            strncpy_s(p.map,map,_TRUNCATE);
        }
        if(p.sequence) {
            KmPacket* last=nullptr;
            for(auto& seen:latest) if(KmSameTarget(p,seen)) {last=&seen;break;}
            if(last && p.sequence<=last->sequence) continue;
            if(!last) last=&latest[nextLatest++%256];
            *last=p;
        }
        // Only the most recent visibility/material state matters while loading.
        int j = 0;
        while(j<count && !KmSameTarget(pending[j],p)) ++j;
        // A positive index only proves uniqueness at the time of its scan.
        // Recheck the next request even if a package reused an existing slot
        // without changing GObjects.Num. Coalesce arrivals in the same scan.
        p.needsScan=j<count ? pending[j].needsScan : true;
        if (j == 256) {
            memmove(pending, pending + 1, 255 * sizeof(*pending)); j = 255;
        } else if (j == count) ++count;
        pending[j] = p;
    }
    // Scan in slices, including while a retry is waiting. Do not retain an
    // old object's address when the engine reuses its slot between frames.
    TArr* go = GObj();
    if (!go || !go->Data || go->Num<=0) return;
    if(end && go->Num>end) {
        indexedSize=end=go->Num;
    } else if(indexedSize!=go->Num) {
        indexedSize=go->Num; end=0; ops.clear(); scannedAt=now-1500;
    }
    if (ready && !end) {
        bool scan=false;
        for (int i = 0; i < count; ++i) {
            if(!KmCurrent(pending[i],map)) continue;
            auto indexed = ops.find(pending[i].label);
            bool hit=indexed!=ops.end() && indexed->second>=0;
            // Only a previously attempted lookup should wait for streamed
            // assets. An unrelated cooldown can outlast a camera impulse.
            if(pending[i].needsScan || (!hit && now-scannedAt>=1500)) {scan=true;break;}
        }
        if(scan) {
            ops.clear(); cursor=0; end=go->Num; names={};
            for(int i=0;i<count;++i) if(KmCurrent(pending[i],map)) {
                names.add(pending[i].label);
                ops.emplace(pending[i].label,-1);
                pending[i].needsScan=false;
            }
        }
    }
    if (ready && end) {
        int budget = 8192;
        while (cursor < end && cursor < go->Num && budget-- > 0) {
            int idx = cursor++;
            BYTE* o = (BYTE*)go->Data[idx];
            if (!o || !names.possible(o) || !TraceIsSeqOp(o)) continue;
            char lab[96] = ""; ObjLabel(o, lab, sizeof(lab));
            auto requested=ops.find(lab);
            if(requested!=ops.end()) requested->second=requested->second==-1 ? idx : -2;
        }
        if (cursor >= end || cursor >= go->Num) { end = 0; scannedAt = now; }
        else if (!received && now - lastTry < 250) return;
    }
    lastTry = now;
    int keep = 0, budget = 16;
    for (int i = 0; i < count; ++i) {
        KmPending& p = pending[i];
        if (now - p.at >= 30000) { Log("kmirror: expired %s on %s", p.label, p.map); continue; }
        // A streamed package can reuse the same label. Wait for the full
        // scan and retry ambiguous labels once a package has unloaded.
        if (ready && !end && !p.needsScan && budget && KmCurrent(p,map) && generation==g_syncGeneration) {
            auto it = ops.find(p.label);
            if (it != ops.end() && it->second >= 0) {
                int slot = it->second;
                BYTE* o = slot >= 0 && slot < go->Num ? (BYTE*)go->Data[slot] : nullptr;
                if (!KmMatches(o, p)) ops.erase(it);
                else if (!KmAllowed(o, p, now)) continue;
                else {
                    --budget;
                    if (KpImpulse(o, p.input, "guest mirror")) continue;
                }
            }
        }
        pending[keep++] = p;
    }
    count = keep;
    if (!count) end = 0;
}

// tp.inc (lane tp, B15): teleport a guest's pawn next to the host pawn with the native AActor::SetLocation.
// ghidra 0x93c9d0 = AActor::SetLocation(FVector*) (thiscall, ecx = the pawn UObject itself, ret 4) -> FarMoveActor with
// collision checks, so it can return 0 when the destination is blocked: a few offsets above/around the target are tried.
// Runs on the game thread only (TickRescue and the `tpg` test command). Ini key `tpsync`.
// g_tpSync (ini tpsync) is declared in dinput8.cpp
static int g_tpVelOff = 0xfc;   // Actor.Velocity (props Velocity: StructProperty offset 0xfc, after Location 0xe4 and Rotation 0xf0)

static void SceneClientMove(BYTE* pc, BYTE* p);
static bool SceneScripted(BYTE* pc);
struct TpTrack {
    BYTE* pc;
    BYTE* pawn;
    Movement::Trail trail;
    Movement::Drift drift;
};
static TpTrack tracks[16];
static DWORD rallyStart, rallyLast, rallySeen, barrierChangedAt;
static bool rallyPending;
static BYTE* rallyLeader;
static DWORD rallyLeaderAt;
static BYTE* rallyPawn;
static BYTE* doorAnchor;
static float doorStart[3];
static DWORD doorAt;
static bool panelActivated;
static unsigned routeGeneration;
static DWORD collisionAt;
static bool TpLoading() { return g_waitingGuest || g_loadFailed; }
static bool TpLeaderActive(const TickObjs& t,DWORD now) {
    return rallyLeader && now-rallyLeaderAt<18000 && InList(rallyLeader,t.pc,t.npc) &&
        IsObjFast(rallyLeader) && IsObjFast(rallyPawn) && PawnOf(rallyLeader)==rallyPawn;
}
static void TpPrefer(BYTE* pc) {
    rallyLeader=pc; rallyLeaderAt=GetTickCount();
    rallyPawn=PawnOf(pc); doorAnchor=nullptr; panelActivated=false;
}
static TpTrack* TpFind(BYTE* pawn) {
    if (pawn) for (auto& s : tracks) if (s.pawn==pawn) return &s;
    return nullptr;
}
static void TpSample(const TickObjs& t) {
    static BYTE* world = nullptr;
    static int epoch=-1;
    BYTE* active=t.ngame && t.npc>=2 && !TpLoading() ? t.game[0] : nullptr;
    if (active!=world || epoch!=g_readyEpoch) {
        epoch=g_readyEpoch;
        ++routeGeneration;
        rallyLast=collisionAt=0; panelActivated=false; rallyPawn=nullptr;
        memset(tracks,0,sizeof(tracks));
        world=active; rallyPending=false; rallyLeader=nullptr; doorAnchor=nullptr; barrierChangedAt=0;
        if (g_gpCsInit) {
            EnterCriticalSection(&g_gpCs);
            memset(g_gp,0,sizeof(g_gp));
            LeaveCriticalSection(&g_gpCs);
        }
    }
    if (!active) return;
    DWORD now=GetTickCount();
    // Match all returning pairs before filling new slots. Inserting a new
    // controller first must not evict the trails/cooldowns of everyone else.
    for (auto& s:tracks) if(s.pc && !InList(s.pc,t.pc,t.npc)) s={};
    for (int i=0;i<t.npc && i<16;++i) {
        BYTE* pc=t.pc[i]; if(!IsObjFast(pc)) continue;
        BYTE* pawn=PawnOf(pc);
        if(tracks[i].pc==pc && tracks[i].pawn==pawn) continue;
        for(int j=0;j<16;++j) if(tracks[j].pc==pc && tracks[j].pawn==pawn) {
            TpTrack spare=tracks[j]; tracks[j]=tracks[i]; tracks[i]=spare; break;
        }
    }
    for (int i=0;i<16;++i) {
        BYTE* pc=i<t.npc && IsObjFast(t.pc[i]) ? t.pc[i] : nullptr;
        BYTE* pawn=pc ? PawnOf(pc) : nullptr;
        TpTrack& s=tracks[i];
        if (s.pc!=pc || s.pawn!=pawn) { s={}; s.pc=pc; s.pawn=pawn; }
        if (IsObjFast(pawn)) {
            s.trail.sample(LocOf(pawn),now);
            // A respawn, a large position jump or a gap in sampling
            // invalidates our evidence of crossing this particular barrier.
            if (pawn==doorAnchor && s.trail.count<2) doorAnchor=nullptr;
        }
    }
}
static bool TpStable(BYTE* p) {
    TpTrack* s=TpFind(p);
    return s && IsObjFast(p) && IsObjFast(s->pc) && !SceneScripted(s->pc) &&
        s->trail.stable(LocOf(p),GetTickCount());
}
static bool TpAnyCinematic() {
    for (int a = 0; a < g_to.npc; a++) {
        BYTE* pc = g_to.pc[a];
        if (IsObjFast(pc) && Rd(pc + 0x360, 4) && (*(DWORD*)(pc + 0x360) & 0x20000)) return true;
    }
    return false;
}
// Native SetLocation on `pawn`; true when the call returned nonzero. Never called with a null / invalid pawn.
static bool TpNativeSetLocation(BYTE* pawn, float* dest) {
    if (!IsObjFast(pawn) || !Movement::Valid(dest)) return false;
    static BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    float v[3] = {dest[0], dest[1], dest[2]};
    DWORD r = 0;
    __try { r = CallThis3(base + (0x93c9d0 - 0x400000), pawn, (DWORD)(UINT_PTR)v, 0, 0); }
    __except (EXCEPTION_EXECUTE_HANDLER) { Log("tp: SetLocation raised %08lx", GetExceptionCode()); return false; }
    return (r & 0xff) != 0;
}
static float TpDist(const float* a, const float* b) { float dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2]; return sqrtf(dx * dx + dy * dy + dz * dz); }
// Move `guest` next to `host`. off = explicit offset from the host pawn (nullptr = try a list). Returns true when the
// engine accepts the landing. Never retry a successful move at a different offset.
static bool TpGuestReport(BYTE*,GuestPos*);
static bool TpTravelReady(TpTrack* s,DWORD now) {
    if (!s || !IsObjFast(s->pc) || !IsObjFast(s->pawn) || PawnOf(s->pc)!=s->pawn ||
        !PawnAlive(s->pc) || SceneScripted(s->pc) || TpLoading()) return false;
    if (IsLocalPC(s->pc)) return true;
    GuestPos r;
    return TpGuestReport(s->pawn,&r) && now-r.at<=800 && !r.cine &&
        strcmp(r.st,"AnimControl") && strcmp(r.st,"InputDisabled") &&
        TpDist(LocOf(s->pawn),r.p)<1500.f;
}
static bool TpCanAnchor(BYTE* pawn) {
    return TpStable(pawn) && TpTravelReady(TpFind(pawn),GetTickCount());
}
// Only a confirmed interaction followed by a collision change can reduce
// the normal rally distance. Require a stalled follower and an observed
// forward route on the activator's side after that change.
static bool TpCloseReady(TpTrack* track,DWORD now) {
    if (!TpTravelReady(track,now) || !TpStable(track->pawn)) return false;
    GuestPos report;
    return IsLocalPC(track->pc) || (TpGuestReport(track->pawn,&report) &&
        now-report.at<=400 && TpDist(LocOf(track->pawn),report.p)<=160.f);
}
static bool TpDoorRoute(TpTrack* anchor,TpTrack* target,DWORD now) {
    if (!doorAnchor || !anchor || anchor->pawn!=doorAnchor || now-doorAt<1400 ||
        now-doorAt>8000 || !TpCloseReady(anchor,now) || !TpCloseReady(target,now)) return false;
    float* a=LocOf(anchor->pawn);
    float* b=LocOf(target->pawn);
    if (fabsf(a[2]-b[2])>100.f || fabsf(a[2]-doorStart[2])>65.f ||
        TpDist(a,doorStart)<620.f || TpDist(a,b)-TpDist(doorStart,b)<500.f) return false;
    for (unsigned i=0;i<target->trail.count;i++) {
        const auto& q=target->trail.at(i);
        if (TpDist(q.xyz,b)>100.f) return false;
        if (now-q.at>=1400) return true;
    }
    return false;
}
static bool TpSpotOccupied(const float* d,BYTE* target) {
    for(const auto& other:tracks) if(other.pawn!=target && IsObjFast(other.pawn) &&
            TpDist(d,LocOf(other.pawn))<265.f) return true;
    return false;
}
static bool TpHasRescuePoint(const TpTrack* anchor,BYTE* target,DWORD now) {
    float point[3];
    for(unsigned i=0;anchor->trail.previous(LocOf(anchor->pawn),now,point,i,true);++i)
        if(!TpSpotOccupied(point,target)) return true;
    return false;
}
static bool TpGuestNear(BYTE* host, BYTE* guest, const float* off, const char* why) {
    if (!IsObjFast(host) || !IsObjFast(guest) || host == guest) return false;
    if (TpAnyCinematic()) { Log("tp: %s skipped, a cutscene is running", why); return false; }
    float h[3]; memcpy(h, LocOf(host), 12);
    float before[3]; memcpy(before, LocOf(guest), 12);
    TpTrack* anchor=TpFind(host);
    TpTrack* target=TpFind(guest);
    if (!target || !IsObjFast(target->pc) || !Movement::Valid(before) || !Movement::Valid(h)) return false;
    DWORD stamp=GetTickCount();
    if (!off && (!TpStable(host) || SceneScripted(target->pc) || target->trail.cooling(stamp))) return false;
    if (!off && storyActivity.focused(stamp) && strcmp(why,"rescue")) return false;
    bool rescue=!strcmp(why,"rescue");
    if (!off && !TpTravelReady(anchor,stamp)) return false;
    if (!off && rescue && !TpHasRescuePoint(anchor,guest,stamp)) {
        // With three or four participants, the highest survivor can be
        // motionless at spawn. Use another verified trail instead of a
        // guessed offset or a landing already occupied by a prior rescue.
        TpTrack* best=nullptr;
        for(auto& candidate:tracks) {
            if(&candidate==anchor || &candidate==target || !TpCanAnchor(candidate.pawn)) continue;
            float z=LocOf(candidate.pawn)[2];
            if(z-before[2]<1500.f || (best && z<=LocOf(best->pawn)[2])) continue;
            if(TpHasRescuePoint(&candidate,guest,stamp)) best=&candidate;
        }
        if(!best) return false;
        anchor=best; host=anchor->pawn; memcpy(h,LocOf(host),12);
    }
    if (!off && !TpTravelReady(target,stamp)) {
        // A falling guest can lose its local map or position stream. Only
        // sustained server-side descent may relax the target report check.
        if (!rescue || PawnOf(target->pc)!=guest || !PawnAlive(target->pc) ||
            h[2]-before[2]<1500.f || SceneScripted(target->pc)) return false;
        GuestPos report;
        if (TpGuestReport(guest,&report) && stamp-report.at<800 &&
            (report.cine || !strcmp(report.st,"AnimControl") || !strcmp(report.st,"InputDisabled"))) return false;
    }
    bool ok=false;
    // Use actual recent positions along the same route. A free spot at an
    // arbitrary offset can be behind a wall or over a ledge.
    int attempts=0;
    bool door=!strcmp(why,"door");
    bool group=!strcmp(why,"rally") || !strncmp(why,"scene ",6);
    float tried[3][3]={};
    for (unsigned i=0;i<(off?1u:Movement::Trail::capacity) && attempts<3;++i) {
        float d[3];
        if (off) { for(int j=0;j<3;j++) d[j]=h[j]+off[j]; }
        else {
            unsigned sampled=0;
            if (!anchor->trail.previous(h,stamp,d,i,door || rescue || group,&sampled)) break;
            if (door) {
                bool recent=stamp-sampled<stamp-doorAt;
                if (!recent || TpDist(d,doorStart)<280.f || TpDist(d,h)+80.f>TpDist(d,before) ||
                    TpDist(d,before)<TpDist(doorStart,before)+200.f) continue;
            }
            bool occupied=TpSpotOccupied(d,guest);
            // Waiting can leave many copies of one blocked location.
            for(int j=0;j<attempts;++j) if(TpDist(tried[j],d)<35.f) occupied=true;
            if (occupied) continue;
        }
        memcpy(tried[attempts++],d,12);
        bool ret = TpNativeSetLocation(guest, d);
        float* now = LocOf(guest);
        float err = TpDist(now, d);
        Log("tp: %s try %d dest (%.0f,%.0f,%.0f) ret=%d now (%.0f,%.0f,%.0f) err=%.0f", why, i, d[0], d[1], d[2], (int)ret, now[0], now[1], now[2], err);
        if (!ret && TpDist(now,before)>1.f) break;
        if (ret) {
            ok = err < 100.0f && Movement::Valid(now);
            if (!ok) Log("tp: unexpected engine landing, no further relocation");
            break;
        }
    }
    if (ok && g_tpVelOff > 0 && Rd(guest + g_tpVelOff, 12)) memset(guest + g_tpVelOff, 0, 12);
    if (ok) SceneClientMove(target->pc,guest);
    Log("tp: %s guest %p (%.0f,%.0f,%.0f) -> (%.0f,%.0f,%.0f), host %p (%.0f,%.0f,%.0f) dist %.0f %s", why, guest, before[0], before[1], before[2],
        LocOf(guest)[0], LocOf(guest)[1], LocOf(guest)[2], host, h[0], h[1], h[2], TpDist(LocOf(guest), h), ok ? "OK" : "FAILED");
    return ok;
}
// Only consume reports for an unambiguous current PlayerID, even with one guest.
static bool TpGuestReport(BYTE* gp, GuestPos* out) {
    if (!IsObjFast(gp)) return false;
    TpTrack* track=TpFind(gp);
    if (!track || !IsObjFast(track->pc) || IsLocalPC(track->pc)) return false;
    int pid = PriPlayerId(track->pc);
    for (int i=0; i<g_to.npc; ++i) {
        BYTE* other=g_to.pc[i];
        if (other!=track->pc && IsObjFast(other) && PriPlayerId(other)==pid) return false;
    }
    DWORD now = GetTickCount(); bool found = false;
    if (pid >= 0 && g_gpCsInit) {
        EnterCriticalSection(&g_gpCs);
        for (int i = 0; i < 8; i++) if (g_gp[i].at && g_gp[i].pid == pid && now - g_gp[i].at <= 2000) { *out = g_gp[i]; found = true; }
        LeaveCriticalSection(&g_gpCs);
    }
    return found;
}
// Host: distance between the guest pawn on the server and where the guest sees it; -1 = unknown.
static bool StoryGuestCine(BYTE* pc,int* cine) {
    GuestPos report;
    if(!TpGuestReport(PawnOf(pc),&report) || GetTickCount()-report.at>800) return false;
    *cine=report.cine;
    return true;
}
static float TpGuestDesync(BYTE* gp) {
    GuestPos r; if (!TpGuestReport(gp, &r)) return -1.0f;
    return TpDist(LocOf(gp), r.p);
}
// Teleports of a guest only while server and guest agree on where it is: moving a pawn the guest sees 40000 uu away
// dropped the guest to the main menu (owner 2026-10-20). reconcile fixes the disagreement first.
static bool TpGuestConsistent(BYTE* gp, const char* why) {
    float d = TpGuestDesync(gp);
    if (d < 0 || !std::isfinite(d) || d > 1500.0f) return false;
    return true;
}
// Host pawn = the local controller's pawn (host side only).
static BYTE* TpHostPawn() {
    for (int a = 0; a < g_to.npc; a++) if (IsObjFast(g_to.pc[a]) && IsLocalPC(g_to.pc[a])) return PawnOf(g_to.pc[a]);
    return nullptr;
}
// `tpg [dx dy dz]` (foc_cmd.txt, host, game thread): teleport every guest pawn next to the host pawn.
static void TpGuestCommand(const char* args) {
    if (!g_tpSync) { Log("tpg: tpsync is off"); return; }
    BYTE* host = TpHostPawn();
    if (!host) { Log("tpg: host has no pawn"); return; }
    float o[3]; bool have = sscanf_s(args, "%f %f %f", &o[0], &o[1], &o[2]) == 3;
    int moved = 0;
    for (int a = 0; a < g_to.npc; a++) {
        BYTE* pc = g_to.pc[a];
        if (!IsObjFast(pc) || IsLocalPC(pc)) continue;
        BYTE* pawn = PawnOf(pc);
        if (!pawn) { Log("tpg: guest has no pawn"); continue; }
        if (!TpGuestConsistent(pawn, "tpg")) continue;
        if (TpGuestNear(host, pawn, have ? o : nullptr, "tpg")) moved++;
    }
    Log("tpg: %d guest(s) moved", moved);
}
// `tph dx dy dz` (host, test command): move the host's own pawn by an offset (rescue test for a falling host).
static void TpHostCommand(const char* args) {
    BYTE* host = TpHostPawn();
    if (!host) { Log("tph: host has no pawn"); return; }
    float o[3]; if (sscanf_s(args, "%f %f %f", &o[0], &o[1], &o[2]) != 3) { Log("tph: usage tph dx dy dz"); return; }
    float* l = LocOf(host); float d[3] = {l[0] + o[0], l[1] + o[1], l[2] + o[2]};
    bool ok = TpNativeSetLocation(host, d);
    Log("tph: host pawn -> (%.0f,%.0f,%.0f) ret=%d now (%.0f,%.0f,%.0f)", d[0], d[1], d[2], (int)ok, LocOf(host)[0], LocOf(host)[1], LocOf(host)[2]);
}

// tpfollow (ini, default on, host): a scripted move of the host (Kismet teleport, scene change) left the guest behind
// with no way to follow (owner 2026-10-20). A jump of the host pawn by more than kFollowJump uu between two ticks
// (~200 ms; walking, driving and flying stay far below) marks a scripted move. One second later, when the host stands
// there (not falling) and no cutscene runs, every guest farther than kFollowDist uu is teleported next to the host.
// A rescue move of the host lands next to a guest, so nothing follows then.
static const float kFollowJump = 2500.0f, kFollowDist = 3000.0f;
static void TickTpFollow(const TickObjs& t) {
    static BYTE* lastPawn = nullptr; static float last[3]; static float jumpZ = 0; static DWORD pendingAt = 0, pendingSince = 0;
    static unsigned generation=0;
    if (generation!=routeGeneration) { generation=routeGeneration; lastPawn=nullptr; pendingAt=0; }
    if (!g_tpFollow || !g_tpSync || t.npc < 2 || TpLoading()) { lastPawn = nullptr; pendingAt = 0; return; }
    BYTE* host = nullptr;
    for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) host = PawnOf(t.pc[a]);
    if (!IsObjFast(host)) { lastPawn = nullptr; pendingAt = 0; return; }
    float* l = LocOf(host);
    if (host != lastPawn) { lastPawn = host; memcpy(last, l, 12); pendingAt = 0; return; }   // new pawn (respawn, checkpoint)
    float jump = TpDist(l, last); memcpy(last, l, 12);
    DWORD now = GetTickCount();
    TpTrack* recent=TpFind(host);
    if ((recent && recent->trail.cooling(now)) ||
        (TpLeaderActive(t,now) && rallyPawn!=host)) {
        // A rescue or a move TO the guest is not a script teleport.
        pendingAt=0; return;
    }
    if (jump > kFollowJump) {
        Log("tpfollow: host pawn jumped %.0f uu to (%.0f,%.0f,%.0f)", jump, l[0], l[1], l[2]);
        rallyPending=true; rallyStart=rallySeen=now; pendingAt = now + 3000; pendingSince = now; jumpZ = l[2];   // 3 s on the new spot: a scene can end over a void (2026-10-20)
    }
    if (!pendingAt || (LONG)(now - pendingAt) < 0) return;
    if (jumpZ - l[2] > 400.0f) { Log("tpfollow: host is falling after the jump, guests stay"); pendingAt = 0; return; }
    if (TpAnyCinematic() && now - pendingSince < 120000) return;   // follow after the cutscene
    pendingAt = 0;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a];
        if (!IsObjFast(pc) || IsLocalPC(pc)) continue;
        BYTE* pawn = PawnOf(pc);
        if (!IsObjFast(pawn)) continue;
        float d = TpDist(LocOf(pawn), l);
        if (d > kFollowDist && TpGuestConsistent(pawn, "tpfollow")) { Log("tpfollow: guest pawn %p is %.0f uu away, moving it next to the host", pawn, d); TpGuestNear(host, pawn, nullptr, "tpfollow"); }
    }
}

// leash (ini, default on, host): owner 2026-10-20 - in chapter 1 a scripted door closed behind the host and the guest
// was locked out with no other way through. A guest farther than kLeashDist uu from the host that has not moved more
// than 300 uu for kLeashSec seconds (stuck, not just exploring) while no cutscene runs is teleported next to the host.
static const float kLeashDist = 4000.0f;
static const DWORD kLeashSec = 10;
// Streaming and checkpoint events also fire during normal exploration.
// A player running to the next pickup must not be pulled back every few
// seconds just because the other player activated an unrelated trigger.
static bool TpWaitingBehind(TpTrack* track,DWORD now) {
    if(!TpCloseReady(track,now)) return false;
    float* pos=LocOf(track->pawn);
    for(unsigned i=0;i<track->trail.count;++i) {
        const auto& q=track->trail.at(i);
        if(TpDist(pos,q.xyz)>150.f) return false;
        if(now-q.at>=1500) return true;
    }
    return false;
}
static void TickRally(const TickObjs& t) {
    if (!rallyPending) return;
    DWORD now=GetTickCount();
    if (!g_streamGuard || !g_tpSync || t.npc<2 || !t.ngame || now-rallySeen>18000) {
        rallyPending=false; return;
    }
    if (now-rallyStart<600 || now-rallyLast<400 || TpAnyCinematic() || g_waitingGuest || g_loadFailed) return;
    rallyLast=now;
    BYTE* host=TpHostPawn();
    if (TpLeaderActive(t,now)) {
        // Wait for the activator to stop moving before choosing a landing.
        // Pulling them backwards can put everyone behind a closed door.
        host=PawnOf(rallyLeader);
    }
    if (!TpCanAnchor(host)) return;
    float separation=barrierChangedAt && now-barrierChangedAt<6000?1200.f:1800.f;
    for (int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if (!IsObjFast(pc)) continue;
        BYTE* pawn=PawnOf(pc);
        if (!IsObjFast(pawn) || pawn==host) continue;
        float gap=TpDist(LocOf(host),LocOf(pawn));
        bool door=gap<1800.f && host==doorAnchor && now-doorAt<=8000;
        if (door) {
            if (gap<720.f || !TpDoorRoute(TpFind(host),TpFind(pawn),now)) continue;
        } else {
            if(gap<separation) continue;
            // Separate floors and long corridors are normal during traversal.
            // TickRescue handles sustained falls independently.
            if(!TpWaitingBehind(TpFind(pawn),now)) continue;
        }
        if (TpGuestNear(host,pawn,nullptr,door?"door":"rally")) Log("rally: recovered slot index=%d",i);
    }
}
static void TickLeash(const TickObjs& t) {
    TickRally(t);
    static BYTE* lp[16]; static float lpos[16][3]; static DWORD lsince[16];
    static unsigned generation=0;
    if(generation!=routeGeneration) { generation=routeGeneration; memset(lp,0,sizeof(lp)); }
    if (!g_leash || !g_tpSync || t.npc < 2 || TpLoading() || TpLeaderActive(t,GetTickCount()) || TpAnyCinematic()) { memset(lp,0,sizeof(lp)); return; }
    BYTE* host = nullptr;
    for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) host = PawnOf(t.pc[a]);
    if (!IsObjFast(host)) return;
    DWORD now = GetTickCount();
    for (int a = 0; a < t.npc && a < 16; a++) {
        BYTE* pc = t.pc[a]; if (!IsObjFast(pc) || IsLocalPC(pc)) continue;
        BYTE* gp = PawnOf(pc); if (!IsObjFast(gp)) { lp[a] = nullptr; continue; }
        float* g = LocOf(gp);
        if (lp[a] != gp || TpDist(g, lpos[a]) > 300.0f) { lp[a] = gp; memcpy(lpos[a], g, 12); lsince[a] = now; continue; }
        float d = TpDist(g, LocOf(host));
        if (d < kLeashDist) { lsince[a] = now; continue; }
        if (now - lsince[a] < kLeashSec * 1000) continue;
        if (!TpGuestConsistent(gp, "leash")) continue;
        Log("leash: guest pawn %p stuck %.0f uu from the host for %lu s, moving it next to the host", gp, d, kLeashSec);
        TpGuestNear(host, gp, nullptr, "leash");
        memcpy(lpos[a], LocOf(gp), 12); lsince[a] = now;
    }
}

// Reconcile only after sustained divergence from distinct reports. The server
// remains authoritative. Never relocate the server pawn to an unverified point.
static void TickReconcile(const TickObjs& t) {
    if (!g_reconcile || !g_tpSync || t.npc<2) return;
    DWORD now=GetTickCount();
    for (auto& s : tracks) {
        if (!IsObjFast(s.pc) || IsLocalPC(s.pc) || !IsObjFast(s.pawn)) continue;
        GuestPos r;
        if (TpLoading() || !PawnAlive(s.pc) || PawnOf(s.pc)!=s.pawn ||
            s.trail.cooling(now) || !TpStable(s.pawn) || !TpGuestReport(s.pawn,&r) ||
            now-r.at>800 || r.cine || !strcmp(r.st,"AnimControl") || !strcmp(r.st,"InputDisabled") ||
            TpAnyCinematic()) {
            s.drift={};
            continue;
        }
        float d=TpDist(LocOf(s.pawn),r.p);
        if (!s.drift.sustained(r.at,d>=1500.f)) continue;
        Log("reconcile: client correction for player %d, drift %.0f",r.pid,d);
        SceneClientMove(s.pc,s.pawn);
    }
}

// streamguard (ini, default on, host): when the level script changes the streamed sublevels while the players are far
// apart, the player behind is moved to the one ahead before its floor unloads (2026-10-20: the guest ran ahead, the
// host's area unloaded, the host fell, the rescue put it next to the guest and the next scene - which moves the pawn
// relative to where the script expects it - ended over a void). Prefer the recent panel activator, otherwise the host.
static void TpStreamGuard(const char* opClass) {
    if (!g_tpSync || !g_to.ngame || g_to.npc<2 || TpLoading()) return;
    DWORD now=GetTickCount();
    bool collision=!strcmp(opClass,"SeqAct_ChangeCollision");
    bool travel=!strcmp(opClass,"SeqAct_Teleport") || !strcmp(opClass,"SeqAct_FlushLevelStreaming");
    if (collision || travel) {
        // Pre-barrier positions may now be behind a closed door or over
        // unloaded geometry. Keep cooldowns but never reuse these positions.
        ++routeGeneration;
        for(auto& track:tracks) {
            track.trail.count=0; track.drift={};
            if(IsObjFast(track.pawn)) track.trail.sample(LocOf(track.pawn),now);
        }
        collisionAt=collision?now:0; doorAnchor=nullptr;
        if(travel) panelActivated=false;
    }
    if(!g_streamGuard) return;
    if(!rallyPending || now-rallySeen>18000) rallyStart=now;
    if(!strcmp(opClass,"SeqAct_ChangeCollision") || !strcmp(opClass,"SeqAct_FlushLevelStreaming"))
        barrierChangedAt=now;
    bool interaction=!strcmp(opClass,"interaction");
    if (interaction) panelActivated=true;
    // Kismet operations are polled in object-table order. In the same tick
    // the collision may be encountered before its activating panel.
    if (collision || (interaction && collisionAt && now-collisionAt<=100)) {
        doorAnchor=nullptr;
        if (panelActivated && TpLeaderActive(g_to,now) && now-rallyLeaderAt<=6000 && Movement::Valid(LocOf(rallyPawn))) {
            doorAnchor=rallyPawn; doorAt=now;
            memcpy(doorStart,LocOf(rallyPawn),sizeof(doorStart));
        }
    }
    rallySeen=now;
    rallyPending=true;
    Log("rally: %s, watch separation for 18s",opClass);
}

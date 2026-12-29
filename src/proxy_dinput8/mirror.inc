// mirror.inc (owner 2026-10-20): the guest repeats what the story script does to the host; only the fight itself
// (health, ammo, damage) stays separate. ini `mirror` (default 1).
// 1) allplayers: every Kismet "Player" variable (SeqVar_Player) gets bAllPlayers, so each action the level script runs
//    on player 0 (the host) - teleport, matinee, input lock, hide, animation, cinematic mode - runs on every player.
//    Done on host and guest (on the guest only its own controller is in the list, so a matinee replicated to it binds
//    its own pawn as well).
// 2) matanim: TnPawn._MatineeAnimationEnabled is not replicated (B17: BeginAnimControl exits while it is false). The
//    host sends its own pawn's value in the sync snapshot (`matanim=`) and sets it on the guests' pawns; the guest sets
//    it on every player pawn it has.
// g_mirror is declared in dinput8.cpp
struct MirrorProp { int off; unsigned mask; bool done; DWORD retry; };
static MirrorProp g_mpAll = {}, g_mpMatAnim = {};
// UProperty by name: offset = word +0x30 >> 20, BoolProperty bit mask = word +0x40 (NOTES "Script variable offsets").
// Several classes (and function locals) can have a variable of the same name: the property's Outer must be the class
// `owner`. The Outer field is found by looking for a header word (+0x10..+0x3c) that points at an object named `owner`.
// Most properties fall back to the largest offset on an unknown owner. TriggerCount
// drives script observations and requires a verified owner with a unique offset.
static bool MirrorOuterIs(BYTE* o, const char* owner) {
    for (int off = 0x10; off <= 0x3c; off += 4) {
        BYTE* q = nullptr; __try { q = *(BYTE**)(o + off); } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
        if (!ProbeObject(q)) continue;
        char on[80]; unsigned num = 0;
        if (ObjNameStr(q, on, sizeof(on), &num) && num == 0 && !strcmp(on, owner)) return true;
    }
    return false;
}
// `hdrprobe <name>` (test command): for every UProperty with this name, every header word +0x00..+0x3c read as an
// object pointer and as a GObjects index, with the names they lead to (to find where the Outer is kept).
static void HdrProbeCommand(const char* name) {
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num && n < 6; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if (!o) continue;
        char nm[80]; unsigned num = 0;
        if (!ObjNameStr(o, nm, sizeof(nm), &num) || num != 0 || strcmp(nm, name)) continue;
        char cn[80] = ""; ClassNameOf(o, cn, sizeof(cn));
        Log("hdrprobe: %s %s %p index %d", nm, cn, o, i); n++;
        for (int off = 0; off <= 0x3c; off += 4) {
            DWORD w = 0; __try { w = *(DWORD*)(o + off); } __except (EXCEPTION_EXECUTE_HANDLER) { break; }
            char a[80] = "-", b[80] = "-";
            if (IsObjFast((BYTE*)(UINT_PTR)w)) { if (!ObjNameStr((BYTE*)(UINT_PTR)w, a, sizeof(a))) strcpy_s(a, "?"); }
            if (w > 0 && (int)w < go->Num && go->Data[w]) { if (!ObjNameStr((BYTE*)go->Data[w], b, sizeof(b))) strcpy_s(b, "?"); }
            Log("hdrprobe:   +%02x %08lx ptr=%s idx=%s", off, w, a, b);
        }
    }
    Log("hdrprobe: %d object(s) named %s", n, name);
}
static bool MirrorPropFind(const char* owner, const char* name, MirrorProp& p) {
    // A cold streaming pass can precede class registration. Bound the
    // cost of misses while allowing metadata that arrives later to work.
    if(p.done && p.off>0) return true;
    if(p.done && (LONG)(GetTickCount()-p.retry)<0) return false;
    p.done=true;
    TArr* go = GObj();
    int bestOff = 0; unsigned bestMask = 0; bool bestOuter = false;
    const bool trigger=!strcmp(owner,"SequenceEvent") && !strcmp(name,"TriggerCount");
    const TArr* names=(TArr*)((BYTE*)GetModuleHandleW(nullptr)+kGNamesRva);
    for (int i=0;i<go->Num;i++) {
        BYTE* o=(BYTE*)go->Data[i];
        if (!o || !NameCandidate(names,o,name,0)) continue;
        char nm[80]; unsigned num = 0;
        if (!ObjNameStr(o, nm, sizeof(nm), &num) || num != 0 || strcmp(nm, name)) continue;
        char cn[80] = ""; ClassNameOf(o, cn, sizeof(cn));
        if (!strstr(cn, "Property")) continue;
        bool outer = MirrorOuterIs(o, owner);
        if(trigger && (!outer || strcmp(cn,"IntProperty"))) continue;
        int off = trigger && !Rd(o+0x30,4) ? 0 : (int)(*(unsigned*)(o + 0x30) >> 20);
        // A SequenceEvent counter cannot overlap its inherited ActivateCount.
        // Ambiguous or unreadable metadata needs a fresh lookup after streaming.
        if(trigger && (off<=0x70 || off%4 || (bestOff && bestOff!=off))) {
            bestOff=0;bestOuter=false;
            break;
        }
        unsigned mask = strcmp(cn, "BoolProperty") ? 0 : *(unsigned*)(o + 0x40);
        Log("mirror: candidate %s.%s %s at +0x%x mask 0x%x outer-match %d", owner, name, cn, off, mask, (int)outer);
        if (outer && !bestOuter) { bestOuter = true; bestOff = off; bestMask = mask; }
        else if (outer == bestOuter && off > bestOff) { bestOff = off; bestMask = mask; }
    }
    p.off=bestOff;p.mask=bestMask;p.retry=bestOff?0:GetTickCount()+5000;
    Log("mirror: %s.%s -> +0x%x mask 0x%x (%s)", owner, name, p.off, p.mask, bestOuter ? "outer match" : p.off ? "largest offset" : "not found");
    return p.off > 0;
}

// `propat <hex offset> [hex mask]` (test command, 2026-10-25): every UProperty at this offset (BoolProperty: also with
// this mask) with its class and the class/struct its header points at - to name a field seen in a `dump` diff.
static void PropAtCommand(const char* args) {
    unsigned want = 0, wmask = 0; if (sscanf_s(args, "%x %x", &want, &wmask) < 1) { Log("propat: usage propat <hex offset> [hex mask]"); return; }
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num && n < 60; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue;
        char cn[80] = ""; ClassNameOf(o, cn, sizeof(cn)); if (!strstr(cn, "Property")) continue;
        unsigned off = 0, mask = 0; __try { off = *(unsigned*)(o + 0x30) >> 20; mask = strcmp(cn, "BoolProperty") ? 0 : *(unsigned*)(o + 0x40); } __except (EXCEPTION_EXECUTE_HANDLER) { continue; }
        if (off != want || (wmask && mask != wmask)) continue;
        char nm[80] = ""; ObjNameStr(o, nm, sizeof(nm));
        char outer[80] = "?";
        for (int h = 0x10; h <= 0x3c; h += 4) { BYTE* q = nullptr; __try { q = *(BYTE**)(o + h); } __except (EXCEPTION_EXECUTE_HANDLER) { break; } if (ProbeObject(q)) { char qc[80] = ""; ClassNameOf(q, qc, sizeof(qc)); if (!strcmp(qc, "Class") || !strcmp(qc, "ScriptStruct") || !strcmp(qc, "State")) { ObjNameStr(q, outer, sizeof(outer)); break; } } }
        Log("propat: +0x%x %s %s mask 0x%x outer %s", off, cn, nm, mask, outer); n++;
    }
    Log("propat: %d propert(ies) at +0x%x", n, want);
}

static void TickAllPlayers(const TickObjs& t) {
    static unsigned cid = 0; static DWORD cidRetry = 0; static int scanPos = 0, total = 0; static char lastMap[96] = "";
    DWORD now = GetTickCount();
    static BYTE* playerClass;
    static int playerName;
    if(cid && (playerClass!=g_classObjById[cid] || playerName!=g_classNameById[cid] ||
               !RegisteredClassCurrent(cid))) {
        cid=0;cidRetry=0;scanPos=0;lastMap[0]=0;g_mpAll={};
    }
    if(!cid) {
        if(cidRetry && (LONG)(now-cidRetry)<0) return;
        cidRetry=now+5000;
        unsigned found=ClassIdByName("SeqVar_Player");
        if(!RegisteredClassCurrent(found)) return;
        cid=found;playerClass=g_classObjById[cid];playerName=g_classNameById[cid];
    }
    if (!MirrorPropFind("SeqVar_Player", "bAllPlayers", g_mpAll) || !g_mpAll.mask) return;
    TArr* go = GObj();
    char map[96]; MapName(t, map, sizeof(map));
    int from = scanPos, to = scanPos + 20000;
    if (strcmp(map, lastMap)) { strncpy_s(lastMap, map, _TRUNCATE); from = 0; to = go->Num; total = 0; }   // new map: full pass
    if (to > go->Num) to = go->Num;
    static int seen = 0, already = 0;
    if (from == 0) { seen = 0; already = 0; }
    for (int i = from; i < to; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        seen++;
        DWORD* w = (DWORD*)(o + g_mpAll.off);
        if (*w & g_mpAll.mask) { already++; continue; }
        char nm[80]; if (!ObjNameStr(o, nm, sizeof(nm)) || !strncmp(nm, "Default__", 9)) continue;
        *w |= g_mpAll.mask; total++;
        if (total <= 5 || total % 50 == 0) Log("mirror: allplayers on %s (%d so far on %s)", nm, total, map);
    }
    static int lastSeen = -1, lastAlready = -1;
    if (to >= go->Num && (seen != lastSeen || already != lastAlready)) Log("mirror: allplayers pass on %s: %d Player variables, %d had bAllPlayers already, %d set so far", map, seen, already, total);
    if (to >= go->Num) { lastSeen = seen; lastAlready = already; }
    scanPos = to >= go->Num ? 0 : to;
}

static int g_mirrorMatAnim = -1;   // host: its own pawn's _MatineeAnimationEnabled (sent as matanim=)
static void MirrorSetMatAnim(BYTE* pawn, bool on) {
    if (!IsObjFast(pawn) || g_mpMatAnim.off <= 0 || !g_mpMatAnim.mask ||
        !Rd(pawn+g_mpMatAnim.off,4)) return;
    DWORD* w = (DWORD*)(pawn + g_mpMatAnim.off);
    bool cur = (*w & g_mpMatAnim.mask) != 0;
    if (cur == on) return;
    if(!storyFlags.set(pawn,g_mpMatAnim.off,g_mpMatAnim.mask,on)) return;
    static volatile LONG nl = 0; if (InterlockedIncrement(&nl) <= 40) Log("mirror: matanim %d on pawn %p", (int)on, pawn);
}
static void TickMatAnim(const TickObjs& t) {
    g_mirrorMatAnim=-1;
    if (t.ngame < 1) return;   // the guest applies what the host sends (MirrorApply)
    BYTE* local=nullptr;
    for(int i=0;i<t.npc;++i) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
        if(local) return;
        local=t.pc[i];
    }
    BYTE* host=local?PawnOf(local):nullptr;
    if(!IsObjFast(host) || !MirrorPropFind("TnPawn","_MatineeAnimationEnabled",g_mpMatAnim) ||
       !g_mpMatAnim.mask || !Rd(host+g_mpMatAnim.off,4)) return;
    bool on = (*(DWORD*)(host + g_mpMatAnim.off) & g_mpMatAnim.mask) != 0;
    g_mirrorMatAnim = on;
    for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && !IsLocalPC(t.pc[a])) MirrorSetMatAnim(PawnOf(t.pc[a]), on);
}
static void TickCamView(const TickObjs& t);
static void TickMirror(const TickObjs& t) {
    g_mirrorMatAnim=-1;
    if(!StoryLoadBlocked()) TickCamView(t);
    if (!g_mirror) return;
    TickAllPlayers(t);
    TickMatAnim(t);
}
static int MirrorSnap(const TickObjs& t, char* out, size_t n) {
    if (!g_mirror || g_mirrorMatAnim < 0) return 0;
    return _snprintf_s(out, n, _TRUNCATE, "matanim=%d\n", g_mirrorMatAnim);
}
static void MirrorApply(const TickObjs& t, const char* body) {
    if (!g_mirror) return;
    int v = SyncGetInt(body, "matanim", -1);
    if ((v!=0 && v!=1) || !MirrorPropFind("TnPawn", "_MatineeAnimationEnabled", g_mpMatAnim)) return;
    for (int a = 0; a < t.npawn; a++) MirrorSetMatAnim(t.pawn[a], v != 0);
}

// ---------------------------------------------------------------- camview (host): the guest sees the host's scene camera
// In the chapter 1 intro the host is driven by matinee (controller state AnimControl) and looks through the scene's
// CameraActors (view target PlayerController +0x378), the guest kept its own camera and missed the scene. While the
// host is in cinematic mode or AnimControl and its view target is neither its pawn nor its controller, every guest
// gets the same view target (client RPC ClientSetViewTarget(Actor, ViewTargetTransitionParams)); afterwards its own
// pawn again. ini `camview` (default 1).
static bool MirrorSetView(BYTE* pc, BYTE* target, const char* why) {
    DWORD parms[16] = {0};
    parms[0] = (DWORD)(UINT_PTR)target;   // A
    float blend = 0.0f, exp = 2.0f;        // TransitionParams: BlendTime, BlendFunction (byte), BlendExp, bLockOutgoing
    memcpy(&parms[1], &blend, 4); parms[2] = 0; memcpy(&parms[3], &exp, 4); parms[4] = 0;
    char pn[96], tn[96]; ObjLabel(pc, pn, sizeof(pn)); ObjLabel(target, tn, sizeof(tn));
    bool ok = CallScript(pc, "ClientSetViewTarget", parms, sizeof(parms));
    Log("camview: %s %s.ClientSetViewTarget(%s) %s", why, pn, tn, ok ? "ok" : "failed");
    return ok;
}
static void TickCamView(const TickObjs& t) {
    struct Camera {StoryObject pc,view;DWORD retry,missingSince;bool restore;};
    static Camera camera[16];
    static int epoch;
    static LONG connection;
    static StoryObject source;
    BYTE* host=nullptr;
    if(t.ngame && t.npc>1) {
        for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
            if(host) return;  // overlapping local controllers during travel
            host=t.pc[i];
        }
    }
    if(!source.matches(host) || epoch!=g_readyEpoch || connection!=g_syncGeneration) {
        if(epoch!=g_readyEpoch || connection!=g_syncGeneration) memset(camera,0,sizeof(camera));
        else if(source.object) {
            // Changing the local controller invalidates its camera target.
            // Unchanged guests still need their own view when the scene ends.
            for(auto& c:camera) {c.view={};c.retry=0;}
        }
        epoch=g_readyEpoch;connection=g_syncGeneration;
        source=host?StoryObject::capture(host):StoryObject{};
    }
    DWORD now=GetTickCount();
    for(auto& c:camera) {
        BYTE* pc=c.pc.object;
        if(!pc) continue;
        if(!InList(pc,t.pc,t.npc) || !IsObjFast(pc)) {
            if(!c.restore || !StoryObject::deferCleanup(c.missingSince,now)) c={};
            continue;
        }
        if(!c.pc.matches(pc)) c={};
        else c.missingSince=0;
    }
    if(!host) return;
    // Both camera fields can be unavailable even while the controller's
    // header is present. Disabling the feature only needs the guest pawns.
    if(g_camView && !Rd(host+0x360,0x378-0x360+sizeof(BYTE*))) return;
    BYTE* hp=g_camView?PawnOf(host):nullptr;
    BYTE* view=g_camView?*(BYTE**)(host+0x378):nullptr;
    bool scene=false;
    if(g_camView && (!view || (view!=hp && view!=host))) {
        scene=(*(unsigned*)(host+0x360)&0x20000)!=0;
        if(!scene) {char st[48];StateName(host,st,sizeof(st));scene=!strcmp(st,"AnimControl");}
        // A streamed camera can be absent while cinematic mode is still
        // active. Wait for the target instead of flashing the guest view.
        if(scene && !IsObjFast(view)) return;
    }
    StoryObject want=scene?StoryObject::capture(view):StoryObject{};
    for(int a=0;a<t.npc;a++) {
        BYTE* pc=t.pc[a];if(!IsObjFast(pc) || IsLocalPC(pc)) continue;
        Camera* slot=nullptr;
        for(auto& c:camera) {
            if(c.pc.object==pc) {slot=&c;break;}
            if(!slot && !c.pc.object) slot=&c;
        }
        if(scene && (!IsObjFast(view) || !want.matches(view))) return;
        if(!slot || (scene?slot->view.matches(view):!slot->restore) ||
           (slot->retry && now-slot->retry<500)) continue;
        BYTE* target=scene?view:PawnOf(pc);
        if(!IsObjFast(target) || (scene && !want.matches(target))) continue;
        slot->pc=StoryObject::capture(pc);
        if(MirrorSetView(pc,target,scene?"scene camera":"restore own view")) {
            slot->view=want;slot->retry=0;slot->restore=scene;
        } else slot->retry=now;
    }
}

// `fnprobe <name>` (test command): every Function object with this name, its outer chain guess (header words that are
// objects) and the header words that point into the exe's code (the native thunk, UFunction::Func).
static void FnProbeCommand(const char* name) {
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    BYTE* lo = base, *hi = base + nt->OptionalHeader.SizeOfImage;
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num && n < 8; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue;
        char nm[80]; unsigned num = 0;
        if (!ObjNameStr(o, nm, sizeof(nm), &num) || num != 0 || strcmp(nm, name)) continue;
        char cn[80] = ""; ClassNameOf(o, cn, sizeof(cn));
        char line[900]; size_t k = _snprintf_s(line, _TRUNCATE, "fnprobe: %s %s %p:", nm, cn, o);
        for (int off = 0; off < 0xc0; off += 4) {
            DWORD w = 0; __try { w = *(DWORD*)(o + off); } __except (EXCEPTION_EXECUTE_HANDLER) { break; }
            if ((BYTE*)(UINT_PTR)w >= lo && (BYTE*)(UINT_PTR)w < hi) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x=exe:%lx", off, (DWORD)((BYTE*)(UINT_PTR)w - base) + 0x400000);
            else if (IsObjFast((BYTE*)(UINT_PTR)w)) { char on[64] = ""; ObjNameStr((BYTE*)(UINT_PTR)w, on, sizeof(on)); k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x=obj:%s", off, on); }
        }
        Log("%s", line); n++;
    }
    Log("fnprobe: %d object(s) named %s", n, name);
}

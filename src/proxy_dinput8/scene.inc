// scene.inc (owner 2026-10-24): "if one player activates something - an animation, a cutscene or anything else - it
// counts for everybody, and after the scene everybody moves to the one who activated it". The host is the server: its
// Kismet runs every trigger, so whatever a guest touches or uses already counts for all; what was missing is the
// gathering after the scene (players stood wherever they were, often in another streamed area).
// Host only. Activator: the player whose pawn (or controller) is the Instigator of the last Kismet event (Touch, Used,
// trigger volume, ...) that fired within 15 s before a cutscene started. A cutscene = any player controller in
// cinematic mode (PC +0x360 bit 0x20000, set by the scene's Kismet; cinesync mirrors it to the guests). 1.5 s after the
// last controller left cinematic mode, every other player's pawn is moved next to the activator's pawn (tp.inc
// TpGuestNear: native SetLocation with free spots around the target). Ini `scenetp` (default 1).
// Test commands: `sceneact <n>` = the n-th player controller is the activator of the next scene (0 = host),
// `scenegather` = gather everybody at the activator now.
static MirrorProp g_spInstigator = {}, g_spController = {};
static MirrorProp g_tpTrigCount = {};   // SequenceEvent.TriggerCount (trace.inc counts events with it)
// Keep the event and the deferred gather tied to their original owner.
struct SceneCue {
    StoryObject player,game;
    DWORD at;
    int load;
    LONG connection;
    bool current(const TickObjs& t,BYTE* active,DWORD now) const {
        BYTE* pc=player.object;
        return at && now-at<15000 && load==g_readyEpoch && connection==g_syncGeneration &&
            game.matches(active) && InList(pc,t.pc,t.npc) && IsObjFast(pc) && player.matches(pc);
    }
};
static StoryObject sceneWorld;
static SceneCue pendingScene;
static char g_sceneActWhy[96] = "";
static void RememberScene(const TickObjs& t,BYTE* pc) {
    BYTE* active=StoryGame(t,sceneWorld);
    if(!active || !IsObjFast(pc)) {pendingScene={};return;}
    pendingScene={StoryObject::capture(pc),StoryObject::capture(active),
                  GetTickCount(),g_readyEpoch,g_syncGeneration};
}
static int g_sceneForced = -1;   // sceneact: controller index for the next scene

// PlayerReplicationInfo.PlayerID of a controller (replicated: the same number on the host and on that guest); -1 unknown.
// sync.inc puts it into the guest's position reports so the host keeps them per guest.
static int PriPlayerId(BYTE* pc) {
    static MirrorProp pid = {};
    if (!IsObjFast(pc)) return -1;
    BYTE* pri = *(BYTE**)(pc + 0x1d4);
    if (!IsObjFast(pri)) return -1;
    if (pid.off <= 0 && !MirrorPropFind("PlayerReplicationInfo", "PlayerID", pid)) return -1;
    return Rd(pri + pid.off, 4) ? *(int*)(pri + pid.off) : -1;
}
static BYTE* ScenePcOf(const TickObjs& t, BYTE* a) {   // the player controller behind an actor (pawn, form, controller)
    if (!IsObjFast(a)) return nullptr;
    for (int i = 0; i < t.npc; i++) {
        BYTE* pc = t.pc[i]; if (!IsObjFast(pc)) continue;
        if (pc == a || PawnOf(pc) == a) return pc;
    }
    if (g_spController.off <= 0) MirrorPropFind("Pawn", "Controller", g_spController);
    if (g_spController.off > 0 && Rd(a + g_spController.off, 4)) {   // a vehicle form or another pawn the player drives
        BYTE* c = *(BYTE**)(a + g_spController.off);
        for (int i = 0; i < t.npc; i++) if (t.pc[i] == c && IsObjFast(c)) return c;
    }
    return nullptr;
}
// trace.inc TickKismetLog: every op activation the tracker sees (host, game thread)
static void SceneNoteOp(const TickObjs& t, BYTE* op, const char* cls) {
    if (!strstr(cls, "SeqEvent") && !strstr(cls, "SeqEvt")) return;
    if (strstr(cls, "PlayerSpawned")) return;   // a (re)spawn is no action: the intro after it would gather at the last one spawned
    // "Instigator" exists in many classes and the reflection search picked another class' offset (always null). In
    // SequenceEvent.uc the fields are Originator, Instigator, ActivationTime, TriggerCount: Instigator = TriggerCount - 8
    // (TriggerCount +0x84 found exactly by trace.inc; candidate +0x7c was in the list, 2026-10-24).
    if (g_spInstigator.off <= 0) {
        if (g_tpTrigCount.off <= 0 && !MirrorPropFind("SequenceEvent", "TriggerCount", g_tpTrigCount)) return;
        g_spInstigator.off = g_tpTrigCount.off - 8;
        Log("scene: SequenceEvent.Instigator at +0x%x (TriggerCount +0x%x)", g_spInstigator.off, g_tpTrigCount.off);
    }
    if (!Rd(op + g_spInstigator.off, 4)) return;
    BYTE* inst = *(BYTE**)(op + g_spInstigator.off);
    BYTE* pc = ScenePcOf(t, inst);
    if (!pc) {
        static volatile LONG nu = 0;
        if (InterlockedIncrement(&nu) <= 40) { char on[96]; ObjLabel(op, on, sizeof(on)); char in[96] = "none"; if (IsObjFast(inst)) ObjLabel(inst, in, sizeof(in)); Log("scene: event %s (%s) instigator %s - not a player", on, cls, in); }
        return;
    }
    if(StoryLoadBlocked()) return;
    if (!strcmp(cls,"TnSeqEvent_Interact")) {
        TpPrefer(pc);
        TpStreamGuard("interaction");
    }
    // Ambient touches must not steal a panel activation from a guest.
    if (rallyLeader && pc!=rallyLeader && GetTickCount()-rallyLeaderAt<5000) return;
    RememberScene(t,pc);
    char on[96]; ObjLabel(op, on, sizeof(on)); char pn[64]; ObjLabel(pc, pn, sizeof(pn));
    _snprintf_s(g_sceneActWhy, _TRUNCATE, "%s by %s", on, pn);
    static volatile LONG nl = 0; if (InterlockedIncrement(&nl) <= 300) Log("scene: event %s (%s) by %s", on, cls, pn);
}
// a guest's pawn was moved on the server: move its own copy too (ClientSetLocation RPC), else the guest's next move
// undid it and reconcile put the server copy back (4 copies, 2026-10-24); no reconcile for 6 s meanwhile
static void SceneClientMove(BYTE* pc, BYTE* p) {
    if(StoryLoadBlocked() || !IsObjFast(pc) || !IsObjFast(p) || PawnOf(pc)!=p) return;
    if (TpTrack* track=TpFind(p)) {
        track->afterMove(GetTickCount());
    }
    if (IsLocalPC(pc)) return;
    DWORD parms[16] = {0}; memcpy(parms, LocOf(p), 12); memcpy(parms + 3, p + 0xf0, 12);   // NewLocation, NewRotation
    char pn[64];ObjLabel(pc,pn,sizeof(pn));
    float position[3];memcpy(position,LocOf(p),sizeof(position));
    bool ok=CallScript(pc,"ClientSetLocation",parms,sizeof(parms));
    Log("scene: %s.ClientSetLocation (%.0f,%.0f,%.0f) %s",pn,position[0],position[1],position[2],ok?"ok":"failed");
}
// where the player sees its pawn: a guest's own report when there is one, else the server copy
static const float* SceneViewPos(BYTE* pc, BYTE* p, GuestPos* tmp) {
    if (!IsLocalPC(pc) && TpGuestReport(p, tmp)) return tmp->p;
    return LocOf(p);
}
static void SceneGather(const TickObjs& t, BYTE* actPc, const char* why) {
    if(StoryLoadBlocked() || !IsObjFast(actPc)) return;
    BYTE* ap=PawnOf(actPc);
    if (!ap) { Log("scene: %s - the activator has no pawn, nobody moved", why); return; }
    TpTrack* owner=TpFind(ap);
    if(!owner || owner->pc!=actPc) return;
    char an[64];ObjLabel(actPc,an,sizeof(an));
    GuestPos ar; const float* at = SceneViewPos(actPc, ap, &ar);
    int moved = 0, nearby = 0;
    for (int i = 0; i < t.npc; i++) {
        if(!owner->current() || owner->pawn!=ap || owner->pc!=actPc) break;
        BYTE* pc = t.pc[i]; if (!IsObjFast(pc) || pc == actPc) continue;
        BYTE* p = PawnOf(pc); if (!p) continue;
        GuestPos r; const float* v = SceneViewPos(pc, p, &r);
        if (TpDist(LocOf(p), LocOf(ap)) < 1200.0f && TpDist(v, at) < 1200.0f) { nearby++; continue; }
        if (!TpGuestNear(ap, p, nullptr, IsLocalPC(pc) ? "scene host" : "scene guest")) continue;
        moved++;
    }
    Log("scene: %s - gathered at %s: %d moved, %d already near", why, an, moved, nearby);
}
// A player in a scripted moment: cinematic mode, matinee control (AnimControl) or the script walking it (InputDisabled:
// the chapter 2 "walk through the fire" - TnSeqEvent_WalkToLocation - had no cinematic mode, real test 2026-10-25).
static bool SceneScripted(BYTE* pc) {
    if (!IsObjFast(pc)) return false;
    if (*(unsigned*)(pc + 0x360) & 0x20000) return true;
    char st[48]; StateName(pc, st, sizeof(st));
    return !strcmp(st, "AnimControl") || !strcmp(st, "InputDisabled");
}

// ---------------------------------------------------------------- protection (real test 2026-10-25)
// The host walked through the fire under script control (no damage), the guest walked through it by itself, burned,
// went down and died (environment damage kills a downed pawn: TnPawn.TakeDamageHealthBelowZero), and every death
// restarted the checkpoint - three times. Now (host, server side) Controller.bGodMode (GameInfo.ReduceDamage zeroes the
// damage) is on for: every downed player while somebody is still up (a downed player waits for a revive forever; the
// game ends only when everybody is down - TickDowned g_allDown), and every other player while one player is in a
// scripted moment. Only the flags set here are cleared again. Ini scenetp (with the gathering).
static MirrorProp g_spGod = {};
static bool shieldCleanupPending;
static int SceneMask(const TickObjs& t) {
    int mask=0;
    for(int i=0;i<t.npc;++i) {
        BYTE* pc=t.pc[i];
        if(IsObjFast(pc) && PawnOf(pc) && SceneScripted(pc)) mask|=1<<i;
    }
    return mask;
}
static void TickProtect(const TickObjs& t,bool enabled=true,int scripted=-1) {
    struct Shield { StoryObject owner;DWORD missingSince; };
    static Shield owned[16];
    static DWORD retry;
    if(g_spGod.off<=0 || !g_spGod.mask) {
        if(!enabled || (retry && GetTickCount()-retry<3000)) return;
        retry=GetTickCount(); g_spGod={};
        if(!MirrorPropFind("Controller","_bGodMode",g_spGod) || !g_spGod.mask || g_spGod.off<=0) return;
    }
    const bool allow=enabled && !g_allDown && t.ngame && t.npc>=2;
    shieldCleanupPending=false;
    for(auto& slot:owned) {
        BYTE* pc=slot.owner.object;
        if(!pc) continue;
        if(!IsObjFast(pc) || !Rd(pc+g_spGod.off,4)) {
            if(StoryObject::deferCleanup(slot.missingSince,GetTickCount())) shieldCleanupPending=true;
            else slot={};
            continue;
        }
        if(!slot.owner.matches(pc)) {slot={};continue;}
        slot.missingSince=0;
        if(!allow || !InList(pc,t.pc,t.npc)) {
            *(unsigned*)(pc+g_spGod.off)&=~g_spGod.mask;
            slot={};
        }
    }
    if(!allow) return;
    if(scripted<0) scripted=SceneMask(t);
    bool shieldGuests=storyActivity.scriptedShield(GetTickCount());
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if(!IsObjFast(pc)) continue;
        Shield *slot=nullptr,*empty=nullptr;
        for(auto& entry:owned) {
            if(entry.owner.object==pc) {slot=&entry;break;}
            if(!entry.owner.object) empty=&entry;
        }
        BYTE* p=PawnOf(pc);
        bool downed=p && PawnDowned(p);
        bool shield=p && scripted && !(scripted&(1<<i));
        bool guest=p && shieldGuests && !IsLocalPC(pc);
        if(slot ? slot->missingSince!=0 : ((!downed && !shield && !guest) || !Rd(pc+g_spGod.off,4))) continue;
        unsigned* w=(unsigned*)(pc+g_spGod.off);
        if(downed || shield || guest) {
            if(*w & g_spGod.mask) continue; // includes a bit set by the game
            if(!slot) {
                if(!empty) continue;
                *empty={StoryObject::capture(pc),0};
            }
            *w|=g_spGod.mask;
            Log("protect: controller=%d enabled downed=%d scene=%d guest=%d",i,downed,shield,guest);
        } else if(slot) {
            *w&=~g_spGod.mask; *slot={};
            Log("protect: controller=%d restored",i);
        }
    }
}

// ---------------------------------------------------------------- abilities (real test 2026-10-25)
// TnSeqAct_TogglePlayerActions (transform, shoot, jump, melee, abilities, weapon) changes only Targets[0] - the host's
// pawn (hostfirst) - so a guest could transform before the host was allowed and could not shoot or transform after the
// host got the weapon. The flags are replicated TnPawn bools: the host copies every change of its own flags to each
// guest pawn (and all of them to a new guest pawn) and marks the pawn for a network update. Not while the host is down.
static const char* kAbilityFlags[] = { "_TransformingEnabled", "_JumpingEnabled", "_MeleeEnabled", "_ShootingEnabled",
    "_Ability0Enabled", "_Ability1Enabled", "_WeaponEquipEnabled", "_HandednessEnabled" };
static const int kNAbility = sizeof(kAbilityFlags) / sizeof(kAbilityFlags[0]);
static MirrorProp g_spAbility[8], g_spForceNet = {};
static int actionStart,actionBytes;
static bool AbilityProps() {
    static bool ok;
    static DWORD retry;
    if (!ok && (!retry || GetTickCount()-retry>=3000)) {
        retry=GetTickCount(); ok=true;
        for(int i=0;i<kNAbility;i++) {
            MirrorProp& prop=g_spAbility[i];
            if(!prop.mask || prop.off<=0) {
                prop={};
                if(!MirrorPropFind("TnPawn",kAbilityFlags[i],prop) || !prop.mask) ok=false;
            }
        }
        if(ok) {
            int low=g_spAbility[0].off,high=low;
            for(const auto& prop:g_spAbility) {
                if(prop.off<low) low=prop.off;
                if(prop.off>high) high=prop.off;
            }
            actionStart=low;actionBytes=high-low+4;
        }
        MirrorPropFind("Actor","bForceNetUpdate",g_spForceNet);
        Log("abilities: permissions %s",ok?"ready":"pending");
    }
    return ok;
}
static unsigned ReadActions(BYTE* p) {
    if(!actionBytes || !IsObjFast(p) || !Rd(p+actionStart,actionBytes)) return ~0u;
    unsigned bits=0;
    for(int i=0;i<kNAbility;i++)
        if(*(unsigned*)(p+g_spAbility[i].off)&g_spAbility[i].mask) bits|=1u<<i;
    return bits;
}
// Only L01 tutorial permissions, never a weapon/inventory reference. Require
// two consecutive snapshots before correcting a local override after travel.
static void TutorialActions(const TickObjs& t,int epoch,int value) {
    struct Pending {DWORD since; bool active,want;};
    static Pending pending[kNAbility];
    static StoryObject last,controller;
    static LONG connection;
    static int load;
    BYTE* pc=nullptr;
    for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
        if(pc && pc!=t.pc[i]) { pc=nullptr; break; }
        pc=t.pc[i];
    }
    BYTE* p=pc?PawnOf(pc):nullptr;
    if(t.ngame || StoryLoadBlocked() || epoch<=0 || value<0 || value>255 || !IsObjFast(p) ||
       SceneScripted(pc) || PawnDowned(p) || !AbilityProps()) {
        last={}; return;
    }
    if(!last.matches(p) || !controller.matches(pc) || load!=epoch || connection!=g_syncGeneration) {
        last=StoryObject::capture(p);controller=StoryObject::capture(pc);
        load=epoch;connection=g_syncGeneration;memset(pending,0,sizeof(pending));
    }
    // A flicker of jump/melee, or even a different tutorial flag, must not
    // cancel an already stable request to restore shooting or transformation.
    const unsigned tutorial=(1u<<0)|(1u<<3)|(1u<<6);
    unsigned actual=ReadActions(p);
    if(actual>255) {last={};return;}
    unsigned diff=(actual^value)&tutorial, fixed=0;
    DWORD now=GetTickCount();
    for(int i=0;i<kNAbility;i++) {
        Pending& q=pending[i];
        if(!(diff&(1u<<i))) {q={};continue;}
        bool want=(value&(1u<<i))!=0;
        if(!q.active || q.want!=want || now-q.since>1300) {q={now,true,want}; continue;}
        if(now-q.since<400) continue;
        const MirrorProp& prop=g_spAbility[i];
        if(storyFlags.set(p,prop.off,prop.mask,want)) fixed|=1u<<i;
        q={};
    }
    if(fixed) Log("activity: tutorial permissions fixed mask=%u actions=%d load=%d",fixed,value,epoch);
}
static void TickAbilities(const TickObjs& t,bool enabled=true,int scripted=-1) {
    g_storyActions=-1;
    struct Guest {StoryObject pc,pawn;unsigned applied;};
    static Guest known[16];
    static StoryObject world,lastHost,lastController;
    static int load;
    static LONG connection;
    BYTE* active=enabled && t.npc>=2 ? StoryGame(t,world) : nullptr;
    if(!active) {world={};return;}
    if(!world.matches(active) || load!=g_readyEpoch || connection!=g_syncGeneration) {
        world=StoryObject::capture(active);lastHost={};
        load=g_readyEpoch;connection=g_syncGeneration;
    }
    if(!AbilityProps()) return;
    BYTE* host=nullptr;int hostIndex=-1;
    for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
        if(host) {host=nullptr;break;}
        host=t.pc[i];hostIndex=i;
    }
    if(scripted<0) scripted=SceneMask(t);
    BYTE* hp=host?PawnOf(host):nullptr;
    // Cinematics can temporarily replace a pawn's permissions. Do not copy
    // those locks into another player's live input state. A fresh comparison
    // on exit also catches a script that changed only the guest.
    if(!IsObjFast(hp) || PawnDowned(hp) || (scripted&(1<<hostIndex))) {
        lastHost={};return;
    }
    if(!lastHost.matches(hp) || !lastController.matches(host)) {
        lastHost=StoryObject::capture(hp);lastController=StoryObject::capture(host);
        memset(known,0,sizeof(known));
    }
    for(auto& g:known) if(g.pc.object && !InList(g.pc.object,t.pc,t.npc)) g={};
    unsigned cur=ReadActions(hp);
    if(cur>255) {lastHost={};return;}
    g_storyActions=(int)cur;
    for(int a=0;a<t.npc;a++) {
        BYTE* pc=t.pc[a];
        if(!IsObjFast(pc) || IsLocalPC(pc)) continue;
        Guest* g=nullptr;
        for(auto& entry:known) {
            if(entry.pc.object==pc) {g=&entry;break;}
            if(!g && !entry.pc.object) g=&entry;
        }
        if(!g) continue;
        BYTE* gp=PawnOf(pc);
        if(!IsObjFast(gp) || PawnDowned(gp) || (scripted&(1<<a))) { *g={};continue; }
        unsigned diff=g->pc.matches(pc) && g->pawn.matches(gp) ? (cur^g->applied) : 0xffu;
        if(!diff) continue;
        if(!Rd(gp+actionStart,actionBytes)) {*g={};continue;}
        int set=0;
        for(int i=0;i<kNAbility;i++) if(diff&(1u<<i)) {
            const auto& prop=g_spAbility[i];
            if(storyFlags.set(gp,prop.off,prop.mask,(cur&(1u<<i))!=0)) ++set;
        }
        if(set) {
            if(g_spForceNet.off>0 && g_spForceNet.mask && Rd(gp+g_spForceNet.off,4))
                *(unsigned*)(gp+g_spForceNet.off)|=g_spForceNet.mask;
            Log("abilities: controller=%d flags=%d load=%d",a,set,load);
        }
        *g={StoryObject::capture(pc),StoryObject::capture(gp),cur};
    }
}

static void TickScene(const TickObjs& t) {
    static int lastCine=-1,load=-1;
    static LONG connection;
    static StoryObject sceneAct;
    static DWORD endAt;
    int locals=0;
    for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) ++locals;
    bool enabled=g_sceneTp && t.ngame && t.npc>=2 && t.nuworld && locals==1 &&
                 !StoryLoadBlocked() && StoryMapNow(t);
    BYTE* active=enabled?StoryGame(t,sceneWorld):nullptr;
    int scripted=active?SceneMask(t):0;
    // Release our protection even on the first tick with only one player.
    TickProtect(t,active!=nullptr,scripted);
    TickAbilities(t,active!=nullptr,scripted);
    if(!active) {
        lastCine=-1;sceneAct={};endAt=0;sceneWorld={};pendingScene={};g_sceneForced=-1;
        return;
    }
    // A sublevel replacing the first UWorld during a cutscene is not a new
    // mission. Only the authoritative game, load or connection invalidates it.
    if(!sceneWorld.matches(active) || load!=g_readyEpoch || connection!=g_syncGeneration) {
        sceneWorld=StoryObject::capture(active);load=g_readyEpoch;connection=g_syncGeneration;
        lastCine=-1;sceneAct={};endAt=0;g_sceneForced=-1;
        if(!pendingScene.current(t,active,GetTickCount())) pendingScene={};
    }
    int cine=scripted!=0;
    DWORD now=GetTickCount();
    if(cine!=lastCine) {
        if(cine && lastCine==0) {
            if(g_sceneForced>=0 && g_sceneForced<t.npc && IsObjFast(t.pc[g_sceneForced])) {
                sceneAct=StoryObject::capture(t.pc[g_sceneForced]);
                Log("scene: cutscene started, activator forced to controller %d",g_sceneForced);
            } else if(pendingScene.current(t,active,now)) {
                sceneAct=pendingScene.player;
                Log("scene: cutscene started, activator %s (%lu ms before)",g_sceneActWhy,now-pendingScene.at);
            } else {
                sceneAct={};Log("scene: cutscene started, no player event before it (level script) - nobody will be moved");
            }
            pendingScene={};g_sceneForced=-1;endAt=0;
        } else if(!cine && lastCine==1) {
            endAt=now+1500;Log("scene: cutscene ended");
        }
        lastCine=cine;
    }
    if(endAt && (LONG)(now-endAt)>=0 && !cine) {
        BYTE* pc=sceneAct.object;
        if(pc) {
            // Wait for this activator to finish spawning or streaming the
            // floor. Never substitute someone else at a reused address.
            if(!InList(pc,t.pc,t.npc) || !IsObjFast(pc) || !sceneAct.matches(pc) || now-endAt>4000) {
                Log("scene: activator unavailable after cutscene, gather cancelled");
                endAt=0;sceneAct={};return;
            }
            if(!TpCanAnchor(PawnOf(pc))) return;
            TpPrefer(pc);
            SceneGather(t,pc,"after the cutscene");
        }
        endAt=0;sceneAct={};
        TpStreamGuard("scene end");
    }
}
static void SceneCommand(const TickObjs& t, const char* verb, const char* args) {
    if(StoryLoadBlocked()) return;
    if (!strcmp(verb, "sceneact")) { g_sceneForced = atoi(args); Log("scene: next activator = controller %d", g_sceneForced); }
    else if (!strcmp(verb, "scenemove")) {   // `scenemove <n> dx dy dz` (tests): move controller n's pawn on the server
        int n = -1; float o[3]; if (sscanf_s(args, "%d %f %f %f", &n, &o[0], &o[1], &o[2]) != 4 || n < 0 || n >= t.npc) { Log("scene: usage scenemove <n> dx dy dz"); return; }
        if(!IsObjFast(t.pc[n])) return;
        BYTE* p = PawnOf(t.pc[n]); if (!p) { Log("scene: controller %d has no pawn", n); return; }
        float* l = LocOf(p); float d[3] = {l[0] + o[0], l[1] + o[1], l[2] + o[2]};
        StoryObject identity=StoryObject::capture(p),owner=StoryObject::capture(t.pc[n]);
        if(!Movement::Valid(d)) return;
        bool ok = TpNativeSetLocation(p, d);
        if(!IsObjFast(p) || !identity.matches(p) || !IsObjFast(t.pc[n]) || !owner.matches(t.pc[n])) return;
        Log("scene: scenemove %d -> (%.0f,%.0f,%.0f) ret=%d now (%.0f,%.0f,%.0f)", n, d[0], d[1], d[2], (int)ok, LocOf(p)[0], LocOf(p)[1], LocOf(p)[2]);
        if(ok) SceneClientMove(t.pc[n],p);
    }
    else if (!strcmp(verb, "scenegather")) {
        int n = args && args[0] ? atoi(args) : -1;
        BYTE* pc=(n>=0 && n<t.npc) ? t.pc[n] :
            (pendingScene.current(t,StoryGame(t,sceneWorld),GetTickCount()) ? pendingScene.player.object : nullptr);
        SceneGather(t, pc, "scenegather");
    }
}

// `pawnvis` (test command, 2026-10-25: guests see the host's character not loaded - only hands - in every chapter):
// for every player pawn the replicated character data, the character applier, the forms and the Mesh component with
// its SkeletalMesh and hidden flags, to compare the host's copy on a guest with the guest's own pawn.
static void PawnVisCommand(const TickObjs& t) {
    static MirrorProp cc = {}, ap = {}, rf = {}, cf = {}, mesh = {}, skm = {}, hid = {}, own = {};
    MirrorPropFind("TnPawn", "_CurrentCharacterCompressed", cc); MirrorPropFind("TnPawn", "_CharacterApplier", ap);
    MirrorPropFind("TnPawn", "_RobotForm", rf); MirrorPropFind("TnPawn", "_CurrentForm", cf);
    MirrorPropFind("Pawn", "Mesh", mesh); MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm);
    MirrorPropFind("PrimitiveComponent", "HiddenGame", hid); MirrorPropFind("PrimitiveComponent", "bOwnerNoSee", own);
    for (int i = 0; i < t.npawn; i++) {
        BYTE* p = t.pawn[i]; char pn[64]; ObjLabel(p, pn, sizeof(pn));
        char line[700]; size_t k = _snprintf_s(line, _TRUNCATE, "pawnvis: %s", pn);
        if (cc.off > 0 && Rd(p + cc.off, 32)) { k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " char="); for (int b = 0; b < 32; b += 4) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, "%08lx", *(DWORD*)(p + cc.off + b)); }
        BYTE* obj[3] = { ap.off > 0 ? *(BYTE**)(p + ap.off) : nullptr, rf.off > 0 ? *(BYTE**)(p + rf.off) : nullptr, cf.off > 0 ? *(BYTE**)(p + cf.off) : nullptr };
        const char* on[3] = { "applier", "robotform", "curform" };
        for (int j = 0; j < 3; j++) { char n2[64] = "-"; if (IsObjFast(obj[j])) ObjLabel(obj[j], n2, sizeof(n2)); k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %s=%s", on[j], n2); }
        BYTE* m = mesh.off > 0 ? *(BYTE**)(p + mesh.off) : nullptr;
        if (IsObjFast(m)) {
            char mn[64]; ObjLabel(m, mn, sizeof(mn)); BYTE* sk = skm.off > 0 ? *(BYTE**)(m + skm.off) : nullptr; char sn[64] = "-"; if (IsObjFast(sk)) ObjLabel(sk, sn, sizeof(sn));
            int h = hid.off > 0 && hid.mask ? ((*(unsigned*)(m + hid.off) & hid.mask) ? 1 : 0) : -1, o = own.off > 0 && own.mask ? ((*(unsigned*)(m + own.off) & own.mask) ? 1 : 0) : -1;
            k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " mesh=%s skel=%s hiddenGame=%d ownerNoSee=%d", mn, sn, h, o);
            // +0x224: a TArray on the mesh (2 entries on the guest's own pawn, 0 on the host's copy - 2026-10-25 diff);
            // every object pointer inside its first 0x80 bytes
            TArr* at = (TArr*)(m + 0x224);
            if (Rd(at, 12) && at->Num > 0 && at->Num < 32 && Rd(at->Data, 0x80)) {
                k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " arr224[%d]:", at->Num);
                for (int b = 0; b < 0x80; b += 4) { BYTE* q = *(BYTE**)((BYTE*)at->Data + b); if (IsObjFast(q)) { char qn[64], qc[64] = ""; ObjLabel(q, qn, sizeof(qn)); ClassNameOf(q, qc, sizeof(qc)); BYTE* qs = skm.off > 0 && strstr(qc, "SkeletalMesh") ? *(BYTE**)(q + skm.off) : nullptr; char qsn[64] = ""; if (IsObjFast(qs)) ObjLabel(qs, qsn, sizeof(qsn)); k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x=%s(%s)%s", b, qn, qc, qsn); } }
            } else k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " arr224[%d]", Rd(at, 12) ? at->Num : -1);
        } else k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " mesh=-");
        Log("%s", line);
        // every component of the pawn and of its robot form: class, mesh, hidden flags
        static MirrorProp comps = { 0x4c, 0, true }, smm = {}; MirrorPropFind("StaticMeshComponent", "StaticMesh", smm);   // Actor.Components +0x4c (TArray in the pawn dump; the name search picks +0xac of another class)
        BYTE* owners[2] = { p, obj[1] };
        for (int q = 0; q < 2; q++) {
            BYTE* a = owners[q]; if (!IsObjFast(a) || comps.off <= 0) continue;
            TArr* arr = (TArr*)(a + comps.off); if (!Rd(arr, 12) || arr->Num < 0 || arr->Num > 64) continue;
            for (int c = 0; c < arr->Num; c++) {
                BYTE* co = (BYTE*)arr->Data[c]; if (!IsObjFast(co)) continue;
                char cn2[64] = ""; ClassNameOf(co, cn2, sizeof(cn2)); char con[64]; ObjLabel(co, con, sizeof(con));
                char what[64] = "";
                if (strstr(cn2, "SkeletalMesh") && skm.off > 0) { BYTE* sk = *(BYTE**)(co + skm.off); if (IsObjFast(sk)) ObjLabel(sk, what, sizeof(what)); }
                else if (strstr(cn2, "StaticMesh") && smm.off > 0) { BYTE* sm = *(BYTE**)(co + smm.off); if (IsObjFast(sm)) ObjLabel(sm, what, sizeof(what)); }
                int h = -1, o = -1; if (strstr(cn2, "Component") && hid.off > 0 && Rd(co + hid.off, 4)) { h = (*(unsigned*)(co + hid.off) & hid.mask) ? 1 : 0; o = (*(unsigned*)(co + own.off) & own.mask) ? 1 : 0; }
                Log("pawnvis:   %s %s comp %s %s %s hidden=%d ownerNoSee=%d", pn, q ? "form" : "pawn", con, cn2, what, h, o);
            }
        }
    }
}

// `animfix` (test command, 2026-10-25): on a guest the host's pawn mesh has no animation nodes (+0x224 empty) and only
// the hands/weapon show. Re-apply the mesh's AnimTreeTemplate (or the local pawn's) with SetAnimTreeTemplate on every
// player pawn mesh whose node list is empty, and log the node count before and after.
static void AnimFixCommand(const TickObjs& t) {
    static MirrorProp mesh = {}, tmpl = {};
    MirrorPropFind("Pawn", "Mesh", mesh); MirrorPropFind("SkeletalMeshComponent", "AnimTreeTemplate", tmpl);
    if (mesh.off <= 0 || tmpl.off <= 0) { Log("animfix: offsets missing (Mesh %x AnimTreeTemplate %x)", mesh.off, tmpl.off); return; }
    BYTE* ownTmpl = nullptr;
    for (int i = 0; i < t.npc; i++) if (IsLocalPC(t.pc[i]) && PawnOf(t.pc[i])) { BYTE* m = *(BYTE**)(PawnOf(t.pc[i]) + mesh.off); if (IsObjFast(m)) ownTmpl = *(BYTE**)(m + tmpl.off); }
    for (int i = 0; i < t.npawn; i++) {
        BYTE* p = t.pawn[i]; BYTE* m = *(BYTE**)(p + mesh.off); if (!IsObjFast(m)) continue;
        TArr* at = (TArr*)(m + 0x224); int before = Rd(at, 12) ? at->Num : -1;
        BYTE* tp = *(BYTE**)(m + tmpl.off);
        char pn[64], tn[64] = "-", on[64] = "-"; ObjLabel(p, pn, sizeof(pn)); if (IsObjFast(tp)) ObjLabel(tp, tn, sizeof(tn)); if (IsObjFast(ownTmpl)) ObjLabel(ownTmpl, on, sizeof(on));
        // skeleton update flags (UE3: a mesh that was never rendered and has bUpdateSkelWhenNotRendered=0 never builds
        // its pose, so it is never drawn - the host's copy on a guest): log them for every pawn, force them on empty ones
        static MirrorProp upd = {}, noskel = {}, ign = {};
        MirrorPropFind("SkeletalMeshComponent", "bUpdateSkelWhenNotRendered", upd); MirrorPropFind("SkeletalMeshComponent", "bNoSkeletonUpdate", noskel);
        MirrorPropFind("SkeletalMeshComponent", "bIgnoreControllersWhenNotRendered", ign);
        auto bit = [&](MirrorProp& q) { return q.off > 0 && q.mask ? ((*(unsigned*)(m + q.off) & q.mask) ? 1 : 0) : -1; };
        Log("animfix: %s flags bUpdateSkelWhenNotRendered=%d bNoSkeletonUpdate=%d bIgnoreControllersWhenNotRendered=%d", pn, bit(upd), bit(noskel), bit(ign));
        if (before != 0) { Log("animfix: %s nodes %d template %s - left alone", pn, before, tn); continue; }
        if (upd.off > 0 && upd.mask) *(unsigned*)(m + upd.off) |= upd.mask;
        if (noskel.off > 0 && noskel.mask) *(unsigned*)(m + noskel.off) &= ~noskel.mask;
        if (ign.off > 0 && ign.mask) *(unsigned*)(m + ign.off) &= ~ign.mask;
        // no script functions for SetAnimTreeTemplate / InitAnimTree in this build: drop the tree instance and let the
        // engine reattach the component (ActorComponent.bNeedsReattach): Attach builds the tree from the template again
        static MirrorProp anims = {}, reat = {};
        MirrorPropFind("SkeletalMeshComponent", "Animations", anims); MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
        if (!IsObjFast(tp) && IsObjFast(ownTmpl)) *(BYTE**)(m + tmpl.off) = ownTmpl;
        BYTE* old = anims.off > 0 ? *(BYTE**)(m + anims.off) : nullptr; char an[64] = "-"; if (IsObjFast(old)) ObjLabel(old, an, sizeof(an));
        // ghidra 0x9c1e90 (thiscall on the mesh, no args): "if (!Animations && AnimTreeTemplate) { Animations =
        // AnimTreeTemplate->CopyAnimTree(this); init (0xc1b420, 1); UpdateSkelPose }" - the tree setup of the mesh's
        // attach. Animations (+0x214) is cleared first so it builds a fresh tree.
        if (anims.off != 0x214 || tmpl.off != 0x210) { Log("animfix: unexpected offsets Animations %x AnimTreeTemplate %x - not called", anims.off, tmpl.off); continue; }
        *(BYTE**)(m + 0x214) = nullptr;
        static BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
        __try { CallThis3(base + (0x9c1e90 - 0x400000), m, 0, 0, 0); }
        __except (EXCEPTION_EXECUTE_HANDLER) { Log("animfix: tree setup raised %08lx", GetExceptionCode()); }
        BYTE* nt = *(BYTE**)(m + 0x214); char ntn[64] = "-"; if (IsObjFast(nt)) ObjLabel(nt, ntn, sizeof(ntn));
        Log("animfix: %s nodes 0, template %s (own %s), old tree %s -> new tree %s, nodes now %d", pn, tn, on, an, ntn, Rd(at, 12) ? at->Num : -1);
        (void)reat;
    }
}

// `meshnodes` (test command, 2026-10-25): every SkeletalMeshComponent with an owner: owner class/name, the animation
// node list (+0x224) count and the SkeletalMesh - do enemies (simulated proxies like the host's copy) have nodes?
static void MeshNodesCommand() {
    static MirrorProp owner = { 0x3c, 0, true }, skm = {};   // ActorComponent.Owner right after the object header (mesh dump)
    MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm);
    unsigned cid = ClassIdByName("SkeletalMeshComponent"); if (!cid || owner.off <= 0) { Log("meshnodes: no class/offset (Owner %x)", owner.off); return; }
    TArr* go = GObj(); int n = 0, zero = 0, some = 0;
    for (int i = 0; i < go->Num && n < 80; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + owner.off); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, "Pawn")) continue;
        TArr* at = (TArr*)(o + 0x224); int nodes = Rd(at, 12) ? at->Num : -1; if (nodes == 0) zero++; else some++;
        char on[64], sn[64] = "-"; ObjLabel(ow, on, sizeof(on)); BYTE* sk = skm.off > 0 ? *(BYTE**)(o + skm.off) : nullptr; if (IsObjFast(sk)) ObjLabel(sk, sn, sizeof(sn));
        static MirrorProp par = {}, hid = {}, att = {}; MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par); MirrorPropFind("PrimitiveComponent", "HiddenGame", hid);
        BYTE* pa = par.off > 0 ? *(BYTE**)(o + par.off) : nullptr; char pn[64] = "-"; if (IsObjFast(pa)) ObjLabel(pa, pn, sizeof(pn));
        int h = hid.off > 0 && hid.mask ? ((*(unsigned*)(o + hid.off) & hid.mask) ? 1 : 0) : -1;
        char cn[64]; ObjLabel(o, cn, sizeof(cn));
        Log("meshnodes: %s (%s) %s nodes %d mesh %s parent %s hidden %d", on, oc, cn, nodes, sn, pn, h); n++;
    }
    Log("meshnodes: pawn meshes with nodes %d, without %d", some, zero);
}

// `partshow` (test command, 2026-10-25): the host's copy on a guest has most body part meshes (RB_<Char>_CHARSKEL_Chest,
// Head, Legs, CapL/R ...) HiddenGame=1 while the guest's own pawn shows them - only the arms and the gun draw. For every
// player pawn that is not ours: each *_CHARSKEL_<part> mesh takes the visibility of our own pawn's mesh with the same
// <part> (weapons and other meshes stay as they are). Tries PrimitiveComponent.SetHidden, else the bit + reattach flag.
// Scene rendering asks for these classes repeatedly. Validate against
// the game-thread registry before reusing a result across streaming.
static unsigned SceneMeshClass(bool skeletal) {
    struct Entry {StoryObject owner;unsigned id;DWORD retry;};
    static Entry components[2];
    Entry& cache=components[skeletal?0:1];
    if(cache.id && RegisteredClassCurrent(cache.id) && cache.owner.matches(g_classObjById[cache.id]))
        return cache.id;
    DWORD now=GetTickCount();
    if(!cache.id && cache.retry && (LONG)(now-cache.retry)<0) return 0;
    unsigned id=ClassIdByName(skeletal?"SkeletalMeshComponent":"StaticMeshComponent");
    if(!RegisteredClassCurrent(id)) {cache={{},0,now+1000};return 0;}
    cache={StoryObject::capture(g_classObjById[id]),id,0};
    return id;
}

static int PartShowPass(const TickObjs& t, bool verbose) {
    static MirrorProp owner = { 0x3c, 0, true }, skm = {}, hid = {}, reat = {};
    MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm); MirrorPropFind("PrimitiveComponent", "HiddenGame", hid);
    MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
    unsigned cid = SceneMeshClass(true); if (!cid || skm.off <= 0 || hid.off <= 0 || !hid.mask) return 0;
    BYTE* own = nullptr; for (int i = 0; i < t.npc; i++) if (IsLocalPC(t.pc[i])) own = PawnOf(t.pc[i]);
    if (!own) return 0;
    struct Part { BYTE* comp; BYTE* pawn; char part[32]; int hidden; };
    static Part parts[256]; int np = 0;
    TArr* go = GObj();
    for (int i = 0; i < go->Num && np < 256; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + owner.off); if (!IsObjFast(ow)) continue;
        bool player = false; for (int k = 0; k < t.npc; k++) if (PawnOf(t.pc[k]) == ow) player = true;
        if (!player && ow != own) { char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, "TnPlayerPawn")) continue; }
        BYTE* sk = *(BYTE**)(o + skm.off); if (!IsObjFast(sk)) continue;
        char sn[96]; ObjNameStr(sk, sn, sizeof(sn)); const char* p = strstr(sn, "_CHARSKEL_"); if (!p) continue;
        Part& q = parts[np++]; q.comp = o; q.pawn = ow; strncpy_s(q.part, p + 10, _TRUNCATE); q.hidden = (*(unsigned*)(o + hid.off) & hid.mask) ? 1 : 0;
    }
    int changed = 0;
    static MirrorProp par = {}; MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par);
    for (int i = 0; i < np; i++) {
        if (parts[i].pawn == own) continue;
        // body parts of another player's pawn: shown, except the arms (the game hides the arm a weapon replaces, right
        // on every copy) and while the robot mesh itself is hidden (vehicle form)
        if (!_strnicmp(parts[i].part, "Arm", 3)) continue;
        BYTE* pa = par.off > 0 ? *(BYTE**)(parts[i].comp + par.off) : nullptr;
        if (IsObjFast(pa) && (*(unsigned*)(pa + hid.off) & hid.mask)) continue;
        int want = 0;
        if (want == parts[i].hidden) continue;
        DWORD parms[4] = { (DWORD)want, 0, 0, 0 };
        bool viaScript = CallScript(parts[i].comp, "SetHidden", parms, sizeof(parms));
        if (!viaScript) {
            unsigned* w = (unsigned*)(parts[i].comp + hid.off); if (want) *w |= hid.mask; else *w &= ~hid.mask;
            if (reat.off > 0 && reat.mask) *(unsigned*)(parts[i].comp + reat.off) |= reat.mask;
        }
        changed++;
        if (verbose) { char pn[64]; ObjLabel(parts[i].pawn, pn, sizeof(pn)); Log("partshow: %s %s hidden %d -> %d (%s)", pn, parts[i].part, parts[i].hidden, want, viaScript ? "SetHidden" : "bit + reattach"); }
    }
    return changed;
}
static void PartShowCommand(const TickObjs& t) { int n = PartShowPass(t, true); Log("partshow: %d part(s) changed", n); }

// B63 fix (2026-10-25): every 2 s on a story map, on host and guests, body parts of other players' pawns are shown
// (PartShowPass). On a guest the host's copy had Chest, Head, Legs, CapL/R hidden - only the arms and the gun drew.
// B5 leftovers (2026-10-25): in a scene the host's own pawn takes part (matinee-animated, lit - e.g. Bumblebee in the
// chapter 1 intro), but its copy on a guest is not driven by the guest's matinee (that binds the guest's own player)
// and its light environment drops out of the lights' lists: a dark, stretched robot (black chest polygons) in the
// middle of the guest's scene. Hide only a remote player's possessed pawn.
// Never hide the local pawn, current view target or an unpossessed stand-in.
static bool g_cineHideOn=false;
static void TickCineHide(const TickObjs& t,bool restore=false) {
    static DWORD next;
    DWORD now=GetTickCount();
    if(restore && !g_cineHideOn) return;
    if(!restore && ((!g_cineHide && !g_cineHideOn) || (next && (LONG)(now-next)<0))) return;
    next=now+250;
    struct HiddenPart {StoryObject mesh,owner;DWORD missingSince;};
    static HiddenPart hidden[256];
    static int nh;
    BYTE* players[16];int count=0;
    if(!restore && g_cineHide && !t.ngame && t.npc>1 && !StoryLoadBlocked()) {
        BYTE* local=nullptr;
        for(int i=0;i<t.npc;i++) if(IsObjFast(t.pc[i]) && IsLocalPC(t.pc[i])) {
            if(local) {local=nullptr;break;}
            local=t.pc[i];
        }
        if(local && (*(unsigned*)(local+0x360)&0x20000) && StoryMapNow(t)) {
            BYTE* own=PawnOf(local);
            BYTE* view=*(BYTE**)(local+0x378);
            for(int i=0;i<t.npc && count<16;i++) {
                BYTE* pc=t.pc[i];
                if(!IsObjFast(pc) || pc==local) continue;
                BYTE* p=PawnOf(pc);
                if(p && p!=own && p!=view && KindOf(p)==K_PAWN) players[count++]=p;
            }
        }
    }
    if(!count && !nh) {g_cineHideOn=false;return;}
    static MirrorProp hid={},reat={};
    MirrorPropFind("PrimitiveComponent","HiddenGame",hid);
    MirrorPropFind("ActorComponent","bNeedsReattach",reat);
    if(hid.off<=0 || !hid.mask) return;
    auto fieldsReady=[](BYTE* mesh) {
        return Rd(mesh+hid.off,4) && (reat.off<=0 || !reat.mask || Rd(mesh+reat.off,4));
    };
    int shown=0;
    for(int i=0;i<nh;) {
        auto& part=hidden[i];
        BYTE* o=part.mesh.object;
        BYTE* owner=part.owner.object;
        if(!IsObjFast(o) || !IsObjFast(owner) || !Rd(o+0x3c,sizeof(BYTE*)) || !fieldsReady(o)) {
            if(StoryObject::deferCleanup(part.missingSince,now)) {++i;continue;}
        } else if(part.mesh.matches(o) && *(BYTE**)(o+0x3c)==owner &&
                  part.owner.matches(owner) && KindOf(owner)==K_PAWN) {
            part.missingSince=0;
            unsigned* w=(unsigned*)(o+hid.off);
            if(*w & hid.mask) {
                if(InList(owner,players,count)) {++i;continue;}
                *w&=~hid.mask;
                if(reat.off>0 && reat.mask) *(unsigned*)(o+reat.off)|=reat.mask;
                ++shown;
            }
        }
        hidden[i]=hidden[--nh];
    }
    if(shown) Log("cinehide: %d mesh(es) shown again",shown);
    g_cineHideOn=count>0 || nh>0;
    if(!count || nh>=256) return;
    unsigned skeletal=SceneMeshClass(true),fixed=SceneMeshClass(false);
    if(!skeletal && !fixed) return;
    TArr* go=GObj();int added=0;
    for(int i=0;i<go->Num && nh<256;++i) {
        BYTE* o=(BYTE*)go->Data[i];if(!o) continue;
        unsigned cid=*(unsigned*)(o+0x14)&0x1fff;
        if(!cid || (cid!=skeletal && cid!=fixed)) continue;
        if(!IsObjFast(o) || !Rd(o+0x3c,sizeof(BYTE*))) continue;
        BYTE* owner=*(BYTE**)(o+0x3c);
        if(!InList(owner,players,count) || !fieldsReady(o)) continue;
        unsigned* w=(unsigned*)(o+hid.off);
        if(*w & hid.mask) continue;
        *w|=hid.mask;
        if(reat.off>0 && reat.mask) *(unsigned*)(o+reat.off)|=reat.mask;
        hidden[nh++]={StoryObject::capture(o),StoryObject::capture(owner),0};
        ++added;
    }
    if(added) Log("cinehide: scene - %d mesh(es) of player pawns hidden on this guest",added);
}

static void TickPartShow(const TickObjs& t) {
    static DWORD next = 0; DWORD now = GetTickCount();
    if ((next && (LONG)(now-next)<0) || !g_partShow) return;
    next=now+2000;
    if (g_cineHideOn || StoryLoadBlocked() || TpAnyCinematic()) return;
    if (!StoryMapNow(t)) return;
    int n = PartShowPass(t, false);
    static volatile LONG logged = 0; if (n && InterlockedIncrement(&logged) <= 20) Log("partshow: %d hidden body part(s) of other players shown", n);
}
// A transiently unreadable object on the final co-op tick may reappear
// in the front end. Only process records we already own during cleanup.
static void RetrySceneCleanup(const TickObjs& t) {
    if(shieldCleanupPending) TickProtect(t,false);
    if(g_cineHideOn) TickCineHide(t,true);
}

// `meshinfo <owner class part>` (test command, 2026-10-25, B5: NPC robots black on guests in scenes): every
// SkeletalMeshComponent whose owner's class contains the text: mesh, hidden, its LightEnvironment (class, bEnabled),
// bAcceptsLights / bAcceptsDynamicLights, LightingChannels word, CastShadow - to diff host and guest.
static void MeshInfoCommand(const char* want) {
    static MirrorProp owner = { 0x3c, 0, true }, skm = {}, hid = {}, le = {}, leOn = {}, acc = {}, accDyn = {}, chan = {}, shad = {}, mats = {};
    MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm); MirrorPropFind("PrimitiveComponent", "HiddenGame", hid);
    MirrorPropFind("PrimitiveComponent", "LightEnvironment", le); MirrorPropFind("LightEnvironmentComponent", "bEnabled", leOn);
    MirrorPropFind("PrimitiveComponent", "bAcceptsLights", acc); MirrorPropFind("PrimitiveComponent", "bAcceptsDynamicLights", accDyn);
    MirrorPropFind("PrimitiveComponent", "LightingChannels", chan); MirrorPropFind("PrimitiveComponent", "CastShadow", shad);
    MirrorPropFind("MeshComponent", "Materials", mats);
    unsigned cid = ClassIdByName("SkeletalMeshComponent"); if (!cid) return;
    TArr* go = GObj(); int n = 0;
    auto bit = [](BYTE* o, MirrorProp& q) { return q.off > 0 && q.mask && Rd(o + q.off, 4) ? ((*(unsigned*)(o + q.off) & q.mask) ? 1 : 0) : -1; };
    for (int i = 0; i < go->Num && n < 60; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + owner.off); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (strcmp(want, "*") && !strstr(oc, want)) continue;
        if (!strcmp(want, "*")) { static char seen[64][64]; static int ns = 0; bool k = false; for (int j = 0; j < ns; j++) if (!strcmp(seen[j], oc)) k = true; if (k) continue; if (ns < 64) strcpy_s(seen[ns++], oc); }
        char on[64], sn[64] = "-"; ObjLabel(ow, on, sizeof(on)); BYTE* sk = skm.off > 0 ? *(BYTE**)(o + skm.off) : nullptr; if (IsObjFast(sk)) ObjLabel(sk, sn, sizeof(sn));
        // the light environment by content: the first pointer in the mesh to a *LightEnvironmentComponent
        BYTE* l = nullptr; int loff = 0;
        for (int w = 0x40; w < 0x400 && !l; w += 4) { BYTE* q = nullptr; __try { q = *(BYTE**)(o + w); } __except (EXCEPTION_EXECUTE_HANDLER) { break; } if (IsObjFast(q)) { char qc[64] = ""; ClassNameOf(q, qc, sizeof(qc)); if (strstr(qc, "LightEnvironmentComponent")) { l = q; loff = w; } } }
        char ln[64] = "-", lc[64] = ""; if (IsObjFast(l)) { ObjLabel(l, ln, sizeof(ln)); _snprintf_s(lc, _TRUNCATE, "+%x ", loff); size_t z = strlen(lc); ClassNameOf(l, lc + z, sizeof(lc) - z); }
        int lon = IsObjFast(l) ? bit(l, leOn) : -1;
        unsigned ch = chan.off > 0 && Rd(o + chan.off, 4) ? *(unsigned*)(o + chan.off) : 0;
        TArr* ma = mats.off > 0 ? (TArr*)(o + mats.off) : nullptr; int nm = ma && Rd(ma, 12) ? ma->Num : -1;
        char m0[64] = "-"; if (nm > 0 && Rd(ma->Data, 4) && IsObjFast((BYTE*)ma->Data[0])) ObjLabel((BYTE*)ma->Data[0], m0, sizeof(m0));
        Log("meshinfo: %s (%s) %s hid=%d le=%s(%s) leOn=%d acc=%d accDyn=%d chan=%08x shadow=%d mats=%d %s", on, oc, sn, bit(o, hid), ln, lc, lon, bit(o, acc), bit(o, accDyn), ch, bit(o, shad), nm, m0);
        n++;
    }
    Log("meshinfo: %d mesh(es) for '%s'", n, want);
}

// B5 fix (2026-10-25): NPC robots in scenes (TnMeshSetActorMAT) and player pawns are a master SkeletalMeshComponent
// (RB_Iconic_SKEL / RB_NpcAi_SKEL) plus part meshes (*_CHARSKEL_*) with ParentAnimComponent = the master. On the host
// every part uses the master's LightEnvironment; on a guest the parts had another light environment (never lit) ->
// black robots with only their emissive bits showing. Every 2 s on story maps (host and guests): a part whose
// LightEnvironment (+0x100, checked to be a *LightEnvironmentComponent) differs from its master's gets the master's,
// and is reattached (ActorComponent.bNeedsReattach) so the render proxy uses it. Ini lightfix (default 1).
static int LightFixPass(bool verbose) {
    static MirrorProp par = {}, reat = {};
    MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par); MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
    unsigned cid = SceneMeshClass(true); if (!cid || par.off <= 0) return 0;
    auto isLE = [](BYTE* q) { if (!IsObjFast(q)) return false; char qc[64] = ""; ClassNameOf(q, qc, sizeof(qc)); return strstr(qc, "LightEnvironmentComponent") != nullptr; };
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* pa = *(BYTE**)(o + par.off); if (!IsObjFast(pa) || pa == o) continue;
        BYTE* mine = *(BYTE**)(o + 0x100); BYTE* theirs = *(BYTE**)(pa + 0x100);
        if (mine == theirs || !isLE(theirs) || (mine && !isLE(mine))) continue;
        *(BYTE**)(o + 0x100) = theirs;
        if (reat.off > 0 && reat.mask) *(unsigned*)(o + reat.off) |= reat.mask;
        n++;
        if (verbose) { char on[64], ln[64], tn[64] = "-"; ObjLabel(o, on, sizeof(on)); ObjLabel(theirs, ln, sizeof(ln)); if (IsObjFast(mine)) ObjLabel(mine, tn, sizeof(tn)); Log("lightfix: %s light environment %s -> master's %s", on, tn, ln); }
    }
    // 2026-10-25: parts attached to sockets (static meshes like Ratchet's wheels) have no ParentAnimComponent; on a guest
    // they pointed at a light environment without an owner (unlit -> black). Any mesh of a scene robot / pawn whose light
    // environment is not owned by its actor gets the actor's master mesh light environment.
    unsigned sid = SceneMeshClass(false);
    std::unordered_map<BYTE*, BYTE*> masterLE;   // actor -> light environment of its master skeletal mesh
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        if (IsObjFast(*(BYTE**)(o + par.off))) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); BYTE* le = *(BYTE**)(o + 0x100); if (!IsObjFast(ow) || !isLE(le) || *(BYTE**)(le + 0x3c) != ow) continue;
        masterLE.emplace(ow, le);
    }
    for (int i = 0; i < go->Num && sid; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned c = *(unsigned*)(o + 0x14) & 0x1fff; if (c != sid && c != cid) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        auto it = masterLE.find(ow); if (it == masterLE.end()) continue;
        BYTE* mine = *(BYTE**)(o + 0x100); if (mine == it->second || (mine && !isLE(mine))) continue;
        if (isLE(mine) && *(BYTE**)(mine + 0x3c) == ow) continue;   // the actor's own (second) light environment: leave it
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, "MeshSetActor") && !strstr(oc, "Pawn")) continue;
        *(BYTE**)(o + 0x100) = it->second;
        if (reat.off > 0 && reat.mask) *(unsigned*)(o + reat.off) |= reat.mask;
        n++;
        if (verbose) { char on[64], ln[64], tn[64] = "-"; ObjLabel(o, on, sizeof(on)); ObjLabel(it->second, ln, sizeof(ln)); if (IsObjFast(mine)) ObjLabel(mine, tn, sizeof(tn)); Log("lightfix: %s (socket part) light environment %s -> actor's %s", on, tn, ln); }
    }
    return n;
}
static void TickLightFix(const TickObjs& t) {
    static DWORD next = 0; DWORD now = GetTickCount();
    if ((next && (LONG)(now - next)<0) || !g_lightFix || TpAnyCinematic()) return; next=now+2000;
    if (StoryLoadBlocked() || !StoryMapNow(t)) return;
    static volatile LONG logged = 0; bool verbose = logged < 3;
    int n = LightFixPass(verbose);
    if (n && InterlockedIncrement(&logged) <= 30) Log("lightfix: %d part mesh(es) given their master's light environment", n);
}
static void LightFixCommand() { int n = LightFixPass(true); Log("lightfix: %d part mesh(es) fixed (command)", n); }

// `soundinfo <file>` (2026-10-25, Quality Audio Logs mod: audio logs ignore the volume sliders): every SoundCue with its
// package, SoundClass (FName) and VolumeMultiplier, one line each, to diff the original TransGame.xxx against the mod's.
static void SoundInfoCommand(const char* file) {
    static MirrorProp cls = {}, vol = {};
    MirrorPropFind("SoundCue", "SoundClass", cls); MirrorPropFind("SoundCue", "VolumeMultiplier", vol);
    unsigned cid = ClassIdByName("SoundCue"); if (!cid) { Log("soundinfo: no SoundCue class"); return; }
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) { Log("soundinfo: cannot write %s", file); return; }
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        char nm[96] = "", pk[96] = "?", cn[96] = "-";
        ObjLabel(o, nm, sizeof(nm));
        for (int h = 0x10; h <= 0x3c; h += 4) { BYTE* q = *(BYTE**)(o + h); if (!IsObjFast(q) || q == o) continue; char qc[64] = ""; ClassNameOf(q, qc, sizeof(qc)); if (!strcmp(qc, "Package")) { ObjNameStr(q, pk, sizeof(pk)); break; } }
        if (cls.off > 0) { unsigned packed = *(unsigned*)(o + cls.off); NameAt((int)(packed >> 14), cn, sizeof(cn)); }
        float v = vol.off > 0 ? *(float*)(o + vol.off) : -1.f;
        fprintf(f, "%s|%s|%s|%.3f\n", pk, nm, cn, v); n++;
    }
    fclose(f); Log("soundinfo: %d SoundCue(s) -> %s (SoundClass +0x%x, VolumeMultiplier +0x%x)", n, file, cls.off, vol.off);
}
// `namefind <substring> <file>`: every live object whose name contains the substring (case-insensitive), with its class
// and address; for finding what a mod package changed (soundinfo above).
static void NameFindCommand(const char* args) {
    char want[64] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%63s %259s", want, (unsigned)sizeof(want), file, (unsigned)sizeof(file)) < 2) return;
    _strlwr_s(want);
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char nm[128] = "", lw[128]; ObjLabel(o, nm, sizeof(nm)); strcpy_s(lw, nm); _strlwr_s(lw);
        if (!strstr(lw, want)) continue;
        char cn[64] = ""; ClassNameOf(o, cn, sizeof(cn)); fprintf(f, "%s|%s\n", cn, nm); n++;
    }
    fclose(f); Log("namefind: %d object(s) with '%s' -> %s", n, want, file);
}

// `lightdump <file>` (2026-10-25, owner: "some parts are still black, animations only half fixed"): every mesh component
// (skeletal and static) of characters - TnMeshSetActorMAT and pawns - with its parent (ParentAnimComponent / attach
// parent), light environment, its bEnabled, HiddenGame, mesh and first material; host and guest dumps are diffed by
// owner class + mesh name.
static void LightDumpCommand(const char* file) {
    static MirrorProp par = {}, leOn = {}, hid = {}, skm = {}, stm = {}, mats = {}, ap = {};
    MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par); MirrorPropFind("LightEnvironmentComponent", "bEnabled", leOn);
    MirrorPropFind("PrimitiveComponent", "HiddenGame", hid); MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm);
    MirrorPropFind("StaticMeshComponent", "StaticMesh", stm); MirrorPropFind("MeshComponent", "Materials", mats);
    MirrorPropFind("SkeletalMeshComponent", "AttachedComponents", ap);
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"), c2 = ClassIdByName("StaticMeshComponent");
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    auto isLE = [](BYTE* q) { if (!IsObjFast(q)) return false; char qc[64] = ""; ClassNameOf(q, qc, sizeof(qc)); return strstr(qc, "LightEnvironmentComponent") != nullptr; };
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff;
        if (cid != c1 && cid != c2) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc));
        if (!strstr(oc, "MeshSetActor") && !strstr(oc, "Pawn")) continue;
        char on[64] = "", mn[96] = "-", pn[64] = "-", ln[64] = "-", m0[96] = "-";
        ObjLabel(ow, on, sizeof(on));
        MirrorProp& mp = cid == c1 ? skm : stm; BYTE* me = mp.off > 0 ? *(BYTE**)(o + mp.off) : nullptr; if (IsObjFast(me)) ObjLabel(me, mn, sizeof(mn));
        BYTE* pa = (cid == c1 && par.off > 0) ? *(BYTE**)(o + par.off) : nullptr; if (IsObjFast(pa)) { BYTE* pm = skm.off > 0 ? *(BYTE**)(pa + skm.off) : nullptr; if (IsObjFast(pm)) ObjLabel(pm, pn, sizeof(pn)); else ObjLabel(pa, pn, sizeof(pn)); }
        BYTE* l = *(BYTE**)(o + 0x100); int lon = -1;
        char lo[64] = "-";
        if (isLE(l)) { ObjLabel(l, ln, sizeof(ln)); if (leOn.off > 0 && leOn.mask) lon = (*(unsigned*)(l + leOn.off) & leOn.mask) ? 1 : 0; BYTE* low = *(BYTE**)(l + 0x3c); if (IsObjFast(low)) ObjLabel(low, lo, sizeof(lo)); } else if (l) strcpy_s(ln, "?");
        int h = (hid.off > 0 && hid.mask) ? ((*(unsigned*)(o + hid.off) & hid.mask) ? 1 : 0) : -1;
        TArr* ma = mats.off > 0 ? (TArr*)(o + mats.off) : nullptr; if (ma && Rd(ma, 12) && ma->Num > 0 && Rd(ma->Data, 4) && IsObjFast((BYTE*)ma->Data[0])) ObjLabel((BYTE*)ma->Data[0], m0, sizeof(m0));
        char cn[48] = ""; ClassNameOf(o, cn, sizeof(cn));
        fprintf(f, "%s|%s|%s|%s|parent=%s|le=%s|leOn=%d|hid=%d|mat=%s|leOwner=%s\n", oc, on, cn, mn, pn, ln, lon, h, m0, lo); n++;
    }
    fclose(f); Log("lightdump: %d mesh(es) -> %s", n, file);
}

// `lightsdump <file>` (2026-10-25, B5 leftovers: guests' robots look flatter): every light component (point, spot,
// directional, sky, dominant...) with its owner actor, bEnabled, Brightness, LightColor and lighting channels, to diff
// host and guest (level actors have the same names on both).
static void LightsDumpCommand(const char* file) {
    static MirrorProp en = {}, br = {}, col = {}, ch = {}, cast = {};
    MirrorPropFind("LightComponent", "bEnabled", en); MirrorPropFind("LightComponent", "Brightness", br);
    MirrorPropFind("LightComponent", "LightColor", col); MirrorPropFind("LightComponent", "LightingChannels", ch);
    MirrorPropFind("LightComponent", "CastShadows", cast);
    if (cast.off > 0) { en.off = cast.off; en.mask = 1; }   // the "largest offset" guess for bEnabled was outside the object; it sits next to CastShadows
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        __try {
        char cn[64] = ""; ClassNameOf(o, cn, sizeof(cn));
        size_t l = strlen(cn); if (l < 14 || strcmp(cn + l - 14, "LightComponent") || !strncmp(cn, "Default__", 9)) continue;
        char nm[64] = ""; ObjLabel(o, nm, sizeof(nm)); if (!strncmp(nm, "Default__", 9)) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); char on[64] = "-", oc[64] = "";
        if (IsObjFast(ow)) { ObjLabel(ow, on, sizeof(on)); ClassNameOf(ow, oc, sizeof(oc)); }
        int e = (en.off > 0 && en.mask) ? ((*(unsigned*)(o + en.off) & en.mask) ? 1 : 0) : -1;
        float b = br.off > 0 ? *(float*)(o + br.off) : -1.f;
        unsigned c = col.off > 0 ? *(unsigned*)(o + col.off) : 0, chv = ch.off > 0 ? *(unsigned*)(o + ch.off) : 0;
        int cs = (cast.off > 0 && cast.mask) ? ((*(unsigned*)(o + cast.off) & cast.mask) ? 1 : 0) : -1;
        fprintf(f, "%s|%s|%s|%s|en=%d|br=%.3f|col=%08x|ch=%08x|cast=%d\n", cn, oc, on, nm, e, b, c, chv, cs); n++;
        } __except (EXCEPTION_EXECUTE_HANDLER) {}
    }
    fclose(f); Log("lightsdump: %d light(s) -> %s (bEnabled +0x%x/%x Brightness +0x%x)", n, file, en.off, en.mask, br.off);
}
// `classprops <Class> <file>`: the script variables declared by a class (property objects whose Outer is that class),
// with type, offset (+0x30 >> 20) and bool mask, and for every live instance (up to 40) their values as words.
static void ClassPropsCommand(const char* args) {
    char cls[80] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%79s %259s", cls, (unsigned)sizeof(cls), file, (unsigned)sizeof(file)) < 2) return;
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    TArr* go = GObj(); struct P { char n[64]; char t[40]; int off; unsigned mask; }; std::vector<P> ps;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char cn[48] = ""; ClassNameOf(o, cn, sizeof(cn)); size_t l = strlen(cn);
        if (l < 8 || strcmp(cn + l - 8, "Property")) continue;
        if (!MirrorOuterIs(o, cls)) continue;
        P p = {}; ObjNameStr(o, p.n, sizeof(p.n)); strcpy_s(p.t, cn); p.off = (int)(*(unsigned*)(o + 0x30) >> 20);
        p.mask = strcmp(cn, "BoolProperty") ? 0 : *(unsigned*)(o + 0x40); ps.push_back(p);
        fprintf(f, "PROP %s %s +0x%x mask %x\n", p.n, p.t, p.off, p.mask);
    }
    unsigned cid = ClassIdByName(cls); int k = 0;
    for (int i = 0; i < go->Num && cid && k < 40; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        char on[64] = ""; ObjLabel(o, on, sizeof(on)); fprintf(f, "OBJ %s\n", on); k++;
        for (auto& p : ps) {
            if (!Rd(o + p.off, 4)) continue;
            unsigned w = *(unsigned*)(o + p.off);
            char ref[64] = ""; if (IsObjFast((BYTE*)(UINT_PTR)w)) ObjLabel((BYTE*)(UINT_PTR)w, ref, sizeof(ref));
            fprintf(f, "  %s = %08x %s%s\n", p.n, p.mask ? ((w & p.mask) ? 1 : 0) : w, ref, !strcmp(p.t, "FloatProperty") ? "" : "");
            if (!strcmp(p.t, "FloatProperty")) fprintf(f, "    (float %.3f)\n", *(float*)(o + p.off));
        }
    }
    fclose(f); Log("classprops: %d prop(s), %d object(s) of %s -> %s", (int)ps.size(), k, cls, file);
}
// `hideowner <owner class substring> <1|0>`: HiddenGame on/off for every mesh component whose owner's class contains
// the substring (B5 leftovers: which actor draws the black stretched polygons on the guest).
static void HideOwnerCommand(const char* args) {
    char want[64] = ""; int on = 1; sscanf_s(args, "%63s %d", want, (unsigned)sizeof(want), &on);
    static MirrorProp hid = {}; MirrorPropFind("PrimitiveComponent", "HiddenGame", hid); if (hid.off <= 0 || !hid.mask) return;
    static MirrorProp reat = {}; MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"), c2 = ClassIdByName("StaticMeshComponent");
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff; if (cid != c1 && cid != c2) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        unsigned* w = (unsigned*)(o + hid.off); if (on) *w |= hid.mask; else *w &= ~hid.mask; n++;
        if (reat.off > 0 && reat.mask) *(unsigned*)(o + reat.off) |= reat.mask;
    }
    Log("hideowner: %s %d -> %d mesh(es)", want, on, n);
}
// `micdump <owner class substring> <file>` (B5 leftovers, owner: "metallic / reflection missing on the guest"): for every
// mesh of matching owners, the materials of its SkeletalMesh asset (or the component's own) with their parent and
// parameter values (scalar / vector / texture), names resolved, to diff host and guest. FName is 4 bytes here
// (packed index << 14 | number), so the elements are 24 (scalar, texture) and 36 (vector) bytes.
static void MicDumpValues(FILE* f, BYTE* mi, int depth) {
    static MirrorProp par = {}, sc = {}, ve = {}, tx = {};
    MirrorPropFind("MaterialInstance", "Parent", par); MirrorPropFind("MaterialInstanceConstant", "ScalarParameterValues", sc);
    MirrorPropFind("MaterialInstanceConstant", "VectorParameterValues", ve); MirrorPropFind("MaterialInstanceConstant", "TextureParameterValues", tx);
    char mn[96] = "-", cn[48] = ""; ObjLabel(mi, mn, sizeof(mn)); ClassNameOf(mi, cn, sizeof(cn));
    fprintf(f, "%*sMAT %s (%s)\n", depth * 2, "", mn, cn);
    if (!strstr(cn, "MaterialInstance") || depth > 4) return;
    struct { MirrorProp* p; int sz; const char* k; } arr[] = { { &sc, 28, "S" }, { &ve, 40, "V" }, { &tx, 28, "T" } };   // name 8 bytes (packed + 0), value, GUID
    for (auto& a : arr) {
        if (a.p->off <= 0 || !Rd(mi + a.p->off, 12)) continue;
        TArr* t = (TArr*)(mi + a.p->off); if (t->Num < 0 || t->Num > 64 || (t->Num && !Rd(t->Data, t->Num * a.sz))) continue;
        { static int raw = 0; if (raw < 6 && t->Num >= 2 && Rd(t->Data, 64)) { raw++; fprintf(f, "%*s  RAW %s n=%d:", depth * 2, "", a.k, t->Num); for (int w = 0; w < 16; w++) fprintf(f, " %08x", ((unsigned*)t->Data)[w]); fprintf(f, "\n"); } }
        for (int i = 0; i < t->Num; i++) {
            BYTE* e = (BYTE*)t->Data + i * a.sz; char pn[64] = "?"; NameAt((int)(*(unsigned*)e >> 14), pn, sizeof(pn));
            if (a.k[0] == 'S') fprintf(f, "%*s  S %s = %.3f\n", depth * 2, "", pn, *(float*)(e + 8));
            else if (a.k[0] == 'V') fprintf(f, "%*s  V %s = %.3f %.3f %.3f %.3f\n", depth * 2, "", pn, *(float*)(e + 8), *(float*)(e + 12), *(float*)(e + 16), *(float*)(e + 20));
            else { BYTE* tex = *(BYTE**)(e + 8); char tn[96] = "none"; if (IsObjFast(tex)) ObjLabel(tex, tn, sizeof(tn)); fprintf(f, "%*s  T %s = %s\n", depth * 2, "", pn, tn); }
        }
    }
    BYTE* p = par.off > 0 ? *(BYTE**)(mi + par.off) : nullptr;
    if (IsObjFast(p)) MicDumpValues(f, p, depth + 1);
}
static void MicDumpCommand(const char* args) {
    char want[64] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%63s %259s", want, (unsigned)sizeof(want), file, (unsigned)sizeof(file)) < 2) return;
    static MirrorProp skm = {}, mats = {}, smats = {};
    MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm); MirrorPropFind("MeshComponent", "Materials", mats); MirrorPropFind("SkeletalMesh", "Materials", smats);
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    fprintf(f, "offsets: SkeletalMesh.Materials +0x%x MeshComponent.Materials +0x%x\n", smats.off, mats.off);
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"); TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != c1) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        char on[64] = "", sn[96] = "-"; ObjLabel(ow, on, sizeof(on));
        BYTE* sk = skm.off > 0 ? *(BYTE**)(o + skm.off) : nullptr; if (IsObjFast(sk)) ObjLabel(sk, sn, sizeof(sn));
        fprintf(f, "MESH %s %s\n", on, sn); n++;
        TArr* own = mats.off > 0 ? (TArr*)(o + mats.off) : nullptr;
        TArr* use = (own && Rd(own, 12) && own->Num > 0) ? own : nullptr;
        // SkeletalMesh.Materials by content (the name lookup picked the component's offset): a TArray whose first
        // element is a material object
        if (!use && IsObjFast(sk))
            for (int w = 0x30; w < 0x300 && !use; w += 4) {
                TArr* t = (TArr*)(sk + w); if (!Rd(t, 12) || t->Num <= 0 || t->Num > 16 || t->Max < t->Num || !Rd(t->Data, 4)) continue;
                BYTE* m0 = (BYTE*)t->Data[0]; if (!IsObjFast(m0)) continue;
                char mc[48] = ""; ClassNameOf(m0, mc, sizeof(mc)); if (strstr(mc, "Material")) { use = t; if (n < 2) fprintf(f, "  (SkeletalMesh materials at +0x%x)\n", w); }
            }
        if (!use || !Rd(use, 12) || use->Num <= 0 || use->Num > 16 || !Rd(use->Data, use->Num * 4)) continue;
        for (int m = 0; m < use->Num; m++) { BYTE* mi = (BYTE*)use->Data[m]; if (IsObjFast(mi)) MicDumpValues(f, mi, 1); }
    }
    fclose(f); Log("micdump: %d mesh(es) of '%s' -> %s", n, want, file);
}
// `forcemips <owner class substring> <1|0>` (B5 leftovers): PrimitiveComponent.bForceMipStreaming on the meshes of
// matching owners - the host prestreams character textures before scenes (Kismet "Stream In Textures", server only),
// a guest may render them with low mips (flat, no metal detail).
static int ForceMipsPass(const char* want, int on) {
    static MirrorProp fm = {}; MirrorPropFind("PrimitiveComponent", "bForceMipStreaming", fm); if (fm.off <= 0 || !fm.mask) return -1;
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"), c2 = ClassIdByName("StaticMeshComponent");
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff; if (cid != c1 && cid != c2) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        unsigned* w = (unsigned*)(o + fm.off); bool was = (*w & fm.mask) != 0;
        if (on && !was) { *w |= fm.mask; n++; } else if (!on && was) { *w &= ~fm.mask; n++; }
    }
    return n;
}
static void ForceMipsCommand(const char* args) {
    char want[64] = ""; int on = 1; sscanf_s(args, "%63s %d", want, (unsigned)sizeof(want), &on);
    Log("forcemips: %s %d -> %d mesh(es) changed", want, on, ForceMipsPass(want, on));
}
// `propsat <offset>`: every script property object with that offset (+0x30 >> 20), its class, bool mask and owner class
static void PropsAtOffsetCommand(const char* args) {
    int want = (int)strtol(args, nullptr, 0); TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num && n < 80; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char cn[48] = ""; ClassNameOf(o, cn, sizeof(cn)); size_t l = strlen(cn); if (l < 8 || strcmp(cn + l - 8, "Property")) continue;
        if ((int)(*(unsigned*)(o + 0x30) >> 20) != want) continue;
        char nm[64] = "", ow[64] = "?";
        ObjNameStr(o, nm, sizeof(nm));
        for (int h = 0x10; h <= 0x3c; h += 4) { BYTE* q = *(BYTE**)(o + h); if (IsObjFast(q) && q != o) { char qc[48] = ""; ClassNameOf(q, qc, sizeof(qc)); if (!strcmp(qc, "Class") || !strcmp(qc, "ScriptStruct")) { ObjNameStr(q, ow, sizeof(ow)); break; } } }
        unsigned mask = strcmp(cn, "BoolProperty") ? 0 : *(unsigned*)(o + 0x40);
        Log("propsat: +0x%x %s.%s %s mask %08x", want, ow, nm, cn, mask); n++;
    }
    Log("propsat: %d property(ies) at +0x%x", n, want);
}
// `reattach <component class> <owner class substring|*>` (B5 leftovers): ActorComponent.bNeedsReattach on matching
// components. On guests the lights' AffectedLightEnvironments lists (+0x104) held 1-3 fewer entries than on the host
// (the robots' light environments were not registered with the lights): reattaching rebuilds those links.
static int ReattachPass(const char* cls, const char* want) {
    static MirrorProp reat = {}; MirrorPropFind("ActorComponent", "bNeedsReattach", reat); if (reat.off <= 0 || !reat.mask) return -1;
    unsigned cid = ClassIdByName(cls); if (!cid) return -2;
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        if (strcmp(want, "*")) { char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue; }
        *(unsigned*)(o + reat.off) |= reat.mask; n++;
    }
    return n;
}
static void ReattachCommand(const char* args) {
    char cls[64] = "", want[64] = "*"; sscanf_s(args, "%63s %63s", cls, (unsigned)sizeof(cls), want, (unsigned)sizeof(want));
    Log("reattach: %s of %s -> %d", cls, want, ReattachPass(cls, want));
}
// `lecount <file>`: AffectedLightEnvironments.Num (+0x108) of every light component, to compare host and guest
static void LeCountCommand(const char* file) {
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return; TArr* go = GObj(); int n = 0, tot = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char cn[64] = ""; ClassNameOf(o, cn, sizeof(cn)); size_t l = strlen(cn); if (l < 14 || strcmp(cn + l - 14, "LightComponent")) continue;
        char nm[64] = ""; ObjLabel(o, nm, sizeof(nm)); int c = *(int*)(o + 0x108); fprintf(f, "%s %s %d", cn, nm, c); n++; tot += c;
        BYTE** arr = *(BYTE***)(o + 0x104);
        if (c > 0 && c < 400 && Rd(arr, c * 4)) for (int k = 0; k < c; k++) { BYTE* le = arr[k]; char ow[64] = "?"; if (IsObjFast(le)) { BYTE* lo = *(BYTE**)(le + 0x3c); if (IsObjFast(lo)) ObjLabel(lo, ow, sizeof(ow)); else ObjLabel(le, ow, sizeof(ow)); } fprintf(f, " %s", ow); }
        fprintf(f, "\n");
    }
    fclose(f); Log("lecount: %d light(s), %d light environment links -> %s", n, tot, file);
}
// `hidemesh <mesh name substring|*> <1|0>`: HiddenGame (+ reattach) on every skeletal/static mesh component of scene
// robots and pawns whose mesh asset name contains the substring (B5 leftovers: which part draws the black polygons)
static void HideMeshCommand(const char* args) {
    char want[64] = ""; int on = 1; sscanf_s(args, "%63s %d", want, (unsigned)sizeof(want), &on);
    static MirrorProp hid = {}, reat = {}, skm = {}, stm = {};
    MirrorPropFind("PrimitiveComponent", "HiddenGame", hid); MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
    MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm); MirrorPropFind("StaticMeshComponent", "StaticMesh", stm);
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"), c2 = ClassIdByName("StaticMeshComponent"); TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff; if (cid != c1 && cid != c2) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, "MeshSetActor") && !strstr(oc, "Pawn")) continue;
        MirrorProp& mp = cid == c1 ? skm : stm; BYTE* me = mp.off > 0 ? *(BYTE**)(o + mp.off) : nullptr; char mn[96] = "";
        if (IsObjFast(me)) ObjLabel(me, mn, sizeof(mn)); if (strcmp(want, "*") && !strstr(mn, want)) continue;
        unsigned* w = (unsigned*)(o + hid.off); if (on) *w |= hid.mask; else *w &= ~hid.mask;
        if (reat.off > 0) *(unsigned*)(o + reat.off) |= reat.mask; n++;
    }
    Log("hidemesh: %s %d -> %d", want, on, n);
}
// `animnodes <owner class substring> <file>` (B5 leftovers: a scene robot on the guest shows only a black stretched
// chest = parts not animated): per master skeletal mesh (no ParentAnimComponent) the anim node list count (+0x224),
// AnimTreeTemplate (+0x210) and the tree instance Animations (+0x214)
static void AnimNodesCommand(const char* args) {
    char want[64] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%63s %259s", want, (unsigned)sizeof(want), file, (unsigned)sizeof(file)) < 2) return;
    static MirrorProp par = {}, skm = {}; MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par); MirrorPropFind("SkeletalMeshComponent", "SkeletalMesh", skm);
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    unsigned cid = ClassIdByName("SkeletalMeshComponent"); TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        if (par.off > 0 && IsObjFast(*(BYTE**)(o + par.off))) continue;
        char on[64] = "", sn[96] = "-", tn[96] = "-", an[96] = "-"; ObjLabel(ow, on, sizeof(on));
        BYTE* sk = skm.off > 0 ? *(BYTE**)(o + skm.off) : nullptr; if (IsObjFast(sk)) ObjLabel(sk, sn, sizeof(sn));
        BYTE* tt = *(BYTE**)(o + 0x210); if (IsObjFast(tt)) ObjLabel(tt, tn, sizeof(tn));
        BYTE* at = *(BYTE**)(o + 0x214); if (IsObjFast(at)) ObjLabel(at, an, sizeof(an));
        TArr* nl = (TArr*)(o + 0x224); int nodes = Rd(nl, 12) ? nl->Num : -1;
        fprintf(f, "%s|%s|nodes=%d|template=%s|tree=%s\n", on, sn, nodes, tn, an); n++;
    }
    fclose(f); Log("animnodes: %d master mesh(es) of '%s' -> %s", n, want, file);
}
// `animstate <owner class substring> <file>` (B5 leftovers / scene animations on guests): every AnimNodeSequence whose
// SkelComponent belongs to a matching owner: animation name, current time, rate, playing; plus every MatineeActor's
// position / playing. Host and guest dumps are diffed by owner + node.
static void AnimStateCommand(const char* args) {
    char want[64] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%63s %259s", want, (unsigned)sizeof(want), file, (unsigned)sizeof(file)) < 2) return;
    static MirrorProp sk = {}, nm = {}, tm = {}, rt = {}, pl = {}, as = {}, mpos = {}, mplay = {}, mact = {};
    MirrorPropFind("AnimNode", "SkelComponent", sk); MirrorPropFind("AnimNodeSequence", "AnimSeqName", nm);
    MirrorPropFind("AnimNodeSequence", "CurrentTime", tm); MirrorPropFind("AnimNodeSequence", "Rate", rt);
    MirrorPropFind("AnimNodeSequence", "bPlaying", pl); MirrorPropFind("AnimNodeSequence", "AnimSeq", as);
    MirrorPropFind("MatineeActor", "Position", mpos); MirrorPropFind("MatineeActor", "bIsPlaying", mplay); MirrorPropFind("MatineeActor", "InterpAction", mact);
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return;
    fprintf(f, "offsets SkelComponent +%x AnimSeqName +%x CurrentTime +%x Rate +%x bPlaying +%x/%x AnimSeq +%x | Matinee Position +%x bIsPlaying +%x/%x InterpAction +%x\n",
            sk.off, nm.off, tm.off, rt.off, pl.off, pl.mask, as.off, mpos.off, mplay.off, mplay.mask, mact.off);
    TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char cn[64] = ""; ClassNameOf(o, cn, sizeof(cn));
        if (!strcmp(cn, "MatineeActor")) {
            char on[64] = "", an[64] = "-"; ObjLabel(o, on, sizeof(on)); BYTE* a = mact.off > 0 ? *(BYTE**)(o + mact.off) : nullptr; if (IsObjFast(a)) ObjLabel(a, an, sizeof(an));
            static MirrorProp ipos = {}, iplay = {}, igi = {}, irate = {};
            MirrorPropFind("SeqAct_Interp", "Position", ipos); MirrorPropFind("SeqAct_Interp", "bIsPlaying", iplay); MirrorPropFind("SeqAct_Interp", "GroupInst", igi); MirrorPropFind("SeqAct_Interp", "PlayRate", irate);
            float ip = -1.f, ir = -1.f; int ipl = -1, ng = -1;
            unsigned fb8 = 0, fbc = 0, fc0 = 0;
            // the name lookup took MatineeActor's offsets; SeqAct_Interp (UE3 layout): flags, PlayRate +0xc4, Position +0xc8, GroupInst +0xd8
            if (IsObjFast(a) && Rd(a, 0xe4)) { ir = *(float*)(a + 0xc4); ip = *(float*)(a + 0xc8); ng = ((TArr*)(a + 0xd8))->Num; fb8 = *(unsigned*)(a + 0xb8); fbc = *(unsigned*)(a + 0xbc); fc0 = *(unsigned*)(a + 0xc0); (void)ipl; }
            int playingNow = (mplay.off > 0 && mplay.mask) ? ((*(unsigned*)(o + mplay.off) & mplay.mask) ? 1 : 0) : -1;
            fprintf(f, "MATINEE %s action=%s pos=%.3f playing=%d | interp pos=%.3f rate=%.2f groups=%d flags b8=%08x bc=%08x c0=%08x\n", on, an, mpos.off > 0 ? *(float*)(o + mpos.off) : -1.f, playingNow, ip, ir, ng, fb8, fbc, fc0);
            if (playingNow == 1 && ng > 0 && ng < 200 && Rd(((TArr*)(a + 0xd8))->Data, ng * 4)) {
                static MirrorProp gg = {}, ga = {}, gn = {};
                MirrorPropFind("InterpGroupInst", "Group", gg); MirrorPropFind("InterpGroupInst", "GroupActor", ga); MirrorPropFind("InterpGroup", "GroupName", gn);
                for (int g = 0; g < ng; g++) {
                    BYTE* gi = (BYTE*)((TArr*)(a + 0xd8))->Data[g]; if (!IsObjFast(gi)) continue;
                    char gname[64] = "?", aname[64] = "-", gcls[48] = ""; ClassNameOf(gi, gcls, sizeof(gcls));
                    BYTE* grp = gg.off > 0 ? *(BYTE**)(gi + gg.off) : nullptr; if (IsObjFast(grp) && gn.off > 0) NameAt((int)(*(unsigned*)(grp + gn.off) >> 14), gname, sizeof(gname));
                    BYTE* act = ga.off > 0 ? *(BYTE**)(gi + ga.off) : nullptr; if (IsObjFast(act)) ObjLabel(act, aname, sizeof(aname));
                    fprintf(f, "  GROUP %s %s actor=%s\n", gcls, gname, aname);
                }
            }
            continue;
        }
        if (!strstr(cn, "AnimNodeSequence") || sk.off <= 0) continue;
        BYTE* c = *(BYTE**)(o + sk.off); if (!IsObjFast(c)) continue;
        BYTE* ow = *(BYTE**)(c + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        char on[64] = "", nn[64] = "", sn[96] = "-", seq[96] = "-"; ObjLabel(ow, on, sizeof(on)); ObjNameStr(o, nn, sizeof(nn));
        if (nm.off > 0) NameAt((int)(*(unsigned*)(o + nm.off) >> 14), sn, sizeof(sn));
        BYTE* s = as.off > 0 ? *(BYTE**)(o + as.off) : nullptr; if (IsObjFast(s)) ObjLabel(s, seq, sizeof(seq));
        fprintf(f, "%s|%s|%s|seq=%s|obj=%s|t=%.3f|rate=%.2f|playing=%d\n", on, cn, nn, sn, seq, tm.off > 0 ? *(float*)(o + tm.off) : -1.f, rt.off > 0 ? *(float*)(o + rt.off) : -1.f,
                (pl.off > 0 && pl.mask) ? ((*(unsigned*)(o + pl.off) & pl.mask) ? 1 : 0) : -1);
        n++;
    }
    fclose(f); Log("animstate: %d node(s) of '%s' -> %s", n, want, file);
}
// `animseq <owner class substring> <file>`: AnimNodeSequence objects linked to master meshes of matching owners, the
// link found by content (any word 0x20..0x100 pointing at such a mesh); animation name / time / rate / playing from
// the AnimNodeSequence offsets found by name (logged), to diff host and guest per actor.
static void AnimSeqCommand(const char* args) {
    char want[64] = "", file[MAX_PATH] = ""; if (sscanf_s(args, "%63s %259s", want, (unsigned)sizeof(want), file, (unsigned)sizeof(file)) < 2) return;
    static MirrorProp par = {}, nm = {}, tm = {}, rt = {}, pl = {}, as = {};
    MirrorPropFind("SkeletalMeshComponent", "ParentAnimComponent", par); MirrorPropFind("AnimNodeSequence", "AnimSeqName", nm);
    MirrorPropFind("AnimNodeSequence", "CurrentTime", tm); MirrorPropFind("AnimNodeSequence", "Rate", rt);
    MirrorPropFind("AnimNodeSequence", "bPlaying", pl); MirrorPropFind("AnimNodeSequence", "AnimSeq", as);
    std::unordered_set<BYTE*> masters; unsigned cid = ClassIdByName("SkeletalMeshComponent"); TArr* go = GObj();
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != cid) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue;
        char oc[64] = ""; ClassNameOf(ow, oc, sizeof(oc)); if (!strstr(oc, want)) continue;
        if (par.off > 0 && IsObjFast(*(BYTE**)(o + par.off))) continue;
        masters.insert(o);
    }
    FILE* f = nullptr; fopen_s(&f, file, "w"); if (!f) return; int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!IsObjFast(o)) continue;
        char cn[64] = ""; ClassNameOf(o, cn, sizeof(cn)); if (!strstr(cn, "AnimNodeSequence")) continue;
        BYTE* mesh = nullptr; int moff = 0;
        for (int w = 0x20; w <= 0x100 && !mesh; w += 4) { BYTE* q = *(BYTE**)(o + w); if (masters.count(q)) { mesh = q; moff = w; } }
        if (!mesh) continue;
        char on[64] = "", nn[64] = "", sn[96] = "-", seq[96] = "-"; ObjLabel(*(BYTE**)(mesh + 0x3c), on, sizeof(on)); ObjNameStr(o, nn, sizeof(nn));
        if (nm.off > 0) NameAt((int)(*(unsigned*)(o + nm.off) >> 14), sn, sizeof(sn));
        BYTE* s = as.off > 0 ? *(BYTE**)(o + as.off) : nullptr; if (IsObjFast(s)) ObjLabel(s, seq, sizeof(seq));
        fprintf(f, "%s|%s|%s|link+%x|seq=%s|obj=%s|t=%.3f|rate=%.2f|playing=%d\n", on, cn, nn, moff, sn, seq, tm.off > 0 ? *(float*)(o + tm.off) : -1.f, rt.off > 0 ? *(float*)(o + rt.off) : -1.f,
                (pl.off > 0 && pl.mask) ? ((*(unsigned*)(o + pl.off) & pl.mask) ? 1 : 0) : -1);
        n++;
    }
    fclose(f); Log("animseq: %d node(s) for %d master mesh(es) of '%s' -> %s", n, (int)masters.size(), want, file);
}
// `hideactor <actor label> <1|0>`: HiddenGame (+ reattach) on every mesh of one actor (find which robot draws a
// black piece)
static void HideActorCommand(const char* args) {
    char want[64] = ""; int on = 1; sscanf_s(args, "%63s %d", want, (unsigned)sizeof(want), &on);
    static MirrorProp hid = {}, reat = {}; MirrorPropFind("PrimitiveComponent", "HiddenGame", hid); MirrorPropFind("ActorComponent", "bNeedsReattach", reat);
    unsigned c1 = ClassIdByName("SkeletalMeshComponent"), c2 = ClassIdByName("StaticMeshComponent"); TArr* go = GObj(); int n = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue; unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff; if (cid != c1 && cid != c2) continue;
        BYTE* ow = *(BYTE**)(o + 0x3c); if (!IsObjFast(ow)) continue; char on2[64] = ""; ObjLabel(ow, on2, sizeof(on2)); if (strcmp(on2, want)) continue;
        unsigned* w = (unsigned*)(o + hid.off); if (on) *w |= hid.mask; else *w &= ~hid.mask; if (reat.off > 0) *(unsigned*)(o + reat.off) |= reat.mask; n++;
    }
    Log("hideactor: %s %d -> %d", want, on, n);
}

// trace.inc (owner 2026-10-20: "log every sneeze", to find what the guest does differently from the host).
// ini `ptrace` (default 1). Both sides:
//  - `trace:` once per second per player: controller and pawn state, position, velocity, pawn rotation, view rotation
//    (controller rotation), view target, health, downed, hidden, cinematic mode, matinee-animation flag.
//  - `trace-chg:` as soon as a player's controller state, pawn state, downed, hidden, cinematic or view target changes.
// Host only:
//  - `kismet:` every activation of a Kismet op (SequenceOp.ActivateCount +0x70 grows): class and object name.
//  - scriptdown: when the level script downs / revives the host (TnSeqAct_DownRevive), the guests get the same
//    (exec TestDowned / TestRevive on their pawns); combat downs are not mirrored. ini `scriptdown` (default 1).
// g_ptrace, g_scriptDown are declared in dinput8.cpp

static void TraceRot(BYTE* a, int* r) {
    r[0]=r[1]=r[2]=0;
    if(!IsObjFast(a) || !Rd(a+0xf0,12)) return;
    for(int i=0;i<3;i++) r[i]=*(int*)(a+0xf0+4*i)&0xffff;
}
struct TraceLast { BYTE* pc; char pcSt[48]; char pwSt[48]; int downed, hidden, cine; BYTE* view; };
static TraceLast g_traceLast[16];

static void TickTrace(const TickObjs& t) {
    static DWORD last = 0; DWORD now = GetTickCount();
    bool full = now - last >= 1000; if (full) last = now;
    for (int a = 0; a < t.npc && a < 16; a++) {
        BYTE* pc = t.pc[a]; if (!IsObjFast(pc)) continue;
        BYTE* pw = PawnOf(pc);
        char pcSt[48] = "", pwSt[48] = "", pwn[64] = "-", vn[64] = "-";
        StateName(pc, pcSt, sizeof(pcSt)); if (pw) StateName(pw, pwSt, sizeof(pwSt));
        BYTE* view = *(BYTE**)(pc + 0x378);
        int downed = pw && (*(unsigned*)(pw + 0x5d0) & 0x80000) ? 1 : 0;
        int hidden = pw && (*(unsigned*)(pw + 0x84) & 4) ? 1 : 0;
        int cine = (*(unsigned*)(pc + 0x360) & 0x20000) ? 1 : 0;
        TraceLast& L = g_traceLast[a];
        if (L.pc != pc) { memset(&L, 0, sizeof(L)); L.pc = pc; L.downed = L.hidden = L.cine = -1; }
        bool chg = strcmp(L.pcSt, pcSt) || strcmp(L.pwSt, pwSt) || L.downed != downed || L.hidden != hidden || L.cine != cine || L.view != view;
        if (!full && !chg) continue;
        int mat = (pw && g_mpMatAnim.off > 0 && g_mpMatAnim.mask && Rd(pw+g_mpMatAnim.off,4)) ?
            ((*(DWORD*)(pw+g_mpMatAnim.off)&g_mpMatAnim.mask) ? 1 : 0) : -1;
        bool local=IsLocalPC(pc);
        const char* who=local?"local":"remote";
        float ds=(!local && pw && t.ngame>0)?TpGuestDesync(pw):-1.0f;
        ObjLabel(pw, pwn, sizeof(pwn)); ObjLabel(view, vn, sizeof(vn));
        float* l = pw ? LocOf(pw) : nullptr; float* v = pw && Rd(pw + 0xfc, 12) ? (float*)(pw + 0xfc) : nullptr;
        int pr[3], cr[3]; TraceRot(pw, pr); TraceRot(pc, cr);
        Log("%s %s pc=%s pawn=%s(%s) at %.0f,%.0f,%.0f vel %.0f,%.0f,%.0f rot %d,%d view %d,%d -> %s hp=%.0f downed=%d hidden=%d cine=%d matanim=%d desync=%.0f",
            chg ? "trace-chg:" : "trace:", who, pcSt, pwn, pwSt, l ? l[0] : 0.f, l ? l[1] : 0.f, l ? l[2] : 0.f,
            v ? v[0] : 0.f, v ? v[1] : 0.f, v ? v[2] : 0.f, pr[1], pr[0], cr[1], cr[0], vn, pw ? *(float*)(pw + 0x350) : 0.f, downed, hidden, cine, mat, ds);
        strncpy_s(L.pcSt, pcSt, _TRUNCATE); strncpy_s(L.pwSt, pwSt, _TRUNCATE); L.downed = downed; L.hidden = hidden; L.cine = cine; L.view = view;
    }
}

static void KMirrorHostOp(BYTE* op, const char* cls);   // kmirror.inc
// ---------------------------------------------------------------- Kismet activity (host)
// A streamed package can reuse both the class ID and its allocation. Track
// the registered name as well, and take a fresh counter baseline after reuse.
struct TraceClass {
    BYTE* cls;
    int name,offset;
    unsigned version;
    bool sequence,event;
};
static TraceClass traceClasses[8192];
static bool fuseActorClass[8192];
static unsigned TraceVersion(BYTE* o) {
    return traceClasses[*(unsigned*)(o+0x14)&0x1fff].version;
}
static bool TraceIsSeqOp(BYTE* o) {
    unsigned cid=*(unsigned*)(o+0x14)&0x1fff;
    TraceClass& info=traceClasses[cid];
    if(!info.cls || info.cls!=g_classObjById[cid] || info.name!=g_classNameById[cid]) {
        info.cls=nullptr;
        fuseActorClass[cid]=false;
        if(!RegisteredClassCurrent(cid)) return false;
        char cn[96]={};
        if(!ClassNameOf(o,cn,sizeof(cn)) || !cn[0]) return false;
        info.cls=g_classObjById[cid];info.name=g_classNameById[cid];++info.version;
        fuseActorClass[cid]=!strcmp(cn,"TnInteractFuseBox") || !strcmp(cn,"TnWeaponFuse");
        info.event=strstr(cn,"SeqEvent_")!=nullptr;
        info.sequence=info.event || strstr(cn,"SeqAct_") || strstr(cn,"SeqCond_") || !strcmp(cn,"Sequence");
        info.offset=info.event ? 0 : 0x70;
    } else if((info.sequence || fuseActorClass[cid]) && !RegisteredClassCurrent(cid)) {
        info.cls=nullptr;fuseActorClass[cid]=false;
        return false;
    }
    // A cold reflection pass may precede the event property. ActivateCount
    // is a different field. Never treat it as an event or replay the change
    // from a placeholder value when TriggerCount becomes available.
    if(info.event && !info.offset) {
        if(g_tpTrigCount.off<=0 && !MirrorPropFind("SequenceEvent","TriggerCount",g_tpTrigCount)) return false;
        if(g_tpTrigCount.off<=0) return false;
        info.offset=g_tpTrigCount.off;
    }
    return info.sequence;
}
static int TraceCount(BYTE* o) {
    // A readable object header does not guarantee its counter is still
    // mapped. Keep a failed sample local, without a page query per op.
    __try {
        int off=traceClasses[*(unsigned*)(o+0x14)&0x1fff].offset;
        if(off<=0) return -1;
        int count=*(const volatile int*)(o+off);
        return count<0?-1:count;
    } __except(EXCEPTION_EXECUTE_HANDLER) {return -1;}
}
// Host-only sharing for standard ammo crates. A script notification by itself
// does not prove a pickup: require the actual factory state transition.
struct CrateSample {
    StoryObject crate;
    DWORD last;
    bool available;
    bool consumed(bool pickup,bool sleeping,DWORD now) {
        bool edge=available && sleeping && now-last<=750;
        available=pickup; last=now; return edge;
    }
};
static CrateSample crates[128];
static int ncrates;
static unsigned crateClass,weaponClass;
static void WatchCrate(BYTE* obj) {
    if(!IsObjFast(obj)) return;
    for(int i=0;i<ncrates;i++) if(crates[i].crate.object==obj) {
        if(crates[i].crate.matches(obj)) return;
        crates[i]=crates[--ncrates];
        break;
    }
    if(ncrates>=128) return;
    char name[96]={};
    if(!ObjNameStr(obj,name,sizeof(name)) || strncmp(name,"TnAmmoCratePickupFactory",24)) return;
    crates[ncrates++]={StoryObject::capture(obj),0,false};
}
static int InventoryObjectField(const char* owner,const char* field) {
    // A function local with the same name is not an object member.
    TArr* go=GObj();
    const TArr* names=(TArr*)((BYTE*)GetModuleHandleW(nullptr)+kGNamesRva);
    int result=0;
    for(int i=0;i<go->Num;i++) {
        BYTE* o=(BYTE*)go->Data[i];
        if(!o || !NameCandidate(names,o,field,0)) continue;
        char cls[64]={},label[64]={};unsigned num=0;
        if(!ObjNameStr(o,label,sizeof(label),&num) || num || strcmp(label,field) ||
           !ClassNameOf(o,cls,sizeof(cls)) || strcmp(cls,"ObjectProperty") || !MirrorOuterIs(o,owner)) continue;
        if(!Rd(o+0x30,4)) return 0;
        int off=*(unsigned*)(o+0x30)>>20;
        if(off<0x100 || off>0x900 || off%4 || (result && result!=off)) return 0;
        result=off;
    }
    return result;
}
static int PawnWeaponField() {
    return InventoryObjectField("Pawn","Weapon");
}
static void ShareReserve(const TickObjs& t,BYTE* crate) {
    int picker=-1;
    if(!Movement::Valid(LocOf(crate))) return;
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if(!IsObjFast(pc) || !PawnAlive(pc) || SceneScripted(pc)) continue;
        BYTE* pawn=PawnOf(pc);
        if(!IsObjFast(pawn) || !Movement::Valid(LocOf(pawn))) continue;
        if(TpDist(LocOf(crate),LocOf(pawn))>240.f) continue;
        if(picker>=0) return; // ambiguous, no repeat award
        picker=i;
    }
    if(picker<0) return;
    static int off;
    if(!off) off=PawnWeaponField();
    if(!weaponClass) weaponClass=ClassIdByName("TnWeapon");
    if(!off || !weaponClass) {Log("activity: ammo missing weapon metadata");return;}
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if(i==picker || !IsObjFast(pc) || !PawnAlive(pc) || SceneScripted(pc)) continue;
        BYTE* pawn=PawnOf(pc);
        if(!IsObjFast(pawn) || !Rd(pawn+off,4)) continue;
        BYTE* gun=*(BYTE**)(pawn+off);
        if(!ProbeObject(gun) || !ClassIsA(g_classObjById[*(unsigned*)(gun+0x14)&0x1fff],g_classObjById[weaponClass])) continue;
        DWORD empty[4]={};
        bool called=CallScript(gun,"FillReserveAmmo",empty,0);
        Log("activity: ammo picker=%d target=%d reserveCall=%d",picker,i,(int)called);
    }
}
static void TickCrates(const TickObjs& t,DWORD now,bool preview=false) {
    bool blocked=!preview && (t.npc<2 || g_waitingGuest || g_loadFailed || TpAnyCinematic());
    for(int i=0;i<ncrates;) {
        CrateSample& sample=crates[i]; BYTE* o=sample.crate.object;
        if(!IsObjFast(o) || !sample.crate.matches(o) || (*(unsigned*)(o+0x14)&0x1fff)!=crateClass) {
            sample=crates[--ncrates];continue;
        }
        ++i;
        if(blocked) {sample.available=false;continue;}
        char state[64]={};StateName(o,state,sizeof(state));
        if(sample.consumed(!strcmp(state,"Pickup"),!strcmp(state,"Sleeping"),now)) {
            Log("activity: crate=pickup_to_sleep mode=%s",preview?"solo":"host");
            if(!preview) ShareReserve(t,o);
        }
    }
}

static int KMirrorInput(BYTE*,const char*);
static StoryActivity previewEvents;
// Inspect equipped weapon and permission changes without replicating the
// inventory, mutating story items or replaying one-shot level scripts.
static void AuditEquipment(const TickObjs& t) {
    if(!g_ptrace) return;
    struct Seen {
        StoryObject pc,pawn,weapon;
        int permissions;
        bool local,scene,readable,unbound,needsName;
    };
    static Seen seen[16];
    static int off,epoch=-1;
    static bool guest;
    static LONG connection=-1;
    static DWORD retry,last,period;
    DWORD now=GetTickCount();
    int load=t.ngame?g_readyEpoch:g_guestLoadedEpoch;
    bool changed=epoch!=load || guest!=!t.ngame || connection!=g_syncGeneration;
    if(!changed && now-last<300) return;
    epoch=load;guest=!t.ngame;connection=g_syncGeneration;
    last=now;
    if(!off && (changed || !retry || now-retry>=10000)) {retry=now;off=PawnWeaponField();}
    bool full=changed || !period || now-period>=5000;
    if(full) period=now;
    int seq=ProgressSequence(guest);
    for(int i=0;i<16;++i) {
        Seen& old=seen[i];
        BYTE* pc=i<t.npc?t.pc[i]:nullptr;
        if(!IsObjFast(pc)) {old.pc={};continue;}
        BYTE* pawn=PawnOf(pc);
        bool hasField=off && IsObjFast(pawn) && Rd(pawn+off,sizeof(BYTE*));
        BYTE* weapon=hasField?*(BYTE**)(pawn+off):nullptr;
        if(weapon && !ProbeObject(weapon)) {weapon=nullptr;hasField=false;}
        int permissions=IsObjFast(pawn) && AbilityProps()?ReadActions(pawn):-1;
        bool local=IsLocalPC(pc),scene=SceneScripted(pc);
        bool unchanged=!full && !(old.unbound && seq) && old.pc.matches(pc) &&
           (pawn?old.pawn.matches(pawn):!old.pawn.object) && (weapon?old.weapon.matches(weapon):!old.weapon.object) &&
           old.permissions==permissions && old.local==local && old.scene==scene && old.readable==hasField;
        if(unchanged && !old.needsName) continue;
        char cls[80]={};
        if(weapon && !ClassNameOf(weapon,cls,sizeof(cls))) cls[0]=0;
        if(strspn(cls,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_")!=strlen(cls)) cls[0]=0;
        bool needsName=weapon && !cls[0];
        if(unchanged && needsName) continue;
        Log("activity: equipment role=%s index=%d epoch=%d seq=%d local=%d pawn=%d weapon=%s actions=%d scene=%d",
            guest?"guest":"host",i,epoch,seq,(int)local,(int)!!pawn,
            !hasField?"unknown":!weapon?"none":cls[0]?cls:"unknown",permissions,(int)scene);
        old={StoryObject::capture(pc),pawn?StoryObject::capture(pawn):StoryObject{},
             weapon?StoryObject::capture(weapon):StoryObject{},permissions,local,scene,hasField,!seq,needsName};
    }
}
// Read-only checkpoint evidence. An absent manager, stale link, cycle or
// unresolved property cannot establish that the story item is missing.
struct FuseFields {
    int manager,first,next;
    int carried(BYTE* pawn) const {
        if(!manager || !first || !next || !ProbeObject(pawn) || !Rd(pawn+manager,4)) return -1;
        BYTE* inv=*(BYTE**)(pawn+manager);
        if(!ProbeObject(inv) || !Rd(inv+first,4)) return -1;
        BYTE* item=*(BYTE**)(inv+first);
        BYTE* visited[64];
        for(int count=0;item && count<64;++count) {
            for(int i=0;i<count;++i) if(visited[i]==item) return -1;
            visited[count]=item;
            char cls[96]={};
            if(!ProbeObject(item) || !ClassNameOf(item,cls,sizeof(cls)) || !cls[0]) return -1;
            if(!strcmp(cls,"TnWeaponFuse")) return 1;
            if(!Rd(item+next,4)) return -1;
            item=*(BYTE**)(item+next);
        }
        return item ? -1 : 0;
    }
};

static void AuditFuse(const TickObjs& t,bool preview,DWORD now) {
    static FuseFields fields;
    static DWORD retry,last,sample;
    struct Last {StoryObject pc,pawn; int carried; bool local,known,unbound;};
    static Last previous[16];
    static int epoch=-1,previousRole=-1;
    static LONG connection=-1;
    int load=preview?0:t.ngame?g_readyEpoch:g_guestLoadedEpoch;
    const int role=preview?0:t.ngame?1:2;
    const bool changed=epoch!=load || previousRole!=role || connection!=g_syncGeneration;
    if(!changed && now-sample<200) return;
    sample=now;
    // At most one reflection scan per sample. Do not spend the first ten
    // seconds of the mission waiting between the three initial lookups.
    static unsigned cursor,initial;
    if(changed) initial=(!fields.manager)+(!fields.first)+(!fields.next);
    if(!(fields.manager && fields.first && fields.next) && (initial || now-retry>=5000)) {
        retry=now;
        for(int i=0;i<3;++i) {
            unsigned field=cursor++%3;
            if(field==0 && !fields.manager) fields.manager=InventoryObjectField("Pawn","InvManager");
            else if(field==1 && !fields.first) fields.first=InventoryObjectField("InventoryManager","InventoryChain");
            else if(field==2 && !fields.next) fields.next=InventoryObjectField("Inventory","Inventory");
            else continue;
            if(initial) --initial;
            break;
        }
    }
    bool full=changed || now-last>=5000;
    if(full) {epoch=load;last=now;previousRole=role;connection=g_syncGeneration;}
    int seq=preview?0:ProgressSequence(!t.ngame);
    bool known=fields.manager && fields.first && fields.next;
    for(int i=0;i<16;++i) {
        Last& old=previous[i];
        BYTE* pc=i<t.npc?t.pc[i]:nullptr;
        if(!IsObjFast(pc)) {old.pc={};continue;}
        BYTE* pawn=PawnOf(pc);
        int carried=fields.carried(pawn);
        bool local=IsLocalPC(pc);
        if(!full && !(old.unbound && seq) && old.pc.matches(pc) && (pawn?old.pawn.matches(pawn):!old.pawn.object) &&
           old.local==local && old.known==known && old.carried==carried) continue;
        old={StoryObject::capture(pc),pawn?StoryObject::capture(pawn):StoryObject{},carried,local,known,!seq};
        Log("activity: fuse mode=%s epoch=%d seq=%d index=%d local=%d pawn=%d carried=%d fields=%d",
            preview?"solo":t.ngame?"host":"guest",load,seq,i,(int)local,(int)!!pawn,carried,(int)known);
    }
}

// The two L01 packages reuse the same GiveInventory and DestroyInventoryWeapons
// labels. Record the upstream nodes as well, including on the first scan.
static void AuditFuseOp(BYTE* op,bool preview,bool baseline,int count,unsigned watch) {
    static const struct { unsigned number; const char* name; } watched[]={
        {3285,"SeqAct_GiveInventory"},{6928,"SeqAct_DestroyInventoryWeapons"},
        {11300,"SeqEvent_PlayerSpawned"},{7412,"SeqAct_Gate"},
        {11319,"SeqEvent_RemoteEvent"},{14074,"SeqEvent_RemoteEvent"},
        {12493,"TnSeqEvent_WalkToLocation"},{60,"SeqAct_Interp"}
    };
    unsigned number=*(unsigned*)(op+4)&0x3fff;
    for(const auto& node:watched) {
        if(number!=node.number+1) continue;
        char name[96]={};
        if(!ObjNameStr(op,name,sizeof(name)) || strcmp(name,node.name)) continue;
        Log("activity: fuse_op mode=%s epoch=%d seq=%d baseline=%d op=%s_%u count=%d watch=%u",
            preview?"solo":"host",preview?0:g_readyEpoch,preview?0:ProgressSequence(false),
            (int)baseline,name,node.number,count,watch);
        break;
    }
}

// Address reuse is common during streaming. Compare the packed name, class
// and GObjects index before interpreting a change in ActivateCount. The watch
// number is a process-local label, never an identity shared between PCs.
struct WatchedOp {
    StoryObject op;
    unsigned watch;
    int count;
    unsigned version;
    bool current() const {
        return IsObjFast(op.object) && op.matches(op.object) && TraceIsSeqOp(op.object) &&
               TraceVersion(op.object)==version;
    }
};
static void TickKismetLog(const TickObjs& t,bool preview=false) {
    static WatchedOp ops[12000];
    static unsigned watch;
    static int nops = 0; static int scanPos = 0; static char lastMap[96] = "";
    static DWORD lastCheck = 0;
    // Keep lookup constant-time even on maps with thousands of sequence ops.
    static std::unordered_map<BYTE*,int> have;
    char map[96]; MapName(t, map, sizeof(map));
    if(!map[0]) return;
    bool fuseAudit=g_ptrace && !_stricmp(map,"L01_TheExodus_BASE_m");
    if(fuseAudit) AuditFuse(t,preview,GetTickCount());
    if (t.ngame < 1) return;
    static StoryObject seen;
    BYTE* game=StoryGame(t,seen);
    if(!game) return;
    static bool solo;
    static int storyLoad=-1;
    static int boxes,hiddenBoxes,fuses;
    static int lastBoxes=-1,lastHidden=-1,lastFuses=-1,lastLimit=-1;
    if (!seen.matches(game) || solo!=preview || (!preview && storyLoad!=g_readyEpoch)) {
        storyLoad=g_readyEpoch;
        if(!preview) {g_chapSeq=g_chapNum=0;g_scriptDownAt=0;}
        solo=preview; seen=StoryObject::capture(game); lastMap[0]=0; nops=scanPos=ncrates=0; have.clear();
    }
    TArr* go = GObj();
    if (strcmp(map, lastMap)) {
        if(preview) previewEvents={}; else storyActivity={};
        strncpy_s(lastMap, map, _TRUNCATE);
        nops=scanPos=0; have.clear();
        lastBoxes=lastHidden=lastFuses=lastLimit=-1;
        Log("kismet: new map %s, collecting ops", map);
    }
    static int load=-1;
    static BYTE* crateWorld;
    if(load!=g_readyEpoch || crateWorld!=game) {
        ncrates=0; load=g_readyEpoch; crateWorld=game;
        crateClass=ClassIdByName("TnAmmoCratePickupFactory");
    }
    static DWORD crateRetry;
    if(!crateClass && GetTickCount()-crateRetry>=10000) {
        crateRetry=GetTickCount();
        crateClass=ClassIdByName("TnAmmoCratePickupFactory");
    }
    // collect: 20000 objects per tick; drop entries whose slot was freed
    static int lastSize;
    if(scanPos && go->Num<lastSize) scanPos=0;
    lastSize=go->Num;
    int to = scanPos + (preview?8192:20000); if (to > go->Num) to = go->Num;
    if(!scanPos) boxes=hiddenBoxes=fuses=0;
    for (int i = scanPos; i < to; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if(o && crateClass && (*(unsigned*)(o+0x14)&0x1fff)==crateClass) WatchCrate(o);
        if (!o) continue;
        if (!TraceIsSeqOp(o)) {
            if(fuseAudit && fuseActorClass[*(unsigned*)(o+0x14)&0x1fff] && ProbeObject(o)) {
                char label[80]={},cls[80]={};
                if(!ObjNameStr(o,label,sizeof(label)) || !strncmp(label,"Default__",9) ||
                   !ClassNameOf(o,cls,sizeof(cls))) continue;
                if(!strcmp(cls,"TnWeaponFuse")) ++fuses;
                if(!strcmp(cls,"TnInteractFuseBox") && Rd(o+0x84,4)) {
                    ++boxes;
                    if(*(DWORD*)(o+0x84)&4) ++hiddenBoxes;
                }
            }
            continue;
        }
        auto found=have.find(o);
        bool known=found!=have.end();
        if (known ? (ops[found->second].op.matches(o) && ops[found->second].version==TraceVersion(o))
                  : nops>=12000) continue;
        char nm[80]; if (!ObjNameStr(o, nm, sizeof(nm)) || !strncmp(nm, "Default__", 9)) continue;
        // A restart rebuilds the watch list after the engine may have already
        // fired the checkpoint chain. Record the baseline without replaying it.
        // A streamed replacement at the same address needs a fresh baseline
        // now. Waiting for the next table scan can lose its first activation.
        int slot=known ? found->second : nops++;
        if(!known) have.emplace(o,slot);
        WatchedOp& entry=ops[slot];
        entry={StoryObject::capture(o),++watch,TraceCount(o),TraceVersion(o)};
        if(fuseAudit && entry.count>=0) AuditFuseOp(o,preview,true,entry.count,entry.watch);
    }
    if(preview && scanPos==0 && !lastCheck) Log("activity: solo baseline slots=%d",go->Num);
    scanPos = to >= go->Num ? 0 : to;
    int atLimit=nops>=12000;
    if(fuseAudit && !scanPos &&
       (boxes!=lastBoxes || hiddenBoxes!=lastHidden || fuses!=lastFuses || atLimit!=lastLimit)) {
        Log("activity: fuse_scan mode=%s epoch=%d boxes=%d hidden=%d instances=%d at_limit=%d",
            preview?"solo":"host",preview?0:g_readyEpoch,boxes,hiddenBoxes,fuses,atLimit);
        lastLimit=atLimit;
        lastBoxes=boxes;
        lastHidden=hiddenBoxes;
        lastFuses=fuses;
    }
    DWORD now = GetTickCount(); if (now - lastCheck < 200) return; lastCheck = now;
    TickCrates(t,now,preview);
    for (int k = 0; k < nops; k++) {
        WatchedOp& entry=ops[k];
        BYTE* o=entry.op.object;
        if (!entry.current()) {
            have.erase(o);
            if(k!=--nops) {
                entry=ops[nops];
                have[entry.op.object]=k;
            }
            --k;
            continue;
        }
        int c = TraceCount(o);
        if (c == entry.count) continue;
        int was=entry.count; entry.count=c;
        if(c<0) continue;
        // A gap can contain a reset. Re-establish the baseline without
        // replaying an action on the first readable observation.
        if(was<0) {
            entry.watch=++watch;
            if(fuseAudit) AuditFuseOp(o,preview,true,c,entry.watch);
            continue;
        }
        if(fuseAudit) AuditFuseOp(o,preview,false,c,entry.watch);
        if (c < was) continue;
        char cn[96] = ""; ClassNameOf(o, cn, sizeof(cn));
        // A checkpoint can trigger hundreds of cosmetic ops together. Bound
        // verbose writes, never drop the gameplay events below.
        static DWORD window; static unsigned lines;
        if (now-window>=1000) {window=now; lines=0;}
        static DWORD priorityAt; static int priorityLines,skipped;
        if(now-priorityAt>=1000) {
            if(skipped) Log("kismet: detail limit skipped=%d",skipped);
            priorityAt=now; priorityLines=skipped=0;
        }
        bool important=strstr(cn,"Pickup") || strstr(cn,"Ammo") || strstr(cn,"Inventory") ||
            strstr(cn,"Weapon") || strstr(cn,"Objective") || strstr(cn,"Checkpoint") ||
            strstr(cn,"PlayerActions") || strstr(cn,"Collision") || strstr(cn,"Teleport") ||
            strstr(cn,"Streaming") || strstr(cn,"Matinee") || strstr(cn,"Cinematic") ||
            strstr(cn,"DownRevive") || !strcmp(cn,"TnSeqEvent_Interact") || !strcmp(cn,"SeqEvent_LOS");
        bool detail=important?priorityLines++<24:lines++<8;
        if(g_ptrace && !detail) ++skipped;
        if (g_ptrace && detail) {
            char on[96]={}; ObjLabel(o,on,sizeof(on));
            Log("kismet: %s %s activated (count %d) delta=%u mode=%s",cn,on,c,(unsigned)c-(unsigned)was,preview?"solo":"host");
        }
        if(preview) {
            previewEvents.note(cn);
            if(detail && g_kMirror) {
                int input=KMirrorInput(o,cn);
                if(input>=0) Log("kmirror: preview class=%s input=%d sent=0",cn,input);
            }
            continue;
        }
        if (!strcmp(cn, "TnSeqAct_DownRevive")) g_scriptDownAt = now;
        if(g_ptrace && (!strcmp(cn,"SeqAct_GiveInventory") || !strcmp(cn,"SeqAct_DestroyInventoryWeapons") ||
           !strcmp(cn,"SeqAct_SetActiveCheckpoint") || !strcmp(cn,"SeqEvent_GameplayStarted") ||
           !strcmp(cn,"SeqEvent_PickupStatusChange"))) {
            Log("activity: inventory event=%s epoch=%d seq=%d roster=%d crates=%d classReady=%d",
                cn,g_readyEpoch,ProgressSequence(false),t.npc,ncrates,(int)!!crateClass);
        }
        storyActivity.note(cn);
        KMirrorHostOp(o, cn);
        SceneNoteOp(t, o, cn);   // scene.inc: who triggered it (activator of the next cutscene)
        if (!strcmp(cn, "TnSeqAct_SetChapter") && g_chapterSync) {   // B16: the chapter title for the guests (ChapterSnap sends it)
            if(!Rd(o+0x8c,4)) continue;
            float number=*(float*)(o+0x8c);
            if(!(number>=1 && number<=13) || number!=(int)number) continue;
            g_chapNum=(int)number; ++g_chapSeq;
            Log("title: host chapter %d (activateCount %d)", g_chapNum, c);
        }
    }
}

// ---------------------------------------------------------------- scripted down / revive for every player (host)
static void TraceExec(BYTE* obj, const wchar_t* cmd) {
    PFN_ScriptConsoleExec fn = (PFN_ScriptConsoleExec)((BYTE*)GetModuleHandleW(nullptr) + (0xbf1f70 - 0x400000));
    char on[96]; ObjLabel(obj, on, sizeof(on));
    BOOL r = FALSE;
    __try { r = fn(obj, nullptr, cmd, g_outDev, nullptr); } __except (EXCEPTION_EXECUTE_HANDLER) { Log("scriptdown: %s '%ls' raised %08lx", on, cmd, GetExceptionCode()); return; }
    Log("scriptdown: %s '%ls' -> %s", on, cmd, r ? "handled" : "not handled");
}
static void TickScriptDown(const TickObjs& t) {
    static bool scripted = false; static DWORD lastTry = 0;
    if (!g_scriptDown || t.ngame < 1) return;
    BYTE* host = nullptr;
    for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) host = PawnOf(t.pc[a]);
    if (!IsObjFast(host)) return;
    bool hd = (*(unsigned*)(host + 0x5d0) & 0x80000) != 0;
    DWORD now = GetTickCount();
    bool recent = g_scriptDownAt && now - g_scriptDownAt < 4000;
    if (recent && hd && !scripted) { scripted = true; Log("scriptdown: the script downed the host -> guests follow"); }
    if (!scripted) return;
    if (now - lastTry < 1500) return; lastTry = now;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a]; if (!IsObjFast(pc) || IsLocalPC(pc)) continue;
        BYTE* gp = PawnOf(pc); if (!IsObjFast(gp)) continue;
        bool gd = (*(unsigned*)(gp + 0x5d0) & 0x80000) != 0;
        if (hd && !gd) TraceExec(gp, L"TestDowned");
        else if (!hd && gd) TraceExec(gp, L"TestRevive");
    }
    if (!hd) { bool any = false; for (int a = 0; a < t.npc; a++) { BYTE* pc = t.pc[a]; if (IsObjFast(pc) && !IsLocalPC(pc)) { BYTE* gp = PawnOf(pc); if (gp && (*(unsigned*)(gp + 0x5d0) & 0x80000)) any = true; } }
        if (!any) { scripted = false; Log("scriptdown: host up again, guests up -> done"); } }
}

static void TickGfxDiag(const TickObjs& t);
// Do not call TickTraceAll here: its co-op branch can relocate players,
// grant ammo and change the scripted camera. Preview never opens a socket.
static void TickSoloAudit(const TickObjs& t) {
    TickTrace(t);
    TickKismetLog(t,true);
    static DWORD last;
    static int revision=-1,previous=-2;
    static DWORD retry;
    static int weaponOff;
    static BYTE* lastGun;
    static int known=-1;
    static LONG seq;
    DWORD now=GetTickCount();
    int actions=-1;
    char map[96]={}; MapName(t,map,sizeof(map));
    if(!weaponOff && (!retry || now-retry>10000)) {retry=now;weaponOff=PawnWeaponField();}
    if(AbilityProps())
        for(int i=0;i<t.npc;i++) {
            BYTE* pc=t.pc[i]; if(!IsObjFast(pc) || !IsLocalPC(pc)) continue;
            BYTE* p=PawnOf(pc);
            if(!IsObjFast(p)) continue;
            if(!PawnDowned(p) && !SceneScripted(pc)) actions=ReadActions(p);
            BYTE* gun=weaponOff && Rd(p+weaponOff,4)?*(BYTE**)(p+weaponOff):nullptr;
            if(!IsObjFast(gun)) gun=nullptr;
            if(known!=actions || gun!=lastGun) {
                char type[96]={};
                if(gun) ClassNameOf(gun,type,sizeof(type));
                Log("activity: solo permissions=%d weapon=%s",actions,!weaponOff?"unknown":!gun?"none":type);
                known=actions; lastGun=gun;
            }
        }
    if(now-last<1000 && revision==previewEvents.revision && actions==previous) return;
    revision=previewEvents.revision; previous=actions; last=now;
    char snap[1000];
    int n=StoryPacket(t,map,previewEvents,actions,++seq,true,snap);
    PacketAudit("solo_preview",snap,n,0,0);
}
static void TickTraceAll(const TickObjs& t) {
    if (g_ptrace) {
        TimedPart("TickTrace",TickTrace,t);
        TimedPart("AuditEquipment",AuditEquipment,t);
    }
    TimedPart("TickKismetLog",[](const TickObjs& v){TickKismetLog(v);},t);
    TimedPart("TickScene",TickScene,t);
    TimedPart("TickCineHide",[](const TickObjs& v){TickCineHide(v);},t);
    TimedPart("TickPartShow",TickPartShow,t);
    TimedPart("TickLightFix",TickLightFix,t);
    TimedPart("TickScriptDown",TickScriptDown,t);
    TimedPart("TickGfxDiag",TickGfxDiag,t);
}
// A small allowlisted status frame, only after the local player opted in.
// Objective and marker count are read from this machine, not echoed from host.
static bool CampaignMetrics(const TickObjs& t,int mission,bool guest) {
    const ProgressStamp& p=progressStamp;
    if(!ProgressSequence(guest) || !StoryMapNow(t)) return false;
    int objective=-2,markers=-1,actions=-1,flags=0;
    BYTE* m=ObjectiveManager(t);
    if(m) {
        int cur=*(int*)(m+0x3c);
        if(cur>=-1 && cur<200) objective=cur;
        TArr* list=(TArr*)(m+0x28);
        if(list->Num>=0 && list->Num<=64 && list->Num<=list->Max && (!list->Num || list->Data))
            markers=list->Num;
    }
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if(!IsObjFast(pc) || !IsLocalPC(pc)) continue;
        BYTE* pawn=PawnOf(pc);
        if(!IsObjFast(pawn)) break;
        flags=1 | (SceneScripted(pc)?2:0) | (PawnDowned(pawn)?4:0);
        if(flags==1 && AbilityProps()) actions=(int)ReadActions(pawn);
        break;
    }
    char msg[144];
    sprintf_s(msg,"metrics frame %d %d %d %d %d %d %d %d",mission,p.epoch,p.sequence,
        p.released,objective+2,markers+1,actions+1,flags);
    RelayCommand(msg);
    return true;
}
static void ExitStoryScene(const TickObjs& t) {
    progressStamp={};
    g_chapSeq=g_chapNum=0; g_scriptDownAt=0;
    TickProtect(t,false);
    TickAbilities(t,false);
    TickCineHide(t,true);
}

// ---------------------------------------------------------------- gfxdiag (owner 2026-10-20: why shaders, light and
// effects fail on the guest). Both sides, every 30 s on a story map and on the command `gfxdiag`: Binaries\foc_gfx.txt
// gets the map, role, where the local player stands and looks, the D3D9 counts of the last frame (draw calls,
// primitives, texture and pixel shader sets, null ones) and a census of every object class with its instance count.
// Compare the local class totals to identify assets absent on the guest.
static void GfxDiagWrite(const TickObjs& t, const char* why) {
    static int cnt[8192]; static BYTE* sample[8192];
    memset(cnt, 0, sizeof(cnt)); memset(sample, 0, sizeof(sample));
    TArr* go = GObj(); int total = 0;
    for (int i = 0; i < go->Num; i++) {
        BYTE* o = (BYTE*)go->Data[i]; if (!o) continue;
        unsigned cid = *(unsigned*)(o + 0x14) & 0x1fff;
        if (!cnt[cid]) sample[cid] = o;
        cnt[cid]++; total++;
    }
    wchar_t dir[MAX_PATH]; GetModuleFileNameW(nullptr, dir, MAX_PATH); wchar_t* sl = wcsrchr(dir, L'\\'); if (sl) *sl = 0;
    wchar_t path[MAX_PATH]; _snwprintf_s(path, _TRUNCATE, L"%s\\foc_gfx.txt", dir);
    FILE* f = nullptr; _wfopen_s(&f, path, L"w"); if (!f) return;
    char map[96]; MapName(t, map, sizeof(map));
    fprintf(f, "gfxdiag %s t=%lu map=%s role=%s objects=%d\n", why, GetTickCount() - g_t0, map, t.ngame ? "host" : "client", total);
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a]; if (!IsObjFast(pc) || !IsLocalPC(pc)) continue;
        BYTE* pw = PawnOf(pc); float* l = pw ? LocOf(pw) : nullptr; int cr[3]; TraceRot(pc, cr);
        char vn[96] = "-"; ObjLabel(*(BYTE**)(pc + 0x378), vn, sizeof(vn));
        fprintf(f, "player at %.0f,%.0f,%.0f view yaw %d pitch %d target %s\n", l ? l[0] : 0.f, l ? l[1] : 0.f, l ? l[2] : 0.f, cr[1], cr[0], vn);
    }
    fprintf(f, "d3d frame: draws %ld prims %ld texsets %ld nulltex %ld pssets %ld nullps %ld\n", g_gfxFrame[0], g_gfxFrame[1], g_gfxFrame[2], g_gfxFrame[3], g_gfxFrame[4], g_gfxFrame[5]);
    for (int c = 0; c < 8192; c++) {
        if (!cnt[c] || !sample[c]) continue;
        char cn[96] = ""; if (!ClassNameOf(sample[c], cn, sizeof(cn)) || !cn[0]) _snprintf_s(cn, _TRUNCATE, "class#%d", c);
        fprintf(f, "class %s %d\n", cn, cnt[c]);
    }
    fclose(f);
    Log("gfxdiag: %s map=%s objects=%d d3d draws %ld prims %ld texsets %ld nulltex %ld pssets %ld nullps %ld -> foc_gfx.txt", why, map, total,
        g_gfxFrame[0], g_gfxFrame[1], g_gfxFrame[2], g_gfxFrame[3], g_gfxFrame[4], g_gfxFrame[5]);
}
static void TickGfxDiag(const TickObjs& t) {
    static DWORD last = 0;
    bool req = InterlockedExchange(&g_gfxDiagReq, 0) != 0;
    DWORD now=GetTickCount();
    if (!req && (!g_ptrace || now-last<30000 || !StoryMapNow(t))) return;
    last=now;
    // A class census calls ClassNameOf thousands of times and writes a full
    // file on the game thread. Keep it only for an explicit local request.
    if (req) { GfxDiagWrite(t,"command"); return; }
    Log("gfxdiag: sample objectSlots=%d players=%d draws=%ld texsets=%ld nulltex=%ld pssets=%ld nullps=%ld",
        GObj()->Num,t.npc,g_gfxFrame[0],g_gfxFrame[2],g_gfxFrame[3],g_gfxFrame[4],g_gfxFrame[5]);
}

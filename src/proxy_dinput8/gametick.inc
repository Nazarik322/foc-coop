// Game-thread tick. Included from dinput8.cpp before overlay.inc (shares Log / Rd / TArr / ObjNameStr and the flags).
//
// GameTickSafe() runs on the game thread: TickThread (overlay.inc) posts kTickMsg to the game window and GetMsgProc calls
// it. Work that reads or writes engine objects belongs here, not in background threads: the engine changes these
// objects on its own thread (garbage collection, controller and actor lists), so access from other threads races it.
// One pass over GObjects per tick sorts the instances by class id; there is no VirtualQuery per object.

enum : BYTE { K_NONE = 0, K_PC, K_PAWN, K_GAME, K_WORLD, K_LOCALPLAYER, K_SPAWNHELPER, K_UWORLD, K_MENU_MOVIE };

struct TickObjs {
    BYTE* movies[16]; int nmovies;
    BYTE* pc[16]; int npc;
    BYTE* pawn[48]; int npawn;      // TnPlayerPawn instances, possessed or not (story levels keep a pool of them)
    BYTE* game[4]; int ngame;       // GameInfo instances (host / standalone only)
    BYTE* world[16]; int nworld;
    BYTE* lp[4]; int nlp;           // TnLocalPlayer instances
    BYTE* helper[8]; int nhelper;   // TnPlayerSpawnHelper* instances
    BYTE* uworld[16]; int nuworld;  // UWorld objects ("TheWorld", name number 0); one has the map URL (16: old worlds linger after a travel)
};
static TickObjs g_to;
static DWORD g_scriptDownAt = 0;   // host: last TnSeqAct_DownRevive activation (trace.inc Kismet tracker)
static volatile LONG g_tickCount = 0;
static double g_tickMsLast = 0, g_tickMsMax = 0;
static signed char g_spawnState[16];   // per g_to.pc[i]: spawn helper GameState 0..3, or -1 when unknown

static TArr* GObj() { static BYTE* base = (BYTE*)GetModuleHandleW(nullptr); return (TArr*)(base + kGObjRva); }

// A valid UObject pointer: its object index (+0x18) points back at it in GObjects.
static bool IsObjFast(const void* p) {
    BYTE* o = (BYTE*)p;
    if ((UINT_PTR)o < 0x10000 || ((UINT_PTR)o & 3)) return false;
    TArr* go = GObj();
    __try {
        unsigned idx = *(unsigned*)(o + 0x18) & 0x3ffff;
        return idx >= 1 && idx <= (unsigned)go->Num && (BYTE*)go->Data[idx - 1] == o;
    } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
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
    // A briefly absent object can return during streaming. Keep only a
    // bounded cleanup record and revalidate the full identity on return.
    static bool deferCleanup(DWORD& missingSince,DWORD now) {
        if(!missingSince) missingSince=now?now:~DWORD(0);
        return now-missingSince<2000;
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
// Offsets discovered by probing may contain indices or flags, not object
// addresses. Check the header BEFORE reading the embedded object index.
// Known UObject fields stay on the normal fast path.
static bool ProbeObject(BYTE* p) {
    UINT_PTR addr=(UINT_PTR)p;
    return addr>=0x10000 && addr<=(UINT_PTR)-1-0x1c && !(addr&3) &&
        Rd(p,0x1c) && IsObjFast(p);
}
static BYTE KindOf(BYTE* o) { return g_kindById[*(unsigned*)(o + 0x14) & 0x1fff]; }

static BYTE ClassKind(const char* n) {
    if (!strcmp(n,"TnMoviePlayer") || !strcmp(n,"HmMoviePlayer") || !strcmp(n,"GFxMoviePlayer")) return K_MENU_MOVIE;
    size_t L = strlen(n);
    if (!strncmp(n, "TnPlayerController", 18)) return K_PC;
    if (!strncmp(n, "TnPlayerPawn", 12)) return K_PAWN;
    if (!strncmp(n, "TnPlayerSpawnHelper", 19)) return K_SPAWNHELPER;
    if (!strcmp(n, "TnLocalPlayer")) return K_LOCALPLAYER;
    if (!strcmp(n, "TnWorldInfo") || !strcmp(n, "WorldInfo")) return K_WORLD;
    if (!strcmp(n, "World")) return K_UWORLD;
    if (!strncmp(n, "Tn", 2) && strcmp(n, "TnGame") != 0 &&
        ((L > 4 && !strcmp(n + L - 4, "Game")) || (L > 8 && !strcmp(n + L - 8, "GameSolo")))) return K_GAME;
    return K_NONE;
}

static void RegisterClassObj(BYTE* cls) {
    if (*(unsigned*)(cls + 4) & 0x3fff) return;   // class objects carry name number 0
    unsigned own = *(unsigned*)(cls + 0x84);
    // same pointer is not enough: after map changes a freed class's memory and id get reused by another class
    // (real 2-PC test 2026-10-23: TnObjectiveMarkerTypeTransformerSurvival kept a stale "Game" kind on ESC_Gladiator,
    // TnSurvivalGame was never seen, the host never told its relay the match port)
    if (own == 0 || own >= 8191 || (g_classObjById[own + 1] == cls && g_classNameById[own + 1] == NameIdxOf(cls))) return;
    char nm[80];
    if(!ObjNameStr(cls,nm,sizeof(nm))) {
        // The new class may precede its name in a streaming update. Do
        // not expose the previous class while waiting for the next tick.
        g_classObjById[own+1]=nullptr;
        g_classNameById[own+1]=0;
        g_kindById[own+1]=K_NONE;
        return;
    }
    g_classObjById[own + 1] = cls; g_classNameById[own + 1] = NameIdxOf(cls);
    g_kindById[own + 1] = ClassKind(nm);
    if (strstr(nm,"MoviePlayer") || strstr(nm,"GFxMovie"))
        Log("partyui: class=%s accepted=%d",nm,g_kindById[own+1]==K_MENU_MOVIE);
}

// A live instance can precede its class in GObjects. Validate the cached
// class before using the old kind, even before this tick has registered it.
static bool RegisteredClassCurrent(unsigned cid) {
    if(!cid || cid>=8192) return false;
    BYTE* cls=g_classObjById[cid];
    return IsObjFast(cls) && (*(unsigned*)(cls+0x14)&0x1fff)==3 &&
        !(*(unsigned*)(cls+4)&0x3fff) && NameIdxOf(cls)==g_classNameById[cid] &&
        *(unsigned*)(cls+0x84)==cid-1;
}

static void TickCollect(TArr* go, TickObjs& t) {
    int n = go->Num;
    for (int i = 0; i < n; i++) {
        BYTE* obj = (BYTE*)go->Data[i];
        if (!obj) continue;
        unsigned cid = *(unsigned*)(obj + 0x14) & 0x1fff;
        if (cid == 3) { RegisterClassObj(obj); continue; }
        BYTE k = g_kindById[cid];
        if (!k || !RegisteredClassCurrent(cid)) continue;
        // A named movie can have instance number zero. Filter templates by name instead.
        if (k == K_MENU_MOVIE) {
            if (t.nmovies>=16 || !IsObjFast(obj) || !Rd(obj+0x30,sizeof(DWORD)) || !*(DWORD*)(obj+0x30)) continue;
            char label[128]={};
            if (!ObjNameStr(obj,label,sizeof(label)) || !label[0] || !strncmp(label,"Default__",9)) continue;
        }
        if (k != K_MENU_MOVIE && k != K_UWORLD && !(*(unsigned*)(obj + 4) & 0x3fff)) continue;   // name number 0: Default__ objects, archetypes
        switch (k) {
        case K_MENU_MOVIE: if (t.nmovies<16) t.movies[t.nmovies++]=obj; break;
        case K_PC: if (t.npc < 16) t.pc[t.npc++] = obj; break;
        case K_PAWN: if (t.npawn < 48) t.pawn[t.npawn++] = obj; break;
        case K_GAME: if (t.ngame < 4) t.game[t.ngame++] = obj; break;
        case K_WORLD: if (t.nworld < 16) t.world[t.nworld++] = obj; break;
        case K_LOCALPLAYER: if (t.nlp < 4) t.lp[t.nlp++] = obj; break;
        case K_SPAWNHELPER: if (t.nhelper < 8) t.helper[t.nhelper++] = obj; break;
        case K_UWORLD: if (t.nuworld < 16) t.uworld[t.nuworld++] = obj; break;
        }
    }
}

static bool InList(const BYTE* p, BYTE* const* list, int n) { for (int i = 0; i < n; i++) if (list[i] == p) return true; return false; }
// PlayerController: +0x1d0 Pawn, +0x1d4 PlayerReplicationInfo, +0x220 StartSpot, +0x344 Player (TnLocalPlayer = local).
static bool IsLocalPC(BYTE* pc) { BYTE* p = *(BYTE**)(pc + 0x344); return IsObjFast(p) && KindOf(p) == K_LOCALPLAYER; }
static BYTE* PawnOf(BYTE* pc) { BYTE* p = *(BYTE**)(pc + 0x1d0); return IsObjFast(p) ? p : nullptr; }
static float* LocOf(BYTE* actor) { return (float*)(actor + 0xe4); }   // Actor.Location (x, y, z)

// ---------------------------------------------------------------- maxplayers: GameInfo +0x230 MaxPlayers, +0x234 MaxPlayersAllowed
static void TickMaxPlayers(const TickObjs& t) {
    if (g_maxPlayers <= 0) return;
    for (int i = 0; i < t.ngame; i++) {
        int* mp = (int*)(t.game[i] + 0x230); int* mpa = (int*)(t.game[i] + 0x234);
        if (*mpa < 1 || *mpa > 64 || *mp < 0 || *mp > 64) continue;   // sanity
        if (*mp >= g_maxPlayers) continue;
        char nm[80]; unsigned num = 0; ObjNameStr(t.game[i], nm, sizeof(nm), &num);
        Log("maxplayers: %s_%u at %p: MaxPlayers %d (allowed %d) -> %d", nm, num - 1, t.game[i], *mp, *mpa, g_maxPlayers);
        *mp = g_maxPlayers;
        if (*mpa < g_maxPlayers) *mpa = g_maxPlayers;
    }
}

// ---------------------------------------------------------------- ctrlshare
// Remote PlayerControllers on the host never get their locally-created manager objects (input override, profile,
// achievements, ...). Native campaign code dereferences them (null+0x10 "this"). Copy valid object pointers from the
// local controller into the null slots (+0x500..+0x740) of every other controller.
// ctrlskip: comma list of name parts that are never shared (default Camera, Interact, ContextualCommand, Form).
// Camera: B10 (host camera followed the guest). Interact/ContextualCommand/Form (2026-10-19 Steam session): the
// guest's server-side controller got the host's TnInteractStore / UseInteract / TnTankForm; its pawn froze on the host
// while the guest kept moving locally, and after ~60 s the guest was dropped to the menu.
static bool NameInList(const char* list, const char* name) {
    char buf[160]; strncpy_s(buf, list, _TRUNCATE);
    char* ctx = nullptr;
    for (char* tok = strtok_s(buf, ",", &ctx); tok; tok = strtok_s(nullptr, ",", &ctx)) if (*tok && strstr(name, tok)) return true;
    return false;
}
// ctrlallow (default below): only these host objects are ever shared (Escalation session 2026-10-19: the guest also got
// the host's TnPlayerTargeting and a TnPlayerPawnSurvival reference and could not interact with much)
static bool SkipShare(const char* name) {
    if (g_ctrlAllow[0] && !NameInList(g_ctrlAllow, name)) return true;
    if (!g_ctrlSkipMask) return false;
    char buf[128]; strncpy_s(buf, g_ctrlSkipMask, _TRUNCATE);
    char* ctx = nullptr;
    for (char* tok = strtok_s(buf, ",", &ctx); tok; tok = strtok_s(nullptr, ",", &ctx)) if (*tok && strstr(name, tok)) return true;
    return false;
}
static bool StoryMapNow(const TickObjs& t);
static void TickCtrlShare(const TickObjs& t) {
    if (!g_ctrlShare || t.npc < 2) return;
    static DWORD checked;
    if(checked && GetTickCount()-checked<600) return;
    checked=GetTickCount();
    int best=-1;
    for(int a=0;a<t.npc;++a) if(IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) {
        if(best>=0) return; // transient duplicate controllers while travelling
        best=a;
    }
    if(best<0) return;
    static BYTE* seenPc[16]; static DWORD seenAt[16];
    for (int a = 0; a < t.npc; a++) {
        if (a==best || !IsObjFast(t.pc[a])) continue;
        int si = -1; for (int j = 0; j < 16; j++) if (seenPc[j] == t.pc[a]) si = j;
        if (si < 0) { for (int j = 0; j < 16 && si < 0; j++) if (!seenPc[j] || !InList(seenPc[j], t.pc, t.npc)) { si = j; seenPc[j] = t.pc[a]; seenAt[j] = GetTickCount(); } }
        if (si >= 0 && GetTickCount() - seenAt[si] < (DWORD)g_ctrlShareDelay) continue;
        int copied = 0; bool story = StoryMapNow(t);
        for (int off = 0x500; off < 0x740; off += 4) {
            BYTE** dst = (BYTE**)(t.pc[a] + off); BYTE* src = *(BYTE**)(t.pc[best] + off);
            if (*dst != nullptr || !ProbeObject(src)) continue;
            char n2[80]; unsigned nn = 0; ObjNameStr(src, n2, sizeof(n2), &nn);
            // Escalation: never the host's UIController - a guest's death then showed the death banner on the host's screen
            // (owner 2026-10-21); the story keeps it (native campaign code dereferences it)
            if (!story && strstr(n2, "UIController")) { static volatile LONG nu = 0; if (InterlockedIncrement(&nu) <= 3) Log("ctrlshare: Escalation, not sharing +%x %s", off, n2); continue; }
            if (SkipShare(n2)) { static volatile LONG ns = 0; if (InterlockedIncrement(&ns) <= 6) Log("ctrlshare: skipping +%x %s_%u", off, n2, nn - 1); continue; }
            static volatile LONG nc = 0; if (InterlockedIncrement(&nc) <= 40) Log("ctrlshare: +%x <- %s_%u", off, n2, nn - 1);
            *dst = src; copied++;
        }
        if (copied) { static volatile LONG nl = 0; if (InterlockedIncrement(&nl) <= 20) Log("ctrlshare: %p <- %p copied %d null object slots", t.pc[a], t.pc[best], copied); }
    }
}

// ---------------------------------------------------------------- hostfirst
// Kismet "Player" = first PlayerController in WorldInfo.ControllerList, which is the newest one (a guest). Put the
// local controller (host) at the head: list = host -> others. Controller.NextController is at +0x1dc.
static BYTE* g_hfWorld = nullptr; static int g_hfOff = -1;
static void TickHostFirst(const TickObjs& t) {
    if (!g_hostFirst || t.npc < 2) return;
    BYTE* host = nullptr;
    for (int a = 0; a < t.npc && !host; a++) if (IsLocalPC(t.pc[a])) host = t.pc[a];
    if (!host) return;
    if (g_hfWorld && !InList(g_hfWorld, t.world, t.nworld)) { g_hfWorld = nullptr; g_hfOff = -1; }
    if (!g_hfWorld) {
        static DWORD lastSearch = 0;
        if (GetTickCount() - lastSearch < 2000) return;
        lastSearch = GetTickCount();
        for (int w = 0; w < t.nworld && !g_hfWorld; w++) {
            BYTE* wi = t.world[w];
            if (!Rd(wi, 0xc00)) continue;
            for (int off = 0x100; off < 0xc00 && !g_hfWorld; off += 4) {
                BYTE* v = *(BYTE**)(wi + off);
                if (!ProbeObject(v) || KindOf(v) != K_PC) continue;
                int n = 0;
                for (BYTE* c = v; c && n < 64 && IsObjFast(c); c = *(BYTE**)(c + 0x1dc), n++) if (c == host) { g_hfWorld = wi; g_hfOff = off; break; }
            }
        }
        if (g_hfWorld) Log("hostfirst: ControllerList is WorldInfo %p +0x%x", g_hfWorld, g_hfOff);
        if (!g_hfWorld) return;
    }
    BYTE* head = *(BYTE**)(g_hfWorld + g_hfOff);
    if (head == host) return;
    BYTE* pred = nullptr; int n = 0;
    for (BYTE* c = head; c && n < 4096 && IsObjFast(c); c = *(BYTE**)(c + 0x1dc), n++) if (*(BYTE**)(c + 0x1dc) == host) { pred = c; break; }
    if (!pred) return;
    Log("hostfirst: WorldInfo %p +%x head %p -> host %p", g_hfWorld, g_hfOff, head, host);
    *(BYTE**)(pred + 0x1dc) = *(BYTE**)(host + 0x1dc);
    *(BYTE**)(host + 0x1dc) = head;
    *(BYTE**)(g_hfWorld + g_hfOff) = host;
}

// ---------------------------------------------------------------- rescue
// A player pawn (host or guest) that has been falling for kRescueFallSec seconds (every one-second sample dropped more
// than kRescueDropPerSec uu) is teleported next to a player that is not falling (its streamed-out area no longer
// exists, B15/B27). Walking down a level is not a fall (2b goes down 6000 uu in steps). No absolute height limit:
// chapter 8b lies around z = -64000. Never write a position if the engine rejects the move.
#include "movement.h"
// Track only the actual single-bit changes made to player permissions and
// Matinee flags. Never infer ownership from a pawn's current state alone.
struct StoryFlagChanges {
    struct Change {
        StoryObject pawn;
        int offset;
        unsigned mask;
        bool value;
        DWORD missingSince;
    };
    // Two full pawn rosters, including a streaming overlap. Each controller
    // can change eight action flags and each player pawn one Matinee bit.
    static constexpr int capacity=2*(16*8+48);
    Change items[capacity];
    int count;
    bool restoring;
    bool set(BYTE* pawn,int offset,unsigned mask,bool enabled) {
        if(!mask || (mask&(mask-1)) || offset<=0 || !IsObjFast(pawn)) return false;
        unsigned* word=(unsigned*)(pawn+offset);
        if(((*word&mask)!=0)==enabled) return false;
        int i=0;
        for(;i<count;++i)
            if(items[i].pawn.object==pawn && items[i].offset==offset && items[i].mask==mask) break;
        if(i<count && items[i].pawn.matches(pawn) && items[i].value!=enabled) {
            // A second transition undid our own first change.
            items[i]=items[--count];
        } else {
            if(i==capacity) return false;
            if(i==count) ++count;
            items[i]={StoryObject::capture(pawn),offset,mask,enabled,0};
        }
        if(enabled) *word|=mask; else *word&=~mask;
        return true;
    }
    void release(const TickObjs& t,bool leaving) {
        bool collect=count>=capacity/2;
        if(!count || (!leaving && !restoring && !collect)) return;
        restoring=false;
        for(int i=0;i<count;) {
            Change& c=items[i];BYTE* pawn=c.pawn.object;
            if(!leaving && !c.missingSince && (!collect || InList(pawn,t.pawn,t.npawn))) {++i;continue;}
            if(!IsObjFast(pawn) || !Rd(pawn+c.offset,4)) {
                if(StoryObject::deferCleanup(c.missingSince,GetTickCount())) {
                    restoring=true;
                    ++i;continue;
                }
            } else if(c.pawn.matches(pawn)) {
                unsigned* word=(unsigned*)(pawn+c.offset);
                if(((*word&c.mask)!=0)==c.value) *word^=c.mask;
            }
            items[i]=items[--count];
        }
    }
};
static StoryFlagChanges storyFlags;
static bool StoryCoopRunning();
static bool StoryRoleCurrent(const TickObjs& t);
static bool StoryLoadBlocked();
static void TpSample(const TickObjs& t);
static void TpLeave();
static bool TpStable(BYTE* p);
static const int kRescueFallSec = 3;
static const float kRescueDropPerSec = 400.0f;
static bool TpCanAnchor(BYTE* pawn);
static bool TpGuestNear(BYTE* host, BYTE* guest, const float* off, const char* why);   // tp.inc
static bool TpAnyCinematic();                                                          // tp.inc
static void TickTpFollow(const TickObjs& t);
static void TickLeash(const TickObjs& t);    // tp.inc
static void TickReconcile(const TickObjs& t); // tp.inc
static void TickMirror(const TickObjs& t);    // mirror.inc
static void TickSoloAudit(const TickObjs& t);
static void TickTraceAll(const TickObjs& t);  // trace.inc
static void TickGfxSync(const TickObjs& t);   // gfxsync.inc
static void TickKMirror(const TickObjs& t);   // kmirror.inc
static void TickLobby(const TickObjs& t);     // lobby.inc (overlay.inc)
static void TickRescue(const TickObjs& t);   // tp.inc

// ---------------------------------------------------------------- spawn helper state (B1 diagnosis)
// TnGame.SpawnHelper -> TnPlayerSpawnHelper.Players: TArray<{TnPlayerController PC; byte GameState}>, 8 bytes per entry.
// GameState: 0 waiting for CheckReadySpawn, 1 no spawn point found, 2 TrySpawn failing, 3 in game.
// Offsets are found at run time: the Game field that points at a live helper, and the helper field holding an array
// whose entries are known controllers.
static int g_shGameOff = -1, g_shPlayersOff = -1;
static StoryObject spawnWorld;
static TArr* PlayersArrayAt(BYTE* helper,int off,const TickObjs& t,bool headerChecked=false) {
    if(!helper || off<0 || (!headerChecked && !Rd(helper+off,sizeof(TArr)))) return nullptr;
    TArr* a=(TArr*)(helper+off);
    if (a->Num < 1 || a->Num > 16 || a->Max < a->Num || a->Max > 64 || (UINT_PTR)a->Data < 0x10000 || ((UINT_PTR)a->Data & 3)) return nullptr;
    if(!Rd(a->Data,a->Num*8)) return nullptr;
    for (int i=0;i<a->Num;++i) {
        BYTE* entry=(BYTE*)a->Data+i*8;
        BYTE* pc=*(BYTE**)entry;
        if(!InList(pc,t.pc,t.npc) || entry[4]>3) return nullptr;
        for(int j=0;j<i;++j) if(*(BYTE**)((BYTE*)a->Data+j*8)==pc) return nullptr;
    }
    return a;
}
static BYTE* SpawnHelperFor(BYTE* game,const TickObjs& t) {
    if(g_shGameOff<0 || !IsObjFast(game) || !Rd(game+g_shGameOff,sizeof(BYTE*))) return nullptr;
    BYTE* helper=*(BYTE**)(game+g_shGameOff);
    return InList(helper,t.helper,t.nhelper) && IsObjFast(helper) ? helper : nullptr;
}
static void TickSpawnHelper(const TickObjs& t) {
    for (int i = 0; i < 16; i++) g_spawnState[i] = -1;
    BYTE* game=StoryGame(t,spawnWorld);
    static DWORD lastSearch;
    if(!game) {spawnWorld={};return;}
    if(!spawnWorld.matches(game)) {
        spawnWorld=StoryObject::capture(game);
        lastSearch=0;
    }
    if(t.nhelper<1 || t.npc<1) return;
    BYTE* helper=SpawnHelperFor(game,t);
    if(!helper && (!lastSearch || GetTickCount()-lastSearch>2000)) {
        lastSearch=GetTickCount();
        bool readable=Rd(game+0x100,0x1000-0x100);
        for(int off=0x100;off<0x1000 && !helper;off+=4) {
            if(!readable && !Rd(game+off,4)) break;
            BYTE* h=*(BYTE**)(game+off);
            if(!InList(h,t.helper,t.nhelper) || !IsObjFast(h)) continue;
            helper = h; g_shGameOff = off;
            char cn[80]; ClassNameOf(h, cn, sizeof(cn));
            Log("spawnhelper: Game %p +0x%x -> %p (%s)", game, off, h, cn);
        }
    }
    if (!helper) return;
    TArr* arr = g_shPlayersOff >= 0 ? PlayersArrayAt(helper, g_shPlayersOff, t) : nullptr;
    bool readable=!arr && Rd(helper+0x1c,0xfc-0x1c+sizeof(TArr));
    for (int off = 0x1c; off < 0x100 && !arr; off += 4) {
        arr=PlayersArrayAt(helper,off,t,readable);
        if (arr && off != g_shPlayersOff) { g_shPlayersOff = off; Log("spawnhelper: Players array at helper+0x%x (%d entries)", off, arr->Num); }
    }
    if (!arr) return;
    for (int i = 0; i < arr->Num; i++) {
        BYTE* e = (BYTE*)arr->Data + i * 8;
        for (int a = 0; a < t.npc; a++) if (t.pc[a] == *(BYTE**)e) g_spawnState[a] = (signed char)e[4];
    }
}

static void SafeAscii(char* s) { for (; *s; s++) if (*s == '"' || *s == '\\' || (unsigned char)*s < 0x20 || (unsigned char)*s > 0x7e) *s = '_'; }
static void FStrAscii(const BYTE* fstr, char* out, size_t n) {   // FString {wchar_t* Data; int Num; int Max}
    out[0] = 0;
    const wchar_t* d = *(const wchar_t* const*)fstr; int num = *(const int*)(fstr + 4);
    if (!d || num < 2 || num > 128 || !Rd(d, num * 2)) return;
    size_t k = 0;
    for (int i = 0; i < num - 1 && k + 1 < n; i++) out[k++] = (d[i] >= 32 && d[i] < 127) ? (char)d[i] : '_';
    out[k] = 0;
    SafeAscii(out);
}
// ---------------------------------------------------------------- map name: UWorld.URL (FURL)
// FURL = {FString Protocol, FString Host, int Port, FString Map, TArray<FString> Op, FString Portal, int Valid}: find the
// FString "unreal" (Protocol) inside the World object; Map follows at +0x1c.
// (+0x14 bits 13..30 of an object are NOT its outer: following them gives the archetype chain Default__TnWorldInfo ->
// ... -> Default__Actor.)
static int g_urlOff = -1;
static bool WideIs(const BYTE* fstr, const wchar_t* text) {
    const wchar_t* d = *(const wchar_t* const*)fstr; int num = *(const int*)(fstr + 4);
    return d && num == (int)wcslen(text) + 1 && Rd(d, num * 2) && !wcscmp(d, text);
}
// GWorld (the current world): after a travel inside the running game the old world object lingers until GC, and the
// first UWorld in GObjects was the old front end (2026-10-20: the lobby host in L01 still read "UI_FrontEnd_m").
// The global is found once: a pointer in the exe's writable data that points at the only UWorld (searched while just
// one world exists). Then MapName reads that world first.
static BYTE** g_gworldPtr = nullptr;
static void FindGWorld(const TickObjs& t) {
    static DWORD last = 0;
    if (g_gworldPtr || t.nuworld < 1 || g_urlOff < 0 || GetTickCount() - last < 5000) return;
    last = GetTickCount();
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    IMAGE_SECTION_HEADER* sh = IMAGE_FIRST_SECTION(nt);
    BYTE** found[8]; int nf = 0;
    for (int s = 0; s < nt->FileHeader.NumberOfSections; s++) {
        if (!(sh[s].Characteristics & IMAGE_SCN_MEM_WRITE)) continue;
        BYTE** p = (BYTE**)(base + sh[s].VirtualAddress); BYTE** e = p + sh[s].Misc.VirtualSize / 4;
        for (; p < e && nf < 8; p++) for (int w = 0; w < t.nuworld; w++) if (*p == t.uworld[w]) { found[nf++] = p; break; }
    }
    if (nf < 1) return;
    g_gworldPtr = found[0];   // UE3 keeps GWorld as the first such global
    char line[300]; size_t k = _snprintf_s(line, _TRUNCATE, "tick: GWorld at ghidra %lx (candidates:", (DWORD)((BYTE*)found[0] - base) + 0x400000);
    for (int i = 0; i < nf; i++) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %lx", (DWORD)((BYTE*)found[i] - base) + 0x400000);
    Log("%s)", line);
}
// Map of the local player: PlayerController -> Outer "PersistentLevel" -> Outer = the map package (its name is the map).
// The world objects were not reliable after a travel inside the running game (old worlds and sublevel worlds with the
// old URL linger), the controller always lives in the current persistent level. The Outer offset is found once: the
// header word of a controller that points at an object named "PersistentLevel".
// Travels we start ourselves (host, lobby reopen, or the game menu) name the map: it
// becomes the current map as soon as a new GameInfo exists, and stays it while that GameInfo lives. After a travel
// inside the running game the world objects did not tell the map reliably (B29, 2026-10-20).
static char g_pendingMap[96],g_knownMap[96];
static StoryObject pendingGames[4],knownGame;
static DWORD g_pendingAt;
static void NoteTravel(const char* cmd) {   // "open <map>?..." / "start <map>..."
    const char* p = cmd; while (*p == ' ') p++;
    if (_strnicmp(p, "open ", 5) && _strnicmp(p, "start ", 6)) return;
    p = strchr(p, ' '); while (p && *p == ' ') p++; if (!p) return;
    char m[96]; size_t k = 0; while (p[k] && p[k] != '?' && p[k] != ' ' && k < sizeof(m) - 1) { m[k] = p[k]; k++; } m[k] = 0;
    if (!m[0] || strchr(m, ':') || strchr(m, '.')) return;   // an address (join), not a map
    strncpy_s(g_pendingMap,m,_TRUNCATE);
    memset(pendingGames,0,sizeof(pendingGames));
    for(int i=0;i<g_to.ngame && i<4;i++)
        if(IsObjFast(g_to.game[i])) pendingGames[i]=StoryObject::capture(g_to.game[i]);
    g_pendingAt=GetTickCount();
    Log("tick: travel to %s noted", m);
}
// A streamed FrontEnd package is not evidence that the campaign ended.
// Resolve once per tick, independent of TickSync (which runs only on story maps).
static const char* GuestMissionMap();
static char guestWorldMap[96],hostWorldMap[96];
static const char* HostMissionMap();
static void ResolveGuestWorld(const TickObjs& t) {
    guestWorldMap[0]=hostWorldMap[0]=0;
    const char* mission=t.ngame ? HostMissionMap() : GuestMissionMap();
    if (!mission || g_urlOff<0) return;
    if(t.ngame) {
        // After Restart Level a new GameInfo can coexist with several streamed
        // FrontEnds. Never infer the map from the relay alone or a stale pawn.
        if(t.ngame!=1 || !IsObjFast(t.game[0])) return;
        char cls[80]={}; ClassNameOf(t.game[0],cls,sizeof(cls));
        if(strcmp(cls,"TnCampaignGame"))return;
    }
    bool campaign=false;
    for(int i=0;i<t.npc;i++) {
        BYTE* pc=t.pc[i];
        if (!IsObjFast(pc) || !IsLocalPC(pc)) continue;
        char cls[80]={}; ClassNameOf(pc,cls,sizeof(cls));
        if (campaign || !strstr(cls,"ControllerCampaign") || !IsObjFast(*(BYTE**)(pc+0x1d4))) return;
        campaign=true;
    }
    if (!campaign) return;
    for (int i=0;i<t.nuworld;i++) {
        BYTE* world=t.uworld[i];
        if(!IsObjFast(world) || !Rd(world,0x800) || !WideIs(world+g_urlOff,L"unreal")) continue;
        char name[96]={}; FStrAscii(world+g_urlOff+0x1c,name,sizeof(name));
        if (!_stricmp(name,mission)) {
            if(t.ngame) strcpy_s(hostWorldMap,name);
            else strcpy_s(guestWorldMap,name);
            return;
        }
    }
}
static bool KnownMapName(const TickObjs& t, char* out, size_t n) {
    if (!t.ngame && guestWorldMap[0]) {strncpy_s(out,n,guestWorldMap,_TRUNCATE);return true;}
    if(g_pendingMap[0] && GetTickCount()-g_pendingAt>120000) g_pendingMap[0]=0;
    BYTE* game=StoryGame(t,knownGame);
    // A reordered table or an overlapping GameInfo during streaming is not
    // proof that a travel succeeded. Wait for one genuinely new game.
    if(g_pendingMap[0] && game && t.ngame==1) {
        bool previous=false;
        for(const auto& old:pendingGames) if(old.matches(game)) {previous=true;break;}
        if(!previous) {
            knownGame=StoryObject::capture(game);
            strncpy_s(g_knownMap,g_pendingMap,_TRUNCATE);g_pendingMap[0]=0;
            char cn[64]="";ClassNameOf(game,cn,sizeof(cn));
            Log("tick: current map %s (game %s)",g_knownMap,cn);
        }
    }
    if(!knownGame.matches(game)) return false;
    strncpy_s(out,n,g_knownMap,_TRUNCATE);
    return true;
}
static int g_outerOff = -1;
static bool PcMapName(const TickObjs& t, char* out, size_t n) {
    BYTE* pc = nullptr; for (int a = 0; a < t.npc; a++) if (IsObjFast(t.pc[a]) && IsLocalPC(t.pc[a])) pc = t.pc[a];
    if (!pc) return false;
    if (g_outerOff < 0) {
        for (int off = 0x08; off <= 0x30; off += 4) {
            BYTE* q = *(BYTE**)(pc + off); char nm[64];
            if (ProbeObject(q) && ObjNameStr(q, nm, sizeof(nm)) && !strcmp(nm, "PersistentLevel")) { g_outerOff = off; Log("tick: UObject Outer at +0x%x", off); break; }
        }
        if (g_outerOff < 0) return false;
    }
    BYTE* lvl = *(BYTE**)(pc + g_outerOff); if (!IsObjFast(lvl)) return false;
    BYTE* pkg = *(BYTE**)(lvl + g_outerOff); if (!IsObjFast(pkg)) return false;
    char nm[96]; if (!ObjNameStr(pkg, nm, sizeof(nm)) || !nm[0]) return false;
    strncpy_s(out, n, nm, _TRUNCATE); return true;
}
static void MapName(const TickObjs& t, char* out, size_t n) {
    out[0] = 0;
    if (KnownMapName(t, out, n)) return;
    if (PcMapName(t, out, n)) return;
    if (t.ngame==1 && hostWorldMap[0]) {strncpy_s(out,n,hostWorldMap,_TRUNCATE);return;}
    // newest world wins: a UWorld that appears with a URL is the one just travelled to (the old one lingers until GC);
    // GWorld itself was not found in the exe's data (FindGWorld logged nothing), so it stays a fallback
    {   // debug: every change of the world list (2026-10-20, lobby host stuck on "UI_FrontEnd_m")
        static BYTE* last[16]; static int nlast = -1;
        bool diff = nlast != t.nuworld; for (int w = 0; w < t.nuworld && !diff; w++) diff = last[w] != t.uworld[w];
        if (diff) {
            nlast = t.nuworld; char line[1400]; size_t k = _snprintf_s(line, _TRUNCATE, "tick: %d world(s):", t.nuworld);
            for (int w = 0; w < t.nuworld; w++) {
                last[w] = t.uworld[w]; char m[64] = "-";
                if (g_urlOff >= 0 && Rd(t.uworld[w], 0x800) && WideIs(t.uworld[w] + g_urlOff, L"unreal")) FStrAscii(t.uworld[w] + g_urlOff + 0x1c, m, sizeof(m));
                k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %p=%s", t.uworld[w], m);
            }
            Log("%s", line);
        }
    }
    if (g_urlOff >= 0) {
        static BYTE* seen[32]; static int nseen = 0; static BYTE* cur = nullptr;
        static char leftMap[96] = ""; static DWORD leftAt = 0;
        char prevMap[96] = ""; if (cur && Rd(cur, 0x800) && WideIs(cur + g_urlOff, L"unreal")) FStrAscii(cur + g_urlOff + 0x1c, prevMap, sizeof(prevMap));
        bool switched = false;
        for (int w = 0; w < t.nuworld; w++) {
            BYTE* x = t.uworld[w]; bool known = false;
            for (int i = 0; i < nseen; i++) if (seen[i] == x) known = true;
            if (known || !Rd(x, 0x800) || !WideIs(x + g_urlOff, L"unreal")) continue;
            if (nseen < 32) seen[nseen++] = x; else { memmove(seen, seen + 1, 31 * sizeof(BYTE*)); seen[31] = x; }
            // a travel brings one world with the new map plus sublevel worlds that still carry the old URL (12 worlds,
            // one L01 and eleven "UI_FrontEnd_m" after Continue): take a new world whose map differs from the current one
            // (at most one switch per tick, never to the map of the tick start, not back to the map just left for 30 s)
            char nm[96]; FStrAscii(x + g_urlOff + 0x1c, nm, sizeof(nm));
            bool backToLeft = leftMap[0] && !strcmp(nm, leftMap) && GetTickCount() - leftAt < 30000;
            if (!cur || (!switched && strcmp(nm, prevMap) && !backToLeft)) {
                if (cur) { strncpy_s(leftMap, prevMap, _TRUNCATE); leftAt = GetTickCount(); Log("tick: current world %p %s -> %p %s", cur, prevMap, x, nm); }
                cur = x; switched = true;
            }
        }
        bool alive = false; for (int w = 0; w < t.nuworld; w++) if (t.uworld[w] == cur) alive = true;
        if (cur && alive && Rd(cur, 0x800) && WideIs(cur + g_urlOff, L"unreal")) { FStrAscii(cur + g_urlOff + 0x1c, out, n); return; }
    }
    FindGWorld(t);
    if (g_gworldPtr && g_urlOff >= 0) {
        BYTE* cur = *g_gworldPtr;
        static BYTE* lastCur = nullptr; if (cur != lastCur) { lastCur = cur; Log("tick: GWorld -> %p (%d worlds)", cur, t.nuworld); }
        for (int w = 0; w < t.nuworld; w++) if (t.uworld[w] == cur && Rd(cur, 0x800) && WideIs(cur + g_urlOff, L"unreal")) { FStrAscii(cur + g_urlOff + 0x1c, out, n); return; }
    }
    for (int w = 0; w < t.nuworld && !out[0]; w++) {
        BYTE* world = t.uworld[w];
        if (!Rd(world, 0x800)) continue;
        if (g_urlOff >= 0 && WideIs(world + g_urlOff, L"unreal")) { FStrAscii(world + g_urlOff + 0x1c, out, n); continue; }
        for (int off = 0x1c; off < 0x7c0; off += 4) {
            if (!WideIs(world + off, L"unreal")) continue;
            if (off != g_urlOff) Log("tick: World %p URL at +0x%x", world, off);
            g_urlOff = off;
            FStrAscii(world + off + 0x1c, out, n);
            break;
        }
    }
}

// ---------------------------------------------------------------- Local foc_state.json snapshot
static void ObjLabel(BYTE* o, char* out, size_t n) {   // "Name_N" or ""
    out[0] = 0;
    char nm[80]; unsigned num = 0;
    if (!IsObjFast(o) || !ObjNameStr(o, nm, sizeof(nm), &num)) return;
    if (num) _snprintf_s(out, n, _TRUNCATE, "%s_%u", nm, num - 1); else strncpy_s(out, n, nm, _TRUNCATE);
    SafeAscii(out);
}
static const char* CmdlineUrl() {
    static char url[300] = "?";
    if (url[0] == '?') {
        url[0] = 0;
        int argc = 0; wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
        for (int i = 1; argv && i < argc; i++) {
            if (argv[i][0] == L'-' || !_wcsnicmp(argv[i], L"ResX=", 5) || !_wcsnicmp(argv[i], L"ResY=", 5)) continue;
            WideCharToMultiByte(CP_ACP, 0, argv[i], -1, url, sizeof(url), nullptr, nullptr); break;
        }
        if (argv) LocalFree(argv);
        SafeAscii(url);
    }
    return url;
}

// The object's current script state: UObject keeps a pointer to its FStateFrame, whose first words include the UState
// node. Found by scanning the header for a pointer to a block that holds an object of class "State".
static int g_stateFrameOff = -1, g_stateNodeIdx = -1;
static unsigned g_stateClassId = 0;
static void StateName(BYTE* o, char* out, size_t n) {
    out[0] = 0;
    if (!g_stateClassId) { g_stateClassId = ClassIdByName("State"); if (!g_stateClassId) return; }
    for (int off = (g_stateFrameOff >= 0 ? g_stateFrameOff : 0x08); off < (g_stateFrameOff >= 0 ? g_stateFrameOff + 1 : 0x60); off += 4) {
        BYTE* f = *(BYTE**)(o + off);
        if ((UINT_PTR)f < 0x10000 || !Rd(f, 0x20)) continue;
        for (int j = (g_stateNodeIdx >= 0 ? g_stateNodeIdx : 0); j < (g_stateNodeIdx >= 0 ? g_stateNodeIdx + 1 : 8); j++) {
            BYTE* st = *(BYTE**)(f + j * 4);
            if (!(g_stateNodeIdx < 0 ? ProbeObject(st) : IsObjFast(st)) || (*(unsigned*)(st + 0x14) & 0x1fff) != g_stateClassId) continue;
            if (g_stateFrameOff < 0) { g_stateFrameOff = off; g_stateNodeIdx = j; Log("tick: state frame at +0x%x, node word %d", off, j); }
            ObjNameStr(st, out, n); SafeAscii(out); return;
        }
    }
}

static void WriteState(const TickObjs& t) {
    static char buf[16384];
    int n = 0;
#define J(...) n += _snprintf_s(buf + n, sizeof(buf) - n, _TRUNCATE, __VA_ARGS__)
    char map[96]; MapName(t, map, sizeof(map)); SafeAscii(map);
    char game[80] = ""; if (t.ngame) { ClassNameOf(t.game[0], game, sizeof(game)); SafeAscii(game); }
    J("{\"t\":%lu,\"pid\":%lu,\"instance\":\"%s\",\"tick\":%ld,\"tickMs\":%.2f,\"tickMsMax\":%.2f,", GetTickCount() - g_t0, GetCurrentProcessId(), g_suffix, g_tickCount, g_tickMsLast, g_tickMsMax);
    J("\"url\":\"%s\",\"map\":\"%s\",\"game\":\"%s\",\"role\":\"%s\",\"port\":%ld,\"players\":[", CmdlineUrl(), map, game, t.ngame ? "host" : "client", g_hostBoundPort);
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a]; BYTE* pw = PawnOf(pc);
        char pcn[96], pwn[96], start[96], view[96], chr[64] = "";
        ObjLabel(pc, pcn, sizeof(pcn)); ObjLabel(pw, pwn, sizeof(pwn)); ObjLabel(*(BYTE**)(pc + 0x220), start, sizeof(start));
        ObjLabel(*(BYTE**)(pc + 0x378), view, sizeof(view));   // camera view target (PlayerController+0x378)
        char st[64]; StateName(pc, st, sizeof(st));
        BYTE* pri = *(BYTE**)(pc + 0x1d4);
        DWORD prif = 0;
        char pname[64] = "";   // PlayerReplicationInfo.PlayerName (FString +0x1e0)
        if (IsObjFast(pri)) { FStrAscii(pri + 0x34c, chr, sizeof(chr)); prif = *(DWORD*)(pri + 0x210); FStrAscii(pri + 0x1e0, pname, sizeof(pname)); }
        float* f = pw ? LocOf(pw) : nullptr;
        J("%s{\"local\":%d,\"pc\":\"%s\",\"pawn\":\"%s\",\"x\":%.0f,\"y\":%.0f,\"z\":%.0f,\"spawn\":%d,\"start\":\"%s\",\"view\":\"%s\",\"state\":\"%s\",\"prif\":%lu,\"char\":\"%s\",\"name\":\"%s\",\"cine\":%d,\"hp\":%.0f,\"downed\":%d,\"hidden\":%d}",
          a ? "," : "", IsLocalPC(pc) ? 1 : 0, pcn, pwn, f ? f[0] : 0.f, f ? f[1] : 0.f, f ? f[2] : 0.f, g_spawnState[a], start, view, st, prif, chr, pname, (*(unsigned*)(pc + 0x360) & 0x20000) ? 1 : 0,
          pw ? *(float*)(pw + 0x350) : 0.f, pw && (*(unsigned*)(pw + 0x5d0) & 0x80000) ? 1 : 0,   // TnPawn Health, _IsDowned
          pw && (*(unsigned*)(pw + 0x84) & 4) ? 1 : 0);   // Actor.bHidden
    }
    J("],\"pawns\":[");
    for (int i = 0; i < t.npawn; i++) {
        bool owned = false; for (int a = 0; a < t.npc; a++) if (PawnOf(t.pc[a]) == t.pawn[i]) owned = true;
        char pwn[96]; ObjLabel(t.pawn[i], pwn, sizeof(pwn)); float* f = LocOf(t.pawn[i]);
        J("%s{\"name\":\"%s\",\"possessed\":%d,\"x\":%.0f,\"y\":%.0f,\"z\":%.0f}", i ? "," : "", pwn, owned ? 1 : 0, f[0], f[1], f[2]);
    }
    J("],\"guards\":[%ld,%ld,%ld,%ld,%ld,%ld,%ld],\"excExe\":%ld,\"excBenign\":%ld,\"excSelf\":%ld,\"dumps\":%ld,\"gameOverSkipped\":%ld,\"respawns\":%ld}\n",
      g_guardHits[0], g_guardHits[1], g_guardHits[2], g_guardHits[3], g_guardHits[4], g_guardHits[5], g_guardHits[6], g_excExe, g_excBenign, g_excSelf, g_dumps, g_cdSkipped, g_cdRespawns);
#undef J
    wchar_t dir[MAX_PATH]; GetModuleFileNameW(nullptr, dir, MAX_PATH);
    wchar_t* sl = wcsrchr(dir, L'\\'); if (sl) *sl = 0;
    wchar_t tmp[MAX_PATH], fin[MAX_PATH];
    _snwprintf_s(tmp, _TRUNCATE, L"%s\\foc_state.json.tmp", dir); _snwprintf_s(fin, _TRUNCATE, L"%s\\foc_state.json", dir);
    HANDLE h = CreateFileW(tmp, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD wr = 0; WriteFile(h, buf, (DWORD)n, &wr, nullptr); CloseHandle(h);
    MoveFileExW(tmp, fin, MOVEFILE_REPLACE_EXISTING);
}

static void LogStat(const TickObjs& t, bool withPawns) {
    char b[900]; int l = _snprintf_s(b, _TRUNCATE, "stat: npc=%d pawns=%d games=%d tick=%.1fms (max %.1f)", t.npc, t.npawn, t.ngame, g_tickMsLast, g_tickMsMax);
    for (int a = 0; a < t.npc; a++) {
        BYTE* pw = PawnOf(t.pc[a]); float* f = pw ? LocOf(pw) : nullptr;
        l += _snprintf_s(b + l, sizeof(b) - l, _TRUNCATE, " | %s %s (%.0f,%.0f,%.0f) spawn=%d", IsLocalPC(t.pc[a]) ? "LOCAL" : "REMOTE", pw ? "pawn" : "nopawn", f ? f[0] : 0.f, f ? f[1] : 0.f, f ? f[2] : 0.f, g_spawnState[a]);
    }
    Log("%s", b);
    if (!withPawns || !t.npawn) return;
    l = _snprintf_s(b, _TRUNCATE, "stat: player pawns in world:");
    for (int i = 0; i < t.npawn && i < 10; i++) {
        char pwn[96]; ObjLabel(t.pawn[i], pwn, sizeof(pwn)); float* f = LocOf(t.pawn[i]);
        bool owned = false; for (int a = 0; a < t.npc; a++) if (PawnOf(t.pc[a]) == t.pawn[i]) owned = true;
        l += _snprintf_s(b + l, sizeof(b) - l, _TRUNCATE, " %s%s (%.0f,%.0f,%.0f);", pwn, owned ? "*" : "", f[0], f[1], f[2]);
    }
    Log("%s", b);
}

// ---------------------------------------------------------------- ctrldiag
// ctrldiag=1 (every 4 s from the tick): what each controller references, a host-vs-remote word diff, camera refs,
// PRI strings and pawn locations.
static void CtrlDiag(BYTE** pcs, int npc, TArr* go) {
    Log("pcdiag: %d controllers", npc);
    // camera: every object the local controller references in 0x600..0x740, and which pawns those objects point at
    for (int a = 0; a < npc; a++) {
        if (!IsLocalPC(pcs[a])) continue;
        for (int off = 0x600; off < 0x740; off += 4) {
            BYTE* o = *(BYTE**)(pcs[a] + off);
            if (!IsObjFast(o) || !Rd(o, 0x400)) continue;
            char on[96], cn[80]; ObjLabel(o, on, sizeof(on)); ClassNameOf(o, cn, sizeof(cn));
            char line[900]; size_t k = _snprintf_s(line, _TRUNCATE, "camdiag2: PC+%x %s (%s) pawn refs:", off, on, cn);
            for (int o2 = 0x20; o2 < 0x400; o2 += 4) {
                BYTE* t = *(BYTE**)(o + o2);
                if (!IsObjFast(t) || KindOf(t) != K_PAWN) continue;
                char tn[96]; ObjLabel(t, tn, sizeof(tn));
                if (k + 60 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x=%s%s", o2, tn, t == PawnOf(pcs[a]) ? "(own)" : "(OTHER)");
            }
            Log("%s", line);
        }
    }
    for (int a = 0; a < npc; a++) {
        char nm[80]; unsigned num = 0; ObjNameStr(pcs[a], nm, sizeof(nm), &num);
        char line[1200]; size_t k = _snprintf_s(line, _TRUNCATE, "pcdiag: PC %s_%u %p refs:", nm, num - 1, pcs[a]);
        for (int off = 0x100; off < 0x740; off += 4) {
            BYTE* o = *(BYTE**)(pcs[a] + off);
            if (!o || !Rd(o, 0x30)) continue;
            unsigned idx = *(unsigned*)(o + 0x18) & 0x3ffff;
            if (!(idx >= 1 && idx <= (unsigned)go->Num && (BYTE*)go->Data[idx - 1] == o)) continue;
            char n2[80]; unsigned nn = 0; if (!ObjNameStr(o, n2, sizeof(n2), &nn)) continue;
            if (strstr(n2, "Pawn") || strstr(n2, "Character") || strstr(n2, "Player") || strstr(n2, "Connection") || strstr(n2, "Hero")) {
                if (k + 60 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x=%s_%u", off, n2, nn - 1);
            }
        }
        Log("%s", line);
    }
    if (npc == 2) {
        // word diff between the local-player controller (host) and the remote one
        int L = -1;
        for (int a = 0; a < npc; a++) { BYTE* o = *(BYTE**)(pcs[a] + 0x344); char n2[80]; unsigned nn; if (o && Rd(o, 0x30) && ObjNameStr(o, n2, sizeof(n2), &nn) && !strncmp(n2, "TnLocalPlayer", 13)) L = a; }
        if (L >= 0) {
            BYTE* h = pcs[L]; BYTE* r = pcs[1 - L];
            char line[1500]; size_t k = 0; int cnt = 0;
            for (int off = 0x1d0; off < 0x740; off += 4) {
                unsigned hv = *(unsigned*)(h + off), rv = *(unsigned*)(r + off);
                if (hv == rv) continue;
                bool hp = hv >= 0x01000000 && hv < 0x3e000000 && (hv & 3) == 0, rp = rv >= 0x01000000 && rv < 0x3e000000 && (rv & 3) == 0;
                if (hp && rp) continue;   // both look like heap pointers
                if (k + 30 > sizeof(line) - 40) { Log("pcdiff: host-vs-remote:%s", line); k = 0; line[0] = 0; }
                k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x:%x/%x", off, hv, rv); cnt++;
            }
            if (k) Log("pcdiff: host-vs-remote:%s", line);
        }
    }
    for (int a = 0; a < npc; a++) {
        for (int off = 0x100; off < 0x740; off += 4) {
            BYTE* cam = *(BYTE**)(pcs[a] + off);
            if (!cam || !Rd(cam, 0x30)) continue;
            unsigned ci = *(unsigned*)(cam + 0x18) & 0x3ffff;
            if (!(ci >= 1 && ci <= (unsigned)go->Num && (BYTE*)go->Data[ci - 1] == cam)) continue;
            char cn[80]; unsigned cnum = 0; if (!ObjNameStr(cam, cn, sizeof(cn), &cnum) || cnum == 0) continue;
            if (!strstr(cn, "PlayerCamera") && !strstr(cn, "CameraActor")) continue;
            if (!Rd(cam, 0x600)) continue;
            char line[1300]; size_t k = _snprintf_s(line, _TRUNCATE, "camdiag: PC%d +%x %s_%u %p refs:", a, off, cn, cnum - 1, cam);
            for (int o2 = 0x100; o2 < 0x600; o2 += 4) {
                BYTE* t = *(BYTE**)(cam + o2);
                if (!t || !Rd(t, 0x30)) continue;
                unsigned ti = *(unsigned*)(t + 0x18) & 0x3ffff;
                if (!(ti >= 1 && ti <= (unsigned)go->Num && (BYTE*)go->Data[ti - 1] == t)) continue;
                char tn[80]; unsigned tnum = 0; if (!ObjNameStr(t, tn, sizeof(tn), &tnum)) continue;
                if (!strncmp(tn, "TnPlayer", 8) || strstr(tn, "Camera")) { if (k + 60 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x=%s_%u", o2, tn, tnum - 1); }
            }
            Log("%s", line);
        }
    }
    for (int a = 0; a < npc; a++) {
        BYTE* pri = *(BYTE**)(pcs[a] + 0x1d4);
        if (!pri || !Rd(pri, 0x900)) continue;
        char line[1400]; size_t k = _snprintf_s(line, _TRUNCATE, "pridiag: PC%d pri %p strings:", a, pri);
        for (int off = 0x200; off < 0x900; off += 4) {
            wchar_t* d = *(wchar_t**)(pri + off); int num = *(int*)(pri + off + 4), mx = *(int*)(pri + off + 8);
            if (num < 2 || num > 40 || mx < num || mx > 4096 || !d || !Rd(d, num * 2)) continue;
            bool ok = d[num - 1] == 0; for (int q = 0; q < num - 1 && ok; q++) if (d[q] < 32 || d[q] > 126) ok = false;
            if (!ok) continue;
            char t[48]; int tn = 0; for (; tn < num - 1 && tn < 40; tn++) t[tn] = (char)d[tn]; t[tn] = 0;
            if (k + 70 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x='%s'(%d)", off, t, num);
        }
        Log("%s", line);
    }
    // player pawns from the tick's object list (a full GObjects walk with VirtualQuery here would stall the game thread)
    for (int i = 0; i < g_to.npawn; i++) {
        BYTE* obj = g_to.pawn[i];
        char nm[80]; unsigned num = 0;
        if (!ObjNameStr(obj, nm, sizeof(nm), &num) || num == 0 || !Rd(obj, 0x400)) continue;
        char line[1500]; size_t k = _snprintf_s(line, _TRUNCATE, "pawnloc: %s_%u %p:", nm, num - 1, obj);
        for (int off = 0x60; off < 0x300; off += 4) {
            float* f = (float*)(obj + off);
            bool ok = true; for (int q = 0; q < 3; q++) if (!(f[q] > -2e6f && f[q] < 2e6f) || (f[q] != f[q])) ok = false;
            if (!ok) continue;
            if (fabsf(f[0]) < 1.0f && fabsf(f[1]) < 1.0f && fabsf(f[2]) < 1.0f) continue;
            if (fabsf(f[0]) < 1e-3f && fabsf(f[1]) < 1e-3f) continue;
            if (k + 70 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x=(%.0f,%.0f,%.0f)", off, f[0], f[1], f[2]);
        }
        Log("%s", line);
    }
    // player pawns and their controller-ish refs
    int shown = 0;
    for (int i = 0; i < g_to.npawn && shown < 12; i++) {
        BYTE* obj = g_to.pawn[i];
        char nm[80]; unsigned num = 0;
        if (!ObjNameStr(obj, nm, sizeof(nm), &num) || num == 0) continue;
        if (!Rd(obj, 0x600)) continue;
        char line[900]; size_t k = _snprintf_s(line, _TRUNCATE, "pcdiag: PAWN %s_%u %p ctl-refs:", nm, num - 1, obj);
        for (int off = 0x100; off < 0x600; off += 4) {
            BYTE* o = *(BYTE**)(obj + off);
            for (int a = 0; a < npc; a++) if (o == pcs[a] && k + 24 < sizeof(line)) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " %x=PC%d", off, a);
        }
        Log("%s", line); shown++;
    }
}

// ---------------------------------------------------------------- viewfix (B10)
// On a guest the local controller keeps itself as ViewTarget (PlayerController+0x378) after its pawn spawned, so its
// camera never follows its own pawn. Point the view target at the pawn.
static void TickViewFix(const TickObjs& t) {
    if (!g_viewFix) return;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a];
        if (!IsLocalPC(pc)) continue;
        BYTE* pw = PawnOf(pc); BYTE** vt = (BYTE**)(pc + 0x378);
        if (!pw || *vt != pc) continue;
        *vt = pw;
        static volatile LONG n = 0; if (InterlockedIncrement(&n) <= 10) Log("viewfix: %p view target was the controller, now pawn %p", pc, pw);
    }
}

// ---------------------------------------------------------------- possessfix (B1 experiment, ini possessfix=1)
// In some chapters the spawn helper leaves a guest in GameState 2: TnGame.TrySpawnPlayer spawns a pawn at the start spot
// every tick but never possesses it. Wire one of those pawns to the guest by hand: copy the pattern of the host's own
// pawn (every pawn field that points at the host controller, i.e. Controller/Owner) and set PC.Pawn (+0x1d0, +0x374).
static int g_pawnCtlOffs[8]; static int g_nPawnCtlOffs = -1;
static TArr* g_playersArr = nullptr;
static void TickPossessFix(const TickObjs& t) {
    if (!g_possessFix || t.ngame < 1) return;
    if (g_nPawnCtlOffs < 0) {
        for (int a = 0; a < t.npc && g_nPawnCtlOffs < 0; a++) {
            BYTE* pw = PawnOf(t.pc[a]);
            if (!pw || !IsLocalPC(t.pc[a]) || !Rd(pw, 0x800)) continue;
            int n = 0; char line[300]; size_t k = _snprintf_s(line, _TRUNCATE, "possessfix: host pawn fields -> host PC:");
            for (int off = 0x60; off < 0x800 && n < 8; off += 4) if (*(BYTE**)(pw + off) == t.pc[a]) { g_pawnCtlOffs[n++] = off; k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x", off); }
            g_nPawnCtlOffs = n; Log("%s", line);
        }
        if (g_nPawnCtlOffs <= 0) { g_nPawnCtlOffs = -1; return; }
    }
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a];
        if (IsLocalPC(pc) || PawnOf(pc) || g_spawnState[a] != 2) continue;
        BYTE* best = nullptr;
        for (int i = 0; i < t.npawn; i++) {
            bool owned = false; for (int b = 0; b < t.npc; b++) if (PawnOf(t.pc[b]) == t.pawn[i]) owned = true;
            if (owned) continue;
            if (*(BYTE**)(t.pawn[i] + g_pawnCtlOffs[0])) continue;   // already has a controller
            best = t.pawn[i];   // the newest spawn is last in GObjects order
        }
        if (!best) continue;
        BYTE* helper=SpawnHelperFor(StoryGame(t,spawnWorld),t);
        TArr* arr=PlayersArrayAt(helper,g_shPlayersOff,t);
        BYTE* entry=nullptr;
        if(arr) for(int i=0;i<arr->Num;i++) {
            BYTE* e=(BYTE*)arr->Data+i*8;
            if(*(BYTE**)e==pc && e[4]==2) {entry=e;break;}
        }
        if(!entry) continue;
        for (int k = 0; k < g_nPawnCtlOffs; k++) *(BYTE**)(best + g_pawnCtlOffs[k]) = pc;
        *(BYTE**)(pc + 0x1d0) = best; *(BYTE**)(pc + 0x374) = best;
        // stop the spawn helper from spawning more pawns: GameState 3
        entry[4]=3;
        Log("possessfix: guest PC %p <- pawn %p (%d fields)", pc, best, g_nPawnCtlOffs);
    }
}

// ---------------------------------------------------------------- pefind (ini pefind=1): locate ProcessEvent
// A script UFunction keeps its native entry (Func, normally UObject::ProcessInternal for script code) at a fixed
// offset. Find that offset (the code pointer most Function objects share), then point Func of every "PlayerTick" at a
// thunk that logs the return addresses once and jumps on. PlayerTick is called by the engine through ProcessEvent,
// so the first return address lands inside ProcessEvent.
static int g_funcOff = -1; static BYTE* g_funcOrig = nullptr; static volatile LONG g_peLogged = 0;
extern "C" void __cdecl PeLogStack(DWORD* sp) {
    if (InterlockedIncrement(&g_peLogged) > 3) return;
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    char line[1200]; size_t k = _snprintf_s(line, _TRUNCATE, "pefind: PlayerTick called, return addresses (ghidra VA):");
    int n = 0;
    for (int i = 0; i < 400 && n < 16; i++) {
        BYTE* v = (BYTE*)sp[i];
        if (v < base + 0x1000 || v >= base + 0x1000 + 0xf5fc71 || !Rd(v - 6, 6)) continue;
        bool call = (v[-5] == 0xE8) || (v[-2] == 0xFF && (v[-1] & 0x38) == 0x10) || (v[-3] == 0xFF && (v[-2] & 0x38) == 0x10) || (v[-6] == 0xFF && (v[-5] & 0x38) == 0x10);
        if (!call) continue;
        k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " [%d]%lx", i, (unsigned long)(0x400000 + (v - base)));
        n++;
    }
    Log("%s", line);
}
static BYTE* g_peThunk = nullptr;
static void TickPeFind(TArr* go) {
    static bool done = false;
    if (!g_peFind || done || !g_functionClassId) { if (g_peFind && !g_functionClassId) g_functionClassId = ClassIdByName("Function"); return; }
    BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
    BYTE* textLo = base + 0x1000; BYTE* textHi = base + 0x1000 + 0xf5fc71;
    // 1. Func offset: per offset, the most common code pointer over Function objects
    static int counts[96]; static BYTE* vals[96]; int sampled = 0;
    for (int i = 0; i < go->Num && sampled < 3000; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != g_functionClassId) continue;
        sampled++;
        for (int j = 0; j < 96; j++) { BYTE* v = *(BYTE**)(o + 0x20 + j * 4); if (v < textLo || v >= textHi) continue; if (!vals[j]) vals[j] = v; if (v == vals[j]) counts[j]++; }
    }
    int bj = -1; for (int j = 0; j < 96; j++) if (counts[j] > 0 && (bj < 0 || counts[j] > counts[bj])) bj = j;
    done = true;
    { char line[900]; size_t k = _snprintf_s(line, _TRUNCATE, "pefind: code pointers by offset (count/%d):", sampled);
      for (int j = 0; j < 96; j++) if (counts[j] > sampled / 20) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x:%d(%lx)", 0x20 + j * 4, counts[j], (unsigned long)(0x400000 + (vals[j] - base)));
      Log("%s", line); }
    if (bj < 0 || counts[bj] < sampled / 5) { Log("pefind: no shared Func pointer found (%d functions)", sampled); return; }
    g_funcOff = 0x20 + bj * 4; g_funcOrig = vals[bj];
    Log("pefind: Func at UFunction+0x%x, shared value ghidra %lx (%d of %d functions)", g_funcOff, (unsigned long)(0x400000 + (g_funcOrig - base)), counts[bj], sampled);
    // 2. thunk: pushad; push esp+32 (caller frame); call PeLogStack; add esp,4; popad; jmp orig
    g_peThunk = (BYTE*)VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    BYTE* w = g_peThunk;
    *w++ = 0x60;                                   // pushad
    *w++ = 0x8D; *w++ = 0x44; *w++ = 0x24; *w++ = 0x20;   // lea eax,[esp+20h]
    *w++ = 0x50;                                   // push eax
    *w++ = 0xB8; *(void**)w = (void*)&PeLogStack; w += 4;  // mov eax, PeLogStack
    *w++ = 0xFF; *w++ = 0xD0;                       // call eax
    *w++ = 0x83; *w++ = 0xC4; *w++ = 0x04;          // add esp,4
    *w++ = 0x61;                                   // popad
    *w++ = 0xB8; *(void**)w = g_funcOrig; w += 4;  // mov eax, orig
    *w++ = 0xFF; *w++ = 0xE0;                       // jmp eax
    int idx = FindNameIndex("PlayerTick"), patched = 0;
    for (int i = 0; i < go->Num && idx >= 0; i++) {
        BYTE* o = (BYTE*)go->Data[i];
        if (!o || (*(unsigned*)(o + 0x14) & 0x1fff) != g_functionClassId || NameIdxOf(o) != idx) continue;
        if (*(BYTE**)(o + g_funcOff) == g_funcOrig) { *(BYTE**)(o + g_funcOff) = g_peThunk; patched++; }
    }
    Log("pefind: PlayerTick functions patched: %d", patched);
}

// ---------------------------------------------------------------- spawntrace (ini spawntrace=1, B1 diagnosis)
// Once a guest is stuck in spawn state 2, put a hardware breakpoint (DR0, game thread) on the object allocator
// (ghidra 0x759d80, StaticAllocateObject); the VEH logs the call stack of every allocation of the player pawn class.
struct HwbpArgs { DWORD tid; BYTE* addr; int slot; };
static DWORD WINAPI SetHwbpThread(LPVOID p) {
    HwbpArgs* a = (HwbpArgs*)p;
    HANDLE th = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_SET_CONTEXT, FALSE, a->tid);
    if (!th) return 1;
    SuspendThread(th);
    CONTEXT c = {}; c.ContextFlags = CONTEXT_DEBUG_REGISTERS;
    GetThreadContext(th, &c);
    if (a->slot == 0) { c.Dr0 = (DWORD)(UINT_PTR)a->addr; c.Dr7 = (c.Dr7 & ~0x000F0003u) | 0x1; }   // L0, execute
    else if (a->slot == 1) { c.Dr1 = (DWORD)(UINT_PTR)a->addr; c.Dr7 = (c.Dr7 & ~0x00F0000Cu) | 0x4; }   // L1, execute
    else { c.Dr2 = (DWORD)(UINT_PTR)a->addr; c.Dr7 = (c.Dr7 & ~0x0F000030u) | 0x10; }                    // L2, execute
    BOOL ok = SetThreadContext(th, &c);
    ResumeThread(th); CloseHandle(th);
    Log("hwbp: DR%d=%p on thread %lu -> %d", a->slot, a->addr, a->tid, ok);
    return 0;
}
static void TickSpawnTrace(const TickObjs& t) {
    static bool armed = false;
    if (!g_spawnTrace || armed || t.npawn < 1) return;
    bool stuck = false; for (int a = 0; a < t.npc; a++) if (g_spawnState[a] == 2) stuck = true;
    if (!stuck) return;
    armed = true;
    g_hwbpClass = g_classObjById[*(unsigned*)(t.pawn[0] + 0x14) & 0x1fff];
    g_hwbpAddr = (BYTE*)GetModuleHandleW(nullptr) + (0x759d80 - 0x400000);
    char cn[80] = ""; if (g_hwbpClass) ObjNameStr(g_hwbpClass, cn, sizeof(cn));
    Log("spawntrace: armed for class %p (%s)", g_hwbpClass, cn);
    static HwbpArgs args; args.tid = GetCurrentThreadId(); args.addr = g_hwbpAddr; args.slot = 0;
    HANDLE h = CreateThread(nullptr, 0, SetHwbpThread, &args, 0, nullptr);
    if (h) CloseHandle(h);   // it suspends this (game) thread briefly once we return to the message loop
}

static void StateName(BYTE* o, char* out, size_t n);
// ---------------------------------------------------------------- statefix (B1 experiment, ini statefix=1)
// In chapters where the guest never gets a pawn its controller sits in script state Dead on the host, and RestartPlayer's
// Possess does nothing there. Switch it to the host controller's state node (normally PlayerWalking).
static void TickStateFix(const TickObjs& t) {
    {   // one-time: where RestartPlayer's virtual calls go for a remote controller (vtable of the +0x10 subobject)
        static bool logged = false;
        for (int a = 0; a < t.npc && !logged; a++) {
            if (IsLocalPC(t.pc[a])) continue;
            BYTE* base = (BYTE*)GetModuleHandleW(nullptr);
            BYTE** vt = *(BYTE***)(t.pc[a] + 0x10); BYTE** gvt = t.ngame ? *(BYTE***)t.game[0] : nullptr;
            if (!Rd(vt, 0x400)) continue;
            logged = true;
            Log("vtdiag: PC+0x10 vtable ghidra %lx: +0x210 %lx +0x278 (Possess) %lx +0x320 %lx; Game vtable %lx: +0x2b4 %lx +0x2c0 %lx +0x2f8 %lx",
                (unsigned long)(0x400000 + ((BYTE*)vt - base)), (unsigned long)(0x400000 + (vt[0x210 / 4] - base)), (unsigned long)(0x400000 + (vt[0x278 / 4] - base)), (unsigned long)(0x400000 + (vt[0x320 / 4] - base)),
                gvt ? (unsigned long)(0x400000 + ((BYTE*)gvt - base)) : 0, gvt ? (unsigned long)(0x400000 + (gvt[0x2b4 / 4] - base)) : 0, gvt ? (unsigned long)(0x400000 + (gvt[0x2c0 / 4] - base)) : 0, gvt ? (unsigned long)(0x400000 + (gvt[0x2f8 / 4] - base)) : 0);
        }
    }
    if (!g_stateFix || g_stateFrameOff < 0) return;
    BYTE* hostNode = nullptr;
    for (int a = 0; a < t.npc; a++) if (IsLocalPC(t.pc[a])) { BYTE* f = *(BYTE**)(t.pc[a] + g_stateFrameOff); if ((UINT_PTR)f > 0x10000) hostNode = *(BYTE**)(f + g_stateNodeIdx * 4); }
    if (!IsObjFast(hostNode)) return;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a];
        if (IsLocalPC(pc) || PawnOf(pc) || g_spawnState[a] != 2) continue;
        char st[64]; StateName(pc, st, sizeof(st));
        if (strcmp(st, "Dead") != 0) continue;
        BYTE* f = *(BYTE**)(pc + g_stateFrameOff);
        *(BYTE**)(f + g_stateNodeIdx * 4) = hostNode;
        char hn[64]; ObjNameStr(hostNode, hn, sizeof(hn));
        static volatile LONG n = 0; if (InterlockedIncrement(&n) <= 10) Log("statefix: guest PC %p state Dead -> %s", pc, hn);
    }
}

// ---------------------------------------------------------------- specfix (B1, ini specfix, default on)
// Controller::Possess (ghidra 0xb279d0) only possesses when bit 1 of PlayerReplicationInfo+0x210 is clear
// (UE3: PlayerReplicationInfo.bOnlySpectator). In the chapters where the guest never gets a pawn that bit is set on the
// guest's PRI, so RestartPlayer spawns a pawn every tick and Possess skips it. Clear the bit for a guest stuck in
// spawn state 2.
static void TickSpecFix(const TickObjs& t) {
    if (!g_specFix) return;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a];
        if (IsLocalPC(pc) || PawnOf(pc) || g_spawnState[a] != 2) continue;
        BYTE* pri = *(BYTE**)(pc + 0x1d4);
        if (!IsObjFast(pri)) continue;
        DWORD* f = (DWORD*)(pri + 0x210);
        if (!(*f & 2)) continue;
        Log("specfix: guest PC %p PRI %p flags %08lx -> %08lx (spectator bit cleared)", pc, pri, *f, *f & ~2u);
        *f &= ~2u;
    }
}

// ---------------------------------------------------------------- startfix (B1, ini startfix, default on)
// RestartPlayer stores SpawnDefaultPawnFor's result in PC.Pawn. For a guest stuck in spawn state 2 the spawn itself
// fails (the actor is created and destroyed again, those are the "orphan" pawns): the start spot is the one the host
// stands on, so the new pawn collides. While a guest is stuck, move its StartSpot (PC+0x220) around the original
// place (8 directions, 300 uu, one per tick); put it back once the guest has a pawn.
static BYTE* g_sfSpot = nullptr; static float g_sfOrig[3], g_sfOrig2[3]; static int g_sfStep = 0;
static void SfSet(BYTE* spot, const float* a, const float* b) { memcpy(LocOf(spot), a, 12); memcpy(spot + 0x134, b, 12); }
static void TickStartFix(const TickObjs& t) {
    if (!g_startFix) return;
    BYTE* stuckPc = nullptr;
    for (int a = 0; a < t.npc; a++) if (!IsLocalPC(t.pc[a]) && !PawnOf(t.pc[a]) && g_spawnState[a] == 2) stuckPc = t.pc[a];
    if (!stuckPc) {
        if (g_sfSpot) {   // done (or the guest left): restore
            if (IsObjFast(g_sfSpot)) SfSet(g_sfSpot, g_sfOrig, g_sfOrig2);
            Log("startfix: start spot %p restored after %d tries", g_sfSpot, g_sfStep);
            g_sfSpot = nullptr; g_sfStep = 0;
        }
        return;
    }
    BYTE* spot = *(BYTE**)(stuckPc + 0x220);
    if (!IsObjFast(spot)) return;
    if (spot != g_sfSpot) {
        if (g_sfSpot && IsObjFast(g_sfSpot)) SfSet(g_sfSpot, g_sfOrig, g_sfOrig2);
        g_sfSpot = spot; memcpy(g_sfOrig, LocOf(spot), 12); memcpy(g_sfOrig2, spot + 0x134, 12); g_sfStep = 0;
        char sn[96]; ObjLabel(spot, sn, sizeof(sn));
        Log("startfix: guest stuck in spawn state 2, moving its start spot %s (%.0f,%.0f,%.0f)", sn, g_sfOrig[0], g_sfOrig[1], g_sfOrig[2]);
    }
    static const float dx[8] = {1, 0, -1, 0, 0.7f, -0.7f, 0.7f, -0.7f}, dy[8] = {0, 1, 0, -1, 0.7f, 0.7f, -0.7f, -0.7f};
    int k = g_sfStep % 8; float r = 500.0f * (1 + (g_sfStep / 8) % 3);
    float n[3] = {g_sfOrig[0] + dx[k] * r, g_sfOrig[1] + dy[k] * r, g_sfOrig[2] + 40.0f};
    float n2[3] = {g_sfOrig2[0] + dx[k] * r, g_sfOrig2[1] + dy[k] * r, g_sfOrig2[2] + 40.0f};
    SfSet(spot, n, n2);
    g_sfStep++;
}

// ---------------------------------------------------------------- spawnshift (B1, ini spawnshift, default on)
// The guest's pawn is spawned right next to the host (both use the host's start) and the spawn fails on collision every
// tick. DR1 sits on the SpawnActor wrapper; the VEH moves the Location of player-pawn spawns while a guest is stuck.
static void TickSpawnShift(const TickObjs& t) {
    if (!g_spawnShiftFlag || t.ngame < 1) return;
    bool stuck = false;
    // any player, also the host: after a checkpoint restart the host's own spawn collides with the guest (2026-10-20)
    for (int a = 0; a < t.npc; a++) if (!PawnOf(t.pc[a]) && g_spawnState[a] == 2) stuck = true;
    g_ssActive = stuck;
    static bool armed = false;
    if (!stuck || armed || t.npawn < 1) return;
    armed = true;
    g_ssClass = g_classObjById[*(unsigned*)(t.pawn[0] + 0x14) & 0x1fff];
    g_ssAddr = (BYTE*)GetModuleHandleW(nullptr) + (0x54a8f0 - 0x400000);
    Log("spawnshift: guest stuck in spawn state 2, watching player pawn spawns (class %p)", g_ssClass);
    static HwbpArgs args; args.tid = GetCurrentThreadId(); args.addr = g_ssAddr; args.slot = 1;
    HANDLE h = CreateThread(nullptr, 0, SetHwbpThread, &args, 0, nullptr);
    if (h) CloseHandle(h);
}

// ---------------------------------------------------------------- coopdeath (B11, ini coopdeath, default on)
// Single-player logic: a dead player ends the mission (the game object goes to state 'CampaignGameOver' through the
// thunk ghidra 0x7eb060 and every screen shows MISSION FAILED). DR2 sits on that thunk; while another player is alive
// the VEH returns from it without the state change, and the tick puts the dead player back into the spawn helper
// (GameState 0) so the game spawns a new pawn for it (spawnshift places a guest next to the others).
// TnPawn script variables (offsets from the UProperty objects: Offset = word +0x30 >> 20; checked against Pawn 0x1d0,
// PlayerReplicationInfo 0x1d4, Location 0xe4): +0x5d0 bit 0x80000 _IsDowned, bit 0x20000 _DrainHealthWhenDown,
// +0x84c float DownedHealth (default 400), +0x850 float DownedHealthDrainRate (default 40: 10 s to bleed out).
static bool PawnDowned(BYTE* p) { return p && (*(unsigned*)(p + 0x5d0) & 0x80000) != 0; }
// dead = no pawn, a dying pawn or the controller in state Dead (a downed pawn is not dead: it can be revived)
static bool PawnDead(BYTE* pc) {
    BYTE* p = PawnOf(pc);
    if (!p) return true;
    char s[64]; StateName(p, s, sizeof(s)); if (!strcmp(s, "Dying")) return true;
    StateName(pc, s, sizeof(s)); return !strcmp(s, "Dead");
}
static bool PawnAlive(BYTE* pc) {
    BYTE* p = PawnOf(pc);
    if (!p || PawnDowned(p)) return false;
    char s[64]; StateName(p, s, sizeof(s)); if (!strcmp(s, "Dying")) return false;
    StateName(pc, s, sizeof(s)); if (!strcmp(s, "Dead")) return false;
    return true;
}
// Called by the VEH on the game thread when the game wants the game-over state. true = skip it.
// story chapters only (L01..L09): Escalation keeps its own rules (team lives, bleeding out)
static bool StoryMapNow(const TickObjs& t) { char m[96]; MapName(t, m, sizeof(m)); return m[0] == 'L' && m[1] >= '0' && m[1] <= '9'; }
// Host: a scripted moment runs (owner 2026-10-20: both players lie in the chapter 1 intro, that must not end the
// mission): the host is in cinematic mode or matinee control (AnimControl), or the script downed/revived a player
// (TnSeqAct_DownRevive) less than 30 s ago. Then "everybody down" never ends the mission.
static bool ScriptedMomentNow(const TickObjs& t) {
    if (t.ngame < 1) return false;
    if (g_scriptDownAt && GetTickCount() - g_scriptDownAt < 30000) return true;
    for (int a = 0; a < t.npc; a++) {
        BYTE* pc = t.pc[a]; if (!IsObjFast(pc) || !IsLocalPC(pc)) continue;
        if (*(unsigned*)(pc + 0x360) & 0x20000) return true;
        char st[48]; StateName(pc, st, sizeof(st)); if (!strcmp(st, "AnimControl")) return true;
    }
    return false;
}
struct RespawnWatch {
    StoryObject pc,pawn;
    DWORD since;
    bool seen;
};
static RespawnWatch respawnWatch[16];
static StoryObject activeDeathWorld,deathWorld,deathOwner;
struct DeathVictim {StoryObject pc,pawn;};
static DeathVictim deathVictims[16];
static bool deathOwnerIsPlayer;
static BYTE* deathRequester;
static int deathCount;
static bool g_allDown;
static DWORD confirmAt,allDownSince;
static void ClearDeathTimers() {
    deathWorld=deathOwner={};
    deathRequester=g_cdSkippedObj=nullptr;
    deathCount=0; g_allDown=false;
    confirmAt=allDownSince=g_gameOverAt=g_cdSkippedAt=0;
    memset(respawnWatch,0,sizeof(respawnWatch));
}
static void DeathScope(const TickObjs& t,bool coop) {
    BYTE* active=coop && t.npc>=2 ? StoryGame(t,activeDeathWorld) : nullptr;
    if(active && activeDeathWorld.matches(active)) return;
    if(active || activeDeathWorld.object || deathRequester) ClearDeathTimers();
    activeDeathWorld=active?StoryObject::capture(active):StoryObject{};
}
static bool DeathRequestCurrent(const TickObjs& t) {
    return g_coopDeath && t.npc>=2 && IsObjFast(deathRequester) &&
        deathOwner.matches(deathRequester) && (!deathOwnerIsPlayer || InList(deathRequester,t.pc,t.npc)) &&
        deathWorld.matches(StoryGame(t,deathWorld));
}
static bool CoopDeathSkip(BYTE* obj) {
    // The existing game-over callback can outlive a session or a controller.
    if (!g_coopDeath || !StoryMapNow(g_to) || !StoryCoopRunning() || StoryLoadBlocked() ||
        !IsObjFast(obj) || (g_to.ngame && g_to.npc<2)) return false;
    BYTE* game=StoryGame(g_to,activeDeathWorld);
    if(g_to.ngame && !game) return false;
    int alive = 0, down = 0, n = g_to.npc;
    char line[600]; size_t k = 0;
    char on[96] = ""; ObjLabel(obj, on, sizeof(on));
    k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, "coopdeath: game over requested on %s;", on);
    for (int a = 0; a < n && a < 16; a++) {
        BYTE* pc = g_to.pc[a];
        if (!IsObjFast(pc)) continue;
        bool al = PawnAlive(pc);
        if (al) alive++;
        else {
            if(game) {
                BYTE* pawn=PawnOf(pc);
                deathVictims[down]={StoryObject::capture(pc),pawn?StoryObject::capture(pawn):StoryObject{}};
            }
            ++down;
        }
        if (a>=4) continue;  // bound detail even when travel leaves stale extra PCs
        char st[64]; StateName(pc, st, sizeof(st));
        k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " pc%d %s %s%s", a, IsLocalPC(pc) ? "local" : "remote", st, al ? " alive" : " down");
    }
    // only a death ends the mission here: with everybody alive it is a scripted failure (objective lost) and stays
    bool skip = g_coopDeath && n >= 2 && alive >= 1 && down >= 1;
    bool scripted = g_coopDeath && n >= 2 && ScriptedMomentNow(g_to);
    if (scripted) { skip = true; k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " (scripted moment)"); }
    if (g_to.ngame == 0 && n >= 1) {   // client: its own UI decides on its own pawn's death; the other players' pawns
        BYTE* own = nullptr;           // are the unpossessed player pawns it sees
        for (int a = 0; a < n; a++) if (IsObjFast(g_to.pc[a]) && IsLocalPC(g_to.pc[a])) own = PawnOf(g_to.pc[a]);
        int others = 0;
        for (int i = 0; i < g_to.npawn; i++) {
            BYTE* p = g_to.pawn[i];
            if (p == own || !IsObjFast(p)) continue;
            char ps[64]; StateName(p, ps, sizeof(ps));
            if (strcmp(ps, "Dying") != 0) others++;
        }
        k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " client: other live player pawns %d", others);
        skip = g_coopDeath && others >= 1 && down >= 1;
    }
    if(game) {
        deathWorld=StoryObject::capture(game);
        deathOwner=StoryObject::capture(obj);
        deathOwnerIsPlayer=InList(obj,g_to.pc,g_to.npc);
        deathRequester=obj; deathCount=down;
        g_cdSkippedObj=nullptr;confirmAt=g_gameOverAt=0;
        if(skip && down) {g_cdSkippedObj=obj;g_cdSkippedAt=GetTickCount();}
        else if(!skip && down) g_gameOverAt=GetTickCount();
    }
    if (skip) InterlockedIncrement(&g_cdSkipped);
    Log("%s -> %s", line, skip ? "SKIPPED (a player is alive)" : "allowed");
    return skip;
}
static bool GotoStateNamed(BYTE* obj, const char* state);   // sync.inc
static void TickCoopDeath(const TickObjs& t) {
    if (!StoryMapNow(t) || StoryLoadBlocked()) {ClearDeathTimers();return;}
    // a really dead player (fall, KillZ) cannot be spawned again in the story (the campaign RestartPlayer is empty):
    // when still dead 15 s after the skipped game over, let the game over through (same object, same state) -> the
    // MISSION FAILED menu -> autorestart presses Enter -> both restart at the last checkpoint (like single player)
    if (g_cdSkippedObj) {
        // Reviving or losing the original victim ends that observation.
        // A later death must get its own full rescue window.
        bool anyDead=false;
        if(g_cdSkippedObj!=deathRequester || !DeathRequestCurrent(t)) deathCount=0;
        for(int i=0;i<deathCount;) {
            const auto& victim=deathVictims[i];
            BYTE* pc=victim.pc.object;
            bool current=InList(pc,t.pc,t.npc) && IsObjFast(pc) && victim.pc.matches(pc);
            BYTE* pawn=current?PawnOf(pc):nullptr;
            if(!current || (pawn && !victim.pawn.matches(pawn)) || PawnAlive(pc)) {
                deathVictims[i]=deathVictims[--deathCount]; continue;
            }
            if(PawnDead(pc)) anyDead=true;
            ++i;
        }
        if(!deathCount) g_cdSkippedObj=nullptr;
        else if(GetTickCount()-g_cdSkippedAt>15000) {
            BYTE* o=g_cdSkippedObj;g_cdSkippedObj=nullptr;
            if(!anyDead || ScriptedMomentNow(t)) return;
            bool ok = GotoStateNamed(o, "CampaignGameOver");
            if(ok && DeathRequestCurrent(t)) g_gameOverAt=GetTickCount();
            if(!IsObjFast(o)) return;
            char on[96]; ObjLabel(o, on, sizeof(on)); Log("coopdeath: a player is still dead after 15 s -> game over on %s (%s), checkpoint restart follows", on, ok ? "ok" : "failed");
        }
    }
    if (!g_coopDeath || t.npc < 1 || (t.ngame >= 1 && t.npc < 2)) return;
    static bool armed = false;
    if (!armed) {
        armed = true;
        g_cdAddr = (BYTE*)GetModuleHandleW(nullptr) + (0x7eb060 - 0x400000);
        static HwbpArgs args; args.tid = GetCurrentThreadId(); args.addr = g_cdAddr; args.slot = 2;
        HANDLE h = CreateThread(nullptr, 0, SetHwbpThread, &args, 0, nullptr);
        if (h) CloseHandle(h);
        Log("coopdeath: watching the game-over thunk (%s)", t.ngame ? "host" : "client");
    }
    if (t.ngame < 1) return;   // respawning is the host's job
    // respawn: a controller without a pawn whose spawn helper entry still says "in game" (3) for 4 s goes back to 0
    DWORD now = GetTickCount();
    BYTE* game=StoryGame(t,activeDeathWorld);
    TArr* arr=PlayersArrayAt(SpawnHelperFor(game,t),g_shPlayersOff,t);
    if(!arr) {memset(respawnWatch,0,sizeof(respawnWatch));return;}
    bool anyAlive=false;
    for(int a=0;a<t.npc;++a) if(IsObjFast(t.pc[a]) && PawnAlive(t.pc[a])) {anyAlive=true;break;}
    for(auto& watch:respawnWatch) watch.seen=false;
    for (int i = 0; i < arr->Num; i++) {
        BYTE* e = (BYTE*)arr->Data + i * 8; BYTE* pc = *(BYTE**)e;
        if(!anyAlive || e[4]!=3 || !IsObjFast(pc) || !PawnDead(pc)) continue;
        RespawnWatch* slot=nullptr;
        for(auto& watch:respawnWatch) {
            if(watch.pc.object==pc) {slot=&watch;break;}
            if(!slot && !watch.pc.object) slot=&watch;
        }
        if(!slot) continue;
        BYTE* pawn=PawnOf(pc);
        if(!slot->pc.matches(pc) || (pawn?!slot->pawn.matches(pawn):slot->pawn.object!=nullptr)) {
            *slot={StoryObject::capture(pc),pawn?StoryObject::capture(pawn):StoryObject{},now,true};
            continue;
        }
        slot->seen=true;
        if(now-slot->since<4000) continue;
        char pn[96]; ObjLabel(pc, pn, sizeof(pn));
        char st[64]; StateName(pc, st, sizeof(st));
        BYTE* raw = *(BYTE**)(pc + 0x1d0);
        char rn[96] = "-"; if (IsObjFast(raw)) ObjLabel(raw, rn, sizeof(rn));
        Log("coopdeath: %s (%s, state %s, Pawn field %p %s) dead for 4 s -> Pawn field cleared, spawn helper state 0 (respawn)",
            pn, IsLocalPC(pc) ? "local" : "remote", st, raw, rn);
        // native RestartPlayer only spawns when Controller.Pawn (+0x1d0) is null; a dead pawn can stay referenced there
        *(BYTE**)(pc + 0x1d0) = nullptr;
        e[4] = 0; *slot={};
        if (!g_rpAddr) {   // diagnosis: is native RestartPlayer reached for the respawn? (DR0, logged by the VEH)
            g_rpAddr = (BYTE*)GetModuleHandleW(nullptr) + (0x8a35b0 - 0x400000);   // TrySpawnPlayer (calls RestartPlayer)
            static HwbpArgs ra; ra.tid = GetCurrentThreadId(); ra.addr = g_rpAddr; ra.slot = 0;
            HANDLE h = CreateThread(nullptr, 0, SetHwbpThread, &ra, 0, nullptr);
            if (h) CloseHandle(h);
        }
        InterlockedIncrement(&g_cdRespawns);
    }
    for(auto& watch:respawnWatch) if(watch.pc.object && !watch.seen) watch={};
}

// ---------------------------------------------------------------- downed (B11, ini downedsec, default 0 = forever)
// A downed player stays down until a teammate revives it: DownedHealth (how far below zero the health may go before
// death) is raised to 1e9, so neither the bleed-out drain nor enemy fire kills it; self-destruct (2.1e9 damage) still
// does. downedsec > 0 sets the drain so that bleeding out takes that many seconds. Revive heals by -Health +
// RevivalHealth, so a deep negative health does not matter. Restore only
// values we still own when a pawn leaves the authoritative co-op roster.
struct BleedOverride {
    StoryObject pawn;
    float original[2],applied[2];
    DWORD missingSince;
    bool seen;
};
static bool bleedCleanupPending;
static void TickDowned(const TickObjs& t,bool enabled=true) {
    static BleedOverride saved[16];
    static DeathVictim party[16];
    static int partySize;
    bool active=enabled && t.ngame && t.npc>=2 && g_coopDeath && StoryMapNow(t);
    BYTE* pawns[16]={};
    int up=0,downed=0,locals=0;
    for(int i=0;active && i<t.npc;++i) {
        BYTE* pc=t.pc[i];
        if(!IsObjFast(pc) || InList(pc,t.pc,i)) {active=false;break;}
        BYTE* p=pawns[i]=PawnOf(pc);
        if(p && InList(p,pawns,i)) {active=false;break;}
        if(IsLocalPC(pc)) ++locals;
        if(PawnAlive(pc)) ++up;
        else if(PawnDowned(p)) ++downed;
    }
    active=active && locals==1;
    if(!active || up || !downed || ScriptedMomentNow(t)) {
        allDownSince=0;g_allDown=false;partySize=0;
    } else {
        // The entire current party must have shared the same five seconds.
        // A table reorder is harmless. A new teammate or pawn gets a fresh window.
        bool same=allDownSince && partySize==t.npc;
        for(int i=0;same && i<t.npc;++i) {
            BYTE* pc=t.pc[i];BYTE* pawn=pawns[i];
            same=false;
            for(int j=0;j<partySize;++j) if(party[j].pc.matches(pc)) {
                same=pawn ? party[j].pawn.matches(pawn) : (!party[j].pawn.object || g_allDown);
                break;
            }
        }
        if(!same) {
            partySize=t.npc;
            for(int i=0;i<partySize;++i) {
                BYTE* pawn=pawns[i];
                party[i]={StoryObject::capture(t.pc[i]),pawn?StoryObject::capture(pawn):StoryObject{}};
            }
            allDownSince=GetTickCount();g_allDown=false;
        } else if(!g_allDown && GetTickCount()-allDownSince>5000) {
            g_allDown=true;
            Log("downed: every player is down -> bleeding out (mission failed, restart from checkpoint)");
        }
    }
    const float big=1.0e9f,rate=g_downedSec>0 ? big/(float)g_downedSec : 0.0f;
    for(auto& record:saved) record.seen=false;
    for(int i=0;active && i<t.npc;++i) {
        BYTE* p=pawns[i];
        if(!p || !Rd(p+0x84c,8)) continue;
        BleedOverride* owner=nullptr;
        for(auto& record:saved) {
            if(record.pawn.matches(p)) {owner=&record;break;}
            if(!owner && !record.pawn.object) owner=&record;
        }
        if(!owner) continue;
        float* fields=(float*)(p+0x84c);
        if(!owner->pawn.object) {
            if(!(fields[0]>=1.0f && fields[0]<=100000.0f &&
                 fields[1]>=0.0f && fields[1]<=100000.0f)) continue;
            owner->pawn=StoryObject::capture(p);
            for(int j=0;j<2;++j) owner->original[j]=owner->applied[j]=fields[j];
            static volatile LONG n=0;
            if(InterlockedIncrement(&n)<=8) {
                char pn[96];ObjLabel(p,pn,sizeof(pn));
                Log("downed: %s DownedHealth %.0f -> %.0f, drain %.1f -> %.1f/s",pn,fields[0],big,fields[1],rate);
            }
        }
        owner->seen=true;owner->missingSince=0;
        // A script may take control of these fields during a cutscene.
        // Leave script changes intact, including on subsequent cleanup.
        if(fields[0]!=owner->applied[0] || fields[1]!=owner->applied[1]) continue;
        bool bleed=g_allDown && PawnDowned(p);
        float health=bleed?400.0f:big,drain=bleed?400.0f:rate;
        if(fields[0]!=health) fields[0]=owner->applied[0]=health;
        if(fields[1]!=drain) fields[1]=owner->applied[1]=drain;
    }
    bleedCleanupPending=false;
    for(auto& record:saved) if(record.pawn.object && !record.seen) {
        BYTE* p=record.pawn.object;
        if(!IsObjFast(p) || !Rd(p+0x84c,8)) {
            if(StoryObject::deferCleanup(record.missingSince,GetTickCount())) {
                bleedCleanupPending=true;
                continue;
            }
        } else if(record.pawn.matches(p)) {
            float* fields=(float*)(p+0x84c);
            for(int j=0;j<2;++j) if(fields[j]==record.applied[j]) fields[j]=record.original[j];
        }
        record={};
    }
}

// ---------------------------------------------------------------- chardiag (one-time): host vs guest PRI around
// _SelectedCharacter (+0x34c) when a guest waits in spawn state 0 (no character chosen, chapter 8b)
static void TickCharDiag(const TickObjs& t) {
    static DWORD since = 0; static bool done = false;
    if (done || t.npc < 2) return;
    BYTE *host = nullptr, *guest = nullptr;
    for (int a = 0; a < t.npc; a++) { if (IsLocalPC(t.pc[a])) host = t.pc[a]; else if (g_spawnState[a] == 0) guest = t.pc[a]; }
    if (!host || !guest) { since = 0; return; }
    if (!since) { since = GetTickCount(); return; }
    if (GetTickCount() - since < 10000) return;
    done = true;
    BYTE* hp = *(BYTE**)(host + 0x1d4); BYTE* gp = *(BYTE**)(guest + 0x1d4);
    if (!Rd(hp, 0x400) || !Rd(gp, 0x400)) return;
    char line[2400]; size_t k = _snprintf_s(line, _TRUNCATE, "chardiag: PRI words host/guest that differ (0x300..0x3c0):");
    for (int off = 0x300; off < 0x3c0; off += 4) {
        DWORD h = *(DWORD*)(hp + off), g = *(DWORD*)(gp + off);
        if (h != g) k += _snprintf_s(line + k, sizeof(line) - k, _TRUNCATE, " +%x=%lx/%lx", off, h, g);
    }
    Log("%s", line);
}

// ---------------------------------------------------------------- slow part log (owner 2026-10-20: "wild lags on the host")
// Every timed part of the tick that takes more than 25 ms is logged (at most 200 lines per run).
static void TimedPart(const char* name, void (*fn)(const TickObjs&), const TickObjs& t) {
    LARGE_INTEGER f, a, b; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    fn(t);
    QueryPerformanceCounter(&b);
    double ms = (double)(b.QuadPart - a.QuadPart) * 1000.0 / (double)f.QuadPart;
    static volatile LONG n = 0; if (ms > 25.0 && InterlockedIncrement(&n) <= 200) Log("slow: %s took %.0f ms", name, ms);
}

// ---------------------------------------------------------------- the tick
static void TickSync(const TickObjs& t);   // sync.inc
static void TickWaitGuest(const TickObjs& t);  // sync.inc
static void ExitStoryScene(const TickObjs& t);
static void RetrySceneCleanup(const TickObjs& t);
static void TickGfxDiag(const TickObjs& t);
static void GameTick() {
    TArr* go = GObj();
    if (go->Num < 1000 || !go->Data) return;
    TickObjs t = {};
    TickCollect(go, t);
    g_to = t;
    ResolveGuestWorld(t);
    g_playerCount = t.npc;
    // Keep menu/relay state current, but never run campaign player or spawn
    // modifications in the front end, Multiplayer or Escalation.
    TimedPart("TickLobby", TickLobby, t);
    bool story=StoryMapNow(t);
    bool coop=story && StoryCoopRunning();
    DeathScope(t,coop);
    // Resolve the new load BEFORE any movement, input or scene correction.
    TickWaitGuest(t);
    static bool wasCoop=false;
    storyFlags.release(t,!coop);
    if (wasCoop && !coop) {TpLeave();TickDowned(t,false);ExitStoryScene(t);}
    else if(!coop) {
        if(bleedCleanupPending) TickDowned(t,false);
        RetrySceneCleanup(t);
    }
    wasCoop=coop;
    if(coop && !StoryRoleCurrent(t)) return;
    if (!coop) {
        if (story) {
            // Observation only. Never invoke gameplay or transport from this path.
            if(g_ptrace && t.ngame) TimedPart("TickSoloAudit",TickSoloAudit,t);
            TickGfxDiag(t);
            static DWORD lastSolo=0;
            DWORD now=GetTickCount();
            if (now-lastSolo>=3000) { lastSolo=now; WriteState(t); }
        }
        return;
    }
    // On the guest, accept a new checkpoint before applying pending effects
    // or touching a pawn. The host still sends its snapshot after observing
    // this frame's activity and changes to the HUD.
    if(!t.ngame) TimedPart("TickSync", TickSync, t);
    bool blocked=StoryLoadBlocked();
    TpSample(t);
    TickMaxPlayers(t);
    if (t.ngame > 0) {   // host only: on a client the old front-end controller lingers during travel, and sharing its
        TickCtrlShare(t); // objects into the new controller / reordering the list dropped the guest (2a, 2026-10-19)
        TickHostFirst(t);
        if(!blocked) {
            TimedPart("TickRescue", TickRescue, t);
            TimedPart("TickTpFollow", TickTpFollow, t);
            TimedPart("TickReconcile", TickReconcile, t);
            TimedPart("TickLeash", TickLeash, t);
        }
    }
    TickSpawnHelper(t);
    if(!blocked) TimedPart("TickViewFix", TickViewFix, t);
    TimedPart("TickMirror", TickMirror, t);
    TickTraceAll(t);   // timed per subsystem
    TimedPart("TickGfxSync", TickGfxSync, t);
    TimedPart("TickKMirror", TickKMirror, t);
    TickPossessFix(t);
    TickPeFind(go);
    TickSpawnTrace(t);
    TickStateFix(t);
    TickSpecFix(t);
    TickStartFix(t);
    TickSpawnShift(t);
    TickCoopDeath(t);
    TickDowned(t,!blocked);
    if(t.ngame) TimedPart("TickSync", TickSync, t);
    TickCharDiag(t);
    DWORD now = GetTickCount();
    static DWORD lastDiag = 0, lastStat = 0, lastPawns = 0, lastState = 0;
    if (g_ctrlDiag && t.npc >= 1 && now - lastDiag > 4000) { lastDiag = now; CtrlDiag(t.pc, t.npc, go); }
    if (t.npc >= 1 && now - lastStat > 3000) { lastStat = now; bool p = now - lastPawns > 15000; if (p) lastPawns = now; LogStat(t, p); }
    if (now - lastState > 1000) { lastState = now; WriteState(t); }
}

static void GameTickSafe() {
    LARGE_INTEGER f, a, b;
    QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    InterlockedIncrement(&g_tickCount);
    __try { GameTick(); }
    __except (EXCEPTION_EXECUTE_HANDLER) { static volatile LONG n = 0; if (InterlockedIncrement(&n) <= 5) Log("tick: exception %08lx", GetExceptionCode()); }
    QueryPerformanceCounter(&b);
    g_tickMsLast = (double)(b.QuadPart - a.QuadPart) * 1000.0 / (double)f.QuadPart;
    if (g_tickMsLast > g_tickMsMax) g_tickMsMax = g_tickMsLast;
}

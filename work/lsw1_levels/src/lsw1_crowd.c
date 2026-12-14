/* lsw1_crowd.c - the people of Dexter's Diner: the crowd of unlocked characters, Dexter and WA-7 at work (LSW1 0x24dda0
 * set-up, 0x24e468 per frame, 0x24e820 room change, 0x24dfd8 / 0x24e158 / 0x24e370 behind the script commands
 * SetTableLocator, SetCounterLocator, CallDexter). LSW2's Cantina (0x152064, 0x152410, 0x152678) is the same code with one
 * barman and no crowd, so every engine call here is the one it makes.
 *
 * What they do is in LSW1's own scripts (map_e\ai\party.scp, dexter.scp, waitress.scp): guests walk to a table or the
 * counter, wait for Dexter, are served, leave through the room's door; WA-7 goes round the tables.
 *
 * Models: LSW1 loads the crowd while you walk about, one random unlocked character after the other as long as 1 MB stays
 * free (0x2307c8 / 0x231eb8). LSW2 PSP has no such background loading (0x1000c0 is an empty shell), so the same list is
 * loaded with the level instead (lsw1_crowd_load, from the model hook in lsw1_d3.c), down to the same 1 MB. */
#include "bh_abi.h"
#include "lsw1_area.h"
#include "lsw1_save.h"
#include "lsw1_gen.h"
#include "chars_lsw1_gen.h"

#define NOINL __attribute__((noinline))
#define AREA_DINER 59
#define ID_DEXTER  240
#define ID_WA7     241
#define ROOMS      5
#define CHAR_SIZE  0xf68
#define CH_FLAGS(c)   (*(volatile u32 *)((c) + 0x20c))        /* bit 0 = in use (LSW1 +0x204) */
#define CH_PLAYER(c)  (*(volatile s8 *)((c) + 0x290))         /* -1 = AI (LSW1 +0x27c) */
#define CH_GROUP(c)   (*(volatile s8 *)((c) + 0x3c0))         /* LSW1 +0x32e */
#define CH_AI(c)      ((c) + 0x2b8)                           /* LSW1 +0x298 */
#define CH_LOC(c)     (*(u8 *volatile *)((c) + 0x3e4))        /* the script's locator: AI +0x12c (LSW1 +0x384) */
#define CH_ID(c)      (*(volatile s16 *)((c) + 0xf22))        /* LSW1 +0x1050 */
#define CH_ONGONE(c)  (*(volatile u32 *)((c) + 0xd90))        /* called when it dies / is removed (LSW1 +0xed0) */
#define LOC_POS(l)    ((const float *)((l) + 0x10))
#define LOC_YAW(l)    (*(volatile u32 *)((l) + 0x1c))
#define AI()          (*(u32 volatile *)(GAME_cur_area + 0x26c))

extern u8  *GAMEW_room(u32 ai, const char *name);             /* 0xd8658 trigger area */
extern u32  GAMEW_path(u32 ai, const char *name);             /* 0xd870c */
extern u8  *GAMEW_loc(u32 ai, const char *name);              /* 0xd85b4 */
extern int  GAMEW_set_path(u32 ai, u32 path);                 /* 0xd3e54 */
extern void GAMEW_path_join(u8 *ai_state, u32 graph);         /* 0xd5f18 */
extern void GAMEW_remove(u8 *chr);                            /* 0x13284c */
extern int  GAMEW_set_state(u8 *ai_state, const char *state); /* 0xcbc24 */
extern u32  GAMEW_rand(void);                                 /* 0x10fdd8, 16 bit */
extern char *GAMEW_stristr(const char *s, const char *sub);   /* 0x5230 */
extern int  GAMEW_stricmp(const char *a, const char *b);      /* 0x532c */
extern void GAMEW_gizmo_state(u8 *area, int set, int state, int z);                       /* 0x188c9c */
extern char GAMEW_in_room[], GAMEW_load_models[], GAMEW_place_fn[];                       /* 0x1ad4d8 / 0xe4698 / 0xd79e4 */
extern u8  *volatile GAMEW_p1;                                /* 0x25c0fc */
extern u8  *volatile GAMEW_players[8];                        /* 0x2498dc */
extern float *volatile GAMEW_player_pos[8];                   /* 0x381a40 */
extern u8  *volatile GAMEW_chars;                             /* 0x25c558 */
extern volatile s32 GAMEW_nchars;                             /* 0x25de9c */
extern u32 *volatile GAMEW_charsys;                           /* 0x25bec8: [1] model slots, [4] used, [7] s16 slot of each character */
extern volatile s32 GAMEW_models_add;                         /* 0x25becc */
extern volatile u32 GAME_pool_cur, GAME_pool_end;
u8  *l1_spawn_ai(u32 type, const float *pos, u32 yaw, const char *script, void *locinfo, int snap);
int  fr_on(void);

static const char *const room_name[ROOMS] = { "MAINROOM", "EPISODE_1", "EPISODE_2", "EPISODE_3", "OUTSIDE" };   /* 0x360f00 */
static const u8 room_cap[ROOMS] = { 4, 4, 4, 4, 9 };          /* 0x360f18 */
#define REFILL 5.0f                                           /* 0x360f2c */

static struct {
    u8 *room[ROOMS]; u32 path[ROOMS]; u8 *door[ROOMS][2];
    s32 cur, ntables, ncounters;
    float timer;
    u8 *dexter, *wa7, *served;                                /* DAT_00556fd4 / d8 / dc */
    u8 *m_area, *m_serving;                                   /* script messages, value at +0x28 */
    u8 *counter_a[4], *counter_b[4], *table[8];
    u8 on;
} W;

/* name + number(s) */
static const char *num(char *b, const char *s, int a, const char *mid, int c)
{
    char *p = b;
    while (*s) *p++ = *s++;
    if (a >= 0) *p++ = (char)('0' + a);
    if (mid) { while (*mid) *p++ = *mid++; *p++ = (char)('0' + c); }
    *p = 0; return b;
}
static NOINL void msg_set(u8 *m, int v) { if (m) *(volatile float *)(m + 0x28) = (float)v; }
static int msg_is0(u8 *m) { return !m || (*(volatile u32 *)(m + 0x28) << 1) == 0; }
static u8 *chr(int i) { u8 *c = GAMEW_chars + i * CHAR_SIZE; return CH_FLAGS(c) & 1 ? c : 0; }

/* ------------------------------------------------------------------------------------------------ models */
static int lower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int is_name(int id, const char *b)
{
    const char *a = (const char *)lsw1_chars_table[id].w[3];
    if (a && a[0] == 'L' && a[1] == '1') a += 2;              /* our copies of LSW2 names (gen_chars.py) */
    while (a && *a && lower(*a) == *b) { a++; b++; }
    return a && !*a && !*b;
}
extern u8 lsw1_chars_state[];                  /* +0xec s16 place in the character grid, -1 = none */
static int unlocked(int id) { return *(volatile s16 *)(lsw1_chars_state + id * 0x11c + 0xec) != -1 && (lsw1_char_unlocked(id) || lsw1_char_bought(id)); }
static int loaded(int id) { return ((volatile s16 *)GAMEW_charsys[7])[id] != -1; }
/* LSW1 0x24e468 keeps destroyer (1), Saucer (73), trainingremote (94), Dexter and WA-7 out of the crowd */
static int guest(int id)
{
    return id != LSW1_CHAR_UNUSED && unlocked(id) && !is_name(id, "destroyer") && !is_name(id, "saucer") && !is_name(id, "trainingremote");
}
/* With the level's models just loaded (lsw1_d3.c, POST of 0x127d1c): LSW1 0x2307c8, all at once. Models have
 * their own pool (the level's; areas load into another one), so LSW1's limit of 1 MB can be used as it is. */
int lsw1_crowd_loaded;
void lsw1_crowd_load(void)
{
    static s16 list[4]; int id, n, pick;
    lsw1_crowd_loaded = 0;
    while (GAME_pool_end - GAME_pool_cur > 0x100000u && GAMEW_charsys[4] + 1 < GAMEW_charsys[1]) {
        bh_args a = BH_ARGS0; bh_ret r;
        for (n = 0, id = LSW1_CHARS_FIRST; id < LSW1_CHARS_TOTAL; id++) if (guest(id) && !loaded(id)) n++;
        if (!n) break;
        pick = (int)(GAMEW_rand() * (u32)n >> 16);
        for (id = LSW1_CHARS_FIRST; id < LSW1_CHARS_TOTAL; id++) if (guest(id) && !loaded(id) && pick-- == 0) break;
        list[0] = (s16)id; list[1] = 1; list[2] = -1; list[3] = 0;
        GAMEW_models_add = 1;
        a.i[0] = (u32)list; a.i[1] = 0; a.i[2] = (u32)&GAME_pool_cur; a.i[3] = GAME_pool_end; a.i[4] = 1;
        bh_call((void *)GAMEW_load_models, &a, &r);
        if (!loaded(id)) break;
        lsw1_crowd_loaded++;
    }
}

/* ------------------------------------------------------------------------------------------------ area */
/* area start (lsw1_shop_area_init, the Diner only): LSW1 0x24dda0 */
void lsw1_crowd_start(void)
{
    u32 ai = AI(); int i, k; char b[24];
    u8 *z = (u8 *)&W; for (i = 0; i < (int)sizeof W; i++) z[i] = 0;
    for (i = 0; i < ROOMS; i++) {
        W.room[i] = GAMEW_room(ai, room_name[i]); W.path[i] = GAMEW_path(ai, room_name[i]);
        for (k = 0; k < 2; k++) W.door[i][k] = GAMEW_loc(ai, num(b, room_name[i], -1, "_", k));
    }
    W.cur = -1;
    W.m_area = GAMEL1_var_get(GAMEL1_var_ctx, "Area", 0); msg_set(W.m_area, 0);
    W.m_serving = GAMEL1_var_get(GAMEL1_var_ctx, "ServingCustomer", 0); msg_set(W.m_serving, 0);
    for (i = 0; i < 4; i++) {
        W.counter_a[i] = GAMEW_loc(ai, num(b, "CounterA_", i, 0, 0));
        W.counter_b[i] = GAMEW_loc(ai, num(b, "CounterB_", i, 0, 0));
        if (!W.counter_a[i] || !W.counter_b[i]) break;
        W.ncounters++;
    }
    W.on = 1;
}
void lsw1_crowd_stop(void) { W.on = 0; }
/* area record +0x18, every (re)start of the players in the area: LSW1 0x256500 */
void lsw1_crowd_init(u8 *area)
{
    u8 *g;
    W.cur = -1;
    if ((g = GAMEL1_gizmo_find(area, "jukebox1")) != 0) GAMEW_gizmo_state(area, *(s8 *)(g + 0x88), 0, 0);
}


static NOINL int in_room(u8 *room, float *pos)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (!room || !pos) return 0;
    a.f[0] = 0.0f; a.i[0] = (u32)room; a.i[1] = (u32)pos;
    bh_call((void *)GAMEW_in_room, &a, &r); return r.v0 != 0;
}
static int pick_guest(void)                                   /* a loaded guest that is not in the Diner yet, or -1 */
{
    u8 here[(LSW1_CHARS_TOTAL + 7) / 8]; int i, id, n = 0, p; u8 *c;
    for (i = 0; i < (int)sizeof here; i++) here[i] = 0;
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0 && CH_ID(c) >= 0 && CH_ID(c) < LSW1_CHARS_TOTAL) here[CH_ID(c) >> 3] |= 1 << (CH_ID(c) & 7);
#define CAN(id) (loaded(id) && !(here[(id) >> 3] >> ((id) & 7) & 1) && guest(id))
    for (id = LSW1_CHARS_FIRST; id < LSW1_CHARS_TOTAL; id++) if (CAN(id)) n++;
    if (!n) return -1;
    p = (int)(GAMEW_rand() * (u32)n >> 16);
    for (id = LSW1_CHARS_FIRST; id < LSW1_CHARS_TOTAL; id++) if (CAN(id) && p-- == 0) return id;
    return -1;
#undef CAN
}
static void add_guest(int id, const float *pos, u32 yaw)
{
    l1_spawn_ai((u32)id, pos, yaw, "party", 0, 1);
}
static NOINL void on_path(const float *a, const float *b, float *out)
{
    float t = (float)GAMEW_rand() * 1.5259022e-05f; int i;
    for (i = 0; i < 3; i++) out[i] = a[i] + (b[i] - a[i]) * t;
}

static void room_change(void)                                 /* LSW1 0x24e820 */
{
    u32 ai = AI(), graph; u8 *c, *e; int i, r, id; char b[16]; float pos[4];
    if (!GAMEW_p1 || CH_PLAYER(GAMEW_p1) < 0) return;
    for (r = 0; r < ROOMS; r++) if (in_room(W.room[r], GAMEW_player_pos[(int)CH_PLAYER(GAMEW_p1)])) break;
    if (r == ROOMS || r == W.cur) return;
    W.cur = r;
    if (W.path[r] && GAMEW_set_path(ai, W.path[r])) {
        graph = *(volatile u32 *)(*(volatile u32 *)(ai + 0xc) + 8);
        for (i = 0; i < 8; i++) if ((c = GAMEW_players[i]) != 0 && (CH_FLAGS(c) & 1)) {
            bh_args a = BH_ARGS0; bh_ret q;
            GAMEW_path_join(CH_AI(c), graph);
            a.i[0] = ai; a.i[1] = (u32)c; a.i[2] = (u32)CH_AI(c); a.i[3] = 0xff; a.i[4] = (u32)(s32)*(s8 *)(c + 0x291);
            bh_call((void *)GAMEW_place_fn, &a, &q);
        }
    }
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0 && CH_PLAYER(c) == -1 && CH_GROUP(c) == -1) { CH_ONGONE(c) = 0; GAMEW_remove(c); }
    W.dexter = W.wa7 = W.served = 0;
    msg_set(W.m_serving, 0);
    graph = *(volatile u32 *)(*(volatile u32 *)(ai + 0xc) + 8);
    if (graph && *(volatile u16 *)(graph + 0x12)) for (i = 0; i < room_cap[r]; i++) {
        if ((id = pick_guest()) < 0) break;
        e = *(u8 *volatile *)(graph + 0x80) + (GAMEW_rand() % *(volatile u16 *)(graph + 0x12)) * 0x24;
        on_path((const float *)(*(volatile u32 *)(graph + 0x7c) + e[0x10] * 0x58 + 4), (const float *)(*(volatile u32 *)(graph + 0x7c) + e[0x11] * 0x58 + 4), pos);
        add_guest(id, pos, GAMEW_rand());
    }
    msg_set(W.m_area, r);
    for (W.ntables = 0; W.ntables < 8; W.ntables++)
        if (!(W.table[W.ntables] = GAMEW_loc(ai, r ? num(b, "Table", r, "_", W.ntables) : num(b, "Table_", W.ntables, 0, 0)))) break;
}

/* LSW1 keeps a count that a callback of each guest lowers (0x2564e0); LSW2's Kill command removes a character without it */
static int guests(void)
{
    int i, n = 0; u8 *c;
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0 && CH_PLAYER(c) == -1 && CH_GROUP(c) == -1 && c != W.dexter && c != W.wa7) n++;
    return n;
}
static NOINL int refill_due(void)
{
    W.timer += GAME_dt;
    if (W.timer <= REFILL || guests() >= room_cap[W.cur]) return 0;
    W.timer = 0.0f; return 1;
}
/* every frame in the Diner: LSW1 0x24e468 */
/* the waitress droid rolls (LSW1 0x291920): its sound while it moves; +0xbb0 -> movement record, +0x28 speed */
extern void GAMEO_sfx_name(const char *name, float *pos);
static NOINL void wa7_sound(u8 *c)
{
    u8 *mv = *(u8 *volatile *)(c + 0xbb0);
    if (mv && (*(volatile s32 *)(mv + 0x28)) > 0) GAMEO_sfx_name("Dex_WaitBotMoveLp", (float *)(c + 0x90));
}
/* Issue #43 (reopened): player 2's bot stays out of the guests' fights. A character's opponent is +0x378 (+0x368 next to
 * it; SetOpponent 0x1f4954 writes +0x378, SetSide 0x1cb9e8 and the engine's resets 0x1b234c / 0x1b24a0 clear both). The
 * bot, an AI-driven player slot (+0x20c & 0x80 clear), took brawling guests as opponents and kept swinging at them after
 * the brawl, and each blow sent the guest to TakenHitFromPlayer, a new brawl around it; the guests took it as theirs
 * (FightBack: SetOpponent "last_attacker", MapCombat). In the Diner neither side keeps the other as an opponent. */
static int is_guest(u8 *c) { return c && CH_PLAYER(c) == -1 && CH_GROUP(c) == -1 && c != W.dexter && c != W.wa7; }
#define CH_OPP(c, o)  (*(u8 *volatile *)((c) + (o)))
static void bot_peace(void)
{
    u8 *b, *c; int i, k, o;
    for (k = 0; k < 8; k++) {
        if ((b = GAMEW_players[k]) == 0 || !(CH_FLAGS(b) & 1) || (CH_FLAGS(b) & 0x80)) continue;   /* AI-driven slots only */
        for (o = 0x368; o <= 0x378; o += 0x10) {
            c = CH_OPP(b, o);
            if (c >= GAMEW_chars && c < GAMEW_chars + GAMEW_nchars * CHAR_SIZE && is_guest(c)) CH_OPP(b, o) = 0;
        }
        for (i = 0; i < GAMEW_nchars; i++)
            if ((c = chr(i)) != 0 && is_guest(c))
                for (o = 0x368; o <= 0x378; o += 0x10) if (CH_OPP(c, o) == b) CH_OPP(c, o) = 0;
    }
}

void lsw1_crowd_frame(void)
{
    u8 *l; int id; u32 k;
    if (!W.on) return;
    bot_peace();
    if (W.wa7) wa7_sound(W.wa7);
    if (W.cur == -1) room_change();
    if (W.cur == -1) return;
    if (refill_due() && (id = pick_guest()) >= 0) {
        l = W.door[0][0];
        if (W.cur) { k = GAMEW_rand() & 1; l = W.door[W.cur][k]; if (!l) l = W.door[W.cur][k ^ 1]; }
        if (l) add_guest(id, LOC_POS(l), LOC_YAW(l));
    }
    if (W.cur) return;
    if (!W.dexter && loaded(ID_DEXTER) && (l = GAMEW_loc(AI(), "Dexter_Origin")) != 0) W.dexter = l1_spawn_ai(ID_DEXTER, LOC_POS(l), LOC_YAW(l), "dexter", l + 0x20, 1);
    if (!W.wa7 && loaded(ID_WA7) && (l = W.door[0][1]) != 0) W.wa7 = l1_spawn_ai(ID_WA7, LOC_POS(l), LOC_YAW(l), "waitress", l + 0x20, 1);
    if (msg_is0(W.m_serving)) W.served = 0;
}

/* ------------------------------------------------------------------------------------------------ script commands */
static u32 taken(const char *prefix, int len, int n)          /* places with somebody at them or on the way */
{
    u32 m = 0; int i, v; u8 *c; const char *s;
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0 && CH_LOC(c) && (s = GAMEW_stristr((const char *)CH_LOC(c), prefix)) != 0) {
        v = s[len] - '0'; if (v >= 0 && v < n) m |= 1u << v;
    }
    return m;
}
static u8 *cr_char(u8 *cr) { u8 **pp; if (!W.on || !cr) return 0; pp = *(u8 ***)(cr + 0xac); return pp ? *pp : 0; }

int l1a2_set_table_c(u8 *cr, char **argv, int argc, int first, u8 *inst)                  /* 0x2ca7b0 -> 0x24dfd8 */
{
    u8 *c = cr_char(cr); u32 m, s, v; int k;
    (void)argv; (void)argc; (void)inst;
    if (!c || !first) return 1;
    CH_LOC(c) = 0;
    if (!W.ntables) return 1;
    m = taken("Table_", 6, W.ntables); s = v = GAMEW_rand() % (u32)W.ntables;
    for (k = 0; k < W.ntables; k++, v += s) if (!(m >> (v % (u32)W.ntables) & 1)) { CH_LOC(c) = W.table[v % (u32)W.ntables]; break; }
    return 1;
}
int l1a2_set_counter_c(u8 *cr, char **argv, int argc, int first, u8 *inst)                /* 0x2ca6e8 -> 0x24e158 */
{
    u8 *c = cr_char(cr); u32 m, s, v; int k, dex = 0;
    (void)inst;
    if (!c || !first) return 1;
    for (k = 0; k < argc; k++) if (GAMEW_stricmp(argv[k], "Dexter") == 0) dex = 1;
    if (!W.ncounters) { CH_LOC(c) = 0; return 1; }
    m = taken("CounterA_", 9, W.ncounters); s = v = GAMEW_rand() % (u32)W.ncounters;
    CH_LOC(c) = dex ? W.counter_b[s] : 0;                     /* Dexter: a guest's place, else any */
    for (k = 0; k < W.ncounters; k++, v += s) if ((int)(m >> (v % (u32)W.ncounters) & 1) == dex) { CH_LOC(c) = (dex ? W.counter_b : W.counter_a)[v % (u32)W.ncounters]; break; }
    return 1;
}
int l1a2_call_dexter_c(u8 *cr, char **argv, int argc, int first, u8 *inst)                /* 0x2ca818 -> 0x24e370 */
{
    u8 *c = cr_char(cr); int i;
    (void)argv; (void)argc; (void)inst;
    if (!c || !first || !W.dexter || W.served || !CH_LOC(c)) return 1;
    for (i = 0; i < W.ncounters; i++) if (W.counter_a[i] == CH_LOC(c)) {
        msg_set(W.m_serving, 1);
        GAMEW_set_state(CH_AI(c), "MainRoom_BeingServed");
        GAMEW_set_state(CH_AI(W.dexter), "ServingCustomer");
        W.served = c; CH_LOC(W.dexter) = W.counter_b[i];
        break;
    }
    return 1;
}

/* ------------------------------------------------------------------------------------------------ tag */
/* hook 0x001873b8 (tag button pressed, 0x1871dc), displaced `ori a3,zero,0xb0 ; lw a2,0x11c(a2)`; a2 = area struct.
 * The engine looks for anybody near (0x17dee0) only in its hub, area 0xb0, elsewhere for a party member. LSW1 0x28f120
 * does the same for its own hub, the Diner (area 123), so the Diner reads as 0xb0 here. Dexter and WA-7 stay out
 * through their scripts' "no tag" bit (char +0xdcc & 0x200000). */
static const s32 hub_area = 0xb0;
void lsw1_crowd_tag(u32 *regs) { if (W.on) regs[6] = (u32)&hub_area - 0x11c; }

/* ------------------------------------------------------------------------------------------------ hits (issue #43) */
/* The damage function 0x137694 has two rules of LSW2's hub (area 0xb0, the Cantina) only:
 *   - the side rules that cancel a hit between friendly characters (0x1379bc..: hit kinds 2 / 4 / 8 against non-players
 *     or the victim's +0x208 bits) are skipped, so the Cantina's patrons take damage and can be destroyed;
 *   - a hit from a player sends the victim's script to its state "TakenHitFromPlayer" (0x137c64), the Cantina's fight
 *     back and brawl (LSW2 map\ai\party.scp; the Diner's guests get those states at build time, hub_ambient.py).
 * The Diner (area 59) got neither: its guests took no damage and never reacted. For a hit in the Diner the function
 * reads the area number 0xb0 at both places, as the tag hook above does: a stand-in area block whose area number is 0xb0
 * and whose level number (read from the same register at 0x137a08..) is the real one. post_areaid.py makes 0x1379bc read
 * the record's "behaves as" copy +0x1158 (lsw1_areaid.c) instead of +0x11c, so the block has both (+0x115c with +0x120).
 * The rule that cancelled a player's sword swing (kind 0x4c) is kind 4 against a spawned character (+0x208 0x400): the
 * Diner's guests are spawned (0x1b45e8), as the Cantina's are by its CreateCreatures. Not for Dexter, WA-7 or a player
 * slot the AI drives (the party member, e.g. player 2's bot): they keep the Diner's rules (owner, #43).
 * Sites: hook 0x1379ac (`lw a0,0xdcc(s0) ; lui a1,0x100`, t0 = area, read at 0x1379bc) and hook 0x137c60
 * (`sb t1,0x4c(sp) ; lw a0,0x11c(a0)`, a0 = area); s0 = the victim in both. */
static s32 hit_area[0x1160 / 4];       /* stand-in area block (words +0x11c, +0x120, +0x1158, +0x115c used) */
static int brawl_victim(u8 *v, int any_player)
{
    int i;
    if (!W.on || !v || CH_ID(v) == ID_DEXTER || CH_ID(v) == ID_WA7 || v == W.dexter || v == W.wa7) return 0;
    for (i = 0; i < 8; i++) if (GAMEW_players[i] == v && (any_player || !(CH_FLAGS(v) & 0x80))) return 0;   /* AI-driven slot */
    return 1;
}
static u32 hit_area_for(u8 *area)
{
    hit_area[0x11c / 4] = hit_area[0x1158 / 4] = 0xb0;
    hit_area[0x120 / 4] = *(volatile s32 *)(area + 0x120); hit_area[0x115c / 4] = *(volatile s32 *)(area + 0x115c);
    return (u32)hit_area;
}
/* regs[]: register number (t0 = 8, a0 = 4, s0 = 16) */
void lsw1_crowd_hit_sides(u32 *regs) { if (brawl_victim((u8 *)regs[16], 0) && regs[8]) regs[8] = hit_area_for((u8 *)regs[8]); }
/* no player is sent to the Cantina's TakenHitFromPlayer (a human player 2 hit by player 1 included) */
void lsw1_crowd_hit_react(u32 *regs) { if (brawl_victim((u8 *)regs[16], 1) && regs[4]) regs[4] = hit_area_for((u8 *)regs[4]); }

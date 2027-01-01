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
int  bh_on(void);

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
/* #145: both hubs have the characters unlocked in either game, each once. Every LSW1 guest is in LSW2's list too: lsw1_copy_map by name, and two
 * with other names (LSW2's anakin_vader, 212, is no character one can unlock). */
static const s16 other_name[][2] = { { 1, 242 }, { 35, 327 } };          /* The Emperor (theemperor, DarthSidious), Darth Vader (darthvader, L1anakin_vader) */
static int twin(int id)                                       /* the same character in the other game, or -1 */
{
    int k, g = id >= LSW1_CHARS_FIRST;
    for (k = 0; k < 2; k++) if (other_name[k][g] == id) return other_name[k][!g];
    for (k = 0; lsw1_copy_map[k][0] >= 0; k++) if (lsw1_copy_map[k][g] == id) return lsw1_copy_map[k][!g];
    return -1;
}
static int loaded(int id) { return ((volatile s16 *)GAMEW_charsys[7])[id] != -1; }
int lsw1_twin_of(int id) { return twin(id); }                 /* lsw1_grid2.c */
/* for bh_crowd.c: LSW2's character id in LSW1's list: 0 = he is not in it, 1 = locked, 2 = unlocked, 3 = a player is that one */
int lsw1_twin_state(int id)
{
    int t = twin(id);
    if (t < 0 || twin(t) != id || *(volatile s16 *)(lsw1_chars_state + t * 0x11c + 0xec) == -1) return 0;
    return loaded(t) ? 3 : unlocked(t) ? 2 : 1;
}
/* hook 0x001522c0 (0x152260: the Cantina's list without those who are there), displaced `addu t0,t0,t0 ; addu t0,a0,t0`: t0 = a character's number.
 * The list has 240 places and lies on the stack: a player with an LSW1 number wrote behind it. Here his LSW2 self is left out instead (16, the
 * barman, never is in the list). */
void lsw1_cantina_here(u32 *regs)
{
    int id = (s32)regs[8];
    if (id < 0 || id >= 240) { id = id < 0 ? -1 : twin(id); regs[8] = id >= 0 && id < 240 ? (u32)id : 16; }
}
/* LSW1 0x24e468 keeps destroyer (1), Saucer (73), trainingremote (94), Dexter and WA-7 out of the crowd */
int bh_crowd_can(int id);                                     /* work/bh_src/bh_crowd.c */
static int guest(int id)
{
    if (id < LSW1_CHARS_FIRST) {                              /* unlocked in LSW2, and not in LSW1 (then that one comes) */
        int t = twin(id);
        if (id >= 240 || (t >= 0 && unlocked(t)) || !bh_crowd_can(id)) return 0;
    } else if (!unlocked(id)) return 0;
    return id != LSW1_CHAR_UNUSED && !is_name(id, "destroyer") && !is_name(id, "saucer") && !is_name(id, "trainingremote");
}
/* #151: who must not be picked. Everyone in the area (players too) and the same character from the other game
 * (lsw1_copy_map: LSW II id <-> its LSW1 copy), so a Qui-Gon player does not meet LSW1's Qui-Gon among the guests.
 * A guest is in the character list as soon as l1_spawn_ai returns, so the next pick of a batch sees it too.
 * Runs only when a guest is picked. */
#define HERE_BYTES ((LSW1_CHARS_TOTAL + 7) / 8)
static void here_set(u8 *here, int id) { if (id >= 0 && id < LSW1_CHARS_TOTAL) here[id >> 3] |= 1 << (id & 7); }
static NOINL void mark_here(u8 *here)
{
    int i; u8 *c;
    for (i = 0; i < HERE_BYTES; i++) here[i] = 0;
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0) { here_set(here, CH_ID(c)); here_set(here, twin(CH_ID(c))); }
}
/* With the level's models just loaded (lsw1_d3.c, POST of 0x127d1c): LSW1 0x2307c8, all at once. Models have
 * their own pool (the level's; areas load into another one), so LSW1's limit of 1 MB can be used as it is. */
int lsw1_crowd_loaded;
int lsw1_chair_needed(void);                    /* lsw1_moves.c: the Saucer's number while a Yoda needs it, else -1 */
static void load_model(int id)
{
    static s16 list[4]; bh_args a = BH_ARGS0; bh_ret r;
    list[0] = (s16)id; list[1] = 1; list[2] = -1; list[3] = 0;
    GAMEW_models_add = 1;
    a.i[0] = (u32)list; a.i[1] = 0; a.i[2] = (u32)&GAME_pool_cur; a.i[3] = GAME_pool_end; a.i[4] = 1;
    bh_call((void *)GAMEW_load_models, &a, &r);
}
void lsw1_crowd_load(void)
{
    int id, n, pick;
    lsw1_crowd_loaded = 0;
    while (GAME_pool_end - GAME_pool_cur > 0x100000u && GAMEW_charsys[4] + 1 < GAMEW_charsys[1]) {
        for (n = 0, id = 0; id < LSW1_CHARS_TOTAL; id++) if (guest(id) && !loaded(id)) n++;
        if (!n) break;
        pick = (int)(GAMEW_rand() * (u32)n >> 16);
        for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (guest(id) && !loaded(id) && pick-- == 0) break;
        load_model(id);
        if (!loaded(id)) break;
        lsw1_crowd_loaded++;
        /* a Yoda guest brings the Saucer, the model of his hover chair (LSW1's list builder 0x240f10 adds it with him);
         * past the 1 MB check like LSW1's list: a small model, and the loader is given the pool's end */
        if ((id = lsw1_chair_needed()) >= 0 && GAMEW_charsys[4] + 1 < GAMEW_charsys[1]) load_model(id);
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
    u8 here[HERE_BYTES]; int id, n = 0, p;
    mark_here(here);
#define CAN(id) (loaded(id) && !(here[(id) >> 3] >> ((id) & 7) & 1) && guest(id))
    for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (CAN(id)) n++;
    if (!n) return -1;
    p = (int)(GAMEW_rand() * (u32)n >> 16);
    for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (CAN(id) && p-- == 0) return id;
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
void lsw1_crowd_frame(void)
{
    u8 *l; int id; u32 k;
    if (!W.on) return;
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
 * through their scripts' "no tag" bit (char +0xdcc & 0x200000). The free-roam spaceport (2026-12-16) reads as the hub
 * too: its crowd is the Cantina's, so the players tag anybody near there, as in the Cantina. */
static const s32 hub_area = 0xb0;
void lsw1_crowd_tag(u32 *regs)
{
    s32 idx = regs[6] ? *(volatile s32 *)(regs[6] + 0x11c) : -1;
    if (W.on || (idx >= 20 && idx <= 24 && fr_on() && !bh_on())) regs[6] = (u32)&hub_area - 0x11c;
}

/* hook 0x001b1df4 (the AI's button step: does a fight bring the weapon out), displaced `lw a0,0x11c(a0) ; ori a1,zero,0xb0`;
 * a0 = area struct. Having an opponent is enough everywhere but in the engine's hub, area 0xb0, where only attacking
 * (or bit 0 of +0xdcc) counts.
 * LSW1 0x2b9e28 does the same for its own hub, the Diner (area 123), so the Diner reads as 0xb0 here (#200). */
void lsw1_crowd_weapon(u32 *regs) { if (W.on) regs[4] = (u32)&hub_area - 0x11c; }

/* ------------------------------------------------------------------------------------------------ hits (issues #43, #63) */
/* LSW1's damage function (0x25bcc0) has no side rules: a hit always counts, and between two characters no player drives it
 * counts only in the Diner (area 123: `if attacker and victim are AI and area != 123: no damage`). Then the victim's script
 * goes to its state "TakenHit", which the Diner's scripts (map_e\ai\party.scp, dexter.scp, waitress.scp) do not have, so a
 * guest is hurt and broken by blows and does nothing back: no fight back, no brawl. Dexter (hit_points=0) and WA-7
 * (untargetable, hit_points=0) are never hurt (LSW1 chars\dexter\dexter.txt, chars\wa7\wa7.txt).
 * LSW2's damage function 0x137694 adds side rules that cancel a hit between friendly characters (0x1379bc..: hit kinds 2 / 4
 * / 8 against non-players or the victim's +0x208 bits, e.g. kind 4 against a spawned character, +0x208 0x400, which every
 * Diner guest is: 0x1b45e8), all skipped in its own hub (area 0xb0, the Cantina). So for a hit on a guest in the Diner the
 * function reads the area number 0xb0 there: a stand-in area block whose area number is 0xb0 and whose level number (read
 * from the same register at 0x137a08..) is the real one. post_areaid.py makes 0x1379bc read the record's "behaves as" copy
 * (lsw1_areaid.c) instead of +0x11c, so the block has both. The hub's second rule, a player's blow sending the victim to
 * the Cantina's "TakenHitFromPlayer" (0x137c64, which reads +0x11c itself), is not given to the Diner: LSW1 has no such
 * state there (issue #63; #43 had copied the Cantina's brawl into the Diner).
 * Not for Dexter, WA-7 or a player slot the AI drives (the party member, e.g. player 2's bot): they keep the Diner's rules.
 * Site: hook 0x1379ac (`lw a0,0xdcc(s0) ; lui a1,0x100`, t0 = area, read at 0x1379bc); s0 = the victim. */
#define A_AREA  0x12ec                 /* lsw1_areaid.c */
#define A_LEVEL 0x12f0
static s32 hit_area[A_LEVEL / 4 + 1];  /* stand-in area block (words +0x11c, +0x120, A_AREA, A_LEVEL used) */
static int hit_victim(u8 *v)
{
    int i;
    if (!W.on || !v || CH_ID(v) == ID_DEXTER || CH_ID(v) == ID_WA7 || v == W.dexter || v == W.wa7) return 0;
    for (i = 0; i < 8; i++) if (GAMEW_players[i] == v && !(CH_FLAGS(v) & 0x80)) return 0;   /* AI-driven slot */
    return 1;
}
/* regs[]: register number (t0 = 8, s0 = 16) */
void lsw1_crowd_hit_sides(u32 *regs)
{
    u8 *area = (u8 *)regs[8];
    if (!hit_victim((u8 *)regs[16]) || !area) return;
    hit_area[0x11c / 4] = hit_area[A_AREA / 4] = 0xb0;
    hit_area[0x120 / 4] = *(volatile s32 *)(area + 0x120); hit_area[A_LEVEL / 4] = *(volatile s32 *)(area + A_LEVEL);
    regs[8] = (u32)hit_area;
}

/* ------------------------------------------------------------------------------------------------ FR spaceport */
/* Free roam's Mos Eisley (2026-12-15): the player's unlocked characters, LSW2's and LSW1's, join the crowd of
 * every area, on the Cantina crowd's script (frcrowd / frcrowd2, make_night_area.py). As in the Diner: a random set of
 * them is loaded with the level (lsw1_fr_crowd_load, from lsw1_d3.c), and they are placed here, one at a time at one
 * of the area's crowd places out of the players' way, up to FR_CAP per place group. (Not through the scripts'
 * CreateCreatures: its type list holds bytes, so ids past 255, most LSW1 characters, cannot be named there.) */
extern u8  GAME_char_table[];                  /* = lsw1_chars_table: stride 0x48, +4 flags */
extern u8 *volatile GAME_model_table_ptr;      /* 0x24a480 entries 0x10, +2 type (4 = vehicle) */
int GAME_char_unlocked(int id);                /* 0xff7a0: LSW2's own (ids < 240) */
#define FR_KEEP_FREE  0xa0000u                 /* level pool left free after the crowd's models (the Diner: 1 MB) */
#define FR_LOAD_MAX   8
#define FR_GROUPS     2
#define FR_CAP        3
#define FR_LOCS       24
#define FR_AWAY       (7.0f * 7.0f)            /* not this close to a player (squared): appears out of view */
/* the table's entry count: the u16 at 0x24a486, just after the pointer (the loop at 0x127690 runs to it) */
#define FR_MODELS() (*(const volatile u16 *)((const u8 *)&GAME_model_table_ptr + 6))
static NOINL int fr_person(int id)
{
    s16 slot; const u8 *mt = GAME_model_table_ptr;
    if (id == LSW1_CHAR_UNUSED || id == ID_DEXTER || id == ID_WA7 || (u32)(id - 0xa2) < 2u) return 0;   /* weirdo1/2 */
    if (id > ID_WA7) return guest(id);   /* LSW1's: the Diner's rule (+0xec there is the place in Dexter's grid, not a model) */
    if (*(volatile u32 *)(GAME_char_table + 4u + (u32)id * 0x48u) & 0x2000u) return 0;
    slot = *(volatile s16 *)(lsw1_chars_state + id * 0x11c + 0xec);
    if (slot < 0 || !mt || slot >= FR_MODELS() || mt[(u32)(s32)slot * 0x10u + 2u] == 4) return 0;   /* vehicles */
    return GAME_char_unlocked(id) != 0;
}
int lsw1_fr_crowd_loaded;
void lsw1_fr_crowd_load(void)
{
    static s16 list[4]; int id, n, pick, k;
    lsw1_fr_crowd_loaded = 0;
    for (k = 0; k < FR_LOAD_MAX && GAME_pool_end - GAME_pool_cur > FR_KEEP_FREE && GAMEW_charsys[4] + 1 < GAMEW_charsys[1]; k++) {
        bh_args a = BH_ARGS0; bh_ret r;
        for (n = 0, id = 0; id < LSW1_CHARS_TOTAL; id++) if (fr_person(id) && !loaded(id)) n++;
        if (!n) break;
        pick = (int)(GAMEW_rand() * (u32)n >> 16);
        for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (fr_person(id) && !loaded(id) && pick-- == 0) break;
        list[0] = (s16)id; list[1] = 1; list[2] = -1; list[3] = 0;
        GAMEW_models_add = 1;
        a.i[0] = (u32)list; a.i[1] = 0; a.i[2] = (u32)&GAME_pool_cur; a.i[3] = GAME_pool_end; a.i[4] = 1;
        bh_call((void *)GAMEW_load_models, &a, &r);
        if (!loaded(id)) break;
        lsw1_fr_crowd_loaded++;
    }
}
static const struct { s32 area; const char *group[FR_GROUPS]; const char *script[FR_GROUPS]; } fr_places[] = {
    { 20, { "Talk", 0 }, { "frcrowd", 0 } },
    { 21, { "Talk", 0 }, { "frcrowd", 0 } },
    { 22, { "Walk", 0 }, { "frcrowd", 0 } },
    { 23, { "MissionTalk", "HSpawnRight" }, { "frcrowd", "frcrowd2" } },      /* the street; the hangar */
};
struct fr_state { s32 area; u32 tick; s32 n[FR_GROUPS]; u8 *loc[FR_GROUPS][FR_LOCS]; u8 *who[FR_GROUPS][FR_CAP]; s16 id[FR_GROUPS][FR_CAP]; };
static struct fr_state fr_st = { -1 };
/* through these (not inlined): inject.py needs each lui of a static's address paired with its own users */
static NOINL struct fr_state *fr_self(void) { return &fr_st; }
static NOINL const char *fr_group(int k, int g) { return fr_places[k].group[g]; }
static NOINL const char *fr_script(int k, int g) { return fr_places[k].script[g]; }
static NOINL s32 fr_place_area(int k) { return fr_places[k].area; }
#define FR_NPLACES ((int)(sizeof fr_places / sizeof fr_places[0]))
static NOINL int fr_far(const float *p)
{
    int i; u8 *c;
    for (i = 0; i < 8; i++) if ((c = GAMEW_players[i]) != 0 && (CH_FLAGS(c) & 1)) {
        float dx = *(volatile float *)(c + 0x6c) - p[0], dz = *(volatile float *)(c + 0x74) - p[2];
        if (dx * dx + dz * dz < FR_AWAY) return 0;
    }
    return 1;
}
static NOINL int fr_pick(void)                                      /* a loaded one not in the area yet, or -1 */
{
    u8 here[HERE_BYTES]; int id, n = 0, p;
    mark_here(here);
#define CAN(id) (loaded(id) && !(here[(id) >> 3] >> ((id) & 7) & 1) && fr_person(id))
    for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (CAN(id)) n++;
    if (!n) return -1;
    p = (int)(GAMEW_rand() * (u32)n >> 16);
    for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (CAN(id) && p-- == 0) return id;
    return -1;
#undef CAN
}
void lsw1_fr_crowd_frame(u8 *area)
{
    struct fr_state *f = fr_self();
    s32 idx = area ? *(volatile s32 *)(area + 0x11c) : -1;
    int g, k, t, e;
    if (idx != f->area) {                                      /* a new area (or none): find its crowd places */
        int pl = -1;
        f->area = idx; f->tick = 0;
        for (g = 0; g < FR_GROUPS; g++) { f->n[g] = 0; for (k = 0; k < FR_CAP; k++) f->who[g][k] = 0; }
        for (k = 0; k < FR_NPLACES; k++) if (fr_place_area(k) == idx) pl = k;
        if (pl < 0 || !AI()) { f->area = pl < 0 ? idx : -1; return; }
        for (g = 0; g < FR_GROUPS; g++) {
            const char *s = fr_group(pl, g);
            if (!s) continue;
            for (k = 0; k < 30 && f->n[g] < FR_LOCS; k++) {     /* Group_0 .. Group_29 */
                char b[24]; char *q = b; const char *u = s; u8 *l;
                while (*u) *q++ = *u++;
                *q++ = '_'; if (k >= 10) *q++ = (char)('0' + k / 10); *q++ = (char)('0' + k % 10); *q = 0;
                if ((l = GAMEW_loc(AI(), b)) != 0) f->loc[g][f->n[g]++] = l;
            }
        }
    }
    if (idx < 20 || ++f->tick % 45u) return;                   /* one look every 3/4 s */
    for (k = 0; k < FR_NPLACES && fr_place_area(k) != idx; k++) ;
    if (k == FR_NPLACES) return;
    for (g = 0; g < FR_GROUPS; g++) {
        int free_slot = -1, id; u8 *c;
        if (!f->n[g]) continue;
        for (t = 0; t < FR_CAP; t++) {
            c = f->who[g][t];
            if (c && (!(CH_FLAGS(c) & 1) || CH_ID(c) != f->id[g][t])) c = f->who[g][t] = 0;   /* left or gone */
            if (!c && free_slot < 0) free_slot = t;
        }
        if (free_slot < 0 || (id = fr_pick()) < 0) continue;
        for (t = 0; t < 4; t++) {                             /* a place away from the players */
            u8 *l = f->loc[g][(GAMEW_rand() * (u32)f->n[g]) >> 16];
            if (!fr_far(LOC_POS(l))) continue;
            e = 0;
            c = l1_spawn_ai((u32)id, LOC_POS(l), LOC_YAW(l), fr_script(k, g), 0, 1);
            if (c) { f->who[g][free_slot] = c; f->id[g][free_slot] = (s16)id; e = 1; }
            break;
        }
        (void)e;
        return;                                               /* one per look */
    }
}

/* ------------------------------------------------------------------------------------------------ opponents (issue #69) */
/* LSW1's opponent scan (0x2b88b8) has a rule for its hub: in the Diner (area 123) a character never becomes hostile to a
 * player (+0x27c != -1; 0x2b8a40 on one side of the pair, 0x2b8ce4 on the other). So no guest targets a player, and a
 * player slot the AI drives (the party member, e.g. player 2's bot) is never threatened: the party script's GenericDefend
 * (`GotOpponent == 1 and OpponentIsAThreat == 1`) never starts, and the bot never fires at the Battle Droids and other
 * "baddie" guests. LSW2's hostility test (0x1ac9c4, from the scan at 0x1af728 / 0x1af9d8) has the same rule for its own
 * hub: it reads the area's +0x11c (0x1aca68) and in area 0xb0 a target with +0x290 != -1 is never hostile (0x1aca8c).
 * In the Diner that read now sees 0xb0: t0 is a stand-in area block with +0x11c = 0xb0 and the real area's +0x264
 * (the side table, the only other read of t0: 0x1aca9c), as the tag search does (lsw1_crowd_tag).
 * The free-roam spaceport (2026-12-15) gets the same: its crowd is the Cantina's, and its "baddie" members
 * (sandtroopers, the player's unlocked villains, droids) must not turn on the players there either.
 * Site: hook 0x1aca64 (`ori t1,zero,0xb0 ; lw t2,0x11c(t0)`; t0 = the area, loaded at 0x1aca60). */
static u32 opp_area[0x264 / 4 + 1];
void lsw1_crowd_opponent(u32 *regs)
{
    u8 *area = (u8 *)regs[8];
    s32 idx;
    if (!area) return;
    idx = *(volatile s32 *)(area + 0x11c);
    if (!W.on && !(idx >= 20 && idx <= 24 && fr_on() && !bh_on())) return;
    opp_area[0x11c / 4] = 0xb0;
    opp_area[0x264 / 4] = *(volatile u32 *)(area + 0x264);
    regs[8] = (u32)opp_area;
}

/* ------------------------------------------------------------------------------------------------ hub speeder */
/* 2026-12-15: a landspeeder parked on the Cantina island beside the bridge to the free-roam spaceport. The hub
 * has no character list of its own, so its model is loaded with the hub (lsw1_hub_speeder_load, from lsw1_d3.c), and
 * it is placed once per visit to the outside area, on an idle script (hubpark.scp) so that it stays parked. */
int lsw1_char_id(const char *name);
#define HUB_AREA      0xb0
static const float hub_speeder_pos[3] = { 66.20f, 0.02f, 0.10f };   /* on the island, in front of the bridge's front-left fence */
#define HUB_SPEEDER_YAW 0x4000u
static s32 hub_sp_id = -2;                     /* -2: not looked up yet (the character table never changes) */
static NOINL int hub_speeder_id(void)
{
    if (hub_sp_id == -2) hub_sp_id = lsw1_char_id("speeder_land");   /* once: a name search over the whole table */
    return hub_sp_id;
}
extern u32 bh_randommap_never;                 /* bh_sitters.c: the hub crowd's picker re-rolls this id */
void lsw1_hub_speeder_load(void)
{
    static s16 list[4]; bh_args a = BH_ARGS0; bh_ret r; int id = hub_speeder_id();
    if (id >= 0) bh_randommap_never = (u32)id;     /* ours, parked: never one of the crowd */
    if (id < 0 || loaded(id) || GAME_pool_end - GAME_pool_cur < 0x40000u) return;
    list[0] = (s16)id; list[1] = 1; list[2] = -1; list[3] = 0;
    GAMEW_models_add = 1;
    a.i[0] = (u32)list; a.i[1] = 0; a.i[2] = (u32)&GAME_pool_cur; a.i[3] = GAME_pool_end; a.i[4] = 1;
    bh_call((void *)GAMEW_load_models, &a, &r);
}
struct hub_sp { u8 *area; u32 frames; u8 *who; s32 rode; float hold[3]; };
static struct hub_sp hub_sp_st;
static NOINL struct hub_sp *hub_sp_self(void) { return &hub_sp_st; }
void lsw1_hub_speeder_left(void) { struct hub_sp *h = hub_sp_self(); h->area = 0; h->who = 0; }      /* between two levels: the same area again can be at
                                                                          the same address (a join from the Cantina to the Cantina) */
void lsw1_hub_speeder_frame(u8 *area, int quiet)
{
    struct hub_sp *h = hub_sp_self(); int id, i; u8 *c;
    if (!area || *(volatile s32 *)(area + 0x11c) != HUB_AREA || !quiet || bh_on()) { h->area = 0; h->who = 0; return; }
    if (area != h->area) { h->area = area; h->frames = 0; h->who = 0; h->rode = 0; }
    if (h->who) {                                             /* parked: pinned where it stands while nobody rides it */
        static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };   /* its position words (as fr_mode.c's hangar arrival) */
        u8 *v = h->who; int k;
        if (!(CH_FLAGS(v) & 1) || CH_ID(v) != hub_speeder_id()) { h->who = 0; return; }
        if (CH_PLAYER(v) != -1 || (CH_FLAGS(v) & 0x80)) { h->rode = 1; return; }      /* a player has it */
        if (h->rode) {                                        /* left by a player: parked where they left it */
            h->rode = 0; for (k = 0; k < 3; k++) h->hold[k] = *(volatile float *)(v + 0x6c + 4 * k);
        }
        for (k = 0; k < 4; k++) {
            volatile float *q = (volatile float *)(v + off[k]);
            q[0] = h->hold[0]; q[1] = h->hold[1]; q[2] = h->hold[2];
        }
        return;
    }
    if (++h->frames != 30) return;                            /* once, half a second into the visit */
    if ((id = hub_speeder_id()) < 0 || !loaded(id)) return;
    for (i = 0; i < GAMEW_nchars; i++) if ((c = chr(i)) != 0 && CH_ID(c) == id) {   /* one already: a player's */
        h->who = c; h->rode = 1; return;
    }
    h->who = l1_spawn_ai((u32)id, hub_speeder_pos, HUB_SPEEDER_YAW, "hubpark", 0, 1);   /* idle (work/hubmod) */
    h->rode = 0; h->hold[0] = hub_speeder_pos[0]; h->hold[1] = hub_speeder_pos[1]; h->hold[2] = hub_speeder_pos[2];
    /* (a vehicle with no rider still drives itself about, script or not: hence the pin above) */
}

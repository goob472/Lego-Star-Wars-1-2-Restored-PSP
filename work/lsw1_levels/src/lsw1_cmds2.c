/* lsw1_cmds2.c - the remaining LSW1 AI-script commands on the LSW2 PSP engine (faithful ports, LSW1 SLUS_210.83).
 * Spec, proofs and in-game tests: work/lsw1_areacode/port_cmds_puzzles.md.
 *
 *   ForceFreeze / UsingForceFreeze  LSW1 0x2ca048 / 0x2c8bb8 (+ 0x28fb58 set target, 0x28fb30 query, 0x281718 per-frame
 *                                   force hold, 0x2b6894 cancel). Cruiser_C dooku.scp / jedi.scp / freeplay.scp.
 *   SetDefensive                    LSW1 0x2c9158: char+0xf00 bit 2. No LSW1 code reads that bit (all loads of +0xf00
 *                                   in the ELF scanned): registered as a no-op so the line parses like on LSW1.
 *   CanCollectCoins / CollectedCount / LocatedCollectable / GoToCollectable / DumpCollectables
 *                                   LSW1 0x2cd090 / 0x2c7be8 / 0x2be1f0 / 0x2ca5b8 / 0x2ca6b0 (Negotiations_A pkdroid).
 *   SetFormationCommander           LSW1 0x2cb4d8 (Kashyyyk_B landing.scp).
 *   L1IAm (LSW1's IAm)              LSW1 0x2c6c50 resolve (character by name) / 0x2c6c80 eval: the creature's character is the
 *                                   named one, or its definition is named so. LSW2 kept the string but dropped the entry:
 *                                   the line was discarded and its `and` chain joined the next (Jedi_B party / rescuee
 *                                   scripts never waited for the rescue phase; Retake_E, Dooku_C, Factory D-G, Gungan_E).
 *                                   Registered under its own name and LSW1's scripts are rewritten to it (lsw1_install
 *                                   script_words): LSW2's own scripts that use IAm (Hoth, Cloud City, Dagobah, Dooku_C)
 *                                   stay as they are on the PSP (owner decision).
 *   BoulderSection                  LSW1 0x24ca38: lsw1_setpiece.c (kb2_boulder_section, next to the boulders it reads).
 * Script ABI: lsw1_cmds2_thunks.S (condition impl(resolved, creature); action impl(creature, argv, argc, first, inst)). */
#include "lsw1_area.h"
#include "lsw1_cmds2.h"
#include "lsw1_hud.h"

extern int GAMEL1_stricmp(const char *a, const char *b);
extern char *GAMEL1_stristr(const char *s, const char *sub);
extern u8 *GAMEL1_char_by_name(u32 aictx, const char *name);
extern s32 GAMEL1_iama_resolve(u32 aictx, const char *name);
extern char l1c2_iam[];
extern void l1_nav_occ(u8 *g, u8 *save, int put);
extern float GAMEL1_dist2(const float *a, const float *b, float *tmp3);
extern char GAMEL1_ai_moveto[];
/* game_syms_cmds2.txt */
extern char GAMEL1Q_lookat[], GAMEL1Q_rumble[], GAMEL1Q_rumble2[], GAMEL1Q_speed_eval[], GAMEL1Q_nav_search[];
extern u32 GAMEL1Q_rand16(void);
extern s32 GAMEL1Q_damage(u8 *attacker, u8 *victim, s32 amount, u32 flags);
extern void GAMEL1Q_state_cancel(u8 *chr, u32 flag);
extern s32 GAMEL1Q_chtype(u8 *chr, s32 newtype, s32 oldtype);
extern s32 (*volatile GAMEL1Q_gait_fn)(const char *word, u8 *out);
extern u16 *volatile GAMEL1Q_state_flags;
extern char l1c2_using_ff[], l1c2_collected[], l1c2_located[];
extern char l1c2_using_fl[], l1a2_fl_target[], l1a2_end_looping[], l1a2_remove_thrown[];
extern char l1c2_stuck[];
extern u8 *GAMEL1_gizmo_find(u8 *area, const char *name);
void lsw1_lightning_target(u8 *c, u8 *tgt); int lsw1_lightning_on(u8 *c); void lsw1_remove_thrown(void);   /* lsw1_fx.c */
extern char l1a2_force_freeze[], l1a2_set_defensive[], l1a2_can_collect[], l1a2_goto_collect[], l1a2_dump_collect[];
extern char l1a2_formation_cmdr[], l1a2_set_table[], l1a2_set_counter[], l1a2_call_dexter[];
void *memset(void *, int, unsigned);

/* ---- PSP char / creature fields (proof per line in the report) ---- */
#define C_POS(c)      ((float *)((u8 *)(c) + 0x6c))            /* LSW1 +0x68 */
#define C_POS2(c)     ((float *)((u8 *)(c) + 0x90))            /* LSW1 +0x8c (look-at / sound position) */
#define C_SLOTIDX(c)  (*(volatile s8 *)((u8 *)(c) + 0x290))    /* LSW1 +0x27c player index, -1 = AI */
#define C_GROUND(c)   (*(volatile s8 *)((u8 *)(c) + 0x291))    /* LSW1 +0x27d */
#define C_DEAD(c)     (*(volatile s8 *)((u8 *)(c) + 0x29b))    /* LSW1 +0x286 */
#define C_STATE(c)    (*(volatile s8 *)((u8 *)(c) + 0xd7d))    /* LSW1 ext+0x7db */
#define C_D69(c)      (*(volatile s8 *)((u8 *)(c) + 0xd69))    /* LSW1 ext+0x7c7 */
#define C_HP(c)       (*(volatile u8 *)((u8 *)(c) + 0xf35))    /* LSW1 +0x1061 */
#define C_HPMAX(c)    (*(volatile u8 *)((u8 *)(c) + 0xf34))    /* LSW1 +0x1060 */
#define C_TYPE(c)     (*(volatile s16 *)((u8 *)(c) + 0xf22))   /* LSW1 +0x1050 */
#define C_HUMAN(c)    ((*(volatile u32 *)((u8 *)(c) + 0x20c) & 0x80) != 0)   /* LSW1 +0x200 bit 39 */
#define C_PAD(c)      (*(u8 *volatile *)((u8 *)(c) + 0xbb0))   /* LSW1 ext+0x61c */
#define C_FLAGS_DCC(c) (*(volatile u32 *)((u8 *)(c) + 0xdcc))  /* LSW1 +0xf00 (bits renumbered) */
#define C_FX_FLAGS(c) (*(volatile u32 *)((u8 *)(c) + 0xd54))   /* 0x400000 = force aim (0x167860) */
#define C_FX_TGT(c)   (*(u8 *volatile *)((u8 *)(c) + 0xc40))   /* LSW1 ext+0x69c */
#define C_FX_MODE(c)  (*(volatile u8 *)((u8 *)(c) + 0xd62))    /* LSW1 ext+0x7af: 1 char, 2 object */
#define C_NAVF(c)     (*(volatile float *)((u8 *)(c) + 0x3ac)) /* LSW1 +0x324 (mover f12; MoveAwayFromLastAttacker) */
#define C_NAVPOS(c)   ((u8 *)(c) + 0x40c)                      /* LSW1 +0x3ac */
#define C_NAVROUTE(c) ((u8 *)(c) + 0x3f4)                      /* LSW1 +0x394 */
#define CR_POS(cr)    ((float *)((u8 *)(cr) + 0x130))
#define CR_SPEED(cr)  (*(volatile float *)((u8 *)(cr) + 0x164))   /* LSW1 creature +0x124 */
#define CR_FACE(cr)   (*(float *volatile *)((u8 *)(cr) + 0x1c4))  /* LSW1 creature +0x18c */
#define CR_ROUTE(cr)  ((u8 *)(cr) + 0x13c)                        /* creature's own nav record, 0x18 bytes = LSW1 creature +0xfc */
/* nav location record (LSW1 0x18 bytes at creature +0xfc / char +0x64c; PSP creature +0x13c): graph, edge, side byte,
 * search step u16 +0xc, flags u16 +0xe bit 0 = located (LSW1 dword +0xc & 0x10000, set by 0x20e6d8 = PSP 0xd69d0) */
#define REC_GRAPH(r)  (*(u8 *volatile *)(r))
#define REC_EDGE(r)   (*(u8 *volatile *)((u8 *)(r) + 4))
#define REC_STEP(r)   (*(volatile u16 *)((u8 *)(r) + 0xc))
#define REC_FLAGS(r)  (*(volatile u16 *)((u8 *)(r) + 0xe))
#define CR_FORM(cr)   (*(u8 *volatile *)((u8 *)(cr) + 0x120))     /* LSW1 creature +0xe0 (0xd3fd8 = 0x20a5d0) */
#define CR_FIDX(cr)   (*(volatile u8 *)((u8 *)(cr) + 0x124))      /* LSW1 creature +0xe4 */
#define CR_FLAGS(cr)  (*(volatile u32 *)((u8 *)(cr) + 0x1c8))     /* LSW1 creature +0x190 (0xd9e4c = 0x20fbd8) */

static u8 *cr_char(u8 *cr) { u8 **pp; if (!cr) return 0; pp = *(u8 ***)(cr + 0xac); return pp ? *pp : 0; }
static u32 ai_ctx(void) { return GAME_cur_area ? *(volatile u32 *)(GAME_cur_area + 0x26c) : 0; }

/* LSW1 0x22ab30: first / second player-controlled character of the two player slots */
static u8 *human(int k)
{
    u8 *a = GAMEL1_players[0], *b = GAMEL1_players[1];
    u8 *h1 = (a && C_HUMAN(a)) ? a : 0, *h2 = 0;
    if (h1) { if (b && C_HUMAN(b)) h2 = b; }
    else if (b && C_HUMAN(b)) h1 = b;
    return k ? h2 : h1;
}
static void rumble(float s, u8 *c)            /* LSW1 0x231570 -> PSP 0xfb7fc(strength, pad) */
{
    u8 *pad = c ? C_PAD(c) : 0; bh_args a = BH_ARGS0; bh_ret r;
    if (!pad) return;
    a.f[0] = s; a.i[0] = *(u32 *)pad; bh_call((void *)GAMEL1Q_rumble, &a, &r);
}
static void rumble2(float s, u8 *c)           /* LSW1 0x2315b0 -> PSP 0xfb838 */
{
    u8 *pad = c ? C_PAD(c) : 0; bh_args a = BH_ARGS0; bh_ret r;
    if (!pad) return;
    a.f[0] = s; a.i[0] = *(u32 *)pad; bh_call((void *)GAMEL1Q_rumble2, &a, &r);
}
static void look_at(u8 *c, float *pos)        /* LSW1 0x28fd18(1.0, 0, 0, char, pos, 1) -> PSP 0x167748 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 1.0f; a.i[0] = (u32)c; a.i[1] = (u32)pos; a.i[2] = 1;
    bh_call((void *)GAMEL1Q_lookat, &a, &r);
}
static void moveto(float f12, float f13, u8 *cr, void *pos, void *route, u32 mode)   /* 0xda018 = LSW1 0x213088 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = f12; a.f[1] = f13; a.i[0] = (u32)cr; a.i[1] = (u32)pos; a.i[2] = (u32)route; a.i[3] = mode;
    bh_call((void *)GAMEL1_ai_moveto, &a, &r);
}
/* LSW1 creature speed word ("RUN", "1", ...): gait table 0x25bda8 first, else 0xcbcdc(creature, inst, word) */
static void set_speed(u8 *cr, u8 *inst, const char *w)
{
    s32 (*g)(const char *, u8 *) = GAMEL1Q_gait_fn;
    if (!g || !g(w, cr + 0x10f)) {
        bh_args a = BH_ARGS0; bh_ret r;
        a.i[0] = (u32)cr; a.i[1] = (u32)inst; a.i[2] = (u32)w;
        bh_call((void *)GAMEL1Q_speed_eval, &a, &r);
        CR_SPEED(cr) = r.f0;
    }
}
static float l1_atof(const char *s)
{
    float v = 0.0f, d = 0.0f; int neg = 0;
    if (*s == '-') { neg = 1; s++; }
    for (; *s; s++) {
        if (*s == '.') { d = 1.0f; continue; }
        if (*s < '0' || *s > '9') break;
        if (d != 0.0f) { d *= 0.1f; v += (float)(*s - '0') * d; } else v = v * 10.0f + (float)(*s - '0');
    }
    return neg ? -v : v;
}

/* ---------------- per-creature records ---------------- */
#define FF_AIM_1P   3.0f     /* LSW1 0x369144 */
#define FF_AIM_2P   0.2f     /* LSW1 0x36914c */
#define FF_HOLD     2.0f     /* LSW1 0x369148 / 0x369150 */
#define FF_RELEASE  0.2f     /* 0x3e4ccccd at 0x281718 */
#define FF_HINT     0x26b    /* LSW1 text id 619 */
#define ST_FROZEN   0x1f     /* PSP state = LSW1 0x23 (flags 0xb both; anim slot 5 = LSW1 6; gravity 0.2 both) */
#define COIN_MAX    256
extern u8 GAMEL1Q_pick_radius[], GAMEL1Q_pick_value[];   /* pickup type table, 0x34 per type */
typedef struct {
    u8 *cr, *chr;
    /* ForceFreeze (LSW1 ext +0x648 target, state 0x22, +0x738 / +0x710 / +0x714 timers) */
    u8 *ff_tgt; u8 ff_hold; float ff_aim, ff_t, ff_rel;
    /* coin droid (LSW1 char +0x640 target, +0x648 search start step, +0x64c nav record, +0x1038 & 2, ext +0x140) */
    u8 *coin; u8 can_collect; u8 c_start; u32 studs; u8 rec[0x18];
} l2_ai;
#define L2_MAX_AI 24
static l2_ai g2_ai[L2_MAX_AI];
__attribute__((noinline)) static l2_ai *ai2_at(int i) { return &g2_ai[i]; }
/* LSW1 coin +0x3b: 1 = not on the nav graph (the locator went round every node), 2 = located before, with its node
 * index kept in coin +0x3d. PSP stud records (0x34 bytes) have no room: side arrays by stud index. */
static u8 g2_coin_fl[COIN_MAX], g2_coin_node[COIN_MAX], g2_coin_spare[2];
__attribute__((noinline)) static u8 *coin_fl(int i) { return (i >= 0 && i < COIN_MAX) ? &g2_coin_fl[i] : &g2_coin_spare[0]; }
__attribute__((noinline)) static u8 *coin_node(int i) { return (i >= 0 && i < COIN_MAX) ? &g2_coin_node[i] : &g2_coin_spare[1]; }
static u8 *g2_area; static s32 g2_id = -1; static u8 g2_toggle;   /* LSW1 0x36b974 */

static void ff_fx_off(l2_ai *s)
{
    u8 *c = s->chr;
    if (c && C_FX_TGT(c) == s->ff_tgt && s->ff_tgt) { C_FX_TGT(c) = 0; C_FX_MODE(c) = 0; C_FX_FLAGS(c) &= ~0x400000u; }
}
static void ff_release(l2_ai *s)             /* LSW1 0x2b6894: target state -1, target 0, +0x738 = 0 */
{
    u8 *t = s->ff_tgt;
    ff_fx_off(s);
    if (s->ff_hold && t && C_STATE(t) == ST_FROZEN) C_STATE(t) = -1;
    s->ff_tgt = 0; s->ff_hold = 0; s->ff_aim = 0.0f;
}
static void bind2(void)
{
    u8 *a = GAME_cur_area; s32 id; int i;
    id = a ? *(volatile s32 *)(a + 0x11c) : -1;
    if (a == g2_area && id == g2_id) return;
    for (i = 0; i < L2_MAX_AI; i++) if (ai2_at(i)->cr && ai2_at(i)->ff_tgt) ff_release(ai2_at(i));
    memset(g2_ai, 0, sizeof g2_ai); memset(g2_coin_fl, 0, sizeof g2_coin_fl); memset(g2_coin_node, 0, sizeof g2_coin_node);
    g2_area = a; g2_id = id;
}
static l2_ai *ai2(u8 *cr, int alloc)
{
    int i; l2_ai *fr = 0;
    if (!cr) return 0;
    bind2();
    for (i = 0; i < L2_MAX_AI; i++) { l2_ai *x = ai2_at(i); if (x->cr == cr) return x; if (!x->cr && !fr) fr = x; }
    if (!alloc || !fr) return 0;
    memset(fr, 0, sizeof *fr); fr->cr = cr; fr->chr = cr_char(cr);
    return fr;
}
static l2_ai *ai2_by_char(u8 *chr, int alloc)   /* stud pickup hook: the char's record (creature unknown there) */
{
    int i; l2_ai *fr = 0;
    bind2();
    for (i = 0; i < L2_MAX_AI; i++) { l2_ai *x = ai2_at(i); if (x->chr == chr) return x; if (!x->cr && !x->chr && !fr) fr = x; }
    if (!alloc || !fr) return 0;
    memset(fr, 0, sizeof *fr); fr->chr = chr;
    return fr;
}

/* ======================= ForceFreeze / UsingForceFreeze ======================= */
/* LSW1 0x28fb30: 2 = holding (attacker state 0x22), 1 = target set (aiming), 0 = none */
float l1c2_using_ff_c(void *res, u8 *cr) { l2_ai *s = ai2(cr, 0); (void)res; return !s ? 0.0f : s->ff_hold ? 2.0f : s->ff_tgt ? 1.0f : 0.0f; }

/* LSW1 0x2ca048 */
int l1a2_force_freeze_c(u8 *cr, char **argv, int argc, int first, u8 *inst)
{
    l2_ai *s; u8 *t;
    (void)inst;
    if (!cr || !cr_char(cr) || !(s = ai2(cr, 1))) return 1;
    s->chr = cr_char(cr);
    if (first) {
        int i; u8 *h2 = human(1);
        g2_toggle = (u8)(g2_toggle == 0);
        t = (h2 && g2_toggle) ? h2 : human(0);
        for (i = 0; i < argc; i++) {
            char *c = GAMEL1_stristr(argv[i], "character");
            if (c) t = GAMEL1_char_by_name(ai_ctx(), c + 10);
        }
        /* LSW1 0x28fb58: only when not already holding and no target; 1P hint 0x26b (once) */
        if (!s->ff_hold && !s->ff_tgt) {
            s->ff_tgt = t;
            if (t && !human(1)) l1_hint_show(FF_HINT, 0);
        }
    }
    t = s->ff_tgt;
    if (!t) return 1;
    moveto(C_NAVF(t), 0.75f, cr, C_NAVPOS(t), C_NAVROUTE(t), 2);
    CR_FACE(cr) = C_POS(t);
    return 0;
}

/* LSW1 0x281718 for one attacker (runs in the char update there; here once per frame) */
static void ff_step(l2_ai *s, float dt)
{
    u8 *a = s->chr, *t = s->ff_tgt;
    if (!a || !(s->chr = cr_char(s->cr)) || s->chr != a) { ff_release(s); return; }
    /* a hit on the attacker (and every other state cancel) ends the freeze through l1c2_cancel_hook below */
    if (!t) { s->ff_aim = 0.0f; return; }
    if (C_DEAD(t) || C_DEAD(a)) { ff_release(s); return; }          /* 0x230d18(attacker) */
    C_FX_FLAGS(a) |= 0x400000u; C_FX_TGT(a) = t; C_FX_MODE(a) = 1;    /* ext +0x7d6 = 1, +0x69c = t, +0x7af = 1 */
    look_at(a, C_POS2(t));
    if (s->ff_hold) {
        rumble((float)(GAMEL1Q_rand16() & 0xffff) * 9.155414e-06f, t);
        if (s->ff_rel > 0.0f) {
            s->ff_rel -= dt;
            if (s->ff_rel > 0.0f) return;
            if (GAMEL1Q_damage(a, t, 1, 0) == 2) { rumble(0.7f, t); rumble2(0.1f, t); }   /* 0x25bcc0 / 0x25cc70 */
            ff_fx_off(s);
            if (C_STATE(t) == ST_FROZEN) C_STATE(t) = -1;
            s->ff_tgt = 0; s->ff_hold = 0; s->ff_aim = 0.0f;
            return;
        }
        s->ff_t += dt;
        if (s->ff_t < FF_HOLD && !C_DEAD(t) && C_STATE(t) == ST_FROZEN) return;
        s->ff_rel = FF_RELEASE;
        return;
    }
    rumble((float)(GAMEL1Q_rand16() & 0xffff) * 6.103609e-06f, t);
    s->ff_aim += dt;
    if (s->ff_aim < (human(1) ? FF_AIM_2P : FF_AIM_1P)) return;
    if (!C_GROUND(a)) return;
    {
        s8 st = C_STATE(a); u16 *fl = GAMEL1Q_state_flags;
        if (!(st == -1 || st == 6 || st == 7 || (fl && st >= 0 && (fl[(int)st] & 4)))) return;
    }
    if (!(C_GROUND(t) || C_D69(t) == 1)) return;
    s->ff_hold = 1; s->ff_t = 0.0f; s->ff_rel = 0.0f;
    GAMEL1Q_state_cancel(t, 0);                                  /* 0x2b66b8(target, 0) */
    C_STATE(t) = ST_FROZEN; C_D69(t) = 0;                        /* target state 0x23, ext +0x7c7 = 0 */
    if (l1_hint_current() == FF_HINT) l1_hint_cancel();
}

/* LSW1 0x2b66b8(char, flag) "cancel the current state" ends with ext +0x648 = 0 on EVERY path (0x2b68fc..0x2b6908),
 * so any state cancel of a ForceFreeze attacker drops its target; its case for attacker state 0x22 (0x2b6894, the
 * hold) first sets the target's state to -1 and clears ext +0x738. Callers: the hit 0x25bcc0 (flag 1), kill 0x25abb8,
 * type change 0x228a60, 0x229aa0, 0x230d18, 0x23f2b0, 0x23f8d8, 0x27fba8, 0x280278.
 * PSP twin 0x1a73b4 (same jump table on the state byte, first case = same camera call + part flag loop): the PSP
 * has no state 0x22 and no +0x648, so the cancel is done here. hook 0x1a73b4 (function entry): regs[4] = a0 = char. */
void l1c2_cancel_hook(u32 *regs)
{
    u8 *c = (u8 *)regs[4]; int i;
    if (!c) return;
    for (i = 0; i < L2_MAX_AI; i++) {
        l2_ai *s = ai2_at(i); u8 *t;
        if (!s->cr || s->chr != c || !(t = s->ff_tgt)) continue;
        ff_fx_off(s);
        if (s->ff_hold) C_STATE(t) = -1;                         /* 0x2b6894: target state -1 (not tested first) */
        s->ff_tgt = 0; s->ff_hold = 0; s->ff_aim = 0.0f; s->ff_rel = 0.0f;
    }
}
/* LSW1 0x25bcc0, just before its 0x2b66b8(victim, 1): no second player and the victim is holding (state 0x22) ->
 * hint 0x26b marked complete, and cancelled if it is the one showing. PSP twin of that call: `jal 0xf7e0c(victim, 0)`
 * at 0x137ecc in 0x137694 (0xf7e0c -> 0x1a73b4), behind the same invulnerability gates. wrap PRE: regs[4] = victim. */
volatile u32 lsw1_hit_victim, lsw1_hit_by;   /* last hit through here: victim, attacker (s4, 0 = none) - Vader_C's ending */
void l1c2_hit_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[4]; int i;
    lsw1_hit_victim = regs[4]; lsw1_hit_by = regs[20];
    if (!c || human(1)) return;
    for (i = 0; i < L2_MAX_AI; i++) {
        l2_ai *s = ai2_at(i);
        if (s->cr && s->chr == c && s->ff_tgt && s->ff_hold) {
            l1_hint_complete(FF_HINT);
            if (l1_hint_current() == FF_HINT) l1_hint_cancel();
            return;
        }
    }
}

/* ======================= SetDefensive (LSW1 0x2c9158) ======================= */
/* LSW1: +0xf00 |= 4, "false" clears it. Nothing in LSW1 reads bit 2 (report: scan of every +0xf00 load), so the
 * faithful PSP effect is none. Not aliased to CanDefend (PSP +0xdcc & 2), which would make Dooku/Grievous/Obi-Wan
 * block - LSW1 never did. */
int l1a2_set_defensive_c(u8 *cr, char **argv, int argc, int first, u8 *inst) { (void)cr; (void)argv; (void)argc; (void)first; (void)inst; return 1; }

/* ======================= coin droid ======================= */
/* PSP level stud list 0 (LSW1 area+0x6bc / +0x6d4 = list 0 "Coin_Silver"): area+0x10d8 / +0x1100, 0x34-byte records,
 * position float[3] at 0, active +0x2e (LSW1 +0x39), type +0x32 (LSW1 +0x3e). Proof: 0xf5090 -> 0x1d3988. */
#define STUD_LIST(a)  (*(u8 *volatile *)((a) + 0x10d8))
#define STUD_COUNT(a) (*(volatile s32 *)((a) + 0x1100))
#define STUD_ACTIVE(p) (*(volatile s8 *)((p) + 0x2e))

int l1a2_can_collect_c(u8 *cr, char **argv, int argc, int first, u8 *inst)   /* LSW1 0x2cd090: +0x1038 |= 2 */
{
    l2_ai *s; int i; (void)inst;
    if (!cr || !cr_char(cr) || !first || !(s = ai2(cr, 1))) return 1;
    s->can_collect = 1;
    for (i = 0; i < argc; i++) {
        if (GAMEL1_stricmp(argv[i], "TRUE") == 0) s->can_collect = 1;
        else if (GAMEL1_stricmp(argv[i], "FALSE") == 0) s->can_collect = 0;
    }
    return 1;   /* LSW1 never reads +0x1038 & 2 (all +0x1038 accesses checked); RESTORED here: droid_collect below */
}
float l1c2_collected_c(void *res, u8 *cr)            /* LSW1 0x2c7be8: (float)(u32) ext +0x140 */
{
    l2_ai *s; u8 *c = cr_char(cr); (void)res;
    if (!c) return 0.0f;
    s = ai2_by_char(c, 0);
    return s ? (float)s->studs : 0.0f;
}
int l1a2_dump_collect_c(u8 *cr, char **argv, int argc, int first, u8 *inst)   /* LSW1 0x2ca6b0: ext +0x140 = 0 */
{
    l2_ai *s; u8 *c = cr_char(cr); (void)argv; (void)argc; (void)first; (void)inst;
    if (c && (s = ai2_by_char(c, 0)) != 0) s->studs = 0;
    return 1;
}
/* LSW1 0x2d0120 adds a stud's value to ext+0x140 of a non-player collector; PSP 0x1d01b0 returns at once for chars
 * with +0x290 == -1. wrap of jal 0x1d01b0 at 0x111df4 (dynamic studs vs every char, = LSW1 0x23f2b0 -> 0x2d0120). */
void l1c2_stud_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[5]; l2_ai *s;
    if (!c || C_SLOTIDX(c) != -1) return;
    if ((s = ai2_by_char(c, 1)) != 0) s->studs += regs[6];
}
static int coin_index(u8 *a, u8 *p) { u8 *l = STUD_LIST(a); return (l && p >= l) ? (int)((u32)(p - l) / 0x34u) : -1; }

/* LSW1 0x20f038(ctx, pos, rec, 0, 1): the nav LOCATOR (not a route planner). It clears the located flag, tests the
 * record's edge and the edges of its two nodes, then one more node (rec step, which it advances by one modulo the
 * graph's node count, byte graph +0x10); 0x20e6d8 sets the flag when an edge holds the position. No return value.
 * PSP twin 0xd79e4(ctx, char, nav block, n, 1): same body on a nav block whose record is at +0x13c. Set up as the
 * PSP's own locator for a bare position does (0x1f58dc: zeroed char 0x2b8 with the position at +0x6c and the block at
 * +4, zeroed block 0x1f0 with the position at +0x130), but with LSW1's n = 1 and the caller's record carried over. */
void l1_nav_locate1(u32 ctx, const float *pos, u8 *rec)
{
    static u8 fc[0x2b8] __attribute__((aligned(4))), nb[0x1f0] __attribute__((aligned(4)));
    bh_args a = BH_ARGS0; bh_ret r; int k; u8 *g = 0, occ[0x20];
    if (ctx && *(u8 *volatile *)(ctx + 0xc) && **(u8 *volatile *)(ctx + 0xc)) g = *(u8 *volatile *)(*(u8 *volatile *)(ctx + 0xc) + 8);
    REC_FLAGS(rec) &= ~1u;
    if (!g) return;
    if (REC_GRAPH(rec) != g) memset(rec, 0, 0x18);              /* LSW1: graph = g, edge 0, step 0 (PSP 0xd5f18 fills it) */
    memset(fc, 0, sizeof fc); memset(nb, 0, sizeof nb);
    for (k = 0; k < 3; k++) { ((float *)(fc + 0x6c))[k] = pos[k]; ((float *)(nb + 0x130))[k] = pos[k]; }
    *(u8 **)(fc + 4) = nb;
    nb[0x10c] = 0xff;                                            /* path category: any (LSW1 passes 0xff; 0 = only edges of category 0) */
    for (k = 0; k < 0x18; k++) nb[0x13c + k] = rec[k];
    a.i[0] = ctx; a.i[1] = (u32)fc; a.i[2] = (u32)nb; a.i[3] = 1; a.i[4] = 1;
    l1_nav_occ(g, occ, 0);                                       /* LSW1's locator does not mark the node as held (lsw1_cmds.c) */
    bh_call((void *)GAMEL1Q_nav_search, &a, &r);
    l1_nav_occ(g, occ, 1);
    for (k = 0; k < 0x18; k++) rec[k] = nb[0x13c + k];
}

/* where a search begins: at the AI's own place on the graph, not yet located, else at the start of the graph (LSW1 0x2be3e8-0x2be454
 * for a stud, 0x2be6a4-0x2be71c for a door pad) */
void l1_nav_start(u32 ctx, const u8 *cr, u8 *rec)
{
    int k; u8 *own = CR_ROUTE(cr), *g = 0;
    if (ctx && *(u8 *volatile *)(ctx + 0xc)) g = *(u8 *volatile *)(*(u8 *volatile *)(ctx + 0xc) + 8);
    if (!(REC_FLAGS(own) & 1) || REC_GRAPH(own) != g) { memset(rec, 0, 0x18); return; }
    for (k = 0; k < 0x18; k++) rec[k] = own[k];
    REC_FLAGS(rec) &= ~1u;
}

/* LSW1 0x2be1f0. With a target (char +0x640) that is not flagged unreachable: 1 once its record is located; else one
 * locator step; located -> coin +0x3b |= 2, coin +0x3d = first node of the edge, return 1; step back at the value it
 * started from (char +0x648: every node tried) -> coin +0x3b |= 1 and the target is dropped; else 0.
 * Then (no target, or it was just dropped or is flagged) the nearest active, unflagged silver stud is taken (radius
 * FLT_MAX at 0x3d00f8; list walked from its first record, strict <): record = the creature's own located record
 * with the flag cleared (same graph), else zero; a stud located before restarts at its kept node with edge 0 (the
 * flag is left as it is, as LSW1). Returns 0 that frame. */
float l1c2_located_c(void *res, u8 *cr)
{
    l2_ai *s; u8 *c = cr_char(cr), *a = GAME_cur_area, *l, *t; int i; float bd = 3.4028235e38f, tmp[3]; u32 ctx;
    (void)res;
    if (!c || !a || !(s = ai2(cr, 1))) return 0.0f;
    s->chr = c; ctx = ai_ctx();
    if (s->coin && !STUD_ACTIVE(s->coin)) s->coin = 0;           /* restored feature: somebody else took it (LSW1 keeps it) */
    if ((t = s->coin) != 0) {
        int k = coin_index(a, t);
        if (!(*coin_fl(k) & 1)) {
            if (REC_FLAGS(s->rec) & 1) return 1.0f;
            l1_nav_locate1(ctx, (float *)t, s->rec);
            if (REC_FLAGS(s->rec) & 1) {
                *coin_fl(k) |= 2;
                *coin_node(k) = REC_EDGE(s->rec) ? *(volatile u8 *)(REC_EDGE(s->rec) + 0x10) : 0;   /* LSW1 edge byte 0 */
                return 1.0f;
            }
            if ((u16)s->c_start != REC_STEP(s->rec)) return 0.0f;
            *coin_fl(k) |= 1; s->coin = 0;
        }
    }
    l = STUD_LIST(a);
    if (!l) return 0.0f;
    for (i = 0; i < STUD_COUNT(a); i++) {
        u8 *p = l + i * 0x34; float d;
        if (!STUD_ACTIVE(p) || (*coin_fl(i) & 1)) continue;
        d = GAMEL1_dist2(C_POS2(c), (float *)p, tmp);
        if (!(d < bd)) continue;
        bd = d; s->coin = p;
        if (!(*coin_fl(i) & 2)) l1_nav_start(ctx, cr, s->rec);
        else { REC_EDGE(s->rec) = 0; REC_STEP(s->rec) = *coin_node(i); }
        s->c_start = (u8)REC_STEP(s->rec);
    }
    return 0.0f;
}
/* RESTORED FEATURE (owner's decision 2026-12-09; NOT in the shipped LSW1, docs: RESTORED_FEATURES.md).
 * LSW1 has the whole droid routine - find a stud, run to it, CanCollectCoins, carry it (runCarry) to the recycle bin,
 * DumpCollectables - and 0x2d0120 even counts a stud's value for an AI character, but the collector 0x2d0558 is only
 * called for characters with +0x200 bit 39 (player slots) and the CanCollectCoins bit is never read. So the droid
 * stands on the stud for ever. Here the bit does what its name says: while GoToCollectable runs for a character whose
 * script said CanCollectCoins, the silver stud it is heading for is taken once it is within the engine's pickup radius
 * (type table). Not the engine's test 0x1d19cc: that one also wants stud +0x30, which is 0 until
 * the stud has been set up for the player, so a droid working out of view would wait again.
 * Stud inactive, value to the AI total (= LSW1 ext +0x140), no sound, as 0x2d0120 does for an AI. Only Negotiations_A's pkdroid.scp uses it; nothing runs for any other character. */
volatile u32 l1c2_droid_studs;                               /* test: studs taken */
static int droid_collect(l2_ai *s, u8 *c)
{
    float *q, *o, dx, dy, dz, r = *(volatile float *)GAMEL1Q_pick_radius;        /* silver: 0.45 */
    if (!s->can_collect || !c || !s->coin || !STUD_ACTIVE(s->coin)) return 0;
    q = (float *)s->coin; o = C_POS2(c);
    dx = q[0] - o[0]; dy = q[1] - o[1]; dz = q[2] - o[2];
    if (dx * dx + dz * dz > r * r || dy > 1.0f || dy < -1.0f) return 0;
    *(volatile u8 *)(s->coin + 0x2e) = 0;
    s->studs += *(volatile u32 *)GAMEL1Q_pick_value;                             /* silver: 10 */
    s->coin = 0; REC_FLAGS(s->rec) &= ~1u; l1c2_droid_studs++;
    return 1;
}
/* LSW1 0x2ca5b8: speed from the args, then mover mode 1 to the stud with the stud's nav record (f12 0, f13 0);
 * never finishes */
int l1a2_goto_collect_c(u8 *cr, char **argv, int argc, int first, u8 *inst)
{
    l2_ai *s; int i;
    if (!cr || !cr_char(cr) || !(s = ai2(cr, 1))) return 1;
    if (first) for (i = 0; i < argc; i++) set_speed(cr, inst, argv[i]);
    if (droid_collect(s, cr_char(cr))) return 0;                /* restored feature, see above */
    if (s->coin) moveto(0.0f, 0.0f, cr, s->coin, s->rec, 1);    /* 0x213088(0, 0, cr, coin, char +0x64c, 1) */
    return 0;
}

/* ======================= SetFormationCommander (LSW1 0x2cb4d8) ======================= */
int l1a2_formation_cmdr_c(u8 *cr, char **argv, int argc, int first, u8 *inst)
{
    u8 *c = cr_char(cr), *f; u32 cnt, cols; s16 t, nt;
    (void)argv; (void)argc; (void)first; (void)inst;
    if (!c || !(f = CR_FORM(cr))) return 1;
    cnt = f[7]; cols = f[8];
    if ((u32)CR_FIDX(cr) != cnt - 1) return 1;
    if (cols != 1) { if (cols == 0 || cnt % cols != 1) return 1; }
    CR_FLAGS(cr) |= 0x1000000u;                                  /* commander slot (0xd9e4c) */
    /* LSW1 types 2 battledroid / 0x40 security / 0x41 geonosian -> 0x3f BattleDroid_Commander, 0x65 clone_ep3 ->
     * 0x67 clone_ep3_sand; the converted levels spawn the LSW2 ids (chars_lsw1.json lsw2_id): 62/65/64 -> 63, 82 -> 84 */
    t = C_TYPE(c);
    if (t == 62 || t == 65 || t == 64) nt = 63;
    else if (t == 82) nt = 84;
    else return 1;
    GAMEL1Q_chtype(c, nt, t);                                    /* 0x100b30 = LSW1 0x228a60 (keeps hp: reset below) */
    if (C_TYPE(c) == nt) {
        u8 *def = *(u8 **)(*(u8 **)(c + 100) + 0x20);            /* hp = def +0xf4 (LSW1 def +0xa6) */
        C_HPMAX(c) = def[0xf4]; C_HP(c) = def[0xf4];
    }
    return 1;
}

/* BoulderSection (LSW1 0x24ca38): kb2_boulder_section_c in lsw1_setpiece.c */

/* ======================= Dooku_C and Maul_A (LSW1 episode_ii/chapter_07, episode_i/chapter_07) ======================= */
float l1c2_using_fl_c(void *res, u8 *cr) { (void)res; return lsw1_lightning_on(cr_char(cr)) ? 1.0f : 0.0f; }
int l1a2_fl_target_c(u8 *cr, char **argv, int argc, int first, u8 *inst)      /* "character=" who does it, "target=" at whom */
{
    u8 *c = cr_char(cr), *t = 0; int i; char *a;
    (void)inst;
    if (!first) return 1;
    for (i = 0; i < argc; i++) {
        if ((a = GAMEL1_stristr(argv[i], "character=")) != 0) c = GAMEL1_char_by_name(ai_ctx(), a + 10);
        else if ((a = GAMEL1_stristr(argv[i], "target=")) != 0) t = GAMEL1_char_by_name(ai_ctx(), a + 7);
    }
    if (c && t) lsw1_lightning_target(c, t);
    return 1;
}
int l1a2_remove_thrown_c(u8 *cr, char **argv, int argc, int first, u8 *inst)  /* 0x2cb5d8 */
{
    (void)cr; (void)argv; (void)argc; (void)first; (void)inst;
    lsw1_remove_thrown(); return 1;
}
int l1a2_end_looping_c(u8 *cr, char **argv, int argc, int first, u8 *inst)    /* 0x2cce60: the animation runs to its end and stays there */
{
    u8 *g, *grp, *o, *an; int n;
    (void)cr; (void)inst;
    if (!first || argc < 1 || !GAME_cur_area || !(g = GAMEL1_gizmo_find(GAME_cur_area, argv[argc - 1]))) return 1;
    if (!(grp = *(u8 *volatile *)(g + 0x20))) return 1;
    for (n = grp[0xf], o = *(u8 *volatile *)(grp + 0x14); o && n > 0; n--, o += 0x1c)
        if ((an = *(u8 *volatile *)(o + 0xc)) != 0) *(volatile u32 *)(an + 0x50) = (*(volatile u32 *)(an + 0x50) | 1) & ~0x1cu;
    return 1;
}

/* LSW1 0x2c6c80. PSP creature -> character: *(*(creature + 0xac)) (IAmA 0x1b63dc); the definition's name is looked up as
 * IAmA does (its resolver 0x1b6354 gives the type index the character carries at +0xf22). */
float l1c2_iam_c(u32 aictx, u8 *cr, const char *arg, u8 *resolved)
{
    u8 *h, *ch; s32 t;
    if (!cr || !(h = *(u8 *volatile *)(cr + 0xac)) || !(ch = *(u8 *volatile *)h)) return 0.0f;
    if (resolved && ch == resolved) return 1.0f;
    if (!arg || !aictx) return 0.0f;
    t = GAMEL1_iama_resolve(aictx, arg);
    return t >= 0 && (C_TYPE(ch) == t || *(volatile s16 *)(ch + 0xf64) == t) ? 1.0f : 0.0f;   /* +0xf64: an LSW1 copy counts as its original (lsw1_moves.c) */
}

/* LSW1 0x2c7f28 StuckTime: the creature's character's stuck timer (LSW1 char +0x1e4, PSP +0x1e8: both engines raise it by
 * dt while the character wants to move but is slower than 0.707, else lower it to 0 - LSW1 0x22d2a0 / PSP 0x104328).
 * The PSP registers no StuckTime, so the parser dropped the lines (Vader_B blasts out without being stuck, Rescue_A/B);
 * LSW1's scripts get it as L1StuckTime (lsw1_install script_words), LSW2's own Vader_B keeps the PSP's behaviour. */
float l1c2_stuck_c(void *res, u8 *cr)
{
    u8 *h, *ch; (void)res;
    if (!cr || !(h = *(u8 *volatile *)(cr + 0xac)) || !(ch = *(u8 *volatile *)h)) return 0.0f;
    return *(volatile float *)(ch + 0x1e8);
}

/* ======================= per frame / registration ======================= */
void l1cmd2_frame(void)
{
    int i; float dt = GAME_dt;
    bind2();
    for (i = 0; i < L2_MAX_AI; i++) {
        l2_ai *s = ai2_at(i);
        if (s->cr && (s->ff_tgt || s->ff_hold)) ff_step(s, dt);
    }
}

int l1cmd2_add_conds(void *tab, int n, int max)
{
    l1c2_cond *t = (l1c2_cond *)tab;
#define C(nm, ev) do { if (n < max) { t[n].name = (nm); t[n].eval = (void *)(ev); t[n].resolve = 0; n++; } } while (0)
    C("UsingForceFreeze", l1c2_using_ff);
    C("CollectedCount", l1c2_collected);
    C("LocatedCollectable", l1c2_located);
    C("UsingForceLightning", l1c2_using_fl);
    C("L1StuckTime", l1c2_stuck);
    if (n < max) { t[n].name = "L1IAm"; t[n].eval = (void *)l1c2_iam; t[n].resolve = (void *)GAMEL1_char_by_name; n++; }
#undef C
    return n;
}
int l1cmd2_add_acts(void *tab, int n, int max)
{
    l1c2_act *t = (l1c2_act *)tab;
#define A(nm, f_) do { if (n < max) { t[n].name = (nm); t[n].fn = (void *)(f_); n++; } } while (0)
    A("ForceFreeze", l1a2_force_freeze);
    A("SetDefensive", l1a2_set_defensive);
    A("CanCollectCoins", l1a2_can_collect);
    A("GoToCollectable", l1a2_goto_collect);
    A("DumpCollectables", l1a2_dump_collect);
    A("SetFormationCommander", l1a2_formation_cmdr);
    A("SetTableLocator", l1a2_set_table);          /* lsw1_crowd.c: the Diner */
    A("SetCounterLocator", l1a2_set_counter);
    A("CallDexter", l1a2_call_dexter);
    A("SetForceLightningTarget", l1a2_fl_target);
    A("EndLoopingAnimation", l1a2_end_looping);
    A("RemoveThrownForceObjects", l1a2_remove_thrown);
    /* BoulderSection: lsw1_setpiece.c (kb2_boulder_section, drives the real Kashyyyk_D boulders) */
#undef A
    return n;
}

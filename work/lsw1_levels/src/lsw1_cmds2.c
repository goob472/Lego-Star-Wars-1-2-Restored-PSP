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
 *   BoulderSection                  LSW1 0x24ca38 (Kashyyyk_D party.scp / freeplay.scp).
 * Script ABI: lsw1_cmds2_thunks.S (condition impl(resolved, creature); action impl(creature, argv, argc, first, inst)). */
#include "lsw1_area.h"
#include "lsw1_cmds2.h"
#include "lsw1_hud.h"

extern u8 *volatile GAMEL1_pchar[2];
extern int GAMEL1_stricmp(const char *a, const char *b);
extern char *GAMEL1_stristr(const char *s, const char *sub);
extern u8 *GAMEL1_char_by_name(u32 aictx, const char *name);
extern float GAMEL1_dist2(const float *a, const float *b, float *tmp3);
extern char GAMEL1_ai_moveto[];
/* game_syms_cmds2.txt */
extern char GAMEL1Q_lookat[], GAMEL1Q_rumble[], GAMEL1Q_rumble2[], GAMEL1Q_speed_eval[];
extern u32 GAMEL1Q_rand16(void);
extern s32 GAMEL1Q_damage(u8 *attacker, u8 *victim, s32 amount, u32 flags);
extern void GAMEL1Q_state_cancel(u8 *chr, u32 flag);
extern s32 GAMEL1Q_chtype(u8 *chr, s32 newtype, s32 oldtype);
extern s32 (*volatile GAMEL1Q_gait_fn)(const char *word, u8 *out);
extern u16 *volatile GAMEL1Q_state_flags;
extern char l1c2_using_ff[], l1c2_collected[], l1c2_located[];
extern char l1a2_force_freeze[], l1a2_set_defensive[], l1a2_can_collect[], l1a2_goto_collect[], l1a2_dump_collect[];
extern char l1a2_formation_cmdr[], l1a2_boulder[];
void *memset(void *, int, unsigned);

u8 *volatile l1_kd_boulder[3];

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
#define CR_ROUTE(cr)  ((u8 *)(cr) + 0x13c)                        /* creature's own nav record (MoveForward 0x1c7420) */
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
#define COIN_MAX    64
typedef struct {
    u8 *cr, *chr;
    /* ForceFreeze (LSW1 ext +0x648 target, state 0x22, +0x738 / +0x710 / +0x714 timers) */
    u8 *ff_tgt; u8 ff_hold; u8 ff_hp; float ff_aim, ff_t, ff_rel;
    /* coin droid (LSW1 char +0x640 target, +0x644, +0x1038 & 2, ext +0x140) */
    u8 *coin; u8 can_collect; u32 studs; float c_best, c_still;
    /* BoulderSection (LSW1 creature +0xa8 boulder_range, +0xac attack_time, instance +0x40) */
    float b_range, b_attack, b_t;
} l2_ai;
#define L2_MAX_AI 24
static l2_ai g2_ai[L2_MAX_AI];
__attribute__((noinline)) static l2_ai *ai2_at(int i) { return &g2_ai[i]; }
static u8 g2_coin_bad[COIN_MAX];             /* LSW1 coin +0x3b & 1 (route failed): PSP stud records have no room */
__attribute__((noinline)) static u8 *coin_bad(int i) { return &g2_coin_bad[i]; }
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
    memset(g2_ai, 0, sizeof g2_ai); memset(g2_coin_bad, 0, sizeof g2_coin_bad);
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
    if (fr->chr) fr->ff_hp = C_HP(fr->chr);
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
    u8 *a = s->chr, *t = s->ff_tgt; u8 hp;
    if (!a || !(s->chr = cr_char(s->cr)) || s->chr != a) { ff_release(s); return; }
    /* a hit on the attacker cancels its state (0x25bcc0 -> 0x2b66b8(attacker, 1)): hold -> 0x2b6894, aim -> target 0.
     * PSP has no attacker state 0x22 to cancel: a hit is seen as a hit-point drop (UNVERIFIED equivalence). */
    hp = C_HP(a);
    if (hp < s->ff_hp && t) {
        if (s->ff_hold && !human(1)) { l1_hint_complete(FF_HINT); if (l1_hint_current() == FF_HINT) l1_hint_cancel(); }
        ff_release(s); s->ff_hp = hp; return;
    }
    s->ff_hp = hp;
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
#define COIN_NOPROGRESS_T 2.0f   /* stand-in for LSW1's route-planner failure (0x20f038) - see report, UNVERIFIED */

int l1a2_can_collect_c(u8 *cr, char **argv, int argc, int first, u8 *inst)   /* LSW1 0x2cd090: +0x1038 |= 2 */
{
    l2_ai *s; int i; (void)inst;
    if (!cr || !cr_char(cr) || !first || !(s = ai2(cr, 1))) return 1;
    s->can_collect = 1;
    for (i = 0; i < argc; i++) {
        if (GAMEL1_stricmp(argv[i], "TRUE") == 0) s->can_collect = 1;
        else if (GAMEL1_stricmp(argv[i], "FALSE") == 0) s->can_collect = 0;
    }
    return 1;   /* LSW1 never reads +0x1038 & 2 (all +0x1038 accesses checked): kept for completeness only */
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

/* LSW1 0x2be1f0: nearest active, not route-failed silver stud (radius FLT_MAX at 0x3d00f8). LSW1 returns 1 once the
 * nav route to it exists; PSP movers route themselves, so 1 = a target is held (route planning not ported). */
float l1c2_located_c(void *res, u8 *cr)
{
    l2_ai *s; u8 *c = cr_char(cr), *a = GAME_cur_area, *l, *best = 0; int i, n; float bd = 3.4028235e38f, tmp[3];
    (void)res;
    if (!c || !a || !(s = ai2(cr, 1))) return 0.0f;
    s->chr = c;
    if (s->coin) return 1.0f;   /* LSW1 keeps its target even after a player took the stud (+0x39 not re-checked) */
    l = STUD_LIST(a); n = STUD_COUNT(a);
    if (!l) return 0.0f;
    for (i = 0; i < n; i++) {
        u8 *p = l + i * 0x34; float d;
        if (!STUD_ACTIVE(p) || (i < COIN_MAX && *coin_bad(i))) continue;
        d = GAMEL1_dist2(C_POS2(c), (float *)p, tmp);
        if (d < bd) { bd = d; best = p; }
    }
    if (best) { s->coin = best; s->c_best = 3.4028235e38f; s->c_still = 0.0f; }
    return 0.0f;   /* LSW1: the frame a target is chosen it returns 0 (route not yet planned) */
}
/* LSW1 0x2ca5b8: speed from the args, then mover mode 1 to the stud (f12 0, f13 0); never finishes */
int l1a2_goto_collect_c(u8 *cr, char **argv, int argc, int first, u8 *inst)
{
    l2_ai *s; int i;
    if (!cr || !cr_char(cr) || !(s = ai2(cr, 1))) return 1;
    if (first) for (i = 0; i < argc; i++) set_speed(cr, inst, argv[i]);
    if (!s->coin) return 0;
    {   /* route-failure stand-in: no progress for COIN_NOPROGRESS_T s while > 0.5 away -> blacklist (LSW1 +0x3b |= 1) */
        float tmp[3], d = GAMEL1_dist2(CR_POS(cr), (float *)s->coin, tmp);
        if (d < s->c_best - 0.0025f) { s->c_best = d; s->c_still = 0.0f; }
        else if (d > 0.25f && (s->c_still += GAME_dt) > COIN_NOPROGRESS_T) {
            int k = coin_index(GAME_cur_area, s->coin);
            if (k >= 0 && k < COIN_MAX) *coin_bad(k) = 1;
            s->coin = 0; return 0;
        }
    }
    {   /* LSW1 0x2ca5b8 passes the stud's located nav record (0x20f038 -> chr+0x64c) to the mover; the PSP locator is
         * 0x1f58dc (audit). Located: route over the nav mesh. Not located (stud off the converted mesh): the creature's
         * own record as before, with the no-progress timer above as the give-up rule. */
        extern s32 GAMEL1_nav_locate(u8 *ter, float *pos, u8 *rec, float *outpos);
        static u8 rec[0x18]; int k; u8 *ar = GAME_cur_area;
        for (k = 0; k < 0x18; k++) rec[k] = 0;
        if (ar && *(u8 *volatile *)(ar + 0x26c)) GAMEL1_nav_locate(*(u8 *volatile *)(ar + 0x26c), (float *)s->coin, rec, 0);
        moveto(0.0f, 0.0f, cr, s->coin, (*(volatile u16 *)(rec + 0xe) & 1) ? rec : CR_ROUTE(cr), 1);
    }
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

/* ======================= BoulderSection (LSW1 0x24ca38) ======================= */
int l1a2_boulder_c(u8 *cr, char **argv, int argc, int first, u8 *inst)
{
    l2_ai *s; u8 *c = cr_char(cr), *best = 0; int i; float bd, tmp[3];
    if (!c || !(s = ai2(cr, 1))) return 1;
    if (first) {
        s->b_range = 1.0f; s->b_attack = 1.0f;
        for (i = 0; i < argc; i++) {
            char *w;
            if ((w = GAMEL1_stristr(argv[i], "boulder_range=")) != 0) s->b_range = l1_atof(w + 14);
            else if ((w = GAMEL1_stristr(argv[i], "attack_time=")) != 0) s->b_attack = l1_atof(w + 12);
            else set_speed(cr, inst, argv[i]);
        }
    }
    /* LSW1 DAT_00360788 branch (pad |= 5 every 0.5 s) is not taken in play (0x360788 = 0: demo/attract only) */
    C_FLAGS_DCC(c) |= 4;                                         /* +0xf00 |= 8 = KeepWeaponOut (PSP 0x1c4500) */
    bd = s->b_range * s->b_range;
    for (i = 0; i < 3; i++) {
        u8 *b = l1_kd_boulder[i]; float d;
        if (b && (d = GAMEL1_dist2(C_POS2(c), (float *)(b + 0x30), tmp)) < bd) { bd = d; best = b; }
    }
    if (!best) {
        u8 *p = GAMEL1_pchar[0];                                 /* LSW1 *(aictx+0x1380)+4: the player (UNVERIFIED) */
        if (p) moveto(C_NAVF(p), CR_SPEED(cr), cr, C_NAVPOS(p), C_NAVROUTE(p), 1);
    } else {
        u8 *pad = C_PAD(c);
        CR_FACE(cr) = (float *)(best + 0x30);
        if (pad) *(volatile u32 *)(pad + 8) |= 0x80;             /* ext+0x61c +8 |= 0x80 (same pad bits on PSP) */
    }
    return 0;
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
    /* BoulderSection: lsw1_setpiece.c (kb2_boulder_section, drives the real Kashyyyk_D boulders) */
#undef A
    return n;
}

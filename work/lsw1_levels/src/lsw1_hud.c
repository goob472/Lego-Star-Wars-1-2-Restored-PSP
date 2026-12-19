/* lsw1_hud.c - LSW1's HUD layer on the LSW2 PSP engine (see lsw1_hud.h, work/lsw1_areacode/port_jedib_hud.md).
 *  - boss hearts      LSW1 0x261a88 -> PSP 0x13fc14 (through bh_call: 16-aligned sp for its VFPU stack matrices)
 *  - portrait rows    LSW1 0x261b28 -> PSP 0x13fd9c; users: Retake_G guards (0x254618), Kashyyyk_A wookies
 *                     (0x255d00), Jedi_B objectives (lsw1_jedib.c)
 *  - countdown        LSW1 0x260158 (Gunship_B 0x2554a0) re-implemented on the PSP text draw 0xc76a8
 *  - hints            LSW1 0x260b58 / 0x261ee8 / 0x261f08 / 0x261fa8 -> PSP 0x140bac / 0x140944 / 0x140b38 / 0x140d20,
 *                     plus own records for LSW1 hint texts that the PSP hint table 0x253540 does not hold. */
#include "lsw1_hud.h"

/* ---- game symbols (game_syms_hud.txt and the other game_syms files) ---- */
extern char GAMEL1H_icon_hud[], GAMEL1H_text_draw[], GAMEL1H_hint_set[], GAMEL1H_hint_done[], GAMEL1H_hint_cancel[];
extern char GAMEL1H_hint_find[], GAMEL1H_rand[], GAMEL1H_eval_num[], GAMEL1H_find_trigger[];
extern volatile float GAMEL1H_hud_gate, GAMEL1H_hint_elapsed, GAMEL1H_hint_c768;
extern volatile s32 GAMEL1H_hint_colour;
extern s16 *volatile GAME_hint_cur;          /* 0x25c6fc active hint record (game_syms_flow.txt) */
extern u32 GAMEC_text_ptrs[];                /* 0x36ef68 text id -> string (game_syms_chars.txt) */
extern char *GAMEL1_stristr(const char *s, const char *sub);

static u32 l1h_call(void *fn, u32 a0, u32 a1, u32 a2)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = a0; a.i[1] = a1; a.i[2] = a2;
    bh_call(fn, &a, &r);
    return r.v0;
}

/* ================================================================ hearts / icons */
void l1_hud_hearts(u8 *chr)
{
    if (chr) l1h_call((void *)GAMEL1_hud_hearts, (u32)chr, 0, 0);
}

void l1_hud_icons(const s16 *ids, const u8 *done, int n)
{
    if (n > 0) l1h_call((void *)GAMEL1H_icon_hud, (u32)ids, (u32)done, (u32)n);
}

/* LSW1 HUD row of a "total / still to rescue" var pair (Retake_G 0x254618, Kashyyyk_A 0x255d00): n = (int)total
 * capped at cap; icons all dimmed (done = 1) except the first (int)left ones (capped at cap); nothing drawn unless
 * both vars are > 0. */
static void l1h_rescue_row(const char *total_var, const char *left_var, const char *char_name, int cap)
{
    s16 ids[6]; u8 done[8]; int i, n, k; u32 id; u8 *vt, *vl;
    vt = GAMEL1_var_get(GAMEL1_var_ctx, total_var, 0);
    if (!vt || !(L1_VAR(vt) > 0.0f)) return;
    n = (int)L1_VAR(vt); if (n > cap) n = cap;
    vl = GAMEL1_var_get(GAMEL1_var_ctx, left_var, 0);
    if (!vl || !(L1_VAR(vl) > 0.0f)) return;
    k = (int)L1_VAR(vl); if (k > cap) k = cap;
    id = l1_type_id(char_name);
    if (id == 0xff) return;
    for (i = 0; i < 6; i++) { ids[i] = (s16)id; done[i] = 1; }
    for (i = 0; i < k; i++) done[i] = 0;
    l1_hud_icons(ids, done, n);
}
/* Retake_G (238; LSW1 34) hud 0x254618: 6 x RoyalGuard (LSW1 char 0x12) from TotalGuards / GuardsToRescue */
void lsw1_a238_hud(void) { l1h_rescue_row("TotalGuards", "GuardsToRescue", "RoyalGuard", 6); }
/* Kashyyyk_A (282; LSW1 ep3 5a) hud 0x255d00: 3 x Wookie (LSW1 char 0x63) from TotalWookies / WookiesToRescue */
void lsw1_a282_hud(void) { l1h_rescue_row("TotalWookies", "WookiesToRescue", "Wookie", 3); }

/* ================================================================ countdown (LSW1 0x260158) */
static float cd_scale = 1.0f, cd_alpha;      /* LSW1 0x367410 / 0x367414 */
void l1_hud_countdown(float secs_left, int visible)
{
    char buf[16], tmp[12]; int v, n = 0, k = 0; float dt2, sc;
    if (!visible) { cd_scale = 1.0f; cd_alpha = 0.0f; return; }      /* LSW1 param_3 != 0 */
    dt2 = GAME_dt + GAME_dt;
    if (cd_scale > 1.0f) { cd_scale -= dt2; if (cd_scale < 1.0f) cd_scale = 1.0f; }   /* pulse (param_2: never set by */
    else if (cd_scale < 1.0f) { cd_scale += dt2; if (cd_scale > 1.0f) cd_scale = 1.0f; } /* Gunship_B) */
    if (GAMEL1H_hud_gate != -0.1f) return;
    if (cd_alpha < 1.0f) { cd_alpha += dt2; if (cd_alpha > 1.0f) cd_alpha = 1.0f; }
    v = (int)secs_left + 1;                      /* Gunship_B passes (int)DAT_0054a5ec + 1 */
    if (v < 0) { buf[n++] = '-'; v = -v; }
    do { tmp[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
    while (k) buf[n++] = tmp[--k];
    buf[n] = 0;
    sc = 0.75f * cd_scale;                       /* DAT_0036740c * DAT_00367410 */
    {
        bh_args a = BH_ARGS0; bh_ret r;
        a.f[0] = 0.0f; a.f[1] = 0.6125f; a.f[2] = 1.0f; a.f[3] = sc; a.f[4] = sc;   /* x, y (0x3673f4), 1, sx, sy */
        a.i[0] = (u32)buf; a.i[1] = 0; a.i[2] = 0xff; a.i[3] = 0; a.i[4] = 0xff;   /* LSW1 a1..t0 as passed */
        a.i[5] = (u32)((int)(cd_alpha * 128.0f) & 0xff);
        bh_call((void *)GAMEL1H_text_draw, &a, &r);
    }
}

/* ================================================================ hints */
/* LSW1 hint table 0x367418 (16 B: s16 id, s16 flags, f display, f cooldown, f remaining). flags & 1: show once. */
typedef struct { s16 id, flags; float dur, cool; } l1h_def;
static const l1h_def l1h_defs[] = {
    { 600, 1, 10.0f, 3.0f }, { 601, 0, 10.0f, 3.0f }, { 602, 0, 10.0f, 3.0f }, { 603, 0, 10.0f, 3.0f },
    { 604, 1, 10.0f, 3.0f }, { 605, 0, 10.0f, 3.0f }, { 606, 0, 5.0f, 3.0f }, { 607, 1, 10.0f, 3.0f },
    { 608, 1, 20.0f, 3.0f }, { 619, 0, 10.0f, 0.0f }, { 624, 0, 10.0f, 3.0f }, { 625, 0, 10.0f, 3.0f },
    { 626, 0, 10.0f, 3.0f }, { 627, 0, 10.0f, 3.0f }, { 628, 0, 10.0f, 3.0f }, { 629, 0, 10.0f, 3.0f },
    { 630, 0, 10.0f, 3.0f }, { 631, 0, 10.0f, 3.0f }, { 632, 0, 10.0f, 3.0f }, { 633, 0, 10.0f, 3.0f },
    { 634, 0, 10.0f, 3.0f }, { 635, 0, 10.0f, 3.0f }, { 636, 0, 10.0f, 3.0f }, { 637, 0, 10.0f, 3.0f },
    { 638, 0, 5.0f, 0.0f }, { 618, 0, 10.0f, 0.0f }, { 639, 0, 10.0f, 3.0f }, { 682, 0, 0.0f, 0.0f } };
#define L1H_NDEF ((int)(sizeof(l1h_defs) / sizeof(l1h_defs[0])))

/* LSW1 text id -> installed text id, written by tools/lsw1_install.py (diff in port_jedib_hud.md) */
#if defined(__has_include)
#if __has_include("../build/lsw1/lsw1_hint_map.h")
#include "../build/lsw1/lsw1_hint_map.h"
#endif
#endif
#ifndef L1_HINT_MAP_ROWS
#define L1_HINT_MAP_ROWS
#endif
static const s16 l1h_map[][2] = { L1_HINT_MAP_ROWS { -1, -1 } };

/* own hint records: same 0x14-byte layout as the PSP table (0x140ecc draws *cur's text id; 0x1444e0 expires *cur
 * when +8 > 0 and +8 <= *0x25e1a8; 0x140d20 reads +8 and zeroes +0x10) */
typedef struct { s16 id; u16 flags; float f4, dur, cool, remain; } l1h_rec;
#define L1H_NREC 16
l1h_rec l1h_recs[L1H_NREC]; u8 l1h_shown[L1H_NREC]; int l1h_nrec;   /* global: test reads */
static s32 l1h_level = -1;

int l1_hint_text(int lsw1_id)
{
    int i;
    for (i = 0; l1h_map[i][0] >= 0; i++) if (l1h_map[i][0] == lsw1_id) return l1h_map[i][1];
    return -1;
}
static int l1h_lsw1_of(int text_id)
{
    int i;
    for (i = 0; l1h_map[i][0] >= 0; i++) if (l1h_map[i][1] == text_id) return l1h_map[i][0];
    return -1;
}
static void l1h_level_check(void)      /* "shown" flags live per level (LSW1 0x547b20 is RAM, reset at level load) */
{
    u8 *a = GAME_cur_area; s32 lv = a ? *(volatile s32 *)(a + 0x120) : -1;
    int i;
    if (lv == l1h_level) return;
    l1h_level = lv;
    if (GAME_hint_cur) for (i = 0; i < l1h_nrec; i++) if (GAME_hint_cur == (s16 *)&l1h_recs[i]) GAME_hint_cur = 0;
    l1h_nrec = 0;
}
static l1h_rec *l1h_rec_of(int text_id, int make)
{
    int i, l1; l1h_rec *r;
    l1h_level_check();
    for (i = 0; i < l1h_nrec; i++) if (l1h_recs[i].id == text_id) return &l1h_recs[i];
    if (!make || l1h_nrec >= L1H_NREC) return 0;
    r = &l1h_recs[l1h_nrec]; l1h_shown[l1h_nrec] = 0; l1h_nrec++;
    r->id = (s16)text_id; r->flags = 0; r->f4 = 0.0f; r->dur = 10.0f; r->cool = 3.0f; r->remain = 0.0f;
    l1 = l1h_lsw1_of(text_id);
    for (i = 0; i < L1H_NDEF; i++) if (l1h_defs[i].id == l1) {
        r->flags = (u16)l1h_defs[i].flags; r->dur = l1h_defs[i].dur; r->cool = l1h_defs[i].cool; break;
    }
    return r;
}
static int l1h_text_loaded(int t) { return t > 0 && t < 1550 && GAMEC_text_ptrs[t] != 0; }   /* loader: 1..1549 */

void l1_hint_show_text(int t, int force)
{
    l1h_rec *r; int c, i;
    s16 *cur = GAME_hint_cur;
    if (cur && *cur == t) return;
    if (t >= 0 && l1h_call((void *)GAMEL1H_hint_find, (u32)t, 0, 0)) {      /* a PSP table hint: the engine's own */
        l1h_call((void *)GAMEL1H_hint_set, (u32)t, (u32)force, 0);
        return;
    }
    if (!l1h_text_loaded(t)) { GAME_hint_cur = 0; return; }                  /* 0x140bac: unknown id clears */
    r = l1h_rec_of(t, 1);
    if (!r) return;
    i = (int)(r - l1h_recs);
    if (!force && (l1h_shown[i] || r->remain > 0.0f)) return;
    GAMEL1H_hint_elapsed = 0.0f; GAMEL1H_hint_c768 = 0.0f;
    GAME_hint_cur = &r->id;
    if (!force && (r->flags & 1)) l1h_shown[i] = 1;
    do c = (int)(l1h_call((void *)GAMEL1H_rand, 0, 0, 0) & 0xffff) >> 14; while (c == GAMEL1H_hint_colour);
    GAMEL1H_hint_colour = c;
    r->remain = r->cool;
}
void l1_hint_complete_text(int t)
{
    l1h_rec *r;
    if (l1h_call((void *)GAMEL1H_hint_find, (u32)t, 0, 0)) { l1h_call((void *)GAMEL1H_hint_done, (u32)t, 0, 0); return; }
    r = l1h_rec_of(t, 1);
    if (r) l1h_shown[r - l1h_recs] = 1;
}
void l1_hint_tick(void)
{
    int i;
    l1h_level_check();
    for (i = 0; i < l1h_nrec; i++)
        if (GAME_hint_cur != &l1h_recs[i].id && l1h_recs[i].remain > 0.0f) l1h_recs[i].remain -= GAME_dt;
}

void l1_hint_show(int lsw1_id, int force)
{
    int t = l1_hint_text(lsw1_id);
    if (t < 0) { if (lsw1_id < 0) GAME_hint_cur = 0; return; }     /* LSW1 0x260b58(-1): clear */
    l1_hint_show_text(t, force);
}
int l1_hint_current(void)
{
    s16 *cur = GAME_hint_cur; int l1;
    if (!cur) return -1;
    l1 = l1h_lsw1_of(*cur);
    return l1 >= 0 ? l1 : *cur;
}
void l1_hint_complete(int lsw1_id) { int t = l1_hint_text(lsw1_id); if (t >= 0) l1_hint_complete_text(t); }
void l1_hint_cancel(void) { l1h_call((void *)GAMEL1H_hint_cancel, 0, 0, 0); }

/* HintAvailable / HintComplete (PSP evals 0x1b8330 / 0x1b8370, resolved = the id): the installer gives LSW1's hints new
 * text ids (not in the PSP table 0x253540), as it does for SetHint, so they are answered from the own records the way LSW1
 * does (0x260a58: in LSW1's table, text loaded, not the hint up now, not complete, cooldown over; 0x261e28: complete). PSP
 * table ids (LSW2's levels) go to the engine's own functions as before. Before this the scripts kept LSW1's ids 601..:
 * SetHintComplete marked LSW2's own hints complete in the save and CurrentHintId never matched. */
extern char GAMEL1H_hint_avail[], GAMEL1H_hint_isdone[];
static int l1h_in_defs(int t) { int i, l1 = l1h_lsw1_of(t); for (i = 0; i < L1H_NDEF; i++) if (l1h_defs[i].id == l1) return 1; return 0; }
__attribute__((used)) float l1h_cond_avail_c(int t)
{
    l1h_rec *r; s16 *cur = GAME_hint_cur;
    if (!t) return 0.0f;
    if (l1h_call((void *)GAMEL1H_hint_find, (u32)t, 0, 0)) return l1h_call((void *)GAMEL1H_hint_avail, (u32)t, 0, 0) ? 1.0f : 0.0f;
    if ((cur && *cur == t) || !l1h_text_loaded(t) || !l1h_in_defs(t) || !(r = l1h_rec_of(t, 1))) return 0.0f;
    return !l1h_shown[r - l1h_recs] && !(r->remain > 0.0f) ? 1.0f : 0.0f;
}
__attribute__((used)) float l1h_cond_done_c(int t)
{
    l1h_rec *r;
    if (!t) return 0.0f;
    if (l1h_call((void *)GAMEL1H_hint_find, (u32)t, 0, 0)) return l1h_call((void *)GAMEL1H_hint_isdone, (u32)t, 0, 0) ? 1.0f : 0.0f;
    if (!l1h_text_loaded(t) || !l1h_in_defs(t) || !(r = l1h_rec_of(t, 1))) return 0.0f;
    return l1h_shown[r - l1h_recs] ? 1.0f : 0.0f;
}
/* condition ABI: a0 aictx, a1 inst, a2 creature, a3 arg, t0 resolved -> f0 */
__asm__(".section .text.l1hcond,\"ax\",@progbits\n.p2align 2\n.set push\n.set noreorder\n"
    ".globl l1h_cond_avail\n.type l1h_cond_avail,@function\nl1h_cond_avail:\n j l1h_cond_avail_c\n move $4,$8\n.size l1h_cond_avail,.-l1h_cond_avail\n"
    ".globl l1h_cond_done\n.type l1h_cond_done,@function\nl1h_cond_done:\n j l1h_cond_done_c\n move $4,$8\n.size l1h_cond_done,.-l1h_cond_done\n"
    ".set pop\n.previous\n");

/* SetHint / SetHintComplete (PSP 0x1c211c / 0x1c21e8): "id=<expr>" evaluated by 0xcc3bc(creature, text after "id=").
 * The PSP handlers only reach the static table, so remapped LSW1 ids never showed; these run both. */
static int l1h_arg_id(u32 creature, char **argv, int argc)
{
    int i, id = -1; char *p;
    for (i = 0; i < argc; i++) {
        p = GAMEL1_stristr(argv[i], "id");
        if (p) {
            bh_args a = BH_ARGS0; bh_ret r;
            a.i[0] = creature; a.i[1] = (u32)(p + 3);                  /* PSP: strlen("id") + 1 */
            bh_call((void *)GAMEL1H_eval_num, &a, &r);
            id = (int)r.f0;
        }
    }
    return id;
}
__attribute__((used)) u32 l1h_sethint_impl(char **argv, int argc, int first, u32 creature)
{
    if (first) l1_hint_show_text(l1h_arg_id(creature, argv, argc), 0);
    return 1;
}
__attribute__((used)) u32 l1h_sethintcomplete_impl(char **argv, int argc, int first, u32 creature)
{
    if (first) l1_hint_complete_text(l1h_arg_id(creature, argv, argc));
    return 1;
}
/* game action ABI: f12 dt, a0 aictx, a1 inst, a2 creature, a3 argv, t0 argc, t1 first -> v0 */
__asm__(
    ".section .text.l1hud,\"ax\",@progbits\n"
    ".p2align 2\n"
    ".set push\n.set noreorder\n.set noat\n"
    ".globl l1h_act_sethint\n.type l1h_act_sethint,@function\n"
    "l1h_act_sethint:\n"
    " addiu $29,$29,-32\n sw $31,20($29)\n move $10,$6\n move $4,$7\n move $5,$8\n move $6,$9\n"
    " jal l1h_sethint_impl\n move $7,$10\n"
    " lw $31,20($29)\n jr $31\n addiu $29,$29,32\n"
    ".size l1h_act_sethint,.-l1h_act_sethint\n"
    ".globl l1h_act_sethintcomplete\n.type l1h_act_sethintcomplete,@function\n"
    "l1h_act_sethintcomplete:\n"
    " addiu $29,$29,-32\n sw $31,20($29)\n move $10,$6\n move $4,$7\n move $5,$8\n move $6,$9\n"
    " jal l1h_sethintcomplete_impl\n move $7,$10\n"
    " lw $31,20($29)\n jr $31\n addiu $29,$29,32\n"
    ".size l1h_act_sethintcomplete,.-l1h_act_sethintcomplete\n"
    ".set pop\n"
    ".previous\n");

/* ---- Gungan_B (206; LSW1 9) JarJarHint (LSW1 init 0x2540a0, frame 0x242450 tail), story only:
 * column1 not fallen: Jar Jar (LSW1 char 9) inside trigger "JarJarHint" -> hint 0x275 (629);
 * column1 fallen: if hint 0x275 is up -> cancel it and mark it complete. */
static u8 *gb_trig, *gb_col1;
void l1h_gungan_b_init(u8 *area)
{
    gb_trig = (u8 *)l1h_call((void *)GAMEL1H_find_trigger, *(volatile u32 *)(area + 0x26c), (u32)"JarJarHint", 0);
    gb_col1 = GAMEL1_gizmo_find(area, "column1");
}
void l1h_gungan_b_frame(u8 *area)
{
    u8 *jj; u32 slot, m;
    (void)area;
    if (GAME_freeplay || !gb_trig) return;
    if (!gb_col1 || !GAMEL1_obstacle_done(gb_col1)) {                  /* LSW1 column1 +0x1f == 0 */
        u32 id = l1_type_id("jarjarbinks");
        jj = id == 0xff ? 0 : l1_char_find((s32)id);
        if (!jj) return;
        slot = *(volatile u8 *)(jj + 0x29d);                            /* LSW1 +0x288 */
        m = slot < 32 ? *(volatile u32 *)(gb_trig + 0x30) >> slot : *(volatile u32 *)(gb_trig + 0x34) >> (slot - 32);
        if (m & 1) l1_hint_show(0x275, 0);
    } else if (l1_hint_current() == 0x275) {
        l1_hint_cancel();
        l1_hint_complete(0x275);
    }
}

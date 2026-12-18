/* lsw1_puzzles.c - LSW1 minikit puzzles ported to the LSW2 PSP engine (LSW1 SLUS_210.83, decompile work/dump_lsw1).
 * Spec, proofs and memory-only tests: work/lsw1_areacode/port_cmds_puzzles.md.
 *
 *   l1p_build_order   LSW1 0x2b6d10  build-order check of a set of buildable specials -> minikit group
 *   Gungan_E  208     LSW1 0x2540d8 / 0x254150: statue_a, statue_b, statue_c built in that order -> group 27
 *   Kamino_C  244     LSW1 0x244d18 / 0x245030 / 0x2451b0: disco floor (16 tiles, two lit at a time) -> group 10
 *   Kamino_D  245     LSW1 0x245c10 / 0x245d28: six light levers -> consume + group 15; InPods vents
 *   Factory_B 255     LSW1 0x255038 / 0x255060 / 0x2550a8 / 0x255120 (0x2df9e0, 0x2e03a8, 0x2dfe68, 0x2dfbb8,
 *                     0x2e0458, 0x2e03d0): juice colour mixing, 3 right in a row -> mini_tube
 *   Bonus_B   301     LSW1 0x24d8e8 / 0x24db28: build L, E, G, O in the right order -> LEGO_pop
 *   l1p_complete_gizmo LSW1 0x292bf0 (complete a force object / gadget for a character)
 * Rescue_E (217): LSW1 only stores left/middle/right_nipple (0x254430); nothing reads them -> nothing to port.
 *
 * Area hooks are exported as l1p_<area>_<slot>(); lsw1_area_ep1/2/3.c call them from the weak lsw1_a<id>_<slot>
 * slots (diffs in the report). f24 slots get no area argument (see lsw1_area_ep1.c). */
#include "lsw1_puzzles.h"

extern u8 *volatile GAMEL1_pchar[2];                      /* LSW1 0x35f4f0 / 0x35f4f4 (P1 / P2 char) */
extern void GAMEL1_gizmo_lock(u32 name0, u8 *g);
extern void GAMEL1_gizmo_unlock(u32 name0, u8 *g);
extern void GAMEL1_gizmo_close(u32 name0, u8 *g);
extern char GAMEL1Q_rumble[], GAMEL1Q_rumble2[];          /* game_syms_cmds2.txt */
/* game_syms_puzzles.txt */
extern u8 *volatile GAMEL1P_chars[8];                     /* LSW1 0x35f4d0[8] */
extern void GAMEL1P_gizmo_group(u8 *area, s32 a, s32 b, u32 zero);
extern void GAMEL1P_consume(u8 *special);
extern s32 GAMEL1P_rng(u32 zero);
extern u32 GAMEL1P_rand16(void);
extern void GAMEL1P_show(u32 *h, u32 on);
extern float *GAMEL1P_pos(u32 *h);
extern float *GAMEL1P_special_mtx(u32 *h);                                  /* 0x16420 = LSW1 0x114f58 */
extern void GAMEL1P_draw(u32 *h, void *mtx);
extern u8 *GAMEL1P_trigger(u32 ctx, const char *name);
extern void GAMEL1P_sfx(const char *name, const float *pos);
extern void GAMEL1P_special_update(u8 *special);
extern float GAMEL1P_anim_len(void *anim_data);
extern char GAMEL1P_shake[];
extern u8 GAMEL1P_cam[];
extern char GAMEL1P_teleport_find[];                      /* 0x15fe50 (f12 range or 0, a0 char) = LSW1 0x275558; bh_call */
extern u8 *volatile GAMEL1P_chartab;                       /* 0x25c558 engine character table, 0xf68 each */
extern volatile s32 GAMEL1P_nchars;                         /* 0x25de9c its count */
extern void GAMEL1P_belt_lsw2(u8 *chr, float *vel);       /* 0x1290d8: LSW2's per-area belt push (areas 0x6b/0x69/0xc) */
extern u8 *GAMEL1_cut_find(u8 *area, const char *name);
extern void l1_hint_complete(int lsw1_id);
extern int l1_hint_current(void);
extern void l1_hint_cancel(void);

#define HANDLE_OK(h)   ((h)[1] != 0 || (h)[2] != 0)                         /* LSW1 0x114db0 */
#define AREA_SCENE(a)  (*(u8 *volatile *)((u8 *)(a) + 0x144))                /* LSW1 *(area +0x1c0): the scene */
#define AREA_TRIGS(a)  (*(volatile u32 *)((a) + 0x26c))                     /* LSW1 area +0x2e8 */
#define AREA_SLOTS(a)  (*(u8 *volatile *)((a) + 0x804))                     /* LSW1 area +0x534 (0x1a5e78) */
#define SP_REC(s)      (*(u8 *volatile *)((s) + 0x40))                      /* LSW1 special +0x3c */
#define SP_PREV(s)     (*(u8 *volatile *)((s) + 0xa0))                      /* previous build in its slot (both) */
#define SP_FLAGS(s)    (*(volatile u16 *)((s) + 0x20))
#define SP_HANDLE(s)   ((u32 *)((s) + 0xc))                                  /* PSP special handle[3] (0x1a4c14) */
#define G_STATE(g)     (*(volatile s32 *)((g) + 0x24))                      /* 2 = opened (DoorOpened 0x1b5c80) */
#define C_POS(c)       ((float *)((u8 *)(c) + 0x6c))                        /* LSW1 +0x68 */
#define C_TRIGBIT(c)   (*(volatile u8 *)((u8 *)(c) + 0x29d))                /* LSW1 +0x288 */
#define C_GROUND(c)    (*(volatile s8 *)((u8 *)(c) + 0x291))                /* LSW1 +0x27d */
#define C_STATE(c)     (*(volatile s8 *)((u8 *)(c) + 0xd7d))                /* LSW1 ext +0x7db */
#define C_PAD(c)       (*(u8 *volatile *)((u8 *)(c) + 0xbb0))               /* LSW1 ext +0x61c */
#define ANIM_TIME(an)  (*(volatile float *)((an) + 0x4c))
#define ANIM_FLAGS(an) (*(volatile u32 *)((an) + 0x50))
#define ANIM_SPEED(an) (*(volatile float *)((an) + 0x40))
#define ANIM_BASE(an)  (*(volatile float *)((an) + 0x54))

static int trig_has(u8 *t, u8 *c)          /* (*(u64 *)(trigger+0x30) >> char+0x288) & 1 */
{
    u32 b; if (!t || !c) return 0;
    b = C_TRIGBIT(c);
    return (int)(((b < 32 ? (*(volatile u32 *)(t + 0x30) >> b) : (*(volatile u32 *)(t + 0x34) >> (b - 32))) & 1u));
}
static void var_set(u8 *h, float v) { L1_VAR_SET(h, v); }
static u8 *var_find(const char *n) { return GAMEL1_var_get(GAMEL1_var_ctx, n, 0); }
static void rumble(float s, u8 *c, int motor2)
{
    u8 *pad = c ? C_PAD(c) : 0; bh_args a = BH_ARGS0; bh_ret r;
    if (!pad) return;
    a.f[0] = s; a.i[0] = *(u32 *)pad;
    bh_call(motor2 ? (void *)GAMEL1Q_rumble2 : (void *)GAMEL1Q_rumble, &a, &r);
}
static int is_buildable_type(u32 t) { return t == 0x10 || t == 0x20 || t == 0x40 || t == 0x80 || t == 0x100 || t == 0x200; }
static u8 *slot_of(u8 *area, u8 *s)        /* the special's build slot (index short +0xa of its record) */
{
    u8 *rec, *tab; s16 i;
    if (!s || !area || !(rec = SP_REC(s)) || !(tab = AREA_SLOTS(area))) return 0;
    i = *(volatile s16 *)(rec + 0xa);
    if (i < 0 || i >= 0x80) return 0;
    return tab + i * 0x14;
}

/* ======================= LSW1 0x2b6d10: built in order -> reveal group ======================= */
/* objs[0] picks the slot (its type must be buildable and the slot complete: +3); then the slot's build chain
 * (+8 last built, special +0xa0 previous) must be objs[count-1], ..., objs[0]. */
void l1p_build_order(u8 *const *objs, int n, s32 group)
{
    u8 *area = GAME_cur_area, *s0 = objs[0], *rec, *sl, *b; int k; s16 idx;
    if (group < 0 || group >= 128 || GAMEL1_revealed[group] || !s0 || !area) return;
    rec = SP_REC(s0); if (!rec) return;
    idx = *(volatile s16 *)(rec + 0xa);
    if (idx < 0 || idx >= 0x80 || !is_buildable_type(*(volatile u32 *)(rec + 4))) return;
    if (!(sl = slot_of(area, s0)) || !sl[3]) return;
    k = (int)sl[1] - 1;
    for (b = *(u8 *volatile *)(sl + 8); b; b = SP_PREV(b), k--) {
        if (k < 0) break;                                   /* chain longer than the count: LSW1 reveals */
        if (k >= n || b != objs[k]) return;
    }
    if (k >= 0) return;
    GAMEL1_reveal(group);
}

/* ======================= Gungan_E (208) ======================= */
static u8 *ge_st[3];
void l1p_208_start(u8 *area)
{
    static const char *const n[3] = { "statue_a", "statue_b", "statue_c" };
    l1_find_specials(area, ge_st, n, 3);
}
void l1p_208_frame(u8 *area) { (void)area; l1p_build_order(ge_st, 3, 27); }

/* ======================= Kamino_C (244) disco floor ======================= */
#define KC_MAX 16
#define KC_RADIUS 0.2f            /* LSW1 0x360948 */
#define KC_RELIGHT 2.5f           /* LSW1 0x36094c */
static struct {
    u32 off[KC_MAX][3], flash[KC_MAX][3], sel[KC_MAX][3], on[KC_MAX][3];   /* 0x55096c / a2c / aec / bac */
    s8 n, phase, t0, t1;                                                   /* 0x550c84 / c85 / c86 / c87 */
    u8 st[KC_MAX];                                                         /* 0x550c74: 0 off 1 flash 2 select 3 on */
    float timer;                                                           /* 0x550c88 */
    u8 *trig, *v_next, *v_done, *g_off, *g_on, *tur1, *tur2;
    float *snd;                                                            /* 0x550c94 */
} kc;
static s8 kc_pick(s8 excl)        /* random tile in state 0, not `excl`, or -1 (0x10ee90 = PSP 0xfe20) */
{
    s32 list[KC_MAX]; int i, m = 0;
    for (i = 0; i < kc.n; i++) if (i != excl && kc.st[i] == 0) list[m++] = i;
    if (!m) return -1;
    return (s8)list[GAMEL1P_rng(0) % m];
}
static void kc_name(char *buf, const char *base, int i)    /* "%s_0%d" below 10, "%s_%d" from 10 */
{
    char *p = buf; const char *s = base; int v = i + 1;
    while (*s) *p++ = *s++;
    *p++ = '_';
    if (v < 10) { *p++ = '0'; *p++ = (char)('0' + v); } else { *p++ = (char)('0' + v / 10); *p++ = (char)('0' + v % 10); }
    *p = 0;
}
void l1p_244_start(u8 *area)
{
    char nm[24]; int i;
    u8 *z = (u8 *)&kc; for (i = 0; i < (int)sizeof kc; i++) z[i] = 0;
    for (i = 0; i < KC_MAX; i++) {
        kc_name(nm, "dot_off", i);    GAMEL1_special_obj(AREA_SCENE(area), kc.off[i], nm, 1);
        kc_name(nm, "dot_flash", i);  GAMEL1_special_obj(AREA_SCENE(area), kc.flash[i], nm, 1);
        kc_name(nm, "dot_select", i); GAMEL1_special_obj(AREA_SCENE(area), kc.sel[i], nm, 1);
        kc_name(nm, "dot_on", i);     GAMEL1_special_obj(AREA_SCENE(area), kc.on[i], nm, 1);
        if (!HANDLE_OK(kc.off[i]) || !HANDLE_OK(kc.flash[i]) || !HANDLE_OK(kc.sel[i]) || !HANDLE_OK(kc.on[i])) break;
    }
    kc.n = (s8)i;
    kc.trig = GAMEL1P_trigger(AREA_TRIGS(area), "DISCO");
    kc.tur1 = GAMEL1_special_find(area, "turret01", 0);
    kc.tur2 = GAMEL1_special_find(area, "turret02", 0);
    kc.snd = 0;   /* "fade_window" handle (0x550638) is looked up by LSW1 but never used */
}
void l1p_244_init(u8 *area)                                   /* LSW1 0x245030 */
{
    int i;
    for (i = 0; i < KC_MAX; i++) kc.st[i] = 0;
    kc.t1 = -1; kc.phase = 0; kc.timer = 0.0f; kc.t0 = -1;
    for (i = 0; i < kc.n; i++) { GAMEL1P_show(kc.off[i], 1); GAMEL1P_show(kc.flash[i], 0); GAMEL1P_show(kc.on[i], 0); }
    kc.v_next = var_find("NextDiscoTile"); kc.v_done = var_find("DiscoComplete");
    var_set(kc.v_next, 0.0f); var_set(kc.v_done, 0.0f);
    kc.g_off = GAMEL1_gizmo_find(area, "disco_off");
    kc.g_on = GAMEL1_gizmo_find(area, "disco_on");
    if (kc.g_off) {
        GAMEL1P_gizmo_group(area, *(volatile s8 *)(kc.g_off + 0x88), *(volatile s8 *)(kc.g_off + 0x89), 0);
        GAMEL1_obstacle_play(0, kc.g_off, 1, 0);              /* 0x2948b0(g, 0) = ActivateGadget */
    }
}
static int kc_player_in(void)
{
    return (GAMEL1_pchar[0] && trig_has(kc.trig, GAMEL1_pchar[0])) || (GAMEL1_pchar[1] && trig_has(kc.trig, GAMEL1_pchar[1]));
}
int l1p_disco_done(void) { return kc.phase == 2; }
void l1p_244_frame(u8 *area)                                  /* LSW1 0x2451b0 */
{
    int i, k;
    var_set(kc.v_next, 0.0f); var_set(kc.v_done, 0.0f);
    if (kc.phase == 1) {
        int occ[2]; s8 p1tile = -1;
        for (k = 0; k < 2; k++) {
            s8 t = k ? kc.t1 : kc.t0; u8 prev; float *p;
            occ[k] = 0;
            if (t < 0) continue;
            prev = kc.st[(int)t]; kc.st[(int)t] = 1;
            p = GAMEL1P_pos(kc.flash[(int)t]);
            for (i = 0; p && i < 8; i++) {
                u8 *c = GAMEL1P_chars[i]; float dx, dy, dz;
                if (!c || (*(volatile u32 *)(c + 0x20c) & 0x1001u) != 0x1001u || !C_GROUND(c)) continue;
                dx = p[0] - C_POS(c)[0]; dy = p[1] - C_POS(c)[1]; dz = p[2] - C_POS(c)[2];
                if (dx * dx + dy * dy + dz * dz < KC_RADIUS * KC_RADIUS) {
                    occ[k] = 1; kc.st[(int)t] = 2;
                    if (c == GAMEL1_pchar[0]) p1tile = t;
                    break;
                }
            }
            if (prev != kc.st[(int)t] && kc.st[(int)t] == 2) {
                kc.snd = GAMEL1P_pos(kc.on[(int)t]);
                GAMEL1P_sfx("Kam_DiscoFloorPanelOn", kc.snd);
            }
        }
        if (!occ[0] || !occ[1]) {
            kc.timer += GAME_dt;
            if (kc.timer > KC_RELIGHT) {                          /* two lit tiles go dark again */
                kc.timer = 0.0f;
                for (k = 0; k < 2; k++) {
                    s32 list[KC_MAX]; int m = 0;
                    for (i = 0; i < kc.n; i++) if (kc.st[i] == 3) list[m++] = i;
                    if (m) kc.st[list[GAMEL1P_rng(0) % m]] = 0;
                }
            }
            if (!GAMEL1_pchar[1]) {                               /* 1P: tell the AI buddy the other tile */
                u8 *o = (GAMEL1_pchar[0] == GAMEL1P_chars[0]) ? GAMEL1P_chars[1] : GAMEL1P_chars[0];
                if (o) {
                    if (p1tile == kc.t0) var_set(kc.v_next, (float)(kc.t1 + 1));
                    else if (p1tile == kc.t1) var_set(kc.v_next, (float)(kc.t0 + 1));
                }
            }
        } else {
            kc.timer = 0.0f;
            kc.st[(int)kc.t0] = 3; kc.st[(int)kc.t1] = 3;
            kc.t0 = kc_pick(-1);
            kc.t1 = kc_pick(kc.t0);
            if (kc.t0 == -1 || kc.t1 == -1) {
                kc.phase = 2;
                for (i = 0; i < kc.n; i++) kc.st[i] = 0;
                if (kc.g_on) {
                    GAMEL1P_gizmo_group(area, *(volatile s8 *)(kc.g_on + 0x88), *(volatile s8 *)(kc.g_on + 0x89), 0);
                    GAMEL1_obstacle_play(0, kc.g_on, 1, 0);
                    if (kc.snd) GAMEL1P_sfx("Kam_DiscoFloorPanelDone", kc.snd);
                }
                if (!GAMEL1_revealed[10]) GAMEL1_reveal(10);
            } else { kc.st[(int)kc.t0] = 1; kc.st[(int)kc.t1] = 1; }
        }
    } else if (kc.phase == 0) {
        if (kc_player_in()) {
            kc.phase = 1; kc.timer = 0.0f;
            kc.t0 = kc_pick(-1);
            kc.t1 = kc_pick(kc.t0);
            if (kc.t0 != -1 && kc.t1 != -1) { kc.st[(int)kc.t0] = 1; kc.st[(int)kc.t1] = 1; }
        }
    } else if (kc.phase == 2) {
        var_set(kc.v_done, 1.0f);
        if (!kc_player_in()) { l1p_244_init(area); return; }   /* players left: the floor resets */
    }
    for (i = 0; i < kc.n; i++) {
        GAMEL1P_show(kc.off[i], 0); GAMEL1P_show(kc.flash[i], 0); GAMEL1P_show(kc.sel[i], 0); GAMEL1P_show(kc.on[i], 0);
        switch (kc.st[i]) {
        case 0: GAMEL1P_show(kc.off[i], 1); break;
        case 1: GAMEL1P_show(kc.flash[i], 1); break;
        case 2: GAMEL1P_show(kc.sel[i], 1); break;
        case 3: GAMEL1P_show(kc.on[i], 1); break;
        }
    }
    /* sparks: as in LSW1, turret02 finished -> spark at turret01, turret01 finished -> spark at turret02 */
    if (kc.tur2 && L1_SPECIAL_DONE(kc.tur2) && kc.tur1) GAMEL1P_sfx("Kam_SparkLp", GAMEL1P_pos(SP_HANDLE(kc.tur1)));
    if (kc.tur1 && L1_SPECIAL_DONE(kc.tur1) && kc.tur2) GAMEL1P_sfx("Kam_SparkLp", GAMEL1P_pos(SP_HANDLE(kc.tur2)));
}

/* ======================= Kamino_D (245) levers + vents ======================= */
static u8 *kd_lv[6], *kd_trig, *kd_vents, *kd_sw; static u8 kd_open_cmd;
u8 l1p_kd_lever01b_done;    /* LSW1 0x4aa4ba (switch_lever_01b finished) */
static u8 kd_busy;          /* LSW1 0x550c98: teleports in use (Kamino_D frame, and 0x2757a0 for any char inside one) */
#define ST_TELEPORT 0x0f    /* PSP state of a char inside a teleport_start vent (set only by 0x1823ac) = LSW1 0x12 (0x2757a0) */
void l1p_245_start(u8 *area)
{
    static const char *const n[6] = { "lightlever_off_01", "lightlever_off_02", "lightlever_off_03", "lightlever_off_04",
        "lightlever_off_05", "lightlever_off_06" };
    l1_find_specials(area, kd_lv, n, 6);
    kd_trig = GAMEL1P_trigger(AREA_TRIGS(area), "InPods");
    kd_sw = GAMEL1_special_find(area, "switch_lever_01b", 0);
    kd_vents = GAMEL1_gizmo_find(area, "close_vents");
    kd_open_cmd = 0;
}
void l1p_245_frame(u8 *area)
{
    int i, occ;
    (void)area;
    if (!GAMEL1_revealed[15]) {
        for (i = 0; i < 6; i++) if (!L1_SPECIAL_DONE(kd_lv[i])) break;
        if (i == 6) {
            for (i = 0; i < 6; i++) GAMEL1P_consume(kd_lv[i]);    /* 0x2b6e78 */
            GAMEL1_reveal(15);
        }
    }
    occ = 0;
    if (kd_trig) {
        u8 *a = GAMEL1_players[0], *b = GAMEL1_players[1];
        occ = (*(volatile u32 *)(kd_trig + 0x30) | *(volatile u32 *)(kd_trig + 0x34)) != 0
            || (a && C_STATE(a) == ST_TELEPORT) || (b && C_STATE(b) == ST_TELEPORT);   /* LSW1 0x245d28: state 0x12 */
    }
    if (kd_vents) {
        if (!occ) {
            if (G_STATE(kd_vents) == 2) {                          /* LSW1 +0x18 & 0x1000: opened */
                GAMEL1_gizmo_close(0, kd_vents); GAMEL1_gizmo_lock(0, kd_vents); kd_open_cmd = 0;
            }
        } else if (G_STATE(kd_vents) != 2 && !kd_open_cmd) {       /* LSW1 +0x18 & 0x2008: closed / closing */
            GAMEL1_gizmo_unlock(0, kd_vents);
            GAMEL1_obstacle_play(0, kd_vents, 1, 1);               /* = OpenDoor (0x1c3be8) with stay-open */
            *(volatile float *)(kd_vents + 0x54) = *(volatile float *)(kd_vents + 0x58);
            kd_open_cmd = 1;
        }
    }
    l1p_kd_lever01b_done = (u8)L1_SPECIAL_DONE(kd_sw);
    /* 0x2757a0 also sets 0x550c98 = 1 for every char that is inside a teleport (state 0x12 = PSP 0x0f) */
    kd_busy = (u8)occ;
    for (i = 0; i < 8 && !kd_busy; i++) { u8 *c = GAMEL1P_chars[i]; if (c && C_STATE(c) == ST_TELEPORT) kd_busy = 1; }
}

/* Stale teleport locks (#113). On entry the PSP sets bit 0 of the record's byte +0xf (0x182a6c) and clears it only when
 * the entry walk ends normally (0x182588); the finder skips a record with the bit set (0x15ff2c). A character that dies
 * or is knocked out of state 0x0f mid-crawl leaves the bit set, and the vent is refused for the rest of the area.
 * LSW1 has no per-vent lock (0x275558 tests none), so before each search every set bit is cleared unless a live
 * character (engine table 0x25c558, 0xf68 each, count 0x25de9c, +0x20c bit 0 = in use) is still in state 0x0f with
 * +0xbec (its teleport record, 0x182a60) pointing at that record. */
#define TP_LIST(a)  (*(u8 *volatile *)((a) + 0x1a8))     /* teleport records, 0xbc each */
#define TP_COUNT(a) (*(volatile s32 *)((a) + 0x1ac))
#define TP_SIZE     0xbc
#define CH_STRIDE   0xf68
static void l1p_teleport_unlock_stale(void)
{
    u8 *area = GAME_cur_area, *c_tab = GAMEL1P_chartab, *list, *rec, *c; int i, k, n, used;
    if (!area || !(list = TP_LIST(area))) return;
    n = TP_COUNT(area);
    for (i = 0; i < n; i++) {
        rec = list + i * TP_SIZE;
        if (!(*(volatile u8 *)(rec + 0xf) & 1)) continue;
        used = 0;
        for (k = 0; c_tab && k < GAMEL1P_nchars && !used; k++) {
            c = c_tab + k * CH_STRIDE;
            if ((*(volatile u32 *)(c + 0x20c) & 1) && C_STATE(c) == ST_TELEPORT
                && *(u8 *volatile *)(c + 0xbec) == rec) used = 1;
        }
        if (!used) *(volatile u8 *)(rec + 0xf) &= (u8)~1;
    }
}

/* LSW1 0x2757a0 is the teleport_start ("vent", sfx AnakinOVent) code, run for every character. With the entry button
 * pressed (pad & 0xa0) in state -1/1/2/3/4: in Kamino_D (area index 0x38) while 0x550c98 is set it plays "MenuNoEntry"
 * and returns; otherwise 0x275558 looks for a teleport in range and, if one is found, 0x550c98 = 1, a player completes
 * hint 0x279 (cancelled if it is up) and the character enters state 0x12.
 * PSP twin: 0x1823ac (state 0x0f); the finder 0x15fe50(f12 0, a0 char) is the twin of 0x275558 (list area+0x1a8 /
 * +0x1ac, 0xbc records, same radius / one-way / gizmo tests). It is called at 0x182a48 only after the same request,
 * ground, alive and state tests, so the request is known to be set here.
 * jal 0x182a48 -> l1p_teleport_find (lsw1_puzzles_thunks.S) -> this. Returning 0 = "no teleport" (branch at 0x182a54).
 * The zip-up code 0x1796b8 (LSW1 0x275d70) is not touched: LSW1 has no block there and both games turn the head
 * toward a zip-up point in range (LSW1 0x275d70 -> 0x28fd18 mode 3, PSP 0x1796b8 -> 0x167748 mode 4). */
u8 *l1p_teleport_find_c(u8 *chr)
{
    bh_args a = BH_ARGS0; bh_ret r; int kd = GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == 245;
    l1p_teleport_unlock_stale();
    if (kd && kd_busy) { GAMEL1P_sfx("MenuNoEntry", 0); return 0; }      /* LSW1 0x1db8f8(0x3cc318, 0) */
    a.f[0] = 0.0f; a.i[0] = (u32)chr;
    bh_call((void *)GAMEL1P_teleport_find, &a, &r);
    if (r.v0) {
        if (kd) kd_busy = 1;                                             /* 0x550c98 = 1 (only Kamino_D reads it) */
        if (*(volatile u32 *)(chr + 0x20c) & 0x80) {                      /* LSW1 +0x200 bit 39: player-controlled */
            l1_hint_complete(0x279);
            if (l1_hint_current() == 0x279) l1_hint_cancel();
        }
    }
    return (u8 *)r.v0;
}

/* ======================= Factory_B (255) colour mixing ======================= */
#define FB_RAMP_TO   1.0f     /* LSW1 0x36cc28 */
#define FB_RAMP_RATE 2.5f     /* LSW1 0x36cc2c */
#define FB_HOLD      1.0f     /* LSW1 0x36cc30 */
static struct {
    u32 col[6][3], but[3][3], off[3][3], green[3];   /* 0x57d988 / 0x57d9f8 / 0x57d9d0 / 0x57da20 */
    u8 *juice[3], *tube, *g1, *g2, *anim, *v_stop;   /* 0x57da30 / 0x57da2c / 0x57da3c / 0x57da40 / 0x57da68 */
    s32 target, prev, mixed, i1, i2, right;          /* da5c / d978 / da60 / d97c / d980 / da48 */
    u8 done, mixdone, wait, mixing, back, cylsnd;    /* da74 / da6c / da44 / da64 / da70 / cc38 */
    float speed, hold;                               /* cc24 / cc34 */
} fb;
static s32 fb_hist[3];       /* 0x57da50[3]: [0] = first target; all -1 after a wrong mix (never otherwise written) */
/* ---- the droid-factory conveyor (LSW1 0x54a6e4 / 0x54a6e8; cut 51 "ep2_droidfactory_conveyor")
 *  0 running (level start 0x2504d8), 1 stop requested (gadget whose cut_scene is cut 51 activates: 0x2948b0 +0x70 ==
 *  0x33; in Factory_B that is "stop_conveyor"), 2 stopped: the cut 51 case of 0x2ad198 sees time cross 20.0 in
 *  state 1, keeps that time and holds the cut there (time = kept, speed 0) from then on. While not stopped it plays
 *  Fac_StampHydros at time 65 and Fac_StampImpacts at 155 at three stamp positions (0x36a0a8), and chars on belt
 *  surfaces (LSW1 surface flag 0x200 = types 28/29) get x velocity -0.575 once the cut is past 32.0 (0x272ad0). */
volatile s32 l1p_fb_conveyor;
static float fbc_kept, fbc_prev; static u8 *fbc_cut, *fbc_stop; static s32 fbc_stop_st;
#define CUT_INST(rec)  ((rec) ? *(u8 *volatile *)((rec) + 4) : 0)
#define CUTI_FLAGS(i)  (*(volatile u32 *)((i) + 0x88))         /* LSW1 +0x84 */
#define CUTI_TIME(i)   (*(volatile float *)((i) + 0x90))       /* LSW1 +0x8c (PSP 0x4551c / 0x49070) */
#define CUTI_SPEED(i)  (*(volatile float *)((i) + 0x98))       /* LSW1 +0x94 */
static u8 *bs_area;
void l1p_level_reset(void)            /* LSW1 0x2504d8: 0x54a6e4 = 0; also rebinds the blow-up steps below */
{
    l1p_fb_conveyor = 0; fbc_kept = 0.0f; bs_area = 0;
}
static void fbc_start(u8 *area)
{
    u8 *i;
    fbc_cut = GAMEL1_cut_find(area, "ep2_droidfactory_conveyor");
    fbc_stop = GAMEL1_gizmo_find(area, "stop_conveyor");
    fbc_stop_st = fbc_stop ? G_STATE(fbc_stop) : 0;
    i = CUT_INST(fbc_cut);
    fbc_prev = i ? CUTI_TIME(i) : 0.0f;
}
static void fbc_frame(void)
{
    static const float stamp[3][3] = { { 4.12f, -1.5f, -10.44f }, { 12.68f, -1.5f, -10.44f }, { 15.11f, -1.5f, -10.44f } };
    u8 *i; float t; const char *snd = 0; int k;
    if (fbc_stop) {                                             /* 0x2948b0 on the cut-51 gadget: state = 1 */
        s32 st = G_STATE(fbc_stop);
        if (st != 0 && fbc_stop_st == 0) l1p_fb_conveyor = 1;
        fbc_stop_st = st;
    }
    i = CUT_INST(fbc_cut);
    if (!i || !(CUTI_FLAGS(i) & 2)) return;                     /* case 51 runs for a playing cut (+0x84 & 2) */
    if (l1p_fb_conveyor == 2) { CUTI_TIME(i) = fbc_kept; CUTI_SPEED(i) = 0.0f; }
    t = CUTI_TIME(i);
    if (l1p_fb_conveyor == 1 && fbc_prev < 20.0f && 20.0f <= t) { l1p_fb_conveyor = 2; fbc_kept = t; }   /* 0x360a14 */
    if (l1p_fb_conveyor != 2) {
        if (fbc_prev < 65.0f && 65.0f <= t) snd = "Fac_StampHydros";          /* 0x36a09c */
        else if (fbc_prev < 155.0f && 155.0f <= t) snd = "Fac_StampImpacts"; /* 0x36a0a0 */
        if (snd) for (k = 0; k < 3; k++) GAMEL1P_sfx(snd, stamp[k]);
    }
    fbc_prev = t;
}
/* jal 0x1806ec -> l1p_belt: PSP char update, on the ground on a surface with PSP flag 0x100 (types 28/29, the same
 * types as LSW1's flag 0x200) it calls 0x1290d8(char, char+0xde8) (+0xde8/+0xdf0 = LSW1 +0xf18/+0xf20 velocity). */
void l1p_belt(u8 *chr, float *vel)
{
    u8 *a = GAME_cur_area, *i;
    GAMEL1P_belt_lsw2(chr, vel);
    if (!a || *(volatile s32 *)(a + 0x11c) != 255 || l1p_fb_conveyor == 2) return;   /* LSW1 area index 0x42 */
    i = CUT_INST(fbc_cut);
    if (i && 32.0f <= CUTI_TIME(i)) vel[0] -= 0.575f;                                 /* 0x360a18 */
}
static void fb_button(s32 k)  /* LSW1 0x2e0458: light only the button of colour k (0 orange, 1 green, 2 purple) */
{
    int i;
    if ((u32)k >= 3) return;
    for (i = 0; i < 3; i++) if (HANDLE_OK(fb.but[i])) GAMEL1P_show(fb.but[i], 0);
    if (HANDLE_OK(fb.but[k])) GAMEL1P_show(fb.but[k], 1);
}
static s32 fb_mix(s32 a, s32 b)
{
    if ((a == 0 && b == 1) || (a == 1 && b == 0)) return 3;
    if ((a == 2 && b == 1) || (a == 1 && b == 2)) return 4;
    if ((a == 0 && b == 2) || (a == 2 && b == 0)) return 5;
    return -1;
}
static s32 fb_roll(void) { return (s32)(GAMEL1P_rand16() & 0xffff) / 0x5556 + 3; }   /* LSW1 0x240448 */
void l1p_255_start(u8 *area)                                  /* LSW1 0x2df9e0 */
{
    static const char *const cn[6] = { "red", "yellow", "blue", "orange1", "green1", "purple" };
    static const char *const bn[3] = { "but_orange", "but_green", "but_purple" };
    static const char *const jn[3] = { "red_juice", "yellow_juice", "blue_juice" };
    static const char *const on[3] = { "off_purple", "off_green", "off_orange" };
    int i;
    u8 *z = (u8 *)&fb; for (i = 0; i < (int)sizeof fb; i++) z[i] = 0;
    fb.target = fb_roll(); fb_hist[0] = fb.target;
    for (i = 0; i < 6; i++) GAMEL1_special_obj(AREA_SCENE(area), fb.col[i], cn[i], 1);
    for (i = 0; i < 3; i++) GAMEL1_special_obj(AREA_SCENE(area), fb.but[i], bn[i], 1);
    fb_button(fb.target - 3);
    for (i = 0; i < 3; i++) fb.juice[i] = GAMEL1_gizmo_find(area, jn[i]);
    fb.tube = GAMEL1_special_find(area, "mini_tube", 0);
    GAMEL1_special_obj(AREA_SCENE(area), fb.green, "green_light_on2", 1);
    for (i = 0; i < 3; i++) GAMEL1_special_obj(AREA_SCENE(area), fb.off[i], on[i], 1);
    fb.i1 = fb.i2 = -1; fb.mixed = -1;
    fbc_start(area);
}
/* LSW1 area (re)start switch 0x23ac70, Factory_B case: 0x2adf00(0x33) starts cut 51, the conveyor, every load and restart.
 * It is an in-game cut (LSW1 record +0x3c = 0; the installer gives its .txt in_game), so it runs in the background. */
static u8 fbc_play;
void l1p_255_init(u8 *area)                                   /* LSW1 0x255060 -> 0x2e03a8 */
{
    (void)area;
    fbc_play = 1;                                             /* started on the next frame, as the podrace's entry cuts */
    fb.mixdone = 0; fb.wait = 0; fb.mixing = 0; fb.right = 0;
    fb.v_stop = var_find("ConveyorStopped");
}
static float fb_ramp(float cur, float to, float dt)
{
    if (to < cur) { cur -= dt * FB_RAMP_RATE; if (cur < to) cur = to; }
    else if (cur < to) { cur += dt * FB_RAMP_RATE; if (to < cur) cur = to; }
    return cur;
}
static void fb_anim(void)                                     /* LSW1 0x2dfbb8 */
{
    u8 *an;
    if (fb.hold > 0.0f) { fb.hold -= GAME_dt; if (fb.hold <= 0.0f) fb.back = 1; return; }
    if (fb.mixed < 0 || fb.mixed > 5) return;
    an = GAMEL1_special_anim(fb.col[fb.mixed]);
    fb.anim = an;
    if (!an) return;
    if (!fb.back) {
        float t = ANIM_TIME(an);
        if (!(ANIM_FLAGS(an) & 1) && t > 1.0f) { fb.speed = 0.0f; fb.hold = FB_HOLD; return; }
        {   /* stop once the end time of the target colour's model animation is reached (LSW1 model +0x50 table,
             * PSP model +0x54 table with u16 index +0x5c and 0x24888, as in 0x1a4c48) */
            u8 *model = (u8 *)fb.col[fb.target][0], *tab; void *ad;
            if (model && (tab = *(u8 **)(model + 0x54)) != 0 && (ad = *(void **)(tab + *(volatile u16 *)(an + 0x5c) * 4)) != 0
                && GAMEL1P_anim_len(ad) <= t) return;
        }
        ANIM_FLAGS(an) |= 1;
        fb.speed = fb_ramp(fb.speed, FB_RAMP_TO, GAME_dt);
        ANIM_SPEED(an) = ANIM_BASE(an) * fb.speed;
        fb.mixdone = 0;
        return;
    }
    if (!(ANIM_FLAGS(an) & 1) && ANIM_TIME(an) <= 1.0f) { fb.speed = 0.0f; fb.mixdone = 1; fb.mixing = 0; return; }
    if (ANIM_TIME(an) <= 0.0f) return;
    ANIM_FLAGS(an) |= 1;
    fb.speed = fb_ramp(fb.speed, -FB_RAMP_TO, GAME_dt);
    ANIM_SPEED(an) = ANIM_BASE(an) * fb.speed;
}
static s32 fb_first_open(u8 *skip)
{
    int j;
    for (j = 0; j < 3; j++) if (fb.juice[j] && fb.juice[j] != skip && G_STATE(fb.juice[j]) == 2) return j;
    return -1;
}
static void fb_frame(void)                                    /* LSW1 0x2dfe68 */
{
    if (!fb.done) {
        if (!fb.mixing) {
            if (!fb.wait) {
                fb.i1 = fb_first_open(0);
                if (fb.i1 == -1) fb.i2 = -1;
                else { fb.g1 = fb.juice[fb.i1]; fb.i2 = fb_first_open(fb.g1); }
                if (fb.i1 != -1 && fb.i2 != -1) {
                    fb.g2 = fb.juice[fb.i2];
                    fb.mixdone = 0; fb.mixing = 1; fb.back = 0;
                    fb.mixed = fb_mix(fb.i1, fb.i2);
                    GAMEL1_gizmo_close(0, fb.g1); GAMEL1_gizmo_close(0, fb.g2);
                    GAMEL1_gizmo_lock(0, fb.g1); GAMEL1_gizmo_lock(0, fb.g2);
                    fb.wait = 1;
                }
            } else if (fb.g1 && fb.g2 && G_STATE(fb.g1) == 0 && G_STATE(fb.g2) == 0) fb.wait = 0;   /* +0x18 & 8 both */
        } else {
            fb_anim();
            if (fb.mixdone) {
                int i;
                if (fb_mix(fb.i1, fb.i2) == fb.target) {
                    GAMEL1P_sfx("Fac_BonusBeep", GAMEL1P_pos(fb.but[0]));
                    if (++fb.right == 3) fb.done = 1;
                } else {
                    fb.right = 0;
                    fb_hist[0] = fb_hist[1] = fb_hist[2] = -1;
                }
                fb.hold = 0.0f; fb.i1 = fb.i2 = -1; fb.mixdone = 0; fb.mixing = 0;
                fb.prev = fb.target;
                do {
                    fb.target = fb_roll();
                    for (i = 0; i < fb.right && i < 3; i++) if (fb.target == fb_hist[i]) fb.target = fb.prev;
                } while (fb.target == fb.prev);
                fb_button(fb.target - 3);
            }
        }
        if (!fb.done) return;
    }
    if (fb.tube && !(SP_FLAGS(fb.tube) & 0x100)) {
        SP_FLAGS(fb.tube) |= 0x2042;
        GAMEL1P_special_update(fb.tube);                          /* 0x2b5438 = PSP 0x1a6bf4 */
        if (!fb.cylsnd) { fb.cylsnd = 1; GAMEL1P_sfx("Fac_BonusCylUp", GAMEL1P_pos(SP_HANDLE(fb.tube))); }
    }
}
void l1p_255_frame(u8 *area)                                  /* LSW1 0x2550a8 */
{
    if (fbc_play) {
        fbc_play = 0;
        if (GAMEL1_cut_find(area, "ep2_droidfactory_conveyor")) GAMEL1_play_cut(0, area, "ep2_droidfactory_conveyor");
    }
    fbc_frame();
    fb_frame();
    if (l1p_fb_conveyor != 2) GAMEL1P_sfx("FacB_BeltLp", 0);
    if (fb.v_stop) var_set(fb.v_stop, l1p_fb_conveyor == 2 ? 1.0f : 0.0f);
}
void l1p_255_f24(void)                                        /* LSW1 0x255120 -> 0x2e03d0: one light per right mix */
{
    int i;
    for (i = 0; i < fb.right && i < 3; i++)
        if (HANDLE_OK(fb.off[i])) GAMEL1P_draw(fb.green, GAMEL1P_special_mtx(fb.off[i]));
}

/* ======================= Bonus_B (301) LEGO letters ======================= */
static u8 *bb_l[20]; static u32 bb_pop[3]; static s8 bb_f; static u8 bb_done;
void l1p_301_start(u8 *area)                                  /* LSW1 0x24d8e8 */
{
    static const char *const n[20] = { "L_1", "L_2", "L_3", "L_4", "L_5", "E_1", "E_2", "E_3", "E_4", "E_5",
        "G_1", "G_2", "G_3", "G_4", "G_5", "O_1", "O_2", "O_3", "O_4", "O_5" };
    l1_find_specials(area, bb_l, n, 20);
    bb_f = 0; bb_done = 0;
    bb_pop[0] = bb_pop[1] = bb_pop[2] = 0;
    GAMEL1_special_obj(AREA_SCENE(area), bb_pop, "LEGO_pop", 1);
}
static int bb_chain(u8 *sl, u8 **o)   /* o[0] first built .. o[4] last built; 0 if the chain is shorter */
{
    u8 *b = sl ? *(u8 *volatile *)(sl + 8) : 0; int k;
    for (k = 4; k >= 0; k--) { if (!b) return 0; o[k] = b; b = SP_PREV(b); }
    return 1;
}
static int bb_ends(u8 **o, u8 *a, u8 *z) { return (o[0] == a && o[4] == z) || (o[4] == a && o[0] == z); }
void l1p_301_frame(u8 *area)                                  /* LSW1 0x24db28 */
{
    u8 *sl[4], *o[5]; int i;
    if (bb_f < 15) {
        for (i = 0; i < 4; i++) { sl[i] = slot_of(area, bb_l[i * 5]); if (!sl[i] || !sl[i][3]) return; }
        {   /* L: the first-built piece of the L slot is L_1 */
            u8 *b = *(u8 *volatile *)(sl[0] + 8);
            if (b) { while (SP_PREV(b)) b = SP_PREV(b); if (b == bb_l[0]) bb_f |= 8; }
        }
        if (bb_chain(sl[1], o) && o[2] == bb_l[7] && bb_ends(o, bb_l[5], bb_l[9])) bb_f |= 4;     /* E: middle E_3 */
        if (bb_chain(sl[2], o) && o[1] == bb_l[11] && bb_ends(o, bb_l[10], bb_l[14])) bb_f |= 2;  /* G: 2nd G_2 */
        if (bb_chain(sl[3], o) && bb_ends(o, bb_l[15], bb_l[19])) bb_f |= 1;                    /* O */
        return;
    }
    if (bb_f == 15 && bb_pop[2] && !bb_done) {               /* TT's PSP port of the same code tests handle +8 */
        u8 *an = GAMEL1_special_anim(bb_pop);
        if (!an) return;
        if (!(ANIM_FLAGS(an) & 1) && ANIM_TIME(an) > 1.0f) { bb_done = 1; return; }
        ANIM_FLAGS(an) |= 1;
        ANIM_SPEED(an) = ANIM_BASE(an);
    }
}

/* ======================= LSW1 0x292bf0: complete a force object for a character ======================= */
/* PSP: ActivateGadget's obstacle play (0x188408(0, g, 1, 0), which plays to the end and runs the obstacle camera
 * 0x188180), then LSW1's feedback for `chr`: no pad (LSW1 +0xec8 == 0) -> camera shake 0.5 (0x235920 ->
 * PSP 0x1068e8 on camera 0x36ed00); type=door obstacle (LSW1 gizmo +0x22 == 1) -> rumble 0.5; else 0x25cbd0:
 * rumble 1.0 + second motor 0.5. */
int l1p_gizmo_type(u8 *g)      /* LSW1 gizmo +0x22 (0x29c978): 1 door, 2 gadget, 0 other (lsw1_gizmo_types.c) */
{
    const l1p_gztype *t; s32 id;
    if (!g || !GAME_cur_area) return 0;
    id = *(volatile s32 *)(GAME_cur_area + 0x11c);
    for (t = l1p_gizmo_types; t->name; t++) {
        const char *a = t->name, *b = (const char *)g;          /* PSP gizmo name at +0 (0x187a1c) */
        if (t->area != id) continue;
        while (*a && (*a | 0x20) == (*b | 0x20)) { a++; b++; }   /* case-blind like 0x187a1c's 0x532c */
        if (!*a && !*b) return t->type;
    }
    return 0;
}
/* Chain steps whose only Force objects are type 25 / 26 with a blowup record (gen_blowsteps.py; Gungan_A's MTT:
 * mtt_engine_3d after the three engine Forces, then the wreck's mtt_exp_4a / 11a and mtt_exp_9a). LSW1's obstacle
 * update plays a step once all of its objects are done (0x294ffc counts records with +0x20 & 0x101 and plays the
 * obstacle, 0x2948b0 at 0x2951a0, when the count is the whole list, 0x295188). Type 26 is blown up by the Force chooser
 * without the button (0x27e6b0, the test skipped at 0x27f2cc; 0x27f6ac -> 0x27f880); type 25 by hits (0x2b5df0 from a
 * shot 0x23bf00 or a melee hit 0x27c8d0, -> 0x2b5438 -> 0x2b1050). The PSP blows both up the same way (record
 * +0x20 |= 0x101), but its step state is derived from the step's animated objects only (0x1e8b84), so a step with none
 * stays at state 0 and nothing played it: Gungan_A's chain stopped at mtt_engine_3d, with no MTT explosion, no wreck,
 * and the nav links to it shut (#33).
 * When its chain reaches such a step (phase area +0x1d0 + chain == step, as ObstacleChainPhase 0x1b5e2c reads it; the
 * step start 0x187d64 has reset its records) and all of the step's records are used (L1_SPECIAL_DONE), the step is
 * played (0x188408). One with animated objects then runs and ends as any played step; one still at state 0 after
 * BS_WAIT frames gets the request a finished Force object gives its obstacle (+0x70 |= 0x4000, PSP 0x1eb1a8 / 0x1a5cd8),
 * which the chain update 0x18ddd0 takes (0x18dea8) to move the chain on. A record that is not found never counts as
 * done (the step stays as before). Gizmos and records are bound once per area (area, id, gizmo list and the gizmo and record
 * counts; l1_bind in lsw1_cmds.c keys the same way), and l1p_level_reset clears the binding on every area start.
 * An auto_start row (autostart = 1) was already started by the engine when its chain reached it (0x18c158), so it is not
 * played again. The PSP ends a step whose parts have no animation only once all of those parts are hidden (0x1e86a8 at
 * 0x18df58: a shown part without an animation counts as not done); LSW1 ends it once the step's animations are over and
 * the blowups of its objects are done (0x291b40: other static parts do not count). Gungan_C's gate_exp step (chain 2,3)
 * keeps rock1-3, log_2 and the arches shown, so it never ended and the log (2,4) never fell. Such a row gets the end
 * request once all of its records are used and no animation of the step has been playing for BS_WAIT frames
 * (state 1 / 3 from 0x1e8b84 = playing; state 0 with animated parts = not played yet, as LSW1 0x291b40 waits for an
 * animation at its start: the level-0x1f auto_start delay at 0x18c158 may hold the play back). */
#define BS_MAXROWS 256                 /* gen_blowsteps.py checks the table fits */
#define BS_MAXREC  1024
#define BS_WAIT    4                   /* frames after the play for an animated step to leave state 0 (the
                                          * chain update derives it every frame; LSW1 moves on at once) */
#define BS_DONE    255
static u8 *bs_gz; static s32 bs_id = -1, bs_ngz, bs_nrec;
volatile u32 l1p_bs_plays;           /* steps played by this code (test hook: check_mtt.py) */
volatile u32 l1p_bs_ends;            /* end requests for auto_start rows and plain static steps (not counted above) */
static u8 *bs_g[BS_MAXROWS], bs_st[BS_MAXROWS];      /* per row: step gizmo; 0 idle, 1..BS_WAIT frames since play
                                                      * (auto_start rows: since the row became ready), BS_DONE */
static u16 bs_r0[BS_MAXROWS], bs_nr[BS_MAXROWS];     /* per row: its records in bs_rec */
static u8 *bs_rec[BS_MAXREC];                         /* 0 = not found: the row never plays */
/* Part group of a gizmo (+0x20): count u8 +0xf, 28-byte parts at +0x14; part +8 = object, +0xc = animation. */
#define GZ_GRP(g)      (*(u8 *volatile *)((g) + 0x20))
#define GRP_N(p)       (*(volatile u8 *)((p) + 0xf))
#define GRP_PART(p, k) (*(u8 *volatile *)((p) + 0x14) + 28 * (k))
static int gz_animated(u8 *g)                         /* 1 if any part of the step has an animation */
{
    u8 *p = GZ_GRP(g); int k;
    if (!p) return 0;
    for (k = 0; k < GRP_N(p); k++) if (*(u8 *volatile *)(GRP_PART(p, k) + 0xc)) return 1;
    return 0;
}
/* Plain static steps (LSW1 0x291c70 -> 0x291b40). LSW1 ends the current step of a chain once its animations are over and
 * the Force objects among its parts are done: 0x291b40 matches each part without an animation against the live Force
 * objects (level +0x574, the PSP's area +0x7f8 list, 0xc8 apart) and waits only while a matching one lacks +0x20 & 0x100;
 * other static parts do not count. So a step of static stand-ins ends at once (Retake_F's table8 makes way for
 * table8_blow, the Force blow-up; Jedi_B's pillar3_01ba for pillar3_01b) and a Force step ends when its objects are done
 * (L1Dooku_C's thrown projectile_02 -> projectile_02_re). The PSP keeps such a step until every part is hidden (0x1e86a8,
 * #97), so the next object never came. Every step with parts, none animated, and a next step (+0x8a, else +0x89 + 1)
 * that is not a table row above gets the end request once current, shown (+0x8b bit 0 clear) and its Force objects done
 * (a Force object's +0xc handle holds the scene object at +0x14, the part's +8). A last step is left alone: LSW1 changes
 * nothing when there is no next step (0x291d4c). */
#define SS_MAX   256
#define SS_LINKS 1024
static u8 *ss_g[SS_MAX], ss_st[SS_MAX], ss_linked[SS_MAX];  /* step gizmo; frames ready / BS_DONE; links 1 built, 2 no room */
static u16 ss_l0[SS_MAX], ss_nl[SS_MAX]; static u8 *ss_lnk[SS_LINKS]; static int ss_n, ss_nlnk;
static void ss_bind(u8 *a)
{
    u8 *volatile *gl = *(u8 *volatile *volatile *)(a + 0x250); s32 n = *(volatile s32 *)(a + 0x1cc); int k, j, i;
    ss_n = 0; ss_nlnk = 0;
    for (k = 0; gl && k < n && ss_n < SS_MAX; k++) {
        u8 *g = gl[k], *p; s8 ch, nx; int has = 0;
        if (!g || (ch = *(volatile s8 *)(g + 0x88)) == -1 || !(p = GZ_GRP(g)) || !GRP_N(p)) continue;
        for (i = 0; i < l1p_nblowsteps && i < BS_MAXROWS; i++) if (bs_g[i] == g) break;
        if (i < l1p_nblowsteps && i < BS_MAXROWS) continue;                    /* a table row: handled there */
        nx = *(volatile s8 *)(g + 0x8a);
        if (nx == -1) nx = *(volatile s8 *)(g + 0x89) + 1;
        for (j = 0; j < n && !has; j++)
            has = gl[j] && *(volatile s8 *)(gl[j] + 0x88) == ch && *(volatile s8 *)(gl[j] + 0x89) == nx;
        if (!has) continue;                                                    /* last step */
        ss_g[ss_n] = g; ss_st[ss_n] = 0; ss_linked[ss_n] = 0; ss_nl[ss_n] = 0; ss_n++;
    }
}
static int ss_link(u8 *a, int c)                      /* the step's Force objects (once); 0 if the pool is full */
{
    u8 *p = GZ_GRP(ss_g[c]), *fl = *(u8 *volatile *)(a + 0x7f8); s32 nf = *(volatile s32 *)(a + 0x7fc); int k, f;
    ss_l0[c] = ss_nlnk; ss_nl[c] = 0; ss_linked[c] = 1;
    for (k = 0; p && fl && k < GRP_N(p); k++) {
        u8 *ob = *(u8 *volatile *)(GRP_PART(p, k) + 8);
        if (!ob) continue;
        for (f = 0; f < nf; f++) if (*(u8 *volatile *)(fl + 0xc8 * f + 0x14) == ob) {
            if (ss_nlnk >= SS_LINKS) return 0;
            ss_lnk[ss_nlnk++] = fl + 0xc8 * f; ss_nl[c]++;
        }
    }
    return 1;
}
static void ss_frame(u8 *a)
{
    int c, k;
    for (c = 0; c < ss_n; c++) {
        u8 *g = ss_g[c]; int ok = 1;
        if (*(volatile u8 *)(a + 0x1d0 + *(volatile s8 *)(g + 0x88)) != *(volatile u8 *)(g + 0x89)) { ss_st[c] = 0; continue; }
        if (ss_st[c] == BS_DONE) continue;
        if ((*(volatile u8 *)(g + 0x8b) & 1) || gz_animated(g)) { ss_st[c] = 0; continue; }  /* hidden / animated: engine's */
        if (ss_linked[c] == 2) continue;                                       /* no room for its links: as before */
        if (!ss_linked[c] && !ss_link(a, c)) { ss_linked[c] = 2; continue; }
        for (k = 0; k < ss_nl[c] && ok; k++) ok = (SP_FLAGS(ss_lnk[ss_l0[c] + k]) & 0x100) != 0;
        if (!ok) ss_st[c] = 0;
        else if (++ss_st[c] > BS_WAIT) { *(volatile u32 *)(g + 0x70) |= 0x4000; ss_st[c] = BS_DONE; l1p_bs_ends++; }
    }
}
static void bs_bind(u8 *a, s32 id)
{
    u8 *volatile *gl = *(u8 *volatile *volatile *)(a + 0x250); s32 n = *(volatile s32 *)(a + 0x1cc); int i, k, nr = 0;
    for (i = 0; i < l1p_nblowsteps && i < BS_MAXROWS; i++) {
        const l1p_blowstep *b = &l1p_blowsteps[i]; const char *o;
        bs_g[i] = 0; bs_st[i] = 0; bs_r0[i] = nr; bs_nr[i] = 0;
        if (b->area != id) continue;
        for (k = 0; gl && k < n; k++) {
            u8 *g = gl[k];
            if (g && *(volatile s8 *)(g + 0x88) == (s8)b->chain && *(volatile s8 *)(g + 0x89) == (s8)b->step) { bs_g[i] = g; break; }
        }
        for (o = b->objs; o && *o && nr < BS_MAXREC; nr++, bs_nr[i]++) {
            bs_rec[nr] = GAMEL1_special_find(a, o, 0);
            while (*o) o++;
            o++;
        }
    }
}
static int bs_used(int i)                             /* 1 once all of the row's records are used */
{
    int k;
    if (!bs_nr[i]) return 0;
    for (k = 0; k < bs_nr[i]; k++) if (!L1_SPECIAL_DONE(bs_rec[bs_r0[i] + k])) return 0;   /* (0 = not found: not done) */
    return 1;
}
void l1p_blowsteps_frame(void)
{
    u8 *a = GAME_cur_area, *gz, *g; s32 id, ngz, nrec; int i;
    if (!a) return;
    id = *(volatile s32 *)(a + 0x11c); gz = *(u8 *volatile *)(a + 0x250);
    ngz = *(volatile s32 *)(a + 0x1cc); nrec = *(volatile s32 *)(a + 0x7fc);
    if (!gz || nrec <= 0) return;                                             /* gizmos / records not loaded yet */
    if (a != bs_area || id != bs_id || gz != bs_gz || ngz != bs_ngz || nrec != bs_nrec) {
        bs_area = a; bs_id = id; bs_gz = gz; bs_ngz = ngz; bs_nrec = nrec; bs_bind(a, id); ss_bind(a);
    }
    for (i = 0; i < l1p_nblowsteps && i < BS_MAXROWS; i++) {
        const l1p_blowstep *b = &l1p_blowsteps[i];
        if (!(g = bs_g[i])) continue;
        if (*(volatile u8 *)(a + 0x1d0 + b->chain) != b->step) { bs_st[i] = 0; continue; }
        if (bs_st[i] == BS_DONE) continue;
        if (b->autostart) {                                                    /* started by the engine: end it */
            s32 st = G_STATE(g);                                               /* 0 with animations: not played yet */
            if (!bs_used(i) || st == 1 || st == 3 || (st == 0 && gz_animated(g))) bs_st[i] = 0;
            else if (++bs_st[i] > BS_WAIT) { *(volatile u32 *)(g + 0x70) |= 0x4000; bs_st[i] = BS_DONE; l1p_bs_ends++; }
            continue;
        }
        if (bs_st[i] == 0) {                                                   /* waiting for its objects */
            if (G_STATE(g) == 0 && bs_used(i)) { GAMEL1_obstacle_play(0, g, 1, 0); bs_st[i] = 1; l1p_bs_plays++; }
        } else if (G_STATE(g) != 0) bs_st[i] = BS_DONE;                        /* animated: the engine ends it */
        else if (++bs_st[i] > BS_WAIT) { *(volatile u32 *)(g + 0x70) |= 0x4000; bs_st[i] = BS_DONE; }
    }
    ss_frame(a);
}
void l1p_complete_gizmo(u8 *g, u8 *chr)
{
    int mode1 = l1p_gizmo_type(g) == 1;
    if (!g) return;
    GAMEL1_obstacle_play(0, g, 1, 0);
    if (!chr) return;
    if (!C_PAD(chr)) {
        bh_args a = BH_ARGS0; bh_ret r;
        a.i[0] = (u32)GAMEL1P_cam; a.f[0] = 0.5f;
        bh_call((void *)GAMEL1P_shake, &a, &r);
    } else if (mode1) rumble(0.5f, chr, 0);
    else { rumble(1.0f, chr, 0); rumble(0.5f, chr, 1); }
}

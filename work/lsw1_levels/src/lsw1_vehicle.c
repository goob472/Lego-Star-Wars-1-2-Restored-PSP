/* lsw1_vehicle.c - LSW1's vehicle areas ported to the LSW2 PSP engine:
 *   Gunship_A  (265; LSW1 index 76)  laser fences + mid-level checkpoint door
 *   Gunship_B  (266; LSW1 index 77)  "poop" at 15 s, 45 s countdown, 12 fuel cubes -> outro, timeout kills, gun lasers
 *   Dogfight_A (268; LSW1 index 86)  chris.c dogfight engine: speed curve, 170 enemy-wave splines, checkpoints
 * Source: Ghidra of SLUS_210.83 (work/dump_lsw1), LSW1 addresses quoted per function. Decode, PSP mapping and the
 * memory-only test plan: work/lsw1_areacode/port_vehicles.md. Every PSP field marked UNVERIFIED there is listed
 * with its test.
 *
 * Hook wiring: lsw1_a265_* / lsw1_a268_* / lsw1_a266_init / lsw1_a266_hud are defined here (the generated area
 * records reference them weakly). Gunship_B's start/frame already exist in lsw1_area_ep2.c and call
 * l1v_266_start / l1v_266_frame (diff in the report). */
#include "lsw1_vehicle.h"

/* ---------------------------------------------------------------- PSP engine (game_syms_vehicle.txt) */
extern void GAMEL1V_show_special(u32 *h, u32 on);          /* 0x15f78  = LSW1 0x114e50 (decompiles match)     */
extern u8 *GAMEL1V_special_mtx(u32 *h);                     /* 0x16420  matrix, +0x30 position (= LSW1 0x114ee8 - 0x30) */
extern s32 GAMEL1V_damage(u8 *attacker, u8 *victim, s32 amount, u32 flags); /* 0x137694 (0, chr, 1, 0) = LSW1 0x25bcc0 */
extern s32 GAMEL1V_kill(u8 *chr, s32 mode);                 /* 0x1341b4 (chr, 2) = LSW1 0x25abb8 (+0x29b = mode)   */
extern u8 GAMEL1V_cam[];                                    /* 0x36ed00 camera (LSW1 0x5475b0)                     */
extern char GAMEL1V_cam_shake_fn[];                         /* 0x1068e8 (f12 amount, a0 cam, a1 mode, a2 pos)       */
extern void GAMEL1V_tick(void);                             /* 0x159544 CountdownTimerTick/Tock = LSW1 0x270100     */
extern void GAMEL1V_sfx(const char *name, const float *pos);/* 0x9c9fc  = LSW1 0x1db8f8                            */
extern s32 GAMEL1V_particle(u8 *table, s32 idx, const float *pos); /* 0xe0fec (*(area+0x13c), idx, pos) = LSW1 0x200cf0 */
extern char GAMEL1V_start_spline[];                         /* 0x2531dc entry door name (LSW1 0x3670e0)             */
extern s32 GAMEL1V_entry_door(void);                        /* 0x125a44 = LSW1 0x24fee0 (respawn points from door)  */
extern void GAMEL1V_blowup_consume(u8 *b);                  /* 0x1a4a68 = LSW1 0x2b6e78 (+0x20 |= 0x100, &= ~0x1000) */
extern char GAMEL1V_atan_fn[];                              /* 0xe474 (f12 x, f13 z) -> s16 angle, 0 = +z, 0x4000 = +x */
extern s32 GAMEL1_stricmp(const char *a, const char *b);   /* 0x532c (game_syms_cmds.txt)                          */

/* ---------------------------------------------------------------- small helpers */
static inline float l1v_sqrt(float x) { float r; if (x <= 0.0f) return 0.0f; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }
static u32 l1v_seedf = 0x2345;                               /* LSW1's float generator 0x10ecc8, own seed */
static float l1v_randf(void)
{
    union { u32 u; float f; } v;
    l1v_seedf = l1v_seedf * 0x19660d + 0x3c6ef35f;
    v.u = (l1v_seedf & 0x7fffff) | 0x3f800000;
    return v.f - 1.0f;
}
static s16 l1v_atan(float x, float z)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = x; a.f[1] = z;
    bh_call((void *)GAMEL1V_atan_fn, &a, &r);
    return (s16)r.v0;
}
static void l1v_shake(float amount, u32 mode)                /* LSW1 0x235920(amount, cam, mode, 0) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = amount; a.i[0] = (u32)GAMEL1V_cam; a.i[1] = mode; a.i[2] = 0;
    bh_call((void *)GAMEL1V_cam_shake_fn, &a, &r);
}
#define NOINL_V __attribute__((noinline))
extern char GAMEL1V_sfx_loop_fn[];               /* 0x9ca88 = LSW1 0x1db990 (f12 pitch, a0 name, a1 pos) */
#define L1V_CF(c, o) (*(volatile float *)((u8 *)(c) + (o)))
#define L1V_PLAYER(i) (GAMEL1_players[i])
#define L1V_DEAD(c) (*(volatile s8 *)((u8 *)(c) + 0x29b) != 0)          /* LSW1 +0x286 */
#define L1V_INUSE(c) ((*(volatile u32 *)((u8 *)(c) + 0x20c) & 1) != 0) /* char slot used (0x132718) */
static void l1v_death_reset(void);                          /* vehicle-area death -> cut -> area restart (end of file) */
static void l1v_death_tick(u8 *area, const char *cut);
static const float *l1v_death_org;                            /* set by the gunship ticks; 0 = authored position */
extern void l1_hint_show(int lsw1_id, int force) __attribute__((weak));   /* src/lsw1_hud.c (LSW1 0x260b58) */
extern s32 GAMEL1V_stud_loss(u8 *chr, s32 mode);             /* 0x1d37dc = LSW1 0x25d0c8 */
extern volatile float GAMEL1V_cf_clock;                     /* 0x387be8 = LSW1 0x5478b0 cut-free area clock */
#define l1v_cf_clock GAMEL1V_cf_clock

/* LSW1 0x253640 "use door" with the 0x253c28 lookup: make door `name` the area's entry door (the respawn point when
 * the area restarts). PSP: door list area+0x1c0 stride 0xa0 count +0x1c4, name at +0 (0x125a44 compares it). */
static u8 *l1v_last_door;                                    /* LSW1 0x54a3c4, zeroed at area start (0x252ad0) */
static u8 *l1v_door_find(u8 *area, const char *name)
{
    u8 *d = *(u8 *volatile *)(area + 0x1c0);
    s32 i, n = *(volatile s32 *)(area + 0x1c4);
    if (!d) return 0;
    for (i = 0; i < n; i++, d += 0xa0) if (GAMEL1_stricmp(name, (const char *)d) == 0) return d;
    return 0;
}
static void l1v_use_door(u8 *area, const char *name)
{
    u8 *d = l1v_door_find(area, name);
    int i;
    if (!d || d == l1v_last_door) return;
    for (i = 0; i < 63 && d[i]; i++) GAMEL1V_start_spline[i] = (char)d[i];
    GAMEL1V_start_spline[i] = 0;
    GAMEL1V_entry_door();
    l1v_last_door = d;
}

/* ================================================================ laser fences (LSW1 0x249f98, Gunship_A and _B) */
typedef struct { const char *name; float on_t, off_t; } l1v_laser_def;   /* LSW1 records 0x360bd0 / 0x360d00 */
typedef struct { float t; s16 on, off; u32 h[3]; } l1v_laser;            /* +0xc timer, +0x10 state, +0x12 disabled */
static const l1v_laser_def l1v_las_a[] = {                               /* 0x360bd0 (14; no laser6) */
    { "laser1", 1.0f, 1.0f }, { "laser2", 1.0f, 1.0f }, { "laser3", 1.0f, 1.0f }, { "laser4", 1.0f, 1.0f },
    { "laser5", 1.0f, 1.0f }, { "laser7", 1.0f, 1.0f }, { "laser8", 1.0f, 1.0f }, { "laser9", 1.0f, 1.0f },
    { "laser10", 1.0f, 1.0f }, { "laser11", 1.0f, 1.0f }, { "laser12", 1.0f, 1.0f }, { "laser13", 1.0f, 1.0f },
    { "laser14", 1.0f, 1.0f }, { "laser15", 1.0f, 1.0f } };
static const l1v_laser_def l1v_las_b[] = {                               /* 0x360d00 */
    { "laser_a1", 1.0f, 1.0f }, { "laser_a2", 1.0f, 1.0f }, { "laser_b1", 1.0f, 1.0f }, { "laser_b2", 1.0f, 1.0f },
    { "laser_c1", 1.0f, 1.0f }, { "laser_c2", 1.0f, 1.0f }, { "laser_d1", 1.0f, 1.0f }, { "laser_d2", 1.0f, 1.0f } };
#define L1V_NLAS 14
static l1v_laser l1v_las[L1V_NLAS];
static const l1v_laser_def *l1v_ldef; static int l1v_nlas;
static s32 l1v_las_id = -1;                               /* area id (+0x11c) the handles belong to: stale handles never used */

static void l1v_las_start(u8 *area, const l1v_laser_def *def, int n)     /* LSW1 0x255410 / part of 0x24a5d8 */
{
    int i;
    l1v_ldef = def; l1v_nlas = n; l1v_las_id = *(volatile s32 *)(area + 0x11c);
    for (i = 0; i < n; i++) {
        l1v_laser *l = &l1v_las[i];
        l->h[0] = l->h[1] = l->h[2] = 0;
        GAMEL1_special_obj(*(void *volatile *)(area + 0x144), l->h, def[i].name, 1);
        if (l->h[1] | l->h[2]) { GAMEL1V_show_special(l->h, 0); l->off = 0; }
    }
}
static void l1v_las_init(int gunship_b)                                  /* LSW1 0x24a3c0 / 0x24a8d0 */
{
    int i;
    if (!GAME_cur_area || l1v_las_id != *(volatile s32 *)(GAME_cur_area + 0x11c)) return;
    for (i = 0; i < l1v_nlas; i++) {
        l1v_laser *l = &l1v_las[i];
        if (!(l->h[1] | l->h[2])) continue;
        GAMEL1V_show_special(l->h, 0);
        l->off = 0; l->on = 0;
        l->t = gunship_b ? (float)((i / 2) & 1) * 0.1f + 2.5f + (float)(i & 1) * 0.1f : (float)i * 0.1f;
    }
}
static struct { float t; s32 side; } l1v_hit[2];           /* veh+0x7d9 (3 / 4, 0 after any other hit), hit timer at the last look */
__attribute__((noinline)) static void l1v_hit_set(int k, int side, float t) { l1v_hit[k].side = side; l1v_hit[k].t = t; }
static void l1v_las_frame(u8 *area, int gunship_b, u8 *const *guns)     /* LSW1 0x249f98 */
{
    int i, k;
    if (l1v_las_id != *(volatile s32 *)(area + 0x11c)) return;
    for (i = 0; i < l1v_nlas; i++) {
        l1v_laser *l = &l1v_las[i];
        float *pos, dx, dz, w;
        if (!(l->h[1] | l->h[2])) continue;
        if (gunship_b && L1_SPECIAL_DONE(guns[i])) { l->off = 1; GAMEL1V_show_special(l->h, 0); }
        if (l->off) continue;
        l->t -= GAME_dt;
        if (l->t <= 0.0f) {
            l->on = (s16)(l->on == 0);
            l->t = l->on ? l1v_ldef[i].on_t : l1v_ldef[i].off_t;
            GAMEL1V_show_special(l->h, (u32)l->on);
            if (l->on) { u8 *m = GAMEL1V_special_mtx(l->h); if (m) GAMEL1V_sfx("GC_LaserBeam", (float *)(m + 0x30)); }
        }
        if (!l->on) continue;
        { u8 *m = GAMEL1V_special_mtx(l->h); if (!m) continue; pos = (float *)(m + 0x30); }
        if (!gunship_b) { dx = 0.0f; dz = -1.0f; w = 0.5f * 0.75f; }          /* LSW1 area 0x4c: (0,0,-1), 0x35d890 * 0.75 */
        else {                                                               /* radial beam: (x, 0, z) of its position */
            float len = l1v_sqrt(pos[0] * pos[0] + pos[2] * pos[2]);
            dx = len > 0.0f ? pos[0] / len : 0.0f; dz = len > 0.0f ? pos[2] / len : 0.0f;
            w = 0.5f * 1.25f;
        }
        for (k = 0; k < 2; k++) {
            u8 *p = L1V_PLAYER(k);
            float rx, rz, d; s8 side;
            if (!p || L1V_DEAD(p)) continue;
            rx = L1V_CF(p, 0x90) - pos[0]; rz = L1V_CF(p, 0x98) - pos[2];   /* LSW1 +0x8c */
            d = rx * dx + rz * dz;
            if (gunship_b) {
                if (d < 0.0f) continue;
                d = rz * dx - rx * dz;                                        /* rel rotated 0x4000 about y */
            }
            side = d < 0.0f ? 3 : 4;                                          /* 0x249f98: veh+0x7d9, which side was hit */
            if (d < 0.0f) d = -d;
            if (d < w) {
                GAMEL1V_damage(0, p, 1, 0);
                if (!L1V_DEAD(p)) {                                           /* LSW1: not killed -> knock + fx */
                    L1V_CF(p, 0x78) = 0.0f; L1V_CF(p, 0x80) = 0.0f;           /* LSW1 +0x74 / +0x7c velocity x/z */
                    l1v_hit_set(k, side, L1V_CF(p, 0xee8));
                    GAMEL1V_particle(*(u8 *volatile *)(area + 0x13c), 0x3c, (float *)(p + 0x90));   /* BeamHit (LSW1 0x40; PSP table shifted, audit) */
                }
            }
        }
    }
}

/* ================================================================ Gunship_A (265): +0x10 0x255410, +0x14 0x24a3c0,
 * +0x18 0x24a4e8. A player on path 0 past distance 12.1 makes "gunshipa_mid" the entry door (checkpoint), once. */
s8 l1v_ga_st;                                               /* LSW1 state byte 0x54a500 */
/* Area restart (after the death cut): both engines jump back to behind the area's _start and run only the engine reset and
 * the record's _init (LSW1 main 0x2247d0: 0x2259d0 -> 0x224ee4; PSP 0xf58e0 -> 0x1149cc). So whatever has to be new after
 * a restart - the death state and the players' placement too - belongs in _init; the LSW1 state of an area load stays in
 * _start (the hint, Gunship_A's checkpoint byte). */
void lsw1_a265_start(u8 *area) { l1v_ga_st = 0; l1v_last_door = 0; l1v_las_start(area, l1v_las_a, 14); }
/* LSW1 area (re)start switch 0x23ac70 (every load and restart, PSP: _init), Gunship_A case: a passed checkpoint (state 1)
 * becomes 2, and after the checkpoint door was used the area's gizmo chain 0 is set to step 2 (0x291ea0(area, 0, 2, 1)) */
extern void GAMEW_gizmo_state(u8 *area, s32 set, s32 state, s32 mode);    /* 0x188c9c = LSW1 0x291ea0 */
extern void GAMEL1_obstacle_reset(u8 *area, u8 *obstacle, const char *name, s32 mode);   /* 0x187e10 = LSW1 0x292860 */
void lsw1_a265_init(u8 *area)
{
    l1v_death_reset(); l1v_las_init(0);
    if (l1v_ga_st == 1) l1v_ga_st = 2;
    if (l1v_last_door) GAMEW_gizmo_state(area, 0, 2, 1);
}
void lsw1_a265_frame(u8 *area)
{
    int k;
    { static const float o[3] = { 10.0f, -1.0f, -20.0f }; l1v_death_org = o; }
    l1v_death_tick(area, "ep2_gunshipcavalry_explode");       /* LSW1 0x25abb8: level type 10 -> cut 0x3a */
    l1v_las_frame(area, 0, 0);
    if (l1v_ga_st) return;
    for (k = 0; k < 2; k++) {
        u8 *p = L1V_PLAYER(k);
        if (p && L1_CHAR_PATH(p) == 0 && L1_CHAR_PATHPOS(p) > 12.1f) {
            l1v_use_door(area, "gunshipa_mid");
            l1v_ga_st = 1;                                         /* + rumble(0, 0.1): no rumble on PSP */
            return;
        }
    }
}

/* ================================================================ Gunship_B (266): +0x10 0x24a5d8, +0x14 0x24a8d0,
 * +0x18 0x24aa10, +0x24 hud 0x2554a0. */
static u8 *gb_poop, *gb_cube[12], *gb_gun[8];
static u32 gb_poop_h[2][3];                                    /* the poop gadget's objects, hidden at start */
static u32 gb_globe[2][3];                                     /* globe2 / globe3 (LSW1 0x54a950 / 0x54a95c) */
s8 l1v_gb_st, l1v_gb_sub;                                       /* LSW1 0x54a500, 0x54a501 */
float l1v_gb_cd, l1v_gb_subt, l1v_gb_clock;                         /* 0x54a5ec countdown, 0x54a598, area clock 0x5478a0 */
float l1v_cd_pulse;                                            /* LSW1 0x367410 */
void l1v_266_start(u8 *area)
{
    static const char *const cube[12] = { "cube_a1blow", "cube_a2blow", "cube_b3blow", "cube_b1blow", "cube_b2blow",
        "cube_b3blow", "cube_c1blow", "cube_c2blow", "cube_c3blow", "cube_d1blow", "cube_d2blow", "cube_d3blow" };
    static const char *const gun[8] = { "gun_a1", "gun_a2", "gun_b1", "gun_b2", "gun_c1", "gun_c2", "gun_d1", "gun_d2" };
    static const char *const poop_obj[2] = { "globe4", "globe3_dust" };   /* gunship_b.txt obstacle "poop" */
    int i;
    gb_poop = GAMEL1_gizmo_find(area, "poop");
    l1_find_specials(area, gb_cube, cube, 12);
    l1_find_specials(area, gb_gun, gun, 8);
    l1v_las_start(area, l1v_las_b, 8);
    for (i = 0; i < 2; i++) {                                  /* LSW1 0x295b70(poop, 0): hide the gadget's parts */
        gb_poop_h[i][0] = gb_poop_h[i][1] = gb_poop_h[i][2] = 0;
        GAMEL1_special_obj(*(void *volatile *)(area + 0x144), gb_poop_h[i], poop_obj[i], 1);
        if (gb_poop_h[i][0]) GAMEL1V_show_special(gb_poop_h[i], 0);
    }
    for (i = 0; i < 2; i++) {                                  /* LSW1 0x24a638 / 0x24a654: 0x114bd8(scene, h, "globe2"/"globe3", 1) */
        gb_globe[i][0] = gb_globe[i][1] = gb_globe[i][2] = 0;
        GAMEL1_special_obj(*(void *volatile *)(area + 0x144), gb_globe[i], i ? "globe3" : "globe2", 1);
    }
    l1v_gb_st = 0; l1v_gb_sub = 0; l1v_gb_cd = 0.0f; l1v_gb_subt = 0.0f; l1v_gb_clock = 0.0f; l1v_last_door = 0;
}
void lsw1_a266_init(u8 *area)
{
    int i;
    /* LSW1 area (re)start switch 0x23ac70, Gunship_B case: the poop gadget back to its start (0x292860(poop, 0)) and
     * globe2 / globe3 hidden (0x114e50(h, 0) when handle[1] != 0); its 0x3606ac |= 0x40 is in the PSP death restart (0xe7) */
    if (gb_poop) GAMEL1_obstacle_reset(area, gb_poop, 0, 0);
    for (i = 0; i < 2; i++) if (gb_globe[i][1]) GAMEL1V_show_special(gb_globe[i], 0);
    l1v_death_reset();
    l1v_gb_st = 0; l1v_gb_sub = 0; l1v_gb_cd = 0.0f; l1v_gb_subt = 0.0f; l1v_gb_clock = 0.0f;
    l1v_las_init(1);
}
void l1v_266_frame(u8 *area)
{
    int i, fire = 0;
    { static const float o[3] = { 0.0f, -1.0f, -150.0f }; l1v_death_org = o; }
    l1v_death_tick(area, "ep2_gunshipcavalry_explode");       /* timeout / any death: cut 0x3a, then area restart */
    l1v_las_frame(area, 1, gb_gun);
    /* LSW1: if byte 0x54a503 != 0 -> hide globe2, show poop. Nothing in SLUS_210.83 stores to 0x54a503 (all
     * lui/sb|sh|sw pairs and the decompile checked; 0x24aa10 is its only reader): the branch never runs in LSW1. */
    l1v_gb_clock += GAME_dt;
    if (l1v_gb_st == 0) {
        float delay = 15.0f;                                   /* (retry count 0x3670d8 > 2: +count, max 30; never incremented) */
        if (!gb_poop || l1v_gb_clock < delay) return;
        l1v_gb_st = 1;
        GAMEL1_obstacle_play(0, gb_poop, 1, 0);                /* LSW1 0x2948b0(poop, 0) */
        l1v_gb_cd = 45.0f;
        l1v_cd_pulse = 1.0f;
        l1v_shake(-0.3f, 0);                                   /* + rumble(0.8, 0.1): no rumble on PSP */
        return;
    }
    if (l1v_gb_st != 1) return;
    *(volatile float *)(GAMEL1V_cam + 0x1d4) = 1.0f;          /* LSW1 0x235ca0(1, 1, 1, cam) = PSP 0x10680c */
    *(volatile float *)(GAMEL1V_cam + 0x1d8) = 1.0f;
    *(volatile float *)(GAMEL1V_cam + 0x1dc) = 1.0f;
    /* (LSW1 also pulses the rumble motor with the countdown here: no rumble on PSP) */
    if (l1v_gb_sub == 0) {
        int all = 1;
        for (i = 0; i < 12; i++) if (!L1_SPECIAL_DONE(gb_cube[i])) { all = 0; break; }
        if (all) { for (i = 0; i < 12; i++) GAMEL1V_blowup_consume(gb_cube[i]); l1v_gb_sub = 1; }
    } else if (l1v_gb_sub == 1) {
        l1v_gb_subt += GAME_dt;
        if (l1v_gb_subt >= 1.0f) { fire = 1; l1v_gb_sub = 2; }
    }
    if (fire) l1_end_cut("ep2_gunshipcavalry_outro");          /* LSW1 0x2ae670(0x3b); free play: level end */
    else {
        float nc = l1v_gb_cd - GAME_dt;
        if (nc > 0.0f) {
            if ((int)nc != (int)l1v_gb_cd) { l1v_cd_pulse = 1.25f; GAMEL1V_tick(); }
            l1v_gb_cd = nc;
            return;
        }
        l1v_gb_cd = nc;
        for (i = 0; i < 2; i++) {                              /* time up: kill both vehicles (fail) */
            u8 *p = L1V_PLAYER(i);
            if (p && !L1V_DEAD(p)) {
                GAMEL1V_kill(p, 2);                            /* LSW1 0x25abb8(p, 2) */
                if (*(volatile u32 *)(p + 0x20c) & 0x80) GAMEL1V_stud_loss(p, 1);   /* 0x25d0c8(p, 1): -2000 studs */
            }
        }
    }
    l1v_gb_st = 2;
}
void lsw1_a266_hud(void) { if (l1_hud_countdown) l1_hud_countdown(l1v_gb_cd, l1v_gb_st == 1 && l1v_gb_cd > 0.0f); }

/* ================================================================ Dogfight_A (268): LSW1 chris.c
 * +0x10 0x2d95a8 start, +0x14 0x2d9760 init, +0x18 0x2d9658 frame, +0x20 0x2d96f8 draw (ships/bolts/trails: the
 * PSP characters draw themselves here), +0x24 hud 0x2d9788 (empty). */
#include "lsw1_vehicle_fsp.h"

#define L1V_SHIPS 96                                    /* LSW1 chris+0x564d0, 0x130 each */
#ifndef L1V_MAX_CHARS
#define L1V_MAX_CHARS 60   /* PSP array: 64 slots, minus the 2 players + 2 spare; LSW1 peaks at ~52 ships, so all show */
#endif
#define L1V_MISSILE (-0x11e)
typedef struct {
    s8 alive, ally, has, fired, done, ammo, fin;
    s16 model, kind;              /* +0xfe model id, +0x100 target kind */
    s16 sid;                      /* +0x108 own spline id */
    s16 tgt;                      /* +0x104 target ship index, -1 none */
    const l1v_spline *sp;         /* +0xd4 */
    u8 *chr;                      /* PSP character drawing this ship */
    float pos[3], vel[3], seek[4], up[3];
    float u, speed, fire_t, fall, aim, spawn_t;   /* +0xd8, +0xf4, +0xe0, +0xe4, +0xcc, +0xf8 */
    s16 hp; float spin[2], R[9];                  /* +0x10c; falling: +0xe8, +0xec and the rows it tumbles with */
} l1v_ship;
l1v_ship l1v_df_ship[L1V_SHIPS];
float l1v_df_next[L1V_FSP_N]; s16 l1v_df_left[L1V_FSP_N];
float l1v_df_clock, l1v_df_t, l1v_df_tprev, l1v_df_rate, l1v_df_spd_tgt, l1v_df_spd; static float df_shake;   /* chris+0x6371c..0x63730, 0x36c934 */
float l1v_df_k918 = -3.0f;                           /* LSW1 global 0x36c918: 2.0 once P1 passes 435, never reset */
int l1v_df_nchars;
static const float df_curve[8][2] = {                   /* LSW1 0x36c968: {spline time, speed factor} */
    { 58.0f, 0.5f }, { 72.0f, 1.0f }, { 174.0f, 0.5f }, { 183.0f, 1.0f },
    { 207.0f, 0.5f }, { 220.0f, 1.0f }, { 313.0f, 0.5f }, { 335.0f, 1.0f } };

/* LSW1 0x2d4fb8: Catmull-Rom over the points, ends extended 10 units along the end segments; roll (w) linear */
static void df_eval(const l1v_spline *s, float u, float *out)
{
    const float (*p)[4] = &l1v_fsp_pt[s->first];
    int n = s->np, i, k;
    float f = u * (float)(n - 1), P0[4], P3[4];
    const float *a, *b, *c, *d;
    i = (int)f; f -= (float)i;
    if (n < 2) { for (k = 0; k < 4; k++) out[k] = p[0][k]; return; }
    if (i < 1) {
        float v[3], l;
        i = 0;
        for (k = 0; k < 3; k++) v[k] = p[0][k] - p[1][k];
        l = l1v_sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
        for (k = 0; k < 3; k++) P0[k] = p[0][k] + (l > 0.0f ? v[k] * (10.0f / l) : 0.0f);
        P0[3] = p[0][3]; a = P0;
    } else {
        if (i > n - 2) i = n - 2;                       /* LSW1 reads past the last point at u == 1 (never reached) */
        a = p[i - 1];
    }
    b = p[i]; c = p[i + 1];
    if (i < n - 2) d = p[i + 2];
    else {
        float v[3], l;
        for (k = 0; k < 3; k++) v[k] = p[n - 1][k] - p[n - 2][k];
        l = l1v_sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
        for (k = 0; k < 3; k++) P3[k] = p[n - 1][k] + (l > 0.0f ? v[k] * (10.0f / l) : 0.0f);
        P3[3] = p[n - 1][3]; d = P3;
    }
    for (k = 0; k < 3; k++)
        out[k] = 0.5f * (2.0f * b[k] + (c[k] - a[k]) * f + (2.0f * a[k] - 5.0f * b[k] + 4.0f * c[k] - d[k]) * f * f
                         + (3.0f * (b[k] - c[k]) - a[k] + d[k]) * f * f * f);
    out[3] = b[3] + f * (c[3] - b[3]);
}

static const char *df_char_name(int model, int type)
{
    if (model == L1V_MISSILE) return "BuzzDroid";
    /* if-chain, not a switch: the injector cannot relocate a switch jump table */
    if (type == 84) return "JediStarfighter_Yellow_Ep3";
    if (type == 85) return "JediStarfighter_Red_Ep3";
    if (type == 86) return "DroidTriFighter";
    if (type == 87) return "VultureDroid";
    if (type == 54) return "DroidStarFighter";
    return 0;
}
/* PSP character placement for a ship: position copies (+0x6c, +0x90, +0x9c, +0xa8), yaw shorts (+0x68, +0x6a,
 * +0x28a) and pitch (+0x288, stored negated) as the spawn 0x1b45e8 writes them. The render 0x10533c reads +0x28a /
 * +0x288 / +0x28c for every char in every mode but +0xf30 == 4 (no flying special case; LSW1 twin 0x22e248). */
static void df_place(l1v_ship *s)
{
    static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
    u8 *c = s->chr;
    int k;
    float h;
    if (!c) return;
    for (k = 0; k < 4; k++) {
        float *q = (float *)(c + off[k]);
        q[0] = s->pos[0]; q[1] = s->pos[1]; q[2] = s->pos[2];
    }
    h = s->vel[0] * s->vel[0] + s->vel[2] * s->vel[2];
    if (h > 0.0f || s->vel[1] != 0.0f) {
        s16 yaw = l1v_atan(s->vel[0], s->vel[2]);
        s16 pitch = l1v_atan(s->vel[1], l1v_sqrt(h));
        *(volatile s16 *)(c + 0x68) = yaw; *(volatile s16 *)(c + 0x6a) = yaw; *(volatile s16 *)(c + 0x28a) = yaw;
        *(volatile s16 *)(c + 0x288) = (s16)-pitch;
        /* 0x2d5ca0: banked to the spline point's roll. Render order roll, pitch, yaw = 0x10533c case 3 (the default 2 is
         * yaw, roll, pitch about the world axes); same mapping as the podrace rivals, proven by audit_pod_bank.py */
        *(volatile s16 *)(c + 0x28c) = (s16)(s32)s->seek[3];
        *(volatile u8 *)(c + 0xf30) = 3;
    }
}
#define DF_HP 100
static void df_drop_char(l1v_ship *s)
{
    if (s->chr) {
        if (L1V_INUSE(s->chr) && !L1V_DEAD(s->chr)) GAMEL1_char_remove(s->chr);
        s->chr = 0; l1v_df_nchars--;
    }
}
static void df_spawn_char(l1v_ship *s)
{
    const char *nm = df_char_name(s->model, s->sp ? s->sp->type : 0);
    u32 type; u8 *c;
    s16 yaw = (s->vel[0] != 0.0f || s->vel[2] != 0.0f) ? l1v_atan(s->vel[0], s->vel[2]) : 0;
    s->chr = 0;
#ifdef L1V_NO_SHIP_CHARS
    return;
#endif
    if (!nm || l1v_df_nchars >= L1V_MAX_CHARS) return;
    type = l1_type_id(nm);
    if (type == 0xff) return;                            /* not loaded in this level (DroidStarFighter: see report) */
    c = l1_spawn_ai(type, s->pos, (u32)(u16)yaw, 0, 0, 0);
    if (!c) return;
    *(volatile s8 *)(c + 0xf34) = DF_HP; *(volatile s8 *)(c + 0xf35) = DF_HP;   /* it must not die by itself: df_hit counts */
    s->chr = c; l1v_df_nchars++;
    df_place(s);
}

/* LSW1 0x2d5fa8: a ship starts on spline s */
static void df_ship_init(l1v_ship *s, const l1v_spline *sp, float spawn_t)
{
    const float (*p)[4] = &l1v_fsp_pt[sp->first];
    int k;
    for (k = 0; k < 3; k++) {
        s->pos[k] = p[0][k];
        s->vel[k] = sp->np > 1 ? p[1][k] - p[0][k] : 0.0f;  /* initial heading (0x2d5ca0 with p1 - p0); speed 0 */
        s->seek[k] = p[0][k];
    }
    s->seek[3] = p[0][3];
    s->up[0] = 0.0f; s->up[1] = 1.0f; s->up[2] = 0.0f;
    s->alive = 1; s->sp = sp; s->u = 0.0f; s->spawn_t = spawn_t;
    s->fired = 0; s->done = 0; s->fire_t = 0.0f; s->fall = 0.0f; s->aim = 0.0f; s->fin = 0;
    s->ally = (s8)(sp->type == 84 || sp->type == 85);
    s->model = sp->type == 87 ? -0x114 : sp->type == 86 ? -0x116 : sp->type == 54 ? -0x115 : (sp->type == 84 || sp->type == 85) ? -0x117 : sp->type;
    s->hp = 1;
    s->kind = sp->link; s->sid = sp->id; s->ammo = 1;   /* LSW1 leaves +0x102 has / +0x104 target of the slot's previous ship */
    s->speed = (sp->type >= 84 && sp->type <= 87) ? 22.5f : 50.0f;     /* 0x36: 50, scale 2.0 (+0xf0) */
    df_spawn_char(s);
    for (k = 0; k < 3; k++) s->vel[k] = 0.0f;
}

/* LSW1 0x2d61a0 (spline ships): 0 = fire, 1 = no target / out of range, 2 = not lined up. On 0, dir = the bolt
 * direction: the target lead r + tv * (along / (50 - tv.fwd)), pushed along the ship's "up" (+0xb0, re-chosen
 * before the first shot as lead x the ship row least aligned with it) by the aim offset (+0xcc); no target (-3):
 * straight ahead. Ship rows from its velocity (0x2d5ca0 without the spline roll). */
static float df_ptgt[3], df_pvel[3];                    /* LSW1 0x575990 / 0x5759a0: cached player target */
NOINL_V static void df_rows(const l1v_ship *s, float *R)  /* R[0..2] right, R[3..5] up, R[6..8] forward */
{
    float l = l1v_sqrt(s->vel[0] * s->vel[0] + s->vel[1] * s->vel[1] + s->vel[2] * s->vel[2]), h;
    if (l > 0.0f) { R[6] = s->vel[0] / l; R[7] = s->vel[1] / l; R[8] = s->vel[2] / l; }
    else { R[6] = 0.0f; R[7] = 0.0f; R[8] = 1.0f; }
    h = l1v_sqrt(R[6] * R[6] + R[8] * R[8]);                /* right = (0,1,0) x fwd */
    if (h > 0.0f) { R[0] = R[8] / h; R[1] = 0.0f; R[2] = -R[6] / h; } else { R[0] = 1.0f; R[1] = 0.0f; R[2] = 0.0f; }
    R[3] = R[7] * R[2] - R[8] * R[1]; R[4] = R[8] * R[0] - R[6] * R[2]; R[5] = R[6] * R[1] - R[7] * R[0];   /* fwd x right */
}
NOINL_V static int df_aim(l1v_ship *s, int both_players, float *dir)
{
    const float *tp, *tv;
    float R[9], r[3], l, along, d2, f10, a0, a1, a2;
    const float *p;
    int k;
    if (s->kind == -1) return 1;
    df_rows(s, R);
    if (s->kind == -3) { dir[0] = R[6]; dir[1] = R[7]; dir[2] = R[8]; return 0; }   /* no target: straight ahead */
    if (s->kind == -2) {
        if (both_players) {
            u8 *pl = L1V_PLAYER(l1v_randf() < 0.5f ? 0 : 1);
            for (k = 0; k < 3; k++) { df_ptgt[k] = L1V_CF(pl, 0x90 + 4 * k); df_pvel[k] = L1V_CF(pl, 0x78 + 4 * k); }
        }
        tp = df_ptgt; tv = df_pvel;
    } else {
        if (s->tgt < 0) return 1;
        if (!l1v_df_ship[s->tgt].alive) return 1;
        tp = l1v_df_ship[s->tgt].pos; tv = s->vel;           /* LSW1 uses its OWN velocity here (+0x60) */
    }
    l = l1v_sqrt(s->vel[0] * s->vel[0] + s->vel[1] * s->vel[1] + s->vel[2] * s->vel[2]);
    if (l <= 0.0f) return 2;
    for (k = 0; k < 3; k++) r[k] = tp[k] - s->pos[k];
    along = r[0] * R[6] + r[1] * R[7] + r[2] * R[8];
    if (along < 5.0f) return 1;                          /* 0x36c910 */
    if (along > 100.0f) return 1;                        /* 0x36c914 */
    d2 = r[0] * r[0] + r[1] * r[1] + r[2] * r[2];
    if ((along * along) / d2 < 0.969f) return 2;
    f10 = 50.0f - (tv[0] * R[6] + tv[1] * R[7] + tv[2] * R[8]);
    if (f10 < 1.0f) return 2;
    for (k = 0; k < 3; k++) r[k] += tv[k] * (along / f10);  /* lead */
    if (!s->fired) {
        a0 = r[0] * R[0] + r[1] * R[1] + r[2] * R[2]; a1 = r[0] * R[3] + r[1] * R[4] + r[2] * R[5];
        a2 = r[0] * R[6] + r[1] * R[7] + r[2] * R[8];
        if (a0 < 0.0f) a0 = -a0;
        if (a1 < 0.0f) a1 = -a1;
        if (a2 < 0.0f) a2 = -a2;
        if (a0 < a1) p = a2 <= a0 ? R + 6 : R; else p = a2 <= a1 ? R + 6 : R + 3;
        s->up[0] = r[1] * p[2] - r[2] * p[1]; s->up[1] = r[2] * p[0] - r[0] * p[2]; s->up[2] = r[0] * p[1] - r[1] * p[0];
        l = l1v_sqrt(s->up[0] * s->up[0] + s->up[1] * s->up[1] + s->up[2] * s->up[2]);
        if (l > 0.0f) for (k = 0; k < 3; k++) s->up[k] /= l;
    }
    if (s->aim != 0.0f) for (k = 0; k < 3; k++) r[k] += s->up[k] * s->aim;
    l = l1v_sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);
    if (l <= 0.0f) return 2;
    for (k = 0; k < 3; k++) dir[k] = r[k] / l;
    return 0;
}

/* ---- LSW1 bolts (chris+0x636d0: 256 x 0x60): 0x2d4d88 spawn (life 2.5, speed 75 = 0x2d61a0's f12), 0x2d4b30 move:
 * pos += vel*dt, a player within 1 unit takes 1 hit (0x25bcc0(0, p, 1)) and the bolt dies (any bolt, ally ones too),
 * life -= dt. 0x2d8520 draws core + glow (LSW1 models 282/283 red, 284/285 blue -> PSP general slots 0x19/0x1a,
 * 0x1d/0x1e) with the bolt matrix turned 0x4000 about x (0x10c628). */
#define L1V_BOLTS 256
typedef struct { float pos[3], vel[3], life; s8 type; } l1v_bolt;
l1v_bolt l1v_bolt_l[L1V_BOLTS];
static int l1v_bolt_next;
extern float GAMEL1V_cam_mtx[16];
static float df_cam_d2(const float *p)
{
    float x = p[0] - GAMEL1V_cam_mtx[12], y = p[1] - GAMEL1V_cam_mtx[13], z = p[2] - GAMEL1V_cam_mtx[14];
    return x * x + y * y + z * z;
}
NOINL_V static void l1v_bolt_fire(const l1v_ship *s, const float *dir)
{
    int i, j, k;
    l1v_bolt *b = 0;
    for (j = 0; j < L1V_BOLTS; j++) {                      /* first free from the last used slot, then from 0 */
        i = (l1v_bolt_next + j) % L1V_BOLTS;
        if (l1v_bolt_l[i].life == 0.0f) { b = &l1v_bolt_l[i]; l1v_bolt_next = i; break; }
    }
    if (!b) return;
    if (df_cam_d2(s->pos) < 40000.0f) {                   /* within 200 of the camera */
        if (s->model == -0x116) GAMEL1V_sfx("Dog_TriFighterGuns", s->pos);
        else if (s->model == -0x117) GAMEL1V_sfx("Dog_CloneARC170Gun", s->pos);
        else if (s->model == -0x115 || s->model == -0x114) GAMEL1V_sfx("Dog_DroidFighterBlast", s->pos);
    }
    for (k = 0; k < 3; k++) { b->pos[k] = s->pos[k]; b->vel[k] = dir[k] * 75.0f; }
    b->life = 2.5f; b->type = (s8)(s->model == -0x117);
}
NOINL_V static void l1v_bolt_move(void)
{
    int i, k;
    for (i = 0; i < L1V_BOLTS; i++) {
        l1v_bolt *b = &l1v_bolt_l[i];
        if (b->life == 0.0f) continue;
        for (k = 0; k < 3; k++) b->pos[k] += b->vel[k] * GAME_dt;
        for (k = 0; k < 2; k++) {
            u8 *p = L1V_PLAYER(k);
            float x, y, z;
            if (!p || !(*(volatile u32 *)(p + 0x20c) & 0x80)) continue;
            x = b->pos[0] - L1V_CF(p, 0x90); y = b->pos[1] - L1V_CF(p, 0x94); z = b->pos[2] - L1V_CF(p, 0x98);   /* LSW1 +0xf4 */
            if (x * x + y * y + z * z < 1.0f) { b->life = 0.0f; GAMEL1V_damage(0, p, 1, 0); }
        }
        b->life -= GAME_dt;
        if (b->life < 0.0f) b->life = 0.0f;
    }
}
extern char GAMEL1V_model_fn[];
static float l1v_mtx[16] __attribute__((aligned(16)));
NOINL_V static void l1v_model(int slot)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)slot; a.i[1] = (u32)l1v_mtx;
    bh_call((void *)GAMEL1V_model_fn, &a, &r);
}
NOINL_V static void l1v_bolt_draw(void)
{
    int i;
    for (i = 0; i < L1V_BOLTS; i++) {
        l1v_bolt *b = &l1v_bolt_l[i];
        float f[3], rt[3], up[3], l, h;
        if (b->life == 0.0f) continue;
        l = l1v_sqrt(b->vel[0] * b->vel[0] + b->vel[1] * b->vel[1] + b->vel[2] * b->vel[2]);
        if (l <= 0.0f) continue;
        f[0] = b->vel[0] / l; f[1] = b->vel[1] / l; f[2] = b->vel[2] / l;
        h = l1v_sqrt(f[0] * f[0] + f[2] * f[2]);
        if (h > 0.0f) { rt[0] = f[2] / h; rt[1] = 0.0f; rt[2] = -f[0] / h; } else { rt[0] = 1.0f; rt[1] = 0.0f; rt[2] = 0.0f; }
        up[0] = f[1] * rt[2] - f[2] * rt[1]; up[1] = f[2] * rt[0] - f[0] * rt[2]; up[2] = f[0] * rt[1] - f[1] * rt[0];
        /* rows right, up, forward turned 0x4000 about x: row1 = forward, row2 = -up */
        l1v_mtx[0] = rt[0]; l1v_mtx[1] = rt[1]; l1v_mtx[2] = rt[2]; l1v_mtx[3] = 0.0f;
        l1v_mtx[4] = f[0]; l1v_mtx[5] = f[1]; l1v_mtx[6] = f[2]; l1v_mtx[7] = 0.0f;
        l1v_mtx[8] = -up[0]; l1v_mtx[9] = -up[1]; l1v_mtx[10] = -up[2]; l1v_mtx[11] = 0.0f;
        l1v_mtx[12] = b->pos[0]; l1v_mtx[13] = b->pos[1]; l1v_mtx[14] = b->pos[2]; l1v_mtx[15] = 1.0f;
        l1v_model(b->type ? 0x1d : 0x19);                    /* LSW1 0x36c8c0[type]: 282 / 284 */
        l1v_model(b->type ? 0x1e : 0x1a);                    /* LSW1 0x36c8d0[type]: 283 / 285 */
    }
}
/* ship engine loops (0x2d6640): pitch from the camera depth d = (pos - cam).cam_fwd: d >= 0 -> 1, d < -2 ->
 * 0.5, else d * 0.25 + 1; tri-fighter / droid+vulture only while they have hit points, Jedi (ARC-170 loop) always */
NOINL_V static void df_engine(const l1v_ship *s)
{
    const char *nm = 0;
    float d = (s->pos[0] - GAMEL1V_cam_mtx[12]) * GAMEL1V_cam_mtx[8] + (s->pos[1] - GAMEL1V_cam_mtx[13]) * GAMEL1V_cam_mtx[9]
            + (s->pos[2] - GAMEL1V_cam_mtx[14]) * GAMEL1V_cam_mtx[10];
    bh_args a = BH_ARGS0; bh_ret r;
    if (0.0f <= d) d = 1.0f;
    else if (d < -2.0f) d = 0.5f;
    else d = d * 0.25f + 1.0f;
    if (s->model == -0x116) { if (s->fall <= 0.0f) nm = "Dog_TriFighterEngLp"; }
    else if (s->model == -0x117) nm = "Dog_CloneARC170EngLp";
    else if ((s->model == -0x115 || s->model == -0x114) && s->fall <= 0.0f) nm = "Dog_DroidFighterEngLp";
    if (!nm) return;
    a.f[0] = d; a.i[0] = (u32)nm; a.i[1] = (u32)s->pos;
    bh_call((void *)GAMEL1V_sfx_loop_fn, &a, &r);
}
/* ---- a ship is hit (LSW1 0x2d8cc0, 0x2d6640): DogBits fly off, studs once per ship, the ship falls tumbling for 2 s with smoke,
 * EXPOL_02 when it is hit and when it is gone. A third hit ends the fall at once. */
extern char GAMEL1S_stud_spawn_fn[]; extern u32 GAMEL1S_pickup_type(void); extern char GAMEP_emit_start[];
extern int GAMEL1_stricmp(const char *a, const char *b);
extern s32 lsw1_effect_index(const char *name);
extern char GAMEF_emit[]; extern s32 lsw1_fx_count(s32 n);
extern float GAMEL1V_sin16(u32 a);
static s32 fx_trail = -1, fx_boom = -1, fx_smoke = -1, fx_bits = -1;
static struct { s16 type; float t; } df_paid[256]; static int df_npaid;
static void df_fx_find(void)
{
    u8 *area = GAME_cur_area, *t = area ? *(u8 *volatile *)(area + 0x140) : 0, *e; int i, n;
    fx_boom = lsw1_effect_index("EXPOL_02"); fx_smoke = lsw1_effect_index("DogSmoke"); fx_trail = lsw1_effect_index("DogTrail"); fx_bits = -1; df_npaid = 0;
    if (!t) return;
    n = *(volatile s32 *)(t + 4); e = *(u8 *volatile *)(t + 8);
    for (i = 0; i < n; i++, e += 0x14)
        if (*(volatile s32 *)e != -1 && GAMEL1_stricmp((char *)e + 4, "DogBits") == 0) { fx_bits = *(volatile s32 *)e; return; }
}
static void df_play(s32 idx, float *pos)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (idx < 0 || !GAME_cur_area) return;
    a.i[0] = *(volatile u32 *)(GAME_cur_area + 0x13c); a.i[1] = (u32)idx; a.i[2] = (u32)pos; a.i[3] = (u32)lsw1_fx_count(1);   /* one, as LSW1 (lsw1_fx.c) */
    bh_call((void *)GAMEF_emit, &a, &r);
}
static u32 df_reward(const l1v_ship *s)                 /* 0x2d8bf0: each ship pays once, also after a restart from a checkpoint */
{
    int i;
    for (i = 0; i < df_npaid; i++) if (df_paid[i].type == s->sp->type && df_paid[i].t == s->spawn_t) return 0;
    if (df_npaid >= 256) return 0;
    df_paid[df_npaid].type = s->sp->type; df_paid[df_npaid].t = s->spawn_t; df_npaid++;
    return s->model == -0x116 ? 500 : 1000;
}
NOINL_V static void df_hit(l1v_ship *s)
{
    bh_args a = BH_ARGS0; bh_ret r; u32 v = df_reward(s); int k;
    if (v) {
        a.f[0] = 2.0f; a.f[1] = 1.0f; a.f[2] = 2000000.0f;
        a.i[0] = v; a.i[1] = GAMEL1S_pickup_type(); a.i[2] = 0; a.i[3] = (u32)s->pos; a.i[4] = 0; a.i[5] = 0xffffffffu; a.i[6] = 0; a.i[7] = 1; a.stk[0] = 0;
        bh_call((void *)GAMEL1S_stud_spawn_fn, &a, &r);
    }
    if (fx_bits != -1) { bh_args b = BH_ARGS0; b.i[0] = (u32)fx_bits; b.i[1] = (u32)s->pos; b.i[2] = 1; bh_call((void *)GAMEP_emit_start, &b, &r); }
    if (df_cam_d2(s->pos) < 40000.0f) {
        if (s->hp < 1) GAMEL1V_sfx("Ep3_1_ExplosionXXL", s->pos);
        else if (s->model == -0x116) GAMEL1V_sfx("Dog_TriFighterHit", s->pos);
        else if (s->model == -0x114 || s->model == -0x115) GAMEL1V_sfx("Dog_DroidFighterHit", s->pos);
    }
    if (--s->hp == 0) {
        s->fall = 2.0f;
        s->vel[1] += l1v_randf() * 11.0f;
        for (k = 0; k < 2; k++) s->spin[k] = l1v_randf() * 65536.0f - 32768.0f;
        df_play(fx_boom, s->pos);
    } else if (s->hp == -2) s->fall = 0.0f;
}
NOINL_V static void df_turn(float *a, float *b, float ang)   /* LSW1 0x10c628 / 0x10c938: two rows turned into each other */
{
    u32 w = (u32)(s32)ang & 0xffff; float s = GAMEL1V_sin16(w), c = GAMEL1V_sin16((w + 0x4000) & 0xffff), t; int k;
    for (k = 0; k < 3; k++) { t = a[k]; a[k] = c * t + s * b[k]; b[k] = c * b[k] - s * t; }
}
NOINL_V static void df_fall(l1v_ship *s)
{
    static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
    u8 *c = s->chr; int k; float *R = s->R, h; s16 yaw;
    s->fall -= GAME_dt;
    if (s->fall <= 0.0f) { df_play(fx_boom, s->pos); df_drop_char(s); s->alive = 0; return; }
    df_turn(&R[3], &R[6], s->spin[0] * GAME_dt * 4.0f); df_turn(&R[0], &R[3], s->spin[1] * GAME_dt * 4.0f);
    for (k = 0; k < 3; k++) s->pos[k] += s->vel[k] * GAME_dt;
    df_play(fx_smoke, s->pos);
    if (!c) return;
    for (k = 0; k < 4; k++) { float *q = (float *)(c + off[k]); q[0] = s->pos[0]; q[1] = s->pos[1]; q[2] = s->pos[2]; }
    h = l1v_sqrt(R[6] * R[6] + R[8] * R[8]); yaw = l1v_atan(R[6], R[8]);
    *(volatile s16 *)(c + 0x68) = yaw; *(volatile s16 *)(c + 0x6a) = yaw; *(volatile s16 *)(c + 0x28a) = yaw;
    *(volatile s16 *)(c + 0x288) = (s16)-l1v_atan(R[7], h); *(volatile s16 *)(c + 0x28c) = l1v_atan(R[1], R[4]);
    *(volatile u8 *)(c + 0xf30) = 3;
}
/* LSW1 0x2d6640 for a spline ship (group pointer 0) */
static void df_ship_frame(int idx, int both_players)
{
    l1v_ship *s = &l1v_df_ship[idx];
    float d[3], d2, dir[3];
    int k;
    u8 *p1 = L1V_PLAYER(0);
    if (p1 && L1_CHAR_PATHPOS(p1) > 435.0f) l1v_df_k918 = 2.0f;
    if (s->chr && L1V_INUSE(s->chr) && !L1V_DEAD(s->chr) && (k = DF_HP - *(volatile s8 *)(s->chr + 0xf35)) > 0) {
        *(volatile s8 *)(s->chr + 0xf35) = DF_HP;
        if (!s->ally) {
            if (s->hp > 0) { float a = s->seek[3]; df_rows(s, s->R); df_turn(&s->R[0], &s->R[3], a); }
            for (; k > 0 && s->hp > -2; k--) df_hit(s);
        }
    }
    if (s->chr && (!L1V_INUSE(s->chr) || L1V_DEAD(s->chr))) {
        s->chr = 0; l1v_df_nchars--;
        if (!s->ally && s->hp > 0) { df_rows(s, s->R); df_hit(s); }        /* something else removed it */
    }
    if (s->hp < 1) { df_fall(s); return; }
    if (!s->sp) return;
    for (k = 0; k < 3; k++) d[k] = s->seek[k] - s->pos[k];
    d2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
    if (d2 < 25.0f) {                                    /* 0x36c904 = 25 (squared: within 5 units) */
        for (;;) {
            s->u += 0.01f;                               /* 0x36c8e0 */
            if (s->u > 1.0f) { s->fin = 1; d2 = 1e6f; s->u -= 1.0f; }
            else {
                df_eval(s->sp, s->u, s->seek);
                if (s->model == L1V_MISSILE) for (k = 0; k < 3; k++) s->seek[k] += s->up[k] * l1v_df_k918;
                for (k = 0; k < 3; k++) d[k] = s->seek[k] - s->pos[k];
                d2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
            }
            if (d2 >= 25.0f) break;
        }
    }
    if (s->fin) s->alive = 0;
    else {
        float dist = l1v_sqrt(d2);
        if (dist != 0.0f) for (k = 0; k < 3; k++) { s->vel[k] = d[k] * (s->speed / dist); s->pos[k] += s->vel[k] * GAME_dt; }
        df_place(s);
        df_engine(s);
        if (s->model == L1V_MISSILE) df_play(fx_trail, s->pos);        /* DogTrail: LSW1 0x2d7198 */
    }
    /* firing */
    if (s->done) return;
    if (!s->has) {
        if (s->kind == -1) return;
        if (s->kind == -2 || s->kind == -3) s->has = 1;
        else {
            for (k = 0; k < L1V_SHIPS; k++) if (l1v_df_ship[k].alive && l1v_df_ship[k].sid == s->kind) break;
            if (k == L1V_SHIPS) return;
            s->has = 1; s->tgt = (s16)k;
        }
    }
    if (s->model == L1V_MISSILE) return;
    if (s->fired && s->aim > 0.0f) s->aim -= 2.0f * GAME_dt;   /* 0x36c90c */
    if (s->fire_t > 0.0f) { s->fire_t -= GAME_dt; return; }
    s->fire_t = l1v_randf() * 0.2f + 0.2f;
    k = df_aim(s, both_players, dir);
    if (k == 0) {
        if (s->ammo && !s->ally && l1v_randf() < 0.2f) {   /* 20 %: a buzz droid leaves the ship */
            for (k = 0; k < L1V_SHIPS; k++) if (!l1v_df_ship[k].alive) break;
            if (k < L1V_SHIPS) {
                l1v_ship *m = &l1v_df_ship[k]; int j;
                s->ammo--;
                *m = *s;
                m->chr = 0; m->model = L1V_MISSILE;
                for (j = 0; j < 3; j++) m->pos[j] += m->up[j] * l1v_df_k918;
                m->speed += 10.0f;
                df_spawn_char(m);
                if (df_cam_d2(m->pos) < 40000.0f) GAMEL1V_sfx("Ep3_1_ProtoXWingMissile", m->pos);   /* LSW1 sfx 0x1f78 */
            }
        }
        l1v_bolt_fire(s, dir);                           /* LSW1 0x2d4d88: 2.5 s bolt at 75/s */
        s->fired = 1;
    } else if (k == 1 && s->fired) s->done = 1;
}

/* LSW1 0x2d78f8 (+0x14 init, also first part of +0x10 start) */
void l1v_df_reset_fx(int at_c, int at_b);
static void df_init(u8 *area)
{
    u8 *p1 = L1V_PLAYER(0), *p2 = L1V_PLAYER(1);
    float a = p1 ? L1_CHAR_PATHPOS(p1) : 0.0f, b = p2 ? L1_CHAR_PATHPOS(p2) : 0.0f;
    int i, at_c, at_b;
    (void)area;
    /* checkpoint restart: LSW1 reads the players' path distance (0x2d78f8: 435.0 < P +0x60c = PSP +0x66c). PSP order
     * (0xf58e0): _start (0x12f958) runs after the players are created (0x101098 -> 0xfa5d0) but before they get a sock
     * record, so +0x66c is 0 there and only the door name tells; _init (end of 0x1149cc, after 0x11080c -> 0xf9d2c ->
     * 0xe807c(.., c+0x640)) always follows before the first frame with the distance valid and redoes all of this. */
    at_c = a > 435.0f || b > 435.0f || GAMEL1_stricmp(GAMEL1V_start_spline, "door_to_c") == 0;
    at_b = a > 196.0f || b > 196.0f || GAMEL1_stricmp(GAMEL1V_start_spline, "door_to_b") == 0;
    if (at_c) { l1v_df_clock = 131.1f; l1v_df_t = 209.4467f; l1v_df_tprev = (209.4467f - GAME_dt) * 1.5976101f; }
    else if (at_b) { l1v_df_clock = 59.2f; l1v_df_t = 94.57852f; l1v_df_tprev = (94.57852f - GAME_dt) * 1.5976101f; }
    else { l1v_df_clock = 0.0f; l1v_df_t = 0.0f; l1v_df_tprev = 0.0f; }
    for (i = 0; i < L1V_FSP_N; i++) { l1v_df_next[i] = l1v_fsp[i].t; l1v_df_left[i] = l1v_fsp[i].rep; }   /* waves again (tail of 0x2d78f8) */
    for (i = 0; i < L1V_SHIPS; i++) { l1v_df_ship[i].alive = 0; l1v_df_ship[i].sp = 0; l1v_df_ship[i].chr = 0; }
    l1v_df_nchars = 0;
    l1v_df_spd = 1.0f; l1v_df_spd_tgt = 1.0f;                    /* 0x2d5b30 */
    l1v_df_rate = 20.0f * 0.09090909f;                       /* 0x2d8a48: sock speed / 11 */
    df_shake = l1v_randf() * 10.0f + 3.0f;
    for (i = 0; i < L1V_BOLTS; i++) l1v_bolt_l[i].life = 0.0f;
    l1v_bolt_next = 0;
    l1v_df_reset_fx(at_c, at_b);                             /* 0x2d9570 contrail handles, 0x2d9478 music offset */
}
static s8 df_hint;                                       /* LSW1 0x54a500 (area state, 0 at area load) */
void l1v_df_prox_shake(void);
void l1v_df_music_tick(void);
void lsw1_a268_start(u8 *area)                           /* LSW1 0x2d95a8 */
{
    l1v_last_door = 0; df_hint = 0; df_fx_find();
    df_init(area);
}
void lsw1_a268_init(u8 *area)                            /* LSW1 0x2d9760 */
{
    l1v_death_reset();
    df_init(area);
}

void lsw1_a268_frame(u8 *area)                           /* LSW1 0x2d9658 */
{
    u8 *p1 = L1V_PLAYER(0), *p2 = L1V_PLAYER(1);
    u8 *socks = *(u8 *volatile *)(area + 0x260);
    float spd, a, b;
    int i, both;
    l1v_death_org = 0;
    l1v_death_tick(area, "ep3_dogfight_die");            /* LSW1 0x25abb8: level type 0xd -> cut 0x43 */
    /* speed curve 0x2d88f0(area, 0x36c968) */
    for (i = 0; i < 8; i++) if (l1v_df_tprev < df_curve[i][0] && df_curve[i][0] <= l1v_df_t) l1v_df_spd_tgt = df_curve[i][1];
    if (l1v_df_spd < l1v_df_spd_tgt) { l1v_df_spd += GAME_dt * 0.25f; if (l1v_df_spd > l1v_df_spd_tgt) l1v_df_spd = l1v_df_spd_tgt; }   /* 0x36c9b0 */
    else if (l1v_df_spd > l1v_df_spd_tgt) { l1v_df_spd -= GAME_dt * 0.25f; if (l1v_df_spd < l1v_df_spd_tgt) l1v_df_spd = l1v_df_spd_tgt; }
    spd = l1v_df_spd * 20.0f;
    if (socks && *(u8 *volatile *)socks) *(volatile float *)(*(u8 *volatile *)socks + 0x6c) = spd;  /* sock 00 current_speed */
    if (spd != 0.0f) l1v_df_rate = spd * 0.09090909f;
    /* update 0x2d81d8 */
    l1v_df_tprev = l1v_df_t;
    l1v_df_clock += GAME_dt;
    l1v_df_t += GAME_dt * l1v_df_rate;
    l1v_bolt_move();                                     /* 0x2d4b30 */
    for (i = 0; i < L1V_FSP_N; i++) {
        const l1v_spline *sp = &l1v_fsp[i];
        float st = l1v_df_next[i];
        int j, go;
        if (!(l1v_df_tprev < st && st <= l1v_df_t)) continue;
        for (j = 0; j < L1V_SHIPS; j++) if (!l1v_df_ship[j].alive) break;
        if (j == L1V_SHIPS) { j = 0; df_drop_char(&l1v_df_ship[0]); }   /* LSW1 reuses slot 0 when all 96 fly */
        df_ship_init(&l1v_df_ship[j], sp, st);
        go = 0;
        if (sp->itv != 0.0f) { if (sp->rep == 0) go = 1; else go = --l1v_df_left[i]; }
        l1v_df_next[i] = go ? st + sp->itv : -1.0f;
    }
    a = p1 ? L1_CHAR_PATHPOS(p1) : 0.0f; b = p2 ? L1_CHAR_PATHPOS(p2) : 0.0f;
    both = p1 && p2 && !L1V_DEAD(p1) && !L1V_DEAD(p2);   /* LSW1: both players "active" (+0x200 bit 39) */
    for (i = 0; i < L1V_SHIPS; i++) if (l1v_df_ship[i].alive) {
        df_ship_frame(i, both);
        if (!l1v_df_ship[i].alive) df_drop_char(&l1v_df_ship[i]);
    }
    if (a > 435.0f || b > 435.0f) l1v_use_door(area, "door_to_c");      /* checkpoints */
    else if (a > 196.0f || b > 196.0f) l1v_use_door(area, "door_to_b");
    /* 0x2d7ec0 (LSW1 level 0xd): wall-proximity shake (12 rays of 35 units) + random shake every 3..13 s */
    l1v_df_prox_shake();
    l1v_df_music_tick();
    df_shake -= GAME_dt;
    if (df_shake < 0.0f) { l1v_shake(0.2f, 2); df_shake = l1v_randf() * 10.0f + 3.0f; }   /* + rumble 0.3 */
    /* 0x2d9658: hint 0x26a (618 "You can reverse the up/down controls in the Options menu.") once the cut-free
     * clock 0x5478b0 reaches 3 s (0x3670d4 / 0x547a91 are 0: no writer). lsw1_install.py maps 618 already. */
    if (!df_hint && l1v_cf_clock >= 3.0f) { if (l1_hint_show) l1_hint_show(0x26a, 0); df_hint = 1; }
}

/* ================================================================ LSW1 play-type player movement (LSW1 0x22b868)
 * LSW1 moves vehicle players with the sock play types; the PSP has none (its sock parser keeps no playtype, its move
 * update 0x102650 has no play-type switch). PSP 0x102650 = LSW1 0x22b868 statement for statement up to the move call,
 * so l1v_move_post (wrapped around 0x102650's move call, hooks_vehicle.txt) runs LSW1's mover in its place:
 *   Dogfight_A (LSW1 0x56, ship types 0x54/0x55)    -> 0x2d4840 (rail matrix 0x1fa450(.,3,5), 0x271568, 0x290b88)
 *   Gunship_A  (sock 00 playtype=in, current_speed 6, char variant=republicgunship -> chardef +0xc9 = 8) -> 0x271780
 *   Gunship_B  (sock 01 playtype=circle, move_angle -90, mid_force=xz 0.01/0.2) -> 0x274cd0 (+ 0x271568, 0x270c68)
 * Field map (LSW1 -> PSP): pad veh+0x61c -> c+0xbb0 (same layout: +0x26 angle, +0x28 magnitude, +0x2c x, +0x30 y);
 * sock record +0x5e0 -> +0x640 (+1 index, +2 segment, +4 fraction, +8 point, +0x24 pitch, +0x26 yaw, +0x2a count,
 * +0x2c distance, +0x30 progress); veh+0x14c/0x14e sock camera angles -> c+0x740/0x742 (0x1f6848 = PSP 0xe8548);
 * velocity +0x74 -> +0x78; pos +0x68 -> +0x6c, +0x8c -> +0x90; facing yaw +0x276 -> +0x28a, pitch +0x274 -> +0x288;
 * speed factor veh+0x704 -> +0xd08; chardef run +0x18 -> +0x10, acceleration +0x4c -> +0x40 (0x17e524 eases with it);
 * sock (stride 0xf8): +0x28 segments -> +0x2c, +0x2b circuit -> +0x2f, +0x2c planes -> +0x30, +0x60 flags -> +0x64,
 * +0x68 current_speed -> +0x6c, +0x6c/+0x70 mid_range inner/outer -> +0x70/+0x74. */
#define MV_PAD(c)    (*(u8 *volatile *)((u8 *)(c) + 0xbb0))
#define MV_REC(c)    ((u8 *)(c) + 0x640)
#define MV_IDX(c)    (*(volatile s8 *)((u8 *)(c) + 0x641))
#define MV_S16(p, o) (*(volatile s16 *)((u8 *)(p) + (o)))
#define MV_U16(p, o) (*(volatile u16 *)((u8 *)(p) + (o)))
#define MV_CDEF(c)   (*(u8 *volatile *)(*(u8 *volatile *)((u8 *)(c) + 0x64) + 0x20))
#define MV_RUN(c)    L1V_CF(MV_CDEF(c), 0x10)
#define MV_ACCEL(c)  L1V_CF(MV_CDEF(c), 0x40)
extern float GAMEL1V_sin16(u32 a);
extern volatile s32 GAMEL1V_cutstate;
extern float GAMEL1V_planes[];
extern void GAMEL1V_restart(s32 area);
extern volatile s32 GAMEL1V_restart_area, GAMEL1V_reset_req; extern volatile u32 GAMEL1V_reset_bits;
extern s32 GAMEL1V_stud_loss(u8 *chr, s32 mode);
extern float *volatile GAMEL1V_respawn_pos[8];
#define MV_SIN(a) GAMEL1V_sin16((u32)(a) & 0xffff)
#define MV_COS(a) GAMEL1V_sin16((u32)((a) + 0x4000) & 0xffff)

int l1_opt_invert_y(void);          /* lsw1_fsparkle_opt.c: Options "Reverse up/down" (LSW1 option byte 0x547924, #127) */
#define l1v_invert_y (l1_opt_invert_y())   /* read each frame, as LSW1 0x2d499c reads its byte */
typedef struct { u16 yaw; u16 bank; float catchup, eng; s8 placed; } l1v_mvs;   /* +0x1042, veh+0x7a6, veh+0x720, 0x369210/4 */
l1v_mvs l1v_mv[2];
static float df_fwd[2][3]; static u8 df_fwd_ok[2], df_armed[2];  /* Dogfight rail forward per player (l1v_aim_*) */
/* the ship's facing. LSW1 fires from the gun locators (0x283800), so its shots go where the ship points. The PSP's shot
 * direction 0x16399c takes the facing +0x6a (+0x68 with the vehicle flag or chardef +0x9c & 0x80), which its own mover
 * 0x17e524 sets to the stick angle (+0x68 turns after it):
 * with only the drawn yaw +0x28a set, the ship looked ahead but shot where the stick pointed. All three as the spawn
 * 0x1b45e8 writes them; this runs right after the PSP mover (l1v_move_post), so the shot reads ours. */
static void mv_face(u8 *c, u16 yaw)
{
    *(volatile u16 *)(c + 0x68) = yaw; *(volatile u16 *)(c + 0x6a) = yaw; *(volatile u16 *)(c + 0x28a) = yaw;
}

__attribute__((noinline)) static void mv_rotx(float *v, s32 a)          /* LSW1 0x10a0c8 */
{ float c = MV_COS(a), s = MV_SIN(a), y = v[1], z = v[2]; v[1] = y * c - z * s; v[2] = y * s + z * c; }
__attribute__((noinline)) static void mv_roty(float *v, s32 a)          /* LSW1 0x10a138 */
{ float c = MV_COS(a), s = MV_SIN(a), x = v[0], z = v[2]; v[0] = x * c + z * s; v[2] = z * c - x * s; }
static u16 mv_seek(float rate, u32 cur, u32 tgt)   /* LSW1 0x257240 */
{
    s32 d = (s32)(tgt & 0xffff) - (s32)(cur & 0xffff);
    rate *= GAME_dt; if (rate > 1.0f) rate = 1.0f;
    if (d > 0x8000) d -= 0x10000; else if (d < -0x8000) d += 0x10000;
    return (u16)((s32)((float)(cur & 0xffff) + (float)d * rate) & 0xffff);
}
static float mv_ease(float rate) { rate *= GAME_dt; return rate > 1.0f ? 1.0f : rate; }

/* ---- LSW1 0x1fa450(socks, rec, mtx, 3, 5): the dogfight rail frame. Per sock segment k a frame from the 4 edge
 * splines (+4, +8, +0xc, +0x10): a = (p8-p4)+(pC-p10), b = (p8-pC)+(p4-p10), c = a x b, b = c x a; four frames
 * 3 segments apart -> quaternions (0x10dda0), cubic Hermite blend (0x10e350), matrix (0x10e7c8). The sock width
 * scaling it also writes (sock +0x94.., flag 0x800) only feeds the camera: not ported. */
__attribute__((noinline)) static void mv_m2q(const float *m, float *q)  /* LSW1 0x10dda0 */
{
    float tr = m[0] + m[5] + m[10], s;
    if (tr > 0.0f) {
        s = l1v_sqrt(tr + 1.0f); q[3] = s * 0.5f; s = 0.5f / s;
        q[0] = (m[6] - m[9]) * s; q[1] = (m[8] - m[2]) * s; q[2] = (m[1] - m[4]) * s;
    } else {
        static const int nxt[3] = { 1, 2, 0 };
        int i = m[5] > m[0] ? 1 : 0, j, k;
        if (m[10] > m[i * 5]) i = 2;
        j = nxt[i]; k = nxt[j];
        s = l1v_sqrt(m[i * 5] - (m[j * 5] + m[k * 5]) + 1.0f);
        q[i] = s * 0.5f; if (s != 0.0f) s = 0.5f / s;
        q[3] = (m[j * 4 + k] - m[k * 4 + j]) * s;
        q[j] = (m[i * 4 + j] + m[j * 4 + i]) * s;
        q[k] = (m[i * 4 + k] + m[k * 4 + i]) * s;
    }
}
__attribute__((noinline)) static void mv_q2m(const float *q, float *m)  /* LSW1 0x10e7c8 (no normalisation, as LSW1) */
{
    float x = q[0], y = q[1], z = q[2], w = q[3];
    float xx = x * x, yy = y * y, zz = z * z, ww = w * w;
    m[0] = ww + xx - yy - zz; m[1] = 2 * x * y + 2 * z * w; m[2] = 2 * x * z - 2 * y * w; m[3] = 0.0f;
    m[4] = 2 * x * y - 2 * z * w; m[5] = ww - xx + yy - zz; m[6] = 2 * y * z + 2 * x * w; m[7] = 0.0f;
    m[8] = 2 * x * z + 2 * y * w; m[9] = 2 * y * z - 2 * x * w; m[10] = ww - xx - yy + zz; m[11] = 0.0f;
    m[12] = m[13] = m[14] = 0.0f; m[15] = 1.0f;
}
__attribute__((noinline)) static void mv_norm(float *v)                 /* LSW1 0x10a4d8 */
{ float l = l1v_sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); if (l > 0.0f) { v[0] /= l; v[1] /= l; v[2] /= l; } }
__attribute__((noinline)) static void mv_cross(float *o, const float *a, const float *b)   /* LSW1 0x10a340 */
{ float x = a[1] * b[2] - a[2] * b[1], y = a[2] * b[0] - a[0] * b[2], z = a[0] * b[1] - a[1] * b[0]; o[0] = x; o[1] = y; o[2] = z; }
__attribute__((noinline)) static const float *mv_edge(u8 *sock, int off, int k)
{ u8 *l = *(u8 *volatile *)(sock + off); return (const float *)(*(u8 *volatile *)(l + 8) + k * 0xc); }
/* one segment's frame -> quaternion (split out of mv_rail to keep register pressure low: no $gp use) */
__attribute__((noinline)) static void mv_seg_quat(u8 *sock, int k, float *q)
{
    const float *p4 = mv_edge(sock, 4, k), *p8 = mv_edge(sock, 8, k);
    const float *pc = mv_edge(sock, 0xc, k), *p10 = mv_edge(sock, 0x10, k);
    float r[16];
    int j;
    for (j = 0; j < 3; j++) { r[j] = (p8[j] - p4[j]) + (pc[j] - p10[j]); r[4 + j] = (p8[j] - pc[j]) + (p4[j] - p10[j]); }
    mv_norm(r); mv_norm(r + 4);
    mv_cross(r + 8, r, r + 4); mv_norm(r + 8);
    mv_cross(r + 4, r + 8, r); mv_norm(r + 4);
    r[3] = r[7] = r[11] = r[12] = r[13] = r[14] = 0.0f; r[15] = 1.0f;
    mv_m2q(r, q);
}
__attribute__((noinline)) static void mv_rail(u8 *socks, u8 *rec, float *m)
{
    float q[4][4], o[4], t, t2, t3, h00, h01, h10, h11;
    int k[4], i, j, seg, n;
    u8 *sock;
    for (i = 0; i < 16; i++) m[i] = (i % 5) == 0 ? 1.0f : 0.0f;          /* 0x10bed8 identity */
    if (!socks || !*(u8 *volatile *)socks || (s8)rec[1] == -1) return;
    sock = *(u8 *volatile *)socks + (s8)rec[1] * 0xf8;
    seg = MV_S16(rec, 2); n = MV_U16(sock, 0x2c);
    k[1] = seg - seg % 3; k[2] = k[1] + 3; k[3] = k[2] + 3; k[0] = k[1] - 3;
    if (k[0] < 0) k[0] = 0;
    if (n < k[2]) k[2] = n;
    if (n < k[3]) k[3] = n;
    for (i = 0; i < 4; i++) mv_seg_quat(sock, k[i], q[i]);
    t = (L1V_CF(rec, 4) + (float)(seg % 3)) / 3.0f;
    for (i = 1; i < 4; i++) {                                               /* 0x10e350: same hemisphere */
        float d = q[i - 1][0] * q[i][0] + q[i - 1][1] * q[i][1] + q[i - 1][2] * q[i][2] + q[i - 1][3] * q[i][3];
        if (d < 0.0f) for (j = 0; j < 4; j++) q[i][j] = -q[i][j];
    }
    t2 = t * t; t3 = t * t2;
    h10 = (t3 - (t2 + t2)) + t; h00 = ((t3 + t3) - t2 * 3.0f) + 1.0f; h01 = t3 * -2.0f + t2 * 3.0f; h11 = t3 - t2;
    for (j = 0; j < 4; j++)
        o[j] = h00 * q[1][j] + h10 * (q[2][j] - q[0][j]) * 0.5f + h01 * q[2][j] + h11 * (q[3][j] - q[1][j]) * 0.5f;
    mv_q2m(o, m);
}

/* ---- the 4:3 side planes (#143). GAMEL1V_planes is built by PSP 0x106c94 (= LSW1 0x2323a8) with the PSP's 16:9 x
 * scale (0x25df6c = 0.6056: side tan 0.85 * 0.6056 = 0.515); LSW1 is 4:3, x = y * 4/3 (0.85 * 0.3384 * 4/3 = 0.3835).
 * The screen-edge pushes keep to the original 4:3 frame: the side planes are rebuilt from the render camera (right
 * R = [0..2], forward F = [8..10], eye P = [12..14]) with LSW1's ratio; top / bottom stay GAMEL1V_planes 3 / 4. The
 * global planes stay as they are (PSP 0x101d74 reads them too). Inward normal (+-R + t F) / sqrt(1 + t^2) through P:
 * left (plane 1) +R, right (plane 2) -R. With t = 0.515 that is GAMEL1V_planes 1 / 2 (measured in Dogfight_A: plane 1
 * n = 0.886 R + 0.463 F, plane 2 -0.892 R + 0.453 F, both within 0.1..0.4 of P). Also used by lsw1_pod.c. */
extern volatile float GAMEL1V_tan_y;
NOINL_V static void l1v_side_plane(int right, float *n)      /* n: inward unit normal */
{
    const float *m = GAMEL1V_cam_mtx;
    float t = 0.85f * GAMEL1V_tan_y * (4.0f / 3.0f), s, r;
    int k;
    if (!(t > 0.0f && t < 2.0f)) t = 0.3835f;
    s = 1.0f / l1v_sqrt(1.0f + t * t); r = right ? -s : s;
    for (k = 0; k < 3; k++) n[k] = m[k] * r + m[8 + k] * t * s;
}
float l1v_side_d(const volatile float *pos, int right)       /* (pos - P) . n; right 0 = left edge */
{
    float n[3];
    l1v_side_plane(right, n);
    return (pos[0] - GAMEL1V_cam_mtx[12]) * n[0] + (pos[1] - GAMEL1V_cam_mtx[13]) * n[1] + (pos[2] - GAMEL1V_cam_mtx[14]) * n[2];
}

/* LSW1 0x271568: push a player back inside the camera frustum (level type 3 or 0xd, or area 0x4d = Gunship_B), from
 * 1 s of cut-free play on. f = the local desired x (lateral) / y (vertical) before rotation. The side planes are the
 * 4:3 ones (l1v_side_plane). */
__attribute__((noinline)) static void mv_edge_push(u8 *c, float *f, float margin)
{
    float d, run = MV_RUN(c), k;
    const float *pos = (const float *)((u8 *)c + 0x90);
    #define MV_PD(i) ((pos[0] - GAMEL1V_planes[(i) * 6]) * GAMEL1V_planes[(i) * 6 + 3] + \
                      (pos[1] - GAMEL1V_planes[(i) * 6 + 1]) * GAMEL1V_planes[(i) * 6 + 4] + \
                      (pos[2] - GAMEL1V_planes[(i) * 6 + 2]) * GAMEL1V_planes[(i) * 6 + 5])
    if (l1v_cf_clock < 1.0f) return;
    d = l1v_side_d(pos, 0);                                                  /* LSW1 0x5477d0 (4:3) */
    if (d < margin) { k = -((d - margin) / margin); f[0] += run * (k + k); }
    else { d = l1v_side_d(pos, 1); if (d < margin) { k = -((d - margin) / margin); f[0] += -run * (k + k); } }   /* 0x5477e8 (4:3) */
    d = MV_PD(3);                                                            /* 0x547800 */
    if (d < margin) { k = -((d - margin) / margin); f[1] += -run * (k + k); }
    else { d = MV_PD(4); if (d < margin) { k = -((d - margin) / margin); f[1] += run * (k + k); } }    /* 0x547818 */
    #undef MV_PD
}

/* The same push for Dogfight_A, in world space along each plane's own inward normal (its camera-forward part removed).
 * LSW1 pushes along the rail's right / up axes, and its camera rolls with the rail (0x1fa450's sock part, flag 0x800),
 * so those are the frustum's sides. The PSP camera does not roll: where the rail twists (the dive, ~90 deg) the rail
 * axes no longer face the planes, and the push drove the ship out of the tube, then flung it off the map (#133).
 * Pushing along the planes is LSW1's result with LSW1's camera; on the untwisted stretches the two are the same.
 * Off a sock (rec +1 = -1, no rail) there is no push: the rail-less identity matrix let it run away (port-side guard).
 * rec = the sock record in use (mv_rec). Sides: the 4:3 planes (l1v_side_plane); top / bottom: GAMEL1V_planes 3 / 4. */
__attribute__((noinline)) static void mv_edge_push_w(u8 *c, u8 *rec, float *w, float margin)
{
    const float *pos = (const float *)((u8 *)c + 0x90), *fw = &GAMEL1V_cam_mtx[8];
    float run = MV_RUN(c), fl = l1v_sqrt(fw[0] * fw[0] + fw[1] * fw[1] + fw[2] * fw[2]);
    int a, j, k;
    if (l1v_cf_clock < 1.0f || (s8)rec[1] == -1 || fl < 0.001f) return;
    for (a = 0; a < 2; a++)
        for (j = 0; j < 2; j++) {                                   /* LSW1 tests the second plane only if the first is in */
            const float *P = &GAMEL1V_planes[(3 + j) * 6], *pt = P;
            float pn[3], d, n[3], nf, nl, kk;
            if (a == 0) { l1v_side_plane(j, pn); pt = &GAMEL1V_cam_mtx[12]; }   /* planes 1 / 2 -> 4:3 */
            else { pn[0] = P[3]; pn[1] = P[4]; pn[2] = P[5]; }
            d = (pos[0] - pt[0]) * pn[0] + (pos[1] - pt[1]) * pn[1] + (pos[2] - pt[2]) * pn[2];
            if (d >= margin) continue;
            nf = (pn[0] * fw[0] + pn[1] * fw[1] + pn[2] * fw[2]) / (fl * fl);
            for (k = 0; k < 3; k++) n[k] = pn[k] - nf * fw[k];
            nl = l1v_sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
            if (nl < 0.001f) break;
            kk = -((d - margin) / margin);
            for (k = 0; k < 3; k++) w[k] += run * (kk + kk) * n[k] / nl;
            break;
        }
}

/* ---- the sock tube (#143): port-side safety, not LSW1 code. The track keeps LSW1's 4:3 tube and the ship may never
 * leave it. PSP 0xe807c (from 0x13b114, every frame) finds the ship's sock record c+0x640 with segment AABBs and a
 * 6-face test between cross-sections; outside them it writes +1 = -1, +2 = -1, +0x2b = 0 (0xe815c) and keeps the
 * rest (+0x24 pitch, +0x26 yaw, +0x30 progress). With no record the rail mover stopped and the PSP free mover took
 * over: the ship left the track (the PSP camera does not roll with the rail as LSW1's twist camera does, so the ship
 * could slide along a side plane out of the tube's short axis, +-5..8 at segments 374..385).
 * mv_last keeps each player's last found record (c+0x640..0x673); while 0xe807c has none (alive, no death / restart
 * under way) the Dogfight mover runs on it: segment / fraction re-found from the ship's position (mv_relocate), rail
 * forward from its rail matrix, and mv_tube pulls the ship back to the tube's centre line until 0xe807c finds it. */
static s8 l1v_death_st;
static u32 mv_last[2][13]; static u8 mv_last_ok[2];
static u8 *mv_rec(u8 *c, int slot)
{
    if (MV_IDX(c) != -1 || !mv_last_ok[slot] || l1v_death_st) return MV_REC(c);
    return (u8 *)mv_last[slot];
}
/* the sock cross-section at (seg, t): o = centre[3], a[3] (rail right), b[3] (rail up), half width, half height.
 * Corners +4 / +8 / +0xc / +0x10 at (-a, +b) / (+a, +b) / (+a, -b) / (-a, -b), a and b as mv_seg_quat; measured on the
 * Dogfight sock: |p8 - p4| / 2 = 5..41 along a, |p8 - pC| / 2 = 10.1 along b everywhere, a . b <= 0.01. */
__attribute__((noinline)) static int mv_section(u8 *socks, u8 *rec, int seg, float t, float *o)
{
    u8 *sock;
    float p[4][3], u, v;
    int i, k, n;
    if (!socks || !*(u8 *volatile *)socks || (s8)rec[1] == -1) return 0;
    sock = *(u8 *volatile *)socks + (s8)rec[1] * 0xf8; n = MV_U16(sock, 0x2c);
    if (seg < 0 || seg >= n) return 0;
    for (i = 0; i < 4; i++) if (!*(u8 *volatile *)(sock + 4 + 4 * i)) return 0;   /* Gunship_B's sock 1 has 3 edges */
    if (t < 0.0f) t = 0.0f; else if (t > 1.0f) t = 1.0f;
    for (i = 0; i < 4; i++) {
        const float *e0 = mv_edge(sock, 4 + 4 * i, seg), *e1 = mv_edge(sock, 4 + 4 * i, seg + 1);
        for (k = 0; k < 3; k++) p[i][k] = e0[k] + (e1[k] - e0[k]) * t;
    }
    u = 0.0f; v = 0.0f;
    for (k = 0; k < 3; k++) {
        float du = p[1][k] - p[0][k], dv = p[1][k] - p[2][k];
        o[k] = (p[0][k] + p[1][k] + p[2][k] + p[3][k]) * 0.25f;
        o[3 + k] = du + (p[2][k] - p[3][k]);
        o[6 + k] = dv + (p[0][k] - p[3][k]);
        u += du * du; v += dv * dv;
    }
    mv_norm(o + 3); mv_norm(o + 6);
    o[9] = l1v_sqrt(u) * 0.5f; o[10] = l1v_sqrt(v) * 0.5f;
    return 1;
}
/* fallback only: the segment whose centre-line piece the ship is beside (stored segment -2..+10), into rec +2 / +4.
 * 0 = the ship is past the sock's last cross-section: no fallback there (the track ends in door_cruiser, centre 4.6
 * from segment 699's centre, so the outro's door is reached before the end) */
__attribute__((noinline)) static int mv_relocate(u8 *socks, u8 *rec, const float *pos)
{
    float o0[11], o1[11], best = 1e30f, bu = 0.0f, lu = 0.0f;
    int j, k, seg = MV_S16(rec, 2), bj = -1, have = 0, end = 0;
    for (j = seg - 2; j <= seg + 10; j++) {
        float d[3], r[3], dd = 0.0f, u = 0.0f, e = 0.0f;
        if (j < 0) continue;
        if (!have && !mv_section(socks, rec, j, 0.0f, o0)) { end = 1; break; }
        if (!mv_section(socks, rec, j, 1.0f, o1)) { end = 1; break; }
        have = 1;
        for (k = 0; k < 3; k++) { d[k] = o1[k] - o0[k]; r[k] = pos[k] - o0[k]; dd += d[k] * d[k]; u += r[k] * d[k]; }
        for (k = 0; k < 11; k++) o0[k] = o1[k];
        if (dd < 1e-6f) continue;
        u /= dd; lu = u;
        if (u < 0.0f || u >= 1.0f) continue;
        for (k = 0; k < 3; k++) { float q = r[k] - u * d[k]; e += q * q; }
        if (e < best) { best = e; bj = j; bu = u; }
    }
    if (bj >= 0) { MV_S16(rec, 2) = (s16)bj; L1V_CF(rec, 4) = bu; return 1; }
    return !(end && have && lu >= 1.0f);
}
/* the velocity part along ax set to tgt (not added: the ease back to the stick target is only accel x dt a frame) */
static void mv_axis_set(float *v, const float *ax, float tgt, float run, int both)
{
    float vo = v[0] * ax[0] + v[1] * ax[1] + v[2] * ax[2];
    int k;
    if (tgt > run) tgt = run; else if (tgt < -run) tgt = -run;
    if (!both && (tgt < 0.0f ? vo <= tgt : vo >= tgt)) return;   /* already as far inward as tgt */
    for (k = 0; k < 3; k++) v[k] += (tgt - vo) * ax[k];
}
/* one axis of mv_tube: s = the predicted offset along ax, h = the half size. Past lim = h - 2 (at least 1) the part
 * along ax is at most 4 x (lim - s) per s inward (at most the run speed); pull (fallback): set to -2 x s per s */
static void mv_tube_axis(float *v, const float *ax, float s, float h, float run, int pull)
{
    float lim = h - 2.0f;
    if (lim < 1.0f) lim = 1.0f;
    if (pull) mv_axis_set(v, ax, -2.0f * s, run, 1);
    if (s > lim) mv_axis_set(v, ax, 4.0f * (lim - s), run, 0);
    else if (s < -lim) mv_axis_set(v, ax, 4.0f * (-lim - s), run, 0);
}
/* Dogfight, after the velocity ease: the position one frame ahead (pos + vel * dt) is kept inside the cross-section.
 * pull (fallback, no record from 0xe807c): the cross parts steered to the centre line at 2 / s (at most run speed). */
__attribute__((noinline)) static void mv_tube(u8 *c, u8 *socks, u8 *rec, int pull)
{
    float o[11], q[3], x = 0.0f, y = 0.0f, run = MV_RUN(c), *v = (float *)(c + 0x78);
    int k;
    if (l1v_cf_clock < 1.0f || !mv_section(socks, rec, MV_S16(rec, 2), L1V_CF(rec, 4), o)) return;
    for (k = 0; k < 3; k++) q[k] = L1V_CF(c, 0x90 + 4 * k) + v[k] * GAME_dt - o[k];
    for (k = 0; k < 3; k++) { x += q[k] * o[3 + k]; y += q[k] * o[6 + k]; }
    mv_tube_axis(v, o + 3, x, o[9], run, pull);
    mv_tube_axis(v, o + 6, y, o[10], run, pull);
}

/* LSW1 0x2710e0(0.01, 2.0, c, 0) (dogfight ships, from 0x28b330): catch-up when behind the other player on the
 * same sock: veh+0x720 = (other progress - own progress) / 0.01, at most 2 (circuit socks wrap at 0.5). Records
 * through mv_rec: off the sock the last progress +0x30 counts. */
__attribute__((noinline)) static float mv_catchup(u8 *c, int slot, u8 *other, u8 *socks)
{
    float d;
    u8 *rc = mv_rec(c, slot), *ro;
    s8 idx = (s8)rc[1];
    if (idx == -1 || !socks || !*(u8 *volatile *)socks || !other) return 0.0f;
    ro = mv_rec(other, slot ^ 1);
    if ((s8)ro[1] != idx) return 0.0f;
    if (rc != MV_REC(c) || ro != MV_REC(other)) return l1v_mv[slot].catchup;   /* fallback: +0x30 is frozen, hold (#143) */
    d = L1V_CF(rc, 0x30) - L1V_CF(ro, 0x30);
    if (*(volatile s8 *)(*(u8 *volatile *)socks + idx * 0xf8 + 0x2f)) {
        if (d >= 0.5f) d -= 1.0f; else if (d <= -0.5f) d += 1.0f;
    }
    if (d < 0.0f) { d = -d / 0.01f; return d > 2.0f ? 2.0f : d; }
    return 0.0f;
}

/* forward along the sock: 0x290b88 / the tail of 0x271780: (0, 0, speed * scale * (1 + catch-up)) rotated by the
 * sock record's pitch then yaw. speed = P1's sock current_speed (0x547f50), scale = players' mean speed factor.
 * rec = the record in use (c+0x640 or mv_rec's); fwd (Dogfight fallback only): the rail's unit forward instead of the
 * record's pitch / yaw, which 0xe807c no longer updates (#143). */
static float mv_speed, mv_scale;
__attribute__((noinline)) static void mv_forward(u8 *c, u8 *rec, float *f, float catchup, const float *fwd)
{
    float v[3];
    if ((s8)rec[1] == -1 || mv_speed == 0.0f) return;
    v[0] = 0.0f; v[1] = 0.0f; v[2] = catchup * mv_speed * mv_scale + mv_speed * mv_scale;
    if (fwd) { f[0] += fwd[0] * v[2]; f[1] += fwd[1] * v[2]; f[2] += fwd[2] * v[2]; return; }
    mv_rotx(v, MV_S16(rec, 0x24)); mv_roty(v, MV_S16(rec, 0x26));
    f[0] += v[0]; f[1] += v[1]; f[2] += v[2];
}

__attribute__((noinline)) static void mv_dogfight(u8 *c, int slot, u8 *socks)            /* LSW1 0x2d4840 (+ 0x28b330 speed factor ease) */
{
    u8 *pad = MV_PAD(c);
    float m[16], f[3], w[3], a, mag = pad ? L1V_CF(pad, 0x28) : 0.0f;
    float sx = pad ? L1V_CF(pad, 0x2c) : 0.0f, sy = pad ? L1V_CF(pad, 0x30) : 0.0f;
    l1v_mvs *s = &l1v_mv[slot];
    u8 *rec = mv_rec(c, slot);
    int k, fb = rec != MV_REC(c);                                    /* fb: 0xe807c lost the ship (#143, mv_rec) */
    if (fb && !mv_relocate(socks, rec, (const float *)(c + 0x90))) { rec = MV_REC(c); fb = 0; }   /* past the end */
    mv_rail(socks, rec, m);
    f[0] = f[1] = f[2] = 0.0f;
    if (0.0f < mag) {
        f[0] = sx * mag * 0.75f;                                    /* 0x36c828 */
        f[1] = -sy * mag * 0.75f;                                   /* 0x36c82c */
        if (l1v_invert_y) f[1] = -f[1];
    }
    f[2] = 0.0f;
    for (k = 0; k < 3; k++) w[k] = f[0] * m[k] + f[1] * m[4 + k] + f[2] * m[8 + k];   /* 0x109ef8 */
    mv_edge_push_w(c, rec, w, 0.5f);                                /* 0x271568, level type 0xd: margin 0.5 (see there) */
    if (fb) { float fw[3]; fw[0] = m[8]; fw[1] = m[9]; fw[2] = m[10]; mv_norm(fw); mv_forward(c, rec, w, s->catchup, fw); }
    else mv_forward(c, rec, w, s->catchup, 0);
    a = mv_ease(MV_ACCEL(c));                                       /* 0x28fe28, chardef +0x4c on all axes */
    for (k = 0; k < 3; k++) L1V_CF(c, 0x78 + 4 * k) += (w[k] - L1V_CF(c, 0x78 + 4 * k)) * a;
    mv_tube(c, socks, rec, fb);                                     /* port-side: never out of the sock tube (#143) */
    for (k = 0; k < 3; k++) { df_ptgt[k] = L1V_CF(c, 0x90 + 4 * k); df_pvel[k] = L1V_CF(c, 0x78 + 4 * k); }   /* 0x575990/0x5759a0 */
    /* attitude: LSW1 draws the ship with the rail matrix (0x2d4840: +0x105a = 4) and banks it by veh+0x7a6 -> sx * 25 deg
     * at rate 6 (PSP twin field +0xd4e, applied after every render mode; its pitch veh+0x7a8 is sy * 0). Here the rail
     * matrix goes in as roll / pitch / yaw with render mode 3 (0x10533c), which gives the same matrix: PSP mode 4 takes
     * the last drawn matrix +0xc8 and would bank it again on every paused frame. */
    s->bank = mv_seek(6.0f, s->bank, (u32)(s32)(sx * (float)((25 << 16) / 360)));
    {
        float h = l1v_sqrt(m[8] * m[8] + m[10] * m[10]);
        *(volatile s16 *)(c + 0x28c) = l1v_atan(m[1], m[5]);          /* rail roll: right.y = sin, up.y = cos (x cos pitch) */
        *(volatile s16 *)(c + 0x288) = (s16)-l1v_atan(m[9], h);
        mv_face(c, (u16)l1v_atan(m[8], m[10]));
        *(volatile u8 *)(c + 0xf30) = 3;
        df_fwd[slot][0] = m[8]; df_fwd[slot][1] = m[9]; df_fwd[slot][2] = m[10]; df_fwd_ok[slot] = 1;
    }
    *(volatile u16 *)(c + 0xd4e) = s->bank;
}

/* LSW1 0x271780 / 0x274cd0: for 0.4 s after a laser hit (timer +0x1020 = PSP +0xee8) the ship is pushed back to the side it
 * came from: half the stick speed plus 1.5 x run speed fading with the timer */
__attribute__((noinline)) static float mv_hit_push(u8 *c, int slot, float v, int up)
{
    float t = L1V_CF(c, 0xee8), lim = MV_RUN(c) * 1.5f;
    int side = l1v_hit[slot].side;
    if (t > l1v_hit[slot].t + 0.0001f) side = 0;                     /* 0x25bcc0: every new hit clears the side */
    l1v_hit_set(slot, side, t);
    if (t <= 0.0f || !side) return v;
    if (side == up) { v = v * 0.5f + lim * t * 2.5f; return v > lim ? lim : v; }
    v = v * 0.5f - lim * t * 2.5f; return v < -lim ? -lim : v;
}

__attribute__((noinline)) static void mv_gunship_in(u8 *c, int slot)                      /* LSW1 0x271780 (chardef +0xc9 == 8, playtype in) */
{
    u8 *pad = MV_PAD(c);
    float f[3], a, mag = pad ? L1V_CF(pad, 0x28) : 0.0f;
    float x = pad ? L1V_CF(pad, 0x2c) : 0.0f, y = pad ? L1V_CF(pad, 0x30) : 0.0f;
    u16 yaw = MV_U16(c, 0x742);                                    /* veh+0x14e */
    l1v_mvs *s = &l1v_mv[slot];
    s8 sub = (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == 266) ? l1v_gb_sub : 0;   /* 0x54a501 */
    f[0] = f[1] = f[2] = 0.0f;
    if (sub) {                                                      /* steer back to x = 0 at run speed */
        float px = L1V_CF(c, 0x6c);
        x = px < -1.0f ? 1.0f : (1.0f < px ? -1.0f : 0.0f);
        y = 0.0f; mag = MV_RUN(c);
    }
    if (f[2] < mag) { f[0] = x * mag; f[2] = y * mag; }             /* 0x360bcc = 2 (!= 0): forward/back allowed */
    else f[0] = f[2];
    f[2] = mv_hit_push(c, slot, f[2], 3);
    mv_roty(f, yaw);
    mv_forward(c, MV_REC(c), f, 0.0f, 0);                           /* gunships: veh+0x720 stays 0 (0x28cf98) */
    a = mv_ease(MV_ACCEL(c));
    L1V_CF(c, 0x78) += (f[0] - L1V_CF(c, 0x78)) * a;               /* x / z only: y is the hover (0x2702f8) */
    L1V_CF(c, 0x80) += (f[2] - L1V_CF(c, 0x80)) * a;
    s->yaw = mv_seek(8.0f, s->yaw, yaw);
    mv_face(c, s->yaw);
    *(volatile u16 *)(c + 0x288) = mv_seek(8.0f, *(volatile u16 *)(c + 0x288), 0);
    s->bank = mv_seek(8.0f, s->bank, (u32)(s32)(x * (float)((30 << 16) / 360)));   /* 0x3690b0 = 30 */
}

/* LSW1 0x270c68 for mid_force=xz (sock flag 4): pull toward the sock centre point when farther than mid_range_inner */
__attribute__((noinline)) static void mv_mid_force(u8 *c, u8 *sock, float *f)
{
    u16 fl = MV_U16(sock, 0x64);
    float in = L1V_CF(sock, 0x70), out = L1V_CF(sock, 0x74), v[3], d2, k, inv, run;
    if (*(volatile u8 *)(c + 0x66a) > 1) return;                    /* inside more than one sock */
    if ((fl & 2) || in <= 0.0f || out <= 0.0f) return;              /* y-only mode: unused by our socks */
    if (fl & 4) { v[0] = L1V_CF(c, 0x648) - L1V_CF(c, 0x6c); v[1] = 0.0f; v[2] = L1V_CF(c, 0x650) - L1V_CF(c, 0x74);
                  d2 = v[0] * v[0] + v[2] * v[2]; }
    else { v[0] = L1V_CF(c, 0x648) - L1V_CF(c, 0x6c); v[1] = L1V_CF(c, 0x64c) - L1V_CF(c, 0x70);
           v[2] = L1V_CF(c, 0x650) - L1V_CF(c, 0x74); d2 = v[0] * v[0] + v[1] * v[1] + v[2] * v[2]; }
    if (d2 < in * in) return;
    k = (l1v_sqrt(d2) - in) / (out - in); if (k > 3.0f) k = 3.0f;
    inv = 1.0f / l1v_sqrt(d2); run = MV_RUN(c) * k;
    f[0] += v[0] * inv * run;
    if (!(fl & 4)) f[1] += v[1] * inv * run;
    f[2] += v[2] * inv * run;
}

__attribute__((noinline)) static void mv_circle(u8 *c, int slot, u8 *socks)               /* LSW1 0x274cd0 */
{
    u8 *pad = MV_PAD(c), *sock;
    float f[3], a, mag = pad ? L1V_CF(pad, 0x28) : 0.0f, x = pad ? L1V_CF(pad, 0x2c) : 0.0f;
    l1v_mvs *s = &l1v_mv[slot];
    u16 yaw;
    if (MV_IDX(c) == -1 || !socks || !*(u8 *volatile *)socks) return;
    sock = *(u8 *volatile *)socks + MV_IDX(c) * 0xf8;
    yaw = (u16)(MV_U16(c, 0x666) + (u16)-0x4000);                   /* + sock move_angle -90 (gunship_b.txt) */
    s->yaw = mv_seek(8.0f, s->yaw, yaw);
    mv_face(c, s->yaw);
    s->bank = mv_seek(8.0f, s->bank, (u32)(s32)(x * (float)((30 << 16) / 360)));
    f[0] = f[1] = f[2] = 0.0f;
    if (0.0f < mag) f[0] = x * mag;
    f[0] = mv_hit_push(c, slot, f[0], 4);
    mv_edge_push(c, f, 1.0f);                                       /* area 0x4d: margin 1 */
    mv_roty(f, yaw);
    mv_mid_force(c, sock, f);
    a = mv_ease(MV_ACCEL(c));
    L1V_CF(c, 0x78) += (f[0] - L1V_CF(c, 0x78)) * a;
    L1V_CF(c, 0x80) += (f[2] - L1V_CF(c, 0x80)) * a;
}

/* LSW1 0x28cf98 tail: gunship engine loop "GC_GunshipEngineLp" at the ship, pitch from the stick */
__attribute__((noinline)) static void mv_gunship_engine(u8 *c, int slot, int gunship_a)
{
    u8 *pad = MV_PAD(c);
    float mag = pad ? L1V_CF(pad, 0x28) - 6.0f : -6.0f, f, sn;
    u16 ang = pad ? MV_U16(pad, 0x26) : 0;
    bh_args args = BH_ARGS0; bh_ret r;
    sn = MV_SIN(ang); if (sn < 0.0f) sn = -sn;
    f = sn * mag * 0.020833334f;
    if (gunship_a) f += MV_COS(ang) * mag * 0.083333336f;
    f = f * 0.25f + 0.7f;
    f = ((f + 1.0f) * 0.5f - l1v_mv[slot].eng) * GAME_dt;
    l1v_mv[slot].eng += f + f;
    args.f[0] = l1v_mv[slot].eng; args.i[0] = (u32)"GC_GunshipEngineLp"; args.i[1] = (u32)(c + 0x90);
    bh_call((void *)GAMEL1V_sfx_loop_fn, &args, &r);
}

/* LSW1 runs a vehicle level's play-type mover INSTEAD of every other mover (0x22c3ac branches over them to 0x22c47c);
 * here it runs after the PSP's own (0x17e524 / 0x180ee0), which already eased the velocity toward its camera-relative
 * stick target (0x180748..0x180778, 0x182168). The LSW1 movers then eased from that value: about half the rail speed,
 * and stick drift LSW1 has not got (#133). The velocity before the PSP mover is kept here and put back before them. */
static float l1v_vel0[2][4]; static u8 l1v_vel0_ok[2];    /* x, y, z velocity, speed factor +0xd08 */
void l1v_move_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[4], *area = GAME_cur_area;
    s32 id; int slot, k;
    if (!area || !c) return;
    id = *(volatile s32 *)(area + 0x11c);
    if (id != 265 && id != 266 && id != 268) return;
    if (c == L1V_PLAYER(0)) slot = 0; else if (c == L1V_PLAYER(1)) slot = 1; else return;
    for (k = 0; k < 3; k++) l1v_vel0[slot][k] = L1V_CF(c, 0x78 + 4 * k);
    l1v_vel0[slot][3] = L1V_CF(c, 0xd08);             /* 0x180ee0 also eases the speed factor to its stick ratio (0x181dc8) */
    l1v_vel0_ok[slot] = 1;
}
static void mv_vel_restore(u8 *c, int slot)
{
    int k;
    if (!l1v_vel0_ok[slot]) return;
    for (k = 0; k < 3; k++) L1V_CF(c, 0x78 + 4 * k) = l1v_vel0[slot][k];
}

void l1v_move_post(u32 *regs)
{
    u8 *c = (u8 *)regs[16], *area = GAME_cur_area, *socks, *p1, *other;
    s32 id;
    int slot, i, n;
    if (!area || !c) return;
    id = *(volatile s32 *)(area + 0x11c);
    if (id != 265 && id != 266 && id != 268) return;
    if (!(*(volatile u32 *)(c + 0x20c) & 0x80) || L1V_DEAD(c)) return;     /* players only (LSW1 +0x200 bit 39) */
    if (c == L1V_PLAYER(0)) slot = 0; else if (c == L1V_PLAYER(1)) slot = 1; else return;
    if (!MV_PAD(c) || !MV_CDEF(c)) return;
    other = L1V_PLAYER(slot ^ 1);
    socks = *(u8 *volatile *)(area + 0x260);
    p1 = L1V_PLAYER(0);
    /* the speed factor LSW1's movers scale the rail speed by (veh+0x704). Dogfight: back to its value before the PSP mover
     * (0x28b330 eases it below). Gunships: LSW1 spawns it at 1 (0x2285bc; 0 only in podrace segment 1) and the gunship
     * class 0x28cf98 never eases it, so 1 while the sock moves the ship (the PSP's spawn 0 stalled the rail). */
    if (id == 268) { if (l1v_vel0_ok[slot]) L1V_CF(c, 0xd08) = l1v_vel0[slot][3]; }
    else if (p1 && ((id == 265 && MV_IDX(p1) == 0) || (id == 266 && MV_IDX(p1) == 1))) L1V_CF(c, 0xd08) = 1.0f;
    mv_speed = 0.0f;                                                 /* 0x547f50: P1's sock current_speed */
    if (p1 && socks && *(u8 *volatile *)socks) {                     /* Dogfight: P1's last record off the sock (#143) */
        s8 i1 = id == 268 ? (s8)mv_rec(p1, 0)[1] : MV_IDX(p1);
        if (i1 != -1) mv_speed = L1V_CF(*(u8 *volatile *)socks + i1 * 0xf8, 0x6c);
    }
    mv_scale = 0.0f; n = 0;                                          /* 0x2905b0: mean speed factor of the players */
    for (i = 0; i < 2; i++) {
        u8 *p = L1V_PLAYER(i);
        if (p && (*(volatile u32 *)(p + 0x20c) & 0x80)) { mv_scale += L1V_CF(p, 0xd08); n++; }
    }
    if (n > 1) mv_scale *= 1.0f / (float)n;
    if (id == 268) {
        float sf = L1V_CF(c, 0xd08);
        /* dogfight_a.txt says space_based (level flag 0x20): LSW1's spawn 0x227fa8 then keeps the door point as is,
         * without the drop onto the ground below (+0x218 + 0.1) that every other level gets. The PSP has no
         * space_based, so its spawn drops the ship out of the 3D sock (P1 sat at +0x641 = -1). Put each player back
         * on its door point once per area start (respawn table 0x381a40 = LSW1 0x54a3d0). */
        if (!l1v_mv[slot].placed) {
            float *dp = GAMEL1V_respawn_pos[slot];
            l1v_mv[slot].placed = 1;
            if (dp) {
                l1v_vel0[slot][0] = l1v_vel0[slot][1] = l1v_vel0[slot][2] = 0.0f;   /* placed at rest */
                static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
                for (i = 0; i < 4; i++) { float *q = (float *)(c + off[i]); q[0] = dp[0]; q[1] = dp[1]; q[2] = dp[2]; }
                L1V_CF(c, 0x78) = 0.0f; L1V_CF(c, 0x7c) = 0.0f; L1V_CF(c, 0x80) = 0.0f;
            }
            mv_last_ok[slot] = 0;         /* this frame's record is from before the move: not kept (#143) */
        } else if (MV_IDX(c) != -1) {     /* the last record 0xe807c found, for mv_rec (#143) */
            for (i = 0; i < 13; i++) mv_last[slot][i] = *(volatile u32 *)(MV_REC(c) + 4 * i);
            mv_last_ok[slot] = 1;
        }                                 /* 0x28b330: speed factor back to 1 at 1/s */
        if (sf > 1.0f) { sf -= GAME_dt; if (sf < 1.0f) sf = 1.0f; } else if (sf < 1.0f) { sf += GAME_dt; if (sf > 1.0f) sf = 1.0f; }
        L1V_CF(c, 0xd08) = sf;
        l1v_mv[slot].catchup = mv_catchup(c, slot, other, socks);
        mv_vel_restore(c, slot); l1v_vel0_ok[slot] = 0;
        mv_dogfight(c, slot, socks);
        if (*(volatile u32 *)(c + 0x20c) & 0x80) GAMEL1V_sfx("Dog_JediStFighterEngLp", (float *)(c + 0x90));   /* 0x28b330: the engine, while alive */
        return;
    }
    /* gunships: the play type is P1's sock's (0x259248 -> veh+0x7e1); outside a sock: the level default (0) =
     * LSW1's free mover 0x272ad0, i.e. leave the PSP's own movement */
    l1v_mv[slot].catchup = 0.0f;
    if (p1 && MV_IDX(p1) != -1) {
        if (id == 265 && MV_IDX(p1) == 0) { mv_vel_restore(c, slot); mv_gunship_in(c, slot); }
        else if (id == 266 && MV_IDX(p1) == 1) { mv_vel_restore(c, slot); mv_circle(c, slot, socks); }
    }
    l1v_vel0_ok[slot] = 0;
    *(volatile u16 *)(c + 0xd4e) = l1v_mv[slot].bank;                /* bank veh+0x7a6 (LSW1 0x22e248 = PSP 0x10533c tail) */
    mv_gunship_engine(c, slot, id == 265);
}

/* ---------------------------------------------------------------- deaths in the vehicle areas
 * LSW1 0x25abb8: a player killed in a vehicle level (level flag 0x32 & 1) plays the level's death cut (type 10
 * Gunship Cavalry -> cut 0x3a ep2_gunshipcavalry_explode, type 0xd Battle over Coruscant -> 0x43 ep3_dogfight_die),
 * then restarts the area (0x2402c0(0x547f48), reset bits |= 0x67): engine reset + _init, the entry door (checkpoint)
 * places the players. The PSP instead respawns the player in place 2 s later and keeps the area running, so nothing
 * of ours re-ran (Gunship_B stayed in state 2). Same flow as the podrace port. */
static s8 l1v_death_st; static const char *l1v_death_cut;
s8 l1v_df_restart;                  /* Dogfight restarted after a death (music seek uses 0x26e540's offsets) */
static void l1v_death_reset(void)
{
    int i;
    l1v_death_st = 0; l1v_death_cut = 0;
    for (i = 0; i < 2; i++) { l1v_mv[i].yaw = 0; l1v_mv[i].bank = 0; l1v_mv[i].catchup = 0.0f; l1v_mv[i].eng = 1.0f; l1v_mv[i].placed = 0; df_fwd_ok[i] = 0; df_armed[i] = 0; mv_last_ok[i] = 0; }
}
/* LSW1 0x2adf00: cut 0x3a (ep2_gunshipcavalry_explode) gets a fixed origin, area 0x4c (Gunship_A) (10, -1, -20),
 * any other (Gunship_B) (0, -1, -150), yaw 0 (ELF 0x36a078..0x36a094); see l1_cut_origin in lsw1_pod.c. */
extern void l1_cut_origin(u8 *area, const char *name, float x, float y, float z, float c, float s);
static void l1v_death_tick(u8 *area, const char *cut)
{
    int i;
    if (l1v_death_org && l1v_death_st <= 1) l1_cut_origin(area, cut, l1v_death_org[0], l1v_death_org[1], l1v_death_org[2], 1.0f, 0.0f);
    if (l1v_death_st == 0) {
        for (i = 0; i < 2; i++) {
            u8 *p = L1V_PLAYER(i);
            if (p && (*(volatile u32 *)(p + 0x20c) & 0x80) && L1V_DEAD(p)) {
                l1v_death_cut = cut;
                GAMEL1V_reset_bits |= 0xe7;              /* LSW1 0x3606ac |= 0x67 (+ 0x80: PSP adds it in both its restarts), at
                                                          * the death: the cut record restarts the area itself when it ends */
                if (area && *(volatile s32 *)(area + 0x11c) == 268) l1v_df_restart = 1;   /* LSW1 restart path 0x26e540 */
                if (area && GAMEL1_cut_find(area, cut)) { GAMEL1_play_cut(0, area, cut); l1v_death_st = 1; }
                else l1v_death_st = 2;
                break;
            }
        }
    }
    if (l1v_death_st == 1 && L1_CUT_FINISHED(GAMEL1_cut_find(area, l1v_death_cut))) l1v_death_st = 2;
    if (l1v_death_st == 2) {
        l1v_death_st = 3;
        GAMEL1V_reset_req = 1;                           /* LSW1 0x345d90 = 1 */
        GAMEL1V_restart(GAMEL1V_restart_area);
    }
}

/* ================================================================ round 3: hover, contrails, proximity shake, music */
extern char GAMEL1V_raycast_fn[], GAMEL1V_cam_param_fn[], GAMEL1V_emit_fn[], GAMEL1V_emit_mtx_fn[], GAMEL1V_atrac_decode[];

/* ---- gunship hover / Dogfight gravity. LSW1 0x2702f8(h, ..., c) (PSP 0x16d71c is LSW2's richer version):
 * Dogfight (space_based + twist) returns at once - no gravity at all. Gunships hover h above the ground (2.0 in
 * Gunship_A, 1.25 in Gunship_B; co-op: P1 +0.8, P2 -0.8): ground g = +0x22c (1e6 = none), raised to the second
 * ground +0x230 when that is set, higher and +0x293 != 5; once the cut-free clock is >= 1 and y > g + 3h the ship
 * falls (the h = 0 gravity call does it), otherwise veh+0x734 = h and vy eases to (y - (g + h)) * gravity / 3 at
 * rate 8 (0x28ffa8). PSP: PRE on 0x1031e4's own hover/gravity call (h = 0), a0 = char. */
#define L1V_NOGROUND 1000000.0f
/* fire rate of the player ships: the XWing class 0x1778b4 passes 0.15 s (0x177a24) to the fire routine 0x174a94; LSW1 fires
 * every 0.3 s while the button is held (gunship 0x28d1e8, Episode III starfighters 0x28b450; a press fires at once in both).
 * Wrapped call 0x177a38: a0 = the character, f12 = the rate. */
void l1v_fire_rate(u32 *regs)
{
    u8 *c = (u8 *)regs[4], *area = GAME_cur_area;
    s32 id;
    union { float f; u32 u; } r;
    if (!area || !c) return;
    id = *(volatile s32 *)(area + 0x11c);
    if (id != 265 && id != 266 && id != 268) return;
    if (c != L1V_PLAYER(0) && c != L1V_PLAYER(1)) return;
    r.f = 0.3f; regs[34 + 12] = r.u;
}

/* Dogfight shots as LSW1's (0x283800, the branch level+0x198 == 86 at 0x283a24..0x283c08): from the gun locators, along
 * the ship's nose fanned toward where the ship sits on screen, 0.8 * (200 + the rail speed) along it plus half the ship's
 * velocity, 2 s, and no target search (it goes straight to the spawn 0x23cda0; see l1v_aim_pt). The PSP fire routine 0x174a94 builds a flat direction (sin yaw, 0, cos yaw) at
 * sp+48 (0x174e6c..0x174e84) and runs four auto-aim searches along it (0x13d168 characters at 0x174eec, 0x1abad4 Force
 * objects area+0x7f8 = the red circles at 0x17503c, 0x163c88 at 0x175078, 0x1ef47c at 0x1750b0); without a target the aim
 * point c+0xb98 = muzzle (sp+84) + direction * range (f24) keeps the muzzle's height (0x1750e4..0x17513c). Here the four
 * searches find nothing, the LSW1 direction goes in at sp+48 and the aim point gets its height term. Gunships keep pitch 0
 * (mv_gunship_in), so only Dogfight_A. */
static int df_player(u8 *c)                        /* 0 / 1: a player ship in Dogfight_A, else -1 */
{
    if (!GAME_cur_area || *(volatile s32 *)(GAME_cur_area + 0x11c) != 268 || !c) return -1;
    if (c == L1V_PLAYER(0)) return 0;
    if (c == L1V_PLAYER(1)) return 1;
    return -1;
}
static int df_slot(u8 *c) { int s = df_player(c); return s >= 0 && df_fwd_ok[s] ? s : -1; }

/* the weapon. LSW1: f21 = 200.0 (ELF 0x3691b4) + 0x547f58 (0x283c00; the port's mv_speed * mv_scale), f22 = 2.0 (0x3691b8).
 * 0x174a94 picks the ship's weapon type in s5 from its character type (0x174c3c..0x174e30); the Dogfight player ships
 * get 5 "spaceship" (BOOT 0x256508 + 5 * 0x8c: speed +0x10 = 40, time +0x14 = 0.75, a 30 unit range; measured in the bolt
 * pool: type +251 = 5, r +208 = 1.0, r' +212 = 0.333, flags +236 = 0x295). 0x1d93f8(type, area) reads types 0..28 from
 * that table and 29..36 from the area's own table area+0x1644 (8 x 0x8c), which the area's bolt file parse 0x19a3c0
 * clears (0x1d91cc) and fills (0x1d921c: the first slot with an empty name; 0x1d9460 finds a name, area slots first).
 * A copy of the ship's type with LSW1's speed and time goes there under its own name ("l1dogfight_" + the source
 * type), and the shot takes its type: s5 carries it to the shot 0x163934 (c+0xd7c), whose spawn 0x1dd358 (from
 * 0x1847b4) looks it up again (0x1dd3b4). */
extern u8 GAMEL1V_bolt_types[];
static const char df_bolt_name[] = "l1dogfight_";  /* + 2 hex digits of the source type; the name field is 16 bytes */
static int df_is_ours(u8 *area, u32 t)             /* t is one of these copies (a type in the area table) */
{
    volatile u8 *s;
    int i;
    if (t < 29 || t > 36) return 0;
    s = area + 0x1644 + (t - 29) * 0x8c;
    for (i = 0; df_bolt_name[i]; i++) if (s[i] != (u8)df_bolt_name[i]) return 0;
    return 1;
}
static int df_bolt_type(u8 *area, u32 src)         /* 29..36, -1 when the area table is full */
{
    static const char hx[] = "0123456789abcdef";
    volatile u8 *s;
    char nm[16];
    int k, i, n = -1;
    for (i = 0; i < 16; i++) nm[i] = 0;
    for (i = 0; df_bolt_name[i]; i++) nm[i] = df_bolt_name[i];
    nm[i] = hx[(src >> 4) & 15]; nm[i + 1] = hx[src & 15];
    for (k = 0; k < 8 && n < 30; k++) {
        s = area + 0x1644 + k * 0x8c;
        for (i = 0; i < 16 && s[i] == (u8)nm[i]; i++) if (!s[i]) { n = 30 + k; break; }
        if (n < 0 && !s[0]) n = k;
    }
    if (n < 0) return -1;
    if (n >= 30) n -= 30;
    /* written whole every time, from the source type as it is now (cheap: once a shot) */
    s = area + 0x1644 + n * 0x8c;
    for (i = 0; i < 0x8c; i++) s[i] = GAMEL1V_bolt_types[src * 0x8c + i];
    for (i = 0; i < 16; i++) s[i] = (u8)nm[i];
    *(volatile float *)(s + 0x10) = 0.8f * 200.0f; /* 0x3691b4 x the ship matrix scale (see l1v_aim_pt) */
    *(volatile float *)(s + 0x14) = 2.0f;          /* 0x3691b8 */
    return 29 + n;
}
void l1v_bolt_pre(u32 *regs)                       /* wrap 0x174e34 (jal 0x1d93f8, the weapon record): a0 = s5 = type, s6 = the character */
{
    u8 *area = GAME_cur_area;
    int t, slot = df_player((u8 *)regs[22]);
    if (slot < 0) return;
    df_armed[slot] = 0;                            /* l1v_aim_dir arms this shot; a shot 0x1751c4 skipped left it set */
    if (regs[4] >= 29) return;                     /* a global type only (the ships' own: 5) */
    t = df_bolt_type(area, regs[4]);
    if (t < 0) return;
    /* the forward part of the speed, 0.8 * (f21 + 0x547f58): here it only sets 0x174a94's f24; l1v_aim_pt sets the
     * shot's whole speed */
    *(volatile float *)(area + 0x1644 + (t - 29) * 0x8c + 0x10) = 0.8f * (200.0f + mv_speed * mv_scale);
    regs[4] = regs[21] = (u32)t;
}

/* no target search: 0x174a94's searches at 0x17503c, 0x175078 and 0x1750b0 return 0 (s6 = the character; at 0x1750b0
 * a0 is the area). The first one, 0x174eec, is l1v_aim_dir's. */
void l1v_aim_skip(u32 *regs)
{
    if (df_player((u8 *)regs[22]) < 0) return;
    regs[67] = 1; regs[2] = 0;
}

/* the ship's place on screen, LSW1 0x11b6a8(sp+64, c+0x68, 1, 0): the point times the view x projection 0x33c750 (0x10f248
 * of the view 0x33c5d0 and the projection 0x33c790; a3 = 0 takes it alone, no viewport) divided by w (0x109e18): NDC,
 * x right, y up, -1..1 at the screen edges. The projection 0x11b400: x = cam+0x44 (aspect) * cot(fov / 2), y = cot(fov / 2)
 * (fov = cam+0x40, angle fov * 5215.19), times the viewport scale +0x30 / +0x34 of 0x456cc0, 1 for the full screen
 * (0x166e08), w = view z. The fov and the camera are the PSP's (camera 0x2dbda0 +0x40, the same angle in its projection
 * 0x2ca98); the aspect is LSW1's 4:3 one, cam+0x44 = 0.75 (camera init 0x11b3b0..0x11b3d8), as Dogfight_A keeps the
 * 4:3 tunnel: the 10 deg come at its edges. */
extern volatile float GAMEL1G_camera[];            /* 0x2dbda0 (game_syms_gloss.txt): rows right / up / forward / position, [16] fov, [17] aspect */
NOINL_V static int df_ndc(const volatile float *p, float *x, float *y)
{
    const volatile float *cm = GAMEL1G_camera;
    float v[3], xv, yv, zv, sn, ct;
    u32 a;
    int k;
    for (k = 0; k < 3; k++) v[k] = p[k] - cm[12 + k];
    xv = v[0] * cm[0] + v[1] * cm[1] + v[2] * cm[2];
    yv = v[0] * cm[4] + v[1] * cm[5] + v[2] * cm[6];
    zv = v[0] * cm[8] + v[1] * cm[9] + v[2] * cm[10];
    if (zv < 0.01f) return 0;
    a = (u32)(s32)(cm[16] * 0.5f * 10430.378f);    /* 0x2caa4 */
    sn = GAMEL1V_sin16(a & 0xffff);
    if (sn < 0.0001f) return 0;
    ct = GAMEL1V_sin16((a + 0x4000) & 0xffff) / sn;
    *x = 0.75f * ct * xv / zv;
    *y = ct * yv / zv;
    return 1;
}
NOINL_V static void l1v_ship_rows(u8 *c, int slot, u8 *socks, float *R);
/* the direction, LSW1 0x283a24..0x283a90 and the spawn 0x23cda0: M = the ship matrix +0xc4 turned half a turn about up
 * (0x2901e8: 0x10c7b0(M, 0x8000)), = l1v_ship_rows' R; then rotx(M, (s32)(-9.5 * ndc_y * f24)) (0x10c628: r1 = c r1 + s r2,
 * r2 = c r2 - s r1) and roty(M, (s32)(10.0 * ndc_x * f24)) (0x10c7b0: r0 = c r0 - s r2, r2 = s r0 + c r2), consts ELF
 * 0x3691bc = -9.5, 0x3691c0 = 10.0, f24 = 182.044 = 65536 / 360 (0x2838b8, not changed in 0x283800). The spawn copies M as
 * the bolt matrix (0x23d29c..0x23d318) and its velocity is (0, 0, speed) . M (0x109ef8): M's row 2, i.e.
 *   dir = sin(ay) r0 + cos(ay) (cos(ax) r2 - sin(ax) r1).
 * The gun locator gives only the position. A ship high on the screen shoots up, one at the right edge 10 deg right. */
void l1v_aim_dir(u32 *regs)                        /* wrap 0x174eec (jal 0x13d168): a0 = the character */
{
    u8 *c = (u8 *)regs[4], *socks;
    int slot = df_player(c), k;
    float *d, e[3], n, R[9], sx, sy, sa, ca, sb, cb;
    s32 ax, ay;
    if (slot < 0) return;
    regs[67] = 1; regs[2] = 0;                     /* no target search (0x13d168 finds nothing) */
    if (!df_fwd_ok[slot]) return;
    socks = *(u8 *volatile *)(GAME_cur_area + 0x260);
    if (socks && *(u8 *volatile *)socks && MV_IDX(c) != -1 && df_ndc((const volatile float *)(c + 0x90), &sx, &sy)) {
        l1v_ship_rows(c, slot, socks, R);
        ax = (s32)(-9.5f * sy * (65536.0f / 360.0f));
        ay = (s32)(10.0f * sx * (65536.0f / 360.0f));
        sa = MV_SIN(ax); ca = MV_COS(ax); sb = MV_SIN(ay); cb = MV_COS(ay);
        for (k = 0; k < 3; k++) e[k] = sb * R[k] + cb * (ca * R[6 + k] - sa * R[3 + k]);
    } else
        for (k = 0; k < 3; k++) e[k] = df_fwd[slot][k];   /* no rail record / behind the camera: the rail forward, unfanned */
    n = l1v_sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2]);
    if (n < 0.001f) return;                        /* keeps the PSP's flat direction */
    d = (float *)(regs[29] + 48);
    for (k = 0; k < 3; k++) d[k] = e[k] / n;
    df_armed[slot] = 1;                            /* this shot's direction is ours (l1v_aim_pt) */
}
/* the shot's velocity, LSW1's spawn 0x23cda0 for a character's shot (a0 != 0):
 *   +156 = (0, 0, f21) . M (0x109ef8) = 0.8 * (200 + 0x547f58) * dir: M (0x2901e8) is the ship matrix +0xc4, the rail
 *          frame times the model scale 0.8, and rotx / roty keep its length;
 *   +156 += 0.5 * c+0xf18 (0x23d350..0x23d368; 0.25 in level 77 only): c+0xf18 is the mover's world target velocity
 *          (0x2d49bc..0x2d4a04: stick . rail + the rail forward, which the velocity c+0x74 eases to; the port's c+0x78
 *          after mv_dogfight is that eased velocity);
 *   the bolt moves pos += +156 * dt every frame (0x23da98..0x23dae4), so +156 as it is is the shot, for f22 = 2 s.
 * The PSP's spawn 0x1dd358 aims each gun at the aim point c+0xb98 and flies at the record's speed for its time, so the
 * aim point is muzzle + V * T and the speed |V|. */
void l1v_aim_pt(u32 *regs)                         /* wrap 0x1751d0 (jal 0x163934, the shot): a0 = the character, a1 = s5 = type, s4 = the record */
{
    u8 *c = (u8 *)regs[4];
    int slot = df_slot(c), k;
    union { u32 u; float f; } range;
    float *d, *m, v[3], sp, t;
    volatile float *rec = (volatile float *)regs[20];
    if (slot < 0 || !df_armed[slot]) return;       /* 0x174e54 skips the aim code: sp+48 / sp+88 are stale */
    df_armed[slot] = 0;
    /* the no-target branch: s1 reloaded 0 (0x1750e0; every target branch has s1 = 1) and y = the muzzle's, a bit copy */
    if (regs[17] != 0 || L1V_CF(c, 0xb9c) != *(float *)(regs[29] + 88)) return;
    d = (float *)(regs[29] + 48);
    m = (float *)(regs[29] + 84);                  /* the muzzle (0x169bb0: the ship's position) */
    if (!df_is_ours(GAME_cur_area, regs[5])) {
        /* the ship's own type kept (the area table full): 0x174a94's x / z are muzzle + d * range + velocity * time (s4 +20);
         * y gets the same two terms */
        range.u = regs[34 + 24];
        L1V_CF(c, 0xb9c) += d[1] * range.f + L1V_CF(c, 0x7c) * rec[5];
        return;
    }
    sp = 0.8f * (200.0f + mv_speed * mv_scale);
    for (k = 0; k < 3; k++) v[k] = d[k] * sp + 0.5f * L1V_CF(c, 0x78 + 4 * k);
    t = rec[5];                                    /* +0x14 = 2.0 */
    for (k = 0; k < 3; k++) L1V_CF(c, 0xb98 + 4 * k) = m[k] + v[k] * t;
    rec[4] = l1v_sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);   /* +0x10, read again by the spawn (0x1dd3bc) */
}

/* ---- swept hits for these shots. The bolt update (pool 0x12ad98, 32 x 0x124, loop 0x1dc7f4) moves pos +132 +=
 * vel +156 * dt (0x1dcab4..0x1dcb00), then tests the new place only: the box +256..+276 = pos +- r (+208) and the
 * points sp+92 / sp+104 / sp+116 = pos - 2 r' dir, pos, pos + 2 r' dir (r' = +212; 0x1dcb38..0x1dcb84), against the
 * characters (0x1da2f0 at 0x1dcd3c, ellipsoid point test 0x130650) and the other objects incl. the Force objects
 * (0x1daa3c at 0x1dcdc4, 0x1dab8c at 0x1dcdf4). At 0.8 * 200 a step is 2.7-5.3 units against 4 r' = 1.33 tested (type
 * 5: r' = 0.333), so a shot jumps over a target. For our type the same tests run first at up to 15 places back along the step (spacing >= 4 r',
 * the span of the three points), stopping at the first hit; the original call then tests the end as before. LSW1
 * tests the whole step (0x23bfa0: the box of the segment). The type 14 path at 0x1dcc40 never sees our type. */
extern char GAMEL1V_bolt_chars[], GAMEL1V_bolt_objs[], GAMEL1V_bolt_objs2[];
NOINL_V static void df_sweep(u32 *regs, void *fn)  /* a0 bolt, a1 sp+92 (3 points), a2 +256, a3 +268, t0, f12 = r' */
{
    u8 *b = (u8 *)regs[4], *area = GAME_cur_area;
    float *pt = (float *)regs[5], *box = (float *)regs[6];
    volatile float *pos = (volatile float *)(b + 132), *vel = (volatile float *)(b + 156);
    float p0[3], pt0[9], box0[6], dl[3], len, gap, f, o;
    int n, i, k;
    bh_args a = BH_ARGS0; bh_ret r;
    if (!area || *(volatile s32 *)(area + 0x11c) != 268 || !b) return;
    if (!df_is_ours(area, *(volatile u8 *)(b + 251)) || regs[7] != regs[6] + 12) return;
    for (k = 0; k < 3; k++) dl[k] = vel[k] * GAME_dt;
    len = l1v_sqrt(dl[0] * dl[0] + dl[1] * dl[1] + dl[2] * dl[2]);
    gap = 4.0f * L1V_CF(b, 212);
    if (gap < 0.1f) gap = 0.1f;
    n = (int)(len / gap) + 1;
    if (n > 16) n = 16;
    if (n < 2) return;
    for (k = 0; k < 3; k++) p0[k] = pos[k];
    for (k = 0; k < 9; k++) pt0[k] = pt[k];
    for (k = 0; k < 6; k++) box0[k] = box[k];
    for (k = 0; k < 5; k++) a.i[k] = regs[4 + k];  /* a0-a3, t0 */
    { union { u32 u; float f; } u; u.u = regs[34 + 12]; a.f[0] = u.f; }
    for (i = 1; i < n; i++) {
        f = (float)(n - i) / (float)n;             /* this far back along the step */
        for (k = 0; k < 3; k++) {
            o = -dl[k] * f;
            pos[k] = p0[k] + o;
            pt[k] = pt0[k] + o; pt[3 + k] = pt0[3 + k] + o; pt[6 + k] = pt0[6 + k] + o;
            box[k] = box0[k] + o; box[3 + k] = box0[3 + k] + o;
        }
        bh_call(fn, &a, &r);
        if (r.v0) { regs[67] = 1; regs[2] = r.v0; return; }   /* hit here: the caller goes on as after its own hit */
    }
    for (k = 0; k < 3; k++) pos[k] = p0[k];
    for (k = 0; k < 9; k++) pt[k] = pt0[k];
    for (k = 0; k < 6; k++) box[k] = box0[k];
}
void l1v_sweep_chars(u32 *regs) { df_sweep(regs, GAMEL1V_bolt_chars); }   /* wrap 0x1dcd3c (jal 0x1da2f0) */
void l1v_sweep_objs(u32 *regs) { df_sweep(regs, GAMEL1V_bolt_objs); }     /* wrap 0x1dcdc4 (jal 0x1daa3c) */
void l1v_sweep_objs2(u32 *regs) { df_sweep(regs, GAMEL1V_bolt_objs2); }   /* wrap 0x1dcdf4 (jal 0x1dab8c) */

void l1v_grav_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[4], *area = GAME_cur_area, *p1, *p2, *cd;
    s32 id;
    float h, g, g2, y, t, a;
    if (!area || !c) return;
    id = *(volatile s32 *)(area + 0x11c);
    if (id != 265 && id != 266 && id != 268) return;
    p1 = L1V_PLAYER(0); p2 = L1V_PLAYER(1);
    if (c != p1 && c != p2) return;
    if (!(*(volatile u32 *)(c + 0x20c) & 0x80)) return;
    if (id == 268) { regs[67] = 1; return; }
    cd = MV_CDEF(c);
    if (!cd) return;
    h = id == 265 ? 2.0f : 1.25f;
    if (p1 && p2 && (*(volatile u32 *)(p1 + 0x20c) & 0x80) && (*(volatile u32 *)(p2 + 0x20c) & 0x80))
        h += c == p1 ? 0.8f : -0.8f;
    g = L1V_CF(c, 0x22c);
    if (g == L1V_NOGROUND) return;
    g2 = L1V_CF(c, 0x230);
    if (g2 != L1V_NOGROUND && g < g2 && *(volatile s8 *)(c + 0x293) != 5) g = g2;
    y = L1V_CF(c, 0x1bc);
    if (l1v_cf_clock >= 1.0f && g + h * 3.0f < y) return;          /* too high: fall */
    L1V_CF(c, 0xcb4) = h;
    t = (y - (g + h)) * L1V_CF(cd, 0x18) * 0.333f;
    a = mv_ease(8.0f);
    L1V_CF(c, 0x7c) += (t - L1V_CF(c, 0x7c)) * a;
}

/* ---- contrails (0x2d8520 tail): 4 emitters 0x36c948 (player i >> 1, left / right), created on demand with the
 * level's particle entry 48 (0x1a48b0) and moved every frame (0x1a96e0) to {r0, r2, -r1} of the ship matrix r (+0xc4,
 * 0x2d8734..0x2d88ac: the emitter's Y, where the glow points, is the ship's +z = its tail; LSW2 does the same turn,
 * 0x185550 -> 0xc77c) with the position pos +/- r0 * 0.15 - r1 * 0.08 + r2 * 0.32 (0x36c958). The ship matrix is the
 * drawn one: the rail frame (0x2d48a0, scaled by the model scale, jedistarfighter_ep3 0.8) turned half a turn about up
 * (0x10c7b0(m, 0x8000): the model's nose is its -z), then banked by veh+0x7a6 (0x10c938). l1v_ship_rows gives
 * R = Bank(-b).Rail, so r = {-R0, R1, -R2} (#142: the glow hung below the hull from under the nose). */
s32 l1v_trail[4] = { -1, -1, -1, -1 };
float l1v_emtx[16] __attribute__((aligned(16)));
NOINL_V static void l1v_ship_rows(u8 *c, int slot, u8 *socks, float *R)   /* R: 3 rows of 3 */
{
    float m[16], cs, sn;
    int k;
    mv_rail(socks, MV_REC(c), m);
    /* -bank: the caller turns R half a turn about up after this, and LSW1 banks after its turn (Bank(b).Turn.Rail =
     * Turn.Bank(-b).Rail), so R is banked the other way round here */
    cs = MV_COS(l1v_mv[slot].bank); sn = -MV_SIN(l1v_mv[slot].bank);
    for (k = 0; k < 3; k++) {
        R[k] = (m[k] * cs + m[4 + k] * sn) * 0.8f;
        R[3 + k] = (m[4 + k] * cs - m[k] * sn) * 0.8f;
        R[6 + k] = m[8 + k] * 0.8f;
    }
}
NOINL_V static void l1v_trails(u8 *area)
{
    u8 *tab = *(u8 *volatile *)(area + 0x13c), *socks = *(u8 *volatile *)(area + 0x260);
    float R[9];
    int i, k;
    for (i = 0; i < 4; i++) {
        u8 *c = L1V_PLAYER(i >> 1);
        bh_args a = BH_ARGS0; bh_ret r;
        float sd = (i & 1) ? -1.0f : 1.0f;
        if (!c || !(*(volatile u32 *)(c + 0x20c) & 0x80) || !socks || MV_IDX(c) == -1) continue;
        if (l1v_trail[i] == -1) {
            u8 *e;
            if (!tab || *(volatile s32 *)(tab + 4) <= 45) continue;            /* DogEngine (LSW1 48; PSP table shifted, audit) */
            e = *(u8 *volatile *)(tab + 8) + 45 * 0x14;
            if (*(volatile s32 *)e == -1) continue;
            a.i[0] = (u32)&l1v_trail[i]; a.i[1] = *(volatile u32 *)e;
            bh_call((void *)GAMEL1V_emit_fn, &a, &r);
            continue;
        }
        l1v_ship_rows(c, i >> 1, socks, R);
        for (k = 0; k < 3; k++) {
            float s0 = -R[k], s1 = R[3 + k], s2 = -R[6 + k];         /* LSW1's ship matrix +0xc4 */
            l1v_emtx[k] = s0; l1v_emtx[4 + k] = s2; l1v_emtx[8 + k] = -s1;
            l1v_emtx[12 + k] = L1V_CF(c, 0x90 + 4 * k) + sd * s0 * 0.15f - s1 * 0.08f + s2 * 0.32f;
        }
        l1v_emtx[3] = 0.0f; l1v_emtx[7] = 0.0f; l1v_emtx[11] = 0.0f; l1v_emtx[15] = 1.0f;
        a.i[0] = (u32)l1v_trail[i]; a.i[1] = (u32)l1v_emtx;
        bh_call((void *)GAMEL1V_emit_mtx_fn, &a, &r);
    }
}
void lsw1_a268_f24(void)                                  /* LSW1 0x2d8520 (level draw hook) */
{
    u8 *area = GAME_cur_area;
    if (!area || *(volatile s32 *)(area + 0x11c) != 268) return;
    l1v_bolt_draw();
    l1v_trails(area);
}

/* ---- wall-proximity shake (0x2d7ec0): from P1 (P2 when P1 is no player) cast 12 rays of 35 (+-x, +-y, +-z and
 * the same turned by M = roty(0x2000) then rotz(0x2000) per row) with 0x19ce50 (radius 0.5); the nearest hit d < 35
 * gives f = 1 - d / 35 and the camera shake parameters 0x235ca0(f * 0.5, 0.2, f * 5 + 1, cam) (+ rumble: none). */
static float l1v_ro[4] __attribute__((aligned(16))), l1v_rv[4] __attribute__((aligned(16)));
NOINL_V static float l1v_ray(const float *o, const float *v)
{
    bh_args a = BH_ARGS0; bh_ret r;
    int k;
    for (k = 0; k < 3; k++) { l1v_ro[k] = o[k]; l1v_rv[k] = v[k]; }
    l1v_ro[3] = 0.0f; l1v_rv[3] = 0.0f;
    a.f[0] = 0.5f; a.i[0] = (u32)l1v_ro; a.i[1] = (u32)l1v_rv; a.i[2] = 0;
    bh_call((void *)GAMEL1V_raycast_fn, &a, &r);
    if (!(r.v0 & 0xff)) return 35.0f;
    return l1v_sqrt(l1v_rv[0] * l1v_rv[0] + l1v_rv[1] * l1v_rv[1] + l1v_rv[2] * l1v_rv[2]);
}
void l1v_df_prox_shake(void)
{
    u8 *c = L1V_PLAYER(0);
    float o[3], v[3], M[9], cs, sn, d, best = 35.0f, f;
    int i, k;
    bh_args a = BH_ARGS0; bh_ret r;
    if (!c || !(*(volatile u32 *)(c + 0x20c) & 0x80)) c = L1V_PLAYER(1);
    if (!c) return;
    for (k = 0; k < 3; k++) o[k] = L1V_CF(c, 0x6c + 4 * k);
    cs = MV_COS(0x2000); sn = MV_SIN(0x2000);
    M[0] = cs; M[1] = 0.0f; M[2] = -sn; M[3] = 0.0f; M[4] = 1.0f; M[5] = 0.0f; M[6] = sn; M[7] = 0.0f; M[8] = cs;   /* 0x10c0b0 */
    for (i = 0; i < 3; i++) {                                     /* 0x10c860 on every row */
        float x = M[i * 3], y = M[i * 3 + 1];
        M[i * 3] = x * cs - y * sn; M[i * 3 + 1] = x * sn + y * cs;
    }
    for (i = 0; i < 12; i++) {
        float b[3];
        b[0] = b[1] = b[2] = 0.0f;
        b[(i >> 1) % 3] = (i & 1) ? -35.0f : 35.0f;
        if (i < 6) { v[0] = b[0]; v[1] = b[1]; v[2] = b[2]; }
        else for (k = 0; k < 3; k++) v[k] = b[0] * M[k] + b[1] * M[3 + k] + b[2] * M[6 + k];
        d = l1v_ray(o, v);
        if (d < best) best = d;
    }
    if (best >= 35.0f) return;
    f = 1.0f - best / 35.0f;
    a.f[0] = f * 0.5f + 0.0f; a.f[1] = 0.2f; a.f[2] = f * 5.0f + 1.0f; a.i[0] = (u32)GAMEL1V_cam;
    bh_call((void *)GAMEL1V_cam_param_fn, &a, &r);
}

/* ---- music seek. LSW1 starts the Dogfight music at the checkpoint's offset: area start 0x26f6a8 -> 0x2d9478 uses
 * the chris clock (0 / 59.2 / 131.1), the restart path 0x26e540 uses 0 / 59.449684 / 133.1. The PSP streamer has
 * no seek (no sceAtracResetPlayPosition import), so the port decodes and drops that many samples (44.1 kHz) from the
 * next stream that starts (SetData + SetLoopNum in __WaitResetStream; or the one that started in the last 2 s of
 * audio), re-calling sceAtracDecodeData in __TickPlayingStream until the skip is used up or the buffered data runs
 * out (the streamer refills it on the next tick). */
s32 l1v_at_skip, l1v_at_arm_skip, l1v_at_arm;
u32 l1v_at_base, l1v_at_last_base, l1v_at_last_dec;
static float l1v_at_arm_t;
static u32 *l1v_at_out[4];                                     /* buf, &samples, &end, &remain */
static s32 l1v_at_id;
void l1v_df_reset_fx(int at_c, int at_b)
{
    float off;
    int i;
    for (i = 0; i < 4; i++) l1v_trail[i] = -1;               /* 0x2d9570 */
    if (l1v_df_restart) off = at_c ? 133.1f : at_b ? 59.449684f : 0.0f;
    else off = l1v_df_clock;
    l1v_at_arm = 0; l1v_at_skip = 0;
    if (off <= 0.0f) return;
    l1v_at_arm_skip = (s32)(off * 44100.0f);
    if (l1v_at_last_base && l1v_at_last_dec < 2 * 44100) {           /* the music already started */
        l1v_at_base = l1v_at_last_base;
        l1v_at_skip = l1v_at_arm_skip - (s32)l1v_at_last_dec;
        if (l1v_at_skip < 0) l1v_at_skip = 0;
    } else { l1v_at_arm = 1; l1v_at_arm_t = 5.0f; }
}
void l1v_df_music_tick(void)
{
    if (!l1v_death_st) l1v_df_restart = 0;                   /* set at the death, used by the restart's df_init */
    if (l1v_at_arm) { l1v_at_arm_t -= GAME_dt; if (l1v_at_arm_t <= 0.0f) l1v_at_arm = 0; }
}
void l1v_atrac_set_post(u32 *regs)                        /* 0x50e70 (sceAtracSetLoopNum after SetData), s0 = stream */
{
    l1v_at_last_base = regs[16]; l1v_at_last_dec = 0;
    if (l1v_at_arm) { l1v_at_arm = 0; l1v_at_base = regs[16]; l1v_at_skip = l1v_at_arm_skip; }
}
void l1v_atrac_pre(u32 *regs)                             /* 0x50fdc sceAtracDecodeData(id, buf, &n, &end, &remain) */
{
    l1v_at_id = (s32)regs[4];
    l1v_at_out[0] = (u32 *)regs[5]; l1v_at_out[1] = (u32 *)regs[6]; l1v_at_out[2] = (u32 *)regs[7]; l1v_at_out[3] = (u32 *)regs[8];
}
void l1v_atrac_post(u32 *regs)
{
    u32 base = regs[17];
    volatile s32 *n = (volatile s32 *)l1v_at_out[1];
    int it;
    if ((s32)regs[2] < 0 || !n) return;
    if (base == l1v_at_last_base && l1v_at_last_dec < 0x40000000u) l1v_at_last_dec += (u32)*n;
    if (l1v_at_skip <= 0 || base != l1v_at_base) return;
    for (it = 0; it < 4096 && l1v_at_skip > 0; it++) {
        s32 got = *n;
        bh_args a = BH_ARGS0; bh_ret r;
        if (got > l1v_at_skip) {                                 /* drop the head of this frame */
            volatile u32 *b = (volatile u32 *)l1v_at_out[0];
            s32 j;
            for (j = 0; j < got - l1v_at_skip; j++) b[j] = b[j + l1v_at_skip];
            *n = got - l1v_at_skip; l1v_at_skip = 0;
            return;
        }
        l1v_at_skip -= got;
        if (*(volatile s32 *)l1v_at_out[2]) { l1v_at_skip = 0; *n = 0; return; }   /* track ended */
        a.i[0] = (u32)l1v_at_id; a.i[1] = (u32)l1v_at_out[0]; a.i[2] = (u32)l1v_at_out[1]; a.i[3] = (u32)l1v_at_out[2]; a.i[4] = (u32)l1v_at_out[3];
        bh_call((void *)GAMEL1V_atrac_decode, &a, &r);
        if ((s32)r.v0 < 0) { *n = 0; regs[2] = 0; return; }  /* buffer empty: go on after the refill */
    }
}

/* ---- dropped hearts in Podrace, Gunship and Dogfight fly to the player in one second: LSW1 0x2cea50 (vehicle branch), 0x2d1788 (path),
 * 0x2d18a8 (size). In LSW2 they float until somebody touches them. Post of jal 0xb5610 for hearts in 0x1d2b10 (v0 = the piece) */
extern char GAMEV_heart_draw[];                             /* 0x1cfaf0 */
extern u8 *volatile GAMEL1_players[];
#define HPF(p, o) (*(volatile float *)((p) + (o)))
static struct { u8 *part, *to; float off[3]; } l1v_heart[6];
static u8 l1v_heart_n;
static int l1v_heart_level(void)
{
    s32 l = GAME_cur_area ? *(volatile s32 *)(GAME_cur_area + 0x120) : -1;
    return l == 35 ? 1 : l == 40 ? 2 : l == 41 ? 3 : 0;
}
static int heart_slot(u8 *p) { int i; for (i = 0; i < 6; i++) if (l1v_heart[i].part == p) return i; return -1; }
static __attribute__((noinline)) float heart_arc(float t) { return GAMEL1V_sin16((int)(t * 32768.0f) & 0xffff); }
static __attribute__((noinline)) void heart_place(u8 *p, int i, float t, float arc)
{
    u8 *c = l1v_heart[i].to; int k, pod = l1v_heart_level() == 1; float h = arc * (pod ? 2.0f : 3.0f);
    for (k = 0; k < 3; k++) {
        float e = HPF(c, 0x90 + 4 * k), s = pod ? e + l1v_heart[i].off[k] : HPF(p, 0xc8 + 4 * k);
        HPF(p, 0x30 + 4 * k) = s + (e - s) * t + (k == 1 ? h : 0.0f);
    }
}
void l1v_heart_move(u8 *p)
{
    int i = heart_slot(p); volatile float t = 1.0f - HPF(p, 0x100), a;
    if (i < 0) return;
    if (t < 0.0f) t = 0.0f; else if (t > 1.0f) t = 1.0f;
    a = heart_arc(t); heart_place(p, i, t, a);
}
int l1v_heart_draw(u8 *p)
{
    int l = l1v_heart_level(), k, r; float was[12], s = (1.0f - HPF(p, 0x100)) * (l == 1 ? 4.0f : l == 2 ? 7.5f : 5.0f);
    if (!(s > 0.0f)) return 1;
    for (k = 0; k < 12; k++) { was[k] = HPF(p, 4 * k); if ((k & 3) != 3) HPF(p, 4 * k) = was[k] * s; }
    r = ((int (*)(u8 *))GAMEV_heart_draw)(p);
    for (k = 0; k < 12; k++) HPF(p, 4 * k) = was[k];
    return r;
}
void l1v_heart_made(u32 *regs)
{
    u8 *p = (u8 *)regs[2], *h[2]; int i, k, n = 0;
    if (!p || !l1v_heart_level()) return;
    for (i = 0; i < 2; i++) { u8 *c = GAMEL1_players[i]; if (c && (*(volatile u32 *)(c + 0x20c) & 0x80)) h[n++] = c; }
    if (!n) return;
    i = heart_slot(p); if (i >= 0) l1v_heart[i].part = 0;       /* the piece was an older heart */
    i = l1v_heart_n++ % 6; l1v_heart[i].part = p; l1v_heart[i].to = h[n == 2 ? i & 1 : 0];
    for (k = 0; k < 3; k++) l1v_heart[i].off[k] = HPF(p, 0xc8 + 4 * k) - HPF(l1v_heart[i].to, 0x90 + 4 * k);
    HPF(p, 0x100) = 1.0f;
    *(volatile u32 *)(p + 0x1b4) = (u32)l1v_heart_move; *(volatile u32 *)(p + 0x1d4) = (u32)l1v_heart_draw;
}

/* An explosion near a ship in Gunship: the ship stops, bursts into sparks and loses one hit point; everywhere else it would be gone at once.
 * LSW1 0x23e888; here the pre of jal 0x137694 (by whom, who, hit points -1 = all, flags) in the blast 0x1ddce0 */
void l1v_blast_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[5];
    if ((s32)regs[6] != -1 || !c || l1v_heart_level() != 2 || *(volatile s8 *)(c + 0x290) != -1) return;
    HPF(c, 0x78) = 0.0f; HPF(c, 0x80) = 0.0f; regs[6] = 1;
    GAMEL1V_particle(*(u8 *volatile *)(GAME_cur_area + 0x13c), 0x3c, (const float *)(c + 0x90));   /* BeamHit: LSW1 0x40 */
}

/* How often a heart drops: a quarter as often in the ship levels, but three times that in Gunship; twice as often in the arena of Jedi
 * Battle (LSW1 0x2d10d0). Post of the dice roll (jal 0x10fdd8, v0 = 0..65535, a heart if below the chance) in 0x1d28f8 */
void l1v_heart_chance(u32 *regs)
{
    int l = l1v_heart_level(); u32 r = regs[2];
    if (l) regs[2] = l == 2 ? r * 4 / 3 : r * 4;
    else if (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == 262) regs[2] = r / 2;
}

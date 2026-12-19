/* lsw1_pod.c - LSW1 "podrace.c" (SLUS_210.83 0x2e04f8..0x2e41d8 + exit-door / death / area-entry parts) ported to the
 * LSW2 PSP engine: Boonta Eve Classic, PodRace_B 224 -> PodRace_C 225 -> PodRace_A 226, three laps.
 *
 * What LSW1 does (exact numbers in work/lsw1_areacode/port_podrace.md):
 *  - race block (LSW1 level+0x192c, 0xb020 bytes, memset at area load +0x10): 32 splines from <area>.FSP, 16 rival-pod
 *    slots of 0xa0, countdown +0xb000, elapsed +0xb004, remaining +0xb008, laptime +0xb00c, maxlaptime +0xb010,
 *    increment +0xb014, nattempts_per_increment +0xb018, attempts +0xb01c.
 *  - rival pods (CreatePod): spawned unscripted at the spline's first point, then driven by the race code along a
 *    Catmull-Rom spline at speed = len*(end-start)/(laptime*time_factor) * (1.5 - elapsed/laptime).
 *  - countdown 3 s (B, lap 1) with 4 sfx; lap timer; out of time -> P1 killed -> "outoftime" cut -> area restart,
 *    every nattempts_per_increment failures laptime += increment (<= maxlaptime).
 *  - any player-pod death in the podrace -> podexplode (or outoftime) cut -> area restart (LSW1 0x25abb8, level 3).
 *  - B lap 2 mushroom collapse (MushroomCollapse + cuts mushroom0/1/2), C boosts / tusken cut / avalanche,
 *    A Sebulba cut, mines (A), snipers (C), Sebulba's mine throws (A), pacemaker glow, timer / countdown HUD.
 * PSP: engine calls are in game_syms_pod.txt with their proof; every field / function not proven from the PSP
 * decompile is marked UNVERIFIED here and in the report, with its memory-only test.
 * Phase 2: everything is on - player pod ("in" play type 0x2722b8 + the pod character update 0x28c3f0), rival pods
 * skip the PSP movement as LSW1's +0xf00 bit 52 does, banking (+0x28c), mines, snipers, Sebulba's throws, pacemaker
 * arrow, LAP banner (needs the HUD data change in the report), studs loss, the B lap-1 hint. */
#include "lsw1_pod.h"
#include "lsw1_hud.h"
#include "lsw1_gen.h"   /* lsw1_levels[]: the podrace level index */
/* LSW1 0x26e540 podrace stream cue (lsw1_pod_music.c) */
void l1pod_music_tick(s32 area, s32 lap, float sd, float elapsed, float laptime, int mush_set, float mush_crash);

/* ---------------------------------------------------------------- PSP engine (game_syms_pod.txt) */
extern void GAMEP_sfx(const char *name, const float *pos);      /* 0x9c9fc  = LSW1 0x1db8f8                      */
extern void GAMEP_tick(void);                                    /* 0x159544 CountdownTimerTick/Tock = LSW1 0x270100 */
extern void GAMEP_restart(s32 area);                             /* 0x1109dc = LSW1 0x2402c0                       */
extern volatile s32 GAMEP_reset_req; extern volatile u32 GAMEP_reset_bits;
extern volatile s32 GAMEP_restart_area;                          /* 0x25dee4 = LSW1 0x547f48                       */
extern volatile float GAMEP_fade;                                /* 0x25cf80 = LSW1 0x345d64 (-0.1 = in play)      */
extern volatile s32 GAMEP_cutstate;                              /* 0x25de98 = LSW1 0x547848 (0 = no cutscene)     */
extern s32 GAMEP_kill(u8 *chr, s32 mode);                        /* 0x1341b4 (chr, mode) +0x29b = mode = LSW1 0x25abb8 */
extern void GAMEP_show_special(u32 *h, u32 on);                  /* 0x15f78  = LSW1 0x114e50                       */
extern float GAMEP_sin16(u32 angle);                             /* 0xe250   sin(angle / 65536 turn)               */
extern char GAMEP_atan_fn[];                                     /* 0xe474   (f12 x, f13 z) -> s16 (0 = +z)        */
extern char GAMEP_text_fn[];                                     /* 0xc8350  HUD text (bh_call)                    */
extern float GAMEP_sockdist(u8 *socks, u8 *csock);               /* 0xe89bc  = LSW1 0x1fadb0                       */
extern char GAMEP_sock_ahead_fn[];                               /* 0xeabb8  (f12 d, a0 socks, a1 csock, a2 out) = LSW1 0x1f6498 */
extern char GAMEL1_ai_moveto[];                                  /* 0xda018  (game_syms_cmds.txt)                  */
extern s32 GAMEL1_stricmp(const char *a, const char *b);        /* 0x532c                                         */
extern char *GAMEL1_stristr(const char *s, const char *sub);    /* 0x5230 (LSW1 0x106930)                         */
extern u8 *volatile GAMEL1_pchar[2];                             /* 0x25c0fc P1 / P2 active chars = LSW1 0x35f4f0/f4 */
extern void GAMEL1_gizmo_close(const char *name, u8 *g);         /* 0x1884ac (CloseDoor)                           */
/* phase 2 (proof per line in game_syms_pod.txt) */
extern u32 GAMEP_studs_lose(u8 *chr, s32 mode);                  /* 0x1d37dc = LSW1 0x25d0c8 (2000 / 1000 studs)   */
extern s32 GAMEP_damage(u8 *att, u8 *vic, s32 n, u32 fl);        /* 0x137694 = LSW1 0x25bcc0                       */
extern s32 GAMEP_eff_find(u8 *tab, const char *name);            /* 0xe0cfc  = LSW1 0x200c60 (crate 0x132bec)      */
extern s32 GAMEP_eff_play(u8 *tab, s32 idx, const float *pos);   /* 0xe0fec  = LSW1 0x200cf0                       */
extern s32 GAMEP_emit_find(const char *name);                    /* 0xb5100  = LSW1 0x216af8                       */
extern s32 GAMEP_emit_start(s32 id, const float *pos, s32 mode); /* 0xb54e0  = LSW1 0x216c78                       */
extern u8 *GAMEP_trigger_find(u8 *ai, const char *name);         /* 0xd8658  = LSW1 0x2133e0                       */
extern u8 *GAMEP_spline_find(u8 *scene, const char *name);       /* 0x16890  = LSW1 0x1153d8                       */
extern void GAMEP_normal_angles(const float *n, u16 *a, u16 *b); /* 0x130400 = LSW1 0x256ff0                       */
extern void GAMEP_moveend_a(u8 *chr);                            /* 0xe06bc  = LSW1 0x200348                       */
extern void GAMEP_moveend_b(u8 *chr);                            /* 0x133d50 = LSW1 0x25b390                       */
extern char GAMEP_ground_fn[];                                   /* 0x13206c (f12 5.0, a0 0, a1 pos, a2 -1) = 0x19dd60 */
extern char GAMEP_ray_fn[];                                      /* 0x65714  (f12, a0 from, a1 dir, a2 0) = 0x19ce50 */
extern char GAMEP_draw_special_fn[];                             /* 0x15d0c  (handle, mtx) = LSW1 0x114d48         */
extern char GAMEP_mtx_scale_fn[], GAMEP_mtx_trans_fn[], GAMEP_mtx_rotx_fn[], GAMEP_mtx_roty_fn[]; /* 0xbf98 0xc2b0 0xc77c 0xc924 */
extern char GAMEP_proj_fn[];                                     /* 0xb5610  = LSW1 0x214280                       */
extern u32 GAMEP_proj_tmpl[50];                                  /* 0x242f88 = LSW1 0x3459c0 template (0xc8 bytes)  */
extern char GAMEP_blast_cb[];                                    /* 0x111f0c BlastHit = LSW1 0x23f2b0 slot           */
extern char GAMEP_bolt_fn[];                                     /* 0x1db210 = LSW1 0x23cda0                       */
extern u8 GAMEP_bolt_types[];                                    /* 0x256508 static bolt types, 0x8c each          */
extern char GAMEP_glow_fn[];                                     /* 0x13e41c = LSW1 0x25d450                       */
extern volatile s32 GAMEP_glow_kind;                             /* 0x25c5d8 = LSW1 0x367344                       */
extern char GAMEP_hudmodel_fn[];                                 /* 0x13d984 (f12 alpha, a0 record, a1 mtx)        */
extern volatile float GAMEP_hud_sx, GAMEP_hud_sy;                /* 0x25df6c / 0x25df70 = LSW1 0x557048 / 0x55704c */
extern char GAMEP_breakapart_fn[], GAMEP_shake_fn[], GAMEP_shake_cam[];   /* 0x136834 / 0x1068e8 / 0x36ed00 (pod_hit) */
extern char GAMEP_sfx_vol_fn[];                                  /* 0x9ca88  (f12 vol, a0 name, a1 pos) = 0x1db990 */
extern volatile float GAMEP_cam_mtx[16];                         /* 0x2dbda0 = LSW1 0x410b80 render camera matrix  */
extern volatile float GAMEP_planes[24];                          /* 0x3838b8 = LSW1 0x5477d0: 4 x (point, normal)  */
extern volatile float GAMEP_cam_sockd;                            /* 0x36ed2c camera sock distance = LSW1 DAT_0054765c */
extern u8 *volatile GAMEP_vthings;                               /* 0x25c080 gp-0x67e8 vehicle_things scene (HUD type 3) */
extern volatile s32 GAMEP_prev_level;                            /* 0x25debc gp-0x49ac level whose data stays loaded */
extern char GAMEP_scene_load_fn[];                               /* 0x31650  (u32 *pool, end, "x.gsc") -> scene    */
extern volatile u32 GAME_pool_cur, GAME_pool_end;                /* 0x25c0a4 / 0x25c0a8 level pool (bh_src syms)   */
extern volatile s32 GAMEA2_cur_level;                            /* 0x25c444 gp-0x6424 (game_syms_flow.txt)        */

void *memset(void *, int, unsigned);
#define NOINL __attribute__((noinline))   /* keep frames small: no $gp spill, no giant functions */

/* fallback when the build had no .fsp files (gen_pod_fsp.py warned): no splines -> CreatePod spawns nothing */
__attribute__((weak)) const l1pod_fsp l1pod_fsp_tab[1] = { { -1, 0, 0 } };
__attribute__((weak)) const int l1pod_fsp_n = 0;

/* ---------------------------------------------------------------- PSP character fields */
#define CF(c, o)   (*(volatile float *)((u8 *)(c) + (o)))
#define CS16(c, o) (*(volatile s16 *)((u8 *)(c) + (o)))
#define C_INUSE(c)  ((*(volatile u32 *)((u8 *)(c) + 0x20c) & 1) != 0)     /* LSW1 +0x204 & 1                       */
#define C_PLAYER(c) ((*(volatile u32 *)((u8 *)(c) + 0x20c) & 0x80) != 0)  /* LSW1 +0x200 bit 39 (0x102650 / 0x15e8dc) */
#define C_DEAD(c)   (*(volatile s8 *)((u8 *)(c) + 0x29b) != 0)            /* LSW1 +0x286                            */
#define C_SPEEDF(c) CF(c, 0xd08)                                          /* LSW1 ec8+0x704 player speed factor (0x15e8dc) */
#define C_SOCK(c)   ((u8 *)(c) + 0x640)                                   /* LSW1 +0x5e0 sock record (FinishedSpline/SockDistanceToOpponent) */
#define C_SOCKIX(c) (*(volatile s8 *)((u8 *)(c) + 0x641))                 /* LSW1 +0x5e1                            */
#define C_SOCKD(c)  CF(c, 0x66c)                                          /* LSW1 +0x60c: rec+0x2c = segment + fraction (0xe785c) */
#define C_SOCKPOS   0x648                                                 /* LSW1 +0x5e8: rec+8 sock point (0xe7a10 -> 0x2bf284 -> 0xe807c) */
#define C_SOCKYAW   0x666                                                 /* LSW1 +0x606: rec+0x26 yaw (0xe785c, sock table +0x38) */
#define C_SPLINE(c) (*(u8 *volatile *)((u8 *)(c) + 0x6ac))                /* LSW1 +0x67c (FinishedSpline 0x1b827c)  */
#define C_SPLFIN(c) (*(volatile s8 *)((u8 *)(c) + 0x6b3))                 /* LSW1 +0x683                            */
#define AREA_SOCKS(a) (*(u8 **)((u8 *)(a) + 0x260))                       /* LSW1 level+0x2dc                       */
#define AREA_SCENE(a) (*(u8 *volatile *)((u8 *)(a) + 0x144))             /* LSW1 *(level+0x1c0) scene (as lsw1_jedib.c) */

#define A_B 224
#define A_C 225
#define A_A 226
#define FADE_PLAY (-0.1f)

/* ---------------------------------------------------------------- math (LSW1 nu2 conventions) */
static inline float p_sqrt(float x) { float r; if (x <= 0.0f) return 0.0f; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }
static inline float p_sin(s32 a) { return GAMEP_sin16((u32)a & 0xffff); }
static inline float p_cos(s32 a) { return GAMEP_sin16((u32)(a + 0x4000) & 0xffff); }
static void rot_y(float *o, const float *v, s32 a)   /* LSW1 0x10a138 */
{ float c = p_cos(a), s = p_sin(a), x = v[0], z = v[2]; o[0] = x * c + z * s; o[1] = v[1]; o[2] = z * c - x * s; }
static void rot_x(float *o, const float *v, s32 a)   /* LSW1 0x10a0c8 */
{ float c = p_cos(a), s = p_sin(a), y = v[1], z = v[2]; o[0] = v[0]; o[1] = y * c - z * s; o[2] = y * s + z * c; }
static s16 p_atan(float x, float z)                   /* LSW1 0x10d048 = PSP 0xe474 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = x; a.f[1] = z;
    bh_call((void *)GAMEP_atan_fn, &a, &r);
    return (s16)r.v0;
}
static u32 g_seed = 0x2e04f8;                          /* LSW1 0x10ecc8 (own seed) */
static float p_randf(void)
{
    union { u32 u; float f; } v;
    g_seed = g_seed * 0x19660d + 0x3c6ef35f;
    v.u = (g_seed & 0x7fffff) | 0x3f800000;
    return v.f - 1.0f;
}
static float p_atof(const char *s)                     /* LSW1 0x207980 for plain numbers */
{
    float v = 0.0f, d = 0.0f; int neg = 0;
    while (*s == ' ' || *s == '"') s++;
    if (*s == '-') { neg = 1; s++; }
    for (; *s; s++) {
        if (*s == '.') { d = 1.0f; continue; }
        if (*s < '0' || *s > '9') break;
        if (d != 0.0f) { d *= 0.1f; v += (float)(*s - '0') * d; } else v = v * 10.0f + (float)(*s - '0');
    }
    return neg ? -v : v;
}
static float p_fmod1(float x) { return x - (float)(s32)x; }  /* LSW1 0x10dd70(x, 1.0) for x >= 0 */
static s32 ang_diff(u32 a, u32 b)                      /* LSW1 0x257208 = PSP 0x1306d4: b - a in -0x8000..0x8000 */
{
    s32 d = (s32)(b & 0xffff) - (s32)(a & 0xffff);
    if (0x8000 < d) d -= 0x10000; else if (d < -0x8000) d += 0x10000;
    return d;
}
static u16 ang_approach(float rate, u32 cur, u32 tgt)  /* LSW1 0x257240 = PSP 0x130710 */
{
    float k = rate * GAME_dt;
    if (1.0f < k) k = 1.0f;
    return (u16)(s32)((float)(cur & 0xffff) + (float)ang_diff(cur, tgt) * k);
}
static float p_ground(const float *pos)               /* LSW1 0x19dd60(0, 5.0, pos, -1) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 5.0f; a.i[0] = 0; a.i[1] = (u32)pos; a.i[2] = 0xffffffff;
    bh_call((void *)GAMEP_ground_fn, &a, &r);
    return r.f0;
}
static u32 p_call2(void *fn, u32 x, u32 y)             /* VFPU code: always through bh_call (aligned frame) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = x; a.i[1] = y;
    bh_call(fn, &a, &r);
    return r.v0;
}
static u32 g_rand16 = 0x2e3558;                        /* LSW1 0x10edb8 int generator (own state) */
static u32 p_rand16(void) { g_rand16 = g_rand16 * 0x19660d + 0x3c6ef35f; return g_rand16 >> 16; }

/* ---------------------------------------------------------------- race state (LSW1 race block + globals) */
typedef struct {
    float m[3][4];          /* +0x00..+0x2f orientation rows (row2 = forward)                          */
    float pos[4];           /* +0x30                                                                   */
    float vel[4];           /* +0x40                                                                   */
    float tgt[4];           /* +0x50 target point on the spline (w = roll)                             */
    float last[4];          /* +0x60 last frame step                                                   */
    s32 pitch, yaw;         /* +0x70 / +0x74 (2e1180; LSW1 keeps them relative, here absolute)          */
    s32 roll;               /* bank accumulated in LSW1's matrix (no PSP field: kept for the report)    */
    float speed;            /* +0x7c                                                                   */
    const l1pod_spline *sp; /* +0x80                                                                   */
    float t;                /* +0x84 spline parameter of the target                                    */
    s32 type;               /* +0x88 (short) char type                                                 */
    float t0;               /* +0x8c spline_start                                                      */
    u8 *chr;                /* +0x90                                                                   */
    s32 active;             /* +0x94                                                                   */
    float mine_t;           /* char +0x1068 (Sebulba's throw timer, LSW1 keeps it in the character)    */
} l1pod_slot;

typedef struct {
    float countdown, elapsed, remaining, laptime, maxlap, incr; s32 nattempts, attempts;   /* +0xb000..+0xb01c */
    l1pod_slot pod[16];                                                                     /* +0xa600 */
} l1pod_race;

s32 l1pod_lap = 1;                    /* DAT_0054a5e8 */
s32 l1pod_seg = 1;                    /* DAT_0057da84: race segment B1=1 C1=2 A1=3 B2=4 C2=5 A2=6 B3=7 C3=8 A3=9 */
static l1pod_race R;
static const l1pod_fsp *g_fsp;        /* splines of the current area (LSW1 loads them in 0x2d5248) */
static s32 g_area = -1;
static u8 *g_pace;                    /* DAT_0036cc40 pacemaker char */
static float g_pace_glow;             /* DAT_0057da88 */
static s8 g_pod_dmg[16];              /* LSW1 chr +0xf00 bit 53, per rival slot */
static s8 g_failed;                   /* DAT_0036cc50 out of time (death cut 0x1f instead of 0x1e) */
static float g_race_scale; float lsw1_pod_race_scale(void) { return g_race_scale; }           /* DAT_0055becc (0x2905b0: mean player speed factor; 0 in the countdown) */
static float g_area_time;             /* DAT_005478a0: own timer, equal to the engine's 0x36ecc0 (audit_pod_area_time.py) */
/* HUD fades (0x2e2298) */
static s32 g_hud_sec = -1;            /* DAT_0057e324 */
static float g_hud_lap, g_hud_time, g_hud_count;   /* DAT_0057e328 / e32c / e330 */
static u32 g_lap_rec[3][4];            /* LAP banner HUD records lap1..3 = LSW1 level+0x70c + 0xd2..0xd4 * 16 */
static u8 *g_lap_scene;                /* scene they were filled from (refilled after every area start) */
/* mushroom collapse (B) */
static s8 g_mush_set;                 /* DAT_0036ccc4 */
static s8 g_mush_st;                  /* DAT_0054a501 */
static float g_mush_crash = 65.0f, g_mush_coll = 85.0f, g_mush_avail = 15.0f, g_mush_max = 15.0f,
             g_mush_left = 15.0f, g_mush_inc = 1.0f;  /* DAT_0036ccc8 / cccc / ccd0 / ccd4 / ccd8 / ccdc (data defaults) */
static s32 g_mush_natt = 1, g_mush_att;               /* DAT_0057e338 / 57e334 */
static u32 g_mush_obj[3];             /* DAT_0054a860 "collapsing_mush" special handle */
/* per-level once flags (0x2504d8 memsets 0x54a4a0..+0x60) */
static s8 g_cut_tusken, g_cut_sebulba, g_cut_pending;
static const char *g_cut_pending_name;
static s8 g_hint_shown;               /* DAT_0054a500 in B: hint 0x27e shown */
static float g_sockspeed;             /* DAT_00547f50: current_speed of P1's sock (0x259248) */
static s32 g_t_seb = -2, g_t_gas, g_t_amp, g_t_amp2, g_t_ana, g_t_anag;   /* type ids (LSW1 0x28/0x29/0x83/0x84/0x22/0x78) */
/* C boosts */
static u32 g_boost[10][3];            /* DAT_0054a860, "boost01".."boost010" */
static s8 g_boost_st;                 /* DAT_0054a500 in C: 0 hidden, 1 show now, 2 shown */
/* death -> cut -> restart (0x25abb8 level-3 branch) */
static s8 g_death_st; static const char *g_death_cut;
/* laps (exit-door handler 0x250a88) */
static s8 g_from_a, g_counted, g_retargeted;

/* ---------------------------------------------------------------- splines (chris.c) */
/* LSW1 0x2d4fb8: Catmull-Rom over the points, ends extended 10 units along the end segments, w (roll) linear */
NOINL static void sp_point(const l1pod_spline *s, float t, float *out)
{
    const float *p0, *p1, *p2, *p3; float ga[4], gb[4], u, uu, uuu; s32 n = s->npt, i, k;
    t = t * (float)(n - 1); i = (s32)t; u = t - (float)i;
    if (i < 1) {
        float d[3], l;
        i = 0;
        for (k = 0; k < 3; k++) d[k] = s->pt[0][k] - s->pt[1][k];
        l = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]); l = l > 0.0f ? 10.0f / l : 0.0f;
        for (k = 0; k < 3; k++) ga[k] = s->pt[0][k] + d[k] * l;
        ga[3] = s->pt[0][3]; p0 = ga;
    } else {
        if (n - 1 < i) i = n;            /* LSW1 clamp (t > 1 only) */
        if (i > n - 1) i = n - 1;        /* (n would index past the points; u is 0 there) */
        p0 = s->pt[i - 1];
    }
    if (i >= n - 1) { i = n - 2; u = 1.0f; p0 = i >= 1 ? s->pt[i - 1] : p0; }   /* t == 1: same point, P[n-1] */
    p1 = s->pt[i]; p2 = s->pt[i + 1];
    if (i < n - 2) p3 = s->pt[i + 2];
    else {
        float d[3], l;
        for (k = 0; k < 3; k++) d[k] = s->pt[n - 1][k] - s->pt[n - 2][k];
        l = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]); l = l > 0.0f ? 10.0f / l : 0.0f;
        for (k = 0; k < 3; k++) gb[k] = s->pt[n - 1][k] + d[k] * l;
        gb[3] = s->pt[n - 1][3]; p3 = gb;
    }
    uu = u * u; uuu = uu * u;
    for (k = 0; k < 3; k++)
        out[k] = 0.5f * (2.0f * p1[k] + (p2[k] - p0[k]) * u + (2.0f * p0[k] - 5.0f * p1[k] + 4.0f * p2[k] - p3[k]) * uu
                         + (3.0f * (p1[k] - p2[k]) - p0[k] + p3[k]) * uuu);
    out[3] = p1[3] + u * (p2[3] - p1[3]);
}
/* LSW1 0x2d93c0: distance along -> parameter (per-point cumulative table, divides by the point count) */
NOINL static void sp_point_at(const l1pod_spline *s, float d, float *out)
{
    float t = d; s32 i;
    if (s->len <= d) t = 1.0f;
    else for (i = 0; i < s->npt; i++) if (d < s->cum[i]) {
        float a = i ? s->cum[i - 1] : 0.0f;
        t = ((float)i + (d - a) / (s->cum[i] - a)) / (float)s->npt; break;
    }
    sp_point(s, t, out);
}
static const l1pod_spline *sp_find(s32 id)
{
    s32 i;
    if (!g_fsp) return 0;
    for (i = 0; i < g_fsp->n; i++) if (g_fsp->sp[i].id == id) return &g_fsp->sp[i];
    return 0;
}

/* per-player pod state (LSW1 globals / ec8 fields), used by the player pod port below */
typedef struct {
    float stk_t, stk_s;     /* DAT_003690c8[i] / 003690d0[i] */
    u16 yaw;                /* +0x1042 */
    float boost_t;          /* ec8+0x770 */
    s8 boost_sfx;           /* ec8+0x7ac bit 0 */
    float catchup;          /* ec8+0x720 */
    float v_pre, v_post;    /* ec8+0x820 / +0x824 */
    float eng;              /* DAT_00369210 / 00369214 engine loop volume */
} l1pod_pl;
static l1pod_pl g_pl[2];

/* ---------------------------------------------------------------- mine state (LSW1 0x57dbd8..0x57e320, A only) */
typedef struct { s32 on; float pos[3]; float age, scale; s16 r1, r2; } l1pod_mine;   /* 0x1c, LSW1 0x57dbe4 */
static l1pod_mine g_mine[64];
static u32 g_mine_h[3];               /* LSW1 0x57dbd8 special "mine" */
static float g_mine_r;                /* DAT_0057e2e4 = 0x1152d0(mine): model +0x14 */
static u8 *g_nomine[10]; static s32 g_nnomine;   /* DAT_0057e2ec / 57e314 */
static s32 g_mine_pop = -1, g_mine_part = -1;   /* DAT_0057e316 "MINE_POP" effect, 57e318 "POD_MINE_PART" emitter */
static float g_mine_next, g_mine_t;   /* DAT_0057e2e8 / 57e31c */
static s32 g_mine_n;                  /* DAT_0057e320 */
static int mine_ok(void) { return g_mine_h[1] != 0 || g_mine_h[2] != 0; }   /* LSW1 0x114db0 */
NOINL static void mine_pop(const float *p)  /* LSW1 0x2e40a0 body: effect + emitter */
{
    if (g_mine_pop != -1) GAMEP_eff_play(*(u8 *volatile *)(GAME_cur_area + 0x13c), g_mine_pop, p);
    if (g_mine_part != -1) GAMEP_emit_start(g_mine_part, p, 1);
}
void l1pod_seb_pop_cb(u8 *proj) { mine_pop((const float *)(proj + 0x30)); }   /* projectile destroy callback */

/* LSW1 0x290418(speed, gravity, out, from, to, tvel): lead the target twice, then a ballistic launch velocity */
NOINL static void seb_solve(float spd, float g, float *out, const float *from, const float *to, const float *tv)
{
    float p[3], d[3], l, t; int it, k; s32 a;
    for (k = 0; k < 3; k++) p[k] = to[k];
    for (it = 0; it < 3; it++) {
        d[0] = p[0] - from[0]; d[1] = p[1]; d[2] = p[2] - from[2];             /* LSW1 subtracts (from.x, 0, from.z) */
        l = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        for (k = 0; k < 3; k++) p[k] = to[k] + tv[k] * (l / spd);
    }
    for (k = 0; k < 3; k++) d[k] = p[k] - from[k];
    t = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) / spd;
    a = p_atan(d[0], d[2]);
    out[1] = d[1] / (t + GAME_dt) - g * t * 0.5f;
    out[0] = p_sin(a) * spd; out[2] = p_cos(a) * spd;
}
/* Sebulba's throw (LSW1 0x2e1488 tail, A, type SebulbasPod, mine model present): every 1..3 s */
NOINL static void seb_throw(l1pod_slot *s)
{
    static u32 pj[50]; static float mtx[16] __attribute__((aligned(16))); static float vel[4];
    u8 *c = s->chr, *p1 = GAMEL1_pchar[0]; float from[3], tgt[3], tv[3], d2, q[3]; int k;
    s->mine_t -= GAME_dt;
    if (0.0f <= s->mine_t) return;
    from[0] = CF(c, 0x6c); from[1] = CF(c, 0x70) + 1.0f; from[2] = CF(c, 0x74);
    if (p1) {
        for (k = 0; k < 3; k++) q[k] = CF(p1, 0x90 + 4 * k) - CF(c, 0x90 + 4 * k);
        d2 = q[0] * q[0] + q[1] * q[1] + q[2] * q[2];
        vel[0] = vel[1] = vel[2] = 0.0f;                    /* LSW1 leaves it unset when closer than 6 */
        if (3.0f * 3.0f * 4.0f < d2) {
            float r = p_randf(), v[3];
            v[0] = 3.0f - 6.0f * r; v[1] = 0.0f; v[2] = 3.0f;
            rot_y(tgt, v, (u16)CS16(p1, C_SOCKYAW));
            for (k = 0; k < 3; k++) tgt[k] += CF(p1, 0x90 + 4 * k);
            v[0] = 0.0f; v[1] = 0.0f; v[2] = g_sockspeed;
            rot_y(tv, v, (u16)CS16(p1, C_SOCKYAW));
            seb_solve(20.0f, -10.0f, vel, from, tgt, tv);
            if (10.0f * 10.0f < d2) {
                float l;
                vel[1] = 0.0f; l = p_sqrt(vel[0] * vel[0] + vel[2] * vel[2]);
                if (0.0f < l) { vel[0] *= 10.0f / l; vel[2] *= 10.0f / l; }
                for (k = 0; k < 3; k++) { tgt[k] = from[k] + vel[k]; tv[k] = 0.0f; }
                seb_solve(20.0f, -10.0f, vel, from, tgt, tv);
            }
        }
        memset(mtx, 0, sizeof mtx);                         /* 0x10bf68: translation matrix at `from` */
        mtx[0] = mtx[5] = mtx[10] = mtx[15] = 1.0f; mtx[12] = from[0]; mtx[13] = from[1]; mtx[14] = from[2];
        for (k = 0; k < 50; k++) pj[k] = GAMEP_proj_tmpl[k];
        pj[0] = (u32)mtx; pj[2] = (u32)vel;
        { union { float f; u32 u; } r; r.f = g_mine_r; pj[5] = r.u; pj[6] = r.u; r.f = -10.0f; pj[7] = r.u;
          r.f = GAME_dt; pj[0x23] = r.u; r.f = 5.0f; pj[0x29] = r.u; }
        pj[9] = (u32)g_mine_h;                              /* PSP takes the special handle (ThrowDet) - LSW1 the model */
        pj[0xc] = 0x29a;                                    /* LSW1 [0xb] flags (ThrowDet: 0x8000292), same bits (audit) */
        pj[0x11] = (u32)GAMEP_blast_cb;                     /* LSW1 [0x10] 0x23f2b0 blast */
        pj[0x12] = (u32)l1pod_seb_pop_cb;                   /* LSW1 [0x11] 0x2e40a0 pop */
        p_call2((void *)GAMEP_proj_fn, (u32)pj, 0);
    }
    s->mine_t = (2.0f - 1.0f) + (1.0f + 1.0f) * p_randf();
}

/* ---------------------------------------------------------------- pods */
/* LSW1 0x2e1180(k, slot, dir, 0): turn the pod to face `dir` (it rotates its matrix by the yaw, then the pitch, of
 * dir seen in its own frame = facing dir; kept here as absolute yaw / pitch), then bank toward the target point's
 * roll w ((short)(int)w, 1/65536 turn): at most 24000 units/s, scaled by (2 - k) for 1 < k <= 2 and none for k > 2
 * (k = distance to the target / 5, 1.0 at creation). */
NOINL static void pod_orient(l1pod_slot *s, const float *dir, float k)
{
    float d[3], l, lim; s32 r;
    if (dir[0] == 0.0f && dir[1] == 0.0f && dir[2] == 0.0f) return;
    s->yaw = p_atan(dir[0], dir[2]);
    rot_y(d, dir, -s->yaw);
    s->pitch = p_atan(d[1], d[2]);
    l = p_sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    s->m[2][0] = dir[0] / l; s->m[2][1] = dir[1] / l; s->m[2][2] = dir[2] / l;
    r = (s16)((s32)(s16)(s32)s->tgt[3] - s->roll);
    lim = GAME_dt * 24000.0f;
    if (lim < (float)r) r = (s32)lim; else if ((float)r < -lim) r = (s32)-lim;
    if (2.0f < k) r = 0; else if (1.0f < k) r = (s32)((float)r * (2.0f - k));
    s->roll = (s16)(s->roll + r);
}
/* write the slot to the character (LSW1: matrix -> chr ec8+0x594, position -> chr +0x68). PSP: position copies and
 * yaw / pitch as the spawn 0x1b45e8 writes them, roll (the matrix bank) as the render Z angle +0x28c. */
NOINL static void pod_put(l1pod_slot *s)
{
    static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
    u8 *c = s->chr; int k;
    if (!c) return;
    for (k = 0; k < 4; k++) { CF(c, off[k]) = s->pos[0]; CF(c, off[k] + 4) = s->pos[1]; CF(c, off[k] + 8) = s->pos[2]; }
    CF(c, 0x78) = 0.0f; CF(c, 0x7c) = 0.0f; CF(c, 0x80) = 0.0f;        /* = LSW1 +0x74 velocity (audit) */
    CS16(c, 0x68) = (s16)s->yaw; CS16(c, 0x6a) = (s16)s->yaw; CS16(c, 0x28a) = (s16)s->yaw;
    CS16(c, 0x288) = (s16)-s->pitch;
    CS16(c, 0x28c) = (s16)s->roll;              /* bank: local Z rotation */
    *(volatile u8 *)(c + 0xf30) = 3;            /* render order roll, pitch, yaw (0x10533c case 3) = LSW1's pod matrix (+0x105a = 5);
                                                 * the default 2 is yaw, roll, pitch: banked about the world axes */
}

/* LSW1 0x2e1488 */
NOINL static void pod_update(l1pod_slot *s)
{
    float d[3], dist2, ahead, t, dist, sp; int k;
    u8 *c = s->chr;
    if (!s->sp) return;
    if (!c || !C_INUSE(c) || C_DEAD(c)) { memset(s, 0, sizeof *s); return; }
    if (R.countdown > 0.0f) goto put;
    for (k = 0; k < 3; k++) d[k] = s->tgt[k] - s->pos[k];
    dist2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
    ahead = d[0] * s->m[2][0] + d[1] * s->m[2][1] + d[2] * s->m[2][2];
    if (s->t < 1.0f) {
        while (!(1.0f <= dist2 && 0.0f <= ahead)) {
            s->t += 0.001f;
            if (1.0f < s->t) { s->t = 1.0f; break; }
            sp_point(s->sp, s->t, s->tgt);
            for (k = 0; k < 3; k++) d[k] = s->tgt[k] - s->pos[k];
            dist2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
            ahead = d[0] * s->m[2][0] + d[1] * s->m[2][1] + d[2] * s->m[2][2];
        }
    }
    t = s->t; dist = p_sqrt(dist2);
    if (1.0f <= t) {                                   /* spline done: coast */
        for (k = 0; k < 3; k++) { s->last[k] = s->vel[k] * GAME_dt; s->pos[k] += s->last[k]; }
        pod_orient(s, s->last, dist / 5.0f);
    } else if (dist != 0.0f) {
        float frac = 0.0f < R.laptime ? R.elapsed / R.laptime : 1.0f, v = s->speed;
        if (1.0f < frac) frac = 1.0f;
        if (g_area == A_B && l1pod_lap == 1) {
            v *= 1.0050251f;
            sp = 0.01f <= frac ? v * 1.5f - v * (frac - 0.01f) : v * frac * 100.0f;
        } else sp = v * 1.5f - v * frac;
        for (k = 0; k < 3; k++) {
            s->vel[k] = d[k] * (sp / dist);
            s->last[k] = s->vel[k] * GAME_dt; s->pos[k] += s->last[k];
        }
        pod_orient(s, s->last, dist / 5.0f);
    }
    if (g_area == A_A && s->type == g_t_seb && mine_ok()) seb_throw(s);   /* LSW1 type 0x28, 0x114db0(mine) */
put:
    pod_put(s);
}

/* ---------------------------------------------------------------- race tick (LSW1 0x2e1c70) */
NOINL static void race_tick(void)
{
    int i;
    if (0.0f < R.countdown) {
        float old = R.countdown;
        R.remaining = R.laptime;
        g_race_scale = 0.0f;
        for (i = 0; i < 2; i++) { u8 *p = GAMEL1_players[i]; if (p && C_PLAYER(p)) C_SPEEDF(p) = 0.0f; }
        if (GAMEP_fade == FADE_PLAY) R.countdown -= GAME_dt;
        if (R.countdown < 2.9f && 2.9f <= old) GAMEP_sfx("PodX_EngStartup1", 0);
        if (R.countdown < 1.5f && 1.5f <= old) GAMEP_sfx("PodX_EngStartup2", 0);
        if (R.countdown <= 0.0f) GAMEP_sfx("Pod_Race_Go", 0);
        else if ((s32)R.countdown != (s32)old) GAMEP_sfx("Pod_Race_Light", 0);
    } else {
        R.elapsed += GAME_dt;
        if (0.0f < R.laptime && (R.remaining = R.laptime - R.elapsed) < 0.0f) {
            R.remaining = 0.0f;
            for (i = 0; i < 2; i++) { u8 *p = GAMEL1_players[i]; if (p && C_PLAYER(p)) GAMEP_studs_lose(p, 1); }  /* 0x25d0c8(P, 1) */
            g_failed = 1;
            if (GAMEL1_pchar[0] && !C_DEAD(GAMEL1_pchar[0])) GAMEP_kill(GAMEL1_pchar[0], 3);   /* 0x25ccc8(P1,3,1,0) */
            R.attempts++;
            if (R.laptime < R.maxlap && R.nattempts != 0 && R.attempts % R.nattempts == 0) {
                R.laptime += R.incr;
                if (R.maxlap < R.laptime) R.laptime = R.maxlap;
            }
        }
        /* g_race_scale (0x2905b0, run by the engine every frame): mean speed factor of the players */
        {
            float sum = 0.0f; int n = 0;
            for (i = 0; i < 2; i++) { u8 *p = GAMEL1_players[i]; if (p && C_PLAYER(p)) { sum += C_SPEEDF(p); n++; } }
            g_race_scale = n > 1 ? sum * (1.0f / (float)n) : sum;
        }
    }
    for (i = 0; i < 16; i++) if (R.pod[i].active) pod_update(&R.pod[i]);
}

/* ---------------------------------------------------------------- pacemaker glow (LSW1 0x2e2510) */
#define L1POD_ARROW_KIND 0x59          /* PSP HUD kind of "arrow": {type 3, "arrow"} = entry 0x59 of the {type, name} list 0x24acd8
                                         (heart 0x1ed) = LSW1 0xd1. Type 3 = vehicle_things scene 0x25c080, which l1pod_level_hook
                                         fills with LSW1's stuff\lsw1_vehicle_things for the podrace level */
NOINL static void pace_tick(void)
{
    if (!g_pace) return;
    if (GAMEP_fade == FADE_PLAY /* && LSW1 0x345d84 == 0 */) {
        g_pace_glow += GAME_dt + GAME_dt;
        if (1.0f < g_pace_glow) g_pace_glow = 1.0f;
        if (p_fmod1(g_area_time / 0.2f) * 0.2f < 0.1f) {   /* 0x10dd70(time, 0.2) < 0.1 */
            bh_args a = BH_ARGS0; bh_ret r;
            GAMEP_glow_kind = L1POD_ARROW_KIND;
            a.f[0] = 0.08f; a.f[1] = 0.0f; a.f[2] = 0.0f;  /* DAT_0036ccbc, 0, 0 */
            a.i[0] = 0; a.i[1] = (u32)(g_pace + 0x1a0);     /* LSW1 pace +0x19c (audit) */
            a.i[2] = 0; a.i[3] = 0xff; a.i[4] = 0x3f; a.i[5] = 0x3f; a.i[6] = 0x8083;
            bh_call((void *)GAMEP_glow_fn, &a, &r);
            if (r.v0) *(u8 *)(r.v0 + 0x92) = (u8)(s32)(GAMEP_sin16((u32)(s32)(g_pace_glow * 16384.0f) & 0xfffe) * 128.0f);
        }
    } else g_pace_glow = 0.0f;
}

/* ---------------------------------------------------------------- cuts */
static const char *const cut_name[] = {   /* LSW1 cut table 0x36a0a0 (0x40 per entry, name +0x30) */
    "ep1_podrace_avalanche",   /* 0x16 */ "ep1_podrace_mushroom0", /* 0x17 */ "ep1_podrace_mushroom1", /* 0x18 */
    "ep1_podrace_mushroom2",   /* 0x19 */ "ep1_podrace_tuskenraiders", /* 0x1a */ "ep1_podrace_sebulba", /* 0x1b */
    "ep1_podrace_outro1", /* 0x1c */ "ep1_podrace_outro2", /* 0x1d */ "ep1_podrace_podexplode", /* 0x1e */
    "ep1_podrace_outoftime" /* 0x1f */ };
#define CUT(i) (cut_name[(i) - 0x16])
static int cut_play(u8 *area, const char *name)       /* LSW1 0x2ae670 / 0x2adf00: 0 if the area lacks the cut */
{
    if (!area || !GAMEL1_cut_find(area, name)) return 0;
    GAMEL1_play_cut(0, area, name);
    return 1;
}

/* ---------------------------------------------------------------- B: mushroom collapse (LSW1 0x2e2ab0) */
NOINL static void mush_tick(u8 *area)
{
    float sd;
    if (l1pod_lap != 2 || R.elapsed <= 1.0f || !g_mush_set) return;
    sd = GAMEP_cam_sockd;                                            /* DAT_0054765c = the camera's sock distance (audit: PSP f32 0x36ed2c) */
    switch (g_mush_st) {
    case 0:
        if (g_mush_crash < sd) { cut_play(area, CUT(0x17)); g_mush_st = 1; }
        break;
    case 1:
        if (L1_CUT_FINISHED(GAMEL1_cut_find(area, CUT(0x17)))) {
            cut_play(area, CUT(0x18)); g_mush_left = g_mush_avail; g_mush_st = 2;
        }
        break;
    case 2:
        g_mush_left -= GAME_dt;
        if (0.0f <= g_mush_left) { if (g_mush_coll < sd) g_mush_st = 3; break; }
        cut_play(area, CUT(0x19));
        g_mush_att++;
        if (0 < g_mush_natt && g_mush_att % g_mush_natt == 0) {
            g_mush_avail += g_mush_inc;
            if (g_mush_max < g_mush_avail) g_mush_avail = g_mush_max;
        }
        g_mush_st = 4;
        break;
    case 3:
        /* LSW1: wait until the collapsing_mush special is off screen (0x115348 frustum test) -> 4. Nothing reads
         * state 3 vs 4 in the podrace; the frustum test is not ported. */
        break;
    }
}

/* LSW1 restarts the area when the death cut is over. The PSP sets the finished bit (inst +0x88 & 0x1000) only for a
 * cut held at its end (inst +0x8c & 0x40, 0x48d0c); ep1_podrace_outoftime (50 frames, no audio) instead stays at its
 * last frame with the play bit set, so: over = finished bit, or time >= frames - 1 (the end test of 0x48d0c:
 * *(float *)(*(inst + 0x58) + 8) - 1.0), once the cut has run 0.5 s (a stale time from an earlier play is not read). */
static float g_death_t;
static int death_cut_over(u8 *rec)
{
    u8 *in = rec ? *(u8 *volatile *)(rec + 4) : 0, *hd;
    if (!in) return 1;
    if (g_death_t < 0.5f) return 0;
    if (*(volatile u32 *)(in + 0x88) & 0x1000) return 1;
    hd = *(u8 *volatile *)(in + 0x58);
    return hd && *(volatile float *)(hd + 8) - 1.0f <= *(volatile float *)(in + 0x90);
}
/* LSW1 0x2adf00 (asm 0x2adf94-0x2ae080): the cut start gives cuts 0x1e / 0x1f (podexplode / outoftime) a fixed origin per
 * podrace area, "set rotation Y(yaw), translation += pos", through 0x1773e8 (inst+0x84 |= 0x80, matrix at inst+0x18,
 * centre recomputed by 0x1778c0): area 0x1d (A) (350, 0.25, -15) yaw 0, 0x1b (B) (138, 0.15, 178) yaw 90 deg, any other
 * (C) (140, -7.2, 52) yaw 90 deg (ELF 0x36a048..0x36a074). The cuts are authored at the scene origin, where the
 * podrace scenes have no track: without the origin the PSP showed Anakin over an empty world. The PSP cut instance
 * has the same origin (inst+0x88 & 0x80, inst+0x18, centre helper 0x4b1c0 = LSW1 0x1778c0; camera 0x46870, objects
 * 0x45cd0 / 0x48afc / 0x49890, characters 0x49b68) but no setter: its cut start 0x19e498 lacks the block. */
extern void GAMEP_cut_centre(u8 *inst, float *m);                /* 0x4b1c0 = LSW1 0x1778c0 */
/* shared with lsw1_vehicle.c (cut 0x3a) : c / s = cos / sin of the yaw */
void l1_cut_origin(u8 *area, const char *name, float x, float y, float z, float c, float s)
{
    u8 *rec = area ? GAMEL1_cut_find(area, name) : 0, *in = rec ? *(u8 *volatile *)(rec + 4) : 0;
    volatile float *m;
    int i;
    if (!in) return;
    m = (volatile float *)(in + 0x18);
    for (i = 0; i < 16; i++) m[i] = 0.0f;
    m[0] = c; m[2] = -s; m[5] = 1.0f; m[8] = s; m[10] = c; m[15] = 1.0f;     /* LSW1 0x10c0b0: rotation Y */
    m[12] = x; m[13] = y; m[14] = z;                                        /* LSW1 0x10c1c0 */
    *(volatile u32 *)(in + 0x88) |= 0x80;
    GAMEP_cut_centre(in, (float *)(in + 0x18));
}
static void death_cut_origin(u8 *area)
{
    if (g_area == A_A) l1_cut_origin(area, g_death_cut, 350.0f, 0.25f, -15.0f, 1.0f, 0.0f);
    else if (g_area == A_B) l1_cut_origin(area, g_death_cut, 138.0f, 0.15f, 178.0f, 0.0f, 1.0f);
    else l1_cut_origin(area, g_death_cut, 140.0f, -7.2f, 52.0f, 0.0f, 1.0f);
}
/* ---------------------------------------------------------------- deaths (LSW1 0x25abb8, level 3 + vehicle flag) */
NOINL static void death_tick(u8 *area)
{
    int i;
    if (g_death_st == 0) {
        for (i = 0; i < 2; i++) {
            u8 *p = GAMEL1_players[i];
            if (p && C_PLAYER(p) && C_DEAD(p)) {
                g_death_cut = g_failed ? CUT(0x1f) : CUT(0x1e);
                death_cut_origin(area);
                GAMEP_reset_bits |= 0xe7;               /* 0x25abb8: 0x3606ac |= 0x67, at the death: the cut record itself
                                                         * restarts the area when it ends (flag 0x4000, 0x2ad198). Bit 1 restarts
                                                         * the level script = the rival pods again */
                g_death_st = cut_play(area, g_death_cut) ? 1 : 2; g_death_t = 0.0f;
                break;
            }
        }
    }
    if (g_death_st == 1) { g_death_t += GAME_dt; death_cut_origin(area); }   /* again while it plays: the instance may only exist once queued */
    if (g_death_st == 1 && death_cut_over(GAMEL1_cut_find(area, g_death_cut))) g_death_st = 2;
    if (g_death_st == 2) { g_death_st = 3; GAMEP_reset_req = 1; GAMEP_restart(GAMEP_restart_area); }
    /* (no cut: 0x25abb8 restarts at once). The restart runs _init but not _start, in both engines */
}

static void fmt_int(char *b, s32 v);
/* ---------------------------------------------------------------- mines (A), LSW1 0x2e09b8 / 0x2e1010 / 0x2e0ae0 /
 * 0x2e0d40 / 0x2e3bc0. 64 records of 0x1c: on, pos[3], age, scale, rot1, rot2. */
#define L1POD_FLT_MAX 3.4028235e38f          /* DAT_003d2438 / 003d24bc */
NOINL static int box_hit(float r, const u8 *b, const float *p)   /* LSW1 0x2bd500 (PSP trigger box, same layout) */
{
    float v[3], o[3];
    if (!b || !p) return 0;
    v[0] = p[0] - *(const float *)(b + 0x10); v[1] = p[1] - *(const float *)(b + 0x14); v[2] = p[2] - *(const float *)(b + 0x18);
    rot_y(o, v, -(s32)*(const s16 *)(b + 0x28));
    if (o[0] + r < -*(const float *)(b + 0x1c) || o[1] + r < -0.1f || o[2] + r < -*(const float *)(b + 0x24)) return 0;
    if (*(const float *)(b + 0x1c) < o[0] - r || *(const float *)(b + 0x20) < o[1] - r) return 0;
    return o[2] - r <= *(const float *)(b + 0x24);
}
NOINL static void mines_clear(void)                 /* LSW1 0x2e2678 mine part */
{
    memset(g_mine, 0, sizeof g_mine);
    g_mine_t = 0.0f; g_mine_next = L1POD_FLT_MAX; g_mine_n = 0;
}
NOINL static void mines_init(u8 *area)              /* LSW1 0x2e09b8 */
{
    char nm[16]; s32 i;
    memset(g_mine_h, 0, sizeof g_mine_h); g_nnomine = 0; g_mine_r = 0.0f; g_mine_pop = g_mine_part = -1;
    mines_clear();
    GAMEL1_special_obj(GAMEP_vthings, g_mine_h, "mine", 1);   /* LSW1 *(level+0x1c8) = the vehicle_things scene (audit: PSP global 0x25c080, not area+0x14c) */
    if (!mine_ok()) return;
    if (g_mine_h[1]) {                         /* 0x1152d0: model = *(scene+0x14)[*(*(h1+0x40)+0x40)], radius: LSW1 model +0x14 = PSP +0x40 (0x16368) */
        u8 *m = *(u8 **)(*(u8 **)(g_mine_h[0] + 0x14) + *(s16 *)(*(u8 **)(g_mine_h[1] + 0x40) + 0x40) * 4);
        if (m) g_mine_r = *(float *)(m + 0x40);
    } else g_mine_r = *(float *)(g_mine_h[2] + 0xac);     /* PSP-format scene: the object's own sphere (0x16368) */
    for (i = 0; i < 10; i++) {                 /* "nomine_%d" boxes */
        char *q = nm; const char *b = "nomine_"; while (*b) *q++ = *b++; *q++ = (char)('0' + i); *q = 0;
        g_nomine[g_nnomine++] = GAMEP_trigger_find(*(u8 **)(area + 0x26c), nm);
    }
    g_mine_pop = GAMEP_eff_find(*(u8 **)(area + 0x13c), "MINE_POP");
    g_mine_part = GAMEP_emit_find("POD_MINE_PART");
}
NOINL static int mine_add(const float *at)          /* LSW1 0x2e0ae0 */
{
    float p[3], d[3], l, from[3]; u8 *p1 = GAMEL1_pchar[0]; s32 i;
    p[0] = at[0]; p[2] = at[2];
    p[1] = p_ground(at); if (p[1] == 2e6f) p[1] = at[1];
    p[1] += 0.5f * g_mine_r;
    for (i = 0; i < g_nnomine; i++) if (box_hit(g_mine_r * 1.0f, g_nomine[i], p)) return 0;
    if (!p1) return 0;
    for (i = 0; i < 3; i++) d[i] = p[i] - CF(p1, 0x90 + 4 * i);
    l = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (0.0f < l) {                           /* 0x1fae80(0, l + r, P1 + 100 up, unit dir, 0): 1-unit ray, as LSW1 */
        bh_args a = BH_ARGS0; bh_ret r;
        for (i = 0; i < 3; i++) d[i] *= 1.0f / l;
        from[0] = CF(p1, 0x90); from[1] = CF(p1, 0x94) + 100.0f; from[2] = CF(p1, 0x98);
        a.f[0] = 0.0f; a.i[0] = (u32)from; a.i[1] = (u32)d; a.i[2] = 0;
        bh_call((void *)GAMEP_ray_fn, &a, &r);
        if (r.v0 & 0xff) return 0;
    }
    for (i = 0; i < 64; i++) if (!g_mine[i].on) {
        l1pod_mine *m = &g_mine[i];
        m->on = 1; m->pos[0] = p[0]; m->pos[1] = p[1]; m->pos[2] = p[2]; m->scale = 0.0f; m->age = 0.0f;
        m->r1 = (s16)(p_rand16() % 0x2000); m->r2 = (s16)p_rand16();
        g_mine_n++;
        return 1;
    }
    return 0;
}
NOINL static void mines_spawn_tick(void)            /* LSW1 0x2e1010 */
{
    static const float gap[4] = { 0.0f, 1.5f, 0.75f, 1.5f };
    u8 *p1 = GAMEL1_pchar[0]; float sd, v[3], o[3];
    if (!mine_ok() || l1pod_lap >= 4 || GAMEP_cutstate != 0) return;
    g_mine_t += GAME_dt;
    if (g_mine_t <= 1.0f || !p1) return;
    sd = GAMEP_cam_sockd;                      /* DAT_0054765c */
    if (g_mine_next == L1POD_FLT_MAX) g_mine_next = sd;
    if (100.0f <= sd || sd < g_mine_next) return;
    v[0] = (30.0f + 30.0f) * (0.5f - p_randf()); v[1] = 0.0f; v[2] = 100.0f;
    rot_y(o, v, (u16)CS16(p1, C_SOCKYAW));
    o[0] += CF(p1, 0x90); o[1] += CF(p1, 0x94); o[2] += CF(p1, 0x98);
    if (mine_add(o)) g_mine_next = sd + gap[l1pod_lap & 3];
}
static void pod_wallhit(u8 *c);
NOINL static void pod_slow(u8 *c)                   /* LSW1 0x2909d0(c, 0, 1); 0x25cc20 is rumble (PSP stub 0x4f1bc) */
{
    C_SPEEDF(c) *= 0.5f;
    if (C_SPEEDF(c) < 0.333f) C_SPEEDF(c) = 0.333f;
}
NOINL static void pod_hit(u8 *c)                    /* LSW1 0x2909d0(c, 1, 1): 0x25bcc0(0, c, 1) with the pod's own lethal path */
{
    pod_wallhit(c);
    pod_slow(c);
}
/* Pod against pod (LSW1 0x25a368, the contact response 0x25a560 picks for level type 3): on first touch a human-driven
 * pod drops to half speed (not below 0.333); a pod created "damaged" also costs it a hit and blows up. While they stay
 * in touch LSW1 only rumbles (no rumble on PSP), and nothing pushes the pods apart. The PSP twin of 0x25a560 is 0x139ecc:
 * same pair test (0xe0918 = 0x1fc360) and same touch masks (own +0x1f8 64 bit = LSW1 +0x1f0, touched +0x200 = +0x1f8,
 * cleared by the pair test once apart), but its response 0x133240 shoves the two bodies. */
volatile u32 l1pod_touches;                         /* test */
NOINL static void pod_touch(u8 *p, u8 *o)
{
    int i;
    if (!C_PLAYER(p)) return;
    l1pod_touches++;
    for (i = 0; i < 16; i++) if (R.pod[i].active && R.pod[i].chr == o && g_pod_dmg[i]) {
        bh_args a = BH_ARGS0; bh_ret r;
        pod_hit(p);
        a.i[0] = (u32)o; a.i[1] = 2; bh_call((void *)GAMEP_kill, &a, &r);      /* 0x25abb8(o, 2) */
        return;
    }
    pod_slow(p);
}
static void pod_contact(u8 *a, u8 *b)
{
    volatile u32 *m = (volatile u32 *)(a + 0x1f8), *n = (volatile u32 *)(b + 0x1f8);      /* [0..1] own, [2..3] touched */
    u32 held = (m[2] & n[0]) | (m[3] & n[1]) | (n[2] & m[0]) | (n[3] & m[1]);
    m[2] |= n[0]; m[3] |= n[1]; n[2] |= m[0]; n[3] |= m[1];
    if (held) return;
    pod_touch(a, b); pod_touch(b, a);
}
/* wrap 0x13a588 (0x139ecc: jal 0xe0918(n, chars, min, max, t0 = response)) */
static int in_race(void);
void l1pod_contact_pre(u32 *regs) { if (in_race()) regs[8] = (u32)pod_contact; }
NOINL static void mines_update(void)                /* LSW1 0x2e0d40 */
{
    u8 *list[64], *pool = *(u8 **)(GAME_cur_area + 0x264); s32 n = 0, i, j;
    if (pool && *(s32 *)pool) {
        u8 *c = *(u8 **)(pool + 4);
        for (i = 0; i < 64; i++, c += *(s32 *)pool)
            if ((*(volatile u32 *)(c + 0x20c) & 0x1001) == 0x1001 && c != g_pace) list[n++] = c;   /* LSW1 bits 32+44 */
    }
    for (i = 0; i < 64; i++) {
        l1pod_mine *m = &g_mine[i]; float r;
        if (!m->on) continue;
        if ((m->pos[0] - GAMEP_cam_mtx[12]) * GAMEP_cam_mtx[8] + (m->pos[1] - GAMEP_cam_mtx[13]) * GAMEP_cam_mtx[9]
            + (m->pos[2] - GAMEP_cam_mtx[14]) * GAMEP_cam_mtx[10] < 0.0f) { memset(m, 0, sizeof *m); g_mine_n--; continue; }
        m->age += GAME_dt;
        m->scale = 1.0f * m->age / 1.0f; if (1.0f < m->scale) m->scale = 1.0f;
        r = g_mine_r * m->scale;
        for (j = 0; j < n; j++) {
            u8 *c = list[j]; float dx, dz, rr;
            if (!c) continue;
            dx = CF(c, 0x90) - m->pos[0]; dz = CF(c, 0x98) - m->pos[2]; rr = r + CF(c, 0x1ec);   /* LSW1 +0x1e8 radius */
            if (rr * rr <= dx * dx + dz * dz) continue;
            if (*(volatile s8 *)(c + 0x290) == -1) { GAMEP_kill(c, 3); list[j] = 0; continue; }   /* 0x25ccc8(c,3,1,0) */
            mine_pop(m->pos);
            pod_hit(c);
            memset(m, 0, sizeof *m); g_mine_n--;
            if (C_DEAD(c)) list[j] = 0;
            break;                                  /* the mine is gone */
        }
    }
}
static float g_mtx[16] __attribute__((aligned(16)));
NOINL static void mines_draw(void)                  /* LSW1 0x2e3bc0 (f24 hook) */
{
    s32 i;
    if (!mine_ok()) return;
    for (i = 0; i < 64; i++) {
        l1pod_mine *m = &g_mine[i]; float sc[3];
        if (!m->on) continue;
        sc[0] = sc[1] = sc[2] = m->scale;
        p_call2((void *)GAMEP_mtx_scale_fn, (u32)g_mtx, (u32)sc);
        p_call2((void *)GAMEP_mtx_trans_fn, (u32)g_mtx, (u32)m->pos);
        p_call2((void *)GAMEP_mtx_rotx_fn, (u32)g_mtx, (u32)(s32)m->r1);
        p_call2((void *)GAMEP_mtx_roty_fn, (u32)g_mtx, (u32)(u16)m->r2);
        p_call2((void *)GAMEP_draw_special_fn, (u32)g_mine_h, (u32)g_mtx);
    }
}

/* ---------------------------------------------------------------- Tusken snipers (C), LSW1 0x2e04f8 / 0x2e0678 */
typedef struct { float gun[3], ctr[3], t, aim; } l1pod_snp;   /* LSW1 0x57da90, 0x20 each */
static l1pod_snp g_snp[10]; static s32 g_nsnp; static s8 g_snp_p2;   /* DAT_0057dbd0, DAT_0036cc64 */
NOINL static void snipers_init(u8 *area)
{
    char nm[12]; s16 *sp; s32 k = 0;
    g_nsnp = 0;
    if (l1pod_lap == 0) return;
    { char *q = nm; const char *b = "Sniper"; while (*b) *q++ = *b++; fmt_int(q, l1pod_lap); }   /* "Sniper%d", lap */
    sp = (s16 *)GAMEP_spline_find(AREA_SCENE(area), nm);
    if (!sp) return;
    while (k < sp[0] && g_nsnp < 10) {
        float *a = (float *)(*(u8 **)(sp + 4) + k * sp[1]), *b = (float *)(*(u8 **)(sp + 4) + (k + 1) * sp[1]);
        l1pod_snp *s = &g_snp[g_nsnp++];
        s->gun[0] = a[0]; s->gun[1] = a[1]; s->gun[2] = a[2]; s->ctr[0] = b[0]; s->ctr[1] = b[1]; s->ctr[2] = b[2];
        k += 2;
        s->t = 0.25f * 0.5f + p_randf() * 0.25f; s->aim = 0.0f;
    }
}
NOINL static void sniper_fire(l1pod_snp *s, const float *pt)   /* aim matrix + 0x23cda0(50, 3.0, 0, 0, 0, gun, mtx, 6, 0) */
{
    static float m[16] __attribute__((aligned(16)));
    float d[3], dist; s32 yaw, pit, k; u8 *ty = GAMEP_bolt_types;   /* type 0 entry */
    u32 sv[10], sv7; bh_args a = BH_ARGS0; bh_ret r;
    for (k = 0; k < 3; k++) d[k] = pt[k] - s->gun[k];
    dist = p_sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    yaw = p_atan(d[0], d[2]); pit = p_atan(-d[1], dist);
    memset(m, 0, sizeof m);                    /* 0x10c028(m, pitch) then 0x10c6d8(m, yaw) */
    m[0] = 1.0f; m[5] = p_cos(pit); m[6] = p_sin(pit); m[9] = -p_sin(pit); m[10] = p_cos(pit); m[15] = 1.0f;
    for (k = 0; k < 3; k++) {
        float x = m[4 * k], z = m[4 * k + 2], c = p_cos(yaw), sn = p_sin(yaw);
        m[4 * k] = x * c + z * sn; m[4 * k + 2] = z * c - x * sn;
    }
    /* LSW1 passes speed 50 / 3.0 and sound type 6 "PodX_TuskenBlast"; the PSP reads both from its type table, so
     * type 0 is lent for the call: +0x10 speed, +0x14 = LSW1's 3.0 and +0x1c radius scale 1.0 (audit: PSP +0x20 is the
     * radius scale, which made the bolts 0.375 instead of 1.0), +0x3c sound name */
    for (k = 0; k < 10; k++) sv[k] = ((u32 *)ty)[k == 0 ? 4 : k == 1 ? 5 : 0xf + (k - 2)];
    sv7 = ((u32 *)ty)[7];
    *(float *)(ty + 0x10) = 50.0f; *(float *)(ty + 0x14) = 3.0f; *(float *)(ty + 0x1c) = 1.0f;
    { const char *n = "PodX_TuskenBlast"; char *q = (char *)(ty + 0x3c); while (*n) *q++ = *n++; *q = 0; }
    a.i[0] = 0; a.i[1] = (u32)s->gun; a.i[2] = (u32)m; a.i[3] = 0; a.i[4] = 0;
    bh_call((void *)GAMEP_bolt_fn, &a, &r);
    for (k = 0; k < 10; k++) ((u32 *)ty)[k == 0 ? 4 : k == 1 ? 5 : 0xf + (k - 2)] = sv[k];
    ((u32 *)ty)[7] = sv7;
}
NOINL static void snipers_tick(void)
{
    s32 i, k;
    for (i = 0; i < g_nsnp; i++) {
        l1pod_snp *s = &g_snp[i]; int near = 0; float pt[3];
        for (k = 0; k < 2; k++) {
            u8 *p = GAMEL1_players[k]; float dx, dz, d2;
            if (!p || (*(volatile u32 *)(p + 0x20c) & 0x1001) != 0x1001) continue;
            dx = CF(p, 0x90) - s->ctr[0]; dz = CF(p, 0x98) - s->ctr[2]; d2 = dx * dx + dz * dz;
            if (d2 < 90.0f * 90.0f) { near = 1; if (d2 < 2.5f * 2.5f) s->aim = 2.0f; }
        }
        s->t += GAME_dt;
        if (!near || s->t < 0.25f) continue;
        s->t = 0.0f;
        if (0.0f < s->aim) {
            u8 *tg; float v[3];
            g_snp_p2 = GAMEL1_pchar[1] ? !g_snp_p2 : 0;
            tg = g_snp_p2 ? GAMEL1_pchar[1] : GAMEL1_pchar[0];
            if (!tg) continue;
            for (k = 0; k < 3; k++) pt[k] = CF(tg, 0x90 + 4 * k);          /* 0x240ad0(50, gun, pos, vel, out) */
            for (k = 0; k < 3; k++) {
                float l; s32 q;
                for (q = 0; q < 3; q++) v[q] = pt[q] - s->gun[q];
                l = p_sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
                for (q = 0; q < 3; q++) pt[q] = CF(tg, 0x90 + 4 * q) + CF(tg, 0x78 + 4 * q) * (l / 50.0f);
            }
            s->aim -= GAME_dt; if (s->aim < 0.0f) s->aim = 0.0f;
        } else {
            float v[3];
            v[0] = 0.0f; v[1] = 0.0f; v[2] = 2.5f * p_randf();
            rot_y(pt, v, (s32)p_rand16());
            for (k = 0; k < 3; k++) pt[k] += s->ctr[k];
        }
        sniper_fire(s, pt);
    }
}

/* ---------------------------------------------------------------- area hooks */
NOINL static void race_reset(u8 *area)      /* LSW1 +0x10 common part: memset(block, 0, 0xb020), load splines, 0x2993a8 */
{
    s32 id = *(volatile s32 *)(area + 0x11c), i;
    memset(&R, 0, sizeof R);
    g_fsp = 0;
    for (i = 0; i < l1pod_fsp_n; i++) if (l1pod_fsp_tab[i].area == id) g_fsp = &l1pod_fsp_tab[i];
    /* 0x2993a8 sets eight words 0x369788..0x3697a4 to -1 (not referenced by the podrace code; not ported) */
}

void l1pod_start(u8 *area)
{
    s32 id = *(volatile s32 *)(area + 0x11c), i;
    g_lap_scene = (u8 *)1;                                  /* LAP records: look them up again (lap_models) */
    g_area = id;
    if (id == A_B) { if (!g_from_a) {                      /* level start (0x2504d8): lap 1, segment 1, once-flags */
            l1pod_lap = 1; l1pod_seg = 1; g_cut_tusken = g_cut_sebulba = 0; } g_from_a = 0; }
    if (id == A_A) { g_counted = 0; g_retargeted = 0; }
    race_reset(area);
    if (g_t_seb == -2) {                                    /* LSW1 ids 0x28 / 0x29 / 0x83 / 0x84 / 0x22 / 0x78 */
        g_t_seb = (s32)l1_type_id("SebulbasPod"); g_t_gas = (s32)l1_type_id("GasganosPod");
        g_t_amp = (s32)l1_type_id("AnotherMiscPod"); g_t_amp2 = (s32)l1_type_id("AnotherMiscPod2");
        g_t_ana = (s32)l1_type_id("AnakinsPod"); g_t_anag = (s32)l1_type_id("AnakinsPod_Green");
    }
    mines_init(area);                                       /* 0x2e09b8 (all three areas) */
    if (id == A_B) {                                        /* 0x2e3c98 */
        g_mush_natt = 1; g_mush_set = 0; g_mush_att = 0;
        if (l1pod_lap < 2) R.countdown = 3.0f;
    } else if (id == A_C) {                                 /* 0x2e2d40: boost01..boost010 */
        static const char *const bn[10] = { "boost01", "boost02", "boost03", "boost04", "boost05", "boost06",
                                            "boost07", "boost08", "boost09", "boost010" };
        memset(g_boost, 0, sizeof g_boost);
        g_boost_st = 0;
        for (i = 0; i < 10; i++) GAMEL1_special_obj(AREA_SCENE(area), g_boost[i], bn[i], 1);
        if (!GAME_freeplay && !g_cut_tusken) { for (i = 0; i < 10; i++) if (g_boost[i][1] | g_boost[i][2]) GAMEP_show_special(g_boost[i], 0); }
        else { for (i = 0; i < 10; i++) if (g_boost[i][1] | g_boost[i][2]) GAMEP_show_special(g_boost[i], 1); g_boost_st = 2; }
    }
}

void l1pod_init(u8 *area)
{
    s32 id = *(volatile s32 *)(area + 0x11c);
    static const s8 seg[3][3] = { { 1, 4, 7 }, { 2, 5, 8 }, { 3, 6, 9 } };
    g_area = id;
    R.elapsed = 0.0f;
    memset(R.pod, 0, sizeof R.pod);
    memset(g_pl, 0, sizeof g_pl);                          /* new characters after a restart too */
    g_hud_sec = -1; g_failed = 0; g_pace = 0; g_pace_glow = 0.0f; g_area_time = 0.0f; g_death_st = 0;
    if (l1pod_lap >= 1 && l1pod_lap <= 3) l1pod_seg = seg[id - A_B][l1pod_lap - 1];
    if (id == A_B) {                                        /* 0x2e2970 */
        g_hint_shown = 0; g_mush_st = 0;
        memset(g_mush_obj, 0, sizeof g_mush_obj);
        GAMEL1_special_obj(AREA_SCENE(area), g_mush_obj, "collapsing_mush", 1);
        /* lap < 3: 0x172eb0 re-arms cut 0x18 (mushroom1) - PSP cuts re-arm on play (audit) */
    } else if (id == A_C) {                                 /* 0x2e3d58 */
        snipers_init(area);                                 /* 0x2e04f8 */
    } else if (id == A_A) {                                 /* 0x2e2678 */
        mines_clear();
    }
    /* area-entry switch 0x23ac70 */
    g_cut_pending_name = 0;
    if (id == A_B) {
        u8 *g = GAMEL1_gizmo_find(area, "collapsing_mush");
        /* lap < 3: flags +0x18 = (f & ~0x10a0) | 0x2008 (locked, not finished): PSP lock bit only */
        if (g && l1pod_lap < 3) *(volatile u8 *)(g + 0x8b) |= 2;
    } else if (id == A_C) {
        u8 *g = GAMEL1_gizmo_find(area, "avalanche");
        if (g) { if (l1pod_lap < 3) GAMEL1_gizmo_close(0, g); else GAMEL1_obstacle_play(0, g, 1, 0); }   /* 0x2960b0 / 0x294b68 */
        if (l1pod_lap == 1 && !g_cut_tusken) { g_cut_pending_name = CUT(0x1a); g_cut_tusken = 1; }
    } else if (id == A_A) {
        if (l1pod_lap == 3 && !g_cut_sebulba) { g_cut_pending_name = CUT(0x1b); g_cut_sebulba = 1; }
    }
    g_cut_pending = g_cut_pending_name != 0;
}

void l1pod_frame(u8 *area)
{
    s32 id = *(volatile s32 *)(area + 0x11c);
    if (id != g_area) return;
    g_area_time += GAME_dt;
    if (g_cut_pending) { g_cut_pending = 0; cut_play(area, g_cut_pending_name); }   /* 0x2adf00 at area entry */
    /* laps: A -> B through the exit door (0x250a88); lap 3: PodRace_A's doors to B lead to the outro / status */
    if (id == A_A) {
        if (!g_retargeted && l1pod_lap >= 3) {
            u8 *d = *(u8 **)(area + 0x1c0); s32 n = *(s32 *)(area + 0x1c4), i;
            for (i = 0; d && i < n; i++) { s16 *t = (s16 *)(d + i * 0xa0 + 0x80); if (*t == A_B) *t = GAME_freeplay ? 229 : 227; }
            g_retargeted = 1;
        }
        if (!g_counted && GAME_next_level == A_B) { g_counted = 1; g_from_a = 1; l1pod_lap++; }
    }
    if (id == A_B) mush_tick(area);
    pace_tick();                                            /* 0x2e2510 */
    race_tick();                                            /* 0x2e1c70 */
    l1pod_music_tick(id, l1pod_lap, GAMEP_cam_sockd,   /* LSW1 0x26f070 -> 0x26e540 */
                     R.elapsed, R.laptime, g_mush_set, g_mush_crash);                        /* 0x54765c, +0xb004/+0xb00c, 0x36ccc4/c8 */
    if (id == A_B && l1pod_lap == 1 && !g_hint_shown && !GAME_freeplay && 3.0f <= g_area_time) {
        l1_hint_show(0x27e, 0);                             /* 0x260b58(0x27e, 0); DAT_00547a41 as lsw1_hud.c (freeplay) */
        g_hint_shown = 1;
    }
    if (id == A_C) {                                        /* 0x2e3e18 */
        snipers_tick();                                     /* 0x2e0678 */
        if (g_boost_st == 0 && g_cut_tusken && L1_CUT_FINISHED(GAMEL1_cut_find(area, CUT(0x1a)))) g_boost_st = 1;  /* see report */
        if (g_boost_st == 1) { int i; for (i = 0; i < 10; i++) if (g_boost[i][1] | g_boost[i][2]) GAMEP_show_special(g_boost[i], 1); g_boost_st = 2; }
    } else if (id == A_A) {                                 /* 0x2e3b88 */
        mines_spawn_tick();                                 /* 0x2e1010 */
        mines_update();                                     /* 0x2e0d40 */
    }
    death_tick(area);
}

void l1pod_f24(u8 *area) { if (*(volatile s32 *)(area + 0x11c) == A_A) mines_draw(); }   /* 0x2e3bc0 */

/* ---------------------------------------------------------------- HUD (LSW1 0x2e2298 + 0x2e1fc8) */
NOINL static void hud_text(float y, float sc, const char *s, int r, int g, int b, int alpha)
{
    bh_args a = BH_ARGS0; bh_ret rr;
    a.f[0] = 0.0f; a.f[1] = y; a.f[2] = 1.0f; a.f[3] = sc; a.f[4] = sc; a.f[5] = sc; a.f[6] = 1.0f;
    a.i[0] = (u32)s; a.i[1] = 0; a.i[2] = (u32)r; a.i[3] = (u32)g; a.i[4] = (u32)b;
    a.i[5] = 1; a.i[6] = 0; a.i[7] = 0; a.stk[0] = (u32)alpha;
    bh_call((void *)GAMEP_text_fn, &a, &rr);
}
static void fmt_int(char *b, s32 v)
{
    char t[12]; int n = 0;
    if (v < 0) { *b++ = '-'; v = -v; }
    do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) *b++ = t[--n];
    *b = 0;
}
/* LAP n banner: LSW1 0x261708(0, 0.6125, 1.0, 0.16 x3, alpha, level+0x70c + (0xd1+lap)*16) = HUD models
 * lap1..lap3 (LSW1 HUD list entries 0xd2..0xd4, type 3 = stuff\vehicle_things.gsc). PSP: HUD records are 16 bytes
 * (+8 model, +0xe loaded), filled by 0x110b5c from the {type, name} list 0x24acd8 and drawn by 0x13d984 as the
 * hearts 0x13f650 do. LSW2's list has no lap1..3 and is fixed-size code data (0x220 entries, 0x2200-byte table,
 * loop counts in 0x110b5c / 0x110d5c), so instead of growing it the three records are kept here and filled the
 * way 0x110b5c fills a type-3 entry: 0x15808(vehicle_things scene, rec, "lapN", 1); +0xe = (+8 != 0); 0x15f78(rec, 0).
 * The scene is LSW1's own vehicle_things (lsw1_install.py ships it as stuff\lsw1_vehicle_things.psc; l1pod_level_hook
 * loads it at podrace level load into 0x25c080, as 0x127ae8 loads LSW2's for vehicle levels; 0x127db4 frees it).
 * Build with -DL1POD_LAP_KIND1=-1 to switch the banner off. */
#ifndef L1POD_LAP_KIND1
#define L1POD_LAP_KIND1 1
#endif
NOINL static void lap_models(void)
{
    static const char *const ln[3] = { "lap1", "lap2", "lap3" };
    u8 *sc = GAMEP_vthings; s32 i;
    if (sc == g_lap_scene) return;
    memset(g_lap_rec, 0, sizeof g_lap_rec);
    g_lap_scene = sc;
    if (!sc) return;
    for (i = 0; i < 3; i++) {
        GAMEL1_special_obj(sc, g_lap_rec[i], ln[i], 1);
        ((u8 *)g_lap_rec[i])[0xe] = g_lap_rec[i][2] != 0;
        if (((u8 *)g_lap_rec[i])[0xe]) GAMEP_show_special(g_lap_rec[i], 0);
    }
}
NOINL static void lap_banner(float alpha)
{
    static float m[16] __attribute__((aligned(16))); float v[3]; u8 *rec; bh_args a = BH_ARGS0; bh_ret r;
    if (L1POD_LAP_KIND1 < 0 || !(0.0f < alpha) || l1pod_lap < 1 || l1pod_lap > 3) return;
    lap_models();
    rec = (u8 *)g_lap_rec[l1pod_lap - 1];
    if (!rec[0xe] || !*(u8 *volatile *)(rec + 8)) return;
    v[0] = v[1] = v[2] = 0.16f;
    p_call2((void *)GAMEP_mtx_scale_fn, (u32)m, (u32)v);
    v[0] = 0.0f * GAMEP_hud_sx; v[1] = 0.6125f * GAMEP_hud_sy; v[2] = 1.0f;
    p_call2((void *)GAMEP_mtx_trans_fn, (u32)m, (u32)v);
    a.f[0] = alpha; a.i[0] = (u32)rec; a.i[1] = (u32)m;
    bh_call((void *)GAMEP_hudmodel_fn, &a, &r);
}

/* hook 0x127b14 (in 0x127ae8, level char load on the loader thread; level != -1): LSW1 loads stuff\vehicle_things.gsc
 * for its vehicle levels, the podrace included (its lap1..3 / arrow HUD models). LSW2's 0x127ae8 does the same for
 * levels with flag byte +0x2e & 5, which the podrace level must not get (that flag alone crashed), so for the
 * podrace level the same steps run here with LSW1's file: pool_cur = (pool_cur + 3) & ~3;
 * 0x25c080 = 0x31650(&pool_cur, pool_end, name); scene+0x1b8 -> +0x74 |= 0x10. 0x127db4 frees it on level exit. */
static s32 pod_level(void)
{
    static s32 lv = -2; s32 i;
    if (lv == -2) {
        lv = -1;
        for (i = 0; i < lsw1_levels_count; i++)
            if (lsw1_levels[i].ep == 1 && lsw1_levels[i].chapter == 4 && !lsw1_levels[i].native) lv = lsw1_levels[i].level;
    }
    return lv;
}
void lsw1_extras_level(int lv);
void l1pod_level_hook(u32 *regs)
{
    s32 lv = (s32)regs[19];                                 /* s3 = gp-0x6424 current level */
    bh_args a = BH_ARGS0; bh_ret r; u8 *sc, *m;
    if (lv >= 0 && lv != GAMEP_prev_level) lsw1_extras_level(lv);        /* lsw1_extras.c: the extras' weapon models */
    if (lv < 0 || lv != pod_level() || lv == GAMEP_prev_level || GAMEP_vthings) return;
    GAME_pool_cur = (GAME_pool_cur + 3) & ~3u;
    a.i[0] = (u32)&GAME_pool_cur; a.i[1] = GAME_pool_end; a.i[2] = (u32)"stuff\\lsw1_vehicle_things.gsc";
    bh_call((void *)GAMEP_scene_load_fn, &a, &r);
    sc = (u8 *)r.v0;
    GAMEP_vthings = sc;
    if (sc && (m = *(u8 *volatile *)(sc + 0x1b8)) != 0) *(volatile u32 *)(m + 0x74) |= 0x10;
}
static float pulse(float v)            /* 0x2e1fc8: 1.0, growing to 2.0 over the last 0.3 s of each second */
{
    float f = p_fmod1(v);
    return 0.7f <= f ? (f - 0.7f) * 3.3333333f + 1.0f : 1.0f;
}
void l1pod_hud(u8 *area)
{
    s32 id = *(volatile s32 *)(area + 0x11c), prev = g_hud_sec; char buf[12];
    if (id != g_area) return;
    /* 0x2e2298 (from the global HUD tick 0x25e480; LSW1 0x573e00 / pause flag 0x35fc2c have no known PSP twin) */
    if (GAMEP_fade == FADE_PLAY && GAMEP_cutstate == 0) {
        float tg = (id == A_B && 1.0f <= g_area_time && g_area_time < 6.0f) ? 1.0f : 0.0f;
        if (tg < g_hud_lap) { g_hud_lap -= GAME_dt + GAME_dt; if (g_hud_lap < tg) g_hud_lap = tg; }
        else if (g_hud_lap < tg) { g_hud_lap += GAME_dt + GAME_dt; if (tg < g_hud_lap) g_hud_lap = tg; }
    } else { g_hud_lap = 0.0f; g_hud_count = 0.0f; g_hud_time = 0.0f; }
    if (R.remaining < 10.0f) {
        g_hud_sec = (s32)R.remaining;
        if (g_hud_time < 1.0f && (g_hud_time += GAME_dt + GAME_dt) > 1.0f) g_hud_time = 1.0f;
    } else g_hud_time = 0.0f;
    if (0 < g_hud_sec && g_hud_sec != prev) GAMEP_tick();
    if (0.0f < R.countdown && g_hud_count < 1.0f && (g_hud_count += GAME_dt + GAME_dt) > 1.0f) g_hud_count = 1.0f;
    /* 0x2e1fc8 */
    lap_banner(g_hud_lap);
    if (0.0f < g_hud_time && 0.0f < R.remaining) {
        fmt_int(buf, (s32)R.remaining + 1);
        hud_text(0.425f, pulse(R.remaining) * 0.75f, buf, 0xff, 0x3f, 0x00, (s32)(g_hud_time * 128.0f) & 0xff);
    }
    if (0.0f != g_hud_count && 0.0f < R.countdown) {
        fmt_int(buf, (s32)R.countdown + 1);
        hud_text(0.425f, pulse(R.countdown) * 0.75f, buf, 0x00, 0xff, 0x00, (s32)(g_hud_count * 128.0f) & 0xff);
    }
}

/* ================================================================ player pod: LSW1 pod character update 0x28c3f0 +
 * "in" play type 0x2722b8 (podrace level type 3), replacing the PSP land-speeder movement 0x180ee0 / 0x17e524.
 * Hooks (hooks_pod.txt): l1pod_steer_pre wraps both movement calls in 0x102650, l1pod_move_pre wraps the two calls
 * of 0x102650 (rival pods = LSW1 +0xf00 bit 52), l1pod_coll_pre/post wrap the player collision 0x1031e4
 * (LSW1 ec8+0x820 / +0x824 speed before / after 0x22c6f8). Per-player state = LSW1 globals / ec8 fields. */
#define PL_MOVE(c)   (*(u8 *volatile *)((u8 *)(c) + 0xbb0))     /* LSW1 ec8+0x61c move/pad struct (0x102650) */
#define CDEF(c)      (*(u8 *volatile *)(*(u8 *volatile *)((u8 *)(c) + 0x64) + 0x20))   /* char def (LSW1 -8: +0x18 -> +0x10) */
#define C_PIDX(c)    (*(volatile s8 *)((u8 *)(c) + 0x290))      /* LSW1 +0x27c player number */
static int in_race(void)
{
    u8 *a = GAME_cur_area;
    return a && g_area >= A_B && g_area <= A_A && *(volatile s32 *)(a + 0x11c) == g_area;
}
static float sock_speed(u8 *c)                /* LSW1 0x259248: *(socks + idx*0xf8 + 0x68) -> PSP +0x6c (stride 0xf8, 0xf9d2c) */
{
    u8 *so = AREA_SOCKS(GAME_cur_area); s32 i = C_SOCKIX(c);
    if (!so || i < 0 || !*(u8 **)so) return g_sockspeed;
    return *(float *)(*(u8 **)so + i * 0xf8 + 0x6c);
}
extern float l1v_side_d(const volatile float *pos, int right);   /* lsw1_vehicle.c: 4:3 side planes from the camera */
static float plane_d(int k, u8 *c)            /* LSW1 0x257468(0, c+0x8c, plane k): (pos - point) . normal */
{
    volatile float *pl = GAMEP_planes + 6 * k;
    /* sides 0 / 1: LSW1's 4:3 frame, not the PSP's 16:9 planes (#143, l1v_side_plane in lsw1_vehicle.c) */
    if (k < 2) return l1v_side_d((const volatile float *)(c + 0x90), k);
    return (CF(c, 0x90) - pl[0]) * pl[3] + (CF(c, 0x94) - pl[1]) * pl[4] + (CF(c, 0x98) - pl[2]) * pl[5];
}
/* LSW1 0x25bcc0(0, c, 1, 0) for a pod. A hit that leaves hit points (+0xf35 = LSW1 hits) goes through the PSP damage
 * function 0x137694 (its twin: flash, invulnerability, sound). A lethal hit does LSW1's lethal path itself:
 * 0x25b7f8(c, -1, -1, 1) break-apart (PSP twin 0x136834(0.0, c, -1, -1, 1): same signature, the 16 KB skin-matrix
 * buffer, called from 0x137694's own lethal path), 0x25abb8(c, 3) (PSP 0x1341b4(c, 3), as the out-of-time kill) and,
 * for a player, the 0.2 camera shake 0x235920 (PSP 0x1068e8(0.2, 0x36ed00, 0, 0), as 0x137694 does). Left to
 * 0x137694 the pod took the rider branch (chardef +4 & 0x20000000): 0x134fa8's on-foot dying state with the death
 * animation set, which the LSW1 pod model does not have -> matrix pointer -1 in 0xfab4 (PodRace_B crash after 4 wall
 * hits). The tests before the hit are 0x137694's (+0xed0 invulnerable timer, +0xdd0 & 0x80000, state 0x16,
 * +0xee8 > 0 recent-hit window). */
NOINL static void pod_wallhit(u8 *c)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (*(volatile s8 *)(c + 0xf35) > 1 || 0.0f < CF(c, 0xed0) || (*(volatile u32 *)(c + 0xdd0) & 0x80000)
        || *(volatile s8 *)(c + 0xd7d) == 0x16 || 0.0f < CF(c, 0xee8) || C_DEAD(c)) {
        GAMEP_damage(0, c, 1, 0);
        return;
    }
    *(volatile s8 *)(c + 0xf35) = 0;
    a.f[0] = 0.0f; a.i[0] = (u32)c; a.i[1] = 0xffffffffu; a.i[2] = 0xffffffffu; a.i[3] = 1;
    bh_call((void *)GAMEP_breakapart_fn, &a, &r);
    GAMEP_kill(c, 3);
    if (C_PLAYER(c)) {
        bh_args b = BH_ARGS0;
        b.f[0] = 0.2f; b.i[0] = (u32)GAMEP_shake_cam; b.i[1] = 0; b.i[2] = 0;
        bh_call((void *)GAMEP_shake_fn, &b, &r);
    }
}
/* LSW1 0x28c1a8 speed factor, 0x2877e0 boost, 0x2710e0 catch-up, 0x28c2c0 wall hit */
NOINL static void pod_char_update(u8 *c, l1pod_pl *q)
{
    u8 *mv = PL_MOVE(c); s32 acc = mv ? (*(volatile u32 *)(mv + 4) & 0x40) : 0; float t, r, f;
    int inplay = (GAMEP_fade == FADE_PLAY && GAMEP_cutstate == 0) || l1pod_seg == -1;
    t = (!acc && inplay) ? 0.333f : 1.0f;                       /* DAT_00369208 */
    t += (2.0f - t) * q->boost_t;                              /* DAT_003691ec */
    r = acc ? 5.0f : 3.0f; f = C_SPEEDF(c);
    if (t < f) { f -= GAME_dt * r; if (f < t) f = t; } else if (f < t) { f += GAME_dt * r; if (t < f) f = t; }
    C_SPEEDF(c) = f;
    if (*(volatile s8 *)(c + 0x295) == 0x11 && CF(c, 0x18c) - CF(c, 0x22c) < 1.0f) {   /* boost terrain, DAT_003691f0 */
        C_SPEEDF(c) = 2.0f; q->boost_t = 1.0f;                 /* rumble 0x2315b0 / 0x231570: PSP stub 0x4f1bc */
        if (!q->boost_sfx) { GAMEP_sfx("PodX_Booster", (float *)(c + 0x90)); q->boost_sfx = 1; }
    } else {
        q->boost_sfx = 0;
        if (0.0f < q->boost_t) { q->boost_t -= GAME_dt; if (q->boost_t < 0.0f) q->boost_t = 0.0f; }
    }
    /* 0x2710e0(0.025, 3.0): trailing player in the same sock catches up (podrace socks are open chains: no wrap) */
    q->catchup = 0.0f;
    {
        u8 *o = GAMEL1_players[0] == c ? GAMEL1_players[1] : GAMEL1_players[1] == c ? GAMEL1_players[0] : 0;
        if (o && C_SOCKIX(c) != -1 && C_SOCKIX(o) == C_SOCKIX(c)) {
            float d = CF(c, 0x670) - CF(o, 0x670);             /* LSW1 +0x610: rec+0x30 = (seg+frac)/segments */
            if (d < 0.0f) { q->catchup = -d / 0.025f; if (3.0f < q->catchup) q->catchup = 3.0f; }
        }
    }
    /* 0x28c2c0: wall hit (contact +0xf2e = LSW1 +0x1058, normal +0x688 = LSW1 +0x628) */
    if (1.0f <= g_area_time && *(volatile s8 *)(c + 0xf2e) && CF(c, 0x688) <= 0.574f && -0.574f <= CF(c, 0x688)
        && 0.0f < q->v_pre && q->v_post / q->v_pre < 1.0f) {
        if (q->v_post / q->v_pre < 0.999f) pod_wallhit(c);     /* DAT_0036920c: 0x25bcc0(0, c, 1, 0) */
        C_SPEEDF(c) *= 0.5f; if (C_SPEEDF(c) < 0.333f) C_SPEEDF(c) = 0.333f;
    }
}
/* LSW1 0x2722b8 */
/* LSW1 0x2712f8(c, 1) + 0x2722b8 tail LAB_00272810: co-op "follow partner" (ec8+0x7ac & 0x20). Target velocity
 * (ec8 f18..f20) = 0, position lerps to the partner's at min(dt * 8, 1), plus (in a sock, sock speed != 0) the
 * forward term sock speed x race scale x (1 + catch-up) along sock pitch/yaw; velocity = that target (no ease);
 * yaw +0x1042 = +0x276 = partner yaw, then eased (rate 2.0) toward atan(velocity). LSW1 reads the partner
 * unguarded; here no partner = nothing done. */
NOINL static void pod_follow(u8 *c, l1pod_pl *q)
{
    u8 *o = GAMEL1_players[C_PIDX(c) ^ 1]; float tv[3], k; s32 i;
    if (!o) return;
    k = GAME_dt * 8.0f; if (1.0f < k) k = 1.0f;
    for (i = 0; i < 3; i++) CF(c, 0x6c + 4 * i) += (CF(o, 0x6c + 4 * i) - CF(c, 0x6c + 4 * i)) * k;
    tv[0] = tv[1] = tv[2] = 0.0f;
    g_sockspeed = sock_speed(GAMEL1_pchar[0] ? GAMEL1_pchar[0] : c);
    if (C_SOCKIX(c) != -1 && g_sockspeed != 0.0f) {
        float f[3];
        f[0] = 0.0f; f[1] = 0.0f; f[2] = g_sockspeed * g_race_scale * (q->catchup + 1.0f);
        rot_x(tv, f, (u16)CS16(c, 0x664));
        rot_y(f, tv, (u16)CS16(c, C_SOCKYAW));
        tv[0] = f[0]; tv[1] = f[1]; tv[2] = f[2];
    }
    CF(c, 0x78) = tv[0]; CF(c, 0x7c) = tv[1]; CF(c, 0x80) = tv[2];
    q->yaw = (u16)CS16(o, 0x28a);
    q->yaw = ang_approach(2.0f, q->yaw, (u16)p_atan(tv[0], tv[2]));
    CS16(c, 0x28a) = (s16)q->yaw;
}
NOINL static void pod_steer(u8 *c, l1pod_pl *q, int follow)
{
    u8 *mv = PL_MOVE(c), *cd = CDEF(c); float stick, tv[3], k; s32 i; u16 ry = 0;
    if (!mv || !cd || C_SPEEDF(c) == 0.0f) return;
    stick = *(volatile float *)(mv + 0x2c);
    if (g_area == A_B && l1pod_seg != 1 && !(GAMEP_fade == FADE_PLAY && GAMEP_cutstate == 0)
        && C_SOCKIX(c) != -1 && C_SOCKD(c) < 20.0f) stick = -0.625f;   /* lap 2/3 B entry: steer out of the way */
    k = GAME_dt * 6.0f * (stick < 0.0f ? -stick : stick);
    if (stick < q->stk_t) { q->stk_t -= k; if (q->stk_t < stick) q->stk_t = stick; }
    else if (q->stk_t < stick) { q->stk_t += k; if (stick < q->stk_t) q->stk_t = stick; }
    if (0.0f < q->stk_t) { q->stk_t -= GAME_dt * 3.0f; if (q->stk_t < 0.0f) q->stk_t = 0.0f; }
    else if (q->stk_t < 0.0f) { q->stk_t += GAME_dt * 3.0f; if (0.0f < q->stk_t) q->stk_t = 0.0f; }
    k = GAME_dt * 8.0f; if (1.0f < k) k = 1.0f;
    q->stk_s += (q->stk_t - q->stk_s) * k;
    *(volatile u8 *)(c + 0xf30) = 2;                           /* +0x105a */
    if (C_SOCKIX(c) != -1) ry = *(volatile u16 *)(c + 0x742);  /* ec8+0x14e (0xe8548(c+0x740) = 0x1f6848(ec8+0x14c)) */
    {                                                          /* ground tilt, faded 0.5..1.5 above ground */
        u16 ta = 0, tb = 0;
        if (CF(c, 0x22c) != 2e6f) {
            float h = CF(c, 0x18c) - CF(c, 0x22c), f; u16 a, b;
            f = h < 0.5f ? 1.0f : h < 1.5f ? 1.0f - (h - 0.5f) : 0.0f;
            GAMEP_normal_angles((float *)(c + 0xdf4), &a, &b);
            ta = (u16)(s32)((float)ang_diff(0, a) * f); tb = (u16)(s32)((float)ang_diff(0, b) * f);
        }
        CS16(c, 0x288) = (s16)ang_approach(8.0f, (u16)CS16(c, 0x288), ta);   /* LSW1 +0x274 */
        CS16(c, 0x28c) = (s16)ang_approach(8.0f, (u16)CS16(c, 0x28c), tb);   /* LSW1 +0x278 */
    }
    if (follow) { pod_follow(c, q); return; }                 /* ec8+0x7ac & 0x20 */
    tv[0] = tv[1] = tv[2] = 0.0f;
    if (C_SOCKIX(c) != -1) tv[0] = q->stk_s * *(float *)(cd + 0x10);
    if (1.0f <= g_area_time) {                                 /* 0x271568: screen edges push back (level type 3) */
        float d, run = *(float *)(cd + 0x10);
        if ((d = plane_d(0, c)) < 1.0f) tv[0] += run * (-(d - 1.0f) * 2.0f);
        else if ((d = plane_d(1, c)) < 1.0f) tv[0] += -run * (-(d - 1.0f) * 2.0f);
        if ((d = plane_d(2, c)) < 1.0f) tv[1] += -run * (-(d - 1.0f) * 2.0f);
        else if ((d = plane_d(3, c)) < 1.0f) tv[1] += run * (-(d - 1.0f) * 2.0f);
    }
    if (tv[0] != 0.0f || tv[1] != 0.0f || tv[2] != 0.0f) { float o[3]; rot_y(o, tv, ry); tv[0] = o[0]; tv[1] = o[1]; tv[2] = o[2]; }
    g_sockspeed = sock_speed(GAMEL1_pchar[0] ? GAMEL1_pchar[0] : c);
    if (C_SOCKIX(c) != -1 && g_sockspeed != 0.0f) {
        float f[3], o[3];
        f[0] = 0.0f; f[1] = 0.0f; f[2] = q->catchup * g_sockspeed * g_race_scale + g_sockspeed * g_race_scale;
        rot_x(o, f, (u16)CS16(c, 0x664));                     /* LSW1 +0x604: rec+0x24 pitch (0xe785c) */
        rot_y(f, o, (u16)CS16(c, C_SOCKYAW));
        for (i = 0; i < 3; i++) tv[i] += f[i];
    }
    k = *(float *)(cd + 0x40) * GAME_dt; if (1.0f < k) k = 1.0f;   /* LSW1 def +0x4c = PSP def +0x40: the velocity ease of
                                                               * 0x180ee0 (line `lw +0x40` -> 0x132688) and 0x17e524; +0x44 is a speed */
    CF(c, 0x78) += (tv[0] - CF(c, 0x78)) * k;
    CF(c, 0x80) += (tv[2] - CF(c, 0x80)) * k;
    q->yaw = ang_approach(2.0f, q->yaw, (u16)p_atan(tv[0], tv[2]));   /* DAT_003690bc */
    CS16(c, 0x28a) = (s16)q->yaw;
}
static const char *eng_name(u8 *c)            /* 0x28c3f0 engine loop by LSW1 type */
{
    s32 t = *(volatile s16 *)(c + 0xf22);
    if (t == g_t_seb) return "PodX_EngSebulba_Lp";
    if (t == g_t_gas || t == g_t_amp) return "PodX_EngGeneric2_Lp";
    if (t == g_t_amp2) return "PodX_EngGeneric3_Lp";
    return "PodX_EngGeneric1_Lp";
}
static void sfx_vol(float v, const char *n, const float *pos)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = v; a.i[0] = (u32)n; a.i[1] = (u32)pos;
    bh_call((void *)GAMEP_sfx_vol_fn, &a, &r);
}
NOINL static void pod_engine(u8 *c, l1pod_pl *q)    /* 0x28c3f0 tail: every pod, every frame */
{
    s32 t = *(volatile s16 *)(c + 0xf22);
    float *pos = (float *)(c + 0x90);
    if (q && (t == g_t_ana || t == g_t_anag)) {               /* chardef +0xc9 == 6 (Anakin's pod), players only */
        u8 *mv = PL_MOVE(c); float f, s;
        f = g_race_scale < 1.1f ? g_race_scale + 1.0f : 2.0f;
        s = mv ? GAMEP_sin16(*(volatile u16 *)(mv + 0x26) & 0xfffe) : 0.0f; if (s < 0.0f) s = -s;
        f = -s * ((mv ? *(volatile float *)(mv + 0x28) : 0.0f) - 6.0f) * 0.010416667f + f;
        q->eng += (f * 0.5f - q->eng) * GAME_dt * 1.5f;
        sfx_vol(q->eng, "PodX_EngAnakin_Lp", pos);
        return;
    }
    if (t == g_t_ana || t == g_t_anag) return;                /* Anakin's pod not driven by a player: silent */
    if (0.0f <= (pos[0] - GAMEP_cam_mtx[12]) * GAMEP_cam_mtx[8] + (pos[1] - GAMEP_cam_mtx[13]) * GAMEP_cam_mtx[9]
                + (pos[2] - GAMEP_cam_mtx[14]) * GAMEP_cam_mtx[10]) GAMEP_sfx(eng_name(c), pos);
    else sfx_vol(0.7f, eng_name(c), pos);
}
static l1pod_pl *pl_of(u8 *c)
{
    s32 i = C_PIDX(c);
    if (!in_race() || !c || !C_PLAYER(c) || i < 0 || i > 1) return 0;
    return &g_pl[i];
}
/* LSW1 0x259248 sets ec8+0x7ac & 0x20 ("follow partner") on each of its player slots 0x35f4d0[] with +0x27c < 2 that
 * no human drives (+0x200 bit 39 clear) when the level flag byte +0x2e & 1 is set (DAT_0054a710; LSW1's podrace
 * level has it). PSP twin: 0x13a5c4 sets +0xd54 & 0x40 the same way from 0x25df20 = level +0x2e & 1, read by the
 * land-speeder / on-foot moves 0x180ee0 / 0x17e524 -> 0x15e00c (= 0x2712f8). The podrace level must not get the
 * PSP flag (vehicle bit crash), and the pod path replaces those moves, so the test is made here: player slot
 * 0/1 (0x2498dc[]), not human-driven, podrace area in play. */
static l1pod_pl *partner_of(u8 *c)
{
    s32 i = c ? C_PIDX(c) : -1;
    if (!in_race() || i < 0 || i > 1 || C_PLAYER(c) || GAMEL1_players[i] != c) return 0;
    return &g_pl[i];
}
/* hook 0x13ace0 (0x13a5c4, after `sll a1,a1,6`; displaced `lwc1 f12,0xc90(s0) ; or a0,a0,a1`): the player-slot follow
 * flag +0xd54 & 0x40 (= LSW1 ec8+0x7ac & 0x20, set by 0x259248 for the undriven player slot when level flag +0x2e & 1).
 * The podrace level cannot carry the PSP level flag (0x25df20: vehicle bit crash), so the same test is made here and
 * the bit goes in at the engine's own store. Its readers then treat the partner as LSW1 does: 0x139ecc leaves it out
 * of character-vs-character collision (without this the partner, lerped onto P1, pushed P1 back to ~2.3 u/s).
 * a1 is the new bit (0 or 0x40), s0 the character. */
void l1pod_follow_flag(u32 *regs)
{
    if (partner_of((u8 *)regs[16])) regs[5] |= 0x40;
}
/* wrap 0x1030b0 / 0x1030c0 (jal 0x180ee0 / 0x17e524 in 0x102650): LSW1 0x22b868 dispatch, play type 1 + level 3 */
extern void l1v_move_pre(u32 *regs);                       /* lsw1_vehicle.c: the ships' velocity before the PSP mover (#133) */
void l1pod_steer_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[4]; l1pod_pl *q = pl_of(c); int follow = 0;
    l1v_move_pre(regs);
    if (!q && (q = partner_of(c)) != 0) follow = 1;
    if (!q) return;
    pod_char_update(c, q);
    pod_engine(c, q);
    pod_steer(c, q, follow);
    regs[67] = 1;                                              /* skip the land-speeder code */
}
/* wrap 0x13ab1c / 0x13af24 (jal 0x102650): race-driven rival pods only run 0x200348 + 0x25b390 (LSW1 bit 52) */
void l1pod_move_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[4]; int i;
    if (!in_race() || !c) return;
    for (i = 0; i < 16; i++) if (R.pod[i].active && R.pod[i].chr == c) break;
    if (i == 16) return;
    CF(c, 0x9c) = CF(c, 0x6c); CF(c, 0xa0) = CF(c, 0x70); CF(c, 0xa4) = CF(c, 0x74);   /* 0x102650 prologue */
    CF(c, 0xa8) = CF(c, 0x90); CF(c, 0xac) = CF(c, 0x94); CF(c, 0xb0) = CF(c, 0x98);
    *(volatile u8 *)(c + 0x292) = *(volatile u8 *)(c + 0x291);
    CF(c, 0x228) = CF(c, 0x22c);
    CS16(c, 0xf20) = CS16(c, 0x28a);
    GAMEP_moveend_a(c);
    GAMEP_moveend_b(c);
    pod_engine(c, 0);
    regs[67] = 1;
}
/* wrap 0x13b008 / 0x13b364 (jal 0x1031e4 = LSW1 0x22c6f8): speed before / after the collision */
static float vlen(u8 *c) { return p_sqrt(CF(c, 0x78) * CF(c, 0x78) + CF(c, 0x7c) * CF(c, 0x7c) + CF(c, 0x80) * CF(c, 0x80)); }
static u8 *g_coll_c;                          /* a0 is not preserved across the wrapped call */
void l1pod_coll_pre(u32 *regs) { u8 *c = (u8 *)regs[4]; l1pod_pl *q = pl_of(c); g_coll_c = c; if (q) q->v_pre = vlen(c); }
/* A pod or gunship (Gunship_A) that scrapes along the scenery where nobody can see it is destroyed, and a player loses 1000 studs: LSW1 0x22c6f8,
 * so that no one gets stuck outside the picture. Not in the first second of the race. +0x298 on screen, +0xdd0 & 0x8000 was on screen
 * before, +0xf2e touches scenery, +0x690 which surface */
extern s32 GAMEP_invulnerable(u8 *c);                           /* 0x1373d8 = LSW1 0x25d150 */
volatile u32 l1pod_unseen;                                      /* test */
NOINL static void unseen_scrape(u8 *c)
{
    s32 area = GAME_cur_area ? *(volatile s32 *)(GAME_cur_area + 0x11c) : -1; int i;
    if (area == 265) { if (C_PIDX(c) < 0 || !C_PLAYER(c)) return; }
    else { if (!in_race() || R.elapsed < 1.0f) return; for (i = 0; i < 16; i++) if (R.pod[i].active && R.pod[i].chr == c) return; }
    if (*(volatile u8 *)(c + 0x298) || !(*(volatile u32 *)(c + 0xdd0) & 0x8000) || !*(volatile u8 *)(c + 0xf2e) || C_DEAD(c)) return;
    if (*(volatile u8 *)(c + 0x690) >= 0x1e || GAMEP_invulnerable(c)) return;
    l1pod_unseen++;
    if (C_PLAYER(c)) GAMEP_studs_lose(c, 2);
    GAMEP_kill(c, 3);
}
void l1pod_coll_post(u32 *regs)
{
    u8 *c = g_coll_c; l1pod_pl *q = pl_of(c);
    (void)regs; g_coll_c = 0;
    if (q) q->v_post = vlen(c);
    if (c) unseen_scrape(c);
}

/* ---------------------------------------------------------------- script commands */
static u8 *cr_char(u8 *cr) { u8 **pp; if (!cr) return 0; pp = *(u8 ***)(cr + 0xac); return pp ? *pp : 0; }
static u8 *cr_opp(u8 *cr) { u8 **pp; if (!cr) return 0; pp = *(u8 ***)(cr + 0xc0); return pp ? *pp : 0; }

/* RaceLap (LSW1 0x2c8788): (float)lap */
float l1p_c_racelap_c(void *res, u8 *cr) { (void)res; (void)cr; return (float)l1pod_lap; }

/* SetLapTime (LSW1 0x2e2ee8): only while laptime == 0 (first run after the area load) */
int l1p_a_setlaptime_c(u8 *cr, char **argv, int argc, int first)
{
    int i; char *w; (void)cr;
    if (!first || R.laptime != 0.0f) return 1;
    for (i = 0; i < argc; i++) {
        if ((w = GAMEL1_stristr(argv[i], "maxlaptime=")) != 0) R.maxlap = p_atof(w + 11);
        else if ((w = GAMEL1_stristr(argv[i], "laptime=")) != 0) R.laptime = p_atof(w + 8);
        else if ((w = GAMEL1_stristr(argv[i], "nattempts_per_increment=")) != 0) R.nattempts = (s32)p_atof(w + 24);
        else if ((w = GAMEL1_stristr(argv[i], "increment=")) != 0) R.incr = p_atof(w + 10);
    }
    if (R.maxlap == 0.0f) R.maxlap = R.laptime;
    return 1;
}

/* MushroomCollapse (LSW1 0x2e2770): only once per area load */
int l1p_a_mushroom_c(u8 *cr, char **argv, int argc, int first)
{
    int i; char *w; (void)cr;
    if (!first || g_mush_set) return 1;
    for (i = 0; i < argc; i++) {
        if ((w = GAMEL1_stristr(argv[i], "trigger_crash=")) != 0) g_mush_crash = p_atof(w + 14);
        else if ((w = GAMEL1_stristr(argv[i], "trigger_collapse=")) != 0) g_mush_coll = p_atof(w + 17);
        else if ((w = GAMEL1_stristr(argv[i], "max_time_available=")) != 0) g_mush_max = p_atof(w + 19);
        else if ((w = GAMEL1_stristr(argv[i], "time_available=")) != 0) g_mush_avail = p_atof(w + 15);
        else if ((w = GAMEL1_stristr(argv[i], "time_increment=")) != 0) g_mush_inc = p_atof(w + 15);
        else if ((w = GAMEL1_stristr(argv[i], "nattempts_per_increment=")) != 0) g_mush_natt = (s32)p_atof(w + 24);
        if (g_mush_max < g_mush_avail) g_mush_max = g_mush_avail;
    }
    g_mush_set = 1;
    return 1;
}

/* CreatePod (LSW1 0x2e3088) */
int l1p_a_createpod_c(u8 *cr, char **argv, int argc, int first)
{
    u32 sid = 0xffffffff, type = 0xff; float t0 = 0.0f, t1 = 1.0f, tf = 1.0f, f; int pace = 0, dmg = 0, i;
    const l1pod_spline *sp; l1pod_slot *s = 0; float q[4]; char *w;
    (void)cr;
    if (!first) return 1;
    for (i = 0; i < argc; i++) {
        if ((w = GAMEL1_stristr(argv[i], "spline_id=")) != 0) sid = (u32)p_atof(w + 10);
        else if ((w = GAMEL1_stristr(argv[i], "type=")) != 0) type = l1_type_id(w + 5);
        else if ((w = GAMEL1_stristr(argv[i], "spline_start=")) != 0) t0 = p_atof(w + 13);
        else if ((w = GAMEL1_stristr(argv[i], "spline_end=")) != 0) t1 = p_atof(w + 11);
        else if ((w = GAMEL1_stristr(argv[i], "time_factor=")) != 0) tf = p_atof(w + 12);
        else if (GAMEL1_stricmp(argv[i], "pacemaker") == 0) pace = 1;
        else if (GAMEL1_stricmp(argv[i], "damaged") == 0) dmg = 1;
    }
    if (sid >= 32 || type == 0xff) return 1;
    if (t0 < 0.0f) t0 = 0.0f; else if (1.0f < t0) t0 = 1.0f;
    if (t1 < 0.0f) t1 = 0.0f; else if (1.0f < t1) t1 = 1.0f;
    if (!(sp = sp_find((s32)sid)) || sp->npt < 2 || t0 == t1) return 1;
    for (i = 0; i < 16; i++) if (!R.pod[i].active) { s = &R.pod[i]; break; }
    if (!s) return 1;
    memset(s, 0, sizeof *s);
    s->active = 1; s->type = (s32)type; s->sp = sp; s->t = t0; s->t0 = t0;
    f = R.laptime * tf;
    s->speed = 0.0f < f ? sp->len * (t1 - t0) / f : 1.0f;
    sp_point_at(sp, t0 * sp->len, s->pos);
    sp_point_at(sp, (t0 + 0.001f) * sp->len, q);
    s->m[0][0] = 1.0f; s->m[1][1] = 1.0f; s->m[2][2] = 1.0f;
    for (i = 0; i < 3; i++) q[i] -= s->pos[i];
    pod_orient(s, q, 1.0f);
    s->vel[3] = 1.0f;
    for (i = 0; i < 4; i++) s->tgt[i] = s->pos[i];
    s->chr = l1_spawn_ai(type, sp->pt[0], 0, 0, 0, 0);    /* 0x2bce18(type, spline (= its first point), 0, 0, 0, 0, 1) */
    if (s->chr) {
        /* LSW1: +0xf00 |= 1<<52 (race code drives it: physics skipped in 0x22b868), +0x105a = 5, "damaged" sets
         * 1<<53 (g_pod_dmg, read on contact). Bit 52: hook l1pod_move_pre skips the move, pod_put writes the position. */
        if (pace) g_pace = s->chr;
        g_pod_dmg[s - R.pod] = (s8)dmg;
        pod_put(s);
    }
    return 1;
}

/* ---- generic AI commands used by pod.scp / podstart.scp / sebulba.scp. No creature runs these scripts in the
 * podrace areas (the .ai2 files hold no creatures and CreatePod spawns pods without a script), so they are ported
 * for parsing (a dropped line would merge `and` chains) and for fidelity; PSP fields per the audit. */
typedef struct { u8 *cr; s8 playtype, usecur, kill_end, clear_spl; float mult, dist, fire_t; } l1p_ai;
static l1p_ai g_ai[16]; static u8 *g_ai_area;
static l1p_ai *ai_get(u8 *cr)
{
    int i; l1p_ai *fr = 0;
    if (g_ai_area != GAME_cur_area) { memset(g_ai, 0, sizeof g_ai); g_ai_area = GAME_cur_area; }
    for (i = 0; i < 16; i++) { if (g_ai[i].cr == cr) return &g_ai[i]; if (!g_ai[i].cr && !fr) fr = &g_ai[i]; }
    if (fr) { memset(fr, 0, sizeof *fr); fr->cr = cr; fr->playtype = -1; fr->mult = 1.0f; fr->dist = 10.0f; }
    return fr;
}
static void moveto(u8 *cr, float *tgt)        /* LSW1 0x213088(0, 0, creature, target, 0, 1) = PSP 0xda018 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)cr; a.i[1] = (u32)tgt; a.i[2] = 0; a.i[3] = 1;          /* LSW1 passes 0 here at every call site (audit) */
    a.f[0] = 0.0f; a.f[1] = 0.0f;
    bh_call((void *)GAMEL1_ai_moveto, &a, &r);
}
static void sock_ahead(float d, u8 *c, u8 *out)   /* LSW1 0x1f6498(d, socks, chr+0x5e0, out); out +8 = point */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = d; a.i[0] = (u32)AREA_SOCKS(GAME_cur_area); a.i[1] = (u32)C_SOCK(c); a.i[2] = (u32)out;
    bh_call((void *)GAMEP_sock_ahead_fn, &a, &r);
}
static float sock_lat(u8 *c)                  /* x of (pos - sock point) turned by -sock yaw (LSW1 +0x5e8 / +0x606) */
{
    float v[3], o[3];
    v[0] = CF(c, 0x6c) - CF(c, C_SOCKPOS); v[1] = CF(c, 0x70) - CF(c, C_SOCKPOS + 4); v[2] = CF(c, 0x74) - CF(c, C_SOCKPOS + 8);
    rot_y(o, v, -(s32)(u16)CS16(c, C_SOCKYAW));
    return o[0];
}

/* SetPlayType (LSW1 0x2ca488): ec8+0x7e2 = global 0xff / default 0 / in 1 / pivot 2. The PSP has no play-type
 * field (its sock parser dropped playtype=, its movement code has no play-type switch): recorded only. */
int l1p_a_setplaytype_c(u8 *cr, char **argv, int argc, int first)
{
    l1p_ai *s; int i;
    if (!cr_char(cr) || !first || !(s = ai_get(cr))) return 1;
    for (i = 0; i < argc; i++) {
        if (GAMEL1_stricmp(argv[i], "global") == 0) s->playtype = -1;
        else if (GAMEL1_stricmp(argv[i], "default") == 0) s->playtype = 0;
        else if (GAMEL1_stricmp(argv[i], "in") == 0) s->playtype = 1;
        else if (GAMEL1_stricmp(argv[i], "pivot") == 0) s->playtype = 2;
    }
    return 1;
}
/* UseCurrentSpeed (LSW1 0x2cbc28): speed = sock current_speed * multiplier ("FALSE" turns it off) */
int l1p_a_usecurspeed_c(u8 *cr, char **argv, int argc, int first)
{
    l1p_ai *s; int i; char *w;
    if (!cr_char(cr) || !first || !(s = ai_get(cr))) return 1;
    s->usecur = 1; s->mult = 1.0f;
    for (i = 0; i < argc; i++) {
        if (GAMEL1_stricmp(argv[i], "FALSE") == 0) s->usecur = 0;
        else if ((w = GAMEL1_stristr(argv[i], "multiplier")) != 0) s->mult = p_atof(w + 11);
        /* "snaptospeed": re-place on the sock and set the velocity (0x1f60f0 + 0x227750) - not ported */
    }
    return 1;
}
/* FollowSpline (LSW1 0x2c14c0): done (1) without a spline; LSW1 advances the char along it (0x256b20) - the PSP
 * moves spline characters itself (audit); at the end: kill_at_end -> kill (0x25abb8(c,5) -> death 3),
 * clear_spline -> forget the spline. */
int l1p_a_followspline_c(u8 *cr, char **argv, int argc, int first)
{
    u8 *c = cr_char(cr); l1p_ai *s; int i;
    if (!c || !(s = ai_get(cr))) return 1;
    if (first) for (i = 0; i < argc; i++) {
        if (GAMEL1_stristr(argv[i], "kill_at_end")) s->kill_end = 1;
        if (GAMEL1_stristr(argv[i], "clear_spline")) s->clear_spl = 1;
    }
    if (!C_SPLINE(c)) return 1;
    if (C_SPLFIN(c)) {
        if (s->kill_end) { if (!C_DEAD(c)) GAMEP_kill(c, 3); }
        if (s->clear_spl) C_SPLINE(c) = 0;
    }
    return 0;
}
/* FollowSock (LSW1 0x2c1bb8): move to the sock point 10 ahead (lateral offset ef4/ef8 has no PSP twin: 0) */
int l1p_a_followsock_c(u8 *cr, char **argv, int argc, int first)
{
    u8 *c = cr_char(cr); u32 out[16];
    (void)argv; (void)argc; (void)first;
    if (!c) return 1;
    sock_ahead(10.0f, c, (u8 *)out);
    moveto(cr, (float *)(out + 2));
    return 0;
}
/* RaceOpponent (LSW1 0x2c3d68) */
int l1p_a_raceopp_c(u8 *cr, char **argv, int argc, int first)
{
    u8 *c = cr_char(cr), *o; l1p_ai *s; u32 out[16]; float tg[3]; int i; char *w;
    if (!c || !(s = ai_get(cr))) return 1;
    if (first) {
        s->playtype = 1; s->mult = 1.0f; s->dist = 10.0f;
        for (i = 0; i < argc; i++) if ((w = GAMEL1_stristr(argv[i], "distance")) != 0) s->dist = p_atof(w + 9);
    }
    sock_ahead(10.0f, c, (u8 *)out);
    tg[0] = ((float *)out)[2]; tg[1] = ((float *)out)[3]; tg[2] = ((float *)out)[4];
    o = cr_opp(cr);
    if (!o) s->mult = 1.0f;
    else {
        float diff = (GAMEP_sockdist(AREA_SOCKS(GAME_cur_area), C_SOCK(c)) - GAMEP_sockdist(AREA_SOCKS(GAME_cur_area), C_SOCK(o))) - s->dist;
        float h = s->dist * 0.5f;
        s->mult = h < diff ? 0.9f : (diff < -h ? 1.1f : 1.0f);
        tg[0] += sock_lat(c) * 0.5f + sock_lat(o) * 0.5f;      /* added unrotated, as LSW1 does */
    }
    moveto(cr, tg);
    return 0;
}
/* Sebulba (LSW1 0x2e3558): keep 25 ahead of the nearer player, speed x[0.5, 1.3] in 0.01 steps, lateral blend 0.5,
 * every 1.0 s throw a mine at the target. Unused in the podrace (see above). */
int l1p_a_sebulba_c(u8 *cr, char **argv, int argc, int first)
{
    u8 *c = cr_char(cr), *pl = 0; l1p_ai *s; u32 out[16]; float tg[3];
    (void)argv; (void)argc;
    if (!c || !(s = ai_get(cr))) return 1;
    if (first) { s->playtype = 1; s->mult = 1.0f; }
    if (GAMEL1_pchar[0]) {
        pl = GAMEL1_pchar[0];
        if (GAMEL1_pchar[1]) {
            u8 *p0 = GAMEL1_pchar[0], *p1 = GAMEL1_pchar[1];
            float ax = CF(c, 0x6c) - CF(p0, 0x6c), az = CF(c, 0x74) - CF(p0, 0x74);
            float bx = CF(c, 0x6c) - CF(p1, 0x6c), bz = CF(c, 0x74) - CF(p1, 0x74);
            pl = ax * ax + az * az < bx * bx + bz * bz ? p0 : p1;
        }
    }
    sock_ahead(10.0f, c, (u8 *)out);
    tg[0] = ((float *)out)[2]; tg[1] = ((float *)out)[3]; tg[2] = ((float *)out)[4];
    if (!pl) s->mult = 1.0f;
    else {
        float want = ((GAMEP_sockdist(AREA_SOCKS(GAME_cur_area), C_SOCK(pl)) - GAMEP_sockdist(AREA_SOCKS(GAME_cur_area), C_SOCK(c)))
                      + 25.0f) / 10.0f + 1.0f;
        want *= g_race_scale;
        if (want < s->mult) { s->mult -= 0.01f; if (s->mult < want) s->mult = want; }
        else if (s->mult < want) { s->mult += 0.01f; if (want < s->mult) s->mult = want; }
        if (1.3f < s->mult) s->mult = 1.3f; else if (s->mult < 0.5f) s->mult = 0.5f;
        tg[0] += sock_lat(c) * 0.5f + sock_lat(pl) * (1.0f - 0.5f);
        s->fire_t += GAME_dt;
        if (1.0f < s->fire_t) {
            /* LSW1 throws here too (same 0x214280 call as seb_throw); no podrace creature runs sebulba.scp */
            s->fire_t = 0.0f;
        }
    }
    moveto(cr, tg);
    return 0;
}

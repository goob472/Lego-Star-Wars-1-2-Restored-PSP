/* lsw1_jedib.c - Jedi_B (area 262; LSW1 area 73, the Geonosis arena), LSW1's per-area code ported in full.
 * LSW1: start 0x2482a8, init 0x2487b0, frame 0x249460 (state 0 0x248d30 -> spawners 0x3c5930 {0x248e28 x3,
 * 0x249008 x3, 0x2491b8}; state 1 0x249238 -> 0x3c5950 {0x2492a8 x3, 0x2492ec x3, 0x2493ec}), on-dead 0x248ae8,
 * point validator 0x2480d0, hud 0x249e38 (0x3c59a0 {0x249ea8 x3, 0x249f50 x3, 0x249f6c}), data 0x360a80..0x360bbc.
 * Spec, PSP mapping and memory-only tests: work/lsw1_areacode/port_jedib_hud.md. Hooked from lsw1_area_ep2.c:
 *   lsw1_a262_start -> l1j_start, _init -> l1j_init, _frame -> l1j_frame, _hud -> l1j_hud.
 *
 * Phases (Phase var 1..5, 7; 6 is skipped: 6 -> 7):
 *  P1-3 seven droids at locators phase<P>_1..7 (script phase_droids); when all are dead the script frees the
 *       prisoner (Padme / Anakin / Obi-Wan) and sets PhaseComplete = 1.
 *  P4-5 six "objective" droids: six generic battle points become BattleDroid_Security (P5: 3 Security + 3
 *       SuperBattleDroid); kill one of each assigned type to finish; 5 s without such a kill sends one of them after
 *       the player (hunt). level.scp brings extra Arrival droids through the main gate (not counted).
 *  P7   Jango (level.scp, after ep2_jedibattle_midtro); dead -> 0.1 s -> story Jedi_Outro (263) / free play end.
 * Always: a background battle of up to 256 generic points (generic Jedi "bob" vs Geonosians / Geonosian droids;
 * in story the first two ring points are Luminara and Shaak Ti) streamed in just outside the camera's side planes;
 * prisoners pinned to their pillars while Restrain<Name> == 1; free-play prisoners spawned on the visible pillar
 * part; column_01..04 stacked in order -> minikit 9. */
#include "bh.h"
#include "lsw1_area.h"
#include "lsw1_hud.h"

extern char GAMEL1H_ground_y[], GAMEL1H_roty[], GAMEL1H_special_pos[], GAMEL1H_nav_link[];
extern volatile float GAMEL1H_plane_a[6], GAMEL1H_plane_b[6];     /* point[3], inward normal[3] */
extern volatile u32 GAMEL1H_rng_state;
extern u8 *volatile GAMEL1_pchar[2];                              /* controlled chars (LSW1 0x35f4f0/f4) */
extern u8 *volatile GAMEL1S_players8[8];                          /* 0x2498dc = LSW1 0x35f4d0[8] party slots */
void *memset(void *, int, unsigned);

/* ---- PSP character fields (LSW1 offset) ---- */
#define C_POS(c)      ((volatile float *)((u8 *)(c) + 0x6c))   /* +0x68 */
#define C_OPOS(c)     ((volatile float *)((u8 *)(c) + 0x90))   /* +0x8c (x +0x90, z +0x98) */
#define C_DEF(c)      (*(u8 *volatile *)((u8 *)(c) + 0x64))    /* +0x64 character definition */
#define C_YAW(c)      (*(volatile u16 *)((u8 *)(c) + 0x28a))   /* +0x276 */
#define C_SLOT(c)     (*(volatile u8 *)((u8 *)(c) + 0x29d))    /* +0x288 char slot (bit index of the masks) */
#define C_TARGET(c)   (*(u8 *volatile *)((u8 *)(c) + 0x378))   /* +0x2f0 char to attack */
#define C_AI(c)       (*(u8 *volatile *)((u8 *)(c) + 4))       /* +4 AI block; +0xc0 current target (+0x58) */
#define C_FL20C(c)    (*(volatile u32 *)((u8 *)(c) + 0x20c))   /* +0x204 (+0x200 bit 39 = 0x80) */
#define C_FLDCC(c)    (*(volatile u32 *)((u8 *)(c) + 0xdcc))   /* +0xf00 low word */
#define C_FLDD0(c)    (*(volatile u32 *)((u8 *)(c) + 0xdd0))   /* +0xf04 (+0xf00 bit 45 = 0x2000) */
#define C_IGN_LO(c)   (*(volatile u32 *)((u8 *)(c) + 0xda0))   /* +0x638 u64 "do not target" char-slot mask */
#define C_IGN_HI(c)   (*(volatile u32 *)((u8 *)(c) + 0xda4))
u32 lsw1_jedi_look(void);                                      /* lsw1_look.c: parts and sabre colour */
#define C_LOOK(c)     (*(volatile u32 *)((u8 *)(c) + 0xf08))   /* +0x103c generic-Jedi look bits */
#define C_TYPE(c)     (*(volatile s16 *)((u8 *)(c) + 0xf22))   /* +0x1050 */

/* ---- LSW1 data (0x360b40..0x360bbc) ---- */
#define JB_SEED   0x11        /* 0x360b40 */
#define JB_RMIN   1           /* 0x360b48 ring points per centre: 1 + rand % (3 - 1) */
#define JB_RMAX   3           /* 0x360b4c */
#define JB_RAD    8.0f        /* 0x360b50 arena radius */
#define JB_OUT    9.0f        /* 0x360b54 players beyond this radius are ignored by the generic droids */
#define JB_RIN    3.0f        /* 0x360b58 inner radius */
#define JB_JIT    0.5f        /* 0x360b64 jitter */
#define JB_RING   0.5f        /* 0x360b68 ring offset (z) */
#define JB_STEP   2.0f        /* 0x360b6c grid step */
static const float jb_roff[3][3] = { { 0.1f, -0.1f, -0.1f }, { -0.1f, -0.1f, -0.1f }, { -0.1f, -0.1f, 0.1f } }; /* 0x360b78 */
static const u16 jb_ryaw[3] = { 0x6000, 0xa000, 0xe000 };                                                    /* 0x360ba0 */
static const char *const jb_rname[3] = { "PadmeClawed", "anakin_padawan", "obiwankenobi_jedimaster" };      /* 0x360bb0: 0x16, 0xd, 5 */
static const char *const jb_rvar[3] = { "RestrainPadme", "RestrainAnakin", "RestrainObiWan" };
#define D_ "destroyer"
#define S_ "BattleDroid_Security"
#define B_ "SuperBattleDroid"
static const char *const jb_tab[3][7] = {                                   /* 0x360a80 / 0x360ac0 / 0x360b00 */
    { D_, D_, S_, S_, S_, S_, S_ }, { D_, D_, B_, B_, B_, B_, B_ }, { B_, B_, D_, D_, D_, D_, D_ } };
#undef D_
#undef S_
#undef B_

/* ---- state (LSW1 block 0x550dd0, 0x5fd8 bytes) ---- */
typedef struct jb_gp {         /* generic point, LSW1 record 0x5c */
    float pos[3];              /* +0x00 spawn position (moved to where the char was when culled) */
    s32 yaw;                   /* +0x0c */
    s32 type;                  /* +0x10 PSP char id, -1 = choose on spawn */
    u8 *chr;                   /* +0x14 */
    struct jb_gp *link;        /* +0x18 ring point <-> its centre */
    u8 loc[0x3c];              /* +0x1c locator (PSP layout: +0x10 pos, +0x1c yaw, +0x20 nav info) */
    u32 look;                  /* +0x54 Jedi look */
    u32 flags;                 /* +0x58: 1 died once, 2 ring point, 4 look flag, 8 objective, 0x10 hunting */
} jb_gp;
#define JB_NGP 256
jb_gp jb_gp_[JB_NGP]; int jb_ngp;                   /* global: test reads (blob map) */
__attribute__((noinline)) static jb_gp *gp_at(int i) { return &jb_gp_[i]; }

#define JB_MAX 8
typedef struct { u8 *chr, *loc; u32 type; s8 st; } jb_obj;   /* P1-3; st: 1 pending, 2 alive, 3 dead */
jb_obj jb_o[JB_MAX]; int jb_n, jb_left_n;
s16 jb_phase, jb_state; float jb_t, jb_hunt_t; static float jb_pend_t;
s32 jb_objtype[6]; u8 jb_killed[6];                  /* 0x556d7c / 0x556d88 */
static u32 jb_seed, jb_frs;                                          /* 0x556cc0; LSW1 0x33be50 */
u32 jb_mask_lo, jb_mask_hi;                                   /* 0x556d98 */
static u32 jb_story_lum;                                             /* 0x556da0: 1 Luminara, 2 Shaak Ti given */
static u8 *jb_v_phase, *jb_v_done, *jb_v_left, *jb_v_res[3];
u8 *jb_resc[3], *jb_jango;
static u32 jb_ph[3][4][3];                                           /* pillar<N>_01a/_01b/_01c/_01ba handles */
static u8 *jb_col[4];                                                /* column_01..04 */
static u32 t_jedi, t_lum, t_shaak, t_gdroid, t_geo, t_sec, t_sbd, t_dest, t_jarjar;

/* ---- helpers ---- */
static float jb_rnd01(u32 *s)            /* LSW1 0x10ed40 / 0x10ecc8 */
{
    union { u32 u; float f; } v;
    *s = *s * 0x19660d + 0x3c6ef35f;
    v.u = (*s & 0x7fffff) | 0x3f800000;
    return v.f - 1.0f;
}
static s32 jb_rndi(u32 *s) { *s = *s * 0x19660d + 0x3c6ef35f; return (s32)*s; }   /* LSW1 0x10ee10 */
static s32 jb_grand(void)                /* LSW1 0x10ee90(0) = PSP 0xfe20(0) on the game's global state */
{
    s32 v = (s32)(GAMEL1H_rng_state ^ 0x75bd924), x;
    x = (v % 0x1f31d) * 0x41a7 - (v / 0x1f31d) * 0xb14;
    if (x < 0) x += 0x7fffffff;
    GAMEL1H_rng_state = (u32)x ^ 0x75bd924;
    return (s32)GAMEL1H_rng_state;
}
static float jb_sqrt(float x)
{
    union { float f; u32 u; } v; float y; int i;
    if (!(x > 0.0f)) return 0.0f;
    v.f = x; v.u = 0x1fbd1df5 + (v.u >> 1); y = v.f;
    for (i = 0; i < 4; i++) y = 0.5f * (y + x / y);
    return y;
}
static s32 jb_angadd(s32 a, s32 b) { u32 u = (u32)(a + b) & 0xffff; return u > 0x7fff ? (s32)u - 0x10000 : (s32)u; }  /* 0x10d918 */
static void jb_roty(float *out, const float *in, s32 ang)          /* LSW1 0x10a138 -> PSP 0xacc4 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)out; a.i[1] = (u32)in; a.i[2] = (u32)ang & 0xffff;
    bh_call((void *)GAMEL1H_roty, &a, &r);
}
static float jb_ground(const float *p)                               /* LSW1 0x19dd60(0, 5.0, p, 0) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 5.0f; a.i[0] = 0; a.i[1] = (u32)p; a.i[2] = 0;
    bh_call((void *)GAMEL1H_ground_y, &a, &r);
    return r.f0;
}
static void jb_remove(u8 *c)                                         /* LSW1 0x257b40 -> PSP 0x13284c */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)c;
    bh_call((void *)GAMEL1_char_remove, &a, &r);
}
/* LSW1 0x257468(r, p, plane): 1 = p lies at least r outside the plane (normals point into the view) */
static int jb_off(float r, const volatile float *p, const volatile float *pl)
{
    float d = (p[0] + r * pl[3] - pl[0]) * pl[3] + (p[1] + r * pl[4] - pl[1]) * pl[4] + (p[2] + r * pl[5] - pl[2]) * pl[5];
    return !(d > 0.0f);
}
static int jb_offscreen(float r, const volatile float *p) { return jb_off(r, p, GAMEL1H_plane_a) || jb_off(r, p, GAMEL1H_plane_b); }
static void jb_bit(u8 *c, u32 *lo, u32 *hi)
{
    u32 s = C_SLOT(c);
    if (s < 32) *lo |= 1u << s; else if (s < 64) *hi |= 1u << (s - 32);
}

/* ---- AI-nav location, LSW1 0x20f038(ter, pos, info, nav 0, n 0xff) ----
 * info = locator +0x20 (0x18 bytes, same layout on both: +0 nav, +4 link, +8 u8 side, +0xc u16 round-robin cell,
 * PSP +0xe u16 flags bit 0 "on nav" = LSW1 u32 +0xc bit 0x10000; PSP 0xd79e4 uses it at loc-state +0x13c..+0x150).
 * ter +0xc -> nav header (first byte != 0, +8 nav); nav +0x10 u8 cell count, cells nav +0x7c (LSW1 +0x78) stride 0x58,
 * cell +0x28 u8 link count, +0x30 link* list; link +0x10/+0x11 u8 cell indices (LSW1 link[0]/[1]).
 * The per-link test LSW1 0x20e6d8 is PSP 0xd8a20 (same capsule math; 0xd9908 calls it exactly like LSW1 0x20f8f8
 * calls 0x20e6d8). LSW1 passes a cleared 0x1fe0-byte visited-link bitset (param 11); the PSP replaced that with a
 * stamp (stack arg 2), so the bitset is kept here and 0xd8a20 is called with the stamp off. */
static u8 jb_navbits[0x2000];          /* LSW1 stack bitset 0x1fe0 (+0x20: index can reach 255 * 0x20 + 31) */
static int jb_navlink(u8 *ter, float *pos, u8 *nav, u8 *link, u8 *info)   /* LSW1 0x20e6d8(0.0, .., 1, 0, 0xff, 0xff, info, bits) */
{
    u32 c0 = link[0x10], c1 = link[0x11];
    u8 *q = &jb_navbits[c1 * 0x20 + (c0 >> 3)];
    bh_args a = BH_ARGS0; bh_ret r;
    if (*q >> (c0 & 7) & 1) return 0;
    *q |= (u8)(1u << (c0 & 7));
    jb_navbits[c0 * 0x20 + (c1 >> 3)] |= (u8)(1u << (c1 & 7));
    a.f[0] = 0.0f;
    a.i[0] = (u32)ter; a.i[1] = (u32)pos; a.i[2] = (u32)nav; a.i[3] = (u32)link;
    a.i[4] = 1; a.i[5] = 0; a.i[6] = 0xff; a.i[7] = 0xff;
    a.stk[0] = (u32)info; a.stk[1] = 0;
    bh_call((void *)GAMEL1H_nav_link, &a, &r);
    return r.v0 != 0;
}
static int jb_navcell(u8 *ter, float *pos, u8 *nav, u8 *cell, u8 *skip, u8 *info)
{
    u32 k, n = cell[0x28];
    for (k = 0; k < n; k++) {
        u8 *l = (*(u8 **volatile *)(cell + 0x30))[k];
        if (l != skip && jb_navlink(ter, pos, nav, l, info)) return 1;
    }
    return 0;
}
static void jb_navloc(u8 *ter, float *pos, u8 *info, u8 *nav, u32 n)    /* LSW1 0x20f038 */
{
    u8 *hdr, *link, *cells; u32 cnt;
    memset(jb_navbits, 0, sizeof(jb_navbits));
    *(volatile u16 *)(info + 0xe) &= (u16)~1u;
    if (!ter || !(hdr = *(u8 *volatile *)(ter + 0xc)) || !*hdr) return;
    if (!nav) nav = *(u8 *volatile *)(hdr + 8);
    if (*(u8 **)info == nav) link = *(u8 **)(info + 4);
    else { *(u8 **)info = nav; *(u8 **)(info + 4) = 0; *(u16 *)(info + 0xc) = 0; link = 0; }
    cells = *(u8 *volatile *)(nav + 0x7c);
    if (link) {
        if (jb_navlink(ter, pos, nav, link, info)) return;
        if (jb_navcell(ter, pos, nav, cells + link[0x10 + info[8]] * 0x58, link, info)) return;
        if (jb_navcell(ter, pos, nav, cells + link[0x10 + (info[8] == 0)] * 0x58, link, info)) return;
    }
    cnt = nav[0x10];
    if (cnt < n) n = cnt;
    for (; n; n--) {
        u16 *ix = (u16 *)(info + 0xc);
        if (jb_navcell(ter, pos, nav, cells + *ix * 0x58, 0, info)) return;
        *ix = (u16)((*ix + 1) % cnt);
    }
}

/* LSW1 0x2480d0: push p out of the terrain's dynamic cylinders, accept it inside radius r when it lies on the AI
 * nav (0x20f038 -> info flag), ground snapped, and fill the point's locator (pos, yaw, nav info). */
static int jb_valid(float r, float *p, s32 yaw, u8 *loc)
{
    u8 *ter = GAME_cur_area ? *(u8 *volatile *)(GAME_cur_area + 0x26c) : 0;
    float y;
    if (ter) {
        s32 i, n = *(volatile s32 *)(ter + 0x1370);
        u8 *l = *(u8 *volatile *)(ter + 0x1374);
        for (i = 0; l && i < n; i++) {
            float *c = (float *)(l + i * 0x58);                     /* LSW1 stride 0x3c, PSP 0x58 (0xdd2ac) */
            if (c[3] != 0.0f) {
                float R = c[3] + 1.0f, dx = p[0] - c[0], dz = p[2] - c[2], d2 = dx * dx + dz * dz;
                if (d2 < R * R) { float f = 0.0f < d2 ? R / jb_sqrt(d2) : 0.0f; p[0] = c[0] + dx * f; p[2] = c[2] + dz * f; break; }
            }
        }
    }
    memset(loc, 0, 0x3c);
    if (!(p[0] * p[0] + p[2] * p[2] < r * r)) return 0;
    y = jb_ground(p);
    if (y != 2e6f) p[1] = y;
    jb_navloc(ter, p, (u8 *)L1_LOC_INFO(loc), 0, 0xff);
    if (!(*(volatile u16 *)((u8 *)L1_LOC_INFO(loc) + 0xe) & 1)) return 0;
    L1_LOC_POS(loc)[0] = p[0]; L1_LOC_POS(loc)[1] = p[1]; L1_LOC_POS(loc)[2] = p[2];
    L1_LOC_YAW(loc) = (u32)yaw;
    return 1;
}

static void jb_types(void)
{
    t_jedi = l1_type_id("bob"); t_lum = l1_type_id("luminara"); t_shaak = l1_type_id("shaakti");
    t_gdroid = l1_type_id("BattleDroid_Geonosian"); t_geo = l1_type_id("Geonosian");
    t_sec = l1_type_id("BattleDroid_Security"); t_sbd = l1_type_id("SuperBattleDroid"); t_dest = l1_type_id("destroyer");
    t_jarjar = l1_type_id("jarjarbinks");
}
/* type for a point that has none (frame 0x249c18 / on-dead 0x248c40): centre -> generic Jedi; ring -> story: Luminara,
 * then Shaak Ti (once each per init), then Geonosian droid / Geonosian 50:50 */
static s32 jb_pick_type(jb_gp *g)
{
    if (!(g->flags & 2)) return (s32)t_jedi;
    if (!GAME_freeplay) {
        if (!(jb_story_lum & 1)) { jb_story_lum |= 1; return (s32)t_lum; }
        if (!(jb_story_lum & 2)) { jb_story_lum |= 2; return (s32)t_shaak; }
    }
    return jb_rnd01(&jb_frs) < 0.5f ? (s32)t_gdroid : (s32)t_geo;
}

/* ---- LSW1 0x248ae8: death callback (char +0xed0 -> PSP +0xd90, called once by the game) ---- */
static void jb_on_dead(u8 *c)
{
    int i, k;
    if (!c) return;
    for (i = 0; i < jb_n; i++) if (jb_o[i].chr == c) {
        jb_o[i].chr = 0; jb_o[i].st = 3;
        for (k = 0, jb_left_n = 0; k < jb_n; k++) if (jb_o[k].st == 1 || jb_o[k].st == 2) jb_left_n++;
        return;
    }
    for (i = 0; i < jb_ngp; i++) {
        jb_gp *g = gp_at(i);
        if (g->chr != c) continue;
        for (k = 0; k < 6; k++) if (jb_objtype[k] == g->type && !jb_killed[k]) { jb_killed[k] = 1; jb_hunt_t = 0.0f; break; }
        g->flags |= 1; g->chr = 0; g->flags &= ~0x18u;
        g->type = jb_pick_type(g);
        g->look = 0; g->flags &= ~0x1cu;
        return;
    }
}

/* ---- start (LSW1 +0x10 0x2482a8): build the generic points ---- */
void l1j_start(u8 *area)
{
    float x, z, p[3], off[3], f, d2, y; s32 yaw, a, rot, n, k; u8 loc[0x3c]; jb_gp *c, *g;
    memset(jb_gp_, 0, sizeof(jb_gp_)); jb_ngp = 0;
    jb_phase = 0; jb_state = 0; jb_t = 0.0f; jb_n = 0; jb_left_n = 0; jb_hunt_t = 0.0f;
    memset(jb_o, 0, sizeof(jb_o)); memset(jb_objtype, 0, sizeof(jb_objtype)); memset(jb_killed, 0, sizeof(jb_killed));
    jb_story_lum = 0; jb_jango = 0;
    jb_types();
    jb_seed = JB_SEED; jb_frs = 0x5eed1u + (u32)(GAME_dt * 1e6f);
    for (x = -JB_RAD; x <= JB_RAD; x += JB_STEP)
        for (z = -JB_RAD; z <= JB_RAD; z += JB_STEP) {
            f = jb_rnd01(&jb_seed); p[1] = 0.0f; p[0] = x + (JB_JIT - (JB_JIT + JB_JIT) * f);
            f = jb_rnd01(&jb_seed); p[2] = z + (JB_JIT - (JB_JIT + JB_JIT) * f);
            d2 = p[0] * p[0] + p[2] * p[2];
            if (!(d2 < JB_RAD * JB_RAD && JB_RIN * JB_RIN < d2)) continue;
            y = jb_ground(p); if (y != 2e6f) p[1] = y;
            yaw = jb_rndi(&jb_seed);
            if (!jb_valid(JB_RAD, p, yaw, loc) || jb_ngp >= JB_NGP) continue;
            c = gp_at(jb_ngp++);
            c->pos[0] = p[0]; c->pos[1] = p[1]; c->pos[2] = p[2];
            { int q; for (q = 0; q < 0x3c; q++) c->loc[q] = loc[q]; }
            c->flags &= ~2u;
            off[0] = 0.0f; off[1] = 0.0f; off[2] = JB_RING;
            a = jb_rndi(&jb_seed);
            rot = jb_rndi(&jb_seed);
            jb_roty(off, off, rot);
            n = JB_RMIN + jb_rndi(&jb_seed) % (JB_RMAX - JB_RMIN);       /* signed %, can be 0 */
            for (k = 0; k < n && jb_ngp < JB_NGP; k++) {
                if (k) a = jb_angadd(a, 0x10000 / n);
                jb_roty(p, off, a);
                p[0] += c->pos[0]; p[1] += c->pos[1]; p[2] += c->pos[2];
                if (!jb_valid(JB_RAD, p, a, loc)) continue;
                g = gp_at(jb_ngp++);
                g->flags |= 2;
                g->pos[0] = p[0]; g->pos[1] = p[1]; g->pos[2] = p[2];
                { int q; for (q = 0; q < 0x3c; q++) g->loc[q] = loc[q]; }
                g->yaw = a; g->link = c; c->link = g;
            }
        }
    {
        static const char *const cn[4] = { "column_01", "column_02", "column_03", "column_04" };
        l1_find_specials(area, jb_col, cn, 4);
    }
}

/* ---- init (LSW1 +0x14 0x2487b0) ---- */
void l1j_init(u8 *area)
{
    int i, k;
    for (i = 0; i < jb_ngp; i++) { jb_gp *g = gp_at(i); g->look = 0; g->chr = 0; g->type = -1; g->flags &= ~0x19u; }
    for (i = 0; i < jb_n; i++) if (jb_o[i].st == 2) { jb_o[i].chr = 0; jb_o[i].st = 1; }   /* port: respawned */
    GAMEL1_remove_spawned();                                                              /* 0x230b00 */
    jb_types();
    for (i = 0; i < 3; i++) {
        static const char *const part[4] = { "_01a", "_01b", "_01c", "_01ba" };
        char nm[16];
        for (k = 0; k < 4; k++) {
            const char *s = part[k]; int j = 0;
            nm[j++] = 'p'; nm[j++] = 'i'; nm[j++] = 'l'; nm[j++] = 'l'; nm[j++] = 'a'; nm[j++] = 'r';
            nm[j++] = (char)('1' + i);
            while (*s) nm[j++] = *s++;
            nm[j] = 0;
            jb_ph[i][k][0] = jb_ph[i][k][1] = jb_ph[i][k][2] = 0;
            GAMEL1_special_obj(*(u8 **)(area + 0x144), jb_ph[i][k], nm, 1);              /* 0x114bd8 */
        }
        jb_resc[i] = 0;
        jb_v_res[i] = GAMEL1_var_get(GAMEL1_var_ctx, jb_rvar[i], 0);
    }
    jb_v_phase = GAMEL1_var_get(GAMEL1_var_ctx, "Phase", 0);
    jb_v_done = GAMEL1_var_get(GAMEL1_var_ctx, "PhaseComplete", 0);
    jb_v_left = GAMEL1_var_get(GAMEL1_var_ctx, "ObjectivesLeft", 0);
    jb_jango = 0;
    jb_story_lum = 0;
}

/* special object shown (LSW1 0x114e00; PSP setter 0x15f78 writes the same bits) and its position (0x114ee8) */
static int jb_shown(const u32 *h)
{
    if (!h[0]) return 0;
    if (h[1]) return (*(volatile u32 *)(*(u8 *volatile *)((u8 *)h[1] + 0x40) + 0x44) & 1) != 0;
    if (h[2]) return (*(volatile u32 *)((u8 *)h[2] + 0xb8) & 2) != 0;
    return 0;
}
static float *jb_spos(u32 *h)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)h;
    bh_call((void *)GAMEL1H_special_pos, &a, &r);
    return (float *)r.v0;
}

/* ---- P1-3 objectives (0x248e28) ---- */
static void jb_try(jb_obj *o)
{
    u8 *c = l1_spawn_ai(o->type, L1_LOC_POS(o->loc), L1_LOC_YAW(o->loc), "phase_droids", L1_LOC_INFO(o->loc), 0);
    if (!c) return;
    o->chr = c; o->st = 2;
    L1_CHAR_LOCATOR(c) = o->loc;
    C_FLDCC(c) |= 0x00100000;                       /* LSW1 +0xf00 bit 27 "target only the players" = PSP +0xdcc & 0x100000 (audit; 0x8000000 is PrefersPlayers) */
    L1_CHAR_ONDEAD(c) = jb_on_dead;
}
static __attribute__((noinline)) void jb_spawn_p13(int p)
{
    int i;
    char nm[10] = { 'p', 'h', 'a', 's', 'e', 0, '_', 0, 0, 0 };
    jb_n = 0; jb_pend_t = 0.0f;
    for (i = 0; i < 7 && jb_n < JB_MAX; i++) {
        jb_obj *o = &jb_o[jb_n];
        nm[5] = (char)('0' + p); nm[7] = (char)('1' + i);
        o->loc = l1_locator(nm);
        if (!o->loc) continue;
        o->type = l1_type_id(jb_tab[p - 1][i]); o->chr = 0; o->st = 1;
        jb_n++;
        jb_try(o);
    }
    jb_left_n = jb_n;
}
/* ---- P4-6 objective assignment (0x249008) ---- */
static __attribute__((noinline)) void jb_assign_p46(int p)
{
    int i, s, k;
    memset(jb_killed, 0, sizeof(jb_killed));
    for (i = 0; i < jb_ngp; i++) gp_at(i)->flags &= ~0x18u;
    if (jb_ngp <= 0) return;
    for (s = 0; s < 6; s++) {
        s32 ty; int guard = 0; jb_gp *g;
        k = jb_grand() % jb_ngp;
        if (p == 4) ty = (s32)t_sec;
        else if (p == 5) ty = s <= 2 ? (s32)t_sec : (s32)t_sbd;
        else ty = s <= 2 ? (s32)t_dest : (s32)t_sbd;
        for (;;) {                                  /* next free ring point whose type differs */
            g = gp_at(k);
            if (!(g->flags & 8) && (g->flags & 2) && g->type != ty) break;
            k++; if (k >= jb_ngp) k = 0;
            if (++guard > JB_NGP) { g = 0; break; }  /* port guard: LSW1 would spin forever */
        }
        if (!g) continue;
        if (g->chr) { jb_remove(g->chr); g->chr = 0; g->flags &= ~1u; }
        g->type = ty;
        jb_objtype[s] = ty;
        g->flags |= 8;
    }
    jb_hunt_t = 0.0f;
}

static void jb_retry(void)                         /* port addition: failed P1-3 spawns retried for 5 s */
{
    int i;
    jb_pend_t += GAME_dt;
    for (i = 0; i < jb_n; i++) if (jb_o[i].st == 1) {
        if (jb_pend_t > 5.0f) { jb_o[i].st = 3; } else jb_try(&jb_o[i]);
    }
    for (i = 0, jb_left_n = 0; i < jb_n; i++) if (jb_o[i].st == 1 || jb_o[i].st == 2) jb_left_n++;
}

/* ---- hunt target (frame 0x2498cc..0x249950): free roaming, attack player 1, else player 2 ---- */
static int jb_battle_type(u8 *c) { s32 t = C_TYPE(c); return t >= 62 && t <= 65; }
static int jb_huntable(u8 *hunter, u8 *p, u8 *ptype_src)
{
    u8 *d = C_DEF(p);
    if (d && (*(volatile u32 *)(d + 4) & 0x80000)) return 0;          /* LSW1 def+4 & 0x800000 (PSP 0x1af190) */
    if (C_TYPE(ptype_src) == (s16)t_jarjar && !(C_FL20C(ptype_src) & 0x80)) return 0;   /* LSW1 type 9, bit 39 */
    /* LSW1: skipped when both defs' +0xc9 == 5 (variant=battle). PSP keeps the variant at def2+0x114 but only sets it
     * on plain battledroid.txt, so the battle droid types 62..65 are tested by id (audit). */
    if (hunter && jb_battle_type(hunter) && jb_battle_type(ptype_src)) return 0;
    return 1;
}
static void jb_hunt(u8 *c)
{
    u8 *p1 = GAMEL1_pchar[0], *p2 = GAMEL1_pchar[1], *pick = 0;
    L1_CHAR_LOCATOR(c) = 0;
    if (p1 && jb_huntable(c, p1, p1)) pick = p1;
    else {
        if (p1 && C_TARGET(c) == p1) C_TARGET(c) = 0;
        if (p2) {
            if (jb_huntable(c, p2, p1)) pick = p2;                      /* LSW1 tests player 1's type here (sic) */
            else if (C_TARGET(c) == p2) C_TARGET(c) = 0;
        }
    }
    if (pick) C_TARGET(c) = pick;
}

/* ---- the generic battle (frame 0x249830..0x249df8) ---- */
static __attribute__((noinline)) void jb_generic(void)
{
    int i;
    for (i = 0; i < jb_ngp; i++) {
        jb_gp *g = gp_at(i); u8 *c = g->chr;
        if (!c) {
            float sp[3]; s32 ty;
            if (!(g->flags & 0x10) && (jb_offscreen(1.5f, g->pos))) continue;   /* only near / inside the view */
            sp[0] = g->pos[0]; sp[1] = g->pos[1]; sp[2] = g->pos[2];
            if ((g->flags & 1) && !jb_offscreen(0.5f, g->pos)) jb_roty(sp, sp, 0x8000);   /* died: other side */
            if (g->type == -1) { g->type = jb_pick_type(g); g->look = 0; g->flags &= ~0x1cu; }
            ty = g->type;
            c = l1_spawn_ai((u32)ty, sp, (u32)g->yaw, "gen_bdroids", L1_LOC_INFO(g->loc), 0);   /* LSW1 locinfo rec+0x3c (= loc+0x20), t2 1 (= PSP 0) */
            g->chr = c;
            if (!c) continue;
            L1_CHAR_LOCATOR(c) = g->loc;
            L1_CHAR_ONDEAD(c) = jb_on_dead;
            if ((u32)ty == t_jedi) {
                if (g->look == 0) g->look = lsw1_jedi_look();           /* 0x227288: kept as long as the point stays a Jedi */
                C_LOOK(c) = g->look;
            }
        } else if (!(g->flags & 0x10)) {
            if (jb_offscreen(2.0f, C_POS(c)) && jb_offscreen(2.0f, L1_LOC_POS(g->loc))) {   /* cull */
                g->pos[0] = C_POS(c)[0]; g->pos[1] = C_POS(c)[1]; g->pos[2] = C_POS(c)[2];
                g->yaw = C_YAW(c);
                jb_remove(c);
                g->chr = 0;
                continue;
            }
            if (C_AI(c) && *(u8 *volatile *)(C_AI(c) + 0xc0) == 0 && g->link && g->link->chr)
                *(u8 *volatile *)(C_AI(c) + 0xc0) = g->link->chr;                     /* fight the partner */
        } else jb_hunt(c);
        c = g->chr;
        if (c && !(g->flags & 0x10)) { C_IGN_LO(c) |= jb_mask_lo; C_IGN_HI(c) |= jb_mask_hi; }
    }
}

/* ---- column minikit (LSW1 0x2b6d10(9)): column_01..04 stacked in order on one force stack -> group 9 ---- */
static __attribute__((noinline)) void jb_columns(u8 *area)
{
    u8 *d, *rec, *top, *o; s32 idx, ty; int n;
    if (GAMEL1_revealed[9] || !jb_col[0]) return;
    d = *(u8 *volatile *)(jb_col[0] + 0x40);                          /* LSW1 +0x3c */
    if (!d) return;
    idx = *(volatile s16 *)(d + 10);                                   /* LSW1 def +8 */
    ty = *(volatile s32 *)(d + 4);                                     /* LSW1 10, 0x14..0x18 = PSP 0x10..0x200 */
    if (idx < 0 || idx > 0x7f) return;
    if (ty != 0x10 && ty != 0x20 && ty != 0x40 && ty != 0x80 && ty != 0x100 && ty != 0x200) return;
    if (!*(u8 *volatile *)(area + 0x804)) return;                      /* LSW1 area+0x534 */
    rec = *(u8 *volatile *)(area + 0x804) + idx * 0x14;
    if (*(volatile u8 *)(rec + 3) == 0) return;
    top = *(u8 *volatile *)(rec + 8);
    n = (int)*(volatile u8 *)(rec + 1) - 1;
    if (top) {
        if (n < 0) goto reveal;
        if (top == jb_col[n]) {
            o = *(u8 *volatile *)(top + 0xa0);
            for (;;) {
                n--;
                if (!o) break;
                if (n < 0) goto reveal;
                if (o != jb_col[n]) break;
                o = *(u8 *volatile *)(o + 0xa0);
            }
        }
    }
    if (n >= 0) return;
reveal:
    GAMEL1_reveal(9);
}

/* ---- frame (LSW1 +0x18 0x249460) ---- */
void l1j_frame(u8 *area)
{
    int i, k;
    u8 *p1 = GAMEL1_pchar[0], *p2 = GAMEL1_pchar[1];
    /* prisoners: free play spawns them on the visible pillar part; Restrain<Name> == 1 pins them there */
    for (i = 0; i < 3; i++) {
        if (!jb_resc[i]) {
            if (GAME_freeplay) {
                for (k = 0; k < 4; k++) if (jb_shown(jb_ph[i][k])) {
                    float *pp = jb_spos(jb_ph[i][k]);
                    if (pp) jb_resc[i] = l1_spawn_ai(l1_type_id(jb_rname[i]), pp, 0, "FreePlay_Rescuee", 0, 0);
                }
            } else {                                /* story: the party member of that type (LSW1 0x248974 scans 0x35f4d0[8]); */
                int id = l1_type_id(jb_rname[i]);   /* lsw1_party_list_hook makes the prisoners party members (#126) */
                for (k = 0; k < 8; k++) {
                    u8 *c = GAMEL1S_players8[k];
                    if (c && (C_FL20C(c) & 1) && C_TYPE(c) == id) { jb_resc[i] = c; break; }
                }
            }
            if (!jb_resc[i]) continue;
        }
        if (L1_VAR(jb_v_res[i]) == 1.0f)
            for (k = 0; k < 4; k++) if (jb_shown(jb_ph[i][k])) {
                float *pp = jb_spos(jb_ph[i][k]); u8 *c = jb_resc[i], *b = (u8 *)c; float h; int j;
                if (!pp) continue;
                C_POS(c)[0] = pp[0] + jb_roff[i][0]; C_POS(c)[1] = pp[1] + jb_roff[i][1]; C_POS(c)[2] = pp[2] + jb_roff[i][2];
                C_YAW(c) = jb_ryaw[i];
                /* #125: LSW1 (0x2495a8) writes +0x68 only and its physics leaves the prisoner be. The PSP's pushes the pinned
                 * prisoner out of the pillar piece every ~0.5 s (+0x90 thrown 2.6 away at ~100/s, measured), and CameraCut
                 * FollowTgt follows +0x90 (0x1ced94), read after this area frame: the rescue shots shook. The physics copies
                 * are pinned as well: +0x90 = pin + half height (0x134004..0x134098), +0x9c / +0xa8 the previous-frame copies
                 * (0x1021bc), velocity +0x84..+0x8c zero. */
                h = (*(volatile float *)(b + 0xec0) + *(volatile float *)(b + 0xec4)) * *(volatile float *)(b + 0xb8) * 0.5f;
                for (j = 0; j < 3; j++) {
                    float v = C_POS(c)[j] + (j == 1 ? h : 0.0f);
                    ((volatile float *)(b + 0x9c))[j] = C_POS(c)[j];
                    ((volatile float *)(b + 0x90))[j] = v; ((volatile float *)(b + 0xa8))[j] = v;
                    ((volatile float *)(b + 0x84))[j] = 0.0f;
                }
            }
    }
    /* players the generic droids ignore */
    jb_mask_lo = jb_mask_hi = 0;
    if (jb_t < 4.0f) {
        if (p1) jb_bit(p1, &jb_mask_lo, &jb_mask_hi);
        if (p2) jb_bit(p2, &jb_mask_lo, &jb_mask_hi);
    } else if (jb_phase == 7) {
        if (jb_jango && p1) {
            if (!p2 || C_TARGET(jb_jango) != p2) jb_bit(p1, &jb_mask_lo, &jb_mask_hi);
            else jb_bit(p2, &jb_mask_lo, &jb_mask_hi);
        }
    } else {
        if (p1 && JB_OUT * JB_OUT < C_OPOS(p1)[0] * C_OPOS(p1)[0] + C_OPOS(p1)[2] * C_OPOS(p1)[2]) jb_bit(p1, &jb_mask_lo, &jb_mask_hi);
        if (p2 && JB_OUT * JB_OUT < C_OPOS(p2)[0] * C_OPOS(p2)[0] + C_OPOS(p2)[2] * C_OPOS(p2)[2]) jb_bit(p2, &jb_mask_lo, &jb_mask_hi);
    }
    /* phase state machine */
    if (jb_state == 0) {
        if (jb_phase + 1 < 4 || jb_t >= 3.0f) {
            jb_phase++; if (jb_phase == 6) jb_phase = 7;
            if (jb_phase <= 3) jb_spawn_p13(jb_phase);
            else if (jb_phase <= 6) jb_assign_p46(jb_phase);
            L1_VAR_SET(jb_v_phase, (float)jb_phase);
            L1_VAR_SET(jb_v_left, (float)(jb_left_n ? jb_n : 0));   /* LSW1 count 0x556cb2 */
            L1_VAR_SET(jb_v_done, 0.0f);
            jb_state = 1; jb_t = 0.0f;
        } else jb_t += GAME_dt;
    } else if (jb_state == 1) {
        int done = 0;
        jb_t += GAME_dt;
        if (jb_phase <= 3) {
            jb_retry();
            L1_VAR_SET(jb_v_left, (float)(jb_left_n ? jb_n : 0));   /* stays n, drops to 0 when all are dead */
            done = L1_VAR(jb_v_done) == 1.0f;
        } else if (jb_phase <= 6) {
            done = 1;
            for (k = 0; k < 6; k++) if (!jb_killed[k]) done = 0;
            jb_hunt_t += GAME_dt;
            if (jb_hunt_t > 5.0f) {
                int t = -1;
                for (k = 0; k < jb_ngp; k++) {
                    jb_gp *g = gp_at(k);
                    if (g->flags & 0x10) { t = -1; break; }
                    if (g->flags & 8) t = k;
                }
                if (t >= 0) gp_at(t)->flags |= 0x10;
                jb_hunt_t = 0.0f;
            }
        } else {
            if (!jb_jango) jb_jango = l1_char_find(L1_JANGO);          /* LSW1 0x25cea8(7, 1, 1) */
            if (jb_jango && L1_CHAR_DEAD(jb_jango)) done = 1;          /* +0x286 / hp +0x1061 */
        }
        if (done) { jb_state = 2; jb_t = 0.0f; }
    } else if (jb_state == 2) {
        if (jb_t < 0.1f) jb_t += GAME_dt;
        else {
            if (jb_phase > 6) l1_end_area(263);                         /* story idx 0x4a Jedi_Outro / 0x2412b0 */
            jb_state = 0; jb_t = 0.0f;
        }
    }
    jb_generic();
    jb_columns(area);
}

/* ---- hud (LSW1 +0x24 0x249e38), state 1 only ---- */
void l1j_hud(u8 *area)
{
    s16 ids[8]; u8 done[16]; int i, n;
    (void)area;
    if (jb_state != 1) return;
    memset(done, 0, sizeof(done));
    if (jb_phase >= 1 && jb_phase <= 3) {
        n = jb_left_n ? jb_n : 0;                    /* LSW1 count 0x556cb2: drops to 0 once all are dead */
        if (n) {
            if (n > 8) n = 8;
            for (i = 0; i < n; i++) { ids[i] = (s16)jb_o[i].type; done[i] = jb_o[i].st == 3 || !jb_o[i].chr; }
        } else {
            n = 1;
            ids[0] = (s16)l1_type_id(jb_rname[jb_phase - 1]);        /* 0x16 Padme, 0xd Anakin, 5 Obi-Wan */
        }
        l1_hud_icons(ids, done, n);
    } else if (jb_phase >= 4 && jb_phase <= 6) {
        for (i = 0; i < 6; i++) { ids[i] = (s16)jb_objtype[i]; done[i] = jb_killed[i]; }
        l1_hud_icons(ids, done, 6);
    } else if (jb_phase == 7) {
        if (jb_jango) l1_hud_hearts(jb_jango);
    }
}

/* CameraCut's "freeplay_not_party" (LSW1 0x2c5eb8; only this level's opening shot of Padme has it, LSW2 does not know it): in Free Play
 * the prisoner, not the one in the party. wrap 0x1ced7c, after the search for tgt_character: v0 = character */
extern u8 *volatile GAMEW_chars; extern volatile s32 GAMEW_nchars;
void lsw1_cut_target(u32 *regs)
{
    u8 *c = (u8 *)regs[W_V0], *o; int i, k;
    if (!c || !GAME_cur_area || *(volatile s32 *)(GAME_cur_area + 0x11c) != 262 || !GAME_freeplay) return;
    for (i = 0; i < GAMEW_nchars; i++) {
        o = GAMEW_chars + i * 0xf68;
        if (!(*(volatile u32 *)(o + 0x20c) & 1) || *(volatile s16 *)(o + 0xf64) != *(volatile s16 *)(c + 0xf64)) continue;
        for (k = 0; k < 8 && GAMEL1_players[k] != o; k++) ;
        if (k == 8) { regs[W_V0] = (u32)o; return; }
    }
}

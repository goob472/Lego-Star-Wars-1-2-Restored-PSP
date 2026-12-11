/* lsw1_statuskits.c - the models on LSW1's status screen.
 *
 *  Minikit page (4): LSW2's page draws the level's model from area+0x158 (loader 0x1de74c + 0x1de86c: chars\minikits\NAME)
 *  and lets the new pieces fly on. LSW1's chapters have no row there; their 17 models are on LSW2's disc all the same.
 *
 *  True Jedi pages (1 reached, 2 not reached): LSW1 shows its superkit there, one piece per chapter with True Jedi
 *  (draw 0x266684, update 0x2636c8..0x2639f4 and 0x2681a8, model draw 0x264200); LSW2 kept the page and its steps
 *  0, 1, 2, 3 and 6 but dropped the model and steps 4 and 5. Steps (results +0x9b, time +0x34, length +0x38):
 *    2 meter fills, model with "n/17" comes up from below     3 model grows to the middle    4 the new piece grows (1 s)
 *    5 it snaps on (0.4 s)     6 the model goes to the right corner, where it stays for the rest of the screen. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "lsw1_diner_info.h"

extern int  GAMED1_special_find(u32 scene, u32 *handle, const char *name, int warn);
extern float *GAMEK_special_mtx(u32 *h);
extern char GAMEX_scene_load[];                           /* 0x31650: scene (u32 *pool, end, path) */
extern char GAMES_kit_draw[];                             /* 0x14ad68: (f12 x, y, z, size, f16 size of a piece not yet on, f17 shake, a0 pieces, a1 results) */
extern char GAMES_text[], GAMEI_meter[];                  /* 0xc76a8; 0x13f444 */
extern float GAMEI_sin(int angle);
extern void GAMED1_sound(const char *name, float *pos);
extern u8  *volatile GAMES_area;                          /* 0x25c4a0: the area the kit draw reads its model from */
extern volatile s32 GAMES_on;                             /* 0x25e1cc pieces on the model   */
extern volatile u32 GAMES_fly;                            /* 0x25e1d0 (float) next piece: 1 = away, 0 = on */
extern volatile float GAMED1_dt, GAMES_meter_y, GAMES_meter_s;
extern volatile u32 GAMES_blink;                          /* 0x36ecc8 (float) */
extern volatile u8 GAMEF1_results[];

u8 *lsw1_rec_any(int level);
int lsw1_rec_tj(int level);
int lsw1_flow_is_lsw1(int lvl);/* lsw1_flow.c */

#define PIECE 0x68                                        /* handle[3], matrix +0xc, axis +0x64, number on this axis +0x67 */
#define SUPERKIT 17                                       /* row of the bonus chapter */
#define ROOM 0x180000                                     /* superkit scene 1.1 MB */
static const char *const dir_name[SUPERKIT] = {           /* chars\minikits, in the order of lsw1_doors */
    "mini_republic_cruiser", "mini_gungan_bongo", "mini_royal_starship", "mini_sebulba_pod", "mini_naboo_starfighter",
    "mini_sith_infiltrator", "mini_jedi_starfighter", "mini_droideka", "mini_gunship", "mini_atte", "mini_solar_sailor",
    "mini_dropship", "mini_emergency_ship", "mini_e3_jedi_starfighter", "mini_wookie_cat", "mini_e3_x_wing", "mini_v_wing" };
static const char axes[6][5] = { "NegX", "PosX", "NegY", "PosY", "NegZ", "PosZ" };

static u32 sk[3];                                         /* superkit: scene, pieces, how many */
static s32 sk_before, sk_after, sk_on;
static float sk_fly;

static int row_of_level(int level)
{
    int i;
    for (i = 0; i < SUPERKIT; i++) if (lsw1_doors[i].level == level) return i;
    return -1;
}
int lsw1_superkit_count(void)
{
    int i, n = 0;
    for (i = 0; i < SUPERKIT; i++) if (lsw1_rec_tj(lsw1_doors[i].level)) n++;
    return n;
}

/* ------------------------------------------------------------------------------------------ load */
static u32 load(u32 *pool, u32 end, const char *name)
{
    bh_args a = BH_ARGS0; bh_ret r; char path[96];
    GAMEI_sprintf(path, "chars\\minikits\\%s\\%s.gsc", name, name);
    *pool = (*pool + 3) & ~3u;
    a.i[0] = (u32)pool; a.i[1] = end; a.i[2] = (u32)path;
    bh_call(GAMEX_scene_load, &a, &r);
    return r.v0;
}
/* pieces of a scene in their order: "..._PosY_3" (LSW2's files, from 0) or "..._PosY_03" (LSW1's and the droideka, from 1) */
static int pieces(u32 scene, const char *model, int max, u32 *pool, u8 **out)
{
    int n, k, x, i, count[6], got = 0; char b[64]; u8 *p; float *m;
    if (!scene) return 0;
    *pool = (*pool + 3) & ~3u; *out = p = (u8 *)*pool;
    for (x = 0; x < 6; x++) count[x] = 0;
    for (n = 0; n < max; n++) for (x = 0; x < 6; x++) {
        GAMEI_sprintf(b, "%s_%s_", model, axes[x]);
        for (k = 0; b[k]; k++) ;
        b[k] = (char)('0' + n); b[k + 1] = 0;
        for (i = 0; i < PIECE; i += 4) *(volatile u32 *)(p + i) = 0;
        if (n > 9 || !GAMED1_special_find(scene, (u32 *)p, b, 0)) {
            b[k] = (char)('0' + (n + 1) / 10); b[k + 1] = (char)('0' + (n + 1) % 10); b[k + 2] = 0;
            if (!GAMED1_special_find(scene, (u32 *)p, b, 0)) continue;
        }
        if (!(m = GAMEK_special_mtx((u32 *)p))) continue;
        for (i = 0; i < 16; i++) ((volatile u32 *)(p + 0xc))[i] = ((volatile u32 *)m)[i];
        p[0x64] = (u8)x; p[0x67] = (u8)count[x]++;
        p += PIECE; got++;
        break;
    }
    *pool = (u32)p;
    return got;
}
/* wraps of area load 0x12f2dc `jal 0x1de74c`(kit, level, pool, end) and 0x12f2ec `jal 0x1de86c`(kit, pool, end): status areas only */
static s32 loading = -1;
void lsw1_kit_load(u32 *regs)
{
    u32 *kit = (u32 *)regs[4], *pool = (u32 *)regs[6], end = *(volatile u32 *)regs[7]; u8 *p = 0;
    int row = lsw1_flow_is_lsw1((int)regs[5]) ? row_of_level((int)regs[5]) : -1;
    sk[0] = sk[1] = sk[2] = 0; loading = row;
    if (row < 0) return;                                  /* LSW2's levels: the game's own loader */
    kit[0] = load(pool, end, dir_name[row]);
    kit[1] = 0; *((volatile u8 *)kit + 8) = 0; *((volatile u8 *)kit + 9) = 0xff;
    kit[3] = kit[4] = kit[5] = 0;
    /* the results are worked out before the area loads; a chapter that had True Jedi before gets neither of the two pages */
    if ((sk_after > sk_before || !lsw1_rec_tj((int)regs[5])) && end - *pool > ROOM) {
        sk[0] = load(pool, end, "mini_runner");
        sk[2] = (u32)pieces(sk[0], "mini_runner", 17, pool, &p);
        sk[1] = (u32)p;
    }
    regs[W_SKIP] = 1;
}
void lsw1_kit_pieces(u32 *regs)
{
    u32 *kit = (u32 *)regs[4], *pool = (u32 *)regs[5]; u8 *p = 0; int n;
    if (loading < 0) return;
    n = pieces(kit[0], loading == 7 ? "mini_droid" : dir_name[loading], 10, pool, &p);
    kit[1] = n ? (u32)p : 0; *((volatile u8 *)kit + 8) = (u8)n;
    regs[W_SKIP] = 1;
}

/* the page's loop over finished pages (0x14e9b8) reads the minikit count of the level straight from LSW2's records */
static u32 kits_of(u32 a0) { int l = (s8)GAMEF1_results[0xf4]; u8 *r = row_of_level(l) >= 0 ? lsw1_rec_any(l) : 0; return r ? (u32)r + 5 - 0x1a5 : a0; }
void lsw1_kit_count1(u32 *regs) { regs[4] = kits_of(regs[4]); }    /* 0x14e9d4 `lbu a0,0x1a5(a0)` */
void lsw1_kit_count2(u32 *regs) { regs[4] = kits_of(regs[4]); }    /* 0x14ea3c */

/* ------------------------------------------------------------------------------------------ draw */
void lsw1_superkit_before(void) { sk_before = lsw1_superkit_count(); sk_after = sk_before; }
void lsw1_superkit_after(void)  { sk_after = lsw1_superkit_count(); sk_on = sk_before; *(volatile u32 *)&sk_fly = 0x3f800000; }

typedef struct { float x, y, size, grow, shake; } view_t;
static u8 fake[0x9c];                                     /* the kit draw takes the number of pieces from results +0x98 */
static __attribute__((noinline)) void model(const view_t *v, int n)
{
    bh_args a = BH_ARGS0; bh_ret r; u8 *area = GAMES_area; volatile u32 *k = (volatile u32 *)(area + 0x158);
    u32 o0 = k[0], o1 = k[1], o2 = k[2], fly = GAMES_fly; s32 on = GAMES_on;
    if (!sk[0] || !sk[2] || n <= 0) return;
    k[0] = sk[0]; k[1] = sk[1]; k[2] = (o2 & ~0xffu) | sk[2]; GAMES_on = sk_on; GAMES_fly = *(volatile u32 *)&sk_fly;
    fake[0x98] = 17;
    a.f[0] = v->x; a.f[1] = v->y; a.f[2] = 1.1f; a.f[3] = v->size; a.f[4] = v->grow; a.f[5] = v->shake;
    a.i[0] = (u32)n; a.i[1] = (u32)fake;
    bh_call(GAMES_kit_draw, &a, &r);
    k[0] = o0; k[1] = o1; k[2] = o2; GAMES_on = on; GAMES_fly = fly;
}
static __attribute__((noinline)) void words(const char *s, const float *x, const float *y, float size, u32 g, u32 b, u32 alpha)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = *x; a.f[1] = *y; a.f[2] = 1.0f; a.f[3] = a.f[4] = a.f[5] = size;
    a.i[0] = (u32)s; a.i[2] = 255; a.i[3] = g; a.i[4] = b; a.i[5] = alpha;
    bh_call(GAMES_text, &a, &r);
}
static __attribute__((noinline)) int blink_angle(void)
{
    float t = *(volatile float *)&GAMES_blink;
    if (t > 0.25f) t = 0.0f;
    return (int)(t * 32768.0f + 16384.0f);
}
static __attribute__((noinline)) float blink_size(const float *s) { float v = *s < 0.0f ? -*s : *s; return 1.2f * (2.0f - v); }
static void question(const view_t *v, u32 alpha)          /* no piece yet */
{
    float s = GAMEI_sin(blink_angle()), y = v->y - 0.1f;
    words("?", &v->x, &y, blink_size(&s), 255, 255, alpha);
}
static void count_text(const view_t *v, int n, u32 alpha)
{
    char b[16]; float y = v->y - 0.3f;
    GAMEI_sprintf(b, "%i/%i", n, 17);
    words(b, &v->x, &y, 0.5f, 0, 127, alpha);
}
static __attribute__((noinline)) void full_meter(void)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[1] = GAMES_meter_y; a.f[2] = 1.0f; a.f[3] = GAMES_meter_s; a.i[0] = 100; a.i[1] = 100;
    bh_call(GAMEI_meter, &a, &r);
}
static __attribute__((noinline)) int part(const float *t, float len, int to)   /* t / len of an angle, 0..1 */
{
    float v = len > 0.0f ? *t / len : 1.0f;
    if (v > 1.0f) v = 1.0f;
    if (v < 0.0f) v = 0.0f;
    return (int)(v * (float)to);
}
static __attribute__((noinline)) void ease(float *e) { *e = 1.0f - (*e + 1.0f) * 0.5f; }          /* from a cosine */
static void eased(float *e, const float *t, float len) { *e = GAMEI_sin(part(t, len, 32768) + 16384); ease(e); }
static __attribute__((noinline)) float mix(float a, float b, const float *e) { return a + (b - a) * *e; }

static __attribute__((noinline)) int step4(float *t)      /* the update of LSW1's steps 4 and 5 */
{
    *t += GAMED1_dt;
    if (*t < 1.0f) return 0;
    *t = 0.0f;
    return 1;
}
static __attribute__((noinline)) int step5(float *t)      /* 0x2681a8 */
{
    float v = *t + GAMED1_dt;
    if (sk_on == sk_after) { *t = 0.0f; return 1; }
    if (v > 0.4f) { sk_fly = 1.0f; *t = 0.0f; sk_on++; return 0; }
    if (v > 0.05f && v <= 0.3f) sk_fly = (0.3f - v) / 0.25f;
    *t = v;
    return 0;
}
static __attribute__((noinline)) void shake5(view_t *v, const float *t) { if (*t > 0.3f) v->shake = (*t - 0.3f) / 0.1f; }
static __attribute__((noinline)) void set_view(view_t *v, float x, float y, float size) { v->x = x; v->y = y; v->size = size; v->grow = v->shake = 0.0f; }

/* 0x14c1f0 in the draw of pages 1 and 2 (displaced `lbu a1,0x9b(s7) ; mtc1 zero,f24`) */
void lsw1_superkit_page(u32 *regs)
{
    volatile u8 *res = GAMEF1_results; float *t = (float *)(GAMEF1_results + 0x34), e; view_t v; int step = res[0x9b], page = res[0xb4 + res[0x9a]];
    (void)regs;
    if (!sk[0] || (s8)res[0xf4] < 0) return;
    switch (step) {
    case 2:                                               /* 0x266790 */
        eased(&e, t, 1.0f); set_view(&v, 0.0f, mix(-1.75f, -0.5f, &e), 0.15f);
        if (sk_before > 0) model(&v, sk_before); else question(&v, 128);
        count_text(&v, sk_before, 128);
        break;
    case 3:                                               /* 0x266a08 */
        eased(&e, t, 1.0f); set_view(&v, 0.0f, mix(-0.5f, 0.0f, &e), mix(0.15f, 0.275f, &e));
        model(&v, sk_before);
        break;
    case 4:                                               /* 0x266c40: the new piece grows */
        set_view(&v, 0.0f, 0.0f, 0.275f);
        e = GAMEI_sin(part(t, 0.75f, 16384)); v.grow = mix(0.0f, 0.275f, &e);
        model(&v, sk_after); full_meter();
        if (step4(t)) { res[0x9b] = 5; *(volatile u32 *)(res + 0x38) = 0x3ecccccd; GAMED1_sound("Jp_Ana_Jump", 0); }
        break;
    case 5:                                               /* 0x266cfc: and snaps on */
        set_view(&v, 0.0f, 0.0f, 0.275f); v.grow = 0.275f; shake5(&v, t);
        model(&v, sk_after); full_meter();
        step = sk_on;
        if (step5(t)) { res[0x9b] = 6; *(volatile u32 *)(res + 0x38) = 0x3f800000; }
        else if (step != sk_on) GAMED1_sound("MK-Panel", 0);
        break;
    case 6:                                               /* 0x266da8 */
        eased(&e, t, 1.0f);
        if (page == 2) set_view(&v, mix(0.0f, 0.6f, &e), -0.5f, 0.15f);
        else set_view(&v, mix(0.0f, 0.6f, &e), mix(0.0f, -0.5f, &e), mix(0.275f, 0.15f, &e));
        v.grow = 1.0f;
        if (sk_after > 0) model(&v, sk_after); else question(&v, 128);
        break;
    default: ;
    }
}
/* 0x14975c end of step 3 of page 1 (`swc1 f24,0x38(s6) ; sb a0,0x9b(s6)`, a0 = 6): LSW1 goes on with step 4 when a piece is new */
void lsw1_superkit_step(u32 *regs) { if (sk[0] && sk_after > sk_before) regs[4] = 4; }

/* wrap of the title's text draw: "Superkit Piece" (LSW1) instead of "True Jedi - Story / Free Play" */
#define T_PIECE 1067
void lsw1_superkit_title(u32 *regs)
{
    int l = (s8)GAMEF1_results[0xf4];
    if (row_of_level(l) >= 0 && lsw1_flow_is_lsw1(l)) regs[4] = (u32)TEXT(T_PIECE);
}

/* 0x14e950 in the loop over finished pages (s3 = page, f20 = sine of the fade-in, sp+0x26c = alpha) */
void lsw1_superkit_stays(u32 *regs)
{
    view_t v; int page = (int)regs[19]; u32 alpha = *(volatile u32 *)(regs[29] + 0x26c) & 0xff;
    if ((page != 1 && page != 2) || !sk[0]) return;
    sk_on = sk_after;
    set_view(&v, 0.6f, -0.5f, 0.15f * *(float *)&regs[34 + 20]); v.grow = 1.0f;
    if (sk_after > 0) model(&v, sk_after); else question(&v, alpha);
    if (sk_after >= 17) { float y = -0.7f; words("$", &v.x, &y, 0.8f, 0, 127, alpha); }
    else count_text(&v, sk_after, alpha);
}

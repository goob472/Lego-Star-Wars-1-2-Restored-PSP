/* lsw1_diner_kits.c - the minikit models in the Diner's car park, the superkit, and the viewers at the chapter doors.
 *
 *  Models (LSW1 0x26a940 find, 0x26ac30 place, 0x26af18 update, 0x26b338 draw): every chapter's model is ten objects
 *  "mini_<name>_<axis>_<nn>" of the Diner scene, the superkit 17 "mini_runner_*". The first n of them (n = canisters found;
 *  superkit: chapters with True Jedi) are drawn 0.5 above the ground under "mini_<name>_shadow", swaying up to 5 degrees on
 *  each axis and 0.05 up and down. The shadow is shown with the first piece.
 *
 *  Viewer (state 0x24f008, HUD 0x26bd58 / 0x24f9e8, exit 0x26c088): somebody on the floor panel "control_eN_NN" of a
 *  chapter with a piece shows what has been found; after 2 s the camera goes to the model ("mini_cam_N_N") until any
 *  player presses back. LSW2 has the same screen (0xf, 0x151f98) and camera (case 0xb of 0x107ac8) for its Cantina: the
 *  camera's points are put into row 0 of the level table (0x2523dc, moved), which the Cantina fills anew when it is entered. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "lsw1_diner_info.h"

extern u8  *GAMEA2_obstacle_find(u8 *area, const char *name);
extern int  GAMED1_special_find(u32 scene, u32 *handle, const char *name, int warn);
extern void GAMEP_show_special(u32 *h, u32 on);           /* 0x15f78 */
extern u32  GAMEK_special_draw(u32 *h, float *mtx);       /* 0x15d0c */
extern float *GAMEK_special_mtx(u32 *h);                  /* 0x167a0 */
extern void GAMEK_special_moved(u32 *h);                  /* 0x1673c */
extern u32  GAMEK_spline(u32 scene, const char *name);    /* 0x16890 */
extern char GAMEK_ground[];                               /* 0x13206c: float (f12 reach, 0, pos, -1), 2e6 = none */
extern void GAMEK_mul(float *out, const float *a, const float *b);   /* 0xfab4: out = a, then b */
extern u32  GAMEK_rand(void);                             /* 0x10fdd8: 0..0xffff */
extern float GAMEI_sin(int angle);
#define HUB_CAM0 (*(volatile u32 *)(LSW1_LEVEL_REC(0) + 0x64))    /* LSW2 level 0: camera of its model in the Cantina */
extern volatile s32 GAMEK_view;                           /* 0x25df80 row whose model is looked at, -1 none (0x151f98 resets it) */
extern int  GAMED1_cur_screen(void);
extern void GAMED1_ui_enter(void), GAMED1_ui_leave(void), GAMED1_menu_push(int id, int a, int b);
extern volatile float GAMED1_dt;

u8 *lsw1_rec_any(int level);
int lsw1_rec_tj(int level);
int lsw1_rec_all_tj(void);

#define SCREEN_VIEWER 0xf
#define SUPERKIT 17                                       /* row of the bonus chapter in lsw1_doors */
#define MAX_PIECES (17 * 10 + 17)
#define T_RUNNER 1066                                     /* "Rebel Blockade Runner" (text_kits.json) */
#define T_MODELS 580                                      /* LSW2's texts 580..596: LSW1's 17 models in chapter order */

/* in the order of lsw1_doors: Episode I chapters 1-6, II 1-5, III 1-6, bonus */
static const char *const model_name[NDOORS] = {
    "mini_republic_cruiser", "mini_gungan_bongo", "mini_royal_starship", "mini_sebulba_pod", "mini_naboo_starfighter",
    "mini_sith_infiltrator", "mini_jedi_starfighter", "mini_droid", "mini_gunship", "mini_atte", "mini_solar_sailor",
    "mini_dropship", "mini_emergency_ship", "mini_e3_jedi_starfighter", "mini_wookie_cat", "mini_x_wing", "mini_v_wing",
    "mini_runner" };
static const char axes[6][5] = { "NegX", "PosX", "NegY", "PosY", "NegZ", "PosZ" };

typedef struct {
    u32   shadow[3];
    float pos[3];
    float base[16];                                       /* the shadow's matrix in the scene */
    float ang[4], rate[4];                                /* 65536 = a turn; x, y, z sway and the height */
    u8    first, pieces, n;                               /* first row in piece[], how many it has, how many are found */
} kit_t;
static kit_t kit[NDOORS];
static u32   piece[MAX_PIECES][3];
static u8   *ctl[NDOORS];
static u32   cam[NDOORS], ctl_shut;
static s32   cur, kits_ready;   /* own name: the tests find it in the symbol list */
static float alpha, held;

/* ------------------------------------------------------------------------------------------ Diner start */
static void piece_name(char *b, const char *model, int x, int p)
{
    int n = 0;
    GAMEI_sprintf(b, "%s_%s_", model, axes[x]);           /* at most 4 arguments: the game takes the 5th in a register */
    while (b[n]) n++;
    b[n] = (char)('0' + p / 10); b[n + 1] = (char)('0' + p % 10); b[n + 2] = 0;
}
static int total_of(int i) { return i == SUPERKIT ? 17 : 10; }
static int found(int i)                                   /* pieces of a model */
{
    int k, n = 0; u8 *r;
    if (i == SUPERKIT) {
        for (k = 0; k < NDOORS; k++) if (k != SUPERKIT && lsw1_rec_tj(lsw1_doors[k].level)) n++;
        return n;
    }
    r = lsw1_rec_any(lsw1_doors[i].level);
    n = r ? r[5] : 0;
    return n > 10 ? 10 : n;
}
static __attribute__((noinline)) void start_sway(kit_t *k)
{
    int j;
    for (j = 0; j < 4; j++) {
        k->ang[j] = (float)(int)GAMEK_rand();
        k->rate[j] = (float)(int)(GAMEK_rand() / 12 + 5461);
    }
}
static __attribute__((noinline)) int ground(kit_t *k)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 5.0f; a.i[1] = (u32)k->pos; a.i[2] = 0xffffffff;
    bh_call(GAMEK_ground, &a, &r);
    if (!(r.f0 < 1000000.0f)) return 0;
    k->pos[1] = r.f0;
    return 1;
}
static void place(u32 scene, int i)
{
    kit_t *k = &kit[i]; char b[48]; float *m; int j;
    k->shadow[0] = k->shadow[1] = k->shadow[2] = 0;
    GAMEI_sprintf(b, "%s_shadow", model_name[i]);
    if (!GAMED1_special_find(scene, k->shadow, b, 0) || !(m = GAMEK_special_mtx(k->shadow))) { k->n = 0; return; }
    for (j = 0; j < 16; j++) *(volatile u32 *)&k->base[j] = *(volatile u32 *)&m[j];
    for (j = 0; j < 3; j++) *(volatile u32 *)&k->pos[j] = *(volatile u32 *)&m[12 + j];
    ground(k);
    start_sway(k);
    GAMEP_show_special(k->shadow, k->n != 0);
}
void lsw1_kits_start(u8 *area)                            /* lsw1_flow.c, after lsw1_info_start */
{
    u32 scene = *(volatile u32 *)(area + 0x144); int i, p, x, at = 0; char b[48];
    kits_ready = 0; cur = -1; ctl_shut = 0; *(volatile s32 *)&alpha = 0; *(volatile s32 *)&held = 0;
    for (i = 0; i < NDOORS; i++) {
        kit[i].first = (u8)at; kit[i].pieces = (u8)total_of(i); kit[i].n = (u8)found(i);
        for (p = 1; p <= total_of(i); p++, at++) {
            piece[at][0] = piece[at][1] = piece[at][2] = 0;
            for (x = 0; x < 6; x++) {
                piece_name(b, model_name[i], x, p);
                if (GAMED1_special_find(scene, piece[at], b, 0)) { GAMEP_show_special(piece[at], 0); break; }
            }
            if (x == 6) piece[at][2] = 0;
        }
        place(scene, i);
        GAMEI_sprintf(b, "control_%s", lsw1_doors[i].door + 8);   /* "door_to_E1_03" */
        ctl[i] = GAMEA2_obstacle_find(area, b);
        if (ctl[i]) {                                     /* 0x26b688: a panel without pieces does not react */
            if (kit[i].n) *(volatile u8 *)(ctl[i] + 0x8b) &= (u8)~2;
            else { *(volatile u8 *)(ctl[i] + 0x8b) |= 2; ctl_shut |= 1u << i; }
        }
        GAMEI_sprintf(b, "mini_cam_%c_%c", lsw1_doors[i].door[9], lsw1_doors[i].door[12]);
        cam[i] = GAMEK_spline(scene, b);
        if (cam[i] && *(volatile s16 *)cam[i] < 2) cam[i] = 0;
    }
    for (p = 1; p <= 10; p++) for (x = 0; x < 6; x++) {   /* the model of a chapter LSW1 does not have */
        u32 h[3]; h[0] = h[1] = h[2] = 0;
        piece_name(b, "mini_control_ship", x, p);
        if (GAMED1_special_find(scene, h, b, 0)) GAMEP_show_special(h, 0);
    }
    kits_ready = 1;
}

/* ------------------------------------------------------------------------------------------ models */
static __attribute__((noinline)) void sway(kit_t *k)
{
    int j; float a;
    for (j = 0; j < 4; j++) {
        a = k->ang[j] + k->rate[j] * GAMED1_dt;
        if (a >= 65536.0f) a -= 65536.0f;
        k->ang[j] = a;
    }
}
static __attribute__((noinline)) int tilt(const float *a) { return (int)(GAMEI_sin((int)*a) * 910.0f) & 0xffff; }   /* +-5 degrees */
static __attribute__((noinline)) void sincos(float *o, int a) { o[0] = GAMEI_sin(a); o[1] = GAMEI_sin((a + 0x4000) & 0xffff); }
static __attribute__((noinline)) void turn_matrix(float *m, const float *x, const float *y, const float *z)   /* x, then z, then y: LSW1 0x10c550, 0x10c860, 0x10c6d8 */
{
    int i; float a, c;
    m[0] = z[1];          m[1] = z[0];         m[2] = 0.0f;
    m[4] = -(x[1] * z[0]); m[5] = x[1] * z[1];  m[6] = x[0];
    m[8] = x[0] * z[0];   m[9] = -(x[0] * z[1]); m[10] = x[1];
    for (i = 0; i < 12; i += 4) {
        a = m[i]; c = m[i + 2];
        m[i] = a * y[1] + c * y[0]; m[i + 2] = c * y[1] - a * y[0];
        m[i + 3] = 0.0f;
    }
}
static __attribute__((noinline)) void put_height(float *m, const kit_t *k, const float *s)
{
    m[12] = k->pos[0]; m[13] = k->pos[1] + 0.5f + *s * 0.05f; m[14] = k->pos[2]; m[15] = 1.0f;
}
static void model_matrix(float *m, kit_t *k)
{
    float x[2], y[2], z[2], h[2];
    sincos(x, tilt(&k->ang[0])); sincos(y, tilt(&k->ang[1])); sincos(z, tilt(&k->ang[2]));
    sincos(h, (int)k->ang[3]);
    turn_matrix(m, x, y, z);
    put_height(m, k, h);
}
static __attribute__((noinline)) void turn_shadow(float *m, const float *b, const float *y)   /* 0x10c7b0 */
{
    int i;
    for (i = 0; i < 3; i++) { m[i] = y[1] * b[i] - y[0] * b[8 + i]; m[8 + i] = y[0] * b[i] + y[1] * b[8 + i]; }
}
static void move_shadow(kit_t *k)
{
    float y[2], *m = GAMEK_special_mtx(k->shadow);
    if (!m) return;
    sincos(y, tilt(&k->ang[1]));
    turn_shadow(m, k->base, y);
    GAMEK_special_moved(k->shadow);
}
void lsw1_kits_draw(void)                                 /* lsw1_diner_draw: area 59's 3D draw callback */
{
    float t[16] __attribute__((aligned(16))), o[16] __attribute__((aligned(16)));
    int i, p; u32 *h; float *m; kit_t *k;
    if (!kits_ready) return;
    for (i = 0; i < NDOORS; i++) {
        k = &kit[i];
        if (!k->n) continue;
        model_matrix(t, k);
        for (p = 0; p < k->n && p < k->pieces; p++) {
            h = piece[k->first + p];
            if (!h[2] || !(m = GAMEK_special_mtx(h))) continue;
            GAMEK_mul(o, m, t);
            GAMEK_special_draw(h, o);
        }
    }
}

/* ------------------------------------------------------------------------------------------ viewer */
static __attribute__((noinline)) int fade(int on)         /* 1 = shown for two seconds */
{
    float v = alpha, d = GAMED1_dt * 2.0f, t = on ? 1.0f : 0.0f;
    if (v > t) { v -= d; if (v < t) v = t; }
    else if (v < t) { v += d; if (v > t) v = t; }
    alpha = v;
    if (on) held = held + GAMED1_dt;
    return on && held >= 2.0f;
}
static __attribute__((noinline)) int hidden(void) { return alpha == 0.0f; }
static void no_hold(void) { *(volatile s32 *)&held = 0; }

void lsw1_kits_tick(void)                                 /* lsw1_diner_tick */
{
    int i, now, scr;
    if (!kits_ready) return;
    for (i = 0; i < NDOORS; i++) if (kit[i].n) { sway(&kit[i]); move_shadow(&kit[i]); }
    now = lsw1_find_open(ctl, NDOORS);
    lsw1_hold_others(ctl, NDOORS, ctl_shut, now != -1, now);
    if (!lsw1_no_fade()) { cur = -1; *(volatile s32 *)&alpha = 0; no_hold(); return; }
    scr = GAMED1_cur_screen();
    if (scr != -1) { fade(0); no_hold(); return; }
    if (hidden()) { if (cur != now) no_hold(); cur = now; }
    if (!fade(cur != -1 && cur == now)) return;
    no_hold();
    if (!cam[cur]) return;
    HUB_CAM0 = cam[cur]; GAMEK_view = 0;
    GAMED1_ui_enter(); GAMED1_ui_leave();
    GAMED1_menu_push(SCREEN_VIEWER, -1, -1);
}

void lsw1_kits_hud(void)                                  /* lsw1_diner_hud */
{
    char b[128]; const char *name; int n;
    if (!kits_ready || cur < 0 || hidden()) return;
    n = kit[cur].n;
    if (cur == SUPERKIT) {
        if (n >= 17) {
            lsw1_put_text(TEXT(T_RUNNER), &GAMEI_y1, &GAMEI_s2, &alpha);
            GAMEI_sprintf(b, "(%s)", TEXT(501));          /* "A NEW HOPE" */
            lsw1_put_text(b, &GAMEI_y2, &GAMEI_s1, &alpha);
        } else if (n) {
            GAMEI_sprintf(b, "%i/%i", n, 17);
            lsw1_put_pink(b, &GAMEI_y1, &GAMEI_s2, &alpha);
            lsw1_put_meter(&alpha, 1);
        }
        return;
    }
    name = TEXT(*(volatile s16 *)(LSW1_LEVEL_REC(lsw1_doors[cur].level) + 0x18));
    if (n >= 10) {
        lsw1_put_text(TEXT(T_MODELS + cur), &GAMEI_y1, &GAMEI_s2, &alpha);
        GAMEI_sprintf(b, "(%s)", name);
        lsw1_put_text(b, &GAMEI_y2, &GAMEI_s1, &alpha);
    } else if (n) {
        lsw1_put_kits(&alpha, 0, n, 10);
        lsw1_put_text(name, &GAMEI_y2, &GAMEI_s2, &alpha);
    }
}

/* lsw1_look.c - small LSW1 rules about what is shown: the Jedi of the Geonosis battle, sabre colours, windows that fade near the
 * camera, the floor of Cruiser_E. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_area.h"
#define C8(o)  (*(volatile u8 *)(c + (o)))
#define C32(o) (*(volatile u32 *)(c + (o)))
#define TYPE(c) (*(volatile s16 *)((c) + 0xf64))            /* the character it behaves as: an LSW1 copy counts as its original */
#define GREEN 0x80000000u                                   /* kept with the parts (bit 31: no such part) */
enum { BOB = 291, ANAKIN = 92, JEDI_B = 262, CRUISER_E = 274, LV_JEDI = 39, LV_DOOKU = 51 };
extern u32 GAMEQ_rand(void);
extern u8 GAMEQ_sabre_cols[];

/* LSW1 0x227288: each generic Jedi gets a head, hair, robe, ... of his own, and a green or a blue sabre */
u32 lsw1_jedi_look(void)
{
    static const u8 a[6] = { 1, 2, 3, 21, 22, 23 }, b[8] = { 5, 6, 7, 8, 9, 10, 16, 17 }, d[3] = { 11, 12, 15 };
    u32 m = 1 | (GAMEQ_rand() < 0x8000 ? GREEN : 0);
    m |= 1u << a[GAMEQ_rand() / 0x2aab];
    m |= 1u << b[GAMEQ_rand() >> 13];
    m |= 1u << d[GAMEQ_rand() / 0x5556];
    m |= 1u << (13 + (GAMEQ_rand() >> 15));
    m |= 1u << (19 + (GAMEQ_rand() >> 15));
    return m;
}
/* LSW1 0x231a98: Anakin carries a green sabre in the story of Jedi Battle and Count Dooku */
static s16 ana_model; static u8 ana_col, ana_on;
static __attribute__((noinline)) void anakin(u8 *c)
{
    u8 *d = *(u8 *volatile *)(*(u8 *volatile *)(c + 0x64) + 0x20);
    s32 lv = GAME_cur_area ? *(volatile s32 *)(GAME_cur_area + 0x120) : 0;
    if (!d) return;
    if (!GAME_freeplay && (lv == LV_JEDI || lv == LV_DOOKU)) {
        if (d[0x115] == 1) return;
        ana_model = *(volatile s16 *)(d + 0xea); ana_col = d[0x115]; ana_on = 1;
        *(volatile s16 *)(d + 0xea) = 0x23; d[0x115] = 1;
    } else if (ana_on) {
        if (d[0x115] == 1) { *(volatile s16 *)(d + 0xea) = ana_model; d[0x115] = ana_col; }
        ana_on = 0;
    }
}
static u8 *look_c; static u32 look_m;
void lsw1_look_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0]; int t = TYPE(c);
    look_c = 0;
    if (t == ANAKIN) anakin(c);
    if (t != BOB) return;
    look_c = c; look_m = C32(0xf08);
    if ((look_m & ~GREEN) <= 1) look_m = lsw1_jedi_look();
}
void lsw1_look_post(u32 *regs)
{
    u8 *c = look_c;
    (void)regs;
    if (c) { C32(0xf08) = look_m | C32(0xf0c); look_c = 0; }
}
/* from lsw1_weapon_hook: m = sp+0x70, the models drawn for this hand; s5 = character */
void lsw1_look_weapon(u32 *regs)
{
    volatile s32 *m = (volatile s32 *)(regs[29] + 0x70); u8 *c = (u8 *)regs[21]; s32 k;
    if (TYPE(c) != BOB || (m[0] != -1 && m[0] != 0xb)) return;
    k = (C32(0xf08) & GREEN) ? 0x23 : 0x25;
    m[0] = 0xb; regs[23] = 0xb;
    if (C8(0x29b)) m[1] = m[2] = m[3] = -1;
    else { m[1] = k; m[2] = k + 1; m[3] = (C32(0xd54) & 0x10000000) ? k + 1 : -1; }
    *(volatile u32 *)(regs[29] + 0x1c0) = 1;
}
void lsw1_look_trail(u32 *regs)
{
    u8 *c = (u8 *)regs[20]; int k;
    if (TYPE(c) != BOB) return;
    k = (C32(0xf08) & GREEN) ? 1 : 2;
    *(volatile u8 *)(regs[21] + 0xd84) = (u8)k;
    regs[W_A0] = (u32)(GAMEQ_sabre_cols + 0x10 * k);
}
/* LSW1 0x2798b0 / 0x27a800 / 0x27ab78: the Jedi who fight in the background of Jedi Battle draw their sabres silently */
void lsw1_look_quiet(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A1] - 0x90;
    if (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == JEDI_B && *(volatile s8 *)(c + 0x290) == -1) regs[W_SKIP] = 1;
}
/* LSW1 0x25a700: Cruiser_E has no floor below x 11: -39.2 there */
static u8 *floor_c;
void lsw1_floor_pre(u32 *regs) { floor_c = (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == CRUISER_E) ? (u8 *)regs[W_A0] : 0; }
void lsw1_floor_post(u32 *regs)
{
    u8 *c = floor_c;
    (void)regs;
    if (!c || C32(0xee4) != 0x49f42400 || !(*(volatile float *)(c + 0x6c) < 11.0f)) return;
    C8(0xf31) = 3; *(volatile float *)(c + 0xee4) = -39.2f;
}

/* ---- windows and light rays that fade out as the camera comes near. LSW1 0x252fc8, names 0x24ed68 / 0x244d18 / 0x243670 */
extern void GAMEL1P_show(u32 *h, u32 on);
extern float *GAMEL1P_special_mtx(u32 *h);
extern u8 GAMEQ_draw_alpha[], GAMEL1S_camera[];
int l1s_237_open(int i);                                    /* Retake_F: platform i + 1 has been opened */
static u32 win[3][3]; static void *win_scene; static int win_area;
static __attribute__((noinline)) float win_dist2(const float *m)
{
    const volatile float *p = (const volatile float *)(GAMEL1S_camera + 0xe8);
    float x = m[12] - p[0], y = m[13] - p[1], z = m[14] - p[2];
    return x * x + y * y + z * z;
}
static __attribute__((noinline)) float win_sqrt(float v) { float r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(v)); return r; }
static __attribute__((noinline)) void win_draw(u32 *h, float lo)      /* nothing up to lo, all of it from 2.0 */
{
    static float m[16] __attribute__((aligned(16)));
    const float *s = GAMEL1P_special_mtx(h); bh_args a = BH_ARGS0; bh_ret r; int i; float d;
    if (!s) return;
    for (i = 0; i < 16; i++) m[i] = s[i];
    d = win_sqrt(win_dist2(m));
    if (d <= lo) return;
    a.f[0] = d < 2.0f ? (d - lo) / (2.0f - lo) : 1.0f; a.i[0] = (u32)h; a.i[1] = (u32)m;
    bh_call((void *)GAMEQ_draw_alpha, &a, &r);
}
void lsw1_windows(u8 *area, const char *const *names, int n, int rays)
{
    u8 *scene = *(u8 *volatile *)(area + 0x144); int i, id = *(volatile s32 *)(area + 0x11c);
    if (!scene) return;
    if (scene != win_scene || id != win_area) {
        win_scene = scene; win_area = id;
        for (i = 0; i < 3; i++) { win[i][0] = win[i][1] = win[i][2] = 0; if (i < n) GAMEL1_special_obj(scene, win[i], names[i], 1); }
    }
    for (i = 0; i < n; i++) {
        if (!win[i][0] || !(win[i][1] | win[i][2])) continue;
        GAMEL1P_show(win[i], 0);
        if (!rays || l1s_237_open(i + 1)) win_draw(win[i], rays ? 1.0f : 0.5f);
    }
}
void lsw1_a244_f24(void) { static const char *const n[1] = { "fade_window" }; if (GAME_cur_area) lsw1_windows(GAME_cur_area, n, 1, 0); }
void lsw1_a237_f24(void) { static const char *const n[2] = { "ray2a", "ray3a" }; if (GAME_cur_area) lsw1_windows(GAME_cur_area, n, 2, 1); }
void lsw1_diner_windows(u8 *area) { static const char *const n[3] = { "fade_window1", "fade_window2", "fade_window3" }; lsw1_windows(area, n, 3, 0); }

/* ---- Palpatine, played in Temple_C, moves the four dark handles there with the Force and nothing else: LSW1 0x28ec78, 0x27e6b0 (type 100).
 * In the post of jal 0x17ba2c in his control function 0x1865f0; everything that is not one of the handles is out of reach meanwhile */
enum { PALPATINE = 68, TEMPLE_C = 291, PULL = 16 };
extern u8 GAMEQ_force[], GAMEQ_force_glow[];                /* 0x1714e8 (char, pressed, held, effect, 1), 0x169180 (char, effect) */
extern u8 *volatile GAMEQ_things[];                         /* 0x3a3068: what the Force can reach; number gp-0x4630 */
extern volatile s32 GAMEQ_nthings;
static u8 *pal_c;
void lsw1_pal_pre(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0];
    pal_c = TYPE(c) == PALPATINE && (C32(0x20c) & 0x80) && GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == TEMPLE_C ? c : 0;
}
static int pal_handle(u8 *t)
{
    static const char n[] = "dark_pullout"; const char *s = *(const char *volatile *)(t + 8); int i;
    if (!s) return 0;
    for (i = 0; n[i]; i++) if ((s[i] | 0x20) != (n[i] | 0x20)) return 0;
    return 1;
}
void lsw1_pal_post(u32 *regs)
{
    u8 *c = pal_c; volatile u32 *fl; u32 was, hid[8]; int i, n; bh_args a = BH_ARGS0; bh_ret r; u8 *in;
    (void)regs;
    if (!c) return;
    pal_c = 0;
    n = GAMEQ_nthings; if (n > 256) n = 256;
    for (i = 0; i < 8; i++) hid[i] = 0;
    for (i = 0; i < n; i++) {
        u8 *t = GAMEQ_things[i];
        if (!t || (*(volatile u16 *)(t + 0x20) & 0x100) || pal_handle(t)) continue;
        *(volatile u16 *)(t + 0x20) |= 0x100; hid[i >> 5] |= 1u << (i & 31);
    }
    fl = (volatile u32 *)(*(u8 *volatile *)(c + 0x64) + 4); was = *fl; *fl = was | 0xc;
    in = *(u8 *volatile *)(c + 0xbb0);
    a.i[0] = (u32)c; a.i[1] = *(volatile u32 *)(in + 8) & 0x20; a.i[2] = *(volatile u32 *)(in + 4) & 0x20;
    a.i[3] = (u32)(s32)*(volatile s16 *)(GAMEQ_sabre_cols + 2); a.i[4] = 1;
    bh_call((void *)GAMEQ_force, &a, &r);
    a.i[0] = (u32)c; a.i[1] = (u32)(s32)*(volatile s16 *)(GAMEQ_sabre_cols + 2);
    bh_call((void *)GAMEQ_force_glow, &a, &r);
    *fl = was;
    for (i = 0; i < n; i++) if (hid[i >> 5] >> (i & 31) & 1) *(volatile u16 *)(GAMEQ_things[i] + 0x20) &= (u16)~0x100;
}

/* lsw1_distort.c - LSW1's distortion particles (#170): kind 7 effects (type byte +0x2e), YODA_HOVER_01 under Yoda's hover chair,
 * GenoGun and MINI_01.
 *
 * LSW1: a kind 7 type's alpha gradient is its distortion ("Distortion Grad" in its editor, 0x1cc4a4). Such types draw in layer 2
 * (type +0x2ed, 0x1d2b84), after the others: 0x1a8990 copies the picture (0x160010, the whole 640x448 screen) and 0x1a5710(0, 2) draws
 * them from that copy, its renderer 0x14faf8 in mode 4 (0x1a5b6c).
 * PSP: LSW2's engine has the same pieces but no LSW2 file uses them. Its loader gives kind 7 types layer 2 too (0x993d4) and its
 * renderer has the mode 4 branch (0x70340), but the frame never draws layer 2 (0xf4c3c calls 0x6fef4 with 1, 0 and 4 only), and
 * mode 4 has no picture to draw from: in layer 1 it is a grey cloud.
 * Here: after layer 1 the frame also draws layer 2. Its particles go through LSW2's own code (spawning, moving, ageing, size, alpha),
 * and each quad that 0x415c0 makes for one is taken back out of the list (its draw becomes a NOP): its centre, size and alpha.
 * The section the 3D picture is drawn in gets its copy (the engine's own mechanism, as the Podrace's blur, lsw1_blur.c), and in
 * place of 0x426cc the part of the picture under the particles goes into the free block at the end of video memory; each particle
 * is then drawn as a fan from it: the rim takes the picture where it is (alpha 0), the centre takes it from a point that circles
 * around it (the particle's alpha says how far and how strongly). That bends what is behind the particle, slowly moving, with no
 * edge. The 3D picture is 512x416 here (GAMEB_w / GAMEB_h), its depth is tested (the dust stays under the chair) but not written.
 * The shape of the bend is ours: LSW1's comes from its VU1 program, which is not read here. */
#include "bh.h"
#include "lsw1_area.h"

extern void GAMED_part_layer(u32 key, int layer);           /* 0x6fef4 */
extern volatile u32 GAMED_part_key;                         /* 0x25c004 */
extern u32 *volatile GAMED_layer_list[];                    /* 0x2efdc0 (the code's 0x95548, segment 1) */
extern u32 *volatile GAMED_bump;                            /* 0x25d934 -> cursor */
extern volatile float GAMED_view[16], GAMED_proj[16];      /* 0x23bfb0 / 0x23bff0 */
extern volatile s32 GAMEB_copy_after, GAMEB_section;        /* lsw1_blur.c */
extern u8 *volatile GAMEB_gu;
extern void GAMEB_gu_target(int fmt, u32 at, int stride);
extern void GAMEB_gu_scissor(int x, int y, int w, int h);
extern volatile u32 GAMEB_fb;
extern volatile s32 GAMEB_bits, GAMEB_w, GAMEB_h;
extern float GAMEL1V_sin16(u32 a);

volatile s32 lsw1_distort_on = 1;
volatile s32 lsw1_distort_n;                                /* particles taken the last frame (tests); not all may be drawn */

enum { VRAM = 0x04000000, SPARE = 0x1bc000, SPARE_BYTES = 0x44000, SPARE_W = 224, MAXP = 48, RING = 8, FAN = RING + 2, STRIP = 32 };
/* SPARE_W: the block's columns from 224 on held another picture in Kashyyyk_A (a character; likely a stale engine copy, but the
 * material path at 0x374bc can sample this block): kept clear */
typedef struct { u16 u, v; u32 c; float x, y, z; } pvtx;   /* 0x415c0's vertices (type 0x19e) */
typedef struct { float u, v; s16 x, y, z, pad; } cvtx;      /* the copy: sprites (0x800103) */
typedef struct { float u, v; u32 c; s16 x, y, z, pad; } fvtx;   /* the fans (0x80011f) */
typedef struct { float x, y, rx, ry, s; u16 z, ph; } part;

static part ds_p[MAXP];
static s32 ds_n, ds_sec = -1, ds_layer;
static u32 ds_p0;
static u32 ds_ang;                                          /* the circling, 16-bit angle units (9000 a second) */
static cvtx ds_cbuf[2][2 * 512 / STRIP] __attribute__((aligned(64)));
static fvtx ds_fbuf[2][MAXP * FAN] __attribute__((aligned(64)));
static u8 ds_flip;
static const float ring_c[RING] = { 1.0f, 0.70710678f, 0.0f, -0.70710678f, -1.0f, -0.70710678f, 0.0f, 0.70710678f };
static const float ring_s[RING] = { 0.0f, 0.70710678f, 1.0f, 0.70710678f, 0.0f, -0.70710678f, -1.0f, -0.70710678f };

static inline float d_sqrt(float x) { float r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }   /* x >= 0 */

/* one of 0x415c0's quads (two triangles, six vertices): where it is on the picture */
static __attribute__((noinline)) void take(const pvtx *v)
{
    const volatile float *V = GAMED_view, *P = GAMED_proj;
    float cx = 0, cy = 0, cz = 0, r = 0, xc, yc, zc, X, Y, Z, W, w2 = GAMEB_w * 0.5f, h2 = GAMEB_h * 0.5f, z; part *p; int k;
    if (ds_n >= MAXP) return;
    for (k = 0; k < 6; k++) { cx += v[k].x; cy += v[k].y; cz += v[k].z; }
    cx *= 1.0f / 6; cy *= 1.0f / 6; cz *= 1.0f / 6;
    for (k = 0; k < 6; k++) {
        float dx = v[k].x - cx, dy = v[k].y - cy, dz = v[k].z - cz, d = dx * dx + dy * dy + dz * dz;
        if (d > r) r = d;
    }
    r = d_sqrt(r) * 0.70710678f;                   /* the circle in the quad */
    xc = cx * V[0] + cy * V[4] + cz * V[8] + V[12];
    yc = cx * V[1] + cy * V[5] + cz * V[9] + V[13];
    zc = cx * V[2] + cy * V[6] + cz * V[10] + V[14];
    X = xc * P[0] + yc * P[4] + zc * P[8] + P[12];
    Y = xc * P[1] + yc * P[5] + zc * P[9] + P[13];
    Z = xc * P[2] + yc * P[6] + zc * P[10] + P[14];
    W = xc * P[3] + yc * P[7] + zc * P[11] + P[15];
    if (!(W > 0.05f) || !(r > 0.0f)) return;
    p = &ds_p[ds_n];
    p->x = w2 + w2 * X / W; p->y = h2 - h2 * Y / W;
    p->rx = r * P[0] * w2 / W; p->ry = r * P[5] * h2 / W;
    z = 32767.0f - 32768.0f * Z / W;                        /* the 3D picture's depth range (65535 near, 0 far) */
    if (z < 0.0f) z = 0.0f; else if (z > 65535.0f) z = 65535.0f;
    p->z = (u16)z; p->s = (float)(v[0].c >> 24) * (1.0f / 255.0f);
    p->ph = (u16)((s32)(cx * 4099.0f) + (s32)(cz * 7919.0f));   /* where it is: each its own way round */
    if (p->rx < 1.0f || p->ry < 1.0f || p->s <= 0.0f) return;
    if (p->x + p->rx < 0 || p->x - p->rx > GAMEB_w || p->y + p->ry < 0 || p->y - p->ry > GAMEB_h) return;
    ds_n++;
}

/* jal 0x415c0 in 0x6fef4's kind 7 branch (0x7038c): what it adds to the block */
void lsw1_distort_quads_pre(u32 *regs)
{
    (void)regs;
    ds_p0 = GAMED_bump ? *GAMED_bump : 0;
}
void lsw1_distort_quads_post(u32 *regs)
{
    u32 *w, *e; (void)regs;
    if (!ds_layer || !ds_p0 || !GAMED_bump) return;
    w = (u32 *)((ds_p0 + 3) & ~3u); e = (u32 *)*GAMED_bump;
    for (; w + 3 < e; w++) {
        if (w[0] != 0x1200019e || (w[1] >> 24) != 0x10 || (w[2] >> 24) != 0x01 || (w[3] >> 16) != 0x0403) continue;
        {
            const pvtx *v = (const pvtx *)(((w[1] & 0xff0000) << 8) | (w[2] & 0xffffff)); int n = w[3] & 0xffff, k;
            if ((u32)v >= (u32)ds_p0 && (u32)(v + n) <= (u32)e)
                for (k = 0; k + 6 <= n; k += 6) take(v + k);
            w[3] = 0;                                       /* the draw is ours */
        }
        w += 3;
    }
}

/* layer 2 holds kind 7 types only: a type whose file says layer 2 (the loader takes +0x2f1 from .ptl version 17 on, 0x993a0)
 * was never drawn by LSW2 and stays so */
static __attribute__((noinline)) int only_kind7(void)
{
    u8 *n = (u8 *)GAMED_layer_list[2]; int k;
    for (k = 0; n && k < 64; k++, n = *(u8 *volatile *)(n + 0x5c)) {
        u8 *t = *(u8 *volatile *)(n + 4);
        if (!*(volatile u32 *)n) continue;                  /* not in use: 0x6fef4 passes it too (0x6ff94) */
        if (!t || *(volatile s8 *)(t + 0x2e) != 7) return 0;
    }
    return k > 0 && !n;
}

/* post of 0x6fef4(key, 1) in the frame (0xf4fa4): layer 2, while the 3D picture's section is still open (0x1d7e48 runs in it,
 * then 0x1ddcc closes it) */
void lsw1_distort_frame(u32 *regs)
{
    ds_sec = -1; ds_n = 0;
    if (!lsw1_distort_on || !only_kind7()) return;
    ds_ang += (u32)(GAME_dt * 9000.0f);
    ds_layer = 1; GAMED_part_layer(GAMED_part_key ^ regs[17], 2); ds_layer = 0;
    lsw1_distort_n = ds_n;
    if (!ds_n || GAMEB_copy_after != -1 || GAMEB_section > 12) return;
    ds_sec = GAMEB_section; GAMEB_copy_after = ds_sec;
}

#define G(x) (*l++ = (u32)(x))
static u32 *texture(u32 *l, int fmt, u32 off)
{
    u32 a = VRAM + off;
    G(0xcc000000); G(0xc2000000); G(0xc3000000 | fmt); G(0xa0000000 | (a & 0xffffff)); G(0xa8000000 | (a >> 8 & 0x0f0000) | 512);
    G(0xb8000909); G(0xcb000000); return l;
}
static u32 *draw(u32 *l, u32 vtype, int prim, u32 at, int n)
{
    G(0x12000000 | vtype); G(0x10000000 | (at >> 8 & 0x0f0000)); G(0x01000000 | (at & 0xffffff)); G(0x04000000 | prim << 16 | n); return l;
}

/* a particle too big for the copy (one very near the camera) is left out, so it does not crowd out the rest */
static int fits(const part *p, int rows) { return 2.0f * p->rx + 5.0f <= SPARE_W && 2.0f * p->ry + 5.0f <= rows; }
/* its extent, cut to the picture (one at the edge is still drawn: the scissor cuts the rest) */
static void ext(const part *p, int *a, int *b, int *c, int *d)
{
    *a = (int)(p->x - p->rx) - 2; *b = (int)(p->y - p->ry) - 2; *c = (int)(p->x + p->rx) + 3; *d = (int)(p->y + p->ry) + 3;
    *a = *a < 0 ? 0 : *a; *b = *b < 0 ? 0 : *b; *c = *c > GAMEB_w ? GAMEB_w : *c; *d = *d > GAMEB_h ? GAMEB_h : *d;
}
static float clampf(float v, float hi) { return v < 0.0f ? 0.0f : v > hi ? hi : v; }

/* from lsw1_blur_draw (pre of jal 0x426cc in 0x2f384, s3 = the section): the copy after our section */
int lsw1_distort_draw(u32 *regs)
{
    u8 *gu; u32 *l, at, cb, fb; cvtx *c; fvtx *f; part *p; int fmt = GAMEB_bits == 16 ? 1 : 3, rows = SPARE_BYTES / (512 * (GAMEB_bits == 16 ? 2 : 4));
    int x0 = GAMEB_w, y0 = GAMEB_h, x1 = 0, y1 = 0, k, i, n;
    if (ds_sec < 0 || (s32)regs[19] != ds_sec) return 0;
    ds_sec = -1;
    if ((regs[5] & 0x1fffff) != SPARE) return 0;            /* 0x426cc's block (0x2e09c) is not the one assumed: its own copy */
    regs[W_SKIP] = 1; regs[18] = 0;
    for (k = 0, p = ds_p; k < ds_n; k++, p++) {             /* the part of the picture they need, on the picture */
        int a, b, cc, d;
        if (!fits(p, rows)) continue;
        ext(p, &a, &b, &cc, &d);
        x0 = a < x0 ? a : x0; y0 = b < y0 ? b : y0; x1 = cc > x1 ? cc : x1; y1 = d > y1 ? d : y1;
    }
    if (y1 > y0 + rows) y1 = y0 + rows;
    if (x1 <= x0 || y1 <= y0) return 1;
    x0 &= ~(STRIP - 1);
    if (x1 > x0 + SPARE_W) x1 = x0 + SPARE_W;
    ds_flip ^= 1;
    cb = (u32)ds_cbuf[ds_flip]; fb = (u32)ds_fbuf[ds_flip];
    __asm__("" : "+r"(cb), "+r"(fb));                       /* addresses as relocated words: no lui/or the build cannot relocate */
    c = (cvtx *)(cb | 0x40000000); f = (fvtx *)(fb | 0x40000000);   /* written uncached, as lsw1_blur.c */
    for (i = x0, n = 0; i < x1; i += STRIP, n += 2) {       /* 1:1, in strips */
        c[n].u = (float)i; c[n].v = (float)y0; c[n].x = (s16)(i - x0); c[n].y = 0; c[n].z = 0;
        c[n + 1].u = (float)(i + STRIP); c[n + 1].v = (float)y1; c[n + 1].x = (s16)(i + STRIP - x0); c[n + 1].y = (s16)(y1 - y0); c[n + 1].z = 0;
    }
    gu = GAMEB_gu;
    GAMEB_gu_target(fmt, VRAM + SPARE, 512); GAMEB_gu_scissor(0, 0, i - x0, y1 - y0);
    l = *(u32 *volatile *)(gu + 8);
    G(0x1e000001); G(0x21000000); G(0x22000000); G(0x23000000); G(0x1f000000); G(0x1d000000); G(0xc6000000); G(0xc7000101); G(0xc9000103);
    G(0x20000000);                                          /* no dither, here or in the fans: a pixel under many fans would get it many times */
    l = texture(l, fmt, GAMEB_fb);
    l = draw(l, 0x800103, 6, cb, n);
    *(u32 *volatile *)(gu + 8) = l;
    GAMEB_gu_target(fmt, GAMEB_fb, 512); GAMEB_gu_scissor(0, 0, GAMEB_w, GAMEB_h);
    l = *(u32 *volatile *)(gu + 8);
    l = texture(l, fmt, SPARE);
    G(0xc6000101); G(0xc9000000);                           /* smooth; the colour from the picture, the alpha from the fan */
    G(0x21000001); G(0xdf000032); G(0xe0000000); G(0xe1000000);
    G(0x23000001); G(0xde000007); G(0xe7000001);            /* behind what is nearer, depth not written */
    at = fb;
    for (k = 0, p = ds_p; k < ds_n; k++, p++) {
        float amp = p->s * 2.0f, a = p->s * 5.0f, cx, cy, uw = (float)(x1 - x0 - 1), vh = (float)(y1 - y0 - 1);
        u32 ang = ds_ang + p->ph;
        s16 z = (s16)p->z;
        int ea, eb, ec, ed;
        if (!fits(p, rows)) continue;
        ext(p, &ea, &eb, &ec, &ed);
        if (eb < y0 || ed > y1 || ea < x0 || ec > x1) continue;   /* its part on the picture is not in the copy */
        amp = amp > 0.3f ? 0.3f : amp; a = a > 0.8f ? 0.8f : a;
        cx = p->x + p->rx * amp * GAMEL1V_sin16((ang + 0x4000) & 0xffff);
        cy = p->y + p->ry * amp * GAMEL1V_sin16(ang & 0xffff);
        f[0].u = clampf(cx - x0, uw); f[0].v = clampf(cy - y0, vh); f[0].c = (u32)(a * 255.0f) << 24 | 0xffffff;
        f[0].x = (s16)p->x; f[0].y = (s16)p->y; f[0].z = z;
        for (i = 0; i <= RING; i++) {
            float x = p->x + p->rx * ring_c[i & (RING - 1)], y = p->y + p->ry * ring_s[i & (RING - 1)];
            f[1 + i].u = clampf(x - x0, uw); f[1 + i].v = clampf(y - y0, vh);   /* off the picture: the copy's edge */ f[1 + i].c = 0x00ffffff;
            f[1 + i].x = (s16)x; f[1 + i].y = (s16)y; f[1 + i].z = z;
        }
        l = draw(l, 0x80011f, 4, at, FAN);
        f += FAN; at += FAN * sizeof(fvtx);
    }
    G(0xc9000100); G(0x21000000); G(0x23000000); G(0xe7000000); G(0x20000001); G(0xcb000000);
    *(u32 *volatile *)(gu + 8) = l;
    return 1;
}

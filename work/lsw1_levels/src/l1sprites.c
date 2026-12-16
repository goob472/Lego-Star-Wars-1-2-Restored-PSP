/* l1sprites.c - LSW1 VU 774 Y-axis billboards (prelit program 0x312d40, entry 1071) and VU 772 screen-aligned GS sprites
 * (entry 971, see l1s_fill772) on the PSP GE: per-frame camera facing of the billboard meshes gen_disp.sprite_parts builds. Compiles with the project flags and passes the host
 * test (pending/sprites_ready/test); 774 and 772 checked in game 2026-12-09 (STATUS.md A2). Scenes: GEN_SPRITES=1.
 * Needs GAMEL1G_camera (src/game_syms_gloss.txt, 0x2dbda0) and l1gloss_atan.h (src/).
 *
 * Reviewed 2026-12-09 against the generator's guard-band clip layout (GEN_CLIP=1: static t48 = 7, emit.encode_mesh):
 *   - a billboard mesh keeps header +0x14 = 0 (no slot table), so the engine clipper is a no-op for it: 0x3404c ->
 *     0x3ed4c(0, scene, entry, 0, 0) checks that every part record follows an 0x83 (true for all generated parts),
 *     reads pb[1] and the float matrix pb+0x80 (never writes the block), and 0x3ea24 only loads the VTYPE word at
 *     mesh+0x14 before its `header+0x14 != 0` loop; nothing is entered in the swap tables 0x2e5a50 / 0x2e4a48.
 *     The instance's other (normal) parts are clipped as usual; their replacement goes through 0x3e51c -> 0x33600
 *     with mesh = 0. So billboard instances keep t48 = 7 and need no generator change.
 *   - 0x14b58 (special objects drawn by game code) had two holes, both fixed here: (a) it passes the previous part's
 *     matrix list in t0 ("reuse"), so a billboard part that was not the first part got no list of its own: PRE now
 *     clears t0 for a billboard mesh; (b) when the object intersects the frustum it calls 0x33ff4 -> 0x3ed4c(.., 1,
 *     matrix), which draws every part itself with jal 0x33600 at 0x3f494 and a3 = 0; the mesh is in s2 there
 *     (0x3f138..0x3f148), read by l1spr_dynclip_pre.
 *   - the buffer parity of a dynamic draw is read from the scene when it is used (0x14b58 runs outside 0x140c0).
 *
 * What the PS2 does (SLUS_210.83; VU listing vu_312d40, resident microcode entry 8):
 *   angle a = FUN_0010d048(-C[8], -C[10])            (camera 0x410b80 row 2 x/z; 0x10000 per turn, atan table 0x33ba30)
 *   VU mem 22 = FUN_00163f58(a): x = sin_t[(a+0x4000)>>1 & 0x7fff] with its low byte = (u8)(int)(sin_t[(a+0x2000)>>1]*64+96)
 *                                z = -sin_t[a>>1 & 0x7fff]         with its low byte = (u8)(int)(sin_t[(a+0x6000)>>1]*64+96)
 *   per VU call: r = normalize(row_i(M) . (x, 0, z))  (M = object -> world matrix rows)
 *   per sprite (centre P, size w h): corners ST 00 10 01 11 = P - r w + h Y, P + r w + h Y, P - r w - h Y, P + r w - h Y
 *     for the first sprite of the VU call; later ones offset with r.xz only and their lower corners keep the first
 *     sprite's r.y * w (vf10.y is never rewritten in the loop) - gen_disp.sprite774_corners, same formula.
 *
 * Data (gen_disp, matrix block pb of a sprite instance):
 *   pb-0x20, pb-0x10   ext slots A / B   } 16 bytes each: BASE, VADDR, RET (written here); the pair in the same 16 MB
 *   pb+0xd0, pb+0xe0   ext slots A / B   } as pb+0x40 is used (the block's BASE word, set by the loader 0x32e74)
 *   pb+0x80            float world matrix (rows, w column 0), read by 0x3f590
 *   pb+0xc0            { 'I1BB', rel table, entries, 1 + original instance for gen_disp clones, else 0 }
 *   table entry (48)   { rel mesh origin, rel buffer A, rel buffer B, sprites, VU program, rel records, cen[3], inv[3] }
 *   record (24)        { P[3], w, h, flags (bit 0: first of its VU call) }
 *   mesh               dummy strip at the first VADDR (zeroed by the load handler 0x34b80) + one PRIM per sprite,
 *                      no VADDR: the vertex address comes from the matrix block (static) or the 0x33600 list (dynamic)
 *
 * Why the hook points (BOOT, work/dump_psp + asm_psp):
 *   - FUN_000140c0 (the scene draw, called by 0x307b4 <- 0x128c7c <- main loop 0xf4c3c) calls FUN_00033104 at 0x14280
 *     BEFORE its draw loop (0x137e4 per special object). 0x13bc8 (DLIST_CLIP, earlier in 0x140c0) puts every visible
 *     static instance (t48 bit 0) into the +0x7c list through 0x3404c; 0x33104 then rewrites each listed block's matrix
 *     copy (pb+8 or pb+0x40 by scene+0x74 bit 0x8000) with jal 0x3f590 at 0x3322c: a0 = copy, a1 = view, a2 = pb+0x80.
 *   - The scene's GE list is only built in 0x2f384 (after "WAIT DRAW" sync, sceGuStart 0x43b4c); 0x140c0 runs while
 *     the GE still draws the previous frame. That is why the engine double-buffers the matrix copies (0x136b4 flips
 *     bit 0x8000 every frame, 0x33518 selects the copy with the JUMP at pb+4). The vertices follow the same scheme:
 *     buffer A with copy A, B with copy B, so the frame the GE is drawing is never written.
 *   - Dynamic instances (t48 = 4, LSW1 INST flag 0x20) are drawn by 0x137e4 through 0x33600(list, matrix, mat, mesh)
 *     into a per-frame matrix list ending in RET; every jal 0x33600 is wrapped: for a sprite mesh the RET becomes
 *     BASE / VADDR (buffer of the scene's parity) / RET.
 * The dcache is written back (cache 0x1b, as sceGu does at 0x209448) over every range written here. */
#include "lsw1_area.h"
#include "l1gloss_atan.h"

#ifdef L1SPR_HOST
#include <math.h>
#define l1s_sqrt(x) sqrtf(x)
#define l1s_wb(a, n) ((void)(a), (void)(n))
#else
static inline float l1s_sqrt(float x) { float r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }
static void l1s_wb(const void *a, u32 n)
{
    u32 p = (u32)a & ~63u, e = (u32)a + n;
    for (; p < e; p += 64) {   /* cache 0x1b, 0($a0) (Allegrex dcache hit writeback-invalidate; mips2 has no mnemonic) */
        register u32 a0 __asm__("$4") = p;
        __asm__ volatile(".word 0xbc9b0000" : : "r"(a0) : "memory");
    }
}
#endif

extern volatile float GAMEL1G_camera[26];   /* 0x2dbda0 camera struct copy (PS2 0x410b80): matrix rows right / up /
                                               forward / position, [16] = fov in radians (BOOT 0x21000 copies 0x68
                                               bytes and passes 0x2dbde0, 0x2dbde4 to the projection 0x2ca98) */

#define L1SPR_MAGIC 0x42423149u
#define L1SPR_VSZ 20                        /* SPRITE_VTYPE 0x19e: s16 uv, 8888 colour, float xyz at +8 */
#define L1SPR_MAXMESH 512

typedef struct { s32 mesh, bufA, bufB; u32 n, prog; s32 rec; float cen[3], inv[3]; } l1spr_ent;
typedef struct { float p[3], w, h; u32 flags; } l1spr_rec;
#define L1S_REL(f) ((u8 *)&(f) + (f))

/* counters for memory-only tests (module-relative address in work/inject/out_lsw1/blob_symbols.txt, same base as the game syms) */
volatile u32 l1spr_stat[12];  /* 0 static calls, 1 dynamic appends, 2 ext installs, 3 vertices written, 4 table meshes,
                                 5 table overflow, 6 ext pair outside pb+0x40's 16 MB, 7 reuse (t0) cancelled for a
                                 billboard mesh, 8 billboard mesh without a fresh list after 0x33600 (must stay 0),
                                 9 dynamic appends through 0x3ed4c (0x3f494), 10 scene scans, 11 frames (0x14280 calls) */
/* test aid: per buffer parity k, { l1spr_stat[11] of the last static fill, VU mem 22 x, z (float bits) } */
volatile u32 l1spr_last[2][3];

/* ---------------------------------------------------------------- camera -> VU mem 22 (x, z) */
/* sin_t[i] = (float)sin(i * 0.0001917476f) (DAT_003ed1c8), as l1gloss.c: float polynomial, <= 1-2 ulp; the low byte of
 * both values is replaced anyway */
static float l1s_sintab(int i)
{
    float x = (float)i * 0.0001917476f;
    int k = (int)(x * 0.636619772f + 0.5f);
    float r = (x - (float)k * 1.57079637f) - (float)k * -4.37113883e-8f, r2 = r * r, s, c;
    s = r * (1.0f + r2 * (-1.0f / 6 + r2 * (1.0f / 120 + r2 * (-1.0f / 5040 + r2 * (1.0f / 362880)))));
    c = 1.0f + r2 * (-0.5f + r2 * (1.0f / 24 + r2 * (-1.0f / 720 + r2 * (1.0f / 40320 + r2 * (-1.0f / 3628800)))));
    switch (k & 3) { case 0: return s; case 1: return c; case 2: return -s; default: return -c; }
}

/* FUN_0010d048(p1, p2): binary angle of (p1, p2), atan table DAT_0033ba30 */
static s32 l1s_atan(float p1, float p2)
{
    const unsigned short *T = l1gloss_atan_tab;
    u32 u;
    if (p1 == 0.0f) return p2 < 0.0f ? 0x8000 : 0;
    if (p2 == 0.0f) return p1 < 0.0f ? 0xc000 : 0x4000;
    if (p1 < 0.0f) {
        p1 = -p1;
        if (p2 < 0.0f) {
            p2 = -p2;
            u = p2 < p1 ? 0x4000u - T[(int)((p2 * 512.0f) / p1)] : T[(int)((p1 * 512.0f) / p2)];
            return (s32)((u & 0xffff) + 0x8000);
        }
        u = p2 < p1 ? 0x4000u - T[(int)((p2 * 512.0f) / p1)] : T[(int)((p1 * 512.0f) / p2)];
        return -(s32)(u & 0xffff);
    }
    if (p2 < 0.0f) {
        p2 = -p2;
        u = p2 < p1 ? 0x4000u - T[(int)((p2 * 512.0f) / p1)] : T[(int)((p1 * 512.0f) / p2)];
        return (s32)(0x8000 - (u & 0xffff));
    }
    u = p2 < p1 ? 0x4000u - T[(int)((p2 * 512.0f) / p1)] : T[(int)((p1 * 512.0f) / p2)];
    return (s32)(u & 0xffff);
}

static float l1s_c8, l1s_c10, l1s_cx, l1s_cz;
static int l1s_cok;

static void l1s_cam(void)
{
    float c8 = GAMEL1G_camera[8], c10 = GAMEL1G_camera[10];
    union { float f; u32 u; } x, z;
    s32 a;
    if (l1s_cok && c8 == l1s_c8 && c10 == l1s_c10) return;
    a = l1s_atan(-c8, -c10);                                       /* FUN_00119a08: (-DAT_00410ba0, -DAT_00410ba8) */
    x.f = l1s_sintab(((a + 0x4000) >> 1) & 0x7fff);                 /* FUN_00163f58 */
    x.u = (x.u & ~0xffu) | (u8)(s32)(l1s_sintab(((a + 0x2000) >> 1) & 0x7fff) * 64.0f + 96.0f);
    z.f = -l1s_sintab((a >> 1) & 0x7fff);
    z.u = (z.u & ~0xffu) | (u8)(s32)(l1s_sintab(((a + 0x6000) >> 1) & 0x7fff) * 64.0f + 96.0f);
    l1s_cx = x.f; l1s_cz = z.f; l1s_c8 = c8; l1s_c10 = c10; l1s_cok = 1;
}

/* ---------------------------------------------------------------- VU 772: GS sprites (screen aligned)
 * PS2 (prelit program 0x312d40, entry 772 -> 971..1070; mem 22 from FUN_00163f58; resident entry 8 = 585..618):
 *   c = P . (object -> GS matrix)                         GS units (1/16 pixel), centre 32768, w = view depth
 *   e = size.xy * (mem22.y, mem22.w) * vf12.x             mem22.y = W16 * 0.75 / (fov * 10240), mem22.w = H16 * 0.75 /
 *                                                         (fov * 3584), W16 = 10240, H16 = 3584: both 0.75 / fov;
 *                                                         vf12.x = sqrt(sum of the instance 3x3 squares) * 0.57735
 *   SPRITE: RGBAQ, ST (0,0,1), XYZ (c + e) / w, ST (1,1,1), XYZ (c - e) / w   (z of the centre, flat colour)
 *   instance flagged for clipping (resident entry 2: vi12 = 1): the sprite is dropped (both corners = c - e) when
 *   w < 0.25, when z < 0, or when a corner is more than 32752 units from the centre in x or y.
 * The GS matrix is view x projection (0.75 cot(fov/2), cot(fov/2): FUN_0011b400, camera +0x44 = 0.75) x viewport
 * ((W16 + 32) / 2 = 5136, -(H16 + 32) / 2 = -1808: FUN_00166f38), so the sprite is exactly the quad through P in the
 * camera plane with world half sizes size.x * S * kx along camera right and size.y * S * ky along camera up:
 *   kx = (0.75 / fov) / (5136 * 0.75 * cot(fov / 2)),  ky = (0.75 / fov) / (1808 * cot(fov / 2))
 * (all its corners have the centre's depth, as the GS sprite). Corner ST (0,0) = P + size.x kx R - size.y ky U (GS y
 * points down). The PSP draws that quad with the scene's own projection, so it keeps its PS2 size against the 3D scene
 * on the 16:9 screen. z < 0 is left to the GE (the quad has one depth: it is drawn or dropped as a whole).
 * Cost: per instance and frame one 3x3 inverse (about 80 float operations), per sprite about 70. */
#define L1S772_VX 5136.0f
#define L1S772_VY 1808.0f
#define L1S772_ASPECT 0.75f
/* memory-only tests: 0 instance fills, 1 sprites written, 2 sprites dropped (w < 0.25 / guard band), 3 fills skipped
 * (fov or cot <= 0, singular matrix) */
volatile u32 l1spr772_stat[4];
/* last fill, float bits: fov, kx, ky, S, depth w of its last sprite, its first vertex x, y, z (as written) */
volatile u32 l1spr772_last[8];

static float l1s7_fov, l1s7_kx, l1s7_ky, l1s7_gx, l1s7_gy, l1s7_sx, l1s7_sy;
static int l1s7_ok;

static int l1s_cam772(void)
{
    float fov = GAMEL1G_camera[16], s, c, cot;
    s32 i;
    if (l1s7_ok && fov == l1s7_fov) return l1s7_ok > 0;
    l1s7_fov = fov; l1s7_ok = -1;
    if (!(fov > 0.0f)) return 0;
    i = (s32)(fov * 5215.189f);                                   /* FUN_0011b400 */
    s = l1s_sintab((i >> 1) & 0x7fff); c = l1s_sintab(((i + 0x4000) >> 1) & 0x7fff);
    if (!(s > 0.0f) || !(c > 0.0f)) return 0;
    cot = c / s;
    l1s7_sx = 10240.0f * (0.75f / (fov * 10240.0f));              /* FUN_00163f58: mem 22 y, w (640 x 224) */
    l1s7_sy = 3584.0f * (0.75f / (fov * 3584.0f));
    l1s7_gx = L1S772_VX * L1S772_ASPECT * cot; l1s7_gy = L1S772_VY * cot;
    l1s7_kx = l1s7_sx / l1s7_gx; l1s7_ky = l1s7_sy / l1s7_gy;
    l1s7_ok = 1;
    return 1;
}

static inline float l1s_abs(float x) { return x < 0.0f ? -x : x; }

/* M: rows of the block matrix (vertex -> world; rows 0..2 carry the generator's scale 1 / inv[], row 3 = translation) */
static void l1s_fill772(l1spr_ent *e, const float *M, u8 *vb)
{
    const l1spr_rec *R = (const l1spr_rec *)L1S_REL(e->rec);
    float C[15], W[3][3], I[3][3], a[3], b[3], det, S, w = 0.0f;
    union { float f; u32 u; } t;
    u32 j;
    int i, k;
    if (!e->n) return;
    if (!l1s_cam772()) { l1spr772_stat[3]++; return; }
    for (i = 0; i < 15; i++) C[i] = GAMEL1G_camera[i];
    for (i = 0; i < 3; i++) for (k = 0; k < 3; k++) W[i][k] = M[i * 4 + k];
    S = 0.0f;                                                     /* resident entry 8, on the instance matrix */
    for (i = 0; i < 3; i++) S += (W[i][0] * W[i][0] + W[i][1] * W[i][1] + W[i][2] * W[i][2]) * e->inv[i] * e->inv[i];
    S = l1s_sqrt(S) * 0.57735f;
    det = W[0][0] * (W[1][1] * W[2][2] - W[1][2] * W[2][1]) - W[0][1] * (W[1][0] * W[2][2] - W[1][2] * W[2][0])
        + W[0][2] * (W[1][0] * W[2][1] - W[1][1] * W[2][0]);
    if (det == 0.0f) { l1spr772_stat[3]++; return; }
    det = 1.0f / det;
    for (i = 0; i < 3; i++) for (k = 0; k < 3; k++) {
        int r1 = (k + 1) % 3, r2 = (k + 2) % 3, c1 = (i + 1) % 3, c2 = (i + 2) % 3;
        I[i][k] = (W[r1][c1] * W[r2][c2] - W[r1][c2] * W[r2][c1]) * det;
    }
    for (k = 0; k < 3; k++) {                                     /* camera right / up in vertex space, per unit size */
        a[k] = (C[0] * I[0][k] + C[1] * I[1][k] + C[2] * I[2][k]) * S * l1s7_kx;
        b[k] = (C[4] * I[0][k] + C[5] * I[1][k] + C[6] * I[2][k]) * S * l1s7_ky;
    }
    for (j = 0; j < e->n; j++) {
        const l1spr_rec *s = &R[j];
        float p[3], v[3], ax[3], by[3];
        float *o = (float *)(vb + j * 4 * L1SPR_VSZ + 8);
        int drop;
        for (k = 0; k < 3; k++) p[k] = (s->p[k] - e->cen[k]) * e->inv[k];
        for (k = 0; k < 3; k++) v[k] = p[0] * W[0][k] + p[1] * W[1][k] + p[2] * W[2][k] + M[12 + k] - C[12 + k];
        w = v[0] * C[8] + v[1] * C[9] + v[2] * C[10];
        drop = w < 0.25f;
        if (!drop) {
            float q = 1.0f / w;
            float cx = l1s7_gx * (v[0] * C[0] + v[1] * C[1] + v[2] * C[2]) * q, hx = l1s_abs(s->w) * S * l1s7_sx * q;
            float cy = l1s7_gy * (v[0] * C[4] + v[1] * C[5] + v[2] * C[6]) * q, hy = l1s_abs(s->h) * S * l1s7_sy * q;
            drop = l1s_abs(cx) + hx > 32752.0f || l1s_abs(cy) + hy > 32752.0f;
        }
        if (drop) {
            for (i = 0; i < 4; i++, o += L1SPR_VSZ / 4) { o[0] = p[0]; o[1] = p[1]; o[2] = p[2]; }
            l1spr772_stat[2]++;
            continue;
        }
        for (k = 0; k < 3; k++) { ax[k] = a[k] * s->w; by[k] = b[k] * s->h; }
        for (k = 0; k < 3; k++) {
            o[k] = p[k] + ax[k] - by[k];                          /* ST 00 */
            o[L1SPR_VSZ / 4 + k] = p[k] - ax[k] - by[k];          /* ST 10 */
            o[2 * (L1SPR_VSZ / 4) + k] = p[k] + ax[k] + by[k];    /* ST 01 */
            o[3 * (L1SPR_VSZ / 4) + k] = p[k] - ax[k] + by[k];    /* ST 11 */
        }
        l1spr772_stat[1]++;
    }
    l1s_wb(vb, e->n * 4 * L1SPR_VSZ);
    l1spr_stat[3] += e->n * 4;
    l1spr772_stat[0]++;
    t.f = l1s7_fov; l1spr772_last[0] = t.u; t.f = l1s7_kx; l1spr772_last[1] = t.u; t.f = l1s7_ky; l1spr772_last[2] = t.u;
    t.f = S; l1spr772_last[3] = t.u; t.f = w; l1spr772_last[4] = t.u;
    for (k = 0; k < 3; k++) l1spr772_last[5 + k] = *(u32 *)(vb + (e->n - 1) * 4 * L1SPR_VSZ + 8 + 4 * k);
}

/* ---------------------------------------------------------------- vertices */
static void l1s_fill(l1spr_ent *e, const float *M, u8 *vb)
{
    const l1spr_rec *R = (const l1spr_rec *)L1S_REL(e->rec);
    float r[3], l, dyf = 0.0f;
    u32 j;
    int i;
    if (e->prog == 772) { l1s_fill772(e, M, vb); return; }
    if (e->prog != 774 || !e->n) return;
    for (i = 0; i < 3; i++) r[i] = M[i * 4] * l1s_cx + M[i * 4 + 2] * l1s_cz;    /* resident entry 8 */
    l = l1s_sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]);
    if (l > 0.0f) { l = 1.0f / l; r[0] *= l; r[1] *= l; r[2] *= l; }
    for (j = 0; j < e->n; j++) {
        const l1spr_rec *s = &R[j];
        float rx = r[0] * s->w, ry = r[1] * s->w, rz = r[2] * s->w, h = s->h, C[4][3];
        if (s->flags & 1) {                                        /* first sprite of the VU call: r.xyz */
            dyf = ry;
            C[0][1] = s->p[1] - ry + h; C[1][1] = s->p[1] + ry + h; C[2][1] = s->p[1] - ry - h; C[3][1] = s->p[1] + ry - h;
        } else {                                                   /* r.xz; lower corners keep the first's r.y*w */
            C[0][1] = s->p[1] + h; C[1][1] = s->p[1] + h; C[2][1] = s->p[1] - dyf - h; C[3][1] = s->p[1] + dyf - h;
        }
        C[0][0] = C[2][0] = s->p[0] - rx; C[1][0] = C[3][0] = s->p[0] + rx;
        C[0][2] = C[2][2] = s->p[2] - rz; C[1][2] = C[3][2] = s->p[2] + rz;
        for (i = 0; i < 4; i++) {
            float *o = (float *)(vb + (j * 4 + i) * L1SPR_VSZ + 8);
            o[0] = (C[i][0] - e->cen[0]) * e->inv[0];
            o[1] = (C[i][1] - e->cen[1]) * e->inv[1];
            o[2] = (C[i][2] - e->cen[2]) * e->inv[2];
        }
    }
    l1s_wb(vb, e->n * 4 * L1SPR_VSZ);
    l1spr_stat[3] += e->n * 4;
}

static inline u32 l1s_base(const void *a) { return 0x10000000u | (((u32)a >> 24) & 0xffu) << 16; }
static inline u32 l1s_vaddr(const void *a) { return 0x01000000u | ((u32)a & 0xffffffu); }

/* ---------------------------------------------------------------- static instances: wrap jal 0x3f590 at 0x3322c */
void l1spr_static_pre(u32 *regs)
{
    u8 *cp = (u8 *)regs[4], *pb = (u8 *)(regs[6] - 0x80), *ext, *vb;
    u32 *d = (u32 *)(pb + 0xc0), i, k;
    l1spr_ent *T;
    if (d[0] != L1SPR_MAGIC) return;
    if (cp == pb + 0x40) k = 1; else if (cp == pb + 8) k = 0; else return;
    l1spr_stat[0]++;
    l1s_cam();
    T = (l1spr_ent *)L1S_REL(d[1]);
    for (i = 0; i < d[2]; i++) l1s_fill(&T[i], (const float *)(pb + 0x80), k ? L1S_REL(T[i].bufB) : L1S_REL(T[i].bufA));
    { union { float f; u32 u; } x, z; x.f = l1s_cx; z.f = l1s_cz;
      l1spr_last[k][0] = l1spr_stat[11]; l1spr_last[k][1] = x.u; l1spr_last[k][2] = z.u; }
    /* the copy ends in a jump to its ext slot (one billboard mesh per static block: gen_disp clones the rest) */
    ext = pb + 0xd0;
    if (((u32)ext ^ (u32)(pb + 0x40)) & 0x0f000000u) ext = pb - 0x20;
    if (((u32)ext ^ (u32)(pb + 0x40)) & 0x0f000000u) { l1spr_stat[6]++; return; }
    ext += 16 * k;
    vb = k ? L1S_REL(T[0].bufB) : L1S_REL(T[0].bufA);
    ((u32 *)ext)[3] = l1spr_stat[11];                              /* spare word behind the RET: frame of this fill (tests) */
    if (((u32 *)ext)[1] != l1s_vaddr(vb) || *(u32 *)(cp + 0x34) >> 24 != 0x08) {
        ((u32 *)ext)[0] = l1s_base(vb); ((u32 *)ext)[1] = l1s_vaddr(vb); ((u32 *)ext)[2] = 0x0b000000u;
        l1s_wb(ext, 12);
        *(u32 *)(cp + 0x34) = 0x08000000u | ((u32)ext & 0xffffffu);  /* was RET; BASE = pb+0x40's (block word 0) */
        l1s_wb(cp + 0x34, 4);
        l1spr_stat[2]++;
    }
}

/* ---------------------------------------------------------------- per scene: sprite mesh table, parity */
static u8 *l1s_scene, *l1s_master, *l1s_itab;
static u32 l1s_nrec, l1s_ninst;
u32 l1spr_n;                                 /* entries of l1spr_tab (not static: read by the memory test) */
static u8 *l1s_lo, *l1s_hi;
struct { u8 *mesh; l1spr_ent *e; u32 *d; } l1spr_tab[L1SPR_MAXMESH];
static u16 l1s_ord[L1SPR_MAXMESH];             /* indices of l1spr_tab by mesh (l1s_scan) */

static void l1s_scan(u8 *sc)
{
    u32 ii, i;
    l1s_scene = sc; l1s_master = *(u8 **)(sc + 8); l1s_nrec = *(u32 *)(sc + 4);
    l1s_ninst = *(u32 *)(sc + 0x10); l1s_itab = *(u8 **)(sc + 0x14);
    l1spr_n = 0; l1s_lo = (u8 *)0xffffffffu; l1s_hi = 0;
    for (ii = 0; ii < l1s_ninst; ii++) {
        u8 *e = l1s_itab + 12 * ii, *rec, *pb;
        u32 *d;
        if (!*(u32 *)e) continue;
        i = **(u32 **)(e + 8);                                     /* recarr[0], as 0x3404c */
        if (!i || i >= l1s_nrec) continue;
        rec = l1s_master + 8 * i;
        if (rec[-8] != 0x83) continue;
        pb = (u8 *)((u32)rec[-6] << 24 | (u32)rec[-2] << 16 | *(u16 *)(rec - 4));
        if ((u32)pb & 15) continue;
#ifndef L1SPR_HOST
        if ((u32)pb < 0x08000000u || (u32)pb >= 0x0a000000u) continue;
#endif
        d = (u32 *)(pb + 0xc0);
        if (d[0] != L1SPR_MAGIC) continue;
        for (i = 0; i < d[2]; i++) {
            l1spr_ent *t = (l1spr_ent *)L1S_REL(d[1]) + i;
            if (l1spr_n >= L1SPR_MAXMESH) { l1spr_stat[5]++; break; }
            l1spr_tab[l1spr_n].mesh = L1S_REL(t->mesh); l1spr_tab[l1spr_n].e = t; l1spr_tab[l1spr_n].d = d;
            if (l1spr_tab[l1spr_n].mesh < l1s_lo) l1s_lo = l1spr_tab[l1spr_n].mesh;
            if (l1spr_tab[l1spr_n].mesh > l1s_hi) l1s_hi = l1spr_tab[l1spr_n].mesh;
            l1spr_n++;
        }
    }
    /* l1s_ord: the table's indices sorted by mesh, stable (equal meshes keep table order), for l1s_find */
    for (ii = 0; ii < l1spr_n; ii++) {
        u32 k = ii; u8 *ms = l1spr_tab[ii].mesh;
        while (k && l1spr_tab[l1s_ord[k - 1]].mesh > ms) { l1s_ord[k] = l1s_ord[k - 1]; k--; }
        l1s_ord[k] = (u16)ii;
    }
    l1spr_stat[4] = l1spr_n; l1spr_stat[10]++;
}

/* wrap jal 0x33104 at 0x14280 (a0 = scene, delay slot `move a0,fp`) */
void l1spr_scene_pre(u32 *regs)
{
    u8 *sc = (u8 *)regs[4];
    l1spr_stat[11]++;
    if (sc != l1s_scene || *(u8 **)(sc + 8) != l1s_master || *(u32 *)(sc + 4) != l1s_nrec
        || *(u32 *)(sc + 0x10) != l1s_ninst || *(u8 **)(sc + 0x14) != l1s_itab) l1s_scan(sc);
}

/* ---------------------------------------------------------------- every jal 0x33600 (list, matrix, material, mesh, t0 = reuse) */
static u32 *l1s_pp, *l1s_p0;
static const float *l1s_M;
static s32 l1s_hit;

static s32 l1s_find(const u8 *mesh)
{
    u32 lo = 0, hi = l1spr_n, i;
    if (!mesh || mesh < l1s_lo || mesh > l1s_hi) return -1;
    while (lo < hi) { u32 mid = (lo + hi) >> 1; if (l1spr_tab[l1s_ord[mid]].mesh < mesh) lo = mid + 1; else hi = mid; }
    if (lo == l1spr_n || l1spr_tab[i = l1s_ord[lo]].mesh != mesh) return -1;
    return l1spr_tab[i].d[0] == L1SPR_MAGIC ? (s32)i : -1;      /* the first entry of that mesh in table order, as before */
}

static void l1s_dyn_arm(u32 *regs, const u8 *mesh)
{
    l1s_pp = (u32 *)regs[4]; l1s_M = (const float *)regs[5];
    l1s_hit = l1s_pp && l1s_M ? l1s_find(mesh) : -1;
    l1s_p0 = l1s_pp ? (u32 *)*l1s_pp : 0;
    /* 0x33600 returns t0 and writes nothing when t0 != 0 and the material type (+0x2c9) repeats (0x14b58 passes the
     * previous part's list): a billboard needs its own list end, so it never reuses one. A later part may reuse the
     * billboard's list; the BASE / VADDR behind its matrix is harmless for a mesh that sets its own. */
    if (l1s_hit >= 0 && regs[8]) { regs[8] = 0; l1spr_stat[7]++; }
}

void l1spr_dyn_pre(u32 *regs) { l1s_dyn_arm(regs, (const u8 *)regs[7]); }

/* 0x3f494 in 0x3ed4c (dynamic clip path, reached from 0x14b58 through 0x33ff4): a3 = 0, the part's mesh is in s2 */
void l1spr_dynclip_pre(u32 *regs)
{
    l1s_dyn_arm(regs, (const u8 *)regs[18]);
    if (l1s_hit >= 0) l1spr_stat[9]++;
}

void l1spr_dyn_post(u32 *regs)
{
    u32 *end, par;
    u8 *vb;
    s32 i = l1s_hit;
    (void)regs;
    l1s_hit = -1;
    if (i < 0) return;
    end = (u32 *)*l1s_pp;
    if (end == l1s_p0 || end[-1] != 0x0b000000u) { l1spr_stat[8]++; return; }
    par = (*(u32 *)(l1s_scene + 0x74) & 0x8000u) ? 1 : 0;        /* the copy / buffer of the frame being built */
    l1s_cam();
    vb = par ? L1S_REL(l1spr_tab[i].e->bufB) : L1S_REL(l1spr_tab[i].e->bufA);
    l1s_fill(l1spr_tab[i].e, l1s_M, vb);
    end[-1] = l1s_base(vb); end[0] = l1s_vaddr(vb); end[1] = 0x0b000000u;
    l1s_wb(end - 1, 12);
    *l1s_pp = (u32)(end + 2);
    l1spr_stat[1]++;
}

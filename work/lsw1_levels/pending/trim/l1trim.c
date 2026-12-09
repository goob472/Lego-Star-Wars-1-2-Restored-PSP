/* l1trim.c - CPU clipping of the scene triangles the PSP GE drops (guard band), LSW1 levels on the LSW2 PSP engine.
 * NOT BUILT, NOT TESTED IN GAME (pending/trim): copy it with hooks_trim.txt (+ game_syms_trim.txt, comments only) to
 * work/lsw1_levels/src to build it. Design, evidence and open questions: DESIGN.md in this folder.
 *
 * Problem: the GE throws a whole triangle away when one of its vertices in front of the eye projects outside the
 * 4096 x 4096 guard band (the PS2 clips). With a low camera (podrace death cut: 0.2 above the ground) the floor and
 * wall triangles beside the camera vanish.
 *
 * What this does, per frame and per drawn scene (wrap of `jal 0x140c0` at 0x307c8, POST):
 *   - picks the visible static instances whose BNDS box is within l1trim_radius of the camera (nearest first),
 *   - walks their opaque parts' mesh GE lists (VTYPE / BASE / VADDR / PRIM), transforms the vertices to camera space
 *     with the instance's float world matrix (pb+0x80) and the view matrix of the scene's render state
 *     (*(scene+0x80)+0x110, the matrix FUN_00033104 gives FUN_0003f590),
 *   - for every triangle with an UNSAFE vertex (behind z = 1.002 near, or outside the detect cone = 1700 px of the
 *     2048 px guard band) that is not trivially outside the view frustum: Sutherland-Hodgman clip against the SAFE
 *     region (z >= 1.002 near, |x|,|y| inside the 1000 px cone), all attributes interpolated, positions kept in the
 *     mesh's own (quantised) object space, same VTYPE, written as plain triangles into a scratch vertex buffer,
 *   - builds one small GE list per (instance, part):
 *        [copy of the mesh header, <= 0x50 bytes][NOP | header length]      <- what code reading a "mesh" expects
 *        [the mesh's own state commands up to its last PRIM (TEXSCALE/TEXOFFSET, VTYPE, cull off, ...)]
 *        [BASE, VADDR -> scratch][PRIM triangles, n][the state commands after the last PRIM (cull on, ...)]
 *        [BASE, JUMP -> the original mesh list]      (its RET returns to the master list: no extra call level)
 * and at DLIST_FIXUP time (wrap of `jal 0x1359c` at 0x2f424, POST; the GE is idle there, the engine patches the
 * master list in the same place) retargets the part's 0x82 master record (BASE + CALL mesh) to that list, after
 * putting last frame's records back. The engine only ever rewrites bytes 3 and 7 of those records (0x12364: CALL on /
 * NOP), so matrix (the 0x83 record before it), material block and draw order stay the engine's.
 * Scratch is double buffered: the GE draws frame N-1 while the CPU builds frame N (see 0x2f384), the parity flips in
 * the fixup hook. Opaque double draw of a triangle the GE did not drop is harmless, so the detection is conservative.
 *
 * Why not FUN_00033600 + the material's dynamic list (the first plan): 0x33600 only writes a matrix list into the
 * render stream; the draw itself is the {0x8c matrix, 0x82 mesh} record pair 0x137e4 appends at material struct
 * +0x30, and gen_disp sizes that buffer to exactly 1 + 2 * (dynamic draws of the material) records - no room.
 * Static instances need no matrix anyway (their 0x83 record already calls the instance's own block).
 *
 * Limits: opaque materials only ((mat+0x270 & 0xf) == 0, mat+0x2c9 == 0); static instances only (t48 bit 0);
 * unindexed, unskinned vertex types (any tc / colour / normal / position format: 0x116 0x11e 0x122 0x19e 0x1a2 ...);
 * triangle lists, strips, fans; l1trim_budget vertices per frame; fixed scratch (overflow counters in l1trim_stat).
 * The dcache is written back (cache 0x1b, as sceGu does at 0x209448) over every range written here.
 * Host self test: test/l1trim_host.c (#define L1TRIM_HOST, includes this file), test/run_selftest.sh. */
#ifdef L1TRIM_HOST
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef signed char s8; typedef short s16; typedef int s32;
static u8 *volatile GAME_cur_area;
#define l1t_wb(a, n) ((void)(a), (void)(n))
#define L1T_PTR_OK(p) ((u32)(p) != 0 && !((u32)(p) & 3))
#else
#include "lsw1_area.h"
static void l1t_wb(const void *a, u32 n)
{
    u32 p = (u32)a & ~63u, e = (u32)a + n;
    for (; p < e; p += 64) {   /* cache 0x1b, 0($a0) (Allegrex dcache hit writeback-invalidate; mips2 has no mnemonic) */
        register u32 a0 __asm__("$4") = p;
        __asm__ volatile(".word 0xbc9b0000" : : "r"(a0) : "memory");
    }
}
#define L1T_PTR_OK(p) ((u32)(p) >= 0x08800000u && (u32)(p) < 0x0a000000u && !((u32)(p) & 3))
#endif

/* ---------------------------------------------------------------- tunables */
#define L1T_FIRST_AREA 197          /* LSW1 areas (l1gloss_dirs.h: L1GLOSS_FIRST_AREA / L1GLOSS_NUM_AREAS) */
#define L1T_NUM_AREAS  106
#define L1T_MAXCAND    32           /* near instances looked at per scene, nearest first */
#define L1T_MAXBATCH   48           /* (instance, part) lists per frame */
#define L1T_VBYTES     0x6000       /* scratch vertices per parity */
#define L1T_LWORDS     0x0800       /* scratch list words per parity (a list: 20 header words + ~20) */
#define L1T_MAXST      24           /* state commands of a mesh list (TEXSCALE.., VTYPE, pre, post) */
#define L1T_MAXCMD     8192         /* words walked per mesh list */
#define L1T_HDR        0x50         /* bytes of the mesh header copied in front of a list */
#define L1T_MAXP       10           /* polygon vertices (3 + 5 planes = 8) */
#define L1T_SCREEN_W   240.0f       /* viewport half size in px (0x35d2c: 480 / 2 * 1.0, 272 / -2 * 1.0) */
#define L1T_SCREEN_H   136.0f
#define L1T_PX_DETECT  1700.0f      /* a vertex further from the centre than this is treated as dropped (band: 2048) */
#define L1T_PX_SAFE    1000.0f      /* clip cone (must contain the screen: 240 / 136 px) */
#define L1T_NEAR_K     1.002f       /* clip at near * this */
#define L1T_FRUSTUM_K  1.1f         /* trivial reject cone = NDC 1.1 */

volatile u32 l1trim_on = 1;             /* bit 0 enable, bit 1 every area (not only LSW1 areas) */
volatile u32 l1trim_budget = 4000;      /* vertices transformed per frame */
volatile float l1trim_radius = 8.0f;    /* instances whose BNDS box is nearer than this to the camera */
/* counters for memory-only tests (module-relative address in work/inject/out_lsw1/blob_symbols.txt) */
volatile u32 l1trim_stat[16];   /* 0 scenes scanned, 1 instances scanned, 2 meshes walked, 3 vertices transformed,
                                   4 triangles clipped, 5 vertices written, 6 lists built, 7 records retargeted,
                                   8 records put back, 9 budget exhausted, 10 vertex scratch full, 11 list scratch /
                                   batch table full, 12 unsupported mesh, 13 scene skipped (bounds / projection),
                                   14 record not as expected (left alone), 15 fixups (frames) */

/* ---------------------------------------------------------------- GE vertex layout */
typedef struct { u8 size, al, tcf, tco, cf, co, nf, no, pf, po; } l1t_fmt;

/* weights, tc, colour, normal, position, each aligned to its component size, the vertex to the largest */
static int l1t_layout(u32 vt, l1t_fmt *f)
{
    static const u8 csz[4] = { 0, 1, 2, 4 };
    u32 o = 0, al = 1, s;
    if (vt & 0x009dde00u) return 0;                 /* weights, indices, morph targets, through mode */
    f->tcf = vt & 3; f->cf = (vt >> 2) & 7; f->nf = (vt >> 5) & 3; f->pf = (vt >> 7) & 3;
    if (!f->pf || (f->cf && f->cf < 4)) return 0;
    f->tco = f->co = f->no = 0;
    if (f->tcf) { s = csz[f->tcf]; o = (o + s - 1) & ~(s - 1); f->tco = (u8)o; o += 2 * s; if (s > al) al = s; }
    if (f->cf) { s = f->cf == 7 ? 4 : 2; o = (o + s - 1) & ~(s - 1); f->co = (u8)o; o += s; if (s > al) al = s; }
    if (f->nf) { s = csz[f->nf]; o = (o + s - 1) & ~(s - 1); f->no = (u8)o; o += 3 * s; if (s > al) al = s; }
    s = csz[f->pf]; o = (o + s - 1) & ~(s - 1); f->po = (u8)o; o += 3 * s; if (s > al) al = s;
    f->size = (u8)((o + al - 1) & ~(al - 1)); f->al = (u8)al;
    return 1;
}

/* attributes carried through the clipper, raw vertex units: 0-2 position, 3-4 uv, 5-8 colour, 9-11 normal */
#define L1T_NA 12
typedef struct { float c[3]; float a[L1T_NA]; } l1t_cv;

static inline void l1t_pos(const u8 *v, const l1t_fmt *f, float *o)
{
    const u8 *p = v + f->po;
    if (f->pf == 2) { o[0] = (float)((const s16 *)p)[0]; o[1] = (float)((const s16 *)p)[1]; o[2] = (float)((const s16 *)p)[2]; }
    else if (f->pf == 3) { o[0] = ((const float *)p)[0]; o[1] = ((const float *)p)[1]; o[2] = ((const float *)p)[2]; }
    else { o[0] = (float)((const s8 *)p)[0]; o[1] = (float)((const s8 *)p)[1]; o[2] = (float)((const s8 *)p)[2]; }
}

static void l1t_dec(const u8 *v, const l1t_fmt *f, float *a)
{
    int i;
    l1t_pos(v, f, a);
    for (i = 3; i < L1T_NA; i++) a[i] = 0.0f;
    if (f->tcf == 1) { a[3] = (float)v[f->tco]; a[4] = (float)v[f->tco + 1]; }
    else if (f->tcf == 2) { a[3] = (float)((const u16 *)(v + f->tco))[0]; a[4] = (float)((const u16 *)(v + f->tco))[1]; }
    else if (f->tcf == 3) { a[3] = ((const float *)(v + f->tco))[0]; a[4] = ((const float *)(v + f->tco))[1]; }
    if (f->cf == 7) for (i = 0; i < 4; i++) a[5 + i] = (float)v[f->co + i];
    else if (f->cf) {
        u32 c = *(const u16 *)(v + f->co);
        if (f->cf == 5) { a[5] = (float)(c & 31); a[6] = (float)((c >> 5) & 31); a[7] = (float)((c >> 10) & 31); a[8] = (float)(c >> 15); }
        else if (f->cf == 4) { a[5] = (float)(c & 31); a[6] = (float)((c >> 5) & 63); a[7] = (float)(c >> 11); }
        else { a[5] = (float)(c & 15); a[6] = (float)((c >> 4) & 15); a[7] = (float)((c >> 8) & 15); a[8] = (float)(c >> 12); }
    }
    if (f->nf == 1) for (i = 0; i < 3; i++) a[9 + i] = (float)((const s8 *)(v + f->no))[i];
    else if (f->nf == 2) for (i = 0; i < 3; i++) a[9 + i] = (float)((const s16 *)(v + f->no))[i];
    else if (f->nf == 3) for (i = 0; i < 3; i++) a[9 + i] = ((const float *)(v + f->no))[i];
}

static s32 l1t_rnd(float x, s32 lo, s32 hi)
{
    s32 r;
    if (!(x > (float)lo)) return lo;                /* also NaN */
    if (x >= (float)hi) return hi;
    r = (s32)(x + (x < 0.0f ? -0.5f : 0.5f));
    return r < lo ? lo : r > hi ? hi : r;
}

static void l1t_enc(u8 *v, const l1t_fmt *f, const float *a)
{
    u32 i;
    for (i = 0; i < f->size; i++) v[i] = 0;
    if (f->tcf == 1) { v[f->tco] = (u8)l1t_rnd(a[3], 0, 255); v[f->tco + 1] = (u8)l1t_rnd(a[4], 0, 255); }
    else if (f->tcf == 2) { ((u16 *)(v + f->tco))[0] = (u16)l1t_rnd(a[3], 0, 65535); ((u16 *)(v + f->tco))[1] = (u16)l1t_rnd(a[4], 0, 65535); }
    else if (f->tcf == 3) { ((float *)(v + f->tco))[0] = a[3]; ((float *)(v + f->tco))[1] = a[4]; }
    if (f->cf == 7) for (i = 0; i < 4; i++) v[f->co + i] = (u8)l1t_rnd(a[5 + i], 0, 255);
    else if (f->cf == 5) *(u16 *)(v + f->co) = (u16)(l1t_rnd(a[5], 0, 31) | l1t_rnd(a[6], 0, 31) << 5 | l1t_rnd(a[7], 0, 31) << 10 | l1t_rnd(a[8], 0, 1) << 15);
    else if (f->cf == 4) *(u16 *)(v + f->co) = (u16)(l1t_rnd(a[5], 0, 31) | l1t_rnd(a[6], 0, 63) << 5 | l1t_rnd(a[7], 0, 31) << 11);
    else if (f->cf == 6) *(u16 *)(v + f->co) = (u16)(l1t_rnd(a[5], 0, 15) | l1t_rnd(a[6], 0, 15) << 4 | l1t_rnd(a[7], 0, 15) << 8 | l1t_rnd(a[8], 0, 15) << 12);
    if (f->nf == 1) for (i = 0; i < 3; i++) ((s8 *)(v + f->no))[i] = (s8)l1t_rnd(a[9 + i], -128, 127);
    else if (f->nf == 2) for (i = 0; i < 3; i++) ((s16 *)(v + f->no))[i] = (s16)l1t_rnd(a[9 + i], -32768, 32767);
    else if (f->nf == 3) for (i = 0; i < 3; i++) ((float *)(v + f->no))[i] = a[9 + i];
    if (f->pf == 2) for (i = 0; i < 3; i++) ((s16 *)(v + f->po))[i] = (s16)l1t_rnd(a[i], -32768, 32767);
    else if (f->pf == 3) for (i = 0; i < 3; i++) ((float *)(v + f->po))[i] = a[i];
    else for (i = 0; i < 3; i++) ((s8 *)(v + f->po))[i] = (s8)l1t_rnd(a[i], -128, 127);
}

/* ---------------------------------------------------------------- camera space regions */
static float l1t_zn, l1t_zs;                /* near, clip z */
static float l1t_gx, l1t_gy;                /* detect cone |x| <= gx z */
static float l1t_sx, l1t_sy;                /* safe (clip) cone */
static float l1t_fx, l1t_fy;                /* view frustum (trivial reject) */

/* p0 / p5 = projection [0] / [5] (x_ndc = p0 x / z), zn = near plane distance */
static void l1t_setproj(float p0, float p5, float zn)
{
    l1t_zn = zn; l1t_zs = zn * L1T_NEAR_K;
    l1t_gx = L1T_PX_DETECT / (L1T_SCREEN_W * p0); l1t_gy = L1T_PX_DETECT / (L1T_SCREEN_H * p5);
    l1t_sx = L1T_PX_SAFE / (L1T_SCREEN_W * p0); l1t_sy = L1T_PX_SAFE / (L1T_SCREEN_H * p5);
    l1t_fx = L1T_FRUSTUM_K / p0; l1t_fy = L1T_FRUSTUM_K / p5;
}

/* bit 0: unsafe (the GE may drop a triangle with this vertex); bits 1-5: outside a view frustum plane */
static inline u32 l1t_code(const float *c)
{
    float x = c[0], y = c[1], z = c[2], g = l1t_gx * z, h = l1t_gy * z, fx = l1t_fx * z, fy = l1t_fy * z;
    u32 o = 0;
    if (z < l1t_zs || x > g || x < -g || y > h || y < -h) o = 1;
    if (z < l1t_zn) o |= 2;
    if (x > fx) o |= 4;
    if (x < -fx) o |= 8;
    if (y > fy) o |= 16;
    if (y < -fy) o |= 32;
    return o;
}

/* signed distance (not normalised) to safe plane k, >= 0 inside */
static inline float l1t_pd(const float *c, int k)
{
    switch (k) {
    case 0: return c[2] - l1t_zs;
    case 1: return l1t_sx * c[2] - c[0];
    case 2: return l1t_sx * c[2] + c[0];
    case 3: return l1t_sy * c[2] - c[1];
    default: return l1t_sy * c[2] + c[1];
    }
}

static l1t_cv l1t_pa[L1T_MAXP], l1t_pb[L1T_MAXP];

/* Sutherland-Hodgman against the 5 safe planes. tri[3] -> polygon (same winding); returns its vertex count (0 or
 * >= 3) and the vertices through *out. The crossing point is always computed from the inside vertex, so an edge
 * shared by two triangles (walked in opposite directions) gets bit-identical new vertices: no cracks. */
static int l1t_clip(const l1t_cv *tri, const l1t_cv **out)
{
    l1t_cv *src = l1t_pa, *dst = l1t_pb, *t;
    int n = 3, k, i, j, m;
    src[0] = tri[0]; src[1] = tri[1]; src[2] = tri[2];
    for (k = 0; k < 5 && n >= 3; k++) {
        float dc = l1t_pd(src[0].c, k), dn;
        m = 0;
        for (i = 0; i < n; i++, dc = dn) {
            const l1t_cv *a = &src[i], *b = &src[i + 1 == n ? 0 : i + 1];
            dn = l1t_pd(b->c, k);
            if (dc >= 0.0f) { if (m < L1T_MAXP) dst[m++] = *a; }
            if ((dc >= 0.0f) != (dn >= 0.0f) && m < L1T_MAXP) {
                const l1t_cv *in = dc >= 0.0f ? a : b, *ou = dc >= 0.0f ? b : a;
                float di = dc >= 0.0f ? dc : dn, d_o = dc >= 0.0f ? dn : dc, s = di / (di - d_o);
                l1t_cv *x = &dst[m++];
                for (j = 0; j < 3; j++) x->c[j] = in->c[j] + s * (ou->c[j] - in->c[j]);
                for (j = 0; j < L1T_NA; j++) x->a[j] = in->a[j] + s * (ou->a[j] - in->a[j]);
            }
        }
        n = m; t = src; src = dst; dst = t;
    }
    *out = src;
    return n >= 3 ? n : 0;
}

/* ---------------------------------------------------------------- scratch, frame state */
static u8 l1t_vbuf[2][L1T_VBYTES] __attribute__((aligned(64)));
static u32 l1t_lbuf[2][L1T_LWORDS] __attribute__((aligned(64)));
static u32 l1t_par, l1t_vcur, l1t_lcur;     /* parity being built, cursors (bytes / words) */
static u32 l1t_bud;                          /* vertices left this frame */
typedef struct { u8 *rec; u32 list, orig; } l1t_patch;
static l1t_patch l1t_pend[L1T_MAXBATCH], l1t_live[L1T_MAXBATCH];
static u32 l1t_npend, l1t_nlive;
static u8 *l1t_seen[4];                      /* scenes scanned this frame */
static u32 l1t_nseen;

static inline u32 l1t_tgt(const u8 *rec) { return (u32)rec[2] << 24 | (u32)rec[6] << 16 | (u32)rec[5] << 8 | rec[4]; }
static void l1t_settgt(u8 *rec, u32 a)
{
    rec[2] = (u8)(a >> 24); rec[4] = (u8)a; rec[5] = (u8)(a >> 8); rec[6] = (u8)(a >> 16);
    l1t_wb(rec, 8);
}
static inline int l1t_mine(u32 a) { return a >= (u32)l1t_lbuf && a < (u32)l1t_lbuf + sizeof l1t_lbuf; }
static inline u32 l1t_base(u32 a) { return 0x10000000u | (a >> 24) << 16; }

/* ---------------------------------------------------------------- one mesh */
static l1t_fmt l1t_f;
static float l1t_m[4][3];                    /* raw vertex units -> camera */
static u32 l1t_bn;                           /* vertices of the current batch */
static int l1t_full;

static void l1t_emit(const u8 *v0, const u8 *v1, const u8 *v2, const float *c0, const float *c1, const float *c2)
{
    l1t_cv tri[3];
    const l1t_cv *p;
    const u8 *v[3];
    const float *c[3];
    int n, i, j;
    u32 need;
    u8 *o;
    v[0] = v0; v[1] = v1; v[2] = v2; c[0] = c0; c[1] = c1; c[2] = c2;
    for (i = 0; i < 3; i++) {
        for (j = 0; j < 3; j++) tri[i].c[j] = c[i][j];
        l1t_dec(v[i], &l1t_f, tri[i].a);
    }
    n = l1t_clip(tri, &p);
    if (!n) return;
    need = (u32)(n - 2) * 3;
    if (l1t_vcur + need * l1t_f.size > L1T_VBYTES || l1t_bn + need > 0xfffc) { l1t_full = 1; l1trim_stat[10]++; return; }
    o = l1t_vbuf[l1t_par] + l1t_vcur;
    for (i = 1; i < n - 1; i++) {
        l1t_enc(o, &l1t_f, p[0].a); o += l1t_f.size;
        l1t_enc(o, &l1t_f, p[i].a); o += l1t_f.size;
        l1t_enc(o, &l1t_f, p[i + 1].a); o += l1t_f.size;
    }
    l1t_vcur += need * l1t_f.size; l1t_bn += need;
    l1trim_stat[4]++; l1trim_stat[5] += need;
}

/* one PRIM: type 3 triangles, 4 strip, 5 fan. Returns 0 when the frame budget ran out. */
static int l1t_prim(const u8 *va, u32 type, u32 cnt)
{
    float c[3][3], a[3];
    u32 oc[3], i, s, x, y, z;
    const u8 *vp[3];
    for (i = 0; i < cnt; i++, va += l1t_f.size) {
        if (!l1t_bud) { l1trim_stat[9]++; return 0; }
        l1t_bud--; l1trim_stat[3]++;
        s = type == 5 ? (i ? 1 + ((i - 1) & 1) : 0) : i % 3;
        l1t_pos(va, &l1t_f, a);
        c[s][0] = a[0] * l1t_m[0][0] + a[1] * l1t_m[1][0] + a[2] * l1t_m[2][0] + l1t_m[3][0];
        c[s][1] = a[0] * l1t_m[0][1] + a[1] * l1t_m[1][1] + a[2] * l1t_m[2][1] + l1t_m[3][1];
        c[s][2] = a[0] * l1t_m[0][2] + a[1] * l1t_m[1][2] + a[2] * l1t_m[2][2] + l1t_m[3][2];
        oc[s] = l1t_code(c[s]); vp[s] = va;
        if (type == 3) { if (i % 3 != 2) continue; x = 0; y = 1; z = 2; }
        else if (i < 2) continue;
        else if (type == 4) { x = (i - 2) % 3; y = (i - 1) % 3; z = s; if (i & 1) { u32 t = x; x = y; y = t; } }
        else { x = 0; y = 1 + (i & 1); z = s; }       /* fan: (0, i-1, i) */
        if (!((oc[x] | oc[y] | oc[z]) & 1) || (oc[x] & oc[y] & oc[z] & 0x3e)) continue;
        if ((c[x][0] == c[y][0] && c[x][1] == c[y][1] && c[x][2] == c[y][2])
            || (c[y][0] == c[z][0] && c[y][1] == c[z][1] && c[y][2] == c[z][2])
            || (c[x][0] == c[z][0] && c[x][1] == c[z][1] && c[x][2] == c[z][2])) continue;   /* strip stitches, dummy */
        if (!l1t_full) l1t_emit(vp[x], vp[y], vp[z], c[x], c[y], c[z]);
    }
    return 1;
}

/* mesh = runtime mesh origin (0x82 record target after the load handler 0x34914): word 0 = NOP | header length,
 * then TEXSCALE x2, TEXOFFSET x2, VTYPE, [BASE, VADDR, PRIM]..., other state, RET. mv = object -> camera (object units).
 * Returns 0 when the budget ran out (stop scanning). */
static int l1t_mesh(const u32 *mesh, float mv[4][3], u8 *rec)
{
    u32 st[L1T_MAXST], stp[L1T_MAXST], nst = 0, nprim = 0, nvt = 0, vt = 0, n, i, k, base = 0, va = 0, v0, hl, need;
    const u32 *w;
    int ok = 1, end = 0, more = 1;
    float ps;
    u32 *L;
    l1trim_stat[2]++;
    for (w = mesh + 1, n = 0; n < L1T_MAXCMD; n++, w++) {
        u32 x = *w, c = x >> 24;
        if (c == 0x0b || c == 0x0c) { end = 1; break; }
        if (c == 0x00 || c == 0x10 || c == 0x01) continue;
        if (c == 0x04) { u32 t = (x >> 16) & 7; nprim++; if (t < 3 || t > 5) ok = 0; continue; }
        if (c == 0x12) { vt = x & 0xffffffu; nvt++; }
        else if (c == 0x02 || (c >= 0x05 && c <= 0x0a) || (c >= 0x0d && c <= 0x0f)) { ok = 0; break; }  /* IADDR, patches, jumps, signals */
        if (nst >= L1T_MAXST) { ok = 0; break; }
        st[nst] = x; stp[nst] = nprim; nst++;
    }
    if (!end || !ok || nvt != 1 || !nprim || !l1t_layout(vt, &l1t_f)) { l1trim_stat[12]++; return 1; }
    ps = l1t_f.pf == 2 ? 1.0f / 32768.0f : l1t_f.pf == 1 ? 1.0f / 128.0f : 1.0f;
    for (i = 0; i < 3; i++) {
        l1t_m[0][i] = mv[0][i] * ps; l1t_m[1][i] = mv[1][i] * ps; l1t_m[2][i] = mv[2][i] * ps; l1t_m[3][i] = mv[3][i];
    }
    l1t_vcur = (l1t_vcur + 15) & ~15u; v0 = l1t_vcur; l1t_bn = 0;
    if (v0 >= L1T_VBYTES) { l1trim_stat[10]++; return 1; }
    for (w = mesh + 1; more; w++) {
        u32 x = *w, c = x >> 24;
        if (c == 0x0b || c == 0x0c) break;
        if (c == 0x10) base = (x & 0x00ff0000u) << 8;
        else if (c == 0x01) va = base | (x & 0xffffffu);
        else if (c == 0x04) {
            u32 cnt = x & 0xffffu;
            if (!va || (va & (l1t_f.al - 1u)) || !L1T_PTR_OK(va & ~3u)) { l1t_vcur = v0; l1trim_stat[12]++; return 1; }
            more = l1t_prim((const u8 *)va, (x >> 16) & 7, cnt);
            va += cnt * l1t_f.size;
        }
    }
    if (!l1t_bn) { l1t_vcur = v0; return more; }
    /* the list */
    need = L1T_HDR / 4 + 1 + nst + 3 + 2;
    if (l1t_npend >= L1T_MAXBATCH || l1t_lcur + need > L1T_LWORDS) { l1t_vcur = v0; l1trim_stat[11]++; return more; }
    hl = mesh[0] & 0xffffffu;
    if (hl > L1T_HDR) hl = L1T_HDR;
    hl &= ~3u;
    L = l1t_lbuf[l1t_par] + l1t_lcur + L1T_HDR / 4;
    for (i = 0; i < L1T_HDR / 4; i++) L[-(s32)(L1T_HDR / 4) + (s32)i] = 0;
    if (mesh[0] & 0xffffffu) {                         /* the real header starts at mesh - (mesh[0] & 0xffffff) */
        const u32 *h = (const u32 *)((const u8 *)mesh - (mesh[0] & 0xffffffu));
        for (i = 0; i < hl / 4; i++) L[-(s32)(hl / 4) + (s32)i] = h[i];
    }
    k = 0;
    L[k++] = hl;                                        /* NOP | header length */
    for (i = 0; i < nst; i++) if (stp[i] < nprim) L[k++] = st[i];
    L[k++] = l1t_base((u32)(l1t_vbuf[l1t_par] + v0));
    L[k++] = 0x01000000u | ((u32)(l1t_vbuf[l1t_par] + v0) & 0xffffffu);
    L[k++] = 0x04030000u | l1t_bn;
    for (i = 0; i < nst; i++) if (stp[i] >= nprim) L[k++] = st[i];
    L[k++] = l1t_base((u32)mesh);
    L[k++] = 0x08000000u | ((u32)mesh & 0xffffffu);
    l1t_lcur += L1T_HDR / 4 + k;
    l1t_wb(l1t_vbuf[l1t_par] + v0, l1t_bn * l1t_f.size);
    l1t_wb(L - L1T_HDR / 4, L1T_HDR + 4 * k);
    l1t_pend[l1t_npend].rec = rec; l1t_pend[l1t_npend].list = (u32)L; l1t_pend[l1t_npend].orig = (u32)mesh;
    l1t_npend++;
    l1trim_stat[6]++;
    return more;
}

/* ---------------------------------------------------------------- one scene */
static int l1t_area_ok(void)
{
    u8 *a = GAME_cur_area;
    s32 id;
    if (l1trim_on & 2) return 1;
    if (!a) return 0;
    id = *(volatile s32 *)(a + 0x11c) - L1T_FIRST_AREA;
    return id >= 0 && id < L1T_NUM_AREAS;
}

static void l1t_scene(u8 *sc)
{
    u8 *master, *itab, *t48, *st, **mats;
    const float *bnds, *V;
    u32 nrec, ninst, nmat, i, j, k, nc = 0;
    float cam[3], p0, p5, p10, p14, r2, mv[4][3];
    struct { float d; u32 i; } cand[L1T_MAXCAND];
    if (!(l1trim_on & 1) || !l1t_area_ok() || !L1T_PTR_OK(sc)) return;
    for (i = 0; i < l1t_nseen; i++) if (l1t_seen[i] == sc) return;
    if (l1t_nseen < 4) l1t_seen[l1t_nseen++] = sc;
    if (!(*(u32 *)(sc + 0x74) & 4)) return;               /* 0x140c0 sets it when it renders the static instances */
    nrec = *(u32 *)(sc + 4); master = *(u8 **)(sc + 8); ninst = *(u32 *)(sc + 0x10); itab = *(u8 **)(sc + 0x14);
    bnds = *(const float **)(sc + 0x44); t48 = *(u8 **)(sc + 0x48); nmat = *(u32 *)(sc + 0x4c);
    mats = *(u8 ***)(sc + 0x50); st = *(u8 **)(sc + 0x80);
    if (!ninst || !nrec || !L1T_PTR_OK(master) || !L1T_PTR_OK(itab) || !L1T_PTR_OK(bnds) || !t48 || !L1T_PTR_OK(mats)
        || !L1T_PTR_OK(st) || *(u32 *)(sc + 0x3c) != ninst) { l1trim_stat[13]++; return; }
    V = (const float *)(st + 0x110);
    p0 = *(float *)(st + 0x150); p5 = *(float *)(st + 0x154); p10 = *(float *)(st + 0x158); p14 = *(float *)(st + 0x160);
    if (!(p0 > 0.01f) || !(p5 > 0.01f) || *(float *)(st + 0x15c) != 1.0f || !(p10 + 1.0f > 0.5f) || !(p14 < 0.0f)) {
        l1trim_stat[13]++; return;
    }
    l1t_setproj(p0, p5, -p14 / (p10 + 1.0f));
    for (j = 0; j < 3; j++) cam[j] = -(V[12] * V[j * 4] + V[13] * V[j * 4 + 1] + V[14] * V[j * 4 + 2]);
    r2 = l1trim_radius; r2 *= r2;
    l1trim_stat[0]++;
    /* nearest static instances */
    for (i = 0; i < ninst; i++) {
        const float *b = bnds + 8 * i;
        float d = 0.0f, e;
        if (!(t48[i] & 1)) continue;
        for (j = 0; j < 3; j++) {
            e = cam[j] - b[j]; if (e < 0.0f) e = -e;
            e -= b[4 + j]; if (e > 0.0f) d += e * e;
        }
        if (!(d <= r2)) continue;
        if (nc == L1T_MAXCAND && !(d < cand[nc - 1].d)) continue;
        k = nc < L1T_MAXCAND ? nc++ : nc - 1;
        for (; k && cand[k - 1].d > d; k--) cand[k] = cand[k - 1];
        cand[k].d = d; cand[k].i = i;
    }
    for (i = 0; i < nc; i++) {
        u8 *e = itab + 12 * cand[i].i, *rec, *pb;
        u32 np = *(u32 *)e, *ma = *(u32 **)(e + 4), *ra = *(u32 **)(e + 8), r;
        const float *W;
        if (!np || !L1T_PTR_OK(ma) || !L1T_PTR_OK(ra)) continue;
        r = ra[0];
        if (!r || r >= nrec) continue;
        rec = master + 8 * r;
        if (rec[-8] != 0x83) continue;
        pb = (u8 *)l1t_tgt(rec - 8);
        if (!L1T_PTR_OK(pb) || !(pb[0] & 1) || (pb[1] & 2)) continue;      /* not visible this frame (0x3404c) */
        W = (const float *)(pb + ((pb[1] & 5) ? 0x100 : 0x80));           /* as 0x33104 */
        for (j = 0; j < 4; j++) for (k = 0; k < 3; k++)
            mv[j][k] = W[j * 4] * V[k] + W[j * 4 + 1] * V[4 + k] + W[j * 4 + 2] * V[8 + k] + (j == 3 ? V[12 + k] : 0.0f);
        l1trim_stat[1]++;
        for (j = 0; j < np; j++) {
            u8 *m;
            u32 mesh;
            if (ma[j] >= nmat) continue;
            m = mats[ma[j]];
            if (!L1T_PTR_OK(m) || (*(u32 *)(m + 0x270) & 0xf) || m[0x2c9]) continue;   /* blended / env mapped */
            r = ra[j];
            if (!r || r >= nrec) continue;
            rec = master + 8 * r;
            if (rec[0] != 0x82 || rec[-8] != 0x83 || (u8 *)l1t_tgt(rec - 8) != pb) continue;
            mesh = l1t_tgt(rec);
            if (l1t_mine(mesh)) {                          /* retargeted last frame: the mesh behind our list */
                for (k = 0; k < l1t_nlive; k++) if (l1t_live[k].rec == rec) break;
                if (k == l1t_nlive) continue;
                mesh = l1t_live[k].orig;
            }
            for (k = 0; k < l1t_npend; k++) if (l1t_pend[k].rec == rec) break;
            if (k < l1t_npend || !L1T_PTR_OK(mesh)) continue;
            if (!l1t_mesh((const u32 *)mesh, mv, rec)) return;
        }
    }
}

/* ---------------------------------------------------------------- hooks */
static u8 *l1t_sc;

/* wrap jal 0x140c0 at 0x307c8 (0x307b4: a0 = *(world + 0x1b8) = the DISP scene) */
void l1trim_scene_pre(u32 *regs) { l1t_sc = (u8 *)regs[4]; }

void l1trim_scene_post(u32 *regs)
{
    u8 *sc = l1t_sc;
    (void)regs;
    l1t_sc = 0;
    if (sc) l1t_scene(sc);
}

/* wrap jal 0x1359c (DLIST_FIXUP) at 0x2f424, POST: the GE has finished the previous frame ("WAIT DRAW", 0x209d24)
 * and this frame's lists are not started yet */
void l1trim_fixup_post(u32 *regs)
{
    u32 i;
    (void)regs;
    for (i = 0; i < l1t_nlive; i++) {                    /* last frame's records back to their meshes */
        u8 *rec = l1t_live[i].rec;
        if (rec[0] == 0x82 && l1t_tgt(rec) == l1t_live[i].list) { l1t_settgt(rec, l1t_live[i].orig); l1trim_stat[8]++; }
        else l1trim_stat[14]++;
    }
    l1t_nlive = 0;
    for (i = 0; i < l1t_npend; i++) {
        u8 *rec = l1t_pend[i].rec;
        if (rec[0] == 0x82 && l1t_tgt(rec) == l1t_pend[i].orig) {
            l1t_settgt(rec, l1t_pend[i].list);
            l1t_live[l1t_nlive++] = l1t_pend[i];
            l1trim_stat[7]++;
        } else l1trim_stat[14]++;
    }
    l1t_npend = 0; l1t_nseen = 0;
    l1t_par ^= 1; l1t_vcur = 0; l1t_lcur = 0; l1t_full = 0;
    l1t_bud = l1trim_budget;
    l1trim_stat[15]++;
}

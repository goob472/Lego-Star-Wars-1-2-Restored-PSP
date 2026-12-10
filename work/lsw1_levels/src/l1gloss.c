/* l1gloss.c - LSW1 gloss pass texgen (PS2 0x1c5 0x81 materials reached through a 0x168 link), ported to the PSP GE.
 * MATFIX 2026-12-08. BUILT AND LINKED: build_lsw1.sh compiles every .c file in src and applies every hooks file there;
 * work/inject/out_lsw1/blob_symbols.txt lists l1gloss_pre / l1gloss_post / l1gloss_dirs / l1gloss_atan_tab, and the
 * five jal sites of hooks_gloss.txt (0x331ec, 0x337a0, 0x337c4, 0x338ec, 0x3390c) are redirected in out_lsw1/BOOT.BIN.
 * The hooks run in every area; l1gloss_post rewrites TGEN only when the current area id is in l1gloss_dirs.h.
 * VERIFIED IN GAME 2026-12-10 (check_gloss.py): CPU stopped at the return of l1gloss_post, 8 draws in each of the 30 LSW1
 * areas whose start view has gloss: the 13 TGEN words equal LSW1's formula recomputed in double precision (error < 0.002).
 *
 * What the PS2 computes (all from SLUS_210.83, decompile work/dump_lsw1, VU listings by the material audit):
 *  - The gloss material runs VU program 0x3161c0 (light mode 1, FUN_00143870), entry 788 (MSCAL 768):
 *      colour = VU19 for every vertex (converter: overlay mesh copy, gen_disp matfix_overlay_copies)
 *      ST     = n.x*vf24 + n.y*vf25 + n.z*vf26 + vf27, STQ divided by the perspective Q (n = vertex normal: q0.w,
 *               q1.zw ITOF12)
 *  - vf24..vf26 = rows of (R^ x M), vf27 = M row 3: resident VU1 code entry 0 (MTXLOAD, ELF 0x30e1dc, VU flag
 *    bit 2 path, instructions 74-100): R^ = the object matrix rows 0-2, each normalised (ERLENG/RSQRT), M = the
 *    4 qwords the light-mode-1 packet uploads to VU 12-15 (FUN_00162f30 case 0x3e -> template 0x4565d0).
 *  - M is rebuilt by FUN_00163cc8 every camera update (FUN_00119a08 -> FUN_00163cc8(0,0)) from the camera matrix
 *    C (0x410b80, = PSP 0x2dbda0: the camera struct copied by FUN_00021000) and the level direction d
 *    (FUN_002356e0, table l1gloss_dirs.h):
 *        o = C3 * d (o_i = sum_j d_j C[i][j]);  h = 0.5*o + 0.5*(0,0,-1);  H = h * C3 (H_c = sum_r h_r C[r][c]);
 *        H = H/|H|;  r = sqrt(Hx^2 + Hz^2)
 *        M = I;  M = rotX(M, atan(int(-Hy*4096), int(r*4096)));  M = rotY(M, atan(int(Hx*4096), int(-r*4096)))
 *        row2 = -row2 (w 0), row0.w = row1.w = 0, row3 = (0.5, 0.5, 0, 1)
 *    atan = FUN_0010ccd0 (table DAT_0033ba30, l1gloss_atan.h), rotX/rotY = FUN_0010c550/FUN_0010c6d8 with the
 *    sine table DAT_003ed1c8[i] = (float)sin((double)((float)i * 0.0001917476f)) (FUN_0010d770).
 * The PSP GE equivalent: TMAP 0xc0000201 (texture matrix, normalised-normal source; set by FUN_00037430 for 0x2c9
 * 0x81) with TGEN = [(R^ M) rows 0-2 | q 0 ; 0.5 0.5 1]. LSW2 fills TGEN for 0x81 from its constant table 0x241040
 * times the model-view rotation (FUN_0003fad0 / 0003fcb0 / 0003fd8c / 0003ff9c, words 0xd..0x19 of the instance
 * buffer); these wraps rewrite those 13 words with the LSW1 matrix in LSW1 areas.
 * Differences left: the PS2 EE FPU truncates every result and the sine here is a float polynomial (<= 1-2 ulp of the
 * table); far below the 8-bit texel step. LSW2 character models with 0x81 gloss in LSW1 areas also get the LSW1
 * matrix (as every 0x81 material did on the PS2): all five hook sites, scene and character, share one handler pair. */
#include "lsw1_area.h"
#include "l1gloss_dirs.h"
#include "l1gloss_atan.h"
static inline float g_sqrt(float x) { float r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x)); return r; }   /* sums of squares: x >= 0 */

extern volatile float GAMEL1G_camera[16];   /* 0x2dbda0 camera matrix (PS2 0x410b80) */

static u32 l1g_out, l1g_mtx;              /* stashed by the PRE handler: a0 = GE buffer, a2 = instance matrix */
static float l1g_cam[12], l1g_dir[3];     /* inputs of the cached M */
static float l1g_M[4][4];
static int l1g_valid;

static u32 l1g_f24(float f) { union { float f; u32 u; } v; v.f = f; return v.u >> 8; }

/* FUN_0010ccd0: angle (0x10000 per turn) of the vector (x = p2, y = p1) */
static s32 l1g_atan(s32 p1, s32 p2)
{
    const unsigned short *T = l1gloss_atan_tab;
    u32 r;
    if (p1 == 0) return p2 >= 0 ? 0 : 0x8000;
    if (p2 == 0) return p1 >= 0 ? 0x4000 : 0xc000;
    if (p1 >= 0) {
        if (p2 < 0) {
            u32 t = (u32)-p2;
            if (t < (u32)p1) r = 0x4000 - T[(p2 * -0x200) / p1];
            else r = T[(p1 << 9) / (s32)t];
            return (s32)(0x8000 - (r & 0xffff));
        }
        if ((u32)p2 < (u32)p1) r = 0x4000 - T[(p2 << 9) / p1];
        else r = T[(p1 << 9) / p2];
        return (s32)(r & 0xffff);
    }
    {
        u32 t2 = (u32)-p1;
        if (p2 < 0) {
            u32 u1 = (u32)-p2;
            if (u1 < t2) r = 0x4000 - T[(p2 * -0x200) / (s32)t2];
            else r = T[(p1 * -0x200) / (s32)u1];
            return (s32)((r & 0xffff) + 0x8000);
        }
        if ((u32)p2 < t2) r = 0x4000 - T[(p2 << 9) / (s32)t2];
        else r = T[(p1 * -0x200) / p2];
        return -(s32)(r & 0xffff);
    }
}

/* DAT_003ed1c8[i]: sin of (float)i * 0.0001917476f, i in 0..32767 (float polynomial, Cody-Waite reduction) */
static float l1g_sintab(int i)
{
    float x = (float)i * 0.0001917476f;
    int k = (int)(x * 0.636619772f + 0.5f);
    float r = (x - (float)k * 1.57079637f) - (float)k * -4.37113883e-8f, r2 = r * r, s, c;
    s = r * (1.0f + r2 * (-1.0f / 6 + r2 * (1.0f / 120 + r2 * (-1.0f / 5040 + r2 * (1.0f / 362880)))));
    c = 1.0f + r2 * (-0.5f + r2 * (1.0f / 24 + r2 * (-1.0f / 720 + r2 * (1.0f / 40320 + r2 * (-1.0f / 3628800)))));
    switch (k & 3) { case 0: return s; case 1: return c; case 2: return -s; default: return -c; }
}

static void l1g_rot(float M[4][4], s32 a, int ax0, int ax1, int sgn)
{
    /* FUN_0010c550 (rotX: ax0 1, ax1 2, sgn -1) / FUN_0010c6d8 (rotY: ax0 0, ax1 2, sgn +1) */
    float c = l1g_sintab(((a + 0x4000) >> 1) & 0x7fff), s = l1g_sintab((a >> 1) & 0x7fff);
    int r;
    for (r = 0; r < 4; r++) {
        float p = M[r][ax0], q = M[r][ax1];
        if (sgn < 0) { M[r][ax0] = p * c - q * s; M[r][ax1] = p * s + q * c; }
        else { M[r][ax0] = p * c + q * s; M[r][ax1] = q * c - p * s; }
    }
}

static void l1g_build(const float *d)
{
    const volatile float *C = GAMEL1G_camera;
    float o[3], h[3], H[3], len, r;
    int i;
    for (i = 0; i < 3; i++) o[i] = d[0] * C[i * 4] + d[1] * C[i * 4 + 1] + d[2] * C[i * 4 + 2];       /* FUN_0010a028 */
    h[0] = o[0] * 0.5f; h[1] = o[1] * 0.5f; h[2] = o[2] * 0.5f + -1.0f * 0.5f;                        /* FUN_0010a868 */
    for (i = 0; i < 3; i++) H[i] = h[0] * C[i] + h[1] * C[4 + i] + h[2] * C[8 + i];                  /* FUN_00109ef8 */
    len = g_sqrt(H[0] * H[0] + H[1] * H[1] + H[2] * H[2]);                                   /* FUN_0010a4d8 */
    if (len > 0.0f) { float k = 1.0f / len; H[0] *= k; H[1] *= k; H[2] *= k; }
    else H[0] = H[1] = H[2] = 0.0f;
    for (i = 0; i < 16; i++) l1g_M[i >> 2][i & 3] = (i >> 2) == (i & 3) ? 1.0f : 0.0f;
    r = g_sqrt(H[0] * H[0] + H[2] * H[2]);
    l1g_rot(l1g_M, l1g_atan((s32)(-H[1] * 4096.0f), (s32)(r * 4096.0f)), 1, 2, -1);
    l1g_rot(l1g_M, l1g_atan((s32)(H[0] * 4096.0f), (s32)(-r * 4096.0f)), 0, 2, +1);
    l1g_M[0][3] = l1g_M[1][3] = 0.0f;
    l1g_M[2][0] = -l1g_M[2][0]; l1g_M[2][1] = -l1g_M[2][1]; l1g_M[2][2] = -l1g_M[2][2]; l1g_M[2][3] = 0.0f;
    l1g_M[3][0] = 0.5f; l1g_M[3][1] = 0.5f; l1g_M[3][2] = 0.0f; l1g_M[3][3] = 1.0f;
}

static const float *l1g_area_dir(void)
{
    u8 *area = GAME_cur_area;
    s32 id;
    if (!area) return 0;
    id = *(volatile s32 *)(area + 0x11c) - L1GLOSS_FIRST_AREA;
    if (id < 0 || id >= L1GLOSS_NUM_AREAS) return 0;
    return l1gloss_dirs[id];
}

void l1gloss_pre(u32 *regs) { l1g_out = regs[4]; l1g_mtx = regs[6]; }

void l1gloss_post(u32 *regs)
{
    const float *d = l1g_area_dir();
    const float *W = (const float *)l1g_mtx;
    u32 *out = (u32 *)l1g_out;
    float R[3][3], A[3][2];
    int i, j, k, same = l1g_valid;
    (void)regs;
    if (!d || !out || !W) return;
    for (i = 0; i < 12; i++) if (l1g_cam[i] != GAMEL1G_camera[i]) { same = 0; l1g_cam[i] = GAMEL1G_camera[i]; }
    for (i = 0; i < 3; i++) if (l1g_dir[i] != d[i]) { same = 0; l1g_dir[i] = d[i]; }
    if (!same) { l1g_build(d); l1g_valid = 1; }
    for (i = 0; i < 3; i++) {                     /* R^: instance rows normalised (resident VU code, ERLENG/RSQRT) */
        float x = W[i * 4], y = W[i * 4 + 1], z = W[i * 4 + 2], l = g_sqrt(x * x + y * y + z * z);
        float q = l > 0.0f ? 1.0f / l : 0.0f;
        R[i][0] = x * q; R[i][1] = y * q; R[i][2] = z * q;
    }
    for (i = 0; i < 3; i++)
        for (j = 0; j < 2; j++) {
            float s = 0.0f;
            for (k = 0; k < 3; k++) s += R[i][k] * l1g_M[k][j];
            A[i][j] = s;
        }
    out[0xd] = 0x40000000;
    for (i = 0; i < 3; i++) {
        out[0xe + i * 3] = 0x41000000 | l1g_f24(A[i][0]);
        out[0xf + i * 3] = 0x41000000 | l1g_f24(A[i][1]);
        out[0x10 + i * 3] = 0x41000000;            /* q column 0 */
    }
    out[0x17] = 0x41000000 | l1g_f24(l1g_M[3][0]);
    out[0x18] = 0x41000000 | l1g_f24(l1g_M[3][1]);
    out[0x19] = 0x41000000 | l1g_f24(1.0f);
}

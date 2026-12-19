/* lsw1_blur.c - the Podrace's speed blur (LSW1 0x2242e0 / 0x133870, called from the frame's draw function while the level is index 3).
 *
 * LSW1: the picture so far is made smaller, eight copies of it are zoomed out from a point on the horizon (each 12 s / 6 s pixels more than
 * the last, s = the players' mean speed factor / 2) and averaged, and the result is laid over the picture with up to 40/128, by how far
 * the camera moved this frame. The HUD is drawn afterwards and stays sharp.
 * PSP: the engine can already copy the screen in the middle of the frame: 0x2f384 draws numbered sections and runs 0x426cc after section
 * 0x25ad38, into the 512x272x16 block it keeps free at the end of the video memory (0x1bc000). Here the 3D picture gets a section of its own
 * (0x1ddcc closes one) and 0x426cc is replaced for it: 240x136 copy at (0, 0) and the average at (240, 0), both 32 bit, in that same block.
 * All of it is done by the GE; the CPU writes 174 vertices a frame, only in the Podrace. */
#include "bh.h"
#include "lsw1_area.h"

extern volatile s32 GAMEB_copy_after;                       /* 0x25ad38 copy the screen after this section (-1 none) */
extern volatile s32 GAMEB_section;                          /* 0x25ab08 number of sections so far */
extern void GAMEB_section_end(void);                        /* 0x1ddcc */
extern volatile s32 GAMEB_clear;                            /* 0x25d958 what the section clears before it is drawn; stays set */
extern u8 *volatile GAMEB_gu;                               /* 0x2ca0e8: sceGu context, +8 = list pointer */
extern void GAMEB_gu_target(int fmt, u32 at, int stride);   /* 0x2099dc sceGuDrawBufferList */
extern void GAMEB_gu_scissor(int x, int y, int w, int h);   /* 0x20a3f4 */
extern volatile u32 GAMEB_fb;                               /* 0x25da70 offset of the buffer being drawn */
extern volatile s32 GAMEB_bits;                             /* 0x25da58 16 or 32 */
extern volatile s32 GAMEB_w, GAMEB_h;                       /* 0x25da60 / 0x25da64 */
extern volatile float GAMEL1G_camera[];                     /* 0x2dbda0: right / up / forward / position, [16] fov */
extern u8 *volatile GAMEL1_players[];
extern float GAMEL1V_sin16(u32 a);
extern float lsw1_pod_race_scale(void);

enum { VRAM = 0x04000000, SPARE = 0x1bc000, SMALL_W = 240, SMALL_H = 136, AVG_X = 240, PASSES = 8, NV = 2 * (8 + 8 * PASSES + 15) };
typedef struct { float u, v; s16 x, y, z, pad; } vtx;
static vtx bl_buf[2][NV] __attribute__((aligned(64)));
static u8 bl_flip;
static s32 bl_sec = -1;
static float bl_speed, bl_cx = 320.0f, bl_cy = 160.0f, bl_a, bl_right[3], bl_pos[3];
static s32 bl_seen;                                         /* the last frame's camera is known */
float lsw1_blur_alpha(void) { return bl_a; }
int lsw1_distort_draw(u32 *regs);

/* the values of this frame: s, the centre of the zoom in LSW1's 640x448 picture, how strong */
static __attribute__((noinline)) float blur_slope(void)     /* screen height (of 448) of a point 200 ahead at the first player's height */
{
    const volatile float *c = GAMEL1G_camera; const u8 *p = GAMEL1_players[0]; float g = p ? *(const volatile float *)(p + 0x70) : c[13];
    float x = c[8] * 200.0f, z = c[10] * 200.0f, y = g - c[13], d = x * c[8] + y * c[9] + z * c[10], u = x * c[4] + y * c[5] + z * c[6];
    return d > 1.0f ? -224.0f * u / d : 0.0f;
}
static __attribute__((noinline)) float blur_tan(void)       /* tan(fov / 2) */
{
    volatile float s; u32 a = (u32)(GAMEL1G_camera[16] * 5215.1892f);
    s = GAMEL1V_sin16(a & 0xffff); return s / GAMEL1V_sin16((a + 0x4000) & 0xffff);
}
static __attribute__((noinline)) void blur_values(float scale, float slope, float tan)
{
    const volatile float *c = GAMEL1G_camera; float dt = GAME_dt, n = dt * 60.0f, step = n * 0.125f, s = scale * 0.5f, turn = 0, go = 0, t; int i;
    if (!(dt > 0.0f)) return;
    if (step > 1.0f) step = 1.0f;
    t = 2.0f * dt;                                          /* s follows at 2 per second */
    if (s < bl_speed) { bl_speed -= t; if (bl_speed < s) bl_speed = s; } else { bl_speed += t; if (bl_speed > s) bl_speed = s; }
    if (bl_seen) for (i = 0; i < 3; i++) { turn += c[8 + i] * bl_right[i]; go += c[8 + i] * (c[12 + i] - bl_pos[i]); }
    for (i = 0; i < 3; i++) { bl_right[i] = c[i]; bl_pos[i] = c[12 + i]; }
    bl_seen = 1;
    turn /= n; go /= n; if (go < 0.0f) go = -go;            /* LSW1's numbers are per frame of 1/60 s */
    if (go > 5.0f) go = 0.0f;                               /* a cut of the camera */
    bl_cx += (320.0f + turn * 6000.0f - bl_cx) * step;
    bl_cy = (tan > 0.0f ? slope / tan : 0.0f) + 240.0f + c[9] * 64.0f - go * 30.0f;
    if (bl_cx < 0.0f) bl_cx = 0.0f; else if (bl_cx > 640.0f) bl_cx = 640.0f;
    if (bl_cy < 0.0f) bl_cy = 0.0f; else if (bl_cy > 448.0f) bl_cy = 448.0f;
    bl_a += (go * 120.0f - bl_a) * step; if (bl_a > 40.0f) bl_a = 40.0f;
}

/* post of jal 0x128c7c in the frame's draw function 0xf4c3c: the characters, the level and the effects are in the list. LSW1 calls its 0x2242e0
 * at that stage too, before pickups, trails and the HUD */
void lsw1_blur_frame(u32 *regs)
{
    volatile float scale, slope, tan;
    (void)regs;
    bl_sec = -1;
    if (!GAME_cur_area || *(volatile s32 *)(GAME_cur_area + 0x120) != 35) { bl_seen = 0; bl_a = 0.0f; bl_speed = 0.0f; return; }
    scale = lsw1_pod_race_scale(); slope = blur_slope(); tan = blur_tan(); blur_values(scale, slope, tan);
    if (bl_a < 0.5f || GAMEB_copy_after != -1 || GAMEB_section > 12) return;
    bl_sec = GAMEB_section; GAMEB_copy_after = bl_sec; GAMEB_section_end(); GAMEB_clear = 0;
}

static vtx *quad(vtx *v, int x0, int y0, int x1, int y1, float u0, float v0, float u1, float v1)
{
    v[0].u = u0; v[0].v = v0; v[0].x = (s16)x0; v[0].y = (s16)y0; v[0].z = 0;
    v[1].u = u1; v[1].v = v1; v[1].x = (s16)x1; v[1].y = (s16)y1; v[1].z = 0;
    return v + 2;
}
static __attribute__((noinline)) void blur_vertices(vtx *v)
{
    float cx = bl_cx * (SMALL_W / 640.0f), cy = bl_cy * (SMALL_H / 448.0f); int i, k;
    for (i = 0; i < 8; i++) v = quad(v, i * 30, 0, i * 30 + 30, SMALL_H, i * 60.0f, 0.0f, i * 60.0f + 60.0f, 272.0f);
    for (k = 1; k <= PASSES; k++) {
        float zx = 1.0f - k * 12.0f * bl_speed / 320.0f, zy = 1.0f - k * 6.0f * bl_speed / 224.0f;
        for (i = 0; i < 8; i++)
            v = quad(v, AVG_X + i * 30, 0, AVG_X + i * 30 + 30, SMALL_H, (i * 30.0f - cx) * zx + cx, cy - cy * zy, (i * 30.0f + 30.0f - cx) * zx + cx,
                     (SMALL_H - cy) * zy + cy);
    }
    for (i = 0; i < 15; i++)                                /* half a point in from the left: that is the other picture's last column */
        v = quad(v, i * 32, 0, i * 32 + 32, 272, AVG_X + 0.5f + i * 15.9f, 0.0f, AVG_X + 0.5f + (i + 1) * 15.9f, SMALL_H);
}
#define G(w) (*l++ = (u32)(w))
static u32 *draw(u32 *l, u32 at, int n)
{
    G(0x12800103); G(0x10000000 | (at >> 8 & 0x0f0000)); G(0x01000000 | (at & 0xffffff)); G(0x04060000 | n); return l;
}
static u32 *texture(u32 *l, int fmt, u32 off, int hlog)
{
    u32 a = VRAM + off;
    G(0xcc000000); G(0xc2000000); G(0xc3000000 | fmt); G(0xa0000000 | (a & 0xffffff)); G(0xa8000000 | (a >> 8 & 0x0f0000) | 512);
    G(0xb8000000 | hlog << 8 | 9); G(0xcb000000); return l;
}
/* pre of jal 0x426cc in 0x2f384 (a1 = the free block); s3 = section, s2 = material set last */
void lsw1_blur_draw(u32 *regs)
{
    u8 *gu; u32 *l, at; vtx *v; int k, a, fmt = GAMEB_bits == 16 ? 1 : 3;
    if (bl_sec < 0 || (s32)regs[19] != bl_sec) { lsw1_distort_draw(regs); return; }   /* else LSW1's distortion particles' copy (lsw1_distort.c) */
    bl_sec = -1; regs[W_SKIP] = 1; regs[18] = 0;
    bl_flip ^= 1; v = (vtx *)((u32)bl_buf[bl_flip] | 0x40000000); at = (u32)bl_buf[bl_flip];
    blur_vertices(v);
    gu = GAMEB_gu;
    GAMEB_gu_target(3, VRAM + SPARE, 512); GAMEB_gu_scissor(0, 0, 2 * SMALL_W, SMALL_H);
    l = *(u32 *volatile *)(gu + 8);
    G(0x1e000001); G(0x21000000); G(0x22000000); G(0x23000000); G(0x1f000000); G(0xc6000101); G(0xc7000101); G(0xc9000103);
    l = texture(l, fmt, GAMEB_fb, 9);                       /* the picture, made smaller */
    l = draw(l, at, 16); at += 16 * sizeof(vtx);
    l = texture(l, 3, SPARE, 8);                            /* eight zooms of it, averaged */
    for (k = 1; k <= PASSES; k++) {
        if (k > 1) {
            a = 255 / k; G(0x21000001); G(0xdf0000aa); G(0xe0000000 | a * 0x10101); G(0xe1000000 | (255 - a) * 0x10101);
        }
        l = draw(l, at, 16); at += 16 * sizeof(vtx);
    }
    *(u32 *volatile *)(gu + 8) = l;
    GAMEB_gu_target(fmt, GAMEB_fb, 512); GAMEB_gu_scissor(0, 0, GAMEB_w, GAMEB_h);
    l = *(u32 *volatile *)(gu + 8);
    l = texture(l, 3, SPARE, 8);
    a = (int)(bl_a * 2.0f); G(0x21000001); G(0xdf0000aa); G(0xe0000000 | a * 0x10101); G(0xe1000000 | (255 - a) * 0x10101);
    l = draw(l, at, 30);
    G(0xc9000100); G(0x21000000); G(0xcb000000);
    *(u32 *volatile *)(gu + 8) = l;
}

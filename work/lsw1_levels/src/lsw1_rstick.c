/* lsw1_rstick.c - issue #174: the right stick moves the camera a little, as in LSW2 on the PS2.
 *
 * The camera's part is still in the PSP game: 0x106204 (PS2 0x259420) reads each player's right stick (pad +0x90 / +0x91; 0x80 =
 * middle), turns the camera by up to 15 degrees sideways and 10 up / down times the level's cam_look_rot_mul_x / _y, and eases it
 * there and back. Only the pad reader 0x43c74 always writes 0x80 / 0x80, as a PSP has no right stick.
 *
 * Where the stick is: bytes 10 / 11 of the pad data (SceCtrlData, after the left stick at 8 / 9; 128 = middle, up and left = 0).
 * - PS Vita: Adrenaline puts the Vita's right stick there in every sample, for an ordinary program too (the GTA patch of
 *   TheOfficialFloW's RemasteredControls has the game itself load these two bytes). So no plugin is needed.
 * - PPSSPP: the right stick of its control mapping, 128 when nothing is assigned. Assigned from the start since 2.0.
 * - PSP: the controller driver writes 0 to both. */
#include "bh.h"
#include "bh_abi.h"

volatile u8 l1rs_off;                                       /* test: 1 = as a plain PSP (the bytes read as 0) */
static u8 seen;                                             /* the machine has a right stick: the bytes have not always been 0 */
static s8 trail[2];                                         /* PS2 pad +0x56f / +0x570 */

/* PS2 0x180960 with the game's values (0x247148-0x247174): inside 42 of 128 the stick counts as in the middle. trail follows
 * minus the stick, fast outwards and slowly back: a stick let go swings past the middle, and what lies on that side is
 * shortened before it is compared. */
static s8 follow(int v, int m)
{
    float f = (float)m, step = (float)(-v - m) * 56.0f, n = f + step / 128.0f;
    if ((n < 0.0f ? -n : n) < (f < 0.0f ? -f : f)) n = f + step / 512.0f;
    if (n > 96.0f) n = 96.0f;
    if (n < -96.0f) n = -96.0f;
    return (s8)(int)n;
}
static __attribute__((noinline)) void dead_zone(int *v)
{
    int dot = v[0] * trail[0] + v[1] * trail[1], x = v[0], y = v[1];
    if (dot > 0) {
        float t = (float)dot / (96.0f * 96.0f);
        x = (int)((float)x - (float)trail[0] * t); y = (int)((float)y - (float)trail[1] * t);
    }
    if (x * x + y * y < 42 * 42) v[0] = v[1] = 0;
    trail[0] = follow(v[0], trail[0]); trail[1] = follow(v[1], trail[1]);
}
/* after jal 0x43c74 at 0x441c8: s1 = pad data as the system gives it (the newest first), s2 = the game's pad, s3 = which one */
void lsw1_rstick(u32 *regs)
{
    const u8 *d = (const u8 *)regs[17]; u8 *p = (u8 *)regs[18]; int v[2];
    if (regs[19]) return;
    if (l1rs_off) seen = 0;
    else if (d[10] | d[11]) seen = 1;
    if (!seen || (*(const u32 *)(d + 4) & 0x20000)) return;  /* none; HOLD: the reader puts the left stick in the middle too */
    v[0] = d[10] - 0x80; v[1] = 0x80 - d[11];
    dead_zone(v);
    p[0x90] = (u8)(0x80 + v[0]); p[0x91] = (u8)(0x80 - v[1]);
}

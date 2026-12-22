/* lsw1_arrive.c - when GoToLocator and GoToOrigin count as arrived in LSW1's levels and the Diner (#129).
 * GoToLocator, LSW1 (0x206988): squared distance to the locator < range^2, or < 0.05 (0.224 away) when the script gives no
 * goal range. PSP (0xd3a34-0xd3a8c): < (0.1 + range + the frame's step)^2, so only 0.1 without one. L1Maul_B's floor at MAUL6
 * is 0.105 above the locator and the distance is in 3D: Maul stood there and never went on to his jump.
 * Here a walk without a goal range that is within LSW1's distance counts as at the locator. With a range the PSP's test is
 * already the wider one, and is left alone.
 * GoToOrigin, LSW1 (0x205e88-0x205ea0): the distance on the ground plan (0x10a7f0) < range, whatever the height. PSP
 * (0xd1244-0xd12b0): in 3D unless the script says xz_rangecheck, which no LSW1 script does; so an origin more than about 0.3
 * above or below the floor was never reached. Here LSW1's test counts too. */
#include "bh.h"

#define W_S1 17
#define W_S2 18
#define W_S3 19
#define W_F0 34
extern u8 *volatile GAME_cur_area;
int lsw1_flow_is_lsw1(int lvl);                          /* lsw1_flow.c */
int fr_on(void);                                         /* work/diner/src/fr_mode.c: area 59 is the Diner */
volatile u32 l1ar_count;                                 /* test: frames that ended a walk 0.1 or more away */
volatile u32 l1ar_off;                                   /* test: 1 = the PSP's test alone */

static int l1ar_on(void)
{
    u8 *area = GAME_cur_area;
    if (l1ar_off || !area) return 0;
    return lsw1_flow_is_lsw1(*(volatile s32 *)(area + 0x120)) || (*(volatile s32 *)(area + 0x11c) == 59 && fr_on());
}
void l1ar_post(u32 *regs)                                /* after 0xd3a34 / 0xd3a60: f0 = squared distance; s3 = the walker's AI packet */
{
    union { u32 u; float f; } d, r;
    if (!l1ar_on()) return;
    d.u = regs[W_F0]; r.u = *(const u32 *)((const u8 *)regs[W_S3] + 0x164);
    if (r.f != 0.0f || !(d.f < 0.05f)) return;
    if (d.f >= 0.01f) l1ar_count++;
    regs[W_F0] = 0;
}
void l1ar_origin_post(u32 *regs)                         /* after 0xd1284: f0 = squared 3D distance; s1 = the origin, s2 = the AI packet */
{
    const float *o = (const float *)regs[W_S1], *me = (const float *)((const u8 *)regs[W_S2] + 0x130);
    float r = *(const float *)((const u8 *)regs[W_S2] + 0x164), x, z;
    if (!l1ar_on()) return;
    x = o[0] - me[0]; z = o[2] - me[2];
    if (x * x + z * z < r * r) regs[W_F0] = 0;
}

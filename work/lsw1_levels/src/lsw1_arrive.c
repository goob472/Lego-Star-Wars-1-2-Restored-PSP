/* lsw1_arrive.c - when GoToLocator counts as arrived in LSW1's levels and the Diner (#129).
 * LSW1 (0x206988): squared distance to the locator < radius^2, or < 0.05 (0.224 away) when the walker has no radius.
 * PSP (0xd3a34-0xd3a8c): < (0.1 + radius + the frame's step)^2, so only 0.1 for a walker with no radius. L1Maul_B's floor at
 * MAUL6 is 0.105 above the locator and the distance is in 3D: Maul stood there and never went on to his jump.
 * Here a walker with no radius within LSW1's distance counts as at the locator. With a radius the PSP's test is already
 * the wider one, and is left alone. */
#include "bh.h"

#define W_S3 19
#define W_F0 34
extern u8 *volatile GAME_cur_area;
int lsw1_flow_is_lsw1(int lvl);                          /* lsw1_flow.c */
int fr_on(void);                                         /* work/diner/src/fr_mode.c: area 59 is the Diner */
volatile u32 l1ar_count;                                 /* test: frames that ended a walk 0.1 or more away */
volatile u32 l1ar_off;                                   /* test: 1 = the PSP's test alone */

void l1ar_post(u32 *regs)                                /* after 0xd3a34 / 0xd3a60: f0 = squared distance; s3 = the walker's AI packet */
{
    union { u32 u; float f; } d, r; u8 *area = GAME_cur_area;
    if (l1ar_off || !area) return;
    if (!lsw1_flow_is_lsw1(*(volatile s32 *)(area + 0x120)) && !(*(volatile s32 *)(area + 0x11c) == 59 && fr_on())) return;
    d.u = regs[W_F0]; r.u = *(const u32 *)((const u8 *)regs[W_S3] + 0x164);
    if (r.f != 0.0f || !(d.f < 0.05f)) return;
    if (d.f >= 0.01f) l1ar_count++;
    regs[W_F0] = 0;
}

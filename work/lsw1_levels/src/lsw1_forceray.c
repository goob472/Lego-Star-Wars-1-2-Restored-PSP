/* lsw1_forceray.c - what the Force's line-of-sight test makes of plain scenery (#167).
 * The Force chooser (PSP 0x171d.., LSW1 0x27f180) casts a ray from the character to a Force object and refuses the object
 * when the ray meets something else. "Its own" is the platform the ray met (PSP 0x65f00, LSW1 0x19e3e0; -1 = the scenery)
 * against the object's platform (PSP +6, LSW1 +0x22; -1 = it has no solid part), or that of any piece of its group.
 *   LSW1 (0x27f7a0-0x27f87c) only compares the two: an object with no solid part passes when the ray ends in the scenery,
 *   e.g. a switch set into a wall. PSP (0x172430, 0x1724c0) refuses on every scenery hit, before comparing.
 * TT's conversions switch the test off for nearly all switches and build piles, where this shows, and keep it on for many wall
 * lights (Maul_B/D/E/F). forcefile.py now takes LSW1's
 * own flag, so LSW1's levels and the Diner (area 59, LSW1's hub) need LSW1's comparison too: here such a hit counts as no hit. */
#include "bh.h"

#define W_V0 2
#define W_S0 16
extern volatile s32 GAMEFR_hit_plat;                     /* the last ray's platform (what 0x65f00 returns) */
extern u8 *volatile GAME_cur_area;
int lsw1_flow_is_lsw1(int lvl);                          /* lsw1_flow.c */
int fr_on(void);                                         /* work/diner/src/fr_mode.c: area 59 is the Diner */
volatile u32 l1fr_passed;                                /* test: scenery hits let through */

void l1fr_post(u32 *regs)                                /* after 0x1723e8: v0 = the ray met something; s0 = the object + 0xc */
{
    const u8 *obj, *st, *g; u8 *area = GAME_cur_area; s32 i, n;
    if (!regs[W_V0] || GAMEFR_hit_plat != -1 || !area) return;
    if (!lsw1_flow_is_lsw1(*(volatile s32 *)(area + 0x120)) && !(*(volatile s32 *)(area + 0x11c) == 59 && fr_on())) return;
    obj = (const u8 *)regs[W_S0] - 0xc; st = *(const u8 *const *)(obj + 0x40);
    if (*(const s32 *)(st + 4) == 1) {                   /* a build group: any piece, as LSW1 0x27f7c0-0x27f808 */
        g = *(const u8 *const *)(area + 0x808) + *(const s16 *)(st + 0xa) * 0x350; n = *(const s32 *)(g + 0x340);
        for (i = 0; i < n; i++) if (*(const s16 *)(*(const u8 *const *)(g + 4 * i) + 6) == -1) break;
        if (i == n) return;
    } else if (*(const s16 *)(obj + 6) != -1) return;
    regs[W_V0] = 0; l1fr_passed++;
}

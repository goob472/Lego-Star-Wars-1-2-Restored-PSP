/* lsw1_areaid.c - "the area / level this one behaves as" for LSW1's own Darth Maul, Count Dooku and Darth Vader.
 *
 * LSW2's engine does something special in its own versions of those levels (areas 177-193, levels 29-31) in about 25 places.
 * The area record's free words +0x12ec / +0x12f0 hold the number those places test (tools/post_areaid.py lets them read it);
 * for every other area they are the area's own numbers. (Issue #63: the words used before, +0x1158 / +0x115c, are cleared
 * on every area load after this set-up, so all those places read 0.) */
#define A_AREA  0x12ec
#define A_LEVEL 0x12f0
#include "bh_abi.h"
typedef unsigned char u8; typedef unsigned int u32; typedef int s32;
#define FIRST 303                    /* L1DarthMaul_Intro .. L1Vader_Status = LSW2's 177 .. 193 */
#define LAST  319
#define SHIFT (FIRST - 177)
extern volatile s32 GAME_next_level, GAMEA2_cur_area_id;
/* hook 0x128324 (0x128244: an area record is set up; s0 = record, +0x11c and +0x120 just written) */
void lsw1_areaid_set(u32 *regs)
{
    u8 *a = (u8 *)regs[16];
    s32 id = *(volatile s32 *)(a + 0x11c), lv = *(volatile s32 *)(a + 0x120);
    *(volatile s32 *)(a + A_AREA) = id >= FIRST && id <= LAST ? id - SHIFT : id;
    *(volatile s32 *)(a + A_LEVEL) = lv >= 50 && lv <= 52 ? lv - 21 : lv;
}
/* the last fight of Darth Vader ends (0x137694) on LSW2's status screen 193 by number: the same area of the level we are in */
void lsw1_areaid_next(void)
{
    if (GAMEA2_cur_area_id >= FIRST && GAMEA2_cur_area_id <= LAST && GAME_next_level >= 177 && GAME_next_level <= 193) GAME_next_level += SHIFT;
}

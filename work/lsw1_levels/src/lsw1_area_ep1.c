/* lsw1_area_ep1.c - LSW1 Episode I per-area code ported to the PSP engine (see lsw1_area.h, analysis_ep1.md). */
#include "lsw1_area.h"

/* ---- Podrace (B 224 -> C 225 -> A 226, three laps). LSW1 kept the laps in its exit-door handler FUN_00250a88:
 * leaving PodRace_A through its door to PodRace_B counts a lap (DAT_0054a5e8, set to 1 at level start by
 * FUN_002504d8); on lap 3 that door instead goes to PodRace_Outro1 (story) or ends the level (free play).
 * PSP port: count the A -> B exits ourselves; from lap 3 on, PodRace_A's doors to B lead to PodRace_Outro1 (227),
 * in free play to PodRace_Status (229), which the PSP door handler 0x125d3c turns into the level end (status-area
 * flag 0x20, same as LSW1's 0x1000 rule). Doors: area+0x1c0 list, count +0x1c4, stride 0xa0, target s16 +0x80.
 * Not ported: lap timer / fail rule, countdown, set pieces (mushroom, avalanche), race HUD. */
static s32 pr_lap = 1; static s8 pr_from_a, pr_counted, pr_retargeted;
void lsw1_a224_start(u8 *area) { (void)area; if (!pr_from_a) pr_lap = 1; pr_from_a = 0; }
void lsw1_a226_start(u8 *area) { (void)area; pr_counted = 0; pr_retargeted = 0; }
void lsw1_a226_frame(u8 *area)
{
    if (!pr_retargeted && pr_lap >= 3) {
        u8 *d = *(u8 **)(area + 0x1c0); s32 n = *(s32 *)(area + 0x1c4), i;
        for (i = 0; d && i < n; i++) {
            s16 *t = (s16 *)(d + i * 0xa0 + 0x80);
            if (*t == 224) *t = GAME_freeplay ? 229 : 227;
        }
        pr_retargeted = 1;
    }
    if (!pr_counted && GAME_next_level == 224) { pr_counted = 1; pr_from_a = 1; pr_lap++; }
}

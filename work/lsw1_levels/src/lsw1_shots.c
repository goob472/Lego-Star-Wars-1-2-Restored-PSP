/* lsw1_shots.c - which sound a shot makes in LSW1's areas (LSW1 0x23cda0, with the bolt type of 0x284b78).
 * LSW1 chooses by the shooter: some characters have a sound of their own, the others by side ("baddie") and weapon; LSW2 takes
 * the character's sfx_shoot or "Blaster". The table is made by tools/gen_shots.py. One look-up per shot, nothing per frame. */
#include "bh.h"
#include "lsw1_area.h"
#include "lsw1_shots_gen.h"
extern s32 GAMEP_sfx_id(const char *name);
int lsw1_obsfx_area(u8 *area);
#define SND_GEONOSIAN 9
#define SND_DROID     3
/* wrap 0x1db5a4 (jal 0x9c96c in 0x1db210, a shot): a0 = the sample LSW2 chose, s3 = the shooter or 0 */
void lsw1_shot_sound(u32 *regs)
{
    u8 *c = (u8 *)regs[19]; int id, i, k; s32 s;
    if (!c || !GAME_cur_area || !lsw1_obsfx_area(GAME_cur_area)) return;
    id = *(volatile s16 *)(c + 0xf64);                 /* LSW1's copy of a character counts as the character */
    for (i = 0; i < (int)(sizeof shot_tab / sizeof shot_tab[0]); i++) if (shot_tab[i].id == id) break;
    if (i == (int)(sizeof shot_tab / sizeof shot_tab[0])) return;
    k = shot_tab[i].snd;
    if (k == SND_GEONOSIAN && (((u32)c >> 3) & 1)) k = SND_DROID;   /* 0x227288 tosses a coin for each Geonosian: GSBlast or BDBlast */
    if (!shot_name[k][0]) { regs[W_SKIP] = 1; return; }
    if ((s = GAMEP_sfx_id(shot_name[k])) >= 0) regs[W_A0] = (u32)s;
}

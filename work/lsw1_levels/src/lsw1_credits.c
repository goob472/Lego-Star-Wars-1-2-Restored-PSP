/* lsw1_credits.c - the credits area (195) after an LSW1 episode ending shows LSW1's own credits: its list
 * (LSW1 stuff\<lang>_credits.txt, installed as stuff\text\lsw1_credits.txt; same format, 5.3 KB against LSW2's 8.3) and
 * its music "Credits2m" (LSW1 0x238828, stream 2; registered in audio\music.txt, file on the LSW2 disc).
 * Length: LSW1 scrolls its list in 120 s (0x3697b8), LSW2 in 360 s (0x25cc20; the list is stretched over it, 0x1916b8).
 * LSW2's credits are unchanged.
 *   lsw1_credits_commit(next, lsw1)  from lsw1_commit_hook, once per area change: for area 195 it selects the list and
 *                                    puts the track in the engine's credits music table (0x254b80, s16[3], read by
 *                                    0x15b018 with index 0x25cc24); the stock entry is put back for LSW2's credits.
 *   lsw1_credits_path                wrap of the `jal 0x4278` (file open) in the list loader 0x191328. */
#include "bh.h"

extern s32  GAMEPM_find(const char *name, void *tab, s32 n);     /* 0x15a52c name -> stream index (-1 = none) */
extern void *volatile GAMEPM_table;                              /* 0x25ded8 stream table (music.txt)         */
extern volatile s16 GAMECR_music[3];                             /* 0x254b80 Ep4/5/6_EndCredits stream index  */

extern volatile float GAMECR_length;                             /* 0x25cc20 credits length in seconds (360)   */

#define AREA_CREDITS 0xc3
#define LSW1_LENGTH 120.0f             /* LSW1 0x3697b8 */
volatile s32 lsw1_credits_on;          /* 1 = the credits area being loaded belongs to an LSW1 ending */
volatile s32 lsw1_credits_loads;       /* test: times the LSW1 list was selected */
static s16 cr_stock; static float cr_length; static s32 cr_saved;

void lsw1_credits_commit(int next, int lsw1)
{
    s32 id;
    if (next != AREA_CREDITS) return;
    if (!cr_saved) { cr_stock = GAMECR_music[0]; cr_length = GAMECR_length; cr_saved = 1; }
    GAMECR_music[0] = cr_stock;
    lsw1_credits_on = lsw1 != 0;
    GAMECR_length = lsw1 ? LSW1_LENGTH : cr_length;
    if (!lsw1 || !GAMEPM_table) return;
    id = GAMEPM_find("Credits2m", GAMEPM_table, -1);
    if (id >= 0) GAMECR_music[0] = (s16)id;
}

void lsw1_credits_path(u32 *regs)      /* a0 = path buffer (256 bytes on the caller's stack) */
{
    static const char path[] = "stuff\\text\\lsw1_credits.txt";
    char *p = (char *)regs[4];
    int i;
    if (!lsw1_credits_on) return;
    for (i = 0; i < (int)sizeof path; i++) p[i] = path[i];
    lsw1_credits_loads++;
}

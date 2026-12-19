/* l1_cuthair.c - an LSW1 cutscene that names an actor's body layers draws the hair too (issue #157).
 * A cutscene actor's animation can carry a part mask (track 12, read by 0x47bfc; -1 = the character's own default layers).
 * LSW1 made its masks for models whose hair is inside the body layers (parts 1-4). LSW2's models have the hair in a part
 * of its own (hair_layer, part 5), which LSW1's masks cannot name: ep3_cruiser_enterdooku gives Count Dooku 5 (parts 0
 * and 2) and he came in bald. Also ep3_darthvader_outro2 (Anakin, 2) and ep2_droidfactory_outro (Padme, 21).
 * A mask that names a layer above 4 is left alone: LSW1's Anakin as a boy has hair and helmet as layers of their own
 * (masks 35 and 515 choose between them). */
#include "bh.h"

extern u8 *volatile GAME_cur_area;        /* 0x25c4a0 current area (+0x120 level id) */
extern u8 *volatile GAMEM_chardb;         /* 0x25bec8: +0x20 character table, 0x48 bytes each */
int lsw1_flow_is_lsw1(int lvl);           /* lsw1_flow.c */

volatile u32 l1ch_added;                    /* test: draws that got their hair */
volatile u32 l1ch_last[3];                  /* test: the last one: type id, LSW1's mask, the mask drawn */

void l1ch_pre(u32 *regs)                    /* 0xe1de0(model slot, list, mask): the parts to draw */
{
    u32 slot = regs[W_A0], mask = regs[W_A2], data; s32 id;
    s32 hair;
    if (!GAME_cur_area || !lsw1_flow_is_lsw1(*(volatile s32 *)(GAME_cur_area + 0x120))) return;     /* LSW1's levels */
    if (!slot || !GAMEM_chardb || (mask & ~0x1fu) || !(mask & 0x1e)) return;          /* body layers only, and at least one of 1-4 */
    id = *(volatile s16 *)slot;                                      /* as 0x19f848 itself finds the settings (its .txt) */
    if (id < 0) return;
    data = *(volatile u32 *)(*(volatile u32 *)(GAMEM_chardb + 0x20) + id * 0x48 + 0x20);
    if (!data) return;
    hair = *(volatile s8 *)(data + 0x113);                           /* hair_layer=, as 0x135750 reads it */
    if (hair < 5 || hair > 31) return;                               /* none, or inside the body layers */
    regs[W_A2] = mask | 1u << hair;
    l1ch_last[0] = id; l1ch_last[1] = mask; l1ch_last[2] = regs[W_A2];
    l1ch_added++;
}

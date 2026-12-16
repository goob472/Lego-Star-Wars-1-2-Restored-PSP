/* lsw1_dlwalk.c - the engine's scene display-data mover must not walk LSW1's billboard meshes.
 * On an area change the engine (0x433c4 -> 0x4322c) moves the new scene's meshes into the memory left free after the
 * load (0x2e08c, less 64 KB): for every 0x82 record of the scene, 0x42eb0(list) counts the vertex data (pass 1), and if
 * it fits, copies it (pass 2) and repoints the list's BASE (0x10) and VADDR (0x01). Pass 2 keeps a pointer to the last
 * BASE and VADDR word and reads both at each PRIM (0x04, case 0x43050); they start as 4 and 1. It stops at the first mesh
 * that no longer fits, so how far it gets depends on the free memory at that moment.
 * gen_disp's billboard meshes (encode_sprite_mesh: one PRIM per sprite after the dummy strip, whose BASE/VADDR the load
 * handler 0x34b80 zeroes; the per-frame hook in l1sprites.c gives the vertex address) have PRIMs with no BASE/VADDR
 * before them, so pass 2 read address 4: a crash when enough memory was free to reach one. That was the case after
 * Negotiations -> "Continue Story" -> Gungan_Intro2; the area sweep reaches the same scene with less free memory.
 * Such a list is left where it is, as 0x42eb0 itself leaves a mesh it has already moved (+0x1c & 4) or that has
 * +0x20 set: return 0, the loop goes on. Lists that have a BASE and a VADDR before their first PRIM (all others) are
 * walked as before. The undo pass 0x42dac only touches meshes pass 2 marked (+0x1c & 4), so it skips these too. */
#include "bh.h"

volatile u32 l1dw_skipped;                                 /* test: lists left alone */

void l1dw_pre(u32 *regs)                                   /* wrap 0x432e8: jal 0x42eb0, a0 = the mesh's list */
{
    const volatile u32 *p = (const volatile u32 *)regs[4];
    u32 seen = 0, i, c;
    for (i = 1; i < 0x4000; i++) {                         /* word 0: offset back to the mesh header */
        c = p[i] >> 24;
        if (c == 0x01) seen |= 1;
        else if (c == 0x10) seen |= 2;
        else if (c == 0x04) { if (seen != 3) { regs[2] = 0; regs[67] = 1; l1dw_skipped++; } return; }
        else if (c == 0x0b || c == 0x0c) return;           /* RET / END, as the walker's pass 1 */
    }
}

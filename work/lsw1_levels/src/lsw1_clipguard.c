/* lsw1_clipguard.c - the engine's near-plane clipper must not hang when a frame needs more than 512 clipped meshes.
 * 0x3ed4c (clip one instance) tests every mesh of the instance (0x3ea24) and notes each clipped one in the frame's restore
 * list 0x2e5a50 (double buffered, index 0x25da44: u32 count, 0x200 pointers, 0x200 x 8 bytes); past 0x200 it stops in an
 * endless loop ("Clip buffer overflow"). LSW1's scenes are cut into many more pieces than LSW2's (a Gungan bush: 74).
 * When the list is full the remaining meshes are left unclipped for this frame: the same answer 0x3ea24 gives when a mesh
 * needs no clipping (*t2 = 0). */
#include "bh.h"

extern u8 GAMEL1CG_list[], GAMEL1CG_frame[];
volatile u32 l1cg_max, l1cg_skipped, l1cg_calls;            /* test: highest count seen, meshes left unclipped, meshes tested */

void l1cg_pre(u32 *regs)                                    /* wrap 0x3f200: t2 = int *clipped */
{
    u32 n = *(volatile u32 *)(GAMEL1CG_list + *(volatile u32 *)GAMEL1CG_frame * 0x1810);
    if (n > l1cg_max) l1cg_max = n;
    l1cg_calls++;
    if (n < 0x200) return;
    *(u32 *)regs[10] = 0; regs[67] = 1; l1cg_skipped++;
}

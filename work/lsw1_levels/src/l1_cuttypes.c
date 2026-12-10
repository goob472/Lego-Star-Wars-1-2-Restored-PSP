/* l1_cuttypes.c - a cutscene with an LSW1 character (type id >= 256) must not write past the area's type bitmap.
 * The cutscene fix-up 0x19dc30 looks every actor up (0x19db08(area, name, flag, &type)) and sets bit `type` in the area's
 * bitmap area+0x10ac, which has 8 words = 256 types (LSW2 has 240, the port 359). Bits 256.. fell on area+0x10cc (no
 * pickups in this area), +0x10d0 / +0x10d4 (pickup arrays): Ep3_Ending_MedicRoom crashed on pickup array 0xf00. The only
 * reader (0xff2c0) asks for types 6, 0x21 and 0xc1, so a higher id is reported as "no type" (-1 = the code's own
 * "nothing to mark" value) and the actor is bound as before. */
#include "bh.h"

static s32 *ct_out;
volatile u32 l1ct_dropped;                                       /* test: ids >= 256 seen */

void l1ct_pre(u32 *regs) { ct_out = (s32 *)regs[7]; }            /* a3 = &type */
void l1ct_post(u32 *regs)
{
    (void)regs;
    if (ct_out && *ct_out >= 256) { *ct_out = -1; l1ct_dropped++; }
    ct_out = 0;
}

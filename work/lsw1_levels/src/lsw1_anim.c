/* #68 LSW1's own animations for the characters installed natively (Kaadu, Falumpaset, pods, starfighters, ...).
 *
 * tools/install_lsw1_native.py packs LSW1's .ani files (version 2: u32 2, the file's PS2 address, the header's) under
 * .an3 names in the character's .fpk. The engine still reads that format: 0x1a118 relocates a version-2 file
 * (0x1a148 -> 0x19f98, header at file+0xc: frames, bones, 9 channels) and the legacy sampler plays it (0x1cb38 ->
 * 0x1cbb0, any first word outside 'ANI4'..'ANI5'). But the character loader 0xe4b48 calls 0x1a118 (0xe4e5c) only
 * when the file's byte +0x12 is 0: the "already relocated" flag of an ANI4 file, which it sets to 1 after (0xe4e68).
 * In a version-2 file that byte is the low byte of the channel count (9), so LSW1's animations were never relocated
 * and never played: the creatures slid along in their bind pose. TT shipped only ANI4 files, so it never came up.
 *
 * The engine's own version-2 callers (0x1a2cc, 0x1a3a0) register what 0x1a118 returns: the header (file+0xc, which
 * the legacy sampler reads: +6 channels, +0xc/+0x10/+0x14 tables). The character loader, written for ANI4 files
 * (header = file), registers the file. So here, right after the loader has read the file (0xe4e04, before its own
 * test): a version-2 file is relocated by 0x1a118 with the loader's arguments (*(sp+0x488), sp+0x484) and its header
 * put in sp+0x484, where the loader takes the animation from (0xe4e04 `lw a1,0x484(sp)`, s0 = a1). The loader then
 * reads the header's byte +0x12 as its "relocated" flag; that byte belongs to the relocated +0x10 table pointer, so
 * it is almost always non-zero and the loader goes straight to registering the header (0xe4e70). When it is 0, the
 * loader would relocate the header again (0xe4e5c) and set the byte to 1 (0xe4e68): the wrap of that call skips it
 * and the wrap of the registration call (0xe4e74) puts the byte back first.
 * 0x1a118 overwrites the file's version word with its first argument, so a file is relocated once. */
#include "bh.h"
#include "bh_abi.h"

extern void *GAMEAN_anim_fixup(u32 aux, u8 **file);   /* 0x0001a118 */

static u8 *v2_zero;                            /* a header whose byte +0x12 is 0 (see above), until it is registered */

void lsw1_anim_v2_fix(u32 *regs)               /* hook 0x000e4e04, displaced `lw a1,0x484(sp) ; lui a3,0x414e` */
{
    u8 *sp = (u8 *)regs[29];
    u8 **file = (u8 **)(sp + 0x484);
    u8 *f = *file, *h;
    if (!f || *(u32 *)f != 2) return;          /* ANI4 / ANI5 files: the loader's own path */
    h = (u8 *)GAMEAN_anim_fixup(*(u32 *)(sp + 0x488), file);
    if (!h) return;
    *file = h;                                 /* the loader registers the header, as 0x1a2cc / 0x1a3a0 do */
    v2_zero = h[0x12] ? 0 : h;
}
void lsw1_anim_v2_refix_pre(u32 *regs)         /* wrap 0x000e4e5c (jal 0x1a118 a0 aux, a1 &file): not for a version-2 header */
{
    if (v2_zero && *(u8 **)regs[5] == v2_zero) { regs[67] = 1; regs[2] = (u32)v2_zero; }
}
void lsw1_anim_v2_reg_pre(u32 *regs)           /* wrap 0x000e4e74 (jal 0xe1790 a2 = the animation): byte +0x12 back to 0 */
{
    if (v2_zero && (u8 *)regs[6] == v2_zero) { v2_zero[0x12] = 0; v2_zero = 0; }
}

/* bh_msfix.c - fix "cannot create new save on Memory Stick > ~2-4 GB free" (spec_msfree.md).
 *
 * Game function FUN_0004c98c (ms0: sceIoDevctl 0x02425818) computes free bytes as the 32-bit int
 *   (sectorSize*sectorCount) * freeClusters - 2     (mult t1,a0 at 0x4c9ec ; mflo a0 at 0x4ca00 ; addiu -2)
 * which wraps/goes negative once free space >= 2 GiB; negative is clamped to 0 and the "free KB" the
 * save screen compares against the needed KB (slt at 0xc3280 etc.) becomes 0 -> "not enough space".
 *
 * Hook at 0x0004ca00 (displaced: `mflo a0 ; addiu a0,a0,-2`, both position independent).  The game then
 * continues with a0 = LO-2, clamp<0 -> 0, a0 = a0/1024 (-> free KB).  We replace LO (regs[33]) with the
 * exact 64-bit product saturated to 0x7fffffff, so free KB = min(real, 2097151) and a truly full/small
 * stick still yields the true (small) value.
 *
 * Live regs at the hook: t1 ($9) = sectorSize*sectorCount (cluster bytes), freeClusters = *(u32*)(sp+0x28)
 * (the SceIoDevInfo.freeClusters the devctl just wrote into the stack frame; sp = regs[29] = game sp).
 */
#include "bh.h"

void bh_msfix_free(u32 *regs)
{
    u32 cluster_bytes = regs[9];                          /* $t1 */
    u32 free_clusters = *(volatile u32 *)(regs[29] + 0x28);
    unsigned long long bytes = (unsigned long long)cluster_bytes * free_clusters;
    regs[33] = (bytes > 0x7fffffffULL) ? 0x7fffffffu : (u32)bytes;   /* LO, consumed by displaced mflo a0 */
}

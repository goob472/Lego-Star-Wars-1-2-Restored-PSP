/* bh_power.c - run the game at the PSP's full 333 MHz CPU clock (bus 166 MHz) instead of the default 222 MHz.
 *
 * Owner request 2026-12-07: smoother frame rate (headroom for more Cantina NPC traffic etc.).  Every PSP model
 * (1000/2000/3000/Go/E1000) supports 333/333/166 from user mode.
 * BOOT.BIN only imports scePowerRegisterCallback from scePower, so the scePower import entry (0x00218b0c) gets a
 * second function: its NID and stub arrays are re-pointed at bh_power_nids / bh_power_stubs (--word on +0xc/+0x10,
 * existing R_MIPS_32 relocs), the function count at +0xa goes 1 -> 2 (tools\apply_power.py, after inject), and the
 * game's two calls to the old stub (0x00206bcc boot power setup, 0x0004d67c "CheckPowerFn" thread) are redirected
 * to bh_power_register(), which registers the callback through the new stub and then sets the clock. */
#include "bh.h"

int bh_pwr_stub_regcb(int slot, int cbid);
int bh_pwr_stub_setclock(int cpu, int ram, int bus);

const u32 bh_power_nids[2] = { 0x04B7766Eu, 0x737486F2u };   /* same order as bh_power_stubs.S */

#ifdef BH_DEBUG
volatile int bh_power_dbg[3];   /* test builds: calls, last RegisterCallback result, last SetClockFrequency result */
#endif

int bh_power_register(int slot, int cbid)
{
    int r = bh_pwr_stub_regcb(slot, cbid);
    int c = bh_pwr_stub_setclock(333, 333, 166);
#ifdef BH_DEBUG
    bh_power_dbg[0]++; bh_power_dbg[1] = r; bh_power_dbg[2] = c;
#else
    (void)c;
#endif
    return r;
}

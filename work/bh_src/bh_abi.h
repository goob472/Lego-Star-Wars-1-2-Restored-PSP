/* bh_abi.h (forwarder) - the real header with the full ABI + hook contract documentation is tools\rt\bh_abi.h
 * (inject.py puts tools\rt on the include path).  Summary:
 *  - clang emits o32; the game uses floats in $f12,$f13,... and ints in $a0-$a3,$t0-$t3.  <=4 int args and
 *    float returns need no glue; otherwise use bh_call() (call game fn) / BH_ENTRY() (game calls our fn).
 *  - --hook handler: void h(u32 *regs): regs[0..31] GPR, [32] hi, [33] lo, [34..65] $f0..$f31 bits, [66] fcr31;
 *    everything is restored from regs[] after return (edits take effect; sp is read-only).
 */
#include "../../tools/rt/bh_abi.h"

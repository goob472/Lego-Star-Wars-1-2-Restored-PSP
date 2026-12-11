/* bh_abi.h - ABI glue between injected C (clang MIPS o32, hard-float) and the PSP game's compiler ABI.
 *
 * ---- 1. THE PROBLEM ------------------------------------------------------------------------------
 * clang can only emit o32.  The game passes float args in $f12,$f13,$f14,... SEQUENTIALLY (independent of the
 * int args) and int args in $a0-$a3,$t0-$t3 (8 registers), further args on the stack at 0(sp), caller's frame.
 * o32 instead puts only the first two float args in $f12/$f14 and only if no int precedes them, and uses a 16 byte
 * home area.  LLVM has no EABI for MIPS (-mabi=eabi is rejected; n32/n64 are 64-bit ABIs and make things worse).
 * What is the SAME on both sides: callee-saved $s0-$s7,$fp,$gp,$sp,$f20-$f31(even); returns in $v0/$v1 and $f0.
 *      EXCEPT for game functions whose callers are all known to the PSP compiler: some overwrite $s0-$s7 / $f20+ (list them
 *      with tools/check_clobbers.py). Those go through bh_call(), which saves every register itself.
 *   => pure-integer calls with <= 4 int args need NO glue at all: declare `extern u32 game_fn(u32,u32,u32,u32);`
 *      and just call it; likewise C functions with <= 4 int args can be --jal/--replace/--word targets directly.
 *   => a single float RETURN value also works (`extern float game_fn(u32 a);`).
 *   => everything else (float args, > 4 int args) must use the two thunks below.
 *
 * ---- 2. CALLING A GAME FUNCTION WITH GAME ABI:  bh_call() ----------------------------------------------
 *      bh_args a = BH_ARGS0;            // zeroed
 *      a.i[0] = (u32)p; a.f[0] = 1.5f; a.f[1] = x;     // a.i[k] -> a0-a3,t0-t3 ; a.f[k] -> $f12+k
 *      bh_ret r; bh_call((void *)game_fn, &a, &r);     // r.v0, r.v1, r.f0
 *    a.stk[0..3] are copied to 0(sp)..12(sp) for the callee (stack args 9..12).  Costs ~40 instructions.
 *    (Int args that sit in the game's a0..a3 slot but are the 2nd int after a float are still a.i[1], etc.: the
 *    int and float sequences are independent, exactly as the game's compiler does it.)
 *
 * ---- 3. FUNCTIONS THE GAME CALLS WITH GAME ABI:  BH_ENTRY() --------------------------------------------
 *      void my_impl(const bh_args *a, bh_ret *r) { r->f0 = a->f[0] * a->f[1]; r->v0 = a->i[0]; }
 *      BH_ENTRY(my_entry, my_impl);          // defines asm symbol my_entry; declare: void my_entry(void);
 *    Use my_entry as the target of --jal / --word / --replace.  The thunk spills a0-a3,t0-t3,$f12-$f19 and the
 *    first 4 stack words into *a, calls my_impl, and loads v0/v1/f0 from *r (r is uninitialised: set what you return).
 *    my_impl must NOT be static (referenced from asm) - or mark it __attribute__((used)).
 *
 * ---- 4. --hook HANDLER CONTRACT (trampoline hooks) ----------------------------------------------------
 *      void handler(u32 *regs)  with  regs[0..31] GPRs (regs[29] = sp at the hook site, read-only: edits to
 *      sp are ignored), regs[32] = hi, regs[33] = lo, regs[34..65] = $f0..$f31 raw bits (use BH_F(regs,n)),
 *      regs[66] = fcr31.  ALL of them are loaded back from regs[] after the handler returns, so edits take
 *      effect (zeroing f12: `regs[BH_FREG(12)] = 0;`).  The trampoline preserves everything, so a handler may
 *      freely use floats, hi/lo, any C code.  regs[0] is ignored.  Handlers run on the game's stack (below sp).
 *      Displaced instructions run AFTER the handler, with the edited registers.
 */
#ifndef BH_ABI_H
#define BH_ABI_H

typedef struct bh_args { unsigned int i[8]; float f[8]; unsigned int stk[4]; } bh_args;   /* 80 bytes */
typedef struct bh_ret { unsigned int v0, v1; float f0; } bh_ret;
#define BH_ARGS0 { {0,0,0,0,0,0,0,0}, {0,0,0,0,0,0,0,0}, {0,0,0,0} }

void bh_call(void *fn, const bh_args *a, bh_ret *r);        /* implemented in tools\rt\bh_abi.c (linked on demand) */

/* hook regs[] layout */
#define BH_FREG(n)   (34 + (n))          /* index of $f<n> in regs[] */
#define BH_FCR31     66
#define BH_F(regs, n) (*(float *)&(regs)[34 + (n)])

#define BH_ENTRY(name, impl) \
    __asm__(".text\n.align 2\n.globl " #name "\n.type " #name ",@function\n" #name ":\n" \
    ".set push\n.set noreorder\n.set noat\n" \
    "addiu $29,$29,-128\n sw $31,124($29)\n" \
    "sw $4,16($29)\n sw $5,20($29)\n sw $6,24($29)\n sw $7,28($29)\n" \
    "sw $8,32($29)\n sw $9,36($29)\n sw $10,40($29)\n sw $11,44($29)\n" \
    "swc1 $f12,48($29)\n swc1 $f13,52($29)\n swc1 $f14,56($29)\n swc1 $f15,60($29)\n" \
    "swc1 $f16,64($29)\n swc1 $f17,68($29)\n swc1 $f18,72($29)\n swc1 $f19,76($29)\n" \
    "lw $12,128($29)\n lw $13,132($29)\n lw $14,136($29)\n lw $15,140($29)\n" \
    "sw $12,80($29)\n sw $13,84($29)\n sw $14,88($29)\n sw $15,92($29)\n" \
    "addiu $4,$29,16\n jal " #impl "\n addiu $5,$29,96\n" \
    "lw $2,96($29)\n lw $3,100($29)\n lwc1 $f0,104($29)\n" \
    "lw $31,124($29)\n jr $31\n addiu $29,$29,128\n" \
    ".set pop\n.size " #name ",.-" #name "\n")

#endif

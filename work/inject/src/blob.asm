; blob.asm - new code injected into BOOT.BIN (assembled by armips, driven by tools\inject.py)
; inject.py passes labels: LSW2_BASE (load address of the new segment) and the game symbols
; listed in game_syms.txt, and the output file path in OUTBIN.
;
; Rules (so relocations can be derived automatically, see tools\inject.py):
;   * absolute refs to blob or game addresses may only be: j/jal, `la`/lui+addiu (+lw/sw %lo users), .word label
;   * no ori-based address building, no gp-relative access, no pc-relative branches to game code
;   * hook handlers receive a0 = uint32_t regs[34] (index = MIPS reg number, [32]=hi, [33]=lo);
;     they may modify regs[]; all are restored when the handler returns.
;
.psp
.create OUTBIN, LSW2_BASE

; ---- C reference (the intended C form; toolchain for C is unavailable, see report) ----
;   int lsw2_demo_add(int a, int b) { return a + b; }
;   volatile int lsw2_demo_result;
;   void lsw2_hook_demo(unsigned *regs) { lsw2_demo_result = lsw2_demo_add(regs[4], regs[5]); }

.align 16
lsw2_demo_add:
    jr      ra
    addu    v0, a0, a1

lsw2_hook_demo:
    addiu   sp, sp, -32
    sw      ra, 16(sp)
    lw      a1, 20(a0)          ; regs[5]
    lw      a0, 16(a0)          ; regs[4]
    jal     lsw2_demo_add
    nop
    la      a0, lsw2_demo_result
    sw      v0, 0(a0)
    lw      ra, 16(sp)
    jr      ra
    addiu   sp, sp, 32

.align 16
lsw2_demo_result:   .word 0
lsw2_demo_resptr:   .word lsw2_demo_result     ; pointer in data -> needs R_MIPS_32
lsw2_demo_magic:    .word 0x4c535732           ; plain constant, no reloc
.align 16
lsw2_blob_end:
.close

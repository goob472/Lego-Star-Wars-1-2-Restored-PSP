# lsw1_clipguard_gate.S - the clip guard of lsw1_clipguard.c, reached by `jal` redirect at 0x3f200 (in 0x3ed4c, the
# engine's per-mesh near-plane test jal 0x3ea24). Same result as the former C wrap l1cg_pre, without saving the register
# file: count = GAMEL1CG_list[frame].count (frame 0 / 1, set by 0x344d4 `sltiu`); test counters l1cg_max / l1cg_calls;
# count < 0x200: on to 0x3ea24 with every argument as it came and the caller's ra (tail jump); else *t2 = 0 (mesh left
# unclipped this frame), l1cg_skipped++, return without testing. Uses $at, $t8, $t9 only (free at a call).
        .set noreorder
        .set noat
        .section .text.l1cg_gate,"ax",@progbits
        .p2align 2
        .globl l1cg_gate
        .type l1cg_gate,@function
l1cg_gate:
        lui   $1, %hi(GAMEL1CG_frame)
        lw    $1, %lo(GAMEL1CG_frame)($1)
        bne   $1, $0, 1f
        lui   $1, %hi(GAMEL1CG_list)
        b     2f
        lw    $1, %lo(GAMEL1CG_list)($1)              # frame 0: count of list 0
1:      lui   $1, %hi(GAMEL1CG_list + 0x1810)
        lw    $1, %lo(GAMEL1CG_list + 0x1810)($1)     # frame 1: count of list 1
2:      lui   $24, %hi(l1cg_max)
        lw    $25, %lo(l1cg_max)($24)
        sltu  $25, $25, $1
        beq   $25, $0, 3f
        nop
        sw    $1, %lo(l1cg_max)($24)                  # l1cg_max = max(l1cg_max, count)
3:      lui   $24, %hi(l1cg_calls)
        lw    $25, %lo(l1cg_calls)($24)
        addiu $25, $25, 1
        sw    $25, %lo(l1cg_calls)($24)               # l1cg_calls++
        sltiu $1, $1, 0x200
        beq   $1, $0, 4f
        nop
        j     GAMEL1CG_test                           # count < 0x200: the engine's test, as if called directly
        nop
4:      sw    $0, 0($10)                              # *t2 = 0: not clipped
        lui   $24, %hi(l1cg_skipped)
        lw    $25, %lo(l1cg_skipped)($24)
        addiu $25, $25, 1
        jr    $31
        sw    $25, %lo(l1cg_skipped)($24)             # l1cg_skipped++
        .size l1cg_gate, .-l1cg_gate

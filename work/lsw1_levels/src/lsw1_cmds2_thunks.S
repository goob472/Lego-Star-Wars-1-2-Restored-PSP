# lsw1_cmds2_thunks.S - game-ABI thunks for lsw1_cmds2.c (same ABI as lsw1_cmds_thunks.S)
# cond eval: a0 aictx, a1 inst, a2 creature, a3 arg, t0 resolved -> f0   => impl(resolved, creature)
# action:    f12 dt, a0 aictx, a1 inst, a2 creature, a3 argv, t0 argc, t1 first -> v0 (1 = done)
#            => impl(creature, argv, argc, first, inst)   (5th arg on the stack at 16(sp), o32)
# Frames are multiples of 16: the game reads its stack 16 bytes at a time, and a PSP stops at an address that is not (#12)
        .set noreorder
        .section .text.l1cmd2,"ax",@progbits
        .p2align 2              # never .text's 16: lld pads with sigrie (Allegrex lacks it)
        .macro COND2 name, impl
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -32
        sw    $ra, 20($sp)
        move  $a0, $t0
        jal   \impl
        move  $a1, $a2
        lw    $ra, 20($sp)
        jr    $ra
        addiu $sp, $sp, 32
        .size \name, .-\name
        .endm
        .macro ACT2 name, impl
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -32
        sw    $ra, 28($sp)
        sw    $a1, 16($sp)
        move  $a0, $a2
        move  $a1, $a3
        move  $a2, $t0
        jal   \impl
        move  $a3, $t1
        lw    $ra, 28($sp)
        jr    $ra
        addiu $sp, $sp, 32
        .size \name, .-\name
        .endm
# IAm: impl(aictx, creature, arg, resolved) - the argument is needed as well (LSW1 0x2c6c80)
        .globl l1c2_iam
        .type l1c2_iam,@function
l1c2_iam: addiu $sp, $sp, -32
        sw    $ra, 20($sp)
        move  $a1, $a2
        move  $a2, $a3
        jal   l1c2_iam_c
        move  $a3, $t0
        lw    $ra, 20($sp)
        jr    $ra
        addiu $sp, $sp, 32
        .size l1c2_iam, .-l1c2_iam
        COND2 l1c2_using_ff,       l1c2_using_ff_c
        COND2 l1c2_stuck,          l1c2_stuck_c
        COND2 l1c2_collected,      l1c2_collected_c
        COND2 l1c2_located,        l1c2_located_c
        ACT2  l1a2_force_freeze,   l1a2_force_freeze_c
        COND2 l1c2_using_fl,       l1c2_using_fl_c
        ACT2  l1a2_fl_target,      l1a2_fl_target_c
        ACT2  l1a2_end_looping,    l1a2_end_looping_c
        ACT2  l1a2_remove_thrown,  l1a2_remove_thrown_c
        ACT2  l1a2_set_defensive,  l1a2_set_defensive_c
        ACT2  l1a2_can_collect,    l1a2_can_collect_c
        ACT2  l1a2_goto_collect,   l1a2_goto_collect_c
        ACT2  l1a2_dump_collect,   l1a2_dump_collect_c
        ACT2  l1a2_formation_cmdr, l1a2_formation_cmdr_c
        ACT2  l1a2_set_table,      l1a2_set_table_c
        ACT2  l1a2_set_counter,    l1a2_set_counter_c
        ACT2  l1a2_call_dexter,    l1a2_call_dexter_c

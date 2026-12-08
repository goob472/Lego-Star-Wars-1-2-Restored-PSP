# lsw1_cmds.S - game-ABI thunks for LSW1 script commands (lsw1_cmds.c)
# cond eval: a0 aictx, a1 inst, a2 creature, a3 arg, t0 resolved -> f0   => impl(resolved, creature)
# action:    f12 dt, a0 aictx, a1 inst, a2 creature, a3 argv, t0 argc, t1 first -> v0 (1 = done)
#            => impl(creature, argv, argc, first)
        .set noreorder
        .section .text.l1thunks,"ax",@progbits
        .p2align 2              # 4, not .text's default 16: lld fills alignment gaps with sigrie (Allegrex lacks it)
        .macro COND name, impl
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -24
        sw    $ra, 20($sp)
        move  $a0, $t0
        jal   \impl
        move  $a1, $a2
        lw    $ra, 20($sp)
        jr    $ra
        addiu $sp, $sp, 24
        .size \name, .-\name
        .endm
        .macro ACT name, impl
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -24
        sw    $ra, 20($sp)
        move  $a0, $a2
        move  $a1, $a3
        move  $a2, $t0
        jal   \impl
        move  $a3, $t1
        lw    $ra, 20($sp)
        jr    $ra
        addiu $sp, $sp, 24
        .size \name, .-\name
        .endm
        COND l1c_gz_active,    l1c_gz_active_c
        COND l1c_player_on_dt, l1c_player_on_dt_c
        COND l1c_either_on_dt, l1c_either_on_dt_c
        COND l1c_using_ff,     l1c_using_ff_c
        ACT  l1a_goto_dt,      l1a_goto_dt_c
        ACT  l1a_reset_dt,     l1a_reset_dt_c
        ACT  l1a_set_door_fin, l1a_set_door_fin_c
        ACT  l1a_force_freeze, l1a_force_freeze_c

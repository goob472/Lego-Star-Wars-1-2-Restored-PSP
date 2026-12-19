# lsw1_pod_thunks.S - game-ABI thunks for the LSW1 podrace script commands (lsw1_pod.c), same ABI as lsw1_cmds_thunks.S
# cond eval: a0 aictx, a1 inst, a2 creature, a3 arg, t0 resolved -> f0   => impl(resolved, creature)
# action:    f12 dt, a0 aictx, a1 inst, a2 creature, a3 argv, t0 argc, t1 first -> v0 => impl(creature, argv, argc, first)
# Frames are multiples of 16: the game reads its stack 16 bytes at a time, and a PSP stops at an address that is not (#12)
        .set noreorder
        .section .text.l1pod,"ax",@progbits
        .p2align 2
        .macro COND name, impl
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
        .macro ACT name, impl
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -32
        sw    $ra, 20($sp)
        move  $a0, $a2
        move  $a1, $a3
        move  $a2, $t0
        jal   \impl
        move  $a3, $t1
        lw    $ra, 20($sp)
        jr    $ra
        addiu $sp, $sp, 32
        .size \name, .-\name
        .endm
        COND l1p_c_racelap,      l1p_c_racelap_c
        ACT  l1p_a_createpod,    l1p_a_createpod_c
        ACT  l1p_a_setlaptime,   l1p_a_setlaptime_c
        ACT  l1p_a_mushroom,     l1p_a_mushroom_c
        ACT  l1p_a_followspline, l1p_a_followspline_c
        ACT  l1p_a_followsock,   l1p_a_followsock_c
        ACT  l1p_a_raceopp,      l1p_a_raceopp_c
        ACT  l1p_a_setplaytype,  l1p_a_setplaytype_c
        ACT  l1p_a_usecurspeed,  l1p_a_usecurspeed_c
        ACT  l1p_a_sebulba,      l1p_a_sebulba_c

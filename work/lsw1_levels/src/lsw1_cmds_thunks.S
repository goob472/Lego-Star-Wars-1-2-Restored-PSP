# lsw1_cmds.S - game-ABI thunks for LSW1 script commands (lsw1_cmds.c)
# cond eval: a0 aictx, a1 inst, a2 creature, a3 arg, t0 resolved -> f0   => impl(resolved, creature)
# action:    f12 dt, a0 aictx, a1 inst, a2 creature, a3 argv, t0 argc, t1 first -> v0 (1 = done)
#            => impl(creature, argv, argc, first), dt in l1_act_dt
# Frames are multiples of 16: the game reads its stack 16 bytes at a time, and a PSP stops at an address that is not (#12)
        .set noreorder
        .section .text.l1thunks,"ax",@progbits
        .p2align 2              # 4, not .text's default 16: lld fills alignment gaps with sigrie (Allegrex lacks it)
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
        lui   $t9, %hi(l1_act_dt)
        swc1  $f12, %lo(l1_act_dt)($t9)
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
        COND l1c_gz_active,    l1c_gz_active_c
        COND l1c_player_on_dt, l1c_player_on_dt_c
        COND l1c_either_on_dt, l1c_either_on_dt_c
        ACT  l1a_goto_dt,      l1a_goto_dt_c
        ACT  l1a_reset_dt,     l1a_reset_dt_c
        ACT  l1a_set_door_fin, l1a_set_door_fin_c
        ACT  kb2_boulder_section, kb2_boulder_section_c
# OpenDoor / CloseDoor wrappers (#156, lsw1_cmds.c): the engine's handler with the same registers (f12 untouched), then
# l1_door_post(argv, argc, first, open); returns the handler's v0
        .macro DOORW name, orig, open
        .globl \name
        .type \name,@function
\name:  addiu $sp, $sp, -48
        sw    $ra, 44($sp)
        sw    $a3, 32($sp)
        sw    $t0, 36($sp)
        sw    $t1, 40($sp)
        lui   $t9, %hi(\orig)
        lw    $t9, %lo(\orig)($t9)
        jalr  $t9
        nop
        sw    $v0, 24($sp)
        lw    $a0, 32($sp)
        lw    $a1, 36($sp)
        lw    $a2, 40($sp)
        jal   l1_door_post
        li    $a3, \open
        lw    $v0, 24($sp)
        lw    $ra, 44($sp)
        jr    $ra
        addiu $sp, $sp, 48
        .size \name, .-\name
        .endm
        DOORW l1a_open_door_w,  l1_open_door_orig,  1
        DOORW l1a_close_door_w, l1_close_door_orig, 0

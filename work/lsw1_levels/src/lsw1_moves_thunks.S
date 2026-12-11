# lsw1_moves_thunks.S - entry "Yoda" of the speed routine's jump table (0x2331e0; original target 0x180030 in 0x17e524)
# s7 = character, f12 = f20 = speed asked for by the stick, f28 = turn/acceleration factor (copied to f24 later)
        .set noreorder
        .section .text.l1moves,"ax",@progbits
        .p2align 2
        .globl lsw1_yoda_speed
        .type lsw1_yoda_speed,@function
lsw1_yoda_speed:
        lui   $a0, %hi(lsw1_moves_on)
        lw    $a0, %lo(lsw1_moves_on)($a0)
        beqz  $a0, 9f
        lbu   $a1, 0xd69($s7)
        li    $a0, 1
        beq   $a0, $a1, 1f              # hovering
        lb    $a1, 0xd7d($s7)
        bnez  $a1, 9f
        lh    $a0, 0xd42($s7)
        li    $a1, 0x4b                 # leaving the hover: the same speed
        beq   $a0, $a1, 2f
        lbu   $a1, 0xd65($s7)
        bnez  $a1, 9f
        nop
        j     GAMEM_spd_done            # a jump keeps the speed asked for (LSW2: 1.2)
        nop
1:      li    $a0, 0x3e99               # 0.3: slow to start, stop and turn
        sll   $a0, $a0, 16
        ori   $a0, $a0, 0x999a
        mtc1  $a0, $f13
        nop
        mul.s $f28, $f28, $f13
2:      j     GAMEM_spd_thirds          # run speed in three steps; a1 = factor (0x1800c4 passes it on)
        lui   $a1, 0x3f80
9:      j     GAMEM_spd_yoda
        nop
        .size lsw1_yoda_speed, .-lsw1_yoda_speed

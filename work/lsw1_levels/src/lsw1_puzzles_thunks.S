# lsw1_puzzles_thunks.S - game-ABI glue for lsw1_puzzles.c
# l1p_teleport_find replaces `jal 0x15fe50` at 0x182a48 (PSP teleport entry 0x1823ac): game ABI f12 = 0.0, a0 = char.
# Tail-call l1p_teleport_find_c(char) (a0 only; the C side calls the real finder through bh_call with f12 = 0).
        .set noreorder
        .section .text.l1puz,"ax",@progbits
        .p2align 2
        .globl l1p_teleport_find
        .type l1p_teleport_find,@function
l1p_teleport_find:
        j     l1p_teleport_find_c
        nop
        .size l1p_teleport_find, .-l1p_teleport_find

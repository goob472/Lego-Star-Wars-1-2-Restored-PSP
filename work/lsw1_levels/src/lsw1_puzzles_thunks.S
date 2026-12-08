# lsw1_puzzles_thunks.S - game-ABI glue for lsw1_puzzles.c
# l1p_vent_find replaces `jal 0x1606dc` at 0x179bbc (PSP vent entry 0x1796b8): a0 = char; the caller's s5 holds the
# entry request (its a1, tested at 0x179bcc). Tail-call l1p_vent_find_c(char, s5).
        .set noreorder
        .section .text.l1puz,"ax",@progbits
        .p2align 2
        .globl l1p_vent_find
        .type l1p_vent_find,@function
l1p_vent_find:
        j     l1p_vent_find_c
        move  $a1, $s5
        .size l1p_vent_find, .-l1p_vent_find

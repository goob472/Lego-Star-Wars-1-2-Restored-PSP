# draft_gates.S -- MIPS (Allegrex) hook stubs for the BH "gate" patches.
# See spec_gates.md for the table.  Addresses are GHIDRA addresses of BOOT.BIN (module base 0).
# Add the runtime load base / relocation entries (every `j`/`jal`/`lui`+`lw` below is an absolute
# reference) -- that is the job of the relocation helper, see spec_gates.md "Global notes".
#
# Each hook in the original code is  `j stub_xxx ; nop`  (8 bytes) replacing two straight-line
# instructions (their original words are listed in the table). Every stub executes the displaced
# instructions itself, then jumps back to  <hook addr + 8>  (or elsewhere).
#
# New globals (placed in our new data area, see draft_gates.c):
#   BH_ACTIVE       u32   != 0 while a BH mission is selected/running/finished (PS2 DAT_005f5518 != 0 semantics)
#   BH_MISSION_PTR  u32   pointer to current 0x18-byte mission record (PS2 DAT_005f5514); record+0x12 = index, +0x10 = time limit, +4/+6 = text ids
#   BH_SELECT       s32   PS2 DAT_003f2af0, init -1
#   (BH_A0A8 = existing PSP word 0x0025e170 = gp-0x46f8, PS2 DAT_005ca0a8; not a new global)
#   BH_LIST_D       u16[0x30*2+1] PS2 list DAT_005bcf50 (id,flag pairs, 0xffff terminated)
#   str_Mission     "Mission\0"
#
# Scratch registers used: $at always; others only where the text says they are dead.

        .set noreorder
        .set noat

        .macro LOAD_BH reg
        lui     \reg, %hi(BH_ACTIVE)
        lw      \reg, %lo(BH_ACTIVE)(\reg)
        .endm

        .macro LOAD_MISSION reg
        lui     \reg, %hi(BH_MISSION_PTR)
        lw      \reg, %lo(BH_MISSION_PTR)(\reg)
        .endm

# ---------------------------------------------------------------------------------------------
# G01  PS2 0033b788 -> PSP 001d3fb8   (per-entry orientation/shadow of 0x34-byte pickups: skip all in BH)
#      hook 001d3fbc (2 instr)  back 001d3fc4.  t0 is tested by the original `bne t0,zero,001d4628` at 001d4004
#      (original words: 001d3fbc 10 cc 88 8c = lw t0,0x10cc(a0) ; 001d3fc0 25 38 c0 00 = move a3,a2)
stub_001d3fb8:
        lw      $t0, 0x10cc($a0)
        move    $a3, $a2
        LOAD_BH $at
        sltu    $at, $zero, $at          # at = (BH_ACTIVE != 0)
        or      $t0, $t0, $at            # force the existing early-return
        j       0x001d3fc4
        nop

# ---------------------------------------------------------------------------------------------
# G02  PS2 0024abd0 -> PSP 000f9918   (spawn/place character: return 0 in BH)
#      hook 000f9960 (2 instr) back 000f9968.  The original `bne a0,zero,000f9bb0` (return 0) at 000f9968 tests a0.
#      (orig: 000f9960 0c 02 53 8e = lw s3,0x20c(s2) ; 000f9964 00 10 64 32 = andi a0,s3,0x1000)
stub_000f9918:
        lw      $s3, 0x20c($s2)
        andi    $a0, $s3, 0x1000
        LOAD_BH $at
        sltu    $at, $zero, $at
        or      $a0, $a0, $at
        j       0x000f9968
        nop

# ---------------------------------------------------------------------------------------------
# G03  PS2 0024c0c8 -> PSP 000fab04   (init level character slots: skip in BH)
#      hook 000fab08 (2 instr) back 000fab10.  a1 is tested by `bne a1,zero,000fad48` at 000fab34 (exit).
#      (orig: 000fab08 d4 97 85 8f = lw a1,-0x682c(gp) ; 000fab0c 24 00 b4 e7 = swc1 f20,0x24(sp))
stub_000fab04:
        lw      $a1, -0x682c($gp)
        swc1    $f20, 0x24($sp)
        LOAD_BH $at
        sltu    $at, $zero, $at
        or      $a1, $a1, $at
        j       0x000fab10
        nop

# ---------------------------------------------------------------------------------------------
# G04  PS2 002d89c0 -> PSP 001704c4   (DAT_005ca0a8 vs DAT_005ca0a4)
#      hook 00170904 (replaces `li a0,1 ; b 00170c70` ; the delay-slot word at 0017090c `sw a0,-0x46fc(gp)` becomes dead)
#      back: none (both paths go to 00170c70).  a0 is dead afterwards.
#      (orig: 00170904 01 00 04 34 = li a0,1 ; 00170908 d9 00 00 10 = b 0x00170c70 ; 0017090c 04 b9 84 af = sw a0,-0x46fc(gp))
stub_001704c4:
        li      $a0, 1
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        sw      $a0, -0x46f8($gp)        # BH: PS2 sets DAT_005ca0a8 instead of DAT_005ca0a4. PSP word 0x0025e170 =
                                         # gp-0x46f8 EXISTS (zeroed by reset fn 001408b4 @001408dc, never read) -> no allocation needed
        j       0x00170c70
        nop
1:      sw      $a0, -0x46fc($gp)        # DAT_0025e16c (= PS2 005ca0a4)
        j       0x00170c70
        nop

# ---------------------------------------------------------------------------------------------
# G05/G13  PS2 00262a98 (and the same snippet inlined in 00261c48) -> PSP 0010ac90
#      hook 0010acec (2 instr) back 0010acf4.  s0 = param_1 (new level id).  a0,a1,a2 are dead (void function).
#      (orig: 0010acec 00 00 b0 8f = lw s0,0(sp) ; 0010acf0 04 00 b1 8f = lw s1,4(sp))
stub_0010ac90:
        LOAD_BH $at
        beq     $at, $zero, 9f
        nop
        LOAD_MISSION $a0
        beq     $a0, $zero, 9f
        nop
        li      $a1, 0xb0
        bne     $s0, $a1, 9f             # only when entering level 0xb0 (hub) -- PSP hub id is also 0xb0 (0010d3f4 passes 0xb0)
        nop
        lw      $a1, -0x63c8($gp)        # PTR_DAT_0025c4a0
        lw      $a1, 0x120($a1)
        li      $a2, 0x1c
        beq     $a1, $a2, 9f
        nop
        lb      $a0, 0x12($a0)           # mission index (record +0x12)
        lui     $at, %hi(BH_SELECT)
        sw      $a0, %lo(BH_SELECT)($at)
9:      lw      $s0, 0($sp)
        lw      $s1, 4($sp)
        j       0x0010acf4
        nop

# ---------------------------------------------------------------------------------------------
# G06  PS2 0027ea98 -> PSP 00127ae8 (+ outlined 00127a84)
#  (a) call-site patches: change the two `jal 0x00127a84` at 00127cbc and 00127ce8 into `jal wrap_00127a84`.
#      (orig word 00127cbc: a1 9e 04 0c ; 00127ce8: a1 9e 04 0c ; delay slots `move a0,s3` stay.)
#      On entry:  a0=level (s3 holds it too), a1=&local_20 (sp+0x20, list for puGpffff9c10), a2=&local_1c (sp+0x24)
wrap_00127a84:
        move    $t8, $ra                 # 00127a84 is a leaf routine that does not touch t8
        jal     0x00127a84
        nop
        LOAD_BH $at
        beq     $at, $zero, 8f
        nop
        li      $t0, 0x1c
        beq     $s3, $t0, 8f             # level 0x1c keeps its own list (PS2 does too)
        nop
        LOAD_MISSION $t0
        beq     $t0, $zero, 8f
        nop
        lui     $t0, %hi(BH_LIST_D)
        addiu   $t0, $t0, %lo(BH_LIST_D)
        sw      $t0, 0($a1)              # PS2: puStack_60 = &DAT_005bcf50 (list D)
        sw      $t0, 0($a2)              # PS2 tail: DAT_003f1f70 = same list when BH && mission
8:      jr      $t8
        nop
#  (b) path with iGpffffb674 != 0 (character reload): hook 00127c90 (2 instr) back 00127c98.
#      (orig: 00127c90 39 00 04 3c = lui a0,0x39 ; 00127c94 50 81 84 24 = addiu a0,a0,-0x7eb0)
stub_00127ae8_b:
        lui     $a0, 0x39
        addiu   $a0, $a0, -0x7eb0
        LOAD_BH $at
        beq     $at, $zero, 7f
        nop
        LOAD_MISSION $at
        beq     $at, $zero, 7f
        nop
        lw      $a0, 0x20($sp)           # 2nd list := 1st list (PS2: tail keeps puStack_60)
7:      j       0x00127c98
        nop

# ---------------------------------------------------------------------------------------------
# G07  PS2 0033add8 -> PSP 001d2124  (spawn/pickup of coin items: return 0 in BH)
#      hook 001d2134 (2 instr) back 001d213c.  a0 tested by `bne a0,zero,001d245c` at 001d215c.
#      (orig: 001d2134 cc 10 a4 8c = lw a0,0x10cc(a1) ; 001d2138 24 00 b1 af = sw s1,0x24(sp))
stub_001d2124:
        lw      $a0, 0x10cc($a1)
        sw      $s1, 0x24($sp)
        LOAD_BH $at
        sltu    $at, $zero, $at
        or      $a0, $a0, $at
        j       0x001d213c
        nop

# ---------------------------------------------------------------------------------------------
# G08  PS2 0033b1e8 -> PSP 001d3988  (per-frame update of collectibles: return in BH)
#      hook 001d3998 (2 instr) back 001d39a0.  a0 tested by `bne a0,zero,001d3f70` at 001d39dc.
#      (orig: 001d3998 cc 10 e4 8c = lw a0,0x10cc(a3) ; 001d399c 54 00 b4 e7 = swc1 f20,0x54(sp))
stub_001d3988:
        lw      $a0, 0x10cc($a3)
        swc1    $f20, 0x54($sp)
        LOAD_BH $at
        sltu    $at, $zero, $at
        or      $a0, $a0, $at
        j       0x001d39a0
        nop

# ---------------------------------------------------------------------------------------------
# G09a PS2 00265120 -> PSP 001149cc  "Mission" anim set (inside the per-player loop)
#      hook 00114d64 (2 instr) back 00114d6c.  a1 = DAT_0025c330 (freeplay). s5 = "Freeplay" string, used at 00114d74/00114d94.
#      (orig: 00114d64 38 9c 84 8f = lw a0,-0x63c8(gp) ; 00114d68 c8 9a 85 8f = lw a1,-0x6538(gp))
stub_001149cc_a:
        lw      $a0, -0x63c8($gp)
        lw      $a1, -0x6538($gp)
        LOAD_BH $at
        beq     $at, $zero, 6f
        nop
        bne     $a1, $zero, 6f           # freeplay wins over BH (PS2: `if (3eba40==0) { if (BH) "Mission"...} else "Freeplay"`)
        nop
        li      $a1, 1                   # enter the "Freeplay-like" block ...
        lui     $s5, %hi(str_Mission)    # ... with the name "Mission" (falls back to "party"/"GeneralParty" inside that block)
        addiu   $s5, $s5, %lo(str_Mission)
6:      j       0x00114d6c
        nop

# G09b PS2 00265120 -> PSP 001149cc  "InActive" term
#      hook 00114f18 (2 instr: `lw a0,-0x6538(gp)` / `bnel a0,zero,00114f58`; the word at 00114f20 `addiu s3,s3,1` becomes dead)
#      (orig: 00114f18 c8 9a 84 8f ; 00114f1c 0e 00 80 54)
stub_001149cc_b:
        lw      $a0, -0x6538($gp)
        LOAD_BH $at
        sltu    $at, $zero, $at
        or      $a0, $a0, $at
        beq     $a0, $zero, 5f
        nop
        addiu   $s3, $s3, 1              # what the bnel delay slot did when taken
        j       0x00114f58
        nop
5:      j       0x00114f24
        nop

# ---------------------------------------------------------------------------------------------
# G10  PS2 00281910 -> PSP 00128d14  (level music chooser: skip in BH)
#      hook 00128d94 (2 instr) back 00128d9c.  a0 is compared with s5(-1) by `bne a0,s5,001290a8` (exit).
#      (orig: 00128d94 b8 9b 84 8f = lw a0,-0x6448(gp) ; 00128d98 ff ff 15 24 = li s5,-1)
stub_00128d14:
        lw      $a0, -0x6448($gp)
        li      $s5, -1
        LOAD_BH $at
        movn    $a0, $zero, $at          # BH -> a0 = 0 != -1 -> existing branch to exit is taken
        j       0x00128d9c
        nop

# ---------------------------------------------------------------------------------------------
# G11  PS2 0030bb40 -> PSP 001a0e98  (cutscenes_start/end parser: return 0 in BH)
#      hook 001a0ef8 (2 instr) back 001a0f00.  001a0f60 = `li v0,0` + epilogue.
#      (orig: 001a0ef8 b4 af 93 af = sw s3,-0x504c(gp) ; 001a0efc 04 01 64 8e = lw a0,0x104(s3))
stub_001a0e98:
        LOAD_BH $at
        beq     $at, $zero, 4f
        nop
        j       0x001a0f60
        nop
4:      sw      $s3, -0x504c($gp)
        lw      $a0, 0x104($s3)
        j       0x001a0f00
        nop

# ---------------------------------------------------------------------------------------------
# G12  PS2 0027d908 -> PSP 0012debc  (door/barrier segment collision: in BH only segments tagged with current level)
#      hook 0012e0d8 (2 instr) back 0012e0e0.  s1 = segment base (+0x80 short = level tag), 0012e2e8 = next segment (needs a0=game struct)
#      (orig: 0012e0d8 38 9c 84 8f = lw a0,-0x63c8(gp) ; 0012e0dc 80 00 05 34 = li a1,0x80)
stub_0012debc:
        lw      $a0, -0x63c8($gp)
        LOAD_BH $at
        beq     $at, $zero, 3f
        nop
        lw      $at, 0x11c($a0)          # current level id
        lh      $a1, 0x80($s1)           # segment level tag (PS2 seg+0x1c)
        beq     $a1, $at, 3f
        nop
        j       0x0012e2e8               # skip this segment
        nop
3:      li      $a1, 0x80
        j       0x0012e0e0
        nop

# ---------------------------------------------------------------------------------------------
# G14  PS2 002b2ac8 -> PSP 0015b84c  ("Victory" sound preload)
#      hook 0015c2d0 (1 instr: `beq a0,s6,0015c2e0`; its delay-slot word `li a1,0x12` at 0015c2d4 stays and executes)
#      Every switch arm joins here with a0 = *(param_1+0x120) ; s5 = list buf, s4 = &count (used at 0015c2a8..c2c4)
#      ra is dead here (saved at 0x10b8(sp)).   "Victory" string is at Ghidra 0x00231c8c (file 0x231d00) -- verified.
#      (orig: 0015c2d0 03 00 96 10 = beq a0,s6,0x0015c2e0)
stub_0015b84c:
        LOAD_BH $at
        beq     $at, $zero, 2f
        nop
        lui     $a0, 0x23
        addiu   $a0, $a0, 0x1c8c         # "Victory"
        move    $a1, $s5
        jal     0x0015a3cc               # add-by-name helper
        move    $a2, $s4
        lw      $a0, 0x120($s2)
        li      $a1, 0x12
2:      bne     $a0, $s6, 2f
        nop
        j       0x0015c2e0               # level == 10
        nop
2:      j       0x0015c2d8               # continue with the `== 0x12` test
        nop

# ---------------------------------------------------------------------------------------------
# G15  PS2 002b1938 -> PSP 00158e10  (level title HUD) -- two hooks.
#  (a) mission name/description: hook 00159048 (2 instr) back 00159050.
#      s2=iVar7 s3=iVar9 s4=puVar10 s5=puVar11 s7=description text index, s1=-1, auStack_8d0 = sp+0x70, f12 = DAT_0025bc98 (reloaded after the call)
#      (orig: 00159048 00 63 14 46 = add.s f12,f12,f20 ; 0015904c 3c 60 18 46 = c.lt.s f12,f24)
stub_00158e10_a:
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        LOAD_MISSION $a0
        beq     $a0, $zero, 1f
        nop
        move    $s2, $zero
        move    $s3, $zero
        move    $s4, $zero
        move    $s5, $zero
        lh      $s7, 6($a0)              # description text id (PS2 mission+6)
        lh      $a1, 4($a0)              # name text id (PS2 mission+4)
        beq     $a1, $s1, 0f             # -1 -> no name
        sll     $a1, $a1, 2
        lui     $a2, 0x37
        addiu   $a2, $a2, -0x1098        # DAT_0036ef68 text pointer table
        addu    $a1, $a1, $a2
        lw      $a1, 0($a1)
        beq     $a1, $zero, 0f
        nop
        addiu   $s5, $sp, 0x70
        jal     0x000055d4               # FUN_000055d4(dst, src)
        move    $a0, $s5
0:      lwc1    $f12, -0x6bd0($gp)       # call may have clobbered f12
1:      add.s   $f12, $f12, $f20
        c.lt.s  $f12, $f24
        j       0x00159050
        nop
#  (b) description line cap (3 in BH): hook 0015942c (2 instr) back 00159434.   s5 = max lines here.
#      (orig: 0015942c 00 00 10 34 = li s0,0 ; 00159430 00 a0 80 44 = mtc1 zero,f20)
stub_00158e10_b:
        li      $s0, 0
        mtc1    $zero, $f20
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        LOAD_MISSION $at
        beq     $at, $zero, 1f
        nop
        li      $s5, 3
1:      j       0x00159434
        nop

# ---------------------------------------------------------------------------------------------
# G16  PS2 00289898 -> PSP 0013a5c4  (end of per-frame player update: call the BH win check)
#      hook 0013c298 (2 instr) back 0013c2a0.  Only exit of the function (single `jr ra` at 0013c2d8).
#      (orig: 0013c298 0c 02 b4 c7 = lwc1 f20,0x20c(sp) ; 0013c29c 10 02 b6 c7 = lwc1 f22,0x210(sp))
stub_0013a5c4:
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        LOAD_MISSION $at
        beq     $at, $zero, 1f
        nop
        jal     bh_win_check             # C: re-implementation of PS2 FUN_0036db70 (not part of this spec)
        nop
1:      lwc1    $f20, 0x20c($sp)
        lwc1    $f22, 0x210($sp)
        j       0x0013c2a0
        nop

# ---------------------------------------------------------------------------------------------
# G17  PS2 00306300 -> PSP 0019d1f8  (character list loader: BH list D / hunter-only player list)
#      hook 0019d660 (2 instr) back 0019d668.  Lists are complete here, the A-list fix-ups follow.
#      a1 = B count (loaded at 0019d658, unchanged by the C code); a0 = A count must be reloaded.
#      (orig: 0019d660 e8 b7 86 8f = lw a2,-0x4818(gp) ; 0019d664 70 02 a7 8f = lw a3,0x270(sp))
stub_0019d1f8:
        addiu   $sp, $sp, -0x20
        sw      $ra, 0x1c($sp)
        sw      $a1, 0x18($sp)
        jal     bh_post_lists            # C, draft_gates.c
        nop
        lw      $a1, 0x18($sp)
        lw      $ra, 0x1c($sp)
        addiu   $sp, $sp, 0x20
        lw      $a0, -0x4820($gp)        # A count (may have been rewritten)
        lw      $a2, -0x4818($gp)
        lw      $a3, 0x270($sp)
        j       0x0019d668
        nop

# ---------------------------------------------------------------------------------------------
# G18  PS2 002985c8 -> PSP 00143bc4  (HUD countdown text): use the mission time limit
#      hook 00144200 (2 instr) back 00144208.  a0 = level record ptr (+0x38 ushort = default limit). a0 then goes to mtc1 f12.
#      (orig: 00144200 38 00 84 94 = lhu a0,0x38(a0) ; 00144204 00 a0 80 44 = mtc1 zero,f20)
stub_00143bc4:
        lhu     $a0, 0x38($a0)
        mtc1    $zero, $f20
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        LOAD_MISSION $at
        beq     $at, $zero, 1f
        nop
        lhu     $a0, 0x10($at)           # PS2 mission+0x10 = 180 s
1:      j       0x00144208
        nop

# G19  PS2 003413e8 -> PSP 001d8cf0  (timer limit compare): per-mission limit
#      hook 001d8ec0 (2 instr) back 001d8ec8.  f12 = timer, f13 = limit (float). a1 dead.
#      (orig: 001d8ec0 a8 01 8d c4 = lwc1 f13,0x1a8(a0) ; 001d8ec4 3c 60 0d 46 = c.lt.s f12,f13)
stub_001d8cf0:
        lwc1    $f13, 0x1a8($a0)
        LOAD_BH $at
        beq     $at, $zero, 1f
        nop
        LOAD_MISSION $a1
        beq     $a1, $zero, 1f
        nop
        lh      $a1, 0x10($a1)
        mtc1    $a1, $f13
        cvt.s.w $f13, $f13
1:      c.lt.s  $f12, $f13
        j       0x001d8ec8
        nop

# G20  PS2 00247098 -> PSP 000f58e0  (clear BH_ACTIVE together with the shared flag)
#      hook 000f5fcc (2 instr: `jal 000f4844 ; li a0,0`) back 000f5fd4.
#      (orig: 000f5fcc 11 d2 03 0c = jal 0x000f4844 ; 000f5fd0 25 20 00 00 = li a0,0)
stub_000f58e0:
        lw      $at, -0x6544($gp)        # shared flag after the PSP clear logic ran
        bne     $at, $zero, 1f
        nop
        lui     $at, %hi(BH_ACTIVE)
        sw      $zero, %lo(BH_ACTIVE)($at)
1:      jal     0x000f4844
        li      $a0, 0
        j       0x000f5fd4
        nop

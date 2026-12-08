# Jedi_B fix: jb_ngp stuck at 2 (follow-up to port_jedib_hud.md)

Files to copy: `work/lsw1_levels/pending/jedib/lsw1_jedib.c` -> `work/lsw1_levels/src/lsw1_jedib.c`
(lsw1_hud.c / lsw1_hud.h / game_syms_hud.txt in pending/jedib are unchanged copies of src).
Compile-checked (zig cc, brief flags, -Wall: no warnings).

## Cause (proven from code, not a data/logic problem)
The grid/ring logic, cylinder push (jedi_b.ai2: 23 cylinders, largest r=2.3 at the origin) and jb_valid are correct;
an offline simulation gives ~77 points. The real bug is an ABI mismatch:
* the game's compiler keeps only the EVEN $f20-$f30 across calls. BOOT.BIN saves $f20 1170x, $f22 758x, $f24 510x
  ... but never $f21/$f23, yet writes $f21-$f31 unsaved in e.g. 0x5a3ac (0x5a47c-0x5a490 load $f25/$f27/$f29/$f31,
  0x5a75c writes $f21);
* clang -msingle-float treats the ODD $f21-$f31 as callee-saved too (l1j_start saves $f21/$f23/$f25 and keeps the
  grid x in $f25, the jitter constant in $f21, inner radius^2 in $f23);
* jb_ground -> bh_call -> 0x13206c -> 0x5b0e0 -> jal 0x5a3ac (at 0x5b1b8) overwrites them. After the first accepted
  centre (+1 ring point = 2) every later cell is computed with garbage and rejected.
`-mno-odd-spreg` is ignored by this clang (still allocates $f21), so it cannot be fixed by a flag.

## Fix in lsw1_jedib.c (local, self-contained)
`JB_KEEP_ODD()` = `asm volatile("" ::: "$f21","$f23","$f25","$f27","$f29","$f31")`. Every call from the file that can
reach game code goes through a noinline wrapper that ends with it, so clang saves/restores the odd registers in the
wrapper prologue/epilogue: jb_bhcall (replaces bh_call via #define), and wrappers for l1_spawn_ai, l1_type_id,
l1_locator, l1_char_find, l1_end_area, l1_find_specials, GAMEL1_remove_spawned/_reveal/_special_obj/_var_get,
l1_hud_hearts/_icons. Checked in the object: only the wrappers call outside the file; l1j_start/l1j_frame/jb_generic
now only call local code. No gameplay change. The noinline marks of the lead are kept; no new game-address lui.

## Same bug elsewhere (recommendation, not applied)
Any clang code that holds a float across a game call is at risk (e.g. lsw1_hud.c l1h_rescue_row keeps $f21 across
GAMEL1_var_get/bh_call). Global fix for bh_call paths, tools/rt/bh_abi.c:
```
-        "addiu $29,$29,-48\n sw $31,44($29)\n sw $16,40($29)\n sw $17,36($29)\n"
+        "addiu $29,$29,-80\n sw $31,76($29)\n sw $16,72($29)\n sw $17,68($29)\n"
+        "swc1 $f21,40($29)\n swc1 $f23,44($29)\n swc1 $f25,48($29)\n swc1 $f27,52($29)\n swc1 $f29,56($29)\n swc1 $f31,60($29)\n"
 ...
-        "move $29,$17\n lw $17,36($29)\n lw $16,40($29)\n lw $31,44($29)\n jr $31\n addiu $29,$29,48\n"
+        "move $29,$17\n"
+        "lwc1 $f21,40($29)\n lwc1 $f23,44($29)\n lwc1 $f25,48($29)\n lwc1 $f27,52($29)\n lwc1 $f29,56($29)\n lwc1 $f31,60($29)\n"
+        "lw $17,68($29)\n lw $16,72($29)\n lw $31,76($29)\n jr $31\n addiu $29,$29,80\n"
```
Direct (<=4 int arg) extern game calls need the same (e.g. inject.py emitting a save-odd veneer per game symbol, or
the JB_KEEP_ODD wrapper pattern). With both in place the jedib wrappers become redundant but harmless.

## Nav-cell check: not ported (reason)
LSW1 0x2480d0 also requires 0x20f038(ter, pos, loc+0x20, 0, 0xff) to set info+0xc bit 0x10000. The PSP equivalent
0xd79e4(ter, chr, locstruct, n, x) is char-bound: it reads chr+0x64/+0x6c..+0x74/+0xbc/+0x20c and a ~0x16c-byte
loc state (+0x10c, +0x13c, +0x140, +0x148, +0x14a result bits, +0x168) via 0xd5f18/0xd61bc/0xd69d0, all UNVERIFIED.
A faithful port needs a fake char + 0x20e6d8's capsule math (~300 lines) on unverified offsets. It can only REMOVE
points (never cause ngp == 2); all Jedi_B points lie inside r=8 on the arena floor. Left out; can follow if wanted.

## Story Luminara / Shaak Ti
LSW1 (0x249c40 frame, 0x248c40 on-dead) gives, in story only (not free play), the first ring point needing a type
Luminara, the next Shaak Ti, once each per init (flags 0x556da0), as AI background chars regardless of the party.
The port already does exactly this (jb_pick_type, jb_story_lum); unchanged.

## Memory-only test (UNVERIFIED until run)
Enter Jedi_B, read jb_ngp (blob_symbols.txt): expect ~70-80 (offline sim 77; exact value depends on ground y and
cylinder pushes), not 2. Read jb_gp_[i].pos (stride 0x60): all x^2+z^2 < 64, centres (flags&2 == 0) > 9.
Then background chars appear as the camera turns (count chars with C_TYPE = bob / Geonosian ids).

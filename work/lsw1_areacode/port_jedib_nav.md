# Jedi_B nav-cell check (LSW1 0x2480d0 -> 0x20f038 -> 0x20e6d8), ported

Files to copy (pending -> src):
* `work/lsw1_levels/pending/jedib/lsw1_jedib.c` -> `work/lsw1_levels/src/lsw1_jedib.c` (based on the current src copy, no
  JB wrappers / no odd-register asm)
* `work/lsw1_levels/pending/jedib/game_syms_hud.txt` -> `work/lsw1_levels/src/game_syms_hud.txt` (adds one line:
  `GAMEL1H_nav_link 0x000d8a20`)
Compile-checked with the full inject.py CFLAGS (incl. +nooddspreg, -Wall): no warnings, no odd FP registers used.

## Why 0xd79e4 is not used (offsets proven, but it is a different function)
From BOOT.BIN code: 0xd79e4(ter, chr, ls, n, x) is the PSP char-based nav locator. The spawn 0x1b45e8 calls it with
ls = chr+0x2b8. It reads chr +0x6c pos (through 0xd61bc), +0x20c bit 0x80 and, in 0xd69d0, chr +0x64, +0xbc
(radius) and +0x74. Its loc state is: ls+0x13c nav info (0x18 bytes), +0x109, +0x10c type, +0x168, +0x1d4. Before the
cell scan it returns early when chr+0x20c bit 0x80 is clear and any of (+0x168 != 0, +0x109 != 0, x == 0) holds. Its
per-link test is 0xd69d0, which uses the char's radius and type masks.
LSW1 0x20f038 has none of this: no char, radius 0, type 0xff (no masks), no early-outs. A fake char would change the
result, so it would not be faithful.

## What is used: PSP 0xd8a20 = LSW1 0x20e6d8 (proven)
* Same capsule math, line for line: the cell +0x10 radius - r vs constant, the side bit, the lazy cell init
  (0x20e278 = 0xd63fc), roty by -link yaw, the link length +0x1c, the y band +0x18/+0x20 and the hit writes.
* Same call shape: PSP 0xd9908 calls `0xd8a20(0, ter, cell+4, nav, link, 1, link, type, slot, 0, 1)`, exactly as
  LSW1 0x20f8f8 calls `0x20e6d8(0, ter, cell+4, nav, link, 1, link, type, slot)`.
* Register and stack ABI confirmed from the 0xd8a20 prologue: `lw s0,0x90(sp)` = info and `lw t0,0x94(sp)` = dedupe
  flag; f12 = radius; a0-a3 / t0-t3 as in the table in the source comment.
* Layout differences (all proven):

| Field | LSW1 | PSP |
|---|---|---|
| link cell indices | link[0]/[1] | link +0x10/+0x11 |
| link yaw | +0x14 | +0x12 |
| cells | nav +0x78 | nav +0x7c (+0x78 is now the stamp byte, see 0xd5e60) |

* Dedupe: LSW1 passes a cleared 0x1fe0-byte visited-link bitset; the PSP replaced it with the stamp. The port keeps
  LSW1's bitset in C (static 0x2000 bytes, cleared per query) and calls 0xd8a20 with the stamp flag 0. This gives the
  same semantics and does not touch the game's nav stamps.

0x20f038 itself is ported in C (jb_navloc):
* clear the hit flag;
* ter +0xc header (first byte != 0), nav = header +8 (both proven by 0xd79e4);
* first the cached link, then its two cells' links, then a round-robin over min(nav+0x10, 0xff) cells from
  info+0xc (cell +0x28 count, +0x30 list; proven by 0xd79e4 and 0xd5e60).

Info layout (locator +0x20) is the same on both:

| Offset | Field |
|---|---|
| +0 | nav |
| +4 | link |
| +8 | side byte |
| +0xc | u16 cell index |
| +0xe | flags; bit 0 = on nav (LSW1 u32 +0xc bit 0x10000) |

This is proven by the d8a20 writes, the d79e4 ls+0x13c.. use and the spawn's d5f18/d61bc reading locinfo [0], [1], +8.

## Behaviour changes (all LSW1-faithful)
1. jb_valid (0x2480d0): after the ground snap it calls the nav locate and accepts the point only if bit 0 of the flags
   at info +0xe is set. pos/yaw are written only then.
2. The generic spawn now passes locinfo = point loc+0x20, as LSW1 does (`t0 = rec+0x3c`; rec loc at +0x1c). It was 0
   before because the info was empty. The spawn copies it into chr+0x2b8 via 0xd5f18/0xd61bc. t2 stays PSP 0
   (= LSW1 1, polarity proven earlier).

## Memory-only tests
1. Enter Jedi_B and read `jb_ngp`. Expect > 2 and <= the count without the nav check, which you can see by reading
   the current src build. If it reads 0: read *(area+0x26c)+0xc -> header and check that header[0] != 0 and
   header+8 != 0 (nav missing).
2. For several i, look at `jb_gp_` record i (stride 0x60, loc at +0x1c, so info = rec+0x3c):
   - +0x3c == header+8 (nav);
   - +0x40 is non-zero (link);
   - u16 at +0x4a has bit 0 set.
3. When a generic char spawns (find a char whose locator pointer == &rec+0x1c):
   - chr+0x2b8+0x13c == the same nav;
   - chr+0x2b8+0x140 == that link, or a neighbour after 0xd79e4 runs.
4. Count spawned generic chars over a few camera turns (C_TYPE = bob / Geonosian ids): the background battle is present.

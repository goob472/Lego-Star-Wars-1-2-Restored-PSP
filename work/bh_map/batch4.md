# batch4: BH diff for 7 functions

Conventions: PS2 `DAT_005f5518` = BH flag (1 = mission running, 2 = mission finished/timed; set by PS2 0036dea8 (=1, also sets `DAT_005f5514 = &DAT_003f8470 + idx*0xc`, resets timer 0x5f5530) and 0036db70 (=2)). `DAT_005f5514` = pointer to current BH mission record (byte `+0x12` = mission index). `DAT_005f5530` = BH mission timer (float).
General struct facts seen in this batch: the character/actor struct offsets are the SAME on both builds (0xc4c, 0xd7d, 0xf22, 0x3c0, 0xf04, 0x2b8 ...). The 64-bit PS2 flag words are just two 32-bit halves on PSP at the same address (PS2 `+0x208 >> 0x27 & 1` = PSP `+0x20c & 0x80`; PS2 `+0x208 >>0x2c &1` = PSP `+0x20c & 0x1000`; PS2 `+0xd50 >>0x2e` = PSP `+0xd54 & 0x4000`). What differs: level table stride (PS2 0x6c, PSP 0x70), level-struct pointer table stride (PS2 0x1b*4, PSP 0x1c*4), global struct `PTR_DAT_003f1f94`/`iGpffff9c38` field `+0x274` (PS2) vs `+0x26c` (PSP), +0x1150 vs +0x1148, `param_1+0x10d4` (PS2) vs `+0x10cc` (PSP), `+0x1ac` vs `+0x1b8` (vehicle_things loader result), ushort at `+0x137a` (PSP) = high half of PS2 dword `+0x1378`.
Gp-relative PSP globals: `iGpffff9ac0` = PS2 `DAT_003eba38`, `iGpffff9ac8` = PS2 `DAT_003eba40`, `iGpffff9bb4` = `DAT_003f1228`, `iGpffff9979c` (written `iGpffff979c`) = `DAT_003e4b3c`.

## PS2 0029d4d8 -> PSP 001475cc
**Match:** func_map graph:callees 0.93. Confirmed (high, ~95%): same prologue (clear 0x118-byte block, clear 0x1c block, two init calls 002587b8/000f9cf8, loop over 2 players copying `+0xf22`, `+0x744`), same chain of mode blocks (`!=0` flag at 2939 = PSP 3b31 arcade-type block, then the BH block, then `DAT_003f293b` block = PSP `DAT_00253b33`, then normal level-end), same screen-entry opcodes (0x1a, 0x16, 9, 10, 0xb, 0xc, 0xff), same end constants (`DAT_003f2288/228c = 0x1e5` = PSP `DAT_00253534/30 = 0x1e5`). PSP is 4904 B vs 5836 B.

**Flag uses:** `DAT_005f5518` is read once, then copied into a struct field:
- PS2 l.72: `DAT_003f2940 = (char)DAT_005f5518;` (struct base 0x3f2898, offset 0xa8). PSP l.72: `DAT_00253b38 = 0;` (struct base 0x253a90, offset 0xa8). So the PSP stores constant 0 in the BH slot and NEVER reads `DAT_00253b38` again (dead field). PS2 reads `003f2940` in 0029d4d8, 002a3390 (l.210, `==2`), 002a6e20 (l.8, 12, 43).
- PS2 l.290: `if (DAT_003f2940 != '\0') { ... }` = the BH results-screen block (sits between the `DAT_003f2939` block and the `DAT_003f293b` block). In BH mode: sets `DAT_003f28f8/28fc = *DAT_003f289c` (running stud/score total), `DAT_003f28ec = DAT_005f5530` (BH timer instead of normal level timer `DAT_005e90f8`); if flag==2 (mission completed): first-time flag `DAT_005bba14[mission]` -> awards `DAT_005bb9e0 += 2`, `DAT_005bb9e2 += 1`, popup id `DAT_003f2990 = 0x31`, and computes a time bonus `(par - timer) * 0x96` from `DAT_003f8480[mission*0x18]` via `FUN_0029cfc0(0x3f28fc, bonus,0)`. Then queues screen entries 0x1a(first-time), 0x16 (if new-item count rose), 9,10,0xb,0xc,0xff, sets `DAT_003f2b04=1`, `DAT_003f2288/228c=0x1e5`, `DAT_005ca194=1`, returns early.
- PSP equivalent: the block at l.254 `if (DAT_00253b37 != '\0') {` (between PSP's `DAT_00253b33`... NOTE the PSP block sits AFTER the `DAT_00253b31` block and AFTER the `DAT_00253b33` block, order differs slightly). It is structurally the PS2 BH block: `DAT_00253ae4 = DAT_00384668` (timer), `DAT_00253af0 = *DAT_00253a94`, `if (DAT_00253b37 == 2) { ... DAT_0036ec50 += 2; DAT_0036ec52 += 1; DAT_00253b88 = 0x32; ... FUN_0013dc30(&DAT_00253af4,...) }`, `FUN_00146700(&DAT_00253a90,0x1a,bVar16)`, 0x16, 9, 10, 0xb, 0xc, then `DAT_00253534/30 = 0x1e5`. IMPORTANT: its flag is `DAT_00253b37 = (char)uGpffff9abc` (l.73, field offset 0xa7 = PS2 `DAT_003f293f`, which PS2 sets to 0 and only reads in 002a6e20), NOT a constant 0. So the PSP did not delete this block; it re-sourced it from `iGpffff9abc`. Differences from PS2: indexes the per-LEVEL table `DAT_0036ea27[level*0xc]` and par time `DAT_00252414[level*0x38 ushort]` (PS2 uses BH mission index `*(char*)(DAT_005f5514+0x12)`, `DAT_005bba14[]`, `DAT_003f8480[idx*0x18]`, timer `DAT_005f5530`); popup id 0x32 vs 0x31; extra PSP-only part copying a ushort icon list from `PTR_DAT_00252404[level*0x1c]` into `DAT_002c0948` and queuing entries 5 and 6 (PS2 has none); no `DAT_003f2b04=1`, no `DAT_003f2aec/2af0` writes.
- PS2 BH block tail (l.~250): when `DAT_003f298c != -1` etc. it returns early, same as PSP's end of block. No other `DAT_005f5518` use in this function.
- Where to restore: in PSP change l.72 `DAT_00253b38 = 0;` back to a real flag copy and give the block at l.254 a PS2-style condition; or, if `iGpffff9abc` is meant to be the BH flag (see below), nothing in this function needs re-adding apart from using the PS2 mission-index/timer/par-time sources instead of the per-level ones.

**BH-only callees/globals:** `DAT_005f5514` (mission record, no PSP match), `DAT_005f5530` (BH timer; PSP analogue of the *display* timer is `DAT_00384668`, PS2's normal timer is `DAT_005e90f8` = PSP `DAT_003707a0`), `DAT_005bba14` (BH mission completed flags; "no PSP match", PSP uses `DAT_0036ea27` per level), `DAT_003f8480` (BH mission par-time table, stride 0x18; "no PSP match"), `DAT_003f8470` (mission table), `DAT_003f2990` (popup id; PSP `DAT_00253b88`), `FUN_0029cfc0` (add/store 64-bit value; no func_map row; PSP `FUN_0013dc30` has the same call shape, unconfirmed), `FUN_00264698` (PSP 00110338 per map; also called in non-BH path). Struct: results struct base 0x3f2898 / 0x253a90 same internal offsets (0xa8 BH slot, 0xa7 extra slot).

**Class:** `logic` (real BH results/bonus code). The PSP still contains a near-copy of it keyed on `iGpffff9abc`.

## PS2 0033b788 -> PSP 001d3fb8
**Match:** func_map graph:callees 0.97. Confirmed (high): same signature `(param_1, float* entries stride 0x34, count)`, same radius constants (50.0 for level 0xf, 32.0 for 0x91, default global), same per-entry gate set (types 3/4/5/9, `+0x2e`, `+0x2d & 4`, `+0x2a` index table), same distance test vs 25.0 and the drop-shadow call (`FUN_0016b8e0` = PSP `FUN_0002ee18`), same rotation by `+0x24` ushort.

**Flag uses:** one.
- PS2 l.53: `if (((*(int *)(param_1 + 0x10d4) == 0) && (param_3 != 0)) && (DAT_005f5518 == 0)) { ...whole body... }`. In BH mode the entire function (per-entry orientation/ground sampling + shadow for these 0x34-byte objects) is skipped.
- PSP l.~49-53: `if (*(int *)(param_1 + 0x10cc) != 0) { return; } if (param_3 == 0) { return; }` is exactly the same two checks without the BH term. The removed term would be `|| DAT_005f5518 != 0` on the `return` (i.e. a third early return after `if (param_3 == 0) return;`).
- Not the same as a flag: PSP additionally has `iGpffff9abc` checks inside the loop (`if (iGpffff9abc == 0) { if (type != 9) ...} else if (type == 9) ...`), i.e. when `iGpffff9abc != 0` ONLY type-9 entries are processed. PS2 has no equivalent (type 9 is always excluded there, and BH skips everything). Unclear what type 9 is; it is PSP-only logic (also in 001d3988 = PS2 0033b1e8).

**BH-only callees/globals:** none.

**Class:** `gate`.

## PS2 002d89c0 -> PSP 001704c4
**Match:** func_map strings 0.96 (HatOn, Hunter_Granted, Trooper_Granted, TC14_VLA, R2D2_VLA, TC14_VLN). Confirmed (high). Callees map: 002d8700->00169dec, 001113a0->0000e474/001f6b9c, 0021f468->000e2434, 00258828->000fb7fc, 00258868->000fb838, 002e8e28->00170480, 0031a540->001b0670, 00290020->00133b80, 001ee658->0009c9fc (sound/anim name call), 0021c1c0->000e1b98.

**Flag uses:** one.
- PS2 l.~196-208, in the "VLA/VLN done" tail when timer `+0xc4c <= 0` and the actor has flag `+0x208>>0x27&1`:
  ```
  if ((uVar7 & 0xc) == 0) { if (!(uVar7 & 0x1000)) { if (uVar7 & 0x10000) DAT_005ca0b0 = 1; } else DAT_005ca0ac = 1; }
  else if (DAT_005f5518 == 0) { DAT_005ca0a4 = 1; } else { DAT_005ca0a8 = 1; }
  ```
  In BH mode, interacting with a target whose `+0x70 & 0xc` (R2D2/protocol-droid-type use points) sets `DAT_005ca0a8` instead of `DAT_005ca0a4`. Consumers: PS2 00299838 (=PSP 001444e0 per map): `DAT_005ca0a8` is tested at l.65 (it marks a bit in `DAT_005bb9d4` bitfield for the current object, otherwise calls `FUN_00299660` when `DAT_005cc9a0`) while `DAT_005ca0a4` is tested at l.494 in the `*(PTR+0x11c)==0xb0` (hub/bounty-hunter select level) path, and 002eb740 l.70. Reset in 00299420.
- PSP l.~165-185: same code but flattened:
  ```
  else { DAT_0025e16c = 1; }   // follows: if ((uVar6 & 0xc) == 0) { if (...&0x1000==0){ if(&0x10000) DAT_0025e178=1;} else DAT_0025e174=1; }
  ```
  So the PSP always sets `DAT_0025e16c` (= PS2 `005ca0a4`). The BH variant is simply gone; the removed code is `else if (BH != 0) DAT_0025e170 = 1;` (PS2 `005ca0a8` would sit at 0x25e170, between 0x25e16c and 0x25e174; no PSP symbol there = no PSP match).

**BH-only callees/globals:** `DAT_005ca0a8` (no PSP match; PSP address 0x25e170 expected but unused); its consumer branch in 00299838/001444e0 (outside this batch).

**Class:** `gate`.

## PS2 0027ea98 -> PSP 00127ae8
**Match:** func_map strings 0.88 (stuff\vehicle_things.gsc, stuff\icons\starwars_icons_all.gsc). Confirmed (high). In the PSP the table-selection part has been outlined into `FUN_00127a84(level, &list_a, &list_b)` (100 B, no PS2 row in func_map because PS2 inlined it). Table equivalents: PS2 `DAT_005bcdc0` = PSP `DAT_00388150` (normal character list), `DAT_005bcc58` = `DAT_00381a70` (free-play list), `DAT_005b9d20` = `DAT_00381a30`, `DAT_005bcd80/84` = `DAT_00388128/2c`. Outputs: `DAT_003f1f6c/003f1f70` = `puGpffff9c10/9c14`.

**Flag uses:** four (all choose a different character list in BH mode); PS2 table `DAT_005bcf50` is built by 00306300 (l.60, 97, 113, 278, 328: "bounty hunter" character list filled from `*DAT_005f5514` mission data, max 0x30 entries).
1. PS2 l.42 (current level == -1): `if (DAT_003eba40 == 0) { if (DAT_005f5518 == 0) puStack_60 = &DAT_005bcdc0; else puStack_60 = &DAT_005bcf50; } else puStack_60 = &DAT_005bcc58;`
2. PS2 l.63 (level != -1, != previous, != 0x1c): same pattern: `... if (DAT_005f5518 == 0) puStack_60 = &DAT_005bcdc0; else puStack_60 = &DAT_005bcf50;`
3. PS2 l.78 (fall-through for both): `if (DAT_005f5518 == 0) puStack_5c = &DAT_005bcdc0; else puStack_60 = &DAT_005bcf50;` (in BH mode the second list is not set here, `puStack_60` is forced to the BH list).
4. PS2 l.96 (tail): `if ((DAT_005f5518 == 0) || (DAT_005f5514 == 0)) puStack_60 = puStack_5c; if (puStack_60 != 0) DAT_003f1f70 = puStack_60;` In BH mode with a mission record, the list used for `DAT_003f1f70` stays the BH list; otherwise the second (normal) list.
- PSP: `FUN_00127a84` does `*param_2 = (iGpffff9ac8 == 0) ? &DAT_00388150 : &DAT_00381a70; *param_3 = &DAT_00388150;` (0x1c -> `&DAT_00381a30` for both). The BH alternative would replace `&DAT_00388150` in `*param_2` (cases 1-3) with `&DAT_005bcf50`-equivalent, i.e. `(BH==0) ? 388150 : bh_list`; the tail in 00127ae8 `if (local_1c != 0) puGpffff9c14 = local_1c;` would become the PS2 `if (BH==0 || mission==0) local_20 = local_1c;` before the `puGpffff9c14` store. No trace of `DAT_005f5514`/`DAT_005bcf50`.
- Not BH: `DAT_003eba40` handling is equal in both.

**BH-only callees/globals:** `DAT_005bcf50` (BH character list, no PSP match; its builder 00306300 -> PSP map exists? not checked in this batch), `DAT_005f5514`. Other differences: vehicle_things loader result struct `+0x1ac` (PS2) vs `+0x1b8` (PSP); PS2 alignment `+0x3f & ~0x3f` vs PSP `+3 & ~3` for the vehicle file.

**Class:** `gate` (only picks a pointer to a different table; the table content lives elsewhere).

## PS2 00262a98 -> PSP 0010ac90
**Match:** func_map graph:callees 0.83. Confirmed (high): same first block (`DAT_005bcd30/2c` = PSP `DAT_0025def0/e0` set to 1), same helper (00281f30 = 00126830), same stores (`DAT_003ea138=1` = `DAT_0025c25c`, `DAT_003f122c=param_1` = `DAT_0025c420`), same `DAT_003eba3c` -> `DAT_003f2aec` copy (PSP `DAT_0025c32c` -> `DAT_0025c89c`).

**Flag uses:** one.
- PS2 l.12-16:
  ```
  if ((DAT_003eba38 == 0) || (state(+0x120) == 0x1c)) {
    if ((DAT_005f5518 != 0) && (((DAT_005f5514 != 0 && (param_1 == 0xb0)) && (state != 0x1c))))
      DAT_003f2af0 = (int)*(char *)(DAT_005f5514 + 0x12);
  } else { DAT_003f2aec = DAT_003eba3c; }
  ```
  In BH mode, when the level being entered is 0xb0 (the BH hub/mission-select level) and there is a current mission record, it stores the mission index into `DAT_003f2af0` (selection to return to; read at PS2 0027c468 l.106, reset to -1 at l.178; also set in 00261c48 l.47 and 002a6e20 l.44).
- PSP l.9-11: `if ((DAT_0025c328 != 0) && (state != 0x1c)) { DAT_0025c89c = DAT_0025c32c; }` = only the `else` branch, simplified. The removed code would be the whole `if (eba38==0 || state==0x1c) { BH-store }` part inserted before this `if`, writing `DAT_0025c8a0` (PS2 `3f2af0` would sit right after `0x25c89c`; no symbol exists in PSP).

**BH-only callees/globals:** `DAT_003f2af0` (no PSP match; PSP 0x25c8a0 unreferenced), `DAT_005f5514`.

**Class:** `gate`.

## PS2 0024abd0 -> PSP 000f9918
**Match:** func_map graph:callees 0.97. Confirmed (high). Callee map: 0032e590 -> 001b4f60 (PSP map row is `0010e1c0 -> 001b4f60`; 0032e590->001208d4 in func_map looks wrong; PSP and PS2 bodies are the same "call function pointer, return `*result`" shape, so 001b4f60 is right), 00222e70->000cbc24, 00230900->000d79e4, 002498c0->000f8610, 0024c308->000f92d8, 00289340->00139b8c. PS2's inline ground-snap block (`+0x22c != 2e+06` ...) = PSP `FUN_000f87dc(iVar2,0)` = PS2 `00257ea0` (map graph:callees 0.88).

**Flag uses:** one.
- PS2 l.22: inside `if (!(+0x208>>0x2c & 1))` (not already spawned): `lVar4 = 0; if (DAT_005f5518 == 0) { ...spawn body: if +0x3c0 == -1 -> mark spawned, copy position param_2 into all position slots, ground-snap, else FUN_0024c308; FUN_00289340(lVar3); lVar4 = lVar3; }`. In BH mode this function returns 0 and does nothing at all: it does not spawn/place/init the character (the BH mission spawns its characters through its own path).
- PSP l.~15-20: after `if ((param_1 == 0) || (iVar2 = FUN_001b4f60(...)) == 0) || (*(uint*)(iVar2+0x20c) & 0x1000) != 0) { return 0; }` the body continues directly with `if (iGpffff9ac8 == 0) cVar1 = ...`. The BH check sits right there: `if (BH != 0) return 0;` before the `iGpffff9ac8` test (i.e. as an extra term in that first early-return condition).

**BH-only callees/globals:** none.

**Class:** `gate`.

## PS2 0024c0c8 -> PSP 000fab04
**Match:** func_map graph:callers 0.92. Confirmed (high): same loop over `param_1+0x10` entries of stride 0xa4 at `+0x14`, same per-slot flag/bit logic (PS2 `uVar2 >> lVar7 & 1` = PSP `FUN_002157a8(DAT_0024a5c0,...)` 64-bit helper), same character setup (`+0x3c0`, `+0xf04`, `+0x3e0/3e4/44c`, `+0xf39`), same trailing `+0x1378 & 0xfffeffff` (= PSP `+0x137a & 0xfffe`). Callees: 0024cfc8 -> 000fa5d0, 00235c98 -> 000d3f54, 0022cca8 -> 000d3fd8.

**Flag uses:** one.
- PS2 l.17: `if (((DAT_003e4b74 == 0) && (DAT_005f5518 == 0)) && (param_1 != 0)) { ...whole body... }`. In BH mode the level's character slots (spawn/assign the characters defined by the level data) are not initialised at all.
- PSP l.~19: `if ((DAT_0025c03c == 0) && (param_1 != 0)) {` (`DAT_0025c03c` = PS2 `DAT_003e4b74`). The BH term would be added there: `&& (BH == 0)`. Nothing else is different structurally.

**BH-only callees/globals:** none.

**Class:** `gate`.

## Summary
- All 7 PSP candidates are the correct functions (very high confidence; 0027ea98/00127ae8 needs the outlined helper `FUN_00127a84` as the inline part; 0024abd0 callee 0032e590 maps to PSP 001b4f60 although func_map lists 001208d4).
- Pure gates (simple `BH == 0` terms missing in PSP): 0033b788 (whole function skipped), 0024abd0 (returns 0 before spawning), 0024c0c8 (skips slot setup), 002d89c0 (`005ca0a8` vs `005ca0a4` set, PSP always sets the non-BH one), 00262a98 (store of mission index into `003f2af0` for level 0xb0), 0027ea98 (selects BH character table `005bcf50` instead of `005bcdc0` in 3 places + tail).
- Only 0029d4d8 has real BH logic (results screen with par time/timer `005f5530`, mission table `003f8480`, completion flags `005bba14`). Key finding: the PSP did NOT delete that block: it is at l.254 of 001475cc and is keyed on `iGpffff9abc` (which is also checked in 001d3fb8, 001d3988, 00143bc4, and set to 4 in 00125d3c when entering level 0xb0, same level that PS2 treats as the BH hub). `iGpffff9abc` is never set non-zero anywhere in the PSP dumps (only 00125d3c rewrites it to 4 if already non-zero), so that code is dead. It may be the renamed BH flag but it uses per-level tables instead of BH mission tables (unclear whether PS2 `005f5518` and PSP `iGpffff9abc` are the same variable, the semantic is similar but the PSP checks differ, e.g. type-9 only filter in 001d3fb8).
- The PSP BH slot `DAT_00253b38` (PS2 `003f2940`) is hard-coded to 0 and never read.

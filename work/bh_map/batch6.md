# batch6: PS2 00306300, 0033a558, 002985c8 (+ flag set/data table)

Global map used below (confirmed by identical functions on both sides, see last section):
PS2 `DAT_005f5518` (BH flag) = PSP `DAT_0025c324` (gp-relative `iGpffff9abc`, gp = 0x262868).
PS2 `DAT_005f5530` (mission timer) = PSP `DAT_00384668`. PS2 `DAT_003eba38` = PSP `DAT_0025c328` (unclear what it means, same role in both).
Big finding: the PSP still has the flag and its 1/2/3 state machine (FUN_00110730 sets 1, FUN_00110764(n) sets n, plus PSP FUN_0010edc8 / 001444e0 / 00142f40 test it). What the PSP lacks is the mission record pointer (`DAT_005f5514`), the 10-entry mission table, the hunter pool list (`DAT_005f5510`/`0x5f5520`), the 4th character list (`DAT_005bcf4c/50`) and the target-icon HUD.

## PS2 00306300 -> PSP 0019d1f8
**Match:** Same function (level .txt loader: builds path "levels\..." , strips comments, parses `characters_start/_end` with `character="..",player|resident|cutscene`, then `streaming_start/_end`). Strings match (PSP has 3 extra "levels\" copies, same code). func_map: strings 0.83. Confidence: high (about 95%). PSP replaced the inline character-name search with helpers (FUN_00191fa8 token reader, FUN_00192068 name -> id, FUN_001923b0 comment strip, FUN_0011735c streaming name lookup).

**Flag uses** (4 places, all in the character-list part; none in the streaming part):
1. Start, after the list resets: PS2 shuffles the BH hunter pool and appends it:
   `FUN_0010c9c0(local,0x5f5520,0x10); if (2 < DAT_005f5510) { n=DAT_005f5510*3; do { swap local[rand/..] with local[(a+b)%DAT_005f5510] } while(--n) }` (random Fisher-like shuffle using FUN_0026a5b8 = rand).
   Then `iVar20 = DAT_005f5518; for each id in pool: if (DAT_005bcf4c<0x30) { DAT_005bcf50[n]=id; flag=1 (list D) } if (iVar20 != 0 && DAT_005bcd7c < 8) { DAT_005bcd80[n]=id; flag=1 (list A, "player" list) }`.
   Meaning: every hunter in the pool is added to the free-play/D list; in BH mode they are also made the playable (player) characters, in random order.
   PSP: nothing. PSP function starts with only `iGpffffb7e0=0; DAT_00388128=-1; ... iGpffffb858=0; iGpffffb9a0=-1;` then goes straight to path building (`iGpffffb9a0 = (short)(&DAT_00252448)[param_1*0x38]` = PS2 `DAT_005cc3bc = (short)(&DAT_003f12b8)[idx*0x36]`, same).
2. Right after that: `if ((DAT_005f5518 != 0) && (DAT_005f5514 != 0) && (DAT_005bcf4c < 0x30)) { DAT_005bcf50[n] = *DAT_005f5514; flag=1 }` = add the mission's own hunter (first short of the mission record) to list D. PSP: no trace (nothing between the list init and `FUN_000050ac(auStack_2b0,"levels\\")`).
3. In the `,player` branch: `if ((DAT_005f5518 == 0) && (DAT_005bcd7c < 8)) { DAT_005bcd80[DAT_005bcd7c*2]=id; ...=1; }` = in BH mode the level file's `,player` characters are NOT added to the player list (the BH hunter replaces them). PSP equivalent is the same branch with no flag test: `if (iGpffffb7e0 < 8) { local_4c[iVar4]=uVar3; iGpffffb7e0++; (local_4c+iVar4)[1]=1; }` right after `if (iVar9 == iVar4)` (`,player` match). Easy re-insert: `&& flag==0`.
4. Nothing else. (The `DAT_005f5518` reads at 89/109/247 in the PS2 dump are exactly 1-3 above.)

**Other PS2/PSP differences in this function (list D):** PS2 keeps 4 lists: A `DAT_005bcd7c/80` (cap 8, player), B `005bcdbc/c0` (cap 0x30, all), C `005bce84/88` (resident), D `005bcf4c/50` (resident + BH pool, cap 0x30). In PSP `,resident` writes B and C; PS2 writes B, C and D (`DAT_005bcf50`, flag=1). PSP has only A, B, C (`iGpffffb7e0/00388128`, `iGpffffb7e4/00388150`, `iGpffffb7e8/00388218`). So list D itself is gone in PSP; its consumer in PS2 is FUN_0027ea98 -> PSP 00127ae8 (picks `&DAT_005bcf50` instead of `&DAT_005bcdc0` when flag != 0; PSP companion 00127a84 never selects a D list). Also `,resident` PS2 cap for D mirrors PSP none. Final copy of A into `DAT_005bcda8` (PSP `DAT_00383888`) is the same on both.

**BH-only callees/globals:**
- `DAT_005f5510` (pool count) and `DAT_005f5520[]` (pool, 16 bytes = up to 8 shorts; local copy via FUN_0010c9c0 = memcpy): built by FUN_0027e590 (loop over 0xf0 characters: `(DAT_003e4db4[..] & 0x1000000) != 0 && model != -1 && type != 4`; i.e. characters with a "bounty hunter" bit). FUN_0027e590 -> PSP 00127644 (func_map 0.77) but the PSP copy has **no** `0x1000000` loop, so the pool build is gone.
- `DAT_005f5514` (mission record pointer, see last section). No PSP global.
- `DAT_005bcf4c`, `DAT_005bcf50` list D. No PSP global.
- FUN_0026a5b8 (rand) -> no explicit PSP match checked; FUN_0010c9c0 (memcpy) -> PSP `FUN_0000e...` not checked, unclear.
- FUN_0036dd38 (loops pool, true if all unlocked via FUN_00256730): func_map points to PSP 0001673c, which is a **wrong** match (different code). No PSP match.

**Struct offsets that differ:** level record stride PS2 0x6c (`idx*0x1b` pointers / `0x36` shorts) vs PSP 0x70 (`0x1c`/`0x38`). Character table entry stride 0x48 (PS2, inline search) - PSP hidden in helper.
**Class:** `logic` (shuffle/pool insertion is real BH behaviour; two small flag gates).

## PS2 0033a558 -> PSP 001d01b0
**Match:** Same function (coin/stud pickup "PickupCoinB"/"PickupCoin" spawn). func_map strings 0.93; same strings, same call shape (coin sound FUN_001ee658 -> 0009c9fc, particle spawn FUN_00293260 -> 0013e41c, volume FUN_00258868 -> 000fb838). Confidence: very high.

**Flag uses:** exactly one, and **the PSP still has it**:
- PS2: `if (DAT_005f5518 != 0) { return; }` (after the `*(char*)(param_2+0x290) == -1` early return).
- PSP: `if (DAT_0025c324 != 0) { return; }` in the same place.
Meaning: while a BH mission runs, no stud pickup sound/effect/HUD entry is produced (studs are disabled in BH). Nothing to restore here.
The other PS2 conditional `DAT_003eba38 == 0` (checked after `PTR+0x120 == 0x1c`) is `DAT_0025c328` in PSP and is merged into one condition: PSP `(0x120==0x1c || DAT_0025c328 != 0 || 0x120==0x1b)` = PS2 `0x1c, or (003eba38 != 0), or 0x1b`. Logic equivalent, only compiler layout differs.

**BH-only callees/globals:** none in this function. **Struct offsets:** `PTR_DAT + 0x1150` (PS2) vs `+0x1148` (PSP) for the stud-slot table; `PTR+0x120` current level same (0x1b / 0x1c are the same level ids). Stud spawn arg `0x12d` same.
**Class:** `gate` (already present in PSP).

## PS2 002985c8 -> PSP 00143bc4
**Match:** Same function: per-frame HUD/overlay draw (strings "Loading ''%s''", "Aborting ''%s''", "fps: %d" identical; far shorter PSP version, no 2nd-player parts). func_map strings 0.82. Confidence: high.

**Flag uses:** one block, 2 sub-parts. PS2:
`else if (DAT_003eba38==0 || !(pad&0x200)) { if (DAT_005bcd74 == 0) { if (DAT_005f5518 != 0) { ... } } else { ...}`
Inside `if (DAT_005f5518 != 0)`:
 a. Countdown timer text: `fVar12 = (float)(short)(&DAT_003f8480)[ *(char*)(DAT_005f5514+0x12) * 0x18 ] - DAT_005f5530; clamp 0; FUN_00341ba0(fVar12,0,1,1,buf); FUN_00211398(0, wobble_y, 1.0, .6,.6,.6, buf, 0, 0xff,0xbf,0)` = draws "time left" (mission time limit minus timer) at top, pulsing with a sine (`DAT_00491648` table * `DAT_005ca0e0`).
 b. Target indicator: `if (iVar1==0 && (lVar6=FUN_0036da30(0)) != 0 && DAT_003e9298 != 0) { dist = FUN_0010e770(DAT_003e9298+0x90, target+0x90); also check DAT_003e929c, take smaller; sqrt, cap 10; alpha = sin(..)*0.2+0.8 scaled by (1 - dist*0.1); FUN_00295090(0, 0.055-wobble, 0, .25, alpha, alpha, (&DAT_003f8470)[*(char*)(DAT_005f5514+0x12)*0xc], 0x1c9, 1) }` = draws the mission's target head icon (record first short = character id, icon 0x1c9) near the top; the closer the player is to the nearest candidate target (FUN_0036da30 = nearest unowned AI character with flags 0x100100000000) the brighter it is.
PSP:
`else if (iGpffff9ac0 == 0 || !(pad&0x200)) { if (iGpffffb680 == 0) { if (iGpffff9abc != 0) { fVar7 = (float)(ushort)(&DAT_00252414)[*(int*)(g+0x120)*0x38] - DAT_00384668; clamp 0; FUN_001d8a60(fVar7,0,1,1,buf); fVar7 = sin..; FUN_000c7c2c(0, ..., buf, 0,0xff,0xbf,0); } } else {...}`
So part (a) **exists in PSP** (timer text; flag gate `iGpffff9abc` = `DAT_0025c324`) but the time limit is read from the per-level table `0x252414` (level record +0x34, ushort, stride 0x70) indexed by the current level (`PTR+0x120`) instead of the BH mission table `0x3f8480[mission idx]` (record +0x10). Part (b) (target icon, with FUN_0036da30 and FUN_00295090 args) has **no trace** in PSP; it would sit immediately after the `FUN_000c7c2c(0,...,0xbf,0)` call inside `if (iGpffff9abc != 0) { ... }`.
Related (not flag): PS2 `DAT_005bcd74 != 0` branch is the same as PSP `iGpffffb680 != 0` (0x1b challenge text, `fGpffffa718 == -0.1` extra timer) - same on both; PS2 uses FUN_0020fbd0/00341ba0 where PSP uses FUN_000c76a8/001d8a60.

**BH-only callees/globals:**
- FUN_0036da30 (nearest AI target finder, also OR-collects target masks): **no PSP match** (not in func_map).
- FUN_00295090 (draw target icon): func_map -> PSP 0013eb5c (0.75, not verified to be same; could be right, it is a head-icon draw).
- FUN_00341ba0 -> 001d8a60 (0.95), FUN_00211398 -> 000c7c2c (0.99): shared, not BH-only.
- Globals `DAT_005f5514`, `DAT_003f8470/003f8480` (mission table), `DAT_005f5530` (timer, PSP 00384668 exists), `DAT_003e9298/929c` (PSP not looked up).
**Struct offsets:** `PTR+0x11c` same (0xb3 vs 0xc4 are level ids that shifted), `+0x1150` vs `+0x1148`, `+300` same, `+0x120` same.
**Class:** `gate` for the existing timer; `logic` for the missing target indicator (small but real BH behaviour).

## Mission start and data table

**Who writes `DAT_005f5518`** (of the 35 functions, only these write it; everything else only reads it):
| Value | Writer | Trigger |
|---|---|---|
| 1 | FUN_0036dea8(idx) (-> PSP 00110730, 0.87) | `DAT_005f5514 = &DAT_003f8470 + idx*0x18; DAT_005f5518 = 1; FUN_00341dc8(0,&DAT_005f5530)` (zero timer, = PSP 001d8c54(0,&DAT_00384668)); `FUN_0026a540(0)`. Called from (a) **FUN_0036d110**, the Bounty Hunter mission-select menu update (10 slots, `DAT_003f8560` = selected slot 0..9, left/right moves, button confirm calls `FUN_0036dea8(DAT_003f8560)`, sets `DAT_003f122c = *(short*)(DAT_005f5514+2)` = the mission's level, sounds MenuSelect/MenuBack/MenuMove; drawn by FUN_0036d478 with `DAT_005bba14[10]` completed flags and `DAT_005cab40` text table) and (b) **FUN_002a6e20** (-> PSP 00147288, 0.96) level start/restart: `if (DAT_003f2940 != 0) { FUN_0036dea8(*(byte*)(DAT_005f5514+0x12)); DAT_003f122c = *(short*)(DAT_005f5514+2); }`. |
| 2 | FUN_0036db70 (no PSP match) | win check, called each frame at the end of FUN_00289898 (-> PSP 0013a5c4, 0.99) `if (flag != 0 && DAT_005f5514 != 0) FUN_0036db70()`. Needs timer >= 3.0 s and not already in screen 0x15. Finds the mission's target entity `FUN_00292108(*DAT_005f5514,...)` (character id = first short of the record; if not found it uses OR of all unowned AI characters), and if any active player's mask `+0x200` overlaps it: `flag = 2; FUN_002081d8(0x15,...)` (go to results screen) + `FUN_0029ccc8()`. Looks like "target defeated". |
| param (3) | FUN_0036df00(n) (-> PSP 00110764, 0.91) | called from FUN_003413e8 (-> PSP 00142230 / 001d8cf0 path) when `flag==1 && (level_rec+0x2a & 0x10) && time_limit <= DAT_005f5530` -> `FUN_0036df00(3)` = time up; plays sound at 0x465020 (a "MK-Panel" string in PSP). |
| 0 | FUN_00247098 (level change; duplicated byte-for-byte-size as FUN_0029d4d8, which only mirrors `DAT_003f2940 = (char)DAT_005f5518`) | `if (new level == -1 || level_rec[0x34 equiv] == -1 || (level_rec+0x2a & 0x10)==0) DAT_005f5518 = 0;` i.e. cleared whenever the level is not flagged BH-capable (bit 0x10 of the level record's flag byte at +0x2a; PSP: +0x2e). |
Also `DAT_003f2940` (copy of the flag taken in FUN_0029d4d8 at level start, BH when 2 in 003413e8/002a3390) is read by FUN_002a6e20. PSP has a similar but not identical gate: PSP 00147288 calls `FUN_00110730(level)` when `DAT_00253b37 != 0` (PS2 gate is `DAT_003f2940` = PSP `00253b38`, so PSP branch tests the neighbouring flag) and PSP 001548d4 (= PS2 002a98d0) calls `FUN_00110730(...)` at line "iGpffffb974==0 && iGpffffb96c==2"; PSP FUN_00141384 (PS2 002936c8) calls `FUN_00110764(2)` when a counter reaches 10 (looks like a minikit challenge; this replaces PS2's FUN_0036db70). So the PSP reuses the flag for a different 1/2/3 timed mode (1 running, 2 = "10 collected", 3 = time up). I did not trace what menu triggers `DAT_00253b37` on PSP: unclear.

**Mission table (BH data table), PS2 only, in SLUS_214.09 .data:** 10 records x 0x18 bytes at **0x003f8470 .. 0x003f8560** (read straight from the ELF; `DAT_003f8560` right after it is the selected-slot int). Record layout (shorts unless noted):
- +0x00 hunter character id (index into character table, stride 0x48, also pushed to character list D by FUN_00306300 and used by FUN_0036db70 as the target)
- +0x02 level id (assigned to `DAT_003f122c`)
- +0x04 name string index into `DAT_005cab40` (text table)  [35..44]
- +0x06 description string index into `DAT_005cab40` [301,304,...,328 step 3]
- +0x08 int 250000, +0x0c int 50000 (look like score/stud thresholds, use unknown)
- +0x10 short time limit in seconds (180 in all 10)
- +0x12 byte/short "own index" (read back by the code and passed again to FUN_0036dea8, indexes `DAT_005bba14[]` completed flags, `DAT_005bb9ec[]` best-time floats). **In the file image it is 0 for all 10 records** (so something must write it at run time, or it is always 0). I did not find the writer: unclear.
Contents (char id, level id): 0:(3,3)  1:(51,12)  2:(11,23)  3:(18,34)  4:(206,79)  5:(5,144)  6:(7,105)  7:(30,107)  8:(23,21)  9:(28,77). Level ids are PS2 level numbers, so they must be mapped to PSP ids (PSP has +0x11 levels, `0xc4` instead of `0xb3`). Level `0xb0` (`DAT_003f122c = 0xb0`, `DAT_003f2af0`) is the BH hub/result level used by FUN_002a6e20 and 00247098 for BH.
Other mission-data tables the BH code touches: `DAT_005cab40` (strings, shared), `DAT_005bba14` (10 completed bytes), `DAT_005bb9ec` (per-mission best time floats), `DAT_005f5530..5540` (timer/animation floats), `DAT_005f5548` (10 floats, selection animation). Per-level time limit table `DAT_005bb7dc` (stride 12; default 300.0, overwritten by level record +0x34 ushort in FUN_0027e590) exists on PSP as `DAT_0036ea28` and is what the PSP uses instead of the mission table.

## Summary
- 0033a558 / 001d01b0: matched; the BH gate (`flag != 0 -> return`) is already present in PSP. Nothing to restore.
- 002985c8 / 00143bc4: matched; PSP keeps the timer text (limit read from a level table, not the BH table); missing is the BH target icon draw (FUN_0036da30 + FUN_00295090) after the timer draw.
- 00306300 / 0019d1f8: matched; PSP lacks the pool shuffle, mission hunter insert, the `flag==0` condition on `,player`, and the whole 4th character list D (`DAT_005bcf4c/50`, consumed by 0027ea98 -> 00127ae8).
- The PSP still has the flag (`0x0025c324`) and its 1/2/3 setters (00110730 / 00110764), but the 10-record mission table (PS2 0x3f8470, 0x18 bytes each), the record pointer `DAT_005f5514`, the mission menu (FUN_0036d110/0036d478), the win check (FUN_0036db70) and the hunter-pool builder (0027e590 loop) are missing.

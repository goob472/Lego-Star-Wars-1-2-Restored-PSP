# batch5: BH flag diff (PS2 DAT_005f5518)

Global mapping seen in this batch: PS2 `DAT_005f5518` (BH flag) <-> PSP `DAT_0025c324`. PS2 `DAT_003eba38` <-> PSP `DAT_0025c328`. PS2 `PTR_DAT_003f1f94` <-> PSP `PTR_DAT_0025c4a0` (game state struct; `+0x11c`, `+0x120`, `+0x130` same in both). PS2 `DAT_003f1230` <-> PSP `DAT_0025c424`; `DAT_003f1e8c` <-> `DAT_0025c444`; `DAT_005bcd68` <-> `DAT_0025debc`.
KEY FINDING: the PSP build still contains the flag `DAT_0025c324` and still tests it in 15 functions (0010cc44, 0010ce10, 0010edc8, 00110730, 00110764, 0012e338, 00142230, 00142f40, 001444e0, 001d01b0, 001d2124, 001d2770, 001d2b10, 001d8cf0, 001def28). So in 4 of the 5 functions below the small flag checks were NOT removed. Only 002b2ac8 has lost its flag branch. I did not check whether anything ever writes `DAT_0025c324` (not in scope).

## PS2 002b2ac8 -> PSP 0015b84c
**Match:** Good, high confidence (~0.95). Same job (builds the list of sound/bank IDs to preload for a level), same ~60 string names in the same order (fly_paddle_rotate_lp, env_door_flap, CarbonFreezeCrane..., HatOn, Char_Slide_Lp, StatusAward ... Victory, exp_debris, fs_ice, fs_swamp, Leia_Grunt ...). PS2 passes string addresses to `FUN_001eb9e8` (lookup name -> id, -1 = not found); PSP calls `FUN_0015a3cc("name", list, &count)` (func_map 001eb9e8 -> 000c29fc, wrapper is different, so PSP 0015a3cc is the equivalent "add by name" helper). func_map method graph:callees 0.84, agrees.
**Flag uses:** exactly one (PS2 line 573, after the big `switch(param_1+0x120)` ends at `switchD_002b332c_caseD_d`):
```
if (DAT_005f5518 == 0) { iVar17 = *(int *)(param_1 + 0x120); }
else { lVar7 = FUN_001eb9e8(0x45c548); if (lVar7 != -1) list[n++] = lVar7;  iVar17 = *(int *)(param_1 + 0x120); }
```
I read the string at VA 0x45c548 from SLUS_214.09: it is `"Victory"`. In BH mode: the sound "Victory" is added to the level's preload list (BH levels need the victory jingle loaded even though the normal level-complete/free-play branch that loads it, `if ((player+0x2a & 4) != 0) { "Victory"; "exp_debris" }`, is not taken). Nothing else is guarded.
PSP spot: no trace of the branch (0 uses of 0025c324). It sits right after the big if/else/switch and just before the fs_ice test:
```
    FUN_0015a3cc("Victory",aiStack_10b0,&local_b0);      // PSP ~line 322 (the player&4 else branch, not BH)
    FUN_0015a3cc("exp_debris",aiStack_10b0,&local_b0);
    iVar5 = *(int *)(param_1 + 0x120);
  }
  if ((iVar5 == 10) || (iVar5 == 0x12)) {               // PSP ~line 325
    FUN_0015a3cc("fs_ice",...
```
Restore point: between that closing `}` and `if ((iVar5 == 10) ...`: `if (DAT_0025c324 != 0) FUN_0015a3cc("Victory",aiStack_10b0,&local_b0);`. The PSP decompile has `iVar5 = param_1+0x120` assigned at the end of every switch arm, so the `else` copy of the PS2 `iVar17 = ...` load is already there.
**BH-only callees/globals:** none (only `FUN_001eb9e8`/0015a3cc, used everywhere). String "Victory" exists on PSP.
**Struct offsets:** PS2 vs PSP in this function: `param_1+0x11c0` vs `+0x11b8`, `+0x88c` vs `+0x884`, `+0x1b4` vs `+0x1ac`, `+0x8ac` vs `+0x8a4`, `+0x15b4` (PS2 loop count) similar; player struct (`param_1+0x130`) flags byte `+0x2a` (PS2) vs `+0x2e` (PSP). `+0x11c`, `+0x120`, `+0x130`, `+0x12c` identical. So generally -8 inside param_1 past 0x1a0 up to ~0x11xx, same lower.
**Class:** gate (one tiny conditional, adds one sound). 

## PS2 00338ad0 -> PSP 001d2b10
**Match:** func_map had none. I found it by string: PSP 001d2b10 (2692 bytes, 9 callers) is the only function with `"CoinsLand"` and the PS2 index lists `CoinsLand` for 00338ad0. Structure is the same (same parameter list, `FUN_0038aca8(buf,0,10)` -> `FUN_0020d2a4` memset, 0x7d000 clamp, `0x24` / +0x290 early return, `0x1b` branch, coin-denomination loop, `FUN_00265b58`->`FUN_001110b8`, `FUN_0026a5b8`->`FUN_0010fdd8`, `FUN_00293260`->`FUN_0013e41c`, `FUN_001ee658`->`FUN_0009c9fc`, `FUN_0033ca90`->`FUN_001d2a94`, `FUN_0033cb00`->`FUN_001d2aec`). Confidence high (~0.95). It is the "spawn a burst of coins/studs" function.
**Flag uses:** one (PS2 line 97):
```
if (DAT_005f5518 != 0) { param_4 = 0; }
```
param_4 = number of stud value to spawn, so in BH mode no studs are spawned. PSP has it intact, same spot:
```
  if (DAT_0025c324 != 0) {      // PSP ~line 93
    param_4 = 0;
  }
```
**BH-only callees/globals:** none.
**Struct offsets:** state struct `PTR_DAT_003f1f94 + 0x1150` (PS2, cell table) vs `PTR_DAT_0025c4a0 + 0x1148` (PSP); `+0x11c/+0x120` same. Coin-type table stride 0x34 in both.
**Class:** gate.

## PS2 00296c48 -> PSP 00142f40
**Match:** Good (func_map 0.94 graph:callees; I confirmed: same early-outs `DAT_003f6860 == -0.1` / `DAT_0025cf80 != -0.1`, `(state+300)+4 & 2` and `& 0x40`, same loop over 2 players, `0x1c7/0x1c5`, `0x1c`/`0x1b` state checks). It is the in-game HUD draw (hearts/studs/true-Jedi bar). Confidence ~0.95. PSP is restructured (early returns instead of one big if).
**Flag uses (PS2 -> PSP):**
1. PS2 line 49: `if ((state+0x120)-0x1b < 2 || DAT_003eba38 != 0 || DAT_005f5518 != 0) iStack_10c = 1; else 0;` Sets a "compact HUD / show something extra" local used by the player loop (in BH mode and in 0x1b/0x1c levels use the alt HUD layout). PSP lines ~58-70: `if (state+0x120 != 0x1c) { if (==0x1b) local_30=1; if (DAT_0025c328 != 0) local_30=1; if (DAT_0025c324 == 0) goto skip; } local_30 = 1;` Same logic, flag present.
2. PS2 line 290: `if (DAT_003eba38 == 0 && (...+2)=='\0' && (DAT_005f5518 == 0 && (... >0)))  FUN_00296388(0,...)` draws the true-Jedi/stud-counter bar only when not BH. PSP ~line 342: `(DAT_0025c324 == 0)) && (iVar7 = ...+0x30), 0 < iVar7)) ... FUN_0013f444(...)`. Present.
3. PS2 line 305: `if ((0.0 < DAT_005f4888) && (DAT_005f5518 == 0)) FUN_003696d8();` -> hides that overlay (func_map 003696d8 -> 001febac) in BH. PSP ~354: `(0.0 < DAT_0025dec0) && (DAT_0025c324 == 0)) FUN_001febac();` Present.
4. PS2 line 310: `... (DAT_003eba38 == 0)) && (DAT_005f5518 == 0)) FUN_00347e58(DAT_005ca110,DAT_005ca104,DAT_005eb744,10);` in BH nothing is drawn. PSP ~362: `if (DAT_0025c324 == 0) FUN_001def28(...,DAT_0025dff8,10); else FUN_001def28(...,DAT_0025dfc8,10);` DIFFERENCE: PSP draws it in both modes with a different 3rd argument when the flag is set. Also PSP's `001def28` itself tests the flag (`iVar1 = 0x1f0; if (DAT_0025c324 != 0) iVar1 = 0x1f1;` icon index) while PS2's `00347e58` has no flag use. So on PSP the flag has an extra use that PS2 lacks (a PSP-only alternate icon 0x1f1 / extra branch); I can't tell what that mode is. Unclear.
5. PS2 line 317: `... (DAT_005f5518 == 0)) && ((DAT_003f1e98 == 2 || ...) && 0.0 < DAT_005ca114)` gates the pickup-progress icon draw. PSP ~371: `(DAT_0025c324 == 0 && (DAT_0025c450 == 2 || ...)) && 0.0 < DAT_0025d758`. Present.
**BH-only callees/globals:** none found (all callees are shared). New observation: PSP has the else-branch call in item 4.
**Struct offsets:** state `+0x130` (player/HUD struct) flag byte `+0x2a` (PS2) vs `+0x2e` (PSP); `+0x3c` vs `+0x40` (table ptr); `+0x36` vs `+0x3a`; `+0x1150` vs `+0x1148`; `+0x2c..` vs `+0x30` (per-slot counts, `+0x2c + slot*4` vs `+0x30`). Player struct `+0x208` (PS2, 64-bit flags, bit 0x27) vs `+0x20c & 0x80` (PSP).
**Class:** gate.

## PS2 0033add8 -> PSP 001d2124
**Match:** Good (func_map graph:callers 0.91). Both: pickup-the-coin/stud-type loop, `switch` on type byte at `+0x32` with cases 3,4,5,7 identical bodies (`FUN_0033c848`->`001d1f28`, `FUN_00347cb8`->`001deddc`, `FUN_0033abc8`->`001d1d68`, `FUN_00258868(0x3e4ccccd,..)`->`000fb838`, `FUN_0036ce20`->`00201364`, `FUN_0033a810`->`001d19cc`, `FUN_0033a558`->`001d01b0`); PSP adds a case 9 (`FUN_001d203c`) that PS2 skips (`iVar5 != 9`) and case 8. Confidence ~0.9.
**Flag uses:** one (PS2 line 13), at the very top:
```
uVar3 = 0;
if ((*(int *)(PTR_DAT_003f1f94 + 0x10d4) == 0) && (uVar3 = 0, DAT_005f5518 == 0)) { ...whole pickup loop... }
return uVar3;
```
In BH mode the function returns 0 immediately, so the player cannot pick up studs/coins/minikit-type items at all. PSP: top is `if (*(int *)(PTR_DAT_0025c4a0 + 0x10cc) != 0) return 0;` (offset 0x10d4 -> 0x10cc, -8) with no BH test there. The flag is instead tested in the loop (PSP ~line 36): `if (DAT_0025c324 == 0) { if (iVar5 != 9) goto process; goto next; } if (iVar5 != 9) goto next; process: ...` i.e. on PSP with flag set ONLY item type 9 is handled and the others are skipped; with flag clear everything except type 9 is handled. That is not the PS2 behaviour (PS2: item 9 never, flag set -> nothing). So the PSP has a different use of the flag here; the PS2 top-level gate `&& DAT_005f5518 == 0` has no PSP counterpart. Restoring PS2 behaviour: add `|| DAT_0025c324 != 0` to the first early return at PSP `if (*(int *)(PTR_DAT_0025c4a0 + 0x10cc) != 0) return 0;` -- but that would also kill the PSP type-9 branch. Whether type 9 is a BH-only pickup on PSP is unclear (I did not trace the `&0x34` table entry 9).
Also PS2 `DAT_003eba38 == 0 || 1 < iVar5-4U` ( skip types 4,5 when set) <-> PSP `DAT_0025c328 != 0 && (iVar5 == 4 || 5 || 9)` skip.
**BH-only callees/globals:** none.
**Struct offsets:** state `+0x10d4` vs `+0x10cc`; per-type tables `+0x10e0 + i*4` / `+0x1108 + i*4` vs `+0x10d8` / `+0x1100`; fallback `+0x10dc` vs `+0x10d4`. Item stride 0x34 in both. Player `+3000` (0xbb8) same in both.
**Class:** gate (PS2: single whole-function gate; PSP: reworked, unclear).

## PS2 0027ef70 -> PSP 0012e338
**Match:** Good (func_map graph:callers 0.77, I confirmed): the level-transition/fade loop (`DAT_003f1e8c` target level, `DAT_005bcd68` current, same 0x14 / 0x1c checks, `& 2`, `& 4`, `& 1` per-level flag bits, 0xb1/0xb3 vs 0xc2/0xc4 area ids, `FUN_0033c220`->`001d3690`, `FUN_00306300`->`0019d1f8`, `FUN_00123598`->`000214f0`). Confidence ~0.9. Level table stride 0x6c (PS2) vs 0x70 (PSP); area table stride 0x1e vs 0x20.
**Flag uses:** one (PS2 line 54), inside the big "should we show the transition" condition:
```
(DAT_005f5518 == 0 || (((&DAT_003ebdcc)[DAT_003f1230 * 0x1e] & 0x40) == 0)) || (DAT_003f1e8c != DAT_005bcd68)
```
In BH mode: if the current area has bit 0x40 and the target level equals the current level, this term is false and the transition (fade/loading screen) is suppressed (same pattern as the line above it for `DAT_005bcd74`, the hub/true-Jedi flag). Exact UI effect unclear. PSP has it unchanged (~line 63):
```
((DAT_0025c324 == 0 || (((&DAT_0024c160)[DAT_0025c424 * 0x20] & 0x40) == 0)) || (DAT_0025c444 != DAT_0025debc))
```
**BH-only callees/globals:** none.
**Class:** gate.

# Summary
- Only one real removal found in this batch: 002b2ac8 -> 0015b84c lost `if (BH) add sound "Victory" to the preload list`. Restore point: just before `if ((iVar5 == 10) || (iVar5 == 0x12))` (fs_ice) in 0015b84c, with `FUN_0015a3cc("Victory",aiStack_10b0,&local_b0)`.
- The PSP still has the global flag `DAT_0025c324` (= PS2 `DAT_005f5518`) and keeps the checks in 00338ad0 (-> 001d2b10, found by "CoinsLand", func_map had none), 00296c48, 0027ef70. So those are gates already in place.
- Differences to look at: 00296c48/00142f40 draws a flag-dependent variant (extra else-call and alt icon 0x1f1 in 001def28) that PS2 lacks, and 0033add8/001d2124 uses the flag to select item type 9 only, instead of the PS2 whole-function return 0. Purpose of that PSP flag use unclear.
- Struct offsets are shifted -8 for the game-state struct fields (e.g. 0x10d4->0x10cc, 0x11c0->0x11b8) and +4 for the player struct flag byte (+0x2a -> +0x2e). No BH-only callees/globals in these five functions; all classified `gate`.

# batch2: BH diff for 7 PS2 functions

## Cross-cutting findings (read first)

1. **PS2 `DAT_005f5518` is probably still present on PSP as `DAT_0025c324`.** Evidence:
   - PS2 setters `0036dea8` (sets `DAT_005f5518=1`, `DAT_005f5514=&table[idx]`, calls `00341dc8(0,0x5f5530)` = timer reset) and `0036df00(param)` map in func_map to PSP `00110730` (sets `DAT_0025c324=1`, calls `001d8c54(0,&DAT_00384668)`) and `00110764(param)` (`DAT_0025c324=param`, same body, `if (param==3) "MK-Panel"`).
   - PS2 timer code in `003413e8` (`DAT_005f5518==1 && ...&0x10 -> DAT_005f5530 += dt; if (limit <= timer) 0036df00(3)`) has a PSP twin in `001d8cf0` (`DAT_0025c324==1 && ...&0x10 ... 00110764(3)`).
   - Same relation for `DAT_003eba38` -> `DAT_0025c328`, `DAT_003eba3c` -> `DAT_0025c32c`, `DAT_003eba40` -> `DAT_0025c330`, `DAT_003e4b98` -> `DAT_0025c060`, `DAT_003f122c` -> `DAT_0025c420` / `iGpffff9bb8`.
   - So the flag was NOT compiled out everywhere. In PSP it survives (at least) in `0010cc44`, `0010ce10`, `0010edc8`, `0012e338`, `00142230`, `00142f40`, `001444e0`, `001d01b0`, `001d2124`, `001d2770`, `001d2b10`, `001d8cf0`, `001def28`. None of the functions in this batch other than `0010ce10` still test it.
   - What PSP does NOT have: the mission-entry pointer `DAT_005f5514` (PS2 `0036dea8` stores `&DAT_003f8470 + idx*0xc`; fields used: `+2` short = next menu state, `+4` short = name string id, `+6` short = description string id, `+0x12` char = mission index). PSP `00110730` takes no argument (callers `00147288` and `001548d4` pass a value that is ignored) and does not set the menu state afterwards (PS2 `002a6e20` then does `DAT_003f122c = *(short*)(DAT_005f5514+2)`, PSP `00147288` does nothing after the call).
   - Whether PSP's `DAT_0025c324 == 1` mode is really "Bounty Hunter" or a repurposed mode is **unclear**: `00110764(2)` is called on PSP from `00141384` (minikit "MK-Panel" pickup code), where PS2 sets mode 2 in the BH-only `0036db70`. Treat the PS2 -> PSP variable identity as strong but verify before patching.
2. PS2 `func_map` candidates for **00261c48** (`0010b3e0`) and **0027d908** (`00101d74`) are WRONG; correct ones below.

---

## PS2 00289898 -> PSP 0013a5c4

**Match**: correct. Strings `veh_tie_by`, `PickupHeart`, `SwChar` match, sizes 7464 vs 7436, func_map `strings` 0.99. High confidence. Tail of both functions is the same "player marker/arrow" loop (`FUN_00293260(0x3f2a7efa,...,0x83)` -> PSP `FUN_0013e41c(0x3f2a7efa,...,0x83)`; `DAT_003f21bc=4` -> `DAT_0025c5d4=4`).

**Flag uses**: exactly one (last statement of the function):
```
if ((DAT_005f5518 != 0) && (DAT_005f5514 != 0)) { FUN_0036db70(); }
return;
```
Meaning in BH mode: after all normal per-frame player update, runs the BH "target caught / mission win" check (`0036db70`): finds the target entity (`00292108(*DAT_005f5514,...)`), once timer `DAT_005f5530 >= 3.0` and level state != 0x15, if a human player touches the target's bit mask it sets `DAT_005f5518 = 2` (mission complete), swaps the active player slot, and enters state `0x15` via `002081d8(0x15,-1,-1)`.
PSP spot: the function ends `... } while (iVar5 < 2); return; }` (the `piVar18 += 1; puVar21 += 4; } while (iVar5 < 2);` marker-loop, then `return`). The removed call would go between the end of that do/while and `return;`. No trace in PSP (flag `DAT_0025c324` is not read anywhere in 0013a5c4).

**BH-only callees/globals**:
- `0036db70` (452 bytes, only caller is this function): **no PSP match** (no entry in func_map). Its own callees all have PSP matches: `00292108`->`001351f8`, `002629e8`->`0010ac38`, `0026a508`->`001106fc`, `0026a5b8`->`0010fdd8`, `002081d8`->`000c2738`, `0029ccc8`->`0013ddb8`. Searched PSP callers of `0010ac38`+`0013ddb8`: only `00110764`, `001149cc`, `0013dde0`, none is it.
- Globals: `DAT_005f5514`, `DAT_005f5530` (mission timer), `DAT_003f8388` (active player toggle; PSP `DAT_0025d0e0`), `DAT_005f44b8` (PSP `DAT_0025dfbc`).
- Struct offsets: this tail identical in offsets (+0x29b, +0xc90, +0xf22, +0x1f0, +0x1a0, +0x780 same on both). No offset difference seen.

**Class**: `gate` (one guarded call; the callee `0036db70` is `bh-only`).

---

## PS2 002b1938 -> PSP 00158e10

**Match**: correct. Same body (level title/description HUD text: `%s %i`, fade at 55s/60s, `*128.0` alpha, 2-line then description lines). func_map `graph:callers` 0.95, sizes 2048 vs 1844. High confidence. All 17 callees map (e.g. `0010a2f8`->`000055d4`, `0020faa8`->`000c7504`, `0038b670`->`0020cf60`).

**Flag uses** (2):

1. After computing `iStack_900/8fc/8f8/8f4 = 0`:
```
if ((DAT_005f5518 == 0) || (DAT_005f5514 == 0)) {   // normal level branch
    if (param_3 == 0x1b) {...} else if (lVar2 != -1) {... level title strings ...}
} else {                                            // BH branch
    if (*(short *)(DAT_005f5514 + 4) != -1 && (&DAT_005cab40)[*(short*)(DAT_005f5514+4)] != 0) {
        FUN_0010a2f8(auStack_940);  puStack_8f4 = auStack_940; }   // mission name
    lVar6 = (long)*(short *)(DAT_005f5514 + 6);                     // description string index
}
```
BH mode: no "level title" / "episode" lines (`iStack_900`, `iStack_8fc`, `puStack_8f8` stay 0); only the mission name from the mission entry (+4) is the second line, and the description text starts at string id from mission entry +6.
PSP: the whole thing is the plain `if (param_3 == 0x1b) { iVar7 = 0; iVar9 = DAT_0036f864; } else { bVar1 = *(byte*)(ppuVar6+0x2e); if ((bVar1 & 0x40) == 0) {...} else {...0x1d/0x1e...} }` block right after `puVar11 = (undefined1*)0x0;`. BH goes as an outer `if (DAT_0025c324 == 0 || mission == 0) { <that block> } else { name-from-mission(+4) -> puVar11 (via 000055d4 into auStack_8d0); iVar12 = *(short*)(mission+6); }`. Note PSP added its own `& 0x40` special levels (0x1d/0x1e/other) that PS2 does not have.

2. Number of description lines:
```
if ((((DAT_005f5518 == 0) || (iVar8 = 3, DAT_005f5514 == 0)) &&
    (iVar8 = 5, ppuVar7 != 0)) && ((*(byte*)(ppuVar7+0x2a) & 4) != 0)) iVar8 = 3;
```
BH mode: at most 3 lines of description (else 5, or 3 for flag&4 levels). PSP spot: `if (ppuVar6 == 0) iVar4 = 5; else if ((flags2e & 0x40) == 0) { iVar4 = 5; if ((flags2e & 4) != 0) iVar4 = 3; } else iVar4 = 2;` — the BH `iVar4 = 3` case would be a new first arm before `if (ppuVar6 == 0)`. No trace.

**BH-only callees/globals**: `DAT_005f5514` fields +4, +6 (no PSP equivalent); nothing else BH-only (`FUN_0010a2f8` is shared, PSP `000055d4`).
**Struct offsets that differ**: level table stride `0x6c` -> `0x70` (`param_3*0x1b` longs -> `*0x1c`); flags byte `+0x2a` -> `+0x2e`; short fields `0x3f126a`(+0x1e) -> `0x2523f6`; table `DAT_005cab40` (string table) -> `DAT_0036ef68`; PSP adds `000351e8()` gate and `DAT_0025e0ec` where PS2 has `DAT_005ca7cc`.

**Class**: `logic` (BH changes where the HUD text comes from, small but real: selects mission strings, caps description lines).

---

## PS2 00281910 -> PSP 00128d14

**Match**: correct. Level music/track chooser (table at `DAT_005c3a08` stride 8 -> PSP `DAT_0038bf40`, `0x11c`/`0x130`/`0x120` same). func_map `graph:callers` 0.92. Medium-high confidence (PSP restructured the lookup into `00118808(a,b,0)` replacing PS2 `00258a90`/`002871d8` pair and `0000a79c` for `0010d7a0`, `0000a7a4` for `0010d7b0`; the outer condition and the 0x98/0x7f/0x56/0x35/0xf special cases are identical).

**Flag uses** (1), in the entry guard:
```
if ((((*(int*)(PTR_DAT_003f1f94+0x11c) != 0xb0) && (DAT_003e4b8c == 0)) && (DAT_003e4b90 != 0)) &&
    (((*(int*)(PTR_DAT_003f1f94+0x130) != 0 && ((*(byte*)(...+0x2a) & 8) == 0)) &&
      ((DAT_003f122c == -1 && (DAT_005f5518 == 0))))))
```
BH mode: skips the whole "pick/switch level music for the current area" logic while a BH mission runs (so the mission music/ambience is not replaced by hub area music).
PSP: `... & 8) == 0)) && (DAT_0025c420 == -1)\n         ))) {` — the BH test `&& DAT_0025c324 == 0` would be appended right after `(DAT_0025c420 == -1)`. No trace.

**BH-only callees/globals**: none (no other BH global in the function).
**Offsets**: `+0x2a` flags -> `+0x2e`; entry/level-data `+0x3a` -> `+0x3e`; `DAT_003ebdcc[i*0x1e]` (stride 0x78) -> `DAT_0024c160[i*0x20]` (stride 0x80); `DAT_003ebdf8` -> `DAT_0024c18c`.

**Class**: `gate`.

---

## PS2 0027d908 -> PSP 0012debc  (func_map said 00101d74: WRONG)

**Match**: func_map candidate `00101d74` is a different function (player movement/push with `0x20c & 0x80`, callees `00131520`, `0015e6b0`). The right one is **`0012debc`**: same shape, same callees `0000ae9c`/`0000af84`/`0000b274`(PS2 `0010e350/0010e440/0010e770`), `00188e84` (= `002efdd0`), `00125d3c` (= `0027d3e8`); same constants (`0x7f`, `0x80`, `0x1c`, `0x9b`, `0xa0` stride, `+0x74/+0x7c` push-back). It is the player vs. door/barrier wall segment collision test. Confidence high (~0.95); func_map has no row for `0012debc`.

**Flag uses** (1), in the per-segment filter:
```
if (((cVar2 == -1 || FUN_002efdd0(..) == *(char*)(iVar4+0x24)) &&
     (level != 0x80 || *(short*)(iVar4+0x1c) != 0x7f)) &&
    (DAT_005f5518 == 0 || (long)*(short*)(iVar4+0x1c) == (long)*(int*)(PTR_DAT_003f1f94+0x11c))) {
   ... segment test / push back ...
```
BH mode: only wall/door segments tagged with the current level id (`seg+0x1c`) are active; segments of other levels are ignored (BH missions load a level but the level's own gates/doors for other sub-areas must not block).
PSP: in the matching spot
```
if (((iVar2 == -1) || (iVar2 = FUN_00188e84(iGpffff9c38,iVar2), iVar2 == *(char*)(iVar3+0x88))) &&
    ((*(int*)(iGpffff9c38+0x11c) != 0x80 || (*(short*)(iVar3+0x80) != 0x7f)))) {
```
add `&& (DAT_0025c324 == 0 || *(short*)(iVar3+0x80) == *(int*)(iGpffff9c38+0x11c))` before the `{`. No trace.

**BH-only callees/globals**: none.
**Offsets**: arena struct `+0x1c8/+0x1cc` (segment ptr/count) -> `+0x1c0/+0x1c4`; PS2 `iVar4 = seg+100` base shifts all seg offsets by 100 (PS2 `iVar4+0x1c` = PSP `iVar3+0x80`, `+0x1f`=`+0x83`, `+0x21`=`+0x85`, `+0x24`=`+0x88`, `+0xc`=`+0x70`, `+0x10`=`+0x74`, `+0x14`=`+0x78`, `+0x18`=`+0x7c`). Push-back constants: PS2 `DAT_004940f0` vs PSP `FUN_0000e250(0x1555)`. PSP adds a `0xbe` / `door_control` special case and `0x1d/0x1e` cases. Flag `0x1c` handling identical.

**Class**: `gate`.

---

## PS2 0030bb40 -> PSP 001a0e98

**Match**: correct. Strings `cutscenes_start`, `cutscenes_end`, `cutscene="` match, sizes 1156 vs 1292, func_map `strings` 0.96. High confidence. Callee maps: `00109dc0`->`000050ac`, `00109f50`->`00005230`, `001838d8`->`0004bbf4`, `003071b8`->`00191fa8`, `0030b700`->`0019f4b8`, `00282a70`->`00129194`.

**Flag uses** (1), function entry:
```
if ((param_2 == 0) ||
    (((iVar8 = (int)param_1, DAT_003eba40 != 0 && ((*(uint*)(*(int*)(iVar8+300)+4) & 0x20) == 0))
      || (DAT_005f5518 != 0)))) { return 0; }
```
BH mode: the script's `cutscenes_start..cutscenes_end` block is not parsed/loaded at all (function returns 0 = no cutscenes), so BH missions play with no intro/outro cutscenes.
PSP:
```
if ((param_2 == 0) ||
   ((DAT_0025c330 != 0 && ((*(uint*)(*(int*)(param_1+300)+4) & 0x20) == 0)))) { return 0; }
```
Add `|| (DAT_0025c324 != 0)` inside the outer parentheses, right after the `& 0x20) == 0))` term. No trace.

**BH-only callees/globals**: none.
**Offsets**: cutscene array `+0x8b0` -> `+0x8a8`; count `+0x10b0` -> `+0x10a8`; `+0x89c` -> `+0x894`; `+0x104/+0x108/+0x144/+300` unchanged. `DAT_003eba40` -> `DAT_0025c330`, `DAT_003e4bbc` -> `DAT_0025c07c`, `DAT_005e5bb8` -> `DAT_0025d81c`, `DAT_005e5bd0` -> `DAT_0025d838`.

**Class**: `gate`.

---

## PS2 00261c48 -> PSP 0010d33c  (func_map said 0010b3e0: WRONG)

**Match**: func_map candidate `0010b3e0` is a different menu handler (it compares `iGpffff9c38+0x11c == 0xc2`, copies 13 bytes `DAT_0036ef48` -> `DAT_0036e884`, "MenuSelect toggles `DAT_0036ef4e`"). Correct one is **`0010d33c`**: identical skeleton (`param_1+0x68` select, `+0x6c` back, `+0x34 == 0` item index, `PTR_DAT+0x120 == 0x1c` branch, `MenuSelect`/`MenuBack` through sound call, sets the next-screen state: PS2 inline code, PSP calls `0010ac90(state)` which = PS2 `00262a98`, func_map 0.83). Sister pair `00262e38` <-> `0010cf98` has the same structure. Confidence ~0.85 (state ids differ: PS2 `0xb1` <-> PSP `0xc2`, `0xb0` same; PSP adds `00008b9c/00008b5c/000f4644/000f464c/00208ea8..` shutdown loop in the `0x1c` branch).
Helper map: PS2 `001eb9e8`->`0009bf08` (func_map said `000c29fc`, but `000c29fc` is `00208538` "back"), `00281f30`->`00126830`, `00262a98`->`0010ac90`.

**Flag uses** (1 in this function, same snippet again in `00262a98`):
```
if ((((DAT_005f5518 != 0) && (DAT_005f5514 != 0)) && (DAT_003f122c == 0xb0)) &&
    (*(int*)(PTR_DAT_003f1f94 + 0x120) != 0x1c)) {
    DAT_003f2af0 = (int)*(char*)(DAT_005f5514 + 0x12);
}
```
This is in the `DAT_003eba38 == 0 || type == 0x1c` arm (the arm where `DAT_003f2aec = DAT_003eba3c` is NOT executed). BH mode: when you pick a normal-level (state 0xb0) entry, remember the BH mission index (`mission+0x12`) in `DAT_003f2af0`; later `0027c468` (PSP `0012d9c0`) tests `DAT_003f2af0 != -1` and loads the BH level script (`FUN_00282aa8(param_1,0x45a720)`) instead of the normal one; reset to -1 at the end of `0027c468` for type 0x1c.
PSP: `0010d33c` calls `FUN_0010ac90(0xb0)` in its `else` (non-0x1c) arm. The matching spot is inside `0010ac90`:
```
FUN_00126830(); DAT_0025c420 = param_1; DAT_0025c25c = 1;
if ((DAT_0025c328 != 0) && (*(int*)(PTR_DAT_0025c4a0+0x120) != 0x1c)) { DAT_0025c89c = DAT_0025c32c; }
```
The BH snippet belongs as the implicit `else` of that `if` (PS2 `00262a98` layout: `if (3eba38==0 || type==0x1c) { BH snippet } else { 3f2aec = 3eba3c }`). No trace. There is also no PSP global at `0x0025c8a0` (would be the neighbour of `0025c89c` = PS2 `003f2aec`), so `DAT_003f2af0` has no PSP equivalent found.

**BH-only callees/globals**: `DAT_003f2af0` (BH level-select override, no PSP match), `DAT_005f5514`. In `0027c468`: `FUN_00282aa8` (no check made here).
**Offsets**: `param_1+0x68/+0x6c/+0x34/+0x50` identical; `PTR_DAT+0x120` identical.

**Class**: `gate` (one small extra assignment from the mission struct).

---

## PS2 00261770 -> PSP 0010ce10  (func_map had none)

**Match**: no func_map entry. Found by structure: UI background/panel draw with the same 5 `blit(param_1, spriteId, alpha)` calls, same color constants `0xbf, 0x8f, 0` (PS2 `DAT_005a41b4..6` / PSP `DAT_0025de20..22`), same half-alpha rule `(int)((float)alpha*0.5)&0xff`, same `0x1c` level-type branch for the last sprite. Callee `00209140`->`000c2290` (func_map 0.81) but PSP draws via `000c2e24` here (a sibling blit); `00209094`/`0010c674` replace PS2's inline "`DAT_003e9278+0x208 bit 0x27`" computation (`uVar2`). Located between PS2's neighbours `002615e0`->`0010cc44` and `00261930`->`0010d064` (PSP order is shuffled). Confidence ~0.8.

**Flag uses** (1):
```
if (DAT_003e4b98 == 0) {
    if ((DAT_003eba38 == 0) && (DAT_005f5518 == 0)) { FUN_00209140(param_1, DAT_005cb598, alpha); }
    else { FUN_00209140(param_1, DAT_005cb598, (int)((float)alpha * 0.5) & 0xff); }   // dimmed
```
BH mode: the panel `DAT_005cb598` is drawn at half alpha (dimmed, like when `DAT_003eba38` is set) while a BH mission is running.
PSP: `if (DAT_0025c060 == 0) { if (DAT_0025c324 == 0 && DAT_0025c328 == 0) {full} else {half} }` — **the BH test is present** (as `DAT_0025c324`, order swapped). Nothing to restore here; this is the evidence that the PSP still tests the BH flag in places.

**BH-only callees/globals**: none.
**Offsets**: none relevant; `PTR_DAT_003f1f94+0x120` -> `PTR_DAT_0025c4a0+0x120` same.

**Class**: `gate`.

---

## Summary
- Wrong func_map candidates: `0027d908` is really PSP `0012debc` (not `00101d74`); `00261c48` is really `0010d33c` (not `0010b3e0`); `00261770` -> `0010ce10` (no map entry before). Other four candidates are correct.
- Genuine removed BH spots: `00289898` end (call to bh-only `0036db70`, no PSP match), `002b1938` (mission-text branch + 3-line cap), `00281910` (skip music logic), `0027d908`/`0012debc` (only level-tagged barrier segments), `0030bb40`/`001a0e98` (no cutscenes), `00261c48`/`0010ac90` (set `DAT_003f2af0` from mission+0x12).
- Important: PS2 `DAT_005f5518` appears to still exist on PSP as `DAT_0025c324` (setters `00110730`/`00110764`, timer in `001d8cf0`, tests in `0010ce10`/`001d2124` etc.), but the mission pointer `DAT_005f5514`, `DAT_003f2af0` and the mission table lookups have no PSP equivalent. Verify what PSP mode 1/2/3 means before reusing it.
- Classes: gate: 00289898, 00281910, 0027d908, 0030bb40, 00261c48, 00261770. logic: 002b1938. bh-only callee found: `0036db70`.

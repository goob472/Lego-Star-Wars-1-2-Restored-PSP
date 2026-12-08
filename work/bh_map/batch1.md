# batch1: BH code diff (PS2 SLUS_214.09 vs PSP BOOT.BIN)

## Global notes (apply to every section)

- The PSP BH flag is `DAT_0025c324`. Ghidra also shows it gp-relative as `uGpffff9abc` / `iGpffff9abc`
  (gp = 0x262868, so gp-0x6544 = 0x25c324). Grep for BOTH names. The gp-relative users are:
  000f58e0, 00125d3c, 00143bc4, 001475cc, 001d3988, 001d3fb8. None of them are in this batch.
  The sibling global `DAT_003eba38` (PS2) = `DAT_0025c328` (PSP) = `uGpffff9ac0`. `DAT_003eba40` (PS2) = `DAT_0025c330` / `uGpffff9ac8` (PSP).
- Important for the restore plan: the PSP did NOT delete the flag everywhere. Several BH paths are still compiled in
  and gated on `DAT_0025c324` (timer, music, HUD, 00110764). What is missing is mostly the per-mission
  record `DAT_005f5514` (PS2) and the code that uses it. The PSP keys the same things by area id instead.
- Struct offsets: the game struct (`PTR_DAT_003f1f94` on PS2, `PTR_DAT_0025c4a0` on PSP) keeps +0x11c, +0x120, +0x130 and +0x144 unchanged.
  Actor flags: PS2 64-bit `+0x208` is PSP 32-bit `+0x208` (low word) and `+0x20c` (high word).
  PS2 `+0x208 >> 0x27 & 1` is PSP `+0x20c & 0x80`. PS2 mask `0x100100000000` is PSP `+0x20c & 0x1001`.
  Actor sizes: PS2 area-table stride 0x6c becomes PSP 0x70. Table at `&DAT_003f1250 + n*0x1b` (ptrs) becomes `&PTR_DAT_002523dc + n*0x1c`.
- Array of character slots: PS2 `DAT_003e9278` = PSP `DAT_002498dc` (PS2 `DAT_003e9274` = `DAT_002498d8`).
- func_map fixes: wrong entry for PS2 00258260 (see section below). PS2 002081d8 has no func_map entry. It is PSP 000c2738, inferred from the identical call site, with the first argument 0x15 on PS2 and 0x17 on PSP.

---

## PS2 00299838 -> PSP 001444e0

### Match
Correct. Confidence high (about 95%). This is the in-game music/stinger selector (one big function: many "find entry with id N in a table, play it once" blocks).
Func_map says graph:callers 0.92. I confirmed it by structure: the same ordered list of track ids, the same opening condition list, and the same tail (decay of the entry timers, `FUN_00348018` = `FUN_001ded54`, the 3.0 multiplier fade, the clear of `DAT_003f27f8` = `DAT_0025c6fc`).
PS2 looks up a track by an inline loop over table `DAT_003f22e8` (stride 10 shorts = 0x14 bytes). The PSP uses a function `FUN_00140874(id)` for the same lookup, and `FUN_00299660` = `FUN_00140bac` (play).
Track ids (both builds): 0x293, 0x287, 0x259, 0x25c, 0x28c, 0x25d, 0x263, 0x28a, 0x25e, 0x28b, 0x25f, 0x260, 0x269, 0x261, 0x26a, 0x283, 0x2b8, 0x262, 0x267, 0x289, 0x28e, 0x268, 0x290, 0x25a, 0x25b, 600. The only id that differs is 0x2b9 (PS2) vs 0x288 (PSP); see use 1.

### Flag uses
PS2 reads `DAT_005f5518` at two places only: line 45 and line 76. The PSP keeps both (as `DAT_0025c324`) plus one extra read.

1. PS2 (line 45): `if ((DAT_003f27f8 == 0) && (DAT_005f5518 != 0)) { ... find entry with id 0x2b9 in DAT_003f22e8 ... if (not yet played) { if (DAT_005ca0a8 == 0) { if (DAT_005cc9a0 != 0) FUN_00299660(*DAT_003f2820,0); } else set "played" bit } }`
   BH mode: when no override jingle is playing, play a dedicated BH music track (id 0x2b9) once.
   PSP (lines 45-71): `iVar3 = DAT_0025c324; if (DAT_0025c6fc == 0) { if (DAT_0025c324 != 0) { if (DAT_0025c75c == 0) DAT_0025c75c = FUN_00140874(0x288); if (... bit not set) { FUN_00140bac((int)*DAT_0025c75c,0); set "played" bit; } goto LAB_001446f8; } }`
   The branch is PRESENT, not removed. Differences: the track id is 0x288 (PS2 0x2b9); the PS2 gating on `DAT_005ca0a8` / `DAT_005cc9a0` is gone (the PSP plays unconditionally and then sets the played bit; the PS2 never sets the bit after playing). Whether PSP track 0x288 is a BH track or a leftover renumbering: unclear (needs the PSP track table).
2. PS2 (line 76): `bVar2 = (DAT_005f5518 == 0);` and then about 20 later blocks gated `if ((bVar2) && ...)` (default level track 0x293 when `level==0xb0`, then each ambient/dialog track gated with `DAT_005bcd70 == 0` etc.; sites at PS2 lines 78, 132, 180, 213, 243, 399, 436, 474, 506, 572, 638, 662, 694, 726, 772, 807, 853, 892, 924, 1022).
   BH mode: all normal area/ambient music stingers are suppressed.
   PSP: the same gating exists. `uVar14 = 1` is set when `DAT_0025c324 != 0` (line 71), and every site uses `(DAT_0025c6fc | uVar14 | DAT_0025df20) == 0` or `DAT_0025c6fc == 0 && uVar14 == 0` (e.g. lines 75, 110, 170, 190, 289, 431, 472, 489, 511, 531, 565, 668, 804). `DAT_005bcd70` (PS2) = `DAT_0025df20` (PSP). Nothing removed.
3. PSP-only (line 839): `if ((DAT_0025dfc0 <= 0.0) || (DAT_0025c324 != 0)) uVar18 = 0x3f800000; else uVar18 = 0; DAT_0025c768 = FUN_00130790(...)`.
   The PS2 equivalent (`DAT_003f2874 = FUN_00287ce0(DAT_003f2874, 0.0 < DAT_005ca110 ? 0 : 1.0, DAT_005e906c*3.0)`) has no flag check. So the PSP adds the flag there (BH forces the fade-target to 1.0). This is the reverse direction (PSP has more).

### BH-only callees/globals
- `FUN_00299660` -> PSP `FUN_00140bac` (func_map 0.83); it is the general play function, not BH-only.
- `DAT_003f2820` (cached ptr to track 0x2b9) -> PSP `DAT_0025c75c` (cached ptr to track 0x288).
- `DAT_005ca0a8`, `DAT_005cc9a0` (gates on the BH track): no PSP match (the gate was dropped).
- Everything else in the function is shared with the normal path.
- `FUN_002629e8` -> `FUN_0010ac38` (func_map 0.95), `FUN_0036aab8` -> `FUN_001ff964` (0.88), `FUN_00287ce0` -> `FUN_00130790` (0.97), `FUN_00348018` -> `FUN_001ded54` (0.96).

### Class
`gate` (flag checks only; one small BH-specific music branch which is still present in the PSP with another track id).

---

## PS2 0036d8b8 -> PSP 0010edc8

### Match
Correct. Confidence high (about 90%). func_map says graph:callers 0.94, and the structure is the same (HUD draw, `DAT_003e22b4`=`DAT_0025b984` early-out, a 0.2 s blink via fmod of a clock, `0x3e99999a`, the same `0xff/0xbf` colour args, the same else-branch with `0x3fd9999a`).
Both have 0 callers in the index (called through a pointer table).
PSP adds one thing at the end: `FUN_001def28(DAT_0025dfc0,DAT_0025dfc4,DAT_0025dfc8,10);` (the "%i/%i" counter HUD; PS2 calls its twin `FUN_00347e58` from 00296c48 instead).

### Flag uses
PS2 (one use): `if (DAT_005f5518 == 2) { fVar3 = FUN_00112680(DAT_005e9098,0.3); if (fVar3 < 0.2) { fVar3 = (float)(int)*(short *)(&DAT_003f8480 + *(char *)(DAT_005f5514 + 0x12) * 0x18) - DAT_005e90f8; if (fVar3<0) fVar3=0; FUN_00341ba0(fVar3,0,1,1,buf); FUN_00211398(...draw text buf...); } } else { FUN_00211418(...draw icon with DAT_005cac18...) }`
BH mode (flag == 2): instead of the normal HUD element, show a blinking text of the remaining time: (limit from per-mission table) minus elapsed, clamped at 0.
PSP: `if (DAT_0025c324 == 2) { fVar3 = FUN_0000ec3c(DAT_0036ecc0,0x3e99999a); if (fVar3 < 0.2) { fVar3 = (float)(ushort)(&DAT_00252414)[*(int *)(PTR_DAT_0025c4a0 + 0x120) * 0x38] - DAT_00384668; ... FUN_001d8a60(...); FUN_000c7c2c(...) } } else {...}`.
The branch is PRESENT in the PSP. Differences:
- The time limit comes from the area table (`DAT_00252414`, stride 0x70, indexed by the game struct `+0x120`) instead of the per-mission record (`*(char*)(DAT_005f5514+0x12)` indexing `DAT_003f8480`, stride 0x18). The BH mission record pointer `DAT_005f5514` has no PSP equivalent.
- Elapsed time: PS2 uses `DAT_005e90f8`; the PSP uses `DAT_00384668`. In the PSP `00110730` resets `DAT_00384668` where PS2 `0036dea8` resets `DAT_005f5530` (the BH timer), so `DAT_00384668` = PS2 `DAT_005f5530`. So the PS2 formula uses a different timer variable than the PSP. Which is right for a restore: unclear (the PS2 code reads `5e90f8` here but increments `5f5530` for BH in 003413e8).

### BH-only callees/globals
- `FUN_00341ba0` -> `FUN_001d8a60` (strings 0.95): float -> time text (not BH-only).
- `FUN_00211398` -> `FUN_000c7c2c` (0.99), `FUN_00211418` -> `FUN_000c8db8` (0.94), `FUN_00112680` -> `FUN_0000ec3c` (0.9).
- `DAT_003f8480` (per-mission time-limit table, stride 0x18): no PSP match as such (the PSP reads area table `DAT_00252414` instead). `DAT_005f5514`: no PSP match.
- Note PSP `001def28` (called here, not by the PS2 twin) itself reads the flag: `iVar1 = 0x1f0; if (DAT_0025c324 != 0) iVar1 = 0x1f1;` (selects HUD icon 0x1f1 instead of 0x1f0). The PS2 twin `00347e58` has no such check.

### Class
`gate` (the BH branch is a small display branch and it is still there; only the data source differs).

---

## PS2 0036db70 -> PSP none

### Match
No PSP match. func_map has none. Confidence about 90% that it was removed.
Evidence: the only PS2 caller is the tail of `00289898` (-> PSP `0013a5c4`, strings 0.99): `if ((DAT_005f5518 != 0) && (DAT_005f5514 != 0)) FUN_0036db70();`. The PSP tail of `0013a5c4` ends with the 2-iteration loop and a bare `return;` with no call (and `0013a5c4` has no read of the flag at all). No PSP function contains the unique sequence `FUN_000c2738(0x17,-1,-1)` + `FUN_0013ddb8()` + `FUN_001106fc(rand>>15)` except `00110764` (the twin of 0036df00).
Equivalent PSP call-site: tail of `0013a5c4`, after `} while (iVar5 < 2);` before `return;`.

### Flag uses
1. PS2 (line 12-13 and the loop): `lVar2 = FUN_00292108(*DAT_005f5514,0,0,1,0); if ((3.0 <= DAT_005f5530) && (FUN_002629e8() != 0x15)) { ... }`.
   Reads `DAT_005f5514` (mission record), `DAT_005f5530` (BH timer, needs >= 3 s) and requires the game state is not 0x15.
2. Computes `uVar5` = the `+0x1f8` mask of the target actor found by `FUN_00292108` (or, if none, the OR of `+0x1f8` of all active players: `+0x208 & 0x100100000000`, `+0x29b == 0`, `+0x290 == -1`).
3. Loops over the 8 slots `DAT_003e9278[i]`: `if (slot && (slot+0x208 >>0x27 &1) && (slot+0x200 & uVar5)) { DAT_005f5518 = 2; rand -> FUN_0026a508(rand>>15); swap DAT_003f8388 if its slot is empty/not flagged; DAT_005f44b8 = 0; FUN_002081d8(0x15,-1,-1); FUN_0029ccc8(); return; }`.
   BH mode, in plain words: after 3 s of the mission, if any hostile actor (flag bit 0x27) overlaps the target's mask, the mission goes from state 1 to state 2 and changes to game state 0x15 (same sequence as 0036df00). My reading: "hunted target caught / mission result". The names are my inference; the code itself only shows the state change.
   There is no PSP trace (no loop over `DAT_002498dc` with `& 0x80` and `+0x200`). The PSP gets to flag == 2 by a different path: `00141384` calls `FUN_00110764(2)` when icon 0x1f1 collection counter reaches 10 (`iGpffffb760 == iGpffffb78c && 9 < iGpffffb78c`). There is no PS2 counterpart of that (PS2 `002936c8` counts only 0x1f0). So the trigger for state 2 is different between builds.

### BH-only callees/globals
- `FUN_00292108` -> PSP `FUN_001351f8` (graph:callees 0.96), probably shared (find actor by id).
- `FUN_002629e8` -> `FUN_0010ac38`; `FUN_0026a5b8` -> `FUN_0010fdd8`; `FUN_0026a508` -> `FUN_001106fc`; `FUN_002081d8` -> `FUN_000c2738` (inferred); `FUN_0029ccc8` -> `FUN_0013ddb8`.
- Globals: `DAT_005f5514` (current BH mission record) no PSP match; `DAT_005f5530` -> `DAT_00384668`; `DAT_003f8388` -> `DAT_0025d0e0`; `DAT_005f44b8` -> `DAT_0025dfbc`; `DAT_003e9278` -> `DAT_002498dc`; `DAT_005c4eb0` (player count) -> `DAT_0025de9c`; `DAT_003f1fd8` (player base, stride 0xf68) -> `DAT_0025c558`.

### Class
`bh-only`

---

## PS2 0036dea8 -> PSP 00110730

### Match
Correct. Confidence high (about 90%). func_map: graph:callees 0.87. Same calls: `FUN_00341dc8(0,&timer)` = `FUN_001d8c54(0,&DAT_00384668)` (init a timer struct to 0), then `FUN_0026a540(0)` = `FUN_0010ffe0(0)`. Both set the flag to 1.

### Flag uses
PS2: `DAT_005f5514 = &DAT_003f8470 + param_1 * 0xc; DAT_005f5518 = 1; FUN_00341dc8(0,0x5f5530); FUN_0026a540(0);`
BH mode: starts a BH mission: select mission record number `param_1`, set flag to 1 (mission running), reset the BH timer.
PSP: `DAT_0025c324 = 1; FUN_001d8c54(0,&DAT_00384668); FUN_0010ffe0(0);` The line `DAT_005f5514 = ...` is missing. In the PSP, the argument is not used at all (callers still pass one: `00147288` calls `FUN_00110730((int)DAT_00253b84)`; `001548d4:342` calls `FUN_00110730((int)(char)(&DAT_0024c18c)[iGpffff9bb8*0x80])`).
Where it would go back: first statement of `00110730`, before `DAT_0025c324 = 1`.
Callers: PS2 caller `002a6e20` (-> PSP `00147288`, 0.96): `FUN_0036dea8(*(undefined1*)(DAT_005f5514+0x12)); DAT_003f122c = (int)*(short*)(DAT_005f5514+2);` In the PSP caller, the `DAT_003f122c = ...` line (the level to load from the mission record) is gone: after `FUN_00110730(...)` it goes straight to `goto LAB_00147420`.
Layout note for the caller: PS2 `DAT_003f2940` (BH on in menu) = PSP `DAT_00253b37` (PS2 `DAT_003f293f` = PSP `DAT_00253b38`, one byte swapped); PSP sets `DAT_00253b37 = (char)uGpffff9abc` in `001475cc` where PS2 `0029d4d8` sets `DAT_003f2940 = (char)DAT_005f5518`. The PS2 table `DAT_003f8470` (stride 0xc units) has no PSP twin: unclear.

### BH-only callees/globals
`FUN_00341dc8` -> `FUN_001d8c54` (0.97, shared timer init). `DAT_003f8470` mission table and `DAT_005f5514`: no PSP match.

### Class
`bh-only` (the whole function exists to start a BH mission; the PSP keeps a cut-down copy: flag = 1, timer reset).

---

## PS2 0036df00 -> PSP 00110764

### Match
Correct, near-identical. Confidence very high (about 98%). func_map: graph:callers 0.91. The same "MK-Panel" string, same call order.
Differences: `FUN_002081d8(0x15,-1,-1)` -> `FUN_000c2738(0x17,-1,-1)` (state id 0x15 on PS2, 0x17 on PSP); `FUN_001ee658(0x465020,0)` -> `FUN_0009c9fc("MK-Panel",0)`; `(ulong)+0x208>>0x27&1` -> `(+0x20c & 0x80)`.

### Flag uses
PS2: `DAT_005f5518 = (undefined4)param_1;` at the top, then the shared state-change sequence, and `if (param_1 == 3) FUN_001ee658(0x465020,0);` (show the "MK-Panel" result panel).
PSP: `DAT_0025c324 = param_1;` at the top, same sequence, `if (param_1 == 3) FUN_0009c9fc("MK-Panel",0);`. Fully present.
PSP callers: `00141384` calls `FUN_00110764(2)` (new trigger, no PS2 twin, see 0036db70) and `001d8cf0` calls `FUN_00110764(3)` (timer reached the limit; `001d8cf0` = PS2 `002571d0`, but the timeout check is in PS2 `003413e8` which calls `FUN_0036df00(3)`; limit from table `DAT_0036ea28[area*3]` instead of `DAT_003f8480[mission*0x18]`).

### BH-only callees/globals
`FUN_0026a5b8` -> `FUN_0010fdd8`, `FUN_0026a508` -> `FUN_001106fc`, `FUN_0029ccc8` -> `FUN_0013ddb8`, `FUN_001ee658` -> `FUN_0009c9fc`, `DAT_003f8388` -> `DAT_0025d0e0`, `DAT_005f44b8` -> `DAT_0025dfbc`, `DAT_003e9278` -> `DAT_002498dc`. None BH-only except the use as a whole.

### Class
`gate` (a small flag setter plus the state transition; identical in PSP).

---

## PS2 00258260 -> PSP 000f9c9c (and inner 000f9bd4)

### Match
func_map is WRONG here (it says `00229c30` -> `000f9c9c`, but `00229c30` is an angle function). Correct match: PS2 `00258260` = PSP `000f9c9c` (wrapper) + `000f9bd4` (body). Confidence high (about 92%).
PS2 `00258260` is a wrapper plus the body in one function; the PSP splits it: `000f9c9c` does the lookup `FUN_001b4f60(*(iGpffff9c38+0x26c),param_1)` (= PS2 `FUN_0032e590`, func_map 0.89 maps to `001208d4`, but the PSP lookup used here is `001b4f60`: unclear which is right) and the `0x400` test, then calls `000f9bd4`, which equals PS2 `00258190` (func_map 0.94) exactly (the "InActive" body: clear 0x1000 flag in `+0x20c`, `+0x3c6` = 4 or 0, set `*0x87 = 2`).
Callers: PS2 `0035ad98` / `0035c0e8` -> PSP `001efdac` / `001f07ac` (`FUN_000f9c9c(param_1+0x10)` there).
Function (not callee) pairing: `FUN_0028c730` -> `FUN_001341b4` (0.98), `FUN_002c8a30` -> `FUN_001655d0` (0.82), `FUN_00222e70` -> `FUN_000cbc24` (0.81).

### Flag uses
PS2 (one use): `if (((param_1 != 0) && (lVar2 = FUN_0032e590(...,param_1), lVar2 != 0)) && (DAT_005f5518 == 0)) { if (DAT_003eba40 == 0) {...} else { if ((+0x208 & 0x400) == 0) return; ... } ... }`
BH mode: the whole "mark the actor inactive / clear flag 0x1000 / set InActive" handling is skipped, so in a BH mission the actor stays active.
PSP `000f9c9c`: `if (((param_1 != 0) && (iVar1 = FUN_001b4f60(...,param_1), iVar1 != 0)) && ((iGpffff9ac8 == 0 || ((*(uint *)(iVar1 + 0x208) & 0x400) != 0)))) { FUN_000f9bd4(); }`
The `DAT_005f5518 == 0` test is missing: the PSP always runs it (`iGpffff9ac8` = `DAT_003eba40`). Where it would go back: add `DAT_0025c324 == 0` (`&& iGpffff9abc == 0`) to the outer `if` in `000f9c9c`, right after `iVar1 != 0)`.

### BH-only callees/globals
None. `FUN_00258190` -> `000f9bd4` is shared.

### Class
`gate`

---

## PS2 00264c98 -> PSP 001109f0

### Match
func_map had none. Found by structure: PS2 `00264c98` = PSP `001109f0`. Confidence high (about 95%). The same 0x16-entry (0x15 < i) loop over a table of 4 words per entry (PS2 `DAT_003ea708`, PSP `UNK_0024ab78`), the same conditions (`+0x120` vs entry short at +0xe, then entry short at +0xc vs `+0x11c`, default ptr `param_1 + 0x144`), the same spline look-up `FUN_0011afc8` = `FUN_00016890` (func_map 0.94), the same min/max point-count test (`+8` / `+10` shorts), and the string `start_cam` appears in both. Caller: PS2 `00280260` (-> PSP `0012edf8`): `FUN_00264c98(param_1);` right after `FUN_00211530(...)` (= `FUN_000e9824`) is in the PSP `FUN_001109f0(param_1);` at the same place. func_map has no entry for `00211530`/`001109f0`.
Struct offsets: result slots at `param_1 + 0x1154 + i*4` (PS2) vs `param_1 + 0x114c + i*4` (PSP), i.e. PSP is 8 lower. `param_1+0x11c`, `+0x120`, `+0x144` unchanged.

### Flag uses
PS2: after the per-entry spline lookup (label `LAB_00264db0`, inside the loop body, executed for each matching table entry):
```
acStack_d0[0] = 0;
if (DAT_005f5518 != 0) FUN_00109dc0(acStack_d0,0x453038);          // "bounty_start"
if (*(param_1+0x11c) == 0xb0 && DAT_003f46fc != 0) FUN_00109dc0(acStack_d0,0x453048);  // "shop_start"
if (acStack_d0[0] != 0 && (lVar5 = FUN_0011afc8(iVar3,acStack_d0)) != 0 && 1 < *(short*)lVar5) {
    *(param_1+0x1154) = lVar5; *(param_1+0x1158) = 0; }
```
BH mode: if a spline named `bounty_start` exists in the level's spline set (and has more than one point), it replaces the normal spawn spline (slot 0, and the next slot is cleared). (Which string is at which address: by the order of strings in the index the first is `bounty_start` (0x453038), the second `shop_start` (0x453048); the flag-vs-string pairing is the natural reading of the code but I did not read the raw bytes.)
The second line is not BH: it is the same override for the shop (level 0xb0, `DAT_003f46fc` = "in shop" flag, set in `0030a998`); it is also gone from the PSP (no `shop_start` string in `dump_psp`).
PSP: the loop ends with the `if (*piVar8 != 0) {...}` block and falls to `LAB_00110b20: iVar6++; ...`. No buffer, no string copy, no override. Neither string exists in the PSP binary dump.
Where it would go back: in `001109f0`, after the closing brace of `if (*piVar8 != 0) { psVar3 = FUN_00016890(...); ... }` and before `LAB_00110b20:`. It needs: a 64-byte buffer, `FUN_000050ac` (= `FUN_00109dc0`, func_map 0.96; PSP `FUN_000050ac(buf,"...")` is already used in `0012edf8` as a string copy), the saved `*piVar8` (the PS2 reuses `iVar3`, the base ptr from before the lookup), and the strings re-added to the rodata. The PSP also needs the table slot address, `iVar9 + 0x114c` (slot 0 = `param_1 + 0x114c`, slot 1 = `param_1 + 0x1150`).

### BH-only callees/globals
- `FUN_00109dc0` -> `FUN_000050ac` (shared copy function, exists).
- Strings `bounty_start`, `shop_start`: no PSP copy. `DAT_003f46fc`: no PSP match checked (unclear, not BH).

### Class
`logic` (real BH behaviour: spawn on the BH spline; the PSP version is the plain function).

---

## Summary
- PSP matches: 0036d8b8=0010edc8, 0036dea8=00110730, 0036df00=00110764, 00299838=001444e0, 00264c98=001109f0 (new, not in func_map), 00258260=000f9c9c+000f9bd4 (func_map entry wrong); 0036db70 has no PSP counterpart (confirmed by the missing call at the tail of 0013a5c4).
- The PSP still has the flag (`DAT_0025c324`, also shown gp-relative as `uGpffff9abc`/`iGpffff9abc`) and keeps most BH gating and the timer path. What was removed: `DAT_005f5514` (the per-mission record, and the `DAT_003f8470`/`DAT_003f8480` tables, replaced by area-indexed tables), the `bounty_start` spline override in 00264c98, the `DAT_005f5518 == 0` check in 00258260, and the whole hunter-detection function 0036db70 with its call in 0013a5c4.
- Classes: gate = 00299838, 0036d8b8, 0036df00, 00258260; logic = 00264c98; bh-only = 0036db70, 0036dea8.
- Things I could not settle: the PSP track 0x288 vs PS2 0x2b9 (BH music); which timer var (`5e90f8` vs `5f5530`) the HUD should use; PSP `00141384` calling `00110764(2)` on the 10th 0x1f1 pickup (PSP-only, no PS2 counterpart).

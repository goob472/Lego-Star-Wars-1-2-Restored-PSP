# spec_coexist: sharing the PSP flag DAT_0025c324 between PSP "Challenge" mode and restored Bounty Hunter (BH)

All addresses are Ghidra/module-relative PSP addresses (BOOT.BIN as loaded, base 0). gp = 0x262868, so `iGpffff9abc` / `-0x6544(gp)` == `DAT_0025c324`.
Facts are marked FACT; inferences are marked INFERENCE. Companion draft: `draft_coexist.c`.

## 0. Headline

1. The PSP flag is the same state machine as PS2 `DAT_005f5518`: 0 off, 1 running, 2 success, 3 timed out (+ a PSP-only 4 = "parked, leaving to hub"). PSP did not delete BH; it re-purposed the whole machine for a mode called **Challenge** (FACT: text IDs 50 "Challenge complete", 54 "Out of time", 62 "Best time", 99 "Challenge" exist in `stuff/text/english.txt`; the level-select menu 00153bd0 has three columns Story / Free Play / Challenge, column index `iGpffffb96c` = 0/1/2).
2. Challenge = in a story level whose table flag has bit 0x10, collect 10 type-9 pickups (HUD icon 0x1f1, counter "%i/%i" out of 10) before a per-level time limit (default 600 s) runs out. Success sets flag 2 (00141384), timeout sets flag 3 (001d8cf0). Both go through 00110764 which shows the "MK-Panel" result and leaves the level.
3. So BH and Challenge can share the flag and its setters/timer/HUD time text. What differs is the content: pickups (Challenge needs type-9 pickups; BH must have none), time limit source, success trigger, results screen, HUD counter, music track. Everything below follows from that.
4. The boss levels never touch the flag (section 4).
5. Coexistence rule (section 6): a new global `bh_active` (0/1) plus `bh_mission` pointer, and the single predicate `bh_on() = bh_active && DAT_0025c324 != 0`. PSP gates that already behave like PS2 are left alone. Gates where PSP differs get a hook that does the PS2 thing only when `bh_on()`. Gates that PSP lacks (the 17 missing PS2 gates, section 5.3) must test `bh_on()`, never the raw flag, so Challenge is untouched.

## 1. What the PSP mode is, evidence

FACT (code):
- Menu 00153bd0 (level select): column `iGpffffb96c` 0 = Story (loads level, `uGpffff9ac8 = 0`), 1 = Free Play (`uGpffff9ac8 = 1`), 2 = Challenge. Column 2 is only reachable when the level record `DAT_0036ea21[lvl*0xc] != 0` (level already completed), except levels with table flag 0x40 (the 3 boss levels) where an uncompleted level jumps straight to column 2.
- For an ordinary level, column 2 falls into the same path as column 1 (`FUN_00150d10`, `FUN_000c2738(0x12,..)`) and arrives at the 2-player character menu 001548d4. 001548d4 state 4 (start): `if (iGpffffb974 == 0 && iGpffffb96c == 2) FUN_00110730(...)` at **0x001552e0** -> flag = 1. (The argument is ignored by 00110730, which does `li a0,1` itself.)
- For a boss level (table flag 0x40) column 2 goes to state 4 of 00153bd0, which sets `iGpffff9bb8 = 0xb0` (go to the hub); it never reaches 001548d4 and never sets the flag.
- 00147288 (post-level "continue/retry" screen result handler): `DAT_00253b37` (= saved copy of the flag, see 001475cc) non-zero -> reload the same level and call `FUN_00110730` at **0x00147364** again (retry the challenge). Levels with table flag 0x40 skip the whole thing (branch at 0x001472f0).
- 001475cc @ **0x00147718**: `lw a0,-0x6544(gp)` then `sb a0,0xa7(s4)`: copies the flag into `DAT_00253b37` (results struct 0x253a90 + 0xa7). The block `if (DAT_00253b37 != 0)` (decompile line ~254) is the Challenge results screen: for value 2 it awards `DAT_0036ec50 += 2`, `DAT_0036ec52 += 1`, popup id 0x32, marks `DAT_0036ea27[lvl*0xc] = 1` (challenge completed once), and a time bonus `(par - elapsed) * 0x96`; for any other non-zero value it just shows the screen with "first-time = false". It queues screens 0x1a, 5/6 (icon list from `PTR_DAT_00252404[lvl*0x1c]`), 0x16, 9, 10, 0xb, 0xc.
- Pickup: 001d2124 spawns/collects collectible slots 0..9. With flag == 0 slot type 9 is skipped; with flag != 0 **only** type 9 is processed (0..8 skipped). Type 9 -> `FUN_001d203c` (sets `DAT_0025c5d8 = 0x1f1`, `DAT_0025dff4++` capped at 10, plays "MK-Pickup"). Update/draw loops 001d3988 and 001d3fb8 have the same "flag != 0 -> only type 9" logic (PS2 version of both: flag != 0 -> skip everything).
- 00141384: when an effect icon of type 0x1f1 finishes (`iGpffffb760 + 1 == iGpffffb78c` and `iGpffffb78c > 9`) -> `FUN_00110764(2)` (success). 0x1f0 (normal minikit canister) only bumps `uGpffffb790` (cap = `DAT_0036ea25[lvl*0xc]`). Icon 0x1f2 is unrelated.
- Timer 001d8cf0: `DAT_0025c324 == 1`, `PTR_DAT_0025c4a0+0x120 != -1` and level table flag `(+0x2e) & 0x10`: ticks `DAT_00384668` (via 001d8c90) and when `elapsed >= (float)(&DAT_0036ea28)[lvl*3]` calls `FUN_00110764(3)`.
- `DAT_0036ea28[lvl*3]` is the per-level float at +8 of the 12-byte level record (`DAT_0036ea20 + lvl*0xc`). It is initialised at new game to the par `(ushort)table[+0x38]` (0011004c: `puVar3[0x6a] = (float)*(ushort*)...`). 00113ef4 sets table `+0x38` to **600** for levels with `(flags & 0x50) == 0x10` and to 300 for flag-4 time-trial levels. So the Challenge time limit is 600 s by default. HUD uses `(ushort)table[+0x38] - DAT_00384668` (0010edc8 at 0x10ee44, 00143bc4 at 0x144200), the timeout uses the float `0036ea28`.
- 0x0036ea20 per-level record (stride 0xc): +0 `ea20` ?, +1 `ea21` level completed, +5 `ea25` minikit count of the level, +7 `ea27` challenge completed (set in 001475cc), +8 float `ea28` limit/best time.

INFERENCE: the Challenge mode is the PS2 BH machinery (flag, setters, timer, "MK-Panel" panel, time HUD, results block) reused by the PSP developers with per-level tables instead of the BH mission record. "10 collected" -> flag 2 replaced "target caught" -> flag 2.

## 2. PSP functions that write the flag (complete: grep of dump_psp and of asm_psp, both for `-0x6544(gp)`; no absolute `lui/addiu 0x25c324` form exists)

| Function | Instruction | Effect |
|---|---|---|
| 00110730 | 0x00110738 `sw a0,-0x6544(gp)` (a0 = 1) | flag = 1; `FUN_001d8c54(0,&DAT_00384668)` resets the timer; `FUN_0010ffe0(0)`. Argument ignored. Callers: 00147288 @0x147364 (retry), 001548d4 @0x1552e0 (menu start). |
| 00110764(v) | 0x00110778 `_sw s0,-0x6544(gp)` | flag = v. Then same state-change as PS2 (`FUN_000c2738(0x17,-1,-1)`, `FUN_0013ddb8`, random player swap), `v == 3` shows "MK-Panel". Callers: 00141384 `(2)`, 001d8cf0 `(3)`. |
| 00125d3c | 0x00125e28 read, 0x00125e38 `sw a0,-0x6544(gp)` | if flag != 0: flag = 4. Taken when the requested level id is 0xb0 (hub) or (freeplay and `DAT_0024c160[id*0x20] & 0x20`). Meaning: "leaving to hub, flag parked at non-zero". PSP-only (no PS2 equivalent). |
| 000f58e0 | 0x000f5f98 (delay slot of `beql` at 0xf5f94) and 0x000f5fc8 `sw zero,-0x6544(gp)` | flag = 0 at NewLevel when the NEW level's table index `iGpffff9bdc == -1` (hub / non-story), or table byte `+0x3c == -1`, or `(table +0x2e) & 0x10 == 0`. So Challenge (and BH) only survive into levels that carry table flag 0x10. |

There is no other writer. 001475cc line `DAT_00253b37 = (char)uGpffff9abc` is a read.

## 3. PSP functions that read the flag, with behaviour per value

Value meaning: 0 off, 1 running, 2 success, 3 timeout, 4 parked (hub transition). "!=0" means every non-zero value behaves the same.

| PSP function (PS2 twin) | Read address(es) | Behaviour |
|---|---|---|
| 0010cc44 (002615e0) | 0x10ccd0 | Pause/main menu item 2 (`DAT_0025c060 == 0`): `flag==0 && DAT_0025c328==0` -> open screen 7; else "MenuNoEntry". !=0 refuses. Same as PS2. |
| 0010ce10 (00261770) | 0x10cea0 | Menu panel background: `flag==0 && c328==0` -> full alpha, else half alpha. !=0 dims. Same as PS2. |
| 0010edc8 (0036d8b8) | 0x10ede4 | HUD element. `flag == 2`: every 0.2 s blink shows remaining time `(ushort)table[+0x38] - DAT_00384668` (>= 0). Other values (0,1,3,4): draws normal icon (FUN_000c8db8). Then ALWAYS `FUN_001def28(DAT_0025dfc0, DAT_0025dfc4, DAT_0025dfc8, 10)` (the "x/10" counter, PSP-only). Differs from PS2 in: the limit source (PS2 mission record +0x10) and the extra counter. |
| 0012e338 (0027ef70) | 0x12e530, 0x12e554, 0x12e568 | Scene-transition setup: flag != 0 and `DAT_0024c160[id*0x20] & 0x40` (per-level-id record bit) takes the same branch as `DAT_0025dee8`. Same expression on PS2. !=0. |
| 00142230 (HUD fades, PSP-only content) | 0x142334, 0x14241c | `c328 == 0`: flag != 0 keeps `DAT_0025e134 = DAT_0025ce5c + 1.0` (counter HUD stays faded in), scales target by `(1 - DAT_0025c768)` while a jingle plays (`DAT_0025c6fc != 0`), and the normal minikit-HUD fade `DAT_0025e140` only runs when flag == 0. !=0. PS2 has no equivalent branch, harmless in BH. |
| 00142f40 (00296c48) | 0x143008, 0x1437ec, 0x143894, 0x1438e4, 0x143960 | HUD composer. (a) icon-style `local_30 = 1` when flag != 0 (same as PS2 `iStack_10c`). (b) per-weapon/minikit icon block only when flag == 0 (same as PS2). (c) `FUN_001febac` only flag == 0 (same as PS2 `FUN_003696d8`). (d) the "%i/%i" counter `FUN_001def28` is drawn for levels with flag `0x10`: flag == 0 -> `DAT_0025dfc0,fc4,dff8` (minikits), flag != 0 -> `...,dfc8` (Challenge pickups). **PS2 draws no counter in BH**: DIFFERS. (e) bonus-icon block only flag == 0 (same as PS2). |
| 00143bc4 (002985c8) | 0x144068 | Time HUD: `iGpffffb680 == 0 && flag != 0` -> draws `(ushort)table[+0x38] - DAT_00384668` (>= 0) via FUN_001d8a60 + FUN_000c7c2c at 0x144200-0x14424x. Same structure as PS2; only the limit source differs. !=0. |
| 001444e0 (00299838) | 0x144634, 0x1446c4, 0x1463ac | Music: flag != 0 and `DAT_0025c6fc == 0` plays track entry 0x288 once (cache `DAT_0025c75c`, played-bit in save block); `uVar14 = 1` suppresses every ambient/area stinger; last block `DAT_0025c768` fade target forced to 1.0 while flag != 0. Same as PS2 but PS2 plays track 0x2b9. Both ids exist in the PSP table at 0x253540 (FACT, read from BOOT.BIN: 61 entries including 0x288 and 0x2b9). !=0. |
| 001475cc (0029d4d8) | 0x147718 | Copies flag into `DAT_00253b37`. Results block as described in section 1: value 2 = success path (bonus, `ea27` set); 1/3/4 = no bonus. |
| 001d01b0 (0033a558) | 0x1d01f0 | Pickup feedback (sound, fly-to-HUD effect): `if (flag != 0) return`. Same as PS2. !=0. |
| 001d2124 (0033add8) | 0x1d2188, 0x1d21a4 (+ early test `0x10cc(PTR_DAT_0025c4a0)` at 0x1d2134) | Collectible pickup scan. flag == 0: skips slot type 9. flag != 0: processes ONLY type 9 (and skips 4/5/9 when `c328 != 0`). **PS2: flag != 0 -> returns 0 immediately.** DIFFERS. |
| 001d2770 (0033bee8) | 0x1d2794 | "MK-Appear" effect: skipped when `c328 != 0 || flag != 0`. Same as PS2. !=0. |
| 001d2b10 (00338ad0) | 0x1d2bcc, 0x1d2be4 | Coin spawn: flag != 0 -> `param_4 = 0` (no value). Same as PS2. !=0. |
| 001d3988 (0033b1e8) | 0x1d3b38 | Collectible per-frame update: flag != 0 -> only type 9 updated. **PS2: flag != 0 -> early return.** DIFFERS. |
| 001d3fb8 (0033b788) | 0x1d4130, 0x1d4140, 0x1d42bc | Collectible orientation/shadow: flag != 0 -> only type 9 processed (and type 9 forced "in range"). **PS2: whole function skipped.** DIFFERS. |
| 001d8cf0 (003413e8) | 0x1d8e60, 0x1d8e6c | Per-frame timer. Only value == 1: if level has table flag 0x10 tick `DAT_00384668`; `elapsed >= (float)0036ea28[lvl*3]` -> 00110764(3). Limit source DIFFERS (PS2: mission record +0x10, here the per-level float). Then calls 00141384 (pickup completion, which can call 00110764(2)). |
| 001def28 (00347e58) | 0x1def2c | Counter HUD: icon 0x1f1 if flag != 0 else 0x1f0, `FUN_0020cf60(buf,"%i/%i",a,10)`. Drawn only if param_1 (fade) > 0. PS2 twin is never called in BH. |

Not readers of the value but part of the mode: 00141384 (calls `00110764(2)`), 001548d4 / 00147288 (call `00110730`), 00153bd0 (column select), 00126d80 / 00110338 / 00127644 (progress counting of `ea27`, `ea28`).

## 4. Confirmation: the boss levels never touch the flag

FACT:
- Level table (0x2523dc, stride 0x70, 32 rows read from BOOT.BIN): rows 29, 30, 31 are `maul` (e1_boss), `dooku` (e2_boss), `vader` (e3_boss). Their flag byte at +0x2e is **0x40** (no 0x10). All ordinary story levels carry 0x10 (0x10/0x11/0x18/0x31); bonus/cantina/ending rows carry 0x02/0x04/0x08/0x0c/0x0d.
- Hub `map.txt` (psp_extract/levels/map/map/map.txt): splines `door_to_E1_boss` -> level `maul_A`, `door_to_E2_boss` -> `dooku_b`, `door_to_E3_boss` -> `vader_A`; obstacles `E1_boss`/`E2_boss`/`E3_boss` with objects `door_e1_boss` etc. (lines 470-480, 684-700). These doors load the level through the normal door/level-change path, nothing there references the flag (the flag is not readable from scripts).
- The only code that can set the flag to non-zero is 00110730 and 00110764. 00110730 is called from 00147288 (guarded: table flag `& 0x40` skips the call, branch at 0x001472f0) and from 001548d4 (never reached for 0x40 levels: 00153bd0 column 2 of a 0x40 level goes to the hub state 4, columns 0/1 load the level directly without 001548d4 char select Challenge branch). 00110764 is only called with the flag already running (00141384 needs type-9 pickups which only exist when flag != 0, 001d8cf0 requires flag == 1).
- On entering any level, 000f58e0 clears the flag unless the new level has table flag 0x10; a boss row has 0x40, so the flag is forced to 0 on every boss-level load, and the hub (table index -1) also forces 0.
- 0x40 rows are also skipped by retry (00147288), by pause-menu gates elsewhere only through `DAT_0024c160 & 0x40` (per-level-id bit, a different table) which is identical on PS2.
INFERENCE: therefore in `maul_A`, `dooku_b`, `vader_A` and the hub `DAT_0025c324 == 0` always and `bh_on() == 0` always. A stale `bh_active == 1` is harmless because `bh_on()` also requires the flag. No boss-level code needs patching.

## 5. The 35 PS2 BH gates against PSP

### 5.1 Present on PSP and already correct when bh_on (leave unchanged)
00247098->000f58e0 (clear rule, same 0x10 test), 002615e0->0010cc44, 00261770->0010ce10, 0027ef70->0012e338, 00299838->001444e0 (music, see 5.2 for the track), 0033a558->001d01b0, 0033bee8->001d2770, 00338ad0->001d2b10, 0036df00->00110764, 003413e8->001d8cf0 (timer machinery, limit source in 5.2), 002985c8->00143bc4 and 0036d8b8->0010edc8 (time HUD, limit source in 5.2), 00296c48->00142f40 (all but the counter, 5.2).

### 5.2 Present on PSP but PSP behaviour differs: needs a bh_on branch (hooks in section 7)
| PS2 gate -> PSP | Difference | Needed when bh_on |
|---|---|---|
| 0033add8 -> 001d2124 | PSP processes type 9 | return 0 at once (HK10) |
| 0033b1e8 -> 001d3988 | PSP updates type 9 | return at once (HK8) |
| 0033b788 -> 001d3fb8 | PSP processes type 9 | return at once (HK9) |
| 00296c48 -> 00142f40 + 0036d8b8 -> 0010edc8 | PSP draws the "%i/%i" counter via 001def28 (icon 0x1f1) | suppress counter (HK7 in 001def28 covers all 3 call sites: 0x143.. x2 and 0x10ef3c) |
| 003413e8 -> 001d8cf0 | limit = `0036ea28[lvl*3]` (600 s) | limit = BH mission record `+0x10` (180 s) (HK4) |
| 0036d8b8 -> 0010edc8, 002985c8 -> 00143bc4 | remaining time uses table `+0x38` (par 600) | use mission limit (HK5, HK6) |
| 00299838 -> 001444e0 | plays 0x288 (Challenge music); PS2 plays 0x2b9 | cache entry for 0x2b9 (HK11) |
| 0029d4d8 -> 001475cc | the `DAT_00253b37 != 0` block is the Challenge results (per-level tables, popup 0x32, `ea27`) | BH results must use BH data. Out of scope here (results helper). This spec only provides `bh_saved` (HK3) so that the results code can branch. |
| 0036dea8 -> 00110730 | no mission record / level set after the call | BH start wrapper `bh_start(i)` in draft (does 00110730 then sets `bh_mission`, `bh_active`); restart goes through 00147288 (HK2). |
| (PSP-only) 00125d3c | state 4 (leave to hub) | none: 4 is non-zero so every gate still reads "BH mode" until the hub load clears the flag; the timer (==1) stops, flashing time (==2) stops, as for Challenge. |

### 5.3 Missing on PSP (17 of the 35); each must be added with `bh_on()` (NOT the raw flag)
0024abd0, 0024c0c8, 00258260, 00261c48, 00262a98, 00264c98, 00265120 (two sites), 0027d908, 0027ea98, 00281910, 00289898, 002b1938, 002b2ac8 (PSP 0015b84c does not read the flag), 002d89c0, 00306300 (PSP 0019d1f8, no flag read), 0030bb40, and bh-only 0036db70 (target-caught check, sets flag 2 through 00110764(2); hook the tail of 0013a5c4). These belong to other specs; the coexistence rule they must follow: **condition = `bh_on()`**. Using the raw flag would activate the BH behaviour in Challenge (e.g. 0024abd0 returns 0 before spawning characters, 0030bb40 drops the level's cutscenes, 001149cc replaces animation sets).

(35 = 18 present: 00247098, 002615e0, 00261770, 0027ef70, 00296c48, 002985c8, 00299838, 0029d4d8, 0033a558, 0033add8, 0033b1e8, 0033b788, 0033bee8, 00338ad0, 003413e8, 0036d8b8, 0036df00, 0036dea8; plus 17 missing.)

## 6. Coexistence design

New state (blob data):
- `u32 bh_active` : 1 while the current run was started as a BH mission. Meaningless unless the flag is non-zero.
- `const bh_record *bh_mission` : pointer to the active record (10 records x 0x18 bytes, table owned by another spec; fields +0 hunter char u16, +2 level id u16, +4 name text u16, +6 desc text u16, +0x10 time limit u16 (180), +0x12 own index u8).
- `float bh_limit_f32`, `u16 bh_limit_u16` : mission time limit, set by `bh_start` (hooks read them through a patched base register, see below).
- `u32 bh_keep_next` : one-shot, set by `bh_start` and by the retry hook; stops the 00110730 entry hook from clearing `bh_active`.
- `u32 bh_saved` : snapshot of `bh_on()` taken when 001475cc copies the flag into `DAT_00253b37`; the results screen and the retry (00147288) use it.
- `u32 bh_one` = 1 : fake "non-zero" word for the collectible hooks.

Predicate: `bh_on() := bh_active != 0 && DAT_0025c324 != 0`.

Lifetime rules:
1. A Challenge start (menu 001548d4 -> 00110730) clears `bh_active` via the 00110730 entry hook (HK1) unless `bh_keep_next`.
2. BH start (`bh_start(i)`): sets `bh_mission`, limits, `bh_keep_next = 1`, calls 00110730 (flag = 1, timer reset), then `bh_active = 1`. The caller sets the level to load (menu/launch spec).
3. The flag is cleared by the game (000f58e0) when a non-0x10 level or the hub loads. `bh_active` is deliberately left alone: a stale 1 is harmless because `bh_on()` needs the flag, and the next 00110730 resets it (rule 1).
4. Retry: 00147288 re-calls 00110730 only if `DAT_00253b37 != 0`; HK2 sets `bh_keep_next = bh_saved` just before so a BH run restarts as BH (same level index `0xf4(s1)`, same `bh_mission`).
5. Boss levels / hub: flag 0, hence `bh_on() == 0` (section 4).

Per PSP gate (the user asked for an explicit rule for each):

| Gate | bh_on | else (Challenge, flag != 0) | flag == 0 |
|---|---|---|---|
| 000f58e0 clear | same (flag cleared on non-0x10 / hub / boss levels) | same | n/a |
| 00110730 | BH start calls it | stock (+ HK1 clears bh_active) | n/a |
| 00110764(2/3) | PS2 behaviour; BH success = `bh_target_defeated()` -> `00110764(2)`; timeout from 001d8cf0 | stock | n/a |
| 00125d3c (->4) | stock | stock | n/a |
| 0010cc44, 0010ce10, 001d01b0, 001d2770, 001d2b10, 0012e338, 00142230 | stock (already PS2) | stock | stock |
| 001d2124, 001d3988, 001d3fb8 | return at once (no pickups at all, as PS2) | type 9 only (stock) | type 0..8 (stock) |
| 001def28 counter | not drawn | stock "%i/10" | stock minikit counter |
| 001d8cf0 timeout | limit = `bh_limit_f32` (record +0x10) | `0036ea28[lvl*3]` | not applicable (needs ==1) |
| 0010edc8 / 00143bc4 remaining time | `bh_limit_u16 - DAT_00384668` | `table[+0x38] - DAT_00384668` | not shown / icon |
| 001444e0 music | entry for 0x2b9 | entry for 0x288 | stock |
| 001475cc results block | BH results (other spec) via `bh_saved` | Challenge results (stock) | stock level results |
| 00147288 retry | `bh_keep_next = bh_saved` then stock jal 00110730 | stock | n/a |
| 00141384 `00110764(2)` on 10 pickups | cannot trigger (no type-9 pickups exist in BH) | stock | cannot trigger |
| the 17 missing gates | add with `bh_on()` | absent (Challenge unchanged) | absent |

Why the type-9 hooks are required in BH: PS2 BH hides/disables all collectibles; PSP with flag != 0 keeps type 9 alive. If the story levels contain type-9 slots the player could pick 10 and trigger flag 2 (BH "success") through 00141384. The hooks remove that.

## 7. Hook points (inject.py conventions)

inject.py (tools\inject.py) overwrites 2 instructions at the hook address (`j tramp; nop`), and the trampoline saves GPRs 1-15, 24, 25, 31 into `regs[34]` (index = register number), calls the handler (a0 = regs), restores GPRs from regs[] (so a handler can edit them), executes the 2 displaced instructions, `j ADDR+8`. FPU registers are NOT saved/restored: a handler may write an FPU register on purpose (HK7) and must otherwise not run float code. The 2 displaced instructions must be non-branch and ADDR+4 must not be a branch target. All hook pairs below were chosen with that rule (checked against asm_psp; inject.py itself re-verifies).

| # | Address | Displaced pair | Registers | Handler action |
|---|---|---|---|---|
| HK1 | 0x00110730 | `addiu sp,sp,-0x20 ; li a0,1` | - | `if (!bh_keep_next) bh_active = 0; bh_keep_next = 0;` |
| HK2 | 0x00147350 | `sw s0,-0x58bc(gp) ; sw a0,-0x6570(gp)` | - | `bh_keep_next = (bh_saved && DAT_00253b37 != 0);` (executes on the 00147288 path just before `lbu a0,0xa7(s1)`; see risk 3) |
| HK3 | 0x00147718 | `lw a0,-0x6544(gp) ; sb fp,0xf4(s4)` | - | `bh_saved = bh_on();` (same moment the flag is copied to `DAT_00253b37`) |
| HK4 | 0x001d8ec0 | `lwc1 f13,0x1a8(a0) ; c.lt.s f12,f13` | a0 = lvl*0xc + 0x36e880 | `if (bh_on()) regs[4] = (u32)&bh_limit_f32 - 0x1a8;` so the displaced lwc1 loads the BH limit. Compare and the following `bc1t` -> 00110764(3) stay stock. |
| HK5 | 0x0010ee44 | `lhu a0,0x38(a0) ; mtc1 zero,f20` | a0 = table row | `if (bh_on()) regs[4] = (u32)&bh_limit_u16 - 0x38;` |
| HK6 | 0x00144200 | `lhu a0,0x38(a0) ; mtc1 zero,f20` | a0 = table row | same handler as HK5 |
| HK7 | 0x001def28 | `addiu sp,sp,-0x80 ; lw a2,-0x6544(gp)` | f12 = fade (param_1) | `if (bh_on()) asm("mtc1 $0,$f12");` the function draws only for `0.0 < param_1` |
| HK8 | 0x001d3998 | `lw a0,0x10cc(a3) ; swc1 f20,0x54(sp)` | a3 = game struct | `if (bh_on()) regs[7] = (u32)&bh_one - 0x10cc;` -> value != 0 -> `bne a0,zero,0x1d3f70` (return) at 0x1d39dc |
| HK9 | 0x001d3fbc | `lw t0,0x10cc(a0) ; move a3,a2` | a0 = game struct | `if (bh_on()) regs[4] = (u32)&bh_one - 0x10cc;` -> `bne t0,zero,0x1d4628` at 0x1d4004 |
| HK10 | 0x001d2134 | `lw a0,0x10cc(a1) ; sw s1,0x24(sp)` | a1 = PTR_DAT_0025c4a0 | `if (bh_on()) regs[5] = (u32)&bh_one - 0x10cc;` -> `bne a0,zero,0x1d245c` at 0x1d215c, returns 0 |
| HK11 | 0x00144628 | `lw t0,-0x616c(gp) ; li s5,0` | - | `if (bh_on()) { cache = lookup(0x2b9) } else { cache = lookup(0x288) }` writing `DAT_0025c75c`; lookup = 00140874(id) returns entry pointer. Separate played-bit per entry, so both tracks coexist. |

Notes: the +0x10cc word is the game struct's "no collectibles" word (set at level setup by 0012edf8 at its store near decompile line 356 = PS2 00280260). Redirecting only the three reads avoids touching other users of that word (001cfa6c, 001d05fc, 001d0e9c, ... which are collectible init/draw). If an assembler-level `return` stub is preferred over the register trick, the early-return targets are 0x1d3f70 (001d3988), 0x1d4628 (001d3fb8), 0x1d245c (001d2124, returns v0 = 0 after epilogue).

Everything else (the 17 missing gates, target-caught check, results, menu, launch) belongs to other specs and only needs `bh_on()`, `bh_mission`, `bh_start`, `bh_target_defeated` from `draft_coexist.c`.

## 8. Open questions / risks (INFERENCE, not facts)

1. Are type-9 pickups really present in the story levels, or only spawned by Challenge-only script/level data? Either way HK8-10 are safe (they only act when `bh_on()`), they are cheap insurance. If type 9 never exists outside Challenge, HK8-10 could be dropped.
2. Level-placed minikit canisters (icon 0x1f0, `MK-Appear`/`MK-Loop`) and `FUN_001d1f28`/`FUN_001deddc`/`FUN_001d1d68` pickups (types 3/4/5): with flag != 0 they are skipped by the same loops, as on PS2. Not independently verified in a running game.
3. HK2: the instruction pair at 0x147350 also runs for non-retry paths of 00147288; `bh_keep_next` stays set until the next 00110730 entry (HK1 clears it). Worst case: a BH run is followed by a menu path that never calls 00110730 and the next 00110730 is a Challenge start: it would wrongly keep `bh_active = 1`. Fix: HK1 also resets `bh_keep_next` unconditionally (done) and BH start sets it right before its own call; for HK2, make the handler set `bh_keep_next = bh_saved && DAT_00253b37 != 0`. If inject.py rejects 0x147354 as a branch target, alternative pair 0x147348 `sw v0,-0x6448(gp) ; li a0,-1`.
4. 00110730/00110764 still use a random/player-swap sequence (00110764) and state 0x17 (PS2 0x15). For BH success this is the same machine, no change needed. Whether `FUN_000c2738(0x17,...)` shows a usable BH result screen is for the results spec.
5. BH time limit is 180 s (record +0x10). Challenge default is 600 s. The BH record table and `bh_start` are not defined here; draft only assumes the record layout from IMPL_BRIEF.
6. 001475cc is called twice per level change (once with param_2 = 0 on leaving the old level, once with 1 after the new level is set up, at 0x000f5xxx "FUN_001475cc(iGpffff9bdc,1)" and `FUN_001475cc(iGpffffb654,0)`). HK3 sets `bh_saved` on both, mirroring `DAT_00253b37` exactly; consumers must use the pair `(DAT_00253b37 != 0 && bh_saved)`.
7. Table `+0x38` par is 0 in the file for every row and is filled at runtime by 00113ef4 (600/300); `bh_limit_u16` replaces it only in the two HUD reads. `0036ea28` is part of the save block (0x36e880, 0x408 bytes): the BH design deliberately never writes it.
8. Flag 4 and the results screen: leaving a BH mission to the hub sets 4 (00125d3c) and 001475cc then treats it like a failure ("non-2"). That is the same for Challenge today; confirm it is acceptable for BH.
9. Hub exit: the `bounty` obstacle (map.txt line 808, `door_bounty`, camera `bounty_cam`) and the menu/launch of missions are out of scope here.
10. Music: 0x2b9 exists in the PSP track table (checked in BOOT.BIN), but whether its audio data (bank/stream) exists in the PSP build was not checked (assets.md says PS2-only audio = music/cutscene only).

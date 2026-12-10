# LSW1 AI-script commands and minikit puzzles: port to the PSP engine

Sources: LSW1 SLUS_210.83 (work/lsw1_SLUS_210.83.elf, Ghidra dump work/dump_lsw1, area files work/lsw1_areacode/*.c).
PSP: work/inject/in/BOOT.BIN (gp 0x262868).
Nothing was run in game. All C/S files were compile-checked with zig (`-Wall -Wextra`, no warnings).

## Files

| File | State | Contents |
|---|---|---|
| work/lsw1_levels/src/lsw1_cmds2.c / .h | new | ForceFreeze, UsingForceFreeze, SetDefensive, CanCollectCoins, CollectedCount, LocatedCollectable, GoToCollectable, DumpCollectables, SetFormationCommander, BoulderSection |
| work/lsw1_levels/src/lsw1_cmds2_thunks.S | new | Game-ABI thunks. Section `.text.l1cmd2`, `.p2align 2` |
| work/lsw1_levels/src/game_syms_cmds2.txt | new | GAMEL1Q_* symbols |
| work/lsw1_levels/src/hooks_cmds2.txt | new | `wrap 0x00111df4 l1c2_stud_pre,-` (coin droid stud count) |
| work/lsw1_levels/src/lsw1_puzzles.c / .h | new | Build-order check, Gungan_E, Kamino_C, Kamino_D, Factory_B, Bonus_B, complete-gizmo |
| work/lsw1_levels/src/game_syms_puzzles.txt | new | GAMEL1P_* symbols |
| work/lsw1_areacode/port_cmds_puzzles.diff | new | Exact diffs for the existing files (also listed in full below) |

How the files get built:
- build_lsw1.sh compiles every `src/*.c` / `*.S` and loads every `hooks_*.txt` / `game_syms_*.txt`, so the new files are built as soon as they exist.
- Until the lsw1_cmds.c diff is applied, the new commands are not registered. The only live effect is the stud-count wrap, which only counts studs.
- **Apply the diff and the new files together.** If only the diff is applied, it references the new symbols and the build fails without them.

The existing files use CRLF line endings. The diff was made with `--strip-trailing-cr`, so keep CRLF when applying it.

---

## Part 1 – AI-script commands (lsw1_cmds2.c)

Script ABI (unchanged from lsw1_cmds_thunks.S):
- **Conditions:** `impl(resolved, creature)`.
- **Actions:** `impl(creature, argv, argc, first, inst)`. The ACT2 thunk passes the script instance (a1) as the 5th o32 argument at 16(sp). SetSpeed-style words need it.
- **Creature → char:** `**(cr+0xac)`.

### ForceFreeze / UsingForceFreeze

LSW1 functions:

| Function | Role |
|---|---|
| 0x2ca048 | action |
| 0x28fb58 | set target |
| 0x28fb30 | query |
| 0x281718 | per-frame attacker update |
| 0x2b6894 | cancel |

Scripts that use it: Cruiser_C dooku.scp, jedi.scp, freeplay.scp.

**Action (first frame):**
1. Target alternates between the players: a static toggle (0x36b974) flips. If a second human exists and toggle = 1, the target is P2; otherwise P1.
2. `character=<name>` overrides the target.
3. If the attacker has no target and is not holding, the target is set. In 1P (no second human) hint text 0x26b (619) is shown.

**Action (every frame):**
- `moveto(f12 = tgt+0x3ac, f13 = 0.75, cr, tgt+0x40c, tgt+0x3f4, mode 2)`.
- `cr+0x1c4 = &tgt pos`.
- Returns 0 while a target exists, so the action never finishes by itself.

**Per frame (0x281718), aim phase:**
1. Force-effect target is set on the attacker: +0xc40 = tgt, +0xd62 = 1, +0xd54 |= 0x400000.
2. Look-at 0x167748(1.0, attacker, tgt+0x90, 1).
3. Target rumble = rand16 × 6.103609e-06.
4. Aim time: **3.0 s in 1P** (0x369144), **0.2 s in 2P** (0x36914c).
5. After the aim time, the freeze starts only if all of these hold:
   - the attacker is on the ground (+0x291);
   - the attacker state is −1, 6, 7, or a state whose flags have bit 4 (table *0x25ca68);
   - the target is on the ground, or target +0xd69 == 1.
6. Freeze: cancel the target state (0x1a73b4(tgt, 0)), target state = **0x1f**, +0xd69 = 0, cancel hint 0x26b if it is showing.

**Per frame, hold phase:**
1. Rumble = rand16 × 9.155414e-06.
2. Hold up to **2.0 s**, ending early if the target leaves state 0x1f or dies.
3. Release takes **0.2 s**.
4. Then damage 0x137694(attacker, target, 1, 0). If it returns 2: rumble 0.7 plus second motor 0.1.
5. Target state = −1; force effect cleared.

**Cancel:** a hit on the attacker (LSW1 0x25bcc0 → 0x2b66b8(attacker, 1)) cancels the force freeze. In 1P while holding, it also marks hint 0x26b complete and cancels it.

**UsingForceFreeze:** 2 = holding, 1 = target set, 0 = none.

State mapping (proof):

| LSW1 | PSP | Proof |
|---|---|---|
| 0x23 (frozen target) | 0x1f | state flag 0xb in both tables; anim slot 6 (LSW1 0x2917b8) = PSP slot 5 (0x175d20); gravity 0.2 in both |
| 0x22 (attacker hold) | none | The hold is tracked in our own record instead |

Field mapping: see the char/creature map in lsw1_cmds2.c (one proof per line).

### SetDefensive (LSW1 0x2c9158)

- LSW1 sets char +0xf00 bit 2 ("false" clears it).
- Every load of +0xf00 in the ELF was scanned: **nothing reads bit 2**. So LSW1's effect is none.
- Registered as a no-op so the line parses.
- The old `L1_SETDEFENSIVE_ALIAS` to CanDefend is removed: it would have made Dooku, Grievous and Obi-Wan block, which LSW1 never did.

### Coin droid (Negotiations_A pkdroid)

| Command | LSW1 | Behaviour |
|---|---|---|
| CanCollectCoins | 0x2cd090 | Sets +0x1038 & 2. Never read in LSW1; stored only. |
| CollectedCount | 0x2c7be8 | `(float)` ext+0x140 = studs this AI picked up. |
| DumpCollectables | 0x2ca6b0 | ext+0x140 = 0. |
| LocatedCollectable | 0x2be1f0 | See below. |
| GoToCollectable | 0x2ca5b8 | Speed words from the args, then mover mode 1 to the stud (f12 0, f13 0). Never finishes. |

**LocatedCollectable:**
- Picks the nearest active, not route-failed stud of area stud list 0 (silver).
  - PSP list: area+0x10d8, count +0x1100, stride 0x34, active +0x2e (proof 0xf5090 → 0x1d3988).
- Returns 0 on the frame it picks a stud and 1 while it holds one. It does not re-check whether a player took the stud.

**Stud count:**
- LSW1 0x2d0120 adds the stud value to ext+0x140 for a non-player collector.
- PSP 0x1d01b0 returns at once when +0x290 == −1, so AI characters never gain studs.
- Fix: wrap the `jal 0x1d01b0` at **0x111df4** (dynamic studs vs every char = LSW1 0x23f2b0 → 0x2d0120). PRE: a1 = char, a2 = value.

**Stand-in (UNVERIFIED):**
- LSW1 marks a stud bad (+0x3b |= 1) when the route planner 0x20f038 fails. PSP movers plan routes themselves.
- Stand-in: no distance progress for 2.0 s while more than 0.5 away → the stud is blacklisted (up to 64 studs), the same effect as LSW1.

### SetFormationCommander (LSW1 0x2cb4d8, Kashyyyk_B landing.scp)

1. Applies only if the creature is the last formation member (cr+0x124 == f[7]−1) and (cols == 1 or count % cols == 1).
2. Sets cr+0x1c8 |= 0x1000000 (commander bit, proof PSP 0xd9e4c = LSW1 0x20fbd8).
3. Type change via 0x100b30(char, new, old) (= LSW1 0x228a60):
   - battledroid 62, security 65, geonosian 64 → **63** (BattleDroid_Commander)
   - clone_ep3 82 → **84** (clone_ep3_sand)
4. Then hp = max = def+0xf4.

### BoulderSection (LSW1 0x24ca38, Kashyyyk_D party.scp / freeplay.scp)

1. Args:
   - `boulder_range=` (default 1)
   - `attack_time=` (default 1, stored only; LSW1 does not use it here)
   - anything else → speed
2. Every frame: KeepWeaponOut (+0xdcc |= 4).
3. Nearest of the 3 boulders (`l1_kd_boulder[3]`, position +0x30) within range:
   - none → follow player 1 (mode 1);
   - otherwise → face it and pad+8 |= 0x80 (attack).
4. LSW1's DAT_00360788 branch is attract-demo only.

**The boulders are spawned by Kashyyyk_D's unported rolling-ball code (0x24c530).** Until that port fills `l1_kd_boulder[]`, Wookiees only follow the player.

---

## Part 2 – minikits and puzzles (lsw1_puzzles.c)

Proven PSP equivalents:

| LSW1 | PSP | What | Proof |
|---|---|---|---|
| 0x2b7038 | 0x1a599c | add build to slot | same code; types 10, 0x14..0x18 = PSP 0x10..0x200 |
| area+0x534 | area+0x804 | build slot table (0x14 B: +1 count, +2 total, +3 complete, +8 last built) | 0x1a5e78 |
| special+0x3c rec (+8 slot idx, +4 type) | special+0x40 rec (**s16 +0xa** slot idx, +4 type) | build record | 0x1a5da8 / 0x1a5e1c |
| special+0xa0 | special+0xa0 | previous build | both |
| 0x2b6e78 | 0x1a4a68 | consume special | structure |
| 0x2b5438 | 0x1a6bf4 | per-special update | same 0x100 test, type switch zeroing +0x44/48/4c, &4 test |
| model+0x50[anim+0x5c] first float | 0x24888(*(model+0x54)[u16 anim+0x5c]) | anim end time | 0x1a4c48 |
| 0x2948b0(g,0) | 0x188408(0,g,1,0) | ActivateGadget | LSW1 / PSP ActivateGadget actions |
| 0x2935a8(0,0,g,1,1) | 0x188408(0,g,1,1) + g+0x54 = g+0x58 | OpenDoor | PSP OpenDoor 0x1c3be8 |
| 0x293998 / 0x295820 / 0x2958e0 | 0x1884ac / 0x1882d0 / 0x188330 | Close / Lock / UnLock | LSW1 script actions |
| gizmo +0x18 & 0x1000 | +0x24 == 2 | opened | DoorOpened both |
| 0x114e50 / 0x114ee8 / 0x1153b8 | 0x15f78 / 0x15c50 / 0x167d0 | show / position / anim | |
| 0x235920(0.5, 0x5475b0, 0, 0) | 0x1068e8(cam 0x36ed00, 0.5, 0, 0) | camera shake | 0x1115c0 (data reloc) |
| 0x35f4d0[8], 0x35f4f0/f4 | 0x2498dc[8], 0x25c0fc[2] | chars, P1/P2 | |
| +0x288 / +0x200 bits 32, 44 / +0x27d / +0x68 / 0x7db | +0x29d / +0x20c & 0x1001 / +0x291 / +0x6c / +0xd7d | char fields | |

### LSW1 0x2b6d10 build order → `l1p_build_order(objs, n, group)`

Steps:
1. Skip if the group is already revealed.
2. objs[0] chooses the slot. Its type must be buildable and the slot complete (+3).
3. Walk the chain from last built through +0xa0. It must equal objs[count−1] … objs[0].
4. Then reveal.

LSW1 quirks kept: the walk stops at a null link, and a chain longer than the count still reveals.

**Gungan_E (208):** statue_a, statue_b, statue_c → **group 27**.

### Kamino_C (244) disco floor

Setup:
- **Tiles:** dot_off / flash / select / on `_01`…`_16`. The tile count stops at the first tile missing a handle.
- **Trigger:** DISCO.
- **Script variables:** NextDiscoTile, DiscoComplete (dancer.scp and freeplay.scp read them). Both are set to 0 every frame, then written as below.
- **Init:** all tiles off; disco_off gizmo → 0x188c9c(area, g+0x88, g+0x89, 0) and ActivateGadget.

Phases:
- **Phase 0:** a player enters DISCO → phase 1; pick two random tiles still at state 0 and set them flashing.
- **Phase 1, per selected tile:**
  - A char counts if it has both flag bits, is on the ground, and is within **0.2** of the tile's flash position.
  - Then the tile state = 2 (select). On a change to 2: sound Kam_DiscoFloorPanelOn at the dot_on position.
- **Both tiles occupied:**
  - Both go on (3); pick two new tiles.
  - If none are left: phase 2, all tiles off, disco_on gizmo group + ActivateGadget, sound Kam_DiscoFloorPanelDone, reveal **group 10** once.
- **Not both occupied:**
  - After **2.5 s** two random lit tiles go out again.
  - In 1P, NextDiscoTile = the other tile + 1 (tells the AI buddy where to go).
- **Phase 2:** DiscoComplete = 1. When neither player is in DISCO, re-init (the floor resets).

Tile display:
- Each frame all four handles are hidden, then the one for the tile's state is shown.

Turret sparks: Kam_SparkLp at the *other* turret's position, as in LSW1 (turret02 done → turret01, and the reverse).

Random numbers: PSP 0xfe20(0) % n.

### Kamino_D (245)

**Levers:**
- While group 15 is not revealed and all six lightlever_off_0x are finished: consume each lever, then reveal **group 15**.
- LSW1's +0x54a500 timer branch is never armed for this area.

**Vents:**
- "Occupied" means the InPods trigger mask is non-zero, or player slot 0 or 1 is in state 0x11 (LSW1 0x12, in a pod).
- Occupied, and close_vents not opened, and no open sent yet → unlock + OpenDoor (stay open).
- Not occupied, and opened → close + lock.
- `l1p_kd_lever01b_done` mirrors LSW1 0x4aa4ba (switch_lever_01b finished).

### Factory_B (255) colour mix

Setup:
- Colours: red, yellow, blue, orange1, green1, purple.
- Juice gizmos: red_juice, yellow_juice, blue_juice. Buttons: but_orange, but_green, but_purple.
- Target colour = rand16 / 0x5556 + 3; only its button is lit.

Mixing:
1. When two juice gizmos are open: mix (0,1) → 3, (1,2) → 4, (0,2) → 5; close and lock both.
2. The mixed colour's anim:
   - ramps its speed to 1.0 at 2.5/s up to the end time of the target colour's model anim;
   - holds **1.0 s**;
   - ramps back to −1.0 until time ≤ 1.0.
3. Result:
   - Right: Fac_BonusBeep at but_orange's position; count + 1.
   - Wrong: count = 0; history = −1.
4. New target: not the previous one, not in the history.
5. **3 right in a row:** mini_tube +0x20 |= 0x2042, special update, sound Fac_BonusCylUp once.

Other:
- **f24:** a green_light_on2 model is drawn at the off_purple / off_green / off_orange matrix for each right answer.
- **Frame:** FacB_BeltLp plays unless the conveyor state == 2. ConveyorStopped = (state == 2).

### Bonus_B (301) LEGO letters

Requires all four letter slots complete. Then:

| Letter | Flag | Rule |
|---|---|---|
| L | 8 | first built is L_1 |
| E | 4 | 3rd built is E_3, and the ends are E_1 / E_5 (either way round) |
| G | 2 | 2nd built is G_2, and the ends are G_1 / G_5 |
| O | 1 | ends are O_1 / O_5 |

When the flags reach 15, LEGO_pop plays once: playing flag and speed = base each frame; done when it is not playing and time > 1.0. This is the same logic as TT's PSP port 0x12d680.

LSW1 uses fixed slots 4..7. **Here each slot is taken from the letter's own record**, because the PSP slot numbering of the converted level is not known.

### LSW1 0x292bf0 "complete force object" → `l1p_complete_gizmo(g, chr, mode1)`

- ActivateGadget play (snaps or plays to the end, obstacle camera), then feedback for chr:
  - no pad → camera shake 0.5;
  - LSW1 gizmo +0x22 == 1 → rumble 0.5;
  - otherwise → rumble 1.0 plus second motor 0.5.
- The PSP offset of LSW1 gizmo +0x22 was not found, so the caller passes `mode1`.
- Callers in LSW1:
  - Gungan_B columns (0x242450): already ported with 0x188408.
  - The force-object code 0x292e70 / 0x295f38: engine code, not area code.

**Rescue_E (217):** LSW1 only stores left/middle/right_nipple and nothing reads them. Nothing to port.

---

## UNVERIFIED items and memory-only tests

Get symbol addresses (g2_ai, kc, fb, bb_f, l1p_kd_lever01b_done, …) from work/inject/out_lsw1/blob_symbols.txt after a build. Every test below uses memory reads and writes and teleports only, with no button presses.

1. **PSP state 0x1f freezes the player.**
   - Cruiser_C: write P1 char +0xd7d = 0x1f.
   - Pass: for 2 s, +0xd7d stays 0x1f and the position (+0x6c) does not change while gravity applies.
2. **Force-effect fields +0xc40 / +0xd62 / +0xd54 0x400000** (aim beam).
   - During Dooku's Phase2, read the Dooku char.
   - Pass: +0xc40 = P1 char pointer during the aim phase and 0 after release.
3. **Hit = HP drop.**
   - While g2_ai[i].ff_tgt != 0, write Dooku +0xf35 −= 1.
   - Pass: ff_tgt becomes 0 and the P1 state returns from 0x1f.
4. **Commander type ids 63 / 84.**
   - Kashyyyk_B: read the +0xf22 of the last member of each formation after SetFormationCommander runs.
   - Pass: 63 or 84, and +0xf35 == +0xf34.
5. **Coin no-progress blacklist (stand-in).**
   - Negotiations_A: teleport a stud behind a wall (stud list +0x10d8).
   - Pass: within ~2 s, the g2_coin_bad[index] byte = 1 and the droid picks another stud.
6. **Stud wrap a1/a2.**
   - Pass: after pkdroid walks over a stud, its g2_ai studs field increases by the stud value.
7. **Statue / letter slot index = s16 rec+0xa.**
   - Gungan_E: read `*(s16*)(*(statue_a+0x40)+0xa)`, then `*(area+0x804)+idx*0x14`.
   - Pass: +2 = 3, and +1 counts the builds.
   - Bonus_B: the same for L_1, E_1, G_1, O_1.
8. **Kamino_D vents: PSP state 2 = opened; open state.**
   - Teleport P1 into the InPods trigger.
   - Pass: close_vents +0x24 goes to 2 and +0x8b & 2 == 0. Teleport out: it returns to 0 and +0x8b & 2 == 2.
9. **Factory_B "both juice gizmos closed" = +0x24 == 0** (LSW1 +0x18 & 8).
   - Write red_juice and yellow_juice +0x24 = 2.
   - Pass: fb.mixing = 1, then fb.wait clears once both read 0 again.
10. **Factory_B anim end time** (model +0x54 table / 0x24888 for these specials).
    - During a mix, read fb.anim +0x4c.
    - Pass: it stops at the value 0x24888 returns, and fb.hold becomes 1.0.
11. **mini_tube +0x20 |= 0x2042 activates it on PSP.**
    - Write fb.right = 3 and fb.done = 1.
    - Pass: mini_tube +0x20 & 0x100 becomes set within a few frames.
12. **f24 draw** (0x15d0c(handle, *(h1+0x40))).
    - Write fb.right = 3. Pass: no crash, and the frame counter keeps running.
    - Pass/fail only from the crash/no-crash state, not from screenshots.
13. **Kamino_C tile position via 0x15c50** (LSW1 used the raw h+0x30 variant 0x114ec8).
    - Teleport P1 to GAMEL1P_pos(flash[t0]).
    - Pass: kc.st[t0] becomes 2.
14. **BoulderSection follow target = player 1** (LSW1 *(aictx+0x1380)+4). Kashyyyk_D: read a Wookiee's nav target.
15. **Creature route record cr+0x13c** passed to the mover in GoToCollectable. Pass: the droid moves (its position changes) toward the stud.

## Open items (not ported; decide before shipping)

- **Kamino_D pod entry block.** While the vents are occupied, LSW1 blocks pod entry (0x2757a0, engine code, reads 0x4aa4ba). An engine hook is needed. `l1p_kd_lever01b_done` is exported for it.
- **Factory conveyor state (LSW1 0x54a6e4).** It is set by the Factory stamp system 0x2ad198 (Fac_StampHydros) and 0x2948b0 / 0x2961f8. That code is not ported, so `l1p_fb_conveyor` stays 0: the belt sound always plays and ConveyorStopped stays 0.
- **Kashyyyk_D boulders (0x24c530).** Not ported, so `l1_kd_boulder[]` stays empty.
- **LSW1 0x292bf0 mode byte** (gizmo +0x22): its PSP offset is unknown.
- **Hint 0x26b once-ness** is left to l1_hint_show.

---

## Part 3 – the open items, now ported (work/lsw1_levels/pending/cmds2/)

### Kamino_D vent-entry block (LSW1 0x2757a0)

LSW1's vent code runs for every character.
- **Block:** with the entry button pressed (param_2 = pad & 0xa0) in an idle state (−1, 1..4), in Kamino_D (area index 0x38) it refuses any vent while 0x550c98 is set. It plays "MenuNoEntry" and returns.
- **When 0x550c98 is set:**
  - by the Kamino_D frame: InPods occupied, or player slot 0/1 in state 0x12;
  - by 0x2757a0 itself, for every character in state 0x12.
- **On entry** by a human, hint 0x279 is marked complete and cancelled if it is showing.

PSP hook:
- CORRECTION 2026-12-09: PSP 0x1796b8 is the zip-up code, not the vent code as written here. At 0x179bbc it calls 0x1606dc(char) (= LSW1 0x275558, find vent). s5 = its a1, the entry request tested at 0x179bcc.
- `jal 0x179bbc l1p_vent_find` replaces that call. The thunk passes s5.
- `l1p_vent_find_c`:
  - Kamino_D and busy → returns 0, plus MenuNoEntry if requested.
  - Otherwise → the real find, plus the hint 0x279 completion.
- Busy = the frame's condition, or any of the 8 chars in state 0x11.

Difference from LSW1: PSP also turns the head toward a nearby vent when the button is not pressed (0x179edc). While the vents are blocked that does not happen.

### Factory conveyor state (LSW1 0x54a6e4)

States:
- **0** — set at level start (0x2504d8).
- **1 (stop requested)** — set when a gadget whose `cut_scene` is cut 51 "ep2_droidfactory_conveyor" activates (0x2948b0, +0x70 == 0x33). Only Factory_B's "stop_conveyor" has it.
- **2 (stopped)** — set by cut 51's case in 0x2ad198 (jump table 0x3cf710[29]): in state 1, when the cut time crosses **20.0**, the state becomes 2 and the time is kept. From then on the cut is held there (time = kept, speed 0).

While the state is not 2:
- **Stamp sounds:** Fac_StampHydros as the time crosses **65**, Fac_StampImpacts at **155**. Each plays at (4.12,−1.5,−10.44), (12.68,…) and (15.11,…).
- **Belt push:** in Factory_B, characters on belt surfaces (LSW1 flag 0x200 = surface types 28/29) get velocity x −**0.575** each frame once the cut time is ≥ **32.0** (0x272ad0).
- Debug-menu option 4 (0x2961f8) also sets state 1; it is not used in play.

PSP mapping:
- **Cut instance:** time +0x90, speed +0x98, flags +0x88 (LSW1 +0x8c / +0x94 / +0x84). Proof: PSP 0x4551c and 0x49070.
- **PSP obstacle parser:** it has no `cut_scene=`, so nothing happens there on activation. Our frame detects stop_conveyor +0x24 going from 0 to non-zero.
- **Belt surfaces:** PSP char update 0x1806c0 tests surface type +0x295 against PSP flag 0x100 (= types 28/29, the same set) and calls 0x1290d8(char, char+0xde8). That function is LSW2's own belt push and only runs in areas 0x6b/0x69/0xc. +0xde8/+0xdf0 are the LSW1 +0xf18/+0xf20 velocity.
- **Belt hook:** `jal 0x1806ec l1p_belt` keeps LSW2's call and adds LSW1's push in area 255.
- **Level reset:** l1p_level_reset() is called from lsw1_setpiece.c l1s_level_reset_post (wrap 0x12686c, LSW1 0x2504d8).

### Gizmo type byte (LSW1 gizmo +0x22) for complete-gizmo

- LSW1's obstacle parser 0x29c978 sets +0x22 = 1 for `type=door` and 2 for `type=gadget`.
- The PSP obstacle parser (keyword list at 0x2332a8) has no `type=`, so PSP gizmos do not keep it.
- `gen_gizmo_types.py` generates `lsw1_gizmo_types.c` from the LSW1 level .txt files: 446 typed obstacles across all playable areas. Status areas have none.
- `l1p_gizmo_type(g)` looks a gizmo up by area id and name. The name is at gizmo +0, compared case-blind like 0x187a1c.
- `l1p_complete_gizmo(g, chr)` now decides the type itself; the `mode1` argument is removed.
- **Re-run the script if the LSW1 level text changes.**

### UNVERIFIED (memory-only tests)

1. **Factory_B cut active flag.** Read `GAMEL1_cut_find(area, "ep2_droidfactory_conveyor")+4` → +0x88 & 2 and +0x90.
   - Pass: +0x90 keeps increasing.
2. **Conveyor stop.** Write stop_conveyor +0x24 = 2 (or let R4 activate it).
   - Pass: l1p_fb_conveyor goes 1, then 2 once +0x90 passes 20. +0x90 then stays at the kept value, and the ConveyorStopped variable (+0x28) = 1.0.
3. **Belt push.** Teleport P1 onto a belt (surface +0x295 = 28 or 29) while the cut time is ≥ 32.
   - Pass: P1's x position drifts over 2 s with no input. After the stop it does not drift.
4. **Kamino_D vent block.** Set P2 +0xd7d = 0x11, then write P1's entry request at a vent.
   - This needs a pad press, which the rules forbid. Instead read char+0xbc0: it stays 0 near a vent while blocked and is set when not blocked (the head-turn path stores it too).

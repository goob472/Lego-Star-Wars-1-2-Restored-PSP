# spec_flow: how a BH mission starts, restarts and ends, and the level-script side

Companion code: `draft_flow.c` (same folder). All PSP addresses are Ghidra addresses of BOOT.BIN (file offset = address + 0x74 for both code and data, checked on strings, code and tables). gp = 0x00262868 (from `iGpffff9abc` == `DAT_0025c324`). PS2 virtual address -> ELF file offset: `0x80 + v - 0x100000` below 0x43a180, `0x301b80 + v - 0x43a180` above.

## 0. Answers to the specific questions

### 0.1 How `MissionMode` is evaluated (both builds)
Level scripts read named variables through a table of 12-byte entries `{ name*, getter, setter }`. The getter is a tiny function that returns a float in f0 (the script compares it with the number, `MissionMode == 1`).

| | table entry | getter | what the getter does |
|---|---|---|---|
| PS2 `MissionMode` | name 0x462298, entry 0x3f4bec | 0x003313d8 | `f0 = (DAT_005f5518 != 0) ? 1.0 : 0.0` (bytes: `lui v1,0x5f; lui at,0x3f80; mtc1 at,f0; lw v0,0x5518(v1); bne v0,zero,+2; nop; mtc1 zero,f0; jr ra`) |
| PS2 `MissionWon` | name 0x462288, entry 0x3f4bf8 | 0x00331400 | `f0 = (DAT_005f5518 == 2) ? 1.0 : 0.0` |
| PSP `MissionMode` | name 0x002366e4, entry 0x00255ac0 (getter word at **0x00255ac4**) | **0x001b83c0** | **stub: `jr ra ; mtc1 zero,f0` = always 0.0** |
| PSP `MissionWon` | name 0x002366f0, entry 0x00255acc (getter word at **0x00255ad0**) | **0x001b83c8** | **stub, always 0.0** |
| PSP `Freeplay` (for comparison) | entry 0x00255ab4 | 0x001b83b0 | `lw a0,-0x6538(gp)` (= DAT_0025c330); `mtc1 a0,f0; jr ra; cvt.s.w f0,f0` |

So on the PSP the variable exists and is read through the same mechanism, but the engine side was cut: both getters return 0.0, therefore every `if MissionMode == 1 goto ...` in the 10 mission levels is dead, and `MissionWon` is never 1. The PSP does NOT read `DAT_0025c324` (the shared flag) for these variables at all. (Each of the 10 levels' scripts reads it from state `Base` of `level.scp` / `levelN.scp`, evaluated each frame as a condition, so the value must be correct from the first frame of the level.)

Would the PSP minikit mode trigger these branches? Today no (stubs). If the getter were restored the PS2 way (`flag != 0`), YES: the minikit timed mode sets the same flag to 1 (`FUN_00110730`), and it can be started in any area whose record has bit 0x10. I checked the PSP area table (`PTR_DAT_002523dc`, stride 0x70, flag byte at +0x2e): the areas that contain the 10 mission levels are areas 0 (level 3), 1 (12), 2 (21 and 23), 3 (34), 10 (77 and 79), 14 (105 and 107), 21 (144), and all of them have bit 0x10 set. So a minikit run in those levels would spawn the capture target, close doors etc. The getters must therefore test a separate BH marker (`bh_state.mode`) in addition to the flag: `MissionMode = flag != 0 && bh_mode`, `MissionWon = flag == 2 && bh_mode`. (`draft_flow.c`: `HOOK_G1_MissionMode`, `HOOK_G2_MissionWon`.)

Scripts that use the variables (psp_extract/levels, 28 files, byte-identical on both builds per assets.md): `MissionMode == 1` in 13 `level.scp` (Base -> state `MissionMode`, empty) and 10 `levelN.scp` (Base -> `Start`, spawns the target with `CreateCreatures ... type=<X> script=MissionTarget`), `MissionMode == 0 goto Update` in 5 files of deathstarrescue_c; `MissionWon == 1 goto Captured` in `scripts/missiontarget.scp`. The 10 levels' `ai/script.txt` already list `level`, `level1`, ... and `MissionCitizen`, `MissionTrooper` so no data change is needed.

### 0.2 `bounty_start` spline in the 10 mission levels (PSP data)
Searched all of `work\psp_extract` and `work\ps2_extract` (text and binary, case-insensitive): the string `bounty_start` occurs in exactly ONE level on both builds, `levels/episode_vi/endorbattle/endorbattle_a/endorbattle_a.psc` (PS2: `.gsc`), i.e. mission 6 (Yoda). The other 9 levels have no such spline (also not in their `.txt`), so on both builds those use the normal `start` spline. The spline override is therefore only functionally relevant for EndorBattle_A. The PSP binary has no `bounty_start` / `shop_start` strings (new rodata needed).

### 0.3 Level ids
The BH record's level id (PS2 record +2: 3,12,23,34,79,144,105,107,21,77) are the SAME on the PSP: I followed the name pointer in the per-level table (PS2 base 0x3ebdcc stride 0x78, name ptr at +8; PSP base 0x24c160 stride 0x80, name ptr at +8) in both binaries: BlockadeRunner_B=3, Tatooine_B=12, MosEisley_D=23, DeathStarRescue_C=34, HothEscape_C=79, EndorBattle_A=144, CloudCityEscape_A=105, CloudCityEscape_C=107, MosEisley_B=21, HothEscape_A=77 on both. Hub level id 0xb0 is also the same on both (`iGpffff9bb8 = 0xb0` in PSP 00147288/0010ac90).

## 1. What the PS2 does (flow)

Globals: flag `DAT_005f5518`, record pointer `DAT_005f5514` (-> 10 x 0x18-byte records at 0x3f8470), timer `DAT_005f5530`, results copy `DAT_003f2940`, hub-return `DAT_003f2af0` (-1 = none), next-level `DAT_003f122c`.

- **Start** (BH menu FUN_0036d110, other helper): `FUN_0036dea8(sel)` = `DAT_005f5514 = &rec[sel]; flag = 1; FUN_00341dc8(0,&timer)` (timer = 0) `; FUN_0026a540(0)`. Then `DAT_003eba44 = 0; DAT_003eba40 = 0` (freeplay off) and `DAT_003f122c = rec[+2]` (level).
- **Level load** FUN_00247098 (PSP 000f58e0): the flag is cleared when the next area's record has no bit 0x10 (hub area 0x1c has flags 0x08, so arriving in the hub clears it). The 7 areas of the mission levels all have 0x10, so the flag survives into the mission. Nothing to restore (PSP has the same code, `0x000f5f98` and `0x000f5fc8` store `zero,-0x6544(gp)`).
- **During the level**: scripts see `MissionMode == 1`; spawn spline = `bounty_start` if present (FUN_00264c98); no cutscenes (FUN_0030bb40); no level music change (FUN_00281910); door/barrier segments only active if tagged with the current level id (FUN_0027d908); player AI script "Mission" -> "party" -> "GeneralParty" (FUN_00265120). Timer limit 180 s (record +0x10), caught-target check FUN_0036db70 sets flag 2 (other helper), time out sets 3 via FUN_0036df00(3) (PSP 001d8cf0 already does this with `00110764(3)`).
- **End/results**: FUN_0029d4d8 (PSP 001475cc) copies `DAT_003f2940 = (char)flag`; results screen shows BH block; 002a3390 tests `DAT_003f2940 == 2` (PSP twin 0014b540, other helper).
- **Restart** FUN_002a6e20 (PSP 00147288): `if (DAT_003f2940 != 0) { FUN_0036dea8(rec[+0x12]); DAT_003f122c = rec[+2]; }`, and at the end `if (DAT_003f122c == 0xb0 && DAT_003f2940 && rec) DAT_003f2af0 = rec[+0x12]`.
- **Back to the hub** FUN_00261c48 / FUN_00262a98 (PSP 0010d33c -> 0010ac90): `if ((DAT_003eba38 == 0 || type == 0x1c) && flag && rec && param_1 == 0xb0 && type != 0x1c) DAT_003f2af0 = rec[+0x12];` Then in the hub's level setup FUN_0027c468 (PSP 0012d9c0): `if (DAT_003f2aec == -1 && DAT_003f2af0 != -1) { name = FUN_00282aa8(level,"mission_door"); if (name) strcpy(start_spline_name, name); }` i.e. after a mission the player appears at the "mission_door" door/spline of the hub, and at the end of FUN_0027c468 `if (type == 0x1c) DAT_003f2af0 = -1`.

### Oddity in the PS2 data (affects the restart)
`rec[+0x12]` (the "own index" read by restart and by timer/par code) is **0 in all 10 records in the ELF image** and I found no writer (`grep` of dump_ps2 for DAT_003f8482 / `+0x12) =` finds none). Taken literally the PS2 restart always calls `FUN_0036dea8(0)`. I do not rely on it: the draft keeps the mission index in `bh_state.mission`.

## 2. PSP side: what exists, what is new

### 2.1 Existing PSP functions/globals to use (all read from dump_psp/asm_psp)
| PS2 | PSP | note |
|---|---|---|
| `DAT_005f5518` flag | `DAT_0025c324` (gp-0x6544) | shared with minikit mode; writers: 00110730 (=1), 00110764 (=param), 00125e38 (=4 when flag != 0 and going to level 0xb0), 000f5f98/000f5fc8 (=0) |
| FUN_0036dea8 | 00110730 `void(void)`: flag=1; `FUN_001d8c54(0,&DAT_00384668)`; `FUN_0010ffe0(0)` | high confidence (asm read). Takes no args; PS2 record pointer has no PSP twin |
| FUN_0036df00 | 00110764 `void(int)` | flag=param; state change `000c2738(0x17,-1,-1)` (PS2 0x15); "MK-Panel" if 3 |
| `DAT_003f122c` | `DAT_0025c420` (gp-0x6448, `iGpffff9bb8`) | next level id |
| `DAT_003eba40` freeplay | `DAT_0025c330` (gp-0x6538) | |
| `DAT_003eba38` | `DAT_0025c328` (gp-0x6540) | |
| `PTR_DAT_003f1f94` | `PTR_DAT_0025c4a0` (gp-0x63c8) | +0x11c level id, +0x120 area type (0x1c hub): same offsets |
| `DAT_003f2940` (results BH copy) | `DAT_00253b38` (results struct 0x253a90 + 0xa8) | 001475cc stores 0 at 0x00147714; 00147288 (0x00147304-0x00147318 test), 00148900 (lines 353/410) already read it |
| `DAT_003f2aec` | `DAT_0025c89c` (gp-0x5fcc, `iGpffffa034`) | |
| `DAT_003f2af0` | **none** (0x0025c8a0 is a different variable, `iGpffffa038`) | needs `bh_state.ret` |
| start spline name buffer 0x3f1ea8 | 0x002531dc | |
| FUN_00282aa8(level,name) | FUN_0011f710 `int(level,name)` | finds a door/barrier record (stride 0xa0 at level+0x1c0, count +0x1c4) by name; record starts with its name; same use as "door_custard" |
| FUN_00109dc0 (strcpy) | FUN_000050ac | |
| FUN_0011afc8 (spline lookup) | FUN_00016890 | |
| 00264c98 | 001109f0 (batch1) | slot 0 = `param+0x114c`, slot 1 = `+0x1150` (PS2 +0x1154/+0x1158) |
| 002a6e20 | 00147288 | |
| 00261c48 | 0010d33c (calls 0010ac90) | func_map's 0010b3e0 is wrong (batch2) |
| 00262a98 | 0010ac90 | |
| 00247098 | 000f58e0 | flag clear present, nothing to restore |
| 00281910 | 00128d14 | |
| 0030bb40 | 001a0e98 | |
| 0027d908 | 0012debc | (func_map's 00101d74 is wrong) |
| 00265120 | 001149cc | |
| 0027c468 | 0012d9c0 | |

### 2.2 New state (needs a zero-initialised data cave; address NOT chosen here)
`bh_state { int mode; int mission; int ret; }`. `mode` = 1 while the BH mission is the active timed mode. `ret` = hub-return marker (0 none, else mission+1), so no non -1 initialisation is needed. Rodata: `"bounty_start"`, `"mission_door"` (and optionally `"Mission"`). I looked for an unused gp-relative word but my scan was unreliable (neighbours of 0x25c864 contain live data), so I do not propose an address.

Definition used everywhere: `bh_active() = (DAT_0025c324 != 0) && bh_state.mode != 0` (identical to PS2 `DAT_005f5518 != 0`, but excludes minikit mode). `bh_state.mode` is cleared at the entry of 00110730 (HOOK_S0), so a later minikit run cannot inherit a stale value; `bh_start()` sets it after calling 00110730.

## 3. Hook table (PSP, Ghidra addresses)
Convention: "window" = consecutive original instructions replaced by `j trampoline` (+`nop`); the trampoline saves what it clobbers, calls the C function, re-executes the displaced instructions and `j`s back to window end. Registers listed are live at the window. Branch targets inside the window are noted. The relocation/assembly is for the patch-layout helper.

| id | site | displaced original | live values | action (draft_flow.c) |
|---|---|---|---|---|
| G1 | table word at **0x00255ac4** (file 0x00255b38), currently 0x001b83c0 | data word | - | repoint to `HOOK_G1_MissionMode` (needs R_MIPS_32-style relocation like its neighbours). Alternative: overwrite 0x001b83c0 with `j G1; nop` |
| G2 | table word at **0x00255ad0** (file 0x00255b44), currently 0x001b83c8 | data word | - | repoint to `HOOK_G2_MissionWon` (alt: `j G2; nop` at 0x001b83c8). Do not overwrite beyond 8 bytes: next getter starts at 0x001b83d0 |
| S0 | **0x00110730**, 2 instrs: `addiu sp,sp,-0x20` / `li a0,1` | those two | - | clear `bh_state.mode`, then displaced instrs, `j 0x00110738` |
| R1 | **0x00147364** `jal 0x00110730` in 00147288 (delay slot `lb a0,0xf4(s1)` stays) | the jal target only | a0 = DAT_00253b84 (area index) | `jal HOOK_R1_restart`. It runs only if `DAT_00253b37 != 0` (flag copy), which holds for BH (flag 1-4 at level end). Sets next level to the mission's level (a chapter area can hold two mission levels: areas 2, 10, 14) |
| R2 | **0x00147714** `sb zero,0xa8(s4)` in 001475cc | that store | s4 = 0x253a90 | store `HOOK_R2_results_bh_copy()` (= flag value if BH else 0) at s4+0xa8. This also switches on the `b38` tests already present in 00147288 (restart branch, 0x00147318) and 00148900 (no auto-restart) |
| H1 | **0x0010acec** `lw s0,0x0(sp)` + 0x0010acf0 `lw s1,0x4(sp)` in 0010ac90 (branch targets 0x0010acec from 0x0010acc8 and 0x0010acdc) | both loads | s0 = param_1 (0xb0 or 0xc2) | tramp: `move a0,s0; jal HOOK_H1_hub_select; ...; lw s0; lw s1; j 0x0010acf4`. Function tests `DAT_0025c328 == 0 && bh_active && param == 0xb0 && area_type != 0x1c` itself |
| H2 | **0x0012dd00** `beq a1,s5,0x0012dd34` + 0x0012dd04 `nop` in 0012d9c0 | the beq | a1 = DAT_0025c32c-type value loaded in delay slot at 0x0012dcb0 (`iGpffff9ab8`), s5 = -1, s6 = level ptr; reached when `iGpffffa034 == -1` | save a1/ra, `a0 = s6; jal HOOK_H2_hub_spawn`; if v0 != 0 `j 0x0012dd84`; else restore a1 and execute original `beq a1,s5,0x0012dd34`; fallthrough `j 0x0012dd08` |
| H3 | **0x0012de84** `beql a0,a1,0x0012de8c` + 0x0012de88 `_sw s5,-0x5fcc(gp)` | both | a0 = level+0x120, a1 = 0x1c | if a0 == 0x1c: original store and `bh_state.ret = 0`. Then `j 0x0012de8c` |
| P1 | **0x00110b30** `lw s0,0x50(sp)` + 0x00110b34 `lw s1,0x54(sp)` in 001109f0 (epilogue after the table loop) | both loads | s0 = param_1 | tramp: `move a0,s0; jal HOOK_P1_bounty_start`; then the two loads; `j 0x00110b38` |
| M1 | **0x00128d94** `lw a0,-0x6448(gp)` + 0x00128d98 `li s5,-1` in 00128d14 | both | next is `bne a0,s5,0x001290a8` (exit) | tramp: `a0 = HOOK_M1_music_a0(); li s5,-1; j 0x00128d9c`. (BH -> a0 = 0 != -1 -> exit, as PS2 `&& DAT_005f5518 == 0`) |
| C1 | **0x001a0ef8** `sw s3,-0x504c(gp)` + 0x001a0efc `lw a0,0x104(s3)` in 001a0e98 (common continuation of both non-exit paths) | both | s3 = param_1 | tramp: if `HOOK_C1_no_cutscenes()` `j 0x001a0f60` (the function's "return 0" epilogue, same as the existing early exits); else original two instrs, `j 0x001a0f00` |
| B1 | **0x0012e100** `addiu a1,sp,0x1c` + 0x0012e104 `move a0,s4` in 0012debc (join point of 0x0012e0e4 and the fallthrough) | both | s1 = segment record, s4 = ptr | tramp: if `HOOK_B1_skip_segment(s1)`: `lw a0,-0x63c8(gp); j 0x0012e2e8` (what the existing skip does, see 0x0012e0f4); else original two instrs, `j 0x0012e108` |
| A1 | **0x00114d64** `lw a0,-0x63c8(gp)` + 0x00114d68 `lw a1,-0x6538(gp)` in 001149cc | both | next `beq a1,zero,0x00114df4` | tramp: `a0 = [gp-0x63c8]; a1 = HOOK_A1_freeplay_or_bh(); jr ra`-style return to 0x00114d6c (use `jal` as the entry so ra = 0x00114d6c) |
| A2 | **0x00114f18** `lw a0,-0x6538(gp)` + 0x00114f1c `bnel a0,zero,0x00114f58` (delay slot 0x00114f20 `addiu s3,s3,1`) | both | | tramp: `a0 = HOOK_A1_freeplay_or_bh(); bnel a0,zero,0x00114f58; addiu s3,s3,1; j 0x00114f24` |

Not needed (already present in PSP): flag clear in 000f58e0, the BH timer in 001d8cf0, `00110764(3)` time-out.
Needed from other helpers (not covered here): BH menu (calls `bh_start_and_go`), caught-target check (sets `00110764(2)` and sets state, PS2 FUN_0036db70), results screen block, hunter pool / character list (00306300), HUD target icon, per-mission timer/par table (PSP reads `DAT_0036ea28[level*3]` for the limit, BH needs 180 s).

### Notes on individual hooks
- **Music (M1)**: PS2 guard `DAT_003f122c == -1 && DAT_005f5518 == 0`. In the PSP asm the `DAT_0025c420 == -1` test is `lw a0,-0x6448(gp) ; li s5,-1 ; bne a0,s5,exit`, so forcing a0 to 0 when BH reproduces the PS2 term.
- **Cutscenes (C1)**: PS2 early return is `param_2 == 0 || (freeplay && !(flags & 0x20)) || BH`. PSP has the first two (0x001a0ecc, 0x001a0ed4-0x001a0eec); both non-exit paths join at 0x001a0ef8.
- **Barriers (B1)**: PS2 term `DAT_005f5518 == 0 || seg.level == current level`; PSP segment record offsets are PS2's + 100 shifted (`iVar3+0x80` is the level tag; `AREA+0x11c` is the current level id).
- **AI script (A1/A2)**: PS2 picks "Mission" in BH, falling back to "party" then "GeneralParty". I found no script called Mission on either build (no `mission.scp` anywhere in ps2_extract/psp_extract) and `freeplay.scp` exists only in dooku_b, dooku_c, maul_a (not BH levels), so for the 10 BH levels both the PSP "Freeplay" branch and PS2's "Mission" resolve to party/GeneralParty. Treating BH like freeplay in those two places is therefore exactly equivalent for the data we have. If a faithful port is wanted, add "Mission" as a string and substitute it for s5 (`"Freeplay"`) in the first lookup.
- **Hub spawn (H2)**: map.txt has `door_start spline="mission_door" level="map" 1_way`, and map.psc contains the string once, so the lookup should succeed on the PSP. The PS2 jumps to the common tail whether or not the door record is found; the hook does the same.
- **Spawn spline (P1)**: PSP table entry 0 of the 22-entry table at UNK_0024ab78 is `{base 0 (-> param+0x144), "start", min 2, max 0, level -1, area -1}` so slot 0 is the normal start spline; the PS2 override writes slot 0 and clears slot 1.

## 4. Open questions / risks (not facts)
1. Address for `bh_state` and the 3 new strings: not chosen (needs the layout helper). The jal/j to the code cave and the two table words need relocation handling (module is relocatable).
2. `HOOK_R1_restart` only runs when `DAT_00253b37 != 0`. For BH `b37 = flag` at level end; the flag may already be 0 if the player left the level (restart happens in the results screen, flag survives; I believe it is fine but did not trace every path to 00147288, e.g. `param_1 != 0` path (hub) which does not restart).
3. The PS2 `+0x12` index oddity (all zero) means retail PS2 may always restart mission 0 / use mission-0 data for icons and par; the port uses the real index. If exact PS2 behaviour is wanted, replace `bh_state.mission` with 0 in `HOOK_R1_restart` (not recommended).
4. Hunter char ids (PS2 record +0: 3,51,11,18,206,5,7,30,23,28) were not compared to the PSP character table. Level ids were verified identical.
5. PSP-only side effects of the shared flag: `00125d3c` sets flag = 4 when going to level 0xb0 with flag != 0, `001d3988`/`001d3fb8` treat `iGpffff9abc` specially (type 9 entries), 00142230 and others test `DAT_0025c324` for HUD. With BH on the same flag, these PSP-only branches also fire for BH (they are the same ones that fire for minikit mode). Whether the type-9 handling is right for BH is unknown (batch3).
6. If the hub's `bounty` obstacle/door relies on BH state (e.g. `FUN_00152798` ref of the string "bounty" at 0x0015292c), that is the menu helper's part.
7. The `MissionMode` evaluation by scripts happens at script start; the flag must therefore be set (bh_start) BEFORE the new level's scripts start: menu sets it before changing level and 00147288 calls `bh_start` before the level reload, which is the same order as PS2.
8. HOOK_H1 relies on `DAT_0025c328 == 0` standing for PS2 `DAT_003eba38 == 0` (identity from batch2/3).
9. Windows in the table were chosen by reading the asm; not assembled or run. Check that no other branch targets the second instruction of a 2-instruction window (checked for H1, B1, P1, A1; M1/C1 windows start at straight-line code).

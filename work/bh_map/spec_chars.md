# spec_chars: characters the players control + characters loaded/spawned in a BH mission

Piece name: `chars`. Code draft: `work\bh_map\draft_chars.c`. All PSP addresses are Ghidra (module-relative) addresses, gp = 0x00262868 (module info gp 0x7ff0 + segment 1 base 0x25a878). PS2 data below was read directly from `SLUS_214.09` (ELF, vaddr == Ghidra address) with Python; PSP data from `BOOT.BIN` with `tools\pspelf.py`.

## 1. What the PS2 code does (facts)

### 1.1 Who is who in a mission
* The **players** (1 or 2) control **bounty hunters**. The whole *hunter pool* (all characters whose char `.txt` contains the keyword `bounty_hunter`) is put into the **player list A**, in **random order**. Player 1 = A[0], player 2 = A[1]; the remaining entries (A[2..]) are the switchable/AI team members. The level's own `,player` characters are **not** used in BH.
* The **target** (the character you must catch: R2-D2, Obi-Wan, ...) is the first `u16` of the mission record `*DAT_005f5514`. It is **not** placed by this code: it is (a) added to the character list that is loaded (list D) so its model/anims are resident, and (b) created by the level AI script (`ai/levelN.scp`: `CreateCreatures "locator=MissionTarget" "type=<name>" "script=MissionTarget"`, see `assets.md`). The win check (FUN_0036db70, other piece) looks the entity up by that id (FUN_00292108).
* Level-placed "ordinary" creatures are switched off in BH by two gates (FUN_0024abd0, FUN_0024c0c8), the level's mission script creates the mission population itself (`MissionSpawn`, `NumMissionBaddies`, ... all already on PSP, byte-identical).

### 1.2 PS2 functions
| PS2 | role | BH behaviour |
|---|---|---|
| FUN_0027e590 (level change, tail loop) | builds the **hunter pool**: `DAT_005f5510` = count, `DAT_005f5520[]` = u16 ids (array is 16 bytes = 8 ids) | `for i in 0..0xef: if (char[i].flags & 0x1000000) && modelslot[i] != -1 && modeltable[modelslot*0x10+2] != 4: pool[n++] = i` (char table `DAT_003e4db4[i*0x12]`, model slot `0x5a8f20+i*0x11c+0xec`, model table `PTR_DAT_003e9f00`). Always runs (BH or not). |
| FUN_00306300 (level `.txt` character loader, called from FUN_0027ef70 when the level changes) | builds the 4 lists A/B/C/D | see 1.3 |
| FUN_0027ea98 (called after the loader) | picks the lists passed to the char loaders and stores them to `DAT_003f1f6c` (primary) / `DAT_003f1f70` (secondary: used by name lookups FUN_0031cc68 / FUN_002827e8 "which slot is char X") | In BH: primary = **list D**, secondary = list D (3 places + tail, see 1.4) |
| FUN_0024baa8 (spawn players) | spawns characters from `DAT_005bcda8` (u16 copy of list A, 0xffff terminated, at most 8) into the slot array `DAT_003e9278` (slot 0 = P1, slot 1 = P2, ...) | unchanged, just sees the BH list |
| FUN_0024abd0 (activate level-placed creature) | in BH returns 0, does nothing | gate |
| FUN_0024c0c8 (init the level's character slots) | whole body skipped in BH | gate |

### 1.3 FUN_00306300 in detail (4 lists, entry = {u16 id, u16 flag} = 4 bytes, terminated by id 0xffff)
| List | PS2 count / entries | cap | PSP count / entries | content |
|---|---|---|---|---|
| A "player" | 005bcd7c / 005bcd80 | 8 | gp-0x4820 = **0x0025e048** / **0x00388128** | players + team |
| B "all" | 005bcdbc / 005bcdc0 | 0x30 | gp-0x481c = 0x0025e04c / 0x00388150 | player+resident+cutscene |
| C "resident" | 005bce84 / 005bce88 | 0x30 | gp-0x4818 = 0x0025e050 / 0x00388218 | resident |
| D "BH list" | 005bcf4c / 005bcf50 | 0x30 | **does not exist on PSP** | pool + target + resident |
| A copy (u16[], 0xffff term.) | 005bcda8 | | 0x00383888 | spawn list |

Sequence in FUN_00306300 (decompile `dump_ps2\00306300.c`):
1. reset all counts to 0, first entry id = 0xffff.
2. **Shuffle** a local copy of the pool (only if count > 2): `k = n*3; repeat k times { a = rand()/(0xffff/n+1); b = rand()/(0xffff/(n-1)+1); swap(p[a], p[(a+b) % n]); }` with `rand` = FUN_0026a5b8 = `s = (s*0x24cd+1) & 0xffff` (global state `DAT_003ea4ec`).
3. For every pool id (shuffled order): append to **D** (flag 1); and `if (BH flag != 0 && A_count < 8)` append to **A** (flag 1).
4. `if (BH flag != 0 && DAT_005f5514 != 0 && D_count < 0x30)`: append `*DAT_005f5514` (the mission's target) to **D**, flag 1.
5. Parse the level `.txt` `characters_start..characters_end` (`character="name",player|resident|cutscene`):
   * `,player`: **only if BH flag == 0** append to A (cap 8); always append to B (flag 1).
   * `,resident`: append to B, C and **D** (flag 1).
   * `,cutscene`: append to B with flag 0.
6. If A is empty: A = [B[0] (or C[0] if B empty), same] with flags {0,0}; if A has 1 entry: duplicate it into A[1] (flag 1). Terminate all lists with 0xffff and copy A into `DAT_005bcda8` (u16, 0xffff terminated).

Result in BH (e.g. 8 hunters flagged): A = shuffled hunters (all of them, cap 8), D = [shuffled hunters][target][resident chars of the level], B = level chars (unused in BH).

### 1.4 FUN_0027ea98: list selection
PS2 (BH flag != 0): primary list = D whenever the level changed and level != 0x1c; secondary list `DAT_003f1f70` = the same D (tail: `if (BH==0 || DAT_005f5514==0) secondary = B; if (secondary != 0) DAT_003f1f70 = secondary`). Level 0x1c keeps list `DAT_005b9d20` (PSP 0x00381a30). If the level did not change, both are NULL (nothing is reloaded). The BH mission menu (FUN_0036d110) sets `DAT_003eba40` (free play flag) = 0 and `DAT_003eba44` = 0 before starting a mission, and FUN_00247098 resets free play for levels, so BH always runs with free play off.

### 1.5 The data (read from SLUS_214.09)
Mission table `0x003f8470`, 10 records x 0x18 bytes (`+0` u16 target char id, `+2` u16 level id, `+4` u16 name text id, `+6` u16 briefing text id, `+8` int 250000, `+0xc` int 50000, `+0x10` u16 time 180, `+0x12` u8 own index (0 in the file, set at run time)):
```
idx target(id/name PS2=PSP)         level  name  desc
 0   3   r2d2                         3     35    301
 1  51   benkenobi                   12     36    304
 2  11   Chewbacca                   23     37    307
 3  18   PrincessLeia                34     38    310
 4 206   admiralackbar               79     39    313
 5   5   Yoda                       144     40    316
 6   7   C3PO                       105     41    319
 7  30   LandoCalrissian            107     42    322
 8  23   LukeSkywalker_Tatooine      21     43    325
 9  28   HanSolo                     77     44    328
```
(level ids are PS2 ids; mapping to PSP ids is the menu/level piece's job.) Names come from the character table at PS2 `0x003e4db0` (stride 0x48, name pointer at `+0xc`, flags at `+4`) and PSP `0x00245414` (same layout, flags at `0x00245418 + i*0x48`). **239 of 240 names are identical at the same index on both builds** (only PS2 "bat" vs a junk name at one index differ), so character ids are directly portable (verified for all ten targets: PSP index == PS2 index).

Hunter pool candidates (chars whose txt contains `bounty_hunter`; checked in `charstxt.fpk` of both builds, 6 files, bossk and dengar get it through `txt_file="greedo"`): **2 bobafett, 54 jangofett, 165 greedo, 192 ig88, 207 bossk, 208 dengar, 220 4lom, 236 niennumb** = exactly 8 = the capacity of `DAT_005f5520` (16 bytes). The flag is set by the char-txt keyword handler (PS2 table `0x003f3f60..` entry `bounty_hunter` -> handler 0x3084e0 = `flags |= 0x01000000`; PSP table 0x00254fe8.. entry `bounty_hunter` -> handler 0x001932e8, identical code). Whether niennumb (no animations in the data, char id word 0xffffffff) and the others pass the `modelslot != -1 && model type != 4` tests can only be decided at run time (the model slot field is 0 in the static image, filled at run time).

## 2. PSP side (what exists, what to use)
| Item | PSP | Confidence |
|---|---|---|
| level char loader | `FUN_0019d1f8(level, areaIdx)` (PS2 00306300), called from 0x0012e3ac (in 0012e338 = PS2 0027ef70) only when the level changed | very high (batch6, strings) |
| list selection | `FUN_00127ae8` (PS2 0027ea98) + helper `FUN_00127a84(level, &primary, &secondary)` | very high (batch4) |
| player spawn | `FUN_00101098` (PS2 0024baa8), reads list copy `0x00383888`; slots `DAT_002498dc` (P1), `0x002498e0` (P2) | high (func_map 0.95) |
| pool builder | `FUN_00127644` = PS2 0027e590, **without** the pool loop. Replaced by a scan done by our code (same condition) | high |
| BH flag | `0x0025c324` (gp-0x6544), shared with minikit mode, must not be used as the BH marker | per brief |
| free play flag | `0x0025c330` (gp-0x6538, PS2 003eba40) | high |
| rand | `FUN_0010fdd8` (PS2 0026a5b8): state `0x0025c2d8` (gp-0x6590), same LCG, returns new state in v0 | very high (asm) |
| char flag word | `0x00245418 + i*0x48`, bit 0x01000000 = bounty_hunter | high (handler code identical) |
| model slot | `*(s16*)(0x003708dc + i*0x11c)`; model table pointer variable at `0x0024a480`, entry stride 0x10, type byte +2 | high (PSP 00117448 and 00127644 use the same fields) |
| PS2 callees to replace | FUN_0010c9c0 (memcpy), FUN_0026a5b8 (rand), pool sort: all done inline / with 0x0010fdd8 | |

## 3. Hook points (all pairs checked in `asm_psp`: both displaced instructions are plain, the 2nd one is not a branch target; inject.py displaced instructions run AFTER the handler)

| # | Address | Displaced instructions | Function | Handler | What it does |
|---|---|---|---|---|---|
| 1 | **0x0019d378** | `move a0,s1` ; `move a1,s5` | 0019d1f8 (loader), after the path string was built (join point of both path branches), before the level .txt is read | `lsw2_hook_chars_loader` | if BH mission: collect pool, shuffle, fill list A with the hunters (+0xffff padding to 8 entries), set A count = 8. |
| 2 | **0x00127ab8** | `addiu t0,t0,-0x7eb0` ; `sw t0,0(a1)` | 00127a84 helper, normal branch, `*param_2 = &B` (primary list) | `lsw2_hook_list_primary` | if BH mission: build list D, add `(D - B)` to t0 (so the result is &D whatever the relocated immediate is). |
| 3 | **0x00127ad8** | `addiu a0,a0,-0x7eb0` ; `sw a0,0(a2)` | 00127a84 helper, normal branch, `*param_3 = &B` (secondary) | `lsw2_hook_list_secondary` | if BH mission: add `(D - B)` to a0 -> secondary list = D. |
| 4 | **0x000f991c** | `sw s1,0x24(sp)` ; `sw s2,0x28(sp)` | 000f9918 (PS2 0024abd0) entry | `lsw2_hook_gate_a0` | BH mission: regs[a0] = 0 -> the function's own `param_1 == 0` early return (0x000f993c -> 0x000f9bb0, returns 0) fires. |
| 5 | **0x000fab10** | `sw s0,0x28(sp)` ; `sw s1,0x2c(sp)` | 000fab04 (PS2 0024c0c8) entry | `lsw2_hook_gate_a0` | BH mission: a0 = 0 -> `s5 = a0` (0x000fab38) -> `beq s5,zero,0x000fad48` (0x000fab3c) exits, body skipped. |

Notes on the three non-obvious hooks:
* **Hook 1, ",player" gate without touching the instruction stream.** The ",player" branch (0x0019d530..0x0019d558) appends to A only while `A_count < 8` (`slti a2,a0,8` at 0x0019d534). We pre-fill A with the hunters and pad to 8 entries with id 0xffff, flag 0, and set the count to 8: the branch never appends. After the parse the game writes A[8].id = 0xffff (0x00388148, still inside A: B starts at 0x00388150), skips the `count==0/1` fix-ups (0x0019d67c/0x0019d6e0) and copies A[0..7] to 0x00383888 + terminator. All consumers (`00101098`, `001475cc`, `00117b20` args = A[0], A[1]) stop at the first 0xffff, so the list they see is exactly [h0..h(n-1)]. Only difference to PS2: the count variable `0x0025e048` reads 8 instead of n; its only readers are 0019d1f8 and 00127ae8 (`slti 2` / `bne`) where 8 and n>=2 behave the same.
* **Hooks 2/3.** In the helper the pointer is built as `lui hi` + `addiu lo` (HI16/LO16 relocated). The handler therefore adds `(&D - &B)` to the register holding `hi` instead of assuming the immediate. `&B` (0x00388150) and `&D` (blob data) must both be relocated addresses in the C code. Only the "normal" (non 0x1c) branch is hooked. The 0x1c level and the `iGpffffb674`/DAT_005bd05c "restart with character change" path (0x00127c28..0x00127c9c, writes the free play list directly) are left as they are (the PS2 BH tail would store the free-play list for both there as well, and BH never sets that path: BH has free play off).
* **Hooks 4/5** only set `a0 = 0`; no flow change, no branch displaced.

Why D is built lazily (hook 2) and not in the loader: the PSP loader has no list D, `,resident` entries are already in C (`0x00388218`, count `0x0025e050`) when hook 2 runs, and the result is the same list in the same order as PS2 builds (pool, target, resident). Hook 2 runs after the loader (0012e338 calls 0019d1f8 at 0x0012e3ac, 00127ae8 later at 0x0012e5f4 / via FUN_0000a7a4) and only when the level changed (`00127ae8` returns NULL lists when `level == previous level`, e.g. restart: the old A/D stay valid).

## 4. Player 2 / co-op (the important part)
* PS2: P1 = A[0], P2 = A[1]. Both come from the same shuffled pool of up to 8 distinct hunters, so P1 != P2 always (shuffle only permutes). If the pool had only 1 entry the loader duplicates it into A[1] (P2 = same hunter, flag 1); if 0, A falls back to the level's first B/C character twice. The draft does the same (pool of 1 -> A[1] = A[0]; pool of 0 -> loader hook returns without touching A, so the level's ",player" entries are used and the PSP fallback logic applies).
* On PSP, 2-player ad-hoc runs the **same loader and the same spawn function (`00101098`) on both consoles**; each console builds its own A from its own random state. With the game's rand (`bh_shuffle_seed == 0`) the two machines get different orders -> console 1 would show hunter X as player 1, console 2 hunter Y as player 1. **To have both players see consistent, valid characters the shuffle must be identical on both**: either the net layer sends a 16-bit seed from host to client before the level load (set `bh_shuffle_seed`, hook uses a private copy of the same LCG, no use of the game's rand) or `bh_shuffle_seed` is set to a constant per mission (e.g. mission index + 1). Nothing else in this piece depends on the network. I did not trace the PSP net code (`0x00054a84`..`0x000551cc` adhoc init) for how the second player's character is announced: unknown. **Risk: if the net code already negotiates characters separately it will have to be told that BH slots 0/1 are A[0]/A[1].**
* Both A[0] and A[1] are always valid character ids (>= 2 pool entries in practice; hunters are loaded through list D).

## 5. How the target is placed (answer)
* Data: `bh_mission_rec[0]` (u16, the id above, e.g. 3 for R2-D2 in mission 0).
* The id is added to list D right after the hunters (PS2 FUN_00306300 step 4) so its character data is loaded for the mission level; the actual placement is **by the level's AI script** (`CreateCreatures "locator=MissionTarget" "type=<NAME>" "script=MissionTarget"`, the type name equals the char table name of the id: R2D2, benkenobi, Chewbacca, PrincessLeia, admiralackbar, Yoda, C3PO, LandoCalrissian, LukeSkywalker_Tatooine, HanSolo). Gates 4/5 stop the level's ordinary creature set-up so only the mission population exists.

## 6. Open questions / risks (NOT facts)
1. **PSP RAM**: with 8 candidates the PS2 spawns all 8 hunters as your team and keeps all their models resident. PSP may not have the memory. `BH_TEAM_MAX` in the draft caps both the player list and D (set 4, or 2 in co-op, if loading fails). Not tested.
2. **Pool content on PSP is run-time dependent**: `modelslot != -1 && type != 4` can exclude e.g. niennumb. If fewer than 2 survive, P2 duplicates P1 (matches PS2).
3. The PSP char parser (`FUN_001966cc`, PS2 FUN_002fd050) must really set bit 0x01000000 for bossk/dengar through `txt_file="greedo"`. The txt files are byte-identical and the keyword handler exists at 0x001932e8, but I did not execute it.
4. `bh_active` / `bh_mission_rec` belong to the menu/start piece: they must be set before the level change that loads the mission level and cleared (as PS2's FUN_00247098) before the loader runs for the next, non-BH level, otherwise the hub (`map`) would be loaded with the hunter list. The menu piece must also clear free play (`0x0025c330`) as PS2 FUN_0036d110 does, otherwise helper 00127a84 takes its free-play branch (0x00127aa8..) which is not hooked.
5. Restart of the same level skips the loader (stale-but-valid A/D, nothing reloaded); a restart that goes through another level reshuffles (or reuses `bh_shuffle_seed`).
6. FUN_0024abd0/FUN_0024c0c8 gates are taken from batch4 (high confidence) but their callers' behaviour on the PSP in BH was not tested.
7. Hook 1's `count = 8` trick changes `0x0025e048` from the PS2 value (pool size) to 8; harmless for the two readers found (0019d1f8, 00127ae8) confirmed by an asm search of `-0x4820(gp)` over all of asm_psp (only 0019d1f8 and 00127ae8 reference it; `-0x4818(gp)`, list C count, only 0019d1f8, so D reading C in hook 2 is safe).
8. Relocation: the draft uses absolute Ghidra addresses; every address-valued constant (list A/B/C, 0x0024a480 pointer variable, rand) must be emitted relocated by the injection tool (the char-table data reads use `lui/lw` too).

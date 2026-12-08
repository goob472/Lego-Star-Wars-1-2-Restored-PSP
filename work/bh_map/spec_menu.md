# spec_menu: the Bounty Hunter mission-select menu (hub BH room) on PSP

Piece name: `menu`. Code draft: `work\bh_map\draft_menu.c`. All PSP addresses are Ghidra (module-relative) addresses of BOOT.BIN, gp = 0x00262868 (from `iGpffff9abc == DAT_0025c324`). File offset = address + 0x74 below 0x0025a874 (segment 1), address + 0x70 above (segment 2: 0x25a878..). PS2 data were read from `SLUS_214.09` (vaddr = Ghidra address).
FACT = read in the binaries/decompile. INFERENCE = reasoned. Nothing was compiled or run.

## 0. Summary

* The menu is a **custom entry of the generic menu framework** (menu stack). PS2: entry with id 10 in the game-menu table at 0x003ea1d8 (22 entries, ids 0..0x15); callbacks `init=0x0036ddb8`, `draw=0x0036d478`, `update=0x0036d110`. On PSP the same framework exists (table 0x24a670, 24 entries ids 0..0x17, copied at boot into the runtime table 0x2430b8 by 000c2534) but PSP **re-used id 10 for its "save game" screen** and has no BH entry. The BH menu must be appended to the runtime table with a free id (0x18).
* The menu is **opened from the hub area callback** (PS2 FUN_002aec88 -> PSP 001569e8): when a human player stands on terrain type 0x14 ("BH pad" in the BH room) and no other menu is open, it calls `psp_ui_enter(); menu_push(id); psp_ui_leave()`. PSP has the identical code for terrain types 0x0e, 0x0f (other pads) and 0x18 (save pad), but not for 0x14.
* The menu lets players pick one of 10 targets (portrait row, left/right), shows the mission name (text 35..44) and the title (text 345), a "completed" icon, supports 1 or 2 players (2 players must both press select = "ready"). Confirm = `bh_start(sel)` (flag 1) + pending level := mission level. The normal level-change machinery then loads the level. Cancel closes the menu stack.
* Door: the hub obstacle `bounty` (door_bounty) is kept shut until all bounty hunters (8 chars flagged `bounty_hunter`) are unlocked (PS2 FUN_0036dd38). PSP dropped that test, so the door presently opens like an ordinary range door.
* The briefings (text 301..330) are NOT drawn by this menu (see section 3.3). They are drawn by the mission intro card (spec_hud, P5).

## 1. PS2 behaviour, in detail

### 1.1 Menu framework (PS2 FUN_002081d8 = push, FUN_00208538 = pop)
Runtime table `0x3e2480` (stride 0x1c, count `DAT_003e22c0`): first the 22 static framework menus (ids 1000..1021) then the game table copied by `FUN_0020df30(0x3ea1d8, 0x16, 10, 0x262910, 1, 0)` (called from FUN_002635c8). Entry layout (FACT, from FUN_002081d8/00208538):
`+0 id, +4 init (after creation, and after a child menu closes), +8 draw (called with DAT_003e22b4=1 at creation to count items, then every frame), +0xc update (per-frame input callback), +0x10 close callback, +0x14 s16 x_cur=-1, +0x16 s16 y_cur=-1, +0x18 0`.
Menu objects: stack at `0x5a38c8`, 0xe4 bytes each, `DAT_003e22b8` = depth. `DAT_003e2300` = fade-in float (0..1), `DAT_003e2304` = 0..128 alpha (both zeroed at push, ramped by the input processor FUN_002087f0).
The BH entry (FACT, bytes at 0x3ea2f0): `{id=0xa, init=0x36ddb8, draw=0x36d478, update=0x36d110, close=0, -1, -1, 0}`.
Other PS2 entries that matter: id 0x15 = `{draw 0x36d8b8, update 0x36de20}` = the BH result/time HUD, which PSP kept as id 0x17 (10edc8, 10ed50, pushed by 00110764). So only the mission menu is missing on PSP.

### 1.2 How the menu is opened (FUN_002aec88, hub area callback; PSP 001569e8)
Block C of the function (FACT):
```
bVar1 = false
for p in DAT_003e9278[0..1]:   // player objects
    if p && (p+0x208 bit39 == 1) [PSP: (*(u32*)(p+0x20c) & 0x80)] && *(char*)(p+0x291) != 0
         && *(char*)(p+0xd7d) == -1 && *(char*)(p+0x295) == 0x14:  bVar1 = true
if (DAT_005bd5fb == 0) {                       // re-open lock
    if (0.0 < DAT_005bcbcc) { if (FUN_0020e1e8() == 0) DAT_005bcbcc -= dt; }      // 0.6 s after a cancel
    else if (FUN_002629e8() == -1 && bVar1) { FUN_002a7338(); FUN_002081d8(10,-1,-1); FUN_0029d328(); }
} else if (!bVar1) DAT_005bd5fb = 0;
```
`p+0x295` is the "terrain type under the player" (FUN_001bda60 returns `*(byte*)(DAT_0053a7d0+0x60)`, DAT_0053a7d0 = the terrain polygon found by FUN_001b1ad0; INFERENCE from the code, not tested). Types 0x0e, 0x0f, 0x14, 0x18 all have flag 0x2000 in the type table (`0x3f1ff6` PS2 = `0x2533be` PSP, tables identical). In the same function: type 0x0e -> menu 0xc, 0x0f -> menu 0xb (these are PSP 0xe and 0xd), 0x14 -> BH menu id 10. `FUN_0020e1e8` = PSP 000c639c ("a framework menu with id 1000..0x401 is on top"), `FUN_002629e8` = PSP 0010ac38 (top menu id, -1 none), `FUN_002a7338` = PSP 0014ed50 (fills the 2 player slots: char icon id, active flag; clears the "ready" bytes), `FUN_0029d328` = PSP 00140d20.
The only writer of `DAT_005bd5fb` = 1 is the menu's cancel path (1.5).
No unlock test here: the room is only reachable through the door (1.6).

### 1.3 Init (FUN_0036ddb8, asm only; decoded by hand)
```
DAT_005f5540 = 0.0                       // "completed icon" fade
for i in 0..9: DAT_005f5548[i] = (i == DAT_003f8560) ? 1.0 : 0.0    // per-portrait focus
FUN_0036cfc0(1)                          // layout, snap
```
`DAT_003f8560` = selected index (initial data 0, never reset, so the menu re-opens on the last choice).

### 1.4 Layout (FUN_0036cfc0, decompile)
`x = -(0.12*4.5) - 0.035*0.5 - 0.035*0.5 = -0.575`; for i = 0..9: `if (i==0 && sel==0) x += 0.035; target[i] (0x5f5570) = x; cur[i] (0x5f5598) = snap ? x : approach(cur[i], x, 5.0); x += 0.12; if (i == sel-1 || (i<9 && i==sel)) x += 0.035`. Constants: spacing `DAT_003f8570` = 0.12, gap `DAT_003f856c` = 0.035. `approach(a,b,r) = a + (b-a)*min(1, r*dt)` (PS2 FUN_00287ca8 = PSP 00132688, bodies identical).

### 1.5 Update (FUN_0036d110, decompile)
Inputs: pad array `0x5e7840 + pad*0x60` (PSP 0x36d080, same stride 0x60; PSP 001548d4/00153bd0/00151f98 confirm w2 = `+8`, w4 = `+0x10`). Per active player i (`DAT_005ca7e4+i != 0`), with `w2 = pad[i].w2`, `w4 = pad[i].w4` ("pressed this frame" bit words; select mask `DAT_005e9040`, back mask `DAT_005e9044`, set by FUN_002460a0 to 0x40/0x10 (or 0x820/0x40) -> PSP `0x25de88/0x25de8c` = 0x40/0x20 set by 000f4404):
* `w2 & SELECT`: if player 0 or player 1 is not active -> go (single player). Else if `ready[i]==0`: `ready[i]=1`; if not both ready -> sound MenuSelect, else go.
* else `w2 & BACK`: if not both players active, or `ready[i]==0` -> back. Else `ready[i]=0`; if neither is ready now -> back, else sound MenuBack.
* else left (PS2 0x8000 in w2|w4) -> left; right (0x2000) -> right.
Processing order player 0 then 1; the loop stops after player 0 if go or back is set.
After the loop:
* **go**: `FUN_0036dea8(sel)` (record pointer `DAT_005f5514 = 0x3f8470 + sel*0x18`, `DAT_005f5518 = 1`, `FUN_00341dc8(0,&DAT_005f5530)` timer = 0, `FUN_0026a540(0)`); sound MenuSelect; `DAT_003eba44 = 0; DAT_003eba40 = 0` (free play off); `DAT_003f122c = *(s16*)(DAT_005f5514 + 2)` (pending level id). No other call: the per-frame loader (FUN_003503a0, called at the end of the main update 00246290 while `DAT_003f122c != -1`) starts the fade and the level change. The menu is not popped; the level change clears it. (PS2 menu 261108/0x1 does the same bare `DAT_003f122c = 0xb0` for the title screen, PSP 0010c6bc does `DAT_0025c420 = 0xb0`: same mechanism.)
* **back**: sound MenuBack; `DAT_005bd5fb = 1; DAT_005bcbcc = 0.6; FUN_0020e0e0(&stack[depth]); FUN_0020e088(); DAT_005e910c = 0` (save cursor of the top menu, drop the whole stack, level clock := 0).
* **left**: `if (sel > 0) sel--`. **right**: `else if (sel < 9) sel++`.
* if `sel` unchanged: `DAT_005f5540 += 2*dt` (cap 1.0); else sound MenuMove (0x465008 is "MenuMove"; 0x464fe8 "MenuSelect"; 0x464ff8 "MenuBack") and `DAT_005f5540 = 0`.
* `focus[i] = approach(focus[i], (i==sel) ? 1 : 0, 5.0)` for the 10 entries; `FUN_0036cfc0(0)`.

### 1.6 Draw (FUN_0036d478, decompile; all inside `if (DAT_003e22b4 == 0)`), `A = DAT_003e2300` (menu fade)
1. Text, mission name: `FUN_00210748(0, y=-0.525, 1.0, 0.625, 0.625, 0.625, size 1.7, (&DAT_005cab40)[rec[sel].+4 (35..44)], 0, rgb 255,191,0, 1,0,0)`.
2. Text, title: same with `y = +0.525, size 1.25, DAT_005cb0a4 (= text id 345 "Bounty Hunter Missions"), rgb 255,255,255`.
3. If `DAT_005bba14[sel] != 0 && 0 < DAT_005f5540*A`: `FUN_002ad3d8(0, -0.495, DAT_005f5540*A, 499, -1, -1)` = spinning HUD icon 499 (the same call the minikit HUD uses) = "mission completed".
4. 10 portraits: for i: `b = A*(focus[i]*0.3+0.7)`, `b2 = (i==sel && DAT_005a41b0 != 0) ? b*0.7 : b`; `FUN_00295090(cur_x[i], -0.725, 0, 0.125 + (0.2-0.125)*focus[i], b, b2, rec[i].+0 (TARGET char id), 0x1c9, 1)`.
5. Two arrows with the players' char icons: `FUN_00295090(-0.775, 0.745, 0, 0.16, v0, v0, DAT_005ca7e0, 0x1c7, 1)` and `FUN_00295090(+0.775, 0.745, 0, 0.16, v1, v1, DAT_005ca7e2, 0x1c5, 1)` with `v = active ? 1 : (int)0.25 == 0`.
6. Button prompts `FUN_002954c8(1.0, 1.0, act0, a0, -1, b0, -1, act1, a1, -1, b1, -1)`; both active: ready[i]==0 -> (a=0x2d6, b=0x2c5), ready -> (a=-1, b=0x2d8); otherwise (0x2d6, 0x2c5) for both.
Briefing text 301..330 is not drawn here (confirmed: the function references no such index).

### 1.7 Mission table (`0x3f8470`, 10 x 0x18 bytes, FACT)
`+0 s16 target char id, +2 s16 level id, +4 s16 name text, +6 s16 briefing text, +8 250000, +0xc 50000, +0x10 s16 180 s, +0x12 u8 index (0 in the file for ALL ten, so PS2 uses record 0's time and flag 0 for every mission; retail PS2 bug)`.
| i | target char | level | name | briefing |
|---|---|---|---|---|
| 0 | 3 | 3 | 35 | 301 |
| 1 | 51 | 12 | 36 | 304 |
| 2 | 11 | 23 | 37 | 307 |
| 3 | 18 | 34 | 38 | 310 |
| 4 | 206 | 79 | 39 | 313 |
| 5 | 5 | 144 | 40 | 316 |
| 6 | 7 | 105 | 41 | 319 |
| 7 | 30 | 107 | 42 | 322 |
| 8 | 23 | 21 | 43 | 325 |
| 9 | 28 | 77 | 44 | 328 |
(+0 is the TARGET (R2D2=3, Obi-Wan=51, ...), not the hunter; the brief called it "hunter".) Level ids are identical on PSP (verified by spec_flow 0.3). Char ids are portable (spec_chars).

### 1.8 Unlock check and the door (FUN_0036dd38, FUN_002eb740)
`FUN_0036dd38`: `for i < DAT_005f5510: if (FUN_00256730(DAT_005f5520[i]) == 0) return 0; return 1`. The pool (`DAT_005f5510` count, `DAT_005f5520[]` ids) is built at every level change by the loop in FUN_0027e590 (all chars with the `bounty_hunter` flag 0x1000000 and a model; spec_chars: ids 2, 54, 165, 192, 207, 208, 220, 236). `FUN_00256730` = PSP 000ff7a0 (non-zero = unlocked/purchased). So: **the BH door opens when every bounty hunter character is unlocked.**
Uses: (a) FUN_002eb740 (obstacle update; PSP 0018b1f4, match 0.98): at level 0xb0, for the obstacle `DAT_005bd06c` ("bounty", looked up in FUN_002ae578 / PSP 00152798 `DAT_00387e8c = FUN_00187a1c(..,"bounty")`) `bVar4 = (FUN_0036dd38() == 0)`; `bVar4` set means "locked": the switch cases (types 1,2,3...) then skip the opening code. The two other gates `DAT_005bd064/68` (gate_e5/e6) use per-episode flags in the same branch. (b) FUN_002aec88 about 0x2af570: the door "approach marker" for obstacle index 3 requires FUN_0036dd38() != 0 (PSP 001569e8 has `else if (uVar11 != 3)` there: the bounty case is simply missing; cosmetic).

## 2. PSP equivalents (all FACT unless marked)

| PS2 | PSP | notes / how sure |
|---|---|---|
| game-menu table 0x3ea1d8 (22 entries) | 0x24a670 (24 entries, ids 0..0x17), copied by 000c2534 to runtime 0x2430b8+0x2d8; runtime table `0x2430b8` (stride 0x1c, cap 100, count `0x25b990`=50 after boot) | certain (000c2738 reads `0x2430b8`, count `DAT_0025b990 = n+0x1a`; call site 0x1140fc passes a1=0x18) |
| FUN_0020df30 | 000c2534 (0.98) | |
| FUN_002081d8 (push) | 000c2738(id, startItem, ?) | certain; creation order identical (slot +8 first with DAT_0025b984=1, then slot +4) |
| FUN_00208538 (pop) | 000c29fc / 000c2b20 | not needed |
| FUN_0020e0e0 / FUN_0020e088 | 000c26d0 / 000c268c (0.92/0.94) | certain by body |
| menu stack 0x5a38c8 | 0x34aac0 (0xe4 per entry), depth `0x25b988` | |
| DAT_003e22b4 | 0x25b984 | |
| DAT_003e2300 / 2304 | 0x25b9d0 (float fade) / 0x25b9d4 (int 0..128 alpha) | `000c6498` writes them; other PSP menus pass 0x25b9d4 as the 16th argument of the text call |
| input processor FUN_002087f0 | 000c6498 (calls update = slot +0xc) | certain (line 352) |
| FUN_002aec88 | 001569e8 | certain (0.95; blocks A/B/C line up with PSP ids 0xe/0xd/0xa) |
| FUN_001ee658 (sound) | 0009c9fc(name, 0) | |
| FUN_00210748 (text) | 000c8350 (0.9); wrapper 000c8db8 = PS2 00211418 | arg order verified in asm 0010dfc0 (floats in f12..f18, ints a0..t3, 16th arg alpha on the stack) |
| FUN_00295090 (portrait/icon) | 0013eb5c | arg shape verified in asm (x,y,z,scale,a,b / id,sprite,1); sprite ids 0x1c7/0x1c5 are the same in PSP 0010dfc0 |
| FUN_002954c8 (prompts) | 001428fc (0.89) | 12 args verified (act0, a,b,c,d, act1, a,b,c,d) |
| FUN_002ad3d8 (HUD icon) | 0014ee14 (0.94) | called the same way for icon 499 in PSP 00142f40 |
| FUN_00287ca8 (approach) | 00132688 | identical body, dt = 0x25de28 |
| FUN_002a7338 / FUN_0029d328 | 0014ed50 / 00140d20 | |
| FUN_0020e1e8 / FUN_002629e8 | 000c639c / 0010ac38 | |
| FUN_00256730 (unlocked?) | 000ff7a0 | used the same way in 001548d4 (0 -> "MenuNoEntry") |
| FUN_0036dea8 | **00110730 + record** = `bh_start(idx)` (other specs) | |
| `DAT_003f122c` | `DAT_0025c420` (iGpffff9bb8) | pending level |
| `DAT_003eba40/44` | `0x25c330 / 0x25c334` | from 001106b8 vs 0026a4b0 |
| `DAT_005ca7e0..9` | `0x3839f8..0x383a01` (0014ed50) | ready bytes = 0x383a00/01 |
| `DAT_005a41b0` | `0x25de24` | from 0010edc8 vs 0036d8b8 |
| `DAT_005e7840` pads | `0x36d080` | |
| `DAT_005cab40` text pointers | `0x36ef68` (id -> char*) | spec_hud confirmed; title text 345 = 0x36ef68 + 0x564 |
| FUN_0036dd38 | **none** (func_map entry 0001673c is wrong) | re-implemented (`bh_all_unlocked`) |
| FUN_0036cfc0, FUN_0036ddb8, FUN_0036d110, FUN_0036d478 | none | re-implemented in draft |
| `DAT_005e910c` | not found | only a clock reset; skipped |
| `DAT_005f5514` (record ptr), `DAT_005bba14` (done flags) | none | owned by spec_flow / spec_winlose (`bh_table`, `bh_done`) |

PSP pad button bits (FACT from 001548d4): w2/w4 bit 1 = up, 2 = down, 4 = left, 8 = right (PS2 0x1000/0x4000/0x8000/0x2000 in the same four-FUN_0020e140 slot order). Select/back = `0x25de88`, `0x25de8c` (0x40/0x20 by default; read them at run time like 00153bd0 and 00151f98 do).

## 3. Design on PSP

1. Register menu `BH_MENU_ID = 0x18` in the runtime table at boot (hook H2).
2. Provide `init/draw/update` (draft).
3. Open it from the hub callback (hook H1) when `*(s8*)(player+0x295) == 0x14`, with its own re-open lock and timer (the PSP block for 0x18 uses `DAT_0025de2e` / `DAT_0034b3f0`; do not touch them).
4. Start via `bh_start(sel)` + `PSP_NEXT_LEVEL = level`.
5. Door lock (hook H3), optional but restores the original gating.
6. The PSP minikit mode shares `DAT_0025c324`; `bh_start` (spec_flow/spec_coexist) takes care of that. The menu only calls `bh_start` after confirmation, never earlier.

### 3.1 Why a new id and not 10
PSP 0010ac38-based checks and every PSP caller push id 10 for the save screen (3 call sites). Reusing 10 would break it. Ids 0x13..0x17 are in the table; code pushes 0x10,0x11,0x12,0x15,0x16,0x17 and (via variable) others. 0x18 is not in the table and not pushed anywhere (grep of dump_psp for `FUN_000c2738(` literal ids; ids passed through variables `(int)cVar1`, `DAT_0025c2b0`, `uGpffff9a48`, `uVar4` were not tracked: INFERENCE that none reaches 0x18; they come from the level-select/char-select code with small constants). If you prefer, any id in 0x18..0x3e7 works.

### 3.2 Table capacity
`000c2534` clamps `param_2 + 0x1a <= 100` (so capacity 100 entries; `0x243630..0x243ba8` (entries 50..99) is zero in the file and followed by unrelated data at 0x243ba8). Appending one entry is safe. HOOK_REG is idempotent per call of 000c2534 (called once, from 000c265c at 0x1140fc).

### 3.3 Briefings
Text 301..330 are used by the mission intro title card (PS2 FUN_00298xxx family, spec_hud P5: `TXT_TABLE[rec+6..]`), not by this menu.

## 4. Hook points

| id | address | original | new | what it does |
|---|---|---|---|---|
| H1 | 0x00156f40 (in 001569e8, after block B, before block C) | `jal 0x001fb934` (0x0c07ee4d, bytes `4dee070c`), delay slot `move s0,s2` stays | `jal HOOK_TICK` | HOOK_TICK first calls 001fb934 (the displaced call; no args, no live a-regs), then the BH trigger. All paths of block B reach this instruction (branches at 0x156e7c/84/ac/c0/d0/d8 all target 0x156f40). Runs only in the hub (the callback is the hub's). |
| H2 | 0x000c2600 (in 000c2534) | `jal 0x000c2268` (0x0c03089a, bytes `9a08030c`), delay slot `move a0,s4` | `jal HOOK_REG` | a0 = s4 (log buffer) is passed through to the displaced call. `0x25b990` already holds `n+0x1a` (stored at 0x000c25f0). HOOK_REG fills entry `0x2430b8 + count*0x1c` and `count++`. |
| H3 | 0x0018bad0 (in 0018b1f4, hub branch at level 0xb0) | `bnel s3,a0,0x0018bb00` (0x5664000b, bytes `0b006456`); delay slot 0x18bad4 `lbu a0,0x77(s3)` | `j bh_door_stub` | s3 = obstacle pointer, t1 = `&DAT_00387e80` (gate array, `[1]`=e5, `[2]`=e6, `[3]`=bounty `DAT_00387e8c`), a3 = bVar4 ("locked": set to s6 = 1 at 0x18bafc and 0x18ba9c). Stub: if s3 == [2] continue at 0x18bad8; if s3 != [3] go to 0x18bb00; else call `bh_door_locked()`; locked -> `move a3,s6` + `j 0x18bafc`; unlocked -> `j 0x18bb00`. The stub saves/restores ra,t0..t3. Written as a comment at the end of the draft (unassembled). |

None of the hooks displaces more than one instruction; all use `jal`/`j` with the original delay slots kept.
Optional H4 (cosmetic): door approach marker, hub area 001569e8 near 0x1571xx (`else if (uVar11 != 3)`): PS2 code for index 3 = `if (FUN_0036dd38()==0) skip; else treat like the other gates`. Not drafted.

## 5. What must still be provided by others / assumptions

* `bh_table[10]`, `bh_done[10]`, `bh_start(int)`: names from draft_winlose.c / draft_flow.c (two drafts define `bh_start` differently: reconcile; this draft only needs "flag=1, record set, bh_active=1").
* `bh_pool[]` / `bh_pool_n`: draft_chars.c; the hook that fills them runs at level change. In the hub it runs when the hub loads (PS2 builds it always). If the pool is empty `bh_all_unlocked()` returns 1 (as on PS2).
* Persistence of `bh_done[]`: PS2 keeps it inside the save block (0x5bba14, near the end of the 0x408-byte block). The PSP block is `0x36e880..0x36ec88` and its layout is NOT the PS2 layout (PS2 `0x5bb9e2` = PSP `0x36ec52`, but PS2 `0x5bb658` (block start) = PSP `0x36e880`, offsets differ by 0x48 from the middle on). Without a free byte range the flags are lost on power-off. See spec_winlose section on saving.

## 6. Open questions / risks (NOT facts)

1. **Terrain type 0x14 in PSP `map.ter`**: the trigger relies on the BH room having a floor polygon of type 0x14 in the hub terrain. `map.ter` differs between builds (442012 vs 441672 bytes, common prefix 0x6bb24, tails differ); I could not parse the format to check. If the type was stripped, H1 will never fire. Fallback: trigger on proximity to the `bounty_null` object / a position box in the BH room, or patch type bytes. Needs a ter parser (terrain loader PS2 001ad2e0 / PSP counterpart, polygon `+0x60`).
2. **PSP uses 0x18 for the save pad in the same hub**: type 0x14 might be re-purposed by PSP. In PSP the type table entries 0x14 and 0x18 are identical to PS2 (flag 0x2000), and PSP 00159c58 still uses type 0x14 for a footstep case (level 0x5f), so the type exists; whether a hub floor uses it is unverified.
3. The select/back masks `0x25de88/0x25de8c` are runtime values (file image has junk there); same pattern as 00153bd0, so reading them at run time is right.
4. Direction bits: left = 4, right = 8 in w2|w4 are inferred from 001548d4 (col -1 / +1) and from the PS2/PSP 4-slot correspondence. If a PSP pad mode offers only analog input, w4 may be the analog-derived word; both are OR-ed like in 001548d4 so either works.
5. Text alpha: the PS2 text calls pass no alpha (hidden 16th arg). I pass `0x25b9d4` (menu fade alpha), the value other PSP framework menus use (0010c90c). If text appears dim, use 0x80.
6. Two-player handshake relies on `0x383a00/01` being zeroed by 0014ed50 every time the menu is opened (it is, see its decompile). If someone pushes the menu without `psp_ui_enter()` the ready bytes may be stale.
7. `DAT_005e910c = 0` (PS2 back path) has no known PSP twin; skipping it only matters if that clock drives a visible effect after leaving the menu.
8. `psp_char_unlocked` semantics for the 8 hunters: nonzero for purchased characters. Whether PSP's shop/unlock data flags all 8 as purchasable (so the door can ever open) is unverified. Test: temporary `bh_all_unlocked() == 1`.
9. The menu leaves the framework stack alone on confirm (as PS2). If the level change does not clear it on PSP, call `psp_menu_clear()` after setting `PSP_NEXT_LEVEL` (cheap safety).
10. The "completed" icon uses `0014ee14` internals (`DAT_0025ce70/78` offsets); y position copied from PS2; may sit a few pixels off. Cosmetic.
11. Mission index byte (+0x12): PS2 image has 0 in all ten records (so only flag 0 and record 0's time are ever used). The draft indexes `bh_done[]` by the real selection index, which differs from PS2 behaviour (intended; winlose helper does the same).

## 7. Flow summary on PSP (to test)
1. Hub loaded -> 000c2534 registered id 0x18.
2. Player walks onto the pad -> H1 sees `p+0x295 == 0x14`, menu id 0x18 pushed (0014ed50 before, 00140d20 after).
3. Left/right moves the focus, MenuMove sound; select (both players if 2) -> `bh_start(sel)`, `PSP_NEXT_LEVEL = level`, free play off.
4. Per-frame loader (001e5928 via 000f5090 tail) runs the transition; scripts see MissionMode == 1 (spec_flow).
5. Cancel -> stack cleared, `bh_trig_flag = 1`, 0.6 s timer; menu can re-open after the player left the pad.

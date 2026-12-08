# spec_hud: Bounty Hunter on-screen code for the PSP (piece "hud")

All PSP addresses are Ghidra addresses of BOOT.BIN (module is relocatable; every absolute address and every j/jal target below needs the relocation applied by the integration step). gp = 0x00262868 (derived: `sw a0,-0x6544(gp)` at 00110738 stores `DAT_0025c324`). C draft: `draft_hud.c`.

Shared symbols the draft needs from other pieces (not defined here): `bh_active` (int; BH marker, because PSP reuses the flag 0x0025c324 for minikit mode) and `bh_mission` (pointer to the current 0x18-byte mission record = PS2 `DAT_005f5514`).

## 1. What the PS2 does (HUD)

### 1a. FUN_002985c8 (in-game HUD, per frame) BH part
Inside `if (DAT_005f5518 != 0)` (only when `DAT_005bcd74 == 0`, not on the 0x1b/0x1c screens):
1. Timer text: `max(0, (short)record.time_limit - DAT_005f5530)` formatted by FUN_00341ba0, drawn by FUN_00211398 at (0, y, 1.0, 0.6 scale, text, 0, 0xff,0xbf,0) with `y = DAT_003f221c + (DAT_003f2218-DAT_003f221c)*sin(DAT_005ca0e0*16384)` (HUD slide-in). The limit is `*(short*)(&DAT_003f8480 + *(char*)(DAT_005f5514+0x12)*0x18)`, i.e. record +0x10 (value 180 in all 10 records; read from SLUS). Note: record byte +0x12 is 0 in the file image, so PS2 effectively reads record 0 every time. Harmless (all 180) but for the icon see risk R3.
2. Target-face icon, drawn right after the timer when `iVar1 == 0` (`iVar1 = (DAT_003e4b48==0) ? DAT_003ea444 : DAT_005a8ef8`) and `FUN_0036da30(0) != 0` and `DAT_003e9298 != 0`:
   - `FUN_0036da30(0)`: loop over all characters (`DAT_003f1fd8`, count `DAT_005c4eb0`, stride 0xf68); keep the one with `(*(ulong*)(c+0x208) & 0x100100000000) == 0x100100000000` (high-word bits 0 and 12), `c[0x29b]==0`, `c[0x290]==-1`, nearest (squared distance on +0x90..+0x98) to player 1 (`DAT_003e9298`, pos +0x90); returns the pointer (the mask-OR output is not used with arg 0).
   - alpha: `pulse = sin(2*fmod(DAT_005e90a0,0.5)*65536)*0.2+0.8`; `d = min(10, sqrt(min(dist²(p1,t), dist²(p2,t))))`; `a = pulse*(1-0.1*d)`.
   - `FUN_00295090(0, 0.055 - y, 0, 0.25, a, a, hunterCharId, 0x1c9, 1)` where `hunterCharId = *(short*)(&DAT_003f8470 + idx*0x18)` = record +0 (3,51,11,18,206,5,7,30,23,28). FUN_00295090 draws the two frame icons 0x1c9, 0x1ca (parallax names, via the cell table at `game+0x1150`) and, since param_9=1, the character's own face icon (`char_table[id*0x48+0x3e]`, +1 if char state byte `0x11c*id` is 0xb).
3. In BH no "%i/%i" collectible counter is drawn (FUN_00296c48 line 310: `DAT_005f5518 == 0` required for FUN_00347e58).

### 1b. FUN_0036d8b8 (second BH HUD item; PSP twin 0010edc8, called through a table)
`flag == 2` (mission finished): blinking (0.2 s of every 0.3 s) remaining time `limit - timer`; else the normal text. Already present in PSP, only the limit source differs.

### 1c. FUN_002b1938 (title/briefing text shown while the level loads and at start)
Normal path shows level title, episode line "%s %i", level name, description (up to 5 lines, 3 if level flag &4). BH path (`DAT_005f5518 != 0 && DAT_005f5514 != 0`): no title lines; only line 2 = text[record+4] (mission name, ids 35..44, drawn at 2x scale) and the briefing = text[record+6], following ids (301..330, 3 lines per mission) with a hard cap of 3 lines.

## 2. PSP counterparts (facts)

| PS2 | PSP | note / confidence |
|---|---|---|
| FUN_002985c8 | 00143bc4 | high (batch6, asm checked). Timer block present, target icon missing |
| FUN_00296c48 | 00142f40 | high |
| FUN_00347e58 | 001def28 | high (PSP version tests the flag and uses icon 0x1f1) |
| FUN_0036d8b8 | 0010edc8 | high |
| FUN_002b1938 | 00158e10 | high; single caller 0012e338 @0012ec9c |
| FUN_00295090 | **0013eb5c** | func_map 0.75 and I confirmed: same 9 params, same loop over 2 parallax icons, same char-icon lookup (`DAT_0025bec8+0x20, +0x3e, *0x48`), PSP callers pass 0x1c9/0x1c5/0x1c7 exactly like PS2. Medium-high |
| FUN_0036da30 | none | **re-implement** (done in draft, `bh_find_nearest_target`) |
| FUN_00341ba0 | 001d8a60 (secs,0,1,1,buf) | high |
| FUN_00211398 | 000c7c2c | high |
| FUN_00112680 (fmod) | 0000ec3c | high |
| sin table 0x491648 | 0000e250(ushort angle) | high; PS2 `table[(int)(x*65536)>>1&0x7fff]` = `sin16((int)(x*65536))` |
| FUN_0010e770 (dist²) | none (func_map 0016018c is wrong) | inline C in the draft |
| FUN_00292108 (find char by id) | 001351f8 | high (not needed by my piece) |

Globals (PSP): flag 0x25c324; BH timer 0x384668 (=DAT_005f5530; reset by 001d8c54, ticked by 001d8c90); char array base 0x25c558 (iGpffff9cf0), count 0x25de9c (iGpffffb634), stride 0xf68; active human chars: 0x25c0fc / 0x25c100 (iGpffff9894/9898, set by 000fb9b4, = PS2 DAT_003e9298/929c, checked: same logic); `iVar1` sources 0x25c010 / 0x25c2c4 / 0x25deb0; HUD slide-in 0x25e130, y limits 0x25c630/0x25c634; clock for pulse 0x36ecc8 (= PS2 DAT_005e90a0, mapping 5e9098->36ecc0, 5e90a0->36ecc8 confirmed by 0010edc8/000fd018); text table `0x36ef68` (id -> char*), PS2 `DAT_005cab40`.
Character flags: PS2 `+0x208` ulong, bit n of the high word = PSP `+0x20c` bit n (verified with 001351f8 vs 00292108: bit0 and bit 12 = 0x1001). Offsets +0x29b, +0x290, +0x90 same on both.
Time limit on PSP today: ushort at `0x002523dc + level*0x70 + 0x38` (= `DAT_00252414[lvl*0x38]`, "par time", e.g. level 33 = 105). It is read at exactly three HUD-ish places: 00143bc4 (0014421x), 0010edc8 (0010ee44) and the results code (001475cc, 0014b540). `DAT_0036ea28[lvl*3]` is the saved **best time** (copied from save data in 001265c0), NOT a limit: see risk R1.

## 3. Hook points (instruction patches)

Patch list (displaced instruction -> replacement). `JAL(x)` = `0x0c000000 | (x>>2)`, `J(x)` = `0x08000000 | (x>>2)`, using relocated targets.

| # | address | original | replace with | purpose |
|---|---|---|---|---|
| P1 | 001442a4 (in 00143bc4) | `jal 0x000c7c2c` (word 0x0c031f0b) | `jal bh_timer_tramp` | after timer text: draw target icon. Delay slot 001442a8 (`add.s f13,f13,f18`) stays. Tramp calls 000c7c2c with unchanged arg regs (f12-f17, a0-a3, t0; no stack args), then `bh_hud_after_timer()`. Caller-saved regs are dead after the call in the original too; f20 (0.0) and s-regs are preserved by C. |
| P2a | 00144200 (00143bc4) | `lhu a0,0x38(a0)` (0x94840038) | `jal bh_limit_stub` | limit = record+0x10 (180) in BH. a0 = level row ptr in, limit out in a0. Next instr 00144204 `mtc1 zero,f20` runs in the delay slot, next-next 00144208/0014420c use a0 as returned. Stub only touches v0. |
| P2b | 0010ee44 (0010edc8) | `lhu a0,0x38(a0)` | `jal bh_limit_stub` | same, flag==2 blink. 0010ee48 `mtc1 zero,f20` is the delay slot. |
| P4 | 001def28 (entry of counter HUD) | `addiu sp,sp,-0x80` (0x27bdff80) | `j bh_counter_stub` | skip the "%i/%i" counter in BH (PS2 draws nothing). 001def2c (`lw a2,-0x6544(gp)`) stays as delay slot; stub re-executes the displaced addiu and `j 001def30`, or `jr ra` when bh_active. Covers all 3 callers (001438f8, 0014390c, 0010ef3c). |
| P5 | 0012ec9c (in 0012e338) | `jal 0x00158e10` (0x0c056384) | `jal bh_title_tramp` | title/briefing. Args at the site: f12=dt (lwc1 -0x4a40(gp)), f13=alpha, a0=level (-0x6424(gp)), a1=0 (delay slot 0012eca0). Tramp tail-jumps to `bh_title_draw` (BH) or the original 00158e10. |

Gating inside the stubs: `bh_active != 0` (and `bh_mission != 0`). Everything else (minikit mode) runs the original instructions.

What each hook does:
- **P1 / bh_hud_after_timer**: exactly the PS2 block of 1a.2 using 0013eb5c: `psp_draw_char_icon(0, 0.055 - y, 0, 0.25, a, a, hunter_char, 0x1c9, 1)`; `y` recomputed with the same formula as the timer (asm 0014425c..001442a8). Draw order: timer first, icon after, as on PS2.
- **P2**: pure data-source swap (see section 5, R1 for the other readers).
- **P4**: counter icon 0x1f0/0x1f1 not shown. (Explains the batch5 difference: PSP draws the counter also when flag!=0 with icon 0x1f1 = PSP minikit-challenge mode; PS2 BH draws nothing.)
- **P5 / bh_title_draw**: copy of 00158e10's draw part with the BH string selection and 3-line cap (draft). Only difference from original: skip lines "level/episode title", "%s %i", level name; name line text from `TXT_TABLE[rec+4]` via 000055d4, briefing from `TXT_TABLE[rec+6..]`, 3 lines. The `iVar12==0x191` special case of the original is dropped (BH ids 301-330 never equal 0x191=401).

## 4. PSP draw functions used
000c7c2c (HUD text), 001d8a60 (time to text), 0013eb5c (icon frame + character face), 0000e250 / 0000ec3c (sin, fmod), title text engine 00027d64/00026af4/000261c4/00026250/00027e98/00027e08/000c7504/000265d0/00027e50/00027ed4/0002695c/00027994/000261f8/000055d4/0000ccbc/000214d8/000269c4/000351e8 (all prototypes read from asm: float args in f12.., font ptr in a0).

## 5. Open questions / risks (separated from facts above)

R1 (important for the timer piece, not this one): PSP `001d8cf0` timeout test (asm 001d8ea8..001d8ecc) loads the limit from `0x36e880 + lvl*12 + 0x1a8` = **best time** `DAT_0036ea28[lvl*3]` (float) and calls `00110764(3)` when `timer >= that`. Never-played level => 0.0 => immediate time-out the first frame the `+0x130 ->+0x2e & 0x10` condition is true. For BH the limit must be 180.0f; the hook there must give `f13 = 180.0f` (instruction 001d8ec0 `lwc1 f13,0x1a8(a0)`; a stub cannot be placed with a plain jal because the next instruction is the compare, so replace the pair 001d8ea8..001d8ec0 or poke the value). Whoever does the timer must use the same `bh_mission->time_limit`. The HUD countdown and the timeout must agree.
R2: The results code (001475cc l.269, 0014b540 l.472) also reads `0x252414`; with BH it needs the same swap (not my piece, same stub works: `lhu x,0x38(a0)` pattern).
R3: PS2 reads the mission index from `record+0x12` which is 0 in the file; in the PSP port use the record pointer directly (`bh_mission->hunter_char`). If the original game really shows mission 0's hunter for every mission this would be a PS2 bug; I assume it is not (+0x12 may be filled at init by code I did not find).
R4: 0013eb5c/0013d6d8 drawing with hunter characters: icons for hunter chars exist on PSP (assets.md: icons identical), but I did not check that each char id (3,51,11,18,206,5,7,30,23,28) has a non-zero cell in `game+0x1148 + iconIdx*0x10`. `0013eb5c` has no "0 < alpha" guard (PS2 had), I added one. Not verified at runtime.
R5: `bh_find_nearest_target` mirrors FUN_0036da30 literally. The same flag combination matches every active NPC (bit 12 = PS2 bit 0x2c), so the "target" for alpha is simply the nearest such NPC, as on PS2; the real target char is found elsewhere (FUN_00292108/001351f8 by id) and is the win-check piece's job.
R6: Registers across P1: I assumed no caller-saved register is live between 001442a8 and 001442b0 (`li a0,0x10` is set before the join, fp holds `iVar2`). Checked on the asm: yes (a0 reloaded, fp/s-regs untouched).
R7: `bh_title_draw` is a re-implementation of ~300 instructions of 00158e10; it assumes `0x2c107c` is a 64-byte matrix passed to 0000ccbc (as the original does) and the colour globals 0x25c9a0/a4/a8. Copied from the decompile; not compiled/tested. The original has a PSP-only `& 0x40` special-level branch that BH bypasses.
R8: `bh_active` must be cleared when leaving a BH mission/returning to the hub; otherwise minikit mode would get BH HUD. PSP 00125d3c sets the flag to 4 on entering hub level 0xb0 if non-zero; HUD hooks do not care about the state number, only `bh_active`.
R9: Hunter-face icon placement (0, 0.055 - y) and scale 0.25 come from PS2 constants (0x3e800000, DAT 0.055); PSP screen is 480x272 vs 640x448, but the PSP HUD uses the same normalised coordinates for the timer so I kept them. May need a visual tweak.
R10: Mission-won/time-out on-screen messages ("Mission complete" id 49, "Out of time" id 54): PSP gets there through state 0x17 (00110764 -> 000c2738(0x17)) and the results code; not covered here.

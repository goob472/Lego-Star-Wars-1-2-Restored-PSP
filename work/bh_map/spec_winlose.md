# SPEC winlose: how a BH mission is won, lost and scored (PS2) and how to restore it on PSP

Companion C draft: `draft_winlose.c`. All PSP addresses are Ghidra addresses of BOOT.BIN (rebase at assembly). Read from `asm_psp\*.asm`, `dump_*\*.c`, SLUS_214.09 and BOOT.BIN (data read directly). Nothing was changed.

## 0. Summary of what the research found
1. The PSP already contains the whole 4-state machine on `DAT_0025c324` (1 running, 2 won, 3 time out) with PS2-identical screen/sound/random code: `00110730` (start), `00110764(n)` (end). PS2 `FUN_0036db70` (win body) is byte-for-byte the same work as `FUN_0036df00(2)`, so **PSP `00110764(2)` is the win action**. What is missing is only the win DETECTION (`FUN_0036db70`'s test), the per-mission data (table, completed flags, limit), and three script/score details.
2. The PSP uses the flag for a minikit time-challenge (per CHAPTER limit `DAT_0036ea28[ch*3]`, per-chapter done byte `0x0036ea27[ch*0xc]`, result block in `001475cc` keyed on `DAT_00253b37`). BH must run in parallel: own marker `bh_active` + `bh_rec`.
3. **`MissionMode` and `MissionWon` (script variables used by all 28 mission AI scripts, `missiontarget.scp` goes to state `Captured` when `MissionWon == 1`) are stubbed on PSP**: getter functions at `001b83c0` and `001b83c8` are `jr ra; mtc1 zero,f0` (constant 0.0). On PS2 they read the flag. Without this the 10 mission levels never spawn the target at all. This is the most important find of this piece.
4. The record's first field (+0x00) is the TARGET character id, not the hunter (batch6 said "hunter"; wrong, see 1.3).
5. Save: PS2 stored BH data (best-time overrides 0x5bb9ec[10 floats], done flags 0x5bba14[10 bytes]) inside the saved block; the PSP block (0x36e880, size 0x408) has NO room for them (section 6).

## 1. What PS2 does
### 1.1 Start (not my piece, for reference)
`FUN_0036dea8(idx)`: `DAT_005f5514 = &DAT_003f8470 + idx*0x18` (record), `DAT_005f5518 = 1`, `FUN_00341dc8(0,0x5f5530)` (zero timer), `FUN_0026a540(0)` (seed). Called by menu `FUN_0036d110` (confirm) and restart `FUN_002a6e20` (`FUN_0036dea8(*(byte*)(rec+0x12)); DAT_003f122c = *(short*)(rec+2)`).

### 1.2 Record (10 x 0x18 bytes at 0x003f8470, read from the ELF)
`+0 s16 target char id, +2 s16 level id, +4 s16 name text (35..44), +6 s16 desc text (301,304..328), +8 int 250000, +0xc int 50000, +0x10 s16 limit = 180, +0x12 byte "index", +0x13..0x17 zero`.
- Raw rows: (3,3,0x23,0x12d) (51,12,0x24,0x130) (11,23,0x25,0x133) (18,34,0x26,0x136) (206,79,0x27,0x139) (5,144,0x28,0x13c) (7,105,0x29,0x13f) (30,107,0x2a,0x142) (23,21,0x2b,0x145) (28,77,0x2c,0x148).
- **+0x12 is 0 in all ten rows and nothing ever writes it** (no global in 0x3f8482.. is referenced). Consequence in retail PS2: `DAT_005bba14[idx]` and restart (`FUN_0036dea8(rec[0x12])`) always use mission 0. Fact. The PSP port should write the real index (draft does it).
- +8/+0xc (250000 / 50000): not referenced by any function (only 0x3f8470/74/80/88 are referenced by code). Unused.
- Evidence that +0 is the target: ids map to mission order R2D2, Obi-Wan, Chewbacca, Leia, Ackbar, Yoda, C-3PO, Lando, Luke, Han = 3,51,11,18,206,5,7,23,30,28 vs mission names text 35-44; `FUN_00306300` adds it to character list D so the model is loaded; `FUN_0036db70` looks the entity up by it; target script is `CreateCreatures "type=<X>" "script=MissionTarget"`. (Exact char-table index to name not verified: the table is built at runtime from a char list file.)

### 1.3 Target defeated = "capture": `FUN_0036db70` (called every frame from end of `FUN_00289898` when `flag!=0 && DAT_005f5514!=0`)
```
t = FUN_00292108(rec->charid, 0,0,1,0)            // find entity by char id (+0xf22), active (+0x20c bit0), and bit 0x1000
if (timer(0x5f5530) >= 3.0 && FUN_002629e8() != 0x15) {   // not in first 3 s, result screen not already queued
  mask = t ? t.+0x1f8 (64 bit own collision bit)
           : OR of +0x1f8 of every char with (+0x208 & 0x100100000000)==that, +0x29b==0, +0x290==-1  // fallback
  for slot in DAT_003e9278[0..7]: if slot && slot.+0x208 bit39 && (slot.+0x200 & mask) != 0 then WIN
}
WIN = flag=2; rand; toggle DAT_003f8388 (active player) if needed; DAT_005f44b8=0; FUN_002081d8(0x15,-1,-1) (results screen); FUN_0029ccc8()
```
`+0x1f8` = entity's own collision bit (`1<<charslot`, set at spawn: `FUN_00287d40`), `+0x200` = bits of entities it has touched (OR-ed in the collision routine `FUN_00219560` both ways, cleared on removal `FUN_00287e58`). The target AI is `SetInvulnerable` + neutral (`scripts/missiontarget.scp`), so "defeated" is physically **a human player (slot with bit 39 = PSP `+0x20c & 0x80`) touching the target** (capture). The script then sees `MissionWon == 1` (flag==2) and goes to state `Captured` (FaceCamera). The fallback branch (target entity not found) is odd (any touched unowned AI counts) but is copied faithfully.

### 1.4 Lose: `FUN_003413e8` (per-frame) -> `FUN_0036df00(3)`
When `flag==1 && game+0x120 != -1 && (level_rec(+0x130)+0x2a & 0x10)`: timer `0x5f5530..3c` advances by dt; limit = `DAT_005bb9ec[rec->index]` (float save override, always 0) else `(float)rec->limit` (180). `if (limit <= timer) FUN_0036df00(3)` = `flag=3` + same body as win + sound at 0x465020 ("MK-Panel"). Screen 0x15 = results.

### 1.5 Results/score `FUN_0029d4d8` (results struct 0x3f2898; PSP 0x253a90 same inner offsets)
BH block (keyed on `DAT_003f2940` = copy of flag, PSP slot would be `0x253b38`): `DAT_003f28f8/fc = total studs copy`, `DAT_003f28ec = DAT_005f5530` (timer). If flag==2: first = `!DAT_005bba14[idx]`; if first: `DAT_003f2990=0x31` (popup), `DAT_005bb9e0 += 2`, `DAT_005bb9e2 += 1`, `DAT_005bba14[idx]=1`. Bonus `max(0x96, (limit - timer) * 0x96)` added to the displayed score copy (`FUN_0029cfc0(0x3f28fc,bonus,0)`). Then queue screens 0x1a(first), 0x16 (if `DAT_005bb9e2` grew), 9,10,0xb,0xc,0xff. Time-out (3): no rewards, same queue. No studs reward other than the displayed bonus; the 250000/50000 ints are not used.
HUD `FUN_0036d8b8` shows `limit - DAT_005e90f8` while flag==2.

### 1.6 After
Results "continue" -> `FUN_002a6e20(param)`: param!=0 -> level 0xb0 (hub "map"), `DAT_003f2af0 = rec[0x12]` (menu cursor); param==0 (retry) -> `FUN_0036dea8` + `DAT_003f122c = rec[2]` (replay). `FUN_00247098` clears the flag when the destination chapter lacks bit 0x10. Progress screens: `FUN_0036dfc0` counts done flags; `FUN_002a7010` awards `DAT_003f2a84` (= award id 7) when count==10; `FUN_00264698` recomputes counters (+2,+1 per done mission). "Victory" sound: `002b2ac8` preloads it when flag != 0.

## 2. PSP equivalents (all checked in dump/asm)
| PS2 | PSP | notes |
|---|---|---|
| `DAT_005f5518` flag | `DAT_0025c324` (gp-0x6544) | shared with minikit challenge |
| `DAT_005f5514` record ptr | none, new `bh_rec` | |
| `DAT_005f5530` timer | `DAT_00384668` (float[4], tick `001d8c90`) | high |
| `FUN_0036dea8` | `00110730()` (no arg) + new bh_start | high |
| `FUN_0036df00(n)` | `00110764(n)` screen id 0x17 (PS2 0x15), sound `"MK-Panel"` for 3 | high, identical body |
| `FUN_0036db70` | none; re-implement (draft `bh_win_check`), end action `00110764(2)` | high |
| `FUN_00292108` | `001351f8` same signature | verified by reading both |
| `FUN_002629e8` | `0010ac38` (returns top screen id, -1 none) | high |
| `DAT_003f1fd8/DAT_005c4eb0` | value of `0x0025c558` (iGpffff9cf0) / value of `0x0025de9c` (iGpffffb634), stride 0xf68 | confirmed in 001351f8 asm (`lw v1,-0x6310(gp)`, `lw t3,-0x49cc(gp)`) |
| `DAT_003e9278[8]` | `DAT_002498dc[8]` | |
| char field offsets +0x1f8,+0x200,+0x208(64 bit),+0x290,+0x29b,+0xf22 | same offsets; 64-bit words are two u32: `+0x1f8/+0x1fc`, `+0x200/+0x204`, `+0x208/+0x20c` | `000e320c` vs `00219560` |
| game struct `PTR_DAT_003f1f94` | value at `0x0025c4a0`; `+0x120` chapter idx, `+0x130` chapter record, rec`+0x2a`->`+0x2e` | |
| `FUN_0029cfc0` | `0013dc30(ptr,hi,lo,hi,0)` | same call shape in 001475cc |
| `FUN_0010b7b0` | `00008ea0` | graph match 1.0 |
| `FUN_001eb9e8`(name->id) | `0015a3cc(name,list,count)` | |
| 0x15 results | 0x17 | `00110764` passes 0x17 |
| popup 0x31 | 0x32 | PSP's own win block uses 0x32 |
| `DAT_005bba14`, `DAT_003f8470`, `DAT_005bb9ec` | none | new / see 6 |

PSP win/time-out machinery already present: timer tick and time-out in `001d8cf0` (limit `DAT_0036ea28[chapter*3]`, same condition `rec+0x2e & 0x10`); results block in `001475cc` (per-chapter, see hooks); HUD timer in `00143bc4` (limit `lhu 0x38(chapter rec)` at `00144200`).

## 3. Hooks (exact addresses). `J` = replace instruction with `j trampoline` (its delay slot is the following original instruction, which is harmless in each case, stated below).
Callee-saved regs and sp are untouched by the C functions. Trampolines must live in the code cave and use only a0-a3/t*/v* for scratch.

**H1 win check, end of `0013a5c4`** (only `jr ra` at 0013c2d8; epilogue starts 0013c298).
Displaced: `0013c298 lwc1 f20,0x20c(sp)`. Delay slot executed: `0013c29c lwc1 f22,0x210(sp)` (fine).
```
TR_H1: jal bh_win_check ; nop
       lwc1 f20,0x20c(sp)
       j 0x0013c2a0 ; nop
```
**H2 time-out replaces `001d8e6c..001d8ed8`** in `001d8cf0`. Displaced `001d8e6c lw a0,-0x6544(gp)`; delay slot `001d8e70 li a1,1` harmless. Both entries (8e30 beq, 8e68 fallthrough) land on 8e6c. Nothing in a0-a3,t* is live at `001d8edc` (next is `jal 00141384`); s1/s0 not live either.
```
TR_H2: jal bh_timer_tick ; nop
       j 0x001d8edc ; nop
```
**H3 results/score** in `001475cc`, at `00147d6c` (first instruction after `bne a0,s3,0x00147e64` of the "flag==2" branch; s4=0x253a90, fp=0x36e880, s3=2 live). Displaced `00147d6c lb a1,0xf4(s4)`; delay slot `00147d70 lui a2,0x25` harmless.
```
TR_H3: jal bh_results ; nop
       bltz v0,1f ; nop
       move s0,v0            ; s0 = first-time flag (arg of queue entry 0x1a at 00147e68)
       move s1,zero          ; s1=0 skips the chapter icon-list block at 00147e74 (not for BH)
       j 0x00147e64 ; nop    ; continues: queue 0x1a,0x16,9,10,0xb,0xc exactly as PSP does
1:     lb a1,0xf4(s4)
       j 0x00147d70 ; nop
```
(PSP's own block increments chapter flag `0x36ea27[ch*0xc]` and uses the chapter par table; skipping it for BH is the point.)
**H4 script vars**: at `001b83c0` write `j bh_get_MissionMode ; nop`; at `001b83c8` write `j bh_get_MissionWon ; nop` (each stub is exactly 8 bytes: `jr ra; mtc1 zero,f0`; next function at 001b83d0). Float return in f0. Alternative: change the getter pointers in the table at `0x00255ac4` (MissionMode) and `0x00255ad0` (MissionWon) (they are relocated words; keep relocation). PS2 originals: `0x003313d8` (flag != 0 -> 1.0) and `0x00331400` (flag == 2 -> 1.0).
**H5 "Victory" preload**: join point `0015c2d0` in `0015b84c` (`beq a0,s6,0x0015c2e0` with delay `li a1,0x12`; a0 = `*(s2+0x120)`; s5 = list, s4 = count are live). Delay slot executed: `0015c2d4 li a1,0x12`.
```
TR_H5: move a0,zero ; move a1,s5 ; jal bh_preload_victory ; move a2,s4
       lw a0,0x120(s2)
       beq a0,s6,0x0015c2e0 ; li a1,0x12
       j 0x0015c2d8 ; nop
```
String "Victory": `0x00231c8c` (also 0x00229240).
**H6 restart/retry** `00147288`: change the `jal 0x00110730` at `00147364` to `jal bh_restart_hook` (delay slot `lb a0,0xf4(s1)` = chapter, untouched). Other caller `001552e0` (minikit menu) stays on `00110730`.
**H7 minikit end guard**: change `jal 0x00110764` at `0014166c` (00141384, delay `li a0,2`) to `jal bh_set_state_guard` so 10 minikits cannot end a BH mission. Needed only if a BH level has 10+ minikit pickups; cheap safety.
**H8 clear marker**: `000f5fd4` in `000f58e0` (after both `sw zero,-0x6544(gp)` at 000f5f98/5fc8; join `000f5fcc..`). Displaced `000f5fd4 lw a0,-0x5fc8(gp)`; delay slot `000f5fd8 li a1,-1` harmless.
```
TR_H8: jal bh_level_change_hook ; nop
       lw a0,-0x5fc8(gp) ; li a1,-1
       j 0x000f5fdc ; nop
```
**H9 10/10 award**: join `0014754c` in `00147440` (`lw a1,-0x6588(gp)`; a0 = `lhu 0x3d0(s0)` counter used at 147550; s0 = 0x36e880 live). Delay slot `00147550 sll a2,a0,5` harmless.
```
TR_H9: jal bh_award_check ; nop
       lhu a0,0x3d0(s0) ; lw a1,-0x6588(gp)
       j 0x00147558 ; nop
```
**H10 HUD time limit (other piece/risk)**: `00144200 lhu a0,0x38(a0)` in `00143bc4` gives the countdown limit from the chapter record; for BH it must use `bh_time_limit()` (seconds as float) to match the time-out. Not drafted.
**H11 counter recompute (not drafted)**: `00110338` (PS2 `00264698`) must add 2/1 per done mission.
Also needed by other pieces: `bh_start(idx)` is the entry for the menu (`FUN_0036d110` equivalent), plus the hub cursor (`DAT_003f2af0` on PS2; PSP counterpart not located).

## 4. Rewards (answers)
- Studs/money: none. Only: first completion = +2 to u16 `0x36ec50`, +1 to u8 `0x36ec52` (PS2 `DAT_005bb9e0/e2`, the % / bricks counters), popup id, and a display-only score bonus `max(150, (180 - time) * 150)` added to the results score copy.
- 250000 / 50000: unreferenced, ignore.
- 10/10 done: award id 7 (`DAT_003f2a84`; PSP slot `0x00253bbc` holds 7).
- PS2 per-mission best-time floats `0x5bb9ec[10]`: never written, only used as limit override when non-zero. Ignore.

## 5. Facts vs assumptions
Facts: all PS2/PSP code listed above, offsets, getters decoded from raw bytes (`0x1b83c0`, `0x1b83c8`, PS2 `0x3313d8`, `0x331400`), table rows, award value 7 on both, "+0x12 = 0 for all rows".
Assumptions: (a) 0x17 = PS2 0x15 (PSP `00110764` passes 0x17 and `0010ac38` returns the top screen id) high; (b) popup 0x32 is the BH popup (only evidence: PS2 0x31, PSP block uses 0x32) medium; (c) `0013dc30` adds a 64-bit (hi,lo) to the display score at results+0x64 (call shape only) medium; (d) `+0x20c & 0x80` = PS2 bit 39 (same test in `00110764`) high.

## 6. Save file
PS2 saves block 0x5bb658 size 0x3ec (+ backup 0x5bba48); inside it 0x5bb9ec..0x5bba20 (0x34 bytes: 10 best-time floats + 10 done bytes + pad) is BH data. PSP block: 0x36e880 size 0x408 (`0010d4f4`, `00113ef4`; backup 0x383e48). The PSP removed those 0x34 bytes (name buffer `0x36ec5c` follows `0x36ec58..5a` directly, with +8 bytes added at the end). **No free space for 10 done flags.** Per-chapter records (0x36ea20 + ch*12) are fully used (+0..+7 bytes all referenced, +8 float limit). Candidate: bits 25-31 of `DAT_0036ec40` (PS2 counterpart `DAT_005bb9d0`, loop uses bits 0-24; PSP only sets 0x1000000) give only 7 bits, not verified free. Options: (1) not persistent (RAM only, `bh_done[]` lost on reboot, counters recomputed) simplest; (2) 7+3 bits in two spare locations after the save helper verifies them; (3) enlarge the block (rejected: size is hard-coded 0x408 and neighbours at 0x36ec88 are used).

## 7. Risks / open questions
- PS2->PSP level id mapping and chapter flag `+0x2e & 0x10` for the 10 mission chapters (else the flag is cleared at level load by 000f5fc8 and `bh_active` cleared by H8). Not checked per mission.
- Where the new data/code lives (cave) and relocation of the 4 trampolines/getter patch are for the assembler.
- Hub: `00125d3c` sets flag 4 on entering level 0xb0 if non-zero; PS2 has no such state. Effect on BH hub/menu not analysed.
- Fallback branch of the win test and the 3 s guard are literal copies; the target's `+0x1000` flag semantic (param_4 = 1) not independently explained.
- PSP minikit mode and BH share per-frame code (`0010ce10`, `001d2124`, etc. gate on the flag): these now also fire for BH exactly like PS2 did (good) but were not re-verified one by one.
- Char-table ids in the record are runtime indices of the PS2 char list; the PSP char list may order differently: verify ids against PSP `chars_psp.txt` order before reuse.

# LSW1 per-area set pieces -> LSW2 PSP (port_setpieces)

Files (new, staged in `work/lsw1_levels/pending/setpiece/` at the lead's request - copy all four into `work/lsw1_levels/src/` together, then apply the diffs below): `lsw1_setpiece.c`, `lsw1_setpiece.h`, `game_syms_setpiece.txt`, `hooks_setpiece.txt`.
Compile check (from pending, -I pending/setpiece -I src, plus -fno-jump-tables): zig cc mipsel/mips2/-msingle-float/-Os - **0 errors, 0 warnings**. All undefined
symbols of the object resolve to game_syms_setpiece.txt, existing game_syms_*.txt, lsw1_area_common.c
(l1_locator / l1_spawn_ai / l1_type_id), bh_call and memset (tools/rt/rt.c). New symbol prefixes GAMEL1S_ / GAMEL1K_ /
GAMEL1B_ are not used anywhere else. Assembly: none in this file (the BoulderSection action thunk goes through the
existing `ACT` macro in lsw1_cmds_thunks.S - see diffs).

Not touched: Jedi_B, podrace, Dogfight_A, Gunship_A/B. Already ported elsewhere (skipped): Kamino_D vents and
Factory_B belt / ConveyorStopped (lsw1_puzzles.c, l1p_245_* / l1p_255_*).

## Hook layout

| area | slot(s) | how |
|---|---|---|
| 273 Cruiser_D | start/init/frame | defined here (`lsw1_a273_*`, weak slots had no port) |
| 272 Cruiser_C | init -> `l1s_272_init`, frame defined here (`lsw1_a272_frame`) | diff in ep3 |
| 259 Factory_G | start/frame -> `l1s_259_*` | diff in ep2 |
| 280 Grievous_A | start defined here (`lsw1_a280_start`), frame -> `l1s_280_frame` | diff in ep3 |
| 270 Cruiser_A | start/frame defined here | - |
| 282 Kashyyyk_A | start/frame -> `l1s_282_*` | diff in ep3 |
| 283 Kashyyyk_B | start/frame -> `l1s_283_*` | diff in ep3 |
| 285 Kashyyyk_D | start/frame -> `l1s_285_*` + AI action BoulderSection | diffs in ep3, cmds |
| 246 Kamino_E | init/frame -> `l1s_246_*` | diff in ep2 |
| 205 Gungan_A | start/frame -> `l1s_205_*` | diff in ep1 |
| 237 Retake_F | start/init defined here | - |
| 234 Retake_B | start/frame -> `l1s_234_*`, init defined here (`lsw1_a234_init`) | diff in ep1 |
| 199 NegA | start/frame -> `l1s_199_*` | diff in ep1 |
| 276 Cruiser_G, 200 NegB, 201 NegC, 216 Rescue_C, 235 Retake_D, 236 Retake_E, 256 Factory_D, 258 Factory_F, 243 Kamino_A | start/frame defined here | - |

Level-session reset: `hooks_setpiece.txt` wraps the level-start call `0x12686c` (`jal 0x1265c0`, inside 0x126848,
which clears the per-area blocks 0x3890c0) = LSW1 level start 0x2504d8. POST clears `l1s_cuts_played` (LSW1
0x54a4a0[cut] counters) and the Kamino_A brush threshold (LSW1 0x550964). No other hooks file touches 0x12686c.

## Items (LSW1 behaviour -> port)

### Cruiser_D 273 (LSW1 91: +0x10 0x24b188, +0x14 0x24b290, +0x18 0x24b3c8) - huge wall / lift chase
- Special `lift`: anim speed 0.1 (forward) / -0.1 (reverse). Time kept across area loads (LSW1 .data 0x360e1c = 1.0,
  direction 0x360e20 = 1).
- Init: Cruiser_E (274) not visited this level -> time 1.0, playing, speed 0.1. Visited and reversed -> resume
  backwards from saved time. Visited, not reversed -> stopped at anim end.
  "Visited": LSW1 0x54ab58 + idx*0x1d8 & 1 -> PSP block 0x3890c0 + idx*0x3e0 & 1 (idx = position of 274 in the level
  record list *(area+0x130), count +0x3b).
- Frame: var `LiftChase` = 0; `r2_lift` gizmo fully open (PSP +0x24 == 2 = LSW1 +0x18 & 0x1000) and direction
  forward -> direction -1, speed -0.1. While playing: forward -> LiftChase = 1; every live player whose platform
  (+0x28e) is the lift's (0x65c74(0x16204(h))) or whose z (+0x98) > lift z is killed `0x1341b4(c, 2)`;
  "Cru_HugeWallMoveLp" at the lift each frame.
- While chasing, any player death restarts the area: PSP 0x1341b4 level-0x1f restart sequence
  `0x1109dc(*0x25dee4); *0x25c2f4 = 1; *0x25cfac = 1; *0x25c2f8 |= 0xf7; 0x1d169c(area)`. The port detects the death
  (+0x29b becoming non-zero) the same frame for crushes and on the next frame for other causes.

### Cruiser_C 272 (LSW1 90 frame 0x24b028) - Palpatine on his chair
Story only: while var `FreePalpatine` < 2, Palpatine (LSW1 char 100) is placed at locator `Palpatine` (pos +0x6c..74,
yaw +0x28a = locator +0x1c) every frame. Char found with 0x1351f8(68, 0, 0, 1); handles re-looked-up until found.

### Factory_G 259 (LSW1 70 frame 0x247458 tail)
AI_ObiWan (0x1adc98 on area+0x26c) pinned at (112.76, 0.75, -10.5) (bits 0x42e1851f / 0x3f400000 / 0xc1280000), yaw
= -0x4000 + sin(2*pi*fmod(clock,2)/2) * 30 deg (one full sway per 2 s; clock from area start). "Fac_ObiRestraintLoop"
at (112.77, 0.99, -10.52) every frame until all four prison1..4 blowups have +0x20 bit 0.

### Grievous_A 280 (LSW1 98 start 0x255b38)
rocks_02 hidden at area start in free play, or once both cuts ep3_generalgrievous_intro1 (0x4b) and _intro2 (0x4c)
have run this level (tracked per level with l1s_cuts_played; reset at level start).

### Cruiser_A 270 (LSW1 88 0x255620 / 0x2556c0; reset case 0x58 of 0x23ac70; cut-end table 0x3cf830 cut 0x45)
State 2 (free play, or ep3_cruiser_intro already played this level) -> starfighter1/2 shown at start, else hidden
(state 0). Cut finished -> state 1 -> next frame state 2 and both shown.

### Kashyyyk_A 282 (LSW1 100)
After ep3_kashyyyk_order66 (0x50) has played to its end: each player slot whose type (+0xf22) is 5 or 320 (Yoda)
gets byte +0xd69 (= LSW1 *(c+0xec8)+0x7c7; LSW1 sub+X -> PSP char+X+0x5a2) cleared, once per area load.

### Kashyyyk_B 283 (LSW1 101 0x24bbb0 / 0x24bcd0) - mines
mine_01..06: dynamic collision cylinder radius 0.75 at the mine (LSW1 0x212c30 = PSP 0xd571c, table 0x244048,
16 x 0x58, active +0x48) while the mine is visible; entry cleared when hidden, re-added if shown again.

### Kashyyyk_D 285 rolling balls, Kamino_E 246 Slave I / turrets
Full decode, mapping, tests: sections appended below (from the dedicated sub-ports).

### Gungan_A 205 (LSW1 8 0x241f40 / 0x2420c8)
- Spawner: locator pairs origin_N / target_N, N = 0.. (max 32, stops at first missing pair). Timer += dt; > 0.5 s ->
  random pair r = rand % pairs. Live neutral AI (team bit 4, not team bit 1, flags &1 and &0x1000, alive) < 4 ->
  next of Kaadu, gungan, Falumpaset, gungan (cycling, script "Wildlife"); else 50/50 STAP ("STAP") or battledroid
  ("Battledroid"). Spawned at origin pos/yaw/info, goal locator = target_r; timer = 0.
- Trees: branch1 anim time >= 241 -> "GunA_TreeFall" once; treebit_1a playing -> "GunA_TreeLift" each frame;
  branch1 >= 322 -> camera shake 0.3 (0x1068e8) + rumble 0.8 (0xfb8cc) once.

### Retake_F 237 / Retake_B 234 - blowup <-> special links
At area init each link entry (0x1a2ba4 record: +0x56 count, entries +0x5c stride 0x10, flags +0x68) with (f & 0xc) == 0
and (f & 3) != 0 is shown when its blowup is done (+0x20 bit 8), inverted when f & 1. Retake_F: platform1..3.
Retake_B: window_{a,b,e,f,g}{14,15,17} (15). Retake_B shutter2 playing -> "ResX_MarbColLp" each frame.

### Sound / effect bits
- Coin door (NegA 199 0x2419a8, Cruiser_G 276 0x24b6f0): blowup coin_door playing, time enters [35, 36) ->
  "NegA_CoinMDoorUp" once per entry.
- NegB 200: "FField" (by id) each frame while force_field_move_a visible. NegC 201: same while pad_gate1c hidden.
- Rescue_C 216: ring_plat3c "ResX_MarbColLp" while time in [6,27] or [38,59]; gate_lift1a/2a "ResX_PoleLift_Rise"
  once on entering [6,27] (re-armed in [1,5] or [60,64]), "ResX_PoleLift_Lower" once in [38,59] (re-armed [28,37]).
- Retake_D 235: gate/gate1/gate2 "ResX_PortCulLp" while playing, "ResX_PortCulEnd" once when stopped at end
  (re-armed when stopped at time <= 1); r2_lift "Ep1_5_OutdoorPlatform" once when it starts (re-armed at time <= 1 or
  >= end). Retake_E 236: lift_r2_lift1, lift_r2_lift2 (only while visible) platform sound; shutter PortCulLp / End once.
- Factory_D 256: bucket sounds on pot_a, pot_b, pot_a1..a4 with thresholds 64, 120, 145, 258, 310, 434, 446, 520,
  125(+42), 248, [1,2), [127,129) (Fac_BucketGearUD / ArriveLock / Lp / Opens) - exactly the LSW1 flag logic (0x5506b0).
- Factory_F 258: "Fac_LaserGateLoop" each frame at (31.32, 1.65, -3.5); once 6 of maze_a1..e1 are hidden it moves
  for good to (31.32, 15, -3.5).
- Kamino_A 243: blowup brush4 anim passing 25,65,85,105,125,145,165,185,205,225 throws a stud of value 100 x5,
  200 x3, 500 x2 from (brush x, 0.1, brush z), vel (2r-1, 2r+3, 2r-1), r = rand16/65536, via 0x1d2b10(5, 1, 2e6, v,
  0x1d28f8(), 0, pos, vel, -1, 0, 1, 0).

### Formerly not ported
Rain splashes, the Rescue_E nipple rule, the NegA cut-5 snap and the Kamino_D trigger are now ported: see "Second pass".
- func_map errors found: 0x114ee8->0x1b4f60 (real 0x15c50), 0x10a138->0x2157a8, 0x2d37f8->0x1e96d0, 0x2b1050->0x174a94
  (real blowup trigger 0x1a3538).

## Diffs for existing files

### lsw1_area_ep1.c
```
 #include "lsw1_area.h"
+#include "lsw1_setpiece.h"
 ...
-void lsw1_a199_start(u8 *area)
-{ ... l1_find_specials(area, na_h, n, 12);
-}
+    l1_find_specials(area, na_h, n, 12);
+    l1s_199_start(area);
+}
-void lsw1_a199_frame(u8 *area) { (void)area; l1_reveal_when_done(na_h, 6, 0); l1_reveal_when_done(na_h + 6, 6, 1); }
+void lsw1_a199_frame(u8 *area) { l1_reveal_when_done(na_h, 6, 0); l1_reveal_when_done(na_h + 6, 6, 1); l1s_199_frame(area); }
-void lsw1_a205_start(u8 *area) { ...; l1_find_specials(area, ga_t, n, 2); }
-void lsw1_a205_frame(u8 *area) { (void)area; l1_reveal_when_done(ga_t, 1, 0); l1_reveal_when_done(ga_t + 1, 1, 1); }
+void lsw1_a205_start(u8 *area) { ...; l1_find_specials(area, ga_t, n, 2); l1s_205_start(area); }
+void lsw1_a205_frame(u8 *area) { l1_reveal_when_done(ga_t, 1, 0); l1_reveal_when_done(ga_t + 1, 1, 1); l1s_205_frame(area); }
-void lsw1_a234_start(u8 *area) { rb_statue = GAMEL1_special_find(area, "statue", 0); }
-void lsw1_a234_frame(u8 *area) { (void)area; l1_reveal_when_done(&rb_statue, 1, 10); }
+void lsw1_a234_start(u8 *area) { rb_statue = GAMEL1_special_find(area, "statue", 0); l1s_234_start(area); }
+void lsw1_a234_frame(u8 *area) { l1_reveal_when_done(&rb_statue, 1, 10); l1s_234_frame(area); }
```
(Also drop the "Not ported:" sentences in the 199 / 205 / 234 comments.)

### lsw1_area_ep2.c
```
 #include "lsw1_vehicle.h"
+#include "lsw1_setpiece.h"
 void lsw1_a246_init(u8 *area)
     ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
+    l1s_246_init(area);
 }
 void lsw1_a246_frame(u8 *area)
     if (l1_boss_beaten(&ke, 0.0f)) l1_end_area(248);
+    l1s_246_frame(area);
 }
 void lsw1_a259_start(u8 *area)
     l1_latch_reset(&fg_end);
+    l1s_259_start(area);
 }
 void lsw1_a259_frame(u8 *area)
-    (void)area;
     for (i = 0; i < 4; i++) ...
     if (l1_latch_step(...)) l1_end_cut("ep2_droidfactory_outro");
+    l1s_259_frame(area);
 }
```

### lsw1_area_ep3.c
```
 #include "lsw1_area.h"
+#include "lsw1_setpiece.h"
 void lsw1_a285_start(u8 *area)
     l1_latch_reset(&k_end);
+    l1s_285_start(area);
 }
 void lsw1_a285_frame(u8 *area)
     if (l1_latch_step(&k_end, L1_SPECIAL_DONE(k_pod), 2.0f)) l1_end_cut("ep3_kashyyyk_outro");
+    l1s_285_frame(area);
 }
-void lsw1_a272_init(u8 *area) { (void)area; l1_boss_start_var(&cc, L1_DOOKU, "DookuFight"); }
+void lsw1_a272_init(u8 *area) { l1_boss_start_var(&cc, L1_DOOKU, "DookuFight"); l1s_272_init(area); }
-void lsw1_a280_frame(u8 *area) { (void)area; if (l1_boss_beaten(&ga, 0.0f)) l1_end_cut("ep3_generalgrievous_outro"); }
+void lsw1_a280_frame(u8 *area) { l1s_280_frame(area); if (l1_boss_beaten(&ga, 0.0f)) l1_end_cut("ep3_generalgrievous_outro"); }
-void lsw1_a282_start(u8 *area) { ka_m = GAMEL1_special_find(area, "mach_form_a1", 0); }
-void lsw1_a282_frame(u8 *area) { (void)area; l1_reveal_when_done(&ka_m, 1, 0); }
+void lsw1_a282_start(u8 *area) { ka_m = GAMEL1_special_find(area, "mach_form_a1", 0); l1s_282_start(area); }
+void lsw1_a282_frame(u8 *area) { l1_reveal_when_done(&ka_m, 1, 0); l1s_282_frame(area); }
-void lsw1_a283_start(u8 *area) { ...; GAMEL1_special_obj(*(u8 **)(area + 0x144), kb_carrot, "carrot_poop", 1); }
+void lsw1_a283_start(u8 *area) { ...; GAMEL1_special_obj(*(u8 **)(area + 0x144), kb_carrot, "carrot_poop", 1); l1s_283_start(area); }
 void lsw1_a283_frame(u8 *area)
 {
     u8 *an;
-    (void)area;
+    l1s_283_frame(area);
     if (GAMEL1_revealed[0] || ...) return;
```
(Drop the matching "Not ported" comment sentences.)

### lsw1_cmds_thunks.S / lsw1_cmds.c (Kashyyyk_D AI action BoulderSection)
```
 lsw1_cmds_thunks.S:  + ACT  kb2_boulder_section, kb2_boulder_section_c
 lsw1_cmds.c:         + extern char kb2_boulder_section[];
                      in l1cmd_acts_pre: + A("BoulderSection", kb2_boulder_section);
```

### Build
Add `lsw1_setpiece.c`, `game_syms_setpiece.txt`, `hooks_setpiece.txt` to the LSW1 build lists (wherever the other
`*_puzzles` / `*_vehicle` files are listed).

## UNVERIFIED + memory-only tests (main part)
Run each in story mode unless stated; teleport the player as needed; read memory only, no buttons.

| # | item | test | pass |
|---|---|---|---|
| U1 | anim speed at +0x40 (Cruiser_D) | enter Cruiser_D (273): read lift anim +0x40 and +0x4c twice 1 s apart | +0x40 == 0.1 and +0x4c increasing; after writing r2_lift gizmo +0x24 = 2: +0x40 == -0.1 and +0x4c decreasing |
| U2 | Cruiser_D restart | teleport P1 onto the lift (z > lift z) while LiftChase == 1 | P1 +0x29b set, then *0x25c2f4 == 1 and *0x25cfac == 1 the same/next frame, area reloads (cur area struct re-inits, lift +0x4c back to 1.0) |
| U3 | Cruiser_E visited via blocks | after visiting 274 and returning to 273 | block for 274 (+0 & 1) set; lift +0x50 & 1 == 0 and +0x4c == anim end (not reversed) |
| U4 | Palpatine id 68 | Cruiser_C (272) story | Palpatine char +0x6c..+0x74 equals locator Palpatine pos every frame while FreePalpatine < 2; if 0x1351f8(68,...) returns 0 the id is wrong (check chars_lsw1.json) |
| U5 | Factory_G Obi pin/sway | Factory_G (259) | AI_ObiWan +0x6c == 0x42e1851f, +0x70 == 0x3f400000, +0x74 == 0xc1280000; +0x28a oscillates between ~-0x5555 and ~-0x2aab with 2 s period |
| U6 | cut finished = "played" (Grievous_A / Cruiser_A) | story: after ep3_cruiser_intro ends in 270 | starfighter1/2 instance +0x40 -> +0x44 & 1 set; reenter 270: still set at start |
| U7 | Yoda id 5 / 320 and +0xd69 | Kashyyyk_A (282) after order66 cut ends | Yoda player +0xf22 in {5, 320}, +0xd69 == 0 |
| U8 | mine cylinders | Kashyyyk_B (283) | 6 entries of 0x244048 (stride 0x58) with +0x48 != 0 and position = mine positions; hide a mine (write show off) -> its entry zeroed |
| U9 | team bit 4 neutral (Gungan_A) | Gungan_A (205) for 10 s | char count *0x25de9c rises by ~2/s until wildlife count reaches 4, then droids/STAPs; new chars' +0x3e4 = target_N locator |
| U10 | rumble arg mapping 0xfb8cc | Gungan_A: write branch1 anim +0x4c = 322 | camera shake value nonzero (0x36ed00 shake field), no crash |
| U11 | blowup link layout (+0x56/+0x5c/+0x68) | Retake_B / Retake_F init | for a window blowup with +0x20 bit 8 set, linked special visible bit matches the rule; no crash with count 0 |
| U12 | stud spawn 12 args | Kamino_A (243): write brush4 anim +0x4c = 30 | one new pickup in the pickup list with value 100 near (brush x, 0.1, brush z) |
| U13 | sfx positions (inst+0x40)+0x30 | any sound item | no crash; sound bank shows the named sfx playing (sfx channel list) |

Sounds can only be checked by the playing-sfx list in memory (or by ear by the owner); the code paths are exact LSW1
logic.

## Open questions
- Cruiser_D: LSW1 restarts from inside 0x25abb8; the port detects the death one frame later for non-crush deaths.
  If the PSP death animation/respawn starts in that frame, a short respawn flash may show before the reload.
- Palpatine's LSW2 id (68) taken from the converted character table; confirm.
- Whether the PSP restart sequence also needs the "level-0x1f" fade (0x1341b4 path sets nothing else that we found).

No GP-relative relocations in the object (no $gp use); .rel.rodata holds only the static name-pointer tables.

---

## Kamino_E (area 246, LSW1 57): Slave I set piece, turret reset, R4-door turrets

Files: kamino_e_frag.c (port), kamino_e_syms.txt (symbols), this file. Fragment compiles clean (zig cc, -Wall -Wextra,
brief flags) when included after lsw1_area.h. Undefined refs: the GAMEL1K_* symbols, already existing GAMEL1_* and
GAME_dt, bh_call, memset (tools/rt/rt.c).

Sources checked: dump_lsw1 0x245f90, 0x246e60, 0x246330, 0x246290, 0x246210, 0x23be48 (BlastHit), 0x23cda0,
0x2d2248 (LSW1 turret update), 0x2d2a68, 0x2d3060, 0x293998, 0x293e18. The 0x246330 assembly was also read directly
from the ELF because Ghidra dropped float arguments (see "state 2/3 rate" below). PSP side: 0x1db210, 0x1dc724,
0x1d9998, 0x1da65c, 0x1d6124, 0x1d564c, 0x1d5ed8, 0x1d5ac0, 0x1d5b3c, 0x19a3c0 (turret parser), 0xf5090 (frame order),
0x188118, 0x18b1f4, the 0x1b5c34 / 0x1b5c80 condition evals, and 0xe250 / 0xe474 / 0xe584 / 0xafd8.

### What LSW1 does

#### Init (0x245f90, the parts not yet ported)
- `slave1` special object handle (0x550cbc). DAT_00550d16 = 0x19e130(0x1150e8(handle)) is Slave I's collision index.
  It stays 0 if Slave I is not found.
- `turret1..4` from the area turret list (area+0x518) -> 0x550cc8[4]. Doors `R4_door_20..23` (FindGizmo) -> 0x550cdc[4].
  In the level .txt, each R4_door_2N is a `type=door` gizmo with `lock=interface`, `locked` and `obj="turretN+1"`, so
  opening the door raises the turret.
- Script vars: JangoFight, Slave1CanFire and ResetTurrets are created and set to 0. ShowHearts and MiniCutStarted are
  looked up. All of 0x550ca0..0x550d17 is zeroed (state 0).
- `landing_pad` trigger -> 0x550cb8. Nothing reads it, so there is nothing to port.

#### Every frame (0x246330, called from 0x246e60)
1. If ResetTurrets == 1: reset the turrets (0x246290), then set ResetTurrets to 0.
2. Hover point H = (0,0,6.5), rotated about X by d04 (0x10a0c8), then about Y by d08 (0x10a138), plus
   (56.5,-2.89,8.0). Then `bob += dt`:
   - H.y += 0.2*(sin16((int)((bob*360/3)*182.04445))+1)*0.5
   - H.z += 0.2*(sin16((int)((bob*360/4)*182.04445))+1)*0.5
3. If MiniCutStarted > 0, show Slave I (0x114e50(h,1)).
4. If state != 0, PlaySfx("Kam_Slave1EngLp", &pos). The state is read before the switch.
5. States (byte 0x550d15; timer t = 0x550d0c; pitch = 0x550cf8 applied as an X rotation; yaw = 0x550cfc as a Y
   rotation):
   - **0**: if JangoFight > 0, go to state 1, set t = 0 and play gizmo `slave1_debris` (0x2948b0(g,0)). Every frame
     in this state: pos = (56.5,-2.8,8.0), pitch = 0xffffc000 (nose up), yaw = 0, d04 = -3640 (-20 deg),
     d08 = 0x4000.
   - **1**: t += dt. While t < 4: f = (sin16((int)(((t/4)*180-90)*182.04445))+1)*0.5. Otherwise f = 1, go to
     state 2, t = 0. pos.y = H.y*f + (-2.8)*(1-f). x and z do not change. y is not touched again until state 5.
   - **2**: t += dt. While t < 4: pitch = approach(t, pitch, 0). Note the rate is the elapsed time t (checked in the
     asm: f12 = t). When t >= 4: pitch = approach(4, pitch, 0), go to state 3, t = 0.
   - **3**: t += dt. While t < 4: yaw = approach(t, yaw, 0xc000). When t >= 4: yaw = approach(4, yaw, 0xc000), go to
     state 4, t = 0. Every frame: pitch = approach(4, pitch, 0).
   - **4**: t += dt, same 4 s sine f as state 1 (then state 5, t = 0). pos.z = H.z*f + 8*(1-f) and
     pos.x = H.x*f + 56.5*(1-f). pitch = approach(4, pitch, 0xb60) (+16 deg); yaw = approach(4, yaw, 0xc000).
   - **5**:
     - Target choice: the turret target (0x550cd8) gives T = turret object pos + (0,0.5,0). Otherwise, if
       Slave1CanFire == 1, use the nearest of the 8 player slots that has (+0x200 qword & 0x100100000000) all set
       and chardef+4 & 0x800000 clear. Distance is measured from char +0x8c to Slave I's matrix +0x30. Then
       T = (c+0x8c x, c+0x218 ground y + 0.1, c+0x94 z).
     - d04 = -3640 always.
     - With a target: d08 = 0x4000 + (int)((30*(clamp(T.z-8, +-2.5)*0.4))*182.04445). V = T + (0,1.1,-0.9) rotated by
       Slave I's 3x3, D = V - pos. yaw_t = (int)(atan(D.x,D.z)*10430.378) and
       pitch_t = (int)(atan(-D.y, sqrt(D.x^2+D.z^2))*10430.378). Then t += dt.
     - If t > 0.15: t = 0 and two shots follow (0x3609a0 = 1). Each shot:
       - copy Slave I's matrix
       - gun = gunofs[sel] transformed by the matrix, where gunofs = (0.2,-1.1,0.9) or (-0.2,-1.1,0.9)
       - on the first shot only: dist = |gun - T|
       - rotate the copy about Y by (int)(atan(-gunofs.x, dist)*10430.378), so the two bolts converge
       - DAT_00360728 = 1 (no fire sound)
       - id = 0x23cda0(f12 16.0, f13 0.75, f14 0, f15 0, a0 owner 0, a1 gun, a2 copy, a3 type 3, t0 flags 0x78)
       - if id != -1, set record 0x548180 + id*0x110 + 0xe6 = 0x34 (impact effect index)
       - sel ^= 1

       After both shots: PlaySfx("Kam_Slave1BlasterFire", last gun pos).
     - Without a target: d08 = 0x4000, yaw_t = 0xc000, pitch_t = 0xb60, and t is not advanced.
     - Every frame: pos += (H - pos)*min(1*dt, 1) (0x28ff38). pitch = approach(1, pitch, pitch_t) and
       yaw = approach(1, yaw, yaw_t).
6. Matrix = identity + pos (0x10bf68), then rotY(yaw) (0x10c7b0), then rotX(pitch) (0x10c628). If the handle is
   valid, 0x2d3038(mtx+0x30) copies the position into DAT_0036c468. LSW1's turret update (0x2d2248) aims every
   active turret at that global instead of the nearest player (data value FLT_MAX means "unset").

approach(rate, cur, tgt) (0x257240): f = min(rate*dt, 1). d = tgt-cur (16 bit), wrapped into -0x8000..0x8000.
Returns (int)(cur + d*f) & 0xffff.

#### End of 0x246e60
- If the target turret's +0x6e has 0xc0 set (destroyed/disabled), clear the target.
- For i in 0..3: if turret and door both exist, turret +0x6e & 0xc0 == 0, turret +0x6e & 1 (inactive) is set, and
  door +0x18 & 0x1000 is set (fully open; LSW1 DoorOpened eval 0x2c6860 tests the same bit), then clear turret bit 1.

#### 0x246290 ResetTurrets
target = 0. For each turret: +0x6e &= 0xff3f, then |= 1; +0x73 hp = 10; 0x293998(0, door) (close); door +0x18 = 0x18
(8 = locked, 0x10 = ?). No null checks.

#### 0x246210 (BlastHit callback; LSW1 BlastHit 0x23be48 calls it when area index == 0x39)
The hit object is not a turret or a blow-up, and the projectile's hit id (+0xe0) equals Slave I's collision index.
In that case, the first turret with both pointers set, +0x6e & 0xc0 == 0, +0x6e & 1 == 0 and no current target
becomes the target. LSW1 only reaches BlastHit for bolts with flags & 1, flags & 8, or an owner bit. Kamino turrets
have `can_hit_platforms`, which sets 0x10 -> bolt flag 8; Slave I's own bolts (0x78) and player bolts also qualify.

Gameplay (jango.scp): stage 2 and 3 set ResetTurrets = 1 and toggle Slave1CanFire. Players open the R4 doors, the
turrets rise and shoot at Slave I. When a bolt hits Slave I, it fires back at a live turret until that turret is
disabled.

### LSW1 -> PSP mapping

| LSW1 | PSP | Evidence | Conf. |
|---|---|---|---|
| area+0x518 turret list (count, +4, stride 0x78, name +8) | *(area+0x7e0) (count, +8, stride 0xdc, name +8) | 0x2d3060 = 0x1d5ac0 (same body, area+0x1b4 -> +0x138 at -0x7c, list +0x518 -> +0x7e0); 0x1d5b3c; 0x1da65c | high |
| 0x2d2f70 turret find | 0x1d5d4c | map 0.94, same loop | high |
| turret +0x18 handle / +0x6c id / +0x6e flags / +0x73 hp / +0x75 type / +0x24 pitch / +0x30 yaw | +0x20 / +0xc8 / +0xcc / +0xd1 / +0xd3 / +0x38 / +0x44 | damage 0x2d2a68 = 0x1d5ed8 (flags &1, hp, disables 0x20 -> 0x40, else hide + 0x80, same shake); parser 0x19a3c0: inactive = 1, can_hit_platforms = 0x10, disables = 0x20 (same bits) | high |
| global turret target 0x36c468 (0x2d3038) | none: PSP turret AI targets the char ptr at turret +0x1c (0x1d6124 uses +0x90 pos and +0x78 vel; 0x1d564c picks it round-robin) | read both | n/a, emulated |
| FindGizmo 0x296028 | 0x187a1c | existing | high |
| gizmo trigger 0x2948b0(g,0) | 0x188408(0,g,1,0) | LSW1 action 0x2cccf0 = PSP PlayObstacle 0x1c3c24 (map 0.94). 0xf9918 (the brief's guess) is a char spawner: wrong | high |
| door close 0x293998(0,d) | 0x1884ac(0,d) | CloseDoor actions 0x2cca68 / 0x1c3b0c | high |
| door +0x18 & 0x1000 (fully open) | gizmo +0x24 == 2 | LSW1 DoorOpened eval 0x2c6860 = flags & 0x1000; PSP DoorOpened eval 0x1b5c80 = +0x24 == 2; +0x24 is refreshed each frame by 0x18b1f4 from the obstacle | high |
| door +0x18 = 0x18 (locked) | 0x1882d0 lock (+0x8b \|= 2) | existing GAMEL1_gizmo_lock; 0x10 meaning unknown | med |
| projectile spawn 0x23cda0 | 0x1db210(owner,pos,mtx,type,team) | same 32-slot round-robin search, ray, impact, BlastHit path; PSP turret 0x1d6124 calls it | high |
| speed / life / radius / flags passed as args | type table 0x256508[type]: +0x10 / +0x14 / +0x1c*+0x20 / +0x4c | 0x1db210 copies them to rec +0xc8 / +0xcc / +0xd0 / +0xec, used in the same formulas as LSW1 rec +0xc4 / +0xc8 / +0xcc / +0xe8 | high |
| rec +0xe6 fx byte, impact via 0x200cf0(area+0x1b8) | rec +0xf8 short, 0x1d96b0 -> 0xe0fec(area+0x13c) | same use | high |
| rec +0xe0 hit id / +0xe3 active | +0xf6 / +0xfa | 0x1d9998 writes +0xf6 from the ray (= LSW1 0x19ce50 path); 0x1d9a8c clears +0xfa | high |
| DAT_00360728 no-sound | 0x25ce1c (gp-0x5a4c) | 0x1db210 tests it before 0x9c96c; turret code sets it after its fire sfx like LSW1 | high |
| flags bits 1/8/0x20/0x40 | same bits | 0x1da2f0 vs 0x23bfa0 (0x40), 0x1d9adc (0x20), 0x1dc724 (& 9) | high |
| type 3 (BDBlast) | type 0 "red" | LSW1 type 3 radius 0.125 = red; colour not checked | **UNVERIFIED** |
| char +0x8c / +0x218 / +0x200 hi word / def+4 0x800000 | +0x90 / +0x22c / +0x20c / def+4 0x80000 | +0x22c: 0xf8610 = 0x2278c8 (ground ray result, 2e6 = none). 0x80000: the PSP turret target filter 0x1d564c uses it; lsw1_jedib.c maps it the same way | high / high / brief / med |
| sine table 0x3ed1c8 | 0xe250(angle & 0xfffe) | LSW1 table index = bits 1..15 of the angle; 0xc924 (= 0x10c7b0) uses 0xe250 / 0xe32c | high |
| 0x10d800 atan | 0xe584 | same code and same 513-entry table (byte-compared) | high |
| sqrt.s | 0xafd8 vlen (vsqrt) | asm | high |

### What the port does differently, and why
- **Turrets aim at Slave I** (KE2_TURRETS_AIM_SLAVE1). Each frame, after Slave I's matrix is written, every turret in
  the area list gets +0x1c = &ke2_tgtbuf, a zeroed 0xa0-byte buffer with Slave I's position at +0x90.
  - Frame order in 0xf5090: turret update 0x1d6124, then 0x13a5c4 -> 0x1b10ec -> 0x1d564c (target pick), then the
    area frame 0x1263f0 (our hook), then projectiles. So the PSP's own pick is always overwritten before the next
    turret update.
  - Like LSW1, the turret only fires when the target is within its fire range (10).
- **Slave I being hit** (0x246210). PSP's BlastHit (0x1da65c) has no area hook, and PSP turret bolts never reach it:
  0x1d6124 does not turn can_hit_platforms into bolt flags, and the "red" type has flags 0. So the port polls the 32
  projectile records instead. A slot that was active last frame with hit id == Slave I's collision index and is now
  inactive has struck Slave I. This covers every bolt type, a slightly wider set than LSW1, where in practice the
  qualifying bolts are turrets, players and Slave I itself.
  - Misses: a bolt that hits within its spawn frame, and a dead slot that is re-spawned before our hook runs.
  - The result is used one frame later than LSW1's callback.
- **Bolt parameters.** For the 0x1db210 call, type 0's +0x10 / +0x14 / +0x4c are temporarily set to 16 / 0.75 /
  0x78 and restored right after. 0x25ce1c = 1. The record +0xf8 = 0x34 afterwards (LSW1 writes the fx byte after the
  call too). Owner 0, team 0.
- **Matrix commit** (KE2_COMMIT_MATRIX). After writing the matrix, the port calls 0x1673c(handle), which is what PSP
  code does after moving a special object. It only acts when the scene has static batching (scene+0x1b8)+0x74 & 0x10000.
- **Null guards**: no matrix writes if 0x16420 returns 0, and no null turret/door derefs in the reset. LSW1 has
  neither guard.

### UNVERIFIED items and memory-only tests
Watch the injected statics (`ke2_*`) through the build map. Script var values are floats at handle+0x28
(0xdd17c(*0x25c06c, name, 0)).
1. **Lookups.** In Kamino_E, `ke2_h[1]` or `ke2_h[2]` != 0, `ke2_coll` != -1 and != 0, and `ke2_tur[0..3]` /
   `ke2_door[0..3]` are all non-zero. *(area+0x7e0) count == 4, and each record +8 holds the name "turretN".
   Turret +0xcc has bits 1|0x10|0x20 set (inactive, can_hit_platforms, disables), +0xd1 == 10, +0xd3 == 0.
2. **Sequence.** Write JangoFight = 1.0. `ke2_st` should be 1 at once, 2 after 4 s, 3 after 8 s, 4 after 12 s and 5
   after 16 s.
   - The slave1_debris gizmo +0x24 should become non-zero.
   - `ke2_pos.y` should go from -2.8 to the hover height. With d04 = -3640 and d08 = 0x4000,
     H = (56.5 + 6.108, -2.89 + 2.223 + bob, 8.0 + bob) = (62.61, -0.67..-0.47, 8.0..8.2), where bob is 0..0.2.
     In state 1 only y moves (about -0.6 at the end); x and z move in state 4. Compare with matrix +0x30..+0x38.
   - In state 5 without a target: matrix +0x30 tends to H and yaw/pitch tend to 0xc000 / 0xb60.
3. **Firing.** In state 5, write Slave1CanFire = 1 with a player on the platform. Every 0.15 s two records in
   0x385610 should become active with +0xfb == 0, +0xc8 == 16.0, +0xcc == 0.75, +0xec == 0x78 and +0xf8 == 0x34.
   Afterwards, 0x256508+0x10 / +0x14 / +0x4c must read 4.0 / 2.0 / 0 again (restored).
   - If no record appears, check 0x256508+0x58 at runtime. It is 0 in BOOT.BIN, and 0x1db210 refuses a type whose
     +0x58 == 0.
4. **Effect index 0x34.** t = *(area+0x13c): *(t+4) must be > 0x34, and *(*(t+8) + 0x34*0x14) != -1. If not, set
   KE2_BOLT_FX to the PSP index of the Kamino blaster impact.
5. **Turret aim / hit.** Clear bit 0 of turret1 +0xcc (simulates its door opening).
   - turret1 +0x1c must equal &ke2_tgtbuf, and its +0x38 / +0x44 angles should swing toward Slave I.
   - Its bolts' +0xf6 should equal `ke2_coll` while in flight.
   - After an impact, `ke2_target` == turret1 record and Slave I's bolts go to the turret. Once its hp (+0xd1) reaches
     0, +0xcc gets 0x40 and `ke2_target` goes back to 0.
   - If +0xf6 never equals ke2_coll, Slave I's mesh is not collidable in the PSP collision set: open question 2.
6. **Door enabling.** Note the turret's +0xcc bit 0 and the door's +0x24. Teleport P1 next to R4_pan24 and let an
   R4 open it; this needs input, so watch during the lead's normal run instead. When door +0x24 == 2, the turret's bit
   0 must clear within one frame.
7. **ResetTurrets.** Write ResetTurrets = 1.0. On the next frame: var == 0, all turrets have +0xcc & 1 set and
   & 0xc0 clear, +0xd1 == 10, door +0x8b & 2 set, door +0x24 leaves 2, and `ke2_target` == 0.
8. **MiniCutStarted.** Write MiniCutStarted = 1.0 and check that the Slave I object's visible bit is set (handle[1]:
   *(h1+0x40)+0x44 bit 0; handle[2]: +0xb8 bit 1).
9. **Sounds.** "Kam_Slave1EngLp" and "Kam_Slave1BlasterFire" must exist in the converted sound table (0x9bf08 lookup).
   This cannot be checked from memory without a call; check the sound list the installer generates.

### Open questions
1. LSW1 door flag 0x10 in the reset value 0x18 (8 = locked). The port only locks and closes. To settle it, read
   LSW1's obstacle parser (0x29a3f0) for which keyword sets 0x10; `lock=interface` is suspected, and it is already
   in the level data.
2. Is Slave I's collision mesh part of PSP's projectile ray set, and does it follow the moved matrix? LSW1 relies on
   this; test 5 settles it.
3. Bolt colour: LSW1 type 3 vs PSP type 0 "red". Change KE2_BOLT_TYPE if it looks wrong. The lead does not use
   screenshots, so ask the owner.
4. LSW1 player-slot test (+0x204 & 0x1001) mapped to PSP +0x20c & 0x1001 per the brief.

### Shared-file diff (lsw1_area_ep2.c; the lead pastes the fragment into lsw1_setpiece.c)
```
 void lsw1_a246_init(u8 *area)
 {
     ...
     ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
+    l1s_246_init(area);
 }
 void lsw1_a246_frame(u8 *area)
 {
     ...
     if (l1_boss_beaten(&ke, 0.0f)) l1_end_area(248);
+    l1s_246_frame(area);
 }
```
Plus prototypes `void l1s_246_init(u8 *area); void l1s_246_frame(u8 *area);` where the other l1s_ ones are declared,
and append kamino_e_syms.txt to the build's game_syms list. In the comment block above Kamino_E, replace the "Not
ported:" line with "Slave I set piece + turrets: lsw1_setpiece.c (l1s_246_*)".

---

## Kashyyyk_D (area 285, LSW1 index 103): rolling boulders. Port notes

Files: `kash_d_frag.c` (paste into lsw1_setpiece.c), `kash_d_syms.txt` (GAMEL1B_ syms). The compile check is clean
with -Wall -Wextra (zig command from the brief). Undefined refs are the syms, GAME_dt/GAME_freeplay/GAME_cur_area,
bh_call, and memset (BH_ARGS0 zero-init, from tools/rt/rt.c).

### 1. What LSW1 does (exact)

**Start 0x24bf28** (the ball part; pod_a1 is already ported in lsw1_a285_start):
- Finds the special "bit1" (handle 0x54a8d8).
- For i = 0..2: clears slot[i] (0x54a6f0) and finds "ball%i" (i+1, handle 0x54a860+i*0xc). If handle[1] != 0, it
  shows the special (0x114e50(h,1): 1 = visible) and stores its anim (0x1153b8) in 0x550628[i].
- Sets timer 0x556e58 = 0 and next 0x360e5c = 0.
- Gizmo "ball_stop" (0x296028) -> 0x54a718.
- Specials pod_cut1..4 -> 0x54a914/920/92c/938.

**Area start switch 0x23ac70, case 0x67.** It runs once per area (re)start from 0x2247d0, after the record +0x1c
callback. It hides pod_cut1..4 (0x114e50(h,0)) when handle[1] != 0.

**Frame 0x24c770** (after the ending part, which is already ported):
- If timer <= 0, and (no gizmo, or gizmo +0x18 & 0x80 is clear), and slot[next] == 0:
  - launch(next)
  - next = (next+1) % 3
  - timer = 8.0
- If timer > 0: timer -= dt (0x345ca8).
- The timer stays at <= 0 while the gate is open or the slot is busy, so the test retries every frame.
- LSW1 +0x18 & 0x80 is what the script condition **DoorOpen** reads (0x2c68f8). It is set when the door starts
  opening (0x2935a8) and cleared on close (0x293998). DoorOpened is &0x1000 and DoorLocked is &8.

**Launch 0x24c530(i).** Only if handle[1] != 0 and anim[i] != 0:
- 0x240750 sets anim time +0x4c = 1.0 and clears +0x50 bit 1 (stop). 0x2406f8 then sets +0x50 |= 1 (play).
- It copies the 0x9c-byte template 0x3459c0, overrides fields, and calls 0x214280. A non-null result goes to slot[i].
- Overrides, as word index = value:
  - [0] = 0x33b9b0 (identity matrix, see 0x10bed8)
  - [2] = 0x35fc30 (zero vector, the velocity)
  - [3] = 0 (owner)
  - [5] = [6] = 0.3 (DAT_00360e60)
  - [7] = 0 (template -5.0)
  - [9] = model = scene+0x14 [ *(inst+0x40)+0x40 ]
  - [0xb] = 0x80861a (type flags 0x2|0x8|0x10|0x200|0x400|0x8000|0x800000)
  - [0xd] = 0x24c118 (per frame)
  - [0x10] = 0x23f2b0 (hit)
  - [0x11] = 0x24c348 (destroy)
  - [0x21] = dt

**LSW1 template 0x3459c0**, 39 words. Index (byte offset) = value, then the slot field 0x214280 writes it to (slot
stride 0x1dc, base 0x52aff8):

| idx (byte) | value | slot field |
|---|---|---|
| 0 (0x00) | matrix ptr | +0..+0x3f (also prev +0x40) |
| 1 (0x04) | 0 | alt matrix source |
| 2 (0x08) | vel ptr | +0x80 |
| 3 (0x0c) | 0 | +0xd4 owner |
| 4 (0x10) | 0 | +0xd8 |
| 5 (0x14) | 0.1 | +0xdc radius, +0xe0 = r*[0x21]/c |
| 6 (0x18) | 0.1 | +0xe4 hit radius |
| 7 (0x1c) | -5.0 | +0xe8 gravity |
| 8 (0x20) | 0.75 | +0xec bounce |
| 9 (0x24) | 0 | +0x12c model |
| 10 (0x28) | -1 | +0x122 s16 kind |
| 11 (0x2c) | 0 | +0x104 type flags |
| 0xc..0x15 (0x30..0x54) | 0 | +0x184..+0x1a8 callbacks |
| 0x16 (0x58) | -1 | -1: +0x1b0 = [0x17]; else sound |
| 0x17 (0x5c) | 0 | |
| 0x18..0x1d (0x60..0x74) | -1,-1,60,60,-1,-1 | +0x1b8..+0x1cc (+0x1cc = destroy effect) |
| 0x1e (0x78) | 0 | sound ptr, flag 0x2000 |
| 0x1f (0x7c) | -1 | sound |
| 0x20 (0x80) | 2e6 | +0xf0 floor y (2e6 = off) |
| 0x21 (0x84) | 1/60 | +0xf8 |
| 0x22 (0x88) | -1 | byte +0x1d7 |
| 0x23 (0x8c) | 0 | extra ptr |
| 0x24 (0x90) | 0 | +0x100 lifetime |
| 0x25, 0x26 (0x94, 0x98) | 0 | s16 spin |

The slot cursor DAT_00345a5c follows the template.

**Per frame 0x24c118(slot).** It is the [0xd] callback; when the callback is set, the engine does not integrate
the slot itself.
- i = index of the slot among slot[0..2]. If the slot is not one of them, kill it (0x216750(slot,0)) and return.
- prev[i] (0x556e60+i*0xc) = slot pos +0x30.
- Copy the 0x40-byte matrix of ball special i (0x114f58) into slot +0.
- If age +0xfc < 1.0: vel +0x80 = 0. Otherwise vel = (pos - prev) * (1/dt).
- If anim[i] time > 1.0 and not playing: kill(slot,0).
- If the slot is still active (+0x128 & 1): PlaySfx("Kas_BoulderLoop", pos) every frame.

**Hit 0x23f2b0** (the generic projectile-vs-character test). For each active, existing (+0x200 & 0x100100000000),
alive character:
- Type 0x8000 means the owner is not skipped.
- Box test with hit radius 0.3, then the sphere test 0x257180.
- On a hit:
  - kill(slot,1).
  - Damage (type 8): only for players (+0x200 bit 39) or when type 0x800000 is clear, so for this ball only players
    take damage.
  - If the player is blocking (sub +0x7db 13/28), the projectile is deflected (0x23eec8).
  - Otherwise: rumble 0.2 (0x235920), hurt 0x2b66b8, and 1 hit of damage (0x25bcc0(0.5, owner 0, chr, +0x1d4 = 1)).
  - Then every non-dead character without +0x200 bit 33 is knocked back along the normalised slot velocity
    (vel += dir * typedata+0x18, or +0x10*0.25 when sub+0x7e1 == 2).

**Destroy 0x24c348(slot, reason):**
- If bit1 handle[1] != 0, spawn debris: 0x2b0b70(&blk, slot+0x30, ball handle i). Block values:
  - +4 particle 0x38
  - +6 = -1
  - +0xa count 15
  - +0xb flags 0
  - +0xc sfx id "Kas_BoulderExplo" (0x1d8e90)
  - +0x10 speed 2.0
  - +0x18 gravity -5.0
  - +0x1c spread 0.7
  - 15 entries at +0x24 + k*0x10: bit1 handle (12 bytes) plus flag byte 0
- Stop the anim (0x240750 on ball i).
- Clear players 0x35f4d0[8] whose *(c+0xec8)+0x644 == slot.
- slot[i] = 0.

**Debris 0x2b0b70** (called only from here):
- particle(*(area+0x1b8), 0x38, pos)
- sfx id at pos (0x1dba80)
- Bounds (0x115160) and matrix (0x114f58) of the *ball* special. d = max-min. f14 = 0.7, f15 = 0.15.
- Per piece:
  - m = RotX(rand)·RotY(rand)·RotZ(rand) (0x10c028/0x10c6d8/0x10c860, rand = 0x240448, u16 angles).
  - local = min + d*0.15 + d*(rand/65535)*0.7 per axis.
  - m.trans = rot3x3(local, ballM) + pos.
  - vel = 0x23ecc0(2.0, &vel, (0,1,0)).
  - Template: [0]=m, [2]=vel, [5]=[6]=0.075, [7]=-5.0, [9]=bit1 model, [0xb]=0x90, [0xf]=0x2d15f0 (bounce sfx
    "LegoSingle"), [0x13]=0x2d1540 (at rest: lifetime +0x100 = 2.5 s), [0x15]=0x2d1570 (blink before expiry),
    [0x21]=dt.

**AI action BoulderSection 0x24ca38.** Found in the action table at 0x36c268 ("BoulderSection" -> 0x24ca38). It is
not hooked through the area record: +0x28 = 0x360e68 is a different table (0xff51..0xff54 words).
- Used by kashyyyk_d ai/freeplay.scp and party.scp: `BoulderSection "boulder_range=1" "attack_time=1" "1"` while
  DoorOpened "ball_stop" == 0 and in trigger "Boulders".
- Args (cr = creature, c = **(cr+0x44)): returns 1 if c is null.
- On first call: range cr+0xa8 = 1, attack cr+0xac = 1. Then for each arg:
  - "boulder_range=" sets range.
  - "attack_time=" sets attack (parsed, never used).
  - Any other arg sets follow dist cr+0x124 (shared with FollowPlayer).
- Free play only: if the char is in none of the categories Jedi, JediBaddie or Blaster (0x2535a8 idx 0/1/2):
  - "no attack".
  - inst+0x40 -= dt. When < 0: reset to 0.5 and buttons |= 5 (CycleCharacter, same as 0x2c44d8).
- Always: c+0xf00 |= 8 (KeepWeaponOut, 0x2cd170).
- Nearest live ball with dist² < range² (0x10a6d8 = squared distance) from c+0x8c.
  - None: follow the leader exactly like FollowPlayer: 0x213088(X+0x8c, dist, cr, X+0x114, X+0xfc, 1), with
    X = *(*(aictx+0x1380)+4).
  - Found: target cr+0x18c = ball+0x30. Unless "no attack", buttons |= 0x80 (action/attack).
- Returns 0.

### 2. LSW1 -> PSP mapping (evidence, confidence)

- **Projectile create 0x214280 -> 0xb5610** (graph 0.87, confirmed field by field). The PSP default template is
  0x242f88, 50 words (0xc8). Proof: LSW1 0x2c3638 and PSP 0x1bfe90 (graph 0.93, the same function) copy 0x3459c0
  and 0x242f88 and override the same fields. Values side by side, with one-word inserts:

  | LSW1 [k] | PSP P[] | note |
  |---|---|---|
  | 0..9 | 0..9 | same values |
  | — | 10 | new, 0: second model/user |
  | 10..22 | 11..23 | |
  | 23 | 24 | |
  | 24..29 | 25..30 | |
  | — | 31 | new, -1 |
  | 30..35 | 32..37 | |
  | — | 38..40 | new: scale 1.0, 1.0, 1.0 |
  | 36 (+0x100 lifetime) | 41 | -> [0x40], [0x41] |
  | 37, 38 (s16 spin) | 42..47 | words |
  | — | 48 | new: draw scale 1.0 |
  | — | 49 | new: byte +0x20a damage type |

- PSP slot (stride 0x220) compared with the LSW1 slot:

  | field | PSP | LSW1 |
  |---|---|---|
  | matrix | +0 | same |
  | pos | +0x30 | same |
  | velocity | +0x80 | same |
  | owner | +0xd4 | same |
  | radius | +0xdc | same |
  | hit radius | +0xe4 | same |
  | age | +0xfc | same (both 0x11161c / 0x23f2b0 test +0xfc) |
  | type flags | +0x108 | +0x104 |
  | state flags | +0x144 | +0x128, bit0 active |
  | kind | +0x13e | +0x122 |
  | per-frame cb | +0x1b4 ([0x6d] = P[0xe]) | +0x188 |
  | hit cb | +0x1c0 ([0x70] = P[0x11]) | +0x194 |
  | destroy cb | +0x1c4 ([0x71] = P[0x12]) | +0x198 |
  | reuse cb | +0x1d0 (P[0x15]) | +0x1a4 |
  | model handle copy | +0x148, ptr +0x154 | model +0x12c |

  Type-flag bits keep their meaning: PSP 0x11161c tests the same 2/4/8/0x40/0x4000/0x8000/0x10000/0x800000.
- Per-frame cb ABI (asm 0xb7138): f12 dt, a0 slot. The C callback takes (u8 *slot). Destroy cb (0xb4898): a0 slot,
  a1 reason.
- **Model field.** LSW1 [9] is a model pointer; PSP P[9] is a pointer to a 12-byte special handle, copied to +0x148
  and drawn by 0x15d0c(handle, matrix). For instance handles, 0x15d0c computes the model exactly like LSW1
  (scene+0x14[*(inst+0x40)+0x40]). **But 0xb5610 returns 0 when P[9] != 0 and P[9][2] == 0** (asm 0xb5688). See
  KB2_INST_HANDLE_FIX and test 1.
- **Kill 0x216750 -> 0xb4898** (0.96, decompiles match; PSP returns early if the slot is inactive).
- **Hit 0x23f2b0 -> 0x111f0c** = 0x11161c(slot,1), TT's port (same structure, char +0x20c/+0x29b/+0xd7d/+0xbb0/
  +0xf22). The graph's 0x1ab410 is wrong. Damage goes through 0x137694(owner, chr, s16 +0x204 = 1 (set by 0xb5610),
  byte +0x20a = 0). Knockback uses typedata+0x10 (PSP). 0x1bfe90 passes 0x111f0c in the field where LSW1 0x2c3638
  passes 0x23f2b0.
- **Debris 0x2b0b70: no direct PSP twin.** The graph's 0x77360 is wrong (it is an anim/particle updater). It is
  ported in C on the PSP projectile system, with TT's twins from blowup debris 0x1a2edc:
  - callbacks: 0x2d15f0 -> 0x1cff18, 0x2d1540 -> 0x1cfea4, 0x2d1570 -> 0x1cfaf0 (asm compared)
  - 0x23ecc0 -> 0x1110b8 (f12 speed)
  - bounds 0x115160 -> 0x16270
  - particle 0x200cf0 -> 0xe0fec(*(area+0x13c))
  - sfx 0x1dba80 -> 0x9c96c
  - rand 0x240448 -> 0x10fdd8 (same LCG)
  - Rotations: LSW1's own RotX/Y/Z code with PSP sin 0xe250 (cos = sin(a+0x4000)). LSW1 used a 0x8000-entry table
    (a>>1), PSP computes exact values; the difference is cosmetic.
- **Players.** sub+0x644 -> char +0xbd8 (LSW1 0x23f8d8 = PSP 0x111f98, 0.95, identical loop). sub+0x61c (pad) ->
  char +0xbb0.
- **BoulderSection** (each source found by comparing decompiles):

  | LSW1 | PSP | source |
  |---|---|---|
  | char = **(cr+0x44) | **(cr+0xac) | PSP PressActionButton |
  | target cr+0x18c | cr+0x1c4 | EngageObject 0x2c0c68 / 0x1bd778 |
  | +0xf00 bits 0x10 / 0x200 / 0x40000 / 0x80000 / 0x100000 | +0xdcc 0x8 / 0x80 / 0x1000 / 0x2000 / 0x4000 | same pair |
  | KeepWeaponOut +0xf00 bit 8 | +0xdcc bit 4 | KeepWeaponOut 0x1c4500 |
  | buttons 0x80/0x40/0x20/0x10 | same bits | Press* actions |
  | CycleCharacter buttons 5 | 0x1100 | CycleCharacter 0x1c2324 |
  | category 0x2535a8 | 0x1174f8 | PSP indices Jedi 0, JediBaddie 1, Blaster 7 (table 0x24be48; LSW1 table 0x360748/0x360768) |
  | char pos +0x8c | +0x90 | |
  | free play DAT_00360788 | GAME_freeplay | |
  | follow | 0xce16c(f12 dist, *(cr+0xac), P1 char *0x25c0fc, flags 0) | exactly what PSP FollowPlayer 0x1c7140 calls (asm 0x1c73d0) |

  - inst+0x40 timer and cr+0xa8/+0xac: kept in a per-creature static table (the existing ACT thunk does not pass
    inst).
  - Follow dist: own copy, initialised from the PSP FollowPlayer dist cr+0x164.
- **Gizmo flag.** LSW1 +0x18 & 0x80 maps to PSP +0x24 in {1 opening, 2 open} (0x1e8b84: 0 start, 1 fwd,
  2 end, 3 reverse). lsw1_cmds.c GZ_OPEN uses != 0, which also counts closing (3); the closer match is used here.
  UNVERIFIED.

### 3. Shared-file changes (for the lead)

- `lsw1_area_ep3.c`:
  - `lsw1_a285_start` ends with `l1s_285_start(area);`
  - `lsw1_a285_frame` ends with `l1s_285_frame(area);`
  - Add the prototypes `void l1s_285_start(u8 *); void l1s_285_frame(u8 *);` (or put them in lsw1_area.h).
- `lsw1_cmds_thunks.S`: add `ACT  kb2_boulder_section, kb2_boulder_section_c`.
- `lsw1_cmds.c`:
  - `extern char kb2_boulder_section[];`
  - In l1cmd_acts_pre: `A("BoulderSection", kb2_boulder_section);`
  - N_NEW still has room.
- Add kash_d_syms.txt to the build's syms list.

### 4. UNVERIFIED items + memory-only tests

Find the statics in the build map: kb2_ball, kb2_bit1, kb2_slot, kb2_anim, kb2_timer, kb2_next, kb2_gz, kb2_cut,
kb2_bss.

1. **Handle path.** In Kashyyyk_D, after start, read kb2_ball[i][0..2] and kb2_bit1.
   - If [2] != 0 (object path), the fix is inactive and all is native.
   - If [2] == 0 and [1] != 0, KB2_INST_HANDLE_FIX feeds {scene, inst, inst}. Confirm a ball slot appears: kb2_slot[i]
     != 0 within 8 s, and slot +0x144 & 1.
   - If a slot never appears, set the define to 0 and report.
2. **Launch.** Watch kb2_timer fall from 8.0 at about 1.0/s.
   - At <= 0: kb2_slot[kb2_next] is set, kb2_next advances, and the anim (kb2_anim[i]) +0x50 & 1 = 1 with +0x4c
     rising from 1.0.
   - Every frame the slot +0x30 should equal the special matrix +0x30 (0x16420).
3. **Gate.** Write ball_stop (kb2_gz) +0x24 = 2. Expect no further launches while it holds (timer <= 0, slot free).
   Restore it to 0 and expect the next launch at once.
4. **Anim end.** When anim +0x4c > 1 and +0x50 & 1 == 0 (end of the roll), the slot clears (kb2_slot[i] = 0) and
   15 debris slots appear in the projectile array (*0x25dd54, stride 0x220, +0x144 & 1, +0x1b4 == 0,
   +0x1c0 == 0x1cff18).
5. **Hit.** Teleport P1 (+0x6c/+0x90) onto a rolling ball's slot +0x30.
   - Expect P1 +0xf35 to drop by 1, the slot to be destroyed (debris), and P1 knocked back.
   - An AI character must take no damage (type 0x800000).
6. **Sounds/particle.** "Kas_BoulderLoop" and "Kas_BoulderExplo" must resolve: read the 0x9bf08 result via the
   per-frame path; it is -1 if missing in the converted sound tables. Particle index 0x38 must exist in the
   converted .ptl table (*(area+0x13c) +4 count > 0x38, entry +8[0x38*0x14] != -1).
7. **pod_cut hidden.** After start, kb2_cut[k] handle visibility must be 0 (inst +0x40 -> +0x44 bit0, or obj
   +0xb8 bit1).
   - Open question: does the PSP area-start hook (0x12f958) also run when the player dies and the area restarts?
     LSW1 runs 0x23ac70 on every (re)start from 0x2247d0. If the hook does not run on restart, the cuts and slots are
     not reset.
8. **BoulderSection.** In free play, put the party AI in the "Boulders" trigger with ball_stop closed.
   - Its creature gets a kb2_bss entry.
   - With a ball within 1.0: creature +0x1c4 == slot+0x30, pad (*(char+0xbb0))+8 bit 0x80 pulses, char +0xdcc
     bit 4 set.
   - With a non-blaster/non-Jedi char: +8 |= 0x1100 every 0.5 s and no 0x80.
   - Without a ball it follows P1.
9. **0xce16c leader.** LSW1 used *(*(aictx+0x1380)+4); PSP FollowPlayer always passes P1 (*0x25c0fc). Assumed to
   be the same leader.

### 5. Open questions / deviations kept minimal

- LSW1 tested handle[1] (instance) only. The port tests instance || object (LSW1 0x114db0), because PSP-format
  scenes may resolve specials to objects.
- The balls are drawn twice, as in LSW1: the visible animated special plus the projectile model at the slot matrix,
  which type 0x800 orients along the velocity after the callback.
- 1/dt is not guarded, as in LSW1. The PSP calls the callback only when dt > 0.
- The BoulderSection "attack_time" value is parsed but unused, as in LSW1.

---

# Second pass (rain, Rescue_E nipples, NegA cut-5 snap, scene-anim triggers)

Files: same four (`work/lsw1_levels/pending/setpiece/`): lsw1_setpiece.c, lsw1_setpiece.h, game_syms_setpiece.txt,
hooks_setpiece.txt - copied from src first, then extended. Notes from the rain sub-port: `rain_notes.md` (same folder).
Compile check (brief flags + -fno-jump-tables): 0 errors, 0 warnings, no GP-relative relocations.

## Rain splashes (LSW1 0x2448c0) - `l1s_rain()`
Decode and evidence in pending/setpiece/rain_notes.md. Per call: one random point in a 6x6x6 cube centred on 0, rotated
by the camera yaw, moved to the players' average position (during a cutscene: camera x/z + camera row 2 * 1.0, y not
offset); ground probe +-5 (PSP 0x13206c); kept only if the floor surface type is 0x18/0x19 and nothing is overhead;
one ripple of the level's FORCEFIELD ripple type (PSP 0x1d7790, table area+0x1134, index 0x25e24c[1]) at ground + 0.01,
oriented to the floor normal (0x18feec). Called: Kamino_A frame (first statement, as LSW1 0x244b60), Kamino_F frame
(`lsw1_a247_frame`, defined here; LSW1 0x254e30), Kamino_E once per area start (LSW1 record +0x1c 0x247140, which
runs once from 0x2247d0 - not per frame) from the end of `l1s_246_init`.

## Scene-anim triggers (LSW1 u8 0x4aa4b0[] = PSP u8 0x2efe08[])
LSW1 0x1aa030 / 0x1bb198 play scene animations whose trigger index i has 0x4aa4b0[i] != 0; PSP 0x77360 / 0x89440 have
the identical case 1/2/3 code reading 0x2efe08[i]. (The Kamino_D "flag" 0x4aa4ba is index 10 of this array; the
comment in lsw1_puzzles.c calling it "read by the pod-entry code 0x2757a0" is wrong: 0x2757a0 never reads it, so
`l1p_kd_lever01b_done` has no reader.) Area code writes:
- Kamino_C 244 frame end (0x2451b0): [2] = turret01 done (+0x20 & 0x101), [1] = turret02 done (`l1s_244_*`).
- Kamino_D 245 frame end (0x245d28): [10] = switch_lever_01b done (`l1s_245_*`).
- Kamino_E 246 area start (0x247140): [1] = cutscene playing (0x25dec8) or level camera index (cam+1, 0x36ed01) == 30.

## Negotiations_A cut-5 snap (LSW1 0x241808 tail)
LSW1 cut id 5 = ep1_failedneg_intro3 (cut table 0x36a0d0 + id*0x40; name pointer 0x3cf5a8 stored at 0x36a210;
cross-check: id 0x45 = ep3_cruiser_intro at 0x36b210). If it ran this level (0x54a4a5), area start snaps the in-area
instance to its end: LSW1 0x173450 = PSP 0x46224 (same body). Port: `l1s_199_cut_start` (bit 8 of l1s_cuts_played,
noted when the instance has finished, reset at level start).

## Rescue_E nipples (LSW1 0x293e18, area index 0x14)
Rule: for gizmos left_nipple / middle_nipple / right_nipple the nearest-character distance becomes 1e6 (out of range,
door closes) while the camera blends (LSW1 0x547848 != 0 = PSP 0x25de98) or when another of the three already came in
range earlier in the same pass (list order). PSP proximity update = 0x18b1f4 case 3 (radius gizmo+0x40, open
0x188408, close 0x1884ac after timer +0x54); its four distance calls `jal 0xb274` (0x18bbc8, 0x18bc18, 0x18bebc,
0x18bf5c; one argument is gizmo+0x10, gizmo = s3, s4 = s3+0x10 at 0x18bc58 / 0x18bf20) are redirected to
`l1s_prox_dist`, which calls the original and applies the rule only when area id == 217. The per-pass claim is cleared
by `lsw1_a217_frame` (defined here, with `lsw1_a217_start`). No other hooks file uses these sites.

## Diffs (lsw1_area_ep2.c)
```
-void lsw1_a245_start(u8 *a) { l1p_245_start(a); }  void lsw1_a245_frame(u8 *a) { l1p_245_frame(a); }
+void lsw1_a245_start(u8 *a) { l1p_245_start(a); l1s_245_start(a); }  void lsw1_a245_frame(u8 *a) { l1p_245_frame(a); l1s_245_frame(a); }
-void lsw1_a244_start(u8 *a) { l1p_244_start(a); }  void lsw1_a244_init(u8 *a) { l1p_244_init(a); }
-void lsw1_a244_frame(u8 *a) { l1p_244_frame(a); }
+void lsw1_a244_start(u8 *a) { l1p_244_start(a); l1s_244_start(a); }  void lsw1_a244_init(u8 *a) { l1p_244_init(a); }
+void lsw1_a244_frame(u8 *a) { l1p_244_frame(a); l1s_244_frame(a); }
```
Everything else is inside lsw1_setpiece.c (243 / 246 / 199 call sites already route there).

## UNVERIFIED + memory-only tests (second pass)
| # | item | test | pass |
|---|---|---|---|
| V1 | scene trigger array 0x2efe08 and LSW1 trigger indices kept by the level conversion | Kamino_D: write switch_lever_01b blowup +0x20 \|= 1 | 0x2efe12 == 1 next frame; a scene anim instance with trigger 10 gets +0x50 & 1 |
| V2 | Kamino_C | write turret02 +0x20 \|= 1 | 0x2efe09 == 1; turret01 -> 0x2efe0a == 1 |
| V3 | Kamino_E trigger | enter Kamino_E (246) | 0x2efe09 == 1 iff 0x25dec8 != 0 or 0x36ed01 == 0x1e at area start |
| V4 | cut snap | NegA: after ep1_failedneg_intro3 finished, leave to NegB and return | on re-entry the cut instance (cut_find rec +4) has +0x88 & 0x1000 and +0x90 == end time at area start |
| V5 | Rescue_E hook | teleport P1 within radius (gizmo +0x40) of left_nipple, P2 of right_nipple | only left_nipple +0x24 goes 1/2; right stays 0 (or closes); with 0x25de98 written nonzero both stay closed |
| V6 | rain | see rain_notes.md (surface types 0x18/0x19, ripple pool, camera offsets, 0x25dec8) | ripple count in pool 0x25cbf8 rises in Kamino_A/F on the rainy platform |

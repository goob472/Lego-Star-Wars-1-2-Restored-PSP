# LSW1 podrace port (Boonta Eve Classic: PodRace_B 224 -> PodRace_C 225 -> PodRace_A 226, outro 227, status 229)

Files (new): `work/lsw1_levels/src/lsw1_pod.c`, `lsw1_pod.h`, `lsw1_pod_thunks.S` (section `.text.l1pod`),
`game_syms_pod.txt`, `work/lsw1_levels/tools/gen_pod_fsp.py` (build gen step: `(BOOT, OUT)` -> `OUT/gen/lsw1_pod_fsp.c`,
reads `LSW1-PSP/work/lsw1/levels/episode_i/chapter_04/podrace_{a,b,c}/*.fsp`, warns + exit 0 if missing; lsw1_pod.c has
weak empty fallbacks). Compile-checked (zig mips2): lsw1_pod.o .text 13.6 KB, .bss 3 KB; generated spline data 21.9 KB
(.o). **Memory: ~38 KB blob growth** (scene arenas shrink by about half that each, see notes/E1.md) - lead's call.
Nothing is live until the diffs below are applied (lsw1_pod.c defines no `lsw1_a22x_*` hook).

## 1. What LSW1 does (SLUS_210.83, "podrace.c" 0x2e04f8..0x2e41d8)

### Race block (level+0x192c, 0xb020 bytes) and area callbacks
| | B 224 (LSW1 27) | C 225 (28) | A 226 (29) |
|---|---|---|---|
| +0x10 load (2e3c98 / 2e2d40 / 2e3b08) | memset block; splines `<area>.FSP` (0x2d5248, max 32); 0x2993a8; mines init 0x2e09b8; 57e338=1, ccc4=0, 57e334=0; **lap<2: countdown 3.0** | same + boosts boost01..boost010 (hidden if story and tusken cut not yet seen, else shown, 54a500=2) | same |
| +0x14 init (2e2970 / 2e3d58 / 2e2678) | elapsed=0, pods cleared, e324=-1, cc50=0, segment, 54a500=0, cc40=0, 54a501=0, cut 0x17 instance, special collapsing_mush, lap<3: re-arm cut 0x18 | + snipers init 0x2e04f8 (spline "Sniper%d": point pairs pos/aim, timer 0.125+rand*0.25) | + mines cleared (64x0x1c), 57e2e8=FLT_MAX |
| +0x18 frame | mushroom FSM, 2e2510, 2e1c70, hint 0x27e at 3 s lap 1 | 2e2510, 2e1c70, snipers 2e0678, show boosts when 54a500==1 | 2e2510, 2e1c70, mine spawn 2e1010, mine update 2e0d40 |
| +0x20 | - | - | mine draw 2e3bc0 |
| +0x24 HUD | 2e1fc8 | 2e1fc8 | 2e1fc8 |

Segment DAT_0057da84: B/C/A lap1 = 1/2/3, lap2 = 4/5/6, lap3 = 7/8/9. +0x10 runs once per area entry; the restart after a
failure (0x2402c0) reruns only +0x14 - that is what lets the attempt counters / increased laptime survive (inferred from
the counters' design; the port keeps it with `g_restarting`).

Race block fields: +0xb000 countdown, +0xb004 elapsed, +0xb008 remaining, +0xb00c laptime, +0xb010 maxlaptime,
+0xb014 increment, +0xb018 nattempts_per_increment, +0xb01c attempts; 32 spline records of 0x530 at +0
(points[64][4] (w = roll, 1/65536 turn), +0x400 n, +0x410 length, +0x414 cumulative, +0x524 id); 16 pod slots of 0xa0
at +0xa600 (matrix +0, pos +0x30, vel +0x40, target +0x50, step +0x60, pitch/yaw +0x70/+0x74, speed +0x7c, spline +0x80,
t +0x84, type +0x88, start +0x8c, char +0x90, active +0x94).

### Commands (LSW1 tables 0x36b998 cond / 0x36bde8 act)
- **RaceLap** 0x2c8788: `(float)DAT_0054a5e8`. Lap = 1 at level start (0x2504d8), ++ when the A->B door is taken
  (0x250a88); on lap 3 that door goes to 0x1e (outro1) / free play 0x2412b0.
- **SetLapTime** 0x2e2ee8: only when laptime==0; keys checked per arg in this order: maxlaptime= -> b010,
  laptime= -> b00c, nattempts_per_increment= -> (int) b018, increment= -> b014; maxlap 0 -> = laptime.
  Values (laptime/max): B 39/44, 35/43, 34/42; C 33/43, 33/43, 32/39; A 22/32, 21/31, 19/26; all increment 1, n 2.
- **CreatePod** 0x2e3088: spline_id=, type= (name->slot->id), spline_start= (0), spline_end= (1), time_factor= (1),
  `pacemaker` (exact) -> pace char cc40, `damaged` -> chr+0xf00 bit 53. Needs id<32, type!=0xff, spline n!=0,
  start!=end, free slot. speed = len*(end-start)/(laptime*time_factor) (1.0 if <=0); pos = point at start*len,
  orient toward point at (start+0.001)*len; char = 0x2bce18(type, spline first point, yaw 0, **no script**, ..., 1),
  +0xf00 |= 1<<52 (race code drives it; 0x22b868 skips physics), +0x105a = 5.
- **MushroomCollapse** 0x2e2770 (once per area load): trigger_crash= ccc8 (65), trigger_collapse= cccc (85),
  max_time_available= ccd4 (10), time_available= ccd0 (4.95), time_increment= ccdc (1), nattempts_per_increment=
  57e338 (2); max >= available.
- **FollowSpline** 0x2c14c0 / **FollowSock** 0x2c1bb8 / **RaceOpponent** 0x2c3d68 (distance=, default 10: speed x0.9 if
  more than d/2 ahead of the wanted lead, x1.1 if behind, lateral 0.5/0.5 blend, added unrotated) / **SetPlayType**
  0x2ca488 (ec8+0x7e2: global 0xff, default 0, in 1, pivot 2) / **UseCurrentSpeed** 0x2cbc28 (f00 bit21, multiplier=
  -> ee0, FALSE, snaptospeed) / **Sebulba** 0x2e3558 (args ignored: lead 25 over the nearer player, speed
  ((dP-dS+25)/10+1)*race_scale, step 0.01/frame, clamp [0.5,1.3]; every 1.0 s throws a 'mine' projectile, speed 20,
  gravity -10, damage 0x29b). **These six run only from pod.scp / podstart.scp / sebulba.scp, which no creature in
  the podrace uses**: the .ai2 files have no creature list ("LEGO" + 1, end of file) and CreatePod passes script 0.
  Ported for parsing/fidelity only.

### Rival pods (0x2e1488, every frame unless countdown)
d = target-pos; while not (|d|^2 >= 1 and d.forward >= 0): t += 0.001, target = spline(t) (Catmull-Rom 0x2d4fb8, ends
extended 10 units, w lerp); t>1 -> t=1, coast pos += vel*dt. Else frac = min(elapsed/laptime,1), v = speed;
B lap 1: v *= 1.0050251, s = frac<0.01 ? v*frac*100 : v*1.5 - v*(frac-0.01); otherwise s = v*(1.5-frac);
vel = d/|d|*s, pos += vel*dt. Orientation 0x2e1180: face the step, bank toward target w, bank rate <= 24000/s,
scaled (2-k) for 1<k<=2, none for k>2, k = |d|/5. Matrix -> chr ec8+0x594, pos -> chr+0x68.
A only, type 0x28 (SebulbasPod) and mine model loaded: every 2.0+-1.0 s (+0x1068) throw a mine at P1 + rot(+-3, 0, 3).

### Timer, countdown, fail (0x2e1c70)
Countdown (>0): remaining = laptime, race scale 0, players' ec8+0x704 = 0; decrements only while fade == -0.1;
sfx PodX_EngStartup1 crossing 2.9, PodX_EngStartup2 crossing 1.5, Pod_Race_Go at <=0, else Pod_Race_Light on every
whole-second change. After: elapsed += dt; remaining = laptime-elapsed; < 0: remaining 0, both players lose up to 2000
studs (0x25d0c8), cc50=1, P1 killed (0x25ccc8(P1,3,1,0)), attempts++, every nattempts: laptime += increment (<= max).
Player-pod death in the podrace (0x25abb8, level 3 + vehicle flag): cut 0x1f outoftime if cc50 else 0x1e podexplode
(placed at per-area transforms 0x36a048/58/68), then area restart 0x2402c0(0x547f48).

### Set pieces
- B lap 2 (0x2e2ab0, needs elapsed > 1 and MushroomCollapse): st0 player sock dist > 65 -> cut 0x17 mushroom0;
  st1 cut 0x17 finished -> cut 0x18 mushroom1, timer = time_available; st2 timer -= dt; >= 0 and dist > 85 -> st3;
  timer < 0 -> cut 0x19 mushroom2, attempts (57e334)++, every n: time_available += 1 (<= 10), st4; st3 waits for the
  collapsing_mush special to be off screen -> st4. crashpod.scp (ActivateGadget collapsing_mush) is not run by
  anything either.
- Area entry 0x23ac70: B lap<3: gizmo collapsing_mush flags = (f & ~0x10a0) | 0x2008. C: lap<3 avalanche reset
  (0x2960b0), lap 3 played (0x294b68); lap 1 once per level: cut 0x1a tuskenraiders; lap<2 remembers the avalanche
  gizmo. A: lap 3 once per level: cut 0x1b sebulba.
- C level.scp lap 2 unlocks landslide/slide01-03 (native). Tusken turret blocks in podrace_c.txt are disabled by TT
  in the data itself (`tGLYNurret_start` / `ZturretZ_start`); the "tuskens" are LSW1's sniper code: points from
  spline Sniper%d, each pair (pos, aim); per sniper every 0.25 s if a player is within 90 (xz) of the aim point: within
  2.5 -> 2.0 s of aimed fire (predictive, alternating players), else random shots within 2.5 of the aim point.
- Mines (A, 0x2e1010): spawn check after 1 s, lap<4, no cutscene; while player sock dist < 100 and >= next: mine at
  player + rot((30*2*(0.5-rand)), 0, 100) on the ground (no 'nomine_%d' box, LOS), next += {0,1.5,0.75,1.5}[lap];
  grow to scale 1 over 1 s; culled behind the camera; touch: AI pod killed, player: MINE_POP + POD_MINE_PART,
  hit (0x25bcc0) + speed factor halved (min 0.333).
- Pacemaker glow 0x2e2510 (effect 0xd1, 0.08, colour ff/3f/3f, alpha sin-ramped over 0.5 s, half of each 0.2 s).
- Music (0x26e540): B lap1 dist>182 with time left -> 0x8a; C lap3 dist>195 -> 0x88; B lap2 dist in (50, 70] -> 0x8e
  else 0x8c. Hint 0x27e: B lap 1 after 3 s.

### HUD (0x2e2298 tick + 0x2e1fc8 draw)
Lap banner fade (2*dt) while paused or B area time in [1,6): 3D model level+0x70c entry 0xd1+lap at (0, 0.6125, 1),
scale 0.16. Timer only when remaining < 10: "%i" of remaining+1 at (0, 0.425, 1), scale 0.75 * pulse
(1 + (frac-0.7)*3.333 in the last 0.3 of each second), RGB ff/3f/00, alpha fade*128; tick/tock sfx on each new second.
Countdown digits same place, RGB 00/ff/00.

## 2. Player pod (LSW1 vs our converted pod)
LSW1 drives player pods with play type "in" (sock `playtype=in`, current_speed=40): 0x22b868 dispatches
`ec8+0x7e1 == 1 && level 3` to **0x2722b8**: lateral stick smoothed per player (rate 6, return 3, filter dt*8) x chardef
+0x18, forward = sock current speed x race scale x (1 + ec8+0x720) along the sock, velocity eased with chardef+0x4c,
yaw follows the velocity at rate 2.0, banking from steering, and in B (segment != 1) an auto-steer -0.625 for the first
20 units during the intro. The PSP has the sock system (current_speed at sock+0x6c, speed factor chr+0xd08 averaged by
0x15e8dc = LSW1 0x2905b0) but **no play types**: its sock parser drops `playtype=`, its move update 0x102650 has no
play-type switch, and 0x2722b8 has no PSP twin (map 0x1f9668 is a line draw, wrong). Our pods are template 10
Speeder_Land, so they drive as LSW2 land speeders inside the sock. To be faithful 0x2722b8 (and 0x227750's "in"
velocity reset, 0x25a958's banking exclusion) must be ported and hooked into 0x102650 for player pods; the PSP stick
field and chardef offsets it needs are not yet identified. **Phase 2: done, see section 8.** Boost: speed factor = 2.0 (0x2877e0) on boost;
the C "boost" objects are only shown/hidden by podrace.c.

## 3. PSP mapping (confidence)
High (body/usage match): sfx 0x9c9fc; tick 0x159544; restart 0x1109dc + 0x25dee4; fade 0x25cf80; cutstate 0x25de98;
kill 0x1341b4(+0x29b=mode); show special 0x15f78; sin 0xe250; atan 0xe474; cut play/find 0x19e7bc/0x19e708; special
lookup 0x15808 (area+0x144); gizmo find/close/play 0x187a1c/0x1884ac/0x188408; spawn 0x1b45e8; sock distance 0xe89bc;
nomine box list 0xd8658 (= 0x2133e0 identical); char fields +0x20c&1 in use, &0x80 player, +0x29b dead, +0xd08 speed
factor, +0x640 sock (+0x641 idx, +0x66c dist), +0x6ac/+0x6b3 spline/finished, pos +0x6c(+0x90/+0x9c/+0xa8), yaw +0x28a
(+0x68/+0x6a), pitch +0x288 (negated).
Medium/UNVERIFIED: sock-ahead 0xeabb8 arg order; moveto 0xda018 pos2; text 0xc8350 for LSW1 0x1f2ce0 (no size arg in
LSW1, 1.0 passed); creature +0xac/+0xc0; sock point/yaw +0x648/+0x666 (+0x60 rule); velocity +0x78..0x80.
Phase-1 unknowns, all resolved in section 8: pod "driven externally" flag (LSW1 bit 52), roll field, studs loss 0x25d0c8, hint 0x260b58,
music 0x1da668, glow 0x25d450 (map 0xc7fd0 0.87, global 0x367344), weapon bolt 0x23cda0, projectile 0x214280 (map
0xb5610 0.87), mine draw 0x114d48 (map 0x15d0c 0.79), terrain probe 0x19dd60 (0x13206c 0.82), particle-by-name
0x216af8, LAP banner model table, pause flag 0x35fc2c, player sock copy 0x54765c (P1 +0x66c used).

## 4. What the port does (lsw1_pod.c)
Full: laps + door retarget (moved from lsw1_area_ep1.c), splines (bit-exact data, Catmull-Rom, distance->t),
SetLapTime / MushroomCollapse / CreatePod / RaceLap, pod motion & orientation (yaw/pitch to PSP, roll tracked only),
pacemaker char, countdown + 4 sfx + player hold (+0xd08 = 0), lap timer + fail + attempts/increments, death -> cut ->
restart (restart does not rerun the +0x10 reset), mushroom FSM (state 3 kept, no frustum test), area-entry switch
(lock collapsing_mush, avalanche close/play, tusken/sebulba cuts on the first frame), C boosts (shown when the tusken
cut has finished - LSW1's writer of 54a500=1 was not traced), timer/countdown HUD + tick sfx, race scale.
Generic AI commands: RaceOpponent / FollowSock / Sebulba move with 0xda018; FollowSpline relies on the PSP moving
spline characters itself; SetPlayType / UseCurrentSpeed are recorded only. Off by switch: L1POD_MINES,
L1POD_SNIPERS, L1POD_SEB_FIRE, L1POD_PACE_FX, L1POD_LAP_MODEL - **phase 2 removed all switches; see section 8**.
Not ported: 0x2993a8 (eight -1 words nothing in the podrace reads). AnotherMiscPod2 is in the manifest's `dropped` list -> its CreatePod lines spawn nothing (LSW1
skips type 0xff the same way). B lap 3 line `"type="GasganosPod"` has a stray quote: result depends on the
tokenizer (same in LSW1).

## 5. Diffs for shared files
### lsw1_area_ep1.c - replace the podrace block (the comment + lines `static s32 pr_lap ...` through the end of
`lsw1_a226_frame`) with:
```c
/* ---- Podrace (B 224 -> C 225 -> A 226): LSW1 podrace.c ported in lsw1_pod.c (laps, door retarget, race) */
#include "lsw1_pod.h"
void lsw1_a224_start(u8 *a) { l1pod_start(a); }  void lsw1_a224_init(u8 *a) { l1pod_init(a); }
void lsw1_a224_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a224_hud(u8 *a)  { l1pod_hud(a); }
void lsw1_a225_start(u8 *a) { l1pod_start(a); }  void lsw1_a225_init(u8 *a) { l1pod_init(a); }
void lsw1_a225_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a225_hud(u8 *a)  { l1pod_hud(a); }
void lsw1_a226_start(u8 *a) { l1pod_start(a); }  void lsw1_a226_init(u8 *a) { l1pod_init(a); }
void lsw1_a226_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a226_hud(u8 *a)  { l1pod_hud(a); }
void lsw1_a226_f24(u8 *a)   { l1pod_f24(a); }
```
(check the exact weak names `_init/_hud/_f24` in gen_lsw1_tables.py; the frame hook's f12 dt is unused.)
### lsw1_cmds.c
```diff
+#include "lsw1_pod.h"
-#define N_NEW 16
+#define N_NEW 24
@@ l1cmd_conds_pre
     C("UsingForceFreeze", l1c_using_ff, 0);
+    C("RaceLap", l1p_c_racelap, 0);
@@ l1cmd_acts_pre
     A("MakeExplosion", GAMEL1_act_adddebris);
+    A("CreatePod", l1p_a_createpod);        A("SetLapTime", l1p_a_setlaptime);
+    A("MushroomCollapse", l1p_a_mushroom);  A("FollowSpline", l1p_a_followspline);
+    A("FollowSock", l1p_a_followsock);      A("RaceOpponent", l1p_a_raceopp);
+    A("SetPlayType", l1p_a_setplaytype);    A("UseCurrentSpeed", l1p_a_usecurspeed);
+    A("Sebulba", l1p_a_sebulba);
```
### Build
gen_pod_fsp.py already follows the gen_* convention. Optional: ship nothing else (no .fsp in the ISO).

## 6. In-game test plan (memory only; addresses from blob_symbols.txt)
1. Splines: enter B; `l1pod_lap`==1; read `g_fsp` -> table area 224, n 13. `R` (blob): countdown 3.0 falling only while
   *0x25cf80 == -0.1; at 0: laptime 39.0, maxlap 44.0, incr 1.0, nattempts 2 after the first script frame.
2. Pods: R.pod[0..4].active=1 (5 pods, AnotherMiscPod2 dropped -> 5 of 6 in B lap 1), .chr != 0; each frame chr+0x6c
   equals R.pod[i].pos and advances; R.pod[0].t rises to ~1.0 at elapsed ~= laptime (pacemaker spline_end 1).
   Jitter check: read chr+0x6c twice in one frame window - if the engine moves it between our writes the
   "external drive" flag is needed. Compare chr+0x28a with atan of the step.
3. Player hold: during countdown P1 +0xd08 == 0; after Go it must return to >0 (else PSP lacks LSW1's recovery).
4. Fail: write R.elapsed = R.laptime - 0.5 -> 0.5 s later P1 +0x29b = 3, g_failed = 1, R.attempts = 1 (expect exactly
   1; >1 means the frame hook runs during the death), g_death_st 1 -> 3, area restarts, R keeps laptime (g_restarting
   path), countdown not rerun. Repeat: second fail -> laptime 40.0.
5. Laps/doors: teleport through B->C->A; in A after lap 3 the door target s16 at area+0x1c0+i*0xa0+0x80 = 227 (229 free
   play).
6. Mushroom (lap 2, set l1pod_lap=2 before entering B): g_mush_set=1, crash 65, coll 85, avail 4.95, max 10; teleport P1
   to sock dist 66 (+0x66c) -> mushroom0 cut, g_mush_st 1 -> 2; stay before 85 -> after 4.95 s mushroom2, g_mush_att 1.
7. HUD: R.elapsed = laptime-9.5 -> g_hud_sec 9..1, tick sfx per second, text visible near the top (y 0.425 sign
   UNVERIFIED).
8. C: boosts hidden on first visit (special +0x44 bit0 / +0xb8 bit1 == 0) until tusken cut finished, then shown.
   Avalanche gizmo closed laps 1-2, played lap 3.
9. Sock ahead / moveto (only if a scripted pod is ever used): FollowSock creature moves forward along the sock.

## 7. Open questions
Does PSP area restart (0x1109dc) rerun `_start`? (port tolerates both). Is LSW1 +0x18 frame called during cuts? PSP
roll/pitch sign; pod external-drive flag; text y sign; LAP banner asset; studs loss / hint / music / glow / snipers /
mines / Sebulba throws need their engine calls found (logic above is complete). Player pod physics (section 2) is the
largest remaining gap.

## 8. Phase 2: everything on (files in work/lsw1_levels/pending/pod/)
Copy over to src/: `lsw1_pod.c` (replaces), `game_syms_pod.txt` (replaces; 32 new symbols with proof), **new**
`hooks_pod.txt`. `lsw1_pod.h` / `lsw1_pod_thunks.S` are unchanged copies. Compile check (zig flags of PORT_BRIEF +
-fno-jump-tables -G0 -mno-gpopt -ffunction-sections): clean with -Wall -Wextra, .text 27.6 KB (largest function
pod_steer 2.5 KB, all helpers noinline), .bss 5.7 KB, 0 $gp-relative instructions. Also fixed a phase-1 bug:
`AREA_SCENE` passed area+0x144 instead of *(area+0x144) (boost / collapsing_mush lookups, as lsw1_jedib.c does).

### 8.1 Player pod (LSW1 0x2722b8 + pod character update 0x28c3f0)
Hooks: `wrap 0x1030b0` / `0x1030c0` (the two movement calls in 0x102650: land speeder 0x180ee0, on foot 0x17e524).
For a player (`+0x20c&0x80`, number +0x290 = 0/1) in 224..226 the PRE runs, then skips the PSP code:
* 0x28c1a8: target speed factor 0.333 while the accelerate bit (move struct *(c+0xbb0)+4 & 0x40, same bit in
  0x2702f8/PSP 0x16d71c) is up in play, else 1.0; lerp to 2.0 by the boost time; rate 5 (held) / 3; written to +0xd08.
* 0x2877e0: terrain +0x295 (= LSW1 +0x281, collision 0x1031e4) == 0x11 and height +0x18c-+0x22c < 1.0 -> factor 2.0,
  boost time 1.0, "PodX_Booster" once; else boost time -= dt. Rumble 0x2315b0/0x231570 = PSP 0xfb838/0xfb7fc which end
  in the empty stub 0x4f1bc: nothing to port.
* 0x2710e0(0.025, 3.0): trailing player in the same sock gets catch-up (-diff/0.025, max 3) (sock fraction +0x670).
* 0x28c2c0: wall contact +0xf2e (= LSW1 +0x1058) with |normal +0x688| <= 0.574 and speed after/before collision < 1 ->
  damage (if < 0.999) and factor *0.5 (min 0.333). Before/after speeds come from `wrap 0x13b008 / 0x13b364` around the
  collision 0x1031e4 (= LSW1 ec8+0x820/+0x824 around 0x22c6f8).
* 0x2722b8 itself: returns while +0xd08 == 0; per-player stick filter (rate 6 x |stick|, return 3, smooth dt*8) on
  move struct +0x2c (same field as LSW1, PSP 0x102650 fills it the same way); B auto-steer -0.625 when segment != 1, not
  in play, sock dist < 20; +0xf30 = 2; ground tilt +0x288/+0x28c from the normal +0xdf4 via 0x130400 (fade 0.5..1.5
  above ground, rate 8); lateral = filtered stick x chardef+0x10 (LSW1 +0x18, -8 rule as 0x102650 vs 0x22b868);
  screen-edge push 0x271568 from the 4 planes 0x3838b8 (after 1 s); rotate by +0x742 (= ec8+0x14e: 0xe8548(c+0x740) =
  0x1f6848(ec8+0x14c)); forward = P1 sock current_speed (*(socks)+idx*0xf8+0x6c) x race scale x (1+catch-up) rotated
  by sock pitch +0x664 / yaw +0x666; velocity +0x78/+0x80 eased by chardef+0x40 (LSW1 +0x4c; phase-3 fix, was +0x44); yaw +0x28a toward
  atan(velocity) at rate 2.0.
* Engine loop: Anakin's pod (players) "PodX_EngAnakin_Lp" via 0x9ca88 with LSW1's volume formula; rivals by type
  (Sebulba / Generic2 for Gasgano + AnotherMiscPod / Generic3 for AnotherMiscPod2 / Generic1), 0.7 behind the camera
  plane (camera matrix 0x2dbda0).
* Co-op "follow partner" (phase 3): LSW1 0x259248 sets ec8+0x7ac & 0x20 on its player slots 0x35f4d0[] with
  +0x27c < 2 that no human drives (+0x200 bit 39 clear) when level flag +0x2e & 1 is set (DAT_0054a710; LSW1's
  podrace record has flags 0x01). PSP twin found: 0x13a5c4 sets **+0xd54 & 0x40** the same way (slots 0x2498dc[],
  +0x290 0/1, +0x20c & 0x80 clear) when 0x25df20 (= level +0x2e & 1, set in 0x12e338) is set; 0x180ee0 / 0x17e524
  then call 0x15e00c (= 0x2712f8). The podrace level cannot get the PSP flag (vehicle bit crash) and the pod path
  replaces those moves, so `partner_of()` makes the same test in l1pod_steer_pre, and pod_steer runs `pod_follow`
  (0x2712f8(c, 1) + LAB_00272810: position lerp min(dt*8,1) to the partner, velocity = sock forward term, yaw =
  partner yaw eased to atan(velocity)) right after the tilt, as LSW1 does. With P2's own pod back this is the
  single-player P2 pod. The hover 0x2702f8 is left to PSP 0x16d71c.

### 8.2 Rival pods: LSW1 +0xf00 bit 52
`wrap 0x13ab1c / 0x13af24` (both calls of 0x102650): for a char in R.pod[] the PRE does 0x102650's prologue copies,
then 0xe06bc + 0x133d50 (= LSW1 0x200348 + 0x25b390, the only calls LSW1 makes for bit-52 chars) and skips. Banking:
the slot's roll is written to +0x28c (render 0x10533c applies +0x28c as the first, local Z rotation).

### 8.3 Mines (A), snipers (C), Sebulba, pacemaker, LAP banner, studs, hint, music
* Mines: 0x2e09b8 / 0x2e0ae0 / 0x2e1010 / 0x2e0d40 / 0x2e3bc0 ported 1:1 (64 records, spawn every sock-distance gap
  {0, 1.5, 0.75, 1.5}[lap] at rot(+-30, 100) ahead, ground probe 0x13206c, nomine_0..9 boxes, the 1-unit ray from 100
  above P1 (0x65714), behind-camera removal, grow 1 s, AI pods hit -> killed (mode 3), players -> MINE_POP effect
  0xe0fec + POD_MINE_PART emitter 0xb54e0 + damage + speed /2; draw 0x15d0c with scale/translate/rotX/rotY).
* Snipers: "Sniper<lap>" spline pairs (0x16890), 0.25 s cadence, range 90, 2.5 -> 2 s aimed fire alternating P1/P2
  with LSW1's 3-step lead (speed 50), else random miss within 2.5 of the centre; bolt 0x1db210 with type 0 lent for the
  call: speed 50, +0x20 = 3.0, sound "PodX_TuskenBlast" (restored after).
* Sebulba (A, type SebulbasPod, mine model present): every 1..3 s 0x290418 lead (20, gravity -10, at P1 + rot(+-3, 3),
  sock speed) / flat 10 beyond 10 units; projectile 0xb5610 from the PSP template with the LSW1 values moved to the PSP
  slots (radius, gravity, handle, flags 0x29a, blast 0x111f0c, our pop callback, dt, life 5.0).
* Pacemaker: 0x13e41c (= 0x25d450) with kind **0x59** = "arrow" (LSW1 0xd1 = "arrow"; phase 2
  said 0x5a: wrong, the list is {type, name} pairs at 0x24acd8, entry 0x59 = {3, "arrow"}, heart = 0x1ed), size 0.08, rgb ff/3f/3f, flags
  0x8083, alpha byte +0x92 = sin pulse.
* LAP banner (phase 3, ON): LSW1 draws HUD models lap1/lap2/lap3 (LSW1 HUD list 0xd2..0xd4, type 3 = scene of
  stuffehicle_things.gsc, which LSW1 loads for its vehicle levels, the podrace included). LSW2's list is 0x220
  {type, name} pairs at 0x24acd8 with no lap1..3; its size is fixed in code (0x2200-byte table in 0x110b5c, loop
  counts 0x220 in 0x110b5c / 0x110d5c), so the list is not grown. Instead:
  - data: lsw1_install.py converts LSW1's work\lsw1\stuffehicle_things.gsc (gen_psc) and ships it as the NEW file
    stuff\lsw1_vehicle_things.psc (114 KB; specials arrow, lap1..3, pod / gunship / starfighter icons). LSW2's
    stuffehicle_things.psc (191 KB) is untouched.
  - load: `hook 0x127b14 l1pod_level_hook` (0x127ae8, level char load on the loader thread). For the podrace level
    (lsw1_levels[] ep 1 chapter 4), new level (!= 0x25debc) and 0x25c080 empty it repeats 0x127ae8's vehicle steps
    with this file: pool (0x25c0a4) aligned to 4, 0x25c080 = 0x31650(&pool, end 0x25c0a8,
    "stuff\lsw1_vehicle_things.gsc") (0x31650 swaps the extension to "psc", 0x5d40 with gp-0x7ad8), scene+0x1b8 ->
    +0x74 |= 0x10. 0x127db4 frees it (0x306a4) and zeroes 0x25c080 at level exit as for LSW2's vehicle levels.
    0x110b5c (area load, after 0x127ae8) then takes every type-3 HUD entry from it, so "arrow" (0x59) resolves.
  - draw: lap_models() fills three own 16-byte records exactly as 0x110b5c fills a type-3 entry
    (0x15808(scene, rec, "lapN", 1); +0xe = (+8 != 0); 0x15f78(rec, 0)), refreshed after each area start, and
    lap_banner draws record lap-1 with 0x13d984 (scale 0.16, at (0, 0.6125 * hud_sy, 1), alpha g_hud_lap).
    `L1POD_LAP_KIND1` now defaults to 1 (on); -DL1POD_LAP_KIND1=-1 switches it off.
* Studs: out of time -> 0x1d37dc(P, 1) for both players (= LSW1 0x25d0c8, 2000 studs).
* Hint: B, lap 1, area time >= 3 s, once, not free play -> l1_hint_show(0x27e, 0) (lsw1_hud.c, LSW1 0x260b58).
* Music: LSW1 0x26e540 is not a music change. Its ids 0x88/0x8a/0x8c/0x8e index the stream table 0x367cf0 (0x14 per
  entry): Ep1_PodRace_Sebulba, Ep1_PodRace_Tusken, Ep1_AnakinPodExplode, Ep1_MawhonicCrash - it pre-streams the next
  cutscene's audio (Tusken near the end of B lap 1, Sebulba near the end of C lap 3, Mawhonic near the B lap-2
  trigger, else pod-explode). The PSP cut player loads each cut's own audio: nothing to port.

### 8.4 AnotherMiscPod2
The 7-character cap is ours, not the engine's. `lsw1_manifest.py:295 drop = fl[7:]` and `lsw1_install.py:465-467`
(P2_SHARE `over = len(party)+len(res)-7`) came from the LSW1-PSP finding "8 pods overran character memory (render list
corruption at BOOT 0x113fc)" and later "Podrace loaded 22 character models; the last two ran past the character
memory ... Verified: 21 models" (LSW1-PSP/PORT_NOTES.md) - a memory budget. The engine itself loads longer lists:
LSW2's own level txts list 24 (moseisley), 20 (deathstarrescue), 19 (endorbattle) characters, and since P2_SHARE
player 2 reuses player 1's pod, which freed one 888 KB copy. Restore: in lsw1_manifest.py line 295 use
`drop = []`, and in lsw1_install.py delete lines 465-467 (or raise 7 to 8), rebuild -> chapter_04.txt gains
`character="AnotherMiscPod2",resident` (model chars/miscpod2/anothermiscpod2, 125,760 bytes on PS2, est. ~250 KB on
PSP). Then the B/C/A CreatePod lines with type=AnotherMiscPod2 spawn their pod. Must be checked with the area sweep
(Podrace A/B/C + outro + status, memory high-water) before it ships; if it overruns, P2's pod stays shared and the
cutscene-only actors are the next thing to trim.

### 8.5 Memory-only tests (blob symbols; nothing pressed: write the stick/pad words instead)
1. Hook live: in B after Go, read `g_pl[0]` (blob): `yaw` changes, P1 +0xf30 == 2 every frame; P1 +0x78/+0x80 point
   along the sock yaw +0x666 at |v| ~= sock current_speed x `g_race_scale`.
2. Steering: write *( *(P1+0xbb0) + 0x2c) = 1.0 each frame for 1 s -> `g_pl[0].stk_s` -> equilibrium, lateral speed
   = stk_s x chardef+0x10 (read *(*(P1+0x64)+0x20)+0x10 and +0x44; compare with LSW1 AnakinsPod.txt values).
3. Speed factor: pad word *(*(P1+0xbb0)+4) bit 0x40 clear -> +0xd08 falls to 0.333 at 3/s; set -> 1.0 at 5/s.
4. Boost: teleport P1 onto a C boost pad: +0x295 == 0x11 (else the terrain id differs: report the value), +0xd08 = 2.0,
   `boost_t` 1 -> 0.
5. Wall: drive P1 into a wall: `v_pre`/`v_post` change, +0xf2e = 1, factor halves.
6. Rivals: R.pod[i].chr +0x6c equals R.pod[i].pos every frame (no PSP drift), +0x28c follows R.pod[i].roll; read the
   char matrix +0xc8 row 0 y to confirm the bank direction against the spline's roll.
7. Mines: A lap 1: `g_mine_h[1]|[2]` != 0, `g_mine_r` > 0, `g_mine_n` grows ~1 per 1.5 sock units; teleport P1 onto a
   mine -> damage, factor halved, record cleared. If `g_mine_h` is 0 the scene offset +0x14c / +0x144 is wrong.
8. Snipers: C lap 1: `g_nsnp` > 0; P1 within 90 of a centre -> bolt slots 0x385610 (+0x124 each) get type byte
   +0xfb = 0 with speed +0xc8 = 50; within 2.5 -> aimed.
9. Sebulba: A, `R.pod[k].mine_t` cycles 1..3 s, projectile pool 0xb5610's slots fill, blast on landing.
10. Pacemaker: glow pool 0x39dd00 (0xa0 each) gets kind +0x88 = 0x59 every 0.2 s; *(area+0x1148) + 0x59*0x10:
    +8 != 0 and +0xe = 1 (arrow found in 0x25c080).
11. Studs: P1 studs (*(u32 *)*(P1+0x744)) drop by 2000 on time-out; hint: B lap 1 after 3 s `g_hint_shown` = 1.
12. LAP data: in the podrace level u32 0x25c080 != 0 and 0x25c0a4 <= 0x25c0a8 (pool not overrun); after leaving the
    level 0x25c080 = 0; in any LSW2 vehicle level 0x25c080 is LSW2's scene as before (hook inert). In B/C lap 1..3
    `g_lap_rec[lap-1]` +8 != 0 and +0xe = 1, `g_lap_scene` == *(u32 *)0x25c080 once `g_hud_lap` > 0.
13. Follow partner: single player in A/B/C, P2 slot 0x2498e0 != 0 with +0x20c & 0x80 clear: its +0x6c..+0x74 converge
    on P1's (gap shrinks by min(dt*8,1) a frame), +0x28a tracks atan(+0x78, +0x80). With 2 humans: no change.

### 8.6 UNVERIFIED (each covered by 8.5)
Second scene *(area+0x14c) for "mine" (falls back to +0x144); mine model radius at model+0x14; terrain id 0x11 on the
PSP; sock fraction +0x670, sock pitch +0x664; pacemaker point +0x1a0; projectile flags 0x29a and slot mapping (from the
template comparison); bolt type field +0x20 = LSW1's 3.0; bank sign; HUD scale globals 0x25df6c/70 (LAP banner);
level-load hook on the loader thread (stack: 288-byte frame + 0x31650's 0x210); level-pool room for the 114 KB
scene in the podrace level; partner char reaching the 0x1030b0 / 0x1030c0 jal sites (0x102650 for an AI slot char);
hint gate = GAME_freeplay (as lsw1_hud.c).

### 8.7 Sock record (proven, phase 3 follow-up) and the idle-pod drift fix
Char sock record = c+0x640 (LSW1 +0x5e0), written by 0xe807c (copy of a 0x38-byte candidate built by 0xe7b0c,
which 0xf9d2c / 0x13a5c4 / 0x1b45e8 call with c+0x640); same layout as LSW1, so the +0x60 rule holds:
+0x641 s8 sock index, +0x642 s16 segment (0xe7b0c), +0x644 fraction in the segment (0xe75ec / 0xe76cc),
+0x648 sock point (0xe7a10 -> 0x2bf284), +0x654 second point (0x2bf290), +0x660/+0x662 angles from sock table +0x34,
**+0x664 pitch / +0x666 yaw from sock table +0x38** (0xe785c, interpolated by the fraction), +0x668 s16 next segment,
+0x66a candidate count, +0x66b flags, **+0x66c = segment + fraction** (0xe785c; not a distance - the distance is
0xe89bc: segment +0x7c + segment +0x78 x fraction), +0x670 = (segment + fraction) / segment count, +0x674 sock mask.
+0x740/+0x742 = smoothed pitch/yaw (0xe8548 from the nearest candidate's +0x24/+0x26) = LSW1 ec8+0x14c/0x14e.
Sock +0x6c = "current_speed=" (0xeaf98, the area txt's sock_start blocks; podrace_b: 40).
The dump agrees: +0x666 0xcb9e -> forward (-0.96, 0.28) = the rivals' direction (-55, 10); +0x66c 8.38 = segment 8
(+0x642) + 0.38 (+0x644). So the sock offsets were right; the drift came from the velocity ease: pod_steer eased
+0x78/+0x80 with chardef **+0x44**, which on the PSP is a speed (0x17e524 sets +0xde8 = sin * def+0x44), while
the PSP moves ease with def+0x40 (0x180ee0: `lw +0x40(def)` -> 0x132688(vel, target, rate); 0x17e524 likewise).
LSW1 +0x4c (0x2722b8, 0x271780, 0x274cd0, ...) = PSP +0x40. Fixed: pod_steer uses def+0x40.
Memory tests (PodRace_B, single player, no input, after the countdown):
14. P1 def = *(*(P1+0x64)+0x20): read f32 +0x40 (ease, expect > 0) and +0x44 (was used before).
15. *(*(*(area+0x260)) + idx*0xf8 + 0x6c) with idx = s8 P1+0x641: 40.0 (current_speed).
16. P1 velocity (+0x78, +0x80) converges to about 40 x g_race_scale x (1 + catchup) x (sin, cos)(+0x666), i.e.
    ~13.3 x (-0.96, 0.28) at race scale 0.333 here; +0x66c rises (~13.3 units/s / segment length), position moves -x.
17. P2 (follow) still converges on P1 (unchanged).

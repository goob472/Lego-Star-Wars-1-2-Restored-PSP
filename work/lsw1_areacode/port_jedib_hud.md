# Jedi_B (262) full port + LSW1 HUD layer (2026-12-08)

New files (compile-checked, project zig flags, `-Wall -Wextra` clean):
- `work/lsw1_levels/src/lsw1_jedib.c`: Jedi_B, functions `l1j_start / l1j_init / l1j_frame / l1j_hud (u8 *area)`.
- `work/lsw1_levels/src/lsw1_hud.c` + `lsw1_hud.h`: hearts, icon rows, countdown, hints, Retake_G / Kashyyyk_A HUD hooks,
  Gungan_B JarJarHint.
- `work/lsw1_levels/src/game_syms_hud.txt`: the PSP symbols, tagged [P] (proven) or [S] (structural, UNVERIFIED).

Every new file is picked up by `build_lsw1.sh`. Without the diffs below, only `lsw1_a238_hud` and `lsw1_a282_hud` go live.
Nothing else is called until the diffs are applied.

Test-visible globals (in the blob map):
- Jedi_B: `jb_gp_` (256 x 0x60), `jb_ngp`, `jb_phase`, `jb_state`, `jb_t`, `jb_hunt_t`, `jb_objtype[6]`, `jb_killed[6]`,
  `jb_mask_lo/hi`, `jb_resc[3]`, `jb_jango`, `jb_o[8]`, `jb_n`, `jb_left_n`.
- Hints: `l1h_recs`, `l1h_shown`, `l1h_nrec`.
- BSS cost: 0x61c0 bytes (Jedi_B), about 0x180 bytes (HUD).

---------------------------------------------------------------------------------------------------------------------
## 1. Jedi_B: what LSW1 does (exact)

Sources:
- start 0x2482a8, init 0x2487b0, frame 0x249460.
- state 0 0x248d30: jump table 0x3c5930 = {0x248e28 x3, 0x249008 x3, 0x2491b8}.
- state 1 0x249238: table 0x3c5950 = {0x2492a8 x3, 0x2492ec x3, 0x2493ec}.
- on-dead 0x248ae8; point validator 0x2480d0.
- hud 0x249e38: table 0x3c59a0 = {0x249ea8 x3, 0x249f50 x3, 0x249f6c}.
- Data 0x360a80..0x360bbc.

All jump-table targets were disassembled from the ELF.

**Start: 256 generic points (records of 0x5c bytes at 0x550dd0).**
- Seed 0x11, RNG `s = s*0x19660d + 0x3c6ef35f`. The float is `(s & 0x7fffff | 0x3f800000) - 1`.
- Grid loops x = -8..8 and z = -8..8, step 2. Each point is jittered by `0.5 - 1.0*rnd`.
- A point is kept when 9 < r² < 64: snap to ground (0x19dd60(0, 5.0, p, 0)), then yaw = rnd int.
- 0x2480d0 then:
  - pushes the point out of the terrain's dynamic cylinders (radius + 1);
  - requires r < 8;
  - snaps it to the ground again;
  - requires an AI-nav cell (0x20f038, info +0xc & 0x10000).
- Each accepted point becomes a centre (flag 2 clear). It gets 1 + rnd % 2 ring points (signed %, so it can be 0):
  - Offset (0, 0, 0.5) is rotated by a random angle, then placed at angle a, a + 0x10000/n.
  - Ring points have flag 2, yaw = angle, and a link to the centre. The centre links back to its last ring point.
- It also looks up `column_01..04`.

**Init.**
- Every point: char = 0, type = -1, flags &= ~0x19, look = 0.
- Removes the code-spawned chars (0x230b00).
- Looks up the special handles `pillar<N>_01a / _01b / _01c / _01ba`.
- Story only: looks the prisoners up in the party.
- Var handles: Phase, PhaseComplete, ObjectivesLeft, RestrainPadme, RestrainAnakin, RestrainObiWan.
- Jango = 0. Story Luminara/Shaak flags &= ~3.

**Frame, in order:**

1. **Prisoners** (Padme 0x16, Anakin 0xd, Obi-Wan 5):
   - Free play, no char yet: for each of the 4 pillar parts that is shown (0x114e00), spawn the prisoner at that part's
     position (0x114ee8) with yaw 0 and script `FreePlay_Rescuee`.
   - Any mode, while `Restrain<X>` == 1.0: for each shown part, char pos = part pos + offset and yaw is pinned. There is
     no break, so the last shown part wins.

   | Prisoner | Offset (0x360b78) | Yaw (0x360ba0) |
   |---|---|---|
   | Padme | (0.1, -0.1, -0.1) | 0x6000 |
   | Anakin | (-0.1, -0.1, -0.1) | 0xa000 |
   | Obi-Wan | (-0.1, -0.1, 0.1) | 0xe000 |

2. **Ignore mask** (0x556d98, a char-slot bit set):
   - State timer < 4 s: both players.
   - Phase 7: the player Jango is targeting (player 1 unless Jango's +0x2f0 is player 2).
   - Otherwise: each player whose x² + z² > 81 (radius 9, 0x360b54).
3. **State machine:**
   - **State 0:** advance the phase when `phase + 1 < 4` or the timer ≥ 3 s. Phase 6 becomes 7. Run the spawner, then:
     Phase = phase, ObjectivesLeft = count (0x556cb2), PhaseComplete = 0, state 1, timer 0.
     - P1-3 (0x248e28): up to 7 (count < 8) of `phase<P>_<k>`, using table 0x360a80/ac0/b00 with script `phase_droids`.
       Each char gets locator (+0x384), +0xf00 |= 0x08000000, and the on-dead callback. A failed spawn is not counted.
     - P4-6 (0x249008):
       - Clear killed[6]. Clear flags 8|0x10 on all points.
       - Six times: k = globalrand (0x10ee90(0)) % npoints. Step forward to the first point that has flag 2, not flag 8,
         and a type different from the wanted one.
       - On that point: remove its char (0x257b40, flag 1 cleared), set the type, objtype[s] = type, flag |= 8.
       - Wanted types: P4 6 x 0x40 (BattleDroid_Security); P5 3 x 0x40 + 3 x 0x3e (SuperBattleDroid); P6 3 x 1 + 3 x 0x3e
         (unused).
       - Hunt timer = 0.
     - P7: nothing (level.scp spawns Jango).
   - **State 1** (timer += dt):
     - P1-3: ObjectivesLeft = count; done when PhaseComplete == 1.
     - P4-6: done when all 6 killed. Hunt timer += dt. Above 5 s: if no point has flag 0x10, give the last flag-8 point
       flag 0x10; then hunt timer = 0.
     - P7: find char 7 (Jango) once. Done when its dead flag (+0x286) is set or hp (+0x1061) == 0.
   - **State 2:** after 0.1 s, phase > 6 ends: story goes to idx 0x4a (Jedi_Outro 263), free play to 0x2412b0.
     Then state 0.
4. **Generic battle**, per point (planes A = 0x5477d0, B = 0x5477e8 are the camera's two side planes with inward
   normals; "off(r)" = at least r outside the plane):
   - **No char:**
     - Spawn unless it is not hunting and off(1.5) on A or B.
     - Died-before (flag 1) and not off(0.5): spawn at the position rotated 0x8000 about the origin (other side).
     - Type -1 picks one:
       - centre: 0x75 (generic Jedi "bob");
       - ring, story: 0x6d Luminara first, then 0x6e Shaak Ti, once each per init;
       - ring, otherwise: 0x41 BattleDroid_Geonosian / 0x43 Geonosian, 50:50 (0x10ecc8).
       - Then look = 0 and flags &= ~0x1c.
     - Spawn with script `gen_bdroids`, locinfo = point info, t2 = 1. Set locator = point, on-dead = 0x248ae8.
     - Jedi only: remember +0x103c and the +0xf00 bit 45 look on the first spawn; restore it on respawns.
   - **Char alive, not hunting:**
     - If the char is off(2.0) on A or B, and its home locator is off(2.0) on A or B: store char pos/yaw in the point and
       remove the char (0x257b40).
     - Else, if its AI target (+4 → +0x58) is 0, target the linked point's char.
   - **Hunting:** locator = 0. Target (+0x2f0) is player 1, else player 2, unless that player is untargetable (def+4 &
     0x800000, or type 9 without +0x200 bit 39, or both defs +0x20 +0xc9 == 5).
   - Every live non-hunting char: +0x638 |= mask.
5. **0x2b6d10(9):** if column_01's force def is a stack type (10, 0x14..0x18) on stack idx (0..0x7f), the stack record
   area+0x534[idx] has +3 != 0, and the stack chain from the top (+8, next = +0xa0) is column_(count)...column_01 in
   order: reveal minikit 9.

**On-dead (0x248ae8):**
- P1-3 objective: clear it. When none are left, count = 0.
- Generic: mark the first not-yet-killed objective slot whose type matches as killed, and reset the hunt timer.
- Then flags |= 1, char = 0, flags &= ~0x18, reassign the type (rules above), look = 0, flags &= ~0x1c.

**HUD (state 1 only):**
- P1-3, count ≠ 0: icons = the count objective types (max 8), done = char == 0.
- P1-3, count 0: one portrait of that phase's prisoner (Padme / Anakin / Obi-Wan).
- P4-6: 0x261b28(objtype[6], killed[6], 6).
- P7: hearts (0x261a88) of Jango, with no ShowHearts var.

### LSW1 → PSP mapping used

| LSW1 | PSP | Evidence |
|---|---|---|
| spawn 0x2bce18 (7 args) | 0x1b45e8 (8 args) | existing `l1_spawn_ai`; t2 polarity: LSW1 calls 0x230f68 (= PSP 0xf87dc ground snap) when t2 == 0, PSP calls it when its t2 != 0 → LSW1 1 = PSP 0 [P] |
| ground 0x19dd60(0, 5, p, 0) | 0x13206c(f12 5.0, a0 0, a1 p, a2 0) | 0xf8610 calls (5.0, chr, chr+0x6c, -1); both → 0x5b0e0 / 0x192248 [P] |
| rotate Y 0x10a138 (sine table) | 0xacc4 (polynomial sin/cos 0xe250 / 0xe32c) | spawn uses it [P]; values differ in the last bits |
| planes 0x5477d0 / 0x5477e8 | 0x3838b8 / 0x3838d0 (normals +0xc) | built by 0x106c94 from the same ±0.85 corner table; 0x101d74 (= LSW1 0x22b350) tests them in the same order [P] |
| frustum test 0x257468 | inlined (= PSP 0x131520) | [P] |
| terrain cylinders +0x2e8 → +0x1370 / +0x1374, stride 0x3c | *(area+0x26c) +0x1370 / +0x1374, stride 0x58 | 0xdd2ac [P]; radius at +0xc [S] |
| nav lookup 0x20f038 | none (PSP nav differs: cells +0x7c, 0xd8a20 has 11 args) | **NOT PORTED**, see open question 1 |
| remove char 0x257b40 | 0x13284c | masks map 1:1 [P] |
| global int rand 0x10ee90 | 0xfe20 state gp-0x7e78 = 0x25a9f0 | identical code [P]; C copy on the game's state |
| global float rand 0x10ecc8 | own LCG (same constants) | gameplay-equivalent |
| special shown 0x114e00 / pos 0x114ee8 | inline test of +0x44&1 / +0xb8&2 (PSP setter 0x15f78) / 0x15c50 | [S] |
| char +0x68 pos, +0x8c pos copy | +0x6c, +0x90 | spawn copy pattern [P] |
| +0x276 yaw, +0x288 slot | +0x28a, +0x29d | spawn / 0x13284c [P] |
| +0x2f0 target | +0x378 | 0x2b93f0 / 0x1b10ec zero it at the same point [P] |
| +0x384 locator, +0xed0 on-dead | +0x3e4, +0xd90 | existing, verified |
| +4 → +0x58 AI target | +4 → +0xc0 | 0x2b86a8 ↔ 0x1af190 (+0x48..+0x64 → +0xb0..+0xcc) [S] |
| +0x638 ignore mask | +0xda0 / +0xda4 | 0x2b86a8 ↔ 0x1af190 [P] |
| +0x103c look, +0xf00 bit 45, +0xf00 0x08000000 | +0xf08, +0xdd0 & 0x2000, +0xdcc 0x08000000 | the 0x134 shift (+0x1038 ↔ +0xf04, +0x103c ↔ +0xf08 init from the def) [S] |
| +0x200 bit 39 | +0x20c & 0x80 | existing (Gungan_B) |
| def+4 & 0x800000 | def+4 & 0x80000 | 0x1af190 [S] |
| area+0x534 stacks / obj+0x3c def | area+0x804 / obj+0x40 def (+4 type 0x10..0x200, +10 s16 idx); +0xa0 next | 0x1a5a54 / 0x1a6624 [P] |
| reveal 0x2d1400 / flags 0x54a518 | `GAMEL1_reveal` / `GAMEL1_revealed` | existing |

### How lsw1_jedib.c differs from LSW1 (all deliberate)

1. **No AI-nav check on points.** The 0x20f038 check is not made, so points over non-nav floor are accepted. Spawns pass
   locinfo 0, so the PSP computes the char's nav location from its position (0xd79e4, the LSW1 locinfo == 0 path). The
   point locators carry pos/yaw but zero nav info.
2. **One untargetable rule left out.** The "+0xc9 == 5 on both defs" part of the hunt test has no PSP equivalent found.
   The rest is kept, including LSW1's use of player 1's type in the player 2 test.
3. **Two safety additions.** A 256-step guard in the P4-6 point search (LSW1 would loop forever with no candidate). The
   existing 5 s retry of failed P1-3 spawns is kept.
4. **Story prisoners are unchanged** (verified): spawned at JUMP1..3 with script `party`, snap 1. Free play now uses the
   pillar part with snap 0 (LSW1 t2 = 1).

---------------------------------------------------------------------------------------------------------------------
## 2. HUD layer

### Boss hearts: the cause is stack alignment, not a missing table

- **0x110b5c builds area+0x1148 for every area.** It is called from the area loader 0x12edf8: 0x220 entries of 0x10
  bytes, each filled by 0x15808 from the name table 0x24acd8.
- **Entry 0x1c9 is a global-scene sprite.** It is `icon_back_neutral1`, type 0, from `*0x25c07c`.
- **0x13fc14 does VFPU stack math.** It calls 0x13d6d8 and 0x13f650, then 0x13d984, then 0xfab4, which runs `ldc2` =
  `lv.q` on 16-byte stack matrices. I disassembled 0xfab4 to confirm.
- **Our hook left sp misaligned.** The direct call from `lsw1_a246_hud` → `l1_boss_hud` used frames of 24 + 128 bytes,
  so sp was 8 mod 16. `bh_call` re-aligns sp (tools/rt/bh_abi.c: `and $29,$29,-16`).
- **The fix is code only.** Every HUD draw now goes through `bh_call`. **No data or `lsw1_install.py` change is needed
  for hearts.**
- **Coverage:** Kamino_E, Cruiser_C and Grievous_A go through `l1_boss_hud` (diff B). Jedi_B uses `l1j_hud`.
- **Risk elsewhere:** any other direct call from our C into VFPU game code has the same latent risk.

### Icon HUD

- LSW1 0x261b28 → PSP 0x13fd9c (s16 ids, u8 done, n), the same contract [P]. Wrapped as `l1_hud_icons`.
- **Retake_G** (0x254618), `lsw1_a238_hud`:
  - n = (int)TotalGuards, capped at 6;
  - six RoyalGuard icons (LSW1 char 0x12, ids from 0x3c4fb0);
  - done defaults to 1 (0x3c4fc0); the first (int)GuardsToRescue icons are 0 (bright);
  - nothing is drawn unless both vars are > 0.
- **Kashyyyk_A** (0x255d00), `lsw1_a282_hud`: the same with TotalWookies / WookiesToRescue, cap 3, Wookie (0x63).
- Both are new weak-symbol hooks, live as soon as lsw1_hud.c is built.

### Countdown

- PSP 0x13f9e4 is **not** the countdown. It draws two other numbers (0x38bfb8/bc), so the func_map entry is wrong.
- LSW1 0x260158 is rebuilt on the text draw 0xc76a8 (= LSW1 0x1f2ce0 [S]: 5 floats + string + 5 ints).
- `l1_hud_countdown(secs, visible)` draws `"%d"` of `(int)secs + 1` (as Gunship_B passes) at:
  - x 0, y 0.6125 (0x3673f4), 1.0, scale 0.75 x pulse (0x36740c);
  - ints 0, 0xff, 0, 0xff exactly as LSW1 passes them, so the colour may come out magenta; check it in game;
  - alpha fades in at 2/s, only while the HUD gate `*0x25cf80 == -0.1`.
- visible = 0 resets the fade.
- The pulse (LSW1 param_2) is never set by Gunship_B.
- Call it from the Gunship_B **hud** hook.

### Hints

PSP equivalents, all [P] via the script handlers SetHint 0x1c211c, SetHintComplete 0x1c21e8, CancelHint 0x1c22ac and
CurrentHintId 0x1b82d8:

| LSW1 | PSP |
|---|---|
| 0x260b58 | 0x140bac |
| 0x261f08 | 0x140b38 |
| 0x261fa8 | 0x140d20 |
| 0x261ee8 | 0x140944 |

**Finding: no remapped LSW1 scripted hint can currently show.**
- 0x140bac only accepts ids 0..0x60d.
- It also needs a record in the static table 0x253540, which holds 600-628, 630-659, 696 and 697.
- The install remapped the LSW1 hints to 698, 699 and 1550-1557.
- Ids from 1550 up also have no text: the loader takes 1..1549 (lsw1_manifest TEXT_MAX).

**Fix.**
- `lsw1_hud.c` keeps its own 0x14-byte records, with the same layout as the table, using LSW1's timings from table
  0x367418 (`l1h_defs`, 28 entries; JarJarHint 629: 10 s display, 3 s cooldown, flags 0).
- It sets `GAME_hint_cur` itself, mimicking 0x140bac: elapsed = 0, 0x25c768 = 0, colour re-rolled with 0x10fdd8,
  remaining = cooldown, and "once" flag handling.
- 0x140ecc draws `*cur`'s text and 0x1444e0 expires it by +8, so out-of-table records work (UNVERIFIED, test H).
- Ids that are in the table still go to 0x140bac.
- The script actions are replaced by word hooks: `l1h_act_sethint` / `l1h_act_sethintcomplete`, asm thunks in
  `.section .text.l1hud` with `.p2align 2`.
- Gungan_B (0x2540a0 init, 0x242450 tail), story only:
  - while column1 has not fallen and Jar Jar's slot bit is set in trigger `JarJarHint`'s +0x30 mask: show 0x275;
  - once it has fallen and 0x275 is up: cancel it and mark it complete.

Diffs C, E and F below are needed for hints.

---------------------------------------------------------------------------------------------------------------------
## 3. Diffs for shared files (all compile-checked on scratch copies)

**A. `lsw1_area_ep2.c`:** replace everything from the line `/* ---- Jedi_B (262; LSW1 73): Geonosis arena, phases 1..5
and 7` to the end of the file (the whole old Jedi_B section) with:
```c
/* ---- Jedi_B (262; LSW1 73): the Geonosis arena. Full port (phases 1-5/7, generic 256-point battle, objectives,
 * 5 s hunt, Restrain* pinning, free-play prisoners, portraits, Jango hearts, column minikit 9): lsw1_jedib.c. */
void l1j_start(u8 *area); void l1j_init(u8 *area); void l1j_frame(u8 *area); void l1j_hud(u8 *area);
void lsw1_a262_start(u8 *area) { l1j_start(area); }
void lsw1_a262_init(u8 *area) { l1j_init(area); }
void lsw1_a262_frame(u8 *area) { l1j_frame(area); }
void lsw1_a262_hud(void) { l1j_hud(GAME_cur_area); }
```
This removes the provisional P4/P5 stand-in, which was a gameplay change waiting on the owner; the port above is LSW1's real
behaviour.

**B. `lsw1_area_common.c`:**
```diff
 #include "lsw1_area.h"
+#include "lsw1_hud.h"
@@
-/* Boss hearts are OFF: ... (L1_BOSS_HEARTS). */
+/* Boss hearts: PSP 0x13fc14 (= LSW1 0x261a88) through l1_hud_hearts, i.e. bh_call. The Kamino_E hang was not a missing
+ * area+0x1148 table (0x110b5c builds it for every area at load, 0x12edf8) but stack alignment: 0x13fc14 -> 0x13d6d8 /
+ * 0x13f650 -> 0x13d984 -> 0xfab4 do VFPU lv.q/sv.q on 16-byte stack matrices, and our hook frames left sp 8 mod 16. */
 void l1_boss_hud(l1_boss *b)
 {
-#ifdef L1_BOSS_HEARTS
     u8 *c = l1_char_find(b->id);
-    if (c && L1_VAR(b->hearts) == 1.0f) GAMEL1_hud_hearts(c);
-#else
-    (void)b;
-#endif
+    if (c && L1_VAR(b->hearts) == 1.0f) l1_hud_hearts(c);
 }
```

**C. `lsw1_area_ep1.c` (Gungan_B hint):**
- after `#include "lsw1_area.h"` add `#include "lsw1_hud.h"`;
- in the Gungan_B comment, replace `Not ported: the JarJarHint hint text (0x260b58).` with
  `Story: Jar Jar in trigger JarJarHint while column1 stands -> hint 0x275 (lsw1_hud.c l1h_gungan_b_*).`;
- before `void lsw1_a206_frame` add `void lsw1_a206_init(u8 *area) { l1h_gungan_b_init(area); }`;
- in `lsw1_a206_frame`, replace `(void)area;` with `l1h_gungan_b_frame(area);`.

**D.** Nothing for `lsw1_area.h`.

**E. `lsw1_cmds.c`:**
- after `#include "lsw1_cmds.h"` add `#include "lsw1_hud.h"`;
- in `l1cmd_frame()`, right after `l1_bind();`, add `l1_hint_tick();`.

**F. New file `src/hooks_hud.txt`** (the lead creates it; I did not, so that no hook goes live untested):
```
# LSW1 hints (lsw1_hud.c): SetHint / SetHintComplete action-table fn words (table 0x255cf4, copied by l1cmd_acts_pre)
word 0x00256078 l1h_act_sethint            # was 0x1c211c (name "SetHint" at 0x256074)
word 0x00256080 l1h_act_sethintcomplete    # was 0x1c21e8 (name "SetHintComplete" at 0x25607c)
```

**G. `tools/lsw1_install.py`** (syntax-checked):
```diff
                 hint_ids |= {int(v) for v in hrx.findall(open(f, 'rb').read())}
+    hint_ids |= {0x26a, 0x275, 0x27e}     # hints shown by LSW1 area CODE (Dogfight_A, Gungan_B JarJarHint, PodRace_B):
+                                          # src/lsw1_hud.c finds their new ids in build/lsw1/lsw1_hint_map.h
@@
-        top = max(taken | {999}) + 1; nxt = iter(i for i in range(600, 700) if i not in taken)
+        # free ids inside LSW2's 600-699 hint block first, then any free id below 1550: the text loader 0x15873c only
+        # loads ids 1..1549 (lsw1_manifest.TEXT_MAX), so ids from 1550 up never had a text (and never showed)
+        nxt = iter([i for i in range(600, 700) if i not in taken] + [i for i in range(1000, 1550) if i not in taken])
         for h in sorted(hint_ids):
-            try: hint_map[h] = next(nxt)           # free ids inside LSW2's 600-699 hint block first
-            except StopIteration: hint_map[h] = top; top += 1
+            try: hint_map[h] = next(nxt)
+            except StopIteration: raise SystemExit('no free text id below 1550 left for LSW1 hint %d' % h)
+    with open(os.path.join(out, 'lsw1_hint_map.h'), 'w') as f:   # read by src/lsw1_hud.c (#include ../build/lsw1/...)
+        f.write('/* generated by tools/lsw1_install.py: {LSW1 hint text id, installed text id} */' + chr(10) +
+                '#define L1_HINT_MAP_ROWS ' + ''.join('{%d,%d},' % (h, n) for h, n in sorted(hint_map.items())) + chr(10))
```
- Without the header, `l1_hint_show` does nothing.
- The install must run again (step 4) before the build. The SetHint ids inside the .scp files change with it.

Vehicle agent:
- Gunship_B: call `l1_hud_countdown(45 - t, active)` from `lsw1_a266_hud` (include `lsw1_hud.h`).
- PodRace_B / Dogfight_A hints: `l1_hint_show(0x27e, 0)` / `l1_hint_show(0x26a, 0)` once, when the level clock ≥ 3 s,
  under their LSW1 conditions (0x2e2ab0, 0x2d9658).

---------------------------------------------------------------------------------------------------------------------
## 4. Memory-only test plan (no button presses; 1080p)

**Setup.**
- `A = *0x25c4a0`, gp = 0x262868.
- Blob symbol addresses come from `work/inject/out_lsw1/blob_symbols.txt`.
- Warp to Jedi_B and wait for NEXT_LEVEL == -1.

**H0. Hearts** (diff B):
1. In Kamino_E, teleport next to Jango and write 1.0 to the ShowHearts handle +0x28.
2. Pass: `*0x25cf80 == 0xbdcccccd`; the frame counter `*0x382170` keeps rising for 30 s; dt `*0x25de28` stays ~1/30.
3. Write Jango hp +0xf35 = 1 and confirm it keeps running.
4. Repeat in Cruiser_C (DookuFight) and Grievous_A.

**J1. Points.**
- After load, `jb_ngp` is 1..256 (LSW1 count unknown; with no nav check it can only be ≥ LSW1's).
- Each point i satisfies 9 < x² + z² < 64 (+ 1 for ring points).
- Ring points have flags & 2 and `link` → a centre.
- Dump `jb_gp_` once; the values are reproducible run to run (fixed seed). Use them as the reference.

**J2. Streaming.**
- Read `jb_gp_[i].chr` for all i. Nonzero only for points within about 1.5 of the view sides.
  - Check with planes `0x3838b8/0x3838d0`: `(p - P)·n > -1.5` for both.
- Teleport player 1 to (0, y, 7) facing away. Points behind get culled within 1 frame:
  - chr → 0;
  - their pos becomes the char's last pos.
- Char types:
  - centre points = id of "bob";
  - story: exactly one Luminara and one Shaak Ti ring char after init;
  - the rest are Geonosian / BattleDroid_Geonosian.

**J3. Ignore mask.**
- With `jb_t` ≥ 4 and phase ≠ 7, teleport player 1 to radius 10. `jb_mask_lo` gets bit `*(p1+0x29d)`.
- Every live generic char's +0xda0 has that bit (sticky).

**J4. P4/P5.**
1. Write PhaseComplete = 1 in P1, P2 and P3, after killing the objectives (hp +0xf35 = 0 on `jb_o[k].chr`).
2. In state 0, `jb_t` goes to 3.0, then `jb_phase` = 4.
3. `jb_objtype[0..5]` all equal l1_type_id("BattleDroid_Security"). Six points have flags & 8 and that type.
4. With no kills for 5.0 s, exactly one point gets flags | 0x10. Its char's +0x3e4 = 0 and +0x378 = player 1.
5. Kill an objective char (+0xf35 = 0). One `jb_killed` slot = 1 and `jb_hunt_t` resets to 0.
6. When all six are 1: state 2, then 0.1 s, then 3 s, then phase 5: three Security + three SuperBattleDroid.
7. After 6 kills: phase 7.

**J5. P7.**
- `jb_jango` ≠ 0 once Jango spawns.
- hp 0 ends: story goes to NEXT_LEVEL 263 after 0.1 s; free play ends the level.

**J6. Restrain.**
- Free play: `jb_resc[i]` is spawned at the shown part; its pos = part pos + offset.
- Write RestrainPadme +0x28 = 1.0: Padme's +0x6c is pinned each frame (write a different pos and it snaps back);
  +0x28a = 0x6000.

**J7. Minikit 9.**
- Read column_01's def `*(obj+0x40)`: +4 is one of 0x10..0x200 and the s16 at +10 = idx.
- Read the stack record `*(A+0x804) + idx*0x14`.
- Force-complete the columns in order. `*(0x387df0+9)` (GAMEL1_revealed[9]) becomes 1 exactly when the +8/+0xa0 chain equals 04,03,02,01.

**J8. HUD.**
- No visual check. While `jb_state` == 1, put a breakpoint/counter on 0x13fd9c: it is called once per frame with n = 7
  (P1), then 1 after the 7 die, then 6 (P4/P5).
- In P7, 0x13fc14 is called with `jb_jango`. No hang for 30 s (frame counter rising).

**I1. Icons.**
- In Retake_G, write TotalGuards = 3 and GuardsToRescue = 1. 0x13fd9c is called with n = 3; done = {0,1,1}.
- Kashyyyk_A: the same, cap 3.

**H1. Hints** (after G + F):
1. `build/lsw1/lsw1_hint_map.h` exists and lists 0x275, 0x26a, 0x27e and the scripted ids, all < 1550.
2. In Gungan_B story, teleport Jar Jar into trigger JarJarHint (the char slot bit in trigger +0x30).
3. `*0x25c6fc` = &l1h_recs[k] and `l1h_recs[k].id` = map[629].
4. `*0x25e1a8` passes 10.0, then `*0x25c6fc` = 0 (expired).
5. Free a column (obstacle done): the hint is cancelled and `l1h_shown[k]` = 1.
6. Scripted hint: trigger Negotiations_A `Grill_Hint`. `*0x25c6fc`'s s16 equals the remapped id.

**C1. Countdown.** Call it in Gunship_B (vehicle agent) and check that 0xc76a8 is reached once per frame while the HUD
gate is up.

---------------------------------------------------------------------------------------------------------------------
## 5. Open questions / UNVERIFIED

1. **Nav validity of points (0x20f038).** If off-nav points spawn droids that stand still or fall: port 0x20f038 on PSP
   nav (cells at nav+0x7c, test 0xd8a20). Alternatively accept only points for which a spawned char ends up with a nav
   location (char +0x2b8 nav struct +0x13c ≠ 0); test by reading those for the chars after J2.
2. **Generic locator info zeroed.** gen_bdroids uses GotLocator / GoToLocator. Check that generic chars walk to their
   point (LocatorRange; char +0x6c moves toward `jb_gp_[i].loc + 0x10`).
3. **[S] offsets** to confirm by reads:
   - AI target +4 → +0xc0: nonzero while fighting.
   - +0xf08 look / +0xdd0 & 0x2000: differ between bob chars.
   - +0xdcc 0x08000000 on P1-3 chars.
   - def+4 & 0x80000.
   - 0x15c50 returns the pillar part position: compare with the pillar's visible spot via teleport.
4. **Story Luminara / Shaak Ti** are also in the PSP story party (.txt `player` list). LSW1 spawns them once as AI ring
   chars in story; on the PSP that may duplicate them. **the owner's call** whether to keep it (faithful) or skip them when
   they are in the party.
5. **Countdown colour** (0xff, 0x00, 0xff as passed) and the text draw equivalence 0xc76a8 ≙ 0x1f2ce0 [S].
6. **Sine precision.** PSP sin/cos (polynomial) vs the LSW1 table moves ring and point positions by less than 1e-5. No
   gameplay effect.

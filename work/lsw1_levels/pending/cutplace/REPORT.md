# Podrace death cuts (podexplode / outoftime): where LSW1 places them, and how to match it on PSP

Static analysis only (no emulator, no build). Sources: `work/dump_lsw1/*.c`, `work/lsw1_SLUS_210.83.elf` (own capstone
disassembly where Ghidra dropped code), `work/dump_psp`, `work/asm_psp`, BOOT.BIN.

## (a) What LSW1 does  -- DETERMINED

**The cut is not played at the origin and not at the player. The cut start function hard-codes a fixed world position
+ yaw per podrace area for cuts 0x1e/0x1f and installs it as the cut instance's origin matrix.**

### Evidence
1. Death code `FUN_0025abb8` (dump line 180-199): level type 3 (`level+0x19c == 3`, podrace) picks
   `lVar8 = 0x1e; if (DAT_0036cc50 != 0) lVar8 = 0x1f;` then `FUN_002ae670(lVar8)` (just sets `DAT_0036a028`);
   `FUN_002ae740` later calls `FUN_002adf00()` (start cut) with it. No position is passed.
2. Start cut `FUN_002adf00` (rec = area cut slot `puVar11`, `+4` instance, `+8` static cut record):
   ```
   sVar3 = *(short *)(*(int *)(puVar11 + 8) + 10);          // record +0xa = "rotate=" from the .txt
   if (sVar3 == 0) {
     if (iVar12 - 0x1eU < 2) {                               // cut 0x1e podexplode / 0x1f outoftime
       if (*(int *)(PTR_DAT_003671a4 + 0x198) == 0x1d) { uVar6 = DAT_0036a054; uVar10 = 0x36a048; }
       else if (... == 0x1b)                            { uVar6 = DAT_0036a064; uVar10 = 0x36a058; }
       else                                             { uVar6 = DAT_0036a074; uVar10 = 0x36a068; }
       FUN_0010c0b0(auStack_c0,(int)(uVar6 << 0x10) / 0x168 & 0xffff);   // matrix = rotation Y (degrees -> 1/65536 turn)
       FUN_0010c1c0(auStack_c0,uVar10);                                   // matrix translation += vec3
       ... FUN_001773e8(inst, auStack_c0);                                // set cut origin
   ```
   (asm 0x2adf94-0x2ae080 confirms: `lhu` of the angle at 0x36a054/64/74, `div 0x168`, `jal 0x10c0b0`, `jal 0x10c1c0`,
   `jal 0x1773e8`.) The same block handles cut 0x3a `ep2_gunshipcavalry_explode` (area 0x4c: 0x36a078/84, else
   0x36a088/94).
3. Table values read from the ELF (.data 0x36a048..0x36a077), area ids per `port_podrace.md` (B = 27, C = 28, A = 29;
   cross-checked by `FUN_00250a88`'s A->B lap door test `target 0x1b && area 0x1d`):

   | LSW1 area | PSP area | position (x, y, z) | yaw |
   |---|---|---|---|
   | 0x1d PodRace_A | 226 | (350.0, 0.25, -15.0) | 0 deg (0x0000) |
   | 0x1b PodRace_B | 224 | (138.0, 0.15, 178.0) | 90 deg (0x4000) |
   | other = 0x1c PodRace_C | 225 | (140.0, -7.2, 52.0) | 90 deg (0x4000) |

   Raw: 0x36a048 `43af0000 3e800000 c1700000`, angle u16 @0x36a054 = 0; 0x36a058 `430a0000 3e19999a 43320000`,
   @0x36a064 = 0x5a; 0x36a068 `430c0000 c0e66666 42500000`, @0x36a074 = 0x5a.
   Plausibility: nearest rival-spline point (.fsp) is 2.7 units away in B (y 0.66), 4.4 in C (y -7.02); in A the
   point is 64 units to the side of the splines but at track height (0.25 vs 0.29).
4. `FUN_0010c0b0(m, a)`: `m[0]=m[10]=cos(a); m[8]=sin(a); m[2]=-sin(a); m[5]=m[15]=1`, rest 0.
   `FUN_0010c1c0(m, v)`: `m[12..14] += v`.
5. `FUN_001773e8(inst, mtx)`: `*(inst+0x84) |= 0x80;` copies 0x40 bytes to `inst+0x18`; `FUN_001778c0(inst, inst+0x18)`
   (bbox centre -> `inst+0x5c`, transformed by the matrix).
6. Readers of flag 0x80 / `inst+0x18`: cut camera `FUN_00174df8` line 147 `FUN_0010ada0(0x478bb0,0x478bb0,param_2 + 0x18)`;
   rigid objects/locators `FUN_00176338`, `FUN_00176600`, `FUN_00178128` (`FUN_0010ada0(m,m,inst+0x18)`); characters
   `FUN_00177c00` (passes `inst+0x18` to `FUN_00177750`); visibility `FUN_00173c38`. So camera, actors, props and
   effect locators all move with the origin.

### The .txt keywords (table at 0x369eec, 12 bytes: type, name, handler; handlers write record `DAT_00573de0`)
- `draw_world` 0x2ab730: `record+0x3c |= 4`. Copied to `DAT_00573e10` by `FUN_002ad060`. Used in `FUN_002add80`
  (`if ((DAT_00573e10 != 0) && level+0x1c0 != 0)` -> updates the level scene) and `FUN_00232c80` line 160 (draws the
  level scene `FUN_001482d0(level+0x1c0)`), `FUN_002243b0` line 23. Meaning: the level world is updated and drawn
  during the cut (a cut with static flag 2 and no draw_world shows only its own geometry).
- `new_mode` 0x2ab880: `record+0x3c |= 0x4000`. At cut end (`FUN_002ad198`): `DAT_00345d90 = 1; DAT_0035fc8c = DAT_00547f48;`
  = go to the restart area (this is LSW1's own area restart after the death cut).
- `rotate=` 0x2ab928: `record+0xa = deg * 65536 / 360` -> rotation-only origin (first branch of 0x2adf00).
- `translate` 0x2ab718: `record+0x3c |= 8` -> origin = translation (0, slot*100 + 1000, 0) (`FUN_00177388`).
- `fpsec=` -> `record+0xc`. Static record (0x36a0d0 + id*0x40, name at +0): podexplode/outoftime flags = 3,
  rotate = 0, music 0x8c / none (0xffff).

### Q2: the .cut file
No placement in the file. Header: version 2, frame count (+8: 50.0 outoftime, 77.0 podexplode), section pointers;
bbox pointer (+0x20) is 0 in all six podrace cuts checked. Only names in outoftime: `Anakin_Boy`, `AnakinsPod`
(podexplode adds effects `BIGREDSPARKS`, `SMOKE4`). The animation is authored at the origin; placement is purely the
ELF table above. mushroom0 / sebulba / tuskenraiders have rotate = 0, no `translate`, and are not ids 0x1e/0x1f/0x3a,
so they get no origin: they play at their authored (track) coordinates.

## (b) What the PSP engine offers
- The cut instance keeps the identical mechanism: flag `inst+0x88 & 0x80`, origin matrix at `inst+0x18` (same offset
  as LSW1). Readers: camera `FUN_00046870` line 208 (`FUN_0000ccbc(m,m,param_2 + 0x18)` then copy to `DAT_002ef330`),
  rigid objects `FUN_00045cd0` / `FUN_00048afc` / `FUN_00049890`, characters `FUN_00049b68` (passes `param_2 + 0x18`
  to `FUN_0004893c`), visibility `FUN_00044b10` (`uVar1 & 0x80` -> uses `param_1 + 0x18`).
- Centre helper `FUN_0004b1c0(inst, mtx)` = LSW1 `FUN_001778c0` (writes `inst+0x60..0x68`).
- The setters (LSW1 0x1773e8 / 0x177388) do not exist on PSP: no code in asm_psp ORs 0x80 into `+0x88`.
  The PSP start function `FUN_0019e498` (= LSW1 0x2adf00) has no rotate / per-cut placement block at all, and the PSP
  keyword table (0x255488..) has no `rotate=`. So LSW2 PSP itself always plays cuts at authored coordinates.
- PSP record flags (`rec+0x48`, default 3 in `FUN_0019f4b8`): bit 2 = world drawn (`FUN_0019ed1c` line 29,
  `FUN_000f4c3c`), cleared by `world_draw_off` (0x19f064); `new_mode` = 0x1000 (0x19f160); `translate` = 4.
  So PSP draws the world by default = LSW1 `draw_world`; the installer dropping `draw_world` loses nothing.
- Reset `FUN_0004ba8c` (called by 0x19e498) masks `+0x88` with 0xffffeff8: it does not clear 0x80 or the matrix.

## (c) Recommended change (file `work/lsw1_levels/src/lsw1_pod.c`)
In `death_tick`, before `cut_play(area, g_death_cut)` (or inside a `cut_place()` helper called from there), for the
death cut only:
```
rec  = GAMEL1_cut_find(area, g_death_cut);  inst = *(u8 **)(rec + 4);
m = identity;  a = (area id == A_A) ? 0 : 0x4000;
m[0] = m[10] = p_cos(a);  m[8] = p_sin(a);  m[2] = -p_sin(a);  m[5] = m[15] = 1;
m[12..14] = A_A: (350.0, 0.25, -15.0)   A_B: (138.0, 0.15, 178.0)   else (A_C): (140.0, -7.2, 52.0)
copy 16 floats to inst + 0x18;  *(u32 *)(inst + 0x88) |= 0x80;  call 0x4b1c0(inst, inst + 0x18)
```
1. Values and the per-area rule: VERIFIED-BY-CODE (LSW1 0x2adf00 + ELF data).
2. PSP fields `inst+0x18` matrix, `inst+0x88 |= 0x80`, helper 0x4b1c0(inst, mtx): VERIFIED-BY-CODE (PSP readers
   listed in (b) mirror the LSW1 ones one for one).
3. Setting them before `GAMEL1_play_cut` survives the queued start (0x19e7bc -> 0x19e848 -> 0x19e498 -> 0x4ba8c):
   VERIFIED-BY-CODE for the reset; UNVERIFIED that `rec+4` (instance) is already non-null at that moment for these two
   cuts (0x19e498 returns 0 without an instance, and the port already sees them play, so it very likely is).
4. Matrix layout / multiply order identical on PSP (`FUN_0000ccbc(out, a, origin)` vs LSW1 `FUN_0010ada0`), translation
   at +0x30 (`FUN_0000c2b0`): VERIFIED-BY-CODE by call shape; the internals of 0xccbc were not read (UNVERIFIED detail).
   Note `GAMEP_mtx_roty_fn` 0xc924 is a post-multiply, not LSW1's "set rotation" 0x10c0b0: fill the matrix by hand.
5. Installer (`LSW1-PSP/tools/install_lsw1_levels.py` line 496): dropping `draw_world` is correct (PSP default), and
   `new_mode` is kept and exists on PSP. No installer change needed for these cuts: VERIFIED-BY-CODE.
6. The port restarts the area itself (`death_cut_over` -> `GAMEP_restart`); LSW1 does it through `new_mode`
   (`DAT_0035fc8c = DAT_00547f48`). What PSP does with flag 0x1000 at cut end was not traced: UNVERIFIED, unchanged.

Side findings (same mechanism, other levels):
- `ep2_gunshipcavalry_explode` (cut 0x3a, vehicle death `level+0x19c == 10`): area 0x4c -> (10, -1, -20) yaw 0, other
  area -> (0, -1, -150) yaw 0. Needs the same origin on PSP.
- `ep3_generalgrievous_outro.txt` has `rotate=90` (the only .txt using it; no static record has rotate or flag 8).
  PSP has no `rotate=` keyword, so this cut also needs a rotation-only origin (yaw 0x4000) set by the port.

## (d) Needs an emulator run
- Memory check during a podrace death: `inst+0x88 & 0x80` set, `inst+0x18..0x57` = the matrix, and the render camera
  matrix `GAMEP_cam_mtx` (0x2dbda0) translation near the table position (e.g. B: about (138, 0.3, 178) instead of
  (-0.2, 0.2, 0.7)).
- That `rec+4` is non-null when `death_tick` fires (item 3).
- Yaw sign: PSP sin/cos helpers vs LSW1's table give the same handedness is assumed from the shared nu2 maths; the
  camera position check above also settles it (a wrong sign would mirror the offset of the camera from the origin).

# LSW1-in-LSW2 PSP port: completion checklist (started 2026-12-08)

Legend: [x] done and verified, [~] done, not verified in game, [ ] open.

## Rendering
- [x] Parallax skies scaled to LSW2 size (15 scenes); seen on screen in podrace B only
- [x] Guard-band clipper: converted meshes carry strip slots + spheres, t48 = 7 (engine clipper 0x3404c..0x3e51c);
      podrace B floor intact at two former hole spots; all 94 scenes validate; 51/52 areas load (kamino_c: see below)
- [ ] Clipper limits never measured in a worst view (0x200 swapped records per frame, render stream 0x100000): hang
      on overflow. High-water seen so far 0xdbd8.
- [ ] Sprites / billboards (pending/sprites/l1sprites.c + hooks): written, never built
- [ ] Character winding flips (106), LOD distance switching (geom.py draws the max-detail member)
- [ ] refine.py is off by default; delete or keep as a tool once the clipper has had a full playthrough

## Cutscenes
- [x] Podrace death cuts (podexplode / outoftime) at LSW1's fixed per-area origin; camera position checked in B
- [ ] Same origin block for ep2_gunshipcavalry_explode (cut 0x3a): area 0x4c (10, -1, -20), others (0, -1, -150), yaw 0
- [ ] ep3_generalgrievous_outro has rotate=90 (PSP has no such keyword): yaw 0x4000 origin
- [ ] `translate` keyword (origin (0, slot*100+1000, 0)): which LSW1 cuts use it, and does the PSP handle it?

## Podrace
- [x] Speed, wall-hit crash, death / restart cycle (B, C, A), music cues
- [ ] Full race B -> C -> A x3 laps -> outro never completed
- [ ] 14 UNVERIFIED markers in lsw1_pod.c (rival drift 445, mush_tick frustum test, bank sign, pace +0x1a0...)

## Ported area code (in src, mostly unverified in game)
- [ ] lsw1_vehicle.c (4 markers), lsw1_setpiece.c (4), lsw1_cmds2.c (4), lsw1_jedib.c (2), lsw1_cmds.c (1)
- [ ] l1gloss.c: header still says NOT BUILT / NOT TESTED (it is in src: check and correct)
- [ ] Vent head-turn, unused L1GLOSS_SCENE_ONLY, warp crash 0x8835d44

## Levels
- [ ] kamino_c: first load after kamino_a leaves the area within 300 frames (ok on an immediate retry)
- [ ] Full progression test of all 18 LSW1 levels (endings 16/16 passed earlier, before today's scene changes)
- [ ] 366 LSW1-only SFX names not in LSW2's audio.cfg (PORT_NOTES line 520): still true?

## LSW2 side / regressions
- [ ] Cantina bounty hunter missions (Han and Greedo at the table)
- [ ] Bridge / walkway route to Dexter's Diner
- [ ] Ad hoc co-op fixes and features
- [ ] Full LSW2 progression smoke test

## Packaging
- [ ] tools/mkiso.py wired into full_build.py / Setup.exe (untested; leftover unused `ptab`)
- [ ] Release deltas regenerated, Setup.exe built, ISO produced through the installer and verified (mkiso verify)
- [ ] PSP-1000 memory model test (mem_model.py with ptest1000.ini); scene heap top is 0x25c0fc? (inferred)
- [ ] Sync today's commits to the private GitHub repo through the scrubbed-history path

## Test tooling notes
- Window capture only (work/lsw1_levels/build/test/wincap.py); PPSSPP's own screenshot is not to be used.
- A second debugger attach after the launching script exits currently fails: probe from the launching script.

# Project notes

## How to place a custom object in a level (worked example: Endor A walkway in the Cantina hub, 2026-12-07)

The Endor A wooden walkway (`bridge_01`) sits at the north-east tip of the Cantina island (hub area 176,
`levels\map\map\map.*`), at x 67.75..69.63, z -2.09..-1.21, deck top y 0.001. You can walk on it. Its door
`door_bridge` (x 68.10) loads free-play Mos Eisley A. **It is visible**, and the route test passes.
An object needs three separate pieces of data:

| what | file | tool |
|---|---|---|
| collision (walkable deck) | `map.ter` | `work\diner\tools\add_bridge.py` |
| door / loading zone | `map.psc` (NTBL + SST0 spline) + `map.txt` (door line) | `work\diner\tools\add_bridge.py` |
| visible mesh | `map.psc` (TST0 + MS00 + DISP) | `work\diner\tools\add_walkway_inst.py` |

### Run order
1. `add_bridge.py <map.psc> <map.ter> <map.txt> <out dir> [--x --z --len --width --yaw]`
   → collision deck, door spline and door line (output used here: `work\diner\build\bridge5\`).
2. `add_walkway_inst.py <bridge5\map.psc> <endorbattle_a.psc> <out map.psc> --ter <bridge5\map.ter> [--x 67.75 --z -1.65 --yaw 0 --length 1.88 --inst 257]`
   → visible mesh. The floor height is read from the .ter.
3. `verify_walkway_inst.py <in map.psc> <out map.psc>` → must print `ALL CHECKS PASSED` (29 checks).
4. Archive: `tools\venv\Scripts\python.exe tools\ttdat.py replace <base pspdat.dat> <out pspdat.dat> <mods dir>`.
   The mods dir mirrors the archive paths (`levels\map\map\map.psc`). Then `ttdat.py verify <out> <mods dir>`.
   Base used: `work\diner\build\pspdat_C_walkway_v7.dat`, result `work\diner\build\pspdat_walkway_vis_v8.dat`
   (sha1 04d0614b...). That result is installed in `work\testgame\LSW2_Diner_route`.
5. Test on a COPY of a test game folder, at normal emulator speed:
   - `work\diner\test\route\walkshot.py <game> <out>`: screenshots on the tip and the deck, ~70 s
   - `work\diner\test\route\route.py <game> <out>`: New Game → walkway door → Mos Eisley → Diner, ~90 s
   - `work\diner\tools\bhmenu_shot.py <game> <out>`: Cantina + BH menu still OK, ~70 s

Source inputs and results of this run: `work\diner\walkway_vis\` (in\, out\, shots_*, route_V1\, bh_V1\).

### .ter (collision) rules
- Header u32 @0 is a **halfword** offset (x2) to the group directory / platform table. If you insert bytes in front
  of it, move the word, or the game reads the table at the wrong offset. Seen as: players invisible after New Game.
- The group directory has one 0x34-byte entry per data block: size @4, pos @8, type @0x14 (0 static, 1 platform,
  2 MARK). The loader (BOOT 0x55874) only loads data listed there. Appending a group without an entry does nothing.
  Working method: add the new quads as a node of the nearest static group and grow that entry's size.
- Walkable quads: 100 bytes (bbox, 4 vertices, 2 normals, flags). Flat floor flags 0x30000, like the island floor.

### Door / trigger rules
- `1_way` doors fire only when you cross from the plane normal's negative side to its positive side
  (BOOT 0x12debc). The point order sets the direction: reverse the points if the door never fires.
- A door whose target is another LEVEL is ignored until that level is unlocked. So the walkway door says
  `level="map"`, and `fr_mode.c` catches `door_bridge` by name.

### DISP (render) rules — what makes a mesh visible
- The DISP master list is a GE display list of 8-byte records
  `{type, b1, rel>>24, base, rel lo24 (3 bytes), gecmd}`. Pointers are relative to the record. The loader
  (BOOT 0x30970) makes them absolute, from the header (s0+8 = list, s0+4 = count) up to the `0x8e` end record.
  Records after the 0x8e are not converted.
- Material group chain: per material a block `[85 87 87 80 8b {83 82}*]`, and the group ends with an `84` (RET).
  - `85`: skip jump to the next block. The engine arms or disarms it every frame (material used or not).
  - `80`: CALL the material (cross-chunk pointer into MS00).
  - `8b`: a jump the engine fills only when visible instances queued draws for that material.
  - `83`/`82`: NOP anchors (matrix list / mesh). The engine finds them **by record index** through the
    instance tables and emits the real draws itself.
  - `90`/`8f` pairs are another anchor kind (22 in the hub, special objects).
- **Hand-made `[80 83 82]` BASE+CALL draws run but draw nothing** (proved by DIAG_BREAK in add_bridge_mesh.py:
  their jump-back as JUMP 0 turns the Cantina black). Most hub objects (1161 of 1427) are specials, whose matrices
  the engine rewrites every frame. A fixed-matrix copy does not draw in the right place.
- **What works:** draw the new meshes as extra parts of an existing STATIC instance whose matrix is identity.
  Hub instance 257 is the island tip, with 4 parts, float world-space meshes, and bounds that cover the walkway.
  Then the engine draws them itself:
  1. Re-encode the meshes with float positions in world space (vtype pos bits 2→3, normals rotated). Header 0x24
     bytes with the radius at +0xc, then the vertices, then the GE list. VADDR is relative to the origin word.
  2. Add 3 materials (MS00 +3, TST0 +3 textures), put them at the end of the last material group (group +0x20 =
     count | first<<16), and add 3 full blocks `[85 87 87 80 8b 83 82]` in front of that group's `84` RET.
     The 83 points to the host's matrix list. The previous last block's `85` now skips to the first new block.
     New material structs (0x44 bytes) point +0xc at the new 85 and +0x18 at the new 8b; matptrs table +3.
  3. Inserting records shifts every later record index by +21. So the master list is rebuilt at the END of DISP
     (the old area is reused for the meshes) and every reference is remapped:
     - header +8 (list pointer) and +4 (count)
     - group first-record pointers (+4)
     - material struct +0xc / +0x18 (642 pointers in the hub)
     - record targets inside the list (85 skips)
     - **every u32 in recarr**: these are record indices, both draw records and the private matrix records of
       empty instances

     A scan found nothing else that points into the list.
  4. Host instance: insttab entry count 4→7, nparts[host] 4→7. Its runs in recarr/matarr grow by 3 (both arrays
     rebuilt at the end of DISP, every instance entry re-pointed), and starts[] of later instances get +3.
  5. BNDS is untouched (the host's bounds already cover the walkway). Cross-chunk pointers (0x80 → MS00,
     special names → NTBL) are recomputed from final file positions.
- LSW1-PSP `tools\gen_disp.py` `_gen_core` shows how a whole DISP is laid out (instance tables, runtime tables,
  material structs, specials). Use it as the reference for any new instance registration.

### Pitfalls seen
- `add_bridge_mesh.py --in-group` (material range grown with no real blocks in the chain): the game hangs at load.
- A `8b` record that runs every frame with no engine-filled target is `BASE 0 + JUMP 0`: black screen.
- add_bridge.py's SST0 growth left a +96 byte shift in DISP cross-chunk pointers. Both mesh tools detect and repair it.
- PPSSPP screenshots right after a teleport can show the camera mid-move (e.g. a dark sky band at the tip).
  Take a few frames later before judging.
- Hub test boots: one no-mesh build once hung before the title (pc 0x08220e00). A retry booted normally.
- Tools now live in `work\diner\tools\` (add_walkway_inst.py, verify_walkway_inst.py, bhmenu_shot.py), wired into
  `work\diner\README.md` run order step 2 in place of add_bridge_mesh.py. Rebuilding the archive with the full recipe
  (`add_files.py` on the BH release pspdat + pairs_chars + fr3\pairs_fr + walkway pairs + pairs_diner) gives sha1
  a548c77f..., whose 8908 files are byte-identical to pspdat_walkway_vis_v8.dat (04d0614b). The archive layout differs
  only because v8 was made by `ttdat.py replace` on top of v7.

## Current state (2026-12-07, end of the walkway session)
- Playable build: `work\testgame\LSW2_Diner_route` (walkway visible, play-tested by the owner).
- Open items: Dexter/WA-7 empty model slots (do not appear); Diner → Cantina return + stud hand-back; saving inside
  free roam untested; persistent stud total address unknown.
- `fr_diner_enter()` (`work\diner\src\fr_mode.h`) exists for a direct Diner entry from LSW1 levels; built in
  `work\inject\out_diner_fp8`, not emulator-tested yet. Details: `work\diner\test\results.md` "Current state".

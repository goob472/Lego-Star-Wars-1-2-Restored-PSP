# Dexter's Diner route: single-player test build (2026-12-07)

## Current state (2026-12-07 ~14:50, end of the walkway session)
- **Playable build: `work\testgame\LSW2_Diner_route`** (EBOOT 295f434c = `work\inject\out_diner_fp7`, pspdat 04d0614b =
  `work\diner\build\pspdat_walkway_vis_v8.dat`). the owner play-tested it: walkway visible ("looks good").
- **Walkway VISIBLE** (`tools\add_walkway_inst.py` / `verify_walkway_inst.py`; how-to in `PROJECT_NOTES.md` at the project
  root): 3 Endor meshes drawn as extra parts of the island-tip instance 257. Route test passed at normal speed (Cantina,
  deck collision, door_bridge, Mos Eisley A/D, Falcon, Diner), BH menu opens. Shots `walkway_vis\shots_route\`, `route_V1\`.
  Full-recipe archive `build\pspdat_walkway_vis_v8_recipe.dat` (a548c77f) has the same 8908 files byte for byte.
- **`fr_diner_enter()`** (new, `src\fr_mode.h`): enter FR and load the Diner (area 59) directly from a non-hub area, for
  the LSW1-levels thread. Built into `work\inject\out_diner_fp8` (EBOOT 230f6d6b; same flags as fp7:
  `BH_EXTRA_CFLAGS="-DDINER_TERLIST=400 -DDINER_PLATFORMS=144"`, which reproduces fp7 byte for byte from the old source).
  Compile + inject checks only ("RESULT: all checks passed"); NOT tested in the emulator; nothing calls it yet (the linker
  drops it until a caller exists). Not installed in any test folder.
- **Open items:** Dexter/WA-7 do not appear (their model slots charsys+0x1c are 0xffff); Diner -> Cantina return route
  and handing the FR stud total back to the Cantina; saving inside free roam is untested; the persistent stud total
  address is unknown (so `fr_diner_enter` from an LSW1 level end carries only that level's studs unless the Status
  screen banked them first).

## Later additions 2026-12-07 (~14:00-15:15)
Route folder `work\testgame\LSW2_Diner_route`: EBOOT 295f434c (`work\inject\out_diner_fp7`), pspdat 3bebc0d8
(`work\diner\build\pspdat_C_walkway_v7.dat`). All tests at normal speed with `route\route.py` (env STUDTEST,
VISIT_C, DEXCHK, CTOR_BP, DINER_STAY_FRAMES).
- **Studs (the owner: straight to total, like the Cantina):** the Cantina total IS each player's counter (char +0x744),
  carried in 0x3707d0 when leaving (000fa314); 00101098 restores it only within the same level, else 0, and the Status
  screen normally adds level studs back. FR8 (`wrap 0x12fb78 -,fr_studinit_post`) sets the first FR area's counters to
  the carried Cantina value right after that init, once; Mos Eisley A-E and the Diner are level 2, so the game's own
  carry keeps the running total. Tested: Cantina 500 -> Mos A 500, +700 -> 1200; 1234 in D -> 1234 in the Diner.
  0x383880/84 is NOT the total (special mode, flag 0x25c060); an earlier banking into it was wrong and is removed.
  TODO with the return route: give the FR total back to the Cantina (else the Cantina init resets it).
  NOT TESTED YET: saving from inside free-roam stores the live total (no save point tested there).
- **Cutscenes:** crawl skipped (FR4); the walkway goes straight to area A (the story's MosEisley_Intro area never
  loads; area A has no cutscene entries); area C's only story cutscene (moseisley_midtro, Obi-Wan/Chewie) is removed
  in an FR copy of area C (make_fr_data.py, `levels\episode_iv\moseisley_fr\moseisley_c\`), fr_mode.c swaps area 22's
  path while FR is on; its level.scp only reacts once that cutscene finished. Falcon outro skipped (the owner).
- **Speed:** BH build vs walkway build, 20 s each at the Cantina spawn and the island tip, nothing else running:
  identical (full emulation speed in all 4). the owner's slowness was most likely the HD session's build + 2 emulators.
- **Walkway mesh:** `--in-group` hangs the game at load (dropped). Still not drawn in the default mode.

### Walkway mesh drawing (2026-12-07 ~15:30)
- Default mode: the 10 records [80 83 82] x 3 + jump are executed every frame (DIAG_BREAK=1: their jump-back made a
  JUMP 0 -> Cantina fully black) but draw nothing; DIAG_EXISTING=1 (part 0 = existing hub material 0 + mesh @0x77a00
  through the walkway matrix list) also draws nothing. `--in-group` hangs at boot (pc 0x880d8e4).
- Conclusion: hand-made draw records do not draw (most likely the engine fills each instance's matrix list per frame,
  2 buffered copies with the mesh bounds scale/centre; a static copy is not enough). Next: a real instance (BNDS + INID +
  instance tables like LSW1-PSP gen_disp.py _gen_core) or extra draws of an existing identity-matrix static instance;
  both need master-list record insertion with index fix-ups. Proposed as a separate focused job.
- Diagnostic switches in add_bridge_mesh.py: env DIAG_EXISTING, DIAG_BREAK, flag --hijack-special N (test only) (off by default; normal output unchanged).

- Special approach test (2026-12-07 ~16:00): `--debug-data-only --hijack-special 195` borrows the unreferenced
  special PSP_only_temp (instance 557, a dynamic special drawn from the trailing [83 82] list): its matrix = the
  walkway placement (engine fills the list as W = diag(half).M, T = cen.M + T_M, so M = the tool's A/t), its first 3
  anchor 0x82s -> the walkway meshes, cnt/nparts 3, BNDS = walkway bounds. Result: still NOTHING drawn on the deck
  (shots routeis_hijack). So even a real, engine-driven special at the walkway draws nothing: suspect visibility
  culling (PORT portal rooms: the special belongs to the Cantina interior), a special "active/visible" flag, or the
  engine's runtime matrix source. INID is an instance remap table, not rooms.
- Recommendation: a focused session with a GE frame dump (PPSSPP GE debugger) to see whether the walkway draw is
  submitted at all, and PORT decoding; or hijack an OUTDOOR special near the tip to test the portal theory first.

### Dexter / WA-7 (PAUSED by the owner, for a later thread)
- Models: FR7 (`hook 0x19d65c fr_residents_hook`) appends ids 240/241 to the level's resident lists while FR is on;
  in the Diner the list ends with 240, 241. Kept as is.
- They still do not appear. Live check in the Diner (DEXCHK): charsys (*0x25bec8) count = 242, but the model-slot table
  (charsys+0x1c, u16 per id) has **240 = 0xffff and 241 = 0xffff** (no model slot; e.g. id 16 = 0x13, 18 = 0x0,
  202 = 0x1). So the creature create 0xfa5d0 returns 0 silently. Cause 1 of the helper's list is confirmed:
  the resident ids are in the list but never get a model slot (the slot assignment may cap at the old 0xf0 range, or
  the resident list is consumed before our hook / only ids from the txt get slots). Next step: find where the slot
  table charsys+0x1c is filled from the resident list and why 240/241 are skipped (look for a 0xf0 bound there).
- Spawn path (helper, static): area start 0x1149cc -> (DAT_0025c2f8 & 1) 0x1ace60 -> 0xfab04 (spawn the .ai2 records)
  -> 0xfa5d0(charId, 1) (create; returns 0 if id > 0xef unpatched, slot == 0xffff, or pool full) -> 0xfad78 (place,
  0xf92d8). The creature constructor 0x1b45e8 is only for SCRIPTED spawns, so breaking there proves nothing.
  .ai2 loader 0xd49fc (via 0xd5614 from 0x12edf8): version 14, creatures at ai+0x10 (count) / ai+0x14 (0xa4 each).
  Char name -> id: 0x1ad810 (charsys+0x20 entries, stride 0x48, name at +0xc).
- The Diner's two creature records (from LSW1-PSP hub_creatures) parse correctly (helper: work\diner\dexter_dbg\p.py):
  Dexter/dexter/dexter at (-6.567, 0.01, 2.628), Waitress/waitress/wa7 at (-7.132, 0.01, 0.182), mask58 = 1,
  b84 = 1, scripts have no InActive state. No area-type / free-play / cutscene-flag gate differs from area 176.

## ROUTE WORKS 2026-12-07 ~14:00: walkway -> Mos Eisley (free play) -> Falcon -> Dexter's Diner
Test folder: `work\testgame\LSW2_Diner_route` (EBOOT e8b6adb5 = `work\inject\out_diner_fp3`, pspdat 209ba189 =
`work\diner\build\pspdat_C_walkway_v6.dat`, Diner music). Route test (harness, NORMAL speed, no fast-forward):
`work\diner\test\route\route.py <game> <outdir>` -> all steps OK, shots `route\run9\`.

Fixes (all found with the harness; details in the code comments):
1. Walkway collision: `.ter` u32 @0 = halfword offset of the GROUP DIRECTORY (0x34-byte entry per data block:
   size @4, pos @8, type @0x14 = 0 static / 1 platform / 2 MARK; loader BOOT 0x55874 walks data only through it).
   add_bridge.py appended a group with no entry -> never loaded. Now the deck is a node of the nearest static group
   (hub: 200) whose entry size grows; header word moves with the directory (bridge4/5).
2. Walkway door: 1_way doors fire only from the plane normal's negative to positive side (0x12debc): point order
   reversed. A door whose target is another LEVEL is ignored until that level is unlocked: level="map" now
   (fr_door_hook catches door_bridge by name).
3. Free play: setting only 0x25c330 crashes PPSSPP in the level (stock BH build too). fr_enter now does what the
   Free Play menu does (0x1542d8): GAME_party_setup(char1, char2, level, -1, 1) with the players' own chars
   (+0xf22), slot chars 0x3839f8, 0x25c114 = 2, 0x25c334 = 1, 0x25c330 = 1 (restored by fr_exit).
4. Level-folder swap removed: the game links areas to their level by the level folder AND name text; any other
   folder/name (moseisley_fr, episode_iv_fr\MosEisley, MosEisley_FR.txt) crashed PPSSPP ~4 s into the level.
5. Falcon -> Diner: in free play a door into a cutscene area (outro) ends the level via 0x118088 (-> Status 28).
   New hook FR6 0x1180b8 sets the next area to 59 while FR is on (no outro per the owner, no Status, no completion
   credit). Area 59's cutscene flag (record -4, 0x20) is cleared while FR is on. FR area D keeps the story
   door_finish_in target (make_fr_data.py; FR_FINISH_TO_DINER=1 restores the old direct target).
Open: Dexter/WA-7 residents (were only in the removed FR level txt), stud banking, intro/mid cutscene skips,
walkway mesh still not drawn (confirmed standing on it), speed comparison.
Harness: `tools\harness\splines.py`, `route\{route,probe,tergrid,doors,doorbp,loadwatch,warpwatch}.py`.

## FIX 2026-12-07 ~12:55: invisible characters (the owner: after New Game)
- Cause: `add_bridge.py` inserted the deck terrain group (224 bytes) in front of map.ter's tail but kept the header
  word, which is a HALFWORD offset to the platform table (0x346d0*2 = 0x68da0). The game read the platform table 224
  bytes early -> Leia/Antilles invisible after New Game and Load Game in EVERY Diner build (incl. the first one).
  My earlier "renders normally" boot checks only measured brightness and missed it.
- Bisect (harness, New Game, menu buttons only; shots in `variants
g_*`, `variantsis_*`): BH build OK; Diner, C, D
  (no char-table expansion, `NO_CHARS=1 sh work/diner/build_diner.sh`) and E (main output\ EBOOT 0eeedfcb + Diner
  data) invisible -> data. BH data + chars only / FR only / Diner only: OK; + hub bridge files: invisible; map.txt
  only / map.psc only: OK; **map.ter only: invisible**.
- Fix: add_bridge.py now moves the header word with the inserted bytes (0x346d0 -> 0x34740) and asserts the
  platform table is byte-identical at the new offset. Output `work\dineruildridge3\` (psc/txt and all three
  walkway psc files identical to bridge2; verify ALL CHECKS PASSED x3).
- Fixed archives `work\dineruild\pspdat_<variant>_fix.dat`; installed into LSW2_Diner_A_dataonly and
  LSW2_Diner_B_nodraws (in place) and a NEW folder **`work	estgame\LSW2_Diner_C_walkway_fix`** (pspdat d7a8f48e...).
  New Game check of C_fix: Leia + Antilles visible at the bar (`variants
g_C_fix`). `LSW2_Diner_C_walkway`, `_D_noChars`,
  `_E_mainEboot` still carry the broken map.ter (kept for comparison).

## Update 2026-12-07 ~12:15: music + walkway bisection builds (A / B / C)

Three test copies, all with the Diner music; they differ ONLY in the hub `levels\map\map\map.psc`
(same EBOOT 78d1e1be..., same everything else):

| folder (`work\testgame\`) | hub map.psc | pspdat sha1 | boot check |
|---|---|---|---|
| `LSW2_Diner_A_dataonly` | `--debug-data-only`: walkway textures/materials/meshes appended, master list untouched | c52bc421... | room + HUD render, no crash; BUT players invisible (map.ter bug, see FIX) |
| `LSW2_Diner_B_nodraws` | `--debug-no-new-draws`: the 10 new records present, GE commands NOP | 3068c97e... | room + HUD render, no crash; BUT players invisible (map.ter bug, see FIX) |
| `LSW2_Diner_C_walkway` | default: walkway drawn | c48ddfb4... | room + HUD render, no crash; BUT players invisible (map.ter bug, see FIX) |

Boot-check shots: `work\diner\test\variants\<A|B|C>\` (title, 4 Cantina shots, result.txt). Menu buttons only
(Load Game), no movement. All three: player spawned, Cantina brightness ~63 (the old black build was ~0). The walkway
is outside the Cantina, so these shots do not show whether it is VISIBLE: that is the owner's check (walk out to the island's
north-east tip, x 67.75 z -1.65). The other session's HD co-op emulators were open during the B/C runs (theirs, not touched).

### Walkway tool (fixed version from the coordinator, archive sha256 98c097f6... checked)
- `work\diner\tools\add_bridge_mesh.py` / `verify_bridge_mesh.py` replaced (old ones kept as `*.py.old`).
- Inputs: BH release hub (`work\diner\build\hub_in\`, extracted from `output\...\pspdat.dat` = stock map.psc/txt + the
  sitters' map.ter) and Endor A `endorbattle_a.psc`. `add_bridge.py` rerun -> `work\diner\build\bridge2\`
  (map.psc/ter/txt byte identical to the earlier run).
- `add_bridge_mesh.py` in each mode -> `bridge2\map_A_dataonly.psc`, `map_B_nodraws.psc`, `map_C_walkway.psc`;
  `verify_bridge_mesh.py` printed **ALL CHECKS PASSED** for all three (logs + pngs `bridge2\verify_*`).
- Archives: `work\diner\build\pspdat_<variant>.dat` = BH release pspdat + pairs_chars + pairs_fr +
  `bridge2\pairs_<variant>.txt` + pairs_diner (368 added, 19 replaced). Recipe check: the same command with the
  pre-music Diner files and the no-mesh hub reproduces the old `pspdat_nomesh.dat` exactly (sha1 595df8ab...).

### Music
- Downloaded (official, sha256 checked against the GitHub asset digests) into `tools\downloads\`:
  FFmpeg n9.1 win64 gpl (BtbN/FFmpeg-Builds, `ffmpeg\...\bin\ffmpeg.exe`) and atracdenc 0.2.3 (Windows zip + source).
- The official atracdenc.exe cannot be used as is: its ATRAC3plus encoder writes only OMA with fixed 2048-byte frames,
  while LSW2's streams and cutaudio.py need raw 744-byte frames (LSW1-PSP's "patched atracdenc", which is not on this
  PC). Rebuilt from the official 0.2.3 source with Zig in `tools\atracdenc_build\` (`build_zig.sh`): `AT3P_FRAMESZ`
  env (frame size), `--container raw`, and a plain WAV reader instead of Media Foundation. Output
  `tools\atracdenc_build\build\atracdenc.exe`.
- `cutaudio.py --music dexinside dexinside_ambience dexoutside dexoutside_ambience` (FFMPEG/ATRACDENC env) ->
  `LSW1-PSP\build\musicaudio\*.at3` (744-byte frames, 128 kbit/s). FFmpeg decodes all of them; length and loudness
  match the LSW1 VAG sources (DexInside 2:27, mean -23.4 dB vs -23.7 dB source).
- `diner_install.py` rerun: "music: 4 LSW1 tracks", same 351 files, DINER_TERLIST 400 / PLATFORMS 144 (unchanged, so
  the EBOOT was not rebuilt). music.txt gets DexInside/DexOutside (+ ambience) and two quiambpair lines; the Diner
  .txt gets `music="DexInside"` / `music_other="DexOutside"`. Pre-music output kept in `build\diner_before_music\`.
- The 4 streams are in each variant's `PSP_GAME\USRDIR\audio\_music\` (DexInside.at3, DexInside_Ambience.at3,
  DexOutside.at3, DexOutside_Ambience.at3), as `build\diner\audio_files.txt` lists.
- Not yet heard on the PSP decoder: the owner's Diner test is the first real check of the music.

---
(earlier notes below)

the owner asked not to drive the game with the harness. I built and boot-checked the copy and left the gameplay
tests to the owner.

## Test build to open in PPSSPP
`C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\testgame\LSW2_Diner`
(a copy of the BH release folder with the Diner EBOOT/BOOT.BIN and the Diner pspdat.dat. the owner's own folders and
output\ are untouched. PPSSPP shows "Extracted ISOs often don't work"; that warning is normal for these test folders.)

- EBOOT: `work\inject\out_diner` (sha1 78d1e1be...), `build_diner.sh` with `-DDINER_TERLIST=400 -DDINER_PLATFORMS=144`
  (the values diner_install.py printed): "RESULT: all checks passed", character count -> 242 at 19 sites.
- Data: `work\diner\build\pspdat_nomesh.dat` (sha1 595df8ab...) = BH release pspdat + chars + FR Mos Eisley + bridge
  deck/door + Diner (368 added, 19 replaced; all 387 files read back byte-identical).

## Boot check (no movement)
| build | result |
|---|---|
| Diner EBOOT + Diner data **with** the walkway mesh (`work\diner\build\pspdat.dat`) | boots to title, Load Game reaches the Cantina (player spawned, no crash), but **the screen stays fully black** in the Cantina (no HUD either), shots `boot_cantina_0..3.png` |
| Diner EBOOT + BH release data | Cantina renders normally (`isoA\`) |
| Diner EBOOT + Diner data **without** the walkway mesh (installed in the test folder) | Cantina renders normally (`isoB\`) |
| BH test build (baseline) | renders normally (`baseline\`) |

So the visible walkway mesh (`add_bridge_mesh.py` output, map_final.psc) breaks hub rendering. The deck, its
collision and the `door_bridge` load trigger come from add_bridge.py and are in the test build, but **the walkway is
invisible** in this build. The mesh needs fixing in the data tool. No game code was patched.
One boot of the no-mesh build hung before the title (pc 0x08220e00); the retry booted normally. Watch for it.

## Build notes
- LSW1-PSP extract done into `LSW1-PSP\work` (lsw1, lsw2psp from the BH pspdat, lsw2ps2 chars).
- Dexter: LSW2 PSP already ships `chars\Dexter\dexter.*` and a registry entry, but he is not in the 240-entry
  table. diner_chars.py stops on that "collision", so the new entry 240 points at LSW2's own Dexter files (no LSW2 slot
  touched). WA-7 is converted from LSW1 (`chars\wa7`).
- diner_install.py needed its `psc\` folder created and `build\lsw2_disc_audio.json` (it otherwise reads an ISO via pycdlib).
- **No Diner music**: `cutaudio.py --music` needs FFmpeg and atracdenc, which are not on this PC. diner_install added
  0 music tracks; the Diner will be silent or use the default music.
- The Endor A scene is `levels\episode_vi\endorbattle\endorbattle_a\endorbattle_a.psc`. This pspdat has only one hub
  copy (`levels\map\map\map.*`); there is no `levels\map\map.*`.

## What the owner should check
1. Cantina loads normally, BH features intact (menu, sitters, crowd).
2. Walkway at the island's north-east tip (deck from x 67.75 to about 69.6, z -1.65). It is **invisible in this build**:
   walk east off the north-east part of the tip. Is the deck walkable, and does stepping on it load Mos Eisley A with the same character(s)?
3. Mos Eisley: no stormtroopers/enemies; citizens, thieves and womp rats present; no minikits; no story crawl.
4. Area D: the Falcon hatch is open without the hangar fight, and entering loads Dexter's Diner (area 59).
5. Diner: geometry and textures (missing textures or black meshes?), Dexter and WA-7 (waitress) present, music (expected missing).
6. Any crash or hang: note where.

# Dexter's Diner route (Cantina -> Mos Eisley "free roam" -> Dexter's Diner)

Status 2026-12-07: code and data tools written; both Diner builds (release, debug) pass inject.py's checks. **Nothing has been run in PPSSPP yet**
(the owner: no test clients until the network fixes are done; then single-player first, co-op after).
Nothing here touches `output\`, `work\bh_src`, `work\net_src` or `build_bh.sh`.

## Current state (see test/results.md) (2026-12-07 ~14:50, end of the walkway session)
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

## Design (the owner's decisions)
- The Diner is added ALONGSIDE the Cantina; the Cantina keeps every feature.
- A visible bridge on the outer edge of the island outside the Cantina spans the death pit. Walking onto its far
  end is a seamless loading zone into Mos Eisley Spaceport (LSW2 level 2, areas A-E) as a separate load.
- Mos Eisley in "hub mode": no enemies, ambient NPCs only (same crowd approach as the Cantina lobby), free roam.
  Studs, minikits, breakables and ability gates stay as they are.
- Entering the Millennium Falcon (end of area D) loads Dexter's Diner properly. Both players keep their characters.
- No return route yet. The Diner's episode doors lead nowhere for now.

## How it works
| Piece | File | What |
|---|---|---|
| FR mode | `src/fr_mode.c` | Bridge door `door_bridge` in the hub -> FR on, warp to MosEisley_A (area 20). FR swaps level 2's path and area 23's path to the FR copies, sets area 59's level byte to 2, free play on, raises area 59's terrain capacities. Leaving areas 20-24/59 restores everything. All writes happen once per transition (no per-frame work). |
| Enemy gate | `fr_spawn_gate` (hook 0x1b4620) | Creature constructor returns 0 for enemy AI scripts while FR is on (storm, stormreinforce, stormgate, stormthief, takeover, atsttrooper, missiontrooper, spy, hangarattack). |
| No minikits | `fr_minikits_pre` (wrap 0x1d1524) | At each area's pickup reset (0x1d12c8) the minikit pickups' active byte is cleared while FR is on, so none appear (including hidden ones from bins, blowups and build-its). Done once per area load. |
| Crawl skip | `fr_crawl_hook` (hook 0x12e338, release only) | No story text crawl when entering FR. The debug build's SI6 hook already does this. |
| Build | `build_diner.sh` | BH + net + delay + FR hooks -> `work\inject\out_diner` (`DINER_OUT=` to change). Both release and `BH_EXTRA_CFLAGS=-DBH_DEBUG` pass inject.py's checks. |
| FR data | `tools/make_fr_data.py` | Copies level txt + area D into `levels\episode_iv\moseisley_fr\`. Area D's `door_finish_in` -> `Episode4Ending_A` (area 59, the Diner); level.scp no longer starts the hangar fight (its waves wait on the spy, who is gated out). |
| Bridge | `tools/add_bridge.py` | Hub `map.ter` + flat deck group (220/256 groups); `map.psc` + spline `door_bridge` (NTBL padding + one SST0 record, all other chunks byte-identical); `map.txt` + door record. Position is a parameter (default: east tip x 67.6 z 0, 8 x 2.4). |
| Diner | `tools/diner_install.py` | Runs LSW1-PSP's conversion of `map\map_e` into area 59's files (`levels\episode_iv\ending\episode4ending_a\`). No Cantina deletes. Prints DINER_TERLIST / DINER_PLATFORMS for the build. |
| Characters | `tools/gen_chars_ext.py`, `src/chars_ext.c`, `tools/char_count_patch.py`, `tools/diner_chars.py` | Dexter (id 240) and WA-7 (id 241) are appended after LSW2's 240 characters; no LSW2 id moves. The table and two per-character arrays are re-homed in our blob (`inject.py --move`, 44 + 5 + 4 references); the 0x11c-byte state array grows in place. 19 count sites go 240 -> 242. `diner_chars.py` installs their LSW1 model/anims/txt + registry entry. Details: CHARS.md. |
| Bridge mesh | `tools/add_walkway_inst.py`, `tools/verify_walkway_inst.py` | **Visible walkway (2026-12-07, tested).** Copies Endor A's `bridge_01` (3 meshes, materials, textures), flattened, near end x 67.75 z -1.65, 1.88 long along +x, y from map.ter, and draws it as 3 extra parts of the static island-tip instance 257 (identity matrix): float world-space meshes, 3 material blocks in the last material group, master list rebuilt at the DISP end with all record indices remapped. Run after add_bridge.py. Details and rules: `PROJECT_NOTES.md` (project root). The old `add_bridge_mesh.py` (hand-made draw records) runs but draws NOTHING; kept only for its diagnostics. |
| Archive | `tools/add_files.py` | Adds/replaces files in a copy of pspdat.dat (our ttdat.py can only replace). Refuses to write over its input. |

## Verified in the BOOT / data
- Area table 0x24c164 (0x80 each; +0 path, +0x28 level byte, +0x42 max platforms 128, +0x44 maxterlist 256), level table 0x2523dc.
- Area 59 = `episode_iv\Ending\Episode4Ending_A`, no level code callbacks, not used by any level path we ship.
- Door handler 0x125d3c: a0 = door record (+0 inline spline name, +0x80 target). Our hook runs before its "next area already set" check.
- Area D: `door_finish_in` -> MosEisley_outro1 is the level's end; the falcon obstacle is `falcon_hatch1/falcon_ramp1`; hangar fight driven by `AI_Spy` + level1.scp.

## Still to verify in the first single-player test
1. Bridge collision: the .ter header word (0x346d0) is kept as-is; confirm the deck is walkable.
2. Warp from the hub straight to area 20 keeps both players' characters (free play on).
3. Falcon hatch is open without the hangar fight (if not: play the `falcon` obstacle backwards in FR level.scp).
4. Gated enemies leave no stuck script (spy route: `spy_door10`, `big_gate`).
5. Area 59 loads the converted Diner (terrain capacities, music, hint script).

## Open questions for the owner
Answered (the owner, 2026-12-07): bridge at the far east tip for now; thieves, womp rats and citizen fights stay;
the Diner is a plain area (all its ambient assets and scripts must work); no minikits on the hub route;
Dexter/WA-7 must not replace any LSW2 slot (see CHARS.md).
- Bridge model (the owner): Endor A wooden walkway 1 (`bridge_01`), laid flat; its far end just out of view, the
  load fires right after the player steps on. Mesh added by `tools/add_walkway_inst.py` (visible, route-tested 2026-12-07).
- Use Old Save (the owner): not added to PSP; the PS2 feature is only a reference.
- Ambient NPC streaming in Mos Eisley "the same way as the Cantina lobby" (bh_crowd) is phase 2.

## Run order (on the PC, after the owner's OK)
0. `cd LSW1-PSP && python ..\work\diner\tools\diner_chars.py ..\work\diner\build\diner` (Dexter/WA-7 files + chars.json)
1. `python work\diner\tools\make_fr_data.py <full pspdat extract> work\diner\build\fr --chars=work\diner\build\diner\chars.json`
2. `python work\diner\tools\add_bridge.py <hub map.psc> <map.ter> <map.txt> work\diner\build\bridge`, then
   `python work\diner\tools\add_walkway_inst.py work\diner\build\bridge\map.psc <Endor A endor_a.psc> work\diner\build\bridge\map_final.psc --ter work\diner\build\bridge\map.ter` (map_final.psc is the hub map.psc to install), then
   `python work\diner\tools\verify_walkway_inst.py work\diner\build\bridge\map.psc work\diner\build\bridge\map_final.psc` (must print ALL CHECKS PASSED).
   Checked build of 2026-12-07: input `build\bridge5\map.psc`, output = `walkway_vis\out\map_V1.psc` (sha1 d5a9b067), archive
   `build\pspdat_walkway_vis_v8.dat` (installed in `work\testgame\LSW2_Diner_route`). Test: `test\route\walkshot.py`, `test\route\route.py`, `tools\bhmenu_shot.py`.
3. `cd LSW1-PSP && python ..\work\diner\tools\diner_install.py ..\work\diner\build\diner` (needs LSW1-PSP's extract steps and `tools/cutaudio.py --music`). Besides the Diner's own files it appends the LSW1 global AI scripts, the LSW1 sound samples the Diner uses, and the DexInside/DexOutside music entries; `audio_files.txt` lists the .at3 streams for USRDIR\audio\_music.
4. `python work\diner\tools\add_files.py <pspdat.dat> work\diner\build\pspdat.dat @...pairs files` (bridge files go to both `levels\map\map\map.*` and `levels\map\map.*`; LSW2 ships the hub twice)
5. `sh work\diner\build_diner.sh` -> `work\inject\out_diner\EBOOT.BIN` (generates the 242-entry table from BOOT.BIN + chars.json, runs char_count_patch.py last)
   Step 4 also takes `work\diner\build\diner\pairs_chars.txt`.

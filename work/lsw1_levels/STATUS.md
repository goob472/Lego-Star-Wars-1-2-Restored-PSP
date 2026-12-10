# LSW1-in-LSW2 PSP port: completion checklist (started 2026-12-08)

Legend: [x] done and verified, [~] done, not verified in game, [ ] open.

## AUDIT 2026-12-09 (evening): what is left. This list supersedes stale lines further down.
Stale below (already done): sprites/billboards (774 type live), gunship + Grievous cut origins, mkiso / Setup.exe ISO
stage, "pause menu inside LSW1 levels" label (text 55 swap), Falcon door zone enlarged (unconfirmed), characters rebuilt.

A. Known gaps against LSW1 (not ported or knowingly different)
 1. Podrace (parked by owner): rival-contact slowdown not ported; rival bank sign/axis, timer source, Sebulba creature
    commands unproven (10 UNVERIFIED markers in lsw1_pod.c); never driven by a real player end to end.
 2. DONE 2026-12-09: VU 772 screen-aligned sprites; seen in negotiations_c, cruiser_f, cruiser_g, kamino_f.
    cruiser_c / dogfight_a are converted, but no sprite was in view when sampled.
 3. DONE: story finish of 29 / 30 / 31 -> "Continue Story" alone -> ending level(s) -> LSW1 credits -> Diner
    (check_ending.py, 3 of 3). Maul from the Cantina still returns to the Cantina, free play to the Diner
    (check_ending_neg.py 180, 3 of 3). Reached by warps between areas, not by playing the levels.
 4. DONE: status-screen hint line (text 1033) drawn and captured.
 5. DONE: character winding (16 % of triangles were culled) and LOD distances for characters. Scene LOD (GEN_LOD=1)
    stays off: it needs an engine word patch that would also change LSW2's levels -> owner's decision.
 6. DONE: `translate` is supported, but no LSW1 cutscene uses it.
 7. DONE: sounds, see the first major bug below. 6 names do not exist in LSW1's own data; 37 LSW1 names are never requested
    by the port's code.
 8. DONE: stand-ins replaced. Dooku's ForceFreeze checked in his fight, BoulderSection in kashyyyk_d (check_boulder.py).
    Power droids: LSW1 lets them run to a placed stud and stand there (0x259248 collects for player slots only, and
    CanCollectCoins' bit is never read). RESTORED on the owner's decision 2026-12-09, see RESTORED_FEATURES.md. Tested:
    one stud per trip to the bin, 11 in 2.5 minutes, 60 fps; then both halt (unreachable stud / doorway). Owner to review.
 9. Vent / l1gloss: done. Warp crash 0x8835d44: never reproduced; closed by the owner 2026-12-09.

Major bugs found on the way (all fixed 2026-12-09)
 - Sound file table overflow: 536 tracks + 887 samples in a 931 slot table; 503 of 908 samples never loaded and LSW2's
   own names were overwritten. Tracks have their own table now (l1_tracktab.c).
 - No placed studs / hearts / minikits in any LSW1 level (the PSP takes .cns v1 only). cnsfile.py converts; each of the
   15 LSW1 chapters with .cns files has exactly 10 minikits.
 - Crash loading Ep3_Ending_MedicRoom: actor type ids >= 256 wrote past the area's type bitmap (l1_cuttypes.c).

Sweep of all 91 LSW1 areas (sweep.py): all load, models healthy, no sound missing, pickups = source file.
 - 197 hung on the sweep's first try, then loaded 2 of 2: not explained; set aside by the owner for now.
 - Slow, and just as slow in the build of 13:31, so not from this work: gungan_a 33 fps, l1bonus_a 24 fps;
   ep3_ending_vader 49 fps (one sample). Not investigated; emulator figures, a real PSP may differ.

Warp tests into free-play areas: a bare NEXT_LEVEL write skips set-up every real entry does. 59 is LSW2's ending cutscene
slot until fr_enter() makes it the Diner (hangs at 0x668b0); 60 reads the free-play list 0x381a70, which has no end mark until
0x117b20 builds it (crash at 0x508c). Use check_pause_diner.py / realwarp.py. Neither is a game bug.

B. Ported but not verified in play
 1. Per-area code: vehicle levels (gunship, dogfights), set pieces / bosses, AI commands: 10 UNVERIFIED markers in
    lsw1_vehicle.c / lsw1_setpiece.c / lsw1_cmds2.c. Endings were reached by test shortcuts, not by playing.
 2. No full playthrough of the 18 LSW1 levels (story + free play), no full LSW2 regression, bounty missions 2-10.
 3. LSW1 levels in co-op; pause "Dexter's Diner" from free-roam Mos Eisley.
 4. Clipper worst-case limits, scene memory headroom, PSP-1000 memory model, and no run on a real PSP at all.
 5. Continue Story load time (~47 s) not explained.

C. Owner items open
 1. Remaining blockers on the free-roam Mos Eisley route (owner to list); Falcon door zone to confirm.
 2. Podrace notes from the owner's playthrough.

D. Packaging / publishing
 1. Installer output and ISO are stale (built 2026-12-09 13:31, before the bounty room, FR route, pause entry and
    Diner sign work, and with the rejected sitter fix in its EBOOT): regenerate release data, rebuild Setup.exe, run the
    installer, verify the ISO, rerun the regressions on it. Only at the end or on request.
 2. GitHub: public repo still at f669feb; the repo session is on hold until the owner tells it to go.

## Rendering
- [x] Parallax skies scaled to LSW2 size (15 scenes); seen on screen in podrace B only
- [x] Guard-band clipper: converted meshes carry strip slots + spheres, t48 = 7 (engine clipper 0x3404c..0x3e51c);
      podrace B floor intact at two former hole spots; all 94 scenes validate; 51/52 areas load (kamino_c: see below)
- [ ] Clipper limits never measured in a worst view (0x200 swapped records per frame, render stream 0x100000): hang
      on overflow. High-water seen so far 0xdbd8.
- [x] Sprites / billboards: 774 and 772 live (A2)
- [x] Character winding and LOD distances (A5); scene LOD off, owner decision
- [ ] refine.py is off by default; delete or keep as a tool once the clipper has had a full playthrough

## Cutscenes
- [x] Podrace death cuts (podexplode / outoftime) at LSW1's fixed per-area origin; camera position checked in B
- [ ] Same origin block for ep2_gunshipcavalry_explode (cut 0x3a): area 0x4c (10, -1, -20), others (0, -1, -150), yaw 0
- [ ] ep3_generalgrievous_outro has rotate=90 (PSP has no such keyword): yaw 0x4000 origin
- [x] `translate` keyword: supported, no LSW1 cut uses it (A6)

## Podrace
- [x] Speed, wall-hit crash, death / restart cycle (B, C, A), music cues
- [x] Section / lap handover B1 C1 A1 B2 C2 A2 B3 C3 A3 -> outro 227, laps counted (check_pod_doors.py; test assists:
      hp, invulnerability, lap timer held; pod placed before each door, drives itself). Not a real drive by a player.
- [ ] 14 UNVERIFIED markers in lsw1_pod.c (rival drift 445, mush_tick frustum test, bank sign, pace +0x1a0...)

## Ported area code (in src, mostly unverified in game)
- [ ] lsw1_vehicle.c (4 markers), lsw1_setpiece.c (4), lsw1_cmds2.c (4), lsw1_jedib.c (2), lsw1_cmds.c (1)
- [ ] l1gloss.c: header still says NOT BUILT / NOT TESTED (it is in src: check and correct)
- [ ] Vent head-turn, unused L1GLOSS_SCENE_ONLY, warp crash 0x8835d44

## Levels
- [x] kamino_c "leaves the area": TEST ARTEFACT, settled 2026-12-09. A NEXT_LEVEL warp has no arrival door, so the player
      spawns on the door10in trigger and crosses back to kamino_d. With the arrival door name set as the engine does it
      (0x2531dc = "door10out", what 0x125d3c copies) the player arrives at (29.7, -0.77) and stays (40 s watched).
      diag_kamino_door.py. Use this for any warp test into an area whose default spawn is on a door.
- [ ] Full progression test of all 18 LSW1 levels (endings 16/16 passed earlier, before today's scene changes)
- [x] LSW1-only SFX names: in audio.cfg and loading (A7)

## Status screen (user request 2026-12-08, with LSW1 screenshot)
- [x] After an LSW1 stage the status screen offers "Continue Story" AND "Dexter's Diner" (lsw1_statusmenu.c): memory
      checks after 3 endings; Diner option reaches area 59; Continue Story reaches the next chapter (LSW1 -> LSW1 and
      LSW1 -> native Maul). Seen on screen by the user. Original request:
      After an LSW1 stage the status screen must offer "Continue Story" AND "Dexter's Diner" as the second option
      (as LSW1; not for the LSW2 boss stages that were always in the Cantina), with LSW1's hint line under it
      (e.g. "If you go back to the diner, you can now play Episode II or Episode III...")
- [ ] Pause menu inside LSW1 levels currently says "Mos Eisley Cantina": check what LSW1 shows and where it leads

## LSW2 side / regressions
- [~] Cantina bounty hunter missions: with the Han+Greedo unlock gate forced in RAM the table menu opens, mission 1
      starts (flag 1) and its area loads (check_bounty.py). Missions 2-10, win/lose and the real unlock path not rerun
- [ ] Bridge / walkway route to Dexter's Diner
- [ ] Ad hoc co-op fixes and features
- [ ] Full LSW2 progression smoke test

## Packaging
- [ ] tools/mkiso.py wired into full_build.py / Setup.exe (untested; leftover unused `ptab`)
- [ ] Release deltas regenerated, Setup.exe built, ISO produced through the installer and verified (mkiso verify)
- [ ] PSP-1000 memory model test (mem_model.py with ptest1000.ini). NOTE: 0x25c0fc is the player-1 char pointer, NOT a
      scene heap top (my earlier inference was wrong): scene heap headroom is still unmeasured
- [ ] Sync today's commits to the private GitHub repo through the scrubbed-history path

## Test tooling notes
- Window capture only (work/lsw1_levels/build/test/wincap.py); PPSSPP's own screenshot is not to be used.
- A second debugger attach after the launching script exits currently fails: probe from the launching script.

## Later / minor (user: keep for after the main work)
- [ ] Status screen hint line not seen by the user after a level (LSW1 shows it only after the first story completion
      of Ep I ch 1; verify that case, text 1033)
- [ ] Continue Story takes ~47 s from confirm to the next chapter being loaded (both cases): compare with entering
      the same level from its Diner door
- [ ] Last chapter of an episode entered from the Diner: LSW1 shows "Continue Story" alone -> ending level; the port
      shows the single hub option (ending levels 46-48 are not routed)
- [ ] ISO stage done and verified in PPSSPP (boots, loads podrace B from the image); real PSP not yet

## Audit of UNVERIFIED markers (pending/audit/AUDIT.md, 2026-12-09)
- [~] 9 WRONG items corrected in src (mine scene = vthings, sniper bolt fields, Jedi_B only-players bit, KE2 bolt fx,
      camera sock distance, mover arg 0, nav-locate records for door pads and studs, battle-droid hunt rule) plus the
      shifted effect indices (BeamHit, DogEngine, rock_pop1). Built; audit tests running.
- [ ] Not ported: LSW1 rival-contact slowdown 0x25a368 (player speed x0.5 on touching a rival pod)
- [ ] check_doortrig2.py reads blob symbol g_ai, which now resolves to the pod module's table: fix the test
- [ ] NEEDS-RUN: rival pod bank sign/axis (pod.c:408), own area timer vs engine timer 0x36ecc0, Sebulba creature commands

## Decisions waiting for the owner
- [ ] Co-op + bounty unlock gate: the Han (28) + Greedo (165) gate in bh_menu.c is evaluated per console from its own
      save. In the two-emulator test (coop_full_nowalk.py) the menu opened on P1 only, the mission started on one side
      and both consoles went to net error state 5 / err 3 (sync timeout). Options: (a) skip the gate while a co-op
      session is active, (b) use the host's unlock state on both (needs a sync message), (c) leave as is and document
      that both players need both characters. Nothing changed in code.

## Verified 2026-12-09 (build a610afe + audit fixes)
- [x] Level endings 16/16; every playable area loads (51/52; kamino_c is a warp artefact: spawned on the exit to D)
- [x] Cantina -> walkway door -> Mos Eisley -> Falcon -> Dexter's Diner route (route.py, memory only)
- [x] Co-op connect, drop-in, position determinism on both consoles (coop_full_test.py)
- [x] Billboards live (Gungan_A / Kamino_F counters, picture), sniper bolt radius 1.0, mines found in vthings

## Installer (2026-12-09)
- [x] Setup.exe builds and runs the whole install from the three disc folders incl. the ISO stage (BUILD OK). Four
      frozen-app bugs fixed on the way: wrong ttdat module, bundled code path, worker pools of bundled scripts (audio
      stage hung for ever), release delta path. It had never worked as an .exe before.
- [x] Installer EBOOT == developer EBOOT (sha1). Installer archive == developer archive except 114 character .phg
      (the developer test game carried characters from 2026-12-08 09:01; the converter output now ships). Characters
      keep the plain mesh layout (clip=False in ghg2phg).
- [~] Regression on the installer output (LT_GAME): areas 51/52 (kamino_c warp artefact), status menu 3/3, bounty 1,
      characters seen in Negotiations_A. Podrace handover stopped after (226, lap 2): rerun pending. Endings running.
- [ ] Developer test game still has the old characters: rerun pc_run_all --from chars before further dev tests

## Podrace: parked by the owner (2026-12-09), revisit after the owner's full playthrough
- [ ] Owner will note podrace issues during the playthrough. Known state: speed / wall-hit / death-restart fixed,
      section + lap handover passed once on the developer test game (check_pod_doors.py, with test assists); the rerun
      on the installer build was not completed (first try hit the test's own 75 s limit in section A, then launch
      flakes). Open audit items: rival bank sign, rival-contact slowdown not ported, rival position samples.

## Cantina bounty / boss-door room (2026-12-09)
- [x] No ambient NPCs in the room; Jabba stands at (24.65, -21.85) heading 311 deg (hub_ambient.py: level1.scp, party.scp,
      jabba.scp, map.ai2 edited at the add-files step). check_bh_room.py: 80 s through the real door, Han / Greedo 0.000,
      Jabba 1 distinct position. In the developer test game only.
- [ ] Installer output / ISO NOT rebuilt since the sitter work (owner: only at the end or on request). Setup.exe in dist
      still carries an interrupted rebuild: rebuild Setup + rerun the installer before any hand-off.

## Free-roam Mos Eisley route (2026-12-09)
- [x] Terminal-locked doors open by default in FR (fr_mode.c fr_open_terminal_doors, one-shot ~1 s after area start).
      fr_gizmos.py walk: hub walkway -> A -> B -> C -> D -> Falcon door -> Diner on foot (single client); doors opened
      per area 5 / 5 / 2 / 8. Opens ALL locked gizmos of the area (B's cantina door, two unidentified in C).
      Developer test game only; installer / ISO not rebuilt.
- [x] FR area A: the bounty-hunter ledge door by the spawn stays locked (its camera shot played on every entry).
- [x] FR area C (bar): the droid scanner across the entrance is off. fr_mode.c blows up the four emitters
      (specials spark1..4) once at area start with the engine's own routine 0x1a3538 (no debris); the level script
      (ai/level1.scp, ForceComplete x4) then stops pushing droids back by itself. Window capture: emitters and
      blue field gone; spark flags 0x4101. Developer test game only.
- [ ] TODO (owner 2026-12-09): make the Diner teleport zone at the Falcon door (FR area D) slightly larger so it is
      easier to trigger. Not done yet.
- [ ] TODO (owner 2026-12-09): more blockers remain on the free-roam Mos Eisley route to the Diner and need removing
      (owner to list them from play testing). The Falcon door stays as the alternative way in.
- [x] Pause-menu entry "Dexter's Diner" (lsw1_pausediner.c): last entry in the Cantina hub and in free-roam
      Mos Eisley, loads the Diner directly, no confirm prompt. directly above the stock last entry (Quit). check_pause_diner.py from the hub: entry index 4, Quit below still opens its confirm;
      Diner (area 59) loaded with a player: PASS. NOT yet checked from free-roam Mos Eisley or in co-op.
- [~] FR bar scanner destroyed on the first frame; Falcon door zone 2.25 x 1.2 moved 0.6 out of the ship; terminal
      doors 40 frames after area start in every FR area. Falcon zone NOT confirmed (owner to test).
- [x] Diner window signs in front of the camera (2026-12-09): the played room is the scene copy at the origin; its
      camera wall (z -1.54) has three window units and the old rule only removed one sign in another copy. All three
      signs on that wall (3 layers each) and two floor twins are now skipped (gen_disp SCENE_SKIP_DRAWS, with a guard
      that stops when a rule matches nothing). Window capture in front of the window: sign gone. The Diner scene the
      test game uses is work/lsw1_levels/build/lsw1/psc/diner_episode4ending_a.psc (lsw1_install.py, install step),
      NOT work/diner/build/diner. Floor reflections are intended (owner 2026-12-09; the 12-07 "no mirror" is void).

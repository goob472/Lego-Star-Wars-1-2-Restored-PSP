# LSW1-in-LSW2 PSP port: status (rewritten 2026-12-10; history is in git)

Legend: [x] done and verified, [~] done, limits stated, [ ] open. Verification is by memory / data checks unless a line says "seen".
Requires a PSP-2000 / 3000 / Go with extra memory (the PSP-1000 is not supported).

Since the move to the Mac (2026-12-11): open items and their state are kept in REVIEW_2026-12-11.md (the owner's first
play test) and REVIEW_2026-12-12.md (five audits: scripts / AI, doors / flow, level parity, rendering, tests / release,
then three review rounds; each item there carries its evidence and state). The sections below are the state of 2026-12-10.

## Content
- [x] All 91 LSW1 areas + endings load; placed studs, hearts, minikits from the .cns files; sounds (own track table)
- [x] Every LSW1 per-area function (start / init / frame / hud) has its port; hardly any gap left:
      rumble (PSP has none), the stream-ahead preload. LSW1's "Reverse up/down: Yes/No" (default No) is an Options row
      in Battle over Coruscant only, as on LSW1; saved with the options; in online co-op the host's setting applies to both.
- [x] Level endings, status screen ("Continue Story" + "Dexter's Diner", hint line), story finish -> endings -> credits -> Diner
- [x] Restored on the owner's decision: power droids collect studs (RESTORED_FEATURES.md). Owner review pending.

## Found and fixed 2026-12-10 (all silent faults: nothing crashed, the feature just never ran)
- [x] Object handles: in LSW1 areas the engine fills handle word 2 (object) and leaves word 1 (instance) 0; code that tested
      word 1 as LSW1 does never ran. Fixed: Gunship laser fences, force field hums, lift / portcullis / bucket sounds, podrace C
      boost pads, mine radius, Factory_B lights, Factory_F gate, Cruiser_A starfighters, Grievous_A rocks, Retake links.
      Kamino_C tile puzzle, Factory_B and the lasers also looked in the wrong scene pointer. handles.py checks every lookup.
- [x] Area restart after a death: both engines rerun only _init (main loop 0x2259d0 -> 0x224ee4), with the reset bits set at the
      death. Fixed: Dogfight (player stuck under the rail, no waves), podrace (no rivals; next section not set up), Gunship_B,
      Cruiser_D chase (no restart after the second death). restart_all.py: two deaths in each.
- [x] Scene animations: libraries over 128 KB lost everything except doors / Force / obstacle objects (130 objects in 9 scenes, e.g.
      Kashyyyk_D's rolling boulders, Factory_D / G pots). All kept now; >= 3.9 MB of the level pool stays free (anim_mem.py).
- [x] Ships: roll on the splines, rail pitch / roll, 25 / 30 degree bank, push-back after a laser hit (check_ship_att.py)
- [x] Podrace: touching a rival halves the speed, rivals bank on the right axis (audit_pod_bank.py 235/235)
- [x] Near-plane clipper: no endless loop past 512 clipped meshes (lsw1_clipguard.c); measured peak 4, stream 0x39c68 of 0x100000

## Rendering
- [x] Skies, guard-band clipper, sprites 774 + 772, winding, character LOD, gloss texgen, performance (notes/PERF_2026-12-10.md)
- [ ] Owner decision: scene LOD (GEN_LOD=1) needs an engine patch that also changes LSW2's levels -> off
- refine.py (triangle splitting) is off by default and kept as a tool.

## Limits of the evidence
- [~] Levels were entered by warps and ended by test triggers. Nobody has played the 18 levels from start to end.
- [~] The podrace was driven by test assists (check_pod_doors.py), never by a player.
- [~] A warp into kamino_c without its arrival door walks back to kamino_d (test artefact, diag_kamino_door.py).
- [ ] No run on a real PSP. Emulated speed at 1x is 60 fps in the areas measured; real speed is unproven.
- "Continue Story ~47 s" = the opening story crawl (START skips it); loads take 0.3 - 3 s.

- [x] HUD icons of the LSW1 ships (pods, gunships, starfighters, both players): LSW1's own six icons, tools/mk_ship_icons.py +
  gen_icons.py + post_icons.py; build/test/ship_icons.py PASS (podrace_a, gunship_a, dogfight_a, LSW2 area 51 unchanged)

## LSW1's Diner and progression (review 2026-12-10, from LSW1's ELF and data; owner approved building all of it)
- [x] Counter shop: all four pages (hints 13, characters 31, extras 10, enter code), LSW1 prices and codes (shop_pages.py)
- [x] LSW1's ten extras and their page in the pause menu (extras_fx.py, extras_guns.py)
- [x] Dexter serves at the counter and WA-7 goes round the tables with LSW1's own scripts (SetCounterLocator, SetTableLocator,
      CallDexter added); crowd of unlocked characters, 4 per room and 9 outside, they come, sit, are served and leave; anybody can
      be tagged (src/lsw1_crowd.c, crowd.py: main room, episode rooms, outside, new game, TAG=1 tags + shop with guests there).
      Difference: LSW1 loads guests in the background, LSW2 PSP cannot; 12 to 15 random unlocked ones are loaded with the Diner.
- [x] Minikit models in the car park, superkit, and the viewer at every floor panel (src/lsw1_diner_kits.c, kits_diner.py): as many
      pieces as were found, LSW1's sway and shadows, name or count on the panel, camera after 2 s
- [x] Status screen (src/lsw1_statuskits.c, status_kits.py, status_lsw2.py): minikit page with the chapter's model (LSW2's disc has
      LSW1's 17), "Superkit Piece" page with the superkit and the new piece snapping on; LSW2's screen unchanged
- [x] Doors (src/lsw1_diner_info.c, diner_info.py): locked episode and chapter doors stay shut with red lights, open ones are
      green; episode title on an episode door; chapter name with "Chapter N" or the full Jedi meter and the minikit canister n/10.
      Chapter menu = LSW1's two entries (Story / Replay Story, Free Play) with the same information; LSW2's "Challenge" and gold
      brick are gone there. Tagged guest -> Free Play tested.
- [x] Status screen pages of LSW1 (status_pages.py): "Episode II / III unlocked...", "Episode N complete...", "Episode IV
      unlocked..." after the 17th True Jedi; LSW2's "Level complete / Free Play unlocked" and gold brick pages are left out
- [x] LSW2's two custom characters (Stranger 1 / 2) have an empty portrait in the Free Play list: the same in LSW2's own Cantina list
      (cantina_grid.py). LSW2 builds these two from face / hat parts that are loaded with their models (0x1fbef4), not touched by us
- [x] Same as LSW1: chapter and episode unlock order, story character unlocks, shop prices, bonus level rule

## Owner items
- [x] AUDIT_2026-12-10.md, "missing from LSW1" items 1.1 - 1.11: done on 2026-12-11, small rests listed in its section 0.
- [ ] AUDIT_2026-12-10.md sections 2 and 3 (bugs of the original games, cut content): the owner decides what is done.
- [ ] TODO (owner tests this): walk cantina -> walkway -> Mos Eisley -> Falcon door -> Diner. Not tested: whether the Diner's guests appear
      on that route. Mos Eisley and the Diner are one level, and the guests' models are only loaded with a level (lsw1_crowd_load).
- [ ] Full playthrough; droid review; Falcon door zone (enlarged, unconfirmed); list of remaining blockers on the free-roam route
- [x] Co-op + bounty gate: both consoles use the HOST's unlocks (the join copies the host's save block and rebuilds the list).
      build/test/coop_unlock_test.py: only the host has Han + Greedo -> menu and mission 1 on both, same positions after play;
      only the guest has them -> no menu on either. Earlier sync timeouts = test writes on different frames.
- Set aside by the owner: hang on the sweep's first try at area 197; gungan_a load hang; warp crash 0x8835d44 (never reproduced)

## LSW1's details (2026-12-11)
- src/lsw1_moves.c + tools/post_baseid.py: LSW1's movement values, the number a copy behaves as, Yoda's hover, gun sounds of the
  gunship and the yellow starfighter; switched on only in LSW1's levels and the Diner (yoda_hover.py, items14.py)
- src/lsw1_obsfx.c: sounds of doors, lifts and panels, lifts that wait for all players, LSW1's enemy scripts, STAP engines
- lsw1_install.py: droid words, trigger chains, play_once, haze, .par debris; targets in the level table (targets_diner.py)
- The game takes a character's values from chars/charstxt.fpk but its animation list from the separate .txt: both must be equal.
  lsw1_chars_install.py writes both; merge_shared.py lets an entry replace LSW2's only when it just adds lines (Yoda)
- A sample is silent unless the area asks for it while loading: names_loaded.py AREA:Name,Name checks it

## Character grid in two pages (2026-12-11, owner's request)
- [x] src/lsw1_grid2.c: one page per game instead of one long list that ran off the screen (LSW2 116 entries in 6 rows, LSW1 56 in 3).
      LSW1's page first in the Diner and LSW1's levels, LSW2's elsewhere; L / R turns the page, the game's name stands above the grid.
      The cursor goes to the same character in the other game's version if it is unlocked, or back to where it was on that page.
      Co-op: both see one page, either player turns it, a confirmed player keeps the choice. Vehicle and bounty lists unchanged.
      Tests: grid_pages.py diner|cantina [cross], coop_grid.py (both PASS).

## No Free Play in the three vehicle chapters (2026-12-11)
- [x] LSW1's chapter table (0x3667d8, +0x32 bit 0) marks Podrace, Gunship Cavalry and Battle over Coruscant: their door menu has the
      story only (0x268620, 0x26bfb0). The port offered Free Play there, with LSW2's ships to choose from for the Gunship and Coruscant,
      all locked on a fresh save. lsw1_story_only() in lsw1_diner_info.c; the Free Play points of the % come with the story there.
      Test: story_only.py DOOR 1|0 [start]: the three chapters one entry and the story starts, E1_01 two entries (PASS)

## Regression of 2026-12-11 (items 1-5 of the audit, character pages)
- LSW1 91 / 91 areas, 16 / 16 level endings, LSW2 165 / 165 areas + 7 bonus levels: no failure (244 and 300 = test artefacts)
- Shop save, True Jedi targets, Yoda's hover, status pages, both character pages from the Diner and the Cantina (also with strict PSP
  settings), co-op Diner and co-op grid PASS. A crowd guest can push a standing player off Dexter's counter pad (test retries other spots)
- After it only the chapter menu above changed (tested on its own)

## Test notes
- Some game functions overwrite s0-s7 / f20+ (the PSP compiler allocates registers across calls): run tools/check_clobbers.py
  (asm_psp, game_syms_all.txt, real.elf) after adding calls; call the ones it lists through bh_call only.
- Co-op: do not read memory during the story crawl. About 1 s of debugger halts = 64 unacknowledged messages = "connection lost".
  Keep teleported players together: the game drops out a player at the screen edge, and an open bounty menu then waits for them.
- Tests: build/test (tracked through .gitignore exceptions). Pictures: wincap.py (Windows window capture; on the Mac it reads
  the frame from emulated VRAM, tools/harness/vramshot.py). Mac: LT_PORT = one port, memory stick and pid list per parallel
  worker; save states through the patched debugger (fast.save_state / load_state). Dense polling slows the game: sample every 0.2 s or slower.
- A bare NEXT_LEVEL write skips set-up every real entry does (59 = Diner only after fr_enter(); 60 needs the free-play list).
- Static names are not unique in blob_symbols.txt (ga_t, g_ai): check the module.

## Regression of 2026-12-10 (developer test game, one client, 1x resolution)
- Level endings 16 / 16 (check_level_end.py); story endings of episodes I and III -> credits -> Diner, II earlier (check_ending.py LEVEL AREA fast:
  give a playable area, the party is remembered there); hint line of the last status screen
- 91 / 91 LSW1 areas load, models healthy, no sound missing, pickups = source files, 60 fps (sweep.py; kamino_c = test artefact)
- LSW2: 165 / 165 areas load (sweep_lsw2.py) and the 7 bonus levels through the menu's own party set-up (realwarp.py AREA LEVEL);
  a bare warp into a bonus level (60-63, 119-122, 170-175) corrupts the state: not a game bug
- Restarts after death, two each: Dogfight, Gunship_B, Podrace_B, Cruiser_D (restart_all.py, restart_cd.py)
- Podrace three laps through all sections to the outro with test assists (check_pod_doors.py); rival contact, bank
- Bounty missions 1 - 10 start (check_bounty.py N)
- Status menu, pause entry "Dexter's Diner" (hub and free-roam Mos Eisley, fr_pause.py), Force sparkles, lasers, boosts, mines, Slave I and its turrets, Palpatine, Jedi_B droids
- Gloss texgen = LSW1's formula (check_gloss.py)
- [x] Found by it and fixed: leaving a vehicle level put the pods / ships (or nobody) into the Diner; now the player's own hub pair
  (exit_trace.py, veh_exit.py: Podrace, Gunship_A, Gunship_B, Dogfight by status screen and pause exit)
- [x] Found on the way: Gungan_A's spawned animals and droids are put on the ground as in LSW1 (the spawn flag is inverted on the PSP)

## Release (2026-12-10)
- [x] Setup.exe rebuilt; clean install from the three disc folders + ISO through it: BUILD OK, about 20 minutes. Its output equals the tested
  developer game (compare_trees.py: 10478 archive entries and all files identical). The ISO itself booted: retake_g ending, Gunship_B exit to
  the Diner, LSW2 bonus level. Files: dist/LSW1-2-Restored-PSP-Setup(.zip), work/release/LSW1-2 Restored PSP(.iso). work/final is the old build.
- [x] Rebuilt again after the ship icons: clean install through Setup.exe BUILD OK, archive identical to the tested game (10484 entries);
  ship_icons.py PASS when booted from the new ISO. Previous build: work/release_prev.
- [x] Rebuilt with all LSW1 Diner / shop / extras / status features: BUILD OK in 24 minutes, archive identical to the tested game (10486
  entries) and all files; booted from the ISO: status_kits, kits_diner, shop_pages PASS. Previous build: work/release_prev.

## Regression of 2026-12-10, evening (all features in)
- LSW1 91 / 91 areas, 16 / 16 level endings, LSW2 165 / 165 areas + 7 bonus levels (realwarp.py): no failure (kamino_c = test artefact)
- Shop purchases, studs and kit counts survive save + restart (shop_save.py)
- Strict PSP settings (pslow.ini): shop, kit viewer, superkit, tagging guests (TAG=geo), doors PASS
- Co-op (coop_diner.py): the guest gets the host's shop data and unlocks; pause menu entry takes both to the Diner, 9 guests at the same
  places on both, kit viewer and shop open on both. Leaving a shop opens LSW2's save dialog on each console, and the worlds drift
  while it is open: LSW2's own Cantina shop does exactly the same (coop_shop.py cantina), so it is left as it is
- Our compiler passes a 5th argument on the stack, the game expects it in t0: call game functions with 5+ arguments through bh_call

## Second audit (2026-12-11)
- [x] Table of what it found and what was seen working: AUDIT_2026-12-10.md section 0. New sources: lsw1_music.c, lsw1_look.c, lsw1_fx.c,
      lsw1_blur.c, lsw1_variants.c, lsw1_steps.c, lsw1_shots.c, lsw1_area_ch7.c, lsw1_areaid.c; ground table in lsw1_flow.c
- [x] Darth Maul, Count Dooku and Darth Vader from the Diner are LSW1's own levels now (50-52, areas 303-319); the Cantina keeps LSW2's.
      Saves from before (format version 3) are not converted: nobody had installed the port (owner, 2026-12-11)
- [~] By code only: the two Gunship rules (hit points after a blast, hearts dropped there), scraping along the scenery out of sight
- [x] Capes and hair: strips run on across data packets (chargeom.py), back faces drawn where the PS2 shows them (LSW1-PSP/tools/mk_twoside.py -> char_twoside.json)
- 2026-12-11 test run: all areas of both games load; level endings 21/22. vader_c fails, and fails the same way on LSW2's own
  Vader_C (build/test/vader_lsw2.py, same code): zeroing the opponent's hearts is not a defeat, so the test cannot prove the ending.
  Co-op tests set aside by the owner (both failed to launch: debugger connection refused). Full run: build/test/regress_all.sh.
- Tests end only the emulators they started (tools/harness/killmine.py)

# BH missions: game data audit (PS2 vs PSP)

Method: `ttdat.py list` of both archives (8600 PS2 / 8518 PSP entries), md5 compare of the already-extracted levels/stuff/scripts (1770 common files, 40 differ), keyword scans (bounty, carbon, captur, target, hunter, mission, bountyhelmet, zuckuss, ...) over every extracted file, and in-memory reads of chars/*/*.txt. Listings: `psp_list.txt`, `ps2_list.txt`, `only_ps2.txt`, `only_psp.txt`, `_cmp.out`, `_kw.out`.
Read-only on game data. Only side effect: `ps2_extract/chars/bobafett/bobafett.txt` and `psp_extract/chars/bobafett/bobafett.txt` were extracted (identical on both).

## Headline
**Everything the BH missions need from data is already in the PSP archive, byte-identical or equivalent.** The text, the 10 target AI/level scripts, the target character folders and all BH hunter character folders exist on PSP. The 10 mission-level AI files (`ai/level*.scp`, `*.ai2`, `missiontarget.scp`, `mission*.scp`) are byte-identical on both builds, and still contain the `MissionMode` branches. Only the engine code (BOOT.BIN) lost the mode. No PS2-only BH asset was found. Zuckuss exists on neither build.

## 1. Text (stuff/text/english.txt)
PS2 vs PSP english.txt differ in only 3 lines: ID 745 ("Press START Button" vs "...button"), ID 1527 (Memory Stick(TM) wording), and ID 1528 ("Connection to other player lost.") exists only on PSP. **No ID exists only on PS2** in english, danish, french, german, italian, spanish. In those 5 languages PSP additionally has 1525-1528 (network/adhoc). japanese identical. PSP also has dutch, polish, russian (polish and russian contain all BH IDs except 345/696/697; dutch and japanese lack the mission names and briefings 35-44, 303-330 and others).

BH-related IDs (same text on both builds):
- Menu: `345 "Bounty Hunter Missions"` (marked `;@@`, line 308 in the PSP file); `300 "Bounty"`.
- Mission names (35-44): 35 "MISSION 1: R2-D2", 36 "...2: Obi-Wan Kenobi", 37 "...3: Chewbacca", 38 "...4: Princess Leia", 39 "...5: Admiral Ackbar", 40 "...6: Yoda", 41 "...7: C-3PO", 42 "...8: Lando Calrissian", 43 "...9: Luke Skywalker", 44 "...10: Han Solo".
- Briefings, 3 lines per mission, 301-330 (mission N = 301+3(N-1) .. 303+3(N-1)): line 1 "The vile gangster Jabba the Hutt plans to kidnap leading figures in the Rebel Alliance..." (301, 304, 307, ...), line 2 "Naturally, the evil Hutt intends to take the ransom money..." (302, 305, 308, ...), line 3 names the target and location: 303 R2-D2 (Blockade Runner), 306 Obi-Wan (Tatooine), 309 Chewbacca (Mos Eisley), 312 Leia (Death Star), 315 Ackbar (Hoth), 318 Yoda (Endor), 321 C-3PO (Cloud City), 324 Lando (Cloud City), 327 Luke (Mos Eisley), 330 "Their final target: Han Solo ... Hoth".
- Hints: 609 "Bounty hunters can use some control panels. Press [SPECIAL]...", 618 "Only Bounty Hunters can access these areas.", 643 "Shiny metallic objects can only be destroyed with Bounty Hunter Thermal Detonators.", 696 "Press [O] to throw thermal detonators if you're a Bounty Hunter.", 697 "Some Bounty Hunters can use droid access panels.", 673 "Bounty hunter rockets", 96 "Destroy silver objects with Greedo's thermal detonators."
- Character names: 136 Boba Fett, 140 Jango Fett, 176 Boba Fett (Boy), 191 Han Solo (frozen in carbonite), 206 Greedo, 220 IG-88, 230 Bossk, 231 Dengar, 233 4-LOM, 1315 "Boba" (name-entry preset). Nien Numb (BH-flagged in data) is a normal name entry; "Zuckuss" has no text anywhere.
- Mission-generic strings: 49 "Mission complete", 54 "Out of time", 62-72 best time strings. **No BH-specific reward/time-limit/rules text exists** (nothing about no-Jedi or blaster rules, no reward string): those rules are not in the text or level data and must live in engine code.
- Not BH but near-matching: 55/56 Cantina, 457 etc story "target/captured".

## 2. Characters
**Verified from chars/*/*.txt:** chars flagged `bounty_hunter` (PS2 == PSP, all 214 shared char .txt files byte-identical): `4lom`, `bobafett`, `greedo` (also drives `bossk` and `dengar` via `txt_file="greedo"`), `ig88`, `jangofett`, `niennumb`. Anim `bountyaccess.an3/.bsa`: 4lom, ig88, landocalrissian (also `hunteraccess` in one other).

Model format: PS2 `.ghg` (+`.pnt` tex, `.gsc` scenes); PSP `.phg` + `.fpk` (+`.ppt`, `.psc`). Anim `.an3/.bsa` and `.txt` identical in name and size everywhere.

| Folder / character | Role | PSP folder | Anim/txt files (same name+size) | Model |
|---|---|---|---|---|
| bobafett | BH hero | yes | 84/84 | phg+fpk |
| bobafett_boy | BH-ish (boy) | yes | 49/49 | phg+fpk |
| jangofett | BH hero | yes | 63/63 | phg+fpk |
| ig88 | BH hero | yes | 41/41 | phg+fpk |
| 4lom | BH hero | yes | 79/79 | phg+fpk |
| greedo (greedo, bossk, dengar) | BH heroes | yes, all 3 | 87/87 | phg+fpk each |
| niennumb | BH-flag (txt) | yes (psp has `neinnumb.txt` extra) | same | yes |
| zuckuss | n/a | **absent on both** (no text, folder, icon) | | |
| hanincarbonite | carbonite Han (playable) | yes | 4/4 | phg+fpk |
| r2d2 (R2-D2, r4_p17, r4-p17) | M1 target | yes | 14/14 | phg+fpk |
| benkenobi (benkenobi, ghostbenkenobi) | M2 target | yes | 137/137 | phg+fpk |
| chewbacca (chewbacca, wookie) | M3 target | yes | 76/76 | phg+fpk |
| princessleia (+7 costumes) | M4 target | yes | 81/81 | phg+fpk |
| admiralackbar | M5 target | yes | 68/68 | phg+fpk |
| yoda | M6 target | yes | 126/126 (+yoda.bsa extra) | phg+fpk |
| protocoldroids (c3po) | M7 target | yes | 28/28 | phg+fpk |
| landocalrissian | M8 target | yes | 94/94 | phg+fpk |
| lukeskywalker (`LukeSkywalker_Tatooine`) | M9 target | yes (psp has extra ride anims) | 79/79 | phg+fpk |
| hansolo | M10 target | yes | 90/90 | phg+fpk |

PS2-only in chars/ (all irrelevant to BH): some model/text duplicates with no extension (`jangofett`, `c3po`, `tc14`, `chewbacca`, `wookie`, `*.SC`), stray `combo2_3a.bsa_`, and `moseisleycitizen.txt_`. PSP-only extra: `atatsmall` folder, extra riding anims. **No PS2-only carbonite/captured model**; `hanincarbonite` is on PSP. Icons: all 184 stuff/icons exist on both (bossk_icon, dengar_icon, greedo, ig88, yoda... ; `han_solo_carbonite_icon` both). There is no 'captured' character model in either build: the target stays a normal creature and `MissionWon` (see below) puts it into state `Captured` (just faces camera).
**`bountyhelmet`**: one object name in `stuff/things.gsc` / `things.psc` (same on both).

## 3. Level-side data
Keyword scan of every file (text and binary strings, gsc vs psc paired) for bounty, carbon, captur, target, hunter, mission, bountyhelmet, zuckuss: **identical counts on both builds** except these (none BH-mission related):
- `moseisley_outro/moseisley_intro1.gsc`: PS2-only cutscene scene file (7x "bounty_*" cantina door/light/pic/static objects, 1 hunter). No PSP file; harmless leftover.
- `cloudcityescape_intro/cloudcityescape_intro.psc`: PSP-only (3x bounty_cam_2/pic2/static2 objects); PS2 has intro1/intro2.
- `hothbattle_b/ai/snow_speeder.scp`: PSP-only, "captur" is Hoth tow-cable. `tatooine_d.ai2old`: PS2-only old file. `e6vehiclebonus_a.psc.bk`: PSP-only backup. `han_solo_carbonite_icon`: 2 vs 3 'carbon' strings (format difference).

Where the BH data actually lives (same on both builds):
- **`MissionMode` condition**: 28 AI files in the 10 mission levels (`ai/level.scp` + `levelN.scp`) all byte-identical. In `level.scp` Base state: `if MissionMode == 1 goto MissionMode`, then in the per-mission script (`level1/2/3/4.scp`, state Start) it sets `NumMissionBaddies`, adds locator groups `MissionSpawn`/`MissionTalk`/`MissionOutSpawn`, locks and closes doors, and **`CreateCreatures "locator=MissionTarget" "type=<X>" "script=MissionTarget"`**.
- `scripts/missiontarget.scp` (shared): target AI, `MissionWon == 1 goto Captured`, walks between locators `MissionTarget` / `MissionTarget_1`. Identical.
- Per-level `missionbaddie.scp`, `missionneutral.scp`, `missiontrooper.scp`, `missioncitizen.scp`: identical. Locators `MISSIONTARGET`, `MISSIONTARGET_1`, `MISSIONSPAWN_1..16`, `MISSIONTALK_1..22`, `MISSIONE...` are inside the `.ai2` files (identical).
- 10 mission levels and target types (mission number order matches text 35-44):

| # | Level (levels/...) | Mission script | Target type |
|---|---|---|---|
| 1 | episode_iv/blockaderunner/blockaderunner_b | level1.scp | R2D2 |
| 2 | episode_iv/tatooine/tatooine_b | level2.scp | benkenobi |
| 3 | episode_iv/moseisley/moseisley_d | level3.scp | Chewbacca |
| 4 | episode_iv/deathstarrescue/deathstarrescue_c | level4.scp | PrincessLeia |
| 5 | episode_v/hothescape/hothescape_c | level1.scp | admiralackbar |
| 6 | episode_vi/endorbattle/endorbattle_a | level2.scp | Yoda |
| 7 | episode_v/cloudcityescape/cloudcityescape_a | level2.scp | C3PO |
| 8 | episode_v/cloudcityescape/cloudcityescape_c | level1.scp | LandoCalrissian |
| 9 | episode_iv/moseisley/moseisley_b | level4.scp | LukeSkywalker_Tatooine |
| 10 | episode_v/hothescape/hothescape_a | level2.scp | HanSolo |

- **BH-only access obstacles** (`bountyhunter` key in obstacle blocks of level .txt, `bounty_*` objects: bounty_door, bounty_lineup, bounty_light_on/off, bounty_machine..., bounty_cover, stop_bounty, bountygate, bounty_a..d_start/end, bounty_mount/plat): same count on both (15 `bountyhunter` keys). These are freeplay BH doors, not the missions.
- **Cantina map (`levels/map/map`)**: `map.txt` is byte-identical; obstacle `bounty` (bounty_null, door_bounty, `camera_spline="bounty_cam"`), door `spline="mission_door" level="map"` (a door that reloads `map`, likely the mission entry), and `mission_cam` / `mission_door` / `bounty_cam` objects in map.gsc/map.psc. `map.ter` differs by 340 bytes (terrain format; not BH). Neither `map.txt` nor map AI scripts reference `MissionMode`; mission start/selection is engine/UI code.
- **What data does NOT contain**: time limit, timer, scoring, reward, "no Jedi/no blaster" rules, selection of hunter, "capture" action. `MissionWon` is set by the engine. Verify rules from PS2 code (func_map work), not from data.

## 4. The 9 level .txt files that differ (all PSP tuning, none BH)
1. `episode_v/asteroidchase/asteroidchase_a/asteroidchase_a.txt`: +`pspcharclip=100.0`, `pspparticlethin=4.5` (PSP render tuning).
2. `asteroidchase_d/asteroidchase_d.txt`: +`pspcharclip=160.0`, `pspparticlethin=4.5`.
3. `hothbattle_c/hothbattle_c.txt`: +`pspparticleclip=4.5`, `pspcharclip=90.0`.
4. `hothbattle_d/hothbattle_d.txt`: +`pspparticleclip=4.5`.
5. `hothbattle_e/hothbattle_e.txt`: +`pspparticleclip=4.5`.
6. `hothescape_c/hothescape_c.txt`: blank line and trailing newline only. (Level IS the Ackbar BH mission, but no content change.)
7. `episode_vi/deathstar2battle/deathstar2battle_a/deathstar2battle_a.txt`: +`pspcharclip=100.0`.
8. `endorbattle_a/endorbattle_a.txt`: `max_ter_groups`/`max_ter_platforms` 256 -> 258 on PSP (level IS the Yoda BH mission; terrain budget only).
9. `endorbattle_b/endorbattle_b.txt`: `story_mode_only` / `story_only_trigger` / `story_visible` flags moved between gate1a/gate1b pad objects (gameplay/freeplay fix; not BH).
Not BH related. Other non-txt differing level files (all non-BH): `.ter` (platform terrain, 14 files), `.cns` (3), `.for`, `ai_darth.scp`/`ai_obi.scp` (PSP adds `Timer > 30 goto GotoLoc`), `e4vehiclebonus enemy.scp` (firerange 30 vs 5), `cloudcityescape_c/ai/level.scp` (PSP adds `FalconDown` message logic, in mission level 8 but in non-mission branch), `endorbattle_b/c/d` ai2 and `endorbattle_b/ai/level.scp` (zip/jump flags), `jabbaspalace_e/ai/level.scp` (DisableLeia when not FreePlay). **Caveat**: `cloudcityescape_c`, `hothescape_c`, `endorbattle_a` are mission levels and have differing `.ter`/`.cns`/.scp; they are PSP-specific adaptations and should be left as PSP versions.

## 5. Other PS2-only items (stuff/, ats/, cut/, scripts/, audio, movies)
- ats/ and scripts/: identical file lists (0 PS2-only). scripts/missiontarget.scp present and identical.
- cut/: 0 PS2-only; PSP has 7 extra `.cut` files (cloudcityescape_midtro, cloudcitytrap_intro, endorbattle_outro, episode6ending, sarlaccpit_intro, speederchase_intro/outro).
- stuff/: PS2-only = Xbox/PC fonts, bmp/png/ico, `.pnt` textures (PSP has `.ppt`); nothing BH.
- levels/: PS2-only = `*.sfx_2..8` (moseisley_c/d/e), `.pad`, `.rtl2`, `.ai2old`, extensionless duplicates. No BH.
- audio: PS2-only = `spotfx.xsb/.xwb` + music/cutscene audio only. BH-ish SFX present on both: `_ui/hunter_granted.vag`, `_chars/helmetspin.vag`, `__env/carbonfreezecrane*.vag`, jango/boba/bossk/dengar/greedo/4lom/ig88 vag.
- movies: PS2 `.pss` vs PSP `.pmf`, no BH.

## Summary table
| Asset | Present on PSP? | Action needed |
|---|---|---|
| english.txt mission names 35-44, briefings 301-330, menu 345, hints 609/618/643/696/697 | Yes (identical) | none; wire UI/menu in code |
| Other languages' BH text | Yes except dutch/japanese (missing mission strings), polish/russian lack 345/696/697 | optional: copy/fall back to English |
| 10 mission level scripts (`ai/level*.scp`, `*.ai2`, `mission*.scp`, `scripts/missiontarget.scp`) | Yes, byte-identical, `MissionMode` branches intact | none |
| 10 mission levels' gsc/psc, txt, ter | Yes (PSP-adapted; 3 mission levels have PSP .ter/.cns/.txt tweaks) | keep PSP versions |
| Target characters: r2d2, benkenobi, chewbacca, c3po, princessleia, admiralackbar, yoda, landocalrissian, lukeskywalker_tatooine, hansolo | Yes (phg+fpk, same anims) | none |
| BH hunter chars: bobafett, jangofett, ig88, 4lom, greedo, bossk, dengar (+niennumb) | Yes | none (bossk/dengar are skins in chars/greedo) |
| Zuckuss | Absent on both | n/a (not in the game) |
| hanincarbonite model, han_solo_carbonite_icon | Yes | none |
| bountyhelmet (things), hunter_granted/helmetspin/carbonfreeze SFX | Yes | none |
| Cantina `levels/map/map` (bounty obstacle, bounty_cam, mission_door, mission_cam) | Yes (map.txt identical, map.psc has same names) | none |
| BH-only door/obstacle objects in story levels (`bountyhunter` keys) | Yes (same counts) | none |
| Time limit, reward, no-Jedi/blaster rules, `MissionWon` | **Not in data on either build** | must be re-created in code (BOOT.BIN), derive from PS2 function dumps |
| PS2-only leftovers (`moseisley_intro1.gsc` bounty objects, `.ai2old`, `*.sfx_N`) | No | none, not needed |

# spec_ids: PS2 Bounty Hunter mission table translated to PSP ids

Static analysis only (Python over SLUS_214.09 and BOOT.BIN, files unchanged). All PSP addresses are Ghidra (segment-offset) addresses.

## 1. Raw PS2 records (0x003f8470, 10 x 0x18 bytes, vaddr -> file offset through the ELF program headers)

Layout (all 10 records identical except the first 4 u16): +0 u16 target char id, +2 u16 level id, +4 u16 name text id, +6 u16 briefing text id (first of 3 consecutive paragraphs), +8 u32 = 250000, +0xc u32 = 50000, +0x10 u16 = 180 (time limit, s), +0x12 u16 = **0 in every record** (so it is not a stored own-index; the "index" read from `DAT_005f5514+0x12` is something the game writes at run time), +0x14 u32 = 0.

| idx | hex | target | level | name txt | brief txt |
|---|---|---|---|---|---|
| 0 | 0300 0300 2300 2d01 ... | 3 | 3 | 35 | 301 |
| 1 | 3300 0c00 2400 3001 ... | 51 | 12 | 36 | 304 |
| 2 | 0b00 1700 2500 3301 ... | 11 | 23 | 37 | 307 |
| 3 | 1200 2200 2600 3601 ... | 18 | 34 | 38 | 310 |
| 4 | ce00 4f00 2700 3901 ... | 206 | 79 | 39 | 313 |
| 5 | 0500 9000 2800 3c01 ... | 5 | 144 | 40 | 316 |
| 6 | 0700 6900 2900 3f01 ... | 7 | 105 | 41 | 319 |
| 7 | 1e00 6b00 2a00 4201 ... | 30 | 107 | 42 | 322 |
| 8 | 1700 1500 2b00 4501 ... | 23 | 21 | 43 | 325 |
| 9 | 1c00 4d00 2c00 4801 ... | 28 | 77 | 44 | 328 |

(common tail of each record: `90d00300 50c30000 b400 0000 00000000` = 250000, 50000, 180, 0, 0.)

## 2. Character ids
Character table: PS2 `0x003e4db0`, PSP `0x00245414`, stride 0x48 on both, name pointer at `+0xc`. All 240 entries compared: **239 identical at the same index**; only index 127 differs (PS2 "bat", PSP empty). All ten targets and all eight hunters have the same index and name on both builds, so the ids are portable unchanged (PSP id = PS2 id):

targets: 3 r2d2, 51 benkenobi, 11 Chewbacca, 18 PrincessLeia, 206 admiralackbar, 5 Yoda, 7 C3PO, 30 LandoCalrissian, 23 LukeSkywalker_Tatooine, 28 HanSolo.
hunters: 2 bobafett, 54 jangofett, 165 greedo, 192 ig88, 207 bossk, 208 dengar, 220 4lom, 236 niennumb.

## 3. Level ids
There are TWO tables on each build (this explains the earlier confusion):
* **level table** (PS2 `0x003ebdcc` stride 0x78; PSP `0x0024c160` stride 0x80): record +4 = path string (`episode_iv\BlockadeRunner\BlockadeRunner_B`), +8 = name string. The record's level id (3, 12, ...) indexes this table. For all 10 ids the PSP name at the same index is identical to the PS2 name, so **PSP level index = PS2 level id** (and PS2/PSP level name lists agree: 214 vs 218 named rows). Hub 0xb0 is "Map" on PS2 (PSP row 0xb0 has no name pointer in +8; 177 is DarthMaul_Intro on PSP).
* **area table** (PS2 `0x003f1250` stride 0x6c, flags byte +0x2a; PSP `0x002523dc` stride 0x70, flags byte +0x2e): 27 rows named by directory (`episode_iv\blockaderunner` ...). The flag byte with bit 0x10 (BH/Challenge capable) lives here, not in the level table. Level -> area was derived by matching the level path's directory to the area path (same result on both builds; agrees with spec_flow.md).

## 4. Final table

PSP BH-capable flag = area-table flag byte at `0x002523dc + area*0x70 + 0x2e` (= `0x0025240a` for area 0). "bounty_start" = string present in the level's .psc/.txt/.scp under `work\psp_extract\levels`.

| mission | PS2 target id / name | PSP target id | PS2 level id / name | PSP level idx | PSP area idx (PS2 area) | flag byte (PSP / PS2) | bit 0x10 | bounty_start | name text | briefing text |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 3 r2d2 | 3 | 3 BlockadeRunner_B | 3 | 0 (0) | 0x10 / 0x10 | yes | no | 35 "MISSION 1: R2-D2" | 301-303 |
| 1 | 51 benkenobi | 51 | 12 Tatooine_B | 12 | 1 (1) | 0x10 / 0x10 | yes | no | 36 "MISSION 2: Obi-Wan Kenobi" | 304-306 |
| 2 | 11 Chewbacca | 11 | 23 MosEisley_D | 23 | 2 (2) | 0x10 / 0x10 | yes | no | 37 "MISSION 3: Chewbacca" | 307-309 |
| 3 | 18 PrincessLeia | 18 | 34 DeathStarRescue_C | 34 | 3 (3) | 0x10 / 0x10 | yes | no | 38 "MISSION 4: Princess Leia" | 310-312 |
| 4 | 206 admiralackbar | 206 | 79 HothEscape_C | 79 | 10 (10) | 0x10 / 0x10 | yes | no | 39 "MISSION 5: Admiral Ackbar" | 313-315 |
| 5 | 5 Yoda | 5 | 144 EndorBattle_A | 144 | 21 (21) | 0x10 / 0x10 | yes | **yes** (endorbattle_a.psc, spline name) | 40 "MISSION 6: Yoda" | 316-318 |
| 6 | 7 C3PO | 7 | 105 CloudCityEscape_A | 105 | 14 (14) | 0x10 / 0x10 | yes | no | 41 "MISSION 7: C-3PO" | 319-321 |
| 7 | 30 LandoCalrissian | 30 | 107 CloudCityEscape_C | 107 | 14 (14) | 0x10 / 0x10 | yes | no | 42 "MISSION 8: Lando Calrissian" | 322-324 |
| 8 | 23 LukeSkywalker_Tatooine | 23 | 21 MosEisley_B | 21 | 2 (2) | 0x10 / 0x10 | yes | no | 43 "MISSION 9: Luke Skywalker" | 325-327 |
| 9 | 28 HanSolo | 28 | 77 HothEscape_A | 77 | 10 (10) | 0x10 / 0x10 | yes | no | 44 "MISSION 10: Han Solo" | 328-330 |

All ten areas (0,1,2,3,10,14,21) have flag byte exactly 0x10 on both builds, so bit 0x10 is set for every mission level (no area flag edit needed). Note: area 0x10 also carries ordinary story levels, i.e. the PSP minikit/Challenge mode can start in the same levels, so BH needs its own marker (see spec_flow/spec_coexist).

### bounty_start / other bounty strings (PSP levels)
* `bounty_start` occurs in exactly ONE file under `psp_extract\levels`: `episode_vi\endorbattle\endorbattle_a\endorbattle_a.psc` (binary; sits among spline names: `minikit_lineup2, minikit_lineup1, minikit_cam, bounty_start, default_string`). No .txt/.scp contains it. It is mission 5 (Yoda, EndorBattle_A). The other nine levels have no `bounty_start` (so the BH start position there must come from the level's own player start / mission locators, or from AI scripts).
* Other bounty strings (room/door/camera objects of the hub-style "bounty hunter access" props) exist in blockaderunner_b (.psc/.txt/level1.scp), tatooine_b (.txt + level2.scp: `bounty`, `bounty_cover`), moseisley_d, cloudcityescape_a (+ ai_bobafett.scp, level.scp), cloudcityescape_c, moseisley_b. deathstarrescue_c, hothescape_c, hothescape_a and endorbattle_a (other than bounty_start) contain no "bounty" text.

## 5. Text ids (english.txt in work\psp_extract\stuff\text)
Confirmed: 35-44 are "MISSION 1: R2-D2" ... "MISSION 10: Han Solo" in record order; the record +6 value is the first of three consecutive briefing paragraphs (301/302/303 for mission 0 etc.; paragraph 1-2 are the generic Jabba text, paragraph 3 names the target, ends "...."). Menu title 345 "Bounty Hunter Missions", 300 "Bounty". The names match the target ids above for every record (e.g. record 4 -> Admiral Ackbar -> 39; record 8 -> Luke -> 43).

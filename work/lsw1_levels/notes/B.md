# Workstream B: LSW1 level data, additive (tools\lsw1_install.py)

Status 2026-12-07: written and tested OFFLINE on chapter_01 + the real manifest (see Verification). The .gsc -> .psc step
and the audio steps can only run on the PC (they need work\lsw2psp and ffmpeg/atracdenc); everything else ran here.

## Files (all in work\lsw1_levels\tools\)
| File | What |
|---|---|
| `lsw1_install.py` | The converter. Run from LSW1-PSP. Reads build\manifest.json, writes new files under each area's `files_dir`, the level txt, cut files, the MERGED shared files, `build\pairs_lsw1.txt`, `build\area_caps.json`. |
| `l1elf.py` | Search-based anchors for the LSW1 ELF (areas 0xa8, cuts 0x40, streams 0x14, chars 0x60, levels 0x68), each with a self-check (127 areas incl. Negotiations_A, 96 cuts, 246 streams, 133 chars with TC14, 22 levels with e1_01). `install()` points LSW1-PSP's lsw1_levels / lsw1_cuttab / lsw1_chartab at it BEFORE install_lsw1_levels is imported, so `I.CUTS`, `I.CUT_AUDIO` are right on the shifted ELF (the pipeline.md 0.1 problem). Works on the unshifted ELF too. |
| `merge_shared.py` | `merge_fpk` (charstxt.fpk = LSW2 + all extras, LSW2 entries always win) and `write_text` (stuff\text\<lang>.txt = LSW2 + new ids). |
| `diner_retarget.py` | Retargets the Diner's map_e door `level=` names to manifest names (also callable standalone). |
| `build\sample_manifest.json` | Hand-written chapter_01 manifest (kept; the real one now exists). |

## What the Diner thread must call
Nothing new in diner_install.py. After `diner_install.py` (and diner_chars.py) just pass its output dir to my tool with
`--diner ..\work\diner\build\diner`. The tool (a) reads `<diner>\files` so the audio.cfg sample scan covers the Diner's
files, (b) reads `<diner>\pairs_chars.txt` for the Diner's charstxt.fpk and merges it, (c) writes a PATCHED COPY of the
Diner's `episode4ending_a.txt` (door `level=` retargeted; today only `bonus_a -> l1bonus_a` changes, because new area
names = LSW1 names except the Bonus_* collisions) and the renamed ai scripts, listed in pairs_lsw1.txt. The Diner build
dir is never edited. Because the patched copy has the same archive name as the Diner's, **pairs_lsw1.txt MUST come last
in add_files.py's list** (last-write-wins). Standalone: `python -I ..\work\lsw1_levels\tools\diner_retarget.py <diner out> <outdir> [manifest]`.
Doors whose targets are not manifest areas (maul_a, dooku_b, vader_a = LSW2's own native areas 178/185/190, which keep
their names) are listed and untouched. Door -> level routing itself is the door hook's job (manifest `native_doors`/`door`).

## PC run order (R = C:\Users\User\Documents\Mod Projects\Lego Star Wars II, after work\diner's steps 0-3)
0. Prereqs (LSW1-PSP setup, already needed by the Diner): `work\lsw1`, `work\lsw2psp`, `work\lsw2_pspdat.dat`,
   `build\lsw2_disc_audio.json`, `build\musicaudio` (`python tools\cutaudio.py --music`, ffmpeg + patched atracdenc at
   `ext\atracdenc\build\src\atracdenc.exe` or env ATRACDENC/FFMPEG). `build\cutaudio` is created by step 3 below or by `python tools\cutaudio.py`.
1. Diner: `diner_chars.py`, `make_fr_data.py`, `add_bridge*.py`, `diner_install.py` exactly as work\diner\README.md.
2. Manifest (A1), with LSW2's text so new text ids are above LSW2's: `python work\lsw1_levels\tools\lsw1_manifest.py --text LSW1-PSP\work\lsw2psp\stuff\text\english.txt` (check its own docs; the tool refuses ids that exist in LSW2).
3. Characters (C): produce their charstxt.fpk / text json (see "Inputs from other workstreams").
4. `cd R\LSW1-PSP` then
   `python -I ..\work\lsw1_levels\tools\lsw1_install.py --diner ..\work\diner\build\diner --cutaudio [--chars-fpk <C fpk> ...] [--text-add <C json> ...]`
   -> `work\lsw1_levels\build\lsw1\files\...`, `...\build\pairs_lsw1.txt`, `...\build\area_caps.json`, `...\build\lsw1\audio_files.txt`, `report.json`, `text_add.json`.
   Needs to run BEFORE the EBOOT build (A1 reads area_caps.json). Re-runnable: the .psc cache (`build\lsw1\psc`) is mtime-keyed, everything else is regenerated.
5. `python work\diner\tools\add_files.py <pspdat.dat> work\lsw1_levels\build\pspdat.dat @work\diner\build\diner\pairs_diner.txt @work\diner\build\diner\pairs_chars.txt <other diner/fr/bridge pair lists> <C's pairs> @work\lsw1_levels\build\pairs_lsw1.txt`
   (pairs_lsw1.txt LAST). It contains no `=-` lines and overwrites an LSW2 file only in the 4+10 shared ones (below).
6. Copy loose audio: both `work\diner\build\diner\audio_files.txt` and `work\lsw1_levels\build\lsw1\audio_files.txt` (`name=file` lines, destination `USRDIR\<name>`) onto the disc tree.
7. `sh work\lsw1_levels\build_lsw1.sh`.

Time (estimates): gen_disp is the cost. Negotiations_A (4.6 MB gsc) took 78 s on one core here; 91 non-status areas =
259 MB of .gsc ~ 4400 s single core -> ~75 min / N cores (about 10-15 min on 8 cores; memory ~1-2 GB per worker, use `--jobs 4` if tight). Everything else (the other converters, copies, merges) < 1 min. cutaudio: unchanged from LSW1-PSP (ffmpeg + atracdenc per track; `--cutaudio` converts only the tracks the manifest's cuts name and are missing).

## Shared files, ONE pass (the 'last write wins' problem)
Written by me as supersets of LSW2's original (never of the Diner's): `audio\audio.cfg`, `audio\music.txt`,
`scripts\script.txt` (+ the global scp/ats), `chars\charstxt.fpk`, `stuff\text\<10 langs>.txt`. The scan for sound
samples covers my files AND `<diner>\files`; music registers ALL converted LSW1 tracks (superset of DexInside/DexOutside)
and `cutscene "X"` lines; so the Diner's own versions of these files are superseded when pairs_lsw1.txt comes last.
The `.vag` samples are copied under `audio\_soundfx\...` (new names only). `install_sfx` still enforces the 920-sample cap.
Check: the tool refuses to run if a pair would overwrite an LSW2 file other than these (and the Diner's own area files).

## Reuse vs copy (per the task)
By import from LSW1-PSP/tools/install_lsw1_levels.py (parameterised already): `gen_psc` (the gen_disp call; `TEMPLATE` is
overridable with `--template`), `ptl_add_shared`, `anm_filter`, `install_globals`, `install_sfx` (only `I.FILES`, the scan
dir, is swapped), `install_music`, `MUSIC`, `CUTS`, `CUT_AUDIO`, `lsw2_disc_audio`; `forcefile.convert/blowups`,
`terfix.door_unlink/terlist_needed/platform_count`, `gen_disp.obstacle_fix`, `fpk`.
Copied + modified (hard-coded LSW2 slots, replaced by manifest-driven new records): the main() body (area-record
assignment/`take`/`used={68}`/re-homing, `MAP`, `SPARE_LEVELS`, `ENDING_AREAS` (incl. area 59!), `NATIVE_AREAS`, the `dels` deletes,
`install_hub`, `install_title/legal`), `level_txt` (now from manifest character NAMES + manifest area names + ONE template
`levels\episode_iv\blockaderunner\blockaderunner.txt`), `level_text` (rewrote LSW2 text ids 600-659, HUB_HINTS, EPISODE_TEXT, id 20: all dropped).
Not used at all: patch_boot, charslots, hub_residents, prx loader, HUB_PARTY, set_hub_door_names, disc-id and recap-movie patches.
Kept as in LSW1-PSP: per-area file set (anm cns for ptl rtl ter txt, ai\*), chapter-level scripts into the level dir, `cutscenes_start`
block + `level_intro`, `holdaudio`, Podrace `P2_SHARE` (player 2 uses player 1's pod; the 7-character limit was already applied by A1: manifest `dropped`), `CHAR_ALIAS`.

## Name renaming
`ren` = {lsw1_name -> manifest name} for the names that differ (today only bonus_a, bonus_status -> l1bonus_a, l1bonus_status).
Applied (word-boundary, case-insensitive) to area .txt (`other_level=`, door `level=`), ai\*.scp/.txt, chapter scripts, cut .txt, the Diner doors/ai.
Areas that are not in the manifest (natives) are never renamed. The tool also fails if a manifest area name equals an LSW2 area name (checked against BOOT.BIN, pass `--boot`).

## Text ids (no LSW2 id overwritten)
* Level names and the 5 crawl paragraphs: manifest `name_text` / `crawl_text`..+4 (ids chosen by A1 above LSW2's max) get LSW1's strings from
  `lsw1_name_text` / `lsw1_crawl_text` (LSW1 stuff\<lang>.txt, English fallback; empty paragraph = bare id like LSW2). Ending levels have -1: nothing.
* `SetHint "id=N"` in LSW1 scripts uses ids 600-659 = LSW2's own hint texts. Instead each used id gets a NEW id: first free ids inside 600-699 (absent from LSW2's text), then above the max; the scripts are rewritten and the LSW1 string is appended under the new id (`text_add.json` lists all). `--no-hint-remap` keeps the old ids.
* The tool aborts if any id it would add already exists in LSW2 english.txt. Files written: `stuff\text\<lang>.txt` = LSW2's file + appended lines.

## Inputs from other workstreams
* C (characters): either their own pairs for `chars\...` files, with the registry given to me as `--chars-fpk <their charstxt.fpk>` (each extra is "LSW2's + own entries"; I union them, LSW2 wins on conflict, reported) and their character-name / text-id strings as `--text-add file.json`: `{"<new id>": "string"}` or `{"<id>": {"english": "...", "french": "..."}}`. They must NOT put `stuff\text\*.txt` or `chars\charstxt.fpk` into their own pairs, or they must come before pairs_lsw1.txt (mine then wins and contains theirs only if passed here).
* A1: reads `build\area_caps.json` `{"<AreaName>": {"terlist": N, "platforms": N}}` (every area with a .ter; max(256/128, needed)). Names = manifest `name`.
* Character names in level txt = manifest `party/residents/cutscene` verbatim (CHAR_ALIAS anakin_vader->darthvader). C's registry names must match.

## Verification done here (all offline, scratch in /home/user/w/scratch_b)
* l1elf.py found 127 areas, 96 cuts, 246 streams, 133 chars, 22 levels on the (shifted) ELF; each sentinel checked. `I.CUTS` and `I.CUT_AUDIO` populate (96) after `install()`.
* Full run (`--no-psc`) with the REAL manifest (18 levels / 106 areas) against a mock LSW2 tree + the real chapter_01/map data: 147 files for the mock tree
  (only chapter_01 has sources here), 0 `=-` lines, area dirs = manifest files_dir, chapter_01 level txt (characters, streaming incl. status area, cutscene blocks) inspected, door/other_level names intact.
* Retarget tested with the real map_e.txt (+ a synthetic Bonus collision manifest): `level="bonus_a"` -> `l1bonus_a` only; natives reported.
* Shared merges tested with mock inputs: charstxt union (LSW2 2 + Diner 2 + C 1), text append + 'id exists' abort, audio.cfg/music.txt/script.txt appended, 'would overwrite LSW2 file' guard (including the Diner pairs exemption).
* gen_disp.gen on Negotiations_A ran (numpy OK): 3.4 MB DISP in 78 s. The .psc container step (build_scene) needs the LSW2 template psc: PC only. Pool worker import path checked (errors surface cleanly).
* LSW1-PSP/tools and work\diner untouched (no pyc left behind: the tool sets `sys.dont_write_bytecode`).

## Risks / open
1. .psc generation, music/cut audio, audio.cfg merge with real LSW2 files were NOT run here. First PC run: read the WARNING lines (missing .gsc is fatal; missing cuts/audio warn).
2. `SetHint` new ids: whether the engine caps hint ids/seen-flags to 600-699 is unknown (new ids prefer free slots in that block, then go above). If hints misbehave, run with `--no-hint-remap` (then they show LSW2's hint texts).
3. Level txt template = LSW2 Blockade Runner's; its other keys (settings, `music=`) apply to every LSW1 level. If LSW1 music .at3 are missing the template's LSW2 music stays.
4. Intro cut areas: `level_intro` + `cutscenes_start` are as LSW1-PSP did; cutscene names live in one flat namespace `cut\lsw1\` (no clash with LSW2).
5. `.par`/`.pad`/.sfx of LSW1 areas are not copied (as LSW1-PSP did for levels; only the hub kept `.par`). Negotiations_C has a .par.
6. Level types / records / ids are A1's; I rely on manifest `kind` for status (no files) and cut areas.
7. Area path vs files: engine loads `levels\<path>\<name>.*`; I assert files_dir ends with the area name and begins `levels\lsw1\`.
8. Memory: LSW1 scenes at the arena limit (Bonus_A was 56 KB short before gen_disp mesh dedup); not re-verified.

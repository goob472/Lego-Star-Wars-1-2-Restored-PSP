# PC run: `tools\pc_run_all.py`

One script runs the whole LSW1-levels pipeline on the owner's PC (R = `C:\Users\User\Documents\Mod Projects\Lego Star Wars II`).
It never starts PPSSPP and never modifies `output\`, `work\diner`, existing `work\testgame\*` folders or its input pspdat.dat.
It writes only `work\lsw1_levels\build\**`, `work\inject\out_lsw1` and the NEW folder `work\testgame\LSW2_LSW1_levels`.

## How to run (from R, PC python)
```
python work\lsw1_levels\tools\pc_run_all.py --dry-run          # print every command first, writes nothing
python work\lsw1_levels\tools\pc_run_all.py                    # all 8 steps, stops at the first failure
python work\lsw1_levels\tools\pc_run_all.py --from install      # resume (name or 1-8)
python work\lsw1_levels\tools\pc_run_all.py --only build        # one step
python work\lsw1_levels\tools\pc_run_all.py --keep-going        # do not stop on failure
```
Other options: `--jobs N` (default auto = min(cpus, RAM/2.5 GB, 8)), `--timeout-scale 2`, `--base F` (input pspdat.dat),
`--diner-archive F` (use a finished Diner archive, e.g. `work\diner\build\pspdat_walkway_vis_v8.dat`, as base and skip the
Diner pair lists), `--bridge-pairs F`, `--sh C:\Program Files\Git\bin\sh.exe`, `--text-add F...`.
Re-running is safe: every step regenerates its outputs; step 8 deletes and rebuilds only a folder carrying its own marker file
`.pc_run_all_created`. Later steps re-derive what preflight found, so `--from`/`--only` work in a fresh shell.

## Steps, commands, timeouts, expected duration
| # | step | what | timeout | expected |
|---|---|---|---|---|
| 1 | preflight | python >= 3.8, numpy, inputs, Diner outputs, base pspdat, ffmpeg/atracdenc, sh, zig, disk (fail < 15 GB, warn < 40 GB), test template | 5 min | seconds |
| 2 | manifest | `python -I tools\lsw1_manifest.py --text LSW1-PSP\work\lsw2psp\stuff\text\english.txt` | 10 min | < 1 min |
| 3 | chars | cwd `LSW1-PSP`: `lsw1_chars_install.py ..\work\lsw1_levels\build\lsw1chars` | 1 h | 2-10 min (ghg2phg per character) |
| 4 | install | cwd `LSW1-PSP`: `python -I ..\work\lsw1_levels\tools\lsw1_install.py --diner ..\work\diner\build\diner --jobs N --chars-fpk <lsw1chars charstxt.fpk> [--text-add ...] [--cutaudio]` | 4 h | 15-30 min on 8 cores, ~75 min per core-hour of gen_disp (B.md: ~260 MB .gsc); 1-2 GB RAM per worker |
| 5 | addfiles | `work\diner\tools\add_files.py <base> work\lsw1_levels\build\pspdat.dat @lists...` then read-back of every pairs_lsw1 name | 1 h | 1-5 min |
| 6 | build | `sh work/lsw1_levels/build_lsw1.sh` (zig via inject.py) | 1 h | 2-10 min |
| 7 | verify | `verify_tables.py BOOT EBOOT`, `post_chars.py --check EBOOT`, "all checks passed" found in `06_build.log` (inject.py's loader simulation + opcode scan) | 15 min | < 1 min |
| 8 | assemble | copy `work\testgame\LSW2_Diner_route` -> `work\testgame\LSW2_LSW1_levels`, swap in our EBOOT.BIN (and BOOT.BIN if the template's equals its EBOOT) and pspdat.dat, copy loose audio into `PSP_GAME\USRDIR` | 1 h | 1-5 min (size of the template) |

`--cutaudio` is passed only when both ffmpeg (env FFMPEG, PATH, or `tools\downloads\**\ffmpeg.exe`) and atracdenc (env ATRACDENC,
`tools\atracdenc_build\build\atracdenc.exe`, or `LSW1-PSP\ext\atracdenc\build\src\atracdenc.exe`) are found; otherwise only a warning.

## add_files order (step 5)
base pspdat (default `LSW1-PSP\work\lsw2_pspdat.dat`; the Diner archives were built from the BH release pspdat that lsw2psp was
extracted from; preflight compares its size with `output\**\pspdat.dat`) then, in this order:
`work\diner\build\diner\pairs_chars.txt`, `work\diner\build\fr\pairs_fr.txt`, the bridge/walkway list (auto-detected as
`work\diner\build\bridge*\**\pairs*.txt` or `walkway*\**`, preferring "vis"/"walkway", warning when several exist),
`work\diner\build\diner\pairs_diner.txt`, `work\lsw1_levels\build\lsw1chars\pairs_chars.txt` (supersedes the Diner's charstxt.fpk),
`work\lsw1_levels\build\pairs_lsw1.txt` LAST (patched Diner map_e + merged shared files win). Every `name=file` source is checked to exist.
If the bridge list is wrong or ambiguous, use `--bridge-pairs`, or `--diner-archive` with the known-good Diner archive.

## Logs
`work\lsw1_levels\build\logs\<NN>_<step>.log` (full output, teed to the console), `summary.txt` / `summary.json` (step, rc, seconds,
key output files present; results of earlier partial runs are kept and updated per step). rc 124 = timeout (process tree killed).

## What to report back
1. `build\logs\summary.txt` (whole file) and, for any failed step, the last ~60 lines of its log.
2. Preflight WARNING lines (which bridge list and base pspdat were chosen, audio tools, sh found).
3. Step 4: the `WARNING:` lines of `04_install.log` (missing .gsc is fatal, missing cuts/audio warn), `build\lsw1\report.json` highlights, wall time and `--jobs` used.
4. Step 3: `build\lsw1chars\report.json` `missing`/`errors`/`copies_lsw2_model`.
5. Step 6/7: the "RESULT: all checks passed" line, EBOOT sha1, VERIFY OK, post_chars `--check` counts (19 sites + 5 E1 sites).
6. Step 8: hashes line and the loose-audio count. Then the owner opens `work\testgame\LSW2_LSW1_levels` in PPSSPP himself.

## Notes
- sh: `build_diner.sh` was run with a POSIX `sh` on the PC; the tree does not record which. The script looks for `sh` on PATH, Git for
  Windows (`bin\sh.exe`), busybox; it puts the running python's folder (and Git's `usr\bin`) first on PATH because `build_lsw1.sh` calls `python`, `grep`, `awk`, `paste`.
- Step 3 reads `LSW1-PSP\build\lsw1native\pairs.txt` (written earlier by `diner_chars.py`), step 4 needs `LSW1-PSP\build\lsw2_disc_audio.json`.
- Step 6 must follow step 4 (area_caps.json) and step 3 (chars.json); that is the order here.

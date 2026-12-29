# Handoff: LEGO Star Wars 1 & 2 Restored PSP, moving to the Mac mini M4

Written 2026-12-11 on the Windows PC (Intel i5-7300U, 2 cores). Read this first in the new session, then `work/lsw1_levels/STATUS.md`,
`work/lsw1_levels/AUDIT_2026-12-10.md` and `PROJECT_NOTES.md`. The paths below are relative to the project folder.

**State on 2026-12-11.** The last public release is v0.2.0. The repository also holds everything after it: whole character
capes and hair (strips continued across batches, two-sided materials as on the PS2), the Mac Setup, the tests, and these changes
asked for by the owner: no conversion of old saves (nobody had installed the port), co-op tests set aside.
Last full test run on Windows (normal speed, one emulator): LSW1 sweep 105 of 105 areas load; level endings 21 of 22 (see Vader_C in
section 7); LSW2 sweep all areas, all at 63 fps when the PC is not busy; bonus areas, shops, shop pages, True Jedi targets, status
pages, minikits, Diner door information, story-only chapters, ship icons and both character grids pass. Gunship A holds 60-61 fps.

## 1. What the project is

A faithful port of LEGO Star Wars 1 (PS2) into the PSP engine of LEGO Star Wars II, so that one PSP game holds both. Target: the
owner's PSP-2000. Players build it from their own discs with Setup; no game data is ever shipped. Public repository (code only):
`goob472/Lego-Star-Wars-1-2-Restored-PSP`.

## 2. What the owner wants from the Mac session

1. **Much faster testing.** Fast-forward is allowed from now on, and so is every other optimisation: several emulators at once, no
   window, saved states, skipped menus. This replaces the older rules "tests at normal speed", "one emulator at a time" and "1080p
   tests" wherever a test does not need them. Goal: quick iterations on the whole project.
2. **A Mac version of Setup** with every feature of the Windows one. The code is prepared (section 5), but has never run on a Mac.
3. Then carry on with the project (section 7).

Suggested order: A. move and check the files (3), B. get one emulator under control (4.1-4.3), C. build and compare Setup (5),
D. fast parallel test suite (4.4-4.7). C does not depend on D.

## 3. Setting up the Mac

Everything of ours is in this repository: code, tools, the tests (`work/lsw1_levels/build/test`, `work/diner/test/route`,
`work/hd_tex/test`), our patched ATRAC3 encoder (`tools/atracdenc_build`, full source, LGPL), the files of the earlier installer
that the build needs (`LSW1-2-restored-psp/tools`, `LSW1-2-restored-psp/installer/data/main.js`) and the Mac Setup (`tools/mac`). Nothing has to be copied from the old PC except the game data, which the owner
copies by hand. The repository never holds game data.

1. `git clone` the repository into a folder that is not synced to iCloud, on the normal case-insensitive macOS file system. Work on a
   branch; commit at landmarks.
2. Game data the owner copies (same paths as here; all of it comes from the discs and must never be committed):

| Folder | What | Needed for |
|---|---|---|
| `LEGO Star Wars 1 - PS2`, `LEGO Star Wars II - PS2`, `LEGO Star Wars II - PSP` | the three extracted discs | everything: Setup, builds |
| `LSW1-PSP/work`, `LSW1-PSP/build` | extracted files of both games, LSW1's ELF | developer build, tools, audits |
| `work/inject/in` | LSW2's unmodified BOOT.BIN | developer build |
| `work/lsw1_SLUS_210.83.elf` | LSW1's program | address work |
| `work/diner/build`, `work/hubmod/levels` | the Diner archive and hub data built from the discs | developer build (`--diner-archive`) |
| `work/hd_tex/build`, `work/hd_tex/hd_mods`, `work/hd_tex/src` | HD texture build | HD variant |
| `work/dump_psp`, `work/dump_lsw1`, `work/dump_ps2`, `work/asm_psp`, `work/asm_ps2`, `work/ghidra` | decompiled code of both games | reverse engineering (optional) |
| `work/testgame/LSW2_LSW1_levels` | the test copy of the game | tests (can also be made with the build: `assemble` step) |
| `work/lsw1_levels/build/test/save_*`, `work/harness/save*` | game saves the tests start from (shops, Diner) | those tests |
| the newest Windows output (`LSW1-2 Restored PSP` folder and `.iso`) | reference | comparing the Mac Setup |

   If a folder is missing, most of it can be made again from the discs: `python tools/full_build.py --dev --lsw2-psp ... --lsw2-ps2 ...
   --lsw1-ps2 ... --out OUT --work WORK` leaves the whole developer tree, extracted files included, under `WORK/root`. Only the
   decompiled code needs Ghidra again (`tools/ghidra_scripts`).
3. `git config core.autocrlf false`. Hook lists (`work/lsw1_levels/src/hooks_*.txt`) and `.sh` files must have LF line ends.
4. The project's working rules are in section 6; there is no memory from the PC on the Mac.

### Programs on the Mac

| On Windows | On the Mac |
|---|---|
| Python 3.14.7 (Windows: `tools/venv`) | Python 3.14; `pip install numpy==2.5.5 pillow==13.0.0 websocket-client==1.9.2 capstone==5.0.9 pyinstaller==6.22.3 PySide6-Essentials==6.12.1` |
| Zig 0.17.1 (compiles our PSP code) | the `aarch64-macos` download of exactly **0.17.1**, unpacked as `tools/zig-aarch64-macos-0.17.1`. `inject.py`, `pc_run_all.py` and `full_build.py` already look there |
| PPSSPP 1.20.4 | the newest PPSSPP, built from source with `tools/ppsspp/ppsspp_2.0_lsw.patch` in `~/dev/PPSSPP-latest` (since 2026-12-28, at 5116eb3: it has fixes for ad hoc; the patch fits as it is; `git clone --recurse-submodules`, then `cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -DHEADLESS=ON ..`), or 2.0 in `~/dev/ppsspp-2.0`, which the tests take if the first is not there: `PPSSPPHeadless` for the tests, `PPSSPPSDL` (windowed) for play tests and `PPSSPP_WINDOW=1` tests (since 2026-12-16; the 1.20.4 build, section 4, is retired) |
| FFmpeg | audio: not needed, `tools/mac/vag2wav.c` replaces it; XMB background: `tools/mac/build_tools.sh` builds a small one |
| `atracdenc.exe` | `sh tools/mac/build_tools.sh build_setup/mac/bin` |
| `tools/fastlib/build/lswfast.dll` (the converters' slow loops in C, #82) | `lswfast.dylib`: `full_build.py` and `build_setup.py` make it themselves, with Zig or `cc` |
| Xcode | only the command line tools: `xcode-select --install` |
| Ghidra, JDK | only for new reverse engineering; the decompiled code is already in `work/dump_*` |

**First check:** run the developer build (`python work/lsw1_levels/tools/pc_run_all.py --diner-archive work/diner/build/pspdat_walkway_vis_v8.dat`)
and compare `work/inject/out_lsw1/BOOT.BIN` with the one inside the Windows output (SHA-256). Same Zig version and same input should give the
same file. Explain any difference before building on it. `work/lsw1_levels/tools/pc_run_all.py` is the build driver;

## 4. Fast testing

### 4.1 Why it is slow today
Full run on the PC (2 cores / 4 threads, Intel i5-7300U): **about two to three hours**. Nearly all of that is waiting:
- the game runs at normal speed, on purpose so far;
- `check_level_end.py` starts the emulator and a new game for each of 22 cases: about 2 minutes each, for a check of a few seconds;
- tests wait in real time (`time.sleep(5)`), and everything runs one after the other;
- there are too few cores to run several emulators.

### 4.2 Emulator: use the windowless version
PPSSPP has a "headless" program (`headless/Headless.cpp`). Read in the source of v1.20.4:
- `--debugger=PORT` starts the same WebSocket debugger our tests use, with the port per instance. It starts **stopped**, so
  send `cpu.resume` after connecting.
- it sets `fastForward = true`, so it is not held to 60 frames per second;
- `--state=FILE`, `--timeout=SECONDS`, `--graphics=gles|software|null|vulkan`, `-r/--root`, `-m/--mount`.

Not checked, try these first:
- how the memory stick folder is set per instance (saves must not be shared). `XDG_CONFIG_HOME` is not used on macOS; in the windowed
  version the default comes from `DarwinFileSystemServices::appropriateMemoryStickDirectoryToUse()`;
- whether the game runs through with `--graphics=null` (fastest) or needs `software`/`vulkan`. Our tests read memory, but the game waits
  for the GPU, and some tests count drawn things;
- whether controller input through the debugger works there (`input.buttons.press`, `input.analog.send`);
- the build: a comment in Headless.cpp says CMake builds both versions on non-Windows systems. Details are in PPSSPP's wiki.

Neither of the two debugger parts read (game, client configuration) has a request for saved states or speed; the others were
not read. If there is none, **add it to our own PPSSPP build**: e.g. `savestate.save`, `savestate.load` (calling `SaveState::Save/Load(path, slot,
callback)` from `Core/SaveState.h`) and `emulator.speed`. That replaces the Windows tricks (menu commands, clicks on an invisible
button) for good. Keep the patch as a file in the project; PPSSPP is GPL, so a build that is passed on needs its source.

### 4.3 What has to change in the test code
`tools/harness/fast.py` is the base of nearly every test (`lt.py` -> `check_level_end.start()` -> all others). Windows-only parts:

| File | Windows-only | On the Mac |
|---|---|---|
| `tools/harness/fast.py` | window handles, menu commands 40034/40035 for saved states, click for fast-forward, PrintWindow, process lookup | headless + debugger requests; process by `Popen`/`ps` |
| `tools/harness/killmine.py` | `win32api`, `taskkill` | pid + start time from `ps -o lstart=`; `os.kill` |
| `tools/harness/coop.py` | PowerShell, `PPSSPPWindows64.exe`, ports from `Get-NetTCPConnection` | give each player a fixed port |
| `work/lsw1_levels/build/test/wincap.py` | PrintWindow | `screencapture -l WINDOWID` (needs the Screen Recording permission, granted by the owner) |
| `work/lsw1_levels/build/test/lt.py` | exe path; **switches fast-forward off** (`Fast.fast = lambda ...`, `fast=False`, `fast_after=None`) | remove that switch, new path |
| `check_autohints.py`, `check_diner_exit.py`, `check_diner_npcs.py`, `check_level_end.py`, `tools/watch_run.py` | `taskkill` (some by program name!) | `killmine`; never by name, or parallel tests end each other |

Put the operating system parts in one module (`tools/harness/plat.py`) and keep Windows working. Port, memory stick and symbol file
must become values of the instance: today port 45011 and one folder are fixed in many places.

### 4.4 Emulated time instead of real time
With fast-forward, `time.sleep(5)` is an unknown amount of game time. Replace waits with `wait_frames(n)` (counts the PSP's clock
ticks, correct at any speed) and time limits with "n emulated seconds, plus a generous real limit for hangs". Do this in the helpers
first (`start`, `wait_area`, `safe`), then in the tests.

### 4.5 Saved states instead of new games
Once per build: start, new game, reach the hub, save a state "hub"; also one per group of tests (Diner, co-op lobby, each level just
before its ending). Every test starts from a state. A state contains the **old game code**, so name it after the hash of BOOT.BIN and
pspdat.dat and throw it away when either changes. Keep at least one test that starts cold.

### 4.6 Run in parallel
One runner (`tools/regress/run.py`): job list, N workers, each with its own port (e.g. 45100 + n), memory stick copy, log and result
line; one summary; failed jobs are repeated once **alone** before they count as failed. Start with 4 workers, measure, go up while it
still gets faster. Suggested commands: `quick` (what the last change touches, a few minutes), `full` (before a release), `--only NAME`.

| Group | Parallel and fast? |
|---|---|
| `sweep.py` (105 LSW1 areas), `sweep_lsw2.py` (LSW2 areas) | yes, split by area. Without the frame rate part |
| `check_level_end.py` (22 cases) | yes, biggest gain with saved states |
| shops, status pages, kits, icons, grids | yes; each needs its own save folder |
| co-op (`coop_diner.py`, `coop_grid.py`) | pairs; give each pair its own ad-hoc server and ports. Timing is delicate: fast-forward only if it proves stable |
| frame rate (`fps_long.py`, the 50 fps limit of the sweeps) | **no**: alone, normal speed, real graphics |
| pictures for the owner | no: windowed, normal speed |

### 4.7 When is the fast suite good enough?
- It gives the same result as the slow one on the same build, three times in a row.
- It notices a broken build: break something on purpose (an area, a level ending, a save) and see it fail.
- A speed-related failure is never called a game fault before it fails at normal speed, alone. Emulated frame rates are no proof for
  the real PSP-2000.

### 4.8 Known traps
- Polling memory without pauses slows the game and looks like a hang; a stopped emulator for too long drops a co-op connection.
- A bare jump into an area skips the set-up of the real entrance (Diner 59, free-play areas 60...): use `realwarp.py`,
  `check_pause_diner.py`.
- `kamino_c` (244) is always reported by the sweep: the player walks on into 245 and that area's 45 pickups are counted. Not a fault.
- `work/lsw1_levels/build/test/regress_all.sh` is today's full run (sweeps, level endings, LSW2 areas, menus, co-op), one emulator,
  normal speed: the baseline the fast suite has to match.
- `sweep.py` resumes from its result file; delete it for a fresh run.
- Two tests at once on one port disturb each other and look like crashes. This happened on 2026-12-11.
- The boot sometimes stalls at pc 0x08000000 right after an emulator was closed; `start()` tries again.

## 5. Setup for the Mac

### Prepared on the PC
- `tools/mac/build_setup_mac.sh`: **one command on the Mac**; result `dist/LSW1-2-Restored-PSP-Setup-macOS/Setup.app` and a zip.
- `tools/mac/build_tools.sh`: builds the helpers: atracdenc, vag2wav and a small FFmpeg 9.1 (LGPL; source from ffmpeg.org, checksum pinned; it reads
  one frame of LSW1's intro movie for the XMB background). The first build needs the network.
- `tools/mac/vag2wav.c`: replaces FFmpeg for the audio. Gives the same samples as FFmpeg for all 121 stereo tracks (`check_vag2wav.py`).
- `build_setup.py`, `setup_app.py`, `full_build.py`, `cutaudio.py`, `inject.py`, `pc_run_all.py` know macOS; Windows behaviour unchanged.
- File lists are sorted the Windows way where the order could choose between two files of the same name.

```sh
sh tools/mac/build_setup_mac.sh
```

### It must offer the same as Setup.exe
The same window (`tools/setup_ui.py`): the three discs by drag and drop or Browse, a save folder for the finished .iso, optional PS2 HD
textures, a progress bar with a one-line log, clear errors for a wrong disc, resuming after an interruption, `--cli`, no game data inside, licence files.

### Check, in this order
1. `Setup.app/Contents/MacOS/Setup --cli --lsw2-psp "LEGO Star Wars II - PSP" --lsw2-ps2 "LEGO Star Wars II - PS2" --lsw1-ps2 "LEGO Star Wars 1 - PS2" --out OUT --work WORK --iso`
2. Compare with the Windows output: `python tools/compare_trees.py` (and `--dat` for the archive). Everything should be identical except
   the converted `.at3` sound files: the encoder works with floating point numbers, so small differences are possible. Then compare
   file count, length and decoded sound instead, and listen to a few. Note the exact list of differing files.
3. Again with `--hd`. Picture conversion uses numpy and Pillow in the same versions, so differences need an explanation.
4. Once through the window, with a path that contains spaces, and once with a wrong disc.
5. The ISO in PPSSPP and on the PSP-2000.
6. Scan the package for private text (name, e-mail, home folder) and game file types; `build_setup.check_clean` does part of it.

### Likely trouble
- **Workers:** the build starts itself again for each script (`setup_app.run_script`) and for multiprocessing (`mp_child_main`,
  `freeze_support`). If the sound step hangs, look there first. Child processes may also flash in the Dock.
- **The window** is `tools/setup_ui.py` (Qt through PySide6), one file for both systems: change the look there, never per system. After a
  change run `python tools/check_setup_ui.py --shots DIR` on both and compare the pictures (and
  with `docs/setup_window.png`); only the system font and window frame may differ.
- **Inside the .app** nothing may be written. The window presets no save folder; the player picks one.
- **Gatekeeper:** without a paid Apple developer certificate the app is only ad-hoc signed. After a download, macOS blocks it until the
  player allows it under System Settings > Privacy & Security > Open Anyway. Say so in the readme. Signing and notarising properly needs
  the owner's own Apple developer account: the owner's decision.
- Built on Apple Silicon it runs only there (macOS 12 or newer is the aim for the helpers; PyInstaller's result follows the Python used). Intel
  Macs would need a second build.
- The readme and the release text need a Mac section. Publish only after the owner has seen it.

## 6. Rules that still apply
- Stay faithful to the original LSW1; decide port questions yourself, no stand-ins. **Never change gameplay or design without the owner's
  OK.** LSW2's own levels stay as they are.
- Original bugs (audit section 2) and cut content (sections 3 and 4) wait for the owner's decision.
- Commit at landmarks, **without attribution lines** in commits or pull requests.
- The repository is public: never commit discs, extracted files, dumps or private data (name, e-mail). On the PC, publishing went
  through a separate scrubbed clone and its own session. On the Mac, a separate session that the owner starts does the publishing,
  with the same rules:
  - Author and committer `lsw-port` with a no-reply address (set `git config user.name` / `user.email` in the clone), dates in UTC,
    no attribution or session trailers in commit messages. The owner's name never appears; write "the owner".
  - **One source of truth.** From the move on, the public repository is the project's history: the Mac works in a clone of it and
    pushes there directly (its commits are already clean). The PC's own repository has a different history (the public one is a
    scrubbed rewrite with other commit ids), so the two cannot be merged or pushed to each other, and the PC's publishing (which copies
    whole changed files into the public clone) must not run again, or it would overwrite the Mac's work. Any later work on the PC starts
    from a fresh clone of the public repository.
  - Push to `lsw1-faithful-port` as a fast-forward only; `main` stays as it is. Never delete or move an existing tag or release without
    the owner's word. A release only on the owner's OK, given in the session or passed on by another session on the owner's behalf;
    the same scan applies.
  - The public `.gitignore` is the repository's own (it also covers `LSW1-2-restored-psp` and `docs/screenshots`): edit that one.
  - Before every push, scan every added or changed file: names, e-mails, home folders (`/Users/...`), machine names, tokens; no game
    file types (`.dat .bin .iso .elf .prx .ter .psc .phg .ghg .at3 .vag .pmf`, saves, pictures other than `docs/screenshots`), and
    no file identical to one from the discs (hash them against the extracted disc files). Upstream licence notices (atracdenc) stay.
    Release data (`tools/release_data`) must pass `make_release_data.py`'s audit (0 hits). Anything that fails: stop and report.
    Details: also check commit messages and release and tag text; hash every added or changed file against all entries of the LSW2
    `pspdat.dat` archive (size first, then SHA-256), not only against extracted folders; check magic bytes (ELF, PSP, PBP, RIFF, CSO,
    PMF, VAG) and NUL bytes in added text files. Known harmless hits: the upstream atracdenc authors' e-mails, random letters inside
    the base64 of `eboot_full.json`; in a Setup zip the compressed Python modules must be unpacked (zlib) and scanned, and show
    Python/NumPy authors' e-mails, a CI runner path, the docstring name "Galahad" and private IP ranges, none of them ours.
  - After a push: `git ls-remote` shows the new tip and GitHub shows the author `lsw-port`; for a release file, download it again and
    compare its SHA-256.
  - The public `.gitignore` hides `build/` folders except the tests: new test files must be `*.py`, `*.sh` or `*.ini` in
    `work/lsw1_levels/build/test`.
  - Mac Setup zip for v0.3.0: scan it the same way (unpack it, look inside the app's bundled code), then upload it to the existing
    v0.3.0 pre-release with `gh release upload` and note its SHA-256 in the release text. The owner signs in to GitHub on the Mac.
- Proof comes from memory, hashes and code, not from looking at pictures. Pictures for the owner: capture the window.
- Report often and in plain words. Work on every feature or fix request until it is 100% complete and verified: keep iterating (new causes, new approaches) instead of stopping after a number of failed tries (the owner, 2026-12-11). Stop only processes you started.
- Prefer fixes that do not use processor time on every frame: the PSP-2000 is the target.

## 7. Open project work
Update 2026-12-12: the Mac session keeps the current open list in `work/lsw1_levels/REVIEW_2026-12-12.md`; the items below
are the hand-off state. Since then: the Vader_C ending is found and ported (it is in LSW1's damage function, not in the
area code; `check_level_end.py vader_c` / `vader_c_fp` PASS), the fast test harness runs on the Mac (section 4), and the
co-op tests, Yoda's hover, the LOD decision and the Mac Setup are still open.

- **Owner's own items**: the Mos Eisley walk-in is the owner's to try; the owner decides on the original LSW1 bugs and the cut
  content in sections 2-4 of `work/lsw1_levels/AUDIT_2026-12-10.md`. Change nothing there without the owner's OK.
- **Vader_C ending test** (`check_level_end.py vader_c`): fails, and fails in the same way on LSW2's own Vader_C
  (`build/test/vader_lsw2.py`), which runs the same code. Setting the opponent's hearts to zero is not a defeat for the game. The
  test needs a real hit (the damage call) before it can prove the ending; nothing points to a port fault.
- **Co-op tests** (`coop_diner.py`, `coop_grid.py`): set aside by the owner. Both failed to start (debugger connection refused
  right after launch); not looked into.
- **Yoda's hover**: in Count Dooku's area (312) the six hover animations load, but the test cannot make Yoda player 1, so the move
  itself is not played by a test.
- **Not proven by a test**: the Gunship's hearts and blast rule, scraping out of sight, slippery ground, a real podrace drive.
- **Small known deviations**: allied ship wobble, player bolt radius, the generic sabre colour, no rumble (the PSP has none).
- **Scene detail (LOD)**: open decision, see STATUS.md.
- **Mac Setup**: built and cross-checked from Windows only; must be built and compared on the Mac (section 5). Once it passes,
  the owner wants its zip added to the v0.3.0 pre-release on GitHub (Windows only so far), through the publishing rules in section 6.
- **Fast test harness**: to build on the Mac (section 4).

## 8. First message for the new session

> Read docs/HANDOFF_MAC.md completely. Check that the game data folders from section 3 are there and set up the programs.
> Then build one headless PPSSPP and show me one test running with fast-forward, build Setup for the Mac and compare it with the Windows
> output, and after that make the fast parallel test suite. Fast-forward and all other speed-ups are allowed.

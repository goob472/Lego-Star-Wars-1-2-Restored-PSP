# Setup: building a test copy of the game

Everything here runs on 64-bit Windows. The repository holds no game data, so you need your own, legally obtained
copies of three discs: disc images or folders they were extracted to.

## 1. Game discs

| Option | Disc | The folder must contain |
|---|---|---|
| `--lsw2-psp` | LEGO Star Wars II: The Original Trilogy, PSP, USA (ULUS-10155, v1.01) | `UMD_DATA.BIN`, `PSP_GAME/` |
| `--lsw2-ps2` | LEGO Star Wars II: The Original Trilogy, PS2, USA (SLUS-21409) | `SLUS_214.09`, `game.dat` |
| `--lsw1-ps2` | LEGO Star Wars: The Video Game, PS2, USA (SLUS-21083, v1.01 or Greatest Hits v2.00) or Europe (SLES-53194) | `SLUS_210.83` or `SLES_531.94`, `GAME.DAT` |

Each option also takes a disc image instead of a folder. The build reads the files it needs from the image into its
work folder, removes them after a complete build, and never changes the image. No extra tools are needed.
`python tools/discid.py PATH...` tells which release a disc is and whether the build supports it.

| Image | Format |
|---|---|
| `.iso`, `.img` | ISO 9660 with 2048-byte sectors (a PSP UMD dump, a PS2 DVD or CD dump) |
| `.cso` | CISO v1, the compressed PSP image (ZSO and CSO v2 are not read: convert them to `.iso` or CSO v1) |
| `.chd` | MAME CHD version 5 (`chdman createdvd`, `createcd` or `createraw`, any of its codecs; zstd needs Python 3.14, as the Setup has). A difference CHD needs its parent, so use a complete one; an older CHD can be updated with `chdman copy` |
| `.cue` + `.bin` | a CD dump: the cue sheet's first data track (MODE1 or MODE2, 2048, 2336 or 2352 bytes per sector) |
| `.bin` alone | a raw CD data track; its sector layout is found from the file system |

The build checks sizes and hashes and stops if a disc is a different version or was modified.

## 2. Tools

| Tool | Version used | Where the build looks |
|---|---|---|
| Python | 3.14 (3.12 or newer; an older one adds up decimal numbers differently, so its files differ a little) | the `python` you run the build with |
| Python packages | see `requirements.txt` | `python -m pip install -r requirements.txt` |
| Git for Windows | any | its `sh.exe` runs the build scripts (`work/*/build_*.sh`) |
| Zig | 0.17.1 (exactly) | `tools/zig-x86_64-windows-0.17.1/zig.exe` |
| FFmpeg | 9.1, win64 | environment variable `FFMPEG` = full path of `ffmpeg.exe` |
| atracdenc | 0.2.3 + this project's changes | `tools/atracdenc_build/build/atracdenc.exe`, or environment variable `ATRACDENC` |

Zig is the C compiler for the code that is injected into the game executable (MIPS target), and for the library with the
converters' slow loops (`tools/fastlib/lswfast.c`; the build makes it when it is missing or out of date). Download the
`zig-x86_64-windows-0.17.1` archive from ziglang.org and extract it into `tools/`.

atracdenc encodes the LSW1 music for the PSP. Its source with this project's changes (`tools/atracdenc_build/CHANGES-LSW.md`) is in
the repository. Build it again whenever that folder changes, in Git Bash:

```
sh tools/atracdenc_build/build_zig.sh
```

`python tools/check_same_82.py` tells whether the program is the current one: it must give the same sound on every system.

## 3. Build

From the repository folder:

```
python tools/full_build.py --dev --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --out OUTDIR --work WORKDIR
```

- `--dev` compiles the current source with Zig. Always use it when testing: without it the executable comes from
  `tools/release_data/eboot_full.json`, and the build stops if that was made from other source than this folder's.
  Renew it before packaging a Setup: `python tools/make_release_data.py BOOT.BIN WORKDIR/root/work/inject/out_lsw1/EBOOT.BIN`.
- `--work` is a scratch folder for the build (about 6 GB). `--out` becomes the game folder (`PSP_GAME`, `UMD_DATA.BIN`, about 1.6 GB).
- `--hd` adds the optional PS2 HD textures. The Setup window does not offer them until they are tested; the packaged Setup
  takes the same options after `--cli`: `Setup.app/Contents/MacOS/Setup --cli ... --hd` on macOS, `start /wait Setup.exe --cli ... --hd`
  on Windows (Setup.exe has no console, so without `start /wait` the prompt returns at once and the build runs on unseen).
- `--iso` also writes `OUTDIR.iso` (checked file by file against the game folder), for a PSP with custom firmware.
- The stages are `discs, base, extract, code, audio, hd, diner, lsw1, assemble, iso`. A rerun skips finished stages;
  `--stage NAME` restarts from that stage and redoes the later ones. After changing code or a converter, restart from
  `code`.
- `NOTE: ... has no depth lifts` in the log: the scene converter, a near clip or a scene changed. Run `tools/make_lifts.py [area ...]`, which
  works out again what is out of date in `tools/release_data/lifts` (seconds to minutes for a small scene, up to some hours for a big one, days for all), and commit the tables.
  For a build from LSW1's Greatest Hits or European disc add `--root WORKDIR/root` (its work folder); only the scenes that differ there get tables, `<area>@gh.lifts` and
  `<area>@eu.lifts`. Before packaging a Setup, build once from each of the two and name both `root` folders in `LIFTS_ROOTS` (separated by `:`, on Windows `;`): `build_setup.py` then checks their tables too.
  `tools/make_lifts.py --check` lists what is missing, out of date or not finished (still something wrong after the last look; packaging a Setup refuses those, but for the one named in `make_lifts.LEFT`), `work/lsw1_levels/build/test/check_lifts_212.py` tests the result.
- The build ends with `BUILD OK`.

### How long it takes

Measured on a dual-core (4 thread) laptop CPU from 2017 (i5-7300U, SSD) with nothing else running, with `--iso`: **11 minutes**
for a full install with the packaged Setup, 12 minutes with `--dev`. It was 59 minutes before issue #82.
An Apple M4 needs 3 minutes for everything.

| Stage | Time in that run | What it does |
|---|---|---|
| `discs`, `base`, `code`, `hd` (without `--hd`), `assemble`, `iso` | under 1 minute together | checks, base mod, copying, the image |
| `extract` | 1 minute or less | unpacks the three discs' archives |
| `audio` | 4 minutes | encodes the LSW1 music to ATRAC3plus |
| `diner` | half a minute | walkway, free roam data, Dexter's Diner |
| `lsw1` | 5 minutes (6 with `--dev`) | converts every LSW1 level and its cutscene audio; `--dev` compiles and injects the code |

Without the library in `tools/fastlib` the build takes much longer; its log then has a NOTE that says why the library was not built.

Finished stages are skipped on a rerun. After you change source or a converter, restart with `--stage code`: that
copies the source into the build folder again and redoes every later stage, including `audio`, so it costs nearly
the full time.

Files made from game data are created by the build and are never committed. One of them is a source file,
`work/lsw1_levels/src/lsw1_vehicle_fsp.h`; the build generates it from the LSW1 disc.

## 4. Run it

Open `OUTDIR` in PPSSPP 2.0 or newer (used for testing; with 1.20.4's hardware renderers on the Mac some characters
flicker, see the README). For a real PSP (PSP-2000, 3000 or Go with extra memory
enabled; the PSP-1000 is not supported) build with `--iso` and copy the ISO to `ms0:/ISO`. The README says how to turn the
extra memory on ("On a real PSP"). The build checks that a PSP can open every file of the ISO (`tools/mkiso.py`) and load
its EBOOT.BIN (`tools/prxlayout.py`); it starts and runs on a PSP-2000, a playthrough there is still to be done.
For ad hoc co-op in PPSSPP, both players need a build from the same commit.

## 5. Reverse engineering references (only needed to work on ports)

The notes cite decompiler output (`work/dump_psp`, `work/dump_ps2`, `work/dump_lsw1`, `work/asm_psp`,
`work/lsw1_areacode/NNN_<Area>.c`). These are game code and are not in the repository. To recreate them, install
Ghidra 12.2 and a JDK 25 under `tools/`, then run the scripts in `tools/ghidra_scripts/` with
`tools/ghidra_headless.ps1` on your own executables.

## 6. Test harness

`tools/harness/` and the `test/` folders under `work/` drive PPSSPP through its debugger socket. They expect a
PPSSPP copy and a built game folder under `work/` (see the head of `tools/harness/fast.py`). Results are judged from
memory state, not from screenshots.

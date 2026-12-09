# Setup: building a test copy of the game

Everything here runs on 64-bit Windows. The repository holds no game data, so you need your own, legally obtained
copies of three discs, extracted to folders.

## 1. Game folders

| Option | Disc | The folder must contain |
|---|---|---|
| `--lsw2-psp` | LEGO Star Wars II: The Original Trilogy, PSP, USA (ULUS-10155, v1.01) | `UMD_DATA.BIN`, `PSP_GAME/` |
| `--lsw2-ps2` | LEGO Star Wars II: The Original Trilogy, PS2, USA (SLUS-21409) | `SLUS_214.09`, `game.dat` |
| `--lsw1-ps2` | LEGO Star Wars: The Video Game, PS2, USA (SLUS-21083) | `SLUS_210.83`, `GAME.DAT` |

The build checks sizes and hashes and stops if a disc is a different version or was modified.

## 2. Tools

| Tool | Version used | Where the build looks |
|---|---|---|
| Python | 3.14 (3.8 or newer) | the `python` you run the build with |
| Python packages | see `requirements.txt` | `python -m pip install -r requirements.txt` |
| Git for Windows | any | its `sh.exe` runs the build scripts (`work/*/build_*.sh`) |
| Zig | 0.17.1 (exactly) | `tools/zig-x86_64-windows-0.17.1/zig.exe` |
| FFmpeg | 9.1, win64 | environment variable `FFMPEG` = full path of `ffmpeg.exe` |
| atracdenc | 0.2.3 + this project's patch | `tools/atracdenc_build/build/atracdenc.exe`, or environment variable `ATRACDENC` |

Zig is the C compiler for the code that is injected into the game executable (MIPS target). Download the
`zig-x86_64-windows-0.17.1` archive from ziglang.org and extract it into `tools/`.

atracdenc encodes the LSW1 music for the PSP. The project needs three small changes to it, kept as a patch.
Download the upstream source `atracdenc-0.2.3.tar.xz` (https://github.com/dcherednik/atracdenc, LGPL), then in Git Bash:

```
sh tools/atracdenc/build.sh PATH/TO/atracdenc-0.2.3.tar.xz
```

## 3. Build

From the repository folder:

```
python tools/full_build.py --dev --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --out OUTDIR --work WORKDIR
```

- `--dev` compiles the current source with Zig. Always use it when testing: without it the executable comes from
  `tools/release_data/eboot_full.json`, the last packaged build, which can be older than the source.
- `--work` is a scratch folder for the build (about 10 GB). `--out` becomes the game folder (`PSP_GAME`, `UMD_DATA.BIN`).
- `--hd` adds the optional PS2 HD textures (PSP-2000/3000/Go with extra memory only).
- The stages are `discs, base, extract, code, audio, hd, diner, lsw1, assemble`. A rerun skips finished stages;
  `--stage NAME` restarts from one. After changing code, `--stage code` is enough; after changing a converter,
  restart from the stage that runs it.
- A full build takes 10 to 40 minutes. It ends with `BUILD OK`.

Files made from game data are created by the build and are never committed. One of them is a source file,
`work/lsw1_levels/src/lsw1_vehicle_fsp.h`; the build generates it from the LSW1 disc.

## 4. Run it

Open `OUTDIR` in PPSSPP (1.20.4 was used for testing), or copy it to a PSP with custom firmware.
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

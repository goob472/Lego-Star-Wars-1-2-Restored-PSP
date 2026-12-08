# LEGO Star Wars: The Video Game — PSP port (fan project)

An unofficial port of *LEGO Star Wars: The Video Game* (PS2, 2005) to the PSP. It runs the first game's levels,
characters, story crawls and title screen on the PSP engine of *LEGO Star Wars II: The Original Trilogy*.

This is a fan project. It is not affiliated with or endorsed by TT Games, LEGO, Lucasfilm or Sony. **No game data
is included.** The patch only works on your own dumps of **both** discs.

## What you need

| Disc | Region / ID | Size (bytes) | MD5 |
|---|---|---|---|
| LEGO Star Wars II: The Original Trilogy (PSP) | USA, ULUS-10155 | 1,225,359,360 | `16e1d0b9aef892b5794996b36d2a7b1b` |
| LEGO Star Wars: The Video Game (PS2) | USA, SLUS-21083 | 1,869,316,096 | `48cf20e6476d6f4f20992522a2d2d37e` |

You also need about 4.5 GB of free space while patching.

## Patching

**Windows:** put `lsw2_psp.iso` and `lsw1_ps2.iso` in this folder and run `apply.bat`. You can also run
`apply.bat <psp iso> <ps2 iso>` with paths to the discs.

**Linux / macOS:** install `xdelta3` (from apt, brew or pacman), then run `./apply.sh <psp iso> <ps2 iso>`.

Both scripts check the input checksums, apply `lsw1_psp.xdelta`, and verify the result:

`LSW1_PSP.iso`: 1,316,388,864 bytes, MD5 `119a238738b21a90a1beacc86a20d165`

## Playing

- **PSP:** you need custom firmware (tested target: ARK-5). Copy `LSW1_PSP.iso` to `ISO/` on the memory stick.
- **PPSSPP:** open `LSW1_PSP.iso`.

The game shows up as **LEGO Star Wars: The Video Game** with disc ID `LSWT00001`. Saves go to
`PSP/SAVEDATA/LSWT00001…`, so they stay apart from LSW2 saves.

## Known issues

- Bonus level A camera is not finished.
- Some hub doors have not been fully tested.
- Some menu text still comes from the PS2 game (for example "memory card" wording).

## Credits

Port tooling by the project author. Patch format: [xdelta3](https://github.com/jmacd/xdelta) (Apache 2.0); the
bundled `xdelta3.exe` is the official 3.1.0 Windows build.

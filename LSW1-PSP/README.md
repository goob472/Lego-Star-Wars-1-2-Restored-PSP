# LSW1-PSP: LEGO Star Wars: The Video Game on PSP (fan port)

An unofficial port of *LEGO Star Wars: The Video Game* (PS2, 2005) to the PSP. It runs the first game's levels,
characters, story crawls and title screen on the PSP engine of *LEGO Star Wars II: The Original Trilogy*.

This is a fan project. It is not affiliated with or endorsed by TT Games, LEGO, Lucasfilm or Sony.
**This repository contains no game data**: only the conversion tools, the runtime hook PRX source and notes.
To play it you need your own dumps of **both** discs.

## Playing

Download `LSW1-PSP-Setup-<version>.zip` from the [Releases](../../releases) page (64-bit Windows), extract it
and run `Setup.exe`. Setup builds `LSW1_PSP.iso` on your PC from your own disc images; nothing is downloaded.
[release/SETUP-README.txt](release/SETUP-README.txt) lists the discs it needs (USA PSP ULUS-10155 and PS2
SLUS-21083; LSW2 PS2 SLUS-21409 is optional), the free space and FFmpeg it needs, and how to run the result on a
PSP (custom firmware, tested on ARK-5) or in PPSSPP.

## How it works

- All conversion happens at build time (`tools/`): PS2 scenes, textures, animations, characters, Force
  objects, level scripts and audio are converted to LSW2 PSP formats and packed into the disc's data file.
  The patched ISO does no on-the-fly conversion.
- `prx/`: a small PRX with runtime hooks for things the data alone can't change. Build it with the PSPSDK
  (`make` in `prx/`).
- `PORT_NOTES.md`: the engineering log. It covers file formats, engine addresses, what was fixed and how,
  plus known issues.

The main entry point is `tools/build_lsw1.py`. It expects the extracted discs under `work/`; see
`PORT_NOTES.md`.

## Status / known issues

This is a beta. See `PORT_NOTES.md`. It's a work in progress, and some Force objects, hub details
and the bonus level camera are not finished yet.

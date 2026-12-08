# LSW1-PSP v0.1.0 (beta)

First public beta of the fan port of *LEGO Star Wars: The Video Game* (PS2) to the PSP, running on the engine of
*LEGO Star Wars II: The Original Trilogy* (PSP).

**No game data is included.** `LSW1-PSP-Setup-0.1.0.zip` contains a Windows Setup that builds `LSW1_PSP.iso` on
your PC from your own disc images. All conversion happens there; the ISO does no conversion on the PSP.

## What you need
- 64-bit Windows, about 9 GB of free space while building, and FFmpeg (Setup can install it).
- Your own USA disc images:
  - LEGO Star Wars II: The Original Trilogy, PSP (ULUS-10155): required
  - LEGO Star Wars: The Video Game, PS2 (SLUS-21083): required
  - LEGO Star Wars II: The Original Trilogy, PS2 (SLUS-21409): optional (better skeletons for three characters)

## How to use
1. Extract the zip into a new folder and run `Setup.exe`.
2. Choose your discs, press **Build** and wait for READY.
3. PSP: copy `LSW1_PSP.iso` to `ISO/` (custom firmware, tested on ARK-5). PPSSPP: open `LSW1_PSP.iso`.

The game appears as "LEGO Star Wars: The Video Game" (disc ID `LSWT00001`); its saves stay apart from LSW2's.

## Highlights
- The first game's levels, characters, story crawls, title screen and hub on the LSW2 PSP engine.
- Force objects: build piles, wobble/blow-up objects; the Negotiations first door jitters, explodes and flies
  apart as on PS2.
- Stud payouts use the PSP's own coin split (fewest stud objects for the same value), to save memory.
- LSW1's invisible collision/helper blocks are no longer drawn (no more silver cubes).

## Known issues
- Bonus level A: the camera is not finished.
- Some hub doors have not been fully tested.
- Some Force objects and level details do not behave exactly like the PS2 game yet.

Please report problems with the Setup log (`LSW1_PSP_setup.log`) and, if you can, a screenshot and where it
happened.

*Unofficial fan project; not affiliated with or endorsed by TT Games, LEGO, Lucasfilm or Sony.*

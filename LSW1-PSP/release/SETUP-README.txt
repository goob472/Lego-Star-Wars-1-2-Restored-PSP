LEGO Star Wars: The Video Game for PSP - Setup (unofficial fan project)
=======================================================================

Setup builds LSW1_PSP.iso on your PC from your own discs. No game data is included or downloaded.
Not affiliated with or endorsed by TT Games, LEGO, Lucasfilm or Sony.

What you need
-------------
- A 64-bit Windows PC with about 9 GB of free space while building (the finished ISO is about 1.3 GB).
- Your own disc images (ISO), USA versions:
    * LEGO Star Wars II: The Original Trilogy - PSP, ULUS-10155        (required)
    * LEGO Star Wars: The Video Game - PS2, SLUS-21083                  (required)
    * LEGO Star Wars II: The Original Trilogy - PS2, SLUS-21409         (optional: three characters,
      Bob, Padme and Mawhonic, get skeletons that match their animations better)
- FFmpeg. Setup finds it if it is installed; otherwise press "Install FFmpeg..." (Windows Package Manager),
  or put ffmpeg.exe next to Setup.exe.

Steps
-----
1. Extract the whole zip into a new folder.
2. Run Setup.exe. (Discs placed next to Setup.exe are picked up automatically.)
3. Choose your discs with Browse..., then press Build. It takes several minutes; wait for READY.
4. PSP: copy LSW1_PSP.iso to the ISO folder of your memory stick (custom firmware, tested on ARK-5).
   PPSSPP: open LSW1_PSP.iso.

The game appears as "LEGO Star Wars: The Video Game" (disc ID LSWT00001); its saves stay apart from LSW2's.
A log (LSW1_PSP_setup.log) is written next to the ISO. Include it when you report a problem.

Command line: Setup.exe --cli --psp <psp iso> --ps2 <ps2 iso> [--lsw2-ps2 <iso>] [--out LSW1_PSP.iso]

Known issues (beta)
-------------------
- Bonus level A: the camera is not finished.
- Some hub doors have not been fully tested.
- Some Force objects and level details do not behave exactly like the PS2 game yet.
Report problems with the log (LSW1_PSP_setup.log) and, if you can, a screenshot and where it happened.

Third-party
-----------
bin/atracdenc.exe: atracdenc (LGPL-2.1), ATRAC3plus encoder; license and source note in bin/.
bin/msvcp140.dll, vcruntime140*.dll: Microsoft Visual C++ runtime (redistributable).
Setup.exe: built with PyInstaller; includes Python and Pillow.

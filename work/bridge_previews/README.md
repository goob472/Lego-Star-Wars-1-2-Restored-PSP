# Bridge previews (offline renders, no emulator)
Rendered from the PS2 LSW2 level files in work\ps2_extract (same models the PSP scenes use), with LSW1-PSP's
OBJ0/MS00/TST0 decoders and a small software renderer. Each sheet: 3/4, side, top and low views; size in game units
(Diner bench seat 0.25, counter top 0.84 units high, for scale). Pieces are shown where the level file stores them,
so lowering/raising bridges appear in their stored pose. Lighting is approximate, not the game's.

Not rendered:
- Mos Eisley B "AT-ST bridge" (bridge_bit_1..18): only named in moseisley_b.txt; no such model exists in any
  Mos Eisley scene (PS2 or PSP). It looks like a leftover script entry.
- Tatooine C bonebridge_terr / boxbridge_terr: invisible collision cubes only. The visible "box bridge" is the
  push block box_push_01 (sheet 02).
- Dagobah B bridge_1: its object is past where the OBJ0 decoder stops on that scene.
- Dagobah D bridge_1-5 and Dagobah E bridge_A_xx: scattered debris pieces, not a bridge.
- tools\: specs/extract/render/sheet/run_all.py (need LSW1-PSP\tools on the path).

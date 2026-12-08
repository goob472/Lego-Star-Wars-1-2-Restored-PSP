# HD textures (optional build variant) - work in progress

Optional variant for PSP-2000/3000/Go with extra memory (LME 2.3: Unlock Extra Memory on, Inferno ISO cache off).
Not for the PSP-1000. No game art is shipped: the installer will convert textures from the user's own extracted
PS2 disc. The GameCube/Wii PPSSPP pack (forums.ppsspp.org tid=32170) is only a reference for which textures to do.

## Phase 1: UI (done, not yet tested in game)
- `stuff/things.psc`: 134 of 137 textures from PS2 (studs gold/silver/blue + the other stud set, red and silver
  hearts, hint icons, character rings, target reticle, sparkles). Mostly 2x, some 4x. +89,600 bytes.
- `stuff/ps2_bits.psc`: 1 texture 32x32 -> 64x64. +3,072 bytes.
- Total extra memory: ~91 KB (loaded once, at boot).
- Kept as-is: things textures 0, 3, 132 (the PSP copy is already bigger than the PS2 one).
- Skipped: `stuff/icons` (same 64x64 on PS2), title logo and status screens (PSP versions already fill the
  480x272 screen; the PS2 title is also framed differently).
- Silver studs and the silver heart now use the PS2 colours (neutral silver; the PSP ones are tinted blue).
- Purple studs are not in `things`; still to find.
- `ui_preview.png`: PSP vs PS2-HD, same display size.

## Phase 2: level textures (done, not yet tested in game)
- `build_hd.py` now does every level scene found on both discs (titles/status excluded), max 256x256.
  Sample of the 15 largest scenes: 85-99% of textures upgraded (2-4x), +75 KB to +720 KB per scene.
- Scenes whose PS2/PSP texture lists differ are matched by image (nearest index first), so nothing is swapped.
- Textures TT gave mipmaps on PSP get the same number of mip levels (built from the PS2 image, PS2 palette).
- If the normal mod (work\hubmod) has its own copy of a scene, HD starts from that copy, never the stock one.
- Some PS2 textures have different colours from TT's PSP versions (e.g. Cantina walls are grey on PS2, blue-green
  on PSP). PS2 colours are kept; check in game whether PSP lighting makes them look off.
- Previews: `levels_cantina.png`, `levels_moseisley_a.png`.

## Phase 3: character textures (done, not yet tested in game)
- `hd_char.py PSP.phg PS2.ghg OUT.phg`: same rules as levels. New texture data is appended at the END of the
  model and only the texture records are re-pointed, so bones, parts, display lists and the loader's relocation
  list keep their offsets. Header +0 (file size) updated.
- All 254 models pair up. Cap 128 (default, `--char-max`): 996 textures upgraded (16->32, 32->64, 64->128) in
  120 models, +4.47 MB over all models (+12.9%). Cap 256 would also double the 128x128 body atlases: +12.6 MB
  (+36%) for little visible gain at the PSP's screen size (`characters_compare.png`).
- Character pool (the owner's choice: keep the crowd size): `patch_pool.py EBOOT_IN EBOOT_OUT --ratio R` with R from
  `build_hd.py` (`pool_ratio.txt`; 1.1291 at cap 128): 0x559999 -> 0x60a6b0 (+0.72 MB, file offset 0x25bfe4).
  Checks the stock value first. One-time data change.
- Sources: `work\hd_tex\src\psp_chars`, `ps2_chars` (ttdat extract ... chars/); `build_hd.py --psp-chars
  work\hd_tex\src\psp_chars --ps2-chars work\hd_tex\src\ps2_chars`.

## Memory (from the game code, BOOT 0xf4744 / 0xf3e68)
- The game takes all free memory as its heap (~20.5 MB normal, ~50.9 MB with extra memory).
- Character pool: fixed 0x559999 bytes (~5.35 MB, data word at gp-0x68f4), whatever the heap size.
- Area arenas: the rest is split in half (area struct 0x10f298 +0x100/+0x104/+0x108), so each area gets roughly
  4x more room with extra memory (~5.3 MB -> ~20 MB). Level texture growth (<1 MB per scene) fits easily.
- Character textures: the pool stays 5.35 MB unless raised; the Cantina crowd fills it to ~85%.

Full sweep (all 149 level scenes on both discs, cap 256): 147 upgraded, 6,926 textures, ~70.9 MB of new texture data in
total (85.6 MB of appended HDT0 data incl. alignment, of which 14.6 MB replaces data that stays unused) but only
per loaded area: average +480 KB, worst Mos Eisley E +3.1 MB, Death Star Escape intro +1.9 MB (area arena ~20 MB).
Needs numpy: the project venv has none, use the system Python.

## How it works (`tools/`)
- `hd_tex.py PSP.psc PS2.gsc OUT.psc`: per texture index, takes the PS2 texture only if it is a same-shape
  power-of-two upscale (<= 256) whose shrunk image matches the PSP one; keeps PS2 palette and indices (no
  re-quantization). New textures are always written swizzled: the game draws every textured 3D primitive with GE
  swizzle on (frame dump, see below). With no textures selected it returns the original file unchanged. All
  conversion happens at build time: no runtime cost.
- Layout (`--mode append`, the default since 2026-12-07): TST0 keeps its exact size and position and every other
  chunk stays byte-identical at its old offset. The new texture data goes in a trailing `HDT0` chunk after DNO2;
  only the upgraded texture records are re-pointed (their offsets are self-relative); the NU20 header size word
  (+4, negative) covers the new end. The old TST0 data of upgraded textures stays in memory unused: 14,566,960
  bytes over all 149 scenes, ~95 KB per scene on average (things 64 KB, Cantina map 166 KB), worst
  Death Star Escape intro 812 KB. Only the loaded area counts, and the area arena is ~20 MB with extra memory.
- Why append: growing TST0 in place (`--mode inplace`, old behaviour, backup `hd_tex_inplace.py`) moves MS00/DISP
  etc., and the game keeps old positions somewhere: HUD hearts/studs/ring vanished and the Cantina got a pile of
  minifig parts. `--mode padtest` (TST0 + 64 KB, no texture change) reproduces the HUD bug on normal data.
- Swizzle: a 16-byte-wide original (16 px CLUT8 / 32 px CLUT4) is the same swizzled or linear, so the old per-texture
  detection picked linear and the 2x red heart showed as a 2x2 tile. GE dump of the hearts: TSIZE/TBW correct
  (32x32), not through mode, TEXSCALE ~0.976, TEXMODE swizzle = 1 in normal and HD alike. Fixed by
  `ALWAYS_SWIZZLE` in hd_tex.encode_new (also used by hd_char.py).
- `build_hd.py --ps2 work\ps2_extract --psp work\psp_extract --out work\hd_tex\build [--dat]`:
  writes `hd_mods\...`; with `--dat` also builds a separate `pspdat.dat` from the original archive +
  `work\hubmod` + the HD files (the normal `output\` build is not touched).
- `tst0.py`, `nu20.py`: copied from LSW1-PSP\tools.

## Open / next
- Single player tested 2026-12-07 (work\hd_tex\test\RESULTS.md): Cantina, HUD, Mos Eisley A OK. Co-op not tested.
- Check whether the fixed area (~5.3 MB) and character memory blocks grow with extra memory before levels/characters.
- Co-op: both players need the same variant; own lobby or not is still the owner's call.

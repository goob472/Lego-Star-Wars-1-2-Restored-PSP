# LEGO Star Wars (LSW1, PS2) → PSP port: findings and plan

## Approach: data port onto the LSW2 PSP engine, not a CPU recompile
A literal recomp of `SLUS_210.83` won't work. About 190 KB of it is VU1 microcode
(`.vutext` plus dozens of `.DVP.overlay` sections) that drives the PS2 GS directly, and
audio runs on the IOP (`NUSND3G.IRX`). The PSP has neither chip, so all of that would
have to be rewritten.

LSW2's PSP build (`BOOT.BIN`, an unencrypted ELF with relocations) already *is* the same
TT "NU" engine, ported to PSP, one version newer. So the plan is to convert LSW1's
data into LSW2-PSP formats and register LSW1's levels in LSW2-PSP's level table.

## Verified so far
| Item | Status |
|---|---|
| `.DAT` archive format (all 3 games) | Fully parsed; all files named and extracted (`tools/ttdat.py`, `tools/extract.py`) |
| RNC ProPack m2 compression (LSW1 only) | Decompressor written, CRC-verified on all 4223 files (`tools/rnc.py`) |
| PSP `pspdat.dat` repacker | Rebuilds the original **byte-for-byte** (`write_dat`) |
| Scene chunk walker (NU20) | `tools/nu20.py` |

| TST0 texture codec (PS2 decode, PSP decode/encode) | `tools/tst0.py`. PSP encoder re-creates LSW2's PSP texture blocks byte-for-byte (73/73 tested levels, direct-colour textures passed through) |
| **In-engine test** | LSW2 PSP hub (`levels/map/map/map.psc`) with 116 textures decoded from the **PS2** data and re-encoded at our own sizes boots and renders cleanly in PPSSPP (`build/shots/hub_converted.png`) |
| Test harness | PPSSPP 1.20.4 portable in `emu/ppsspp` with the WebSocket debugger on port 45123. `tools/ppdbg.py` sends button presses, `tools/winshot.ps1` captures screenshots |

Extracted trees: `work/lsw1`, `work/lsw2ps2`, `work/lsw2psp`.

### Texture formats (solved)
- PS2: per texture `u32 size, u32 padLen, pad`, then a 16-byte desc (`u16 w`, `u32 h`, … , psm byte at +13: 0x14 = 4-bit, 0x13 = 8-bit), then DMA/VIF/GIF packets: the CLUT upload (32-bit, alpha 0–0x80, CSM1-swizzled for 256 colours), then the pixel upload (linear).
- PSP: `u32 count` + 40-byte records `{GE tfmt (4 = CLUT4, 5 = CLUT8, 0/1 = direct), bpp, GE clut fmt (3 = 8888), 1, w, h, mips, hdrRel, hdrRel-4, clutRel}`. Offsets are relative to the field's own address. Data: a 16-byte header, linear rows padded to 16 bytes, then a 32-bit CLUT. TT shrank most PS2 textures 2–4× for PSP.
- Texture index order matches between PS2 and PSP when the counts match (370 of ~520 scenes). The hub has 2 extra PSP-only textures after index 116.

### Geometry (in progress, `tools/geom.py`, `tools/vif.py`)
**PSP DISP (decoded):**
- GE command lists are position-independent. `BASE 0xff0000` + `VADDR 0xfffxxx` = a signed 24-bit offset from the list's *origin*, which is the u32 size word right before the list. Vertices sit just before the list, so there is nothing to relocate.
- A typical mesh: `TEXSCALE/TEXOFFSET (0x48–0x4b)`, `VTYPE 0x116`, then repeated `BASE`/`VADDR`/`PRIM 0x04 (triangle strip, n)`, ending with `RET`.
- `VTYPE 0x116` = 12-byte vertex: `s16 u, s16 v, u16 colour (5551), s16 x, y, z` (normalized; scale comes from TEXSCALE and a world matrix uploaded via 0x3a/0x3b).
- Verified on `deathstarrescue_intro2`: 737 strips / 5,857 verts decode to sane geometry.
- The DISP header has field-relative offsets (like TST0); the mesh/material table in it still needs mapping.

**PS2 OBJ0 (partly decoded):**
- DMA packets (16-byte tag, then VIF). Each batch: `STROW 4112.0` + `STMOD 1`, `UNPACK V4-16 @3` (positions, w bit 15 = ADC = "don't close a triangle", i.e. strip restart), `V2-16 @4` (UVs), `V4-8 @5` (RGBA, alpha 0x7f), then `MSCAL 768`. The GIF tag at VU address 210 gives the vertex count. All 40 such batches in the test scene decode.
- A second layout (`MSCAL 786`): `V3-16 @262` positions, masked `S-32` (packed UV), `V4-8` colours. Not decoded yet.
- PS2 has ~1.5k verts where PSP has ~5.8k for the same scene. TT re-stripped the meshes for PSP and folded INST/SPEC objects into DISP, so meshes won't match 1:1 by count.

**Next:** map the OBJ0 object table (count at +8, per-object header + bounds + packets), decode the 786 layout, map the DISP mesh table, then write a DISP emitter (strip split at ADC flags, positions normalized to s16 plus a scale). Then do an in-engine test by swapping one PSP scene's DISP for one generated from its PS2 twin.

### PS2 OBJ0 object table (solved)
`OBJ0`: tag, size, `u32 objCount`, 0. Then records, each made of:
- a 0x60+ byte header, padded so the packet starts 128-byte aligned in the file; the u32 right before the packet is the packet size;
- the DMA/VIF packet;
- a 0x20-byte trailer.

An object header has `+0x14 partCount`, the magic numbers `123, 456, 789` at +0x24, `+0x34` flags (0x20/0x30) and `+0x38` the material index of the first part. Non-final trailers read `(0, 0x70, nextPartMaterial, 0…)`; the final trailer is the object's bounding box (6 floats). The walk ends exactly at the chunk end on the test scene (15 objects, 47 parts).

### PSP DISP container (from the engine's loader, BOOT.BIN 0x30970)
The chunk handler is at 0x30fd8, the fix-up at 0x30970. `s0` = chunk + 8. Every pointer is relative to its own field address (0 = null).
- Pointer fields at s0+: 0x00 (source path string), 0x08 (start of GE lists), 0x14, 0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c, 0x30, 0x34, 0x48, 0x58, 0x5c, 0x7c (→ its own +0x14), 0x80, 0x88.
- `+0x10` count / `+0x14` table, stride 0x0c, pointers at +4, +8 (24 entries in the test scene; INST also has 24).
- `+0x6c` count / `+0x70` table, stride **0xd0**, pointers at +0xb0, +0xb4, +0xbc. These are the geometry objects (15 = OBJ0 count); each starts with a 4×4 matrix.
- `+0x60` count / `+0x64` table, stride 0x24, pointers at +4, +0x10, +0x1c.
- `+0x4c` count / `+0x54` table of pointers to records with pointers at 0, 8, 0xc, 0x10, 0x18, 0x28, 0x2c, 0x30 (+0x14 = copy of +0x10).
- Afterwards the loader walks the GE lists from s0+8 and patches TT's custom tokens: words whose top byte is 0x80–0x8f (seen as `0x10000085`, `0x00000087`, `0x1000008b`, `0x00000084`), dispatched through a jump table. These are material/texture binds filled in at runtime. The handlers are 0x2da68, 0x34914, 0x32ee0, 0x32e74 and 0x11dd8.

### Geometry milestone (2026-12-01)
- **In-engine:** the LSW2 hub `levels/map/map/map.psc` boots and renders in PPSSPP with **344 meshes regenerated from PS2 OBJ0 data** (positions, strips, UVs, vertex colours) and written in place (`tools/build_geomtest.py`, `build/shots/hub_geom.png`). Appending the meshes instead (scene +2.4 MB) crashed the game, which is consistent with running out of memory: keep scenes near their original size.
- **DISP master render list** (`disp.records`): 8-byte records `{u8 type, ., u8 relHi, ., u24 relLo, u8 GEcmd}`, relative to the record, ending with type 0x8e. Types: 0x85 = BASE+JUMP (skip block), 0x87 = runtime slot (NOP), 0x80 = CALL of a material's GE list in **MS00** (724-byte PSP materials), 0x8b = BASE+JUMP 0, 0x83 = pointer to a matrix list (instance), 0x82 = pointer to a **mesh** origin, 0x84 = RET.
- **PSP meshes, in file order, = PS2 OBJ0 parts in order** (47/47 on the small scene; 782 of 788 on the hub, where TT dropped 6). `tools/align.py` aligns them by bounding box.
- **Mesh block** = `[header (~0x40–0x50 bytes; relative pointers at +4,+8,+0x10,+0x18,+0x20; flags +0x1c)][vertices][u32 size = origin - blockStart][GE list ... RET]`. The handler (0x34914) rewrites the list in place at load.
- **Vertex types seen:** 0x116 (s16 uv, 5551 colour, s16 pos normalized per axis to the object bbox × 32443/32768), 0x11e/0x19e (8888 colour), 0x122/0x1a2 (s8 normal), 0x19x/0x1ax = float positions in real units. `disp.vlayout()` handles any GE vertex type.
- **PS2 vertex formats** (`geom.decode_packet`): program 768 = V4-16 @3 (/2048) + V2-16 uv (/4096) + V4-8 colour; 786 = V3-16 @262 dequantized as `int*ulp(row)+(row-C)` (C = the V4-32 at VU addr 257), with UV packed in a masked S-32 (`hi16 = u*4096`, `lo15 = v*2048`, bit 15 = ADC); 784 = V4-32 @262 floats (w = packed UV/ADC). Colours: PSP = min(255, PS2*2).
- `tools/obj0.py` walks OBJ0 by locating each DMA packet (size word + DMA tag 0x?005xxxx). It parses 170/176 LSW1 scenes and 192/213 LSW2 scenes.

### Materials (solved, `tools/ms00.py`)
- PS2 MS00 records are 464 bytes, PSP 724; everything before PSP 0x25c is runtime scratch (zero in files; the engine builds each material's GE list there, which is what the master list's 0x80 CALL targets).
- PS2 0x158..0x1d0 → PSP 0x25c..0x2d4 (offset +0x104). Field PS2 0x168 → PSP 0x26c: 0 → -1, n → n-1. Neutral PS2 colour (0.5,0.5,0.5) → (1,1,1). Texture index at PSP 0x2a8.
- 9,805 of 13,005 LSW2 materials come out byte-identical. The rest differ only in flag PSP 0x2c8 (0 → 0x9d00 in some) or a few colours. The chunk is padded to 16 bytes.
- **In-engine:** the hub with converted MS00 + TST0 (first 116) + 344 meshes, all from PS2 data, boots and renders (`tools/build_hubfull.py`, `build/shots/hub_full.png`). Test harness: `tools/runtest.ps1 -File <psc> -Shot <png>`.

### DISP tables vs PS2 INST/SPEC (small scene, partly mapped)
- PS2 INST = 80-byte records: a 4×4 matrix + `u32 object index (low 16 bits; high bits are flags, e.g. 0x0140xxxx)`, `u32 flags (5 / 0x25)`, u32, u32.
- PS2 SPEC = 80-byte records too (15 in the small scene). The PSP `+0x6c/+0x70` table (0xd0-byte records) has the same count, so it is very likely the specials.
- **PSP `+0x10/+0x14` table = one entry per INST instance:** `{u32 nParts, rel→u32[nParts] material index per part, rel→u32[nParts] master-list record index of that part's draw}`. Verified: instance 0 → object 6 (21 parts, materials 9…), instances 1 and 4 → object 2 (materials 1–6, matching the OBJ0 trailer chain).
- Still to map: the pointer fields +0x18…+0x34 (small u16 tables, probably per-instance counts and sort keys), `+0x60/+0x64` (8 × 0x24-byte records), `+0x4c/+0x54`, `+0x58`/`+0x5c`, `+0x7c`/`+0x80`/`+0x88`.

### Full DISP layout (small scene `deathstarrescue_intro2`, offsets within the chunk; s0 = chunk+8)
Header counts: +0x04 = #master records (286), +0x10 = #instances (24 = INST), +0x4c = #materials (36 = MS00), +0x60 = #material groups (8), +0x68 (9), +0x6c = #specials (15 = SPEC), +0x84 = 24.

Regions in file order:
1. 0x10 header (0x90 bytes)
2. 0xa0 **master render list** (8-byte records, see above)
3. 0x990 source path string
4. 0xa1c instance table `{nParts, →matIdx[], →recIdx[]}` × #inst
5. `+0x18` u16 nParts per instance, `+0x1c` u16 first-draw index per instance
6. `+0x20` u32 master-record index per draw, `+0x24` u32 material index per draw (#draws = 61)
7. `+0x28` (u32 × #inst, zero), `+0x2c` (floats, 1st = 20.0), `+0x30`, `+0x34`, `+0x58`, `+0x5c` (16-byte zero blocks)
8. `+0x48` one byte per instance (5 / 4: an LOD or flags class), padded
9. **Per-material structs** (0x40 each): +0 → s0, +8 → 0x34-byte scratch, +0xc → the material's block in the master list (0x85 record), +0x10 → 8-byte `BASE/JUMP` stub (`0x1000008d 0x08000000`), +0x18 → its 0x8b record, +0x20 = 1, +0x28/+0x2c → per-draw 8-byte scratch arrays, +0x38 = 3
10. `+0x54` table of pointers to the material structs
11. Scratch arrays (zeros) for mat+8, mat+0x10 stubs, mat+0x28/+0x2c
12. `+0x64` **material groups** (0x24 each): `{s32 groupId (-10, 0, 3, 4, 5, 6, 0x40, 0x41), →first 0x85 record of group, 0, 0, -16, 1, 0, →s0, u16 count | u16 firstMaterial<<16}`. The counts sum to #materials, so materials are sorted into groups (probably blend / sort layer).
13. `+0x70` **specials** (0xd0 each, from PS2 SPEC): 2 × 4×4 matrix, object bounds min/max (vec4, w = 1), centre/extra vec4, radius float, rel ptrs at +0xb0/+0xb4/+0xbc, u32 6, u32, u32 object index, 0xffffffff
14. 0x32d0 spec+0xbc data, 0x3310 `+0x80` scratch (0x1a0), 0x34b0 `+0x88`, 0x34c0 `+0x7c` struct
15. 0x3530 … **mesh blocks** (one per OBJ0 part, in order)
16. 0x1b1d0 … **matrix lists** (GE `0x3a/0x3b` world-matrix uploads, one per instance; the targets of 0x83 records), `0xdeadbeef` terminator, then float data

### Geometry (original notes)
PSP `DISP` holds raw GE command words (BASE 0x10, JUMP 0x08, CALL 0x0a, RET 0x0b) with absolute addresses (e.g. `0x0afb7c58`), so the loader relocates them. The PS2 side (OBJ0 VIF/VU1 packets plus INST and SPEC) has to be decoded into triangles/verts/UVs, then emitted as GE lists. Next steps: find TT's relocation table, decode one small PS2 object, and compare it against its DISP twin.

## Format map (Rosetta stone = LSW2 shipped on both PS2 and PSP)
LSW2's PS2 and PSP level folders are **byte-identical** except the scene file, so
`.ter .ptl .rtl .txt .for .cns .anm .par .sfx .scp .ai2 .vag .bsa` are shared formats, except `.cns`: LSW1 writes v9, the PSP loads only v1 (tools/cnsfile.py converts).

| LSW1 PS2 | LSW2 PS2 | LSW2 PSP | Work needed |
|---|---|---|---|
| `.gsc` NU20 v6 | `.gsc` NU20 v6 | `.psc` NU20 v2 | **Main job.** Keep NTBL/SST0/INID/PORT/IABL/TAS0. Re-encode TST0 (textures, GS→GE) and MS00 (materials). Merge OBJ0+INST+SPEC into DISP (GE display lists). Shrink BNDS. ALIB→ALA3 |
| `.ghg` (header same as LSW2 ghg) | `.ghg` | `.phg` | Same header and scene graph; re-encode textures and geometry |
| `.ani` | `.an3` | `.an3` | Animation converter, ani → an3 |
| `.pad`, older `.txt` dialect | `.par`, `.sfx` | same | Small script/text dialect fixes |
| `.pss` movies | `.pss` | `.pmf` | Transcode or skip |
| levels list | in code | hardcoded path strings in `BOOT.BIN` | Patch the level table (ELF has relocations, so this is doable) |

## Generator status (2026-12-01)
`tools/gen_disp.py <gsc> <template psc> <out>` builds a whole scene's DISP + MS00 + TST0 from PS2 data. Shared-format chunks (NTBL, SST0, INID, DNO2, DYNO, IABL, TAS0, PORT) are taken from the PS2 file. BNDS and ALA3 still come from the template.
- The generated LSW2 hub loads past the DISP fix-up, after sizing the runtime bitsets like BOOT.BIN 0x102c4: +0x30/+0x34 = 16·(((ninst+7)/8·2)/16+1) bytes; +0x58/+0x5c = 16·(((nmat+7)/8)/16+1) bytes.
- Specials (0xd0 records) are now generated from PS2 SPEC; the name pointer = NTBL+0xc+SPEC.tail[1], and SPEC.tail[0] = instance index.
- **Open:** the generated hub still crashes at runtime: invalid read, last trace in the level-script interpreter → BOOT.BIN 0x33600 (draw of a mesh pointer). Suspects: BNDS/ALA3 taken from the template don't match the PS2 instance numbering; the mesh-header float block at +0x24; empty parts skipped from instance draw lists.
- Debug helpers: `tools/ppbreak.py <addr> [hits] [reg…]` (breakpoints and register dumps via the PPSSPP debugger), `tools/psdis.py` (renamed from dis.py, which shadowed Python's `dis`).

### Milestone: fully generated scene runs (2026-12-01)
The LSW2 hub, rebuilt entirely from PS2 data by `tools/gen_disp.py` (DISP, MS00, TST0, BNDS, and specials; shared chunks taken from the PS2 file), boots and renders in PPSSPP with no crash (`build/shots/hub_gen.png`). The fixes that got it there:
- **Group-end jump:** the 0x85 JUMP of a group's *last* material block must target the group's 0x84 RET record, not the record after it. Otherwise the GE runs off the end of the list → hang / Vulkan out-of-memory.
- **Mesh header +4** must be null. It is a lighting/material-override pointer passed to 0x3f9f4 etc., not bounds.
- **+0x7c struct:** +0x14 → u32[ninst] runtime buffer (null crashes 0x33104).
- **Material struct:** +0x04 = the material's own index; +0x38 = 1 + 2·(dynamic-instance draws using it). The +0x28/+0x2c scratch arrays hold +0x38 entries of 8 bytes each; undersizing them corrupts memory.
- **BNDS (PSP)** = `'BNDS', size, 0x80000001, ninst` + per instance `{world centre xyz, radius, |half| xyz, 1.0}` from the object's trailer bounds × INST.
- Draws within an instance are sorted by material (matches TT). The +0x2c table's first float is 20.0.
- PPSSPP is now on the OpenGL backend (`GraphicsBackend = 0`).
- **Remaining visual issue:** surfaces look mostly untextured or flat-shaded compared with the original hub. Check the texture binding (0x87 slots / material GE list), UV scale, and the TST0 downscale budget next.

### Milestone: first LSW1 scene runs on the PSP engine (2026-12-01)
`python -I tools/gen_disp.py work/lsw1/levels/episode_i/chapter_01/negotiations_a/negotiations_a.gsc work/lsw2psp/levels/map/map/map.psc build/lsw1_neg_a.psc`, packed in place of the LSW2 hub (`tools/runtest.ps1`), boots and renders LSW1's Negotiations ship interior in PPSSPP (`build/shots/lsw1_neg_a.png`): 562 objects, 1,219 parts, 1,009 instances, 538 specials, 114 materials.
Fixes that made the generated scenes render correctly:
- **Float positions** (VTYPE 0x19e / 0x1a2, matrix = INST directly), as TT's hub uses. My s16-normalized path (0x116) renders wrong. `GEN_FLOAT=0` restores it for debugging.
- **PS2 `V4-16 @4` UVs** = (u, v, u2, v2): the second pair is a lightmap UV. Before this was decoded, ~320 hub parts got UV (0,0).
- **Black-prelit PS2 parts** (all vertex colours 0,0,0) are engine-lit on PSP: VTYPE 0x1a2 with normals computed from the strip winding (`GEN_LIT=1`, now the default).
- **8888 vertex colour** (0x19e) everywhere in float mode, so partial alpha survives.
- Template chunks the PS2 scene lacks (ALA3, DNO2, …) are now **removed**. Leaving the hub's in place crashed the loader. LSW1 has ALIB instead of ALA3: no scene animation yet.
- **Still open:** LSW1 textures look mostly grey/untextured and lighting is dark (check LSW1's TST0 decode and lightmap materials). Also open: ALIB → ALA3, LSW1 level scripts/txt in LSW2's level slots, the level-table patch, characters.

### LSW1 textures, lighting and next step (level areas)
- All 60 LSW1 Negotiations textures decode. Most LSW1 materials there are untextured (index -1), so the grey look is largely genuine. LSW1 material flag values (0x16c = 0x3ed6…, 0x170 = 19) also occur in LSW2, and TT copies them unchanged for PSP.
- Normals for engine-lit parts are now oriented by object centre (`GEN_NORMALS=heur`): props outward, shells (max half-extent > `GEN_SHELL` = 4) inward. The hub looks closest to TT's this way.
- Remaining darkness in the LSW1 test is mostly because it runs in the **hub's slot with the hub's lights (.rtl)**. LSW1 areas ship their own .rtl/.ter/.ptl/.for/.cns/.anm/.txt.
- **Level-area files are older versions in LSW1** (first u32 / version field): rtl 3 vs 5, ter 3 vs 8, ptl 0x22 vs 0x23, cns 9 vs 1, for 0x12 vs 6, anm 4 vs 6. LSW1 also has `.pad` (LSW2: `.par`, `.sfx`, `.bur`). Next: test whether LSW2's engine accepts the old versions; otherwise write converters, starting with `.ter` (collision, needed to walk) and `.rtl` (lights).

### LSW1 area files load unchanged in LSW2's engine (2026-12-01)
Packing LSW1 Negotiations A's area files into the hub slot (`levels/map/map/map.*`): generated `.psc` plus LSW1's own `.rtl .ter .txt .ptl .for .anm .cns`, with the hub-only `.bur .par .sfx` removed. Tested with `tools/runtest2.ps1 -Pairs name=path,...`, which uses `tools/pack.py`.
- **No crash.** LSW1 lights (.rtl) work: the black silhouettes are gone. LSW1 collision (.ter) works: the player walks on LSW1 floors and stops at walls. LSW1's camera/area script is used.
- The `.ter` "version" word guessed earlier is really a per-file count, so the formats match.
- **Open:** the player and the AI partner spawn on the same spot and overlap; the spawn point comes from the hub's entry, not an LSW1 door. Character models look stretched in places (needs a closer look: overlap vs a real rendering issue). No scene animations yet (ALIB → ALA3).
- **Next:** level integration. Put LSW1 Episode I areas into LSW2 level folders (level .txt, streaming list, characters), patch BOOT.BIN's level table, and enter the level through the normal flow.

### LSW1 area playable as a real level (2026-12-01)
- **Level tables (BOOT.BIN .data):** area table at file 0x24c1d8 (vaddr 0x24c164), 0x80-byte records `{path*, name*, …}`, 198 entries. 0 = BlockadeRunner_Intro1, 2 = BlockadeRunner_A, 176 = Map\Map (hub, with callbacks at +0x10…; relocations on +0,+4,+0xc,+0x10,+0x14,+0x1c,+0x20). Level table at file 0x252450 (vaddr 0x2523dc), 0x70-byte records `{u16 area-list*, path*, name*, code ("e4_01"), control*, minicam*, …}`, 28 levels (0 = blockaderunner … 27 = bonus).
- **Globals:** `gp = 0x8a66868` (PPSSPP). `gp-0x644c` = current area index, `gp-0x6448` = next area (-1 = none). **Writing an area index into gp-0x6448 warps there**, through the level's normal crawl/intro (`tools/warp.py <area>`). Patching the four `li 0xb0` stores (0x10c7c0, 0x118090, 0x1472bc, 0x15413c) did *not* change where a new game starts.
- **Result:** LSW1 Negotiations A's area files (generated .psc + LSW1 .anm .cns .for .ptl .rtl .ter .txt + its ai/*.scp/.ai2, with LSW2-only .par/.sfx and LSW2 ai removed) placed in `levels/episode_iv/blockaderunner/blockaderunner_a/`, then `warp 2` + START×3 → **in-level gameplay in LSW1's ship with the level HUD (studs) and LSW2's Chapter IV-1 party.** Swap list: `build/br_a_pairs.txt`.
- **Next:** the level .txt (characters, streaming) → LSW1's party (needs ghg→phg character conversion); the remaining Negotiations areas B/C, intro and outro; ALIB → ALA3 scene animations; a permanent level-table/start patch instead of the debugger warp.

### Character files (.ghg PS2 / .phg PSP), first map (amidala, LSW2)
Not NU20 chunks: one header with absolute offsets (offsets relative to the file start).
- Header: +0 file size, +4 version (0 PS2 / 2 PSP), +0x14 → material offset table, +0x18 = #materials (0x1a), +0x1c/+0x20/+0x24/+0x2c/+0x3c/+0x44 → skeleton/bone sections (**identical on both platforms**, only shifted), +0x38/+0x40 = 8 (= #textures), +0x4c → part/mesh table.
- **Textures at 0x90:** PS2 = `u32 0, u32 fileSize, u32 off[nTex]` → standard PS2 per-texture blocks (`size, padLen` then desc + GS packets; `tools/tst0._parse_ps2_tex` works). PSP = `u32, u32, u32 off[nTex]` → 40-byte TST0 records (same format as scenes) + data. TT keeps 16×16 etc. sizes.
- **Materials:** PS2 0x1d0 (464) per record, PSP 0x2e0 (736 = 724 rounded up to 16). Same tail mapping as scene MS00 (`tools/ms00.py`).
- **Part table at +0x4c:** 5-word groups `{?, block*, block+0x10*, tail+0x68*, tail*}` on PS2. On PSP the blocks point to GE data (BASE/VADDR/PRIM, weights) near the end of the file. Most of the pointed-to structs are runtime scratch (zeros). **Next:** disassemble the engine's .phg loader (same approach as DISP: find it via the file extension / header version check) to get the exact part/mesh struct, then decode the skinned PS2 VIF batches (weights + bone indices) and emit GE skinned meshes.

### Character loader behaviour (from a RAM dump of the running hub)
Tools: `tools/ramdump.py` (dumps PSP user RAM through the debugger). Leia's .phg is loaded at 0x090cdc30 (Antilles at 0x0911f090).
- **Only 99 fields** are plain pointers converted from file-relative to absolute: 36 in the skeleton sections, 63 in the part table and mesh area (list in `work/leia_ptrfields.txt`). Header offsets (+0x14, +0x4c, …) stay file-relative and are used as base+offset. Texture records use field-relative pointers, as in TST0.
- Material records get their GE lists built at runtime (as in scenes).
- **Mesh blocks are the scene mesh format:** `[header][vertices][u32 size][TEXSCALE…, VTYPE, BASE/VADDR/PRIM…, RET]`, rewritten in place by the same handler (0x34914). Vertex types are skinned: 0x4322 / 0x10322 / 0x18322 = s16 uv, s8 normal, s16 pos, **u8 weights ×2/×5/×7**; also 0x122 (unskinned). The handler's header +0x20 struct `{+4 s16 count, +8 →u32[count+1]}` is almost certainly the **bone palette** for the mesh's weights.
- **Next:** decode the PS2 skinned VIF batches (bone indices/weights per vertex), map each batch to a palette of ≤8 bones, and emit skinned PSP meshes. Then rebuild a .phg from a .ghg, reusing its header, skeleton and part tables, relocating offsets via the pointer map.

### Character loader decoded (BOOT.BIN 0x3224c), structure so far
Found with a memory-write watchpoint on Leia's part table (`tools/ppwatch.py <addr> 4 2`, which skips memcpy hits). Header fields (file-relative; the loader adds the load address):
- +8 = #textures, +0xc → texture offset table (each texture → 0x2e384). +0x10 = #materials, +0x14 → material offset table (fixes material 0x2a8 texture index via a lookup; 0x26c). +0x90 → texture block.
- +0x18 = #bones (u8), +0x1c → bones (0x60 each, +0x4c ptr). +0x20, +0x24 ptrs; +0x28 u8; +0x2c ptr; +0x30 ptr, +0x34 value; +0x38 u8 count, +0x3c ptr; +0x40 u8 count, +0x44 → 0x50-byte records (+0x40 ptr).
- **+0x48 = #parts, +0x4c → parts, 0x14 each:** `{ptr, ptr→[#bones] geom ptrs, geom ptr, ptr→[#bones] geom ptrs, geom ptr}` (probably rigid-per-bone vs skinned × 2 LODs). Each geom object goes through 0x32218: `{ptr, 0 (runtime), ptr}` with the target 0xd0-byte matrix records.
- Floats +0x54…+0x7c → bounds and radius; +0x80 → `{count, ptr→[count]{u32, ptr}}`; +0x88 …
- **Characters contain their own master render list** in the DISP record format (at ~0xfb84 in Leia): 0x85/0x87/0x80/0x8b material blocks and 0x83/0x82 draw records, but with **file offsets** instead of record-relative ones. Mesh blocks use the scene mesh format with skinned VTYPEs, plus a per-strip pointer table and a per-vertex pointer table after each list (CPU-side skinning or morph data). The 0x83 targets are packed s16 data (bone palette/skin blocks, not GE matrix lists).
- Plan for **ghg → phg**: keep header/skeleton/parts (identical layout on PS2), convert textures (tst0) and materials (ms00 → 0x2e0), and rebuild the render list plus skinned mesh blocks from the PS2 skin batches. Use LSW2 ghg/phg pairs (~260) to validate byte layouts the same way as scenes.

### Characters = header + skeleton + parts + an embedded DISP (2026-12-02)
- The loader (0x32cfc) calls the **scene DISP fix-up 0x30970** on `file + header[0x90]`. So every .phg contains a full DISP block (Leia: s0 = 0xfaf8; 15 instances, 5 materials, 2 groups, 15 specials, 32 meshes, 93 records). `disp.records/decode_mesh` work on `p[s0-8:]`. 0x83 targets are normal matrix lists; the part table's geometry objects are the DISP **specials** (0xd0).
- **PSP skinned mesh:** VTYPE with u8 weights (128 = 1.0), s8 normal, s16 uv/pos. **The bone palette is inline in the mesh header at +0x30**: u32 bone indices terminated by 0xffffffff.
- **PS2 (.ghg) has no DISP** (header[0x90] = 0). Part entries `{ptr, →[#bones] geom*, geom*, →[#bones] geom*, geom*}` point to geometry objects: a 0x5c header (bounds floats), +0xc → mesh struct `{?, ?, ?, →DMA chain, …}`.
- **PS2 DMA chain** (`tools/dmachain.py`): `cnt STCYCL`, then one `ref` tag per palette bone (addr/0x40 = bone index; uploaded with `UNPACK V4-32×4 @24,25,…`), then `call` tags whose addresses are **relative to the chain start**, each landing on a `ret` tag carrying one batch: `V4-32@210` (GIF tag), `V4-16×(2n)@3` = per vertex q0 = (x,y,z, hi8 normal-x | lo8 flags) and q1 = (u, v, ?, hi8 normal | lo8 ?), `V4-8×n@5` (per-vertex bytes, often 255,127,127,0), `V4-8×k@131` (VU address list, multiples of 3), `V4-8@56` per sub-batch.
- **Next:** match PS2 batches to LSW2 PSP meshes (Leia) to pin down position scale, normals, UV scale and the weight/bone-slot encoding. Then write ghg→phg: generate the embedded DISP (instances = geometry objects, specials = part geometry objects, skinned meshes with inline palettes), and patch header[0x90].

### PS2 character geometry fully decoded (`tools/chargeom.py`), verified against LSW2 Leia (PS2 vs PSP)
- **Skinned mesh struct** (+0xc → DMA chain): `ref` tags load bone matrices into VU slots 24, 25, … (bone = ref addr / 0x40). **Active palette = the last ≤4 refs loaded before the batch's call.** Batch (`ret` payload): `V4-32@210` GIF tag (NLOOP = #indices); `V4-16×2n@3`: per vertex q0 = (x, y, z, w) and q1 = (u, v, z1, w1); `V4-8×n@5`: weights; `V4-8@131`: strip index list.
  - position (PSP s16 units) = q0.xyz / 2 (verified mean error < 1)
  - uv = q1.xy / 4096
  - normal ≈ (q0.w>>8, q1.z>>8, q1.w>>8) / 16
  - bone slot 0 = q0.w & 0xff, slot 1 = q1.z & 0xff (index into the active palette)
  - weights = b8[0] − 127, b8[1] − 127 (128 = 1.0) → exactly TT's PSP u8 weights
  - strips: index list `L[1 : 1+NLOOP]`, vertex = (x & 0x7f) / 3, bit 0x80 = restart (first two vertices of a strip). Reproduces TT's PSP strip lengths and bone palettes exactly.
- **Rigid mesh struct** (+0xc = 0): +8 → an ordinary scene-style VIF packet → `geom.decode_packet` (`chargeom.rigid_batches`).
- **Next: the ghg → phg writer.** Header (version 2, offsets), PSP texture records (tst0), materials (ms00, 0x2e0 stride), skeleton sections copied with pointer relocation (loader semantics: bones 0x60 +0x4c ptr; 0x50-records +0x40 ptr; +0x80 struct), part table → geometry objects as DISP specials, and the embedded DISP (instances / matrix lists / skinned meshes with the inline palette at header +0x30, terminated by -1).

### Character strips and back faces (2026-12-11)
- The index list of a skinned PS2 mesh is ONE stream over all its batches (VIF packets). Index bit 0x80 means "the triangle closing here is not
  drawn"; it stands on the first two vertices of a strip, and a batch may start in the middle of a strip. Starting afresh per batch loses two
  triangles per join. Rigid meshes always restart (ADC on the first two vertices of every batch), so they are not affected.
- The PS2 draws both sides of every character triangle; the PSP engine culls unless attribute bits 12-13 are 2. TT set that on LSW2's capes; LSW1's
  files mostly lack it. `tools/mk_twoside.py` finds the materials whose back is ever visible, `tools/char_twoside.json` holds them by file md5.

### Characters working in engine (ghg → phg, `tools/ghg2phg.py`) — 2026-12-02
- **Bone palette:** the mesh header's +8 pointer is relative to *header+8* (TT palettes sit at +0x24..+0x30). TT palettes are the **full** PS2 ref list, and the PS2 vertex slot index is the VU matrix slot (ref UNPACK dst − 24). The earlier "last ≤4 refs / suffix" rule was a misreading. `chargeom.skinned_batches` now tracks slot→bone per batch from the UNPACK destination.
- **Inverse-bind matrices (skeleton +0x24):** PSP = PS2 with only the **3×3 rotation part ×16**. Translation row and w stay unchanged. Scaling all 16 floats was what stretched the limbs.
- **Rigid (per-bone) PS2 meshes** were emitted as skinned meshes in bind space and merged into the part's bone-less (skinned) geometry object (drawn through the per-bone one, the bone transform would be applied twice). *Superseded by issue #70:* they now stay per-bone geometry objects in TT's own layout (VTYPE 0x122 in the bone's space), see "Destroyed Diner guests vanish" below. `RIGID_MERGE=1` restores the merge.
- **Textures:** material texture indices are 1-based (0 = none) on both PS2 and PSP. **Character textures are PSP-swizzled** (16-byte × 8-row blocks; `tst0.encode_psp(..., swz=True)`). TT uses 128×128 for characters.
- **Header +0x88/+0x8c** = `{count, ptr}` block (only Padme and Qui-Gon in LSW2). On PS2 the pointer targets runtime space past the file end. Copying it unrelocated corrupted the heap: the main thread spun in the list walk at 0x186e4 with a black screen. It is now cleared (count 0).
- Meshes that share a material inside one geometry object are merged while the palette union stays ≤ 8 (fewer draws).
- **Result:** LSW2's Leia rebuilt from its PS2 file matches TT's PSP model (skinning, hair, textures).

### LSW1 characters on LSW2's engine
- LSW1 and LSW2 minifig skeletons have **identical bind poses** for bones with the same name; only the order and count differ. `ghg2phg.convert(g, name, target)` re-binds an LSW1 mesh onto an LSW2 skeleton by bone name (`bone_map`; unmatched bones go to the nearest bind position). The skeleton, locators and joints come from the target, and the part table is padded to the target's part count (txt `layers_*=…,5`, `hair_layer=5`).
- `.an3` animation files are **identical on LSW2 PS2 and PSP**. The engine only loads `.an3`/`.bsa` (no `.ani`), so retargeted characters use LSW2's animation sets. Walking/idle animate correctly.
- **Character registry = `chars/charstxt.fpk`** (FPK bundle of every character .txt: `chars\Folder\name.txt`, sorted descending). Each character folder also has `<name>.fpk` (its anim pack; variants carry identical copies). FPK format in `tools/fpk.py` (round-trips byte-exact: 0x10 header, 28-byte entries, names, 0xCC-padded 16-aligned data).
- Variant .txt = `txt_file="<Template>"` + the LSW1 `layers_*` lines.
- `tools/char_templates.py` picks a template per LSW1 character. `tools/install_lsw1_chars.py` builds `build/lsw1chars/install/` + `pairs.txt` (pack list) + the new charstxt.fpk: **77 installed (65 replace their LSW2 namesakes, 12 variants)**. 68 are pending (`pending.json`): vehicles, pods, creatures and droids whose skeleton has no LSW2 match, plus names held by a differently-rigged LSW2 character. These need their own skeleton + converted LSW1 `.ani` animations.
- **Level test:** `levels/episode_iv/blockaderunner/blockaderunner.txt` with LSW1's party (QuiGonJinn, ObiWanKenobi, TC14 + BattleDroid*, Destroyer) + all converted characters (`build/neg_chars_pairs.txt`), `warp 2` → **LSW1 Negotiations played with LSW1's converted Qui-Gon/Obi-Wan models.**

### All LSW1 characters in the engine (2026-12-02) — current pipeline
- **LSW2 PSP already contains TT's own PSP versions of 74 LSW1 characters** (Qui-Gon, Grievous, Jedi, droids, clones, Padmé…, with ANI4 `.an3` animations). `tools/install_lsw1_native.py` keeps those untouched and never overwrites an existing LSW2 file (only `chars/charstxt.fpk` is rebuilt).
- **LSW1-only characters (61 with a .txt)** are installed by the same tool:
  - in a folder that LSW2 also uses with animations (Bob → GenericJedi, PadmeUpTheDuff → Padme, Mawhonic → RoyalGuard): the mesh is re-bound onto that folder's LSW2 skeleton (template by bone-name match), with `txt_file="<template>"` + LSW1 layers and a copy of the template's `.fpk`;
  - otherwise **natively**: own skeleton, LSW1's `.ani` copied under `.an3` names (LSW2's loader accepts version-2 `.ani`, check at BOOT 0x1a148), LSW1 `.bsa`, LSW1 `.txt`, `<name>.fpk` anim pack (entries `chars\<Folder>\<anim>.an3`);
  - `variant=<group>` characters without own animations (PadmePilot) borrow `chars/<group>` animations and are re-bound onto that group's skeleton;
  - trailing model bones the animations never drive are cut (`ghg2phg.convert(keep=n)`, `trunc_map` rebinds their vertices by name/nearest bone); animations with extra trailing bones get `nb` (u16 @0x10) lowered to the model's count.
- **LSW1 `.ani` layout (corrected):** records start at `ptr0 − 8` and cover bones **1..nb−1** (bone 0 implicit), 36 bytes = `[sx sy sz tx ty tz rx ry rz]`, each a float or a tagged track pointer. 44 bytes of defaults follow, then a 9·nb byte table at ptr1 (meaning unknown). `tools/ani1.py` still reads records one bone off and fails on some files: fix before any re-encoding.
- **The engine only loads characters listed in a static table in BOOT.BIN** (.data 0x245414, 240 × 0x48: +0 id, +8 folder*, +0xc name*, +0x14/+0x18 behaviour callbacks = class; loader loop at 0x1967fc, `slti 0xf0`). charstxt.fpk entries outside the table are ignored, which is why new characters never spawned. 45 code sites use the table, so it is not grown. Instead `tools/charslots.py` gives each LSW1-only character the slot of an LSW2-only character of a compatible class (humanoid, Jedi, small, droid, flyer, speeder, walker, creature, prop). The slot's folder/name pointers are redirected to new strings written over long debug/error messages in .rodata (908 bytes used). The pointer fields have R_MIPS_32 relocations (`.rel.data`), so they are rebased at load. Output `build/eboot_lsw1.bin` (run as `PSP_GAME/SYSDIR/EBOOT.BIN`) + `build/charslots.json`.
  - Donors include all OT-only characters/vehicles/minikits (Luke/Han/Lando variants, troopers, X-wing, TIE…). LSW1-era minikits, `hanincarbonite`, hub grabber/magnet objects are kept.
  - **Names/portraits (`tools/charnames.py`, run by charslots.py):** slot +0 = text id, halfword +0x3e = index into the icon-name table (BOOT .data 0x24acd8, 8-byte `{flags, name*}`; the HUD loads `stuff\icons\<name>.psc`, which holds `<name>` and `<name>1`, loader at 0xf7290). The donor's name id is reused with its text rewritten; donors without one (id −1) get LSW2-only bounty-hunter/OT-hint text ids (301…330, 95–97). Names come from LSW1's own language files where LSW1 named the character, else English. Output: `build/lsw1text/*.txt` + `build/lsw1text/pairs.txt` (pack them with the character pairs). LSW1 drew portraits only for playable characters, which LSW2 already ships, so the slotted ones use the neutral silhouette (index 293). Darth Sidious gets LSW2's own `darth_sidious_icon` (the donor's icon entry is repointed). Verified: silhouette for Tarpals/Watto, Sidious portrait, new names in RAM.
  - **Open:** LSW2 levels that spawn a donor (e.g. the cantina band in the hub) will lack that character.
- Verified in Negotiations (party test, `tools/party_test.ps1 -Chars … [-Extra list] [-Seq …]`): LSW2-native Grievous animates and attacks; Bob, Captain Tarpals, Gungan, Padmé Pilot, Zam Wesell spawn and play.
- **Sweep of all 67 slotted characters** (`build/shots/sweep_*.png`): every one loads and spawns as the player in Negotiations without a crash — humanoids, droids, Kaminoans, starfighters, pods, speeders, walkers, creatures and props. The big ones (AAT, republic gunship, jumbo homing droid) put the camera inside the model in this small room. Vehicles still use the character controller of their donor class; driving/flying behaviour comes with the vehicle levels.
- Test-rig note: a hard kill of PPSSPP during start-up leaves `memstick/PSP/SYSTEM/FailedGraphicsBackends.txt`, after which no game starts (black window). `runtest2.ps1` now deletes it before every launch.

### All LSW1 levels in LSW2's level slots (2026-12-02) — `tools/install_lsw1_levels.py`
- **One build:** `python tools/build_lsw1.py [out.dat]` = install_lsw1_native → charslots → install_lsw1_levels → pack, and copies the EBOOT into `build/textest`. Emulator check: `tools/level_test.ps1 -Areas <area idx,...> -Tag x [-NoPack] [-Extra list]` (boots, opens the hub, warps, screenshots).
- **LSW1 level table** (SLUS ELF, 0x68-byte records from vaddr 0x368678): +0 u16 area list*, +4 u16 character list*, +8 resident list*, +0x10 path*, +0x20 code ("e1_01"), +0x2c text id (low 16 bits; same ids as LSW2's level names). Character entries = `0x100 | LSW1 char index` (flagged and in the resident list = resident, flagged otherwise = player, unflagged = cutscene). Vehicle levels have no resident list: first two flagged = players.
- **LSW1 character table:** 0x60-byte records {+4 folder*, +8 name*}, 133 entries (`tools/lsw1_chartab.py`).
- **LSW2 already contains PSP builds of LSW1's Darth Maul, Count Dooku and Darth Vader levels** (`levels/maul|dooku|vader`, area records 177–193, plus unreferenced u16 lists after the bonus list). Those slots just point at them (level path/name strings "Maul"/"Dooku"/"Vader"). Maul plays fully.
- **Slots:** Ep I → e4 slots 0–5, Ep II → e5 slots 9–13, Ep III → e6 slots 18–23, Bonus → 27. Slot 14 (Cloud City Escape) stays LSW2.
- **Area records:** each LSW1 area takes a record of its slot (then spare bonus-level records, then other slots' leftovers); files go to `levels\<record path>\<record name>.*` (generated .psc + LSW1 .anm .cns .for .ptl .rtl .ter .txt + ai). Area names inside .txt/.scp (other_level=, level=) are renamed to the record names. LSW2 leftovers in those dirs and the level root are deleted.
- **BOOT patch:** the packed u16 area lists (0x24bedc–0x24c136) are rebuilt and w0 repointed; reused records get flags (0xe play, 0x2e before a cutscene, 0x40 last, 0x40e status) and their per-area code hooks (+8..+0x20) cleared. **Gotcha:** non-null hook fields carry R_MIPS_32 relocations (.rel.data 0x2c78f8); zeroing the field alone makes it the module base and the game jumps into garbage, so the relocation entries are set to R_MIPS_NONE (info 0).
- Level .txt: LSW1 party/residents/cutscene characters, streaming chain from the area order, slot music (Negotiations uses LSW2's surviving `ep1_1_quiet`). Slot level-name text ids get LSW1's names in all languages.
- **Results (warp to each level's first play area):** in-game with LSW1's parties: Negotiations, Gungan, Rescue, Retake, Maul (native), Factory, Jedi Battle, Gunship, Dooku (native), Dogfight, Cruiser, Grievous, Kashyyyk, Temple, Vader (native). The Negotiations intro loads as static geometry (no cutscene animation yet). **Not working:** Podrace A crashes (BOOT 0x113fc, null+0xec03 write in user_main; even with a 2-pod party), Kamino A shows only a starfield, Bonus A is a black screen.

## Alternative found by the user: PS2RC (github.com/SandstoneDev/PS2RC)
A source-available PS2→PSP static recompiler: R5900→C translator, EE kernel/library HLE, IOP module recompiler, VU0 translator, and a PSP runtime. It ships a GTA:SA game pack at about 13–16 fps on a PSP-3000.
- It **requires a PSP-2000/3000/Go (64 MB) with ARK extra memory on**; the PSP-1000 is not supported.
- **Rendering is written by hand per game/engine:** VU1 is not emulated. The game's renderer is replaced at its lowest stable boundary with GE code, converting VIF mesh streams and textures to GE once and caching them. That is exactly what `geom.py`/`tst0.py` already do for TT's formats. Audio (a custom sound driver: NUSND3G.IRX) needs pack glue. Their guide estimates "weeks to months".
- License: free / no distribution of game data or generated code; credit required.
- Trade-off: PS2RC runs LSW1's *own* game code (faithful gameplay, a true recomp) but likely at lower fps and only on 64 MB PSPs. The data port runs on LSW2's native PSP engine (full speed, any PSP), but LSW1's scripts/AI/characters must work inside LSW2's engine, and every data format has to be converted.

## Roadmap
1. TST0 texture converter, validated against all ~500 LSW2 gsc/psc pairs.
2. Geometry: OBJ0/INST/SPEC → DISP, validated the same way.
3. `ghg→phg` (done), LSW1 `.ani` used as-is (done), character slots in BOOT.BIN (done).
4. Convert one LSW1 level (Negotiations), swap it in for a LSW2 level, then repack and rebuild the ISO.
5. Patch the `BOOT.BIN` level table to add all LSW1 episodes (done: all 17 story levels + bonus in LSW2 slots; still to do: cutscene animation, vehicle levels, endings, Dexter's Diner hub). Run the plain BOOT.BIN as EBOOT (works on CFW).
6. Test in PPSSPP, then on hardware (ARK-5).

## Cutscenes, audio, loading screens, broken-level fixes (2026-12-02)
- Cutscenes: LSW1 `.cut` files play unchanged; each area's `.txt` gets a `cutscenes_start` block (`lsw1\<name>`),
  the first cut of a cut-type area gets `level_intro`. 78 cutscenes installed, 48 with audio.
- Cutscene audio: `tools/cutaudio.py` -> ATRAC3plus (patched atracdenc, 744-byte frames, LSW2 RIFF header),
  shipped outside pspdat.dat as `audio\_cutscenes\<Track>.at3` (`build/lsw1levels/audio_files.txt`).
- Level crawl (loading text): LSW2 level record word 6 high half = crawl text id (5 paragraphs); LSW1 level
  record +0x30 = its crawl id. `level_text()` copies LSW1 crawls into the slot ids (blank paragraphs as bare ids).
  The level start 0x12e338 plays it only when (among other tests) the previous level 0x25debc is 28, the Cantina
  hub (0x12e4c8). From a Diner door that is the Diner's own number (6), so `lsw1_crawl_test_hook` (lsw1_flow.c) has
  that one read see 28 when the area left is the Diner and the level is an LSW1 chapter, and puts the real number
  back before the crawl path's first call (0x12e860): the loader reads it too (#21, `check_crawl.py`).
- Vehicle character scenes (#30): LSW1 draws some vehicles (MTT, ATT, Gungan bongo, Royal Naboo starship) with
  their character scene `chars\X\X.gsc` (the hull; the .ghg holds only the moving parts). Its area set-up 0x252450
  loads one when the area record's flag word (word 1) has 0x80 mtt / 0x100 att / 0x400 republicgunship / 0x800
  gunganbongo / 0x2000 royalnaboostarship (16 areas, none with 0x400), and the character draw passes it on (0x231ae0:
  type -> slot -> 0x114d48). LSW2 has the same pair for three vehicles only: 0xff2c0 loads `chars\X\X.psc` into area
  +0x170/+0x180/+0x190 (types 0x21 / 6 / 0xc1) and 0xfd9d4 draws them. `lsw1_install.py` converts the three LSW1
  scenes (Royal Naboo too since #120: TT's leftover .psc, which LSW2 never loads, drew pink stripes and no engine pods); `tools/mk_charscn.py` writes the per-area mask `src/l1charscn_mask.h` from the
  ELF; `lsw1_charscn.c` loads those scenes into free slots with 0xff240 (hook 0x12f3d8; through bh_call: it does not
  save s0-s3) and, at 0xfd9d4, passes such a vehicle on as the LSW2 type of its slot (`check_charscn.py`).
- New-game "story so far" movie (LSW2 prequel recap) disabled: BOOT 0xf5fdc `beq a0,a1` -> `b`.
- Level type: LSW2 level word 11 high half (0x10 on foot, 0x11 vehicle, 0x31 flying, 0x18 chase). Set from the
  LSW1 level's flags (+0x30 high half, & 0x08, 0x02 -> 0x31); the plain vehicle bit is NOT used (Podrace crashed).
  Native Maul/Vader slots were 0x31 (from Death Star battles) -> now 0x10.
- gen_disp: instances with no draws get a private 0x83 matrix record (+0x87 filler) before the 0x8e end; BOOT
  0x3404c reads record recarr[0]-1 as the matrix record and writes through it (Podrace null-write crash).
  Records after 0x8e are not relocated by the loader.
- Podrace: 8 pods overran character memory (render list corruption at BOOT 0x113fc); vehicle levels keep <= 7
  players+residents (AnotherMiscPod2 dropped). Podrace Intro/A/B now load (track rendering still rough).
- PS2 PORT chunks are now dropped from generated scenes (no effect seen either way).
- (Superseded below: Kamino A and Bonus A are fixed.)

### Broken-level fixes, round 2 (2026-12-02)
- **Area record layout:** the real 0x80-byte record starts 8 bytes BEFORE the path word (table base 0x24c15c, not
  0x24c164). Its own flags word is at path-4 (= the last word of the previous block as `lsw2_levels.py` slices it).
  True flags: 0x40 level-complete stud screen (starfield + yellow stud tally), 0x2e cutscene, 0x0e play (LSW2
  midtros too), 0x40e gallery ("_Art"). The installer used to write them one record late, so any record following
  a "last area" became a stud screen (Retake F on 61, Temple C on 171, Kamino A on 68 - the "countdown" was the
  stud tally). `patch_boot` now writes each record's own flag at path-4. The runtime level index of an area is the
  byte at real record +0x30 (filled at boot from the level lists).
- **Stale scenes:** the psc cache only compared against the .gsc, so later gen_disp fixes (empty-instance matrix
  records, PORT removal) never reached cached areas (Retake F rendered nothing). The cache now also depends on
  gen_disp.py / tst0.py / nu20.py.
- **Bonus slot (27) type 0x0c:** BOOT 0x127ae8 -> 0x127a84 picks a runtime party list by level type; for 0x0c it is
  never filled, and 0xf71e0 walked the unterminated list into heap pointers (crash at 0xf72a4 reading "s BA").
  The slot is now typed like a story level (0x10).
- `anakin_vader` (LSW1 Vader) was never ported; level text maps it to LSW2's `darthvader` (`CHAR_ALIAS`).
- Borrowed records are re-homed under the owning level's folder, and borrowed `_Status` records are renamed
  `_Sts` (cosmetic now that flags are right). Record 68 stays reserved (harmless; the 0x44 checks are Hoth code).
- `.anm` files are filtered (`anm_filter`): records whose object is missing from the scene, or whose effects are in
  neither the area .ptl nor LSW2's general/char .ptl, are dropped (null deref at BOOT 0x7513c otherwise).
  Kamino A loses all of its effects (FLOORDUST etc. are LSW1 shared effects).
- ppsspp.ini `IgnoreBadMemAccess` = False so bad reads crash visibly.
- Verified by warp: Podrace, Negotiations, Maul, Kamino A, Retake F/G, Temple C, Bonus Intro, Bonus A.
- **Remaining:** Bonus A's camera starts hugging the corridor walls with Vader off-screen (playable, moves);
  LSW1 shared particle effects; episode endings; Dexter's Diner hub; final ISO with new disc ID / save name.
- New debug tools: `tools/ppdump.py` (memory dump), `tools/ppcond.py` (conditional breakpoint + dump).

### Episode endings and the hub (2026-12-02)
- **Endings:** LSW2 reaches an ending slot by index after each episode's six levels (slots 6, 15, 24, type 0x02).
  LSW1 `episode_i\ending` -> slot 6 (record 59), `episode_ii\ending` -> 15 (118 + a spare), `episode_iii\ending`
  -> 24 (168, 169 + a spare); `ENDING_AREAS` pins each slot's own ending records. The areas are cut-type (0x2e) and
  carry their LSW1 ending cutscenes. Verified by warp: Ep1 celebration, Ep2 Dooku outro, Ep3 medical room.
- **Relocation gotcha (black screen at boot):** slots 6/15's area-list pointers are R_MIPS_32 against section 1
  (reloc info 0x10002); the packed lists are section 0 (0x2). Repointing without fixing the reloc made the boot
  scan (BOOT 0x114418, u8 list index) loop forever. `patch_boot` now clears the reloc's address-base byte.
- **Hub:** `install_hub()` puts LSW1's Dexter's Diner (map\map_e) on area 176 (map\map), both copies LSW2 ships
  (levels\map\map\ and levels\map\). Door `level=` targets name areas; every LSW1 area name is renamed to the
  record its level now uses (e.g. negotiations_a -> blockaderunner_a). Door locking is generic (target area's
  level), no script changes. The cantina's own scripts/sfx/burnout files are deleted; tube.psc kept. LSW2's hub
  code hooks on record 176 are unchanged and haven't crashed so far. Scene psc is 7.0 MB (cantina 5.2 MB) - loads.
- Hub status: walkable with the HUD; some big black triangles and camera clipping. Not yet checked: walking
  through each episode door, Dexter's counter (LSW2's hub code expects "Counter"/"CounterA_%d" objects).

### Geometry decode and party-falls-through-floor fixes (2026-12-02)
- **Offset-mode VIF positions** (`tools/geom.py`): the "V4-16 @3 + V2-16 @4" part format uses STMOD 1, so VIF adds the
  STROW float *bits* to each s16 as an integer: pos = float(bits(row)+q) - C[1:4] (C = V4-32 @2). It was decoded as
  q/2048, which left those parts 8-12x too large: big floating, badly mapped textures. This affects 4,386 LSW1 parts,
  665 of them in the hub. Packed V3-16 @262 now uses the same exact integer add. On BR_A this format now matches
  native PSP for both positions and UVs (5,044/5,044 vertices; `build/ab/pervert.py`).
- Still not decoded: VU program 774 single-vertex sprites (V3-32 @4 + V2-32 @5, 264 parts: glows/billboards).
- **Party falls forever, enemies stand** (Retake_F, partly the hub): LSW2's terrain loader (terrain.c, BOOT 0x55c88)
  puts every terrain group into a 7x7 grid cell using five scratch arrays sized by the area record's u16 at +0x4c
  ("maxterlist", 256 in every LSW2 area). Retake_F has 263 groups and map_e has 400, so groups 256+ overwrote the
  cell indices of the first groups and the big floor (group 2) was in no cell. The player's terrain cache
  (0x58a9c) only checks listed groups; AI uses nav data, so enemies were fine. Fix: `install_lsw1_levels.set_terlist`
  raises +0x4c to the group count rounded up to 16 (`tools/terfix.py`). Retake_F: 272, hub: 400. The arrays are
  carved from the level heap's free end, so the cost is small.
- Debug helpers: `tools/ppmem.py` (memory read/write breakpoints, `PPSKIP` env var to skip PCs), `tools/fall_test.ps1`
  (screenshots without the pause menu), `build/ab/sectors.py` (live sector coverage).

### Title screen logo (2026-12-02)
- LSW2-PSP's `levels/titles/titles*.psc` and LSW1's `levels/titles/titles*.gsc` each hold exactly one 512x256 texture:
  the logo, framed the same way. `tools/title.py` swaps LSW1's logo (8-bit CLUT, written as swizzled PSP CLUT8) into
  LSW2's scene. TST0 is padded to its original size, so the rest of the file is byte-identical; DISP refers to MS00
  by relative offsets. `install_lsw1_levels.install_title` does all 6 scenes: French/German/Italian/Spanish use LSW1's
  matching logo, English and Danish use LSW1's English one. Verified in PPSSPP (English).
- Still LSW2: the PARAM.SFO title shown by the emulator/XMB, plus the disc ID and save name (planned for the ISO step).

## Final ISO (2026-12-03)

Build: `python -I tools/install_lsw1_levels.py`, then `tools/level_test.ps1 -Areas @()` (packs build/textest), then
`python -I tools/build_iso.py` -> `build/LSW1_PSP.iso` (~1.31 GB). Targets CFW (ARK-5): BOOT.BIN and EBOOT.BIN are both
the patched plain ELF.

- Disc ID `LSWT00001` (`DISC_ID` in install_lsw1_levels.py). PARAM.SFO DISC_ID/TITLE ("LEGO Star Wars: The Video Game")
  and the UMD_DATA.BIN id ("LSWT-00001") are patched by build_iso.py.
- Save name: BOOT's region table entry "ULUS10155" (2 copies, next to "ULES00479") is the sceUtilitySavedata
  gameName. patch_boot rewrites it, so saves go to `PSP/SAVEDATA/LSWT00001...`. Verified live: the savedata param
  block (size 0x600) holds gameName LSWT00001 and fileName SAVEDATA.DAT. Text id 20 (save title) = "LEGO Star Wars".
- build_iso.py writes ISO9660 itself. Exact-case names with no ";1" are required: an earlier pycdlib build
  (`PSPDAT.DAT;1`) crashed at boot with an invalid memory access because the game could not open its files. The
  PVD is copied from the original LSW2 ISO.
- Verified in PPSSPP: the window shows "LSWT00001 : LEGO Star Wars: The Video Game". The ISO boots to the LSW1 title
  menu, New Game loads the hub, and Load Game opens the save dialog ("There is no data" on a fresh memstick).
  A real save write was not done; that needs a level to be finished.

## Hardware feedback round 1 (2026-12-03)
User report from a real PSP: LSW2 XMB art, LSW2 hub party, many misplaced textures, broken hub collisions (chairs,
shop spot), hub doors don't open, fewer menu options than LSW1.
- **XMB art:** `tools/xmb_art.py` makes ICON0 (144x80) and PIC1 (480x272) from LSW1's own title logo texture;
  build_iso.py uses them and drops SND0.AT3 (LSW2's theme).
- **Hub party:** LSW2 hard-codes Leia (18) + Captain Antilles (202) as the default party. Found by write breakpoint on
  the player's char-table pointer (player create = BOOT 0xfa5d0, called from the party loop at 0x101264 over a u16
  list). `install_lsw1_levels.hub_party` patches all sites (see HUB_PARTY_SITES) to Qui-Gon (99) + Obi-Wan (0).
  Verified by warp: hub spawns Qui-Gon + Obi-Wan.
- **Hub floor:** the diner floor draws black/missing and the engine's reflection (mirrored characters) shows through:
  LSW1's floor is a reflective/transparent material. Not fixed yet.
- **Emulator observation:** the first "New Game" press after boot can drop back to the logos/attract movie; a second
  attempt reaches the hub. Not investigated.
- Patch sizes measured: xdelta vs LSW2 PSP ISO only = 92 MB; vs LSW2 PSP + LSW1 PS2 concatenated = 38 MB.
  Release scripts in `release/` (apply.bat / apply.sh / README.md); the patch has to be regenerated for each new ISO.
- **Rendering fixes (all converted scenes, gen_disp.py / emit.py):** compared against a PS2 reference frame of the diner.
  1. PS2 has no back-face culling, and LSW1's world winding isn't consistent (floors had triangle holes). LSW1 also
     draws floor reflections as 184 mirrored instances (y scale -1) of the room. Converted mesh GE lists now start
     with CULLFACEENABLE 0 and restore it (1) before RET (`GEN_CULL=1` restores the old behaviour). The earlier
     "mirror twin" approach (reversed-winding object copies) is kept behind `GEN_MIRROR_TWINS=1` (it costs about
     1 MB of hub scene).
  2. All-black prelight means engine-lit (material colour), even when LSW1 stores vertex alpha 0 with it. Those
     meshes used to take the partial-alpha path and were invisible: large walls/floors, cups, stools, door-sign
     backgrounds (the pink signs).
  3. LSW2's engine drops vertices with partial alpha (alpha 226 invisible, 254 drawn; not material 0x1a0, 0x1c4,
     group or the 0x16d bits, all tested). Alpha >= `GEN_OPAQUE_A` (0x60 on the PS2 scale) is now made opaque.
     So the diner floor draws, but without LSW1's see-through reflection.
  - Remaining: a couple of floor patches near the counter still show through (not at y=0; not identified). True
    translucency (PS2 material blend) is not mapped yet. Material field PSP 0x2c8 (0x9d00/0x9100 in LSW2, derived)
    isn't produced by ms00.convert.

## Hub doors (2026-12-03)
- **Scene animations:** LSW2-PSP still loads LSW1's PS2 `ALIB` chunk (tag handler BOOT 0x31398 → 0x2ff8c, same anim
  table scene+0x54 as ALA3). Its curve format (32-frame blocks, per-frame key bitmasks, Hermite keys
  `{time, 1/dt, tangent, value}`) is what the legacy evaluator (0x1fd48 → 0x1c184 → 0x1a7b8) reads, so ALIB is
  copied as-is (after IABL). Channels per element: 0-2 translate, 3-5 rotate (flag 1), 6-8 scale (flag 8).
- **IABL:** one 96-byte record per animated instance (INST tail word 2 != 0), in instance order. Last word = anim
  index | special index << 16 (+0x5e; LSW1 leaves 0; the engine indexes the 0xd0-byte specials with it, 0x317b4).
  The DISP special's tail word 5 is its IABL index (loader 0x25b78 binds the record, copies the special matrix,
  writes +0x5e). gen_disp fills both and sets the header version to 1.
- **Alignment:** IABL records are read with VFPU `lv.q`: every chunk must start 16-aligned. DISP is now padded to
  16 bytes (an 8-byte-odd DISP put IABL at …8 → "Invalid memory access" in 0xfa20).
- **Door collision:** LSW1 doors are terrain platforms (.ter tail entries, 0x34 bytes: size @4, pos @8, type @0x14,
  PS2 instance @0x16, remapped through INID = old→new instance map; ours is empty = identity). LSW1 moved them with
  the IABL animation; LSW2 never does (its platform specials have no IABL), so the open door stayed solid.
  `terfix.door_unlink` disables (type -1) the platform entries of IABL-animated `door*` specials in every LSW1 area.
- **Result:** hub Episode I door opens on approach and walking in moves the party to the Episode I corridor
  (spline `door_to_E1`). Caveat: a door that LSW1 keeps closed (locked) is now passable too.
- **Animation budget:** the full ALIB is shipped when it is ≤ 128 KB (the hub: jukebox, taps, lights, doors…).
  Bigger ones (Negotiations A: 462 KB → load-time allocation failure, memset on null) keep only the animations of
  `door*` specials (`tools/alib.py` prunes and compacts; every LSW1 ALIB block is self-contained) and only those
  specials are bound. Tested: hub (Episode I door → corridor), Negotiations A, Temple A (240 door specials, 210 KB).
- **ISO rebuilt:** build/LSW1_PSP.iso 1,315,710,976 bytes, MD5 fc52b29fa7b252facdb8e23b010d2dbc; release scripts updated.
- **Still open from hardware feedback:** chair/stool and shop-counter collisions, white objects / two floor patches,
  hub captions when walking (LSW1 shows them from ELF code, not the hub scripts), menu options vs LSW1.

## Hardware feedback round 2 (2026-12-03)
- **Menus:** the main menu (New Game / Load Game / Options / Trailers) already has everything PS2 LSW1's has. Pause
  Options holds only "Music" and Extras lists LSW2's extras: both are LSW2-PSP engine menus (fixed tables in code),
  not data. Not changed; LSW2 extras are not relabelled with LSW1 names (they would do the wrong thing).
- **Hub captions:** LSW1 draws its hub hints (text 680-682) from ELF code; LSW2's hub never does. The hub now gets a
  `level1.scp` (listed in script.txt) that calls `SetHint "id=631"` once; text ids 631/632/634 (unused by LSW2 code)
  carry LSW1's three hub hints, and every hint id LSW1 level scripts use (601-606, 628, 630, 633, 639) gets LSW1's
  wording in all languages. `HintAvailable` is 0 in the hub for these ids, so the script calls SetHint
  unconditionally. Hints 632/634 (minikit display, after level 1) have no trigger yet.
- **Dark floor patches = blob shadows:** materials with tex -1, colour (0,0,0,0) and the alpha-blend flag (0x16c low
  nibble 1) under stools, booths and tables have black vertices with alpha 0..40. The all-black rule sent them down
  the engine-lit path, which drew them opaque black. gen_disp now emits them as 8888 translucent black
  (`GEN_SHADOW=drop` removes them instead).
- **White objects:** salt/pepper shakers etc. use untextured prelit vertex colours up to 0xfe (PS2 scale 0x80 = 1.0;
  textured meshes never exceed 0x7f), so they are deliberately overbright and white on PS2 as well. Material
  colour has no effect on prelit meshes on PSP (tested). Left as is.
- **Collisions:** the area record's u16 +0x4a is `max_ter_platforms` (BOOT 0x192630 parses it from the .txt; default
  128 in every record, LSW2's own hub .txt sets 160). LSW1 .txt files never set it, and Dexter's Diner has 184
  platform entries (stools, stool seats, benches, cups, counter doors), so the rest had no collision.
  `install_lsw1_levels.set_terlist` now raises +0x4a to the platform count (`terfix.platform_count`), rounded up
  to 16: hub 192, Retake F 160. Probed in the emulator with `tools/ppheight.py` (drop the player on a grid, read the
  landing height): stool seats 0.18, benches 0.25, counter top 0.84.
- **Shop:** LSW2's code (0x152188) looks up LSW1-style `CounterA_%d` / `CounterB_%d` locators (4 pairs); LSW1's
  map.ai2 has 3 pairs, which are found.
- **ISO rebuilt:** build/LSW1_PSP.iso 1,315,713,024 bytes, MD5 ece7207cb2cf2d7189941032081f116f; release scripts and
  xdelta updated.

## Hub doors, round 3 (2026-12-03)
- **Chapter doors didn't start levels:** each LSW2 level-table entry (0x2523dc, 0x70 bytes) names its hub door
  obstacle at +0xc ("e4_01".."e6_07"; +0x10 control_e4_1, +0x14 mini_cam_e4_1, +0x1c lock_4_1). The hub sets
  gp-0x4798 = the level whose obstacle has the player in range (0x157538); a level door writes the next area
  (0x125e3c), maps it to the level's first area (0x125e94) and resets it to -1 unless its level == gp-0x4798
  (0x126028). LSW1's hub names the obstacles E<ep>_<nn> in chapter order, and its "E4_01" is the Episode IV
  teaser door in the diner, so every chapter door cancelled. `install_lsw1_levels.set_hub_door_names` points
  each slot's +0xc at "e<ep>_<nn>". Verified: corridor door 1 -> Story/Free Play/Challenge -> Negotiations crawl.
  Locked levels (red sign lights) still refuse, as intended.
- **Episode titles:** LSW2 text ids 500/501, 520/521, 540/541 (+510/530/550 "complete") now carry LSW1's
  Episode I-III titles (EPISODE_TEXT), so the crawl no longer says "Episode IV / A NEW HOPE".
- **Party partner:** not reproduced in PPSSPP: the partner follows through the episode doors and stops.
- **Door look:** LSW1 hub obstacles use `type=door`, which LSW2 doesn't parse (it knows play_openclose etc.).
  Converting them to play_openclose made the sign lights react but didn't change the panels' resting pose
  (swung-out slabs, same with animations off). Not fixed.
- Tools: `tools/ppparty.py` (character objects + positions), `tools/ppmove.py` (teleport any of them),
  `tools/ppheight.py` (collision height probe). winshot.ps1 is now DPI-aware (full window).

## Hub doors, round 4: first strip of every mesh was lost
- The hub loads `levels/map/map/map.psc` (area subfolder) as well as `levels/map/map.psc`; experiment pair files must override both.
- The engine treats a DISP mesh list as fixed-layout: size word, 0x48-0x4b, VTYPE at origin+0x14, first BASE/VADDR/PRIM at +0x18..+0x20,
  and at load it zeroes the first strip's three commands (checked in RAM with tools/ppfind.py). emit.encode_mesh used to put the
  cull-off command (0x1d000000) in front, which shifted the layout; then the real first strip was wiped from every converted mesh. Door panels
  lost their front faces (the "angled, half see-through" doors), and other meshes lost pieces too (diner neon sign).
- Fix: keep the native layout and emit a dummy first strip (vertices 0-2) for the engine to consume; state commands follow it.
- Reference: PCSX2 v2.8.2 portable in emu/pcsx2 (BIOS supplied by the user, not distributed); tools/pcsx2key.ps1 drives it, winshot.ps1 -Proc pcsx2-qt captures it.

## Party partner after hub doors (2026-12-03)
- **Symptom:** after an episode door (in-area teleport) the AI partner ran in place into a wall.
- **Cause:** each character's nav tracker (obj+0x2b8) keeps a "reachable spot" at obj+0x40c: the character's own
  position if inside the current path node's radius, else a point clamped onto that node. The node only advances to
  linked neighbours, so a door teleport leaves it in the hub and the spot pins to a hub point; the partner's
  FollowPlayer (0xdb124) copies the leader's spot as its target (partner AI +0xD8 = obj+0x390).
- **Fix:** `install_lsw1_levels.partner_follow_fix` rewrites the three clamp blocks in place (0xd7030/0xd7054,
  0xd72ec/0xd7310, 0xd754c/0xd7570; `_clamp_patch`): if the distance to the node is over 4.0 the node is stale,
  so take the "own position" path; otherwise clamp as before. The first version patched only the middle block,
  which fixed Episode II but not Episode I (another block fired there). A fourth spot writer (0xd7934, edge case)
  is untouched.
- **Verified in PPSSPP:** Episode II door -> partner arrives beside the player; return to the hub; Episode I door ->
  the spot follows the player and the partner follows down the corridor to the chapter pad.

- **ISO rebuilt (partner fix):** build/LSW1_PSP.iso 1,316,388,864 bytes, MD5 119a238738b21a90a1beacc86a20d165;
  release scripts and xdelta (91 MB, `xdelta3 -e -9 -B 2147483648` against LSW2 PSP + LSW1 PS2 joined) updated.

## Audio: silent levels, music and cutscene streams (2026-12-03)
Reported on hardware: only menus, crawls and the title had sound. Reproduced in PPSSPP (`DumpAudio = True`,
ATRAC/SCEIO log levels 5, `--log=`). Three separate faults:
- **Level music names not in music.txt:** the engine resolves `music="X"` through `audio\music.txt`; LSW2-PSP ships
  ep1_1_* and credits2m as loose files but never lists them, and every other LSW1 slot named a missing track.
  A level whose track does not resolve was silent apart from a few SFX. `install_music` now appends LSW1's tracks
  (`music`, plus `quiambpair` quiet/ambience; at that time no `quiactpair`; since 2026-12-11 also LSW1's 39 calm / battle pairs) and gives each slot
  its own LSW1 track (MUSIC, chapter order: Ep1_7 Maul, Ep2_5 Dooku, Ep3_6 Vader per LSW2's labels); hub
  `music="DexInside"` / `music_other="DexOutside"`. Files the original disc already has (lsw2_disc_audio(),
  cached in build/lsw2_disc_audio.json) are never replaced.
- **Cutscene streams need `cutscene "X"` entries** in the same file: the 78 LSW1 cuts' `sfx=` lines were ignored.
  Now added for every cut track.
- **ATRAC3plus header:** sceAtracSetData returns ATRAC_BAD_CODEC_PARAMS (0x80630008) when fact's sample count +
  start delay + 368 runs past the encoded frames. Our files declared every sample. `cutaudio.riff`: music =
  frames*2048 - 0x800 - 368 with a whole-track `smpl` loop (LSW2 music layout); cutscenes = (frames-2)*2048
  (LSW2 cutscene layout). `cutaudio.py [--music] --rewrap` fixes headers without re-encoding.
- LSW1 music: `cutaudio.py --music` -> build/musicaudio (59 tracks, 79 MB), shipped in audio\_music.
- Verified in PPSSPP: title, Negotiations (ep1_1_quiet), Tatooine slot (our Ep1_2_Quiet) and the Negotiations
  intro cutscene stream all pass SetData and decode.
- All conversion happens at build time; the ISO holds only native PSP formats.
- **Solved 2026-12-09** (names added to audio.cfg, tracks moved to their own file table, work/lsw1_levels/src/l1_tracktab.c). Was: 366 LSW1-only SFX sample names (e.g. NegA_ChairDance) are not in LSW2's audio.cfg, so those
  object sounds stay silent. The hardware crash ~1 s into the Negotiations intro is not reproduced in PPSSPP;
  that cutscene's audio stream previously failed SetData, which may be the trigger (unconfirmed).

## LSW1 sound effects, global AI scripts, Negotiations intro hang (2026-12-03)
- **SFX (`install_sfx`):** 333 LSW1-only `Sample` lines appended to `audio\audio.cfg` (5.5 MB of PS2 VAGs, same
  ADPCM as PSP, shipped as-is at their `fname` path), plus LSW1 `Group` lines led by a new sample. GLOBAL is
  stripped (per-level loading). The sample table is a fixed .bss array (0x40-byte slots, no bounds check, parser
  BOOT 0x9e0ec): 939 samples overflowed it and crashed at boot (0x9e46c). LSW1 GLOBAL variants that no shipped
  level file names are skipped; total 906, cap `SFX_MAX = 920`.
- **Globals (`install_globals`):** 21 LSW1 `scripts\*.scp` / `ats\*.ats` that LSW2 lacks, and `scripts\script.txt`
  gains NonJedi, Droid, FreePlayDefend, GenericDefend, DisguisedClone, CommanderPatrol (called by LSW1 .ai2/.scp).
  Shared names keep LSW2's copy.
- **Negotiations intro hang (the hardware "crash" ~1 s in):** reproduced in PPSSPP (starfield, user_main spinning
  at BOOT 0x6b4a8). The emitter update wraps its timer with `while (t > limit) t -= interval`. LSW1's
  negotiations_a/b .ptl define sound-only particle types (PlasmaSFX, Copy161) with particle count 0; LSW2's
  loader (BOOT 0x98e50) sets interval = min(interval, 1/count) = +inf, so the loop spins on inf/NaN forever.
  `ptl_zero_count_fix`: 8 words rewritten in place (same count), count 0 keeps the file's interval. Verified:
  hub -> warp 3 -> crawl -> intro -> Negotiations gameplay, droids attack, audio present.
- Test-harness note: a new game now takes longer to reach the hub, so `level_test.ps1`'s fixed waits can land on
  the attract movie; drive "cross wait:40" from the title, then warp.
- **Particle atlas (not fixed):** LSW1 `stuff/particle.raw` (256x256 RGBA) and LSW2-PSP `stuff/particle.ppt` (256x256
  CLUT8, swizzled, palette after the pixels) share the smoke/glow/sparkle/ring/sphere cells at the same
  positions; the rest differ (LSW1 bubble, lightning, footprints, snowflake, crack grid; LSW2 star, bubbles, birds,
  planet). LSW1 effects using those cells draw LSW2's image. 120 of LSW1's 171 shared general/char effects are not
  in LSW2's files; only 10 are named by LSW1 .anm files (spark1, tree_dust, mttdust, soil_1, rock1, floordust,
  js_thrust, podexplode, mac3_steam, cnt_steam1), and character files name zipup/theforce. v34 records are 984
  bytes (`{ver, n}` + n records + emitter list); v37 inserts one byte after +0x2c.
- **Shared effects in area .ptl (`ptl_add_shared`):** LSW1 general/char effects an area's .anm names but LSW2 lacks
  are inserted (as LSW1 v34 records, 984 bytes each) right after the area .ptl header, n raised; `anm_filter`
  then keeps those attachments. Added: gungan_a (spark1, tree_dust, mttdust), gungan_c (spark1, rock1),
  kamino_a (floordust), kamino_c (js_thrust), dogfight_a (podexplode), cruiser_c (spark1), cruiser_e (mac3_steam).
  Still dropped: stamp_01, magnet (defined nowhere) and 18 empty (k = 0, all-zero) .anm records.
- **Legal screen (`tools/legal.py`, `install_legal`):** LSW2-PSP's boot legal scenes `stuff/psp_legal*.psc`
  (512x512 CLUT8, full screen) get LSW1's `stuff/legal_<lang>.gsc` image (1024x1024, same framing), Lanczos-resampled
  and re-quantized at build time; German uses LSW1's English one.
- `build_lsw1.install_disc_files` removes an existing loose file before copying (Windows keeps the old name's case).
- **Podrace -> hub crash (found by `tools/area_sweep.py`):** Podrace loaded 22 character models; the last two
  (RoyalNabooStarship, Mawhonic) ran past the character memory into the area heap, the status screen's scene
  (loaded at 0x94cec00) overwrote them, and freeing Mawhonic's model when leaving for the hub read a garbage list
  pointer (BOOT 0x31cc4 via 0x320b4 / 0xe1a94, model table gp-0x69a0). Mawhonic is a real actor (mushroom0 cut),
  so instead player 2 uses player 1's AnakinsPod (`P2_SHARE`): the green pod was a second 888 KB copy of the same
  model. Verified: 21 models, all intact after the status screen, hub loads, race runs.
- **Area sweep:** `tools/area_sweep.py [idx ...]` warps through areas in one PPSSPP session and flags a user_main
  thread stuck in one code range (hang) or a crash. Passed so far: Negotiations, Gungan, Rescue, Podrace, Retake intro.
- **Gunship_A crash / converted-vehicle +0x50 list (`ghg2phg.convert`):** the PSP character loader (BOOT 0x3224c,
  list block 0x32bbc-0x32c8c) reads header +0x50 as the offset of a 16-byte `{ptr, ptr, ptr, flags[3], 0xff-end}`
  relocation list and adds the load base to every flagged pointer until a 0xff byte at +0xf. LSW2's own files keep
  it inside the file (snowspeeder, tiefighter, xwing...). `ghg2phg` copied the PS2 header verbatim, so every
  converted model kept a PS2 offset that is never relocated: usually past the file end (pods, MTT, STAP, ATTE,
  Naboo fighters, Hailfire, Jumbo droid, gunship_green, speeder_dooku), otherwise into unrelated data
  (republicgunship). The loader then "relocated" whatever memory followed the model: silent corruption, and on
  Gunship_A speeder_dooku's walk hit a float pair read as a pointer (Invalid read 0x404aa9bc at 0x32bf4,
  bgProc thread). Fix: converted files get +0x50 = 0 (no list).
- **Bonus_A / Bonus_B crash: area arena too small / mesh dedup (`gen_disp` `put_mesh`):** entering Bonus_A
  crashed in memset_jak (null dest) from BOOT 0x1326e0 (via 0x12f958). Area init (0x12edf8, 0x12f6a0) allocates the
  level object at level+0x264 with 0xe00d4: 0x218 header + 64 slots x 0xf68 = 0x3da00 from the **area arena**
  (level+0x104 cur / +0x108 end, ~5.3 MB, 0x9a1f3c4-0x9f6fc00). The array allocation fails quietly (+4 stays null)
  when the area's own data leaves too little room: Bonus_A left 0x2ff98, ~56 KB short; Negotiations_A had only
  ~2.9 KB to spare. Streaming neighbours do not share that arena (Bonus_A/B left the same free space with or
  without each other streamed). Cause: LSW1 scenes repeat byte-identical meshes under different parts
  (Bonus_A: 321 duplicates, 497 KB). `gen_disp` now writes each mesh once and points every part at it
  (`GEN_DEDUP=0` disables). All LSW1 scenes: -9.25 MB in total (bonus_a 4.33 -> 3.83 MB, negotiations_a
  4.02 -> 3.72 MB, hub map_e 7.57 -> 7.28 MB). Shared meshes render correctly (Negotiations consoles, Bonus bricks
  and canisters). `NO_STREAM` (install_lsw1_levels) can drop a streaming pair if ever needed; it is empty.
- Debug notes: a breakpoint in a branch delay slot (e.g. 0xe013c) is hit even when the branch skips it; read the
  allocator's s0-4/s0 (cur/end) to see the arena. `scratchpad allocfail.py` style: conditional bp on the exit.

- Full regression sweep (2026-12-03) after the ghg2phg +0x50 fix and the gen_disp mesh dedup: all 85 areas load and run, no hangs (build\sweep_full.txt). The release ISO/xdelta has NOT been rebuilt with these fixes yet.


## Hub feedback round 3 (2026-12-04): black props, Dexter/WA-7, shop pad - investigated, NOT fixed
- **Black props** (shelf items top-left, drinks dispenser right of the counter): all 150 hub textures decode. Not
  the engine-lit path either: GEN_LIT=0 (prelit grey) turned the stool bases grey but left these black. gen_disp now
  draws blend-nibble-2 (additive) glass with black prelight as translucent material colour (`GEN_GLASS`, default on;
  e.g. the dispenser cover obj 839 / mat 222, cup glass mat 30) - no visible change to the black props. The
  dispenser shows coloured from some angles and black from others, so suspect an env-map/special material next.
- **Dexter / WA-7:** LSW2 spawns its barman at "Barman_Origin" (BOOT 0x1526ec, char 16, script "barman") only when
  char 16's model is loaded (table gp-0x69a0 -> +0x1c, s16 per char id). The hub loads only the party: it never
  parses a characters_start block (parsers 0x19ccdc / 0x19d1f8 never hit). dexter (slot 154) and wa7 (slot 170) are
  packed. `HUB_DEXTER=1` adds them as .ai2 creatures + a .txt character list, but without a loaded model nothing
  spawns. Next: find the hub's model-load path (party list) and add 154/170, or repoint the barman spawn
  (0x152718 char id, 0x231568 locator, 0x231578 script) once the model loads.
- **Shop pad "slope":** on the studded rectangle in front of the counter (x -8.0..-6.8, z 0.2..1.2) the player is
  walked off within ~1 s: player +0x295 = 0x1b and action +0xd7d = 0x34 while moving, heading and speed change like
  a walk, target-ish point at +0x178 = (-6.67, 0, 2.19). Ruled out: terrain (flat quads, same quads at a point that
  doesn't drift), stool platforms (`HUB_TER_EXP=stool`), .ai2 seat records (`HUB_SEAT_EXP=1`), the AI partner,
  LSW2 counter locators (CounterA/B lookups renamed), every per-frame hub call in 0x157800..0x157a5c (NOPed).
  Next: find who sets action 0x34 (writers of +0xd7d, e.g. 0x103174) with a CPU breakpoint while standing on the pad.

### Dexter / WA-7 in the hub (2026-12-04, done)
- The hub's model list is a 10-byte .bss buffer (seg-1 0x1271b8, `{party0,1,party1,1,-1}`) filled by BOOT 0x10006c and
  handed to the loader 0xf742c by 0x127a84. It cannot grow in place (0x1271c8 is another variable).
- `hub_residents` retargets the 8 HI16/LO16 relocations that address it (0x100074/7c/84/9c, 0x127a8c/90/ac8/acc) to an
  18-byte list in the .rodata pool pre-filled with `{_,1,_,1,154,1,170,1,-1}` and nops the filler's -1 store (0x1000a0).
- `hub_creatures` (now always on) adds Dexter (DEXTER_ORIGIN, dexter.scp) and WA-7 (COUNTERA_1, waitress.scp) as .ai2
  creatures. Verified in PPSSPP: both models load and both spawn. WA-7 seen on screen; Dexter stands at his origin
  behind the diner counter, out of the camera angles tried.
- Removed: the 0x117d64 builder patch (0x117b20 is never called for the hub) and the .txt characters_start block.

### Hub black decals (2026-12-04, in progress)
- Not textures, mipmaps (mip count 1 like LSW2), lighting leakage (GEN_LIT=0 no change) or UV scroll (no change).
- The black episode roundels sit on `lock_N_on` (obj 220, material 94, tex 54) / `lock_N_off` (obj 226, mat 95,
  tex 55) specials stacked on the numeral roundel (static). Chapter lights are `lock_E_C_on/off` pairs. LSW1's hub
  code hides one of each pair by progress; we draw all, so they z-fight per camera position.
- `hub_special_names` renames them to LSW2's names (lock_1/2/3_C -> lock_4/5/6_C, lock_2/3 -> lock_5/6,
  lock_4 -> lock_b). Verified: LSW2's hub init (BOOT 0x152798) finds them and 0x15f78 sets the right on/off by
  progress (special +0xb8 bit 2).
- But the generated DISP ignores that unless header +0x74 has 0x10000 (instance visibility bytes, t48). Setting
  it (HUB_SPECIAL_VIS=1) hides the chapter lights correctly but also hides door panels, tube lights, neon sign -> off.
- The `lock_N_on` cover disc (material 94, PS2 0x1af bit 1, engine writes 0x2b4/0x2c8 at runtime) renders solid
  black even when shown alone; adding normals (GEN_ENV_NORMALS=1) did not help.
- Shop shelf items likely the same mechanism (shop_toolN / shop_toolNb, shop_%c, Dex_icon specials).
- Debug switches: GEN_DEBUG_TINT=1|shadow|lit|alpha|prelit, GEN_SKIP_INST=i,j,...
- Experiment switches still read (all off unless noted; full_build logs any GEN_/MS_/CHAR_/HUB_/LSW1_/REFINE/TER_ that is
  set). 2026-12-12 state: HUB_TER_EXP (disable named hub platforms) and HUB_SEAT_EXP (drop the stool seat records) are
  dead experiments; HUB_SPECIAL_VIS=1 is superseded by GEN_SPECIAL_VIS (specials start shown or hidden by LSW1's INST
  flag, on by default); LSW1_UNROTATE=1 keep off (LSW2 reads the .ter orientation flag itself); LSW1_UNLINK_DOOR_TER=1
  restores the old door-platform deletion (with -DLSW1_DOORCOL for the slab code); GEN_LOD=1 needs an engine patch that
  also changes LSW2's levels (owner); GEN_REFINE* (refine.py) experiments; GEN_ENV_NORMALS and GEN_OVERBRIGHT are on by
  default (=0 turns them off). LSW1_KEEP_DOOR_TER is gone (door platforms are kept by default).

### Runtime PRX (2026-12-04)
- `prx/` (pspsdk, built in WSL: `make -C prx`) -> `prx/lsw1.prx`, copied to `USRDIR/lsw1.prx` by build_lsw1.
- Loader: `install_lsw1_levels.prx_loader` points the start-up `jal main` (BOOT 0x214, R_MIPS_26 reloc kept) at a
  cave in the .rodata debug-message pool (5 pieces chained with `b`, the pool has no piece >88 bytes). The cave
  computes the load base with `bal`, calls the game's own ModuleMgrForUser stubs sceKernelLoadModule (0x2188f8) /
  sceKernelStartModule (0x2188e8, args = 4-byte base), then jumps to main with the original a0/a1/ra. No PRX ->
  game starts as before. Verified in PPSSPP: LSW1PORT loads at 0x8bb1700, game still at 0x8804000.
- module_start hooks BOOT 0x15f78 (show/hide by handle) with a C copy that also collapses a hidden DISP special's
  draw matrix (+0x40 rows 0-2 zeroed; restored from +0x00, identical for every visible special) when the DISP header
  has no 0x10000 flag. Fixes the stacked on/off progress lights in the hub without touching doors/tube lights.
- Still open: the episode roundels show `lock_5/6/b_off` (engine says locked), which sits coplanar with the static
  numeral roundel and goes dark from the diner side (env-mapped mats 94/95; 0x2b4 = 0 only dims the green lights).
- Shop textures (tex 131 digits, 132 letters, 139 tool icons, 146-148) decode correctly; 131/132/139 are atlases
  downscaled 4x by the 64x64 budget (e.g. 512x128 -> 128x32), so the icons are coarse. `build/shoptex/compare.png`.
- Shop pad: no longer frozen-state; sampled player while on the pad: action +0xd7d = 0x34 with target +0x178
  alternating (-6.87,0,0) and (-8.0,0,0.19) - the player is walked between two points.

### Texture resolution + decal depth (2026-12-04)
- `gen_disp.TEX_FACTOR` keeps chosen textures above the 64x64 budget per scene (`GEN_TEX_FACTOR=0` disables):
  hub neon sign 12 at 128x128, shop digits 131 256x64, letters 132 256x64, tool icons 139 256x128. Same-spot
  captures with and without it are identical apart from detail (no memory/black-texture side effect).
- `gen_disp.push_decals` (`GEN_DECAL_PUSH=0` disables, `GEN_DECAL_GAP`, default 0.03): flat parts lying within 3 cm
  of an overlapping parallel part of the same object are moved along their own facing to a 3 cm gap (stacked
  decals cascade, e.g. window unit obj 204: inlay mat 9 +4.3 cm, neon mat 17 +6 cm). LSW1 puts them 0-1.3 cm off,
  fine on PS2's 24-bit depth, z-fights on PSP's 16-bit depth (GE has no depth bias). `tools/zfight.py` (slow,
  cross-instance only) lists near-coplanar overlaps between instances.
- Hub tour (fresh boot, teleports): diner window neon signs clean. Still wrong:
  - specials go black depending on where the player/camera is: episode roundels (lock_N_off, mats 94/95), shop
    shelf items (mat 248, alpha, tex 139: black silhouettes with correct alpha), drinks dispenser. Fine from the
    hall (-10.5,0,1.5), black from the diner (-9,0,3). Not env mapping (mat 248 has no 0x1af bit), not special flags
    (+0xb8 = 6 / header 0 like 40k LSW2 specials), not prelight (GEN_LIT=0). Next: GE frame capture of the same
    special in both spots and diff the lighting/material state.
  - Episode I room (60,0,52): huge stretched pink neon in front of the camera (window unit neon, alpha part, likely
    a near-plane crossing triangle the opaque parts' culling avoids).

### Force objects (2026-12-04) - `tools/forcefile.py`
- **Bug:** no Force object worked anywhere. LSW2's .for loader (BOOT 0x1ac1d0) returns early for version > 6; every
  LSW1 .for is v0xb..0x12 (60 of 68 are v0x12), so each area loaded 0 Force objects.
- **Formats:** LSW1 reader SLUS 0x2b9038 (100-byte v0x12 records, fields gated by version, see the module docstring);
  LSW2 v6 = 91-byte records. Field/type mapping from 339 name-matched records of the LSW1 levels LSW2 ships in both
  formats (Maul, Dooku, Vader; LSW2 also keeps `vader_a/old_vader_a.for` v0x12). TT hand-retuned many floats in
  that port, so the converter uses LSW2's per-type flag templates and default floats and carries name, type, group,
  studs and the f3 pair (C10).
- **Type map:** 0->0x4 throw, 5->0x2 wobble, 8->0x1 build (group+8), 9->0x400 hinge (stools/benches/levers),
  10->0x40 stack, 11->0x8 lights, 25->0x1000 lift, 26->0x2000 break. All 68 LSW1 files convert; v0xb/0xc files
  have 192 unused trailing bytes.
- Installer converts at build time (levels + hub). Verified in PPSSPP: hub loads 250 Force objects (was 0); the
  diner stools glow and tip over under the Force. Not yet checked: build piles/lights in the hub, Force in levels.
- **Hub check (2026-12-04, PPSSPP):** stools tip over; diner salt/pepper shake and pop silver studs; girders B (bonus
  room, chain 29) glow and assemble in the hatch; hall light `light_a3` changes runtime state when Forced. Girders A
  and both `gird_*_pop` start hidden by their obstacle chain (map_e.txt chain 28/29: build, then blow up the pop) -
  engine logic, not a conversion bug. Runtime: Force table = level+0x7ec (0x40-byte entries), level+0x7f8 (0xc8-byte
  live entries, +0x6c world bbox centre); special +0xb8 bit 0x200 = listed in an obstacle, not Force state.
- **Force anims (gen_disp.anim_plan):** big ALIBs (> ALIB_FULL_MAX) only bound/kept `door*` anims, so in
  Negotiations A every Force object's anim was dropped (the door frame snapped instead of shaking). A `keep_names`
  parameter was threaded through but the test never used it; now Force-object names (`force_names`, from the .for)
  are bound and kept too. Runtime model (BOOT 0x1a5400 group update, anim player 0x317f0): Force sets the anim
  instance's play bit (+0x50 |= 1) and speed +0x40 = +0x54 * weight (weight +0x1c ramps 0->1 at 5/s); current time
  +0x4c advances at 60 frames/s and the object completes when it reaches the anim length (float at anim +0).
- **Eject: superseded (2026-12-13, issue #26).** The baked flight described next is off by default (`GEN_EJECT=1`
  brings back the flight only: b5[1] no longer gets the blow-up flag, so such an object would fly but stay shown).
  The record's direction is the stud direction: LSW2 static +44..+52 (AddForcePickups 0x1a16ec -> AddPickups
  0x1d2b10 -> rand_vel 0x1110b8, speed +56, blow-up debris 0x1a3338), as LSW1's static +56..+64 is in LSW1's own
  AddForcePickups (0x2b4060 -> 0x2cea50 -> rand_vel 0x23ecc0) and blow-up (0x2b151c). The Negotiations vents tilt
  open, stay, and throw their studs that way. Old note:
- **Eject (LSW1 .for b5[1], `alib.eject`, `gen_disp.eject_plan`):** LSW1 objects with this flag fly off along the
  record's direction (`vA`, v0xa+) at its speed (`vB`, v0xb+) when done - e.g. the Negotiations A vent panels
  pan20/pan21 (z +-0.9). LSW2 has no such behaviour
  (its blow-apart Force objects are all hand-animated; type 0x1000 = break by attack, not Force; static bit 0x8000 only
  marks completion in the save, 0x1a3538). So the flight is baked at build time: the object's anim gets 45 frames of
  world-space translation keys (direction*speed, gravity 20) plus spin, then a key that drops it to y-200. LSW1 anim
  format: 1 node, 1 element, 9 channels tx ty tz rx ry rz sx sy sz (defaults; FLT_MAX = animated), channel
  {flags 0x8001, keys, count}, key (time, 1/dt to next, slope, value), linear; translations are world offsets from
  the instance position, rotations absolute Euler. Shared anims (6 panels use one swing) get a copy each, appended to
  the ALIB table, IABL record repointed. Only LSW1 type 5 for now (chairs/coin_door/barrels also carry the flag).
  Testing tip: Force only picks targets in front of the player - turn after teleporting.
- **Levels:** Negotiations A loads 238 Force objects; a code breakpoint on the
  Force-start store (BOOT 0x1726e8, s0 = live entry being Forced; it sets entry +0x20 |= 2 and player +0xd7d) picked
  a target beside 8 of 9 test spots: build pieces (form*, pick_col1a, lift_01a6), wobble (pan16, arm_cog2a), stack
  (stack_box_02). The miss was the corridor lever handle_LOD29, a one-shot gadget trigger that the earlier test had
  already used (its live +0x20 enable bit 0x4000 is then clear). On screen: Force pose, the door mechanism glows, and
  the tutorial hint shows. Test helper: scratchpad ftarget.py pattern (teleport, press circle, break at 0x1726e8).
  Player +0x295/+0xd7d sampling is unreliable for this - use the breakpoint.

## Setup distribution (2026-12-05)
- **Player Setup** (`tools/lsw1_setup.py` core, `tools/setup_main.py` window, packaged by `tools/build_setup_exe.py`
  -> `build/setup_exe/LSW1-PSP-Setup-<ver>.zip`): the player picks their own discs, Setup checks size + MD5,
  extracts what the build reads into a scratch folder, runs the normal build there and writes `LSW1_PSP.iso`. No game
  data or xdelta is shipped. Discs are read in place (`tools/iso9660.py`; `TTDat(path, base)` reads GAME.DAT inside
  the ISO). LSW2 PS2 is optional (3 characters borrow its skeletons). Needs FFmpeg; ships the patched atracdenc +
  MSVC runtime. Full run from the three raw discs: ~26 min, `psc: 91 errors 0`, boots and plays (Negotiations).
- Setup.exe runs each build tool as a bundled module (`Setup.exe <tool>.py args`) and multiprocessing workers come
  back through freeze_support; tool errors go to the log (exit 1), never a dialog.
- **Stale dev extraction:** the dev `work/lsw1` holds 1,176 files at wrong paths (byte-identical duplicates from an
  early extractor run, e.g. `levels/bonus/script.txt` = `levels/bonus/bonus_b/ai/script.txt`,
  `_soundfx/...` = `audio/_soundfx/...`). The dev build (and the published xdelta) installs ~450 of them into borrowed
  LSW2 level folders. A clean extraction (Setup) does not; otherwise the disc trees match file for file, except 16
  .phg characters (dev builds used `--skip-chars`, i.e. older conversions). Re-extract `work/lsw1` before the next
  dev build.

## Symbols from the Crash: Wrath of Cortex demo (USA, SLUS-29010)
- Its ELF is a debug build: 3,997 named functions, 3,514 globals, .mdebug (232 source files: nuanim.c, nugscn.c,
  nuhgobj.c, nufpar.c, nu2api.h ...). Same engine family as LSW1 (GSC/GHG/TER/PTL/AI/CUT files).
- `tools/symmatch.py` (exact normalised-body matches) + `tools/symprop.py` (call-graph spread): 243 names in LSW1 PS2,
  229 in LSW2 PS2, 0 in LSW2 PSP directly (different CPU/compiler). Mostly maths, lists, texture/font/camera helpers,
  GCut cutscene start-up, script parser, Sony SDK. Results: `ext/crashdemo/prop_*.json`.

## LSW2 Mac symbols: blow-ups and stud payouts (2026-12-05)
- **Source:** LSW2 Mac (user's copy), the i386 slice of the Universal Mach-O at `ext/lsw2mac/game_i386.bin`, has 21,021
  named symbols. `tools/macdis.py dis|callers|find`. Its world/force structs match LSW2 PSP field for field (world
  +0x7f8 live Force array, entries 0xc8; +0x870/+0x878 blow-up records), so Mac code reads as a commented PSP build.
- **.for flag bytes:** the 16 flag chars of a v6 record pack into static+0xc (u16), char i -> bit i (edforLoadPage).
  The final record byte is the payout multiplier (static+9 low nibble); payout = multiplier x studs (static+0x1c).
  - **bit 15 (char 15):** FinishForceObject calls BlowUpForceObject: hide the object, pay studs, then (if the area
    .txt has a `blowup_start` record whose `force_name=` matches) debris, sfx, explosion, camera shake. No record = just
    hide + pay (FindForceBlowUp result is null-checked).
  - **bit 7 (char 7):** read only by AddForcePickups: random coin types (set) vs largest-first (clear).
- **Force targeting (TargetForce):** needs static char 2 (bit 4), live entry byte0 bit 0, f20 & 0x101 clear, and passes
  obstacle checks (Obstacle_AtStart). Type 0x1000 (LSW1 type 25, barrels) is never Force-targetable: it blows up when
  hit (SmashForce, which also calls Obstacle_Finished). 0x2 wobble + char 15 is Forceable and blows up, but does not
  jitter and does not finish the obstacle.
- **Negotiations A first door (chain "firstdoor"):** phase 1 (5,1) is terr_cube + form, form1..55: 56 LSW1 type-8
  build pieces (group 0 -> LSW2 group 8, .for v18 field `fd` = 0.0, flags 0x101 = already built). Phase 2 (5,2) is
  fall1..33, the fly-apart copies (animated instances, sfx NegA_DoorExpl, auto_start); phase 3 (5,3) the pick* piles.
  Kept as a build group so the pieces jitter under the Force and finishing it ends phase 1 (collision off: walk-through).
  `forcefile.smash_groups` (fd 0.0 type-8 groups whose master is in SMASH_NAMES = {form}) gets char 15 on every piece;
  `forcefile.blowups` adds a `blowup_start` for the master (EXPLO_01, cam_shake) with `obj="formN",off` for the other
  55, since the group finishes them without FinishForceObject. Phase 2's pieces then play their LSW1 animation:
  `gen_disp.obstacle_names` keeps obstacle obj= animations in the pruned ALIB (Negotiations A: 382 bound instances,
  230 anims). LSW1's list names "fall19", but the scene's piece is "fall58", so it never moved and stood in the doorway;
  `gen_disp.obstacle_fix` repairs such names (one missing name + one unreferenced special in a numbered family of 8+)
  in the installed .txt and in obstacle_names. fall21/fall28 (the round centre: upper and lower arcs) still stayed:
  their IABL +0x50 (anim instance play flags, bit 0 = play) is 0 where the other 31 pieces have 5, and LSW2's
  obstacle code does not start them. `gen_disp.obstacle_play_fix` gives 0-flag pieces their obstacle's common flags
  (obstacles of 8+ animated pieces, same numbered family only; switches/lights elsewhere are left alone).
  pan20/pan21 are vent panels, not the door. Testing: build_lsw1.py repacks build/textest; install_lsw1_levels.py
  alone does not.
- **Stud payouts:** AddPickups (BOOT 0x1d2b10, Mac _AddPickups) pays a value either with random coin types
  (GetRandomCoinType 0x1d2a94, retried until it fits: many small studs) or largest-first (0x1d2aec: fewest objects),
  chosen by $t3. 12 of 14 PSP callers asked for random (11 hard-coded, AddForcePickups from the .for flag, ObjHitObj
  from data). `install_lsw1_levels.greedy_studs` sets $t3 = 0 at all 12 (`GREEDY_STUD_SITES`), and forcefile.convert
  clears char 7, so every payout uses the fewest stud objects. Same total value; cap 0x7d000 unchanged.
- **Blow-up text keys** (ConfigureBlowUps): use_type= set_type= force_name= obj= (,off ,on ,obstacle_trigger
  ,force_trigger ,always_back_on ,collide ,damage) sfx= deb_name= part_effect_name= effect_on= effect_off=
  player_speed= magnitude= gravity= lifetime= no_terrain sphere obj_bounce_mul= add_within_bounds= add_explosion
  (flag 4) add_push_explosion (0x14) explode_radius= explosion_ignoredroids minikit hit_points= cam_shake[=]
  camshake_normal/double/half rumble_full/half vehicle_only ... respawn_time= respawn_deb=. LSW1 area .txt files
  already carry their own blowup blocks (barrels) and are installed as-is.
- **work/lsw1 re-extracted** (4,223 files, clean); the old tree with the 1,176 stray duplicates was discarded.

## Silver cubes: clear helper blocks (2026-12-05)
- **Cause:** LSW1 collision/helper blocks (terr_cube, pick_col*, *_col, dummy*, terrnull*, *_terr...) use an
  untextured alpha-blend material (MS00 +0x16c low nibble 1, e.g. Negotiations A material 87, colour 0.5 grey, alpha 0)
  and vertex colour (0,0,0,0): nothing is drawn on PS2. Converted, they drew as solid silver cubes.
  `gen_disp.gen` drops untextured blend-1 parts whose vertices all have alpha 0: 442 parts in 56 scenes
  (GEN_KEEP_CLEAR=1 keeps them). 15 textured parts with zero vertex alpha are kept (their alpha might change at runtime).
  Collision is unaffected (it comes from the .ter / special, not the mesh).
- **Tried and reverted:** LSW1 INST flags (gsc INST +0x44) bit 0 = shown at start, 0x20 = special. Starting the 0x24
  specials hidden emptied the Negotiations A table (lodGroup9..12 are LOD objects LSW1 shows up close), and the 76
  hidden statics include ones with no visible twin, so both are left as before. Adding pick_col* to the firstdoor
  phase 3 obstacle would also have removed their collision until phase 3.
- Debug helpers (session scratch, not in the repo): hide/show a live special by clearing/setting +0xb8 bit 1 via the
  PPSSPP websocket `memory.write`; specials are 0xd0 bytes apart, base = blow-up sub instance - 0xd0 * SPEC index.

## Scenery lit with the HUD's light set (issues #20, #29; 2026-12-13)

- **Seen:** the Diner's door signs turned lavender (also pink or green) and lost their number plates and the grey arch
  band, depending on where the camera was; Negotiations C's hangar boxes and gate the same (#29).
- **Cause (GE frame dump, `gpu.record.dump`):** the signs' top layer is an engine-lit part (material 0.655 / 0.655 /
  0.627, drawn 16 depth steps over the prelit plate). It was drawn through the primitive begin 0x40828 (from 0x26cc0),
  whose two `jal 0x367d4` (0x4092c, 0x40964) pass the live global light set (0x81598). In LSW1's areas that set holds
  the HUD icons' default: ambient 0x7f7f7f and three lights 0x7f7fff / 0x7fff7f / 0xff7f7f. The world matrix holds the
  camera, so those lights turn with it: each face took the colour of the light it faced. The fix of 2854b8e (static
  lists at 0x15078) did not cover this path.
- **Fix:** `wrap 0x4092c / 0x40964 lsw1_object_lights_pre` (lsw1_flow.c): the same rule as the static lists (LSW1
  areas, only while the set is the engine default, the scene snapshot's copy instead). `lsw1_object_lit = 0` turns it
  off. 0x40828 is shared: the 2D HUD / menu quad helpers (0x2853c, 0x287e0) go through it too, harmlessly (through
  mode: the GE ignores lighting). The HUD's lit icons use 0x3e604, not wrapped: the portrait is unchanged.
- **Test:** `scene_lights.py` (frame dumps in the Diner and Negotiations C: no lit draw with the default set; FIX=0:
  2177 / 1226 / 38 / 18 lit 3D draws with the default set). `ge_dump.py` reads the dumps.

## Level parts flash with the character on Triangle (issue #123; 2026-12-18)
- **Report:** while the name and icon flash, parts of the level change colour too (Factory_D's machines and platforms).
- **Cause (GE frame dumps):** the flash multiplies player 1's lights (0x1d4c5c). The deferred drawer 0x13124 goes through
  the materials by number and gives the scene's lights only to the first one after another scene's (s6 = the set given
  last). The GE runs the materials by pass, in another order: Factory_D's material 22 (560 draws at the door to Factory_E)
  comes after the characters there, with no lights of its own, and kept the last character's. Always, not only during
  the flash: the calm machines were lit blue from the side by the character's second light.
- **Fix** (`lsw1_flow.c`, hook 0x13208): in LSW1's areas and the Diner s6 = 0 for every material, so each one gets the
  scene's lights. These parts therefore also look a little different when nothing flashes: the area's light only, as the
  scenery around them. `lsw1_relight = 0` turns it off.
- LSW2's own levels run the same drawer and are left as they are; not checked there.
- **With #164:** that fix sends the scene's lights again at the end of every queue a character used; this one covers the
  area's own geometry, drawn at the end of the frame. The flash is in the part of the light set that #164 replaces, so
  it does not carry it over.
- **Test:** `check_flash_123.py` (frame dumps before and during the flash, until a dump catches it: it blinks): with both
  fixes the character's 209 draws flash, none of the 16072 scenery draws does, and they keep one light set (5/5, three
  runs). `control`, both fixes off: 560 scenery draws a frame flash with it (2/5). `scene_lights.py` (#20, #29) passed
  before the merge with #164.

## Force glow beside build groups (issue #28; 2026-12-14)

- **Seen:** the blue Force glow of a build group sat off the group: on the floor beside Negotiations C's hangar gates,
  under its glass pile, and it moved the wrong way while the pieces built.
- **Cause (code):** the glow (GAMEQ_force_glow 0x169180) goes to the centre 0x168c04 returns. For a group whose parts
  carry flag 0x200 that is the middle of the box around the parts' bounding spheres (radius x 0.75), counting every part
  with flag bit 0x1 or 0x8 (0x168e00). LSW1 (0x282f54) counts only the parts its data makes Force-able (static +0x34 & 9)
  and leaves out the rest: hidden terrain cubes (`ter_cube*`, `pCube23x`, `terr_cube*` about 2-4 below the gates and
  piles), collision pieces and some loose bricks. The converter gave those parts the build-pile template's byte 0 (bit
  0x1), so LSW2 counted them and the glow was pulled towards them.
- **Fix:** `forcefile.mixed_parts`: in a build group where some part is Force-able in LSW1 (Force or thrown), a part
  with no LSW1 hit kind gets flag byte 0 clear. This follows LSW1, not most of TT's conversions: of the 34 such parts in
  the LSW1 levels TT shipped converted, TT cleared byte 0 only on Maul_A's `bridge_d1/d3` and `truck_bod` and kept it
  on the other 31 (Maul_B `shad_*`, Maul_E `pot_shot1_*`, Vader_A `handle_b*`, Vader_B `bit_*`). LSW1's Force chooser
  (0x27f41c) skips those parts too, so targeting is LSW1's as well. Bit 0x1 is read in several places, all meaning
  "a Force target" (among them 0x168e00, the chooser 0x1718d0 / 0x171f98, 0x1a505c, 0x1a7b10, 0x1a8d8c, 0x1a9080);
  0x1a8d8c marks the group Force-able if any part is; the builds below show the groups still build from their
  other parts. Groups whose
  parts all lack a hit kind keep the template, as before. LSW1's second exclusion, `static+0x14 &
  0x200`, is a byte of the .for record (#159 below). Not modelled: thrown-only groups (Jedi_B g5, Kamino_E g3, g5, g6, Retake_B g0) still get the
  template's byte 0, as before this change.
- **Where:** 110 groups in 36 LSW1 files (35 areas and the Diner's `map_e` g4, which the test does not load). The
  glow was more than 0.3 off the group's centre in 34 groups, the worst Temple_B (3.3), Factory_B (1.9), Gungan_B
  (1.7), Retake_E (1.3) and the Negotiations C gates (1.2). In 51 groups one part is left that the Force can target
  (LSW1's own target set). Checked with the Force: Retake_B's `form_a` bridge builds (13 of 13, Forced from beside
  `form_a1`) and Negotiations_A's first door (the smash group whose master `form` lost the bit) breaks (56 of 56), as
  before; by Kashyyyk_C's X-wing P1 targets `x_wing_force`, as before (the scripted Force hold does not finish
  that build with or without the change); by Bonus_A's `tank_h1` P1 targets `tank_h1` from the side facing it,
  where the old flags gave
  `tank_c1`, a part LSW1 never targets.
- **Test:** `force_glow.py` (lane fglow) loads every such area, applies 0x168c04's group rule to the flags the game
  loaded and checks that each group counts exactly LSW1's parts (a part with no special fails; a group with nothing to
  place is allowed only in Kamino C, which empties its Force list after loading). `FIX=0` puts bit 0x1 back in memory:
  all 104 groups it checks fail (PASS: 108 of 108, the 4 Kamino C skips included). Cruiser A (270) is skipped:
  it crashes on a direct load with or without this change (#54).

## Force glow on the piece aimed at, not in the middle of the pile (issue #159; 2026-12-22)

- **Seen:** in Grievous_A the glow of the rubble pile was under the platform.
- **LSW1 (0x282eb0-0x2832a4):** the glow goes to the middle of the whole build group only if a part it counts has static
  +0x14 & 0x4000, the first v0x10 byte of its .for record (read at 0x2b83a0). 51 of LSW1's 236 build groups have it, 47 on a counted part.
  For the others the glow is on the piece the Force is aimed at. Parts with static +0x14 & 0x200 (the fifth v3 byte,
  0x2b7f9c) are left out of the middle, and the Force chooser skips them (0x27f468): only the remaining parts are
  targets, in many piles just the handle.
- **Cause:** the converter dropped both bytes and gave every pile the PSP's whole-group flag (.for flag byte 9, static +0xc &
  0x200). Grievous_A's rubble has eight parts 2-3.4 below the platform, so the middle was at y -1.33, 1.4 below the bricks.
- **Fix, data:** `forcefile.convert` writes the two bytes to flag bytes 9 and 11 (0x800). TT's Dooku_B has byte 11 on exactly
  the eight parts LSW1 marks. 0x200 is read only where the PSP places the glow (0x168f1c). 0x800 is also read by its Force
  chooser (0x171fec) and at 0x1a5070 (LSW1 0x2b3a70), as in LSW1. So in 22 piles pieces the port let you aim at are no longer
  targets, only the ones LSW1 takes: Kamino_C g4-g8, g10, g11, Kamino_E g1-g6, Jedi_B g2-g6, Dooku_B g0, g2, Temple_B g14,
  g15 (LSW1's group numbers). Outside the piles three objects have the byte too and are no longer targets: Maul_E's
  `wallpanel_a2` and `wallpanelx_a2`, and Factory_B's `mini_tube`. TT itself kept byte 9 on nearly all piles of the LSW1 levels it converted; this
  follows LSW1.
- **Fix, code:** 0x168c04 is wrong for a group without the flag: its walk over the parts overwrites the aimed piece's box
  (sp+0x1c..0x30) with the last part's, in world space. `l1fs_rule` (hook 0x168d4c, `lsw1_fsparkle.c`) skips the walk for such
  groups in LSW1's areas, so the piece's own box is used. LSW2's levels keep their result.
- The small sparkles on Force objects (0x1a79b0) use the same function: they now appear on the pieces of such a pile, but
  not on parts that are no target. No counterpart of this pass was found in LSW1.
- **Test:** `check_glow_159.py` (8/8): Grievous_A's glow is on each of eight bricks aimed at (0.00 off, y 0.05-0.08); a
  Negotiations_C pile with the byte still glows in its middle; in Kamino_C the arcade's handle is the target, never its
  other part, and the Force builds both. With `control` (the rubble's flags put back) its glow is at y -1.33. `force_glow.py`
  now also checks the whole-group flag; `ALL=1` takes every group: 223 of 227 right. The other four are not from this change:
  three L1Maul_F groups are not loaded there, and L1Vader_A's `prop_3` has no object in the scene.
- **Test:** `check_piles_159.py` (27/27) builds with the Force, as player 1, the 22 piles whose targets change (byte 0x800, five areas): Kamino_C
  g4-8, g10, g11; Kamino_E g1-6; Jedi_B g2-6 (it starts as R2-D2, so the test tags over to Mace Windu first); Dooku_B g0, g2; Temple_B g14, g15.
- **Cost:** a pile without the flag is measured piece by piece (one part each, not the whole group): Rescue_A 38.4 -> 39.8 %
  of a frame, Temple_A 25.5 -> 26.4 %, both at 60 fps in PPSSPP.

## Shot targets turn lit instead of vanishing (issue #101; 2026-12-18)

- **Seen:** in Escape from Naboo (Rescue_B, Rescue_C) a shot target vanished, leaving an empty wall socket. LSW1 turns
  it from dim to lit. Factory Fight's targets (Factory_D) did turn lit.
- **How the engine does it:** LSW1's targets are Force lights (.for type 11 -> LSW2 0x8).
  - The Force setup (BOOT 0x1a1988 with 0x1a1768) gives each light a partner special: the light's name up to and
    including its first `_`, then `b` (gp-0x5be4). So target_a1 -> target_b: the same 132-triangle mesh with bright
    vertex colours, parked in the scene (Rescue_B: at x -38.35, beside the unlit template target_a).
  - When the light is done, 0x1a3538 hides it and sets record flag 0x100. Each frame 0x1a758c then draws the partner at
    the light's own matrix (0x15d0c -> 0x14b58). TT's own data uses this too (104 lights, e.g. `light_a1` -> `light_b`).
- **Cause:** depth steps the partner lacked. In Rescue_B/C the targets hang in a wall socket, and the converter drew the target nearer so
  that it wins over the socket. The partner's own instance lies on nothing, so it got no steps: drawn at the target's place, its face
  lost to the socket and only its rim showed. Factory_D's targets turned lit because two of its three lie on nothing.
  - Found by breakpoints in 0x1a758c / 0x14b58: the partner passes the frustum test and its mesh is queued (0x33600)
    in both areas with the right matrix.
- **Fix:** `gen_disp.light_partners` finds each light's partner by the engine's rule, from the area's .for, and the depth lifts (see "Depth
  lifts") are worked out and tested with the partner in the light's place as well. The scene cache depends on the .for.
- **Other levels:** the rule runs for every LSW1 scene with Force lights: 29 partners in 22 scenes.
- **Test:** `build/test/check_lifts_212.py` (what shows through what, also with the partners in place) and
  `build/test/check_lit_targets.py`, at the issue's spot in Rescue_B: what is drawn at the target's place before and after the hit (GE frame dumps). `check_target.py` (#40): real shots still finish target_a1
  and open the gate (PASS).

## Invasion of Naboo crossings (issue #32; 2026-12-14)
- Seen: in Gungan_A an orange saddled creature with no rider crosses the path among the STAPs; "some vehicles without
  their rider droid".
- Checked against LSW1's code; the port already does the same, so nothing changed:
  - The creature is LSW1's own Kaadu. The area's spawner (SLUS 0x2420c8; the port's `l1s_205_frame`) sends, every
    0.5 s from a random origin_N, the next of Kaadu, gungan, Falumpaset, gungan (0x3607d0: 46, 11, 52, 11, 255) with
    the script "Wildlife" while fewer than 4 neutral AI characters live (0x36b944), else a STAP (type 31, "STAP") or a
    battledroid (2, "Battledroid") at random. Nothing rides the Kaadu (`kaadu.ghg` holds only the Kaadu).
  - The STAP's droid (body, arms, legs and the skinned head) is in layer 0 of `stap.ghg` with the vehicle (layers 1
    and 2 are lower-detail copies of the droid, 3 is empty, 4 the thrusters, which no mask draws). Every mask of
    `stap.txt` (high 5, medium 9, low 9, dead 3) includes layer 0, so no STAP loses its droid at any distance. Both
    engines read `layers_*` as a list of layers and pick high / medium / low from the camera distance (LSW1 0x25d064
    -> 0x25b748, PSP 0x135730 -> 0x13594c) at 2.75 / 5.5 (every entry of LSW1's table 0x35c2e8; the PSP's default
    type 0x2452f8), with no keyword to change them.
  - LSW1's 0x3607cc (cleared at 0x242090, set at 0x24230c when `branch1` reaches frame 241) is only the once-flag of
    `GunA_TreeFall`, the port's `ga_fall`. The bit test at 0x2421d0 looks like a closed-origin mask but shifts a
    constant 0 (the load at 0x2421ac is the delay slot of the branch to 0x2422cc, and 0x2421c8 clears v0), so LSW1
    never skips an origin, and the port does not either.

## Hidden obstacles make no sound (issue #59; 2026-12-14)

- Negotiations_A's hanging lifts (`lift_01` / `lift_02`: `type=gadget`, `chain=3,2` / `4,2`, `auto_start`,
  `sfx_animating="NegC_HangPlat"`, a `loop` sample) played their motor loop, over and over, from area start.
- LSW1 starts an `auto_start` gadget only when its chain step comes up (0x291ff4). The PSP shows one step per chain
  (0x188c9c: 0x187948 sets +0x8b bit 0 on the other steps) but runs every `auto_start` gadget whenever it is idle
  (+0x77 = 1, 0x18c158 -> 0x188408), hidden steps too. In LSW2 that is silent, since its obstacles have no sounds; the
  port's obstacle sounds (`lsw1_obsfx.c`) refreshed the hidden lifts' loop every frame.
- `lsw1_obsfx_frame` now skips an obstacle with +0x8b bit 0 set. A chain step that finishes is hidden in the same
  frame (0x18ddd0 -> 0x187948 at 0x18e278, before the hook), so its close sound is played on that frame, as before.
- `obs_hidden.py` (lane obshid): no hidden obstacle sounds for 10 s after Negotiations_A starts (without the fix, the
  two lifts do).

## Chapter crawl after the pause menu's Diner entry (issue #58; 2026-12-14)

Starting a chapter from a Diner door showed no crawl and no crawl music when the Diner had been entered through the
pause menu (free roam, `lsw1_pausediner.c` -> `fr_diner_enter`); the screen went black and the level loaded.
- Free roam cuts the crawl for its own loads (`fr_crawl_hook`, hook at the level start 0x12e338: crawl length
  0x25c484 := 0). Free roam ends at the area start 0x12d9c0 (`fr_area_hook`), which the area change reaches after the
  level start (0xf6024, then 0xf60c4 -> 0x12f958 -> 0x12fb40). So the chapter's level start still saw free roam on, and
  its crawl was 0 s long: the fade began as soon as the level had loaded (about 2 s).
- The cut now applies only to free roam's own level (Mos Eisley, level 2; the Diner joins it in free roam). Any other
  level gets the 45 s crawl back (the existing restore branch).
- `check_crawl.py` (lanes crawl and crawlp): the crawl must run at least 40 s with no button pressed; case `pause`
  enters the Diner from the pause menu after loading a 100% save. Before the fix the pause case's crawl ended at
  about 3 s.

## Player 2's bot after a Diner brawl (issue #43, reopened; 2026-12-14)

*Superseded by issue #63 below: the Diner no longer has the Cantina's brawl, and bot_peace is gone.*

After a brawl with the Diner's guests, player 2's bot (the AI-driven player slot) kept attacking at random.
- A neutral guest joins a brawl through NeutralEnterBrawl, which puts it on side "goodiebaddie" (SetSide 0x1cb428:
  char +0x208 bit 0x10000, hostile to the players' side). Only Restart puts its own side back (SetSide "default"), and
  the Cantina's Brawl returns straight to its walk state, so the guest stayed hostile. In the Diner's copy of the
  states (`hub_ambient.py`) Brawl now ends in Restart, then NormalUpdate.
- The bot also took guests as its opponent (+0x378, with +0x368; written by SetOpponent 0x1f4954, cleared by SetSide
  and the engine's resets) and kept swinging at them; its blows (contact damage 0x1d9adc -> 0x137694) sent the guest
  to TakenHitFromPlayer, a new brawl around it. `lsw1_crowd.c` (bot_peace, Diner only, every frame): an AI-driven
  player slot never keeps a guest as its opponent, and no guest keeps that bot as its opponent.
- During a brawl the guests' blows can still land on the bot (Diner damage rules, as before).
- `diner_brawl.py`: 25 s after the blows no character is still "goodiebaddie" and the bot deals no blow for 8 s; the
  bot's last check is its script state only. Its older checks "guests lose health" / "a guest is destroyed" fail on
  the build before this change too: the brawl's own blows destroy guests within the window of player 1's blow (health
  seen 4 -> 3 -> 2, then gone) and the crowd refills the slot at once, so the test loses track of the guest. Not changed
  here.

## Chapter-door signs without their number (issue #57; 2026-12-14)

The signs over the Diner's chapter doors showed their status light but not the chapter number, depending on where the
camera was.
- **Sign (LSW1 map_e):** a face (obj 205, material 27: back plate at the wall, a raised panel 1.5 cm in front of it),
  the status light (lock_E_C_on / _off specials, materials 94 / 95, 288-triangle shapes around the middle) and the
  chapter number, a static of its own per door (objs 219-225, 257-261, 290-295; material 93, texture 53), 1.5 cm in
  front of the panel. The light does not overlap the number; only the face lies behind it.
- **Cause (converter):** parts lying on other instances' surfaces were drawn some depth steps nearer, the whole part: the face 24
  steps, for its back plate's sake, the number (15 mm in front of the panel) none. On the 16-bit depth buffer 1.5 cm is fewer than 24
  steps from a few metres, so the face hid the number there and showed it up close.
- **Fix:** the depth lifts (see "Depth lifts"); before those, a guard that gave the number the face's steps.

## Episode doors without their light U (issue #56; 2026-12-14)

From some camera positions the Diner's episode doors lost the light upside-down U in their middle and showed only the
dark opening and a thin outline.
- **Door (LSW1 map_e, objs 359, 29, 23, 487):** frame (material 15), dark opening (material 16, 3 mm in front of the
  frame), blue-grey arch (material 18, 1.5 cm in front of the opening) and the light U (material 20, texture 7): a
  solid block through the arch whose face is 1.3 cm in front of it.
- **Cause (converter):** layers of one object up to 3 cm apart were ordered by drawing the front ones 16 depth steps nearer, the whole
  part. The opening and the arch are such fronts; the U is not (it pierces the arch) and had no steps. From a few metres 1.3 cm is
  fewer than 16 steps, so the arch hid the U's face there. Same mechanism as #57, inside one object.
- **Fix:** as for #57.

## Negotiations without music (issue #61; 2026-12-14)

Negotiations (area 199) played no music; sound effects were fine.
- **Found in the running game:** the music manager (0x242d00) played the right track (Ep1_1_Quiet, state 4, master
  volume 0.6), but the stream player's channel (base *(0x25d3d4), 0x28154 per channel) had file handle 0x80010002
  (file not found) at +0x28110 for `disc0:/PSP_GAME/USRDIR/audio/_music/Ep1_1_Quiet.at3`, so nothing was decoded.
- **Cause:** LSW2's disc ships some LSW1 tracks without listing them in its music.txt (ep1_1_quiet / action /
  ambience, credits2m) and spells those files in lower case. `install_music` registered them under LSW1's spelling
  (`Ep1_1_Quiet`); the player opens `audio/_music/<name as listed>.at3`, and PPSSPP finds ISO files case-sensitively.
  A game folder on a case-insensitive disk hides it. All other registered tracks and all 116 cutscene streams match
  their files exactly.
- **Fix:** `disc_spelling` (install_lsw1_levels.py): such disc tracks are listed and paired in music.txt, and set as a
  level's `music=` (lsw1_install.py), in the disc's spelling (lower case). Name lookups go through GAMEPM_find
  (0x15a52c), whose substring compare 0x5230 folds both characters through 0x5004, so they ignore case (lsw1_credits.c
  still finds "Credits2m"). Five other unlisted disc tracks are mixed case on the disc (Act_DS2B_G, Qui_Sarlacc_A, ...),
  but no LSW1 track uses them; check_music.py would catch a mismatch.
- **Tests:** `check_music.py` now also requires every track music.txt lists to be a file of exactly that name (case
  included); it failed on the four tracks before the fix. `music_open.py` (lane musopen; runs on the ISO next to the
  test game folder) loads Negotiations_A and checks that the area was reached and every stream channel in use has an
  ep1_1_ file open: ep1_1_quiet and ep1_1_action open (handles 5 and 6).
- **Sweep of every other name opened from the disc** (only audio/_music, audio/_cutscenes and movies/ntsc are loose
  files; the rest is in pspdat.dat, whose lookup ignores case: LSW2's own mixed-case references load):
  - music.txt `quiactpair`/`quiambpair` partners: exact in _music after the fix. `cutscene` registrations: all 116
    exact in _cutscenes. check_music.py now checks all of these, each in its own folder.
  - Cut `sfx="X"`: found among the `cutscene` registrations ignoring case and opened by the registered name (LSW2's
    own sarlaccpit_intro.txt says `sfx="sarlaccpit_intro"` for `cutscene "SarlaccPit_Intro"`). All 96 LSW1 cuts'
    tracks are registered; check_music.py checks it. LSW2's episode6ending names "Episdoe6Ending", which LSW2 never
    shipped (unchanged).
  - Movies: the ELF names them in lower case (bionicle, demointro, starwars, thrillville, storysofar<n>_english),
    as the files are; the set of files is LSW2's own. credits2m.at3 is named in lower case in the ELF too.

## TC-14 flicker: a PPSSPP hardware-renderer artifact (issue #62; 2026-12-14)
- **Report:** in Negotiations TC-14's black stomach print flickered and triangles of its head seemed to come and go.
- **Which model:** the LSW1 levels use LSW2's own characters (`character="TC14"` = TT's chars/protocoldroids/tc14.phg,
  txt_file="c3po"); the converted LSW1 model is the roster copy l1tc14 (id 306).
- **Cause:** TC-14 is drawn twice. Each base material links (PSP 0x26c) to material 6, an additive env map (texture from
  the normals, depth GEQUAL, no depth write) drawn later with the same bone/world/view/projection matrices (checked in
  GE frame dumps; no depth fight inside the model: 30 of 5490 pixels within 2 depth steps, all on seams). PPSSPP's
  hardware renderers do not give the two passes the same depth, so the chrome drops out in patches each frame.
- **Not a port fault:** TT's own C-3PO flickers the same way in LSW2's own levels, and with PPSSPP's software renderer
  (SoftwareRenderer = True) neither flickers. Both hardware renderers show it: Vulkan and OpenGL (checked 2026-12-15).
  Only seen with PPSSPP 1.20.4 on the Mac (2026-12-16): PPSSPP's hardware renderers on Windows draw both passes without it,
  and so does PPSSPP 2.0 (windowed, Vulkan, 1x) on the Mac; Linux is not tested yet. Play-test the Mac with PPSSPP 2.0. 35 character models use such a second pass (30 LSW2 ones: c3po,
  darthvader, chewbacca, dexter, the X-wing ...; 5 converted LSW1 ones).
- **Decision:** kept as TT shipped it (the PSP draws both passes identically). Turning the pass off (aa77c96, setting
  the links to -1) stopped the flicker but would also remove the shine on a real PSP; reverted. Play-testing on
  PPSSPP: use the software renderer to see these characters as on the PSP.

## Hub hits: the Cantina as LSW2, the Diner as LSW1 (issue #63; 2026-12-15)
- **Report:** in the Cantina and the Diner the guests' behaviour was wrong: player 1 could not break them and took no damage.
- **Cantina cause:** `post_areaid.py` makes about 30 tests of an area number in LSW2's code read a "behaves as" copy that
  `lsw1_areaid.c` writes when the area record is set up, so LSW1's Darth Maul / Dooku / Vader (areas 303-319) act as LSW2's
  177-193. The copy was kept in +0x1158 / +0x115c, which the engine clears on every area load after that set-up: every one of
  those tests read 0. One is the damage function's side rules (0x1379bc), which LSW2 skips in its hub (area 0xb0): in the
  Cantina a player's blow on a patron dealt 0 damage after the side rules.
- **Cantina fix:** the copy is now in +0x12ec / +0x12f0. No instruction addresses those words or any word near them directly, and a mark
  written there at the set-up survived loading and playing negotiations_a, l1darthmaul_intro and ep3_ending_vader (the mark
  in +0x1158 / +0x115c was gone in each). This also brings back the other tests (droid racks, the last fights' cameras,
  Mustafar) for LSW1's Darth Maul, Dooku and Vader.
- **Diner, as LSW1:** LSW1's damage function (0x25bcc0) has no side rules. A hit between two AI characters counts only in
  the Diner (area 123). The victim is sent to "TakenHit", a state the Diner's scripts do not have. Dexter has
  `hit_points=0`; WA-7 is `untargetable` with `hit_points=0`. So guests in the main room are hurt and broken by blows and do nothing
  back: there is no fight back and no brawl. (The Outside states of LSW1's party.scp do fight an opponent; they run as LSW1 has them.) #43 had copied the Cantina's brawl states (with MapCombat) into the Diner's
  party.scp, sent a player's blow to "TakenHitFromPlayer" there, and kept player 2's bot away from guests (bot_peace). All
  three are removed (`hub_ambient.py`, `lsw1_crowd.c`, `hooks_crowd.txt`). A hit on a guest still reads the hub's side rules
  (stand-in area block with 0xb0), because LSW2's side rules would cancel it and LSW1 has none.
- **Partner:** LSW1's party.scp leaves each guest on its own side (`;SetSide "goodie"` is commented out), and its party
  member defends against threats (GenericDefend). *Corrected by issue #69 below:* in LSW1's Diner nobody becomes hostile to
  a player, so the partner is never threatened and leaves the villains among the guests alone.
- **Hits after a guest breaks:** in both hubs a guest is gone from its slot right after any landed blow, whatever its health
  byte reads (LSW2's own Cantina does the same). The test hook in `lsw1_flow.c` now gives a blow only to a character still
  in use with its type record: a test could aim at a guest freed a frame before, and the damage call then read address 0x20.
- **Tests:**
  - `cantina_brawl.py` (lane cbrawl) checks:
    - the area words in the Cantina (176 / 28) and in l1darthmaul_intro (177 / 29);
    - player 1's blows hurt patrons and break one, and patrons take TakenHitFromPlayer;
    - the brawl hurts player 1.
    Before the fix, player 1's blows on patrons dealt 0.
  - `diner_brawl.py` checks that guests take damage and one is broken, that nobody takes TakenHitFromPlayer or a brawl state,
    that Dexter and WA-7 take no damage, and that nobody is on the brawl side.

## Footsteps too loud in the Diner and LSW1's levels (issue #64; 2026-12-15)
- **Cause:** in LSW1's areas `lsw1_variants.c` picks each footstep among all of LSW1's recordings: FS_JWalkS or
  FS_JWalkS2, FS_DWalkM or FS_DWalkM2, and so on. The first is LSW2's own entry. LSW2, on both PS2 and PSP, plays its walk steps at
  volume 5000-6000 with Near 1 Far 5-6. The second was installed with LSW1's line, which has no volume (full) and either no
  near/far or near 2 far 4 (FS_PWalkM2 at 8000). So every other step was much louder and carried further.
- **Fix:** `install_lsw1_levels.install_sfx` gives every new sample that is another recording of a sound LSW2 lists (an
  LSW1 Group whose leader LSW2 has) LSW2's settings for that sound. Its own fname and pitch are kept; volume, volume_rnd,
  pitch_rnd, near, far and PRI come from LSW2's line. This covers 51 recordings, mostly footsteps. The others differed only
  slightly: PRI, near/far of hurt sounds, pitch_rnd of the saber swings and the training droid, BlastHit6 9000 vs 8000.
- **Check:** `work/lsw1_levels/tools/check_sfx.py GAME_FOLDER` (no emulator) compares the built audio.cfg with LSW2's. FAIL before the fix
  (FS_JWalkS2 had no volume against 5000, and so on), PASS after.

## LSW1's sound settings in LSW1's areas (issue #121; 2026-12-17)
- **Report:** the minikit twinkle, and maybe other effects, played at the wrong volume in every LSW1 level.
- **Cause:** a sample both games name keeps LSW2's audio.cfg line, and since #64 LSW1's other recordings of such a sound
  take LSW2's settings too. So 84 of LSW1's 550 sounds played in LSW1's areas with LSW2's volume, near/far, priority or
  randomness. The minikit's MK-Loop: 12000, Near 1, Far 4 instead of LSW1's 16000, Near 2, Far 5 (TT's own LSW2 comment
  reads "was 16000 2 5"). Blasters were louder (16383 against 7000-10000), DoorOpen/DoorClose and FFIELD quieter
  (8000 / 4000 against 16383), and every footstep a third of LSW1's (5000-6000 against 16383). Both parsers (LSW1 PS2
  0x1d9620, LSW2 PSP 0x9cad8) give a missing value the same default (volume 0x3fff, the rest 0), so the numbers mean
  the same on both machines.
- Five LSW1 footstep recordings (FS_JWalkS2, FS_JWalkM2, FS_DWalkS2, FS_DWalkM2, FS_WaterWade2) sit at paths LSW2's
  archive also has, so the port kept LSW2's files. Those are other takes, 0.5x to 2.8x as loud, and LSW2's sound list
  never plays them.
- **Fix:** `tools/gen_sfxset.py` (run by build_lsw1.sh) writes those 84 sounds with LSW1's settings
  (OUT/gen/l1_sfxset.h, from the player's own audio.cfg files). `src/lsw1_sfxset.c`, called by lsw1_flow.c at every
  area start (0x12d9c0, before the area starts a sound; a loop keeps the settings it starts with) and every frame, with
  lsw1 = an LSW1 area or the Diner, writes them into the sample table (0x31b2c0: pri +0x0c, volume +0x12, fcat +0x16, pan +0x18, pitch_rnd +0x1c, volume_rnd +0x20, near
  +0x24, far +0x28; every sound start 0x9c398 reads it there). It puts LSW2's back for LSW2's areas. The area's sound
  choice (the l1_sfx_preload.c hook lsw1_variants uses) would not do: entering a chapter straight from the Cantina it
  does not run, and on other changes it can still see the area left (measured). Pitch and file
  are left as built. `lsw1_install.py` ships LSW1's own take at a shared path when LSW2's audio.cfg does not play that file.
- **About #64:** its fault, every other step louder, came from two settings for one step. In LSW1's areas all recordings
  of a step now have LSW1's one setting (full volume, Near 2 Far 4 or none), so the steps are even again, at LSW1's level.
  LSW2's areas keep LSW2's.
- **Check:** `work/lsw1_levels/build/test/check_sfxset.py` reads the sample table in the Diner (entered from the
  Cantina's pause menu), Negotiations_A and Factory_Intro2 (LSW1's values, MK-Loop 16000/2/5) and in an LSW2 area (LSW2's values back), and checks the five takes in the
  archive. FIX=0 shows the bug.

## The chapter crawl's title lines (issue #65; 2026-12-15)
- **Report:** an LSW1 chapter's crawl had no large chapter title and subtitle at its top.
- **What draws them:** LSW2's crawl drawer 0x158e10 draws four lines above the scrolling text:
  - the episode's name and title, from the episode record's +0 / +2 text ids;
  - "Chapter N", from the level record's chapter +0x3d plus 1, formatted "%s %i" with text 60;
  - the level's name (+0x18).
  LSW1's drawer (0x26c4e8) draws the same lines from its own records (+0x3b episode, +0x3c chapter; episode table
  0x367148, "Chapter" text 300). Both games fill episode and chapter at boot from their episode lists.
- **Cause:** LSW1's levels are in no LSW2 episode list. Their +0x3c / +0x3d stay -1 on purpose, because the progress
  code reads them too, so the drawer skipped all four lines.
- **Fix:** for an LSW1 chapter, the drawer alone gets LSW1's episode and chapter (`lsw1_levels[]`: ep 1-3, chapter = its
  place in LSW1's list) and a record of LSW1's episode texts. This is done by `lsw1_crawl_title_ep` (hook 0x158ee4) and
  `lsw1_crawl_title_rec` (hook 0x158f94) in `lsw1_flow.c`. The texts 500/501, 530/531 and 560/561 are moved to free ids
  in every language through the hint map (`lsw1_install.py`, `l1_hint_text`); they take ids after every hint, so the
  hints keep their ids. LSW1's bonus level draws LSW1's 571/572 ("Episode IV", "A NEW HOPE") and no chapter or name
  line (LSW1 0x26c508..0x26c530); the port gives it the episode lines with chapter -1, which skips the other two (0x158fd8).
  LSW2's levels are untouched.
- **Test:** `crawl_titles.py` (lane ctitle) reads the four strings the drawer has (0x159048) for Secret Plans, Negotiations,
  Darth Maul (e1_06, folder chapter_07), Jedi Battle, Darth Vader and the bonus level. Before the fix, LSW1's chapters had none.

## LSW1 characters' own animations (issue #68; 2026-12-15)
- **Report:** in Invasion of Naboo (Gungan_A) the saddled creature crossing the path (LSW1's Kaadu) slid along without
  animating. Every LSW1-only character installed natively (LSW1's own skeleton and `.ani` files; 57 packs: the Kaadu,
  the Falumpaset, the pods, starfighters, AAT, MTT, Boss Nass, ...) was in the same state. Three faults stacked up.
- **1. Pack checksum.** Word +0xc of a `.fpk` is a checksum: 0x12345678 plus the sum of every byte of the file with
  that word as 0. The loader (BOOT 0x80d8; 0x82b4 for magic 0x1234567a, sum 0x805c) refuses a pack whose checksum is
  wrong. `fpk.write()` stored 0, or the old file's value after a rebuild. It now always computes the checksum; all 179
  of TT's packs rebuild byte for byte, and all 291 packs of the built game pass.
- **2. `action=` lines.** LSW1 loads every animation its class table names (SLUS 0x1fde40), so LSW1's `.txt` files
  only have `anim_start` blocks for animations with extra settings, and no `action=`. LSW2's engine loads only the
  animations a `.txt` declares: the parser (0x1958ac) gives a block the slot of its `action="..."` (one of the 142
  names at 0x253f34) and drops a block without one (0x195b7c, 0x195c48). TT met this when it ported 74 LSW1
  characters: each animation got a block with its file name and an LSW2 action, sometimes renamed (rungunout -> run2,
  gunout -> weaponout, zipup -> up, ...). `tools/anim_actions.py` reads those pairs from TT's own files at build time
  and gives each natively installed character the same blocks (an action line added to LSW1's block, or a new block).
  Names TT never mapped keep their own name when it is an engine action; the rest (pods' moveforward / turnleft /
  turnright, anticipatejump, dance) are listed in `build/lsw1native/no_action.json` and stay unloaded.
- **3. Version-2 files in a character pack.** The engine still plays LSW1's `.ani` format: 0x1a118 relocates a
  version-2 file (0x1a148 -> 0x19f98, header at file+0xc) and the legacy sampler plays its header (0x1cb38 ->
  0x1cbb0). But the character loader (0xe4b48) relocates only when the file's byte +0x12 is 0 (the ANI4 "relocated"
  flag, set to 1 at 0xe4e68), which in a version-2 file is the channel count. It also registers the file, where the
  engine's own version-2 callers (0x1a2cc, 0x1a3a0) register the header that 0x1a118 returns. `src/lsw1_anim.c`
  (hook 0xe4e04) relocates a version-2 file with the engine's own 0x1a118 and hands the loader the header. If the
  header's byte +0x12 (part of a relocated pointer) happens to be 0, the wraps at 0xe4e5c and 0xe4e74 skip the second
  relocation and put the byte back. LSW1's curves play unchanged through the engine's own sampler; TT only shipped
  ANI4 files, so this path never came up for it.
- **Test:** `anim_native.py` (lane animnat): every pack passes the checksum, the Kaadu's and the Falumpaset's `.txt`
  have an action per animation, and in Gungan_A the character sampler gets the Kaadu's (28 bones) and the Falumpaset's
  (24 bones) own animations. Before the fix it got only ANI4 animations (players, gungans, battle droids).

## Player 2's bot fires at the Diner's guests (issue #69; 2026-12-15)
- **Report:** in the Diner, player 2's bot opened fire as soon as it arrived (seen coming from the Cantina).
- **Cause:** "baddie" guests (Battle Droids: side word 0x443) keep their own side, as in LSW1. Every frame the engine's
  opponent scan (BOOT 0x1af598..0x1b00c8) gives each character its best hostile candidate (AI +0xc8). At 0x1b03d4 that
  candidate becomes the opponent (AI +0xc0, char +0x378), and the "it targets me" bit becomes the threat bit 0x800. So the
  bot took a Battle Droid, the droid took the bot or player 1, and the Diner party script's GenericDefend (`GotOpponent ==
  1 and OpponentIsAThreat == 1`) fired. Seen in a running game: player 1, the bot and the guests all had Battle Droid 331
  as their opponent.
- **LSW1:** its scan (SLUS 0x2b88b8) has a rule for its hub: in area 123 nobody becomes hostile to a player (+0x27c != -1;
  0x2b8a40 for one side of the pair, 0x2b8ce4 for the other). A player (or the partner) may still take a guest as its
  opponent, but no guest ever targets it back, so the partner's threat bit is never set and GenericDefend never starts.
  Guests still fight each other (the Outside states). #63 had read only the scripts and wrongly said the partner fights
  the villains there.
- **PSP:** the same rule is in LSW2's hostility test 0x1ac9c4 (called from the scan at 0x1af728 / 0x1af9d8), for its own
  hub: in area 0xb0 (area +0x11c, read at 0x1aca68) a target with +0x290 != -1 is never hostile (0x1aca8c).
- **Fix:** `lsw1_crowd.c` (hook 0x1aca64, the Diner only): that read sees 0xb0. t0 points at a stand-in area block with
  +0x11c = 0xb0 and the real area's +0x264 (the side table, the only other read of t0, 0x1aca9c), as the tag search does.
- **Test:** `diner_opponents.py` (lane dopp): every character unlocked, the Diner, a few guests made "baddies"; for 12 s
  no guest has a player as its opponent, no player has the threat bit, and the bot fires no bolt (0x1db210). Without a
  fix the bot fired 5 bolts, and players and guests took each other as opponents.

## Destroyed Diner guests vanish instead of breaking apart (issue #70; 2026-12-15)
- **Report:** in the Diner a destroyed guest just disappears, with no sound, and only a heart pops out.
- **How a character breaks apart (BOOT):** the lethal blow (0x13853c) calls 0x136834(victim, -1, skip bone, 1). For each
  visible part (0xe1de0) it walks the part table entry's per-bone array (+4; one geometry object per bone, model +0x7c
  bones) and spawns one flying piece per geometry object (0xb5610 at 0x137120, a pool of 64 at gp-0x4b14). TT's own PSP
  characters keep their rigid pieces there: the LSW2 battledroid has every piece per bone (63 VTYPE 0x122 meshes),
  hansolo has head, hands and hair per bone beside the skinned body.
- **Cause:** the Diner's guests are LSW1's playable characters (grid ids 304-358) with LSW1's own models: the 55 "L1"
  copies `lsw1_chars_install.py` converts with `ghg2phg`. It merged every rigid (per-bone) LSW1 mesh into its part's
  skinned geometry, so none of the 55 had a per-bone geometry object (nor did the LSW1-only characters of
  `install_lsw1_native`): the break-apart found nothing to throw and, the guest being a spawned character (no +0x208
  bit 0x4000, removed by 0x139530 in the same frame), it was simply gone. The death sound is requested as for any
  character (0x15a03c: FallApart01, found, index 81); the pieces and their clatter were missing. Now all 55 have
  per-bone pieces.
- **LSW1:** its models are rigid per bone (141 of 144 have rigid geometry) and its break-apart (SLUS 0x25b7f8, called
  before the death 0x25abb8) throws those pieces.
- **Fix:** `ghg2phg.convert` keeps rigid meshes per bone (part table entry +4 / +0xc, slot = the TARGET skeleton bone
  after `bone_map` / `trunc_map`; source bones mapping to one target bone share its geometry object) and encodes them as
  TT does: `encode_rigid_bone`, VTYPE 0x122 (s16 uv, s8 normal, s16 position) in the bone's own space (inverse of the
  skeleton's bind matrix), positions normalized to the mesh box by +-32442 (TT: max |s16| 32442-32443), header +4 ->
  {half, centre} 16-aligned at +0x30, +0xc radius. Orientation (`orient_strips`), the decal lift and the same-material
  merge still work on the bind-space strips first. Checked: all 4623 rigid meshes (693380 vertices) of the 144 LSW1
  models map back to their bind-space positions within 0.22 PSP units (1/2048 world unit).
- **Test:** `diner_breakapart.py` (lane dbreak): every character unlocked, the Diner; guests that do not deflect are hit
  (lsw1_test_hit) until the break-apart runs for them (0x136834, a0 = guest); at least 3 destroyed, each spawning
  pieces (0x137120, s2 = guest). Guests can also leave without dying: a room change
  (`room_change`, LSW1 0x24e820) removes and refills them all, so a vanished guest only counts with the break-apart.

## Diner slowdown facing Dexter's counter (issue #71; 2026-12-15)
- **Report:** near the spawn, the game slows down when the camera turns right, towards Dexter's counter.
- **Measured** (debugger GE stats; visible-entry bitfield of the visibility pass BOOT 0x13bc8, scene +0x30/+0x34, 2 bits
  per entry, read after it at 0x14280): at the spawn 8 300 GE draws / 73 000 vertices a frame, 162 visible entries; at
  (-8.35, 0.8) facing the counter 21 500 draws / 169 000 vertices, 373 entries, up to 25-29 ms frames. CPU work (logic
  ~3.4 ms, draw submission ~6 ms) hardly changes: the GE load does.
- **Cause:** LSW1's Diner scene (map_e, 1502 instances) holds all its rooms far apart (map_e.ai2 boxes, the rooms of
  `room_change`): MAINROOM at the origin, EPISODE_1 (59.6, 52.2), EPISODE_2 (-41.0, 83.8), EPISODE_3 (-94.7, 24.9) and
  OUTSIDE (196.9, 2.1), entered through the doors. Nothing lies 20-80 units from the main room. With LSW1's farclip of
  218 every other room in front of the camera passes the visibility test and is drawn behind the walls: facing +x
  (towards OUTSIDE), 10 600 of the 12 300 visible strips were other rooms, at the spawn 3 200 of 4 500. LSW1 uses the
  same farclip (and fog 5-30); its PS2 draws them too.
- **Fix:** `diner_install.diner_farclip`: the Diner's gameplay farclip is 60 (cut_scene_only blocks untouched), as
  `psp_nearclip` adapts the near clip. It drops the other rooms and keeps the one the camera is in: no room's geometry
  reaches farther than 18.3 units from its box (OUTSIDE: 47.6, so a camera up to ~12 units outside that box loses
  nothing). Same place, same view: the room's visible entries are identical (40 at the spawn, 53 facing the counter);
  draws 8 300 -> 2 800 (spawn) and 21 500 -> 6 900 (counter), vertices 169 000 -> 55 000.
- **Test:** `diner_drawcost.py` (lane dcost): at the spawn under 5 000 draws; facing the counter under 12 000 draws and
  at most 120 visible entries. The build before the fix fails all three.

## Converted characters' rigid pieces drawn at the wrong size (issue #72; 2026-12-15)
- **Report:** after #70, C-3PO, the waitress droid and other Diner guests show glitched models.
- **Cause:** #70 made LSW1's rigid parts TT-style per-bone VTYPE 0x122 meshes, whose s16 positions are normalized to
  the mesh box (header +4 -> half xyz, centre xyz). The GE gets that box only from the matrix drawn with the mesh: in
  TT's characters the matrix list (0x83 record) in front of every rigid draw is diag(half) with the centre as its
  translation, exactly the header's values (every rigid draw of TT's own characters in the archive). ghg2phg builds
  its DISP with `gen_disp.FLOATPOS`, which writes the instance matrix (identity) there, so every converted rigid piece
  was drawn ~15x too large and off-centre: 3 710 draws in all converted LSW1 models (the Diner guests and the LSW1
  levels' characters and vehicles). #70's checks decoded the pieces with the header box and counted the spawned
  break-apart pieces, so they did not see it.
- **Fix:** ghg2phg gives each rigid piece one box for all its meshes (`rigid_box` over the piece's bone-space points)
  and its instance an `mlist` = diag(half) + centre; gen_disp writes `mlist` into the matrix list when present
  (FLOATPOS only; scenes never set it). The instance matrix itself stays identity (decal and bounds passes).
- **Test:** `char_rigid_box.py` (lane rbox, static, no emulator): every 0x122 draw of every chars/*.phg in pspdat.dat
  has the matrix of its header box. Before: 3 710 of 8 305 draws wrong (all 1 493 of the l1* guests); after: none.
  Round trip of all 144 converted models unchanged (4 623 meshes within 0.22 PSP units).
- `shop_pad.py` (lane pad) fails now and then at the off spot (-8.6, 0.6) (the shop opens next to the strip); the
  build before this change fails it the same way (3 of 4 runs), so it is not caused by this change.

## The Diner's pause screen: the stud total alone, as LSW1's Diner (issue #137; 2026-12-18)
#38 made the Diner's pause match the Cantina (gold bricks only). #137 makes it match LSW1's Diner instead.
- **LSW1 (SLUS_210.83):**
  - LSW1 has no gold bricks.
  - In its hub, level 21, the HUD 0x2602f0 draws the stud total with 0x25f0d0: the count and a spinning stud either
    side, with no meter.
  - LSW1 has no completion figure (notes/F1.md). Its True Jedi count ("%i / %i") is shown only on the level-end
    tally (0x2659f0, steps queued by 0x262150).
  - Not checked on a PS2 or PCSX2: this PC has no PCSX2.
- **The port:** the HUD draw 0x142f40 drew two more counters in the Diner:
  - The True Jedi bar 0x13f444 behind the total (call 0x14386c). It is drawn when the level record lacks +0x2e & 0x40
    and has a stud target. The Diner is loaded under a real level's record, which has a target; the Cantina's has none.
  - The gold brick counter 0x14ee14 (call 0x143bac). It is drawn for hub level number 0x1c while its slide-in
    0x25e148 is over 0.
- **Fix:** `lsw1_hudhub_pre/post`, the #38 wrap of the HUD call 0x144000, now does more in the Diner:
  - sets the record's 0x40 bit for the call;
  - holds 0x25e148 at 0 for the call.
  Both are put back right after, so the Cantina and LSW1 chapters are unchanged. The combined % complete (F1, the
  port's own) is untouched.
- **Test:** `build/test/pause_counters.py` counts the gold brick, minikit and True Jedi bar draws while each pause is
  open:
  - Cantina: gold bricks only.
  - Diner: none of the three.
  - Invasion of Naboo, from its Diner door: minikits, no gold bricks. The HUD leaves the bar off while a chapter is
    paused.
  - With `FIX=0` (`lsw1_dinerpause_on = 0`, the state before #137) the Diner pause draws the gold bricks and the bar.

## Retake Theed Palace: the intro's billboards and the lattice over the archway (issues #112, #115; 2026-12-18)

- **#112, seen:** in the chapter's opening cutscene (Retake_Intro1, area 230) solid grey and blue panels covered the
  background.
- **#112, cause:** the panels are the scene's grass and fern billboards (665 VU 774 sprites, l1sprites.c), drawn with
  material 0, an opaque one, instead of their own alpha-blended materials.
  - LSW1 has two object header layouts (geom.walk_obj0). In the second, `{0,0,0,0,2, nparts,0,0}` then per part
    `{material, flag, ., size}`, the first part's material is header word 8.
  - `geom.ps2_objects` read word 14, and gave material 0 when the header was too short for it. This happens when the
    second layout sits behind LOD node headers (Retake_Intro1's three billboard objects, Gungan_Intro2's one) or has
    another third word (Kamino_D's three glow sprites, which drew with texture 0 instead of 11).
  - Ruled out on the way: the near clip, the renderer (same in the software renderer), material conversion
    (`audit_materials.py`), texture decoding, object bounds. With the static billboard hook off the background was right.
- **#112, fix:** `geom.ps2_objects` takes word 8 for such headers. All seven objects get the material their header names.
- **#112, test:** `tools/audit_obj_materials.py` checks every second-layout part in all 138 LSW1 scenes (533) against
  the material in its raw OBJ0 record (walk_obj0's per-part material, or word 8 of an object's first header after its
  LOD / null node headers, `geom._is_layout2`), matched to `ps2_objects`' parts by DMA packet, and every material index
  against the scene's count. With the old rule it reports the seven objects.
- **#115, seen:** in Retake_D (area 235) thin lines flickered above the archway by pad1, and the floor buttons dropped
  out at some angles and distances.
- **#115, cause:** depth precision, not LOD (none of these objects has LOD data).
  - Standing on pad1 raises the portcullis gate1 into the wall above the arch. Raised, its front face is 4.6 mm behind
    the wall's front face (gate z -40.291, wall -40.2866).
  - The port's gameplay near clip is 0.1 (LSW1: 0.021, raised by the installer for the PSP's 16-bit depth buffer). At
    0.1 one depth step is 4.6 mm at about 5.5 units from the camera, so from the play camera the bars showed through
    the wall as a flickering lattice. The PS2's 24-bit buffer separates them: in LSW1 the wall hides the raised gate.
  - With the live near clip set to 0.4 the wall above the arch was clean.
- **#115, fix:** the depth lifts ("Depth lifts" below) and a bigger near clip where nothing comes that near (`lsw1_install.PSP_NEARCLIP`).
  Negotiations_A has no settings block, so the engine's 0.15 applied; `psp_nearclip` adds one.
- **#115, test:** `build/test/check_lifts_212.py`. `build/test/check_nearclip.py` reads the live near clip in play: by default every
  PSP_NEARCLIP area at its value.

## Small-character vents (teleport_start): falls, stuck locks, exits, vent panel texture (issues #113, #98; 2026-12-18)
- **Report (#113):** in Retake_B young Anakin's vent worked once, then he fell through the floor and died, and the vent
  could not be used again. In Retake_D he came out of one vent stuck.
- **Both games read the block the same way** (LSW1 parser 0x29eab0 / finder 0x275558; PSP parser 0x198224 / finder
  0x15fe50). The first 0x1c bytes of the PSP's 0xbc-byte record are LSW1's whole record:
  - `spline=` +0 (must have 4 points, else no record: LSW1 0x29ec28, PSP 0x198360); `duration=` +4 (default 5.0, not
    read by either state code); `range=` flag 2 with range squared at +8; `1_way` flag 1 (only p0 can be entered).
  - `obj=` NuSpecialFind type 1 into +0x10: the vent is skipped while the object's animation plays (+0x50 bit 0) or
    rests on its first frame (+0x4c == 1.0). Same in both. Retake_B's r2_ramp_main3 resolves: the vent stays shut
    until the ramp is built, as in LSW1.
  - PSP only, unused by LSW1's blocks (inert defaults): `type=crawl` (4), `flip_flap` (8), `flap1/2`,
    `trigger_chain` (+0xd/+0xe).
- **How they use the spline differs:**
  - LSW1 (0x2757a0, state 0x12) holds the character at the end it entered by, moves it straight to the other end in
    2.0 s (0x3690fc) and finds the floor once, there. p1 and p2 are never stood on.
  - The PSP (0x1823ac, state 0x0f) walks p0 -> p1 into the wall, moves p1 -> p2 in 2.0 s (0x182734), walks p2 -> p3,
    and on both walks sets the height to the floor the probe 0x13206c finds.
  - LSW1's collision has no floor behind most vent openings. Retake_B (headless): on the 3rd frame of the walk in, at
    (-4.83, 7.06), the height went from 0.02 to -3.52 and the character died; from the other end, within 2 frames.
- **Lock:** entering sets bit 0 of record byte +0xf (0x182a6c); only the normal end of the walk in clears it
  (0x182588), and the finder skips a record with it set (0x15ff2c). The death left it set: the vent was refused for
  the rest of the area. LSW1 has no per-vent lock.
- **Fix, splines (`gen_disp.vent_splines`, called by `build_scene`):** for every spline a teleport block of the area's
  .txt names (comments stripped), p1 / p2 are moved to `VENT_EPS` = 0.05 from p0 / p3 along the original direction, at
  the end's height. The PSP's walks then stay on the opening's floor and its p1 -> p2 move becomes LSW1's p0 -> p3.
  Only 4-point splines are touched (others: warning); the SST0 size is unchanged. `install_lsw1_levels.gen_psc` now
  also rebuilds a cached scene when the area .txt changes.
  - `VENT_MARGIN`: Retake_D teleport_02 ends 0.25 further out. Its p0 end lands on pad1 / f_tub_by2 (0.17 in front of
    the vent), where a character could not move at all; the PSP does not push a character out of what it lands on.
  - Verified headless by writing the new points into the live spline: Retake_B 3 crawls in a row, both ways, no
    death, landing on the floor at p3, lock cleared; Retake_D all 4 vents.
  - Dooku_B's .txt names teleport_01/02 but its scene has no such splines: neither game makes a record (no vent).
- **Fix, lock (`l1p_teleport_unlock_stale` in `l1p_teleport_find_c`, lsw1_puzzles.c):** before each search, every set
  lock is cleared unless a live character (engine table 0x25c558, 0xf68 each, count 0x25de9c) is in state 0x0f with
  +0xbec pointing at that record.
- **#98 (`tst0._parse_ps2_tex` / `decode_ps2`):** Rescue_C's vent panels (instances 619 / 621, objects 602 / 604)
  are a grey box with a front face using texture 43, an 8x8 direct-colour texture in PSMCT24 (psm 0x01: 3 bytes a
  texel, 192 bytes, one complete IMAGE packet). The parser's bpp table knew only PSMCT32 / PSMT8 / PSMT4, so it read
  the texture as 32-bit: 256 bytes, rows 6-7 taken from the bytes after the transfer, the dark smeared strip along
  the panel's top. The table now has PSMCT24 (and PSMCT16); a single-upload texture takes its psm from the
  descriptor, and `decode_ps2` expands 24-bit texels to (r, g, b, 0x80) and 16-bit ones from 5-5-5 + alpha bit.
  - Changed .gsc textures: the 16 8x8 PSMCT24 ones are now one flat grey (0x9f9f9f) where they had 2 bottom rows of
    junk (Gungan intro 2 23, Rescue_C 43, Rescue intro 3 1, Rescue outro 21, Podrace arrival 4 13, Podrace outro 20,
    Retake_A 41, Retake_G 45, Retake intro 1 40, Retake intro 3 36, Maul_A 40, Darth Maul intro 52, Kamino_E 68,
    Kamino intro 2 57, Jedi intro 44, Vader intro 2).
  - Changed .ghg textures: 9 more 8x8 PSMCT24 ones, the same flat grey without the junk rows (flashspeeder 7,
    gunturret 0, anothermiscpod2 1, naboostarfighter / _blue / _lime 14, sebulbaspod 13, speeder 15 and 17), and
    republiccruiser_undercarriage 0 and 2, 64x64 PSMCT24 that used to fail (grey fallback) and now decode with
    their own colours (a red panel and a grey panel, each with a darker round plate).
  - Separately, a short IMAGE packet (nloop qwords fewer than the transfer) now continues with the IMAGE packets
    that follow it (each after a DMA tag + VIF DIRECT qword) instead of reading the transfer as one block. That fixes
    10 1024-wide textures split into 32000-qword packets, which were shifted 32 bytes per packet (legal screens x7,
    Dogfight_A 47, Cruiser outro 1 54, Episode II ending 2 2).
  - Texture 43 is one flat grey; whether LSW1 shows more than that on the panel was not checked against LSW1.
- **Audits:** `work/lsw1_levels/tools/audit_vent_splines.py [levels dir] [built psc dir]` lists every vent spline
  before and after and checks the walks are at most `VENT_EPS` and level, the ends move only by `VENT_MARGIN`, and the
  SST0 size and every other byte are unchanged (19 splines, PASS).
- **Entry test (Jedi_B "vent can't be entered", checked 2026-12-18):** the two finders test alike, so nothing changes.
  - LSW1 0x275558: squared 3D distance (0x10a6d8) from the character's +0x8c to p0 (0x27566c) and p3 (0x2756f8),
    below the record's +8 (`range=` squared) when flag 2 is set (0x275650 / 0x2756dc), otherwise below
    `(2 x radius)^2` (+0xb8, 0x2755a0-0x2755c4). PSP 0x15fe50: the same from +0x90 (0xb274 -> 0xae9c / 0xafb4), against
    +8 when flag 2 is set (0x160014 / 0x1600c8), otherwise `(2 x +0xbc)^2` (0x15fe98-0x15fec0; compares 0x160030 /
    0x1600e4). Neither has a height window or an
    xz-only test. The character fields sit 4 bytes later on the PSP (position LSW1 +0x68, PSP +0x6c; both snap the
    position and the +0x8c / +0x90 copy together, LSW1 0x2286c4, PSP 0xf8860); on the PSP +0x90 is the feet plus half
    the height (0.21 for young Anakin: LSW1 `anakin_boy` radius=0.1, maxy=0.42, the same as LSW2's). LSW1's +0x8c
    was not watched at run time.
  - Without `range=` the reach is 0.2, so an end must sit within about 0.41 above the floor the character stands on.
    Most ends are 0.33-0.35 above it (0.06-0.08 inside that limit).
  - Jedi_B (no `range=`): p0 is 0.66 above the arena floor, on the wall. It is reached over the vent ramp, Force build
    group 3 of jedi_b.for (`vent_ramp1`-`9` + `vent_terrnull`, whose collision rises with the build). Built on the PSP,
    a young-Anakin-sized character stands on it at 0.31 and enters (distance 0.145); the crawl and the crawl back are
    fine. p3 (inside the gate hut, by `pad1`) is 0.41 above the hut floor: 0.199 for young Anakin, at the limit in
    both games, so it is in practice the exit (the hut opens with `pad1` / `ventgate1`).
  - Kamino_D p3 (inside the pods): `MenuNoEntry` while the `InPods` trigger is occupied (LSW1 0x550c98,
    l1p_245_frame), as in LSW1; the vents are entered from p0.
  - Factory_B names `teleport_01` in two blocks, one with `range=1.0`, so its p3 (0.44 above the floor) is in reach.
  - Measured on the PSP (player settled at each end with young Anakin's type, then the entry button): every other end
    of Negotiations_A, Gungan_C, Rescue_C, Retake_B/D/E, Kamino_D p0, Factory_B, Dooku_C and Cruiser_B enters, at a
    distance of 0.09-0.18. Gungan_C p0 and Dooku_C's lower end were entered from where a crawl landed (a teleport
    there leaves the player hanging); Retake_D `teleport_02` p0 (moved out 0.25, `VENT_MARGIN`) is entered from 0.1
    further out, not while standing on the tub's rim exactly at the end.
  - `audit_vent_splines.py` lists each vent's reach (`range=` or 2 x radius) and fails if the rewrite changed an end's
    height or moved an end by a `VENT_MARGIN` the reach does not cover.

## Yoda in the Diner: the hover effect and his speed (issue #136; 2026-12-18)

- **Reported:** in the Diner, Yoda's jump goes into the hover with nothing under him; he is much faster in the Count Dooku
  fight than in the Diner.
- **What LSW1 shows under him:** his yoda.ghg is his body (four detail levels), head and stick; the hover chair is
  another character's model (the Saucer), drawn with him where its model is loaded (#163 below). While he hovers, LSW1
  0x289320 emits the effect YODA_HOVER_01 (96 a second under his feet; here src/lsw1_fx.c), with the sound
  Yoda_HoverLp.
- **Cause:** the Diner's particle file lacked YODA_HOVER_01 (and JAR_JUMP), so lsw1_fx.c found no effect to emit.
  work/diner/tools/diner_install.py adds them (ptlfile.add_engine) since 2026-12-11 and the Setup build runs it, but the
  dev build (pc_run_all.py) takes a Diner archive that is never rebuilt; one made before that day kept the old file.
- **Fix:** lsw1_install.py writes the Diner's .ptl again in its Diner block, with the same steps as diner_install.py, as it
  already does for the Diner's scene. Only effects are added, so the Diner's .anm stays valid.
- **The jump:** the same as in LSW1. With the sabre away, jump starts the hover (LSW1 0x288f00); in the Diner his sabre is
  away, so every jump hovers.
- **Speed: no change.** LSW1 0x272ad0 (Yoda = LSW1 character 0xf) gives him his run speed only with the sabre out
  (+0x7b0 set, not being drawn or put away); with it away he walks with his stick at his tiptoe speed (0.144). The Count
  Dooku fight has his sabre out (run 1.66), the Diner has it away. LSW1's values are on in the Diner too.
- **Test:** `build/test/check_yoda_136.py`: Kashyyyk_A with Yoda as player 1 (sabre away 0.144, sabre out 1.66), then the Diner by the pause menu (LSW1's values on, both effects loaded and found by
  lsw1_fx.c). PASS, 7 of 7; yoda_hover.py 282 still PASS.

## General Grievous: the rubble for Commander Cody's platform never fell (issue #160; 2026-12-18)

- **Reported:** in Grievous_A the rubble pieces do not come up properly, so the Force-built platform to the upper area with
  Commander Cody cannot be made. The chapter is blocked.
- **LSW1:** after Grievous's second arm bomb (`blast_2_blowup1`), a gadget triggered by it plays the rubble's fall
  (`blast_3_b1`-`b9`, `blast_3_b_col1`). Chain 5 step 1 has the same parts and ends with that fall; step 2 shows the pile
  `blast_3_c`, which the Force builds into the platform. LSW1 plays a gadget once when its triggers are done, whatever its
  animations show (0x294ffc).
- **Cause:** the PSP starts a trigger gadget (mode 5, 0x18c510) only at state 0, and its state is 2 once any part is past
  frame 1 (0x1e8b84). `blast_3_b_col1` stands at its end frame (64) from area start, so the gadget was at state 2 from the
  start and never played: the rubble stayed put, chain 5 never left step 1, and the pile never showed. Seen in a live game:
  `blast_2_blowup1` done (+0x20 0x4109), the gadget at state 2 (`blast_3_b1`-`b9` at frame 1, `blast_3_b_col1` at 64),
  chain 5 still at step 1.
- **Fix (every LSW1 area):** lsw1_obsfx.c marks the mode-5 gadgets outside a chain (+0x88 = -1) that have parts and
  ,trigger objects; a chain step is started by its chain. On the first frame their triggers are done, one still at state 2
  is played (0x188408), once, as LSW1 does. At state 0 the PSP plays it itself, as before. Grievous_A has one other such
  gadget at state 2 from the start: the bonus latch `catch2` (triggers `lever2a` / `lever2b`), whose animation stands at its
  end frame 24; it now plays once both levers are pulled, as `catch1` and `catch3` do.
- **Test (headless, the built code, no help but the arm bomb's Force record set done):** on the first frame the gadget
  plays; `blast_3_b1` runs from frame 1 to 64 in 6 frames, chain 5 moves to step 2, `blast_3_b` is hidden and `blast_3_c`
  shown (it stayed hidden before). Setting the pile's Force record done, or the finish request, does not stand in for the
  real Force build; in a playtest the pile builds into the platform and the upper area with Commander Cody is reached.

## Defense of Kashyyyk: Yoda's hover chair was a player (issue #163; 2026-12-18)

- **Reported:** in Kashyyyk_A, Yoda's hover chair (LSW1's `Saucer`, char 73) is in the tag list and can be played,
  instead of being the chair Yoda uses.
- **LSW1, the chair:** no chair creature. When LSW1 draws Yoda (char 15), its character draw 0x22f710 (Yoda's part
  0x22f974..0x22fbd8) also draws the Saucer's model (its slot in the level's model table, levelchars +0x1c[73]) with
  Yoda's own animation state and matrix, while he plays one of the Saucer's five animations, its whole class list at
  0x3512d8: 0x11 hover, 0x29 hoverforward, 0x4e hoverin, 0x4f hoverout, 0x5d hoveruseforce (in a blend, both must be).
  During hoverout (0x200a08(c+8, 0x4f, 1, 1)) the chair keeps its last matrix (ext +0x150) and stays put while Yoda
  drops off it. The model is drawn by 0x22dfd8 with no character, no bone output, layer mask 1 and the water reflection
  (0x257780(matrix, 2)) when Yoda has one. Yoda hovers when he jumps with his lightsabre away (0x288f00), so the chair
  comes with a jump and goes when he fights (the sabre comes out), for a player and for the AI alike.
- **LSW1, the party:** the level list of e3_04 has Yoda, Saucer, Chewbacca as playable (0x100 flag), so the Saucer's
  model is loaded, but LSW1 spawns each area's own party (area record +0x2c), and all four Kashyyyk areas have Yoda,
  Chewbacca, Wookie. The Saucer is never a creature there. (It is also in the e2_05 and e3_05 lists, after the
  players, for the same chair.)
- **Cause:** players 1-2 are the first two of the level party (level .txt `character=...,player`), which kept LSW1's
  list order: Yoda, Saucer. The per-area drop table (#103) only looks past the first two, so the Saucer stayed a
  player, and nothing drew it under Yoda.
- **Fix, the party:** lsw1_manifest.py puts the party members that an area of the level lists before the ones none
  does. Only e3_04 changes (Yoda, Chewbacca, Saucer); the drop table now leaves the Saucer out of Kashyyyk_A-D (its
  model stays loaded), and Chewbacca is player 2 as in LSW1.
- **Fix, the chair:** `lsw1_yoda_chair` (src/lsw1_moves.c, wrap 0xff074: the character draw's call of its extras
  0xfe264, LSW1 0x22fcac) does what 0x22f974 does with PSP's own functions: 0xfd018 = 0x22dfd8 (same arguments),
  0x13194c = 0x257780 (f12 water height), 0xe2434 = 0x200a08; the model table is 0x25bec8 +0x18 (0x54 per model, +0xc
  the animation of each action) and +0x1c (s16 slot of each character), as 0xfa828 fills a character's +0x60. LSW1's
  hover animations are PSP actions (lsw1_chars_install.py): hoverin hoverup 0x4a, hover idle2 0xf, hoverforward fly
  0x25, hoverout hoverdown 0x4b, hoveruseforce extra_idle 0x7c. The Saucer's registry .txt had only hover (TT's map);
  `saucer_hover` gives it all five with LSW1's saucer.txt settings, so its model has them as Yoda does.
- **The double jump with the sabre away** (reported with #163): LSW1's hover routine 0x2799d0 has a jump out of the
  hover, after hoverout (0x279a70, which also resets the animation, 0x200928(c+8, -1)) and while rising into it (frame
  < 18 of hoverin, 0x279d44); both set state 0, no action (+0x79c = -1) and jump number 2 (+0x7b9). LSW1's state-0
  animation choice 0x286338 then plays jump2 (its number 11) while the air phase (+0x7ba) is 0. The port had the jump
  (`leap`, src/lsw1_moves.c) but not the animation: LSW2's 0x16a468 plays the action itself, -1, so nothing played.
  `lsw1_yoda_anim` now gives PSP's jump2 (action 9, name table 0x253f34) in that case, and `leap` resets the animation
  on the after-hoverout path (0xe2074 = 0x200928).
- **The double jump cut half-way** (reported with #163, with the camera stuttering): out of hoverin the jump blends hoverin into
  jump2 for 0.2 s (`blend_in=0.2`, LSW1's yoda.txt; LSW1's leap from hoverin does not reset the animation). Yoda is the one
  character with both kinds of animation (LSW2's .an3 and the converted LSW1 hover ones), and PSP's blend 0x1d724 picks
  its decoder by the first animation only; `lsw1_anim_mix` (#136) kept it from crashing by blending the first with
  itself, so the hoverin pose stood still for the whole blend and then jumped to jump2 (measured: his body point 0.15
  above his position through the blend, then 0.22 below in one frame). It now runs 0x1d724 once per animation, each
  alone with its own decoder (the first into a buffer without the root-motion callback 0xe5f40, which keeps state in the
  character and so runs once, with the second and the real weight), and blends each bone's model-space matrix by the
  weight (f14), its axes made square again at their blended lengths. This holds for every blend between his hover
  animations and his LSW2 ones (land, idle, fall); measured for jump2.
- **The dust under the chair:** LSW1 0x2897c4 emits YODA_HOVER_01 (96 a second) every frame while the animation playing
  (+0x4a, in a blend +0x46) is hover, hoverin, hoveruseforce or hoverforward. The port did it at the end of PSP's choice of
  animation (0x186264, wrap 0x186534), which returns early in hoverin (state 0x14 takes its action from +0xd42, flag 0x10
  of its state table), so his whole rise onto the chair had none; it now runs once a frame (after 0x185d5c) with LSW1's
  test. And at half rate everywhere: LSW1's 0x200e50 spawns `count` particles (0x1a8f10: count x 60 a second over 1/60 s),
  PSP's 0xe1338 -> 0x6ccd0 spreads count x 30 a second (LSW2's 30 Hz frames) over the frame time (0x25b1f8), so at 60 Hz
  every LSW1 effect of src/lsw1_fx.c and the dogfight's (lsw1_vehicle.c `df_play`) came out at half, and a count of 1
  spawned on every other frame only (a ship's explosion could show nothing). `lsw1_fx_count` gives the count that
  spawns LSW1's number. Measured before: Kashyyyk_A, none alive through hoverin, then about 48 a second in the hover.
- **Test:** `build/test/check_chair_163.py` (Kashyyyk_A): Saucer not a character, Yoda and Chewbacca players 1-2, the
  Saucer model with its five actions, no chair standing, a jump with the sabre away hovers with the chair, the double
  jump plays jump2, a jump with the sabre out has no hover and no chair.

## Darth Vader B: the walkway traps, the restart and Anakin's route (issue #168; 2026-12-18)

- **Reported:** Darth Vader's second area (L1Vader_B, area 317) could not be finished: the walkway fell away, Anakin
  stood still, and the area restarted over and over.
- **The traps (type-26 Force records, PSP mask 0x2000).** They need no button: a Jedi within reach starts them (PSP
  chooser 0x1714e8, from the Jedi update 0x185ce8: reach = static +40, squared; LSW1 0x27e6b0 / 0x27f4f0: reach =
  static +48, the v0xb .for "speed" float, default 100). The record then finishes on its own (0x1a4bdc) and the plates
  drop. forcefile.py gave every record reach 10.0, so the walkway plates (dummy_boob4/8/10/12, LSW1 reach 1.2-1.8)
  started from the start of the area. **Fix:** `convert()` gives a type-26 record LSW1's own reach when it is below
  `T26_DEFAULT` (90; LSW1's default is 100, set values are under 62). TT's own conversion (LSW2 PSP vader_b.for) also
  keeps short reaches, measured again (1.0-1.4), and keeps LSW1's timers (f3[2], record +0x5c: boob12 20.4 s,
  dummy_1 1.7 s). Four records in other levels now reach 58-62 (gungan_a dummy5/6, kamino_e bar_autocube, gungan_c
  mtt_exp_9a).
- **The restart.** LSW1 restarts the area when a player dies in Darth Vader's level (0x25abb8, level 18); the PSP does
  the same for the port's level (0x1341b4, level 31), through the area init 0x1149cc, which resets the Force records
  (0x1a7ea0, called at 0x114c7c and 0x115064). The port's door-trigger state (lsw1_cmds.c) outlived the restart: the
  door trigger stayed done and its pads and door latched, GoToDoorTrigger ended at once, and the walkway never unfolded
  again. **Fix:** `l1_area_reinit` (hooks_cmds.txt, wrap PRE of both calls) clears the triggers, the AIs' pad state,
  the stay-open list, and lsw1_obsfx's play-once marks (`lsw1_obsfx_reinit` restores the +0x77 a W_ONCE entry zeroed).
- **Anakin's route (party.scp Part2, `GoToLocator "name" "Wait2"`).** The .ai2 node PLAT1_B, on the walkway past the
  door, rides on obstacle object `door_1` (loader 0xd446c: a node can name an object, 0x15808, and keeps an offset from
  it). Each frame the PSP (0xd63fc) disables a node whose object is not visible (instance +0xb8 bit 2; flag +43 bit 4)
  and enables it again when it is; LSW1 does the same (0x20e328, 0x114e00). When the walkway finishes unfolding, chain
  3 (`door_1` 3,1, `door_1a` 3,2) hides door_1 and shows door_1a (0x18ddd0), so the walkway node was off from then on,
  Anakin had no route, and GoToLocator never moved him. TT's own vader_b.ai2 (format version 17; LSW1's is 0x0e)
  differs from LSW1's mainly in this node: attached to door_1a (flags 6: starts disabled until door_1a shows) and moved
  onto door_1a's floor (x -36.61 -> -36.03), with its link lengths recomputed; the rest is small locator adjustments
  (CELL moved by about 0.01-0.02). Of TT's eight other conversions of LSW1 .ai2 files (maul_a/b/d/e/f, vader_a/c),
  none changes a node that matters (maul_d only starts four button_plat_2 nodes enabled; the update disables them on
  the first frame while the object is hidden). **Fix:** lsw1_install.py `AI2_FROM_LSW2` installs TT's vader_b.ai2 for
  L1Vader_B.
- **Elsewhere:** other LSW1 .ai2 nodes riding on a chain step that a later step hides: Negotiations_A LIFT1_B/LIFT2_B
  (lift_01_stat / lift_02_stat, chain 3/4 step 1), Factory_E NODE_B/NODE_D (spin1/spin2, chains 25/26 step 1),
  Factory_G OBIWAN (force_c4, chain 6 step 1). LSW1's chain switch 0x291ea0 hides the other steps' parts too (all
  but those marked `,trigger` / `,anim_trigger`, part bits 0x18) and its node update disables them the same way, so
  those behave as in LSW1. Vader_B's walkway is the one TT had to change.
- **Not changed:** TT's other Vader_B script edits (party.scp Part1 rewritten, level.scp `ObstacleAtStart "coveroff"`).
  LSW1's Part1 and level.scp run as in LSW1 here (door, steam puzzle and arm puzzle all finish with the AI).
- **The boob12 timer:** Anakin starts dummy_boob12 when he uses tap_2 (he stands 0.13 from it); 20.4 s later its
  plates, which include the power-cell spot, drop. Doing the cells and the arm in that time is the level's own pace
  (LSW1's and TT's data agree); a player who waits falls with him and the area restarts.
- **Test:** `check_vader_168.py` (lane vader168): the traps stay put at the start; after a restart Anakin reaches the
  door pad again and the door opens; he walks to Wait2; with player 1 holding the Force on tap_1 he uses tap_2 and the
  steam puzzle completes (Part3); with player 1 on cell_1 he moves to Part4.

## Game select: LSW1 goes straight into the Diner (issue #155; 2026-12-18)

- **Reported:** after LSW1 is chosen on the title's game select (#138), the Cantina shows briefly before the Diner: its
  picture, its music and LSW2's character icons.
- **Cause:** #138 loaded the Cantina first and entered the Diner from its first frame with players, because a load
  straight from the title brought up area 59 without players. The level change code (0xf6d94..0xf6e40) raises the "set up
  the new level's party" flag (gp-0x498c) only in free play (gp-0x6534) and only after a game area (gp-0x660c, 0 on the
  title), so the Diner's area load 0x127ae8 never called the party set-up 0x117b20.
- **Fix:** `lsw1_flow_start_diner` (lsw1_flow.c) now goes from the title to the Diner directly: `fr_diner_enter()` turns
  FR's free play on, as the Cantina's pause entry does; the flag is raised as that code would (`GAME_party_new`, new in
  game_syms_flow.txt); LSW1's new-game pair Qui-Gon Jinn and Obi-Wan Kenobi goes to the players' slots and to the load
  through the ret_party wrap (#34) before the HUD first draws, and the flag is raised after the party set-up. The
  Cantina step (`gs_diner_now`) is gone.
- **Back on the title after a game:** the quit to the title (0x146730) sets gp-0x660c, so the engine's own branch runs
  for the change into the title (it raises the flag and writes -1 to the old players' +0xf22). The title's area load
  then clears gp-0x660c (0xf60ec in the main loop), so title -> Diner goes the port's way, as on a first boot.
- **Test:** `build/test/check_gamesel_155.py`: New Game -> game select -> LSW1, sampling the engine's current and next
  area until the Diner has its players. Only the title (194) and the Diner (59) appear; the players and the HUD party are
  Qui-Gon and Obi-Wan. The old build fails it (the Cantina, 176, between). Then back to the title (next level 194 and
  gp-0x660c 1, as the quit to the title 0x146730 sets them; gp-0x660c is 0 again once the title has loaded) and the
  same again; when #88's autosave notice opens after the choice (a save on the memory stick), the test closes it.
  PASS, 11 of 11, with and without a save.

## LSW1's autosave icon, and the autosave notice after the game select (issue #88; 2026-12-18)

- **Asked:** LSW1's own autosave icon, the Yoda head, in Dexter's Diner and LSW1's levels, LSW2's Vader helmet in LSW2's
  levels and the Cantina. With it: the "Autosave will now use the Memory Stick" notice after the game is
  chosen and before its hub loads, so it already shows that game's icon.
- **How LSW2 draws it:** LSW2 loads stuff/ps2_bits once at boot (0xf59ec: jal 0x31650 into the boot pool, scene word
  gp-0x67f0 0x25c078, never freed). At every area load 0x110b5c finds the HUD's objects (table 0x24acd8) into the area's
  block (area +0x1148); slot 6 (+0x60) is "mem_card", taken from that scene word. The saving icon (0x143bc4 -> 0x13d6d8)
  and the notice (menu 0x3f2, callback 0x13d6cc) draw that slot.
- **Icon:** `lsw1_install.py install_memcard_icon` converts LSW1's stuff/ps2_bits.gsc (its "mem_card" is the Yoda head)
  with the level scenes' converter into stuff/lsw1/ps2_bits_l1.psc, from the player's disc. `src/lsw1_memcard.c` loads it
  right after LSW2's at boot, into the same boot pool. While an LSW1 area or the Diner is on (lsw1_flow.c, the test #121's
  sounds use) the scene word is LSW1's, elsewhere LSW2's; when it changes for the area already loaded, slot 6 is looked
  up again as 0x110b5c does (0x15808, +0xe, 0x15f78).
- **The notice:** the title's save flows open it (menu 0x3f2): Load Game (0x3f4 -> 0x3f2, when autosave is on and the
  save's slot becomes the autosave slot), and New Game when the stock flow asks for it (seen with a save on the memory
  stick, after a game). So it came before the game select (#138) and always with the helmet. When New Game clears the
  slot (0xc33a8) instead, the notice comes with the first save, in the game, where the icon is now the game's own. On the
  title the four openings of 0x3f2 (0xc53e4 / 0xc5c48 / 0xc5e10 / 0xc60bc) are held back (`lsw1_mc_notice`); after a game
  is chosen `lsw1_gamesel.c` opens the notice with that game's icon (state 3), on black (the title and the game select are
  not drawn meanwhile), and starts the hub once it is closed (the
  menu depth 0x25b988 is back). Back on the game select drops the held notice (`lsw1_mc_title_left`): whichever flow runs
  next (New Game or Load Game) raises it again if the stock flow asks for it.
- **Test:** `build/test/check_memcard_88.py`: shop_save.py leaves a save; then Load Game, LSW1 and LSW II: the notice is
  held back while choosing, opens after the choice with the chosen game's scene in the title's slot, closing it loads
  the Diner / the Cantina, and there the slot and the scene word are the game's; a third run presses Back on the game
  select and the held notice is dropped. PASS, 14 of 14. Window captures (to look
  at only, env SHOTDIR): Yoda's head under LSW1's notice, Vader's helmet under LSW II's.

## Game select: Back returns to the title menu (issue #175; 2026-12-18)

- **Symptom:** Circle (Back) on the game select left a black screen, most visibly after Load Game.
- **Cause:** the game select opens when menu 2's stock update commits New Game or Load Game (next level 0xb0), and it
  took back only the next level. Load's commit also sets menu 2's brightness to 0 (`GAMEGS_menu_bright` 0x25df94,
  gp-0x48d4, at 0x10efd4). The title logo draw (0x118fa8) and the list's rows (0x10c1a4) are multiplied by it, and only
  menu 2's opening fades it in again (0x10c558, then +2/s at 0x10f018 while gp-0x48d0 is 1). So after Back the list was
  on top and working, but drawn black. Both commits also set gp-0x675c (`GAMEGS_hub_entry`) to 2 for the next level's
  start (read at 0x101154 / 0x1012f0 / 0x10132c, cleared at 0x10152c). New Game's commit (0x10f404..0x10f428, which runs
  before the select opens) also sets its start flag gp-0x65e8 (`GAMEGS_newgame_flag`) to 1 and its timer gp-0x65e4 to 0.
  Levels skip parts of their logic while that flag is set, so a Load Game after Back would have carried it into the hub.
- **Fix (`lsw1_gamesel.c`):** before the stock update, the four values are read. When the commit opens the chooser they
  are kept, and Back puts them back. Everything else the commits do is redone by the next commit (0x11004c, 0xffa58,
  0x126cf8) or only sets options / volumes from the save.
- **Test:** `build/test/check_gamesel_175.py`: shop_save.py leaves a save; Load Game -> select -> Back, and New Game ->
  select -> Back: the title menu (record 28) on top, brightness 1, gp-0x675c 0, gp-0x65e8 0; then Load Game opens the
  select again, and New Game again (from its row) with LSW1 reaches the Diner with two players. PASS, 14 of 14; the
  build before the fix fails 3 (Load: brightness 0, gp-0x675c 2; New Game: gp-0x675c 2).

## Factory_D: the bucket scene played again on every return (issue #122; 2026-12-18)
- **Report:** Factory Fight, the doorway at (52.3, 1.0, -10.7) in Factory_D (door_5, to Factory_E and back) plays the
  bucket animation with its camera.
- **What it is:** no cut file: the gadgets of target_a1 / target_a2 (pot_shot1 / pot_shot2 and the bucket pot_a) with
  their camera_spline shot1_cam / shot2_cam, 3.5 s. The door starts nothing; coming back into Factory_D did.
- **Cause:** both games save one bit per obstacle when an area is left and put those obstacles at their end on the way in.
  LSW1 saves a gadget once it was started (0x292708, mark +0x23). The PSP (0x188b24, test 0x188ab4) wants it at rest, and
  these two hold pot_a, which a chain keeps moving: not saved (bits 0x88 on leaving, gadgets 1 and 2 missing). The target
  still counted as hit, so mode 5 played the gadget again, camera included. Since #160 a second way: a gadget that was
  saved came back at state 2 with its triggers done, which `trigplay` took for one never played.
- **Fix** (`lsw1_obsfx.c`, LSW1 areas, gadgets started by ,trigger objects outside a chain): hook 0x188bb4 counts a played
  one as played in the area save; one put back at its end (+0x8b bit 0x10) is marked played and held at mode 0. Timed
  reset_anims gadgets (#23) are left out. The same rule serves every LSW1 area, not only Factory_D.
- **Test:** `check_factory_bucket_122.py`: target 1 hit, out and back (no camera, gadget at its end, target 2 still
  works), target 2 hit, out and back (9/9; with the save rule switched off, `control`, 3/9). `check_vader_168.py` 5/5.
  The trips are warps between the two areas, not walks through the door. `check_levers.py` (#23) does not finish: player 1
  does not reach three of the six levers, with or without this change.

## The Diner's pause menu: Quit asks "Quit Game?", "Mos Eisley Cantina" goes at once (issue #162; 2026-12-18)

- **Was (#37):** both entries opened the confirm (menu 9) "Exit to Mos Eisley Cantina?", and its Yes loaded the Cantina.
- **"Mos Eisley Cantina":** leaves the pause and loads the Cantina at once (0xf49ac(1), then 0x10ac90(0xb0)), as "Dexter's
  Diner" does in the Cantina.
- **Quit:** the Cantina's own: "Quit Game?", Yes to the title, No back to the pause. The stock select 0x10d33c does this
  by the area's level number (+0x120), which in the Diner is the hub's (`lsw1_hubnum_frame`), so #37's replacement is
  gone. The confirm's draw (0x10d45c -> 0x10d064) picks its text by the current level 0x25c444 instead, not the hub's in
  the Diner: `lsw1_pd_quit_draw` (menu table record 9 +0x10) sets it to the hub's for that call, wherever the area
  reports the hub's level number (`hub_quit`: +0x120 == 0x1c). That is the Diner and also free-roam Mos Eisley (areas
  20-24, `fr_spaceport_now`), whose Quit asked "Exit to Mos Eisley Cantina?" while its Yes went to the title. In the
  Cantina both numbers are 0x1c already; stock levels never report 0x1c in +0x120 (0x25c444 and +0x120 both come from
  the area table's +0x30, written at 0xf5d50 / 0xf6b7c).
- **LSW1 (PS2):** in its hub level (21) the pause build (0x2381c4..0x2381e4) shows text 716 "Quit", and the confirm's
  draw (0x238300..0x23831c) text 711 "Quit Game?", as here. Its select (0x238df8) has one Yes path for every level;
  where that exit goes from level 21 was not traced.
- **Test:** `build/test/pd_cantina.py`, PASS 16 of 16: the entry reaches the Cantina with no further press; Quit's text
  (read from the main thread's stack, where 0x10d064 copies it), No, Yes to the title, free roam off; from the title a
  new game with LSW1 reaches the Diner with two players (#155 after a quit; #88's notice closed if it opens), its Quit,
  Yes to the title again; a new game with LSW II reaches the Cantina, and its Quit asks the same. `fr_pause.py 20`
  (free-roam Mos Eisley's "Dexter's Diner" entry): PASS. With the base merged: `check_gamesel_155.py` 11 of 11,
  `check_gamesel_175.py` 14 of 14.

## Dexter's Diner: the hub's P1 / P2 icon fly-in (issue #177; 2026-12-18)

- **Symptom:** when the Mos Eisley Cantina loads from the title, the players' portraits come together large in the
  middle and fly to their HUD places. Since #155 the Diner is the first area loaded from the title, and it never did this.
- **Where it lives:** after the area load (`jal 0x127ae8` at 0x12e5f4), the level start runs a block for the Cantina
  only (0x12e5fc: current area 0xb0, else on to 0x12edb0). It loads the hub pair's portraits (0xf71e0 with
  {GAME_hub_chars[0], 1, [1], 1, -1}). Then, if the area left was the title (0xc2), the credits (0xc3) or a status area
  (area record +4 & 0x40), or gp-0x660c / gp-0x5fc4 is set, it starts the fly-in: the matrix 0x23b3e0 is copied to
  *gp-0x49fc and passed to 0x214f0, 0x1e6f5c("icons", 0; f12 0.3) brings the portraits together, and gp-0x58a4 = 1. Later
  in the level start, 0x1e6f5c("icons", 1) flies them to the HUD (0x12f180, any level, while gp-0x58a4 is set). The
  drawer reads GAME_hub_chars itself on every frame (0x13eb5c at 0x1e712c / 0x1e7160). gp-0x660c is set by the quit to
  the title (0x146748), exit_to 0x10ac90 (0x10accc: a level's quit, the Diner's "Mos Eisley Cantina" entry) and 0x148ac0.
- **Fix (`lsw1_flow.c`):**
  - The wrap on 0x12e5f4 gets a post-function, `lsw1_diner_icons_post`. For the Diner under FR (!bh_on) it runs the
    same block with the players' pair (GAME_slot_char) under the same conditions.
  - Two pre-wraps on the drawer's portrait calls (`lsw1_diner_icon1_pre` / `2_pre`) give it that pair while the Diner is
    the area. GAME_hub_chars, the saved LSW2 hub pair the Cantina's party is built from, is not touched.
  - The pause menu's "Dexter's Diner" entry (`lsw1_pausediner.c`, in the Cantina and in free-roam Mos Eisley) shows it
    too, as the Diner's "Mos Eisley Cantina" entry does through exit_to. It raises `lsw1_diner_icons_req` for the next
    load (the post-function clears it on every load). It does not set gp-0x660c, which at the level change would also
    make the engine set the party up again (0xf6d94..0xf6e40).
- **Test:** `build/test/check_diner_icons_177.py`: a CPU breakpoint on 0x1e6f5c, then on 0x13eb5c for the drawer's two
  calls, identified by their return addresses. Checked:
  - LSW II from the title: the Cantina's fly-in draws its players (the reference);
  - Cantina -> the pause entry -> Diner: the Diner's fly-in draws its players;
  - LSW1 from the title: the Diner's fly-in draws Qui-Gon Jinn and Obi-Wan Kenobi, the players.

  PASS, 9 of 9. The build before the fix has no fly-in call for the Diner. `pd_cantina.py` 16 of 16, `fr_pause.py 20`
  PASS, `check_gamesel_155.py` 11 of 11.

## Dooku's hair in his entrance cutscene (issue #157; 2026-12-18)
- **Report:** in `ep3_cruiser_enterdooku` (Cruiser_C, on entry) Count Dooku has no hair; in the fight he has.
- **Cause:** a cutscene actor's animation can carry a part mask (track 12, value at +0x2c, read by 0x47bfc; -1 = the
  character's default layers). Dooku's is 5 (parts 0 and 2). LSW1's model has the hair inside the body layers (parts
  1-4); LSW2's, which the port draws, has it as part 5 (`hair_layer=5`), which LSW1's mask does not name.
- **Fix:** `l1_cuthair.c` (hook 0x19faec, the cutscene's part list call, LSW1's levels only): a mask that names body
  layers only (at least one of 1-4, none above 4) also gets the character's hair layer (settings +0x113).
- **Survey of LSW1's 100 cutscenes** (11 without a readable actor record): the same rule applies to Anakin in
  `ep3_darthvader_outro2` (mask 2) and Padme in `ep2_droidfactory_outro` (21). Anakin as a boy (masks 35, 515) is left
  alone: LSW1 has his hair and helmet as layers of their own and the masks choose between them.
- **Test:** `check_dooku_hair_157.py`: the cutscene plays, every draw changed is Dooku's, 5 -> 0x25, nothing after it (4/4).
  A warp keeps "next area" set on the area's second frame, so the test gives the entry cutscene code that frame again.

## The "+" of the LSW1+2 logo is one shape (issue #171; 2026-12-18)

- **Was:** `title.py combined_image` makes the plus from two bars cut from LSW2's "II"; each kept its darker edge where they
  cross, so the down bar's edges ran through the bar across.
- **Now:** the middle is retouched by hand. `title.py` holds only the 245 changed pixels (`PLUS_PIXELS`, 32 colours) and
  `_retouch_plus` puts them on the plus made from the player's disc, before it goes into the logo. Title screen, save
  data icon and XMB ICON0 all come from `combined_image`. The game select shows each game's own logo: no plus.
- A plus of another size (not seen) is left as made, with a line in the install log.
- **Checked:** the result equals the hand-edited picture in all six title scenes (English, Danish, French, German,
  Italian, Spanish); the ICON0.PNG in a save written by the game equals the built save icon.

## Kashyyyk_A: Yoda's lightsabre no longer turns the rope bridges green (issue #164; 2026-12-18)

- **Was:** with Yoda's sabre out (swinging, or held by the AI partner), the bridge decks in Kashyyyk_A were drawn bright
  green from end to end, however far they were from the sabre.
- **Cause:** a character's draw (0xe6580: its light callback through gp-0x69a0 +0x34 at 0xe708c, then its model through
  0xe2a10 / 0x2e92c at 0xe70d0 / 0xe70f0, and its mirror image through 0x2e92c at 0xe72a0) makes its own light set
  current in the global set and leaves it there. Engine-lit level objects drawn after it (static lists, 0x367d4 at
  0x15078) were lit with that leftover set. The sabre is a point light in the dynamic list (type 2, colour 0.12 / 0.75 /
  0.06, not flagged for the scene), and the character lookup (0xaa178 with t0 = -1) takes it into the set as a
  directional light. A flat deck under one directional light is one even colour. In one frame of a swing, 1392
  static-list draws ran with Yoda's set. Characters drawn after Yoda left their own sets the same way (no green, but not
  the scene's lights either).
- **Fix (`lsw1_flow.c`, `hooks_flow.txt`):** the three model draws are wrapped (`lsw1_chardraw_pre` / `_post`). Inside
  them a static list keeps the character's set (the engine's default set still takes the scene's, as before). When the
  draw ends, the lights it left in the global are recorded (`char_left`). Outside a character draw, a static list that
  sees exactly those lights takes the scene snapshot, as it already does for the default set. Like that rule it applies
  in LSW1 areas only, so every LSW1 level gets it. Characters keep their own sets, the sabre's light included (Yoda and
  Chewbacca next to him still pick up green). The count is reset by every scene draw, and the record is dropped on an
  area change. `lsw1_char_lit = 0` turns the fix off.
- **That was not enough on the bridges themselves:** a playtest on a lowered bridge still showed the decks green. A GE
  frame dump of that frame showed why. Draws go into one queue per material (0x14b58: the material's +0x278, a chain of
  command blocks; the frame links the queues one after another at 0x11288). The GE state carries from one queue into the
  next, and the deck's queue sent no lights of its own. Two of Yoda's queues (his parts' materials) ran just before it,
  each ending on his set with the sabre's green. So when a character's draw ends, `lsw1_chardraw_post` sends the scene's
  set again (0x367d4, through `bh_call`: its 0x36380 keeps a quad on the stack) at the end of every queue the character
  sent its own set into. Each queue keeps its own record of the last set sent (ctx + 8), so the scene's set is not
  skipped; the record's count is also made unlike the scene set's, so the send happens on every frame. The queue run
  after any of the character's queues then starts from the scene's lights.
- **Not covered:** model draws outside 0xe6580 (0x19f848's calls at 0x1a002c / 0x1a0054 / 0x1a067c, cut scene
  characters) and other light-set users (0x1d46xx-0x1d4axx, 0x1fd7f4) can still leave their set behind.
- **Test:** `build/test/check_sabre_light_164.py`: Kashyyyk_A, Yoda swings, a CPU breakpoint on every static list's light
  call (0x367d4 returning to 0x15080) for a while, twice. With the fix off, 12 of 152 calls outside a character draw get
  a set with the sabre's green (the bug). With it on, 0 of 196 do, while 48 inside character draws still hold it. PASS, 4
  of 4. It does not cover the queue re-send: the test cannot stand Yoda on a lowered bridge. That was checked in a
  playtest (decks no longer green; Yoda and Chewbacca still lit by the sabre).

## Kashyyyk_C: battle droids arrive in crates again (issue #166; 2026-12-18)

- **Was:** in Defense of Kashyyyk (Kashyyyk_C) the battle droids appeared out of nowhere, often in plain view.
- **LSW1:** Kashyyyk_C has no cut scene (LSW1's per-area cut scene lists). Its two battle droid commanders
  (`ai/commander_left.scp` / `commander_right.scp`, placed by `kashyyyk_c.ai2`) call in troops whenever fewer than 8
  baddies are left: `CreateCreatures` groups of 2-3 at locators Left1-5 / Right1-5 with `crate_height=3 crate_delay=1`.
  For every droid made, LSW1 0x2c2444 calls 0x257e38, which drops a crate (model `crate`, `stuff/things.gsc`) from 3 units
  above the droid, one more second of delay per droid. The droid starts powered down for 3 s (`attack.scp`). Maul_D's
  commanders use the same scripts.
- **Port:** LSW2 runs the same scripts with the same code (0x1cd834 -> 0x132ddc, object type 0x313 as LSW1's). Its crate
  is icon list entry 518 (`{1, "crate"}`, slot +0x2060 of the area's model list, area +0x1148). LSW2's `things.psc` has no
  `crate`, so the slot stayed empty and 0x132ddc returned at once: the droids were made at the locators with no crate.
  The spawn rules themselves (locators, counts, the commanders' trigger) were already LSW1's.
- **Fix:** `mk_weapons.py` adds LSW1's `crate` to `stuff/icons/lsw1_extras.psc` (loaded with every LSW1 level, its last
  icon list entry). `lsw1_extras.c` `lsw1_crate_pre`, a wrap of the call at 0x1cd834, copies that entry into entry 518 in
  LSW1 areas when 518 is empty. `lsw1_crate_on = 0` turns it off.
- **Test:** `build/test/check_crate_166.py`: two boots into Kashyyyk_C, breakpoints on 0x132ddc and on the return of its
  object spawn (0x132f04). Off: 6 crate calls, 0 crates. On: 6 calls, 6 crates. PASS, 2 of 2. Only Kashyyyk_C was
  run; Maul_D shares the scripts and the area gate.

## Kashyyyk_A: the shimmer under Yoda's hover chair (issue #170; 2026-12-18)

- **Was:** nothing under Yoda's chair while he hovers. The particles (YODA_HOVER_01) were made, moved and aged, about 25
  at a time, but never drawn.
- **LSW1:** YODA_HOVER_01 is a distortion particle: kind 7 (type byte +0x2a in the `.ptl`, +0x2e loaded), whose alpha
  gradient is its distortion ("Distortion Grad" in LSW1's editor, 0x1cc4a4). Kind 7 types draw in layer 2 (0x1d2b84).
  0x1a8990 copies the whole picture (0x160010), then draws layer 2 from it (0x1a5710(0, 2)) with its renderer 0x14faf8 in
  mode 4 (0x1a5b6c). GenoGun and MINI_01 are kind 7 too. No LSW2 PSP `.ptl` has a kind 7 type.
- **Port:** LSW2's engine has the same pieces: its loader gives kind 7 types layer 2 (0x993d4) and its renderer has the
  mode 4 branch (0x70340). But the frame never draws layer 2 (0xf4c3c calls 0x6fef4 with layers 1, 0 and 4 only). Drawn
  in layer 1, mode 4 has no picture to draw from and makes a grey cloud. As kind 0 the particles glow white.
- **Fix:** `src/lsw1_distort.c`:
  - After layer 1 (a wrap of 0xf4fa4), the frame also draws layer 2, but only while every type in it is kind 7: a type
    whose file says layer 2 (the loader reads +0x2f1 from `.ptl` version 17 on, 0x993a0) was never drawn by LSW2 and
    stays so. Its particles still go through LSW2's own code, which sets their spawning, movement, size and alpha.
  - Each quad 0x415c0 writes for one of them (wrap of 0x7038c) is taken back out of the list: its draw becomes a NOP. The
    fix keeps the quad's centre, size and alpha, projected with the frame's camera (0x23bfb0) and projection (0x23bff0).
  - The section that draws the 3D picture gets the engine's copy, as the Podrace blur's does (`lsw1_blur.c`). In place of
    0x426cc, the part of the picture under the particles goes into the free block at the end of video memory, at most
    224 x 272 at 16 bits, and only if 0x426cc's block is that one. The block's other columns held another picture in
    Kashyyyk_A (likely a stale engine copy; the material path at 0x374bc can sample this block).
  - Each particle is then drawn from that copy as a fan of 8 triangles. The rim samples the picture where it is, at
    alpha 0. The centre samples it from a point that circles around it, up to 0.3 of the radius, at alpha up to 0.8, both
    set by the particle's alpha. That bends what is behind the particle, slowly moving, with no edge.
  - Depth is tested but not written, and dithering is off (many fans over one pixel would add it many times).
  - A particle too big for the copy (one very near the camera) is left out, so it does not crowd out the rest. One at the
    picture's edge is still drawn, cut by the scissor.
  - `lsw1_distort_on = 0` turns it off.
- **Not LSW1's:** the shape of the bend is ours. LSW1's comes from its VU1 program, which is not read here. Each
  particle's circling starts from its position, so a fast-moving one would jitter (the hover dust is slow). GenoGun and
  MINI_01 get the same treatment but were not looked at. In the Podrace, while the blur owns the copy, kind 7 particles
  are taken out of the list and not drawn.
- **Test:** `build/test/check_distort_170.py` loads Kashyyyk_A (Yoda is player 1) and makes him hover twice:
  - Off: no particle taken, no fan in the GE list.
  - On: 23 taken and 28 fans (counted in different frames), each textured from the free block with depth tested, near
    the bottom middle of the picture, drawn after the copy into the free block and back on the picture. 0x415c0's own
    quads for them are not drawn: the same number of its draws (type 0x19e) as with the fix off.
  - Still running afterwards.
  PASS, 10 of 10. Screenshots of both passes were looked at: with the fix the floor and the chair's rim bend gently under
  the chair, with no dark or hard edge.

## The clone walker is not boarded in LSW1's levels (issue #165; 2026-12-22)

- **Seen:** in Kashyyyk_B, Triangle beside the clone walker made the player drive it, with his figure hanging in the air
  above the clone who sits in it.
- **LSW1:** there is no boarding: its program has no such keyword or script command (LSW2's `can_take_over`,
  `ride_locator`, `TakeOver`), and its `clonewalker.txt` has nothing of the kind.
- **Cause:** the port uses LSW2's entry for the walker. LSW2 added `can_take_over` to it (character parameters +0x9c &
  0x40, set at 0x193558) without a `ride_locator`, so the rider is put at the walker's full height (`maxy` 1.3).
- **Fix:** `lsw1_moves_side()` (area start) clears that setting for character 13 in LSW1's levels and the Diner and sets it
  again for LSW2's. It is the only character with `can_take_over` that LSW1's levels place (Kashyyyk_B, Kashyyyk_D;
  temple_b.ai2 has the name only as leftover bytes behind `trainingremote`).
  LSW2's `wookieflyer` has it too, but chapter 5 uses that only in a cutscene. LSW2's file is unchanged.
- **Also changed by it:** the walker takes the engine's ordinary character paths. The target search (0x1620a0, test at
  0x162320) no longer skips him, so players and characters of the other side can pick him, and a hit pushes him
  (0x183864; LSW1 0x27c50c has no exception for him either).
- **Test:** `check_walker_165.py` (all its #165 checks): the setting is off in both areas and on in the hub before and after; in
  Kashyyyk_B Triangle beside the walker, facing it, does nothing in 12 tries (at least 6 of them close enough), and it still walks; with the setting then put back in memory
  the same presses board it, the rider 1.3 above. `control` puts it back before the 12 tries: they must fail.

## Anakin's (Episode III) hair: a yellow-green patch on the crown (issue #158; 2026-12-18)
- **Report:** in Cruiser_C (and in the Diner) the crown of Anakin's hairpiece shows a yellow-green patch with jagged
  brown edges; Obi-Wan's hair is even.
- **Cause:** his hairpiece is two halves: a textured one (the strands; average texel 103, 52, 5) and a plain one whose
  material is the same brown (0.396, 0.196, 0 = 101, 50, 0). On the PS2 light goes up to 2.0 on both. The PSP clamps
  light x material at 1.0, and TT's PSP files give textured materials the colour 1.0: the textured half stops at the
  texture's own brown while the plain half goes on taking the light's tint (Cruiser_C's lights are teal and add up to
  more than 1). Obi-Wan (Episode III) has one plain material, so nothing can differ. LSW2's own model has the fault too
  (Cruiser_C draws it, character 91); so has LSW1's (the Diner's `L1anakin_jedi`).
- **Fix:** `lsw1_hairlight.c` (hook 0xe4a48, the character loader's only call): the textured materials of the hairpieces
  made this way get the PS2's colour scale (0.5) and the GE's texture colour doubling (TFUNC 0xc9010100, the material
  builder's second argument, 0x37430), as the scenery has (LIT2X). Light then reaches 2.0 on both halves. The whole piece
  takes the room's tint, as his face and clothes do.
- **Which models:** the 368 character models were searched for a hairpiece whose textured and plain materials have about
  the same colour and share vertices along a seam: Anakin (`anakin_jedi`), young Boba Fett, LSW1's
  `obiwankenobi_jedimaster` and generic Jedi (`bob`), Padme (`padme`, `padmeclawed`, `padmeuptheduff`,
  `padmeuptheduff_mustafar`, LSW1's `padmebattle` and `padmegeo`), Qui-Gon (`quigonjinn`) and Leia (LSW1's
  `princessleia`, `babyleia`), in LSW2's and LSW1's versions where both are split. Leia's two colours are further apart
  (95, 60, 23 and 102, 51, 0), so a faint seam can remain. Only their textured hair materials change.
- **Not covered:** the same split on parts that are not hair (faces, clone helmets, Zam Wesell's headgear, droids,
  vehicles).
- **Test:** `check_hair_158.py`: in Cruiser_C the two textured hair materials are doubled, the plain one and two other
  textured materials are as TT made them (6/6; on a build without the fix the two hair checks fail). The other models
  were checked in their files only (same code, other material numbers).
- Not compared with a PS2: the 2.0 light range is from the PS2 capture noted under LIT2X.

## Yoda's sabre-out spins, and LSW1 animations the LSW2 .txt files never declare (issue #182; 2026-12-21)

- **Reported:** Yoda's lightsabre-out moves: the spinning, twirling jumps of LSW1 may be missing; check every character
  for special animations the import skips.
- **Yoda, measured (headless, Kashyyyk_A):** sabre out, moving played LSW2's "run" file (tiptoe2), jump a plain jump,
  double jump jump2; no spin ever played. LSW1's jump routine 0x277d18 is PSP's 0x16ea4c; Yoda's update calls it with
  the sabre out with flags 0x18 (0x28913c). Flag 0x10 (PSP 0x20): moving on the ground with no jump pressed he hops
  (0x279164, PSP 0x16ffb8) with spin, spin2 or spin3 at random (+0x7d0 = PSP +0xd6f, 1..3, 0x279514 / 0x17021c); LSW1's
  animation choice 0x286338 plays his class slots 4 / 26 / 33 (spin, spin2, spin3), PSP sets the actions run / run2 /
  run3, which LSW2's yoda.txt gives those files. No flag 1 (the jump count starts again at each jump, 0x279550) and no
  flag 2 (backflip, 0x2793cc; his class has none). The port ran him through LSW2's Jedi call (0x185ef0, flags 0x1b): no
  spins, LSW2's backflip. `lsw1_yoda_jump` (src/lsw1_moves.c) now passes, with the sabre out, LSW1's flags in PSP's
  numbering plus PSP's own 0x10 (its Jedi double jump, which gives jump2): 0x1b -> 0x38. On the ground LSW1 plays tiptoe
  at any speed (0x289320, class slot 5; he has no run file): `lsw1_yoda_anim` gives tiptoe for tiptoe2. Measured with
  the flags written into memory: moving with the sabre out he hops with run / run2 / run3 (+0xd6f 1..3), jump pressed is
  a plain jump, double jump jump2, no backflip.
- **Every character:** the class tables of the LSW1 ELF (0x40-byte entries {name, s16 slot}, the 85 classes) compared with
  the .txt each LSW1 copy reads (LSW2's, through txt_file). LSW2's engine loads only declared animations (#68), and the
  script command OverrideAnimation "to=<name>" (0xd1cb0) looks the name up among the loaded ones (0xe1b20); a name with no
  block finds nothing and the character keeps its own animation. Missing, and now added (`class_anims`,
  work/lsw1_levels/tools/lsw1_chars_install.py; LSW2's file where its pack has it, TT shipped them undeclared, else
  LSW1's .ani where LSW1's skeleton has LSW2's bones in LSW2's order):
  - poses LSW1's scripts name: battle droids powereddownidle (Negotiations_A, Maul_A, Maul_D, Kashyyyk_C) and sit
    (Negotiations_B), TiedUp for Obi-Wan, Anakin and Padme (Jedi_B), Obi-Wan captive (Factory_G), Anakin NoHandIdle
    (Dooku_C), Palpatine struggleinchair (Cruiser_C), Panaka and the guards sittingunderguard (Retake_G), the PK droid
    runCarry (Negotiations_A). TT gave none an action: they take a free extra_ action (the engine plays those for
    Grievous only). The LSW1-only characters get the same through `anim_actions.add` (Kaminoan dance, Kamino_C).
  - animations the class code plays, with TT's own action: takehit (Maul, Dooku, Grievous), Qui-Gon's swipebehind
    (weaponback), Obi-Wan's sabreidle (weaponidle). (The Geonosian's and Jango's are there: LSW2's .txt declares them,
    Jango's land is his thrusterland.)
- **Same move, LSW2's own animation kept:** Vader's swipebehind and usetheforce_onehand (weaponback, force2), the
  stormtrooper's zipup (his grapple "up"), the Rebel trooper's and Leia's gunoutidle and idlefire (gunidle, gunshoot).
  The Kashyyyk_A wookies' sittingunderguard is not in LSW1's Wookie class either (LSW1 shows none).
- **Retargeted onto the LSW2 skeleton** (no LSW2 version; `LSW1-PSP/tools/ani_retarget.py`, called by `class_anims`):
  the stormtrooper's walkbackwards (action walkbackwards), the Rebel trooper's forcepushed (pushed), Leia's idle2
  (idle2, type=idle as in LSW1 and LSW2's own idle2 blocks). No .bsa (LSW2 ships 453 animations without one).
  - Format of a version 2 .ani (LSW1's, still played by the PSP): header 0x24 (+0x10 bone count, +0x18 / +0x1c / +0x20
    tagged pointers to the records, the channel flags, the bone flags), 9 channel words per bone (tx ty tz rx ry rz sx sy
    sz, a float or a tagged pointer = file tag + offset + 0x20), 9 channel flag bytes per bone (0 constant, 1 float keys,
    2 quantized keys; the engine goes by these, PSP 0x1b13c -> 0x1a9b8, table 0x21bb48), a flag byte per bone, the key
    blocks. Float keys (0x1ab74): time, 1 / time to the next key, value, slope (frame = time - 1). Quantized keys
    (0x1ae48): slope scale, value scale, then s16 q, s8 slope, u8 frame; value = q * value scale, slope = slope byte *
    slope scale per frame. Both are Hermite curves with per-frame slopes and end with one bit per frame with a key and
    a u16 per 32 frames (keys before it). Bone flags: 0x01 a rotation is not zero, 0x02 on every bone of LSW1's files,
    0x20 the rest rotation J applies (set on exactly the bones whose J is not the identity).
  - Engine pose (PSP 0x1afa4): local = E * J * T (row vectors), E = Rx * Ry * Rz of the channels (0xf8b8), J the
    skeleton record's 3x3 (0xf9e4 = E * J, checked by running it in the emulator on test matrices), T the translation.
  - LSW2's skeletons: legs under upperTorso (LSW1: the root), elbowLength between elbow and hand (a 6.5 degree rest
    turn), weapon bones under the hands, a visor (Rebel trooper); the head (and Leia's hair) has another rest rotation
    (a quarter / half turn); LSW1's helmet and Leia's fourth hair bone are gone.
  - Each bone keeps LSW1's movement relative to its rest pose: E2 = C * E1 * C^-1 with C = the LSW2 rest rotation times
    the LSW1 one transposed. Constant rotations are turned exactly; an axis permutation that keeps the order, or one
    moving axis, moves the channel with its sign (key blocks kept); otherwise the bone is resampled at every frame into
    new float key blocks, slopes taken from the turned curve (the head; the hands). Translations keep their offset from
    the rest pose (legs less upperTorso's constant, hands measured from the end of elbowLength; a quantized block that
    needs an offset is rewritten as float keys at the same frames). Inserted bones stay at rest. Left as is: a keyed
    translation under the turned elbowLength keeps its axes (the stormtrooper's right hand: off by its distance from
    rest times 6.5 degrees).
  - Checks: every LSW1 .ani retargeted onto its own skeleton comes out byte for byte (105 files; 12 of another bone
    count are refused). Posing both skeletons every half frame with a key reader of its own (LSW1 file on LSW1's, new
    file on LSW2's): every bone turns and moves away from its rest pose alike, within 0.5 degrees (Leia's right hand;
    the rest within 0.2) and 0.0003 units (Leia's hair differs by its own rest positions, 0.02). In the game (Bonus_A)
    Leia plays idle2 with her head, hair and arms in place.
- **Young Anakin's / young Boba's jump into and out of a vent:** LSW1's vent state 0x12 (0x2757a0, only their class
  0x28b5e8 runs it) plays class slot 48 (jumpdowntube / bobIn) standing at the entrance for its length, hides the
  character 2.0 s, then slot 49 (jumpoutoftube / bobOut) at the far end (+0x7c6 1 / 2 / 3, picker 0x28b938). The PSP's
  vent state 0x0f (0x1823ac) plays the action in +0xd42 in every phase (state flags 0x253eaa[0xf] = 0xb3, bit 0x10),
  crawl (30) set at 0x182ad4; its walks wait for that action to play and last the segment over the animation's root
  speed (0x160224), 1.0 s for one that stays in place. TT shipped the files and left the blocks commented out (action
  in / out). Now declared (`class_anims`; young Boba's "in" is his crawl, so bobIn takes a free extra_ one) and
  `lsw1_vent_in` / `lsw1_vent_out` (src/lsw1_moves.c, hooks 0x182ad4 / 0x182824) put the character's jump-in action
  in +0xd42 when the walk in starts and the jump-out one when the walk out starts, found by name as OverrideAnimation
  does (0xe1b20); a character without them keeps the crawl; LSW1's levels and the Diner only. Measured (Retake_D,
  young Anakin, `build/test/check_vent_182.py`): walk in jumpdowntube about 0.67 s (LSW1: its 22 frames, 0.73 s),
  hidden 2.0 s, walk out jumpoutoftube about 1.0 s (30 frames), back to state -1; the same with the jump-in under an
  extra_ action (124), as young Boba's bobIn has.
- **Never played in LSW1:** rununderguard (slot 33) is stored only at 0x28647c, for spin type 3 (+0x7d0), which only
  jump flag 0x10 sets (0x279548); the royal guard's update calls the jump routine with no flags (0x287c58). walkcarry
  (PK droid slot 26): its picker 0x28ab60 calls the movement picker with a2 = 0 (0x28ad44), and slot 26 needs a2 set
  (0x283630). No script names either (Negotiations_A's pkdroid.scp overrides run with runCarry only; Retake_G's guards
  get sittingunderguard). Nothing to recreate.
- **Yoda's hover chair in the Diner:** the Diner's guests are loaded one model at a time (`lsw1_crowd_load`, src/
  lsw1_crowd.c), and nothing added the Saucer, the model of his chair, with a Yoda guest: tagged, he hovered without it.
  LSW1's list builder 0x240f10 adds the Saucer wherever Yoda's model is loaded; now a Yoda guest brings it too
  (`lsw1_chair_needed`, src/lsw1_moves.c). The party's Yoda already had it (`lsw1_models_pre`, src/lsw1_d3.c).
- **Jar Jar's double jump, and the LSW1 copies' number tests:** LSW2's engine already does LSW1's Jar Jar double jump
  (flags 9 from his update 0x186780 = LSW1 0x289a04; in the air 0x16fd34: up to the jump2 apex params+0x3c, action jump3
  = his doublejump, landing land3 = doublejumpland), but only for number 94. `tools/post_baseid.py` makes such tests read
  the base number (+0xf64) so the LSW1 copies (free play, the Diner: L1jarjarbinks 307) pass them; its search for the
  compared constant goes back in a straight line and missed four whose constant is loaded before a branch: 0x16fe10 and
  0x16fed8 (94: the copy got the single-jump apex and LSW2's generic lunge, action 0x1f with no animation of his) and
  0x1701d4 / 0x1702a8 (55: the Grievous copy's two-arm jump and jump2, extra_jump / extra_jump2). They are now in
  `BRANCH_CONST` (each load is compared and overwritten right after, read by hand), with a fifth: 0x17fdd4 compares with
  Yoda (5, s0 set in the delay slot at 0x17f294) and his ghost (222), which take 1.0 at sp+36 (0x17fe58) where the others
  take (+0x230 - +0x18c) / +0x1f0; LSW1's Yoda copy missed it. `lsw1_jjmask_post` (the AI's DBLJUMP links, #96) also takes
  the copy's name. Measured in the Diner (`build/test/check_diner_182.py`): the tagged copy plays jump3 then land3.
  Other LSW1 jump and land slots were checked the same way (Maul's doublejump, the Jedi's jump2 / backflip, Grievous'
  landings and air jump, R2's hover, the Geonosian's hover / flyforward / hoverShoot): reached by LSW2's own paths.

## Footsteps that seemed to be missing (issue #152; 2026-12-22)
- **Report:** with two characters walking, footsteps sometimes did not play in LSW1's levels.
- **Not the cause:** steps are not dropped. Walking in Factory_A, Negotiations_A and Kamino_A, a step was asked for at every
  frame LSW1's rule (0x298818) would ask for one (149 of 149); in another run each of 158 steps got a voice, with at most 11 of
  the 32 in use, and none of 37 timed steps was cut short. Steps are one-shots (0x4e9c4 / 0x4ea84): the loop table 0x4eb44 is
  not used for them.
- **Cause:** each step is one of two recordings, picked at random (`lsw1_variants.c`). FS_JWalkS2 was LSW1's (#121), but
  FS_JWalkS was still LSW2's file of the same name, another and much louder recording made for LSW2's volume of 5000-6000. At
  LSW1's volume (16383) the two differed by 7.6 times (RMS), FS_JWalkM and FS_DWalkS by 2.9, FS_DWalkM and FS_PWalkM by 2.5,
  FS_WaterWade by 3.2: the quiet ones went unheard. FS_JLandM, FS_JLandS, FS_DLandM, FS_WaterJump and FS_WaterOut were
  1.6 to 2.8 times too loud (FS_DLandS is another recording, but as loud).
- **Fix:** `install_sfx` adds LSW1's own recordings of the 12 names both games have (`OWN_TAKES`) as L1_FS_..., with LSW1's
  settings, at audio\_soundfx\l1fs\. `lsw1_variants.c` loads them with an LSW1 area or the Diner and plays them there instead
  (only once their data is in memory; until then LSW2's). LSW2's areas keep LSW2's. 11 files, 45 KB; 906 sample names of 929.
- **Check:** `work/lsw1_levels/build/test/check_steps_152.py`: the 12 samples in the archive are LSW1's, all are loaded in the
  Diner (from the Cantina's pause menu, from the title and from an LSW1 chapter) and in LSW1's areas, walking and jumping there
  plays only LSW1's recordings, and the Cantina plays only LSW2's, before and after them.

### Checking sound by ear without speakers (hear.py)

`work/lsw1_levels/build/test/hear.py` records what the headless emulator really outputs (`--dump-audio`) and recognises the
known recordings in it. Each voice start is logged with the game's audio clock (0x25b130, 256 samples a tick); the recording
runs on emulated time, so the place of every sound in the file is known to within a few samples. There the .vag files,
resampled over the random pitch range, are compared by normalised correlation: 0.6 and more is a recording of that kind,
silence or another sound gives under 0.3. LSW2's take of a step matches LSW1's first take at 0.95 to 0.98, so between those two only
the lead of one over the other tells (0.008 and more). It reports the recording, its level, and how far it stands above everything else.
`music()` names the .at3 playing and the second it is at. `solo()` silences other effects, `mute_streams()` the music.

`check_steps_heard.py` uses it for #152. The build before the fix gives LSW2's take for about half the steps, at -24 to -18 dBFS in
the Diner, against -44 to -38 for LSW1's, and for 19 of the wading steps: WRONG. With the fix every step is LSW1's and heard: Jedi
in the Diner (title, and after leaving a level) and areas 199 and 246, a battle droid in the Diner (FS_DWalkS), and wading (the engine told
every floor is water: LSW1 has shallow water only in Maul_B). The steps are about 25 dB below the jump grunt, as in LSW1's own files
and sound list. `--deaf` makes one take silent: WRONG, as it should be.

### Characters' own sounds (#152)

R2-D2 and R4-P17 hovered in silence in the Diner. All sounds a character makes were compared with LSW1's files and program:
- **Lists lost on the way in.** LSW2's parser (0x19528c) drops the inherited `sfx_misc` list of a .txt that has `txt_file=` and
  no `sfx_misc` line of its own, and such a list is what loads the sounds. 16 characters had none: R2-D2, R4-P17, Jango
  Fett (jet pack), the Geonosian (wings), Grievous, his bodyguard, the super battle droid, the destroyer droid, Chewbacca, the Wookiee, Anakin as Vader,
  the gonk droid, C-3PO and Jar Jar. `inherit_misc` (lsw1_chars_install.py) writes the lines into their files. LSW2's own four (Bossk,
  Dengar, Sidious, Wicket) stay as LSW2 has them.
- **Played by LSW1's program, not by LSW2's** (`lsw1_steps.c`): Grievous' back flip, lunge and slam (GrievRollBack, GrievJumpSlam,
  GrievX2Slam; LSW1 0x26ce64), and the Kaadu's bark or growl every 1.5 to 3 s in Gungan_A (0x28caf8).
- **Asked for, never loaded:** the grapple's ZipUp, in memory everywhere in LSW1; `lsw1_obsfx_want` now loads it.
- **Given by kind in LSW1:** Amidala's hurt and death voice for three of Padme's outfits, DroidDie01 for vehicles marked big_vehicle
  (LSW2 played FallApart01; Explode1 for Slave I and the Wookiee flyer). `vehicle_sounds` writes them into the files; Slave I and the Wookiee flyer are LSW2's own entries, so
  `lsw1_moves.c` sets theirs in LSW1's levels, as for the gunship.
- **Silent in LSW1 too:** JJ_HowRude is commented out of its sound list, and C-3PO's TC_VLA, TC_VLN and TC_Ampu are not in it.

`check_chars_heard.py` takes over guests of the Diner and listens: the hover sound lasts as long as the button is held (1.2 s of 1.2), and every own sound
that comes up is in the recording. Not heard by it: Chewbacca's, the gonk droid's, Anakin's breathing and Grievous' back flip (loaded, but its moves do not bring
them up), ZipUp (loaded), and the hurt and death sounds given by kind (only their entries are checked).

Not covered: a real PSP's output, and how loud LSW1's music is against its effects on a PS2.

## Darth Vader B: Anakin stood inside the pot on the door pad (issue #173; 2026-12-22)
- **Report:** in L1Vader_B the AI Anakin stands inside one of the two breakable pots on the door pads.
- **What LSW1 means:** the pots `press_1` / `press_2` (Force records of type 25, broken by a sabre or a shot) stand on
  `pad1` / `pad2` and are solid (a platform each in the .ter, 0.4 wide, 0.8 high). `party.scp` sends Anakin to a pad
  (`GoToDoorTrigger`); stuck against a pot that still stands (`StuckTime > 0`) he goes into `SmashPot` (jump, `UseWeapon`).
- **Cause:** the pots' collision works on the PSP (it stops player 1). The port's `GoToDoorTrigger` (`lsw1_cmds.c`) places
  an AI on top of its pad once it is within 0.55 of it, because the PSP's movers stall at the foot of a raised pad. It did
  so through the pot. Inside, Anakin was hardly ever stuck, and the pots stayed whole.
- **Fix:** `pad_covered()`: no placing while a type-25 Force record that is not done has the pad's centre inside its box.
  He then walks against the pot, gets stuck and smashes it by LSW1's own script; after that he is placed as before.
  (Since #116 nobody is placed on a pad any more, so the check is gone: he walks against the pot by himself.)
- **Where:** of the 55 pads in LSW1's door triggers, 43 were checked against every solid object with a scene position; only
  these two have one on them. The other 12 are Kamino_C's floor dots (several objects each); no AI script there uses
  `GoToDoorTrigger`.
- **Test:** `check_pots_173.py`, 5 of 5: both pots stand at the start, Anakin is never inside a standing one, he goes into
  `SmashPot` and breaks it, stands on the pad, and with player 1 on the other pad the door opens. In that run he broke both
  pots himself. `control` (the check switched off; gone since #116): he was inside a standing pot and broke none. `check_vader_168.py`
  (the area played through, a restart included) still passes, 5 of 5.
  Negotiations_A's pads still work with the AI partner (`check_doortrig.py`). The same test in Retake_B fails with and
  without the fix (enemies push player 1 off his pad), so it says nothing here.
- **Free Play:** `check_pots_173.py freeplay` (5 of 5; there he walks to the pot as soon as the level is there, without an intro).
- Not compared with a PS2, not run on a real PSP.

## Ruin of the Jedi: the Force reached levers through the red fields (issue #167; 2026-12-22)
- **Report:** in the second-to-last area a Force lever works although a red force field stands in front of it; a button
  above it is there to turn the field off. The issue names Temple_B, which has no field: it is **Temple_C** (area 291, the
  archive). `laser_wall_2` / `_5` stand before the levers `switch_2` / `switch_5`; the pads `pad_laser_wall_2` / `_5` on
  the ledge above take them away for good. The levers' area also has `laser_wall_1` (a protocol-droid panel opens it).
- **LSW1:** the field blocks the Force. Its Force chooser casts a ray from the character to one candidate a frame
  (0x27f6f8-0x27f87c, ray 0x19ce50) and refuses the object if the ray meets anything but its own solid part. Objects can
  opt out: static +52 bit 0x80, the .for file's v0xe byte. The two levers do not; the wall panels beside them do.
- **Causes**, both in the port:
  1. The PSP has the same test (0x172368-0x172510, ray 0x65714, opt-out static +0xc bit 0x40 = flag byte 6), but the
     converter threw LSW1's byte away and set the PSP's by object type, as TT's own conversions mostly do: 3155 of the 3179
     records of types 5, 8, 9 and 11 opted out; LSW1 has 284 of them opt out (and 55 of other types, which now do too).
  2. The PSP's test is stricter about plain scenery. LSW1 only compares the platform the ray met (-1 = scenery) with the
     object's (-1 = no solid part of its own; for a pile, any of its pieces): an object without a solid part, such as a
     switch set into a wall, passes when the ray ends in the wall. The PSP refuses on every scenery hit. With cause 1 alone
     fixed, some objects could not be used from anywhere (Temple_B's `form1_a4` pile, Cruiser_B's `fan_switch`).
- **Fix:** `forcefile.py` takes flag byte 6 from LSW1's byte, for every record. `lsw1_forceray.c` (wrap at 0x1723e8, the
  chooser's ray) applies LSW1's comparison in LSW1's levels and the Diner: a scenery hit is no obstacle for an object, or a pile with a
  piece, that has no platform.
- **This is wider than the two levers:** the Force no longer reaches any object through a wall, a closed door or a field
  where LSW1 does not let it.
- **Red fields elsewhere:** what blocks is a platform in LSW1's .ter, which the port converts as it is.
  `field_rays.py` casts the engine's collision ray through each of them: 9 of 11 stop it (Temple_C 3, Negotiations_A 3,
  Negotiations_B, Kamino_C's r4fieldnull, Factory_G's laser). Two were open just after the level
  starts, with nobody near: Negotiations_A's `field_2b`, a separate fault fixed with #203 below, and Kamino_C's
  `jangofield_terr`, which LSW1's level.scp opens too (field_2b's platform moves from y 1.94 to 4.51 within 20 frames; the ray through
  jangofield_terr is stopped at first and no longer a moment later). This fix touches neither doors nor collision.
  Other glowing fields in LSW1's files have no solid part there either (Kamino_A's minikit field, the glow layers in
  Kamino_C/E, Gunship's shields and lasers, Maul_F's red walls `laser_01_*` and `laser_door`).
- **Maul_E's four laser gates:** each stops the ray all over its middle until the Force has worked both of its pots, then lets it through
  (`check_gates_167.py`, 10 of 10). The partner starts on the second pot as soon as player 1 uses the first (jedi.scp) and lets go of it when
  player 1 is done; the pot then swings back, and the next use of it takes a little longer than a second.
- **Not changed:** the converter raises Force reaches under 3.0 to 3.0 (the levers' is 1.75-1.85 in LSW1); see the reach note.
- **Tests:**
  - `check_fields_167.py`: 12 of 12; with the old bit put back (`control`) 0 of 12.
  - `force_ray.py`: is there a spot around the object from which the engine lets it be chosen? It says "not refused from
    everywhere", not that a player can get to that spot. For a pile, one free piece is enough.
    - The areas where player 1 is a Jedi (48): 540 objects or piles free, none refused; about 86 could not be asked
      (hidden at the start, or not ready yet).
    - The Diner, with player 1 given the Force: 143 free, none refused. Its Force file is LSW1's too (`diner_install.py`;
      `lsw1_install.py` now writes it again for a Diner converted earlier).
    - Rescue_A/B/C/E and Jedi_B, with player 1 given the Force: 70 free, 11 not asked, one refused: Rescue_A's `bush2`. It
      stands in the solid tub `tub2`, and LSW1 has the test on for it too: it can be used once the tub is broken.
    - These were run before #182 was merged in; Temple_B/C, Cruiser_B/E, L1Vader_A and the Diner again after: none refused.
  - Not tested: a real PSP, a comparison with a PS2.

## The computer's Yoda walked about with his lightsabre out (issue #200; 2026-12-22)

- **Reported:** Dexter's Diner: should Yoda walk around with his lightsabre out or put away?
- **LSW1: put away, and he hovers.** The AI's button step (LSW1 0x2b9ddc..0x2ba0d4 = PSP 0x1b1d8c..) brings a weapon out for a
  fight or when a script asks (KeepWeaponOut), and presses the special button to put it away otherwise. Yoda (character 0xf)
  has no rule of his own there but one: with the sabre away the computer presses jump so that he hovers, and jump again once
  the sabre has to be out, is out or is on its way (0x2ba010). Not in Dooku_C (area 0x51, the Count Dooku fight).
- **Cause:** LSW2 replaced that with "its Yoda (5) and his ghost (222), in a party slot (+0x290 != -1) and not driven by a
  player, always have it out" (0x1b1ee8..0x1b1f1c). LSW1's Yoda behaves as 5 (+0xf64), so he got it, in the Diner and in
  LSW1's levels alike; the hovering was missing.
- **Fix:** `lsw1_yoda_ai` (src/lsw1_moves.c, hook 0x1b1f0c): no rule of his own, and LSW1's jump presses. LSW2's levels and the
  ghost keep LSW2's rule.
- **Also, for every character in the Diner:** having an opponent brings the weapon out everywhere but in the hub, where it
  takes attacking or the flag bit 0 of +0xdcc (LSW1 0x2b9e28: area 123; PSP 0x1b1df4: area 0xb0). The Diner is area 59 here, so the rule did not count:
  `lsw1_crowd_weapon` (src/lsw1_crowd.c, hook 0x1b1df4), as #69 did for the opponent scan.
- **Unchanged, as in LSW1:** guests strolling outside the Diner have their weapons out: party.scp's OutsideUpdate runs
  KeepWeaponOut, and without a word after it that means TRUE in both games (LSW1 0x2cd170, PSP 0x1c4500).
- **Test:** `build/test/check_yoda_200.py diner|level`: player 1 takes over Yoda, then the partner, which leaves Yoda to the
  computer; 216 samples while the player walks and stands. Before: sabre out in 216, hovering in 0, in the Diner and in
  Kashyyyk_A. After: out in 0, hovering in 216, in both. An opponent alone draws it in Kashyyyk_A and not in the Diner
  (without the second hook it does). KeepWeaponOut set by hand: drawn and no hovering; cleared: away and hovering again.
  check_diner_182.py lands him first now: he already hovers when he is taken over.
- **Dooku_C:** `check_yoda_200.py dooku`: party.scp keeps Yoda inactive there until the message `ActivateYoda`, so the test sets
  it, takes Count Dooku out of play and lets the computer drive Yoda: sabre away in 216 samples of 216, hovering in 0. With the
  exception's area number changed in memory he starts to hover (the control).

## Darth Maul stopped on the platforms and never jumped on (issue #129; 2026-12-22)
- **Report:** L1Maul_B (area 305), the platform chase: Maul stays at (5.97, 2.06, 0.32) in state RunAway4 for good. The
  issue takes his walk to MAUL6 as finished and `BigJumpToLocator "name=Maul7"` as the stuck command.
- **Cause:** the walk is the stuck command. `GoToLocator` ends when the squared 3D distance to the locator is small enough:
  PSP (0xd3a34-0xd3a8c) under (0.1 + range + the frame's step)^2, LSW1 (0x206988) under range^2, or 0.05 (0.224 away) when
  the script gives no goal range. Maul's lines give none, and the floor at MAUL6 is 0.105 above the locator (2.055 against 1.95): standing
  exactly over it he was never "there", so the jump was never asked for. The jump command works the same way in both games.
- **Not fixed by earlier work:** #117 (Maul) and #182 (skipped jump animations) do not touch this test; with
  both in and this fix switched off he still stops there.
- **Fix:** `lsw1_arrive.c` (wraps of the two distance calls in `GoToLocator`): in LSW1's levels and the Diner a walk
  within LSW1's distance counts as arrived; the PSP's own test stays as well.
- **Where he is measured from, the second half of the cause:** the PSP moves a character far from the camera in full only every
  few frames (0x13a7f8-0x13a94c). In between it is drawn ahead along its velocity, and 0x13a990-0x13a9bc puts it back at its real
  place (+0xf54) before the next full step. The AI runs right after that (0x13a9dc -> 0x1b10ec) but reads the position in the AI
  packet (+0x130, character +0x3e8), still the one drawn ahead. Maul, really 0.16 to 0.2 from MAUL6 at every pass, was measured
  at 0.5: with the distance alone corrected he still paced around MAUL6 for good in about half of the runs. LSW1 moves
  every character every frame.
  - LSW1's tests in `lsw1_arrive.c` take x and z from the character itself, and the height from the packet (at the feet in both games).
  - `l1ar_bigjump_pre` (wrap of 0x1bc260): a character sent on a `BigJumpToLocator` is moved in full every frame from then
    on (+0xdd4 bit 2; its one reader is the update rate at 0x13a82c, and an LSW2 script command sets it). In LSW1's scripts
    these are Maul, the Jedi, Dooku, Palpatine, Grievous and the party in Retake_E/G, never a crowd.
  - Tried and dropped: giving the packet the real place before the AI runs. Maul then walked off the platforms in four runs of four.
- **Wider effect:** a `GoToLocator` there ends as soon as LSW1's would, with or without a goal range: up to 0.12 earlier near the
  camera, up to one full step more for a character far from it. It never ends later than before.
- **`GoToOrigin`, the same kind of fault:** LSW1 measures on the ground plan only (0x205e88-0x205ea0), the PSP in 3D unless
  the script says `xz_rangecheck` (0xd1244-0xd12b0), which no LSW1 script does: an origin more than about 0.3 above or below
  the floor was never reached. `l1ar_origin_post` (wrap of 0xd1284) lets LSW1's test count too.
- **Tests:** `check_maul_129.py` (player 1 catches up with Maul at each wait, he runs his own script): all 10 checks in 8 runs of 9, the
  ninth missing one sample of a very short wait; the approach counts as well since, 3 of 3: he goes through
  his whole script, jumps from MAUL6 to MAUL7 and on to MAUL8, and ends at MAUL10. `control` (the PSP's behaviour alone): in most runs he stops
  in RunAway4 at (5.97, 2.06, 0.32), the position in the report.
  - `check_origin_129.py` (Kashyyyk_C, a commander's origin raised by 0.6): 3 of 3, the command ends at the second pass;
    `control`: still going after 30 passes.
  - The Diner, with the first version of the fix (no goal ranges, measured from the packet), ten minutes with the rule on and with it off: the waitress WA-7 was served at the counter 8 and 11 times (she
    picks tables or the counter at random), with about 9 s to get to her spot each time in both. Her script sends her back
    to it while she is more than 0.1 away, so a wider arrival could have kept her walking on the spot: it did not. The
    guests' script has the same loop; no guest walked to the counter in these runs.
  - `check_vader_168.py` (Anakin's walks): 5 of 5.
- Not tested: a real PSP, a comparison with a PS2.

## Red fields and a droid door that opened by themselves (issue #203; 2026-12-22)
- **What was wrong:** with nobody near, these were open as the area started: Negotiations_A's red field `field2` (opened by a
  floor pad), Kamino_C's three red fields of `r4_door4` (astromech panel; the solid `r4fieldnull` behind them stayed), Factory_B's
  droid door `r2_door_06`, and Factory_A's `door_1`, which level.scp locks until the enemies are beaten (NumBaddies 0).
- **Cause:** LSW1's scene stores these pieces with the play flag (IABL +0x50 bit 0). LSW1's obstacle reset (0x292280) clears it,
  with 0x8 and 0x10, on every piece of a door. The PSP's reset (0x1e8848) clears it too, but its level start (0x188880 ->
  0x187e10, at 0x188030-0x188060) sets it again on each piece whose scene record had it; LSW1 has no such step.
- **Fix:** `gen_disp.door_loop_fix` clears 0x1 along with 0x8 and 0x10. Eight doors (ten pieces) have it: the four
  above, Maul_D's `r2_door_01`, `r2_door_02` and `pad1`, and Factory_B's `door_1`. Opening or closing a door sets it.
- **Before the fix** `check_door_start.py` found `field2`, `r4_door4`, `r2_door_06` and Factory_A's `door_1` open.
- **Not a fault:** Kamino_C's `jangofield01` is open at the start in LSW1 too: level.scp opens it, jangofett.scp shuts it.
- **Test:** `check_door_start.py`. Not tested: a real PSP, a comparison with a PS2.

## The clone walker's hit points (issue #204; 2026-12-22)
- LSW1's clone walker (Kashyyyk_B and _D) has `hit_points=10`, LSW2's entry 5, and a hit takes the same off in both games
  (LSW1 0x25bcc0, PSP 0x137694). `lsw1_moves_side` sets 10 in LSW1's levels and 5 in LSW2's (parameters +0xf4).
- Other shared characters whose values differ (jawa, imperialofficer, speeder_land, wookieflyer, slave1) are no enemies or
  playable characters in LSW1's levels.
- **Test:** `check_walker_165.py` (the #204 lines). Not tested: a real PSP.

## Gadgets that ran before their trigger, chain or delay (issue #205; 2026-12-22)
- **What was wrong:** the same fault as the doors of #203, on `type=gadget` obstacles. With nobody near, as the area started:
  - Factory_D: `pot_fall1` (chain 2 step 1, waits for both pot shots) fell again and again.
  - Vader_A: `wobble_10_1`, one of eight plates (`start_wait=13.8`), fell at once. The gadget then counted as played, so the
    other seven never fell.
  - Kamino_C: `set1` (first step of the colour puzzle) was over before a tile was touched. With the flag set again (the test's
    `control`), the puzzle stays at step 1 with both tiles down.
  - Grievous_A: `catch2` and `blast_3_b_col1` stood at their end frames. #160 plays such a gadget when its triggers are done;
    they now wait at frame 1, where the engine plays them itself. The #160 rule stays for any other.
- **LSW1:** its obstacle reset clears the play flag (IABL +0x50 bit 0) on gadget pieces too (0x292370); its counterpart of the PSP's
  0x187e10 (0x292860) does not set it. Moving a chain on (0x291c70) only shows the next step. The start is 0x2948b0: from the gadget
  update for `auto_start` once the step is shown (0x294e50; with `start_wait`, when the delay is over, 0x294e20), for triggers (0x2951a0), or from the level's code.
- **Fix:** `gen_disp.gadget_wait_fix` clears the bit on the pieces of gadgets that wait: 36 pieces in seven areas (Kamino_C, Factory_D,
  Jedi_B, Gunship_A, Grievous_A, Temple_B, Vader_A). A gadget with `auto_start` and no `start_wait` keeps it: it plays as
  soon as it is shown in both games. LSW2's levels are not built by this tool. For Jedi_B's ten mines and Temple_B's six ball
  pieces nothing changes in play: their flag was already clear once the area was up (seen in memory; the PSP skips Force objects of
  type 25 / 26, as the mines are).
- **Test:** `check_gadget_wait.py <area>`: passes in Kamino_C, Factory_D, Grievous_A, Vader_A, Jedi_B and Gunship_A; `control`
  fails in Kamino_C, Factory_D, Grievous_A, Gunship_A and Vader_A
  (Gunship_A by the flag alone: its walls are hidden and do not move yet). Jedi_B is a check that a mine's last step still plays, not of the fix.
- Not tested: a real PSP, a comparison with a PS2, Gunship_A's walls being started in play.

## Depth lifts: what lies close over something else (issues #89, #212; also #56, #57, #101, #115, #150)
- **Seen:** signs, lamps, doors in their frames and moving parts that show through what is in front of them, or are hidden by what
  is behind them.
- **Cause:** the PS2 keeps 24 bits of depth, the PSP 16. Ten units from the camera one step is 3 mm (near clip 0.5) to 15 mm (0.1).
  Until 0.7.3 whole parts were ranked and drawn 16 depth steps and more nearer, at any distance: a quarter of a metre at ten units
  with near clip 0.1. That mended the pair it was meant for and pulled the part through others. Following the animation, drawing
  bits again and cutting parts in two (0.7.3) made it less, not gone.
- **Now** `LSW1-PSP/tools/lifts.py` gives a surface a *lift* of 0 to 7: n + 8 n (near / 0.5) / d steps nearer at distance d. Close by
  that covers the PSP's rounding of screen places; far off hardly more than the one step is left that decides who is in front.
  In the mesh's own GE list: viewport Z scale (0x44) = -(32768 + 8 n), centre (0x47) = 32767 + 9 n, the engine's values after it.
  Two or three such commands go into one of the clipper's three-word slots (0x3ea24 reads a list slot by slot). Meshes with the same corners
  share them (`emit.share_corners`); the distance back to them must stay below 1 MB, the engine's way of noting it (0x42eb0) has 20 bits.
  - A part has one lift as long as that will do, else one for each side (0x1d culling, 0x9b front face; everything else is drawn
    two-sided as before), else one for each of its triangles. An animated part has them for each of its poses.
  - Where two surfaces cross, one lift for each cannot serve: the piece of the front one is drawn a second time over the other
    (a *cover*). Same corners, material and place. A see-through part's cover writes its depth first and the rest of the part is drawn after
    it, so that no place is blended twice.
  - A see-through part that writes no depth (glass) is not drawn twice but taken apart: polygons beside each other, each with its lift, take the
    triangle's place (`Plan.tiles()`; those with the same lift are joined, and each has a corner wherever a neighbour has one, so that
    nothing opens between them; the next triangle of the pane too). Only where neither it nor what is behind it ever moves. The shine copies of a
    part (0x81, 0x83) follow the part itself.
- **How they are found** (`LSW1-PSP/tools/liftlab.py`, `tools/make_lifts.py`): the lifts that leave the least wrong are worked out from the
  geometry, then the scene is looked at from around every object, 3 to 10 units away, in the poses of what moves, once with the PSP's
  depth and once with exact depth. What is wrong in a picture goes back into the next solution, until three looks in a row (up to eight in small scenes) from
  directions not used before find nothing over 25 cm² and no line over 100 cm² (more where a part has more poses than these looks
  show). Smaller places are worked on in the first half of the looks; what is left of them then stays. A table says how many
  such looks there were at the end; without them it is "not finished" and is worked out again.
  - `LIFTS_GUARD` makes the limits smaller while tables are worked out: what is just below from one direction is just above from another. With 80 % Retake_D came to no end
    (every second new direction showed something between 80 and 100 %), so it is 1.
  - Directions in which a check found something are taken in (`LIFTS_ALSO`), and the next check looks from one that was not used before (`FRESH`).
  - The solution (`lsw_lift_solve`): a lift is moved along with the neighbours that would lose by it, then, as a minimum cut, the
    set of lifts for which going up or down together gains most (`lift_jump`), until nothing is gained.
  - That solution is asked for once, after the first look. Asked again for a few places left, it moves much else and something new goes wrong for
    each that is put right: it never comes to an end. So from the second look on (`Lab.mend`) every place is mended by itself, what reaches least far first:
    a strip of a cover along where the two meet, a small patch, a cover cut back where another surface is in front of it, a lift up or down for this
    triangle, larger covers. The first of these is kept that helps where it was seen and makes nothing worse that it reaches, neither at places that were
    ever wrong nor from about ten other directions. It has to take a quarter of what shows there, or be the best of those that take less (else a small patch on a gap of
    square metres goes on without end), and all known pictures together have to show fewer places than before; one for one only when nothing else helps, three times a pass.
  - Several surfaces close behind each other (`Lab.along`): what puts the middle one before the last lets it show through the first. So the next one goes up as well, and the next
    (or down, where the highest lift is reached), or the covers in the way are cut to fit, wherever it is known to be seen, up to twelve in a row. Such a chain is given up
    from the fifth on when it makes more wrong than it had.
  - It aims at 70 % of what counts for a place, at half for a line (35 % from the 20th pass on): one just below the limit is above it from the next direction. Parts that are found wrong a second time
    get the strip along the whole edge first. The same place is looked at in the poses next to it, and at objects that stand to each other in the same way.
  - A picture that showed something wrong is kept with its direction and distance, and how far from its middle that was: only those are drawn again.
  - What stays in conflict then is two or three surfaces that cross within a step (a leaf through a wall with a panel 10 mm before it). Both of two
    such surfaces get their cover, so that neither has to be high: a high lift reaches through what stands far in front, and costs accordingly.
  - Where a surface stays in front of another one that it is behind of, and a cover does not help either (a pane that stands through a ledge: seen from
    before it the ledge has to win, from behind it the pane), the surface is up for the sake of something else: what it has to be in front of. It gets
    covers over that instead and can itself stay low (`held()`).
  - A part that stands at several places shares its lifts, until a picture shows one of them wrong: that one gets its own.
  - Force lights are looked at with the lit partner in their place as well (#101).
  - The steps of a level's chains (`chain=`, LSW1 0x291ea0, PSP 0x188c9c) are never there together, so they need nothing over each
    other: `gen_disp.chain_steps`.
  - **As few different lifts as the pictures allow** (`Lab.simpler`), once nothing is wrong any more. What costs time on the PSP is not the covers (5 to 9 % of the triangles drawn)
    but what differs: a triangle with another lift on each side is drawn twice, each change of lift begins a new strip, and a lift that follows an animation is looked at every
    frame (Kashyyyk_D: 14,088 of them). So both sides, all poses and short stretches of a strip get one lift, first all at once; then known pictures and new directions are compared
    with how it was before, and where more shows than before (from a fifth of what counts, lines too) the triangle and the stretch around it go back a step. It ends after four new
    looks in a row without a difference, or 100. Then the places are mended as before, with at least eight clean looks at the end. The areas in `make_lifts.DEAR`, the dearest to draw, need a table made with it; the others have theirs from before.
- **Kept with the source:** `tools/release_data/lifts/<area>.lifts`, a table for each scene with a fingerprint of what it was made from. A build
  only reads them, so it no longer spends its time on this. A scene whose table is missing or out of date is made with roughly worked out lifts,
  and the build ends its list of scenes with a NOTE that names it; `tools/make_lifts.py --check` lists what is missing, out of date or not finished, and packaging a Setup refuses such tables. After a change to the scene
  converter or a near clip: `tools/make_lifts.py [area ...]`.
- **Near clip** (`lsw1_install.PSP_NEARCLIP`): the bigger, the smaller a depth step, but what stands right before the camera is cut away. Each play
  area has the biggest of 0.5, 0.3 and 0.15 (the engine's own; Vader_C 0.25), or LSW1's own where that is above 0.1 (the podrace 0.121, Gunship_A 0.35, Kashyyyk_A 0.3, Dogfight_A 0.5), that cuts nothing its cameras see: not in play (`check_near_view_212.py`), and
  not in its cutscenes, where a face can be 0.2 from the camera (Maul_F's ending, the podrace's "out of time"). The Diner has 0.1. Before, nearly all
  had 0.5. The lifts are worked out for the area's near clip and stay right for a bigger one, not for a smaller one. The PSP engine reads only the first settings block of an area's .txt (0x197d38)
  and does not know `cut_scene_only`, so an area has one near clip, in its cutscenes as well. Only a cutscene whose own .txt names one goes before it (four intros, 0.1).
- **Poses, exactly.** The engine makes an animated instance's matrix at 0x1c184 (channel values 0x1a7b8, 0x1c3c4), read
  from its code and compared with the matrices in memory (`build/test/check_anim_pose.py`):
  Z * diag(scale) * Rx * Ry * Rz * Z for row vectors, Z = diag(1, 1, -1); position = the instance's + (x, y, **-z**). A channel
  is a cubic Hermite curve over keys (time, 1/dt, slope, value); flag byte +0xc: bit 0 stepped, bit 1 nearest key; a node holds
  32 frames, node = (int(t) - 1) >> 5. `LSW1-PSP/tools/animpose.py` has it.
- **In the game:** the scene's DISP chunk ends with a table 'ZSTP': per part that changes its lift the place of its two commands, the IABL
  record and [(from frame, lift)]. `lsw1_zsteps` (src/lsw1_zsteps.c, hook 0x31c30, the end of the scene's animation step 0x316cc) notes the
  scene, and `lsw1_zsteps_go` puts in the commands for the frame just decoded (+0x58) once the GE has finished the frame before (behind
  the wait 0x2f3e8 in the frame's end). In between the GE still reads these lists. The order in every frame: matrices made (0x316cc),
  copied into the frame's own list (0xfcb4), wait, list sent. Scenes without the table, LSW2's among them, are left alone.
- **Result**
  - *Picture* (`check_lifts_212.py`, limits 25 cm² for a place, 100 cm² for a line): all 114 scenes from four directions, 456 looks: 10 show something, in 10 scenes, each one or two
    places or lines (the largest place 46.5 cm², Kamino_E; the longest line 140 cm², Rescue_C). The 18 areas in
    `DEAR` from 12 directions used for nothing (216 looks): 28 show something, 4 places and 30 lines; with the tables before `simpler()` 44, 17 places and 39 lines. So a new direction finds something in
    7 to 13 of a hundred looks, mostly a line one pixel wide at ten units. Zero from everywhere is not reached, and going on does not come to an end.
  - *Before:* a count of 64 of the scenes at an earlier state gave 5,179 places and 1,641 lines, seen from all around every object. It is not the same count as the one above.
  - *Cost* (emulator, the dearest of up to six places in each of 58 play areas): draws are 1.33 times those before the lifts in the median, 2.76 times in the worst area (Dooku_C, 14,801). Kashyyyk_D 66,365 (30,480 before), Retake_D 45,565 (33,933),
    Gunship_A 34,662 (31,976); 8 areas are above 25,700, the most found in LSW2's own levels, 3 before. Gungan_A, Maul_A and Bonus_A gave no answer. How fast a PSP draws that is not measured.
  - **Known to be left:** Jedi_Intro, two parts that slide past each other as they move, 27 to 29 cm² where it shows (from none of the four directions above). Nothing `mend` has puts it right. It is named in
    `make_lifts.LEFT` with a number for this very table, and `--check` says so each time; any other table with something left is not finished.
- **Test:** `build/test/check_lifts_212.py [area ...]` (no emulator) looks at the finished parts, as they go into the scene file, from directions the
  lifts were not made with, and reads every mesh that is drawn in pieces back from its GE commands. `check_lifts_game_212.py [area ...]` (emulator,
  memory and GE frame dumps): the two commands arrive, and follow each animation through each of its steps.
- The scenes of the four vehicles that appear in several areas have a .txt without a near clip. The build makes them for 0.1, so their tables have to be as well (`scene_near`).
- Not run: a real PSP.

## Allies walk onto the door pads by themselves (issue #116; 2026-12-22)
- **What was wrong:** the port's `GoToDoorTrigger` (`lsw1_cmds.c`) put an AI on top of its pad from 0.55 away, pulled it back to
  the centre while the pad was down, and sent it in a straight line, off the nav route, after 1.5 s without progress. LSW1 does
  none of this: its AI walks.
- **Cause:** the goal range. LSW1 (0x2be4a0) calls the mover with goal range 0 (0x2be770-0x2be784); the port passed 0.2. The
  mover stands still inside it (LSW1 0x2113c4-0x2113f4, PSP 0xdb004-0xdb05c), and the pads reach 0.1 to 0.2 (`range=`): the AIs
  stopped at the edge, which looked like movers that cannot step up onto a pad.
- **A second one:** an ally does not start a jump to a node somebody else holds (LSW1 0x2bbd90-0x2bbdd8, PSP 0x1b35f8-0x1b3668). The
  port looked its pad up with the PSP's nav locator (0x1f58dc) on every call, and that locator also marks the node it finds as
  held (0xd7288, 0xd7840; graph +0x58). So the ally held the node in front of its own pad against itself: in Kashyyyk_D, with player 1 on
  `mini_pad_1`, it stood below the dais for good. LSW1's locator (0x20f038, 0x20e6d8) does not write that map.
- **Fix:** goal range 0 to the pad's centre (gizmo +0x10), and the action rewritten after 0x2be4a0: its wait time counts with the
  script's own time step, a pad lost to somebody else is searched again on the next call, the pad is looked up until it is located
  and the record kept, nobody walks before that, and once the door is open and the wait time over the action does nothing more.
  Looking up a bare position leaves the map of held nodes alone (`l1_nav_occ`; the search for silver studs in `lsw1_cmds2.c` too).
  The lookup goes step by step as in LSW1 (after 0.7.4): it begins at the ally's own place on the path graph (0x2be6a4-0x2be71c), and
  0x20f038 with n = 1 tries that link, the links of its two ends, and those of one more node on each call; the ally sets off on the call
  after the one that finds the pad. `l1_nav_start` and `l1_nav_locate1`, from the search for silver studs, do the same with the PSP's own
  routine (0xd79e4); its locator for a bare position (0x1f58dc, all nodes at once) let allies set off up to a second earlier (53 calls
  in Negotiations_A). The nearest pad is chosen on the ground plan (LSW1 0x10a7f0, PSP 0xb350), no longer in 3D.
  The placing, the pull-back, the straight line, `player_on()` and #173's `pad_covered()` are gone.
- **A Wookiee who never came (after 0.7.4):** Kashyyyk_A's door has five pads for the two players and the three freed Wookiees. The one
  from the cage beyond the gap (16.32, 1.59, -6.89) takes a zip line, and in most runs he rode past its upper end and back for ever, so the
  door stayed shut. The PSP always moves the players'
  party in full, but a character the level spawned (+0x208 bit 10) only every tenth frame while it is not drawn, near or far, and by its
  distance when it is (0x13a7f8-0x13a94c, see #129). A zip line lets go within 0.1 of its end (0x1796f0-0x17971c, LSW1
  0x275dcc-0x275dec), and at 2 units a second a step was 0.33. LSW1 moves everyone every frame. `l1ar_rate` (`lsw1_arrive.c`, hook
  0x13a958) does so in LSW1's levels and the Diner for whoever is on a zip line or in the air (+0xd7d = 0x11, 0), and for whoever is on a path that
  asks for a jump, glide, zip line, hatch or hover tube (link +0 or +4, by direction). The rest, crowds above all, keep the
  PSP's rate. Cost: about 0.024 ms a frame for each character moved in full (Kashyyyk_A, 30 characters instead of 8: 1.1 ms instead
  of 0.6 from 0x13a7b4 to 0x13b274; emulator, not measured on a real PSP). At the start of Kashyyyk_A, Kamino_E, Factory_F and Retake_A the rule moves nobody
  more often; how many it acts on during play was not counted.
- **Who stands on a pad:** LSW1's contact scan (0x294118) takes the nearest character that may open doors, from 0.9 of the pad's
  range, and lets go beyond 1.1. The PSP names him only once the pad is fully down; `pad_who()` looks him up with the same two
  distances until then, so two AIs do not take one pad.
- **Allies that still wait:** level.scp blocks nav links until a puzzle is done (`CnxController ... off_flag=BLOCK`: Retake_E `flap1`,
  `zipup_target1` and the lift; Kashyyyk_D `form_lift_a1`; Maul_D's button platform). That is LSW1's; the straight line ignored it.
- **Test:** `check_doors_116.py AREA`, eight doors. Player 1 stands on one pad before the allies come. The allies press the other pads (read
  from the port's record of the frame in which the trigger fires, `l1dt_fired`), nobody jumps near them, the door opens, and
  player 1 is not pushed off until 3 seconds later. A pad on the ally's own or a neighbouring path is found on the first call. The test sets up what the scripts want first and starts the party near
  the pads, without enemies (Kashyyyk_A's Wookiees come from their cages by themselves, about 50 seconds). All pass: Retake_B, Retake_E
  and Kashyyyk_A 2 of 2, Kashyyyk_D with player 1 on either pad, Negotiations_A, Negotiations_C (`gate_door`, `mini_door`) and Maul_D
  once each. Controls that must fail, and do: the old range (`short`) in Retake_B and Retake_E, the mark (`mark`) in Kashyyyk_D;
  the PSP's rate (`rate`) in Kashyyyk_A fails in most runs, and with the fix it passes 5 of 5;
  a search that begins at the start of the graph (`zero`) in Negotiations_C.
  In one run with an earlier version of the test a clone fell off the ledge beside Retake_E's pads, soon after five
  allies had been set down close together, and that door stayed shut; not seen in the other runs there.
  `check_pots_173.py` (3 of 3), `check_vader_168.py` and `check_doortrig.py` pass on the same build. The pot test now also takes the jump
  as proof of `SmashPot`: the state lasts one frame, and reading the memory missed it now and then.
- **Enemies too:** Negotiations_C's two droidekas open their own gate with the same action. `check_droidekas_116.py`: they roll to a pad
  each in about 2.3 seconds, the gate opens, they come through and it shuts again.
- **The placing in the test** has to take the ally off its nav link completely: link 0 (packet +0x140) and the "on a link" flag off (+0x14a
  bit 0), as the engine's locator does (0xd79e4). With the flag left on, 0x139638 reads through the empty link and the game stops
  (Retake_B and Kashyyyk_D, now and then). The engine clears the flag before both calls that empty the link.
- Not tested: a real PSP, a comparison with a PS2, Free Play, two players, the areas played through from their start.

## The right stick moves the camera (issue #174; 2026-12-23)
- **As in LSW2 on the PS2:** the right stick turns the camera by up to 15 degrees sideways and 10 up / down, times the level's
  `cam_look_rot_mul_x` / `_y` (1.0 in every area looked at), and eases there and back. LSW1 on the PS2 has no such thing; here it
  works in LSW1's levels too, as one game.
- **Cause:** the PSP game still has all of it (0x106204, called from the camera update 0x107ac8 at 0x10a818; PS2 0x259420; limits at
  0x25c218 / 0x25c21c). But its pad reader (0x43c74) always writes "middle" to the right stick (pad +0x90 / +0x91).
- **Fix:** `lsw1_rstick` (src/lsw1_rstick.c, after the pad reader at 0x441c8) puts the stick there, from bytes 10 / 11 of the pad data.
  - PS Vita: Adrenaline writes the right stick there in every sample (`sceCompatWriteSharedCtrlPatched`), and an ordinary program
    gets it: the GTA patch in https://github.com/TheOfficialFloW/RemasteredControls only makes the game load those two bytes
    from its own pad data. Those plugins are needed for games that do not look at the bytes; this one does.
  - PPSSPP: the same bytes. Its default mapping has the right stick since 2.0 (not for the Shield and MOQI I7S pads); settings kept from 1.20 or older do not (README).
  - PSP: its driver writes 0 to both. Until a byte is not 0 the stick counts as missing and stays in the middle.
- **Dead zone:** the PS2's own (0x180960 with 42, 0x60, 0x38, set at 0x247148): under 42 of 128 nothing, and a stick let go that
  swings past the middle does not count.
- **Two players:** the camera takes the mean of the players' sticks, as on the PS2; the ad-hoc play sends the whole pad.
- **Scenes** that hold the camera do not run this code: the stick does nothing until they are over.
- **Test:** `check_rstick_174.py AREA`: 11/11 in the Cantina (176), the Diner (59), Negotiations_A (199), Kashyyyk_A (282), Vader_B (317),
  LSW2's areas 23 and 54, a podrace (226) and a gunship (265): 15 / 10 degrees the right way and back, nothing in the dead zone
  or without a stick. 54, 265 and 282 ran an earlier version of the test, which did not check the direction.
- **Two players**, `coop_rstick_174.py`, two headless emulators on macOS through PPSSPP's relay server: either stick alone 7.5 degrees, both
  15, one each way 0, let go 0, the same on both consoles, and the session stays healthy.
- **Other readers of the right stick:** 0x1d7f70 makes direction bits of it (0x36d080 +0x18 / +0x1c / +0x20) that nothing was found to read;
  the free cameras 0xa65c4 and 0xa6bdc, called through 0xa6f94 by what look like the engine's built-in editors ("Grass Editor", "Object
  Editor"). Not checked whether the released game can open those.
- Not tested: a real PS Vita, a real PSP, a controller in PPSSPP's own window (the stick was set through its debugger).

## The Wireless Lobby's messages (issue #209; 2026-12-23)

- **Texts by id:** `0x36ef68` is the table text id -> string, so the lobby draw 0x10dfc0's variables are ids: `DAT_00370708` =
  1512 and so on. That settles which text each state (0x3acdf8 +0x20) shows; `work/bh_map/adhoc_hang.md` had to guess and
  had it wrong: "Accessing network..." is the **host waiting for a player**, not the connection being made.

| State | LSW2 | Now |
|---|---|---|
| 0 joining the ad-hoc network | 1508 Connecting to network... | the same |
| 1 hosting | 1512 Accessing network... | 360 Waiting for a player to join... |
| 2 list, no game found | (nothing) | 361 Searching for games... |
| 2 list, join under way (0x25d1a4) | (nothing) | 1510 Connecting to host... (in LSW2's files, never shown) |
| 1 or 2, the ad-hoc layer reports the network lost | as if nothing had happened | 1509 Connection to network lost |
| 3 host, a player joined | 1513 Communicating with network... | 362 A player joined. Starting the game... |
| 4 client, accepted | 1513 Communicating with network... | 363 Connected to host. Starting the game... |
| 5, error 1 / 2 / 3 | 1518 WLAN switch off / 1517 Connect to network failed / 1528 Connection to other player lost. | the same |
| 5, error 4 | 1515 You have been rejected from the host | 364 Could not join the game. |
| 5, error 5 | 1509 Connection to network lost | 365 Connection lost: the system entered sleep mode. |

- **Error 4** is one code for three things: the host refused (message 5, 0xeff98), it left during the join, or it did not
  answer for about 10 s (0x2075f0, 0xee580). The text is true for all of them. **Error 5** is only raised by the power
  callback 0x4d57c.
- **Lost network:** the game notices it only by an ad-hoc error event (0x54ff0). When PPSSPP loses its ad-hoc server without
  an event (`work/bh_map/adhoc_hang.md`), `lsw1_netcheck_pre` finds out: see the next section.
- **Code:** `src/lsw1_netmsg.c` changes the string of five draw calls and draws one line on the list screen. No game message
  changes, so consoles with and without it play together.
- **Texts:** `src/text_netmsg.json`, in the six languages that have LSW2's network texts (English, French, Spanish, German, Italian,
  Danish), with the words LSW2 uses in each. LSW2's own strings are unchanged.
- **The other network text**, 1523 "Please wait - the host is saving progress." (0x10e680), says what happens and stays.
- A console that waits for the other one in the middle of a level: see the next section.
- LSW2's own: "Create Game" can still be chosen while a join is under way; the join's timer then ends the new game too.
- **Test:** `build/test/check_netmsg_209.py GAME_DIR one|two`, from the strings the game hands to its text draw. Real, with two
  emulators: hosting, searching, a join without an answer, a join, the start, the host gone. Only set in memory: WLAN off, no
  network, network lost, sleep mode. Not run: a host that refuses, a real PSP.

## A lost ad-hoc server, and waiting for the other console in a level (follow-up to #209; 2026-12-23)

- **PPSSPP loses its ad-hoc server** (the host's PC ran it, or the connection dropped): the game gets no event, and
  sceNetAdhocctlGetState goes on answering "connected" (v1.20.4: only a new login resets it, and only a connect or scan from the
  disconnected state asks for one). So the lobby waited or searched for ever. Nothing the game can read tells; only joining
  again does.
- **Fix** (`lsw1_netcheck_pre`, in the lobby's update 0x10dca0): with nobody to interrupt (a list without games, or hosting
  without a request to join) the lobby leaves the network and joins it again, every 30 s, and at once when the last game of the
  list goes. The hook makes the calls itself (0x551cc, 0x55138) and the session stays "in network 1" (+0x28) all the time.
  - Not through 0x207164 with +0x28 = 0, the first try: a join accepted in that second is lost, because message 9 (0x208490)
    is then ignored, and both consoles stay in the lobby.
  - Server alive: about 2 s; hosting or list, the socket and the texts stay. A game being hosted stays in the other console's
    list (it expires after 10 s without an advert), and joining works during the check.
  - PPSSPP makes no PDP socket between its disconnect and the next connect. Create Game or Back in that moment opens one
    (0xee068) and gets -1; the hook opens it again once the network is back.
  - Server gone: error 2 with 1509 "Connection to network lost" after several tries, see issue #215 below. Without an earlier connection
    error 2 keeps LSW2's 1517.
  - PPSSPP only ("kemulator:" devctl 3). On a PSP the state is true, and joining takes seconds.
- **Waiting in a level:** the co-op main loop 0xf58e0 sends its input and waits for the other one's before it goes on, up to
  20 s (net_fix.c N6), and draws nothing. After 1.5 s `net_waiting` (called by the wait's sleep, net_sleep_watch) puts 366
  "Waiting for the other player..." on the standing picture. It is one section with only the text through the engine's frame
  end 0x2f384, without 0x8a3c around it: the frame time and the frame counters do not change.
  - 0x2f384 shows the picture drawn before it and draws the next: the first call draws the text onto the last frame, the second
    shows it. When the game goes on it stays for one frame more.
  - The barriers at a level's start (0x208034) and the save block at a join show it too since issue #215.
- **Timers:** net_fix.c N3 and N6 started with `now | 1`. In an even millisecond that start lies in the future, and a second
  look in the same millisecond counted as 49 days: the time-out fired at once. Now `now ? now : 1` (by reading, not seen).
- **Test:** `build/test/check_netwait.py GAME_DIR wait|alive|joinN|create|back|leave|host|list`, two emulators, every case
  caused for real: one CPU halted; the server alive over three checks in a row on the list and hosting; a join N s into a
  check; Create Game, Back and leaving during one; the server closed while hosting and on the list. After each game start both
  players walk, and both consoles have them at the same places.

## A faster build with the same bytes (issue #82; 2026-12-23)
- **Where the time went** (profiles of the unchanged build): the tone search of the ATRAC3plus encoder, and Python loops over single
  triangles in the scene converter: which surfaces lie on or closely in front of which, what can be seen from where, vertex normals. The
  Diner's scene alone took about 8 minutes, and was made twice.
- **`tools/fastlib/lswfast.c`**, loaded through `LSW1-PSP/tools/fastlib.py`: those loops in C. Each function does what the
  Python one does, no fused multiply-add; the outputs were compared, not only the code. `sum()` in Python 3.12 and newer carries the rounding error along, and `math.hypot` has its
  own method: both are rebuilt in C.
  The Python versions are still there and run when there is no library (`LSW_FASTLIB=0`).
- **Which surfaces are drawn nearer** (see "Depth lifts") is worked out before a release and kept with the source; a build only reads it.
  The functions for that (`lsw_lift_*`) are in the library too and have no Python version.
- **atracdenc:** libgha's tone search takes several samples at a time (`gha_kernel.h`; AVX2 is chosen while it runs, `ATRACDENC_SIMD=0`
  turns it off) and solves the three blocks of its matrix, which has nothing outside them, instead of the whole. The frame packer
  counts a unit's bits once per frame instead of on every attempt to make the frame fit, and writes them only for the one that
  does. Same frames.
- **All CPU cores:** unpacking the discs, the characters, the scenes that were converted one by one (vehicles, the Diner's, the autosave
  icon), the diner stage's three chains, the compilers of the PSP code and of atracdenc. Scenes, characters and tracks start with the
  biggest.
- **Not done twice any more:** the Diner's scene, the texture decoding of a scene (3 times), copies and hashes of the 866 MB archive
  (hard links now; whoever rebuilds the base archive deletes it first, a link must never be written into).
- **A stage that is run again** takes the "finished" marks of itself and the later ones away first: stopped halfway, it counted as done.
- **If you change one of these loops,** change the Python and the C version, then run `work/lsw1_levels/build/test/check_fastlib_82.py
  WORKDIR --archive GAME.DAT` (LSW1's, for the unpacking). The library is made again when its source changes; raise `ABI` in both files when a function's arguments change.
- **Measured** (i5-7300U, 2 cores, 4 threads; one run after the other, nothing else running; seconds):

  | | discs | base | extract | code | audio | hd | diner | lsw1 | assemble | iso | all |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | before, without `--dev` | 0 | 5 | 123 | 1 | 566 | 4 | 527 | 2284 | 11 | 16 | 58.9 min |
  | after, packaged Setup.exe | 0 | 4 | 61 | 1 | 260 | 0 | 28 | 281 | 9 | 8 | 10.9 min |
  | after, `--dev` from a clean clone | 0 | 6 | 12 | 1 | 250 | 0 | 30 | 360 | 10 | 28 | 11.6 min |

  `extract` and `iso` depend on what Windows still has in memory. All 293 files of the game folder are the same as before, with and
  without `--dev`.
- **On macOS** (Apple M4, 10 cores, `--dev --iso`, from an empty work folder): 2.7 minutes, of which `audio` 17 s,
  `diner` 17 s, `lsw1` 121 s. All 293 files of the game folder are the same as from the code without this change. The library is
  built with `-ffp-contract=off`, because Apple Silicon would fuse multiply and add. The encoder has no NEON kernel.

## The Diner's door lights at a distance (issue #89, 2026-12-23)

- **Seen:** the red lights over the chapter doors break up a few steps away and are gone from about four units on. It looked like a
  level of detail that switches too early.
- **Cause:** depth steps, not LOD (the scene has no LOD in use) and not the clip guard. The lamps stand 7 mm in front of the sign's
  face, which was drawn eight depth steps nearer than they were. More than 7 mm from 4 units away, so the face hid them.
- **Fix:** the depth lifts, see "Depth lifts".
- **The arches** of the doors, in the same report, are complete at the reported places (picture from PPSSPP's software renderer).

## Co-op: 60 fps, less delay (2026-12-23)
> The automatic delay described here is gone since 2026-12-28; the input stream and the waiting in PPSSPP are as here. See issue #215 below.

- **How it works:** `work/net_src/README.md`, "Co-op input stream and input delay". In short: Auto measures how late
  every frame arrives in both directions; in PPSSPP a waiting game looks at the socket instead of sleeping, and every datagram goes out twice.
- **Measured** with `work/net_src/net_bench.py`: two PPSSPP 1.20.4 on one PC, 20 s per link after 16 s on it, the average of two rounds with different
  losses, the builds in turns. Lag: from the buttons to the picture that plays them. Both consoles were the same on every frame.

  | Link (one way) | Default (Off before, Auto now): fps | its lag, ms | Auto before and now: lag, ms | late pictures a minute | Off before and now: fps |
  |---|---|---|---|---|---|
  | under 1 ms | 40 → 60 | 25 → 17 | 33 → 17 | 0 → 1 | 40 → 60 |
  | Wi-Fi | 38 → 60 | 26 → 24 | 50 → 24 | 10 → 1 | 38 → 60 |
  | bad Wi-Fi: 5 ms, 2 % lost, fades of 60 ms | 37 → 59 | 27 → 38 | 63 → 38 | 28 → 32 | 37 → 59 |
  | 15 ms | 30 → 60 | 33 → 33 | 58 → 33 | 3 → 0 | 30 → 53 |
  | 35 ms | 22 → 60 | 45 → 67 | 83 → 67 | 0 → 0 | 22 → 27 |
  | 35 ms, 5 % lost | 21 → 60 | 47 → 67 | 92 → 67 | 5 → 0 | 21 → 26 |
  | 75 ms, 2 % lost | 12 → 60 | 87 → 100 | 134 → 100 | 2 → 1 | 12 → 13 |
  | 20 ms, held for 120 ms now and then | 30 → 60 | 34 → 54 | 78 → 54 | 12 → 15 | 30 → 38 |

  The new default costs lag on slow links (the third column) for its 60 fps; Off is still there. With Off the game's own speed was 96 % at 15 ms and on the last link, 100 % on the others.
- **On a PSP** only the default and the measuring apply. Run in PPSSPP with the PPSSPP parts off (once, five links), Auto was about as before:
  the same lag on three links, 16 ms more on Wi-Fi, 4 ms less at 35 ms. Not run on a real PSP or PS Vita.
- **Traps for tests:** the emulators need sound (volume 0 will do), or PPSSPP does not pace them; a walk in the Cantina can end in the bar's shop, whose
  menu stops both players; losses and spikes must come by time, not per datagram, or the build that sends more meets more of them;
  Auto looks back 12 s, so a new link needs that long before it is measured.

## The computer's partners: their scripts and their distance (issue #216; 2026-12-24)
- **Reported:** in Kashyyyk_B, with the player as the Wookiee, Yoda as the computer's partner stands still instead of coming along. That was
  over with #200 (he hovers): in the build before this change he hovers in 430 of 430 samples beside the Wookiee and in 443 of 443 beside
  Chewbacca, falls at most 2.5 and 4.2 behind while they run and is 0.8 to 1.0 away at every stop, also beside the clone walker. How he follows still differed from LSW1 in two ways.
- **The script:** when a level has no script for a party character, LSW1 gives him the game's own for his kind, `scripts\Jedi`,
  `NonJedi` or `Droid` (0x23ad00..0x23ae74); in a level that has them, the level's own of the same names. The PSP (0x114d64..0x114ee8) looks for
  `Jedi` / `Blaster` / `NoWeapon` and gives everybody LSW2's `GeneralParty` in the end. So Yoda in Kashyyyk_B, and every partner in a level
  without scripts, behaved as in LSW2, and Rescue_A/B's `nonjedi.scp` was never run. Fix: `lsw1_party_script` (wrap 0x114f10), LSW1's
  order: Freeplay, the character's name, his kind, `party`, the game's own for his kind.
- **The distance:** LSW2's FollowPlayer (0x1c7140) adds 0.2 more to the script's distance for each partner after the first (table
  0x3815f0); LSW1's (0x2ce460) uses the script's for all. Fix: `lsw1_follow_range` (hook 0x1c73b8).
- **Only in LSW1's levels and the Diner** (`lsw1_moves_on`); LSW2's keep both. In the Diner the partners run its `party` script as before.
- **Not hovering is right** while his sabre is out for a fight and for some seconds after it, or after a shot at him, which starts that time again (+0xdb0; PSP 0x1b1d8c.. = LSW1 0x2b9ddc..), and for
  about a second, with the change back into the hover, after a jump out of it onto a ledge (0x279e10); then he hovers again.
- **LSW1's own gap, left as it is:** in Kashyyyk_C the Wookiee can pace to and fro at (5.3, -50.7) while the player is far ahead. The path
  node 9 at (4.55, -50.84) is set 0.28 above the ground: its heights start at -3.35, the ground is at -3.43. Coming from node 10 he
  leaves the range of link 11 (9 to 10) at x 5.33, no link holds him there, the nearest one is link 12, and that takes him back to node 10. The .ai2 and
  .ter are LSW1's files, and its routines do the same with them: the height used (LSW1 0x25b634 = PSP 0x134160), the test for a link
  (0x20cbb0 = 0xd69d0, both ranges only where the circles overlap), the nearest link (0x20d948 = 0xd79e4, set_link 0x20ecf0 = 0xd61bc) and the
  step onto the next link (0x20e6d8 = 0xd8a20, node 9's heights up to its whole radius). The two height routines have the same form but
  subtract different fields; that the values agree was not compared. The build before this change does the same. With the player at (-5.3, -43.0) he
  paces, with the player at (1.3, -46.4) he walks past.
- **Test:** `build/test/check_partner_216.py yoda|party|scripts|lsw2` (19, 14, 18 and 8 checks; in regress_all.sh). `check_doors_116.py AREA freeplay` runs
  the door pads in Free Play: all eight doors pass. Retake_B's and Retake_E's six pads ask for two there (`freeplay_count=2` in LSW1's files).

## The same game from Windows and macOS; a build process that dies (issue #82; 2026-12-23)
- **What differed** between the two systems' builds of one commit: 91 music and cutscene files, the 10 title and game select scenes
  (their logo) and PIC1.PNG. The program and the other 10,767 archive entries were the same.
- **Sound:** atracdenc took sin, cos, atan, log10, pow and exp2 from each system's C library, which round the last digit differently.
  They now come from `tools/atracdenc_build/src/lib/detmath` (musl's) on every system. The header goes before every source; a function
  that is not in it stops the compiler (on Windows `detmath.h` must set `_USE_MATH_DEFINES`, it includes math.h first). The two sorts that decide between equal values keep their order. The results are those of the
  Windows build before: all 274 sound files made on macOS now have its hashes.
- **The logo and the legal screens:** Pillow's `quantize` leaves the order of colours that are used equally often to the C library. `clut.py`
  works in whole numbers with a fixed order. Its error is about half of Pillow's (logo 1.5 against 3.1, legal screen 0.8 against 1.8, of 255).
- **PIC1.PNG:** FFmpeg's fast decoding and colour conversion depend on the processor. `xmb_art.lsw1_frame` asks for the exact ones, and the
  tone is worked out from whole sums.
- **The converters' own maths:** `LSW1-PSP/tools/exact.py` has sin, cos, tan, asin, atan2, hypot and vector products that need nothing but
  + - * / and the square root, which are exact everywhere. Not in a converter: `math.sin` and the like, `x ** 2` or `x ** .5` with decimal
  numbers (the C library's pow), numpy's `@`, `dot`, `einsum` and `norm` without an axis (BLAS), `argsort` without `kind='stable'`. numpy and Pillow are
  pinned in `requirements.txt`; Python 3.12 or newer (its `sum` of decimal numbers is another one than before).
- **The disc image** has one fixed date everywhere (`mkiso.py`) and leaves out what Finder and Explorer put into folders.
- **A process that dies** (out of memory, a crash): `multiprocessing.Pool` starts another one and waits for the lost result for ever, so the
  Setup hung without a message. `LSW1-PSP/tools/workers.py` runs the open jobs again with half as many processes, and ends the build with
  the job's name when even one process alone dies. Its processes end when the one that started them is gone (they would keep the
  build's output open for ever), and `workers.stop()` keeps a Setup that is closing from starting them again. `pc_run_all.py`'s time limit
  ends the whole process group, and so does closing its terminal. Scenes and .at3 files are written under another name first, so that a build that was stopped leaves no half one. A cutscene track that cannot be made stops the build too, it was only a warning.
- **An old program:** `tools/release_data/eboot_full.json` holds a fingerprint of the source it was made from (`full_build.eboot_code`). A build
  without `--dev`, and the packaging of a Setup, stop at the start when it is not this source's. The files looked at are those the package
  brings (`full_build.code_files`, one list for both), and the packaging asks the packaged copy too. A `--dev` build leaves the
  fingerprint beside its program, but not when an experiment switch (`GEN_`, `BH_`, `NET_` ...) was set.
- **Tests:** `tools/check_same_82.py` (the same values expected on every system; packaging a Setup runs it, so an old atracdenc is refused) and `tools/check_workers_82.py`.

## Co-op and the lobby: what #213 and #214 left (issue #215; 2026-12-26)
- **The lobby's picture never stands still.** PPSSPP lets the thread that calls sceNetAdhocctlInit / Connect / Disconnect wait for its ad hoc
  server, up to 5 s. A second thread makes those calls now (net_fix.c N7, PPSSPP only; a PSP starts them and returns). LSW2 leaves the
  network in three places with a loop without a picture: Back on the list (0x10ddd8), Back on the error screen (0x10df40) and Quit in a game with
  another player (0x10d3c8), up to 15 s when the partner no longer answers. `lsw1_lobby_update` and `lsw1_quit_update` do one update a frame;
  the lobby shows 1514 "Disconnecting from network..." meanwhile. START of the player who paused closes all menus from outside their updates
  (0x1d8894, not in session state 5): `lsw1_start_state` keeps it from doing so in the middle of a way out.
- **HOME > Exit Game** waits for the network lock, which LSW2 holds while a join is under way. In PPSSPP it is given back after 8 s.
- **Lost only on evidence.** The server is gone when three joins in a row were refused or not taken for 5 s, or when it took one and did not
  answer for 30 s. A late answer ends nothing.
  - PPSSPP 2.0 stays "busy" after a join without a server: it refuses every further join, and the disconnect too, without looking for the
    server. So the tries after the first were none. Starting adhocctl again helps (`ctl_free`). In 1.20.4 the disconnect does (by its source).
- **"Waiting for the other player..." while a level loads** (`net_waiting`): at all six barriers of a level change, and where the host's save
  block is sent at a join. When the connection is lost there, that is said instead. The save block's wait (0x208264) had no end; now 20 s.
- **Lost during a join or a level change: the player who was left was stuck**, only HOME helped (seen in 0.7.3 after a loss during a join). Two causes:
  - LSW2 opens the error at once, which pauses the game; a level change already asked for never comes then, because the main loop is not left
    while the game is paused (0xf64d8), and the faded lobby takes no buttons. `lsw1_netlost`: first the change, then the error in the new level.
  - In the Cantina a character being loaded for the crowd is handed out on a frame both consoles agree on (bh_crowd.c). After the loss the frames
    stop, the character stays pending, and with one pending the Cantina cannot be left (0xf6538). Now it is handed out when it is loaded.
  - The same trap without a loss: Quit in a co-op game while such a character is being loaded (the first half minute in the Cantina). The game
    stays paused until the title, and the crowd's code does not run then: both consoles stayed on the Quit menu for ever, 0.7.3 too. So it is
    handed out from the main loop (`bh_crowd_frame`, jal 0xf6638), as soon as the session is being left. `check_netwait.py quit` quits in that moment.
  - And at a join: a character picked alone whose load ends after the session has begun. The console that loads it left for the common Cantina
    later than the other one (see the next point). Now it ends such a load before the change, while the other one waits. Only a character picked in
    the session waits for its agreed frame (`coop_agreed`). `check_netwait.py crowdjoin` holds a load that long.
- **One player in the Cantina, the other one in the Diner: they could not play together**, 0.7.3 too. A join sends both to the Cantina. LSW2 has one hub;
  what it does on the way depends on where a console comes from: in the Cantina the screen is black at once, elsewhere it fades for 16 frames. They
  left the main loop on different frames, one waited for buttons nobody sent any more, and after 20 s both read that the other one is lost. The
  fade-in (0x25c43c) and the level left (0x25c424) differed too. So a session's first change is LSW2's own on both, from the Cantina to the Cantina
  (`lsw1_fade_start`, `lsw1_level_from`). The landspeeder on the Cantina's island was placed once per visit, told by the area's address, which stays
  the same from the Cantina to the Cantina: only the other console had it. It is forgotten between two levels now.
  `check_netwait.py hubs176,59` (and 59,176, 176,176, 59,59).
- **The largest frame fits into a datagram** (net_stream.c): see `work/net_src/README.md`.
- **Co-op Input Delay** is 2, 4 or 6 frames, 2 by default, and never changes by itself (`work/net_src/README.md`, "Fixed delay", also for why nothing automatic).
  The host's setting counts for both players, from the join to the end of the game: Options can also be opened from the pause menu in the middle of it,
  and what is chosen there counts from the next join on ("(next game)" behind it). In a game the menus are one for both consoles, so a choice
  there changes the setting on both. Two consoles that start a level with different delays wait for ever or drift apart.
- **Versions:** 0.7.3 and this version drift apart in one lobby (Diner, another random state after 4 s), so each version has its own lobby, and a player
  of another version who is there is named: 367 "A player here has another version of the game.", in turns with the usual line. A version that is
  already out (0.7.3) cannot say it. PPSSPP only: on a PSP the lobby does not scan.
- **Measured** (`coop_feel.py`, two headless PPSSPP of 2026-12-28, source 5116eb3, on one Mac, on the computer's clock; no loss): average lag from the buttons to
  the picture that plays them, ms / pictures a second / the longest single frame, ms. Three runs of 12 s each; the average lags of the three differ by at most
  3 ms. The one-way times contain about 4 ms of the relay's own; the ping is what the game measured.

  | One way | Ping | 2 frames | 4 frames | 6 frames | 0.7.3 (no delay) |
  |---|---|---|---|---|---|
  | the relay alone, about 4 ms | 11 | 50 / 60 / 37 | 84 / 60 / 37 | 117 / 60 / 36 | 25 / 40 / 40 |
  | 5 +- 2 ms | 12 | 50 / 60 / 21 | 83 / 60 / 21 | 117 / 60 / 22 | 25 / 40 / 54 |
  | 15 +- 4 ms | 32 | 50 / 60 / 21 | 83 / 60 / 22 | 117 / 60 / 21 | 33 / 30 / 40 |
  | 24 +- 5 ms | 50 | 50 / 60 / 35 | 83 / 60 / 22 | 117 / 60 / 22 | 35 / 29 / 56 |
  | 35 +- 8 ms | 74 | 59 / 51 / 39 | 83 / 60 / 22 | 117 / 60 / 21 | 44 / 23 / 85 |
  | 60 +- 12 ms | 120 | 80 / 37 / 53 | 88 / 57 / 38 | 117 / 60 / 21 | 70 / 14 / 133 |
  | 80 +- 12 ms | 158 | 97 / 31 / 67 | 104 / 48 / 39 | 117 / 60 / 21 | 90 / 11 / 169 |
  | 100 +- 12 ms | 199 | 112 / 27 / 87 | 122 / 41 / 40 | 127 / 55 / 38 | 109 / 9 / 203 |

  The game ran at 100 % of its speed and the delay stayed what it was in every run. `coop_sim_test.py steady` (simulated links with the same jitter) has the
  same figures within 6 ms and 3 pictures.
- **Loss** (PPSSPP's own `AdhocSimLossPercent`, 1 and 5 % of the game's datagrams, about 24 ms one way, a minute each): 60 pictures and the same lag with
  2, 4 and 6 frames, both consoles in step. 10 minutes each with 2 frames at 24 ms, 4 at 35 ms and 6 at 80 ms: 60 pictures all the time, in step at the end.
- **More datagrams can cost time:** resending every 5 ms and a second datagram per frame made the buttons 1 to 2 ms slower at 35 and 60 ms with
  jitter, because the relay is a TCP connection. Where every wait is long all is as in 0.7.3 (`long_waits`). Measure a release build: the records
  of `NET_TRACE=1` seem to cost up to about 1 ms there.
- **Tests** (two emulators): `check_netgone.py` (server refusing, silent, unreachable, late, back again; needs `adhoc_proxy.py`),
  `check_netwait.py` load, langs, texts, save, savelost, fadelost, version, setA,B, optchange, quit, quitsilent; `coop_feel.py`. Without an emulator, the C files
  themselves compiled for the computer: `coop_sim_test.py` (two consoles over a simulated link), `net_leave_test.py`, `net_size_test.py`.
- **Traps:** a breakpoint at every text slows the game's clock so much that the lobby's 30 s do not pass; on the Mac's relay server
  (`target_tick_interval_ms` 8) every datagram takes about 10 ms, with 1 about 4; steps towards the Cantina's bar add up and end in its shop.
- **Not tested:** public ad hoc servers, two separate computers, PPSSPP 1.20.4, Windows, phones, a real PSP or PS Vita.

## The Diner's shop saves only after a change (issue #217; 2026-12-30)

- **Asked:** Dexter's shop saved every time it was left; the Cantina's only does after a purchase or a change.
- **How the Cantina knows:** opening copies the save (0x36e880, 0x408 bytes) to 0x383e48; closing compares (0x10d57c), leaving out
  only the total play time (+0x3d4). The Diner's counter uses the same code, with LSW1's block added (`lsw1_save_cmp`).
- **Cause:** an episode's areas add their play time to the save (0x1d8e10: SAVE+0x320 + 16 * episode). Free roam makes the Diner
  an area of Mos Eisley, a level of Episode IV (`fr_enter`), so that time ran while the shop was open and there was always a
  difference. It also ran in free-roam Mos Eisley. Nothing in the game shows this value.
- **Fix:** `fr_mode.c fr_episode_time_hook`: while free roam (spaceport, Diner) is on, that time goes to a scratch word. LSW2's own
  Mos Eisley keeps its time.
- **Also different now:** a visit without a change no longer saves what was changed elsewhere before it (an option, a purchase whose
  save was declined), as in the Cantina.
- **Other menus that save:** the Cantina's character builder compares only its own fields (0x10da0c..0x10da58); the results screen
  saves after a level, as it should; the pause menu does not save on closing.
- **Test:** `build/test/check_shop_nosave_217.py` (in regress_all.sh as `shopns`): the clocks; the Diner left unchanged and after
  opening every page: no save; a hint, an extra, a character bought or a code entered: saved; the Cantina unchanged: no save.

## The XMB background shows all characters (issue #219; 2026-12-31)

- **Asked:** both of LSW1's Jedi fully visible and Han not cut by the seam, which stays where it was, half and half; no empty edges.
- **LSW1's half:** at the movie picture's full height the two don't fit left of the seam. It is drawn 231 lines high at the bottom,
  and the dark ceiling above the lightsabers (rows 1 to 47) is stretched to fill the rest. The proportions of all else are kept.
- **LSW2's half:** 38 columns further to the right: Han with his blaster, Leia, Luke and Vader are whole.
- **Not checked:** where the PSP's own icon and title cover the picture.

## LSW1's intro movie on the title screen and in the Trailers list (issue #218; 2026-12-31)

- **Asked:** LSW1's start movie in the Trailers list, LSW2's too, the list in alphabetical order, and one of the two by chance as
  the movie the title screen shows.
- **The movie:** LSW1's disc has one, `movies/ntsc/demointro.pss` (42.7 s, 640x448 letterboxed, PCM 48000 Hz). LSW2's list had
  BIONICLE Heroes, Star Wars and Thrillville, not its own intro, movie 0.
- **Converter** (`LSW1-PSP/tools/pmf.py`, run by `full_build.py` from the player's disc, about 7 s, 7.6 MB): FFmpeg reads the pictures as
  for the XMB background; H.264 by our own encoder in `tools/fastlib/lswfast.c` (`lsw_h264_*`), sound by our atracdenc as
  ATRAC3plus, 744 bytes a frame (128 kbit/s) as in LSW2's movies; it could make 352 kbit/s too, a size none of them has. No program or licence was added. The encoder works in
  whole numbers. 480x272: 8 of 288 lines are cut off at the top and at the bottom, no bars.
  - **As LSW2's movies are built** (read from their streams): main profile, level 2.1, arithmetic coding, one reference, a whole picture
    every 59, no B pictures, HRD 2 Mbit/s, full range. Packs of 2048 bytes; before every whole picture a system header and a private
    stream 2 packet: where the first four pictures end (in packs) and every picture's size. The sound starts 4931/90000 s early,
    2416 samples, the coder's delay; atracdenc's first frame is left out so that its delay is the same.
  - **Checked:** FFmpeg decodes all 1280 pictures to exactly the encoder's own (also at quantisers 14 to 44); about 41 dB to the source.
- **Game** (`src/lsw1_movies.c`): number 22 is `lsw1intro.pmf`; the list moved into the blob (`moves_movies.txt`); the three calls that
  show movie 0 by themselves (0xf5d14, 0x10c6f8, 0x10f0a0) take 0 or 22 from the system clock, not from the game's random numbers.
  The game leaves the list after a movie and remembers its row; that is LSW2's.
- **Test:** `check_movies_218.py` list, title, menu (in regress_all.sh) and full. The sound recorded in PPSSPP is the disc's from start to end,
  without drift (`full` compares them at five places). **Not tested:** a real PSP.

## Three releases of LSW1's disc (issue #185; 2026-12-31)

- **Supported:** SLUS-21083 version 1.01 (as before), Greatest Hits (SLUS-21083 version 2.00) and Europe (SLES-53194 version 1.00), as a folder
  or an image; the European dump is a CD image (`.cue` with its `.bin`). `discid.ALSO` lists them, `full_build.release()` tells them apart by the
  program file (its name, and its size for the two from the USA). The Japanese release is still refused.
- **LSW1's program:** its tables have the same contents in all three. Compared word by word with pointers followed: what differs is the save menus
  and the disc's serial, the picture rate (Europe), one text number (Europe: "DEFENCE OF KASHYYYK"), and in 2.00 one more script command
  (`ResetToOrigin`, used by no script) and one area callback. They lie a little further on or back: `LSW1-PSP/tools/lsw1elf.py`. So the game's program is the
  same for all three, and the Setup's `eboot_full.json` fits each.
- **LSW1's data:** of about 4,200 files 81 differ in 2.00 and 27 in Europe: corrected scenes, collision, scripts and sounds of a few
  areas, texts. Every script command they use is one the PSP has. The two sounds that 2.00 lacks are used nowhere.
- **Depth lifts:** a table holds for one very scene (`lifts.print()`). Scenes that differ have their own, `<area>@gh.lifts` and `<area>@eu.lifts`; the
  build takes the one that fits. `tools/make_lifts.py --root WORKDIR/root` makes or checks them for the disc a build was made from.
- **Rules by number:** `SCENE_SKIP_DRAWS` named instances of the Diner's scene by number, which is 3 higher in Europe. It goes by place now.
- **Start movie:** Europe's is `movies/pal/demointro.pss`, another cut: 62.8 s, 640x512, 25 pictures a second. The picture inside the
  letterbox is the same 640x358, so it is drawn alike. For the PSP's 29.97 pictures a second about every fifth is shown twice. The XMB
  background's moment is at 35.14 s there.
- **Co-op:** collision and scripts differ a little, and both consoles work the game out for themselves, so each release has a lobby of its
  own (`disc_eboot()`: the letter W, G or E; HD H, J or F). In PPSSPP the lobby says that such a player is there
  (text 367, "another version or another disc"); on a PSP it does not scan, the two just don't find each other.
- **Another disc in a work folder:** the stages finished with the first one no longer count, all are done again (`another_disc()`).
- **Tests:** `tools/check_releases_185.py` (without a disc), `tools/check_setup_ui.py`; in PPSSPP the sweep of all 105 areas and the
  check of 23 level endings, each with a build from each of the three discs.

## Characters of both games in both hubs (issue #145; 2027-01-01)

- **Who is the same:** each of LSW1's characters one can unlock has a self in LSW2's table: `lsw1_copy_map` by name, and two with other names,
  The Emperor (1 theemperor, 242 DarthSidious) and Darth Vader (35 darthvader, 327 L1anakin_vader; LSW2's 212 anakin_vader is not in its list).
- **Cantina** (`bh_crowd.c`): LSW2's numbers only, as the script's list of types holds bytes (0x1ccefc), so an LSW1 unlock brings LSW2's self. LSW2 has
  the first game's characters as type 4 of the model table, with the vehicles, and the crowd left that type out: now it takes those LSW1 knows.
- **Diner** (`lsw1_crowd.c`): `guest()` takes LSW2's unlocked ones (0xff7a0) too, unless their LSW1 self is unlocked. `mark_here` keeps both selves of
  everybody who is there out of the next pick.
- **Found with it:** 0x152260 marks who is in the Cantina in a list of 240 places on the stack by character number. A player with an LSW1 number (242 and
  up) wrote behind it: The Emperor (242) over the return address, from 248 on into the caller's frame. `lsw1_cantina_here` (hook 0x1522c0) marks his LSW2 self.
- **Free Play:** LSW2's list takes the two characters of the hub as they are, and the computer's partner is never asked about. A guest who is locked in LSW2 gives
  way there as the menu opens, a partner to his LSW1 self, a player who chooses to the first unlocked one of the page (`no_locked`, `lsw1_grid2.c`).
- **Test:** `check_hub_guests_145.py` cantina, player, freeplay, freeplayme, diner, allcantina, alldiner (in regress_all.sh), `coop_hub_guests_145.py` with two consoles.
  `diner_opponents.py` took the empty place of a guest who had just left for a player. **Not tested:** a real PSP.

## L and R tag through the party (issue #114; 2027-01-01)

- **Wanted:** in story, in both games' levels, L and R switch through the party in order, with the tag's own sound and blue light. An addition: neither game
  has it (`RESTORED_FEATURES.md`).
- **Option:** "L/R Character Switch", off by default: bit 1 of the saved option byte +12 (0x36e890; bit 0 = Force Sparkles off), row in
  `lsw1_fsparkle_opt.c`. In co-op the host's counts for both (byte +1 of his frame packets, as Reverse up/down). The pause menu
  runs on both consoles, each with its own saved byte: the row shows and turns over the game's setting, and Accept writes the same to both. At a
  join the host's save block brought the bytes +11 and +12 along; the client's own come back now (`opt_extra_session`).
- **The tag:** 0x1871dc (LSW1 0x28f120) looks for the one in front (0x17dd50), swaps (0x16172c), plays "SwChar" and starts the trails
  (0x190040). `src/lsw1_lrtag.c` lets it read Triangle as pressed and gives 0x17dd50's answer; all the rest is the game's.
- **Co-op:** whoever a player drives has 0x80 in +0x20c on both consoles and is passed over. The tag runs for one character after the
  other, so two presses in the same frame never take the same one.
- **Order:** by place in the character array. The party slots are swapped by every tag, slot 0 is always player 1.
- **The podrace** needs its own exclusion: Triangle hardly ever finds the other pod in front there, but the level lacks the flag (0x25df20) that
  ends the tag in the other vehicle levels, and R swapped the pods in the middle of the race.
- **Standing:** +0x291 drops out on steps, on a brink and while Yoda hovers; the height above +0x22c and the speed +0x7c decide then.
- **Test:** `build/test/check_lrtag_114.py` story, rules, brink, yoda, two, story2 (LSW2), option, far, ride, speeder, sarlacc, bounty, freeplay, cantina, diner, pod, vehicle (in regress_all.sh), and
  `coop_lrtag_114.py` with two consoles. **Not tested:** a real PSP; leaving, a dead
  player, a second game in one session or a link lost during the join in co-op.
- **Distance:** none for one player. At the start of every level on foot (LSW1's areas, LSW2's 20-169), party members more than 3 away have the "no tag" bit or NotWithParty, or are
  meant to be reached, but for R2-D2 in Factory_B and C-3PO in Bonus_B (script variables met_R2D2, Met_C3PO). With two players 3.0 from either: with TC-14 tagged from
  16 away the game put player 2 beside him 3 s later. TC-14's first tag starts a scene of 4.7 s, with Triangle too; no button counts in it.
- **Left out besides 0x17dd50's own rules:** who rides or is ridden (+0xbe4), and script state NotWithParty (+0xdd0 & 0x200000): LSW2's Han and
  Chewbacca in area 134 wait with nothing else. C-3PO in Blockade Runner C has it too until he is tagged, the first time with Triangle.
  Bounty Hunter missions run with Free Play off (`bh_on()`).

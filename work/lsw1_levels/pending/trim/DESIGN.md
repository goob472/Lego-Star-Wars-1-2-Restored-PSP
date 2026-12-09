# Guard-band trim: CPU clipping of the triangles the PSP GE drops

Status: static analysis + host-tested draft. Nothing here is built into the game or run in the emulator.
Files: `l1trim.c`, `hooks_trim.txt`, `game_syms_trim.txt` (comments only), `test/l1trim_host.c`, `test/run_selftest.sh`.

Addresses are BOOT.BIN module addresses (Ghidra; file offset = address + 0x74 for code, + 0x70 for data from
file 0x25a878; gp = 0x262868). Quotes are from `work/asm_psp/<function>.asm` and `work/dump_psp/<function>.c`.
"UNVERIFIED" marks every assumption that was not read from code or data.

## 0. Two findings that change the plan

1. **The engine already has its own CPU guard-band clipper** (0x3ed4c -> 0x3ea24 -> 0x3d8c4 -> 0x3e51c), switched on
   by data: instance visibility byte t48 bit 1 plus a per-strip bounding-sphere table in the mesh header. LSW2's own
   scenes use it (5,337 instances with t48 = 7). Our generated scenes never trigger it: gen_disp writes t48 = 5 / 4 and
   a mesh header with +0x14 = 0. See section 7. This is the route closest to the original engine, but it needs a
   gen_disp change and a scene rebuild, and it has two hang-on-overflow paths. It is not implemented here (gen_disp
   may not be edited from this task).
2. **0x33600 does not draw anything and the material's dynamic list has no spare room.** 0x33600 only writes a matrix
   list into the per-frame render stream. The draw is a record pair the caller appends at material struct +0x30, and
   gen_disp sizes that buffer to exactly `1 + 2 * (dynamic draws of the material)` records. So step 3 of the planned
   design cannot be used as written. The draft instead retargets the part's own 0x82 master record at DLIST_FIXUP time
   (the same trick the engine's clipper uses through its swap table, 0x34218). No matrix is needed for a static
   instance: its 0x83 record already calls the instance's block.

## 1. FUN_00033600 (list, matrix, mat, mesh, t0 = reuse)

Game ABI: a0..a3, fifth argument in **t0** (`00033628 beq t0,zero`).

| arg | meaning | evidence |
|---|---|---|
| a0 `list` | `u32 **`: address of a write cursor. The cursor is aligned up to 16, 0x34 or 0x68 bytes of matrix commands are written at it, then one RET word; the cursor ends after the RET | `00033648 lw a0,0x0(s0)` / `addiu a0,a0,0xf` / `and` -0x10 / `sw a0,0x0(s0)`; `lw s1,0x0(s0)` / `addiu s1,s1,0x34` (or 0x68) / `sw s1,0x0(s0)`; `00033964 lui a1,0xb00` ... `sw a1,0x0(a0)` |
| a1 `matrix` | `float[16]`, object -> world, rows (x axis, y axis, z axis, translation). `(a1 & 0xf) != 0` selects the unaligned-load twins (0x3f698 / 0x3fcb0 / 0x3f9f4 / 0x3ff9c) | `00033668 _andi s5,s1,0xf`; 0x3f590: `lv.q C300..C330,0x0..0x30(a2)` |
| a2 `mat` | material record (724-byte MS00 struct). Only byte +0x2c9 is read: 0 = plain (0x34 bytes), 0x83 = env with table 0x241000, 0x81 = gloss with table 0x241040 (0x68 bytes, TGEN words). Stored in gp-0x7a98 for the reuse test | `000336cc lbu s2,0x2c9(s2)`, `li a1,0x83`, `li a1,0x81`, `00033644 sw s2,-0x7a98(gp)` |
| a3 `mesh` | mesh origin or 0. If not 0: `s4 = *(u32 *)(mesh - (*mesh & 0xffffff) + 4)` = mesh header +4 (override pointer; non-zero selects 0x3f8c8 / 0x3fd8c with it as 4th argument). Several callers pass 0 | `0003369c lw a0,0x0(a3)` / `and` 0xffffff / `subu a0,a3,a0` / `lw s4,0x4(a0)` |
| t0 | "reuse": non-zero and same +0x2c9 as the previous material -> returns t0, writes nothing | `00033630 lw a0,-0x7a98(gp)` / `lbu` x2 / `beq a1,a0` |

Returns v0 = start of the matrix list (`00033974 move v0,s3`). The matrix written is `world * view` loaded as the GE
WORLD matrix (0x3f590: `0x3a000000`, then 12 x `0x3b000000 | float >> 8`), view = `FUN_000214e4()` = 0x23bfb0.

Capacity: none checked inside. Every caller passes `*(gp-0x4f34)` (= 0x25d934, which holds &0x25d940, the render
stream cursor; set in 0x2f384: `iGpffffb0cc = gp-0x4f28`). The stream is two alternating buffers (gp-0x55e8 /
gp-0x55e4, parity gp-0x7a84), size gp-0x7a8c (0x25addc, runtime value not read), high-water mark gp-0x55cc. Overflow
is only detected at the end of the frame and **hangs the game**: 0x35218 `"Render stream buffer overflow."` followed by
an infinite loop.

How callers build a dynamic draw (0x137e4, per part k of a special's instance entry `e = *(special + 0xb0)`):

```
mat   = *( *(scene+0x50) + 4 * e->matidx[k] )            000139 54..6c
ms    = *(mat + 0x278)                                    material struct (gen_disp "mstruct")
bitset *(scene + 0x58 + 4*parity)[ms->[4]] |= bit         00013978..d4   (material block used this frame)
rec   = *(scene+8) + 8 * e->recidx[k];  mesh = target of rec
v0    = 0x33600(*(gp-0x4f34), matrix, *( *(scene+0x50) + 4 * ms->[4] ), mesh, 0)       00013ae0..b04
append at ms->[0x30]: { 0x8c, BASE, CALL v0 } { 0x82, BASE, CALL mesh },  ms->[0x30] += 16     00013b08..b98
scene+0x74 |= 2                                           000138f0
```

0x14458 (site 0x147e4) passes the same four things (`lw a2,0x4(s0)` -> `*(scene+0x50)[...]`, a3 = saved mesh,
`_li t0,0`) but appends at `ms->[0x24]`, the render-stream chain described next.

Material struct (`*(mat+0x278)`; gen_disp `mstruct`): +0 scene, +4 material index, +8 state cache, +0xc the block's
0x85 record, +0x10 / +0x14 chain head template / chain tail, +0x18 the block's 0x8b record, +0x24 chain write
position, +0x28 / +0x2c two record buffers, +0x30 cursor, +0x34 buffer parity, +0x38 slot count. 0x102c4 resets
`+0x14 = +0x10`, flips +0x34 and sets `+0x30 = buffer` every frame. 0x13124 (DLIST_FIXUP) links it:
0x8b record -> [state list] -> [buffer of this parity ... 0x8d terminator] -> 0x8b record + 8 (the static pairs).

* **+0x30 buffer capacity** = what the scene file provides. gen_disp: `nslot[mi] = 1 + 2 * ndyn[mi]`,
  `B.raw(bytes(8 * n))` twice. 0x137e4 has no bounds check. Appending one more pair overruns into the next material's
  buffer. This is the limit that rules out "0x33600 + append" in today's scenes.
* **Render-stream chain** (0x367d4, 0x3e51c, 0x3ed4c): allocate records in the render stream, point the record at
  `ms->[0x14]` to them, end with an 0x8d record jumping to `ms->[0x18] + 8`, set `ms->[0x14]` to that terminator. No
  per-material capacity, only the stream size. This is how the engine's clipper submits its replacement draws
  (`{0x8c matrix}{0x93 list}`), and it would be the engine-native way for new code to add a draw to a material.

Can 0x33600 be called from a hook inside 0x140c0? Yes, anywhere after 0x36224 (state copy) for any
(matrix, material, mesh or 0) triple, with `a0 = *(u32 **)0x25d934` and t0 = 0; it only writes the stream and
gp-0x7a98. Inside the 0x137e4 loop a call must not sit between a wrapped 0x33600 and the records its caller appends
(the pending sprites wrap edits the list end in POST). The draft does not call it.

## 2. Runtime mesh (0x82 record target after the load handler 0x34914)

File block (emit.encode_mesh): `[header 0x44][vertices][pad][u32 size][list]`; the record points at the size word
("mesh origin"). The handler runs once (`header+0x1c |= 2`), turns header +4, +8, +0x10, +0x18, +0x20 into absolute
pointers, and rewrites the list in place:

| offset from origin | word | note |
|---|---|---|
| +0 | `size` (top byte 0 = GE NOP) | header = origin - (word & 0xffffff); read by 0x33600, 0x34f1c, 0x3ed4c |
| +4, +8 | TEXSCALE u, v (0x48, 0x49) | copied by the engine's clipper (0x3e51c: `param_2 + 4 .. + 0x10`) |
| +0xc, +0x10 | TEXOFFSET u, v (0x4a, 0x4b) | |
| +0x14 | VTYPE (0x12) | read at this fixed offset by 0x3ea24: `DAT_0025d2b0 = *(uint *)(uVar2 + 0x14)` |
| +0x18 + 12 i | strip i: BASE, VADDR, PRIM | fixed offset for the engine's clipper only; the GE does not care |
| ... | other state, RET (0x0b) | 0x0c (END) is rewritten to RET |

VADDR encoding. File: `0x10ff0000, 0x01000000 | ((va - origin) & 0xffffff)`, relative to the origin with the high
byte in BASE bits 16-23. Runtime: **absolute**. Handler case 1:
`uVar10 = origin + (word & 0xffffff | (prev >> 0x10) << 0x18)`, then
`*out = (uVar10 >> 0x18) << 0x10 | 0x10000000; out[1] = uVar10 & 0xffffff | 0x1000000`. A BASE not followed by a VADDR
is copied, one followed by a VADDR is replaced by the pair. If the **first** VADDR of the list is not 16-byte aligned
the handler prints "Unaligned address in command list" and zeroes that strip's three words (0x34b80); our meshes
start their vertices at header + 0x44, so gen_disp always emits a dummy first strip, then the `pre` state commands
(0x1d000000 cull off, optional 0x1e000000, MATFIX blend commands), the real strips, `post`, RET.

The handler's second pass (drops VADDRs the GE would reach by auto-increment, "Failed to track VARD ptr") only runs
when 0x25adb0 != 0. It is 0 in BOOT.BIN and no `sw ...,-0x7ab8(gp)` exists, so every strip keeps its BASE / VADDR.
`l1trim.c` tracks the vertex address across PRIMs anyway (`va += count * size`).

Vertex sizes the engine knows (handler pass 2 and the clipper table 0x2410d0, 0x28-byte entries
`{VTYPE word, size, tc size, tc off, colour size, colour off, has normal, normal off, position size, position off}`):
0x102 10, 0x116 12, 0x117 16, 0x11e 16, 0x11f 20, 0x122 14, 0x123 20, 0x136 16, 0x137 20, 0x13e 20, 0x13f 24,
0x182 16, 0x183 20, 0x19e 20, 0x19f 24, 0x1a2 20, 0x1a3 24, 0x1be 24. `l1t_layout()` computes the same from the GE
rules (host test T2).

Minimal valid mesh list for 0x33600 and the GE: word 0 = a NOP whose low 24 bits lead back to a header with
header +4 = 0 (or pass mesh = 0 to 0x33600), then any GE commands, RET. `l1trim.c` puts a copy of the first 0x50
header bytes in front of each list for exactly this reason, although nothing in the static path reads it.

## 3. Scene (DISP header) at runtime

`scene` = a0 of 0x140c0 = `*(world + 0x1b8)` = DISP chunk + 8. The fix-up 0x30970 makes the pointer fields absolute
(`param_1[n] = param_1 + param_1[n] + offset`), so at runtime:

| field | runtime form | evidence |
|---|---|---|
| +0x04 number of master records | value | gen `hval(0x04, len(recs))` |
| +0x08 master list | absolute | `param_1[2] = param_1 + param_1[2] + 8` |
| +0x10 number of instances | value | 0x140c0 `lw a0,0x10(fp)`; 0x13bc8 loop bound |
| +0x14 instance table, 12 bytes `{nParts, ->material index[], ->record index[]}` | absolute, and both inner pointers absolute | 0x30970 loop over `param_1[4]` with `+4` / `+8` |
| +0x18 u16 parts per instance, +0x1c starts | absolute | used by 0x12364 |
| +0x28 float LOD distances per entry (0 = no LOD chain), +0x2c | absolute | 0x13bc8 |
| +0x30 / +0x34 2-bit visibility per instance, two parities | absolute | 0x13bc8, 0x12364 |
| +0x38, +0x3c, +0x40, +0x44 = BNDS: count A, **count**, 16-byte records, **32-byte records** | copied from the BNDS loader's block (world +0x184..+0x190) | 0x30970 `param_1[0xe..0x11] = param_3[0..3]`; 0x3100c fills world+0x184/+0x188/+0x18c/+0x190; 0x13bc8 `FUN_0002cba8(.., *(param_1 + 0x44) + uVar13 * 0x20, .. + 0x10, 0, 0)` |
| +0x48 t48, one byte per bounds entry | absolute | 0x13bc8 `*(byte *)(*(int *)(param_1 + 0x48) + uVar13) & 1` |
| +0x4c number of materials, +0x54 material struct pointers | value / absolute (and each struct's pointers) | 0x30970, 0x102c4 |
| +0x50 material records (724 bytes) pointer table | set by the loader (`param_1[0x14] = param_2`) | 0x137e4 `lw a1,0x50(s3)` |
| +0x58 / +0x5c material-used bitsets, two parities | absolute | 0x13bc8, 0x13030 |
| +0x6c / +0x70 specials, 0xd0 bytes each | absolute | 0x140c0 loop |
| +0x74 flags: 2 dynamic draws this frame, 4 static rendered this frame, 0x4000 old BNDS, **0x8000 frame parity**, 0x10000 | value | 0x140c0, 0x136b4 |
| +0x78 world, +0x7c visible-list struct (+0x10 count, +0x14 -> pb pointers) | absolute | 0x3404c, 0x33104 |
| +0x80 render state copy, 0x1a0 bytes | absolute; filled each draw by 0x36224 from 0x2dbe10 | `00014228 jal 0x00036224` / `_lw a0,0x80(fp)` |

Master records are 8 bytes = two GE words: `{type, ?, addrHi, 0x10}` (BASE with the type in its unused low byte) and
`{addrLo24, cmd}`. At load 0x30970 turns the record-relative target into an **absolute** address
(`pbVar10[2] = pbVar6 >> 0x18; *(pbVar10 + 4) = pbVar6 & 0xffffff | ...`) and calls the handler for 0x80 / 0x82 /
0x83 / 0x8f. So `target = rec[2] << 24 | rec[6] << 16 | rec[5] << 8 | rec[4]`.

Per instance i, part k (as 0x3404c and 0x137e4 do):

```
e    = *(scene+0x14) + 12 * i
rec  = *(scene+8) + 8 * e->recidx[k]         the part's 0x82 record;  mesh origin = target(rec)
pb   = target(rec - 8)                       rec - 8 is the 0x83 record (0x3404c reads it from recidx[0])
mat  = *( *(scene+0x50) + 4 * e->matidx[k] ) 724-byte record: +0x270 attribute word (low nibble = blend), +0x2c9
```

Matrix block pb (gen_disp "matrix lists"; loader 0x32e74): +0 `{visible flag, type bits, addrHi, 0x10}`, +4 JUMP /
NOP selecting the copy (0x33518 writes byte 7), +8 copy A (0x3a + 12 x 0x3b + RET), +0x40 copy B, **+0x80 float world
matrix** (4 rows of 4; +0x100 when `pb[1] & 5`). `pb[0] & 1` is set by 0x3404c when the instance passes the cull
this frame and cleared by 0x33518, which runs from DLIST_FIXUP (0x1359c -> 0x34218 -> 0x335a0), so it is still set
when 0x140c0 returns.

t48 bits: 1 = static (drawn through DLIST_CLIP 0x13bc8), **2 = clip candidate** (0x3404c), 4 = set on all generated
instances (meaning not traced), 8 = ignore the portal bitset. gen_disp writes 5 (static) or 4 (dynamic).

With LOD chains (+0x28 non-zero) the bounds / t48 index and the instance index differ (0x13bc8 keeps uVar13 and
uVar12 apart). Generated scenes have none; `l1trim.c` requires `*(scene+0x3c) == *(scene+0x10)` and skips the scene
otherwise.

The static draw itself: 0x12364 (DLIST_FIXUP) turns each visible instance's record pairs on or off by writing
**only bytes 3 and 7** (`sb zero,0x7(t5)` / `sb zero,0x3(t5)`, `sb a2,0x7(t5)` / `sb a1,0x3(t5)`); the target bytes
2, 4, 5, 6 are never rewritten by it. The one engine writer of those bytes is the clipper's swap (0x34218), only for
records in its own table.

## 4. Camera, projection, guard band

* Camera struct 0x2dbda0, 0x68 bytes: matrix (rows right, up, forward, position), +0x40 fov, +0x44 aspect, +0x48
  near (0x2dbde8), +0x4c far. 0x21000 copies it, inverts it into the **view matrix 0x23bfb0** and builds the
  projection 0x23bff0 with `FUN_0002ca98(fov, aspect, near, far, out)`:
  `P[0] = aspect * cos/sin(fov/2)`, `P[5] = cos/sin(fov/2)`, `P[10] = -(far+near)/(near-far)`, `P[11] = 1.0`,
  `P[14] = 2*near*far/(near-far)`. So w = +z (camera looks down +z), x_ndc = P[0] x / z, y_ndc = P[5] y / z,
  near = -P[14] / (P[10] + 1).
* 0x358e8 copies both into the render state 0x2dbe10: view at +0x110 (0x2dbf20), P[0], P[5], P[10], P[11], P[14] at
  +0x150..+0x160. 0x36224 copies the state into `*(scene+0x80)` at the start of 0x140c0, and 0x33104 uses
  `*(scene+0x80) + 0x110` as the view for the static instances. `l1trim.c` reads view and projection from there, so
  it uses exactly what the static draw of that scene used.
* Convention: 0x3f590 loads the view rows into VFPU columns and does `vtfm4.q C200,E500,C300` per world row, i.e.
  camera = v * W * V with row vectors. The GE VIEW matrix is then identity (UNVERIFIED: no VIEW upload was looked
  for; it follows from the engine putting world*view into WORLD).
* What goes to the GE (0x35d2c): `0x3e000000, 0x3f | P[0]`, `0x3e000005, 0x3f | P[5]`, `0x3e00000a, P[10], P[11]`,
  `0x3e00000e, P[14]`, then viewport `0x42 = (vpWidth * 0.5 * *(float *)0x2410b0)`, `0x43 = (vpHeight * -0.5 * ...)`,
  centre `0x45 / 0x46 = 2048 + (viewport centre - screen centre) + *(0x2410b4 / b8) * size`. Constants in BOOT.BIN:
  0x2410b0 = 1.0, 0x2410b4 = 0.0, 0x2410b8 = 0.0. Screen = 480 x 272 (0x41edc..: `li a0,0x1e0` / `li a1,0x110`).
  Full-screen viewport: x_px = 2048 + 240 P[0] x / z, y_px = 2048 - 136 P[5] y / z, guard band 0..4095.
  Guard cone: |x| / z <= 2048 / (240 P[0]), |y| / z <= 2048 / (136 P[5]).
* The engine's own clipper uses 7.0 x NDC as its guard limit (0x25ae28 = 0x25ae30 = 7.0, i.e. 1680 px) and 1.0 x NDC
  as the clip frustum. `l1trim.c`: detect at 1700 px, clip to 1000 px, near x 1.002, trivial reject at NDC 1.1.
  A smaller or shifted viewport (split screen) only makes these more conservative (centre shift <= 240 px).

## 5. Frame timing (why double buffering, and where the GE is idle)

0x2f384, in order: `FUN_00209d24(0,0)` under the "WAIT DRAW" timer (GE finishes the previous frame) -> 0x42d3c ->
**0x1359c DLIST_FIXUP at 0x2f424** (0x34218 swap records / clear visible flags, 0x13030 material blocks on/off,
0x12364 instance records on/off, 0x13124 material chains) -> 0x35218 (render stream flip) -> 0x43b4c ... (this
frame's lists start) -> 0x136b4 at 0x2f72c (flip every scene's 0x8000 parity, 0x102c4 resets). The game logic and
0x140c0 of the next frame then run while the GE draws. So:

* anything the GE reads and the CPU rewrites every frame needs two copies; the copy to write is the one the GE is
  not on. The engine does this for matrix copies, bitsets, material buffers and the render stream.
* master-list bytes may only change inside DLIST_FIXUP. That is where the engine does it, and where the draft does.

`l1trim.c` keeps its own parity (flipped in its fixup hook) instead of reading scene+0x74, because the scratch is
shared by every scene drawn in the frame.

## 6. The draft (`l1trim.c`)

Hook sites (`hooks_trim.txt`), both existing jals, both free:

* `wrap 0x000307c8 l1trim_scene_pre,l1trim_scene_post` - 0x307b4: `lw a0,0x1b8(a0)` ... `000307c8 jal 0x000140c0` /
  `_nop`. PRE keeps a0 (the scene); POST scans. After 0x140c0 the visible flags are final and nothing has been
  cleared. This is the only `jal 0x140c0` in the dump. The pending sprites hook wraps 0x14280 (inside 0x140c0), so
  there is no clash, and nothing here depends on running before 0x33104.
* `wrap 0x0002f424 -,l1trim_fixup_post` - `0002f424 jal 0x0001359c` / `_nop`. POST: restore, retarget, flip.

Per scene (POST of the draw): LSW1 area check (area id 197..302, as l1gloss_dirs.h; `l1trim_on` bit 1 lifts it),
scene sanity, projection sanity (P[11] == 1.0), camera position from the view matrix, then the static instances
(t48 bit 0) whose BNDS box is within `l1trim_radius` (8.0) of the camera, nearest first, at most 32. For each:
visible (`pb[0] & 1`), not `pb[1] & 2`, world matrix pb+0x80 (pb+0x100 when `pb[1] & 5`). For each part: material
opaque (`(mat+0x270 & 0xf) == 0 && mat+0x2c9 == 0`), record is 0x82 preceded by the instance's 0x83.

Per mesh: pass 1 collects the state commands and checks the list (one VTYPE, only triangle lists / strips / fans, no
jumps, calls, index or patch commands, at most 24 state words, RET within 8192 words); pass 2 walks BASE / VADDR /
PRIM, transforms each vertex (position only; the 1/32768 of s16 positions is folded into the matrix) and tests each
triangle:

* UNSAFE vertex: z < 1.002 near, or |x| > Gx z, or |y| > Gy z (1700 px cone);
* skipped if no vertex is unsafe, if all three are outside the same view-frustum plane (NDC 1.1, near), or if two
  vertices coincide (strip stitches, the dummy strip);
* otherwise all three vertices are decoded fully and clipped (Sutherland-Hodgman, 5 planes: z >= 1.002 near and
  the four 1000 px cone planes). Every attribute (object position in raw vertex units, uv, colour channels, normal)
  is interpolated with the same parameter; the crossing point is computed from the inside vertex so two triangles
  sharing an edge get identical new vertices; the polygon is fanned and encoded in the source vertex format.

The list built for a part with output (written to the list scratch of the frame's parity):

```
[first 0x50 bytes of the mesh header][0x00000050]            list start = record target
[state commands before the mesh's last PRIM]                 TEXSCALE x2, TEXOFFSET x2, VTYPE, pre (cull off ...)
[BASE][VADDR -> vertex scratch][0x04030000 | n]              triangles
[state commands after the last PRIM]                         post (cull on ...)
[BASE][JUMP -> mesh origin]                                  the original list runs, its RET returns to the master list
```

A JUMP instead of a CALL keeps the GE call depth unchanged. The header copy means any engine code that treats the
record target as a mesh (0x33600 `*(mesh - size + 4)`, the load handler's "already processed" flag at header +0x1c)
still finds what it expects.

Fixup hook: records retargeted last frame are put back (only if they still point at our list), this frame's are
retargeted (only if they still point at the mesh we scanned), dcache written back, parity flipped, cursors and the
vertex budget reset. During the scan a record that still points into our scratch is resolved through the live table.

Bounds per frame: `l1trim_budget` vertices transformed (4000), 32 instances per scene, 48 lists, 24 KB of vertices
and 8 KB of list words per parity (68 KB of .bss in total), 4 scenes. Every limit has a counter in `l1trim_stat[16]`
(0 scenes, 1 instances, 2 meshes, 3 vertices, 4 triangles clipped, 5 vertices written, 6 lists, 7 retargeted,
8 restored, 9 budget hit, 10 vertex scratch full, 11 list scratch full, 12 unsupported mesh, 13 scene skipped,
14 record not as expected, 15 fixups). Tunables are volatile globals: `l1trim_on`, `l1trim_budget`, `l1trim_radius`.

Compiles with the project's flags (zig cc, mipsel mips2 single-float -Os): 12.8 KB of text, undefined symbols
`GAME_cur_area` and `memcpy` (tools/rt/rt.c supplies it). Not linked, not run through allegrex_check.

### What the draft does not do

* blended, alpha-tested, env / gloss materials: skipped (their dropped triangles stay dropped). Double drawing them
  would be visible, because the detection is deliberately wider than the GE's real drop test.
* dynamic instances (t48 = 4, specials): skipped.
* meshes with a second VTYPE, state commands that only apply to some strips, indexed or skinned vertices: skipped
  and counted in stat 12. A state command between two real strips is not detected when the dummy strip was zeroed
  (it is replayed as "pre"); gen_disp does not emit such lists, pending sprite meshes are rejected for another
  reason (PRIM before any VADDR).
* scenes with LOD chains (LSW2's own): skipped.

## 7. The engine's own clipper (not used by our scenes today)

Chain: 0x13bc8 -> 0x3404c: `if (DAT_0025adb8 != 0 && param_4 == 2 && (t48[i] & 2)) FUN_0003ed4c(0, scene, entry, 0, 0)`.
0x25adb8 = 1 in BOOT.BIN; `param_4` is the result of the frustum test 0x2cba8 (0 out, 1 inside, 2 intersecting).

* 0x3ed4c, per part: world matrix pb+0x80, object -> clip and object -> view matrices, max axis scale, then
  0x3ea24(near = *0x2dbde8, scale, record, stream, stream end, mesh header, ...).
* 0x3ea24, per strip i < `header+0x14`: sphere `{centre xyz, radius}` = `*(header+0x18) + 16 i`; the strip is
  processed when `near <= z + r*scale` and `z <= 1.38 * r*scale` (0x25ae40 = 1.38). Vertex format from the table
  0x2410d0 by `*(mesh+0x14)`; strip words at `mesh + 0x18 + 12 i` (address = byte 2 of word 0 << 24 | word 1 & 0xffffff,
  count = u16 of word 2).
* 0x3d8c4: per vertex two outcode sets in clip space, frustum (x, y against w * 1.0, z < -w) and guard (w * 7.0);
  a triangle that crosses the frustum and has a guard outcode is clipped, the strip is re-emitted as a triangle list
  in the render stream ("Unexpected point format." hang for anything but s16 / float positions).
* 0x3e51c: builds the replacement list in the render stream (`mesh+4..+0x10` TEXSCALE / TEXOFFSET, VTYPE, then per
  strip either the clipped triangles or the original three words with `| 0x04000000`, RET) and submits it through the
  material's render-stream chain with a fresh 0x33600 matrix (`{0x8c}{0x93}`).
* Back in 0x3ed4c the static 0x82 record is entered in the swap table 0x2e5a50 with a replacement that calls an
  empty list; 0x34218 swaps the targets in at DLIST_FIXUP and back at the next one. The original part is not drawn
  that frame, so this works for blended materials too.
* Hangs: more than 0x200 swapped records in a frame -> "Clip buffer overflow" + infinite loop; render stream
  overflow -> infinite loop.

LSW2 data (survey of work/psp_extract, 166 scenes with meshes): t48 values 5: 38,633, 4: 29,065, **7: 5,337**,
13: 709, 12: 443, 15: 232, 6: 89, 14: 9; 119 scenes have meshes with header +0x14 != 0. Example (dooku_b, 0x116
mesh): header `+0x0c radius, +0x14 = 5 strips, +0x18 -> table`, list `size, 48, 49, 4a, 4b, 12000116,
(10ff0000, 01fffe00, 0404000e) x 5, 0b000000`, the sphere table directly after the RET.

What gen_disp would have to emit for it (UNVERIFIED as a whole, none of it was run):

1. header +0x14 = number of strip slots, +0x18 = relative pointer to 16 bytes per slot `{cx, cy, cz, r}` in the
   vertex's own units (s16 / 32768, or floats). The sphere must contain the strip; TT's centres are not the bbox
   centres (strip 0 of the example: table (0.042, 0.976, -0.049) r 1.533, bbox centre (0.028, 0.486, 0.071) r 1.402),
   so their exact construction is unknown.
2. strips as contiguous three-word slots from origin + 0x18. Our dummy strip and the `pre` / `post` state commands
   break this today. They could become pseudo slots (`{0x1d000000, 0, 0}`, count 0): the clipper skips a slot with
   count 0 and 0x3e51c copies its first two words verbatim, so the state would also be replayed in the replacement
   list. Without that the replacement is drawn with culling on and without the MATFIX blend commands.
3. t48 |= 2 on the instances that should be clipped (TT flags about 12 % of the static ones).
4. Measure the render stream high-water mark (gp-0x55cc against gp-0x7a8c) and the swap count in the worst view,
   because both overflows hang.

## 8. Risks and open questions (need an emulator run)

1. **GE drop model.** The detection assumes the task statement: a triangle is lost when a vertex in front of the
   eye projects outside the 4096 band, near-plane crossings are clipped by the GE. If PPSSPP or hardware also keeps
   some of those triangles, the only cost is an opaque double draw. If they drop more (for example a triangle whose
   hardware near-clip produces vertices outside the band), the unsafe test `z < 1.002 near` already covers it.
2. **Record retargeting** is safe only if nothing else rewrites or caches those four bytes between two fixups. Read
   so far: 0x12364 (bytes 3, 7 only), 0x34218 (only records in the engine's swap table, which needs t48 bit 1),
   0x137e4 / 0x14458 / 0x3ed4c (read the target of the parts they draw; a static instance that is also a special
   would hand our list to 0x33600 as a mesh, which the header copy makes harmless). UNVERIFIED: scene unload or
   reload while records are retargeted. The restore only writes when the record still holds our list address, but it
   reads the record's memory after a possible free.
3. **Is the master list re-executed without a fixup?** If a scene's lists are drawn in a frame where 0x140c0 did not
   run for it, a retargeted record would call a list whose scratch is being rewritten. The engine's own swap table
   has the same exposure, so probably not, but it was not traced.
4. **Cost.** 4,000 vertices at roughly 150 cycles is about 2 to 3 ms at 222 MHz (estimate, not measured). One large
   terrain instance can use the whole budget; then stat 9 counts and the remaining meshes of that frame are not
   scanned (holes stay). The radius assumes dropped triangles are within about one triangle size of the camera.
5. **GE call depth and state.** The list is entered by the record's CALL and leaves through the mesh's RET, so depth
   is unchanged. The state after our PRIM is the mesh's own `post` state, then the mesh list sets its own again.
6. **Precision.** Clipped s16 positions are rounded to the mesh's quantisation; the test scene (32-unit object) shows
   no uncovered sample at a 2 mm tolerance. T-junction cracks between a clipped piece and its unclipped neighbours
   cannot occur on screen because the clip planes are far outside the viewport (1000 px) and behind near x 1.002;
   the sliver between near and 1.002 near of a dropped triangle is not drawn.
7. **dcache.** Vertex scratch, lists and the patched records are written back with `cache 0x1b` as in l1sprites.c.
   The engine's own way of flushing the master list after 0x12364 was not looked at.
8. **Split screen / co-op.** One scene, one camera per 0x140c0 call is assumed. If co-op draws the scene twice with
   two cameras in one frame, the second call is refused by the engine ("Cannot render a display scene twice in a
   frame.") and by the draft's seen-list; how co-op actually renders was not traced.
9. **Memory.** 68 KB of .bss in the injected segment. The scratch sizes are #defines.

## 9. Host self test

`sh work/lsw1_levels/pending/trim/test/run_selftest.sh` (zig cc, 32-bit x86 so pointers fit u32 as on the PSP).

* T1: 40,000 random camera-space triangles. Every output vertex inside the five safe planes, vertex count 3..8,
  winding kept (Newell normal against the source normal), 12 attributes still the same affine function of the
  position, and by sampling: every point of the source triangle inside the safe region is inside the polygon and
  none outside is.
* T2: vertex sizes of 11 vertex types against the engine's table; skinned, indexed and through-mode types refused.
* T3: synthetic runtime scene (header, instance table, master records, BNDS, matrix blocks, meshes as the load
  handler leaves them, zeroed dummy strip, cull-off / cull-on state) with one part each of 0x116, 0x11e, 0x122,
  0x19e, 0x1a2 and one blended part, camera 0.2 above the floor. A small GE interpreter runs what the record calls:
  list flow (our PRIM first, then the whole original list, then the end), all trim vertices in front of near and
  within 1100 px, uv / colour / normal against the generating functions, winding against the mesh, and coverage:
  every visible sample point of every triangle the drop model removes lies in a trim triangle. Then: a frame from
  above (all records restored), the other parity, two consecutive low frames (live-table path), a 100-vertex
  budget, and switching off.

Result of the run on 2026-12-08 (about 2 minutes, nearly all of it zig compiling):

```
T1 clipper: 38242 polygons, 1758 empty, 728495 safe sample points covered
T2 layouts: 11 checked
T3 scene: 320 dropped triangles seen, 991 visible sample points on them, 0 uncovered, 100 trim triangles
T3 stat: 9 31 26 3700 130 780 26 26 26 1 0 0 0 0 0 11
SELFTEST OK
```

The test proves the clipper, the vertex codecs, the list walker and the record bookkeeping against a scene built
from this document's reading of the runtime layout. It does not prove that reading: a wrong offset would pass here
and fail in the game.

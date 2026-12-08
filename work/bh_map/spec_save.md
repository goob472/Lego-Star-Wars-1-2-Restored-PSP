# Spec: persisting the Bounty Hunter "mission completed" bits in the PSP save

Static analysis only. All addresses are Ghidra addresses of BOOT.BIN (relocatable module: runtime addresses differ, patch code must use the relocation scheme worked out by the other helper). Block = `0x36e880`, size `0x408`. `gp = 0x262868`, but the block is >0x7fff from gp, so there are **no gp-relative accesses** to it; every access is `lui/addiu + base+offset` (found by a register-constant tracker over all 5648 `asm_psp` files, plus a scan of the BOOT.BIN data for pointers into the block: none).

Legend: **[F]** = fact (read from code/data), **[G]** = guess/inference.

## 1. How the save works

### 1.1 Facts
- **[F]** Init `FUN_00113ef4` (0x00113ef4) calls
  - `FUN_0004d694(.., .., 0x408, &DAT_0036ecd0 /*"ULUS10155" or "ULES00479" game id*/, ..)` at **0x001140a4** (`li a2,0x408` at **0x00114094**). It sets `iGpffffaae0 = size+4 = 0x40c`, `iGpffffaae4 = size+8 = 0x410` (utility data buffer size, `DAT_002a27f8`). Parameter block `DAT_002a2780` (size 0x600), file name `"SAVEDATA.DAT"`, slot names `"USER%3u"`, 0x40 slots.
  - `FUN_000c6c14(3, LAB_0010ffd0, &DAT_0036e880, 0x408, 1, LAB_0013d6cc)` at **0x001140d0** (`li a3,0x408` at **0x001140c4**). It stores dest block ptr `DAT_0025bc48 = 0x36e880`, size `DAT_0025bc50 = 0x408`, and allocates a staging buffer `DAT_0025bc4c = malloc(0x408+4)`.
- **[F]** Save path (`FUN_000c6cb8`, second chain, asm 0x000c711c..0x000c7150): `memcpy(staging, block, 0x408)` (`jal 0x4e90` at 0x000c711c); `*(int*)(staging+0x408) = FUN_000c6c78(staging, 0x408)`; then `FUN_0004de2c(slot, staging, 0x40c, hdr)` (call at 0x000c7150), which does the savedata utility write (mode 1 / `USER%3u`, `FUN_0004d02c`).
- **[F]** Load path (`FUN_000c6cb8`, first chain): `FUN_0004dde0(slot, staging, 0x408+4)` (call 0x000c6f10), later `if (FUN_000c6c78(staging,0x408) == *(int*)(staging+0x408)) { memcpy(block, staging, 0x408); loaded=1 } else corrupt-error`. (asm 0x000c6f98 checksum, 0x000c6fc4 memcpy.)
- **[F] Checksum** `FUN_000c6c78` (0x000c6c78): plain **32-bit additive sum of the first `size/4` = 0x102 little-endian words**, no seed, no CRC. It covers the whole block, so any bit inside the 0x408 bytes is automatically protected and consistent. There is **no version field and no magic**.
- **[F] File layout** `SAVEDATA.DAT` = `[4 byte header][0x408 block][4 byte checksum]` = **0x410 bytes** (`DAT_002a27fc = 0x40c+4` in `FUN_0004d02c`; header copied by `FUN_00004e90(buf, gp-0x54e4, 4)`). The header is the result of callback `LAB_0010ffd0`; raw bytes at that address decode to `lui a0,..; addiu a0,..; jr ra; lhu v0,0x3d0(a0)` = **`u16` at block+0x3d0 = `0x36ec50`** (progress counter shown in the load menu, `DAT_0036ec50*100/total`). So the header is NOT a checksum/version.
- **[F] Size is fixed**: `0x408` is hard-coded (immediates) at: 0x00114094, 0x001140c4 (above), 0x001100e8 (`FUN_0011004c` new-game `memset(block,0,0x408)`), 0x0010d580 (`FUN_0010d4f4` memcmp live block vs "last saved" copy `0x383e48`, used for the "unsaved progress" prompt), 0x0010de88 (`FUN_0010dca0`: `FUN_00209144(&DAT_0036e880,0x408,0)` = load into block), and the 0x81x8-byte copy loops (`li a1,0x81`) at 0x00156d8c, 0x00156ee4 (`FUN_001569e8`, copy block -> `0x383e48`) and 0x00126a04 (`FUN_00126848`, copy block -> level-start snapshot `0x384678`).
- **[F]** After a load, `FUN_0010dca0` saves/restores `0x36ec80/0x36ec84` (screen position `DAT_0024a4b0/b4`) around the load, calls `FUN_000ffa58` (replays the char bitfield, see 2.2) and `FUN_00126cf8`.
- **[F]** New game / profile wipe: `FUN_0011004c` zeroes the whole block (keeping 13 option bytes 0x36e884..0x36e890) and then sets defaults. New BH flags would therefore be cleared automatically on new game (desired).
- **[F]** Level-start snapshot `0x384678` is only restored partially (`FUN_001265c0`: the 12-byte chapter record and the per-level u16 array), so a bit set elsewhere in the block is NOT reverted by a failed level.

### 1.2 Consequences
- **[F]** Old saves stay valid if the new bits live in bytes that old game code never wrote: old saves hold 0 there, the checksum already matches, and an unpatched game would simply ignore the bits.
- **[F]** Enlarging the block is not possible in place (see 3).

## 2. Map of the block (what code reads/writes)

### 2.1 Fully used / not usable [F]
| Range | Content | Evidence |
|---|---|---|
| 0x36e880..0x36e883 | byte 0 (set to 5 by init, `_1_1_`), +1..+3 | direct refs |
| 0x36e884..0x36e890 | 13 option bytes (volume etc.), mirrored to 0x36ef48 | 0010ff90, 0010b3e0, 0011004c |
| 0x36e892..0x36ea1f | `u16 per_level[level_id]`, collected-item bitmask (bit = item index, `1<<idx & 0xffff`) | 001265c0, 00126848, 001475cc:362, 001a3538, 00202844 ... Level ids reach 193 (chapter lists 0..193), ids 194+ ("titles","credits","status","e4_01"..) are > array end (0x36ea1a for id 193; id 194 -> 0x36ea1a, 199 -> 0x36ea24) |
| 0x36ea20..0x36eb9f | `32 x 12` chapter records (+0..+7 byte flags, +8 float limit) | all 9 fields referenced; chapters 27..31 also used (init sets 0x36eb7c/88/94) |
| 0x36eba0..0x36ebcf | 3 x 16-byte race records: `+0 float, +4 float(3600.0), +8 int(100000), +0xc u8` | 001d8cf0, 0011004c, 0013f25c, 001475cc, 00110338 (`lbu 0x32c`) |
| 0x36ebd0..0x36ebe7 | 3 bit arrays (0x36ebd0, 0x36ebd8, 0x36ebe0) | 00110338, 001df78c, 001e3724 |
| 0x36ebe8..0x36ebff | 24-byte struct (init copies 0x257618), bytes 0..2, 6, 12.. read | 001faab0, 001fbcf0, 00135750 |
| 0x36ec00..0x36ec1f / 0x36ec20..0x36ec3f | two 240-bit char bitfields (see 2.2) | 000ff964, 000ffa58, 000ff61c, 001e3724 |
| 0x36ec40 | extras-unlocked bits, index = extras id mod 0x19 (25 entries) | 0010b770, 0010b924, 00110338 |
| 0x36ec44..0x36ec4b | 64-bit "hint seen" array, bit = (entry-0x253540)/0x14 | 001409a4, 00140a88, 00140bac, 001444e0 |
| 0x36ec4c | word (passed to 0013dc30) | 001df78c, 0013f25c |
| 0x36ec50 u16, 0x36ec52/53 bytes, 0x36ec54 float | progress, counters, studs/timer | many |
| 0x36ec58/59/5a | 3 cheat/flag bytes | 001e3724 (`DAT_0036ec58 = 1` for code "CL4U5H"), 0010b924, 001fa888 |
| 0x36ec5c..0x36ec6b / 0x36ec6c..0x36ec7b | two 16-byte name strings | 001fa54c, 0011004c |
| 0x36ec7c, 0x36ec7d | 2 byte flags | 0010d9b4, 0010065c |
| 0x36ec80, 0x36ec84 | two words (screen pos) | 0010dca0 |
| 0x36ec88.. | NOT part of the block (other struct, floats used by 001e79e4) | |

### 2.2 Bits provably unused [F unless marked]
1. **Bits 240..255 of both char bitfields** (`u16` at **0x36ec1e** and **0x36ec3e**; word 7 of each array is at 0x36ec1c / 0x36ec3c, bits 16..31).
   - The char table `0x3708dc` has stride 0x11c and exactly **0xf0 entries** (`FUN_00113ef4` loop `while (iVar7 < 0xf0)`, step `0x47` words); `FUN_000ffa58` replays bits only for `idx < 0xf0`; the setter `FUN_000ff964` indexes by char id (table lookup `(&DAT_003708dc)[id*0x8e] != -1`), the reader `FUN_000ff61c` likewise. Char ids >= 0xf0 do not exist (the next object after the table is at 0x381610).
   - Every access to 0x36ec00..0x36ec3f is `base+idx>>5`, `1<<(idx&31)` (sites above); nothing reads/writes whole words (no popcount, no clear loop). Direct accesses to this region exist only in `FUN_0011004c` (ORs into words 0,1,5,6 of 0x36ec00 for default unlocks).
   - **[G]** `0x36ec20` is also written from the shop (`001e3724` uses `(&DAT_003821c8)[n*0x2e]`, a u16 id from the shop table); that id is believed to be a char id < 0xf0. The 0x36ec00 copy is written only through `FUN_000ff964` so it is the safer of the two.
2. **Bits 61..63 of the hint array** = bits 29..31 of the word at **0x36ec48** (= byte 0x36ec4b bits 5..7). `FUN_00140874` (0x00140874) walks the 0x14-byte entries from 0x253540 until a `-1` id; BOOT.BIN data has **61 entries** (checked by reading the file), so the index is always <= 60. (`FUN_001408b4` loops 0x40 entries but only clears flag bits in the table, not this array.)
3. **Bits 25..31 of 0x36ec40** (the candidate from spec_winlose). Extras table has 0x19 = 25 entries (`% 0x19`, 0010ffe0 loop `< 0x19`); setter sites (001d1d68, 001df2fc, 001e3724) use an id < 25; init ORs bit 24 (0x1000000). The popcount loop in 00110338 only counts bits 0..23. **[G]** `001df2fc` / `001d1d68` take the bit index from level/item data (`rec+0x3a`, `uVar4`); not range-checked in code, but extras ids are < 25 by construction. 7 bits only.
4. **Padding bytes (no reference at all, layout-consistent) [G]**:
   - **0x36ec7e, 0x36ec7f**: after two byte flags (0x36ec7c/7d) and before the word at 0x36ec80 (alignment pad). Zero refs. A natural `u16`.
   - **0x36ec5b**: between the 3 flag bytes (0x36ec58..5a) and the string at 0x36ec5c. Zero refs (PS2 had the same slot layout minus the BH data).
   - **0x36ebad..af, 0x36ebbd..bf, 0x36ebcd..cf** (9 bytes): bytes +0xd..+0xf of the three 16-byte race records; only `+0xc` is read (`lbu/sb 0x32c`). Zero refs.
   These look unused but nothing in the code proves it (a hidden word-wise copy of a record would not show in my scan; none was seen).

### 2.3 Ranking for 10 bits
| Rank | Location | Capacity | Evidence |
|---|---|---|---|
| **1** | **`u16` at 0x36ec1e** (bits 240..249 of the 0x36ec00 bitfield) | 16 bits | provable from table size 0xf0 and the fact that only indexed bit ops touch it |
| 2 | `u16` at 0x36ec7e | 16 bits | zero refs + alignment padding (not proven) |
| 3 | `u16` at 0x36ec3e (mirror field of #1) | 16 bits | as #1 but shared with the shop writer (`001e3724`) |
| 4 | 0x36ec48 bits 29..31 + 0x36ec40 bits 25..31 | 3 + 7 | provable-ish, split over two words (ugly) |
| 5 | struct padding in race records / 0x36ec5b | 1..9 bytes | zero refs, unproven |

Recommendation: store the 10 flags in bits 0..9 of the `u16` at **0x36ec1e** (leaving bits 10..15 free for future use). It is covered by the existing checksum, restored by the existing loader, zeroed by new game, and old saves have 0 there.

**Best times**: PS2's 10 float overrides (`0x5bb9ec[]`) are always 0 per spec_winlose (the code falls back to the 180 s record limit), so they need not be persisted. If a u16 best time per mission were wanted (20 bytes), there is no provably free space of that size; it would need option 3.2 below.

## 3. If more space is needed (alternatives)

### 3.1 Enlarging the 0x408 block: not practical [F]
- The block is followed immediately by another used struct (0x36ec88..: 001e79e4/001e6730 float data), so it cannot grow in place; it would have to be moved wholesale (all `lui/addiu 0x37/-0x1780` sites, ~200 functions).
- Patch points for a size change (all immediates): 0x00114094, 0x001140c4, 0x001100e8, 0x0010d580, 0x0010de88, `li a1,0x81` at 0x00156d8c / 0x00156ee4 / 0x00126a04, plus the backup buffer 0x383e48 (size 0x408, followed by other data, DAT_0038421c lies inside it), and the level-start snapshot 0x384678 (0x384adb is used right after it).
- Old-save compatibility would break: the checksum sits at `buf+size`, so an old 0x410-byte file read with the new size fails the check and is reported as corrupt (`DAT_0025bbac = 1`). A fix would need `FUN_000c6cb8` (0x000c6f98 .. 0x000c6fc4) to try the old size first. Not recommended.

### 3.2 Separate extension buffer (only if > 16 bits are needed) [G, design only]
Keep block size 0x408, add `N` extra bytes in new BSS `EXT`; in `FUN_000c6cb8`: after the save memcpy (0x000c711c) also copy `EXT` after the checksum, raise `DAT_0025bc50`-dependent buffer to `0x408+4+N` (alloc in `FUN_000c6c14`, 0x00113f.. region via `FUN_00004898(param_4+4,...)`) and the `FUN_0004d694` size (`0x00114094`), and make the load accept both lengths (treat the extension as optional if the utility returned only 0x410 bytes). Needs the utility's returned read size (`DAT_002a279c`/`DAT_002a27fc` area, `FUN_0004cce4`) which I did not trace to the end.

### 3.3 Per-level u16 spare bit (alternative for 10 bits) [G]
Each BH mission runs in an existing level id (3,12,23,34,79,144,105,107,21,77 per spec_flow). `0x36e892 + 2*id` is a collected-item mask; if a level has fewer than 16 indexed collectibles, a high bit would be free, but this needs per-level script analysis and is copied into/out of the level struct (`0x3890c0+0x38`, 001475cc:362), so it is riskier than rank 1.

## 4. Draft code (get/set)

C (uses the Ghidra address; replace by the runtime address/reloc as the other helper defines):

```c
/* BH done flags: u16 at 0x36ec1e = bits 240..255 of the char bitfield 0x36ec00.
   Safe because the char table has 0xf0 entries (00113ef4 loop < 0xf0) and the
   bitfield is only accessed via idx>>5 / 1<<(idx&31) (000ff964/000ffa58). */
#define BH_DONE16 (*(volatile unsigned short *)0x0036ec1e)

static int  bh_get_done(int mission)           /* mission 0..9 */
{
    return (BH_DONE16 >> mission) & 1;
}
static void bh_set_done(int mission)
{
    if ((unsigned)mission < 10) BH_DONE16 |= (unsigned short)(1u << mission);
}
static int  bh_count_done(void)
{
    unsigned v = BH_DONE16 & 0x3ff; int n = 0;
    while (v) { n += v & 1; v >>= 1; }
    return n;
}
```

MIPS (leaf functions for the code cave, a0 = mission 0..9; only a0-a3/t*/v* clobbered; the `lui/lhu` pair needs a HI16/LO16 relocation like all other uses of the block, 0x36ec1e = 0x370000 - 0x13e2):

```
bh_get_done:                     # v0 = (done >> a0) & 1
    lui   t0, 0x37               # HI16(0x36ec1e), carry-adjusted
    lhu   t1, -0x13e2(t0)        # u16 @ 0x0036ec1e
    srlv  t1, t1, a0
    jr    ra
    andi  v0, t1, 1             # delay slot

bh_set_done:                     # done |= 1 << a0   (a0 must be < 10)
    lui   t0, 0x37
    lhu   t1, -0x13e2(t0)
    li    t2, 1
    sllv  t2, t2, a0
    or    t1, t1, t2
    jr    ra
    sh    t1, -0x13e2(t0)       # delay slot
```

If the preferred location were rank 2 instead: replace the address by 0x0036ec7e (`lui 0x37; lhu -0x1382`).

## 5. Open questions / risks
- **[G]** Runtime address of the block: all addresses are Ghidra addresses; the PRX relocs for `lui/addiu`/`lhu` must be handled by the injector.
- **[G]** Char ids < 0xf0 for the shop writer into 0x36ec20 (rank 3 only; rank 1 does not depend on it).
- **[G]** Another word-wise consumer of 0x36ec1c (e.g. a code path not in the 5648 files or a stack-address escape of the block base) would not be seen by my scan; I found none (no data pointers to the block, the escapes of the block base found are strcpy/memcmp/option-struct helpers at 0x36e880/0x36e884 and the load/save wrappers).
- **[G]** Did not verify that the savedata utility load path returns the actual file size and that nothing else (e.g. a "save compatible" check in `FUN_0004cce4`) cares about the size: irrelevant for rank 1 (size unchanged).
- Best-time persistence: not needed per spec_winlose, not provided.

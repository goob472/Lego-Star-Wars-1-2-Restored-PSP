# Adding Dexter and WA-7 without replacing any LSW2 character (research, 2026-12-07)

the owner: no LSW2 character slot may be replaced; every LSW2 character and the PS2 "Use Old Save" behaviour must
keep working (expand on it if needed). LSW1-PSP's charslots.py instead REDIRECTS LSW2-only slots, so it can't be used as-is.

## The table
- Static character table: BOOT .data 0x245414, 240 entries x 0x48 (+0 id, +8 folder*, +0xc name*, +0x14/+0x18
  behaviour callbacks = class). The engine only loads characters listed there (chars\<folder>\<name>.txt via
  charstxt.fpk).
- References (lui/addiu pairs to 0x245414): 46 sites, in 0xf5bb8 ... 0x1fed54 (xref list from tools/xref.py).
- Count 240 (0xf0) as an immediate: 28 sites (slti/li), e.g. 0xf5ba8, 0xf71cc, 0x1b6398, 0x1fa930, 0x212f5c.
  Not all are the character count; each must be checked.

## Plan: append, never move ids
1. Copy the 240 entries into a 240+N table inside our PRX blob and append Dexter (class K, LSW1-PSP's choice) and
   WA-7 (class D) as entries 240 and 241. Every existing id keeps its index, so saves, unlock lists, the Free Play
   grid and anything keyed by id (including a PS2-style Use Old Save import) are unaffected.
2. Point the 46 table references at the new table (relocation fix-ups in inject.py: retarget the HI16/LO16 pair), and
   raise only the bounds that are really "number of characters" from 240 to 240+N.
3. Find per-character runtime arrays sized 240 (loaded-model flags, etc.) that index by table id; give the appended
   entries their own space instead of writing past those arrays.
4. Dexter and WA-7 are ambient NPCs (not playable): no unlock bit and no save-format change are needed. They are
   placed by the Diner's .ai2 (LSW1-PSP hub_creatures) once the table has them.
5. Character files: chars\<folder>\dexter.* / wa7.* from LSW1-PSP's convert_lsw1_chars, plus their charstxt.fpk entries.

## Findings from the relocation table (2026-12-07)
Addresses below are as the PRX relocations store them: seg0 = BOOT vaddr, seg1 = offset from 0x25a878 (bss/data).
- `APICharacterSysInit` 0x000e1474 is called once from 0x000f58e0 (site 0x000f5ba8) with count 0xf0 and the table
  address: every array it allocates is sized from that count, so those grow by themselves.
- Table 0x245414: 44 relocated references, all to the base (indexing is computed), so moving the table = 44 HI16/LO16
  pairs. Lookups by name walk it with `slti 0xf0`: 0x11776c, 0x1920c8, 0x196be4, 0x1ad654, 0x1b6398, 0x1b645c,
  0x1b8d8c, 0x1b916c, 0x1b9a00, 0x1fa930, 0xf71cc.
- Static per-character arrays (fixed at 240 entries, must move to the blob and be retargeted):
  | seg1 offset | size | refs | walked at |
  |---|---|---|---|
  | 0x115f78 | 240 x 0x11c | 14 to base + 0x1174a4 (entry 19 +0x18) + 0x11d8b0 (entry 105 +0x...) | 0xf71cc, 0x11427c |
  | 0x1269b8 | 240 x 4 | 5 | 0xf7350 |
  | 0x1430c8 | 240 x 4 | 4 | 0x1dec54, 0x1fecf8 |
  | 0x1485e8 (+...) and the u16 copies at 0x152270 / 0x152308 | 240 x 2 | to check | 0x15228c, 0x152324 |
- Save block (seg1 0x114008 = 0x36e880): its character bitfield at +0x380 is 8 words = 256 bits, so ids 240/241
  fit without any save-format change. Dexter and WA-7 are NPCs and never set those bits anyway.
- Index bounds checks `slti 0xf0` at 0xfa614, 0x100b78, 0x110c24, 0x1dfa1c: raise to the new count.
- Not character-related (left alone): 0x19248, 0x561a0, 0x77d30, 0x1a011c (`== 0xef`, one specific id), 0x212f5c.

## Implemented (2026-12-07; builds pass, not run yet)
- `tools\inject.py --move ADDR:SIZE=SYM` (the owner OK'd the new option). Pairs are taken from the code (the lui that
  feeds each relocated LO16; table order is not reliable, e.g. LO16 0xf8970 sits after HI16 0xf88d4), a HI16's
  loader carry source (next LO16 entry) is checked, and verify() simulates the loader for every moved word.
  Without --move the tool's output is byte-identical to before (checked with a full Diner build).
- Moved: table 0x245414 -> `chars_ext_table` (44 refs), models 0x1269b8 -> `chars_ext_models` (5),
  0x1430c8 -> `chars_ext_ptrs` (4). The table copy is generated from BOOT.BIN at build time
  (`tools/gen_chars_ext.py`, 910 relocated pointers kept as GAME_seg0/1 + offset; slot 127 points into seg1).
- The state array 0x115f78 (14 refs, all real; the 0x1174a4 / 0x11d8b0 "interior" refs above were mis-paired by the
  first scan) stays where it is: entries 240/241 use the old model-array space right after it (0x10c78 <= 0x10e00).
  Saves ~68 KB of module memory compared with moving it.
- Count 240 -> 242 (`tools/char_count_patch.py`, 19 sites): 0xf5ba8, the 10 name lookups (0x11776c, 0x1920c8,
  0x196be4, 0x1ad654, 0x1b6398, 0x1b645c, 0x1b8d8c, 0x1b916c, 0x1b9a00, 0x1fa930), loops 0xf71cc, 0xf7350,
  0x11427c, 0x1fecf8, bounds 0xfa614, 0x100b78, 0x110c24, 0x1dfa1c.
  Kept at 240 on purpose: 0xffadc (unlock bits), 0x15228c / 0x152324 (240-entry buffers, one on the stack: raising
  would overflow; playable-character picks only), 0x1dec54 (walks a 32-slot area list).
- Dexter = cantinaband's entry (class K, text id -1), WA-7 = BomarrMonk's (class D, -1): NPCs, never unlockable.
- Files: `tools/diner_chars.py` (LSW1-PSP install_lsw1_native for dexter + wa7 -> pairs_chars.txt, chars.json),
  residents in the FR level txt (`make_fr_data.py`), .ai2 creatures in the Diner (`diner_install.py`, on by default).

## Use Old Save
PS2 LSW2 adds the prequel characters a player unlocked in an LSW1 save to the Free Play grid (and prequel minikit
vehicles to the bonus grid); the PSP version never had it ([LEGO Games wiki](https://legogames.fandom.com/wiki/Use_Old_Save)).
Appending keeps every id used by that mapping. the owner (2026-12-07): don't add the import to PSP; the PS2 feature is only a reference for the mapping.

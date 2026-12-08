# Implementation specs: shared brief

Goal: restore the 10 PS2 Bounty Hunter (BH) missions of LEGO Star Wars II into the PSP build by injecting new code into the PSP executable (BOOT.BIN). Each helper writes a precise SPEC for one piece, plus a C draft of the new code, so the pieces can be assembled into one patch. Read-only analysis: change no game files, launch no emulator.

## What we know (read these first)
- `work\bh_map\batch1.md`..`batch6.md`: per-function PS2 vs PSP diffs of the 35 functions that test the PS2 BH flag. `work\bh_map\assets.md`: all BH data (characters, text IDs 35-44 names, 301-330 briefings, 345 menu title, level scripts with `MissionMode == 1`) is already on PSP.
- PS2 BH flag `DAT_005f5518` = PSP `DAT_0025c324` (gp form `iGpffff9abc`). PS2 states: 1 = mission running (set by FUN_0036dea8 from menu FUN_0036d110 and restart FUN_002a6e20), 2 = target defeated (FUN_0036db70, per frame from FUN_00289898), 3 = time out (FUN_0036df00(3) from FUN_003413e8), 0 = cleared by FUN_00247098.
- PSP REUSES this flag for its own minikit mode: PSP setter FUN_00110730 (state 1) is called from 00147288 (when DAT_00253b37 set) and from menu 001548d4; FUN_00110764(2) when 10 minikits collected (00141384), FUN_00110764(3) plays "MK-Panel". The restore must not break that mode: BH needs its own "BH active" marker (new global) next to the shared flag.
- PS2 mission record pointer `DAT_005f5514` -> table of 10 records x 0x18 bytes at PS2 0x003f8470: +0 hunter char id (u16), +2 level id, +4 name text index, +6 description text index, +0x10 time limit (180 s), +0x12 own index; two unknown ints (250000, 50000). Has no PSP counterpart.
- Struct offsets often shift by -8 on PSP (+0x274 -> +0x26c, +0x10d4 -> +0x10cc); level table stride 0x6c (PS2) vs 0x70 (PSP); PSP level table near 0x002523dc/0x0025240a.
- Hub level is "map" (level id 0xb0 on PS2). The BH room obstacle in the hub's map.txt is `name="bounty"`, obj `door_bounty`, camera spline `bounty_cam`.

## Files (under C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work)
- `dump_ps2\<entry>.c`, `dump_psp\<entry>.c`: decompiled functions; `index.tsv` in each: entry, size, ncallers, callees, strings, globals.
- `asm_ps2\<entry>.asm`, `asm_psp\<entry>.asm`: disassembly with addresses and bytes (being exported now; if the folder is missing or incomplete, wait a few minutes and check again; work from the .c files meanwhile).
- `func_map.tsv`: automatic PS2 -> PSP function matches (candidates; batches 1-6 list known wrong ones).
- Raw binaries: `..\LEGO Star Wars II - PS2\SLUS_214.09` (ELF, read data tables directly with Python), `..\LEGO Star Wars II - PSP\PSP_GAME\SYSDIR\BOOT.BIN`. Addresses in the PSP dumps are Ghidra addresses of BOOT.BIN as loaded (the module is relocatable; a separate helper is working out runtime addresses and relocations, so give Ghidra addresses).

## What your SPEC must contain (write `work\bh_map\spec_<name>.md`)
1. What the PS2 code does, in plain words, with the PS2 functions/globals involved.
2. The PSP functions and globals to use instead (address, signature as decompiled, what it does, how sure you are and why). For every PS2 callee your new code needs, give its PSP equivalent or say it must be re-implemented.
3. Hook points: exact PSP instruction addresses (from asm_psp) where new code must be called, what the displaced instruction is, which registers hold the useful values there, and what the hook must do. Prefer hooks at function entry or right after a call returns.
4. A C draft (`work\bh_map\draft_<name>.c`) of the new code, using PSP addresses via `#define` / function-pointer casts, e.g. `#define psp_FUN_00110730 ((void(*)(void))0x00110730)` and globals as `(*(volatile int*)0x0025c324)`. Comment every magic number with where it came from. Use plain C (no libc), no floats unless the original uses them (Allegrex has an FPU; float is fine where the game uses it).
5. Open questions / risks, clearly separated from facts. Never invent an address: if you can't find it, say so.

Final message: 5-8 line summary + file paths.

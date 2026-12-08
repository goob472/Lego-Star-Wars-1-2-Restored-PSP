# Bounty Hunter code diff: brief for each helper

Project: restore the PS2-only Bounty Hunter (BH) missions of LEGO Star Wars II into the PSP build.
On PS2 (SLUS_214.09, MIPS R5900) BH mode is a global flag `DAT_005f5518` (non-zero = a BH mission is running).
On PSP (BOOT.BIN, Allegrex) that code was compiled out. We need to know exactly what was removed and where it would go back.

Files (all under C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work):
- `dump_ps2\<entry>.c` / `dump_psp\<entry>.c`: Ghidra decompile of each function (entry = 8 hex digits, lower case).
- `dump_ps2\index.tsv`, `dump_psp\index.tsv`: per function: entry, size, ncallers, callees, strings, globals referenced.
- `func_map.tsv`: automatic PS2 -> PSP function matches (method, confidence). Matches are candidates, not facts.

For EACH PS2 function you are given:
1. Check the PSP candidate really is the same function (same structure, strings, call shape). If wrong or missing, search `dump_psp` for the right one (grep for its strings, look at callers/callees through func_map.tsv). Say how sure you are.
2. Find every place the PS2 code reads or writes `DAT_005f5518` (and any other global that only appears alongside it). For each: quote the PS2 condition and the code it guards (short), say in plain words what it does in BH mode (e.g. "uses spawn spline bounty_start", "hides minikits", "starts countdown timer"), and find the corresponding spot in the PSP function (quote the nearby PSP lines that show where the removed branch would sit). Note when the PSP version has no trace of it.
3. List functions and globals used only inside the BH branches, with their PSP equivalents from func_map.tsv when present (mark "no PSP match" otherwise). Note struct offsets that differ between the builds when you can see them (e.g. PS2 `param_1 + 0x11c` vs PSP `param_1 + 0x118`).
4. Classify each function: `gate` (only small flag checks), `logic` (real BH behaviour inside), or `bh-only` (the whole function exists only for BH).

Rules: read only, change nothing. Do not guess: if you can't tell, say "unclear" and why. Keep quotes short.

Write your result to `bh_map\<your batch name>.md` with one `## PS2 <entry> -> PSP <entry>` section per function using the headings: Match, Flag uses, BH-only callees/globals, Class. End the file with a 3-5 line summary. Your final message should be just that summary plus the file path.

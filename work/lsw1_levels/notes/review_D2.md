# Review D2: LSW1 levels build (independent, offline)

Scope: work/lsw1_levels at 2026-12-07 ~20:40 (A1/A2/C), re-checked with the D1 shop files that appeared at 20:52
(hooks_shop.txt, lsw1_shop2.c). No code was modified. Nothing was run in an emulator.

Builds:
- `LSW1_OUT=/tmp/rvD2/out sh work/lsw1_levels/build_lsw1.sh` passes. The output is byte-identical to work/inject/out_lsw1.
- A second build with the D1 files (/tmp/rvD2/out2) also passes.

Tools I used (in /tmp/rvD2/s, not in the project):
- forward data-flow scan of every `SAVE` (0x36e880) materialisation, including `SAVE+k` bases;
- cross-file hook overlap check;
- check of moved-range references after relocation;
- import-NID dump.

Addresses are BOOT.BIN vaddrs. Disassembly is /home/user/w/analysis/scripts/text.dis.

## Ranked findings

### 1. HIGH (risk; measure before shipping): module growth comes straight out of the scene arenas
- **The game sizes its heap from the memory left after the module.**
  - 0x437c0: `jal sceKernelMaxFreeMemSize` (stub 0x218868, NID 0xA291F107).
  - 0x437c8: `subu s3,v0,0x80000`.
  - 0x437d0..0x437e4: one block of that size, `ThreadManForUser 0xC07BB470` (sceKernelCreateFpl) at 0x218840, then allocate. The block is the bump heap gp-0x4a08 / gp-0x4a0c → gp-0x67d8 (cur) / gp-0x67b4 (end) (0xf3d80).
- **The remainder is split into the scene arenas.** After the boot allocations, 0xf47e8..0xf4808 splits `[cur, end)` into two halves: struct 0x369b10 +0x100 / +0x104 / +0x108.
  - pipeline.md calls these the area arena "level+0x104/+0x108, ~5.3 MB".
  - Every byte the module grows therefore removes about half a byte from each arena.
- **How much the module grew:**

  | build | PT_LOAD #2 memsz | extra |
  |---|---|---|
  | Diner | 0x16440 | |
  | LSW1 | 0x45b60 | +0x2f720 = +190 KB (285 KB over vanilla) |

  So each arena is about 95 KB smaller than in the Diner build.
- **Why it matters:** pipeline.md:194/212 records LSW1 scenes already at the limit: Bonus_A was 56 KB short and Negotiations_A had 2.9 KB spare. Those are exactly the areas this build loads.
- **Biggest contributors:**
  - `lsw1_chars_state` 303×0x11c = 86 KB;
  - `lsw1_area_table` 303×0x80 = 38 KB;
  - chars table 21 KB;
  - code and strings.
- **The old storage is not freed:** the vacated ranges stay in the image, about 113 KB (0x245414 +0x4380, 0x24c15c +0x7080, .bss 0x3707f0 +0x10a40, 0x381230/0x39d940 +0x3c0).
- **Action:** measure the arena headroom of the largest LSW1 scenes on this build (PPSSPP, by the user), or reclaim the vacated ranges / shrink the blob.

### 2. MEDIUM: one unguarded `SAVE+0x1a0+12*level` site in Challenge mode: 0x1d8ebc / 0x1d8ec0
- **The site:** function 0x1d8cf0 has s0 = SAVE (0x1d8d0c / 0x1d8d34). Its sequence:
  1. `lw a0,0x120(cur_area)`
  2. `*3`, `sll 2` (0x1d8eb0..0x1d8eb8)
  3. `addu a0,a0,s0`
  4. `lwc1 f13,0x1a8(a0)`
  5. `c.lt.s timer,f13`
  6. else `jal 0x110764`: ends the run.
- **When it runs:** when gp-0x6544 == 1 (Challenge, started by 0x110730 from menu 0x10 item 2 at 0x1552e0) and the level type has 0x10. LSW1 levels are type 0x10 and get menu 0x10 from the Diner door.
- **Effect:** for L ≥ 32 the time limit is read from the boss records, character bits or studs. For example, L = 32 reads SAVE+0x328 = int 100000 as a float, about 1e-40, so the challenge fails on its first frame.
- **Why it was missed:** BH HK4 occupies 0x1d8ec0 (`hk_timeout_limit`, bh_coexist.c:57). It replaces a0 only when a BH limit exists, so A2 could not hook 0x1d8ebc.
- **Fix:** `hook 0x001d8eb0` with `GRAW(…, W_A0)`. The displaced `addu a1,a0,a0 ; addu a0,a0,a1` is not a branch target and carries no relocation; s0 = SAVE as `fixraw` assumes. It does not overlap BH's 0x1d8ec0 and composes with it, because BH overrides a0 later.

### 3. MEDIUM: co-op (net_src lockstep) does not sync the LSW1 block
- **What is synced:** the host sends SAVE with size 0x408 to the client (0xf4164 → 0x208fac), and the client receives 0x408 (0x10de88 → 0x209144).
- **What diverges:** the client keeps its own LSW1 block. Several decisions read that block:
  - `level_unlocked()` (door lock / menu, lsw1_flow.c:82);
  - the results unlocks;
  - `lsw1_char_usable`.
- **Effect:** these can differ between the two simulated games, which is a desync in lockstep. A2 notes the copy (A2.md §6) but not the desync.
- **Fix:** sync the tail alongside the 0x408 block (wrap both calls), or force identical defaults in co-op.

### 4. LOW–MEDIUM: save compatibility is one-way
- **Old saves load into the LSW1 build:**
  - 0x4cd9c copies `size+4` bytes from dataBuf+4 regardless of the size the utility returned (param+0x7c is never checked).
  - A2's `lsw1_load_req_pre` (lsw1_save.c:146) zeroes dataBuf and the staging tail first, so an old 0x410 file gives defaults.
  - This holds provided the savedata utility accepts a file smaller than dataBufSize (normal PSP/PPSSPP behaviour; still untested, as A2 says).
- **The reverse fails:** a 0x810 file written by this build exceeds dataBufSize 0x410 in vanilla and in the Diner-only build, so it will not load there. Switching back loses access to the save. Tell the user.

### 5. LOW: the "save changes?" check ignores the LSW1 block
The shadow compare 0x10d57c (`memcmp(SAVE, 0x383e48, 0x408)`) and D1's shadow copy (lsw1_shop2.c:180) cover only the LSW2 block. An LSW1-only change (for example a free unlock) does not prompt. Purchases do prompt, because studs at SAVE+0x3cc change.

### 6. LOW: inject.py does not check overlaps between hook files
inject.py has no cross-file overlap or duplicate check. Today the set is clean:
- The only overlap is SI6 / FR4 at 0x12e338: debug vs release, which are exclusive.
- No post-patch site (post_chars, post_counts, net_patch, msfix, power) falls in a hook range.

Keep running such a check when hooks are added.

## 1. Hooks / wraps / replaces (hooks_flow, hooks_chars, hooks_shop)
- **Displaced pairs:** every pair was re-read from the disassembly and matches its comment.
  - None is a branch, sits in a delay slot, or carries a relocation; none has a branch target at A+4. inject.py's checks pass.
  - Where A itself is a branch target this is legal (j sits at A): 0xc6fbc (from 0xc6fa8), 0xf6b1c (from 0xf6b04).
- **X / BASE register choices** checked against the code at each site:
  - Results fix12, all with fp = SAVE set at 0x14772c: 0x147b54 / 0x147c04 / 0x147c28 / 0x147d80 / 0x147dd0 / 0x14821c / 0x148370 / 0x148458 / 0x148494 / 0x148798.
  - 0x1486a4 hooks before `addu a0,a0,a2` (freeplay), with fp added at 0x1486ac, so `X' = rec-0x1a0-fp` is right.
  - 0x147c0c / 0x147c10 are reached by branches from 0x147bac / 0x147bc8 that skip the 0x147c04 hook. They then use a2 from the guarded 0x147b54, which is correct.
  - Other fix12 sites: 0x1108e8 (a2), 0x1424bc (a1), 0x1441b4 (a1), 0x14bc2c (a2), 0x14c114 / 0x14c14c (s1), 0x14f5ac / 0x14f5fc (a2), 0x14fb44 (s3 = 12L, a0 = SAVE; s3 is reused for +0x1a2 / +0x1a3 / +0x1a5 / +0x1a6 at 0x14fbc8 / 0x14fcdc / 0x14fdc0 / 0x14fddc, covered), 0x1d14cc (a2), 0x1d1ddc (s1), 0x1dee90 (a1; also covers sb 0x1deeac and lbu 0x1deec0).
  - Raw sites 0x14924c / 0x14bd6c / 0x14be40: the raw level is not used again after `*3`.
  - Area sites: 0x1268e8 (s1 = SAVE, 0x126878), 0x1a45fc (s5 = SAVE, 0x1a45a4), the others use a just-loaded SAVE. The writer 0x1481e0 has a3 = 2·area and fp.
- **Save hooks:**
  - 0xc6fbc has t1 = staging and t0 = size. These are preserved across the leaf checksum 0xc6c78. net's `jal 0xc6fc4` follows directly, with no overlap.
  - Wrap delay slots execute before PRE as assumed: 0xc7150 (`addiu a2,a2,4`) and 0xf6b14 (`lw a0,0x120(a0)`).
- **Flow hooks:** 0x12d9d4 runs after FR2 (0x12d9c4) with s6 set at 0x12d9c8; 0x12dbe4; 0x125fe4 (a0 = next, `beq a0,a2` at 0x125fec). 0x125fe4 mirrors the stock 0x126030..0x1260b0 sequence except for the gp-0x4798 "active door" test, which is replaced by `level_unlocked`.
- **Same-function interplay is consistent:**
  - Results: BH 0x147718 / 0x147720 / 0x147d58 (skips the chapter block in BH) / wrap 0x147e6c.
  - Area start: FR2 then A2.
  - Door handler: FR1 at entry returns outside the hub; A2 later.
  - The only conflict is finding 2 (BH HK4).
- **C replaces:** 0xff61c / 0xff7a0 / 0xff964 do not collide with any other file.
- **D1 shop:**
  - 0x12fd74 (`lw a0,0x12c(s2) ; lw a0,0x14(a0)`) and 0x10d478 (`addiu sp,sp,-0x20 ; ori a0,zero,1`) are clean.
  - `lsw1_diner_tick` is called by game code through area record +0x1c. Its compiled code uses only $f0 / $f1, so the ABI is safe.

## 2. Save block
- **The LSW2 block is untouched:** 0x408 bytes plus its checksum at file+0x40c. The stock check is 0xc6f8c..0xc6fa8.
- **Every size use was found and handled.**

  | site | size | handling |
  |---|---|---|
  | 0x114094 / 0x1140a4 | 0x408 | init → 0x808 → dataBufSize 0x810 (0x4d6d0..0x4d87c, dataBuf carved from the boot bump heap) |
  | 0x1140c4 | 0x408 | registered size; stays 0x408 (checksum length) |
  | 0xc6c48 / 0xc6c50 | 0x40c | staging alloc → 0x80c |
  | 0xc7150 | 0x40c | save → 0x80c; the utility writes hdr + 0x80c = 0x810, memset with dataBufSize at 0x4cf18 / 0x4d188 |
  | 0xc6f10 | 0x40c | load → 0x80c (0x4cdb8 memcpy) |
  | 0x1100e8 | 0x408 | new-game memset; POST resets ours |
  | 0x10d580 | 0x408 | shadow compare (finding 5) |
  | 0xf4164, 0x10de88 | 0x408 | net sync (finding 3) |

  No other 0x408 / 0x40c / 0x410 save use exists. The other 0x410 hits are unrelated structs.
- **Tail layout:** HDR 8 + payload 0x3c0 + checksum 4 ≤ 0x400.
- **Validation:** magic, version, length bounds, and a word-sum checksum. A bad tail gives defaults.
- **Stale data:** dataBuf is cleared before an accepted load (state 0xf, same test as 0x4dde0).
- **Requests:** 0x4dde0 and 0x4de2c are each called once (0xc6f10, 0xc7150).

## 3. Guards (my own scan, not A2's list)
- **Result:** the scan of all 204 SAVE materialisations (including precomputed SAVE+k bases) found exactly one unguarded site that can run in an LSW1 level: 0x1d8ebc (finding 2).
- **Write-ups:** the 0x1265c0 snapshot restore writes `snap+0x1a0+12L` and `+0x12+2·area`. The 0xf6b14 caller is wrapped, and the other caller 0x12686c passes a1 = 0.
- **Unguarded but safe:**

  | sites | why safe |
  |---|---|
  | 0x126d50, 0x126ec0..0x126f50, 0x127024, 0x1270a8, 0x127140, 0x14f214 / 254 / 37c / 3d0, 0x1efb84.. | episode-table based; ep = -1 for LSW1, so 0x126d80 / 0x14effc exit, and 0x1efb.. is hub 0xb0 only |
  | 0x146db0, 0x14a464, 0x14a564, 0x148374 | index by res+0xf5, which stays -1 when ep = -1 (0x1477b4, 0x147ab4) |
  | 0x10ba60, 0x1e47f4 | extras table |
  | 0x1e3eec | 0..31 loop |
  | 0x110188 | new game |
  | 0xff710, 0xff7dc | dead: C replaced their functions |
  | 0x151d90 | hub-only (caller 0x158550) |
  | 0x153f40 | boss levels only (type 0x40) |
  | 0x153fac | delay-slot read inside 0x1a1 + 12·50 < 0x408; value unused unless type 0x40 |
  | 0x1d8e10 | SAVE+0x320+16·ep, ep = -1 |

## 4. Table moves
- **Check:** I relocated the output BOOT and looked for every HI16/LO16 pair and R32 still resolving into the six old ranges. None does. The three hits the heuristic reported are mis-pairings across branch paths; the real HI is the delay-slot `lui 0x13`, so 0x127ab8 and 0x1e1ab0 resolve to 0x388150 / 0x384a90.
- **Near-range references are separate data, not end sentinels:**
  - 0x249794
  - 0x3707b0 / 0x3707c8 / 0x3707d0 (u32[8] stud carry, indexed below 0x3707f0)
  - 0x381610..0x381628
  - 0x3815f0
  - 0x39dd00
  - 0x2531dc (start spline name)
- **gp-relative access is impossible:** gp = 0x262868, and every moved range lies outside ±32 KB of it.
- **Symbols and literals:** no game_syms name or C literal points into a moved range, apart from the dropped and aliased ones. bh_chars.c / bh_crowd.c / fr_mode.c mention the addresses only in comments.

## 5. Memory
See finding 1.
- **Save buffers:** the savedata buffers add 0x800 to the boot bump heap, which is negligible.
- **Size check:** the 24 MB user partition easily holds the 4.0 MB module; the problem is the heap headroom, not loading.

## 6. Per-frame code
- **lsw1_flow.c has no per-frame code.** Each hook runs only at an event:
  - 0xf6b1c sits in the level-change path 0xf6ab0..0xf6b2c (area teardown).
  - 0x12d9d4 and 0x12dbe4 run once per area start; `diner_locks` runs once per Diner load.
  - The door handler 0x125d3c runs only when next == -1 (0x125d64), on a door trigger.
  - Results run at level end.
- **Per-frame elsewhere:**
  - D1's `lsw1_diner_tick` (lsw1_shop2.c) is per frame, by design, and only in the Diner.
  - Some A2 guards sit on per-frame draw paths: HUD 0x1441b4, status screen 0x14bc2c / 0x14bd6c / 0x14be40 / 0x14c114, menu 0x14fb44. Each costs one trampoline and a compare. This is not polling, but it is a per-frame cost.

# spec_msfree.md - "no new save on Memory Stick > ~2-4 GB" (LEGO Star Wars II PSP, ULUS10155 BOOT.BIN)

Addresses are Ghidra vaddrs (file offset = vaddr + 0x74). gp-relative globals: gp = 0x262868 at runtime in this Ghidra frame
(`-0x5500(gp)` = DAT_0025d368, `-0x54fc(gp)` = DAT_0025d36c).  F = fact (read in decompile/asm), G = guess.

## 1. Code path

### 1.1 Where free space is queried  [F]
`FUN_0004c98c` (0x0004c98c..0x0004ca78, 236 bytes, no direct caller: called through the save state machine / pointer) calls
`sceIoDevctl("ms0:", 0x02425818, &ptr, 4, 0, 0)` (stub 0x00218928, path string 0x0021e940 = "ms0:").  The in-arg is a pointer to an
SceIoDevInfo that lands in its stack frame at sp+0x24 (`sw a0,0x20(sp)`):
`{+0x24 maxClusters, +0x28 freeClusters, +0x2c maxSectors, +0x30 sectorSize, +0x34 sectorCount(=sectors per cluster)}`.
This is NOT sceUtilitySavedata SIZES/msFree: the game never uses mode 8.  Its savedata calls are mode 4 (LISTLOAD, 0x4cc30) and
mode 1 (AUTOSAVE, 0x4d02c) with overwriteMode 1 (0x2a27b8); the firmware does its own check there.  The failing check is the game's own.

### 1.2 The arithmetic (asm 0x4c9cc..0x4ca28)  [F]
```
4c9cc lw a0,0x30(sp)        sectorSize (512)
4c9d0 lw a1,0x34(sp)        sectorCount (64)       -> cluster = 32768 bytes
4c9d4 mult a0,a1 ; 4c9d8 mflo t1
4c9dc jal 0x4c934 (a0=t1)   FUN_0004c934: bytes the new save needs, rounded up to whole clusters
4c9e4 lw a0,0x28(sp)        freeClusters
4c9ec mult t1,a0 ; 4ca00 mflo a0     <-- 32-bit product freeClusters*clusterBytes  (OVERFLOW)
4ca04 addiu a0,a0,-2
4ca08 sw a0,-0x54fc(gp) ; bltzl a0 -> store 0      signed clamp: negative => 0
4ca14..4ca28  a0 = a0/1024 (signed, sra) ; sw a0,-0x54fc(gp)   => DAT_0025d36c = free KB
4c9e8..4c9fc  DAT_0025d368 (-0x5500(gp)) = FUN_0004c934(cluster)/1024 = KB needed for one new save (a few clusters, ~100-200 KB)
```
So `DAT_0025d36c = max((int)(freeClusters*clusterBytes) - 2, 0) / 1024`, all in 32-bit signed int.  (Equals max(freeKB-1,0) when no overflow.)

### 1.3 Propagation and the failing compare  [F]
- `FUN_0004d348` (poll/reset of the save-status struct): `uGpffffb288/-0x4d78(gp) = needKB (0x25d368 via uGpffffab00)`;
  if the utility reports ready (iGpffffaaf0 != 0) it sets `-0x782c(gp)=2`, `-0x7830(gp) (uGpffff87d0) = freeKB (via ab04 = 0x25d36c)`,
  `-0x7818(gp) (uGpffff87e8) = (0 < iGpffffab08)` (G: "a save for this game already exists/size>0").
- `FUN_000c3224` (0x000c3224): `if (87e8 == 0 && 87d0 < b288) show message 0x3eb` (not enough space): `lw a0,-0x7830(gp)
  ; lw a1,-0x4d78(gp) ; slt a0,a0,a1 ; beq a0,zero,skip` at **0x000c3278..0x000c3284**.  Same signed compare repeats in
  FUN_000c42f8 (0xc43d4), FUN_000c623c (0xc629c, 0xc62e8; pick the "no space" state 2) and FUN_000c3414 (0xc3574, red/green slot colour vs 0x93d8).
- Consequence of a wrapped/negative size: freeKB = 0 => `0 < needKB` => "not enough space", new save refused.
- Why copying a save from another device fixes it: once a save exists, `87e8 != 0` and every one of those compares is bypassed (F: the
  `iGpffff87e8 == 0` condition); overwriting never needed the check.  (the "existing = bypass" link to ab08 is G, the bypass itself is F.)

### 1.4 Why it fails above the 2 GiB / 4 GiB boundary  (cluster = 32 KB, need ~ 150 KB)  [F arithmetic, G on card free sizes]
product = freeClusters * 32768 as u32, interpreted signed:

| stick (assumed free) | freeClusters | true bytes | wrapped s32 | game freeKB | result |
|---|---|---|---|---|---|
| 2 GB (1.8 GiB) | 58,982 | 1,932,722,176 | 1,932,722,176 | 1,887,423 | OK |
| 4 GB (3.6 GiB) | 117,964 | 3,865,444,352 | -429,522,944 | 0 | FAIL |
| 8 GB (7.4 GiB) | 242,483 | 7,945,682,944 | -644,251,648 | 0 | FAIL |
| 16 GB (14.9 GiB) | 488,243 | 15,998,746,624 | -1,181,122,560 | 0 | FAIL |
| 32 GB (29.5 GiB) | 966,656 | 31,675,383,808 | +1,610,612,736 | 1,572,863 | passes by luck (wrap is mod 2^32 -> sign random) |
| 4 GiB exactly free | 131,072 | 4,294,967,296 | 0 | 0 | FAIL |
Any free space in [2 GiB, 4 GiB) is negative, and each following 4 GiB window is negative for its upper half.  That matches "about 4 GB" sticks
(a 4 GB stick has 3.x GiB free).  Fix is unconditional: the 64-bit true value is always the right answer.

(Secondary, same pattern, unproven consumer [G]: FUN_00009120 at 0x9120 `local_10*local_c*local_18` = sectorSize*sectorCount*freeClusters stored
 at `*(param_1+0x20)` (0x9198-0x91b0, plain `mult/mflo`, 32-bit) via the device descriptor at 0x23b27c (vtable word 0x23b280).  I did not find a reader of +0x20; it is a file-device layer,
 not the save screen.  Not patched.)

## 2. Minimal fix

### 2.1 Preferred: in-place byte patch (12 words, no new code, no framework needed)  [tested only by disassembly]
Idea: compute free KB directly as `min(freeClusters, 0x3fffff) * (clusterBytes>>10)` (<= 2^27 KB, cannot overflow), then `-1` and clamp at 0
(identical to the original's `-2 bytes, >>10` for every non-overflowing case, and 0 for a full stick).  Free-cluster counts above 4M (128 GiB at 32 KB) are
reported as 128 GiB: "plenty".  Everything after (needKB compare) is unchanged.

File offset = vaddr + 0x74.  All other words in 0x4c9e4..0x4ca2c stay as is (a1/a2/a3/t1 are dead there; a0 is reloaded; v0=3 return unchanged).

| vaddr | file off | old bytes | old asm | new bytes | new asm |
|---|---|---|---|---|---|
| 0x0004c9ec | 0x4ca60 | 18 00 24 01 | mult t1,a0 | 83 32 09 00 | sra a2,t1,10 |
| 0x0004ca00 | 0x4ca74 | 12 20 00 00 | mflo a0 | 28 00 a4 8f | lw a0,0x28(sp) |
| 0x0004ca04 | 0x4ca78 | fe ff 84 24 | addiu a0,a0,-2 | 40 00 05 3c | lui a1,0x40 |
| 0x0004ca08 | 0x4ca7c | 04 ab 84 af | sw a0,-0x54fc(gp) | ff ff a5 24 | addiu a1,a1,-1 |
| 0x0004ca0c | 0x4ca80 | 01 00 82 04 | bltzl a0,0x4ca14 | 2b 38 a4 00 | sltu a3,a1,a0 |
| 0x0004ca10 | 0x4ca84 | 04 ab 80 af | sw zero,-0x54fc(gp) | 0b 20 a7 00 | movn a0,a1,a3 |
| 0x0004ca14 | 0x4ca88 | 04 ab 84 8f | lw a0,-0x54fc(gp) | 18 00 86 00 | mult a0,a2 |
| 0x0004ca18 | 0x4ca8c | 83 2a 04 00 | sra a1,a0,10 | 00 00 00 00 | nop |
| 0x0004ca1c | 0x4ca90 | 82 2d 05 00 | srl a1,a1,22 | 12 20 00 00 | mflo a0 |
| 0x0004ca20 | 0x4ca94 | 21 20 85 00 | addu a0,a0,a1 | ff ff 84 24 | addiu a0,a0,-1 |
| 0x0004ca24 | 0x4ca98 | 83 22 04 00 | sra a0,a0,10 | 2c 20 80 00 | max a0,a0,zero |
| 0x0004ca28 | 0x4ca9c | 04 ab 84 af | sw a0,-0x54fc(gp) | 04 ab 84 af | sw a0,-0x54fc(gp) (unchanged) |

(Check: bytes verified against `tools\mipsdis.py`; movn/max/sltu are valid Allegrex.)  Apply to a copy of BOOT.BIN
(`work\inject\in\BOOT.BIN` == backup), e.g. python: `d[off:off+4]=bytes.fromhex(...)` per row.  It does not touch relocations (gp-relative / register ops only) and is
independent of the inject.py blob (but note the BH build starts from the same BOOT.BIN, so both can be combined: the patch region is not hooked by any listed hooks).

### 2.2 Alternative: hook (if the lead prefers all changes via inject.py)
`work\bh_src\bh_msfix.c` (+ `hooks_msfix.txt`: `hook 0x0004ca00 bh_msfix_free`, `game_syms_msfix.txt`: none needed).  The handler replaces LO (regs[33]) with
`min((u64)clusterBytes(t1=regs[9]) * freeClusters(*(sp+0x28)), 0x7fffffff)`; the displaced `mflo a0; addiu a0,a0,-2` then feed the game's original clamp and /1024
(free KB capped at 2,097,151 KB = 2 GiB, exact below that).  Syntax-compiled with the project's zig flags (not linked/injected, not added to build_bh.sh / hooks_all.txt).

## 3. PPSSPP 1.20.4  [F from source v1.20.4 via fetch, F for the local files]
- `PPSSPP\assets\compat.ini` has `[ReportSmallMemStick]` with `ULES00479 = true` and `ULUS10155 = true` (under "LEGO Star Wars II: The Original Trilogy").
  The local `memstick\PSP\SYSTEM\ppsspp.ini` has `MemStickSize = 16` (GB) and `MemStickInserted = True`.
- `sceIoDevctl 0x02425818` (ms0:/fatms0:) in PPSSPP 1.20.4 does NOT use the memstick size at all: `freeSize = FAKE_FREE_SPACE = 1.5 GiB`, `sectorSize=0x200`,
  sectorCount=64, `maxClusters = freeClusters = maxSectors = (freeSize*95/100)/(512*64)` (~46,000 clusters).  Free = ~1.43 GB < 2 GiB: no overflow,
  with or without the compat flag.  The ReportSmallMemstick flag only changes `MemoryStick_FreeSpace()` (used by sceUtilitySavedata GetSizes/GetSize), capping the stick size for
  Harry Potter etc.; the game does not use those.
- => The bug does NOT reproduce in PPSSPP 1.20.4 with default settings, with the compat flag, nor with a large MemStickSize setting.  It is a real-hardware (large stick) issue only.
  (Compat entry is probably a precaution for the savedata-utility path.)
- Test plan: PPSSPP cannot be set to report a large devctl free size.  To test the fix, build two test BOOT.BINs and use a clean `PSP\SAVEDATA` (no ULUS10155 save): 
  (A) unfixed + test-only force: change `lw a0,0x28(sp)` at 0x4c9e4 (file 0x4ca58, bytes `28 00 a4 8f`) to `lui a0,0x2` (`02 00 04 3c`) => freeClusters=131072 = exactly 4 GiB -> expect
  "not enough space" on first save; (B) fixed (2.1) with the same test force also applied at 0x4ca00 (file 0x4ca74) => expect normal save creation.  Alternatively a hook that sets *(sp+0x28) before 0x4c9e4.

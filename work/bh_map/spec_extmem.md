# spec_extmem - extended memory (PSP-2000/3000/Go, 64 MB) for LSW2 PSP (ULUS10155)

Status: static analysis only. No game file / build touched. Ghidra addresses are BOOT.BIN module-relative
(work\dump_psp\*.c, work\asm_psp\*.asm). Confidence tags: [V] verified in code, [U] unverified/from memory.

## 0. Headline findings

1. The game does NOT hard-code a 24 MB world. It sizes its single big pool from `sceKernelMaxFreeMemSize()`
   at boot, and the developers already left a 64 MB path (a +3 MB NuHeap bonus when the pool > 40,000,000 B).
   So the ONLY thing missing to make the game "use 64 MB" is getting the firmware to give it a 52 MB user partition,
   i.e. PARAM.SFO MEMSIZE=1. [V]
2. Everything after that auto-scales (game/level buffer is "whatever is left"). There is no evidence of fixed
   streaming/level-buffer constants that need patching for capacity. [V for the pool chain, see s1]
3. Honest expectation: the engine is a linear bump allocator that is reset per level and loads from UMD; extra RAM
   gives HEADROOM (mods with more chars/assets, the BH mod's own additions), not automatically "smoother" gameplay.
   Real stall reduction needs new caching code (category b-ish, new engine behaviour); not in the default proposal.

## 1. How the game sets memory up

Import stubs (parsed from .sceStub / .rodata.sceNid of BOOT.BIN, NIDs in sceNid table):

| stub | NID | function |
|---|---|---|
| 0x218850 | 237DBD4F | sceKernelAllocPartitionMemory |
| 0x218860 | 9D9A5BA1 | sceKernelGetBlockHeadAddr |
| 0x218868 | A291F107 | sceKernelMaxFreeMemSize |
| 0x218880 | F919F628 | sceKernelTotalFreeMemSize |
| 0x218858 / 0x218878 | 7591C7DB / F77D77CB | SetCompiledSdkVersion / SetCompilerVersion |
| 0x218840 / 0x2187e0 | C07BB470 / 623AE665 | sceKernelCreateFpl / sceKernelAllocateFpl |
| 0x2187b8 | 446D8DE6 | sceKernelCreateThread |

Call sites (only these use the memory syscalls):
- `0x0 user_main`: sets SDK ver 0x02070010, creates thread "user_main" (entry 0x10c, prio 0x20, stack = 64 KB
  (`DAT_0025ae7c`=64 <<10), attr 0x4000|0x80000000 (`DAT_0025ae78`=0x4000)). Fixed 64 KB main stack. [V]
- `0x4c8 UserSbrk`: `AllocPartitionMemory(2,"UserSbrk",3,0x10000,0x1000)` - 64 KB block for the libc malloc fallback. Fixed. [V]
- `0x43648 NuInitHardware-ish PSP init (called from 0xf3da8 at 0xf3e74: li a0,0x4000 ; a1=gp-0x4a08 ; a2=gp-0x4a0c ; a3=1)`:
  1. `jal 0x218868` (0x437c0) = MaxFreeMemSize; `s3 = max - 0x80000` (0x437c8 `subu s3,v0,s6`, s6 = 0x80000, "SCE Reserved Size").
  2. `CreateFpl("MallocFpl", part 2, attr 0, size=s3, 1 block)` (0x437e4) then AllocateFpl -> the "Big Buffer"
     (ptr -> `gp-0x4a08`, size -> `gp-0x4a0c`); memset to 0.  So the big pool = ALL free RAM minus 512 KB. [V]
  3. NuHeap: `if (pool > 40000000 && heapArg != -1) heapArg += 0x300000;` (0x43890: `lui a0,0x262 ; addiu a0,a0,0x5a00 ; sltu a1,a0,s7 ; bne -> 0x43940`;
     0x43944 `lui a1,0x30 ; addu s4,s4,a1`). `heapArg` = 0x4000 from 0xf3e70. Then `FUN_00007be4(&ptr,-1,heapArg)` carves the NuHeap
     from the start of the big buffer and `FUN_00004890` stores it in `iGpffff80a4` (the NuMemAlloc heap).
     => NuHeap = 0x4000 (16 KB) on a 32 MB model, 0x304000 (~3.1 MB) when pool > 40 MB. [V]
  4. Logs "Big Buffer Size / SCE Reserved Size / Free Memory / Max Allocation" via 0x4358c (TotalFree 0x218880 + MaxFree).
- `0xf3d80` (right after init): `game buffer cur (gp-0x67d8 = iGpffff9828) = bigbuf ptr (iGpffffb5f8); game buffer end (gp-0x67b4 = iGpffff984c) = ptr + size (iGpffffb5f4)`.
  So the "game buffer" (everything non-heap) is the remainder of the big pool. [V]
- `0x442ac` (called at 0xf3e..., args are the game-buffer cur/end pair, "pspdat.dat" config list): bump-allocates, in this fixed order, from the game
  buffer: 0x18db0 (timebar/profiler), 0x4e2d0 (sound: DAT_0025d394 = 0x40 voices, 0x4fbe4/0x51718), 0x2e2fc (arg 0x400), 0x2f2e4 (scene buffer arg 0x200000 = 2 MB, `NuGScnBufferAllocAligned failed, scene buffer overrun`),
  0x32db4 (display lists / gscene), 0x27da4, 0x5577c (TerrTempMemory: 0xc800+0xc800+0x2000+0x600 = ~0x1AE00 B),
  0x19afc (0x80), 0x18d54, 0x4d4c8 (extra sound/ME buffer sized by `FUN_00002538`). Ends with `NuInitHardware : Insufficient buffer space` check. [V]
- Remaining game buffer is handed to bump allocators with `(&cur,&end,size)` signature: `GameBufferAlloc` 0x10fcd4 ("GameBufferAlloc: Out of memory"),
  `AIScriptBufferAlloc` 0xc90b4, `AISysBufferAlloc` 0xd3dd0 ("Level buffer not big enough"), `CreditBufferAlloc` 0x191184. All compare against an
  `end` pointer derived from the pool, never a literal. They are reset per level (linear). [V for allocators, reset-per-level inferred]
- `NuMemAlloc` 0x4898 (25 callers): uses NuHeap (`iGpffff80a4`) via 0x7e44, else libc malloc 0x20d18c (-> UserSbrk). Message "NuHeap: Out of memory" at 0x7d1c. A debug
  "Warning - alloc > 32MB" exists. [V]
- Texture/VRAM: slot-count limit `NuTexPspAllocTexture: Out of texture slots` (0x2df78); VRAM is the fixed 2 MB GE VRAM, unaffected by main RAM. Volatile mem
  (`NuPspVolatileMemoryLock`, 0x41a68/0x41b18) is the 4 MB volatile partition, unaffected. [V]

Not found: any `sceKernelTotalFreeMemSize`-driven branch (only logging), any hard cap on resident characters/models other than what fits in the game buffer,
any streaming ring buffer (the game appears to load whole levels linearly, no ring). Load stalls are therefore UMD I/O + decompression bound, not RAM bound.

## 2. What would help with 64 MB

(a) Capacity-only (safe; proposed defaults)
1. PARAM.SFO MEMSIZE=1 (s3). Alone this enlarges the big pool from ~18-20 MB to ~50 MB, turns on the existing +3 MB NuHeap,
   leaves ~30 MB extra game buffer free. Zero behaviour change; the 1000 ignores/never sees it (the game reads MaxFree dynamically). Risk: low.
2. (optional, tiny) Make the heap bonus apply also when the pool is "large enough" for the BH mod rather than the odd 40,000,000 threshold:
   not needed; 64 MB pool ~ 52 MB > 40 MB already.
3. (optional, medium effort) Raise the 2 MB scene buffer arg (0x200000 passed in the 0x442ac arg list, `local_58`, item id 8 in the pspdat list:
   `li a0 ...` in 0xf3da8 list `local_388 = 0xa5000` ... the item 8 value = 0xa5000? see below) only if the BH mod overflows it. Not needed for stock.
   NOTE: in the config list built at 0xf3da8, id 8 value is 0xa5000 (= 676,864) and id 0x20 value 5; the 0x200000/0x400 defaults in 0x442ac apply when ids 8/0x18 are absent. Verify before touching.
4. Optional caching ("don't free character/sound banks between levels, keep last level's resident set") = real smoothing, but is new engine logic with
   fragmentation/ordering risks: NOT proposed as default; needs a design + owner OK.

(b) Changes gameplay/visuals - REQUIRE OWNER APPROVAL, NOT defaults
- More simultaneous characters/models, bigger free-play rosters, longer draw distance / LOD distance, extra NPC/particle counts, more texture slots, larger
  particle pools. These change the game's output and could break 1000 parity; all of them need per-model gating (see s3) and should be opt-in toggles.

## 3. Mechanism

### 3.1 Current PARAM.SFO (LEGO Star Wars II - PSP\PSP_GAME\PARAM.SFO, 472 bytes) [V]
Header: magic `00 50 53 46`, ver 0x0101, key_table_off 0xB4, data_table_off 0x120, entries 10. Keys (alphabetical, as required by the format):
BOOTABLE=1(int), CATEGORY="UG", DISC_ID="ULUS10155", DISC_NUMBER=1, DISC_TOTAL=1, DISC_VERSION="1.01", PARENTAL_LEVEL=4(int),
PSP_SYSTEM_VER="2.71", REGION=0x8000(int), TITLE="Lego Star Wars II: The Original Trilogy". **No MEMSIZE key.**
Note: PSP_SYSTEM_VER 2.71 matches SDK 2.7.

### 3.2 Exact rewrite
Add key `MEMSIZE` fmt 0x0404 (u32), len 4, maxlen 4, value 1, inserted alphabetically between DISC_VERSION and PARENTAL_LEVEL (the index must be
sorted; do not append). Procedure (rebuild, don't patch in place, everything shifts):
1. entries -> 11; index table = 0x14 + 11*16 = 0xC4 bytes -> key_table_off = 0xC4.
2. key table: existing keys + `MEMSIZE\0` (8 B), 4-byte padded; key_off per entry = offset in key table. New size: 105+8 = 113 -> pad to 116 (0x74);
   data_table_off = 0xC4 + 0x74 = 0x138.
3. data table: each entry keeps its maxlen; data_off recomputed sequentially; MEMSIZE data = 4 bytes `01 00 00 00` (int32 LE). Total file = 0x138 + sum(maxlen) = 0x138 + (4+4+16... existing data size 472-0x120=0x C8=200 ... +4) = 0x138+204 = 516 bytes.
4. Header fields: key_table_off, data_table_off, count. Python: `struct.pack('<4sIIII', b'\0PSF', 0x101, ktab, dtab, 11)`, entry `struct.pack('<HHIII', key_off, fmt, len, maxlen, data_off)`.
   Easiest: parse the 10 entries, add the 11th, re-emit. Validate by re-parsing + comparing the other 10 values. (I can write tools\sfo_add_memsize.py when approved.)
5. The file lives in the repack input (work\repack...), rebuild ISO; the sized change shifts ISO layout, so use the existing repack tool, not an in-place byte patch.

### 3.3 Who honours it
- PPSSPP [V, source]: Core/PSPLoaders.cpp `UseLargeMem(int memsize)`: `if (memsize != 1) return;` and when model != PSP_MODEL_FAT sets
  `Memory::g_MemorySize = Memory::RAM_DOUBLE_SIZE` (0x04000000); on FAT it logs "ignoring in PSP-1000 mode". `InitMemorySizeForGame()` calls
  `UseLargeMem(g_paramSFO.GetValueInt("MEMSIZE"))` for ISO/PBP (called from Core/System.cpp CPU_Init via `LoadParamSFOFromDisc`). Model comes from
  `g_Config.iPSPModel` (settings: System > Emulation... "PSP model"; ppsspp.ini `[SystemParam] PSPModel = 1`; current = 1 = PSP-1000, 2 = PSP-2000/3000).
  Sizes: `PSP_GetKernelMemoryBase()=0x08000000`, user memory base 0x08800000, `PSP_GetUserMemoryEnd() = 0x08000000 + g_MemorySize`;
  Core/HLE/sceKernelMemory.cpp `sceKernelMaxFreeMemSize()` = `userMemory.GetLargestFreeBlockSize()`. So with 64 MB: user range 0x08800000-0x0C000000 = 56 MB minus
  module/usersystemlib => MaxFree ~ 50-52 MB.
- Official firmware [U]: PSP-2000+ firmware reads PARAM.SFO MEMSIZE for UMD/PSN titles (psdevwiki PARAM.SFO page returned 403 here, could not cite; to be confirmed).
  PSP-1000 ignores it. Not seen to be restricted by game ID.
- CFW [U]: PRO/ARK/ME honour MEMSIZE and also offer "force extra memory" for homebrew; for ISOs behaviour = firmware's. Needs hardware test; none available.

### 3.4 Runtime detection
No detection needed: the game already calls `sceKernelMaxFreeMemSize` (0x43648) and every consumer derives from it. A 1000 yields ~18-20 MB pool, nothing changes.
If the BH mod needs to know (e.g., to enable optional (b) features only on 64 MB) read the already logged value: global at `gp-0x4a0c` (`iGpffffb5f4`, pool size) after init; >40,000,000 == 64 MB mode.
`sceKernelGetModel` is kernel-only (not importable); do not use.

### 3.5 BOOT.BIN patch points (only if wanted beyond MEMSIZE; none required)
| addr | current | purpose |
|---|---|---|
| 0xf3e70 | `li a0,0x4000` | NuHeap base size arg (16 KB) |
| 0x43890-0x43898 | `lui a0,0x262; addiu a0,a0,0x5a00; sltu a1,a0,s7` | 40,000,000 threshold |
| 0x43944 | `lui a1,0x30` | +0x300000 heap bonus (3 MB) |
| 0x437c8 | `subu s3,v0,s6` | pool = MaxFree - 0x80000 |
| 0x437c0 / 0x437e4 | `jal 0x218868` / `jal 0x218840` | MaxFree / CreateFpl |
inject.py: `--wrap 0x437c0=-,post_maxfree` to read/adjust the MaxFree return (regs[2]) - safest hook; e.g. cap or raise heap. A bigger heap on 64 MB = change `lui a1,0x30` via
`--word`/patch to 0x60 (6 MB); only needed if the BH mod makes many NuMemAlloc calls (heap exhaustion shows "NuHeap: Out of memory\n", 0x7d1c).
Note: NuHeap carve is from the front of the pool; GameBuffer shrinks equally. Capacity-only.

## 4. PPSSPP test plan
1. Baseline: ppsspp.ini `[SystemParam] PSPModel = 1` (or UI), run unmodified game, read log "Big Buffer Size ... [xx.xx]" and "Free Memory/Max Allocation"
   (printed via 0x43478 -> sceIoWrite stdout; visible in PPSSPP Debug>Log, tag HLE/ sceKernel stdout).  Expect ~18-20 MB pool.
2. Set PSPModel=2 (PSP-2000/3000) WITHOUT MEMSIZE: PPSSPP keeps 32 MB for ISO games unless MEMSIZE=1 (g_MemorySize stays RAM_NORMAL_SIZE). Pool unchanged.
3. Put PARAM.SFO with MEMSIZE=1 in a copy of the ISO (separate copy, not the live one), PSPModel=2: expect "Big Buffer Size" ~ 51-52 MB (pool > 40,000,000) and NuHeap 0x304000.
   Confirm by Debugger > Memory view: the FPL block address in `gp-0x4a08`, size at `gp-0x4a0c` (read u32 at the gp-relative addr = 0x262868-0x4a0c = 0x25DE5C? recompute gp from module load base),
   or breakpoint at 0x043890 and read s7 (= pool size), or Debugger > Kernel Objects: Fpl "MallocFpl" size.
4. PSPModel=1 with MEMSIZE=1 SFO: must still be 32 MB (log "ignoring in PSP-1000 mode") and game must boot identically => proves 1000 safety.
5. Regression: play a level, level switch, free-play, save/load, 2P: no crash on either model; compare frame time/load time (expect equal; gains only from future caching).

## 5. Risks
- MEMSIZE on real PSP-2000+ with CFW: some CFW/firmware combos reportedly mis-handle (U); test on hardware before shipping.
- Modules positioned above 24 MB if the kernel uses a different layout with 64 MB: none expected, game is a relocatable PRX and uses malloc/FPL.
- The 64 MB path (+3 MB heap) was probably tested by devkit only at LSW2 time; a latent bug in the >40 MB branch is possible but the code at 0x43890-0x43968 is trivial.
- SFO rewrite: mis-sorted index or wrong data_table_off => black screen / "corrupted data" on firmware; PPSSPP is lenient, real PSP is not. Validate with a second parser (e.g. psp-sfo tool).
- Because UMD I/O dominates, owner may see no perceptible smoothness change; manage expectation.

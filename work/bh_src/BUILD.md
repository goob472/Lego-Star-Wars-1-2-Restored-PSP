# BUILD.md - Bounty Hunter restore, integrated build (PSP ULUS10155 BOOT.BIN)

## Result
`RESULT: all checks passed` (full log: `work\inject\out_bh\verify_bh.txt`).
- Allegrex opcode check: 2432 code words, 0 unsupported (also over relocated .text + trampolines).
- Runtime relocation simulation: blob after loader relocation == C relink at the simulated base, IDENTICAL (10992 bytes).
- Every hook/wrap/word site disassembled as intended (27 HOOK, 13 WRAP (logged as JAL-REDIRECT + WRAP block), 2 WORD-REDIRECT blocks in the log). All former `jal` redirects are now `wrap` (see "ABI fix").
- Output: `work\inject\out_bh\BOOT.BIN` = `EBOOT.BIN`, 3,011,520 bytes (original 2,961,664), sha256 339f6d734c95f471abda46be7b6c5f8d8bc685e785af6019a781c94928dbdb08 (after the ABI fix; the first build was 2,995,872 bytes / 3132096123...).
- `work\inject\in\BOOT.BIN` is byte-identical to `PSP_UNPACKED_BACKUP\PSP_GAME\SYSDIR\BOOT.BIN` (sha256 605e3c2c...0300); nothing was copied. Neither `LEGO Star Wars II - PSP\` nor `PSP_UNPACKED_BACKUP\` was touched.

## Blob size
- C blob (after ABI fix: 11056 bytes, 704 relocs, 13 wrap trampolines of ~292-295 words each; figures below are from the first build): 10992 bytes (0x2af0) at vaddr 0x3ad700 (new PT_LOAD #2); relocs in the blob: 690 (R_MIPS_26 = 133, HI16 = 258, LO16 = 299, R_MIPS_32 = 0).
- Whole new segment incl. 27 hook trampolines (146 words each): filesz = memsz = 0x6890 (26,768 bytes). `.rel.inject` 0x1740 bytes, `.rel.text.inj` 0xd8 bytes; loader simulation applied 786 new relocation entries.

## Exact build command
From the project root (`work\bh_src\build_bh.sh` assembles the flags from `hooks_all.txt`):
```
sh work/bh_src/build_bh.sh
```
which runs
```
python tools/inject.py --in work/inject/in/BOOT.BIN \
  --src work/bh_src/bh_core.c --src work/bh_src/bh_coexist.c --src work/bh_src/bh_flow.c --src work/bh_src/bh_winlose.c \
  --src work/bh_src/bh_gates.c --src work/bh_src/bh_hud.c --src work/bh_src/bh_chars.c --src work/bh_src/bh_menu.c \
  -I work/bh_src --syms work/bh_src/game_syms_all.txt \
  --hook 0x00110730=hk_flag_start ... (one --hook/--jal/--word per hooks_all.txt line) \
  --out work/inject/out_bh
```
(tools\rt\rt.c and bh_abi.c are linked automatically; `bh_abi.h` is found through `-I work/bh_src` forwarder -> tools\rt\bh_abi.h.)
`work\bh_src\mkall.py` regenerates `hooks_all.txt` and `game_syms_all.txt` from the per-module files (run from work\bh_src).

## Merged inputs
- `game_syms_all.txt`: 89 symbols from game_syms.txt + 7 module files; checked: no name with two addresses, no address with two names, no duplicate lines. (The lowercase demo entries `game_bh_flag`, `game_func_3628`, `game_restart_110730` live only in work\inject\src\game_syms.txt, not in work\bh_src, so nothing to remove; GAME_bh_flag is the only name for 0x25c324.) Extern declarations of shared names (GAME_text_table, GAME_cur_screen, GAME_hud_char_icon, GAME_next_level, GAME_freeplay, GAME_players, GAME_char_base/count, ...) have identical types in all modules.
- `hooks_all.txt`: 42 active entries = 27 hook + 13 jal + 2 word (+1 commented-out dropped entry).

## Hook table (sorted by address)
| addr | kind | symbol | module |
|---|---|---|---|
| 0x000c2600 | jal | bh_menu_register | menu |
| 0x000f5fd4 | hook | bh_h8_level_change | winlose |
| 0x000f632c | jal | flow_party_ai_init | flow |
| 0x000f991c | hook | bh_g02_spawn_gate | gates |
| 0x000fab10 | hook | bh_g03_slots_gate | gates |
| 0x0010acec | hook | flow_hub_select | flow |
| 0x0010ee44 | hook | hk_hud_limit | coexist |
| 0x00110730 | hook | hk_flag_start | coexist |
| 0x00114d5c | jal | flow_player_ai_init | flow |
| 0x00127cbc | jal | bh_g06_list_wrap | gates |
| 0x00127ce8 | jal | bh_g06_list_wrap | gates |
| 0x00127d68 | hook | bh_g06b_reload_list | gates |
| 0x00128d80 | hook | flow_music_gate | flow |
| 0x0012dd84 | jal | flow_start_spline_apply | flow |
| 0x0012de8c | hook | flow_hub_clear | flow |
| 0x0012dfec | hook | flow_seg_hook | flow |
| 0x0012f360 | jal | flow_cutscene_gate | flow |
| 0x0012f420 | jal | flow_start_splines | flow |
| 0x0013c298 | hook | bh_h1_win_check | winlose |
| 0x0014166c | jal | bh_h7_set_state_guard | winlose |
| 0x00144200 | hook | hk_hud_limit | coexist |
| 0x001442a4 | jal | bh_timer_tramp | hud |
| 0x00144628 | hook | hk_music_cache | coexist |
| 0x00147350 | hook | hk_retry | coexist |
| 0x00147364 | jal | flow_restart | flow |
| 0x0014754c | hook | bh_h9_award | winlose |
| 0x00147718 | hook | hk_results_snapshot | coexist |
| 0x00147720 | hook | flow_results_copy | flow |
| 0x00147d58 | hook | bh_h3_results_arm | winlose |
| 0x00147e6c | jal | bh_h3_queue_screen | winlose |
| 0x00156f40 | jal | bh_menu_tick | menu |
| 0x00159048 | hook | bh_g15a_title | gates |
| 0x0015942c | hook | bh_g15b_lines | gates |
| 0x0015c31c | hook | bh_h5_victory | winlose |
| 0x0019d378 | hook | bh_chars_loader_hook | chars |
| 0x001d2134 | hook | hk_collect_a1 | coexist |
| 0x001d3998 | hook | hk_collect_a3 | coexist |
| 0x001d3fbc | hook | hk_collect_a0 | coexist |
| 0x001d8ec0 | hook | hk_timeout_limit | coexist |
| 0x001def28 | hook | hk_counter_off | coexist |
| 0x00255ac4 | word | flow_get_MissionMode | flow |
| 0x00255ad0 | word | flow_get_MissionWon | flow |
(0x0018bb00 `bh_menu_door` was dropped, see below.)

## Conflict checks (step 4)
- No two entries on one address; no overlapping windows (hook = ADDR..ADDR+7, jal/word = 4 bytes). Adjacent but non-overlapping: 0x147718 (coexist) and 0x147720 (flow) - see tool fix 3.
- Every `hook` site re-checked in work\asm_psp: neither displaced instruction is a branch/jump, ADDR is not in a delay slot, and no branch/jump anywhere in the 5648 functions targets ADDR+4 (targets on ADDR itself are fine and exist at 11 sites). Every `jal` site holds the expected `jal X` (X as in the module comments) and both `word` slots hold 0x001b83c0 / 0x001b83c8.
- No priority-based drops were needed beyond what the modules had already done (each module dropped its own overlapping lines; the dropped lists in their NOTES match the merged file).

## Changes made by the integrator
1. bh.h: added `extern volatile s32 bh_saved;` (defined in bh_coexist.c); removed the ad-hoc extern in bh_winlose.c.
2. bh_menu.c: `BH_DOOR_LOCK` = 0 (decision: never lock the BH door). Because the handler is then a no-op, hook `0x0018bb00 bh_menu_door` was dropped from hooks_all.txt (kept commented, and still present in hooks_menu.txt); `bh_all_unlocked()` is now under `#if BH_DOOR_LOCK`. Set it back to 1 and re-enable the line to restore the lock.
3. tools\inject.py verify(): "changed ranges" check now coalesces touching allowed windows. Two hooks at ADDR and ADDR+8 (0x147718 and 0x147720) produce one contiguous 16-byte diff run that the per-window test rejected ("unexpected change at 0x147792"). Pure verifier fix, no change to output bytes.
4. bh_hud.c: `__builtin_sqrtf` became an undefined `sqrtf` under -fno-builtin; replaced by inline `sqrt.s` (supported on Allegrex).
5. bh_flow.c / bh_hud.c: the top-level asm blocks went into plain `.text` (16-byte aligned) and the linker padded the gaps with the word 0x04170001, which the Allegrex check rejects (synci). The blocks are now in their own `.text.<name>` sections with `.p2align 2` (`.pushsection`/`.popsection`), so no padding.
6. bh_gates.c / hooks_gates.txt, G06b: the hook at 0x00127c94 displaced an `addiu` that carries a LO16 relocation (inject.py: "displaced instruction carries a relocation"). Moved to 0x00127d68 (`lw a0,0x24(sp) ; sw a0,-0x63ec(gp)`, reached only if list2 != 0, both paths joined, not a delay slot, not a target). The handler now stores `*(sp+0x24) = *(sp+0x20)` before the displaced lw (same list2 := list1 effect; a no-op in the wrapped path where both already hold D).
7. bh_coexist.c, HK7 (0x001def28): the handler used inline `mtc1 $0,$f12`, but the trampoline restores all $f from regs[] after the handler, so the write would have been lost. Now `regs[BH_FREG(12)] = 0`. Header and NOTES of coexist corrected (trampoline does save/restore FPRs).
8. New files: game_syms_all.txt, hooks_all.txt, build_bh.sh, mkall.py, BUILD.md.

## Cross-module consistency (step 5)
- Linking succeeded with no undefined and no multiple-definition symbols: bh_pool/bh_pool_n (bh_chars.c), bh_start/bh_clear/bh_on/... (bh_core.c), bh_saved (bh_coexist.c), all hook/jal symbols defined exactly once. `bh_start_and_go` (flow) and `bh_menu_door` (menu, now unhooked) are defined but unused; `bh_time_limit_f` unused.
- "Needs from" coverage:
  - flow <- coexist (HK1 honours bh_keep_next): covered. gates <- flow (G05/G09/G10/G11/G12): covered by flow (0x10acec, 0x114d5c/0xf632c, 0x128d80, 0x12f360, 0x12dfec). gates <- winlose (G14/G16/G20): covered (0x15c31c, 0x13c298, 0xf5fd4). gates/hud <- coexist (G01/G07/G08, HK5/HK6/HK7, G18/G19): covered. hud <- gates (G15a): hook exists, appearance not verified (below). chars <- gates (G17): covered differently (loader hook fills list A, gates builds D lazily in the G06a wrapper).
  - menu <- chars (hub-valid pool): moot with BH_DOOR_LOCK=0.
  - Level records of the 10 BH levels need bit 0x10 at +0x2e (winlose NOTE): already true on PSP per spec_ids.md (all ten areas have flag byte 0x10), no patch needed.

## Remaining gaps / risks (from NOTES and my checks; nothing invented)
1. Save counters (winlose): PS2 recomputes the progress counters (+2 / +1 per done BH mission) in the load/new-game routine (PSP 0x00110338); not implemented. bh_h3_results_arm adds them only at first completion; after a reload the counters are not recomputed.
2. chars/gates mismatch for a single hunter: bh_chars.h promises `bh_pool[1]` = copy of `[0]` when one hunter qualifies, but the code only duplicates it in list A (A[1] = A[0]); list D (gates build_list_D iterates bh_pool_n) has no P2 duplicate. Only matters if fewer than 2 hunters pass the pool filter (model-slot/type tests at run time). Needs a decision by chars/gates.
3. bh_pool is empty in the hub (menu note) - irrelevant now that the lock is off, but any future hub-side use of bh_pool needs a hub pool.
4. bh_shuffle_seed is never set (co-op/net layer not part of this build; solo uses the game LCG).
5. HK11 asks for hint-table id 0x2b9 (text 697; the table at 0x253540 is hints, not music; it exists in the PSP table). No audio involved.
6. HUD/title look (unverified, no emulator): target icon placement (0, 0.055-y, scale 0.25) from PS2 constants; G15a title register map (s2..s5, s7, s1 and sp+0x70 buffer) medium confidence; 2x name scale/3-line briefing not confirmed.
7. Flow assumptions: GAME_cur_area equals the level struct passed to 0x12d9c0 / 0x1109f0; 0x83 bit 4 of door segments = "skip" and rebuilt on level load; freeplay forcing around 0x1149cc also affects callees 0xc9314/0x20cf60/0xcba2c (unchecked); only EndorBattle_A has a `bounty_start` spline.
8. Winlose: popup id 0x32 and results screen id 0x17 are PSP = PS2 + 2 assumptions; if bh_mission is cleared by H8 before the results call, the results page awards nothing (bonus 0x96, no done bit). Time-out path relies on stock code calling GAME_bh_flag_set(3) after HK4 supplies the limit.
9. Hook-site runtime risks that only an emulator can confirm: the 0x110730 entry hook (also reached from 0x1552e0 Challenge start; HK1 clears BH there by design), the fake-pointer tricks (HK4/HK5/HK6/HK8-10 redirect a base register to blob data; flow_music_gate), and `flow_seg_hook` shim reading $s1 (relies on the trampoline leaving $s-regs intact at the handler call - the trampoline only saves them, so this holds).
10. Hook stack frames are 288 bytes on the game stack per hook entry; hooks in deep call chains (0x1def28, 0x144200) were not stack-audited.

## ABI fix (--wrap)
First live test crashed on New Game (invalid access at ffffffff, PC 0x08813a7c / Ghidra 0xfa7c). Cause: `jal 0x000f632c` redirected `jal 0x001149cc`, whose
caller sets `$f12 = 1.0` (`lui a0,0x3f80 ; mtc1 a0,f12` at 0xf6320) and passes ints in a0-a3/t0-t3.  The C wrapper `int f(int,int,int,int)` is o32: it
dropped $f12 / t0-t3 and its own code clobbered them before calling the original.  Every plain C `jal` redirect has this risk, and a C callee may also
clobber the game's callee-saved float regs.

New hook kind in `tools\inject.py`: `--wrap ADDR=PRE,POST` (`-` = none; hooks_all.txt line `wrap ADDR PRE,POST`).  The existing `jal X` at ADDR keeps its
delay slot and goes (edited R_MIPS_26 entry, addr_seg 2) to a generated 288-byte-frame trampoline: save the whole register file into regs[] (GPR, hi/lo, $f0-$f31,
fcr31; regs[29] = caller sp, regs[31] = caller ra, regs[67] = skip flag = 0) -> `PRE(regs)` -> copy the caller's 4 stack words (0..12(sp)) into the arg area ->
restore EVERYTHING from regs[] -> if regs[67]==0 `jal X ; nop` with the exact game registers -> save the file again (results v0/v1/f0 included; regs[29]/regs[31]
not overwritten) -> `POST(regs)` -> restore everything, `jr` to the caller's ra (sp += 288).  PRE/POST are `void f(u32 *regs)`; bh.h has W_V0, W_A0..W_A3, W_T0..W_T3,
W_SKIP (=67).  PRE may edit arguments (also f12.. via BH_FREG), or set `regs[W_SKIP]=1` and write v0/v1/f0 to skip the original.  Limits: stack args beyond the first 4
words are not forwarded; handlers that need arguments after the call must stash them in PRE (callee clobbers a0-a3).  The build log prints for each wrap: site before/after,
the three `jal` targets (PRE / ORIGINAL = unchanged callee / POST), save/restore slot sets, and the Allegrex check covers the trampolines.
Since issue #73 (2026-12-15) the two one-sided shapes are shorter, with the same results: with POST `-` the trampoline pops its frame after the
restore and enters the original by `j X` with the caller's own ra and sp (the unwrapped call; it returns straight to the caller, no second save);
with PRE `-` it keeps only ra, regs[29], regs[67]=0 and the 4 stack words ($1 as scratch) before `jal X`. See the --wrap text in inject.py.

Converted sites (all 13 former `jal` redirects; old C wrapper -> PRE/POST):
| site | callee | handlers | behaviour |
|---|---|---|---|
| 0x147364 | 0x110730 | flow_restart_pre | BH restart: bh_start + next_level, SKIP original; else stock start runs with the real regs |
| 0x12dd84 | 0x125a44 | flow_start_spline_apply_pre | copy "mission_door" into start spline name, original runs |
| 0x12f420 | 0x1109f0(area) | flow_start_splines_pre/post | PRE keeps a0, POST overrides slot0 with bounty_start |
| 0x12f360 | 0x1a0e98 | flow_cutscene_gate_pre | bh_on(): v0=0 + SKIP |
| 0x114d5c | 0xf8cd0 | flow_player_ai_init_pre/post | PRE restore freeplay, POST force freeplay=1 |
| 0xf632c | 0x1149cc (f12=1.0, ints) | flow_party_ai_init_post | restore freeplay after (the crash site) |
| 0x147e6c | 0x146700 | bh_h3_queue_screen_pre | armed && a1==0x1a: add score bonus, a2 := first-time flag |
| 0x14166c | 0x110764 | bh_h7_set_state_guard_pre | bh_on(): SKIP |
| 0x127cbc, 0x127ce8 | 0x127a84(level,&l1,&l2) | bh_g06_list_wrap_pre/post | PRE keeps a0-a2, POST sets both lists to D |
| 0x156f40 | 0x1fb934 (no args) | bh_menu_tick_post | original first, then the menu trigger |
| 0xc2600 | 0xc2268 (empty varargs stub) | bh_menu_register_post | converted too: the stub preserves all regs, the C code would not |
| 0x1442a4 | 0xc7c2c (hud text, f12.., a0-a3,t0) | bh_hud_after_timer (POST) | replaces hand asm bh_timer_tramp, which did not preserve odd $f / fcr31 and shifted sp by 16 |
With bh_on() false (or the restart condition false) PRE/POST do nothing: pure pass-through with the exact original registers.

Direct calls from C into game code (audit; all int-only with <= 4 int args, checked in worksm_psp, float RETURN only for sin16):
GAME_bh_flag_start 110730, GAME_bh_flag_set 110764 (a0), GAME_rand 10fdd8, GAME_music_find 140874 (a0), GAME_find_door 11f710 (a0,a1), GAME_strcpy 50ac,
GAME_find_spline 16890 (a0,a1), GAME_text_copy 55d4 (a0,a1), GAME_cur_screen 10ac38, GAME_preload_sound 15a3cc (a0,a1,a2), GAME_award 8ea0 (stub), GAME_sin16 e250
(int arg, float result f0), GAME_sound 9c9fc (a0,a1), GAME_menu_push c2738 (a0,a1,a2), GAME_item_menu_top c639c, GAME_menu_save_cur c26d0 (a0), GAME_menu_clear c268c,
GAME_ui_enter 14ed50, GAME_ui_leave 140d20, GAME_char_unlocked ff7a0 (a0).  Float-arg calls were already through bh_call(): GAME_approach, GAME_text_draw,
GAME_hud_char_icon, GAME_hud_icon, GAME_prompts (bh_menu.c); the hud icon draw (formerly the asm bh_icon_thunk) now uses bh_call() too (bh_hud.c).
Callbacks the game calls into our C (bh_menu_init/draw/update, int args only): clang saves/restores $f20-$f23 itself, no other odd callee-saved $f is used (checked in the log).
Build: `sh work/bh_src/build_bh.sh` -> "RESULT: all checks passed"; blob 11056 bytes, 13 WRAP + 27 HOOK + 2 WORD blocks.

## HUD icon fix
Crash: `Invalid Memory Access ... PC 0x089417dc` (Ghidra 0x13d7dc, FUN_0013d6d8+0x104, right after `jal 0x214d8`, next call is the matrix multiply FUN_0000fab4 = host z_un_08813ab4).
**Root cause:** FUN_0000fab4 is pure VFPU: `lv.q`/`sv.q` on `auStack_80 = sp+0x20` of FUN_0013d6d8 (frame 0xa0). `lv.q/sv.q` need a 16-byte aligned address. Clang o32 only keeps sp 8-byte aligned, and bh_call() (frame 48) is entered from C code (and the --wrap trampoline, frame 288) with sp == 8 (mod 16) whenever the C frames sum to 8 mod 16, so the game's stack matrix was misaligned -> address error. Not an argument-mapping bug.
**Fix:** `tools\rt\bh_abi.c` bh_call now saves sp in $s1, does `sp &= -16` before the call and restores afterwards (benefits every bh_call user). bh_hud.c: the `BH_HUD_ICON` early return is removed (icon enabled by default); new readiness guard `GAME_cur_area != 0 && (GAME_hud_icon_alt(0x0025c65c) || *(u32*)(cur_area+0x1148) != 0)` (the sprite table 0013eb5c reads; absent in the intro crawl / loading).
**Register mapping of 0013eb5c (verified, unchanged, matches bh_icon_call):** f12=x, f13=y, f14=z(0), f15=scale, f16=alpha/scale (face call), f17=alpha (passed on as f18 to 0013d6d8; icon is skipped when <=0); a0=char-table id (callers pass `lh a0,0xf22(char)`, i.e. the char id; BH `target_char` ids are identical on PSP), a1=frame sprite base (0x1c9), a2=draw face flag (1). Evidence: 0013fc14 @0013fc9c (f12=0,f13=[gp-61a8],f14=0,f15=[gp-61a4],f16=f17=[gp-4738]/uGpffffb8c8; a0=lh 0xf22(fp), a1=0x1c9, a2=1), 0010d714 @0010d780/0010d7c8 (a1=0x1c7/0x1c5, a2=1, a0=lh from 0x3839f8), 00142f40 @001431a8. Inside, a0 -> id lookup `*(s16*)(*(DAT_0025bec8+0x20)+id*0x48+0x3e)` = icon sprite index, drawn via sprite table area+0x1148 (the callee does the lookup itself, callers pass the id, not a model pointer; the model ptr passed to 0013d6d8 is the stack copy `local_50`).
**Assets:** `work\psp_extract\stuff\icons` has the same 184 `<name>_icon` files as `ps2_extract\stuff\icons` (names identical, .psc vs .gsc); all ten BH targets (R2-D2, Obi-Wan, Chewbacca, Leia, Ackbar, Yoda, C-3PO, Lando, Luke, Han) are normal PSP characters with PSP icons, and frame 0x1c9 is the PSP's own HUD frame (used by 0013fc14). Nothing needs porting.
**Build:** `BH_OUT=work/inject/out_bh_icon sh work/bh_src/build_bh.sh` (build_bh.sh now honours BH_OUT; inject.py honours `BH_EXTRA_CFLAGS`) -> `RESULT: all checks passed`; `work\inject\out_bh\` untouched. Output `work\inject\out_bh_icon\EBOOT.BIN`. Not run in an emulator.

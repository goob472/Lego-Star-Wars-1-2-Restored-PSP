# spec_skipintro: TEST-BUILD-ONLY "skip intro" patch (PSP ULUS10155)

Files: `work\bh_src\bh_skipintro.c` (whole file in `#ifdef BH_DEBUG`), `hooks_skipintro.txt` (every line starts with `#debug `; the lead strips it for test builds, e.g. `sed 's/^#debug //'`), `game_syms_skipintro.txt` (3 data symbols, only referenced by the debug code).
Addresses are Ghidra/module-relative BOOT.BIN addresses, gp = 0x00262868. FACT = read in dump_psp/asm_psp/BOOT.BIN data. INFERENCE = reasoned. **Nothing was run** (static only); the whole patch needs one emulator pass.
Release: with `-DBH_DEBUG` undefined the file compiles to an empty object (zig, flags of inject.py, 0 warnings); it must simply not be listed as `--src`/hooks in release builds, then the output is byte-identical.
Compile check: `zig cc <inject.py CFLAGS> [-DBH_DEBUG] -c work\bh_src\bh_skipintro.c -o ... -I tools\rt -I work\bh_src` -> OK both ways (also with -DBH_SI_TITLE_ONCE=0). Hook sites were checked against inject.py's rules (no branch/jump among the two displaced instrs, site not in a delay slot, no branch targets ADDR+4, no relocation on the displaced words; the wrap site has its R_MIPS_26). This check found that 0x10c738 carries a LO16 reloc, so SI5 sits at 0x10c73c.

## 1. Boot / front-end state machine (FACT)

`FUN_000f58e0` (game main, never returns) = init -> `FUN_001e4ee0` (boot screens, below) -> (`if (DAT_0025c060 /*gp-0x6808*/ != 0) FUN_001919a0(0)` plays movie 0 "demointro", but DAT_0025c060 is 0 at boot, set to 1 only by 0010c880/0010d9a4/00118cfc/00148ab0) -> screen id `uGpffff9bb4 = 0xc2` = level record "titles" (record table 0x24c160, stride 0x80; 0xb0 = "Map\Map" hub, 0xc3 credits, 0xc4 status) -> title menu -> next level 0xb0.
There are NO publisher-logo movies in the boot path on the PSP: the 7 files `USRDIR\movies\ntsc\*.pmf` are `demointro, bionicle, starwars, thrillville, storysofar1/2/3_english` (+ other languages; name table 0x254b88, pointers to 0x233e80..). They are played only through the one movie function, see 1.2.

### 1.1 Boot screens `FUN_001e4ee0` (0x1e4ee0, 2312 B), state `s6` (uVar18), timer `f22` (fVar20), fade `f26`
Regs (from the prologue/asm): s6 state, s5 (uVar17) language-chooser sub state, s4 cursor, s0/s1/s2 = confirm/up/down, f22 timer, f26 alpha, f24 = 0.0, f28 = 1.0, f30 = 0.6, `DAT_0025de28` (gp-0x4a40) frame dt. It loads the font ("psp_starwars_font") first, so the function itself must run.

| state | what | leaves when |
|---|---|---|
| start (0 / >=6) | `DAT_0025c060==0`: if `DAT_0025ce00` (gp-0x5a68, language flag set in 000f3da8) != 0 -> state 1 else -> state 2; `DAT_0025c060!=0` -> load legal, state 3 | immediately |
| 1 | language chooser (shown only if `DAT_0025ce00 != 0`; ids table 0x253cb0). s5: 1 fade in, 2 wait for input, 3 fade out | s0 (confirm) -> `s5=3` + `FUN_00158b98(lang)` -> fade out -> state 2 (asm 0x1e51a0..0x1e5352) |
| 2 | **Memory Stick notice**: `if (DAT_0025b030 /*gp-0x7838*/ == 1) { if (!pushed) { menu_push(0x3fa,0,-1) @0x1e5374; pushed=1 } if (menu_depth DAT_0025b988==0) { state=3; FUN_001e4c40 loads the legal texture } }` | the modal menu is closed by the player |
| 3 | **legal screen**: `f22 += dt`; `<0.5` fade in; `< cf40-0.5` (cf40 = DAT_0025cf40 = 6.0 s, `lwc1 f13,-0x5928(gp)`): at the frame crossing 0.6 s **calls `FUN_00127208`** (blocking asset load: stuff\particle, general.ptl, char.ptl, streak.pnt, things.gsc, general.par, scripts) then sets `f22 = max((cf40-0.6)-3.0, 0.6)` (asm 0x1e5428..0x1e5454); `< cf40` fade out; `c.le f13,f22` (0x1e5460) -> 0x1e5480: when `f22 >= cf40+0.1` frees the texture (`0x306a4`) and goes to state 4 (PSP) / 5 | timer |
| 4 -> 5 | state 4 = one frame, 5 = 0.6 s fade (`FUN_001e4b00`) | f22 >= 0.6 -> state 6 = return, restores `PTR_DAT_0025c4a0` |

Menu 0x3fa (id 1018) FACT: entry 18 of the runtime menu table 0x2430b8 (stride 0x1c): `{id 0x3fa, init 0xc336c, draw 0xc5138, update 0xc623c, close 0xc340c}`. init = `sw zero,-0x6ec4(gp); jr ra; sw zero,-0x6c30(gp)`; update `0xc623c` is a small state machine on `DAT_0025b9a4` (jump table 0x224aa0; state 3 = `FUN_000c29fc` = pop menu) driven by the save-data globals `DAT_0025b030/…` (set in 0004d348, the sceUtilitySavedata parameter setup). It only writes its own UI words (0x25b9a4, 0x25b9b4, 0x25b9bc, menu+0x3c/+0x50) and pops itself, no persistent/save state. INFERENCE (medium): this is the "Autosave will now use the Memory Stick" (text 1503) / memory-stick notice; the text table link (ids 1500..1503 at 0x253d78/0x253d80/0x253ce8/0x253df0) was not traced. It is the only `menu_push(0x3fa)` in the game.

### 1.2 Movie player
`FUN_001919a0(int movie, int *p2, int *p3)` (556 B) builds `movies\ntsc\<name>.pmf`, then (asm 0x191a68/0x191a70): `if (p2 == 0) goto 0x191b9c` / `if (p3 == 0) -> 0x191ba0` = the game's own **"no movie" exit**: `s0 = 2; FUN_001e6cc0(2); uGpffff84d4 = 2` (the same epilogue the normal path ends with: `li s0,2` at 0x191b50). Otherwise: `FUN_0004c750` (lock++), wait `iGpffff8804`, `FUN_00052014(0/1)` (skippable flag 0x25b16c), `FUN_0005202c(...)` (tag list -> `FUN_00052e2c` start (sceMpeg/sceMpegRing/threads) -> `FUN_00052a58` -> `FUN_00052634` play loop; the loop ends on "movie finished" or, if skippable, when any pad object has `[0x1e] & 0x40`), `FUN_0004c76c` (lock--). Callers (5 `jal` sites): 0xf5d14 (boot, only if DAT_0025c060 != 0), 0xf600c (screen 0xb0 "story so far" `storysofar1..3`, index `iGpffffa038` set by the chapter-select 00153bd0 for the challenge levels 0x1d/0x1e/0x1f), 0x10c530 (Extras movie list, menu id 3), 0x10c6f8 (title idle 30 s attract, menu 0), 0x10f0a0 (title menu id 2 idle attract).

### 1.3 Title screen
Level 0xc2 ("titles"), menu table 0x24a670: id 0 `update 0x10c6bc` (PSP title: "Press START"), id 1 `0x10c880`, id 2 `0x10ef58`, id 3 `0x10c4d0` (movies). `0x10c6bc`: `if (*menu >= 30.0) attract movie`; `if (DAT_0036ecc0 /*screen timer, float*/ >= 3.0) { if (DAT_0025c060==0) { if (menu[0x20] /*+0x80*/ != 0) { next_level(0x25c420) = 0xb0; MenuSelect } } else if (+0x80) menu_push(1) ... }`. `+0x80` is stored every frame by the menu input code `000c6498` (asm 0xc6b70) = the "pressed" word.

### 1.4 Level-load text crawl
`FUN_0012e338` (called from main at 0xf5fdc..): for levels whose record needs it (condition at its top) it starts the background loader thread (`FUN_0000a7a4(FUN_00127ae8,...)`) and runs its own frame loop: `d728 (0x25d728) += dt` (crawl time), `d72c (0x25d72c)` = fade 1.0 -> 0, `c474` = "loaded" (set from c470 by the loader), `FUN_00158e10(dt, fade, level, 0)` draws the crawl (title lines + level text ids from the level record, scroll `(d728*0.5-5)*0.75`, 60 s max), `DAT_0025c484 = 45.0` = crawl length, `DAT_0025c480 = 20.0` = min time before START is accepted when `FUN_0004f1dc() != 0`. START = pad bit 0x800 of `DAT_0036d088` / `+0x68` (asm 0x12ea74..). While `c474 && d72c==1 && d728 < c484 && !bVar1` the START prompt is drawn; the fade `d72c -= dt` starts when `c474 && d72c>0 && (c484 <= d728 || START)` (asm 0x12ead4..0x12eb08); the loop ends when `c474 && d72c <= 0`. So the crawl is also the loading screen: it can never end before the load, and START = "treat the crawl as finished" -> only the 1 s fade follows. `c480`/`c484` are read only in this function (asm 0x12ea30, 0x12ea60, 0x12ead8; no other gp-0x63e4/-0x63e8 users). The BH hook `bh_g15a_title` (0x159048) draws inside `FUN_00158e10`, i.e. this crawl is the BH mission briefing card as well.

## 2. The patch (each: site -> effect -> why safe)

| id | site / kind | handler | effect |
|---|---|---|---|
| SI1 | `hook 0x001919a0` (entry of the movie fn; displaced `addiu sp,sp,-0x160 ; sw s1,0x14c(sp)`) | `si_movie_skip` | `a1 := 0` (`move s1,a1` at 0x1919b0) -> game's own "no movie" exit at 0x191a68 (see 1.2). Applies to all 5 callers (story-so-far, Extras viewer, attract, boot). |
| SI2 | `wrap 0x001e5374 si_notice_skip,-` (the `jal menu_push` of state 2; delay slot `li a2,-1` kept) | `si_notice_skip` | PRE sets `W_SKIP`, `v0 = 0`: menu 0x3fa is not pushed; the next lines still run (`DAT_0025cf80 = -1.0`, pushed := 1), `DAT_0025b988 == 0` -> state 3. The wait for `DAT_0025b030 == 1` (save-data check finished) is untouched. |
| SI3 | `hook 0x001e5444` (state 3, directly after the 127208 load; displaced `c.lt.s f22,f30 ; nop`) | `si_legal_done` | `f22 := cf40 + 0.2` -> the compare is false (`bc1f` taken), next frame `c.le f13,f22` -> done branch (texture freed, state 4/5/6). The legal screen is shown ~0.7 s + load time instead of 6.0+. 127208 (asset load, needed) runs exactly as before. |
| SI4 | `hook 0x001e523c` (state 1; displaced `li t1,0 ; lw t2,-0x49e0(gp)`) | `si_lang_confirm` | only if the chooser is shown: when `s5 == 2` (waiting) set `s0 := 1` (confirm) before the pad loop (it exits at `bne s0,zero,0x1e52d4`), cursor `s4` as is (initial 0). Never reached when `DAT_0025ce00 == 0`. |
| SI5 | `hook 0x0010c73c` (title menu 0 update; displaced `lui a0,0x4040 ; mtc1 a0,f13`) | `si_title_start` | once per boot (`BH_SI_TITLE_ONCE`, default 1), when `DAT_0036ecc0 >= 3.0` (the game's own minimum): `*(u32*)(s0+0x80) = 1` -> the game's own "pressed" branch runs (`next_level = 0xb0`, MenuSelect sound). A later return to the title stays there. |
| SI6 | `hook 0x0012e338` (entry of the crawl loop; displaced `addiu sp,sp,-0xa0 ; lw a0,-0x6424(gp)`) | `si_crawl_len0` | `DAT_0025c484 := 0.0` (written each entry, harmless repeat): `d728 < c484` is never true (no START prompt) and the fade starts as soon as `c474` (loaded). Equivalent to pressing START at the earliest moment. Level loading is not shortened (the crawl is the loading screen). |

Whole boot, expected: logo-free boot -> (language chooser auto-confirmed if shown) -> legal ~1 s + asset load -> title -> ~3 s -> Map hub (0xb0). Level start: load + 1 s fade, no 45 s crawl.

## 3. Safety (why this does not touch save/load or BH)

* No code is removed; every skip makes an existing exit fire (SI1 "no movie", SI3/SI6 timer/length done, SI5 pressed word, SI4 confirm). SI2 only drops the push of a modal notice whose own state machine writes no persistent data.
* Save/load: the save-data check (`DAT_0025b030`, 0004d348) and menu 0x3fa's side effects are unchanged except for the missing UI; no save buffer, slot or autosave flag is written by any handler. SI5 only writes a transient menu word that is recomputed every frame.
* BH: the BH hooks (list in BUILD.md) use none of these addresses (checked vs hooks_all.txt: no overlap, nearest 0x12dfec/0x12f360 in 0012debc/0012edf8, not 0012e338). BH missions go through the same crawl loop (briefing card drawn by `bh_g15a_title`/0x159048 inside 158e10); with SI6 the card is visible only for the load time + fade, the card code is unchanged. The restart path (0x147364), the hub callbacks and the BH menu are not touched. SI1 also skips "story so far" movies of the challenge chapters (which are not part of BH).
* Hook mechanics: all hooks are the plain `hook` kind (full register file saved/restored, float regs included), handlers edit `regs[]` only (a1 / f22 / s0) or game data words.

## 4. Risks / what only an emulator can confirm
1. SI1: the "no movie" exit was derived from the asm (`beq s1,zero,0x191b9c`); it is a game-owned path but the game never takes it with a non-null pointer, so verify no audio/stream state is left half-initialised (the `4eda4/4e5a4` pre-calls still run, `lock++/--` are skipped together).
2. SI3: assumes `f22` is still the live timer at 0x1e5444 (asm: `sub.s f22,f22,f13` at 0x1e5440) and `f13` = cf40 at 0x1e5460 (reloaded at 0x1e53f0 each frame); state 4 vs 5 path is as in stock.
3. SI5: assumes `s0` holds the menu object at 0x10c73c (asm: `move s0,a0` at 0x10c6d0, s0 not changed before) and that this PSP title is menu id 0 (`0x24a67c` table entry) - if the title screen turns out to use id 2 (0x10ef58, `param_1[0x1a]`/`[0xd]` = select/cursor, goes through the profile menus 0x3fd/0x3f4/6/3) the skip does nothing there (harmless).
4. SI2: text of menu 0x3fa not proven to be the Memory Stick notice (see 1.1); if it is a different modal, the skip is still correct (its pop only depends on `DAT_0025b988`).
5. SI6 shortens the crawl but a very fast load shows the card for ~1 s only; screenshots of the BH briefing card need SI6 left out of the build.
6. The Extras "Movies" viewer also becomes a no-op in test builds.

## 5. Integration notes for the lead
* `hooks_all.txt`: add the 6 lines of `hooks_skipintro.txt` with the leading `#debug ` removed, only in test builds (kinds: 5 `hook`, 1 `wrap`; all addresses free, no overlap with existing windows).
* `game_syms_all.txt`: add the 3 symbols (harmless if unused, referenced only by the debug code); `build_bh.sh`: add `--src $SRC/bh_skipintro.c` and `BH_EXTRA_CFLAGS=-DBH_DEBUG` only for the test build (the file is empty otherwise).
* Not touched: hooks_all.txt, game_syms_all.txt, build_bh.sh, `LEGO Star Wars II - PSP\`, `PSP_UNPACKED_BACKUP\`. No emulator was run.

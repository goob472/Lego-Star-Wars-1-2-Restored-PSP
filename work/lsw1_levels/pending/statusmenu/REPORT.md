# LSW1 status-screen menu ("Continue Story" / "Dexter's Diner") and pause-menu label

Static analysis only. Nothing here was built or run. Nothing outside this folder was changed.
Marks: **[V]** verified by code (asm / decompile / data read from the binaries), **[U]** unverified.

## Files in this folder
| file | what |
|---|---|
| `lsw1_statusmenu.c` | draft code (S1 results, S2 exit, S3 hint, S4 labels). Compiles clean with `zig cc -fsyntax-only` (mipsel, project include paths); not linked. |
| `hooks_statusmenu.txt` | 4 `wrap` lines |
| `game_syms_statusmenu.txt` | 4 new game symbols |
| `lsw1_flow.diff` | the three small edits `src/lsw1_flow.c` needs (accessors + two calls) |
| `gen_statusmenu_text.py` | takes LSW1 texts 55 / 56 / 682 in LSW1's 7 languages from `LSW1-PSP/work/lsw1/stuff/<lang>.txt`, checks the new ids are free, writes the two files below |
| `text_statusmenu.json` | `--text-add` input: ids 1028, 1029, 1033 x 7 languages (generated, pure ASCII escapes) |
| `lsw1_statusmenu_text.h` | `L1SM_TEXT_DINER 1028`, `L1SM_TEXT_EXIT 1029`, `L1SM_TEXT_HINT 1033` (generated) |

## 1. LSW2 PSP status menu (results struct `res` = 0x253a90)
- **Set-up** 0x1475cc. `res+0xf4` level, `+0xf6/+0xf7` episode / chapter from level record `+0x3c/+0x3d`, `+0x94` free play.
  - 0x148140..0x1481a4: story, episode != -1, chapter < count: `res+0xf5` = next level of the episode table; chapter < count-1: `res+0x96` = 1. **[V]**
  - 0x148240: `res+0xa0` = 1 when the story record (+1) was 0 and level type & 6 == 0 ("story newly completed"). **[V]**
- **Draw** 0x146ccc(f12 alpha, a0 res, a1 active), called from the status draw 0x14b540 at 0x14de74 (fade in), 0x14de98 (active), 0x14df2c (fade out). Option text ids are stored at sp+0x40 / sp+0x44: **[V]**
  - `res+0xa3` or `res+0xa7` (minikit / challenge): 707 + 55.
  - level type & 0x40 (natives 29-31): 55 only (0x146d54).
  - free play (`res+0x94`): 55 only (0x146d6c).
  - story: option 0 = 57 "Continue Story" (78 if the next level has type & 2, 714 for level 0x1b); option 1 = 55 **only if `res+0x96`** (0x146e20..0x146e28).
  - story, `res+0x96` set, next != -1, type & 2 == 0 and next level's SAVE record +0 == 0: 55 only plus "next chapter locked" text 343/340 (0x146d78..0x146dc8). This reads SAVE+0x1a0+12*next with no LSW1 guard.
  - hint: two options and `res+0xa0` and `res+0xf4 == 0`: 0x140874(620), then `*0x25c6fc = rec; *0x25c768 = alpha; 0x140ecc(-1)`; the options start at y `*0x25c858` (0.39) instead of `*0x25c854` (0.125) (0x146f04..0x146f70). **[V]**
- **Input** 0x148900 state 9: the cursor `0x25d768` moves only if `(free play == 0 && res+0x96 && (res+0xf5 == -1 || type & 2 || next unlocked)) || res+0xa3 || +0xa7 || +0xa8`; confirm stores it in `res+0x9e`. **[V, decompile]**
- **Exit** 0x147288(choice), called with `res+0x9e` (0x14a5ec, 0x14a814) or 0: next area = 0xb0; choice 0 and `res+0xf5 != -1`: next = first area of that level and `gp-0x63e0` (0x25c488) = 1; single tail `jal 0x4f1cc` at 0x147420 with s2 = choice. **[V]**

### What the port shows today
- LSW1 level records are generated with episode -1 (`gen_lsw1_tables.py`: `+0x3c ep -1, +0x3d -1`), so `res+0x96 = 0`, `res+0xf5 = -1`. **[V]**
- Story: **one option, "Continue Story"** (57). It exits to 0xb0, which `lsw1_commit_hook` turns into the Diner. So "Continue Story" goes to the Diner, not to the next chapter. **[V by code, U in game]**
- Free play: one option, text 55 = "Mos Eisley Cantina", going to the Diner.
- Natives 29-31 (type 0x40), from either hub: one option, text 55.
- No hint: level index is 32, not 0. `lsw1_flow.c` does nothing to this menu.

## 2. LSW1 (SLUS_210.83; results struct 0x367850)
- **Set-up** 0x262150: `+2` free play, `+5` level, `+6` next level, `+9/+0xa` episode / chapter, `+0x68` story newly completed. Story and chapter < count-1: next = episode table entry; chapter < **count-2**: `+4` = 1. **[V]**
  - Episode tables 0x36714c (0x10 each): Ep I `0..5, 6`, Ep II `7..11, 12`, Ep III `13..18, 19`; the last entry of each is the ending level (type 4). Level 0x14 = bonus, 0x15 = Diner. **[V, ELF data]**
- **Draw** 0x265798: **[V]**
  - free play: one option, text 55 "Dexter's Diner".
  - story: option 0 = text 57 "Continue Story"; option 1 = text 55 only if `+4`.
  - So chapters 1..(last-1) of an episode show both; the last chapter (Maul / Dooku / Vader) shows "Continue Story" alone (it leads to the ending).
  - "Continue Story" is never hidden in story mode.
- **Hint**: exactly one string on this screen, LSW1 text **682**, through the hint table lookup 0x261da0(0x2aa). Rule: two options shown **and** `+0x68` (story completed for the first time in this run) **and** level index 0 (Ep I ch1). No other hint text and no per-episode variants. **[V]**
- **Input** state 10 (0x263e58): up/down only if not free play and `+4`; confirm stores the cursor in `+0x52`. **[V, asm]**
- **Exit** 0x267f58(choice): bonus level -> area 0x7d; else area 0x7b (Diner); choice 0 and next != -1 -> first area of the next level. **[V]**

## 3. Pause menu
- LSW2 PSP builder 0x10ce10: last entry = text 716 "Quit" in the hub (level 0x1c), else **text 55** (857 in the demo state). Confirm prompt 0x10d064 uses **text 56**. **[V]**
- LSW1 builder 0x238148: last entry = text 716 "Quit" in the Diner (level 0x15), else **text 55 = "Dexter's Diner"**. Confirm 0x238240 uses **text 56**. **[V]**
- So inside a level LSW1 shows "Dexter's Diner" and its own exit prompt; same code, same ids, only the strings differ. In the Diner LSW1 shows "Quit"; the port's Diner runs as a Mos Eisley area and shows text 55 (the agreed way to leave the Diner). Not changed here.

## 4. Proposed patch
No new guards, nothing displaced: four wraps on existing `jal`s plus two calls from `lsw1_flow.c`.

| part | where | what |
|---|---|---|
| S1 | `lsw1_results_post` (existing wraps 0xf603c / 0xf6c74) calls `lsw1_sm_results(level)` | story, LSW1 row, not native, next row exists and is not an ending: `res+0x96 = 1`. `res+0xf5` stays -1, so the unguarded SAVE reads at 0x146db0 and in 0x148900 are never reached. Stock draw then shows 57 + 55 and stock input moves the cursor. |
| S2 | `wrap 0x00147420 lsw1_sm_exit_pre,-` | choice (s2) == 0: next area = first area of the next chapter, `0x25c488 = 1` (as 0x147394..0x1473d0), `from_diner = next` so a native boss reached this way still returns to the Diner. Choice 1 keeps 0xb0 -> Diner (existing commit hook). |
| S3 | `wrap 0x0014de74 / 0x0014de98 / 0x0014df2c lsw1_sm_draw_pre,lsw1_sm_draw_post` | only for level == `lsw1_first_story_level` with `res+0xa0`: PRE puts the "hint" y into 0x25c854, POST restores it and draws text 1033 through 0x140ecc exactly like 0x146f40..0x146f58 (alpha = the call's f12, via bh_call). |
| S4 | `lsw1_area_start_hook` calls `lsw1_sm_labels(ctx_level >= 0)` | text pointers 55 and 56 (0x36f044 / 0x36f048) point at texts 1028 / 1029 while inside an LSW1 level; stock pointers restored otherwise. Covers the status option, the free-play single option, the pause entry and its prompt. |

- **LSW1 vs LSW2 stage**: S1 runs only for runs `lsw1_results_pre` accepted (level >= 32, or native 29-31 with `from_diner`), and additionally requires a non-native LSW1 row and `res+0xf5 == -1`. S2/S3 act only on the level S1 armed. S4 follows `ctx_level`, which is -1 in LSW2 levels, in the Diner, and for natives entered from the Cantina. LSW2 stages keep stock data and stock strings.
- **Texts**: run `gen_statusmenu_text.py`; put `text_statusmenu.json` in `work/lsw1_levels/build/lsw1chars/` (step install of `pc_run_all.py` passes every `text*.json` there as `--text-add`) or pass it with `--text-add`. Ids 1028 / 1029 / 1033 are free in all ten LSW2 language files, in the manifest ids and in the current `text_add.json` **[V]**. LSW1 has 7 languages; japanese / polish / russian get English (installer fallback). If the JSON is not installed the code leaves the stock labels and draws no hint.
- **Hook sites**: all four are `jal`s with `nop` or harmless delay slots that stay in the game; no other hook file touches them (BH uses 0x147350 and 0x147364 in the same function) **[V]**. inject.py's own checks have not been run **[U]**.

### Deviations / open points
1. **Last chapter of an episode (natives 29-31 from the Diner)**: LSW1 shows "Continue Story" alone and plays the episode ending. The engine's type-0x40 branch shows text 55 alone; with S4 it reads "Dexter's Diner" and goes to the Diner. Ending levels 46-48 are not routed anywhere today, so this draft does not add that route. **[U] decision needed.**
2. `0x25c488 = 1` (stock "Continue Story" flag) with an LSW1 level start has never been exercised; the Diner door path leaves it 0. It only selects fade timing / skips the hub camera reset in 0x12e338. **[U]**
3. Party for the next chapter comes from the normal story level start, as with a Diner door in story mode. **[U]**
4. Whether text 1033's length fits the status hint box in every language. **[U]**
5. The hub-name banner 0x157aac also uses text 55; it is only shown in hub entry state, not inside levels. Not traced further. **[U]**

## 5. Emulator checks (memory only)
Finish E1 ch1 (level 32) in story for the first time, stop on the menu (status state 9):
- `0x253b84` = 0x20, `0x253b85` = 0xff, `0x253b24` = 0, **`0x253b26` = 1**, `0x253b30` = 1.
- `*0x36f044 == *0x36ff78` (text 55 -> 1028), `*0x36f048 == *0x36ff7c` (56 -> 1029), `*0x36ff8c != 0` (1033 loaded).
- `0x25c854` reads 0x3e000000 (0.125) between frames (restored after each draw); `0x25c6fc` = 0 between frames.
- Down: `0x25d768` 0 -> 1. Confirm: `0x253b2e` = cursor.
- Choice 0: at the exit `0x25c420` = first area of level 33 (204), `0x25c488` = 1; afterwards `0x25c444` = 33.
- Choice 1: `0x25c420` = 0xb0, then `0x25c41c` = 59.
- In the Diner: `*0x36f044 != *0x36ff78` (stock pointer back).
- Replay level 32 in story: `0x253b30` = 0, `0x253b26` = 1 (two options, no hint). Free play: `0x253b26` = 0.
- Level 36 story, choice 0: `0x25c444` = 29; after Maul `0x25c41c` = 59 (not 0xb0).
- An LSW2 level and a native boss from the Cantina: `*0x36f044` is the stock pointer, `0x253b26` as stock.

# LSW1 levels from Dexter's Diner: shared spec (read first)

Root of the project tree here: /home/user/w/proj (mirror of the owner's PC project folder; PC paths use backslashes).
Our folder: work/lsw1_levels/ (src/, tools/, build/, notes/). NEVER edit work/diner, work/bh_src, work/net_src,
tools/*.py or LSW1-PSP/ (copy into work/lsw1_levels if you need a modified version and say so in your notes).
Analysis reports (read the parts you need): /home/user/w/analysis/tables.md, save_flow.md, pipeline.md.
Build: `cd /home/user/w/proj && sh work/lsw1_levels/build_lsw1.sh` -> work/inject/out_lsw1/EBOOT.BIN (cloud build works:
zig 0.17.1). The script is pluggable (see its header): add your own src/*.c, src/hooks_<you>.txt, src/game_syms_<you>.txt,
src/moves_<you>.txt, tools/gen_<you>.py, tools/post_<you>.py. Do not edit build_lsw1.sh; if it truly needs a change, write
the needed change in your notes. The build must pass inject.py's checks. NEVER run PPSSPP or any emulator.

## Owner decisions (the owner) - do not change without asking
- No LSW2 level, area or character id moves or is replaced. LSW1 content is appended.
- LSW1 progress lives in the regular LSW2 save file, in its own appended block, tracked as LSW1 tracks it; LSW2's 0x408
  block keeps its layout and old saves keep loading.
- Finishing or quitting an LSW1 level returns to Dexter's Diner (area 59), arriving at that level's door.
- LSW1-only characters unlock the LSW1 way (story completion + buying at Dexter's counter), saved in the LSW1 block,
  usable in free play everywhere.
- Root-cause fixes applied once at load/init/transition. No per-frame polling/resets.
- No copyrighted assets shipped: everything is generated from the user's discs by tools at install time.

## Fixed ids and names
- Diner = area 59 (path episode_iv\Ending\Episode4Ending_A), installed by work/diner. Its map_e.txt doors name LSW1 area
  names (negotiations_a, gungan_a, ... maul_a, dooku_b ...).
- New level ids start at 32 (level table 0x2523dc, 32 x 0x70 today). New area ids start at 197 (area table 0x24c15c,
  197 x 0x80). Level ids must stay < 128. Max 12 areas per level.
- Maul / Dooku / Vader chapters use LSW2's existing native levels 29 / 30 / 31 (their areas 177-193). No new records.
- New LSW1 data goes under levels\lsw1\<episode_dir>\<chapter_dir>\<area>\<area>.* (lowercase files), area record path
  "lsw1\<episode_dir>\<chapter_dir>\<AreaName>" and name "<AreaName>" = LSW1's own area name, except names that collide
  with an LSW2 area name get the prefix "L1" (e.g. Bonus_A -> L1Bonus_A). The manifest (below) is the single source of
  truth for ids, names and paths.
- Manifest: work/lsw1_levels/build/manifest.json, written by tools/lsw1_manifest.py (workstream A1) from the LSW1 ELF.
  Schema:
  {"levels":[{"id":32,"code":"e1_01","ep":1,"chapter":1,"dir":"lsw1\\episode_i\\chapter_01","file":"chapter_01",
     "type":16,"name_text":<id>,"crawl_text":<id>,"areas":[197,198,...],"status_area":<id or -1>,
     "door":"door_to_E1_01","next_level":33,"is_ending":false,"native":false,
     "party":[...char names...],"residents":[...],"cutscene":[...],"unlocks":[...char names...]}],
   "areas":[{"id":197,"name":"Negotiations_A","lsw1_name":"negotiations_a","level":32,"path":"lsw1\\...\\Negotiations_A",
     "files_dir":"levels\\lsw1\\episode_i\\chapter_01\\negotiations_a","flags":14,"terlist":256,"platforms":128}],
   "native_doors":{"door_to_E1_06":29,...}}
  Area capacity fields may be overridden by work/lsw1_levels/build/area_caps.json {"<AreaName>":{"terlist":N,"platforms":N}}
  written by the data pipeline (B).
- Generated C header (A1): $OUT/gen/lsw1_gen.h declares
    #define LSW1_FIRST_LEVEL 32 / LSW1_NUM_LEVELS n / LSW1_FIRST_AREA 197 / LSW1_NUM_AREAS m
    typedef struct { signed char level; signed char ep; signed char chapter; signed char next_level;
                     unsigned char is_ending; unsigned char native; short status_area; const char *door; } lsw1_level_info;
    extern const lsw1_level_info lsw1_levels[];   /* LSW1 chapters incl. native 29-31 rows, in LSW1 order */
    extern const int lsw1_levels_count;
  and the moved tables as symbols lsw1_area_table (array of (197+m)*0x80) and lsw1_level_table ((32+n)*0x70).
  Our C code (and work/diner/src/fr_mode.c, which uses GAME_area_table = 0x24c164 = record +8 and GAME_level_table)
  must keep working after the move: A1 drops those two names from the syms (src/syms_drop.txt) and defines them as
  aliases into the moved tables (a .S with `.globl GAME_area_table; .set GAME_area_table, lsw1_area_table+8` or equivalent).
- Save API (A2 owns src/lsw1_save.h/.c; others call only these):
    unsigned char *lsw1_level_rec(int level);   /* 12-byte LSW2-format level record for level >= 32 (or 0) */
    unsigned short *lsw1_area_bits(int area);    /* pickup bits for area >= 197 (or 0) */
    int  lsw1_char_unlocked(int char_id);        /* ids >= 242 (LSW1-only chars) */
    void lsw1_char_set_unlocked(int char_id);
    int  lsw1_char_bought(int char_id); void lsw1_char_set_bought(int char_id);
  The LSW1 block is appended after the 0x408 LSW2 block in the same save file, with magic 'LSW1', version, length and its
  own checksum; missing/invalid -> zeroed defaults. Sized for 32 levels, 256 areas, 256 chars (room to grow).
- Characters (C owns): LSW1-only characters get ids 242.. (240 = Dexter, 241 = WA-7 from work/diner, unchanged), appended
  after the Diner's char-table expansion (copy and extend work/diner/tools/gen_chars_ext.py & char_count_patch.py into our
  folder; our build must contain the Diner's 240/241 entries too).

## Deliverables per workstream
Each workstream writes notes/<ws>.md: what was done, files, how it was verified offline, open risks, and anything another
workstream or the Diner thread must change. Keep code commented with the game addresses used.

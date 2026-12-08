# Faithful LSW1 -> LSW2 PSP port: shared brief for analysis/port agents

Goal: reproduce the ORIGINAL LEGO Star Wars (2005) behaviour exactly inside the LSW2 PSP engine through injected C.
No stand-ins, no simplifications, nothing skipped because it is big. If something truly cannot be determined, say so
and give the closest faithful option plus how to settle it in game.

## Sources (all local)
- LSW1 PS2 (SLUS_210.83) Ghidra decompile: work/dump_lsw1/<addr>.c, one file per function (named by address).
- LSW2 PSP BOOT decompile: work/dump_psp/<addr>.c (PSP vaddr; BOOT.BIN file offset = vaddr + 0x74, data from
  0x25a878 is +0x70). LSW2 PS2 decompile: work/dump_ps2. LSW2 PS2->PSP map: work/func_map.tsv.
- LSW1->LSW2 PSP function map: work/func_map_lsw1.tsv (graph matches < 0.9 unverified; several known wrong, see the
  analysis files). Per-area LSW1 code: work/lsw1_areacode/NNN_<Area>.c; analyses analysis_ep1/2/3.md,
  analysis_jedi_b.md, analysis_script_cmds.md (read these first: they hold verified PSP globals/offsets).
- LSW1 level data as installed: work/lsw1_levels/build/lsw1/files/levels/lsw1/<episode>/<chapter>/<area>/
  (.txt, ai/*.scp, ai/script.txt). LSW2 PSP data: work/psp_extract.
- Port code: work/lsw1_levels/src. Read lsw1_area.h, lsw1_area_common.c, lsw1_area_ep1/2/3.c (per-area hooks:
  weak symbols lsw1_a<areaid>_<start|init|frame|hud>), lsw1_cmds.c/.h + lsw1_cmds_thunks.S (how LSW1 script
  commands are added to the PSP condition/action tables, and the script ABI), game_syms_*.txt (NAME 0xADDR # note),
  hooks_*.txt (wrap ADDR PRE,POST / jal / hook / word / replace). bh_call (work/bh_src/bh.h) for > 4 or float args.
- Verified PSP facts (in game): cur area *0x25c4a0; NEXT_LEVEL; free play flag *0x25c330; dt *0x25de28; players
  chars *0x2498dc/*0x2498e0; char array *0x25c558 count *0x25de9c stride 0xf68; char +0x6c pos, +0x208 team,
  +0x20c flags, +0x29b dead, +0xdcc 0x1000000 SetBoss, +0xf35 hit points, +0xf22 type id, +0x641 path spline
  index, +0x66c path distance; gizmos area+0x250 (count +0x1cc), +0x24 state, +0x8b&2 locked; specials +0x20 &0x101
  done; script vars GAMEL1_var_get(ctx 0x25c06c, name, 0) value float at +0x28.

## Rules
- Do NOT start PPSSPP, build_lsw1.sh or pc_run_all.py (the lead runs the single emulator and the builds).
- Compile-check your C only: tools/zig-x86_64-windows-0.17.1/zig.exe cc -target mipsel-freestanding-none -mcpu=mips2
  -msingle-float -Os -ffreestanding -fno-builtin -nostdlib -c <file> -o <your scratch dir>/x.o -I work/bh_src
  -I work/diner/src -I work/lsw1_levels/src -I work/inject/out_lsw1/gen  (set ZIG_GLOBAL_CACHE_DIR and
  ZIG_LOCAL_CACHE_DIR to a scratch dir of your own).
- Write only NEW files you own (named in your task). Do not edit existing src files: for a change to an existing
  file (an area hook that already exists, lsw1_area.h, lsw1_cmds.c tables) give the exact diff in your report.
- Every PSP address/offset you did not prove from the PSP decompile is marked UNVERIFIED, with a memory-only in-game
  test to settle it (the lead tests by memory reads/writes and teleports only - no button presses).
- Report: work/lsw1_areacode/port_<topic>.md - what LSW1 does (exact: numbers, timings, states), the PSP mapping,
  the code you wrote, diffs for shared files, the in-game test plan, and open questions.

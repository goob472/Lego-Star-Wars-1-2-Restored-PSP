> Developer notes from the original development tree, kept for reference. Paths such as `work/bh_src`, `work/net_src` and `tools/rt` are now `src/bh`, `src/net` and `src/rt`; the build is `python build.py` (see README).

# Porting a draft into a build module

Folder: work\bh_src. Contract: bh.h (read it first), game.h + game_syms.txt (game symbols), bh_core.c (owned by the lead: do not edit; ask in your report if you need a change).

You own exactly one module: `bh_<name>.c` and `hooks_<name>.txt`. Port your draft(s) from work\bh_map\draft_*.c / spec_*.md into it:
- Use bh.h names: `bh_on()` instead of any bh_active/bh_state/bh_mode tests, `bh_mission`/`bh_index`, `bh_start(idx)`, `bh_clear()`, `bh_time_limit_secs()/_f()`, `bh_is_done/bh_set_done`. Delete duplicate definitions of these from your draft.
- Game functions/globals: game.h/game_syms.txt hold the shared ones (read-only for you). Put your own as `extern` declarations at the top of bh_<name>.c and their addresses in `game_syms_<name>.txt` (`GAME_x 0xADDR  # note`); other helpers work in parallel, so never edit the shared files. Before naming, grep game_syms*.txt; if the address already has a name anywhere, reuse that exact name (and type); never give one address two names or one name two addresses. Never hard-code an address as an integer cast in C: the module is relocated, so every game reference must be a symbol.
- Strings you need (e.g. "bounty_start", "Mission", "Victory" if not referenced by existing game address) are ordinary C string literals.
- Hooks go in hooks_<name>.txt, one per line: `KIND ADDR SYMBOL  # spec id, displaced instrs, why`. KIND is
  - `hook`    : replace 2 instrs at ADDR with a jump to a trampoline that calls `void SYMBOL(u32 *regs)`, then runs the 2 displaced instrs and continues (regs editable).
  - `jal`     : ADDR holds an existing `jal X`; retarget it to SYMBOL (a normal C function with the same calling convention as X).
  - `word`    : ADDR is a 32-bit pointer in data (e.g. script getter table slot); point it at SYMBOL.
  - `replace` : overwrite the first 2 instrs of the game function at ADDR with `j SYMBOL; nop` (SYMBOL fully replaces it).
  Check each ADDR in work\asm_psp\<func>.asm: for `hook`, neither instruction may be a branch/jump or in a delay slot, and nothing may branch to ADDR+4.
- Ownership of shared hook addresses (several specs planned hooks on the same functions). Priority: coexist > flow > winlose > gates > hud > chars > menu. Before keeping a hook, grep all other spec_*.md/draft_* for the same function/address; if a higher-priority module also hooks it, drop yours and instead list it under "## Needs from <module>" in your NOTES section so the owner covers your behaviour; if lower-priority, keep it and note that you absorbed it.
- Compile check: `tools\zig-x86_64-windows-0.17.1\zig.exe cc -target mipsel-freestanding-none -mcpu=mips2 -Os -ffreestanding -fno-builtin -nostdlib -fno-pic -mno-abicalls -G0 -fsyntax-only -Iwork\bh_src work\bh_src\bh_<name>.c` (from the project folder). If zig.exe doesn't exist yet, wait and re-check every few minutes; meanwhile finish the port. Also run it on bh_core.c to make sure the contract compiles.
- End bh_<name>.c with a `/* NOTES */` comment block: open questions, assumptions, "Needs from <module>", hooks dropped/absorbed.

Do not edit other modules' files, bh.h or bh_core.c. Do not launch emulators. Do not modify game files.
Final message: list of hooks (count), symbols added, compile result, open issues (max 10 lines).

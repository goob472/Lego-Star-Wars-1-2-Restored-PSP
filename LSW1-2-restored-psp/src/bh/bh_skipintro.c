/* bh_skipintro.c - TEST-BUILD-ONLY "skip intro" patch (spec: work\bh_map\spec_skipintro.md).
 *
 * The whole file compiles to nothing unless -DBH_DEBUG is given, so a release build is byte-identical to a
 * build without this module (do not even list it as --src, or its hooks, in a release build).
 *
 * Every handler makes a game-owned "skip" path fire instead of removing code:
 *   SI1 movies   : FUN_001919a0 (the PMF movie function) with param_2 := 0 takes the game's own "no movie"
 *                  exit (beq s1,zero,0x00191b9c), which still runs the epilogue (1e6cc0(2); 84d4 := 2).
 *   SI2 notice   : the Memory Stick notice is menu 0x3fa pushed by the boot screen 001e4ee0 state 2; the push is
 *                  cancelled (wrap SKIP), the state machine then sees "no menu open" and moves on by itself.
 *   SI3 legal    : the legal screen's timer ($f22) is advanced past the end so the game's own "done" branch runs;
 *                  done right AFTER the asset load (127208) that the legal screen hides, never before it.
 *   SI4 language : (only if the language chooser is shown) auto-confirm the cursor.
 *   SI5 title    : "Press START" on the title (menu 0, update 0010c6bc): set the menu's "pressed" word (+0x80).
 *   SI6 crawl    : level-load crawl loop 0012e338: crawl length (45 s) := 0, so the loop ends as soon as the level
 *                  has loaded (same fade-out as when START is pressed).
 */
#ifdef BH_DEBUG
#include "bh.h"
#include "game.h"
#include "bh_abi.h"

/* game data (game_syms_skipintro.txt) */
extern volatile float GAME_si_legal_time;    /* 0x0025cf40 legal screen duration (6.0 s)                      */
extern volatile float GAME_si_crawl_len;     /* 0x0025c484 level-load crawl length (45.0 s), read only in 0012e338 */
extern volatile float GAME_si_title_timer;   /* 0x0036ecc0 per-screen timer (seconds)                          */

/* 1 = press START on the title only the first time after boot (so a later "quit to title" stays there). */
#ifndef BH_SI_TITLE_ONCE
#define BH_SI_TITLE_ONCE 1
#endif

static void si_set_f(u32 *regs, int n, float v)
{
    union { float f; u32 u; } c;
    c.f = v;
    regs[BH_FREG(n)] = c.u;
}

/* SI1: hook 0x001919a0 (entry of the movie function, displaced `addiu sp,sp,-0x160 ; sw s1,0x14c(sp)`).
 * a1 = param_2 (pointer, never 0 in normal play) -> 0: movie skipped through the game's own exit. */
void si_movie_skip(u32 *regs)
{
    regs[W_A1] = 0;
}

/* SI2: wrap PRE 0x001e5374 (jal 0x000c2738 menu_push(0x3fa, 0, -1) in 001e4ee0 state 2): do not push. */
void si_notice_skip(u32 *regs)
{
    regs[W_V0] = 0;
    regs[W_SKIP] = 1;
}

/* SI3: hook 0x001e5444 (displaced `c.lt.s f22,f30 ; nop`) in 001e4ee0 state 3, executed right after the
 * 127208 load.  f22 = legal screen timer; make it "past the end" (> duration + 0.1) -> the game's own
 * `c.le f13,f22` done branch (0x001e5460 -> 0x001e5480) runs next frame (frees the texture, goes to state 4/5/6). */
void si_legal_done(u32 *regs)
{
    si_set_f(regs, 22, GAME_si_legal_time + 0.2f);
}

/* SI4: hook 0x001e523c (displaced `li t1,0 ; lw t2,-0x49e0(gp)`) in 001e4ee0 state 1 (language chooser, only shown
 * when DAT_0025ce00 != 0).  s5 (uVar17) == 2 = waiting for input -> s0 (= "confirm pressed") := 1. */
void si_lang_confirm(u32 *regs)
{
    if (regs[21] == 2)
        regs[16] = 1;
}

/* SI5: hook 0x0010c73c (displaced `lui a0,0x4040 ; mtc1 a0,f13`; 0x10c738 itself carries a LO16 reloc) in the
 * title update 0010c6bc.
 * s0 = menu object; +0x80 = "pressed" word recomputed every frame by the menu input code (000c6498).
 * Only after the game's own 3.0 s minimum (the code itself tests timer >= 3.0). */
void si_title_start(u32 *regs)
{
#if BH_SI_TITLE_ONCE
    static s32 done;
    if (done)
        return;
#endif
    if (GAME_si_title_timer >= 3.0f) {
        *(volatile u32 *)(regs[16] + 0x80) = 1;
#if BH_SI_TITLE_ONCE
        done = 1;
#endif
    }
}

/* SI6: hook 0x0012e338 (entry of the level-load crawl loop, displaced `addiu sp,sp,-0xa0 ; lw a0,-0x6424(gp)`). */
void si_crawl_len0(u32 *regs)
{
    (void)regs;
    GAME_si_crawl_len = 0.0f;
}

#endif /* BH_DEBUG */

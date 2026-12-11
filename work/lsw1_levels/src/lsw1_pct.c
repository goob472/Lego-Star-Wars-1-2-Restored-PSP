/* lsw1_pct.c - workstream F1: ONE combined "% complete" for LSW2 + LSW1 (the owner). See notes/F1.md.
 *
 * How LSW2 shows its % (BOOT.BIN, gp = 0x262868):
 *  - SAVE+0x3d0 (0x36ec50) is a u16 POINT count, not a percentage. It is rebuilt from the save by 0x110338
 *    (characters, 32 level records, 3 boss records, 24 extras bits, 64 misc bits) and bumped in place by the results
 *    code / shop as items are earned. The save-slot header callback 0x10ffd0 returns this same u16.
 *  - gp-0x6588 (0x25c2e0) is the matching maximum, summed once at boot in 0x113ef4 (0x114184 characters,
 *    0x114388 bosses, 0x11452c..0x11463c levels, 0x114864 extras, 0x1148cc shop items) = 415 in stock LSW2.
 *  - Every reader prints / tests 100 * points / gp-0x6588 (0x10b008 slot list incl. the per-slot header words,
 *    0x10c2fc, 0x10d5b8 shop, 0x10daa0, 0x147548 results thresholds 20..100 (0x147440, award calls 0xa888 = stub),
 *    0x14a6d4, 0x153790 pause/status, 0x191828).
 * So the root-cause place for a combined value is the pair (points, total), not the readers:
 *  P1 hook 0x00110684 (last store of the recompute, `sh s7,0x3d0(s6) ; lw s0,0x10(sp)`): s7 += LSW1 points.
 *     Every recompute (shop close 0x10d4e0, results step 0x1466ec, our results post) now yields LSW2 + LSW1.
 *  P2 wrap 0x001148e8 `jal 0x10fe4c` (boot 0x113ef4, right after the last total loop 0x114890..0x1148e4):
 *     PRE gp-0x6588 += LSW1 total, once.
 * Every display, the slot list (header = SAVE+0x3d0 at save time) and the % thresholds then use the combined value
 * with no per-reader change. LSW1 items (LSW1 PS2 has no % of its own, notes/F1.md), weighted like LSW2's items:
 *    per LSW1 story chapter with its own record (levels 32..45): story 6, free play 2, True Jedi 2 (story or free
 *    play, LSW1's single flag), all minikits 2  -> 12;   bonus E4_01 (49): story 3 (like LSW2's bonus level 27);
 *    endings 46-48: 0 (never played); natives 29-31: 0 here (LSW2's own records, already in LSW2's 415: story 6 each);
 *    LSW1 characters: 0 unless LSW1_PCT_CHARS=1 (LSW1 had no %, so the owner's "if LSW1's % counted them" is false).
 * Gold bricks (SAVE+0x3d2 / gp-0x6584) stay LSW2-only: they are LSW2's currency/door counter, not a percentage. */
#include "bh.h"
#include "lsw1_save.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "chars_lsw1_gen.h"

#ifndef LSW1_PCT_CHARS
#define LSW1_PCT_CHARS 0
#endif

extern volatile s32 GAMEF1_pct_total;         /* 0x0025c2e0 gp-0x6588 % maximum (points), boot 0x113ef4 */
extern void GAMEF1_pct_recompute(void);       /* 0x00110338 rebuild SAVE+0x3d0 points / +0x3d2 bricks */
int lsw1_char_unlocked(int char_id);
int lsw1_char_bought(int char_id);
int lsw1_story_only(int level);               /* lsw1_diner_info.c: LSW1 has no free play there, the story counts for it */

#define PCT_STORY  6       /* LSW2 0x110480: story +6           */
#define PCT_FREE   2       /* F1: completed in free play        */
#define PCT_TJ     2       /* LSW2 0x1104ec: True Jedi +2       */
#define PCT_KITS   2       /* LSW2 0x1104d0: all minikits +2    */
#define PCT_BONUS  3       /* LSW2 0x110418: bonus level 27 +3  */
#define R_S7 23

/* points of the LSW1 part; all = 1 -> the maximum (the same loop, so total and points can never disagree) */
static unsigned lsw1_pct_sum(int all)
{
    unsigned n = 0;
    int i;
    for (i = 0; i < lsw1_levels_count; i++) {
        const lsw1_level_info *p = &lsw1_levels[i];
        u8 *r;
        if (p->level < LSW1_FIRST_LEVEL || p->is_ending || p->native) continue;   /* natives: LSW2's own % */
        if (!(r = lsw1_level_rec(p->level))) continue;
        if (p->level == lsw1_bonus_level) { if (all || r[1]) n += PCT_BONUS; continue; }
        if (all || r[1]) n += PCT_STORY;
        if (all || (lsw1_story_only(p->level) ? r[1] : lsw1_level_fp_done(p->level))) n += PCT_FREE;
        if (all || r[2] || r[3]) n += PCT_TJ;
        if (all || r[4]) n += PCT_KITS;
    }
#if LSW1_PCT_CHARS
    for (i = LSW1_GRID_LSW2; i < LSW1_GRID_COUNT; i++) {           /* the 56 LSW1 roster records (type 4) */
        int id = *(const s16 *)&lsw1_grid[i].w[0];
        if (all || lsw1_char_unlocked(id) || lsw1_char_bought(id)) n++;
    }
#endif
    return n;
}
unsigned lsw1_pct_points(void) { return lsw1_pct_sum(0); }
unsigned lsw1_pct_total(void)  { return lsw1_pct_sum(1); }

/* P1 hook 0x00110684: displaced `sh s7,0x3d0(s6) ; lw s0,0x10(sp)`; s7 = LSW2 points (u16) */
void lsw1_pct_recompute_hook(u32 *regs)
{
    regs[R_S7] = (regs[R_S7] + lsw1_pct_points()) & 0xffff;
}

/* P2 wrap 0x001148e8 `jal 0x10fe4c` (delay slot `lw s1,0x2c(sp)`), boot only: the LSW1 maximum joins LSW2's */
static int lsw1_pct_total_added;
void lsw1_pct_boot_pre(u32 *regs)
{
    (void)regs;
    if (lsw1_pct_total_added) return;
    lsw1_pct_total_added = 1;
    GAMEF1_pct_total += (s32)lsw1_pct_total();
}

/* After LSW1 progress changed outside the stock recompute paths (lsw1_flow.c results post): rebuild SAVE+0x3d0. */
void lsw1_pct_refresh(void) { GAMEF1_pct_recompute(); }

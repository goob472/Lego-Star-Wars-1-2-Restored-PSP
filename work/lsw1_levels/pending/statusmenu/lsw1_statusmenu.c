/* lsw1_statusmenu.c - LSW1's end-of-level menu ("Continue Story" / hub) and hub labels on the LSW2 PSP engine.
 * DRAFT (pending/statusmenu): NOT BUILT, NOT TESTED IN GAME. Evidence and rules: REPORT.md in this folder.
 * Move to src/ together with hooks_statusmenu.txt, game_syms_statusmenu.txt, lsw1_statusmenu_text.h and apply
 * lsw1_flow.diff (three calls + two accessors in lsw1_flow.c).
 *
 * LSW1 rules (ELF SLUS_210.83: results set-up 0x262150, menu draw 0x265798, input 0x263e58, exit 0x267f58):
 *   free play                         one option: text 55 (the hub's name)        -> hub
 *   story, a later chapter that is    two options: 57 "Continue Story" -> next chapter's first area,
 *     not the episode's last table                 55 hub                -> hub
 *     entry (res+4)
 *   story, otherwise                  one option: 57                            -> next entry (ending) or hub
 *   hint text 682 under the two options when the story was completed for the first time in this run (res+0x68)
 *     and the level is LSW1 level 0 (Ep I ch1); the options then start at y 0x367998 instead of 0x367994.
 * LSW2 PSP has the same code (set-up 0x1475cc, draw 0x146ccc, input 0x148900 case 9, exit 0x147288): the second
 * option exists when res+0x96 is set (story, episode != -1, chapter < count-1) and the hint (text 620) when
 * res+0xa0 and level 0. LSW1 levels have episode -1 (level record +0x3c), so res+0x96 = 0 and res+0xf5 = -1:
 * one option. This file
 *   S1 sets res+0x96 for an LSW1 story chapter that has a next chapter (res+0xf5 stays -1, so none of the
 *      unguarded SAVE+0x1a0+12*next readers 0x146db0 / 0x148900 run) -> the stock draw shows 57 + 55 and the
 *      stock input moves the cursor;
 *   S2 at the exit, option 0 goes to the next chapter's first area the way 0x147394..0x1473d0 does;
 *   S3 draws LSW1's hint 682 (new text id) with the stock hint draw 0x140ecc, options at the stock "hint" y;
 *   S4 while inside an LSW1 level (ctx) text 55 / 56 point at LSW1's strings (status option, pause menu entry
 *      0x10ce10, its confirm prompt 0x10d064). In the Diner and everywhere in LSW2 they are the stock strings.
 * LSW2 levels and natives 29-31 entered from the Cantina never get here: lsw1_results_post only calls S1 for the
 * runs lsw1_flow.c handles (levels >= 32, natives only when entered from the Diner), and ctx is -1 for them. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "lsw1_statusmenu_text.h"

extern volatile s32 GAME_next_level;          /* 0x0025c420 gp-0x6448 */
extern volatile u8  GAMEF1_results[];         /* 0x00253a90 results struct */
extern u32 GAMEC_text_ptrs[];                 /* 0x0036ef68 text id -> string */
extern s16 *volatile GAME_hint_cur;           /* 0x0025c6fc gp-0x616c */
extern volatile float GAMEL1H_hint_c768;      /* 0x0025c768 gp-0x6100: hint alpha while 0x140ecc runs */
extern volatile s32 GAMESM_story_continue;    /* 0x0025c488 gp-0x63e0: set by "Continue Story" (0x1473d0) */
extern volatile float GAMESM_menu_y;          /* 0x0025c854 gp-0x6014: y of the first option (0.125)      */
extern volatile float GAMESM_menu_y_hint;     /* 0x0025c858 gp-0x6010: the same with a hint above (0.39)  */
extern char GAMESM_hint_draw[];               /* 0x00140ecc (a0 = -1) draws *GAME_hint_cur                */

int  lsw1_flow_ctx(void);                     /* lsw1_flow.c (lsw1_flow.diff): ctx_level                   */
void lsw1_flow_continue_to(int level);        /* lsw1_flow.c: from_diner = level (native 29-31 stays LSW1) */

#define RES_FREEPLAY 0x94
#define RES_TWO      0x96      /* second option allowed (0x148194..0x1481a4 sets it for LSW2 episodes) */
#define RES_NEWSTORY 0xa0      /* story completed for the first time in this run (0x148240)             */
#define RES_LEVEL    0xf4
#define RES_NEXT     0xf5
#define TEXT_HUB       55      /* LSW2 "Mos Eisley Cantina" = LSW1 "Dexter's Diner" */
#define TEXT_HUB_EXIT  56
#define AREA_CANTINA 0xb0
#define R_S2 18

static s32 sm_level = -1;      /* level whose status screen has LSW1's two options */
static s32 sm_next = -1;       /* its next chapter */
static s32 sm_hint;            /* draw hint 682 with them */

static const lsw1_level_info *sm_row(int level)
{
    int i;
    if (level < 0) return 0;
    for (i = 0; i < lsw1_levels_count; i++) if (lsw1_levels[i].level == level) return &lsw1_levels[i];
    return 0;
}

/* ---------------------------------------------------------------- S1 results
 * Called by lsw1_results_post (wraps 0xf603c / 0xf6c74 of 0x1475cc) for a handled run, after the stock set-up. */
void lsw1_sm_results(int level)
{
    const lsw1_level_info *row = sm_row(level), *nrow;
    sm_level = -1; sm_next = -1; sm_hint = 0;
    if (!row || row->is_ending || row->native) return;       /* natives: type 0x40, the draw's own single option */
    if ((s8)GAMEF1_results[RES_LEVEL] != level) return;      /* 0x1475cc left early (not two players) */
    if (GAMEF1_results[RES_FREEPLAY]) return;                /* LSW1 res+2: free play has the hub only */
    if ((s8)GAMEF1_results[RES_NEXT] != -1) return;          /* never for a level LSW2's own episode table knows */
    nrow = sm_row(row->next_level);
    if (!nrow || nrow->is_ending) return;                    /* LSW1 set-up 0x262150: chapter < count-2 */
    GAMEF1_results[RES_TWO] = 1;
    sm_level = level; sm_next = nrow->level;
    sm_hint = GAMEF1_results[RES_NEWSTORY] && level == lsw1_first_story_level;   /* LSW1 draw 0x265798: res+0x68 && level 0 */
}

/* ---------------------------------------------------------------- S2 exit
 * wrap PRE of `jal 0x4f1cc` at 0x147420, the single tail of the status exit 0x147288(choice): s2 = choice,
 * gp-0x6448 already holds the stock choice of area (0xb0 for our levels: res+0xf5 == -1). */
void lsw1_sm_exit_pre(u32 *regs)
{
    s32 next = sm_next, lvl = sm_level;
    u8 *rec;
    sm_level = -1; sm_next = -1; sm_hint = 0;
    if (lvl < 0 || next < 0 || next >= LSW1_LEVEL_TOTAL || bh_on()) return;
    if (regs[R_S2] != 0) return;                                      /* option 1: the hub (0xb0 -> Diner, F1) */
    if ((s8)GAMEF1_results[RES_LEVEL] != lvl || GAMEF1_results[RES_FREEPLAY]) return;
    if (GAME_next_level != AREA_CANTINA || lsw1_flow_ctx() != lvl) return;
    rec = LSW1_LEVEL_REC(next);
    GAME_next_level = *(volatile s16 *)*(u8 *volatile *)rec;          /* 0x147394: first area of the next level */
    if (*(volatile u8 *)(rec + 0x2e) & 2) return;                     /* 0x1473b8: never for our rows (0x10.., 0x40) */
    GAMESM_story_continue = 1;                                        /* 0x1473d0 */
    lsw1_flow_continue_to(next);
}

/* ---------------------------------------------------------------- S3 hint
 * wraps of the three `jal 0x146ccc` (f12 alpha, a0 results, a1 active) in the status draw 0x14b540. */
static struct { s16 id; u16 flags; float f4, dur, cool, remain; } sm_hint_rec;   /* PSP hint record, +8 = 0: no expiry */
static float sm_y_saved;
static s32 sm_y_set;
static int sm_hint_now(void)
{
    if (!sm_hint || sm_level < 0 || (s8)GAMEF1_results[RES_LEVEL] != sm_level) return 0;
    if (!GAMEF1_results[RES_TWO] || GAMEF1_results[RES_FREEPLAY]) return 0;
    return GAMEC_text_ptrs[L1SM_TEXT_HINT] != 0;
}
void lsw1_sm_draw_pre(u32 *regs)
{
    (void)regs;
    sm_y_set = 0;
    if (!sm_hint_now()) return;
    sm_y_saved = GAMESM_menu_y; GAMESM_menu_y = GAMESM_menu_y_hint; sm_y_set = 1;   /* 0x146f5c instead of 0x146f6c */
}
void lsw1_sm_draw_post(u32 *regs)
{
    union { u32 u; float f; } alpha;
    s16 *cur;
    bh_args a = BH_ARGS0; bh_ret r;
    if (!sm_y_set) return;
    sm_y_set = 0;
    GAMESM_menu_y = sm_y_saved;
    alpha.u = regs[34 + 12];                              /* f12 as passed to 0x146ccc (untouched: full restore) */
    cur = GAME_hint_cur;
    sm_hint_rec.id = (s16)L1SM_TEXT_HINT;
    GAME_hint_cur = &sm_hint_rec.id;                      /* 0x146f40..0x146f58 */
    GAMEL1H_hint_c768 = alpha.f;
    a.i[0] = 0xffffffffu;
    bh_call((void *)GAMESM_hint_draw, &a, &r);            /* bh_call: 16-aligned sp for the HUD code's VFPU */
    GAME_hint_cur = cur;
    GAMEL1H_hint_c768 = 0.0f;
}

/* ---------------------------------------------------------------- S4 hub labels
 * Called at every area start with on = "inside an LSW1 level" (lsw1_flow.c ctx_level >= 0: play areas, cutscenes,
 * the status screen; not the Diner). The text table is rebuilt by the loader 0x15873c, so nothing is cached but
 * the stock pointer, and only while ours is in place. */
static u32 sm_orig[2];
static void sm_swap(int slot, int stock_id, int our_id, int on)
{
    u32 ours = GAMEC_text_ptrs[our_id];
    if (!ours) return;                                    /* text not installed: leave the stock label */
    if (on) {
        if (GAMEC_text_ptrs[stock_id] != ours) { sm_orig[slot] = GAMEC_text_ptrs[stock_id]; GAMEC_text_ptrs[stock_id] = ours; }
    } else if (GAMEC_text_ptrs[stock_id] == ours && sm_orig[slot]) {
        GAMEC_text_ptrs[stock_id] = sm_orig[slot];
    }
}
void lsw1_sm_labels(int on)
{
    sm_swap(0, TEXT_HUB, L1SM_TEXT_DINER, on);
    sm_swap(1, TEXT_HUB_EXIT, L1SM_TEXT_EXIT, on);
}

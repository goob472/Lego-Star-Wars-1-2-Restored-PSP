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
 *   S5 (pending/endings) the last chapter of an episode (in the port always a native 29-31 entered from the Diner;
 *      next row is_ending): story mode shows "Continue Story" (57) alone and option 0 goes to the first area of
 *      the episode's ending level (46-48), as LSW1's exit 0x267f58 does for a next level of type 4; the ending
 *      level loads without the story crawl and its last cut (goto_level="map") goes to the credits area and
 *      from there to the hub (LSW1 0x2ada7c..0x2adacc, credits 0x238828 -> 0x7b). Free play: hub option only.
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
/* S5 (game_syms_endings.txt; all four are written together by the stock cut-end code 0x1a0cbc..0x1a0ce4) */
extern volatile s32 GAMEA2_hub_menu_flag;     /* 0x0025cfac gp-0x58bc: area change requested (LSW1 0x345d90)       */
extern volatile s32 GAMEEND_cf94;             /* 0x0025cf94 gp-0x58d4: set with the credits route (0x1a0cc8)       */
extern volatile s32 GAMEEND_cfbc;             /* 0x0025cfbc gp-0x58ac: set with the credits route (0x1a0ccc)       */
extern volatile s32 GAMEEND_credits_ep;       /* 0x0025cc24 gp-0x5c44: episode index of the credits music 0x15b018 */
extern volatile s32 GAMEA2_cur_level;         /* 0x0025c444 gp-0x6424 current level index                          */
extern u8 *volatile GAME_cur_area;            /* 0x0025c4a0 current area struct (+0x120 level)                     */

#define RES_FREEPLAY 0x94
#define RES_TWO      0x96      /* second option allowed (0x148194..0x1481a4 sets it for LSW2 episodes) */
#define RES_NEWSTORY 0xa0      /* story completed for the first time in this run (0x148240)             */
#define RES_LEVEL    0xf4
#define RES_NEXT     0xf5
#define TEXT_HUB       55      /* LSW2 "Mos Eisley Cantina" = LSW1 "Dexter's Diner" */
#define TEXT_HUB_EXIT  56
#define TEXT_CONTINUE  57      /* "Continue Story" in LSW1 and LSW2 */
#define AREA_CANTINA 0xb0
#define AREA_CREDITS 0xc3      /* "credits" (LSW1 area 0x7d) */
#define LEVEL_TYPE_ENDING 0x02 /* level record +0x2e: LSW2's episode-ending bit (LSW1 type 4) */
/* 1 = LSW1's route ending -> credits -> hub. 0 = ending -> hub directly (not LSW1; only if the owner decides the
 * engine's credits roll, which shows LSW2's credit list and music, must not follow an LSW1 ending). */
#ifndef LSW1_ENDING_CREDITS
#define LSW1_ENDING_CREDITS 1
#endif
#define R_S2 18

static s32 sm_level = -1;      /* level whose status screen has LSW1's two options */
static s32 sm_next = -1;       /* its next chapter */
/* not static: the lead reads / writes these through the blob map (memory-only tests, REPORT.md) */
volatile s32 lsw1_sm_hint;            /* draw hint 682 with the two options                                     */
volatile s32 lsw1_sm_hint_draws;      /* test: number of times the hint draw 0x140ecc was called for it         */
volatile u32 lsw1_sm_hint_alpha;      /* test: float bits of the alpha given to the last hint draw              */
volatile s32 lsw1_sm_end_level = -1;  /* S5: level whose status screen is "Continue Story" alone -> ending      */
volatile s32 lsw1_sm_end_next = -1;   /* S5: that ending level                                                  */
#define sm_hint lsw1_sm_hint
#define sm_end_level lsw1_sm_end_level
#define sm_end_next lsw1_sm_end_next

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
    sm_level = -1; sm_next = -1; sm_hint = 0; sm_end_level = -1; sm_end_next = -1;
    if (!row || row->is_ending) return;
    if ((s8)GAMEF1_results[RES_LEVEL] != level) return;      /* 0x1475cc left early (not two players) */
    if (GAMEF1_results[RES_FREEPLAY]) return;                /* LSW1 res+2: free play has the hub only */
    if ((s8)GAMEF1_results[RES_NEXT] != -1) return;          /* never for a level LSW2's own episode table knows */
    nrow = sm_row(row->next_level);
    if (!nrow) return;
    if (nrow->is_ending) {
        /* S5. LSW1 set-up 0x262150: chapter == count-2 (Maul / Dooku / Vader): res+6 = the ending level, res+4 = 0
         * -> draw 0x265798 shows 57 alone, exit 0x267f58(0) goes to the ending. Story mode only, first time or replay. */
        if (nrow->level >= LSW1_FIRST_LEVEL && nrow->level < LSW1_LEVEL_TOTAL) { sm_end_level = level; sm_end_next = nrow->level; }
        return;
    }
    if (row->native) return;                                 /* a native with a next chapter: none in the table */
    GAMEF1_results[RES_TWO] = 1;
    sm_level = level; sm_next = nrow->level;
    sm_hint = GAMEF1_results[RES_NEWSTORY] && level == lsw1_first_story_level;   /* LSW1 draw 0x265798: res+0x68 && level 0 */
}

/* ---------------------------------------------------------------- S2 exit
 * wrap PRE of `jal 0x4f1cc` at 0x147420, the single tail of the status exit 0x147288(choice): s2 = choice,
 * gp-0x6448 already holds the stock choice of area (0xb0 for our levels: res+0xf5 == -1). */
void lsw1_sm_exit_pre(u32 *regs)
{
    s32 next = sm_next, lvl = sm_level, elvl = sm_end_level, enext = sm_end_next;
    u8 *rec;
    sm_level = -1; sm_next = -1; sm_hint = 0; sm_end_level = -1; sm_end_next = -1;
    if (elvl >= 0 && enext >= LSW1_FIRST_LEVEL && enext < LSW1_LEVEL_TOTAL && !bh_on()) {
        /* S5: the type-0x40 branch 0x1472f0 came straight here with 0xb0. LSW1 exit 0x267f58: choice 0 and
         * res+6 != -1 -> first area of that level; its type & 4 -> 0x345d90 = 1 and NOT the story-continue flag
         * (PSP 0x1473b8..0x1473c8 for a next level of type & 2: gp-0x58bc = 1, gp-0x63e0 untouched). */
        if (regs[R_S2] != 0) return;
        if ((s8)GAMEF1_results[RES_LEVEL] != elvl || GAMEF1_results[RES_FREEPLAY]) return;
        if (GAME_next_level != AREA_CANTINA || lsw1_flow_ctx() != elvl) return;
        rec = LSW1_LEVEL_REC(enext);
        GAME_next_level = *(volatile s16 *)*(u8 *volatile *)rec;
        GAMEA2_hub_menu_flag = 1;
        return;
    }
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
static u32 sm_alpha_bits;      /* f12 of the wrapped call, taken in PRE: the wrap saves the register file again after
                                * the call (tools/inject.py build_wrap step 4), so POST sees the f12 0x146ccc left */
static u32 sm_txt_saved;       /* S5: stock pointer of text 55 while the single option reads "Continue Story" */
static s32 sm_txt_set;
static int sm_end_now(void)
{
    if (sm_end_level < 0 || (s8)GAMEF1_results[RES_LEVEL] != sm_end_level) return 0;
    if (GAMEF1_results[RES_FREEPLAY] || GAMEF1_results[RES_TWO]) return 0;
    if (GAMEF1_results[0xa3] || GAMEF1_results[0xa7]) return 0;          /* minikit / challenge results: 707 + 55 */
    return GAMEC_text_ptrs[TEXT_CONTINUE] != 0;
}
static int sm_hint_now(void)
{
    if (!sm_hint || sm_level < 0 || (s8)GAMEF1_results[RES_LEVEL] != sm_level) return 0;
    if (!GAMEF1_results[RES_TWO] || GAMEF1_results[RES_FREEPLAY]) return 0;
    return GAMEC_text_ptrs[L1SM_TEXT_HINT] != 0;
}
void lsw1_sm_draw_pre(u32 *regs)
{
    sm_y_set = 0; sm_txt_set = 0;
    sm_alpha_bits = regs[34 + 12];
    if (sm_end_now()) {
        /* S5: the draw's type-0x40 branch 0x146d54 shows text 55 alone; LSW1 shows 57 alone (0x265798, res+4 = 0) */
        sm_txt_saved = GAMEC_text_ptrs[TEXT_HUB]; GAMEC_text_ptrs[TEXT_HUB] = GAMEC_text_ptrs[TEXT_CONTINUE]; sm_txt_set = 1;
        return;
    }
    if (!sm_hint_now()) return;
    sm_y_saved = GAMESM_menu_y; GAMESM_menu_y = GAMESM_menu_y_hint; sm_y_set = 1;   /* 0x146f5c instead of 0x146f6c */
}
void lsw1_sm_draw_post(u32 *regs)
{
    union { u32 u; float f; } alpha;
    s16 *cur;
    bh_args a = BH_ARGS0; bh_ret r;
    (void)regs;
    if (sm_txt_set) { sm_txt_set = 0; GAMEC_text_ptrs[TEXT_HUB] = sm_txt_saved; }
    if (!sm_y_set) return;
    sm_y_set = 0;
    GAMESM_menu_y = sm_y_saved;
    alpha.u = sm_alpha_bits;                              /* f12 as passed to 0x146ccc (saved in PRE) */
    lsw1_sm_hint_alpha = alpha.u; lsw1_sm_hint_draws++;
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

/* ---------------------------------------------------------------- S5 ending level
 * LSW1: an ending level (type 4: levels 6 / 12 / 19, all areas cutscenes) is loaded without the story crawl
 * (0x251668: the crawl branch needs type & 4 == 0) and its last cut has goto_level="map": the cut-end code
 * 0x2ada7c..0x2adacc sees "next area is in the hub level and this level is type 4" and goes to the credits area
 * 0x7d (0x3662b8 = 0x7d, 0x345cd8 = 0x345d78 = 0x345d90 = 1); the credits 0x238828 end in the hub 0x7b.
 * LSW2 PSP has the same code for its own endings (type & 2): crawl test 0x12e4b0 / 0x12e51c, cut end 0x1a0c84..
 * 0x1a0ce4 (credits 0xc3, gp-0x58bc = gp-0x58d4 = gp-0x58ac = 1), credits 0x10e854 -> 0xb0, which lsw1_commit_hook
 * turns into the Diner. The port's endings 46-48 are type 0x10 (notes/A1.md: the boot special-cases type & 6), so
 *   E1 the ending bit is put on the level record only between the two wraps below, i.e. only for the crawl test of
 *      the level-start function 0x12e338 (post of `jal 0x1d3690` at 0x12e448 .. pre of `jal 0x127ae8` at 0x12e5f4,
 *      the single entry of the no-crawl branch); nothing else reads the type in between;
 *   E2 post of `jal 0x118088` at 0x1a0ce8 (cut end, next area in the hub level, level without the ending bit: the
 *      stock call picks the level's "status" area, which for a level without one is its own last area, 0x11801c)
 *      does what 0x1a0cbc..0x1a0ce4 does. */
static volatile u8 *sm_end_type;   /* level record +0x2e that carries the temporary ending bit */
static const lsw1_level_info *sm_ending_row(int level)
{
    const lsw1_level_info *row = sm_row(level);
    if (!row || !row->is_ending || level < LSW1_FIRST_LEVEL || level >= LSW1_LEVEL_TOTAL || bh_on()) return 0;
    return row;
}
void lsw1_end_load_post(u32 *regs)         /* wrap 0x0012e448 -,lsw1_end_load_post */
{
    (void)regs;
    if (sm_end_type) { *sm_end_type &= (u8)~LEVEL_TYPE_ENDING; sm_end_type = 0; }
    if (!sm_ending_row(GAMEA2_cur_level)) return;
    sm_end_type = LSW1_LEVEL_REC(GAMEA2_cur_level) + 0x2e;
    if (*sm_end_type & LEVEL_TYPE_ENDING) { sm_end_type = 0; return; }      /* already an ending for the engine */
    *sm_end_type |= LEVEL_TYPE_ENDING;
}
void lsw1_end_load_pre(u32 *regs)          /* wrap 0x0012e5f4 lsw1_end_load_pre,- */
{
    (void)regs;
    if (sm_end_type) { *sm_end_type &= (u8)~LEVEL_TYPE_ENDING; sm_end_type = 0; }
}
void lsw1_end_cut_post(u32 *regs)          /* wrap 0x001a0ce8 -,lsw1_end_cut_post */
{
    u8 *area = GAME_cur_area;
    s32 lvl;
    (void)regs;
    if (!area) return;
    lvl = *(volatile s32 *)(area + 0x120);
    if (!sm_ending_row(lvl) || lsw1_flow_ctx() != lvl) return;
#if LSW1_ENDING_CREDITS
    GAME_next_level = AREA_CREDITS;        /* 0x1a0cbc..0x1a0ccc; gp-0x58bc is set by 0x118088 and again at 0x1a0d30 */
    GAMEEND_cf94 = 1;
    GAMEEND_cfbc = 1;
    GAMEEND_credits_ep = 0;                /* 0x1a0cd0: the level's episode (+0x3c), ours is -1: see REPORT U4 */
#else
    GAME_next_level = AREA_CANTINA;        /* lsw1_commit_hook: the Diner */
#endif
}

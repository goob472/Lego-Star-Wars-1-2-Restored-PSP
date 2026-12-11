/* lsw1_flow.c - workstream A2: LSW1 level flow around Dexter's Diner (area 59), notes/A2.md.
 *
 *  F1 commit hook 0xf6b1c (the level loop's single "next area becomes current" point, analysis/save_flow.md 3.3):
 *     - an LSW1 level (>= 32, or native 29-31 entered from the Diner) going to the Cantina (0xb0, every exit path:
 *       status exit, pause quit, ...) goes to the Diner (59) instead, with the Diner's FR set-up (fr_mode.c);
 *     - leaving the Diner through one of our doors: remember the story/free-play choice of the door menu.
 *  F2 area-start hook 0x12d9d4 (after fr_mode.c's FR2 at 0x12d9c4): tracks "inside an LSW1 level" and re-applies
 *     the door menu's mode that FR2's fr_exit() just overwrote.
 *  F3 hook 0x12dbe4 (area start, before the hub spawn test): in the Diner set the door locks once and spawn at the
 *     door of the level we came back from.
 *  F4 hook 0x125fe4 (door handler 0x125d3c, after the door set the next area): in the Diner a door of a locked
 *     level is refused, an unlocked one opens the stock hub door menu (0x10: story / free play) exactly like the
 *     Cantina hub does (0x126030..0x1260b0).
 *  F5 wraps of `jal 0x1475cc` (results) at 0xf603c / 0xf6c74: LSW2's own % increments / gold bricks undone for
 *     LSW1 levels, then the combined % is rebuilt (F1, lsw1_pct.c); free-play completion and the natives' True Jedi
 *     recorded (F1, notes/F1.md); newly completed story -> next level, Ep II/III ch1 (after Ep I ch1 only), story characters (C's
 *     lsw1_chars_story_unlock_name). The Ep IV bonus opens after True Jedi in all 17 chapters (level_unlocked).
 * Everything runs at a transition (door, area load, results); nothing per frame. */
#include "bh.h"
#include "lsw1_save.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "chars_lsw1.h"
#include "fr_mode.h"                         /* work/diner/src: fr_on(), fr_diner_enter() */

extern volatile s32 GAME_next_level;          /* 0x0025c420 gp-0x6448 next area (-1 none)                  */
extern volatile s32 GAMEA2_cur_area_id;       /* 0x0025c41c gp-0x644c current area index                   */
extern volatile s32 GAMEA2_cur_level;         /* 0x0025c444 gp-0x6424 current level index                  */
extern u8 *volatile GAME_cur_area;            /* 0x0025c4a0 current area struct (+0x11c area, +0x120 level) */
extern volatile s32 GAME_freeplay;            /* 0x0025c330 gp-0x6538 */
extern volatile s32 GAME_mode_b;              /* 0x0025c334 gp-0x6534 */
extern volatile s32 GAME_fp_mode;             /* 0x0025c114 */
extern char GAME_start_spline_name[];         /* 0x002531dc */
extern u8 *GAME_find_door(u8 *area, const char *name);   /* 0x0011f710 */
extern char *GAME_strcpy(char *d, const char *s);        /* 0x000050ac */
extern void GAME_ui_enter(void);              /* 0x0014ed50 */
extern void GAME_ui_leave(void);              /* 0x00140d20 */
extern void GAME_menu_push(int id, int a, int b);        /* 0x000c2738 */
extern void GAMEA2_hub_cam_reset(void);       /* 0x001e7390 (no args; sets its own f12) */
extern u8 *GAMEA2_obstacle_find(u8 *area, const char *name);   /* 0x00187a1c (area struct, name) */
extern volatile s32 GAMEA2_hub_pick;          /* 0x0025e0d4 gp-0x4794 area picked by the hub door menu     */
extern volatile float GAMEA2_hub_f1;          /* 0x0025e0d8 gp-0x4790 */
extern volatile float GAMEA2_hub_f2;          /* 0x0025e0dc gp-0x478c */
extern volatile float GAMEA2_hub_f3;          /* 0x0025deac gp-0x49bc */
extern volatile s32 GAMEA2_hub_menu_flag;     /* 0x0025cfac gp-0x58bc */
extern u8 GAMEA2_save[];                      /* 0x0036e880 LSW2 SAVE */
extern volatile u16 GAMEA2_save_pct;          /* 0x0036ec50 SAVE+0x3d0 u16 completion %  */
extern volatile u8  GAMEA2_save_bricks;       /* 0x0036ec52 SAVE+0x3d2 u8 gold bricks    */
extern volatile u8  GAMEF1_results[];         /* 0x00253a90 results struct (0x1475cc s4)  */
void lsw1_pct_refresh(void);                  /* lsw1_pct.c (F1): rebuild the combined SAVE+0x3d0 */
extern volatile u32 GAME_players[8];          /* 0x002498dc player slot pointers (+0xf22 s16 char id)      */
extern volatile s16 GAME_slot_char[2];        /* 0x003839f8 per-player char ids (Free Play menu choice)    */
extern volatile u16 GAME_surface_tab[128];   /* 0x002533b8 terrain surface table, 32 x 8 bytes (+6 u16 flags, bit 2 = shiny) */
extern void GAME_party_setup(int c1, int c2, int level, int a, int b);   /* 0x00117b20 */
#define LVL_MOSEISLEY 2                       /* fr_mode.c: the Diner runs as a Mos Eisley area             */
#define AREA_FL_CUTSCENE 0x20                 /* area record +4 (fr_mode.c AREA_FLAGS)                      */
#define AREA_FL_STATUS   0x40


#define AREA_DINER   59
#define AREA_CANTINA 0xb0
#define AREA_KEEP1   195       /* shared status / ending areas used by levels with status_area -1 */
#define AREA_KEEP2   196
#define R_S6 22

/* ---------------------------------------------------------------- tables */
static const lsw1_level_info *row_of(int level)
{
    int i;
    if (level < 0) return 0;
    for (i = 0; i < lsw1_levels_count; i++) if (lsw1_levels[i].level == level) return &lsw1_levels[i];
    return 0;
}
static int area_level(int area)
{
    if (area < 0 || area >= LSW1_AREA_TOTAL) return -1;
    return *(volatile s8 *)(LSW1_AREA_REC(area) + 0x30);
}
/* 12-byte record of any level: LSW2 SAVE+0x1a0 for 0..31, ours above */
static u8 *rec_any(int level)
{
    if (level >= 0 && level < LSW1_FIRST_LEVEL) return GAMEA2_save + 0x1a0 + 12 * level;
    return lsw1_level_rec(level);
}
static int story_done(int level) { u8 *r = rec_any(level); return r && r[1]; }
static int in_list(const signed char *l, int v) { for (; *l >= 0; l++) if (*l == v) return 1; return 0; }
/* True Jedi of a level, story or free play: LSW2 rec+2 / rec+3 (LSW1 has one TJ flag, rec+2 of its 8-byte record). */
static int tj_done(int level) { u8 *r = rec_any(level); return r && (r[2] || r[3]); }
/* LSW1 bonus rule (LSW1 ELF results 0x262828..0x2628c8, notes/D3.md): every new True Jedi raises SAVE+2; when it
 * reaches the number of story chapters (17, 0x575950) the bonus record is unlocked (SAVE+0x1b0 = rec[20]+0). */
static int all_tj(void)
{
    int i;
    for (i = 0; lsw1_tj_levels[i] >= 0; i++) if (!tj_done(lsw1_tj_levels[i])) return 0;
    return i > 0;
}

/* LSW1 door rules (traced in the LSW1 ELF, notes/D3.md): new-game levels (Ep I ch1); a record unlocked by our
 * results code; the previous chapter's story done (results 0x262448/0x26260c: next chapter of the episode; this is
 * also the Maul / Dooku / Vader rule: native 29/30/31 open when ch5 / ch4 / ch5 of their episode is done, their own
 * LSW2 record is not consulted); Ep II/III ch1 after the story of Ep I ch1 (0x2625b0..0x2625ec: level index 0 only);
 * the Ep IV bonus after True Jedi in all 17 story chapters (0x262828..0x2628c8). */
static int level_unlocked(int level)
{
    int i;
    u8 *r;
    if (in_list(lsw1_new_game_unlocked, level)) return 1;
    if (level >= LSW1_FIRST_LEVEL && (r = lsw1_level_rec(level)) && r[0]) return 1;
    if (level == lsw1_bonus_level) return all_tj();
    for (i = 0; i < lsw1_levels_count; i++) {
        const lsw1_level_info *p = &lsw1_levels[i];
        if (p->next_level == level && !p->is_ending && story_done(p->level)) return 1;
    }
    if (in_list(lsw1_first_story_unlocks, level)) return story_done(lsw1_first_story_level);
    return 0;
}

/* for lsw1_diner_info.c */
u8 *lsw1_rec_any(int level) { return rec_any(level); }
int lsw1_rec_unlocked(int level) { return level_unlocked(level); }
int lsw1_rec_tj(int level) { return tj_done(level); }
int lsw1_rec_all_tj(void) { return all_tj(); }
void lsw1_info_start(u8 *area);
void lsw1_kits_start(u8 *area);
void lsw1_info_menu(int level);
void lsw1_pages_pre(int level);
void lsw1_pages_post(int level);
void lsw1_superkit_before(void);          /* lsw1_statuskits.c */
void lsw1_superkit_after(void);

/* ---------------------------------------------------------------- state */
static s32 ctx_level = -1;        /* LSW1 level we are in (its areas, status, cutscenes) or -1          */
static s32 from_diner = -1;       /* level entered from the Diner (lets native 29-31 count as LSW1)     */
int lsw1_flow_is_lsw1(int lvl) { return lvl >= LSW1_FIRST_LEVEL || (lvl >= 0 && lvl == from_diner); }   /* for lsw1_extras.c */
static s32 door_pending = -1;     /* level whose door menu was opened in the Diner                      */
static s32 ret_level = -1;        /* level we return from: spawn at its door                            */
static s32 pend_valid, pend_freeplay, pend_mode_b, pend_fp_mode;
static s32 last_c1 = -1, last_c2 = -1;  /* characters of the last LSW1 play area left (Diner return party)  */

/* lsw1_statusmenu.c */
void lsw1_sm_results(int level);
void lsw1_sm_labels(int on);
void lsw1_moves_side(int lsw1);                 /* lsw1_moves.c: LSW1's or LSW2's movement values */
void lsw1_obsfx_start(u8 *area); void lsw1_obsfx_frame(void);   /* lsw1_obsfx.c: sounds of doors and lifts */
int  lsw1_flow_ctx(void) { return ctx_level; }
/* "Continue Story" on the status screen goes straight to the next chapter: a native 29-31 reached that way is
 * still an LSW1 run (results, exit to the Diner), exactly as if its Diner door had been used. */
void lsw1_flow_continue_to(int level) { from_diner = level; }

/* A play area of an LSW1 level (not a cutscene or the status screen): the players there are the real party. */
static int area_is_play(int area)
{
    if (area < 0 || area >= LSW1_AREA_TOTAL) return 0;
    return !(*(volatile u32 *)(LSW1_AREA_REC(area) + 4) & (AREA_FL_CUTSCENE | AREA_FL_STATUS));   /* record +4 flags */
}
static s32 player_char(int i)
{
    u32 p = GAME_players[i];
    return p ? *(volatile s16 *)(p + 0xf22) : -1;
}

/* The play areas flown or driven (Podrace B/C/A, Gunship_A/B, Dogfight_A): the players there ARE the vehicles. */
static int area_is_vehicle(int area) { return (area >= 224 && area <= 226) || area == 265 || area == 266 || area == 268; }
extern s16 GAME_status_party[2]; /* 0x00253b1c: the pair a status screen arrived with (0x1475cc) */
extern s32 GAME_hub_chars[2];   /* 0x0024a4b0: the player's own hub pair (kept in the save); the engine builds the Cantina party from it (0x10006c) */

static int diner_now(u8 *area)
{
    return area && *(volatile s32 *)(area + 0x11c) == AREA_DINER && fr_on() && !bh_on();
}

/* ---------------------------------------------------------------- F1 commit */
/* hook 0x000f6b1c, displaced `lw a0,-0x644c(gp) ; lw a1,-0x6448(gp)` (cur, next; both re-read after us) */
void lsw1_credits_commit(int next, int lsw1);
void lsw1_commit_hook(u32 *regs)
{
    s32 next = GAME_next_level, cur = GAMEA2_cur_area_id;
    (void)regs;
    if (next < 0 || bh_on()) return;
    lsw1_credits_commit(next, ctx_level >= 0 && row_of(ctx_level) && row_of(ctx_level)->is_ending);   /* lsw1_credits.c */
    if (door_pending >= 0) {
        if (cur == AREA_DINER && area_level(next) == door_pending) {
            from_diner = door_pending;
            pend_freeplay = GAME_freeplay; pend_mode_b = GAME_mode_b; pend_fp_mode = GAME_fp_mode;
            pend_valid = 1;
        }
        door_pending = -1;
    }
    /* The single point where an LSW1 level's exit (status exit, pause quit, ...) has picked the Cantina: enter the
     * Diner instead. fr_diner_enter() (fr_mode.c) runs FR's fr_enter() and sets GAME_next_level = 59 itself; this
     * runs once per exit because the next commit sees 59, not 0xb0 (and fr_enter() is a no-op while FR is on). */
    /* Remember the party while it exists: the exit below usually runs from the status area, where GAME_players are
     * null, so fr_enter()'s "keep the players' own characters" would set up a -1/-1 party (nobody spawns in the Diner). */
    if (ctx_level >= 0 && area_is_play(cur) && GAME_players[0]) {
        if (area_is_vehicle(cur)) { last_c1 = GAME_hub_chars[0]; last_c2 = GAME_hub_chars[1]; }   /* no pods / ships in the Diner */
        else { last_c1 = player_char(0); last_c2 = player_char(1); }
    }
    if (next == AREA_CANTINA && ctx_level >= 0) {
        ret_level = ctx_level;
        {   /* an episode ending (46-48, no door of its own) returns to the door of the chapter it follows */
            const lsw1_level_info *er = row_of(ctx_level);
            int i;
            if (er && er->is_ending)
                for (i = 0; i < lsw1_levels_count; i++)
                    if (lsw1_levels[i].next_level == ctx_level && lsw1_levels[i].door) { ret_level = lsw1_levels[i].level; break; }
        }
        fr_diner_enter();
        if (last_c1 >= 0) {   /* the same Free Play start fr_enter() does, with the saved party (on the status screen GAME_players is
                               * null or still holds the old records, pods included; in a play area last_c1/c2 were set just above) */
            GAME_slot_char[0] = (s16)last_c1; GAME_slot_char[1] = (s16)last_c2;
            GAME_party_setup(last_c1, last_c2, LVL_MOSEISLEY, -1, 1);
            /* leaving a status screen the engine puts the pair it arrived with back (0xf58e0: 0x253b1c -> 0x3707b0) after this */
            GAME_status_party[0] = (s16)last_c1; GAME_status_party[1] = (s16)last_c2;
        }
    }
}

/* Darth Maul, Count Dooku and Darth Vader (29-31) are in both games: LSW1's True Jedi targets (its level table, Story / Free Play)
 * when entered from the Diner, LSW2's (10000 / 20000, what its parser leaves there) from the Cantina. */
static void native_targets(int lvl)
{
    static const u16 lsw1_tj[3][2] = { { 25010, 42840 }, { 3000, 4500 }, { 14000, 18000 } };
    int k;
    if (lvl < 29 || lvl > 31) return;
    for (k = 0; k < 2; k++)
        *(volatile u32 *)(LSW1_LEVEL_REC(lvl) + 0x30 + 4 * k) = lvl == from_diner ? lsw1_tj[lvl - 29][k] : 10000u * (k + 1);
}

/* ---------------------------------------------------------------- automated hints */
/* wrap 0x000f56e0: the per-frame call of LSW2's automated tutorial hints 0x1444e0 (texts 600-611: "Walk up to friendly
 * characters and press [TAG]...", Free Play R/L, Force...). LSW2 shows 602 whenever a taggable friendly character that
 * is not a player is near; LSW1 levels (TC-14, the Diner crowd...) almost always have one, so the hint sat on screen
 * through every LSW1 level and the Diner. LSW1 has no automated hints: its tutorials come from each level's own script
 * (SetHint in ai/level1.scp, trigger areas, ids remapped by lsw1_install), which this does not touch.
 * In an LSW1 level (incl. its cutscenes/status) and in the Diner, the call runs with the current level record's
 * "no automated hints" bit (+0x2e & 4, tested at the top of 0x1444e0) set, so the engine takes its own no-hint path
 * (which also clears a hint already on screen); the byte is restored right after. LSW2 levels are unchanged. */
extern u8 *volatile GAME_cur_area;            /* 0x0025c4a0 current area struct (+0x130 level record)      */
extern s16 *volatile GAME_hint_cur;           /* 0x0025c6fc active hint record (+0 s16 text id), 0 = none  */
volatile s32 lsw1_autohint_off = 1;     /* 1 = fix active (default); tests write 0 through the debugger for an A/B */
static volatile u8 *hint_rec;
static u8 hint_saved;
int lsw1_obsfx_area(u8 *area) { return ctx_level >= 0 || diner_now(area); }
void lsw1_autohint_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *rec;
    (void)regs; hint_rec = 0;
    if (area && (ctx_level >= 0 || diner_now(area))) lsw1_obsfx_frame();
    if (!lsw1_autohint_off || !area || bh_on()) return;
    if (ctx_level < 0 && !diner_now(area)) return;
    rec = *(u8 *volatile *)(area + 0x130);
    if (!rec) return;
    hint_rec = rec + 0x2e; hint_saved = *hint_rec; *hint_rec = (u8)(hint_saved | 4);
    /* the engine's no-hint path keeps a hint that is already active (only timed hints expire): drop an automated
     * one (600-611); LSW1's scripted hints (remapped ids 698, 699, 1550..) stay */
    if (GAME_hint_cur && *GAME_hint_cur >= 600 && *GAME_hint_cur <= 611) GAME_hint_cur = 0;
}
void l1cmd_frame(void);                 /* lsw1_cmds.c: LSW1 door triggers + timed script commands */
void lsw1_autohint_post(u32 *regs)
{
    (void)regs;
    if (hint_rec) { *hint_rec = hint_saved; hint_rec = 0; }
    l1cmd_frame();
}

/* ---------------------------------------------------------------- F2 area start */
/* hook 0x0012d9d4 in 0x12d9c0(area), displaced `sw s7,0x88(sp) ; sw fp,0x8c(sp)`; s6 = area struct */
static void area_start_body(u32 *regs)
{
    u8 *area = (u8 *)regs[R_S6];
    s32 idx, lvl;
    const lsw1_level_info *row;
    if (!area) return;
    idx = *(volatile s32 *)(area + 0x11c);
    lvl = *(volatile s32 *)(area + 0x120);
    /* Issue 6 quick fix (the owner 2026-12-07): LSW1's Diner floor is terrain surface 2, which LSW2 flags "shiny" (u16 flag
     * bit 2 at +6 of its 8-byte entry in the surface table), so the engine drew a solid upside-down copy of every
     * character over the opaque converted floor. Clear the bit while in the Diner, restore it for every other area
     * (LSW2's own shiny floors keep their reflections). */
    if (diner_now(area)) GAME_surface_tab[2 * 4 + 3] &= (u16)~2;
    else GAME_surface_tab[2 * 4 + 3] |= 2;
    if (pend_valid) {                    /* first area after the Diner door: FR2's fr_exit() reset the modes */
        pend_valid = 0;
        GAME_freeplay = pend_freeplay; GAME_mode_b = pend_mode_b;
        if (pend_freeplay) GAME_fp_mode = pend_fp_mode;
    }
    if (bh_on()) { ctx_level = -1; return; }
    if (idx == AREA_DINER) { ctx_level = -1; from_diner = -1; last_c1 = last_c2 = -1; return; }
    row = row_of(lvl);
    native_targets(lvl);
    if (row && (lvl >= LSW1_FIRST_LEVEL || lvl == from_diner)) ctx_level = lvl;
    else if (ctx_level >= 0 && (idx == AREA_KEEP1 || idx == AREA_KEEP2)) { /* keep */ }
    else { ctx_level = -1; from_diner = -1; }
}
void lsw1_area_start_hook(u32 *regs)
{
    area_start_body(regs);
    lsw1_moves_side(ctx_level >= 0 || diner_now((u8 *)regs[R_S6]));
    lsw1_obsfx_start((u8 *)regs[R_S6]);
    lsw1_sm_labels(ctx_level >= 0);      /* text 55 / 56 = LSW1's hub strings inside an LSW1 level only */
}

int lsw1_diner_is_now(void) { return GAME_cur_area && diner_now(GAME_cur_area); }

/* ---------------------------------------------------------------- F3 Diner set-up */
/* hook 0x0012dbe4, displaced `lw a0,0x120(s6) ; ori a1,zero,0x1c` (hub spawn test; every path of 0x12d9c0 passes) */
void lsw1_diner_setup_hook(u32 *regs)
{
    u8 *area = (u8 *)regs[R_S6];
    const lsw1_level_info *row;
    if (!diner_now(area)) return;
    lsw1_info_start(area); lsw1_kits_start(area);               /* locks and lights of the doors */
    row = row_of(ret_level);
    ret_level = -1;
    if (row && row->door) {
        u8 *rec = GAME_find_door(area, row->door);
        if (rec) GAME_strcpy(GAME_start_spline_name, (const char *)rec);   /* applied by 0x125a44 at 0x12dd84 */
    }
}

/* ---------------------------------------------------------------- F4 Diner doors */
/* hook 0x00125fe4 in the door handler, displaced `lw a1,-0x63c8(gp) ; lw a2,0x11c(a1)`; a0 = next area the door
 * just set (gp-0x6448). The handler continues `beq a0,a2(cur area) -> return`, so a0 = cur area ends it. */
void lsw1_door_hook(u32 *regs)
{
    u8 *area = GAME_cur_area;
    s32 next = (s32)regs[W_A0], lvl, id;
    const lsw1_level_info *row;
    if (!diner_now(area)) return;
    lvl = area_level(next);
    row = row_of(lvl);
    if (!row || row->is_ending || !row->door) return;
    id = *(volatile s32 *)(area + 0x11c);
    regs[W_A0] = (u32)id;                           /* end the handler: the door itself loads nothing */
    if (!level_unlocked(lvl)) { GAME_next_level = -1; return; }
    /* the Cantina hub's own door-menu sequence 0x126030..0x1260b0 */
    GAME_ui_enter();
    GAMEA2_hub_pick = next;
    GAME_next_level = -1;
    GAMEA2_hub_f1 = 0.0f; GAMEA2_hub_f2 = 0.0f; GAMEA2_hub_f3 = 0.0f;
    GAMEA2_hub_cam_reset();
    GAMEA2_hub_menu_flag = 1;
    GAME_menu_push((*(volatile u8 *)(LSW1_LEVEL_REC(lvl) + 0x2e) & 4) ? 0x11 : 0x10, -1, -1);
    GAME_ui_leave();
    door_pending = lvl;
    lsw1_info_menu(lvl);
}

/* ---------------------------------------------------------------- F5 results */
static s32 res_level = -1;
static u8  res_story_was;
static u16 res_pct;
static u8  res_bricks;
/* wraps 0x000f603c / 0x000f6c74 `jal 0x1475cc(level, flag)` */
void lsw1_results_pre(u32 *regs)
{
    s32 lvl = (s32)regs[W_A0];
    const lsw1_level_info *row = row_of(lvl);
    u8 *r;
    res_level = -1;
    if (bh_on() || !row || row->is_ending || !(r = rec_any(lvl))) return;
    if (lvl < LSW1_FIRST_LEVEL && lvl != from_diner) return;   /* native 29-31 played from LSW2's own hub */
    res_level = lvl;
    res_story_was = r[1];
    res_pct = GAMEA2_save_pct; res_bricks = GAMEA2_save_bricks;
    lsw1_pages_pre(lvl); lsw1_superkit_before();
}
static void lsw1_results_post_body(u32 *regs)
{
    s32 lvl = res_level;
    const lsw1_level_info *row = row_of(lvl), *nrow;
    u8 *r;
    int i;
    (void)regs;
    res_level = -1;
    if (lvl < 0 || !row || !(r = rec_any(lvl))) return;
    if (lvl >= LSW1_FIRST_LEVEL) { GAMEA2_save_pct = res_pct; GAMEA2_save_bricks = res_bricks; }  /* no LSW2 weights/bricks */
    /* F1 (notes/F1.md). Results 0x1475cc only runs for a finished level, and it records the story (0x148208: res+0x94
     * free play == 0) with no other completion test, so the same run in free play (res+0x94 != 0) is "free play done". */
    if (lvl >= LSW1_FIRST_LEVEL && GAMEF1_results[0x94]) lsw1_level_set_fp_done(lvl);
    /* F1: natives 29-31 (type 0x40) entered from the Diner: the stock True Jedi writer 0x148680..0x1486cc skips them
     * (`andi 0x16` != 0x10), so LSW1's TJ (needed by all_tj() for the bonus) could never be earned. Record it the
     * way 0x1486a4 does, rec+2+free play when res+0x95 (TJ reached); LSW2's % does not score TJ on 0x40 levels. */
    if (lvl < LSW1_FIRST_LEVEL && GAMEF1_results[0x95]) r[2 + (GAMEF1_results[0x94] ? 1 : 0)] = 1;
    if (lsw1_bonus_level >= 0 && all_tj()) {                 /* LSW1 0x2628c8: SAVE+0x1b0 (bonus rec+0) = 1 */
        u8 *b = lsw1_level_rec(lsw1_bonus_level);
        if (b) b[0] = 1;
    }
    if (res_story_was || !r[1]) return;
    /* newly completed story */
    nrow = row_of(row->next_level);
    if (nrow && !nrow->is_ending && nrow->level >= LSW1_FIRST_LEVEL) { u8 *n = lsw1_level_rec(nrow->level); if (n) n[0] = 1; }
    if (lvl == lsw1_first_story_level)                           /* LSW1 0x2625b0: Ep I ch1 opens Ep II/III ch1 */
        for (i = 0; lsw1_first_story_unlocks[i] >= 0; i++) { u8 *n = lsw1_level_rec(lsw1_first_story_unlocks[i]); if (n) n[0] = 1; }
    for (i = 0; i < lsw1_unlocks_count; i++) {
        if (lsw1_unlocks[i].level == lvl && lsw1_unlocks[i].names) {
            const char *const *nm;
            for (nm = lsw1_unlocks[i].names; *nm; nm++) lsw1_chars_story_unlock_name(*nm);
        }
    }
}
/* F1: the post-results work above, then one recompute so SAVE+0x3d0 = LSW2 + LSW1 points (lsw1_pct.c hook 0x110684).
 * Only for the runs handled here (LSW1 levels, natives from the Diner); LSW2 levels keep the stock increments. */
void lsw1_results_post(u32 *regs)
{
    int handled = res_level >= 0, lvl = res_level;
    lsw1_results_post_body(regs);
    if (handled) { lsw1_pct_refresh(); lsw1_pages_post(lvl); lsw1_superkit_after(); lsw1_sm_results(lvl); }
}


/* ---------------------------------------------------------------- E2: single-scene arena for LSW1 levels
 * review_D2 #1 (memory headroom). The boot arena split 0xf4778..0xf4830 gives each of the two area structs
 * 0x369b10 (A) and 0x36b5c8 (B = A+0x1ab8) half of the scene heap: A [+0x100 base, +0x104 cur, +0x108 end),
 * B the same at A+0x1bb8.. (stored as A+0x1bb8/+0x1bbc/+0x1bc0). Areas alternate between A and B (0xf3cb4) so
 * the next area can be streamed in while the current one plays (0x128d2c). LSW2's own level type bit 0x08
 * (level record +0x2e) switches that off for big single scenes (vanilla: hub 28, bonus 27, vehicle bonuses
 * 8/17/26, SpeederChase 20; ours already: e3_01 0x39, e3_03 0x18): at a level change 0x1279c0 (called from
 * 0xf6054 / 0x12e8b8) merges the arenas (A+0x108 = heap end, B's end = the old midpoint, gp-0x63c4/-0x63c8 = A),
 * 0xf3cf8 loads every area of the level into A, 0x128d84 skips the neighbour streaming, 0xf70bc skips B's unload;
 * leaving to a level without the bit splits the heap again (same code). These five sites are the bit's only
 * readers. 0x128154 unloads A's old area and resets its arena before each load, so play-area -> play-area
 * transitions work in one struct like vanilla's area -> Status ones.
 * Effect: every LSW1 area gets the whole scene heap (about 2 x 5.2 MB) instead of half of it, which also absorbs
 * this build's module growth (~146 KB less per half than vanilla); cost: no background streaming of the next
 * area (door transitions load in the fade, as in vanilla's flag-0x08 levels). Natives 29-31 and LSW2 levels
 * keep their own types. Set once at boot (lsw1_sd_init_pre, savedata init in the boot function) on the moved
 * level table, so the type byte in the generated table stays the manifest's (verify_tables.py).
 * LSW1_SINGLE_ARENA=0 turns it off. */
#ifndef LSW1_SINGLE_ARENA
#define LSW1_SINGLE_ARENA 1
#endif
#define LEVEL_SINGLE_SCENE 0x08
void lsw1_levels_boot(void)
{
#if LSW1_SINGLE_ARENA
    int l;
    for (l = LSW1_FIRST_LEVEL; l < LSW1_LEVEL_TOTAL; l++)
        *(volatile u8 *)(LSW1_LEVEL_REC(l) + 0x2e) |= LEVEL_SINGLE_SCENE;
#endif
}

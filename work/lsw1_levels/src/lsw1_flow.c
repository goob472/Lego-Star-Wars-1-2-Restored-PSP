/* lsw1_flow.c - workstream A2: LSW1 level flow around Dexter's Diner (area 59), notes/A2.md.
 *
 *  F1 commit hook 0xf6b1c (the level loop's single "next area becomes current" point, analysis/save_flow.md 3.3):
 *     - an LSW1 level (>= 32) going to the Cantina (0xb0, every exit path:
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
 *     LSW1 levels, then the combined % is rebuilt (F1, lsw1_pct.c); free-play completion
 *     recorded (F1, notes/F1.md); newly completed story -> next level, Ep II/III ch1 (after Ep I ch1 only), story characters (C's
 *     lsw1_chars_story_unlock_name). The Ep IV bonus opens after True Jedi in all 17 chapters (level_unlocked).
 * Everything runs at a transition (door, area load, results); nothing per frame. */
#include "bh.h"
#include "bh_abi.h"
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
#define LEVEL_HUB    28   /* the Cantina's level: the engine's hub test is area +0x120 == 28 */
#define AREA_CANTINA 0xb0
#define AREA_TITLES  194  /* the title screen (#138) */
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
 * also the Maul / Dooku / Vader rule: open when ch5 / ch4 / ch5 of their episode is done); Ep II/III ch1 after the story of Ep I ch1 (0x2625b0..0x2625ec: level index 0 only);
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
static s32 from_diner = -1;       /* level entered from the Diner                                        */
int lsw1_flow_is_lsw1(int lvl) { return lvl >= LSW1_FIRST_LEVEL || (lvl >= 0 && lvl == from_diner); }   /* for lsw1_extras.c */
static s32 door_pending = -1;     /* level whose door menu was opened in the Diner                      */
static s32 ret_level = -1;        /* level we return from: spawn at its door                            */
static s32 pend_valid, pend_freeplay, pend_mode_b, pend_fp_mode;
static s32 last_c1 = -1, last_c2 = -1;  /* characters of the last LSW1 play area left (Diner return party)  */
static s32 ret_party;                   /* 1 = the Diner load after an LSW1 exit sets up last_c1/c2 (issue #34) */

/* lsw1_statusmenu.c */
void lsw1_sm_results(int level);
void lsw1_sm_labels(int on);
void lsw1_grid_area(void);                     /* lsw1_grid2.c */
void lsw1_moves_side(int lsw1);                 /* lsw1_moves.c: LSW1's or LSW2's movement values */
void lsw1_sfxset_area(int lsw1);                /* lsw1_sfxset.c: LSW1's or LSW2's sound settings (#121) */
void lsw1_mc_side(int lsw1);                    /* lsw1_memcard.c: LSW1's or LSW2's autosave icon (#88) */
void lsw1_fx_start(void); void lsw1_fx_frame(void);                /* lsw1_fx.c: effects only LSW1's code plays */
void lsw1_obsfx_start(u8 *area); void lsw1_obsfx_frame(void); void lsw1_vent_frame(void); void lsw1_kaadu_frame(void);   /* lsw1_obsfx.c, lsw1_steps.c: sounds of doors and lifts, vent, Kaadu */
void lsw1_entry_cut_frame(void);   /* lsw1_setpiece.c: area-entry cuts (#153) */
int  lsw1_flow_ctx(void) { return ctx_level; }
/* "Continue Story" on the status screen goes straight to the next chapter: a chapter reached that way is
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
extern volatile s32 GAME_party_new;   /* 0x0025dedc gp-0x498c: the area load sets up the party (0x127ae8) */
extern s16 GAME_status_party[2]; /* 0x00253b1c: the pair a status screen arrived with (0x1475cc) */
extern s32 GAME_hub_chars[2];   /* 0x0024a4b0: the player's own hub pair (kept in the save); the engine builds the Cantina party from it (0x10006c) */

static int diner_now(u8 *area)
{
    return area && *(volatile s32 *)(area + 0x11c) == AREA_DINER && fr_on() && !bh_on();
}
/* #121: LSW1's sound settings while an LSW1 area or the Diner is on (lsw1_sfxset.c) */
static int sfx_lsw1(u8 *area) { return area && (*(volatile s32 *)(area + 0x11c) >= 197 || ctx_level >= 0 || diner_now(area)); }

/* ---------------------------------------------------------------- F1 commit */
/* hook 0x000f6b1c, displaced `lw a0,-0x644c(gp) ; lw a1,-0x6448(gp)` (cur, next; both re-read after us) */
void lsw1_credits_commit(int next, int lsw1);
void lsw1_areaid_next(void);                    /* lsw1_areaid.c */
void lsw1_gs_leave(void);                       /* lsw1_gamesel.c (#138): free the title's game-select logos */
void lsw1_gs_boot(void);
static void last_game(void)
{   /* #138: the hub the player goes into is the game they are in: the title's game select highlights it after Load */
    if (GAME_next_level == AREA_DINER && fr_on()) lsw1_save_shop[1] &= ~LSW1_LAST_GAME_LSW2;
    else if (GAME_next_level == AREA_CANTINA) lsw1_save_shop[1] |= LSW1_LAST_GAME_LSW2;
}
void lsw1_commit_hook(u32 *regs)
{
    s32 next, cur = GAMEA2_cur_area_id;
    (void)regs;
    if (cur == AREA_TITLES) lsw1_gs_leave();    /* the title is left: its area (and the pool the logos are in) ends */
    lsw1_areaid_next();
    next = GAME_next_level;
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
            ret_party = 1;
        }
    } else if (next != AREA_DINER) ret_party = 0;
    last_game();
}

/* Issue #34: the party the player comes back to the Diner with. After the commit above, the same frame's level change
 * (0xf6dd8..0xf6e40: new level != old, free play on (gp-0x6534, set by FR)) raises the "set up the new level's party"
 * flag (gp-0x498c), so the Diner's area load 0x127ae8 calls the party set-up 0x117b20 again with the pair the area
 * file lists as players (0x19d1f8: "characters_start" ... ",player" -> 0x388128) or the hub's default 0x12/0xca,
 * and the chapter's characters were replaced (Invasion of Naboo: Qui-Gon/Obi-Wan -> 23/51). From the Cantina the old
 * level is the hub, the flag stays down and the load keeps the free-play list, which is why that entry was right.
 * LSW1 returns to the Diner with the characters played, so for this one load the engine's own call gets that pair:
 * wrap of its three `jal 0x117b20(c1, c2, level, area, 0)` (0x127c18 / 0x127c5c / 0x127c7c), a3 = the area loading. */
void lsw1_ret_party_pre(u32 *regs)
{
    if (!ret_party || (s32)regs[W_A3] != AREA_DINER || !fr_on() || bh_on()) return;
    regs[W_A0] = (u32)last_c1; regs[W_A1] = (u32)last_c2;
    ret_party = 0;
}

/* #177 The hub's icon fly-in. Right after the area load (jal 0x127ae8 at 0x12e5f4) the level start runs a block for the
 * Cantina only (0x12e5fc: current area == 0xb0, else on to 0x12edb0): the portraits of the hub pair are loaded (0xf71e0
 * with {GAME_hub_chars[0], 1, [1], 1, -1}), and when the area left was the title (0xc2), the credits (0xc3) or a
 * status area (area record +4 & 0x40), or gp-0x660c / gp-0x5fc4 is set, the fly-in starts: the matrix 0x23b3e0 is
 * copied to *gp-0x49fc and given to 0x214f0, then 0x1e6f5c("icons", 0; 0.3) brings the two portraits together large in
 * the middle, and gp-0x58a4 = 1; later in the level start 0x1e6f5c("icons", 1) flies them to the HUD (0x12f180, when
 * gp-0x58a4 is set; any level). The drawer takes the pair from GAME_hub_chars itself every frame (0x1e70e8 / 0x1e7144 ->
 * 0x13eb5c at 0x1e712c / 0x1e7160), the saved LSW2 hub pair. Since #155 the Diner (area 59) is the first area loaded
 * from the title and never had it. Here the Diner under FR runs the same block, with the players' pair (GAME_slot_char,
 * which the Diner's load has just set up), and the drawer's two portrait calls draw that pair while the Diner is the
 * area (lsw1_diner_icon1_pre / 2_pre); GAME_hub_chars, save data the Cantina's party is built from, is left alone.
 * The pause menu's "Dexter's Diner" entry (lsw1_pausediner.c, from the Cantina or free-roam Mos Eisley) also shows it:
 * its counterpart, the Diner's "Mos Eisley Cantina" entry, leaves through exit_to 0x10ac90, which sets gp-0x660c, so
 * the Cantina shows it on that trip. That entry raises lsw1_diner_icons_req instead of gp-0x660c, which at the level
 * change would also make the engine set the party up again (0xf6d94..0xf6e40). */
extern unsigned char lsw1_area_table[];                 /* the area table (0x80 per record; +4 flags) */
extern void GAMEHI_icons_load(s16 *list, int b);
extern float GAMEHI_intro_mtx[16];
extern float *volatile GAMEHI_intro_buf;
extern char GAMEHI_intro_set[], GAMEHI_anim_start[], GAMEHI_icons_name[];
extern volatile s32 GAMEHI_intro_on, GAMEHI_intro_c8a4, GAMEHI_from_game;
extern volatile s32 GAMEA2_prev_area_id;                /* 0x0025c424 gp-0x6444 area left at the last commit */
volatile s32 lsw1_diner_icons = 1;                      /* 0 turns #177 off (A/B) */
volatile s32 lsw1_diner_icons_req;                      /* set by the pause menu's Diner entry, used by the next load */
void lsw1_diner_icons_post(u32 *regs)                   /* wrap 0x0012e5f4 lsw1_end_load_pre,lsw1_diner_icons_post */
{
    s16 list[5];
    s32 prev = GAMEA2_prev_area_id, req = lsw1_diner_icons_req;
    int k;
    (void)regs;
    lsw1_diner_icons_req = 0;                           /* one load only, whatever it loads */
    if (!lsw1_diner_icons || bh_on() || !fr_on() || GAMEA2_cur_area_id != AREA_DINER) return;
    list[0] = GAME_slot_char[0]; list[1] = 1; list[2] = GAME_slot_char[1]; list[3] = 1; list[4] = -1;
    if (list[0] < 0) return;
    GAMEHI_icons_load(list, 0);
    if (!((prev >= 0 && prev < LSW1_AREA_TOTAL && (*(volatile u32 *)(lsw1_area_table + prev * 0x80 + 4) & AREA_FL_STATUS)) || prev == 0xc3 ||
          prev == AREA_TITLES || GAMEHI_from_game || GAMEHI_intro_c8a4 || req)) return;
    {
        float *m = GAMEHI_intro_buf;
        bh_args a = BH_ARGS0, b = BH_ARGS0; bh_ret r;
        if (!m) return;
        for (k = 0; k < 16; k++) m[k] = GAMEHI_intro_mtx[k];
        a.i[0] = (u32)m; bh_call((void *)GAMEHI_intro_set, &a, &r);
        b.i[0] = (u32)GAMEHI_icons_name; b.i[1] = 0; b.f[0] = 0.3f;
        bh_call((void *)GAMEHI_anim_start, &b, &r);
        GAMEHI_intro_on = 1;
    }
}

static int diner_icons_now(void)
{
    return lsw1_diner_icons && !bh_on() && fr_on() && GAMEA2_cur_area_id == AREA_DINER;
}
void lsw1_diner_icon1_pre(u32 *regs)                    /* wrap 0x001e712c: jal 0x13eb5c(hub_chars[0], 0x1c7, 1) */
{
    if (diner_icons_now() && GAME_slot_char[0] >= 0) regs[W_A0] = (u32)(s32)GAME_slot_char[0];
}
void lsw1_diner_icon2_pre(u32 *regs)                    /* wrap 0x001e7160: jal 0x13eb5c(hub_chars[1], 0x1c5, 1) */
{
    if (diner_icons_now() && GAME_slot_char[1] >= 0) regs[W_A0] = (u32)(s32)GAME_slot_char[1];
}

/* #138 / #155: the title's game select picked LSW1 (lsw1_gamesel.c): straight into Dexter's Diner, the first area loaded.
 * #138 went by way of the Cantina (its picture, music and LSW2 party icons showed first, #155), because a load from the
 * title brought up area 59 without its players: the level change (0xf6d94..0xf6e40) raises the "set up the new level's
 * party" flag (gp-0x498c) only in free play (gp-0x6534) and only after a game area (gp-0x660c, still 0 on the title), so
 * the Diner's load 0x127ae8 never called the party set-up. Here fr_diner_enter() turns FR's free play on (as the Cantina's
 * pause entry does) and the flag is raised as that code would, so the load sets the party up itself, and with LSW1's own
 * new-game pair through the ret_party wrap (#34): LSW1 starts every game with character types 3 and 4 as its hub pair (new game 0x23a298:
 * 0x35f910 = 3, 0x35f914 = 4), Qui-Gon Jinn and Obi-Wan Kenobi, by the names LSW1's level files use (lsw1_char_id
 * resolves them as the levels do). The slots get the pair too before the HUD first draws. */
void lsw1_flow_start_diner(void)
{
    s32 c1 = lsw1_char_id("quigonjinn"), c2 = lsw1_char_id("obiwankenobi");
    if (bh_on()) { GAME_next_level = AREA_CANTINA; return; }   /* not the LSW1 port's flow: the stock hub, as before #155 */
    if (c1 < 0 || c2 < 0) { c1 = GAME_hub_chars[0]; c2 = GAME_hub_chars[1]; }
    last_c1 = c1; last_c2 = c2; ret_level = -1;
    fr_diner_enter();                                   /* FR on, GAME_next_level = the Diner */
    GAME_slot_char[0] = (s16)c1; GAME_slot_char[1] = (s16)c2;
    GAME_party_setup(c1, c2, LVL_MOSEISLEY, -1, 1);
    GAME_status_party[0] = (s16)c1; GAME_status_party[1] = (s16)c2;
    GAME_party_new = 1;      /* the Diner's load sets up the party (0x127ae8). Also after a game: the quit to the title sets
                              * gp-0x660c, but the title's own load clears it (0xf60ec), so title -> Diner always comes here */
    ret_party = 1;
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
/* The Diner is the hub. The engine's hub test is the area's level number (area +0x120 == 28, the Cantina's level; read
 * by 53 functions): area 59 is loaded under the last level played, so the Diner ran as that level (True Jedi meter,
 * studs counted for the level instead of going to the saved total SAVE +0x3cc). Reporting 28 only around the stud and
 * HUD calls was not enough (the owner still saw the meter), reporting it everywhere was (owner-tested: hub HUD, studs
 * 0 -> 140 to the total), except that no chapter door was entered: door detection reads the number before the door
 * handler runs. So once the Diner is loaded (no area change pending) it reports the hub's number every frame
 * (lsw1_hubnum_frame), and the two calls that detect and run doors see its own number again: 0xf53d8 (0x1a0860 ->
 * door handler 0x125d3c) and 0x13b648 (door triggers 0x12debc, called by the character update 0x13a5c4; wrapping the
 * whole character update kept stud pickups - which it also runs - on the level's number: the meter came back).
 * lsw1_diner_hub = 0 turns it off (A/B). */
volatile s32 lsw1_diner_hub = 1;
/* The free-roam spaceport (Mos Eisley A-E while FR is on) too (2026-12-15): no True Jedi meter, studs
 * to the saved total as in the Cantina and the Diner. fr_mode.c's carry / bank of the level counter then has nothing
 * to add for these areas (the counter no longer moves there), so no stud is counted twice. */
static int fr_spaceport_now(u8 *area)
{
    s32 id = area ? *(volatile s32 *)(area + 0x11c) : -1;
    return id >= 20 && id <= 24 && fr_on() && !bh_on();
}
static u8 *hub_area; static s32 hub_real = -1;
static u8 *realnum_area; static s32 realnum_depth;
void lsw1_fr_crowd_frame(u8 *area);   /* lsw1_crowd.c: the player's unlocked characters in the spaceport crowd */
void lsw1_hub_speeder_frame(u8 *area, int quiet);   /* lsw1_crowd.c: the landspeeder beside the bridge */
static void lsw1_hubnum_frame(u8 *area)
{
    lsw1_fr_crowd_frame(area && fr_spaceport_now(area) && GAME_next_level == -1 ? area : 0);
    lsw1_hub_speeder_frame(area, GAME_next_level == -1);
    if (!lsw1_diner_hub || !area || !(diner_now(area) || fr_spaceport_now(area)) || GAME_next_level != -1) return;
    if (*(volatile s32 *)(area + 0x120) != LEVEL_HUB) {
        hub_real = *(volatile s32 *)(area + 0x120); hub_area = area;
        *(volatile s32 *)(area + 0x120) = LEVEL_HUB;
    }
}
void lsw1_realnum_pre(u32 *regs)
{
    u8 *area = GAME_cur_area;
    (void)regs;
    if (realnum_depth++ || !area || area != hub_area || hub_real < 0 || *(volatile s32 *)(area + 0x120) != LEVEL_HUB) return;
    *(volatile s32 *)(area + 0x120) = hub_real; realnum_area = area;
}
void lsw1_realnum_post(u32 *regs)
{
    (void)regs;
    if (--realnum_depth > 0) return;
    realnum_depth = 0;
    /* back to the hub's number unless the call started an area change (then the next area sets its own) */
    if (realnum_area && realnum_area == GAME_cur_area && GAME_next_level == -1) *(volatile s32 *)(realnum_area + 0x120) = LEVEL_HUB;
    realnum_area = 0;
}
int lsw1_obsfx_area(u8 *area) { return ctx_level >= 0 || diner_now(area); }
/* #21 The chapter crawl. LSW2's level start 0x12e338 plays the opening crawl (0x12e798: the loader 0x127ae8 runs in a
 * thread while the crawl is drawn) when, among its other tests, the previous level 0x25debc is 28, the Cantina hub
 * (read at 0x12e4c8). Leaving the Diner it holds the Diner area's own level number (6, area table +0x30; the commit
 * 0xf6b44/0xf6b58 copies the current level), so a chapter entered from a Diner door went straight in. When the area
 * left is the Diner and the level started is an LSW1 chapter, that one read sees 28; the real number is back before
 * the crawl path's first call (0x12e860), as the loader reads 0x25debc itself (same level = data kept). The engine's
 * own tests before it (level record +0x2e & 2: no crawl; endings) still decide. No fr_on() test: FR (the pause menu's
 * Diner entry) is still on here, as its end (fr_exit, area start 0x12d9c0) comes after the level start, but the crawl
 * is FR's to cut only for its own level (fr_crawl_hook, #58). lsw1_crawl_hub = 0 turns it off (A/B). */
extern volatile s32 GAMEP_prev_level;          /* 0x0025debc gp-0x49ac previous level (game_syms_pod.txt)       */
extern volatile s32 GAMEA2_prev_area_id;       /* 0x0025c424 gp-0x6444 area left at the last commit (0xf6b24)   */
volatile s32 lsw1_crawl_hub = 1;
/* #42 The hub -> Diner load (the Diner pause entry, lsw1_pausediner.c). The same test shows LSW2's loading screen, with
 * the title theme (the jal at 0x12e8f8 when nothing streams), on every load that leaves the hub level 28; LSW1's loop
 * (0x251668) never shows it on the way into its hub, the Diner. For a load into the Diner from the hub this read sees
 * -2 ("not the hub"): the test falls through to 0x12e4d8 and on to 0x12e508, where the tests join, and the value is put
 * back there (hook 0x12e508; the next read of 0x25debc is at 0x12e55c). The one way from 0x12e4d8 that skips 0x12e508
 * (0x25c060 set and the area left 0xc2 / 0xc4: to the crawl path) is left alone. #21 needs a previous level other
 * than 28 and #42 needs 28, so one load is never both; either value is put back at whichever of 0x12e508 / 0x12e860
 * comes first, and a value left over from a pass that reached neither is put back at the next test. The hub bridge
 * into free-roam Mos Eisley A (fr_mode.c's door_bridge: FR on, next area 20) takes the same plain load (2026-12-16:
 * it showed the loading screen, a yellow-washed starfield, with the title theme). */
extern volatile s32 GAME_hub_busy_a;           /* 0x0025c060 gp-0x6808, tested at 0x12e4d8 (game_syms_all.txt)  */
static s32 crawl_prev = -2;                    /* the real previous level while the test reads 28 / -2; -2 = none */
static void crawl_restore(void) { if (crawl_prev != -2) { GAMEP_prev_level = crawl_prev; crawl_prev = -2; } }
void lsw1_crawl_test_hook(u32 *regs)           /* hook 0x0012e4c8, displaced `lw a0,-0x49ac(gp) ; ori a1,zero,0x1c` */
{
    const lsw1_level_info *row = row_of(GAMEA2_cur_level);
    (void)regs;
    crawl_restore();
    if (bh_on()) return;
    if (lsw1_crawl_hub && GAMEA2_prev_area_id == AREA_DINER && row && !row->is_ending &&   /* no fr_on() test (see above) */
        GAMEA2_cur_level != LEVEL_HUB && GAMEP_prev_level != LEVEL_HUB) {
        crawl_prev = GAMEP_prev_level; GAMEP_prev_level = LEVEL_HUB;     /* #21 -> beql to the crawl path 0x12e798 */
        return;
    }
    if ((GAME_next_level == AREA_DINER || (GAME_next_level == 20 && fr_on())) && GAMEP_prev_level == LEVEL_HUB &&
        !(GAME_hub_busy_a && (GAMEA2_prev_area_id == 0xc2 || GAMEA2_prev_area_id == 0xc4))) {
        crawl_prev = GAMEP_prev_level; GAMEP_prev_level = -2;            /* #42 -> on to 0x12e508 */
    }
}
/* #66 The load into the Diner from an LSW1 level's end-of-level menu (its hub option, lsw1_commit_hook ->
 * fr_diner_enter()). When the area left is a status area (area record +4 & 0x40) and the level started is not the
 * hub level 28, the level start takes its loading-screen way 0x12e798 (0x12e5b4..0x12e5ec: LSW2's status screen ->
 * the next chapter, with its crawl), which starts the title theme when nothing streams (0x12e8f8). Under FR the Diner
 * is level 2 (fr_mode.c), so that test sent the Diner load there: the title theme over the black screen, then the
 * Diner's own music. LSW1 never shows it on the way into its hub: the load now takes the plain way, without the
 * loading screen, as the #42 hub -> Diner load does. For a load into the Diner that one read of the
 * current level (0x12e5e4) sees 28, so the test falls through to the plain way 0x12e5f4, and the real level is put
 * back at once there (lsw1_end_load_pre, before the loader 0x127ae8 reads it). 0x12e5e4 is reached only through
 * 0x12e5e0 (nothing branches to 0x12e5e4 / 0x12e5e8) and always goes on to 0x12e5f4. */
static s32 sd_level = -1;                      /* the real current level while the test reads 28; -1 = none */
void lsw1_status_diner_restore(void) { if (sd_level != -1) { GAMEA2_cur_level = sd_level; sd_level = -1; } }
void lsw1_status_diner_test(u32 *regs)         /* hook 0x0012e5e4, displaced `lw a0,-0x6424(gp) ; ori a1,zero,0x1c` */
{
    (void)regs;
    lsw1_status_diner_restore();
    if (bh_on() || GAME_next_level != AREA_DINER || GAMEA2_cur_level == LEVEL_HUB) return;
    sd_level = GAMEA2_cur_level; GAMEA2_cur_level = LEVEL_HUB;
}
void lsw1_crawl_path_pre(u32 *regs)            /* wrap 0x0012e860 (crawl path: jal 0x214f0) */
{
    (void)regs;
    crawl_restore();
}
/* #65 The crawl's title lines. LSW2's crawl drawer 0x158e10 (and LSW1's, 0x26c4e8) draws above the scrolling text the
 * episode's name and title ("Episode I", "THE PHANTOM MENACE": the episode record's +0 / +2 text ids), "Chapter N" (the
 * level's chapter +0x3d, 0-based) and the level's name. Both take the episode and chapter from the level record, which
 * the boot fills from the episode lists (LSW1's 0x367148, LSW2's 0x25323c). LSW1's levels are in no LSW2 episode list
 * (+0x3c / +0x3d -1: the progress code reads them too), so the drawer skipped all four lines. For an LSW1 chapter the
 * drawer alone gets LSW1's episode and chapter (lsw1_levels[]: ep 1-3, chapter 1.. = its place in LSW1's list) and a
 * record of LSW1's episode texts (500/501, 530/531, 560/561, moved to free ids by lsw1_install.py: l1_hint_text).
 * LSW1's bonus level (its level 20) draws LSW1's 571/572 ("Episode IV", "A NEW HOPE") and no chapter or name line
 * (0x26c508..0x26c530): here episode on, chapter -1, which skips those two lines (0x158fd8). */
int l1_hint_text(int lsw1_id);                  /* lsw1_hud.c */
static s16 crawl_ep[2];                         /* episode record +0 name, +2 title */
static u8 crawl_ep_on;
void lsw1_crawl_title_ep(u32 *regs)            /* hook 0x00158ee4 (drawer, after the record's reads), displaced `ori s3,zero,0 ; ori s4,zero,0`: s0 = level record, a2 = episode, a0 = chapter */
{
    u8 *r = (u8 *)regs[16]; const lsw1_level_info *row; int lv, e;
    crawl_ep_on = 0;
    if (r < lsw1_level_table || r >= lsw1_level_table + LSW1_LEVEL_TOTAL * 0x70 || (u32)(r - lsw1_level_table) % 0x70) return;
    lv = (int)(u32)(r - lsw1_level_table) / 0x70;
    if (lv < LSW1_FIRST_LEVEL || (s32)regs[6] != -1 || !(row = row_of(lv)) || row->is_ending || row->ep < 1 || row->ep > 4) return;
    e = row->ep == 4 ? 571 : 500 + 30 * (row->ep - 1);   /* LSW1 0x367148: 500/501, 530/531, 560/561; the bonus 571/572 */
    crawl_ep[0] = (s16)l1_hint_text(e); crawl_ep[1] = (s16)l1_hint_text(e + 1);
    if (crawl_ep[0] < 0 || crawl_ep[1] < 0) return;
    regs[6] = 0; regs[4] = row->ep == 4 ? (u32)-1 : (u32)(row->chapter - 1); crawl_ep_on = 1;
}
void lsw1_crawl_title_rec(u32 *regs)           /* hook 0x00158f94, displaced `addu t0,a3,t0 ; lh a3,0(t0)`: t0 = episode record */
{
    if (!crawl_ep_on) return;
    regs[7] = 0; regs[8] = (u32)crawl_ep;
}
/* #102 The crawl's episode lines after the Diner. The crawl drawer skips the episode's name and title (0x1591c4 -> 0x1592d8)
 * while gp-0x477c is set and gp-0x6808 is 0: set when a level has loaded (0x12ed88), cleared by the area start when the area
 * is the hub's (0x12fe58..0x12fe94: area +0x120 == 28), so a chapter played straight after another one shows only "Chapter N"
 * and its name. LSW1 does the same (drawer 0x26c7b8..0x26c7c8, flag 0x54a6ec) and clears it in its hub, the Diner (area
 * start 0x252ec0: level 21). The Diner is not level 28 here, so every LSW1 chapter entered from it lost its episode lines.
 * hook 0x12fe9c (where the area start's three ways join, s2 = the area): the Diner clears the flag as the hub does. */
extern volatile s32 GAME_crawl_cont;           /* 0x0025e0ec gp-0x477c (game_syms_flow.txt) */
void lsw1_crawl_cont_hook(u32 *regs)           /* hook 0x0012fe9c, displaced `sll a1,a0,0x5 ; addu a0,a0,a1` */
{
    u8 *area = (u8 *)regs[18];
    if (area && *(volatile s32 *)(area + 0x11c) == AREA_DINER) GAME_crawl_cont = 0;
}
/* #103 The area's own party. LSW1 spawns in an area only the characters its area record lists (+0x2c, 0xff end): Kamino's
 * chapter party is Obi-Wan, R4-P17 and the Jedi Starfighter (for its minikit area), but Kamino_A..F list Obi-Wan and R4-P17.
 * LSW2 spawns the level's whole "player" list in every area (0x101220: u16 list at s1, -1 end, 8 at most), so the starfighter
 * came along as a party member and floated off (air_gravity 0). lsw1_area_party_drop (gen_lsw1_tables.py) names, per area,
 * the level party members LSW1 leaves out; the loop gets a copy of its list without them. Players 1 and 2 (the first two
 * entries: the story pair, or Free Play's choice) always stay. hook 0x101214, before the loop's first read (s1 = the list). */
static s16 party_copy[9];
void lsw1_party_list_hook(u32 *regs)           /* hook 0x00101214, displaced `lui a0,0x4e6e ; ori a0,a0,0x6b28` */
{
    const s16 *t = lsw1_area_party_drop, *t2 = lsw1_area_party_add, *src = (const s16 *)regs[17];
    u8 *ar = GAME_cur_area; s32 area; int i, k, n = 0, drop;     /* the area the loop spawns into (0x1010e4: gp-0x63c8) */
    if (!src || !ar) return;
    area = *(volatile s32 *)(ar + 0x11c);
    while (*t >= 0 && *t != area) t += 2 + t[1];
    while (*t2 >= 0 && *t2 != area) t2 += 2 + t2[1];
    /* #126: LSW1 spawns the area's own party (area record +0x2c), so in story its members the level party lacks are party
     * members too: in a party slot (0x2498dc[8], +0x290), which the 1P tag (0x1871dc -> 0x17dd50 = LSW1 0x28f120) scans
     * for candidates. Jedi_B's prisoners (Padme, Anakin, Obi-Wan; lsw1_jedib.c finds them there, as LSW1 0x248974) had
     * been plain creatures, so a rescued Padme could not be tagged. Free play keeps the player's chosen party. */
    if (*t < 0 && (*t2 < 0 || GAME_freeplay)) return;
    for (i = 0; i < 8 && src[i] != -1; i++) {
        drop = 0;
        if (i >= 2 && *t >= 0) for (k = 0; k < t[1]; k++) if (src[i] == t[2 + k]) drop = 1;
        if (!drop) party_copy[n++] = src[i];
    }
    if (*t2 >= 0 && !GAME_freeplay)
        for (k = 0; k < t2[1] && n < 8; k++) {
            for (i = 0; i < n; i++) if (party_copy[i] == t2[2 + k]) break;
            if (i == n) party_copy[n++] = t2[2 + k];
        }
    party_copy[n] = -1;
    regs[17] = (u32)party_copy;
}
void lsw1_pd_load_join(u32 *regs)              /* hook 0x0012e508, displaced `sll a1,a0,0x7 ; sll a0,a0,0x4` */
{
    (void)regs;
    crawl_restore();
}
/* Tests only: a test writes a character pointer here and the next frame gives it one real hit through the engine's damage
 * call (0x137694 (0, chr, 1, 0), the call LSW1's hazards make), so an ending that needs a defeat (Vader_C's duel) is
 * reached the way a player reaches it. Zero (the default) does nothing. lsw1_test_hit_kind is the call's hit kind (0, the
 * default, lets the engine take the attacker's own; a player's sword swing is 0x4c, 0x138850), read once. */
extern s32 GAMEL1V_damage(u8 *attacker, u8 *victim, s32 amount, u32 flags);
volatile u32 lsw1_test_hit, lsw1_test_hit_by, lsw1_test_hit_kind;   /* victim, attacker (0 = a hazard), hit kind */
extern u8 *volatile GAMEL1_players[2];                  /* 0x2498dc (lsw1_area.h) */
extern u8 *volatile GAMEL1S_chars; extern volatile s32 GAMEL1S_nchars;   /* 0x25c558 / 0x25de9c (game_syms_setpiece.txt) */
/* Tests only: one collision ray per frame through the engine's ray test 0x65714 (= LSW1 0x19ce50, the one LSW1's
 * set pieces and camera use): a test writes from / ray (x, y, z each) and the radius into lsw1_test_ray, then 1 into
 * lsw1_test_ray_req; the next frame leaves the hit flag in lsw1_test_ray_req (2 = hit, 3 = clear) and the ray cut at
 * the hit in lsw1_test_ray[4..6]. Zero (the default) does nothing. */
extern char GAMEL1V_raycast_fn[];
volatile float lsw1_test_ray[8] __attribute__((aligned(16)));   /* from x y z r, ray x y z - */
volatile u32 lsw1_test_ray_req;
static float tray_o[4] __attribute__((aligned(16))), tray_v[4] __attribute__((aligned(16)));
static void test_ray(void)
{
    bh_args a = BH_ARGS0; bh_ret r; int k;
    for (k = 0; k < 3; k++) { tray_o[k] = lsw1_test_ray[k]; tray_v[k] = lsw1_test_ray[4 + k]; }
    tray_o[3] = 0.0f; tray_v[3] = 0.0f;
    a.f[0] = lsw1_test_ray[3]; a.i[0] = (u32)tray_o; a.i[1] = (u32)tray_v; a.i[2] = 0;
    bh_call((void *)GAMEL1V_raycast_fn, &a, &r);
    for (k = 0; k < 3; k++) lsw1_test_ray[4 + k] = tray_v[k];
    lsw1_test_ray_req = (r.v0 & 0xff) ? 2 : 3;
}
void lsw1_autohint_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *rec;
    (void)regs; hint_rec = 0;
    if (lsw1_test_hit) {      /* only onto a live character, from a current player or nobody: a hit left over across an
                               * area change would land on a freed character (seen: Vader_C's ending, windowed) */
        u8 *c = (u8 *)lsw1_test_hit, *by = (u8 *)lsw1_test_hit_by; lsw1_test_hit = 0;
        /* the victim: a current player, or (Kashyyyk_A's guards: a death needs a real hit, hp 0 alone is no death) any
         * entry of the live character array (gp-0x6310, count gp-0x49cc, stride 0xf68, as the engine's own loop 0x1351f8) */
        u8 *arr = GAMEL1S_chars; s32 n = GAMEL1S_nchars;
        int in_arr = arr && n > 0 && c >= arr && c < arr + n * 0xf68 && (u32)(c - arr) % 0xf68 == 0;
        /* and still in use, with its type record (+0x64, read first thing by the damage call): a guest of the Diner
         * broken by a blow is freed while a test may still aim at it (#63) */
        int known = c && (c == GAMEL1_players[0] || c == GAMEL1_players[1] || in_arr);
        int live = known && (*(volatile u32 *)(c + 0x20c) & 1) && *(volatile u32 *)(c + 0x64);
        if (area && GAME_next_level == -1 && live &&
            (!by || by == GAMEL1_players[0] || by == GAMEL1_players[1])) GAMEL1V_damage(by, c, 1, lsw1_test_hit_kind & 0xff);
    }
    if (lsw1_test_ray_req == 1 && area) test_ray();
    if (area && (ctx_level >= 0 || diner_now(area))) {
        lsw1_obsfx_frame(); lsw1_fx_frame(); lsw1_vent_frame(); lsw1_kaadu_frame(); lsw1_entry_cut_frame();
    }
    lsw1_hubnum_frame(area);
    if (area) { lsw1_sfxset_area(sfx_lsw1(area)); lsw1_mc_side(sfx_lsw1(area)); }   /* #121 sounds, #88 save icon */
    if (!lsw1_autohint_off || !area || bh_on()) return;
    if (ctx_level < 0 && !diner_now(area)) return;
    rec = *(u8 *volatile *)(area + 0x130);
    if (!rec) return;
    hint_rec = rec + 0x2e; hint_saved = *hint_rec; *hint_rec = (u8)(hint_saved | 4);
    /* the engine's no-hint path keeps a hint that is already active (only timed hints expire): drop an automated
     * one (600-611); LSW1's scripted hints (remapped ids 698, 699, 1550..) stay */
    if (GAME_hint_cur && *GAME_hint_cur >= 600 && *GAME_hint_cur <= 611) GAME_hint_cur = 0;
}
/* #84: wraps 0x001064e8 and 0x001097bc. The spline camera (an obstacle's camera_spline=, e.g. Negotiations_A's
 * tc14_trigger "tc14_look", 4 s) cancels the hint on screen when it starts (0x10640c ends with jal 0x140d20) and every
 * frame while it runs (mode 2, 0x1097bc): the cancel sets the fade-out time and the remaining cooldown (+0x10) to 0. LSW1's
 * camera never cancels a hint (its cancel 0x261fa8 is only called by the script's CancelHint and for a few hints by id):
 * on the PSP the level script showed its hint again as soon as it had faded (cooldown cleared), with a new colour each
 * time, over and over while the camera ran. In an LSW1 level and the Diner the call is skipped. */
void lsw1_camhint_pre(u32 *regs)
{
    u8 *area = GAME_cur_area;
    if (area && (ctx_level >= 0 || diner_now(area))) regs[W_SKIP] = 1;
}
void l1cmd_frame(void);                 /* lsw1_cmds.c: LSW1 door triggers + timed script commands */
void lsw1_autohint_post(u32 *regs)
{
    (void)regs;
    if (hint_rec) { *hint_rec = hint_saved; hint_rec = 0; }
    l1cmd_frame();
}

/* Issue #38: the Diner's HUD (pause screen) drew the gold brick counter over the minikit counter. The HUD draw
 * 0x142f40 shows the gold bricks when the area's level number is the hub (+0x120 == 0x1c, which the Diner reports, see
 * above) and the minikit count 0x1def28(found, .., 10) when the area's level record has minikits (rec +0x2e & 0x10),
 * both at the same place. The Diner's record is a real level's (it is loaded under one), so it got both.
 * Issue #137: the Diner's pause matches LSW1's Diner instead of the Cantina. LSW1 has no gold bricks, and its Diner shows
 * the stud total alone (0x2602f0 -> 0x25f0d0 for level 21: the count and a spinning stud either side, no meter); it has
 * no completion figure of its own (notes/F1.md). Two more of 0x142f40's counters come off in the Diner:
 *  - the True Jedi bar 0x13f444 behind the total (0x14386c), drawn when the record lacks +0x2e & 0x40 and has a stud
 *    target: the Diner's level record has one, the Cantina's has none. The record's 0x40 bit is set for the call;
 *  - the gold brick counter 0x14ee14 (0x143bac), drawn in the hub while its slide-in GAME_gold_fade (0x25e148) is over 0:
 *    held at 0 for the call and put back after it, so the Cantina's slide-in is untouched.
 * All for the HUD call only (its only caller, 0x144000), put back right after, the same way as the hints above. */
static volatile u8 *hud_rec;
static u8 hud_saved;
static float hud_gold;
static int hud_gold_on;
volatile int lsw1_dinerpause_on = 1;          /* #137 part on (tests write 0: the #38 state) */
extern volatile float GAME_gold_fade;          /* 0x0025e148 (game_syms_flow.txt) */
void lsw1_hudhub_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *rec;
    (void)regs; hud_rec = 0; hud_gold_on = 0;
    if (!area || bh_on() || !diner_now(area)) return;
    if (lsw1_dinerpause_on) { hud_gold = GAME_gold_fade; GAME_gold_fade = 0.0f; hud_gold_on = 1; }
    rec = *(u8 *volatile *)(area + 0x130);
    if (!rec) return;
    hud_rec = rec + 0x2e; hud_saved = *hud_rec; *hud_rec = (u8)((hud_saved & ~0x10) | (lsw1_dinerpause_on ? 0x40 : 0));
}
void lsw1_hudhub_post(u32 *regs)
{
    (void)regs;
    if (hud_rec) { *hud_rec = hud_saved; hud_rec = 0; }
    if (hud_gold_on) { GAME_gold_fade = hud_gold; hud_gold_on = 0; }
}

/* ---------------------------------------------------------------- F2 area start */
/* What the kinds of ground do: LSW1's table (0x3671d0) in its levels and the Diner, LSW2's everywhere else. Same numbers, other meanings:
 * 16 is ground with little grip in LSW1 (Kashyyyk_A, Rescue_C) and ice one slips on in LSW2; 9, 25 and 27 mirror the characters.
 * LSW2's bits: 1 deadly, 2 mirrors, 8 lean with the slope, 0x10 = LSW1 0x20, 0x40 no place to come back to (1, 0x80),
 * 0x80 costs a hit (0x100), 0x100 conveyor (0x200). LSW1's 0x10 is set but never used. Grip 1.0 unless listed. */
static void surfaces(int lsw1)
{
    static const u16 flags[32] = { 0, 0x41, 2, 8, 0, 0, 0, 0, 0, 2, 0xa, 0x43, 0x10, 0x10, 0, 8, 0, 0, 0x51, 0, 0, 0, 0x40, 0x80, 0x10, 0x12, 0, 2, 0x100, 0x140, 0, 0 };
    static u16 own_flags[32]; static float own_grip[32]; static u8 kept;
    volatile float *grip = (volatile float *)GAME_surface_tab; int i;
    if (!kept) { for (i = 0; i < 32; i++) { own_flags[i] = GAME_surface_tab[i * 4 + 3]; own_grip[i] = grip[i * 2]; } kept = 1; }
    for (i = 0; i < 32; i++) {
        if (!lsw1 && (i == 9 || i == 14 || i == 15 || i == 20 || i == 24)) continue;     /* the engine's own, set per area */
        GAME_surface_tab[i * 4 + 3] = lsw1 ? flags[i] : own_flags[i];
        grip[i * 2] = !lsw1 ? own_grip[i] : i == 16 ? 0.2f : i == 17 ? 0.0f : 1.0f;
    }
}
/* pre of jal 0x1d0e9c(area, 1) at the end of the area start 0x12f958, which has just set entries 9, 14, 15, 20 and 24 for LSW2 */
void lsw1_surfaces_area(u32 *regs)
{
    u8 *area = (u8 *)regs[W_A0];
    if (area) surfaces(*(volatile s32 *)(area + 0x11c) >= LSW1_FIRST_AREA || diner_now(area));
}

/* ---------------------------------------------------------------- LSW1 scene lights
 * LSW2's PSP engine lights every engine-lit static mesh with ONE light set a frame, looked up at the player (0x1d47a8:
 * 0xaa178 -> 0xa9368 with t0 = 0x10, i.e. only lights flagged for the scene, +0x5e, whose range reaches the player;
 * set: light colours +0x78/+0x84/+0x90, directions +0x9c/+0xa8/+0xb4, ambient +0xc0), made current by 0x1d4670.
 * The lookup doubles light colours (the Diner's sun 0.868 -> 1.736); 0x35748 halves the ambient, 0x357cc takes the
 * lights as they are and the GE clamps them at 1.0.
 * LSW1 (PS2, GS dump of the Diner's main room from two player positions 9.5 apart: every scenery vertex colour
 * identical) lights these materials (FUN_0011cd30's set +0x10) with the area's flagged lights wherever they are,
 * ranges ignored: vertex = material x 128 x (flagged ambient + 2 x flagged directional x max(0, N.d)) - the floor of
 * every sign cap / face is exactly material x ambient rec 0, the lit levels fit 2 x sun (residual 0.014).
 * So for LSW1's areas (pre of jal 0x1d4670 at 0x1d4838, a0 = the set): the ambient is the flagged ambient, the
 * flagged directionals the range left out are added, and every light is halved (GE light = half of LSW1's, as the
 * halved ambient already is; ms00 / gen_disp LIT2X double textured materials back). Characters keep their own
 * lookup (t0 = -1, 0x139bf0), untouched. Measured: sign caps 177 / 158 / 169 (lights clamped) -> 161 / 147 / 153,
 * PS2 159 / 141 / 150. lsw1_scene_lit = 0 turns it off (A/B). */
volatile s32 lsw1_scene_lit = 1;
/* The engine-lit STATIC lists (0x14b58, its jal 0x367d4 at 0x15078) are lit with whatever the live global light set
 * (0x81598) holds when they are built: in the Diner the last set made current - characters', then the HUD icons'
 * default (ambient 0.5, three axis lights tinted red / green / blue). PPSSPP GE frame dump of the episode hall: draws
 * 2264-6897 (every static lit mesh, the hall's sign caps among them) ran with that RGB set - lilac, changing with the
 * camera - while only the specials (0x13124) got the scene set, from the snapshot the scene draw takes of the global
 * (0x140c0: jal 0x36224 at 0x14228 copies it into *(DISP + 0x80)). So in LSW1's areas the static lists take a copy of
 * that snapshot (the same lights the specials and LSW1 use). Its cached GE light list (+0x34, built in the frame's
 * display-list memory by 0x36380) is cleared on every use, so it can never point into an older frame.
 * The primitive begin 0x40828 (its two jal 0x367d4 at 0x4092c / 0x40964 pass the live global set, s2 = 0x81598) is
 * the same case (#20 / #29): its caller 0x26cc0 draws the Diner doors' engine-lit sign faces (material 0.655 / 0.655
 * / 0.627, layered 16 depth steps over the prelit plates), and a GE frame dump from the booth showed every one of its
 * calls with the RGB default - lavender, pink or green as the camera turned, the plates and arch bands hidden under
 * them. lsw1_object_lights_pre (below) applies this pre there. */
static u8 scene_state[0x1a0] __attribute__((aligned(16)));
/* Only the LIGHTS come from the snapshot (ambient +0x38, directions +0x44 / +0x50 / +0x5c, colours +0x68 / +0x74 / +0x80,
 * +0x8c): the rest of the state (fade alpha +0xec / id +0x1e set by 0x15f40 for 0x2f824's faded draws, fog +0x2c / +0x2e
 * and its values) stays the live global's, so a faded object still fades and the fog is the one the static pass had. */
#define SL_LO 0x38
#define SL_HI 0x90
static u8 scene_lights[SL_HI - SL_LO] __attribute__((aligned(4)));
static s16 scene_light_id;
static u8 *scene_state_area; static u8 *scene_snap_src; static u32 snap_serial;
static s32 char_drawing;                        /* #164: inside a character's model draws (below) */
static u8 *char_gl;                             /* the global light set, as the static lists see it */
static u32 char_left[(SL_HI - SL_LO) / 4];      /* the lights the last character's draw left in it */
static s32 char_left_ok;
enum { CHAR_CTX = 16 };
static u8 *char_ctx[CHAR_CTX];                  /* the material queues its own set was sent into (0x367d4's a0) */
static s32 char_nctx;
extern char GAMEF_set_lights[];                 /* 0x000367d4(ctx, set): sends the set's changed parts (game_syms_flow.txt); through
                                                 * bh_call: its 0x36380 keeps a quad on the stack (sv.q), sp must be 16-aligned */
void lsw1_scenesnap_pre(u32 *regs) { scene_snap_src = (u8 *)regs[W_A0]; }
void lsw1_scenesnap_post(u32 *regs)
{
    u8 *area = GAME_cur_area;
    int k;
    (void)regs;
    if (!scene_snap_src || !area) return;
    if (!lsw1_scene_lit || !(*(volatile s32 *)(area + 0x11c) >= LSW1_FIRST_AREA || diner_now(area))) { scene_state_area = 0; return; }
    /* 0x367d4 skips an object whose recorded change count (+0x20) equals the state's: the snapshot copies the global's
     * count, so an object last set from the global (0x3e60c: the HUD's default RGB set) kept that light list when the
     * specials (0x13124) asked for the snapshot - the hall's sign caps drew lilac. Fresh ids each frame make every
     * object take the scene set on its first use. */
    if (area != scene_state_area) char_left_ok = 0;                  /* #164: another area's character set */
    char_drawing = 0;                               /* never inside a character draw: a lost count cannot stay */
    char_nctx = 0;
    snap_serial++;
    *(volatile u32 *)(scene_snap_src + 0x20) = 0x7e000000u | (snap_serial & 0xffff);
    *(volatile s16 *)(scene_snap_src + 0x24) = (s16)(0x7000 | (snap_serial & 0x7ff));
    for (k = 0; k < SL_HI - SL_LO; k += 4) *(u32 *)(scene_lights + k) = *(volatile u32 *)(scene_snap_src + SL_LO + k);
    scene_light_id = (s16)(0x7800 | (snap_serial & 0x7ff));     /* our light list: an id of its own */
    scene_state_area = area;
}
/* #164: a character's draw (0xe6580: its light callback through gp-0x69a0 +0x34 at 0xe708c, then its model through
 * 0xe2a10 / 0x2e92c at 0xe70d0 / 0xe70f0, and its mirror image through 0x2e92c at 0xe72a0) makes the character's own
 * light set current in the global and leaves it there. Engine-lit level objects drawn after it (static lists, 0x15078)
 * were lit with that LEFTOVER set: in Kashyyyk_A, Yoda's set with his sabre's green point light (the dynamic light's
 * colour 0.12 / 0.75 / 0.06, taken into his set as a directional light) - the rope bridges' decks drawn bright green,
 * uniformly, whatever their distance from the sabre (GE frame dump: 1392 of one frame's static-list draws with the
 * global at Yoda's set). LSW1 lights these objects with the area's flagged lights only. So the three model draws'
 * wraps count the character draw: inside it a static list keeps the character's set (the default set still takes the
 * scene's); when it ends, the lights it left in the global are recorded (char_left), and a static list outside it that
 * sees exactly those lights takes the scene's instead, as the default set does. That is not enough: level objects that
 * send no set of their own draw with the lights the GE last got (live GE dump, Yoda on a Kashyyyk_A bridge: 0x367d4
 * sent his set at the sabre's green, then the deck's draws followed with no light command). The draws go
 * into one queue per material (0x14b58: the material's +0x278, a chain of command blocks; the frame links the queues
 * one after another, 0x11288), and GE state carries from one queue into the next: the deck's queue ran after two of
 * Yoda's (his parts' materials) and sent no lights of its own. So when the character's draw ends, the scene's set is
 * sent again at the end of every queue the character sent its own set into (0x367d4 appends a block of light commands
 * to the queue; the queue's own record, ctx + 8, holds the character's set, so the scene's is not skipped): the queue
 * after it in the GE starts from the scene's lights. lsw1_char_lit = 0 turns only this off. */
/* the global set gl, lit by the scene's lights: into scene_state */
static void scene_set(u8 *gl)
{
    int k;
    for (k = 0; k < 0x1a0; k += 4) *(u32 *)(scene_state + k) = *(volatile u32 *)(gl + k);       /* the live state ... */
    for (k = 0; k < SL_HI - SL_LO; k += 4) *(u32 *)(scene_state + SL_LO + k) = *(u32 *)(scene_lights + k);   /* ... lit by the scene */
    /* a count of our own: follows the global's changes (fade, fog) and changes every frame (0x36270 resets the global's to -1
     * each frame: an object recorded last frame must not keep last frame's light list) */
    *(u32 *)(scene_state + 0x20) = (*(u32 *)(scene_state + 0x20) ^ 0x40000000u) + (snap_serial << 20);
    *(s16 *)(scene_state + 0x24) = scene_light_id;
    *(u32 *)(scene_state + 0x34) = 0; *(u32 *)(scene_state + 0x104) = 0;   /* cached GE lists: rebuilt in this frame's memory */
    *(u32 *)(scene_state + 0x164) = 0; *(u32 *)(scene_state + 0x17c) = 0;
}
volatile s32 lsw1_char_lit = 1;
void lsw1_chardraw_pre(u32 *regs) { (void)regs; char_drawing++; }
void lsw1_chardraw_post(u32 *regs)
{
    u8 *area = GAME_cur_area;
    int k;
    (void)regs;
    if (char_drawing > 0 && --char_drawing == 0 && char_gl) {         /* what the draw left behind */
        for (k = 0; k < SL_HI - SL_LO; k += 4) char_left[k / 4] = *(volatile u32 *)(char_gl + SL_LO + k);
        char_left_ok = 1;
        /* ... and in the GE: the scene's lights sent again, for the level objects that follow */
        if (char_nctx && lsw1_char_lit && lsw1_scene_lit && area && area == scene_state_area
            && (*(volatile s32 *)(area + 0x11c) >= LSW1_FIRST_AREA || diner_now(area))) {
            scene_set(char_gl);
            for (k = 0; k < char_nctx; k++) {               /* the queue's record holds the character's set: sent */
                bh_args a = BH_ARGS0; bh_ret r;
                u8 *rec = *(u8 *volatile *)(char_ctx[k] + 8);
                if (rec) *(volatile u32 *)(rec + 0x20) = *(u32 *)(scene_state + 0x20) ^ 0x80000000u;   /* never the same count */
                a.i[0] = (u32)char_ctx[k]; a.i[1] = (u32)scene_state;
                bh_call((void *)GAMEF_set_lights, &a, &r);
            }
        }
    }
    if (!char_drawing) char_nctx = 0;
}
static void char_queue(u8 *ctx)
{
    int k;
    if (!ctx) return;
    for (k = 0; k < char_nctx; k++) if (char_ctx[k] == ctx) return;
    if (char_nctx < CHAR_CTX) char_ctx[char_nctx++] = ctx;
}
void lsw1_static_lights_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *gl = (u8 *)regs[W_A1];
    float *g = (float *)gl;
    int k, dflt, left;
    if (!lsw1_scene_lit || !area || area != scene_state_area || !g) return;
    if (!(*(volatile s32 *)(area + 0x11c) >= LSW1_FIRST_AREA || diner_now(area))) return;
    /* the global holds the engine's default set (ambient 0.5, lights (1, .5, .5) (.5, 1, .5) (.5, .5, 1)): nothing was
     * made current for this draw */
    dflt = g[0x38 / 4] == 0.5f && g[0x3c / 4] == 0.5f && g[0x40 / 4] == 0.5f && g[0x68 / 4] == 1.0f && g[0x6c / 4] == 0.5f && g[0x78 / 4] == 1.0f;
    left = 0;
    if (lsw1_char_lit) {
        if (char_drawing) {                                             /* a character's model: its own set, kept */
            char_gl = gl;
            if (!dflt) { char_queue((u8 *)regs[W_A0]); return; }
        } else {                                                        /* the set the last character's draw left */
            left = char_left_ok;
            for (k = 0; left && k < SL_HI - SL_LO; k += 4) left = char_left[k / 4] == *(volatile u32 *)(gl + SL_LO + k);
        }
    } else if (char_drawing) char_gl = gl;
    if (!dflt && !left) return;
    scene_set(gl);
    regs[W_A1] = (u32)scene_state;
}
/* #20 / #29: the primitive begin 0x40828's two light calls (0x4092c / 0x40964), the same rule as the static lists.
 * lsw1_object_lit = 0 turns only this off (scene_lights.py FIX=0). */
volatile s32 lsw1_object_lit = 1;
void lsw1_object_lights_pre(u32 *regs) { if (lsw1_object_lit) lsw1_static_lights_pre(regs); }
/* #123: the deferred drawer 0x13124 goes through the materials by number and gives the scene's lights (0x13264: 0x367d4)
 * only to the first one after another scene's (s6 = the light set given last). The GE runs the materials in another order,
 * by pass: some of the area's come after the characters there, with no lights of their own, and were lit with the last
 * character's - steady, or flashing with it on Triangle (0x1d4c5c, x 1.4-2.0 while +0xc90 runs). Factory_D: material 22,
 * the machines and platforms. LSW1 lights them with the area's lights. So here each material gets the scene's lights:
 * s6 = 0 before the test. lsw1_relight = 0 turns it off (check_flash_123.py). */
volatile s32 lsw1_relight = 1;
void lsw1_relight_hook(u32 *regs)
{
    u8 *area = GAME_cur_area;
    if (lsw1_relight && area && area == scene_state_area) regs[R_S6] = 0;
}
void lsw1_scenelights_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *set = (u8 *)regs[W_A0], *rtl, *r;
    float *col, *dir;
    int k, s, have;
    if (!lsw1_scene_lit || !area || !set) return;
    if (!(*(volatile s32 *)(area + 0x11c) >= LSW1_FIRST_AREA || diner_now(area))) return;
    rtl = *(u8 **)(area + 0x113c);
    if (!rtl) return;
    col = (float *)(set + 0x78); dir = (float *)(set + 0x9c);
    for (s = 0; s < 9; s++) col[s] *= 0.5f;                         /* the lookup's 2x: half of LSW1's light, as the ambient */
    for (k = 0; k < 128; k++) {
        r = rtl + 4 + k * 0x8c;
        if (!*(volatile u16 *)(r + 0x5e)) continue;
        if (r[0x58] == 1) { float *c = (float *)(r + 0x24), *a = (float *)(set + 0xc0); a[0] = c[0]; a[1] = c[1]; a[2] = c[2]; }
        else if (r[0x58] == 4) {
            float *d = (float *)(r + 0x0c), *c = (float *)(r + 0x18);
            for (have = 0, s = 0; s < 3 && !have; s++)
                have = dir[s * 3] == d[0] && dir[s * 3 + 1] == d[1] && dir[s * 3 + 2] == d[2] && col[s * 3] + col[s * 3 + 1] + col[s * 3 + 2] > 0.0f;
            if (have) continue;
            for (s = 0; s < 3; s++) if (col[s * 3] + col[s * 3 + 1] + col[s * 3 + 2] <= 0.0f) break;
            if (s == 3) continue;                                        /* all three in use (none of LSW1's areas) */
            col[s * 3] = c[0]; col[s * 3 + 1] = c[1]; col[s * 3 + 2] = c[2];
            dir[s * 3] = d[0]; dir[s * 3 + 1] = d[1]; dir[s * 3 + 2] = d[2];
        }
    }
}
/* hook 0x0012d9d4 in 0x12d9c0(area), displaced `sw s7,0x88(sp) ; sw fp,0x8c(sp)`; s6 = area struct */
static void area_start_body(u32 *regs)
{
    u8 *area = (u8 *)regs[R_S6];
    s32 idx, lvl;
    const lsw1_level_info *row;
    if (!area) return;
    idx = *(volatile s32 *)(area + 0x11c);
    lvl = *(volatile s32 *)(area + 0x120);
    if (pend_valid) {                    /* first area after the Diner door: FR2's fr_exit() reset the modes */
        pend_valid = 0;
        GAME_freeplay = pend_freeplay; GAME_mode_b = pend_mode_b;
        if (pend_freeplay) GAME_fp_mode = pend_fp_mode;
    }
    if (bh_on()) { ctx_level = -1; return; }
    if (idx == AREA_DINER) { ctx_level = -1; from_diner = -1; last_c1 = last_c2 = -1; return; }
    row = row_of(lvl);
    if (row && (lvl >= LSW1_FIRST_LEVEL || lvl == from_diner)) ctx_level = lvl;
    else if (ctx_level >= 0 && (idx == AREA_KEEP1 || idx == AREA_KEEP2)) { /* keep */ }
    else { ctx_level = -1; from_diner = -1; }
}
void lsw1_area_start_hook(u32 *regs)
{
    area_start_body(regs);
    ret_party = 0;                      /* #34: the Diner's load (0x127ae8) is over: a set-up flag left unused ends here */
    lsw1_moves_side(ctx_level >= 0 || diner_now((u8 *)regs[R_S6]));
    lsw1_obsfx_start((u8 *)regs[R_S6]); lsw1_fx_start();
    lsw1_grid_area();                   /* the character grid shows the page of this game */
    lsw1_sm_labels(ctx_level >= 0);      /* text 55 / 56 = LSW1's hub strings inside an LSW1 level only */
    lsw1_sfxset_area(sfx_lsw1((u8 *)regs[R_S6]));   /* #121: before the area starts any sound (loops keep what they start with) */
    lsw1_mc_side(sfx_lsw1((u8 *)regs[R_S6]));       /* #88: the autosave icon of this area's game */
}

int lsw1_diner_is_now(void) { return GAME_cur_area && diner_now(GAME_cur_area); }

/* ---------------------------------------------------------------- F3 Diner set-up */
/* hook 0x0012dbe4, displaced `lw a0,0x120(s6) ; ori a1,zero,0x1c` (hub spawn test; every path of 0x12d9c0 passes)
 * The Cantina from the Diner (its pause entry "Mos Eisley Cantina", 2026-12-16): the hub starts the player at the door
 * of the previous level 0x25debc (0x12dbf4 -> 0x1188c8), or at its own start when that is the hub. Under FR the
 * Diner is loaded under Mos Eisley's level (fr_mode.c), so the player came back in front of Mos Eisley's door; the
 * Diner is the Cantina's own place (as before FR, when it was loaded under the hub level): the hub's own start. */
void lsw1_diner_setup_hook(u32 *regs)
{
    u8 *area = (u8 *)regs[R_S6];
    const lsw1_level_info *row;
    if (*(volatile s32 *)(area + 0x120) == LEVEL_HUB && GAMEA2_prev_area_id == AREA_DINER && !bh_on())
        GAMEP_prev_level = LEVEL_HUB;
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
    /* #86: the menu's pick is the chapter's FIRST area (its intro cutscene), as the Cantina's door handler makes it
     * (0x125e40..0x125e94: in the hub level the door's area becomes level record +0 list[0]). The Diner's door targets
     * name the first play area (LSW1's map_e.txt: negotiations_a ...), and the handler runs with the Diner's own level
     * number (lsw1_realnum_pre), so that step was skipped and Story started after the intro. Story enters the pick
     * (0x1540bc); Free Play (0x15405c) steps from it past the cutscene areas (0x127178), as for LSW2's chapters. */
    GAMEA2_hub_pick = *(volatile s16 *)*(u8 *volatile *)LSW1_LEVEL_REC(lvl);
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
    lsw1_chars_new_clear();                                  /* #92: every results screen (LSW2 too) starts with no LSW1 flights */
    if (bh_on() || !row || row->is_ending || !(r = rec_any(lvl))) return;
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
 * Only for the runs handled here (LSW1 levels); LSW2 levels keep the stock increments. */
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
 * area (door transitions load in the fade, as in vanilla's flag-0x08 levels). LSW2 levels
 * keep their own types. Set once at boot (lsw1_sd_init_pre, savedata init in the boot function) on the moved
 * level table, so the type byte in the generated table stays the manifest's (verify_tables.py).
 * LSW1_SINGLE_ARENA=0 turns it off. */
#ifndef LSW1_SINGLE_ARENA
#define LSW1_SINGLE_ARENA 1
#endif
#define LEVEL_SINGLE_SCENE 0x08
/* Dexter's Diner (area 59, LSW1's map_e: 400 terrain groups, 185 moving platforms, 215 static entries) needs more room
 * than an LSW2 area record gives (u16 +0x4c max_ter_group 256, +0x4a max_ter_platform 128). fr_mode.c raised them only
 * when the free-roam set-up ran, so a Diner entered any other way kept 256 / 128: the terrain loader's index list
 * (terrain +0x1bb4, sized by +0x4c) then took 158 static + 128 platform indices = 286 > 256 and ran into the platform
 * entries behind it (crash at 0x668a0, depending on padding, i.e. on the code size), and platforms past the 128th had no
 * collision at all. Set both once at boot; the values cover 158 + 192 = 350 list entries. */
#define DINER_TER_GROUPS    400
#define DINER_TER_PLATFORMS 192
void lsw1_levels_boot(void)
{
#if LSW1_SINGLE_ARENA
    int l;
    for (l = LSW1_FIRST_LEVEL; l < LSW1_LEVEL_TOTAL; l++)
        *(volatile u8 *)(LSW1_LEVEL_REC(l) + 0x2e) |= LEVEL_SINGLE_SCENE;
#endif
    if (*(volatile u16 *)(LSW1_AREA_REC(AREA_DINER) + 0x4c) < DINER_TER_GROUPS) *(volatile u16 *)(LSW1_AREA_REC(AREA_DINER) + 0x4c) = DINER_TER_GROUPS;
    if (*(volatile u16 *)(LSW1_AREA_REC(AREA_DINER) + 0x4a) < DINER_TER_PLATFORMS) *(volatile u16 *)(LSW1_AREA_REC(AREA_DINER) + 0x4a) = DINER_TER_PLATFORMS;
    lsw1_gs_boot();                             /* lsw1_gamesel.c: the title area's callbacks (#138) */
}

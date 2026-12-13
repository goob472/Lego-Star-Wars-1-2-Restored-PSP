/* lsw1_pausediner.c - pause-menu entry "Dexter's Diner" in the Cantina hub and in free-roam Mos Eisley.
 * Owner 2026-12-09: the walk to the Diner (walkway -> spaceport -> Falcon) takes long, so the pause menu gets a
 * direct way in; the Falcon route stays.
 *
 * The pause menu is menu 4 of the menu table (record at 0x24a6d8: +0x10 draw/build 0x10ce10, +0x14 select 0x10cc44).
 * The build function runs every frame and adds its entries with 0xc2e24(menu, text, alpha); menu+0x90 is the running
 * entry index, menu+0x34 the selected entry, menu+0x68 "an entry was chosen".
 *   build : before the stock last entry is added, one more entry (text L1SM_TEXT_DINER = LSW1's "Dexter's Diner");
 *   select: when that entry was chosen: leave the pause (what "Resume" does, 0xf49ac(1)) and enter the Diner with
 *           fr_diner_enter() (fr_mode.c: FR set-up + next area 59), the same call an LSW1 level's exit uses.
 * Shown only in the hub level (0x1c) and while FR is on outside the Diner itself; never in bounty-hunter mode.
 * No per-frame work outside the open pause menu. */
#include "bh.h"
#include "lsw1_statusmenu_text.h"

extern void GAMEPD_pause_build(u8 *menu);                              /* 0x0010ce10 */
extern void GAMEPD_pause_select(u8 *menu);                             /* 0x0010cc44 */
extern void GAMEPD_menu_add(u8 *menu, const char *text, u32 alpha);    /* 0x000c2e24 */
extern void GAMEPD_unpause(u32 one);                                   /* 0x000f49ac */
extern volatile s32 GAMEPD_menu_alpha;                                 /* 0x0025b9d4 gp-0x6e94 */
extern u8 *volatile GAME_cur_area;                                     /* 0x0025c4a0 (+0x11c area id, +0x120 level id) */
extern u32 GAMEC_text_ptrs[];                                          /* 0x0036ef68 text id -> string */
int  fr_on(void);                                                      /* fr_mode.c */
void fr_diner_enter(void);
int  bh_on(void);

#define LEVEL_HUB   0x1c
#define AREA_DINER  59

volatile s32 lsw1_pd_index = -1;        /* entry index of "Dexter's Diner" in the pause menu being shown, -1 = absent */

static int pd_wanted(void)
{
    u8 *area = GAME_cur_area;
    if (!area || bh_on()) return 0;
    if (*(volatile s32 *)(area + 0x11c) == AREA_DINER) return 0;
    return *(volatile s32 *)(area + 0x120) == LEVEL_HUB || fr_on();
}

/* wrap 0x0010cf74 (pre): the build function's last `jal 0xc2e24`, which adds the stock last entry ("Quit" in the hub,
 * text 55 elsewhere); a0 = menu. Our entry is added first, so it sits directly above that one (owner 2026-12-09). */
void lsw1_pd_build_pre(u32 *regs)
{
    u8 *menu = (u8 *)regs[4];
    lsw1_pd_index = -1;
    if (!pd_wanted() || !GAMEC_text_ptrs[L1SM_TEXT_DINER]) return;
    lsw1_pd_index = *(volatile s32 *)(menu + 0x90);
    GAMEPD_menu_add(menu, (const char *)GAMEC_text_ptrs[L1SM_TEXT_DINER], (u32)GAMEPD_menu_alpha & 0xff);
}

void lsw1_pd_select(u8 *menu)
{
    s32 sel = *(volatile s32 *)(menu + 0x34);
    if (lsw1_pd_index >= 0 && pd_wanted()) {
        if (*(volatile s32 *)(menu + 0x68) && sel == lsw1_pd_index) {
            lsw1_pd_index = -1;
            GAMEPD_unpause(1);
            fr_diner_enter();
            return;
        }
        if (sel > lsw1_pd_index) {                      /* the stock entry below ours: the stock handler's own index */
            *(volatile s32 *)(menu + 0x34) = sel - 1;
            GAMEPD_pause_select(menu);
            if (*(volatile s32 *)(menu + 0x34) == sel - 1) *(volatile s32 *)(menu + 0x34) = sel;
            return;
        }
    }
    GAMEPD_pause_select(menu);
}

/* Issue #42: the hub -> Diner load. LSW2's loading loop 0x12e338 shows its loading screen, with the title theme
 * ("titles", the jal at 0x12e8f8 when nothing streams), on every load that leaves the hub level 0x1c (`lw a0,-0x49ac(gp) ;
 * li a1,0x1c ; beql a0,a1,0x12e798` at 0x12e4c8, the level being left). So the pause entry's load into the Diner
 * showed that screen (the overlay) and started the theme, cut a moment later by the Diner's own music. LSW1's loop
 * (0x251668) never shows it on the way into its hub, the Diner (level 0x15 excluded there); loads into the Diner
 * from LSW1's levels already skip it here. For a load into the Diner the level being left reads as "not the hub"
 * for that one test (hook 0x12e4c8), and is put back where the tests join (hook 0x12e508; the next level read is at
 * 0x12e55c). The only other ways on from 0x12e4c8 skip 0x12e508: the hub test itself (no longer taken) and, with
 * 0x25c060 set, the area left (0x25c424) being 0xc2 / 0xc4: then nothing is hidden. A value left over is put back. */
extern volatile s32 GAME_next_level;                                   /* 0x25c420 next area id */
extern volatile s32 GAMEP_prev_level;                                  /* 0x25debc gp-0x49ac the level being left */
extern volatile s32 GAME_hub_busy_a;                                   /* 0x25c060 gp-0x6808, tested at 0x12e4d8 */
extern volatile s32 GAMEPD_area_left;                                  /* 0x25c424 gp-0x6444, the area left */
static s32 pd_hid;
void lsw1_pd_load_hub(u32 *regs)
{
    (void)regs;
    if (pd_hid) { GAMEP_prev_level = LEVEL_HUB; pd_hid = 0; }
    if (GAME_hub_busy_a && (GAMEPD_area_left == 0xc2 || GAMEPD_area_left == 0xc4)) return;   /* that way skips the put-back */
    if (GAME_next_level == AREA_DINER && GAMEP_prev_level == LEVEL_HUB && !bh_on()) { GAMEP_prev_level = -2; pd_hid = 1; }
}
void lsw1_pd_load_join(u32 *regs)
{
    (void)regs;
    if (pd_hid) { GAMEP_prev_level = LEVEL_HUB; pd_hid = 0; }
}

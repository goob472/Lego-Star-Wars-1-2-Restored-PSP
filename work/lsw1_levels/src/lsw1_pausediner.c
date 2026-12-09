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

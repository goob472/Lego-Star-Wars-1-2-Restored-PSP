/* lsw1_fsparkle_opt.c - "Force Sparkles: On/Off" in the title-screen Options menu (menu id 6).
 * Off stops the sparkles on Force objects in every level (LSW2 and the LSW1 port; both run the same code).
 *
 * Option: spare byte +12 of the game's 13-byte saved option block (live 0x36e890, Options-menu edit copy 0x36ef54),
 * stored inverted: 1 = sparkles Off, 0 = On, so old saves and a fresh boot keep the stock look. The row is added through
 * net_delay.c's opt_extra_* rows, so the menu reads Music, Co-op Input Delay, Force Sparkles, Accept/Back. The game's
 * own 13-byte compare / commit / save / load covers the byte (no game code reads or writes +12 on its own).
 * Like Co-op Input Delay, a choice accepted in the Options menu wins for the rest of the session: loading a save puts it
 * back into the freshly loaded block (opt_extra_after_load), so it applies at once and the next save stores it.
 *
 * Effect: the sparkle pass 0x1a79b0 (called once per frame from the game update at 0xf56f0) spawns one sparkle per
 * visible Force object with the effect spawner 0x6ceb0 (jal at 0x1a7cb0). Only that spawn is skipped
 * (wrap 0x001a7cb0, PRE sets W_SKIP; 0x1a7cb8 does not use its result). The pass itself still runs because it calls
 * the game's shared random number generator 0x10fdd8 (three times per visible Force object), which also drives
 * gameplay: skipping the whole pass would shift that sequence, and two co-op consoles with different settings would
 * fall out of lockstep. The spawner 0x6ceb0 and the emitter callbacks it reaches (table 0x2422f0) do not call it.
 * lsw1_fsparkle.c's two jal retargets inside 0x1a79b0 (0x1a79fc, 0x1a7be0) are untouched. */
#include "bh.h"
#include "bh_abi.h"

extern volatile u8 GAMEFS_opt;              /* 0x0036e890 saved option byte +12: 1 = Force sparkles off */
extern volatile u8 GAMEFS_opt_edit;         /* 0x0036ef54 Options-menu edit copy */
extern unsigned char *GAME_txt_on, *GAME_txt_off;          /* 0x0036fab0 / 0x0036fab4 "On" / "Off" */
extern void GAME_menu_add_item(void *menu, const char *text, u32 alpha);   /* 0x000c2e24 */
extern u32  GAME_menu_sfx(const char *name);                /* 0x0009bf08 */

/* a choice accepted in the Options menu this boot (as net_delay.c's opt_shadow) */
static u32 fs_shadow, fs_shadow_set;

static u32 fs_off(void)
{
    if (fs_shadow_set) { GAMEFS_opt = (u8)fs_shadow; return fs_shadow; }
    return GAMEFS_opt;
}

/* ---- Options row (net_delay.c opt_extra_*) */
static char row[40];

static char *put_str(char *d, const char *s, char *end)
{
    while (s && *s && d < end - 1) *d++ = *s++;
    *d = 0;
    return d;
}

int opt_extra_rows(void) { return 1; }

void opt_extra_draw(void *menu, u32 alpha)
{
    char *p = put_str(row, "Force Sparkles: ", row + sizeof row);
    put_str(p, (const char *)(GAMEFS_opt_edit ? GAME_txt_off : GAME_txt_on), row + sizeof row);
    GAME_menu_add_item(menu, row, alpha);
}

void opt_extra_select(void *menu, u32 k)
{
    if (k != 0) return;
    GAMEFS_opt_edit = (u8)!GAMEFS_opt_edit;
    *(volatile u32 *)((char *)menu + 0x50) = GAME_menu_sfx("MenuSelect");
}

void opt_extra_accept(void)                 /* Accept, before the game copies the edit block into the live one */
{
    if (GAMEFS_opt_edit != GAMEFS_opt) { fs_shadow = GAMEFS_opt_edit ? 1 : 0; fs_shadow_set = 1; }
}

void opt_extra_after_load(void) { (void)fs_off(); }

/* ---- sparkle spawn */
void lsw1_fsparkle_spawn_pre(u32 *regs)     /* wrap 0x001a7cb0: jal 0x6ceb0 (spawn one Force sparkle) */
{
    if (fs_off()) regs[W_SKIP] = 1;
}

/* lsw1_fsparkle_opt.c - the LSW1 port's rows in the Options menu (menu id 6): "Force Sparkles: On/Off",
 * "L/R Character Switch: On/Off" (#114, lsw1_lrtag.c) and, in Battle over Coruscant only, LSW1's "Reverse up/down: Yes/No" (issue #127, at the end of this file).
 *
 * Force Sparkles: Off stops the sparkles on Force objects in every level (LSW2 and the LSW1 port; both run the same code).
 *
 * Option: spare byte +12 of the game's 13-byte saved option block (live 0x36e890, Options-menu edit copy 0x36ef54),
 * bit 0, stored inverted: 1 = sparkles Off, 0 = On, so old saves and a fresh boot keep the stock look; bit 1: 1 = L/R Character
 * Switch On, 0 = Off, the default (the 13 bytes have no other spare one). The row is added through
 * net_delay.c's opt_extra_* rows, so the menu reads Music, Co-op Input Delay, Force Sparkles, L/R Character Switch, Accept/Back. The game's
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

extern volatile u8 GAMEFS_opt;              /* 0x0036e890 saved option byte +12: FS_OFF, LR_ON */
#define FS_OFF 1u                           /* Force sparkles off */
#define LR_ON  2u                           /* L/R Character Switch on */
extern volatile u8 GAMEFS_opt_edit;         /* 0x0036ef54 Options-menu edit copy */
/* "Reverse up/down": spare byte +11, the byte just before GAMEFS_opt in both copies (see the end of this file) */
#define RV_OPT      (((volatile u8 *)&GAMEFS_opt)[-1])         /* 0x0036e88f saved option byte +11: 1 = Yes */
#define RV_OPT_EDIT (((volatile u8 *)&GAMEFS_opt_edit)[-1])    /* 0x0036ef53 Options-menu edit copy */
extern unsigned char *GAME_txt_on, *GAME_txt_off;          /* 0x0036fab0 / 0x0036fab4 "On" / "Off" */
extern void GAME_menu_add_item(void *menu, const char *text, u32 alpha);   /* 0x000c2e24 */
extern u32 GAMEC_text_ptrs[];               /* 0x0036ef68 text id -> loaded string */
extern u8 *volatile GAME_cur_area;          /* 0x0025c4a0 current area (+0x11c area id) */
extern u32 GAME_net_session[];              /* 0x003acdf8: +0x3c set = co-op pads come from the frame packets (0x209094) */
extern volatile u32 net_host_opt;           /* net_delay.c: the host's shared option bits, latched in lockstep */
extern u32  GAME_menu_sfx(const char *name);                /* 0x0009bf08 */

/* a choice accepted in the Options menu this boot (as net_delay.c's opt_shadow) */
static u32 fs_shadow, fs_shadow_set;

static u32 opt_bits(void)
{
    if (fs_shadow_set) { GAMEFS_opt = (u8)fs_shadow; return fs_shadow; }
    return GAMEFS_opt;
}
static u32 fs_off(void) { return opt_bits() & FS_OFF; }

/* ---- Options row (net_delay.c opt_extra_*) */
static char row[40], lr_row[40];

static int lr_shown(void);
static char *put_str(char *d, const char *s, char *end)
{
    while (s && *s && d < end - 1) *d++ = *s++;
    *d = 0;
    return d;
}

static int rv_shown(void);
static char rv_row[48];
static void rv_draw(void *menu, u32 alpha);
static void rv_accept(void);
static void rv_after_load(void);

int opt_extra_rows(void) { return 2 + rv_shown(); }

void opt_extra_draw(void *menu, u32 alpha)
{
    char *p = put_str(row, "Force Sparkles: ", row + sizeof row);
    put_str(p, (const char *)(GAMEFS_opt_edit & FS_OFF ? GAME_txt_off : GAME_txt_on), row + sizeof row);
    GAME_menu_add_item(menu, row, alpha);
    p = put_str(lr_row, "L/R Character Switch: ", lr_row + sizeof lr_row);
    put_str(p, (const char *)(lr_shown() ? GAME_txt_on : GAME_txt_off), lr_row + sizeof lr_row);
    GAME_menu_add_item(menu, lr_row, alpha);
    if (rv_shown()) rv_draw(menu, alpha);
}

void opt_extra_select(void *menu, u32 k)
{
    if (k == 0) GAMEFS_opt_edit ^= FS_OFF;
    else if (k == 1) GAMEFS_opt_edit ^= LR_ON;
    else if (k == 2 && rv_shown()) RV_OPT_EDIT = (u8)!RV_OPT_EDIT;
    else return;
    *(volatile u32 *)((char *)menu + 0x50) = GAME_menu_sfx("MenuSelect");
}

void opt_extra_accept(void)                 /* Accept, before the game copies the edit block into the live one */
{
    if ((GAMEFS_opt_edit ^ GAMEFS_opt) & LR_ON) GAMEFS_opt_edit = (u8)((GAMEFS_opt_edit & ~LR_ON) | (lr_shown() ? LR_ON : 0));
    if (GAMEFS_opt_edit != GAMEFS_opt) { fs_shadow = GAMEFS_opt_edit; fs_shadow_set = 1; }
    rv_accept();
}

void opt_extra_after_load(void) { (void)opt_bits(); rv_after_load(); }

/* ---- sparkle spawn */
void lsw1_fsparkle_spawn_pre(u32 *regs)     /* wrap 0x001a7cb0: jal 0x6ceb0 (spawn one Force sparkle) */
{
    if (fs_off()) regs[W_SKIP] = 1;
}

/* ---- "Reverse up/down" (issue #127): LSW1's own Options row, as LSW1 (SLUS_210.83) has it
 * Name: LSW1 text 54 "Reverse up/down" (and its six translations), installed as text 1088 (text_options.json); the
 * value is the game's text 717 "Yes" / 721 "No" (the same ids and strings in LSW1 and in LSW2 PSP). Default No.
 * Where / when: LSW1's Options draw 0x2363xx adds the row last, after the two volume sliders (just before the
 * 12-byte compare with the live block 0x54791c at 0x23667c), and only while the current level's type
 * (*0x3671a4 +0x19c) is 13 = the Dogfight (Battle over Coruscant); so it shows only when Options is opened from
 * the pause menu there. Here: the last row before Accept/Back, shown only in area 268 (Dogfight_A, the only area
 * the port runs the dogfight mover in, lsw1_vehicle.c mv_dogfight).
 * Effect: LSW1's only reader of the byte (0x547924, option block +8) is the dogfight mover 0x2d4840 at 0x2d499c,
 * which negates the stick's vertical axis; no other vehicle section reads it. The port's copy of that mover reads it
 * through l1_opt_invert_y() (lsw1_vehicle.c l1v_invert_y).
 * Byte: the spare byte +11 of the game's 13-byte saved option block (live 0x36e88f, edit copy 0x36ef53; +9 is the
 * Co-op Input Delay, +12 Force Sparkles and L/R Character Switch, +10 is the game's own). The game itself touches +11 only in its whole-block
 * copies (open Options 0x10b3bc/0x10b3cc, commit 0x10b58c-0x10b590, and the pair 0x1100b4..0x11013c), so it is
 * saved and loaded with the block like +9 and +12 (old saves read 0 = No). A choice accepted in the Options menu wins
 * for the rest of the session, as Force Sparkles (rv_after_load).
 * Players: LSW1 negates only the stick of a ship a human flies. Its AI partner (the undriven player slot, flagged
 * ec8+0x7ac & 0x20 by 0x259248 because the Dogfight chapter has record +0x32 & 1) takes 0x2712f8 at 0x2d4934 and
 * skips the stick block 0x2d4944..0x2d49ac. The port matches: l1v_move_post returns before mv_dogfight for
 * non-humans (+0x20c & 0x80 clear), so the AI partner never reaches the negate. In 2-player co-op both ships are
 * human and both are reversed, as on LSW1 (one setting for both pads).
 * Online co-op: both consoles simulate both ships from the same input packets, so both must use the same value or
 * they fall out of lockstep: the host's setting applies to both. Each console sends its own value in byte +1 of its
 * frame packet (net_opt_shared); net_delay.c latches the host's when the host's packet is consumed (the same frame
 * on both consoles) into net_host_opt, 0 on both from RESET Network until then. The row shows this console's own
 * saved setting; a client's setting only applies when it plays offline or hosts. */
#define RV_AREA    268                      /* Dogfight_A */
#define RV_TEXT    1088                     /* LSW1 text 54 "Reverse up/down" (text_options.json) */
#define TXT_YES    717
#define TXT_NO     721
static u32 rv_shadow, rv_shadow_set;

static int rv_shown(void)                   /* LSW1: current level type 13 */
{
    u8 *a = GAME_cur_area;
    return a && *(volatile s32 *)(a + 0x11c) == RV_AREA;
}

static u32 rv_value(void)
{
    if (rv_shadow_set) { RV_OPT = (u8)rv_shadow; return rv_shadow; }
    return RV_OPT;
}

static void rv_draw(void *menu, u32 alpha)
{
    const char *t = (const char *)GAMEC_text_ptrs[RV_TEXT];
    char *p = put_str(rv_row, t ? t : "Reverse up/down", rv_row + sizeof rv_row - 2);
    p = put_str(p, ": ", rv_row + sizeof rv_row);
    t = (const char *)GAMEC_text_ptrs[RV_OPT_EDIT ? TXT_YES : TXT_NO];
    put_str(p, t ? t : (RV_OPT_EDIT ? "Yes" : "No"), rv_row + sizeof rv_row);
    GAME_menu_add_item(menu, rv_row, alpha);
}

static void rv_accept(void)
{
    if (RV_OPT_EDIT != RV_OPT) { rv_shadow = RV_OPT_EDIT ? 1 : 0; rv_shadow_set = 1; }
}

static void rv_after_load(void) { (void)rv_value(); }

#define NOPT_INVERT_Y 1                     /* bit in the frame packet's shared option byte (net_delay.c) */
#define NOPT_LR       2                     /* L/R Character Switch */
u32 net_opt_shared(void) { return (rv_value() ? NOPT_INVERT_Y : 0) | (opt_bits() & LR_ON ? NOPT_LR : 0); }   /* this console's bits, sent each frame */

/* L/R Character Switch (lsw1_lrtag.c). Online co-op has one setting for both players, the host's, as Reverse up/down. The pause menu is one
 * for both consoles, each with its own saved byte behind it. So the row shows the game's setting there, a press turns that over, and
 * Accept gives both consoles the same one, whatever each had saved. A client who changes nothing keeps his own for later. */
int l1_opt_lr(void)
{
    if (GAME_net_session[0x3c / 4]) return (net_host_opt & NOPT_LR) != 0;
    return (opt_bits() & LR_ON) != 0;
}
static int lr_shown(void) { return l1_opt_lr() != (((GAMEFS_opt_edit ^ GAMEFS_opt) & LR_ON) != 0); }

/* At a join the client gets the host's whole save block, and with it these two bytes (net_delay.c net_opt_transfer): his own come back. */
void opt_extra_session(int step)
{
    static u8 own[2], kept;
    if (step == 0) { own[0] = RV_OPT; own[1] = GAMEFS_opt; kept = 1; return; }
    if (kept && step == 1) { RV_OPT = own[0]; GAMEFS_opt = own[1]; (void)opt_bits(); (void)rv_value(); }
    kept = 0;
}

int l1_opt_invert_y(void)                   /* read by lsw1_vehicle.c mv_dogfight (l1v_invert_y) */
{
    if (GAME_net_session[0x3c / 4]) return (net_host_opt & NOPT_INVERT_Y) != 0;   /* online co-op: the host's */
    return rv_value() != 0;
}

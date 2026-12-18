/* lsw1_memcard.c - LSW1's autosave icon, the Yoda head, in Dexter's Diner and LSW1's areas (issue #88).
 *
 * Both games draw the saving icon and the "Autosave will now use the Memory Stick" notice's icon from one object named
 * "mem_card" in a small scene: LSW1 stuff/ps2_bits.gsc (the Yoda head), LSW2 stuff/ps2_bits.psc (the Vader helmet).
 * LSW2 loads its scene once at boot (0xf59ec: jal 0x31650 into the boot pool, kept in gp-0x67f0 0x25c078, never freed;
 * area loads 0x127208 only load it again if that word is 0) and finds the object by name each time it draws it:
 * 0x1e6cc0 (the saving icon, 0x15808(scene, .., "mem_card", 1)) and 0x1e6f5c (notices with the picture "vader").
 * Here LSW1's scene, converted at install time from the player's disc (lsw1_install.py install_memcard_icon:
 * stuff\lsw1\ps2_bits_l1.psc), is loaded right after LSW2's into the same boot pool, and the scene word holds LSW1's
 * while an LSW1 area or the Diner is on (lsw1_flow.c, the same test as #121's sounds), LSW2's everywhere else: LSW2's
 * levels, the Cantina, the title and its save menus. If LSW1's scene does not load, LSW2's stays.
 *
 * The notice "Autosave will now use the Memory Stick" is menu 0x3f2 (record 0x2431d0: draw 0xc4ba4 -> 0xc400c, text 1503
 * gp-0x6d40 and 1504 gp-0x6d3c, the icon through the callback word 0x25bc5c). The title's New Game / Load Game save flows open it
 * last (0xc53e4 / 0xc5c48 / 0xc5e10 / 0xc60bc: jal 0xc2738(0x3f2, 1, -1)), i.e. before the game select (#138) and so
 * always with LSW2's helmet. On the title that opening is held back (lsw1_mc_notice); lsw1_gamesel.c opens it after a
 * game is chosen, with that game's icon (lsw1_mc_force), and loads the game's hub once it is closed.
 *
 * Where it is drawn from: at every area load 0x110b5c finds the HUD's objects (table 0x24acd8, {kind, name}) into the
 * area's block (area +0x1148, 0x10 each); slot 6 (+0x60) is "mem_card", kind 4 = from the scene word. The notice (callback
 * 0x13d6cc -> flag gp-0x629c) and the HUD's saving icon (0x143bc4 -> 0x13d6d8) draw that slot. So when the scene word
 * changes for the area already loaded (the title, when the notice opens; an area whose load came before the switch),
 * the slot is looked up again as 0x110b5c does (0x15808, +0xe = found, 0x15f78(slot, 0)). */
#include "bh.h"
#include "bh_abi.h"
typedef unsigned char u8; typedef unsigned int u32; typedef int s32;

extern char GAMEX_scene_load[];                 /* 0x31650 scene(u32 *cur, end, path) */
extern volatile u32 GAMEMC_scene;               /* 0x25c078 gp-0x67f0 the "mem_card" scene */
extern volatile u32 GAMEMC_pool_cur;            /* 0x25c094 gp-0x67d4 pool cursor at boot */
extern volatile u32 GAMEMC_pool_end;            /* 0x25c098 gp-0x67d0 pool end at boot */
extern volatile s32 GAMEA2_cur_area_id;         /* 0x25c41c current area */
extern volatile s32 GAMEMC_menu_depth;          /* 0x25b988 menu stack depth (0xc2738 +1, 0xc29fc -1) */
extern char GAMEPD_menu_push[];                 /* 0xc2738 (menu, a, b) */
extern char GAMEGS_find_special[];              /* 0x15808 (scene, out[3], name, 1) */
extern char GAMEP_show_special[];               /* 0x15f78 (h[3], on) */
extern u8 *volatile GAME_cur_area;              /* 0x25c4a0 */
enum { AREA_TITLES = 194, MENU_NOTICE = 0x3f2 };

u32 lsw1_mc_l1, lsw1_mc_l2;                     /* LSW1's and LSW2's scenes (also read by check_memcard_88.py) */
volatile s32 lsw1_mc_force = -1;                /* the game chosen on the title while its notice shows: 1 LSW1, 0 LSW2 */
volatile s32 lsw1_mc_notice;                    /* the title's save flow wanted the notice (held back) */
static const char l1_path[] = "stuff\\lsw1\\ps2_bits_l1.gsc";   /* the loader reads the .psc of that name */

/* wrap 0x000f59ec (boot: jal 0x31650 "stuff\ps2_bits.gsc", then `sw v0,-0x67f0(gp)`): LSW1's scene right after it */
void lsw1_mc_boot_post(u32 *regs)
{
    bh_args a = BH_ARGS0; bh_ret r;
    lsw1_mc_l2 = regs[W_V0];
    if (!lsw1_mc_l2 || lsw1_mc_l1) return;
    a.i[0] = (u32)&GAMEMC_pool_cur; a.i[1] = GAMEMC_pool_end; a.i[2] = (u32)l1_path;
    bh_call((void *)GAMEX_scene_load, &a, &r);
    lsw1_mc_l1 = r.v0;
}

static u32 done_hud, done_scene;                /* the area block and scene slot 6 was last looked up with */
static const char mem_card[] = "mem_card";
static void hud_slot(void)                      /* the current area's "mem_card" slot from the scene word */
{
    bh_args a = BH_ARGS0, b = BH_ARGS0; bh_ret r; u8 *area = GAME_cur_area, *o; u32 hud;
    if (!area || !(hud = *(volatile u32 *)(area + 0x1148)) || !GAMEMC_scene) return;
    if (hud == done_hud && GAMEMC_scene == done_scene) return;
    done_hud = hud; done_scene = GAMEMC_scene; o = (u8 *)hud + 0x60;
    a.i[0] = GAMEMC_scene; a.i[1] = (u32)o; a.i[2] = (u32)mem_card; a.i[3] = 1;
    bh_call((void *)GAMEGS_find_special, &a, &r);
    o[0xe] = *(volatile u32 *)(o + 8) != 0;
    if (o[0xe]) { b.i[0] = (u32)o; bh_call((void *)GAMEP_show_special, &b, &r); }
}
/* lsw1_flow.c, at area start and every frame: 1 = an LSW1 area or the Diner */
void lsw1_mc_side(int lsw1)
{
    u32 want;
    if (lsw1_mc_force >= 0) lsw1 = lsw1_mc_force;
    want = lsw1 && lsw1_mc_l1 ? lsw1_mc_l1 : lsw1_mc_l2;
    if (want && GAMEMC_scene != want && (GAMEMC_scene == lsw1_mc_l1 || GAMEMC_scene == lsw1_mc_l2)) GAMEMC_scene = want;
    hud_slot();
}

/* wraps of the four jal 0xc2738(0x3f2, 1, -1) of the title's save flows: on the title, held back for the game select */
void lsw1_mc_notice_pre(u32 *regs)
{
    if (regs[W_A0] != MENU_NOTICE || GAMEA2_cur_area_id != AREA_TITLES || bh_on()) return;
    lsw1_mc_notice = 1; regs[W_SKIP] = 1; regs[W_V0] = 0;
}
/* lsw1_gamesel.c: a game is chosen and the notice is owed. Its icon is that game's; returns the menu depth to wait for
 * (the notice is closed when the depth is back to it), or -1 if no notice is shown. */
s32 lsw1_mc_notice_open(int lsw1)
{
    bh_args a = BH_ARGS0; bh_ret r; s32 d = GAMEMC_menu_depth;
    if (!lsw1_mc_notice) return -1;
    lsw1_mc_notice = 0; lsw1_mc_force = lsw1 ? 1 : 0; lsw1_mc_side(lsw1);
    a.i[0] = MENU_NOTICE; a.i[1] = 1; a.i[2] = (u32)-1;
    bh_call((void *)GAMEPD_menu_push, &a, &r);
    return GAMEMC_menu_depth > d ? d : -1;
}
void lsw1_mc_title_left(void) { lsw1_mc_force = -1; lsw1_mc_notice = 0; }   /* lsw1_gs_leave */

/* lsw1_shop2.c - workstream D1: Dexter's counter in the Diner (area 59) opens the shop with the LSW1 character list.
 * See notes/C.md "Shop trigger (D1)". All addresses are BOOT.BIN (gp = 0x262868).
 *
 * How the Cantina opens its shop (found here): the Cantina's area record (176) has a per-frame area callback at
 * record +0x1c (0x1569e8), called by 0x1263f0 every frame through cur_area+0x12c (the record pointer). At
 * 0x156c6c..0x156dec it opens shop mode 0xe when a human player (+0x20c & 0x80) stands idle (+0xd7d == -1) on the
 * ground (+0x291) on terrain type 0xe (+0x295 = the floor surface type written by 0xf8674/0x1335e0 from the floor
 * poly, not a "being served" state; the BH pad uses the same test with type 0x14). The barman (char 16) plays no
 * part in opening: he only hides the HUD when near. LSW1's Diner floor has no special counter surface (map_e.ter:
 * types 0x00/0x02/0x0d/0x16/0x1a/0x1b only), and area 59's record has no callbacks at all, so nothing ever opened.
 *
 * What this file does (root cause: give the Diner the Cantina's own shop hook, set up once per Diner load):
 *  D1 hook 0x12fd74 (area start 0x12f958, just before the area-init callback record+0x14 is read; s2 = area):
 *     area 59 as the Diner (FR on, BH off): find LSW1's COUNTERA_n / COUNTERB_n locators (the counter pad) once,
 *     clear the Cantina's stale "shop_cam" pointers, and install lsw1_diner_tick as area 59's per-frame callback
 *     (record+0x1c), the slot the engine provides for exactly this. Any other load of area 59 (the stock
 *     Episode4Ending_A cutscene) puts the stock 0 back. Nothing is polled anywhere else.
 *  lsw1_diner_tick: a port of the Cantina's open logic (0x156c14..0x156dec) with the floor-type test replaced by
 *     "inside the counter pad box". Same globals: shop-open flag, re-arm byte (step off the pad before it reopens),
 *     0.6 s cooldown. Per-frame because the stock trigger is per-frame; it runs only while the Diner is loaded.
 *     Opening = lsw1_shop_enter() (C: Dexter's LSW1 list and prices) + the Cantina's open sequence + the menu set
 *     straight on the characters page.
 *  Characters page only: the menu state is set as the main menu (0x1e0528) leaves it after "select page 1"
 *     (0x1e0a24..0x1e0b64), with lsw1_shop_menu_close as the handler under the grid, so Back closes the shop
 *     instead of showing the main menu (whose hints/extras/codes pages and draw 0x1e1828 use Cantina-scene data).
 *  D2 hook 0x10d478 (shop exit, the single exit of mode 0xe: 0x10d51c / 0x10d668 / 0x10d6ec): lsw1_shop_leave().
 */
#include "bh.h"
#include "chars_lsw1.h"

extern int  GAMED1_cur_screen(void);          /* 0x0010ac38 */
extern int  GAMED1_item_menu_top(void);       /* 0x000c639c */
extern void GAMED1_ui_enter(void);            /* 0x0014ed50 */
extern void GAMED1_ui_leave(void);            /* 0x00140d20 */
extern void GAMED1_menu_push(int id, int a, int b);     /* 0x000c2738 */
extern u8  *GAMED1_loc_find(void *ai, const char *name);   /* 0x000d85b4 */
extern volatile u32 GAMED1_players[8];        /* 0x002498dc */
extern u8   GAMED1_save[];                    /* 0x0036e880 */
extern u8   GAMED1_save_shadow[];             /* 0x00383e48 */
extern volatile float GAMED1_dt;              /* 0x0025de28 */
extern volatile s32 GAMED1_shop_open;         /* 0x0025ce80 */
extern volatile u8  GAMED1_shop_rearm;        /* 0x0025de2c */
extern volatile float GAMED1_shop_cooldown;   /* 0x0034bf58 */
extern volatile float GAMED1_hud_hide;        /* 0x0025dfa4 */
extern volatile s32 GAMED1_g65d0, GAMED1_g65d4;            /* 0x0025c298 / 0x0025c294 */
extern volatile float GAMED1_f48c0, GAMED1_f466c;          /* 0x0025dfa8 / 0x0025e1fc */
extern volatile u32 GAMED1_shopcam_a, GAMED1_shopcam_b;    /* 0x0025df78 / 0x0025df7c */
extern volatile u32 GAMED1_menu_handler, GAMED1_menu_draw1, GAMED1_menu_draw2;   /* 0x25d844 / 0x25d84c / 0x25d850 */
extern volatile s32 GAMED1_menu_depth, GAMED1_menu_depth2;                     /* 0x25d848 / 0x25d854 */
extern volatile float GAMED1_menu_f5010, GAMED1_menu_f4ff4, GAMED1_menu_f4fcc;  /* 0x25d858 / 0x25d874 / 0x25d89c */
extern volatile s32 GAMED1_menu_i4fd4, GAMED1_menu_sel, GAMED1_menu_exitflag, GAMED1_menu_g5968, GAMED1_menu_page;
extern volatile u32 GAMED1_menu_stack[], GAMED1_menu_stack2[];                 /* 0x2c8d94 / 0x2c8da0 */
extern char GAMED1_grid_item[], GAMED1_grid_draw1[], GAMED1_grid_draw2[];      /* 0x1e2fdc / 0x1e45bc / 0x1e223c */
extern volatile float GAMED1_car_pos_src[], GAMED1_car_pos[];                  /* 0x3ab370 / 0x3ab4a8 vec3[7] */
extern volatile s32 GAMED1_car_idx[];                                          /* 0x3ab488 s32[7] */
extern volatile s32 GAMED1_shop_count;        /* 0x0025e28c */

int fr_on(void);                              /* work/diner/src/fr_mode.c */

#define AREA_DINER  59
#define R_S2        18
#define MODE_SHOP   0xe
#define SCREEN_D    0xd                       /* 0x156c30: on this screen nobody counts as on the pad */
#define PAGE_CHARS  1                         /* grid page 1 = characters (items 0x382180, 0x1e3118) */
#define PAD_MARGIN  0.40f                     /* around the COUNTERA/B points (LSW1 pad studs sit among them) */
#define PAD_YLO     (-0.75f)
#define PAD_YHI     2.0f

static u8 *diner_rec;                         /* area 59's record while our callback is installed */
static float pad_x0, pad_x1, pad_z0, pad_z1, pad_y;

/* ------------------------------------------------------------------------------------------------ pad box */
/* COUNTERA_0..3 / COUNTERB_0..3, the names the Cantina's hub init looks up (0x152174..0x152204, "CounterA_%d"); the
 * lookup is case-insensitive, LSW1's map_e.ai2 has COUNTERA_0..2 / COUNTERB_0..2 (x -8.49..-7.04, z 0.18..1.01). */
static __attribute__((noinline)) int pad_add(const u8 *loc, int n)
{
    const volatile float *p = (const volatile float *)(loc + 0x10);
    float x = p[0], y = p[1], z = p[2];
    if (n == 0) { pad_x0 = pad_x1 = x; pad_z0 = pad_z1 = z; pad_y = y; return 1; }
    if (x < pad_x0) pad_x0 = x;
    if (x > pad_x1) pad_x1 = x;
    if (z < pad_z0) pad_z0 = z;
    if (z > pad_z1) pad_z1 = z;
    return 1;
}
static __attribute__((noinline)) void pad_grow(void)
{
    pad_x0 -= PAD_MARGIN; pad_x1 += PAD_MARGIN; pad_z0 -= PAD_MARGIN; pad_z1 += PAD_MARGIN;
}
static __attribute__((noinline)) void pad_default(void)
{   /* LSW1 map_e.ai2 values, used only if the locators are not found at runtime */
    pad_x0 = -8.486f; pad_x1 = -7.037f; pad_z0 = 0.182f; pad_z1 = 1.007f; pad_y = 0.01f;
}
static __attribute__((noinline)) int pad_find(u8 *area)
{
    static char nm[] = "CounterA_0";
    void *ai = *(void *volatile *)(area + 0x26c);
    int i, n = 0;
    u8 *l;
    if (ai) {
        for (i = 0; i < 8; i++) {
            nm[7] = (char)('A' + (i >> 2)); nm[9] = (char)('0' + (i & 3));
            if ((l = GAMED1_loc_find(ai, nm)) != 0) n += pad_add(l, n);
        }
    }
    if (!n) pad_default();
    pad_grow();
    return n;
}
static __attribute__((noinline)) int on_pad(const volatile u8 *p)
{
    const volatile float *q = (const volatile float *)(p + 0x90);    /* char position (BH bh_sitters.c / bh_hud.c) */
    float x = q[0], y = q[1] - pad_y, z = q[2];
    return x >= pad_x0 && x <= pad_x1 && z >= pad_z0 && z <= pad_z1 && y >= PAD_YLO && y <= PAD_YHI;
}
/* the Cantina's per-player test 0x156c6c..0x156d18, floor type 0xe replaced by the pad box */
static __attribute__((noinline)) int anyone_on_pad(void)
{
    int i;
    for (i = 0; i < 2; i++) {
        const volatile u8 *p = (const volatile u8 *)GAMED1_players[i];
        if (p && (*(const volatile u32 *)(p + 0x20c) & 0x80) && *(const volatile s8 *)(p + 0x291) != 0
              && *(const volatile s8 *)(p + 0xd7d) == -1 && on_pad(p))
            return 1;
    }
    return 0;
}

/* ------------------------------------------------------------------------------------------------ menu */
/* Handler left under the item grid: the grid's Back (v0 6, pop at 0x1e0c50) lands here, and returning 5 closes the
 * shop the way the main menu's Back does (0x1e0ba4: handler = 0, return 5 -> 0x1e0c00 returns 1 -> 0x10d538). */
int lsw1_shop_menu_close(void *ctl)
{
    (void)ctl;
    GAMED1_menu_handler = 0;
    return 5;
}

static __attribute__((noinline)) void menu_floats(void)
{
    GAMED1_menu_f5010 = 0.2f;                 /* main menu's last frame (0x1e05a4)              */
    GAMED1_menu_f4ff4 = 0.0f;                 /* page select 0x1e0b10                           */
    GAMED1_menu_f4fcc = 0.125f;               /* page select 0x1e0b14                           */
}

/* The state the shop menu has after 0x1e0cc4's init (handler == 0, 0x1e0d88..0x1e0dec) followed by the main menu's
 * "select page 1" (0x1e0a24..0x1e0b64), plus the page-1 carousel set-up of the Cantina init (0x1e2c84..0x1e2d34)
 * for C's list (its count differs from the Cantina's, so stale indices would point past the list). */
static __attribute__((noinline)) void menu_chars_only(void)
{
    int k, n = GAMED1_shop_count;
    GAMED1_menu_sel = PAGE_CHARS; GAMED1_menu_page = PAGE_CHARS;
    GAMED1_menu_exitflag = 0; GAMED1_menu_g5968 = 0;
    GAMED1_menu_stack[0] = 0;  GAMED1_menu_stack[1] = (u32)lsw1_shop_menu_close; GAMED1_menu_depth = 1;
    GAMED1_menu_stack2[0] = 0; GAMED1_menu_stack2[1] = 0;                       GAMED1_menu_depth2 = 1;
    GAMED1_menu_handler = (u32)GAMED1_grid_item;
    GAMED1_menu_draw1 = (u32)GAMED1_grid_draw1;
    GAMED1_menu_draw2 = (u32)GAMED1_grid_draw2;
    GAMED1_menu_i4fd4 = 1;
    menu_floats();
    for (k = 0; k < 7; k++) {
        GAMED1_car_idx[k] = n > 0 ? ((n + k - 3) % n + n) % n : 0;
        GAMED1_car_pos[k * 3 + 0] = GAMED1_car_pos_src[k * 3 + 0];
        GAMED1_car_pos[k * 3 + 1] = GAMED1_car_pos_src[k * 3 + 1];
        GAMED1_car_pos[k * 3 + 2] = GAMED1_car_pos_src[k * 3 + 2];
    }
}

/* ------------------------------------------------------------------------------------------------ open */
static __attribute__((noinline)) void open_floats(void)
{
    GAMED1_f48c0 = 0.0f;                      /* 0x156de8 */
    GAMED1_f466c = 1.0f;                      /* 0x156dec */
}
static __attribute__((noinline)) void shop_open(void)
{
    int i;
    lsw1_shop_enter();                        /* C: Dexter's list, LSW1 prices, page-1 items + count       */
    if (GAMED1_shop_count <= 0) { lsw1_shop_leave(); return; }
    for (i = 0; i < 0x408; i += 4)            /* 0x156d84..0x156db4: shadow copy for "save changes?"        */
        *(volatile u32 *)(GAMED1_save_shadow + i) = *(volatile u32 *)(GAMED1_save + i);
    GAMED1_shop_open = 1;                     /* 0x156dc4 */
    GAMED1_ui_enter();                        /* 0x156dc0 */
    GAMED1_ui_leave();                        /* 0x156dc8 */
    GAMED1_menu_push(MODE_SHOP, -1, -1);      /* 0x156dd8 */
    GAMED1_g65d0 = 0; GAMED1_g65d4 = 0;       /* 0x156de0 / 0x156de4 */
    open_floats();
    menu_chars_only();
}

static __attribute__((noinline)) int cooldown_running(void)
{
    if (!(GAMED1_shop_cooldown > 0.0f)) return 0;
    if (!GAMED1_item_menu_top()) GAMED1_shop_cooldown = GAMED1_shop_cooldown - GAMED1_dt;   /* 0x156d4c..0x156d6c */
    return 1;
}

/* Area 59's per-frame area callback (record +0x1c, called by 0x1263f0 with a0 = area) while it is the Diner. */
void lsw1_diner_tick(u8 *area)
{
    int on;
    (void)area;
    if (GAMED1_shop_open) { GAMED1_hud_hide = 1.0f; return; }               /* 0x156c14..0x156c24 */
    on = GAMED1_cur_screen() != SCREEN_D && anyone_on_pad();               /* 0x156c28..0x156d18 */
    if (GAMED1_shop_rearm) { if (!on) GAMED1_shop_rearm = 0; return; }     /* 0x156d1c..0x156d34 */
    if (cooldown_running()) return;                                        /* 0x156d38..0x156d6c */
    if (GAMED1_cur_screen() != -1 || !on) return;                          /* 0x156d70..0x156d80 */
    shop_open();                                                           /* 0x156d84..0x156dec */
}

/* ------------------------------------------------------------------------------------------------ hooks */
/* D1: hook 0x0012fd74 in area start 0x12f958, displaced `lw a0,0x12c(s2) ; lw a0,0x14(a0)` (s2 = area; reached on
 * every area start, right before the area-init callback record+0x14 is read and called at 0x12fd84). */
void lsw1_shop_area_init(u32 *regs)
{
    u8 *area = (u8 *)regs[R_S2], *rec;
    if (!area) return;
    if (lsw1_shop_active) lsw1_shop_leave();  /* never left open across a load */
    if (diner_rec) { *(volatile u32 *)(diner_rec + 0x1c) = 0; diner_rec = 0; }   /* stock area 59: no callback */
    if (*(volatile s32 *)(area + 0x11c) != AREA_DINER || !fr_on() || bh_on()) return;
    rec = *(u8 *volatile *)(area + 0x12c);
    if (!rec) return;
    pad_find(area);
    GAMED1_shopcam_a = 0; GAMED1_shopcam_b = 0;    /* the Cantina's "shop_cam" (0x1e2c4c) is not in this scene */
    GAMED1_shop_rearm = 0;
    *(volatile u32 *)(rec + 0x1c) = (u32)lsw1_diner_tick;
    diner_rec = rec;
}

/* D2: hook 0x0010d478 (entry of the shop-exit routine), displaced `addiu sp,sp,-0x20 ; ori a0,zero,1`. */
void lsw1_shop_exit_hook(u32 *regs)
{
    (void)regs;
    if (lsw1_shop_active) lsw1_shop_leave();
}

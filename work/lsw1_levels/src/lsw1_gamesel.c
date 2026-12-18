/* lsw1_gamesel.c - game select on the title screen (issue #138).
 *
 * After New Game or Load Game the title screen shows the two games' logos side by side, LSW1 on the left and LSW II on
 * the right, the selected one bright and slightly larger, the other dimmed, each with its name below (texts 814
 * "LEGO Star Wars", and "LEGO Star Wars II", which is the same in all five game languages: text 20 held it, but #139
 * makes 20 the save title "LEGO Star Wars I+II"). Left/right (or up/down) choose, confirm starts the game in its hub:
 * LSW1 in Dexter's Diner (area 59, the first area loaded: lsw1_flow_start_diner turns free play on as the Cantina's pause entry
 * does and loads it with LSW1's new-game pair Qui-Gon and Obi-Wan, #155), LSW II in the Mos Eisley Cantina (area 0xb0, the stock way).
 * Back returns to the New Game / Load Game list, with what the commit set for the hub put back (#175: Load's commit
 * dims the list and the title logo to 0, GAMEGS_menu_bright; both set the hub entry, New Game its start flag and timer).
 * Highlighted first: LSW1 after New Game; after Load Game the game that save was last in (LSW1_LAST_GAME_LSW2, kept in
 * the LSW1 save block and set by lsw1_flow.c at every hub change).
 *
 * Title screen (area 194 "titles", menu 2 on top, see game_syms_gamesel.txt):
 *   - menu 2 update (word 0x24a6b4): the stock update runs until it commits (New Game 0x10f418 / Load 0x10ef98: next
 *     area = 0xb0); that commit is taken back (next area -1) and the chooser opens. While it is open the stock update
 *     never runs: the chooser reads the confirm / back words the menu framework sets (menu +0x68 / +0x6c) and the pads.
 *   - menu 2 draw (word 0x24a6b0): while choosing the stock rows are drawn with the menu alpha at 0 (the framework keeps
 *     its row count), and the two names are drawn under the logos.
 *   - area 194 init (record +0x14 of lsw1_area_table, the blob's copy of the area table, set by lsw1_gs_boot): after
 *     the stock init (special "title" of the area's scene) the two logo scenes are loaded into the area's pool: stuff\lsw1\gamesel_lsw1[_lang].psc (LSW2's titles scene with LSW1's logo) and
 *     stuff\lsw1\gamesel_lsw2[_lang].psc (LSW2's own titles scene), made at install time from the player's discs
 *     (lsw1_install.py, LSW1-PSP/tools/title.py). Both are freed (0x306a4) when the title is left (lsw1_flow.c commit
 *     hook -> lsw1_gs_leave). A scene that does not load leaves only its name, drawn larger in its place.
 *   - area 194 draw (record +0x24): the stock title logo with its fade times (1 - chooser fade), so it is hidden while
 *     choosing; then the two logos with the engine's own special draw (0x2f824), the title's matrix scaled and moved.
 * Nothing runs outside the title area. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_save.h"

extern void GAMEGS_menu2_update(u8 *menu);              /* 0x10ef58 */
extern void GAMEGS_menu2_draw(u8 *menu);                /* 0x10c194 */
extern char GAMEGS_title_init[], GAMEGS_title_draw[], GAMEGS_find_special[], GAMEGS_special_matrix[];
extern char GAMEGS_draw_special[], GAMEGS_scene_load[], GAMEGS_scene_free[], GAMEGS_text_draw[];
extern volatile float GAMEGS_title_fade;                 /* 0x25e030 */
extern volatile s32 GAMEGS_menu_alpha;                   /* 0x25b9d4 */
extern volatile s32 GAMEGS_load_done;                    /* 0x25b994 */
extern volatile s32 GAMEGS_newgame_a, GAMEGS_newgame_b;  /* 0x25c288 / 0x25c28c */
extern volatile float GAMEGS_menu_bright;                /* 0x25df94: menu 2 and the title logo (Load's commit sets 0) */
extern volatile s32 GAMEGS_hub_entry;                    /* 0x25c10c: set 2 by both commits, read by the next level's start */
extern volatile s32 GAMEGS_newgame_flag;                 /* 0x25c280: New Game's commit sets 1, levels clear it */
extern volatile float GAMEGS_newgame_time;               /* 0x25c284: its timer, set 0 by the commit */
extern volatile s32 GAMEGS_lang;                         /* 0x25c988 */
extern volatile s32 GAMEMC_menu_depth;                   /* 0x25b988 (lsw1_memcard.c) */
extern volatile u32 GAMEGS_pads[];                       /* 0x36d080 */
extern s32  GAMEGS_sfx_id(const char *name);             /* 0x9bf08 */
extern volatile s32 GAME_next_level;                     /* 0x25c420 */
extern u8 *volatile GAME_cur_area;                       /* 0x25c4a0 (+0x11c area id) */
extern volatile float GAME_dt;                           /* 0x25de28 */
extern u32 GAMEC_text_ptrs[];                            /* 0x36ef68 text id -> string */
int  bh_on(void);
void lsw1_flow_start_diner(void);                        /* lsw1_flow.c */

#define AREA_TITLES  194
#define AREA_CANTINA 0xb0
#define TXT_LSW1     814                                 /* "LEGO Star Wars" */
#define LSW2_NAME    "LEGO Star Wars II"                 /* not text 20: #139 makes that the save title "...I+II" */
#define NOINL __attribute__((noinline))

/* Layout, in the title's own world units (its matrix row 3 = position; x across the screen). Tests may write these. */
volatile float lsw1_gs_tune[8] = {
    0.56f,      /* 0 logo scale (1 = the title's size) */
    0.235f,     /* 1 x offset of each logo from the centre */
    -0.05f,     /* 2 y offset (+ = up; 0.01 = about 4.7 lines): logos centred at about line 110 */
    0.08f,      /* 3 extra scale of the selected logo */
    0.38f,      /* 4 alpha of the other logo */
    -0.35f,     /* 5 label y (text units: -1 bottom .. 1 top; 0.01 = about 1.4 lines): labels at about line 186 */
    0.51f,      /* 6 label x offset (text units) */
    0.62f,      /* 7 label size */
};

volatile s32 lsw1_gs_state;          /* 0 closed, 1 choosing, 2 chosen (leaving the title), 3 chosen, autosave notice open (#88); read by tests */
static s32 gs_notice_depth;           /* state 3: the menu depth the notice returns to */
s32 lsw1_mc_notice_open(int lsw1);    /* lsw1_memcard.c (#88) */
void lsw1_mc_title_left(void);
volatile s32 lsw1_gs_sel;            /* 0 LSW1 (left), 1 LSW II (right) */
static float gs_fade, gs_t, gs_focus[2];
static s32 gs_cursor;                /* menu 2's row when the chooser opened (kept while choosing) */
static float gs_bright, gs_ng_time;  /* #175: what the commit sets for the hub, as it was before; put back by Back */
static s32 gs_entry, gs_ng_flag;
static u32 gs_scene[2];
static u32 gs_spec[2][4] __attribute__((aligned(16)));
volatile s32 lsw1_gs_logos;          /* bit k: logo k loaded (tests) */
static float gs_m[2][16] __attribute__((aligned(16)));   /* one per logo: the draw may keep the pointer until the frame is drawn */

static int in_title(void)
{
    u8 *a = GAME_cur_area;
    return a && *(volatile s32 *)(a + 0x11c) == AREA_TITLES && !bh_on();
}

static NOINL u32 call3(void *fn, u32 a0, u32 a1, u32 a2, u32 a3)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = a0; a.i[1] = a1; a.i[2] = a2; a.i[3] = a3;
    bh_call(fn, &a, &r);
    return r.v0;
}

static float approach(float v, float t, float rate)
{
    float d = rate * GAME_dt;
    if (v < t) { v += d; if (v > t) v = t; }
    else if (v > t) { v -= d; if (v < t) v = t; }
    return v;
}

/* ---------------------------------------------------------------- scenes */
static const char *const lang_sfx[] = { "", "", "_french", "_spanish", "_german", "_italian" };

static char *put_str(char *d, const char *s) { while (*s) *d++ = *s++; *d = 0; return d; }

static u32 load_logo(u8 *area, int k, const char *sfx)
{
    char path[64], *p;
    volatile u32 *cur = (volatile u32 *)(area + 0x104);
    p = put_str(path, "stuff\\lsw1\\gamesel_lsw");
    p = put_str(p, k ? "2" : "1");
    p = put_str(p, sfx);
    put_str(p, ".gsc");
    *cur = (*cur + 15) & ~15u;
    return call3((void *)GAMEGS_scene_load, (u32)cur, *(volatile u32 *)(area + 0x108), (u32)path, 0);
}

void lsw1_gs_leave(void)                 /* the title is being left (lsw1_flow.c commit hook): free the logo scenes */
{
    int k;
    for (k = 0; k < 2; k++) {
        if (gs_scene[k]) call3((void *)GAMEGS_scene_free, gs_scene[k], 0, 0, 0);
        gs_scene[k] = 0; gs_spec[k][2] = 0;
    }
    lsw1_gs_logos = 0; lsw1_gs_state = 0; gs_fade = 0.0f;
    lsw1_mc_title_left();
}

/* area 194 init (area): lsw1_area_table record 194 +0x14 */
void lsw1_gs_title_init(u8 *area)
{
    s32 lang = GAMEGS_lang; int k;
    call3((void *)GAMEGS_title_init, (u32)area, 0, 0, 0);
    lsw1_gs_state = 0; gs_fade = 0.0f; lsw1_gs_logos = 0;
    if (!area || bh_on()) return;
    for (k = 0; k < 2; k++) {
        u32 sc;
        gs_scene[k] = 0; gs_spec[k][0] = gs_spec[k][1] = gs_spec[k][2] = gs_spec[k][3] = 0;
        if (*(volatile u32 *)(area + 0x108) - *(volatile u32 *)(area + 0x104) < 0x100000) continue;   /* room: 2 x 0x41000 */
        sc = (lang >= 2 && lang <= 5) ? load_logo(area, k, lang_sfx[lang]) : 0;
        if (!sc) sc = load_logo(area, k, "");
        if (!sc) continue;
        gs_scene[k] = sc;
        call3((void *)GAMEGS_find_special, sc, (u32)gs_spec[k], (u32)"title", 1);
        if (gs_spec[k][2]) lsw1_gs_logos |= 1 << k;
    }
}

static NOINL void draw_logo(int k)
{
    const volatile float *t = lsw1_gs_tune;
    float f = gs_focus[k], s = t[0] * (1.0f + t[3] * f), a = gs_fade * (t[4] + (1.0f - t[4]) * f);
    const float *m; int i;
    bh_args A = BH_ARGS0; bh_ret r;
    if (!(lsw1_gs_logos & (1 << k)) || a <= 0.0f) return;
    m = (const float *)call3((void *)GAMEGS_special_matrix, (u32)gs_spec[k], 0, 0, 0);
    if (!m) return;
    for (i = 0; i < 16; i++) gs_m[k][i] = m[i];
    for (i = 0; i < 12; i++) if ((i & 3) != 3) gs_m[k][i] *= s;
    gs_m[k][12] += k ? t[1] : -t[1];
    gs_m[k][13] += t[2];
    A.i[0] = (u32)gs_spec[k]; A.i[1] = (u32)gs_m[k]; A.f[0] = a;
    bh_call((void *)GAMEGS_draw_special, &A, &r);
}

/* area 194 draw: record 194 +0x24 */
void lsw1_gs_title_draw(u32 a0, u32 a1, u32 a2, u32 a3)
{
    float fade = GAMEGS_title_fade;
    if (lsw1_gs_state == 3 && in_title()) return;    /* #88: the chosen game's autosave notice is shown on black */
    if (gs_fade > 0.0f) GAMEGS_title_fade = fade * (1.0f - gs_fade);
    call3((void *)GAMEGS_title_draw, a0, a1, a2, a3);
    GAMEGS_title_fade = fade;
    if (gs_fade > 0.0f && in_title()) { draw_logo(0); draw_logo(1); }
}

extern unsigned char lsw1_area_table[];                  /* gen_lsw1_tables.py: the area table (0x80 per record) */
void lsw1_gs_boot(void)                                  /* once at boot (lsw1_flow.c lsw1_levels_boot) */
{
    volatile u32 *rec = (volatile u32 *)(lsw1_area_table + AREA_TITLES * 0x80);
    if (rec[5] == (u32)GAMEGS_title_init) rec[5] = (u32)lsw1_gs_title_init;
    if (rec[9] == (u32)GAMEGS_title_draw) rec[9] = (u32)lsw1_gs_title_draw;
}

/* ---------------------------------------------------------------- menu 2 */
static NOINL void label(int k, int alpha)
{
    const volatile float *t = lsw1_gs_tune;
    const char *s = k ? LSW2_NAME : (const char *)GAMEC_text_ptrs[TXT_LSW1];
    float f = gs_focus[k], sc = t[7] * ((lsw1_gs_logos & (1 << k)) ? 1.0f : 1.6f);
    bh_args A = BH_ARGS0; bh_ret r;
    if (!s) s = "LEGO Star Wars";
    A.f[0] = k ? t[6] : -t[6]; A.f[1] = (lsw1_gs_logos & (1 << k)) ? t[5] : 0.0f; A.f[2] = 1.0f; A.f[3] = sc; A.f[4] = sc;
    A.i[0] = (u32)s; A.i[1] = 0;
    A.i[2] = (u32)(int)(128.0f + 127.0f * f); A.i[3] = (u32)(int)(128.0f + 63.0f * f); A.i[4] = (u32)(int)(128.0f - 128.0f * f);
    A.i[5] = (u32)(alpha & 0xff);
    bh_call((void *)GAMEGS_text_draw, &A, &r);
}

/* word 0x24a6b0: menu 2 draw (menu) */
void lsw1_gs_menu_draw(u8 *menu)
{
    s32 alpha = GAMEGS_menu_alpha, row;
    if (!lsw1_gs_state && gs_fade <= 0.0f) { GAMEGS_menu2_draw(menu); return; }
    row = (s32)((float)alpha * (1.0f - gs_fade));
    GAMEGS_menu_alpha = row;
    GAMEGS_menu2_draw(menu);
    GAMEGS_menu_alpha = alpha;
    if (!in_title() || lsw1_gs_state == 3) return;     /* #88: no names under the notice */
    row = (s32)(128.0f * gs_fade);
    label(0, (s32)(row * (lsw1_gs_tune[4] + (1.0f - lsw1_gs_tune[4]) * gs_focus[0])));
    label(1, (s32)(row * (lsw1_gs_tune[4] + (1.0f - lsw1_gs_tune[4]) * gs_focus[1])));
}

static void sfx(u8 *menu, const char *name) { *(volatile s32 *)(menu + 0x50) = GAMEGS_sfx_id(name); }

static void gs_start(s32 sel)        /* into the chosen game's hub */
{
    if (sel) GAME_next_level = AREA_CANTINA;
    else lsw1_flow_start_diner();
}

/* word 0x24a6b4: menu 2 update (menu) */
void lsw1_gs_menu_update(u8 *menu)
{
    int k;
    if (lsw1_gs_state == 3) {                         /* #88: the autosave notice of the chosen game is closed */
        if (GAMEMC_menu_depth > gs_notice_depth) return;
        lsw1_gs_state = 2; gs_start(lsw1_gs_sel);
        return;
    }
    if (lsw1_gs_state == 0) {
        s32 before = GAME_next_level, was_load = GAMEGS_load_done != 0, entry = GAMEGS_hub_entry, ng_flag = GAMEGS_newgame_flag;
        float bright = GAMEGS_menu_bright, ng_time = GAMEGS_newgame_time;
        gs_fade = approach(gs_fade, 0.0f, 4.0f);
        GAMEGS_menu2_update(menu);
        if (before == -1 && GAME_next_level == AREA_CANTINA && in_title()) {
            GAME_next_level = -1;                     /* New Game / Load Game done: choose the game first */
            lsw1_gs_state = 1; gs_t = 0.0f;
            lsw1_gs_sel = (was_load && (lsw1_save_shop[1] & LSW1_LAST_GAME_LSW2)) ? 1 : 0;
            gs_focus[0] = lsw1_gs_sel == 0; gs_focus[1] = lsw1_gs_sel == 1;
            gs_cursor = *(volatile s32 *)(menu + 0x34);
            gs_bright = bright; gs_entry = entry; gs_ng_flag = ng_flag; gs_ng_time = ng_time;
        }
        return;
    }
    gs_t += GAME_dt;
    gs_fade = approach(gs_fade, 1.0f, 4.0f);
    for (k = 0; k < 2; k++) gs_focus[k] = approach(gs_focus[k], lsw1_gs_sel == k ? 1.0f : 0.0f, 6.0f);
    *(volatile s32 *)(menu + 0x34) = gs_cursor;      /* the list row stays where it was (framework up/down) */
    if (lsw1_gs_state != 1 || gs_t < 0.3f) return;
    {
        u32 w = GAMEGS_pads[2] | GAMEGS_pads[4];      /* pad 0: +8 pressed, +0x10 repeat */
        s32 sel = lsw1_gs_sel;
        if (*(volatile s32 *)(menu + 0x68)) {
            sfx(menu, "MenuSelect");
            lsw1_gs_state = 2;
            GAMEGS_newgame_b = 0;                    /* as Back does (the stock update zeroes it before use anyway) */
            if (sel) lsw1_save_shop[1] |= LSW1_LAST_GAME_LSW2;
            else lsw1_save_shop[1] &= ~LSW1_LAST_GAME_LSW2;
            /* #88: the save flow's "Autosave will now use the Memory Stick" notice, held back until now, with the chosen
             * game's icon; the hub loads once it is closed */
            if ((gs_notice_depth = lsw1_mc_notice_open(!sel)) >= 0) { lsw1_gs_state = 3; return; }
            gs_start(sel);
            return;
        }
        if (*(volatile s32 *)(menu + 0x6c)) {
            sfx(menu, "MenuBack");
            lsw1_gs_state = 0;
            GAMEGS_newgame_a = 0; GAMEGS_newgame_b = 0;
            /* #175: the commit is taken back, so is what it set for the hub: Load's commit dims menu 2 and the title logo
             * to 0 (0x10efd4), and only menu 2's opening fades them in again, so the title stayed black; both set the hub
             * entry 2, New Game its start flag (0x10f420..0x10f428), which a Load Game after Back would carry into the hub */
            GAMEGS_menu_bright = gs_bright; GAMEGS_hub_entry = gs_entry;
            GAMEGS_newgame_flag = gs_ng_flag; GAMEGS_newgame_time = gs_ng_time;
            lsw1_mc_title_left();     /* #88: a held notice is dropped (the next New Game / Load Game raises it again if the stock flow asks) */
            return;
        }
        if (w & (4 | 1)) sel = 0;
        else if (w & (8 | 2)) sel = 1;
        if (sel != lsw1_gs_sel) { lsw1_gs_sel = sel; sfx(menu, "MenuMove"); }
    }
}

/* lsw1_grid2.c - the character selection grid in two pages, one per game (a choice of this port, 2026-12-11; not in LSW1 or LSW2).
 *
 * The engine builds one list at start-up (0x127644 -> record 0x24a48c {list, columns, count}) from the port's 126 + 56 grid
 * records: LSW2's characters first, then LSW1's. As one grid it ran off the bottom of the screen. The record now always shows
 * one game's part of that list. Everything that uses the grid (cursor 0x1548d4, drawing 0xffb78 / 0x151080 / 0x1553a0, status
 * screen 0x14b540) reads the list through this record, and what is unlocked is looked up by character number, so no other
 * rule changes. LSW1's page comes first in the Diner and LSW1's levels, LSW2's everywhere else; L / R turns the page.
 * The vehicle list (0x24a498) and the bounty list (0x24a4a4) are left alone. */
#include "bh.h"
#include "chars_lsw1_gen.h"

typedef struct { s16 id; s16 w; u32 x[3]; } grec;               /* a grid record, 0x10 bytes; id -1 ends a list */
typedef struct { grec *list; u8 cols, cols2; u16 count, other; } glist;
extern volatile glist GAMEG_list;       /* 0x24a48c characters */
extern s32 GAMEG_state;                 /* 0x25d788 selection menu: 0 slides in, 1 choose, 2 back, 3 and 4 start */
extern s32 GAMEG_level;                 /* 0x25d798 level the menu is for */
extern s16 GAMEG_ids[2];                /* 0x3839f8 chosen characters */
extern u8  GAMEG_active[2];             /* 0x3839fc player takes part */
extern s32 GAMEG_cursor[2];             /* 0x2c0e48 index in the list */
extern s32 GAMEG_confirm[2];            /* 0x2c0e50 0 = choosing */
extern u8 *volatile GAMEG_pads[];       /* 0x36d080 stride 0x60: pad, +0x78 = buttons just pressed */
extern u8 *GAMEG_list_of(int level);    /* 0x150958 */
extern int GAMEG_button(const char *token, char *out);          /* 0xf41a8: "[TOGGLELEFT]" -> the button's picture */
extern void GAMEO_sfx_name(const char *name, float *pos);       /* 0x9c9fc */
int lsw1_char_usable(int id);           /* chars_lsw1.c, 0 = locked */
int lsw1_twin_of(int id);               /* lsw1_crowd.c: the same character in the other game, -1 = none */
int lsw1_diner_is_now(void); int lsw1_flow_ctx(void);           /* lsw1_flow.c */
void lsw1_put_text(const char *s, volatile float *y, volatile float *size, const float *alpha);     /* lsw1_diner_info.c */

enum { PAD_L = 0x100, PAD_R = 0x200 };
static grec page2[LSW1_GRID_LSW2 + 1];  /* LSW2's part with its own end mark */
static grec *page1; static u16 count1, count2;
s32 lsw1_grid_page = -1;                     /* 0 = LSW2's characters, 1 = LSW1's */
static s32 last[2][2], came[2];         /* cursor left behind on each page; where it arrived on this one */

static int split(void)                  /* once: cut the engine's list in two */
{
    grec *l = GAMEG_list.list; int i, n = GAMEG_list.count;
    if (page1) return 1;
    if ((u32)l < 0x08800000) return 0;
    for (i = 0; i < n && l[i].id < LSW1_CHARS_FIRST; i++) if (i < LSW1_GRID_LSW2) page2[i] = l[i];
    if (i > LSW1_GRID_LSW2 || i == n) return 0;
    page2[i].id = -1; count2 = (u16)i; page1 = l + i; count1 = (u16)(n - i);
    return 1;
}
static void show(int page)
{
    if (!split()) return;
    GAMEG_list.list = page ? page1 : page2; GAMEG_list.count = page ? count1 : count2; lsw1_grid_page = page;
}
static int find(int id)
{
    grec *l = GAMEG_list.list; int i;
    for (i = 0; l[i].id != -1; i++) if (l[i].id == id) return i;
    return -1;
}
static int twin(int id)                 /* the same character in the other game's version */
{
    int i;
    for (i = 0; lsw1_copy_map[i][0] >= 0; i++) {
        if (lsw1_copy_map[i][0] == id) return lsw1_copy_map[i][1];
        if (lsw1_copy_map[i][1] == id) return lsw1_copy_map[i][0];
    }
    return -1;
}
static int first(void)                  /* the first unlocked character of the page */
{
    int i;
    for (i = 0; i < GAMEG_list.count; i++) if (lsw1_char_usable(GAMEG_list.list[i].id)) return i;
    return 0;
}
/* every player who is still choosing points at a character of this page, never at the other player's. back: the cursors that did
 * not move since the last turn return to where they were. A player who has confirmed keeps the choice, on whichever page it is. */
static void settle(int back, const s32 *was)
{
    int p, i;
    for (p = 0; p < 2; p++) {
        if (!GAMEG_active[p] || GAMEG_confirm[p]) continue;
        i = find(GAMEG_ids[p]);
        if (i < 0) {
            if (back && was[p] == came[p]) i = last[lsw1_grid_page][p];
            else { i = find(twin(GAMEG_ids[p])); if (i < 0 || !lsw1_char_usable(GAMEG_list.list[i].id)) i = last[lsw1_grid_page][p]; }
            if (i < 0 || i >= GAMEG_list.count) i = first();
            if (GAMEG_list.list[i].id == GAMEG_ids[p ^ 1]) i = i + 1 < GAMEG_list.count ? i + 1 : i - 1;
            GAMEG_ids[p] = GAMEG_list.list[i].id; GAMEG_cursor[p] = i;
        }
        if (back) came[p] = GAMEG_cursor[p];
    }
}
/* #145: a guest of the Cantina can be unlocked in LSW1 alone. Taken over, or left behind as the computer's partner, he would stand in LSW2's list as
 * one of the two characters, and a partner goes into the level without being asked about (0x150e58, 0x1551b8). So whoever is locked gives way as the menu
 * opens: a partner to his self of the other game, if that one is unlocked, else, and a player who chooses, to an unlocked one of the page. */
static void no_locked(void)
{
    int p, i, t;
    for (p = 0; p < 2; p++) {
        if (GAMEG_ids[p] < 0 || GAMEG_confirm[p] || lsw1_char_usable(GAMEG_ids[p])) continue;
        t = lsw1_twin_of(GAMEG_ids[p]);
        if (!GAMEG_active[p] && t >= 0 && t != GAMEG_ids[p ^ 1] && lsw1_char_usable(t)) { GAMEG_ids[p] = (s16)t; continue; }
        for (i = 0; i < GAMEG_list.count; i++) if (GAMEG_list.list[i].id != GAMEG_ids[p ^ 1] && lsw1_char_usable(GAMEG_list.list[i].id)) break;
        if (i < GAMEG_list.count) { GAMEG_ids[p] = GAMEG_list.list[i].id; GAMEG_cursor[p] = i; }
    }
}
static int ours(void) { return GAMEG_list_of(GAMEG_level) == (u8 *)&GAMEG_list; }

void lsw1_grid_area(void)              /* every area start (lsw1_flow.c): the page a status screen shows */
{
    show(lsw1_diner_is_now() || lsw1_flow_ctx() >= 0);
}
/* wrap 0x0010e818 (jal 0x1548d4, the menu's update), before and after it */
static s32 state_was = -1;
void lsw1_grid_pre(u32 *regs)
{
    s32 was[2]; int p, turn = 0;
    (void)regs;
    if (!ours()) return;
    if (GAMEG_state == 0 && state_was != 0) {                   /* the menu opens */
        last[0][0] = last[0][1] = last[1][0] = last[1][1] = -1; came[0] = came[1] = -1;
        show(lsw1_diner_is_now() || lsw1_flow_ctx() >= 0); settle(0, came); no_locked();
    }
    state_was = GAMEG_state;
    if (GAMEG_state != 1 || lsw1_grid_page < 0) return;
    settle(0, came);                                            /* somebody took a choice on the other page back */
    for (p = 0; p < 2; p++) {
        u8 *pad = GAMEG_pads[p * 0x18];
        if (GAMEG_active[p] && !GAMEG_confirm[p] && pad && (*(volatile u32 *)(pad + 0x78) & (PAD_L | PAD_R))) turn = 1;
    }
    if (!turn) return;
    for (p = 0; p < 2; p++) {
        was[p] = GAMEG_cursor[p];
        if (GAMEG_active[p] && !GAMEG_confirm[p]) last[lsw1_grid_page][p] = was[p];
    }
    show(!lsw1_grid_page); settle(1, was);
    GAMEO_sfx_name("MenuMove", 0);
}
void lsw1_grid_post(u32 *regs)         /* the menu closes: the next one opens anew */
{
    (void)regs;
    if (GAMEG_state != 0 && GAMEG_state != 1) state_was = -1;
}
/* wrap 0x0010e840 (jal 0x1553a0, the menu's drawing): the page's name.
 * The grid is centred on the same line whatever its number of rows (0xffb78: count / columns + 1 rows, columns 20),
 * so a short page starts lower. #118: on such a page (at most 3 rows: LSW1's, 56 = 3 rows) the page's name stands between
 * the grid and the character's name, which may go on on a second line ("Obi-Wan Kenobi (Jedi Master)"). With more rows (LSW II's,
 * 126 = 7 rows) there is room for the character's name only, and the page's name stands over the big picture, higher than the
 * players' own pictures and prompts to its left and right. */
static volatile float title_y_high = 0.88f, title_y_low = -0.17f;
static volatile float title_y, title_size = 0.5f;
static const float title_alpha = 1.0f;
static char title[64];
static char *add(char *d, const char *s) { while (*s) *d++ = *s++; *d = 0; return d; }
void lsw1_grid_draw(u32 *regs)
{
    char l[16], r[16], *d;
    (void)regs;
    if (GAMEG_state != 1 || lsw1_grid_page < 0 || !ours()) return;
    l[0] = r[0] = 0;
    GAMEG_button("[TOGGLERIGHT]", l); GAMEG_button("[TOGGLELEFT]", r);      /* the game's pictures are the other way round */
    d = add(title, l); d = add(d, lsw1_grid_page ? "  LEGO Star Wars  " : "  LEGO Star Wars II  "); add(d, r);
    title_y = GAMEG_list.cols && GAMEG_list.count / GAMEG_list.cols + 1 <= 3 ? title_y_low : title_y_high;
    lsw1_put_text(title, &title_y, &title_size, &title_alpha);
}
/* wrap 0x00155ed0 (jal 0xff92c): the party flies out of the grid when the game starts; those of the other page have no place in
 * it and come from its middle */
void lsw1_grid_from(u32 *regs)
{
    if ((s32)regs[2] == -1 && ours()) regs[2] = GAMEG_list.count / 2;
}

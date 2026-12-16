/* lsw1_diner_info.c - what LSW1 tells the player about its episodes and chapters.
 *
 *  Diner (map area 59): door locks and lights of the episode rooms and chapters, the episode title on an open episode
 *  door, and on an open chapter door its name with "Chapter N" (story not done) or the full Jedi meter (True Jedi) and
 *  the minikit canister with "n/10". LSW1: locks / lights 0x26b688, door state 0x24f008, draw 0x24f9e8 + 0x26bae8.
 *  LSW2 has the same code for its Cantina (0x152798, 0x1569e8, 0x157aac, 0x14f96c) with the same layout values
 *  (gp-0x5f2c..-0x5f14) and helpers, which are called here.
 *
 *  Chapter menu behind the door (screen 0x10): the same information above LSW1's two entries "Story" / "Replay Story" and
 *  "Free Play" (0x268858, 0x268620). LSW2 has "Challenge" there as a third entry and gold bricks.
 *  Podrace, Gunship Cavalry and Battle over Coruscant have the story only (LSW1 chapter flag 1, 0x268620 / 0x26bfb0).
 *
 *  Status screen: the page list of 0x1475cc becomes the one LSW1's 0x262150 makes: no "Level complete / Free Play
 *  unlocked" and gold brick pages (LSW1 has neither); "Episode II / III unlocked..." after Episode I chapter 1,
 *  "Episode N complete..." after the last chapter of an episode, "Episode IV unlocked..." after the 17th True Jedi. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_gen.h"
#include "lsw1_flow_gen.h"
#include "lsw1_diner_info.h"

extern u8  *GAMEA2_obstacle_find(u8 *area, const char *name);
extern int  GAMED1_special_find(u32 scene, u32 *handle, const char *name, int warn);
extern int  GAMED1_cur_screen(void);
extern volatile float GAMED1_dt;
extern void GAMEP_show_special(u32 *h, u32 on);           /* 0x15f78 */
extern char GAMEP_text_fn[], GAMEI_kits[], GAMEI_meter[];  /* 0xc8350, 0x14f7c0, 0x13f444 */
extern float GAMEI_sin(int angle);
extern void GAMEI_obs_close(const char *name, u8 *obs);   /* 0x1884ac */
extern volatile float GAMEI_fade;
extern volatile s32 GAMEI_brick_hint;                     /* 0x25c8ac: show the gold brick hint next */
extern volatile u8 GAMEF1_results[];

u8 *lsw1_rec_any(int level);                              /* lsw1_flow.c: save record (0 unlocked, 1 story, 2 / 3 True Jedi, 5 minikits) */
int lsw1_rec_unlocked(int level);
int lsw1_rec_tj(int level);
int lsw1_rec_all_tj(void);
int lsw1_diner_is_now(void);
extern volatile s32 GAMEI_hub_level, GAMEI_menu_cursor, GAMEI_menu_blink;
extern volatile float GAMEI_menu_y;
extern volatile u8 GAMEI_rgb_idle[], GAMEI_rgb_sel[];

#define OBS_STATE(o) (*(volatile u32 *)((o) + 0x24))      /* 0 closed, 3 closing                         */
#define OBS_FLAGS(o) (*(volatile u8 *)((o) + 0x8b))       /* 2 = does not react to players: locked, or another door is open (LSW1 +0x18 bit 8) */

static u8 *ep_obs[3], *ch_obs[NDOORS];
static s32 ep_cur, ch_cur;                                /* open episode door / chapter door, -1 none   */
static float ep_a, ch_a;                                  /* alpha of their text                         */
static s32 ready;
static u32 ep_shut, ch_shut;                              /* bit per door: locked by the story          */

/* door row name "door_to_E1_03": episode 0..3, chapter 0.. */
int lsw1_door_ep(int i) { return lsw1_doors[i].door[9] - '1'; }
static int door_ch(int i) { return lsw1_doors[i].door[12] - '1'; }
static int door_story(int i) { u8 *r = lsw1_rec_any(lsw1_doors[i].level); return r && r[1]; }

static int ep_open(int ep)
{
    int i;
    for (i = 0; i < NDOORS; i++) if (lsw1_door_ep(i) == ep && lsw1_rec_unlocked(lsw1_doors[i].level)) return 1;
    return 0;
}

/* ------------------------------------------------------------------------------------------ locks and lights */
static void light(u8 *area, const char *name, const char *end, int on)
{
    char b[24]; u32 h[3]; int n = 0;
    while (*name) b[n++] = *name++;
    while (*end) b[n++] = *end++;
    b[n] = 0; h[0] = h[1] = h[2] = 0;
    if (GAMED1_special_find(*(volatile u32 *)(area + 0x144), h, b, 0)) GAMEP_show_special(h, (u32)on);
}
static void lock(u8 *obs, int open) { if (obs) { if (open) OBS_FLAGS(obs) &= (u8)~2; else OBS_FLAGS(obs) |= 2; } }

/* Diner start (lsw1_flow.c, before the players are placed) */
void lsw1_info_start(u8 *area)
{
    char nm[12]; int i, open;
    ep_shut = ch_shut = 0;
    for (i = 0; i < 3; i++) {
        nm[0] = 'e'; nm[1] = 'p'; nm[2] = (char)('1' + i); nm[3] = 0;
        ep_obs[i] = GAMEA2_obstacle_find(area, nm);
        open = ep_open(i);
        lock(ep_obs[i], open); if (!open) ep_shut |= 1u << i;
        if (i > 0) {                                       /* Episode I has no light. The converted scene has LSW2's names:
                                                            * lock_5, lock_6 (LSW1 lock_2, lock_3), lock_4_1.., lock_b */
            nm[0] = 'l'; nm[1] = 'o'; nm[2] = 'c'; nm[3] = 'k'; nm[4] = '_'; nm[5] = (char)('4' + i); nm[6] = 0;
            light(area, nm, "_off", open); light(area, nm, "_on", !open);
        }
    }
    for (i = 0; i < NDOORS; i++) {
        ch_obs[i] = GAMEA2_obstacle_find(area, lsw1_doors[i].door + 8);
        open = lsw1_rec_unlocked(lsw1_doors[i].level);
        lock(ch_obs[i], open); if (!open) ch_shut |= 1u << i;
        nm[0] = 'l'; nm[1] = 'o'; nm[2] = 'c'; nm[3] = 'k'; nm[4] = '_'; nm[5] = lsw1_door_ep(i) == 3 ? 'b' : (char)('4' + lsw1_door_ep(i)); nm[6] = 0;
        if (lsw1_door_ep(i) < 3) { nm[6] = '_'; nm[7] = (char)('1' + door_ch(i)); nm[8] = 0; }
        light(area, nm, "_off", open); light(area, nm, "_on", !open);
    }
    ep_cur = ch_cur = -1; *(volatile s32 *)&ep_a = 0; *(volatile s32 *)&ch_a = 0;
    ready = 1;
}

/* ------------------------------------------------------------------------------------------ door state */
int lsw1_find_open(u8 **o, int n)
{
    int i;
    for (i = 0; i < n; i++) if (o[i] && OBS_STATE(o[i]) != 0 && OBS_STATE(o[i]) != 3) return i;
    return -1;
}
/* one door of a group open: the others stay shut (LSW1 0x24f2ac / 0x24f518); none open: they react again */
void lsw1_hold_others(u8 **o, int n, u32 shut, int hold, int keep)
{
    int i;
    for (i = 0; i < n; i++) {
        if (!o[i]) continue;
        if (!hold) { if (!((shut >> i) & 1)) OBS_FLAGS(o[i]) &= (u8)~2; }
        else if (i != keep) {
            if (OBS_STATE(o[i]) != 0 && OBS_STATE(o[i]) != 3) GAMEI_obs_close(0, o[i]);
            OBS_FLAGS(o[i]) |= 2;
        }
    }
}
static __attribute__((noinline)) void follow(s32 *cur, float *a, int now)
{
    float t, v = *a, d = GAMED1_dt * 2.0f;
    if (v == 0.0f) *cur = now;
    t = (*cur != -1 && *cur == now) ? 1.0f : 0.0f;
    if (v > t) { v -= d; if (v < t) v = t; }
    else if (v < t) { v += d; if (v > t) v = t; }
    *a = v;
}
static __attribute__((noinline)) int shown(const float *a) { return *a > 0.0f; }
__attribute__((noinline)) int lsw1_no_fade(void) { return GAMEI_fade == -0.1f; }

/* every frame in the Diner (lsw1_diner_tick) */
void lsw1_info_tick(void)
{
    int ep, ch, i;
    if (!ready) return;
    ep = lsw1_find_open(ep_obs, 3); ch = lsw1_find_open(ch_obs, NDOORS);
    i = ch_cur != -1 && shown(&ch_a);                       /* a chapter is shown: no episode door at all */
    lsw1_hold_others(ep_obs, 3, ep_shut, i || ep != -1, i ? -1 : ep);
    i = ep != -1 || (ep_cur != -1 && shown(&ep_a));         /* an episode door is open: no chapter door   */
    lsw1_hold_others(ch_obs, NDOORS, ch_shut, i || ch != -1, i ? -1 : ch);
    if (!lsw1_no_fade()) { ep_cur = ch_cur = -1; *(volatile s32 *)&ep_a = 0; *(volatile s32 *)&ch_a = 0; return; }
    follow(&ep_cur, &ep_a, ep);
    if (GAMED1_cur_screen() == -1) follow(&ch_cur, &ch_a, ch);
    else { ep_cur = ch_cur = -1; *(volatile s32 *)&ep_a = 0; *(volatile s32 *)&ch_a = 0; }   /* 0x2538a8 */
}

/* ------------------------------------------------------------------------------------------ draw */
static __attribute__((noinline)) void text_rgb(const char *s, volatile float *y, volatile float *size, const float *alpha, u32 g, u32 b)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)s; a.i[2] = 255; a.i[3] = g; a.i[4] = b; a.i[5] = 1;
    a.f[1] = *y; a.f[2] = 1.0f; a.f[3] = a.f[4] = a.f[5] = *size; a.f[6] = 1.7f;
    a.stk[0] = (u32)(int)(*alpha * 128.0f);
    bh_call(GAMEP_text_fn, &a, &r);
}
void lsw1_put_text(const char *s, volatile float *y, volatile float *size, const float *alpha) { text_rgb(s, y, size, alpha, 191, 0); }
void lsw1_put_pink(const char *s, volatile float *y, volatile float *size, const float *alpha) { text_rgb(s, y, size, alpha, 0, 127); }
static __attribute__((noinline)) int quarter(const float *alpha) { return (int)(*alpha * 16384.0f); }
__attribute__((noinline)) void lsw1_put_meter(const float *alpha, int big)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[2] = GAMEI_sin(quarter(alpha));
    a.f[1] = big ? GAMEI_y2 : GAMEI_y1; a.f[3] = big ? 1.25f : 1.0f; a.i[0] = 100; a.i[1] = 100;
    bh_call(GAMEI_meter, &a, &r);
}
__attribute__((noinline)) void lsw1_put_kits(const float *alpha, int beside, int n, int max)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = beside ? -0.3f : 0.0f; a.f[1] = GAMEI_y1; a.f[2] = *alpha; a.i[0] = (u32)n; a.i[1] = (u32)max;
    bh_call(GAMEI_kits, &a, &r);
}
static const s16 ep_text[4] = { 569, 571, 573, 500 };       /* "Episode I", +1 = its title */

static __attribute__((noinline)) void draw_chapter(int i, const float *alpha)
{
    int lvl = lsw1_doors[i].level, tj;
    const char *name = lsw1_door_ep(i) == 3 ? TEXT(501) : TEXT(*(volatile s16 *)(LSW1_LEVEL_REC(lvl) + 0x18));
    u8 *r = lsw1_rec_any(lvl);
    char b[128];
    if (name) lsw1_put_text(name, &GAMEI_y2, &GAMEI_s2, alpha);
    if (!r || !r[1]) {
        if (lsw1_door_ep(i) == 3) lsw1_put_text(TEXT(500), &GAMEI_y1, &GAMEI_s1, alpha);
        else { GAMEI_sprintf(b, "%s %i", TEXT(60), door_ch(i) + 1); lsw1_put_text(b, &GAMEI_y1, &GAMEI_s1, alpha); }
        return;
    }
    tj = lsw1_rec_tj(lvl);
    if (tj) lsw1_put_meter(alpha, 0);
    if (*(volatile u8 *)(LSW1_LEVEL_REC(lvl) + 0x2e) & 0x10) lsw1_put_kits(alpha, tj, r[5], 10);    /* levels with minikits */
}
void lsw1_info_draw(void)
{
    if (!ready) return;
    if (ep_cur != -1 && shown(&ep_a)) {
        lsw1_put_text(TEXT(ep_text[ep_cur]), &GAMEI_y1, &GAMEI_s1, &ep_a);
        lsw1_put_text(TEXT(ep_text[ep_cur] + 1), &GAMEI_y2, &GAMEI_s2, &ep_a);
    }
    if (ch_cur != -1 && shown(&ch_a)) draw_chapter(ch_cur, &ch_a);
}

/* ------------------------------------------------------------------------------------------ chapter menu */
static s32 menu_row = -1;                                   /* door row of the open menu */
static float menu_y[2];
void lsw1_info_menu(int level)                              /* lsw1_door_hook: the menu opens for this level */
{
    int i;
    menu_row = -1;
    for (i = 0; i < NDOORS; i++) if (lsw1_doors[i].level == level) menu_row = i;
    GAMEI_hub_level = level;                                /* what 0x1569e8 keeps for the Cantina's doors */
}
int lsw1_story_only(int level) { return level == 35 || level == 40 || level == 41; }      /* LSW1 chapter table 0x3667d8 +0x32 bit 0 */
static int menu_on(void) { return menu_row >= 0 && lsw1_diner_is_now() && GAMEI_hub_level == lsw1_doors[menu_row].level; }

/* wraps of `jal 0x14f96c` (f12 alpha, a0 level) and `jal 0x14f5c8` (f12 alpha, a0 = 1: the cursor is live) */
void lsw1_menu_info(u32 *regs)
{
    float a;
    if (!menu_on()) return;
    if (lsw1_story_only(GAMEI_hub_level)) GAMEI_menu_cursor = 0;        /* the menu opens on "Free Play" once the story is done */
    *(u32 *)&a = regs[34 + 12];
    draw_chapter(menu_row, &a);
    regs[W_SKIP] = 1;
}
static __attribute__((noinline)) void menu_lines(int one) { menu_y[0] = GAMEI_menu_y; if (!one) menu_y[0] += 0.1f; menu_y[1] = menu_y[0] - 0.2f; }
static __attribute__((noinline)) u32 menu_alpha(const u32 *bits, int full) { return (u32)(int)(*(const float *)bits * (full ? 128.0f : 32.0f)); }
static void menu_entry(int id, int line, const volatile u8 *rgb, u32 alpha)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = GAMEC_text_ptrs[id]; a.i[2] = rgb[0]; a.i[3] = rgb[1]; a.i[4] = rgb[2]; a.i[5] = 1;
    a.f[1] = menu_y[line]; a.f[2] = 1.0f; a.f[3] = a.f[4] = a.f[5] = 0.7f; a.f[6] = 1.7f;
    a.stk[0] = alpha;
    bh_call(GAMEP_text_fn, &a, &r);
}
void lsw1_menu_entries(u32 *regs)
{
    int done, i, live, one; u32 f12[1]; const volatile u8 *rgb;
    if (!menu_on()) return;
    f12[0] = regs[34 + 12]; live = (int)regs[4]; done = door_story(menu_row);
    one = lsw1_story_only(GAMEI_hub_level); menu_lines(one);
    for (i = 0; i < (one ? 1 : 2); i++) {
        rgb = live && GAMEI_menu_cursor == i ? (GAMEI_menu_blink ? GAMEI_rgb_sel + 0 : GAMEI_rgb_sel + 3) : GAMEI_rgb_idle;
        menu_entry(i ? 824 : done ? 831 : 823, i, rgb, menu_alpha(f12, i == 0 || done));
    }
    regs[W_SKIP] = 1;
}
/* hooks in the menu's input 0x153bd0. 0x153f94 `lbu a0,0x2e(a0)`: levels 29-31 skip to their third entry ("Super Story")
 * when the story is not done; 0x153fdc `addiu a1,a1,1`: cursor down */
static const u8 no_type[0x30];
void lsw1_menu_type(u32 *regs) { if (menu_on()) regs[4] = (u32)no_type; }
void lsw1_menu_down(u32 *regs)
{
    if (!menu_on()) return;
    if (lsw1_story_only(GAMEI_hub_level)) regs[5] = (u32)-1;            /* + 1: stays on the only entry */
    else if (regs[5] >= 1) regs[5] = 0;
}

/* ------------------------------------------------------------------------------------------ status pages */
#define PAGE_TJ 1
#define PAGE_NO_TJ 2
#define PAGE_STUDS 3
#define PAGE_KITS 4
#define PAGE_TWO_LINES 7                                    /* texts 828 + 829 */
#define PAGE_ONE_LINE 8                                     /* text 61         */
#define PAGE_LEVEL 16
#define PAGE_BRICKS 22
#define T_UNLOCK 1060                                       /* "Episode II / III / IV unlocked..."  (text_info.json) */
#define T_COMPLETE 1063                                     /* "Episode I / II / III complete..."                    */

static s32 was_story, was_tj, was_all, was_hint;
static u8  page_text[32];                                   /* T_UNLOCK-based text of a one-line page, 0 = stock */
static s32 pages_on;

extern volatile s16 GAMESM_unlocks[];                       /* 0x2c0948 the unlock page's characters, -1 ends */
int lsw1_chars_new(int k);                                   /* chars_lsw1.c */
#define PAGE_UNLOCK 5                                       /* a character flies to the grid; 6 fades the grid out    */
#define PAGE_UNLOCK_END 6

void lsw1_pages_pre(int level)                              /* before 0x1475cc */
{
    u8 *r = lsw1_rec_any(level);
    pages_on = 0;
    was_story = r && r[1]; was_tj = lsw1_rec_tj(level); was_all = lsw1_rec_all_tj(); was_hint = GAMEI_brick_hint;
}
static int ep_complete(int ep)
{
    int i;
    for (i = 0; i < NDOORS; i++) if (lsw1_door_ep(i) == ep && !door_story(i)) return 0;
    return 1;
}
void lsw1_pages_post(int level)                             /* after it and our own bookkeeping */
{
    u8 old[32], n = 0, i, p, unl = 0; int row, newstory, newtj, bonus, k, id;
    volatile u8 *list = GAMEF1_results + 0xb4, *arg = GAMEF1_results + 0xd4;
    u8 cnt = GAMEF1_results[0x99];
    GAMESM_unlocks[0] = -1;                                 /* never LSW2's list from an LSW1 win: case 5 skips a page with none */
    if ((s8)GAMEF1_results[0xf4] != level || cnt == 0 || cnt > 24) return;
    for (row = 0; row < NDOORS; row++) if (lsw1_doors[row].level == level) break;
    newstory = !GAMEF1_results[0x94] && !was_story;
    newtj = !was_tj && lsw1_rec_tj(level);
    bonus = newtj && !was_all && lsw1_rec_all_tj();
    for (i = 0; i < cnt; i++) old[i] = list[i];
    /* #92: the unlock page shows the characters this story win unlocked (LSW1 own ids, lsw1_flow.c), which the LSW1 page of
     * the grid holds, as LSW1's results do. 0x1475cc's own list is LSW2's rule (the party's LSW2 ids): their slots are on
     * the other page, so the icon had nowhere to fly, and LSW1 never unlocks them. */
    for (k = 0; (id = lsw1_chars_new(k)) >= 0 && k < 7; k++) GAMESM_unlocks[k] = (s16)id;
    GAMESM_unlocks[k] = -1;
    for (i = 0; i < 32; i++) page_text[i] = 0;
    if (newstory && level == lsw1_first_story_level) list[n++] = PAGE_TWO_LINES;
    if (newstory && row < NDOORS && lsw1_door_ep(row) < 3 && ep_complete(lsw1_door_ep(row))) {
        page_text[n] = (u8)(T_COMPLETE - T_UNLOCK + lsw1_door_ep(row) + 1); list[n++] = PAGE_ONE_LINE;
    }
    for (i = 0; i < cnt; i++) {
        p = old[i];
        if (p == PAGE_LEVEL || p == PAGE_BRICKS || p == PAGE_TWO_LINES || p == PAGE_UNLOCK || p == PAGE_UNLOCK_END) continue;
        if (k && !unl && p != PAGE_ONE_LINE && !(p >= 0xd && p <= 0xf) && p != 0x15) {   /* after the text pages, as 0x1475cc: 0xd..0xf, 7, 0x15, 5, 6 */
            list[n++] = PAGE_UNLOCK; list[n++] = PAGE_UNLOCK_END; unl = 1;
        }
        if (p == PAGE_STUDS && newtj) {                     /* the True Jedi page; 0x1475cc leaves it out for levels 29-31 */
            if (n == 0 || list[n - 1] != PAGE_TJ) list[n++] = PAGE_TJ;
            if (bonus) { page_text[n] = 2 + 1; list[n++] = PAGE_ONE_LINE; }
        }
        list[n++] = p;
    }
    if (k && !unl) { list[n++] = PAGE_UNLOCK; list[n++] = PAGE_UNLOCK_END; }
    list[n] = 0xff;
    for (i = 0; i < n; i++) arg[i] = 0;                     /* 1 = a gold brick is drawn on the page */
    GAMEF1_results[0x99] = n;
    GAMEI_brick_hint = was_hint;
    pages_on = 1;
}
/* wraps of the text draws of page 7 (two) and page 8 */
static void swap(u32 *regs, int id)
{
    if (pages_on && GAMEC_text_ptrs[id]) regs[4] = GAMEC_text_ptrs[id];
}
void lsw1_page7a(u32 *regs) { swap(regs, T_UNLOCK); }
void lsw1_page7b(u32 *regs) { swap(regs, T_UNLOCK + 1); }
void lsw1_page8(u32 *regs)
{
    u8 k = page_text[GAMEF1_results[0x9a] & 31];
    if (k) swap(regs, T_UNLOCK + k - 1);
}

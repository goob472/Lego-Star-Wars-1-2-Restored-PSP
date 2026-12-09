/* bh_menu.c - Bounty Hunter mission-select menu (hub BH room), LEGO Star Wars II PSP (ULUS10155).
 * Ported from work\bh_map\draft_menu.c / spec_menu.md. Plain C, no libc, no gp data.
 *
 * Hooks (see hooks_menu.txt):
 *   H1 jal 0x00156f40 -> bh_menu_tick      (hub area callback 001569e8: opens the menu on terrain type 0x14)
 *   H2 jal 0x000c2600 -> bh_menu_register  (000c2534: appends menu id 0x18 to the runtime menu table)
 *   H3 hook 0x0018bb00 bh_menu_door        (0018b1f4: keeps obstacle "bounty" closed until all hunters unlocked)
 */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"
#include "bh_chars.h"

/* ---------------------------------------------------------------- game symbols (game_syms_menu.txt) */
extern volatile float GAME_dt;                 /* 0x0025de28 frame dt                                 */
extern volatile s32   GAME_next_level;         /* 0x0025c420 pending level id (named in game_syms_flow.txt) */
extern volatile s32   GAME_freeplay;           /* 0x0025c330 (game_syms_flow.txt)                      */
extern volatile s32   GAME_mode_b;             /* 0x0025c334                                          */
extern volatile u32   GAME_players[8];         /* 0x002498dc player object pointers (game_syms_winlose.txt) */
extern volatile u32   GAME_select_mask;        /* 0x0025de88 (runtime value)                           */
extern volatile u32   GAME_back_mask;          /* 0x0025de8c (runtime value)                           */
extern volatile u32   GAME_pads[];             /* 0x0036d080 pad array, 0x60 bytes (24 words) per pad  */
extern volatile s16   GAME_slot_char[2];       /* 0x003839f8 per-player char icon id                   */
extern volatile u8    GAME_slot_active[2];     /* 0x003839fc                                          */
extern volatile u8    GAME_slot_ready[2];      /* 0x00383a00                                          */
extern volatile s32   GAME_dim_flag;           /* 0x0025de24                                          */
extern volatile s32   GAME_menu_creating;      /* 0x0025b984 1 while draw cb runs for item counting    */
extern volatile s32   GAME_menu_depth;         /* 0x0025b988                                          */
extern volatile s32   GAME_menu_count;         /* 0x0025b990 entries in the runtime table              */
extern volatile float GAME_menu_fade;          /* 0x0025b9d0 0..1                                     */
extern volatile s32   GAME_menu_alpha;         /* 0x0025b9d4 0..128                                   */
extern volatile u8    GAME_menu_stack[];       /* 0x0034aac0 stack, 0xe4 bytes per menu                */
extern volatile u8    GAME_menu_table[];       /* 0x002430b8 runtime menu table, 0x1c per entry, cap 100 */
extern const char    *GAME_text_table[];       /* 0x0036ef68 text id -> char* (game_syms_gates.txt)     */
extern volatile u32   GAME_hub_gates[4];       /* 0x00387e80 hub gate obstacle ptrs, [3] = "bounty"    */

void GAME_sound(const char *name, int zero);   /* 0x0009c9fc */
void GAME_menu_push(int id, int a, int b);     /* 0x000c2738 */
int  GAME_cur_screen(void);                    /* 0x0010ac38 top menu id, -1 = none (game_syms_winlose.txt) */
int  GAME_item_menu_top(void);                 /* 0x000c639c */
void GAME_menu_save_cur(void *entry);          /* 0x000c26d0 */
void GAME_menu_clear(void);                    /* 0x000c268c */
void GAME_ui_enter(void);                      /* 0x0014ed50 */
void GAME_ui_leave(void);                      /* 0x00140d20 */
int  GAME_char_unlocked(int id);               /* 0x000ff7a0 */
/* float-argument game functions: called through bh_call() (PSP EABI), addresses only */
void GAME_approach(void);                      /* 0x00132688 float(float cur,float tgt,float rate)    */
void GAME_text_draw(void);                     /* 0x000c8350 text                                     */
void GAME_hud_char_icon(void);                 /* 0x0013eb5c portrait/icon (game_syms_hud.txt), EABI    */
void GAME_hud_icon(void);                      /* 0x0014ee14 spinning HUD icon                        */
void GAME_prompts(void);                       /* 0x001428fc button prompts                           */

/* ---------------------------------------------------------------- calls with float args (PSP EABI)
 * The game passes floats in $f12.. and ints in $a0..$t3 independently; the module is o32, so every game call with
 * float args goes through bh_call() (tools\rt\bh_abi.h): A.i[k] -> a0..a3,t0..t3, A.f[k] -> $f12+k, A.stk[k] -> 0(sp)+4k. */
#define NOINL __attribute__((noinline))

/* Argument scratch (static: no memset, no stack struct; single threaded, not re-entrant). Entries a call does not
 * set keep stale values, which the callee ignores. */
static bh_args A;
static bh_ret  R;

static NOINL float g_approach(float cur, float tgt, float rate)
{
    A.f[0] = cur; A.f[1] = tgt; A.f[2] = rate;
    bh_call((void *)GAME_approach, &A, &R);
    return R.f0;
}

/* text: (x,y,z,sx,sy,sz,size, str,0,r,g,b,1,0,0, alpha[stack]) */
static NOINL void g_text(float x, float y, float z, float sc, float size, const char *s,
                         int r, int g, int b, int alpha)
{
    A.f[0] = x; A.f[1] = y; A.f[2] = z; A.f[3] = sc; A.f[4] = sc; A.f[5] = sc; A.f[6] = size;
    A.i[0] = (u32)s; A.i[1] = 0; A.i[2] = (u32)r; A.i[3] = (u32)g; A.i[4] = (u32)b;
    A.i[5] = 1; A.i[6] = 0; A.i[7] = 0;
    A.stk[0] = (u32)alpha;
    bh_call((void *)GAME_text_draw, &A, &R);
}

/* portrait/icon: (x,y,z,scale,a,b, id,sprite,1) */
static NOINL void g_icon(float x, float y, float z, float scale, float a, float b, int id, int sprite)
{
    A.f[0] = x; A.f[1] = y; A.f[2] = z; A.f[3] = scale; A.f[4] = a; A.f[5] = b;
    A.i[0] = (u32)id; A.i[1] = (u32)sprite; A.i[2] = 1;
    bh_call((void *)GAME_hud_char_icon, &A, &R);
}

/* spinning HUD icon: (x,y,alpha, idx,-1,-1) */
static NOINL void g_hud_icon(float x, float y, float alpha, int idx)
{
    A.f[0] = x; A.f[1] = y; A.f[2] = alpha;
    A.i[0] = (u32)idx; A.i[1] = (u32)-1; A.i[2] = (u32)-1;
    bh_call((void *)GAME_hud_icon, &A, &R);
}

/* prompts: (1.0,1.0, act0,a0,-1,b0,-1, act1,a1,-1,b1,-1): 8 ints in regs + 2 on stack */
static NOINL void g_prompts(int act0, int a0, int b0, int act1, int a1, int b1)
{
    A.f[0] = 1.0f; A.f[1] = 1.0f;
    A.i[0] = (u32)act0; A.i[1] = (u32)a0; A.i[2] = (u32)-1; A.i[3] = (u32)b0; A.i[4] = (u32)-1;
    A.i[5] = (u32)act1; A.i[6] = (u32)a1; A.i[7] = (u32)-1;
    A.stk[0] = (u32)b1; A.stk[1] = (u32)-1;
    bh_call((void *)GAME_prompts, &A, &R);
}

/* ---------------------------------------------------------------- constants and state */
#define BH_MENU_ID  0x18            /* free id: table has 0x00..0x17 */
#define BH_N        BH_COUNT
#define PAD_LEFT    4u
#define PAD_RIGHT   8u
#define PAD_W(i, k) (GAME_pads[(i) * 24 + (k)])   /* 0x60 bytes per pad; w2 = +8, w4 = +0x10 */

#define K_GAP      0.035f
#define K_STEP     0.12f
#define K_SZ_OFF   0.125f
#define K_SZ_ON    0.2f
#define K_ICON_Y  (-0.725f)
#define K_NAME_Y  (-0.525f)
#define K_TXT_SC   0.625f
#define K_TITLE_Y  0.525f
#define K_ARROW_X  0.775f
#define K_ARROW_Y  0.745f
#define K_ARROW_SC 0.16f
#define K_DONE_Y  (-0.495f)

/* Integrator decision: never lock the BH door (the hunter pool is not known in the hub). 0 = H3 handler does nothing. */
#define BH_DOOR_LOCK 0

static int   bh_menu_sel;              /* remembered between openings (PS2 DAT_003f8560) */
static volatile float bh_menu_fadei;            /* "completed" icon fade (PS2 DAT_005f5540) */
static volatile float bh_menu_focus[BH_N];
static volatile float bh_menu_x[BH_N];
static volatile float bh_menu_tx[BH_N];
static u8    bh_trig_flag;             /* re-open lock (PS2 DAT_005bd5fb) */
static volatile float bh_trig_timer;            /* 0.6 s after a cancel (PS2 DAT_005bcbcc) */

static const char s_MenuSelect[] = "MenuSelect";
static const char s_MenuBack[]   = "MenuBack";
static const char s_MenuMove[]   = "MenuMove";

#if BH_DOOR_LOCK
/* PS2 FUN_0036dd38: every bounty-hunter character unlocked (empty pool = 1 as on PS2). */
static int bh_all_unlocked(void)
{
    int i;
    for (i = 0; i < bh_pool_n; i++)
        if (GAME_char_unlocked(bh_pool[i]) == 0) return 0;
    return 1;
}
#endif

/* No float may stay live across a game call: the compiler would spill it with sdc1/ldc1, which Allegrex lacks.
 * So every float computation sits in a small NOINL function whose floats die before its (single) call, and the
 * loops live in integer-only callers. */

/* PS2 FUN_0036cfc0, one entry. x_i = -0.575 + i*0.12 + 0.035*(number of gaps before i). */
static NOINL void bh_menu_layout_one(int i, int snap)
{
    int sel = bh_menu_sel;
    int gaps = (sel == 0) ? 1 : 0;                       /* the i==0 && sel==0 pre-gap shifts every entry */
    float tx;
    if (sel >= 1 && sel - 1 < i) gaps++;                 /* gap after entry sel-1 */
    if (sel < 9 && sel < i) gaps++;                      /* gap after entry sel */
    tx = -(K_STEP * 4.5f) - K_GAP + (float)i * K_STEP + (float)gaps * K_GAP;
    bh_menu_tx[i] = tx;
    if (snap) bh_menu_x[i] = tx;
    else      bh_menu_x[i] = g_approach(bh_menu_x[i], tx, 5.0f);
}

static void bh_menu_layout(int snap)
{
    int i;
    for (i = 0; i < BH_N; i++) bh_menu_layout_one(i, snap);
}

static NOINL void bh_menu_focus_one(int i)
{
    bh_menu_focus[i] = g_approach(bh_menu_focus[i], (i == bh_menu_sel) ? 1.0f : 0.0f, 5.0f);
}

static NOINL void bh_menu_reset_focus(void)
{
    int i;
    bh_menu_fadei = 0.0f;
    for (i = 0; i < BH_N; i++) bh_menu_focus[i] = (i == bh_menu_sel) ? 1.0f : 0.0f;
}

/* menu table slot +4 (PS2 FUN_0036ddb8) */
void bh_menu_init(void *menu)
{
    (void)menu;
    bh_menu_reset_focus();
    bh_menu_layout(1);
}

static NOINL void draw_name(int ai)
{
    g_text(0.0f, K_NAME_Y, 1.0f, K_TXT_SC, 1.7f, GAME_text_table[bh_table[bh_menu_sel].name_txt],
           0xff, 0xbf, 0x00, ai);
}
static NOINL void draw_title(int ai)
{
    g_text(0.0f, K_TITLE_Y, 1.0f, K_TXT_SC, 1.25f, GAME_text_table[345], 0xff, 0xff, 0xff, ai);
}
static NOINL void draw_done(void)
{
    float f = bh_menu_fadei * GAME_menu_fade;
    if (0.0f < f) g_hud_icon(0.0f, K_DONE_Y, f, 499);
}
static NOINL void draw_portrait(int i)
{
    float bright = GAME_menu_fade * (bh_menu_focus[i] * 0.3f + 0.7f);
    float bsel   = (i == bh_menu_sel && GAME_dim_flag != 0) ? bright * 0.7f : bright;
    g_icon(bh_menu_x[i], K_ICON_Y, 0.0f, K_SZ_OFF + (K_SZ_ON - K_SZ_OFF) * bh_menu_focus[i],
           bright, bsel, bh_table[i].target_char, 0x1c9);
}
static NOINL void draw_arrow(int k)
{
    float v = GAME_slot_active[k] ? 1.0f : 0.0f;     /* inactive player: brightness (int)0.25 == 0 */
    g_icon(k ? K_ARROW_X : -K_ARROW_X, K_ARROW_Y, 0.0f, K_ARROW_SC, v, v, GAME_slot_char[k],
           k ? 0x1c5 : 0x1c7);
}

/* menu table slot +8 (PS2 FUN_0036d478) */
void bh_menu_draw(void *menu)
{
    int i, a0, a1, v0[2], v2[2];
    (void)menu;

    if (GAME_menu_creating) return;

    draw_name(GAME_menu_alpha);
    draw_title(GAME_menu_alpha);
    if (bh_is_done(bh_menu_sel)) draw_done();        /* spinning icon 499 above the portraits */
    for (i = 0; i < BH_N; i++) draw_portrait(i);
    draw_arrow(0);
    draw_arrow(1);

    a0 = GAME_slot_active[0]; a1 = GAME_slot_active[1];
    if (!a0 || !a1) {
        v0[0] = v0[1] = 0x2d6;  v2[0] = v2[1] = 0x2c5;
    } else {
        for (i = 0; i < 2; i++) {
            if (GAME_slot_ready[i] == 0) { v0[i] = 0x2d6; v2[i] = 0x2c5; }
            else                         { v0[i] = -1;    v2[i] = 0x2d8; }
        }
    }
    g_prompts(a0, v0[0], v2[0], a1, v0[1], v2[1]);
}

static NOINL void bh_menu_tick_fade(void)
{
    float f = bh_menu_fadei + GAME_dt + GAME_dt;
    bh_menu_fadei = (f > 1.0f) ? 1.0f : f;
}

/* menu table slot +0xc (PS2 FUN_0036d110), every frame while on top */
void bh_menu_update(void *menu)
{
    int i, old = bh_menu_sel;
    int go = 0, back = 0, left = 0, right = 0;
    (void)menu;

    for (i = 0; i < 2; i++) {
        if (GAME_slot_active[i]) {
            u32 w2 = PAD_W(i, 2), w4 = PAD_W(i, 4);
            if (w2 & GAME_select_mask) {
                if (!GAME_slot_active[0] || !GAME_slot_active[1]) go = 1;
                else if (!GAME_slot_ready[i]) {
                    GAME_slot_ready[i] = 1;
                    if (!GAME_slot_ready[0] || !GAME_slot_ready[1]) GAME_sound(s_MenuSelect, 0);
                    else go = 1;
                }
            } else if (w2 & GAME_back_mask) {
                if (!GAME_slot_active[0] || !GAME_slot_active[1]) back = 1;
                else if (!GAME_slot_ready[i]) back = 1;
                else {
                    GAME_slot_ready[i] = 0;
                    if (!GAME_slot_ready[0] && !GAME_slot_ready[1]) back = 1;
                    else GAME_sound(s_MenuBack, 0);
                }
            } else if ((w4 | w2) & PAD_LEFT)  left  = 1;
            else if   ((w4 | w2) & PAD_RIGHT) right = 1;
        }
        if (go || back) break;
    }

    if (go) {
        bh_start(bh_menu_sel);                    /* flag=1 + BH state (bh_core.c) */
        GAME_sound(s_MenuSelect, 0);
        GAME_mode_b = 0;
        GAME_freeplay = 0;
        GAME_next_level = bh_table[bh_menu_sel].level;
    } else if (back) {
        GAME_sound(s_MenuBack, 0);
        bh_trig_flag  = 1;
        bh_trig_timer = 0.6f;
        GAME_menu_save_cur((void *)(GAME_menu_stack + GAME_menu_depth * 0xe4));
        GAME_menu_clear();
    } else if (left) {
        if (bh_menu_sel > 0) bh_menu_sel--;
    } else if (right && bh_menu_sel < 9) {
        bh_menu_sel++;
    }

    if (bh_menu_sel == old) bh_menu_tick_fade();
    else { GAME_sound(s_MenuMove, 0); bh_menu_fadei = 0.0f; }
    for (i = 0; i < BH_N; i++) bh_menu_focus_one(i);
    bh_menu_layout(0);
}

/* ---------------------------------------------------------------- H2: register menu id 0x18
 * `jal` retarget at 0x000c2600 (was `jal 0x000c2268`, an empty varargs log stub, so nothing to chain). */
void bh_menu_register_post(u32 *regs)
{
    int n = GAME_menu_count;
    (void)regs;
    if (n < 100) {
        volatile u32 *e = (volatile u32 *)(GAME_menu_table + n * 0x1c);
        e[0] = BH_MENU_ID;
        e[1] = (u32)bh_menu_init;
        e[2] = (u32)bh_menu_draw;
        e[3] = (u32)bh_menu_update;
        e[4] = 0;
        ((volatile s16 *)e)[10] = -1;     /* +0x14 */
        ((volatile s16 *)e)[11] = -1;     /* +0x16 */
        e[6] = 0;                         /* +0x18 */
        GAME_menu_count = n + 1;
    }
}

/* ---------------------------------------------------------------- H1: open on terrain type 0x14
 * `jal` retarget at 0x00156f40 (was `jal 0x001fb934`, no args); called once per frame from the hub callback. */
void bh_menu_tick_post(u32 *regs)
{
    int i, on = 0;
    (void)regs;                                   /* the displaced call (0x001fb934, no args) already ran */

    for (i = 0; i < 2; i++) {
        volatile u8 *p = (volatile u8 *)GAME_players[i];
        if (p && (*(volatile u32 *)(p + 0x20c) & 0x80)
              && *(volatile s8 *)(p + 0x291) != 0
              && *(volatile s8 *)(p + 0xd7d) == -1
              && *(volatile s8 *)(p + 0x295) == 0x14)
            on = 1;
    }
    if (bh_trig_flag == 0) {
        if (bh_trig_timer > 0.0f) {
            if (GAME_item_menu_top() == 0) bh_trig_timer -= GAME_dt;
        } else if (GAME_cur_screen() == -1 && on
                   /* owner design (2026-12-07): the Bounty Hunter missions unlock only once both Han Solo (28)
                    * and Greedo (165) are unlocked; until then the pad does nothing. */
                   && GAME_char_unlocked(28) && GAME_char_unlocked(165)) {
            GAME_ui_enter();                      /* fills slot arrays, clears ready bytes */
            GAME_menu_push(BH_MENU_ID, -1, -1);
            GAME_ui_leave();
        }
    } else if (!on) {
        bh_trig_flag = 0;
    }
}

/* ---------------------------------------------------------------- H3: door lock
 * `hook` at 0x0018bb00 in 0018b1f4 (a0 = obstacle type byte, s3 = obstacle, fp = level struct,
 * a3 = "locked" flag, s6 = 1). At level 0xb0 the "bounty" obstacle (gate [3]) is flagged locked until
 * every bounty hunter is unlocked (PS2 FUN_002eb740: bVar4 = !FUN_0036dd38()). */
void bh_menu_door(u32 *regs)
{
#if BH_DOOR_LOCK
    u32 s3 = regs[19], fp = regs[30];
    if (s3 && fp && *(volatile s32 *)(fp + 0x11c) == 0xb0 && s3 == GAME_hub_gates[3]
        && !bh_all_unlocked())
        regs[7] = 1;                              /* a3 = 1 (same as `move a3,s6`) */
#else
    (void)regs;
#endif
}

/* NOTES
 * - ABI: float-arg game calls (text, portrait icon, HUD icon, prompts, approach) go through bh_call() (tools\rt).
 *   Callbacks the game calls (init/draw/update, int args only) need no thunk. Floats are never kept live across a call
 *   (all float math is in NOINL leaf-ish helpers) so clang emits no sdc1/ldc1 (Allegrex lacks them); verified with
 *   tools\allegrex_check.py on the object: 0 bad words. Re-check if you edit the float code.
 * - H2: the displaced call 0x000c2268 is an empty variadic stub (jr ra), so the hook does not chain to it.
 * - H1: 0x001fb934 takes no arguments; its return value is unused by the caller.
 * - H3 uses `hook` at 0x0018bb00 (addiu a0,a0,-1 / sltiu a1,a0,8), not the spec's bnel at 0x0018bad0 (branch: cannot
 *   be a `hook`). Every path into the type switch reaches 0x18bb00 with a0 = type byte; nothing branches to 0x18bb04.
 *   Set BH_DOOR_LOCK 0 if the 8 hunters can never all be unlocked on the PSP (spec open question 8): then the door
 *   would never open.
 * - bh_pool/bh_pool_n come from bh_chars.h. Per its comment the pool is valid only after the loader hook ran for a BH
 *   level and bh_pool_n = 0 outside a BH mission: then bh_all_unlocked() returns 1 in the hub and the door is never
 *   locked. Needs from chars: a hunter-pool variant valid in the hub (full list of the 8 hunters, unshuffled is fine),
 *   or drop BH_DOOR_LOCK. Menu behaviour is unaffected.
 * - Hooks dropped/absorbed: none (no other spec hooks 001569e8, 000c2534 or 0018b1f4).
 * - Terrain type 0x14 check: map.ter of PSP and PS2 hub is byte-identical in the geometry region and contains 26 type-0x14
 *   polygons (static piece 40 at (22.22,0,-20.48) and dynamic piece 188 at (21.39,0.59,-22.45)); see report.
 * - Text alpha: passes GAME_menu_alpha (0..128) as in other framework menus; use 128 if text looks dim.
 */

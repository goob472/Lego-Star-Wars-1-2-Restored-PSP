/* lsw1_extras.c - LSW1's ten extras (bought or coded at Dexter's counter, lsw1_shop2.c): pause page and effects.
 *
 * LSW1 keeps {text id, on byte, code, price, model} x 10 at 0x35fc98 and the owned bits at 0x547b18 (ours:
 * LSW1_EXTRAS_OWNED in the LSW1 save block). Four of them live on in LSW2 under other names, with the same on-byte tests at
 * the same places, so those use LSW2's on byte (table 0x24a984, 0x14 per row, +2):
 *     Invincibility = row 10, Purple = row 8 "Super lightsabers" (purple blades, 3 points a hit), Moustaches = row 2
 *     "Disguise" value 1 (model "moustache"), Minikit detector = row 16.
 * The rest is put back here:
 *   Silhouettes        LSW1 0x2d1aa0 / 0x2abcf8: a character's lights are all zero (0x2d2150)
 *   Tea cups, Brushes  LSW1 0x22ea80: "mug" / "brush" instead of the sabre (no handle, no glow) and, tea cups, of the gun;
 *                      0x27be48: no sabre trail
 *   Big / Classic / Silly Blasters  0x22ea80: the gun's model; one of the three at a time (0x236738)
 * They count in LSW1's areas and the Diner only. LSW2's own extras keep working there, as before. */
#include "bh_abi.h"
#include "lsw1_area.h"
#include "lsw1_save.h"
#include "lsw1_gen.h"
#include "chars_lsw1_gen.h"
#include "lsw1_shop_gen.h"

enum { W_A0 = 4, W_A2 = 6, W_T0 = 8, W_T2 = 10, W_SKIP = 67 };        /* regs[] of a wrap, as bh.h */
#define NOINL __attribute__((noinline))
extern u8 GAMEX_extras[];                     /* 0x24a984 LSW2 extras {u16 text, s8 on, ..} x 25, 0x14 each */
extern volatile u32 GAMEX_owned2;             /* 0x36ec40 LSW2 owned bits */
extern u32 GAMEC_text_ptrs[];                 /* 0x36ef68 */
extern volatile float GAMEX_scale, GAMEX_rowstep, GAMEX_text_scale;       /* 0x25c260 / 0x25ba04 / 0x25ba48 */
extern volatile s32 GAMEX_alpha;              /* 0x25b9d4 */
extern void GAMEX_page_draw(u8 *menu), GAMEX_page_update(u8 *menu);       /* 0x10b924 / 0x10b770 */
extern void GAMEX_row(u8 *menu, const char *text, int alpha);             /* 0xc2e24 */
extern void GAMEX_sound(const char *name, const void *pos);               /* 0x9c9fc */
extern char GAMEX_lights_dir[], GAMEX_lights_amb[], GAMEX_scene_load[];   /* 0x357cc / 0x35748 / 0x31650 */
extern volatile u32 GAME_pool_cur, GAME_pool_end;
extern u32 lsw1_chars_models[];               /* scene of each character's icon (was 0x381230) */
int  fr_on(void);
int  lsw1_flow_is_lsw1(int lvl);              /* LSW1 level, or Maul / Dooku / Vader entered from the Diner */
int  l1_hint_text(int lsw1_id);

enum { X_INVINCIBLE, X_SILHOUETTES, X_PURPLE, X_MOUSTACHES, X_DETECTOR, X_CUPS, X_BRUSHES, X_BIG, X_CLASSIC, X_SILLY };
static const s8 row2[LSW1_EXTRAS] = { 10, -1, 8, 2, 16, -1, -1, -1, -1, -1 };     /* LSW2's row, -1 = ours */
unsigned lsw1_extras_bits;                    /* on bits of the rows without an LSW2 twin; of the others while outside LSW1 */
static u8 x_ctx;                              /* in an LSW1 area or the Diner: set at each area start */

static int owned(int i) { return (LSW1_EXTRAS_OWNED >> i) & 1; }
static volatile s8 *flag2(int i) { return (volatile s8 *)(GAMEX_extras + row2[i] * 0x14 + 2); }
static int on(int i) { return row2[i] < 0 ? (lsw1_extras_bits >> i) & 1 : *flag2(i) != 0; }
static int fx(int i) { return x_ctx && ((lsw1_extras_bits >> i) & 1); }

/* area start (lsw1_shop2.c, hook 0x12fd74) */
void lsw1_extras_area(u8 *area)
{
    s32 id = *(volatile s32 *)(area + 0x11c); int i, now = lsw1_flow_is_lsw1(*(volatile s32 *)(area + 0x120)) || (id == 59 && fr_on());
    if (now != x_ctx) for (i = 0; i < LSW1_EXTRAS; i++) {
        if (row2[i] < 0) continue;
        if (now) { if (((lsw1_extras_bits >> i) & 1) && owned(i) && !*flag2(i)) *flag2(i) = 1; }
        else {
            if (*flag2(i)) lsw1_extras_bits |= 1u << i; else lsw1_extras_bits &= ~(1u << i);
            if (!((GAMEX_owned2 >> row2[i]) & 1)) *flag2(i) = 0;          /* LSW2 has not sold it yet */
        }
    }
    x_ctx = (u8)now;
}
/* hook 0x10ffe4 (0x10ffe0(0): new game / other save: every extra off; LSW1 0x23a298) */
void lsw1_extras_reset_hook(u32 *regs) { if (!regs[W_A0]) lsw1_extras_bits = 0; }

/* ------------------------------------------------------------------------------------------------ pause page */
static const char *l1_name(int i)
{
    int t = l1_hint_text(lsw1_extra_defs[i].text);
    return t > 0 && GAMEC_text_ptrs[t] ? (const char *)GAMEC_text_ptrs[t] : "?";
}
static char *cat(char *d, const char *end, const char *s) { while (s && *s && d < end) *d++ = *s++; *d = 0; return d; }
/* row fade: 0x10bc40..: full within 0.2 of the middle, gone at 0.475 */
static NOINL int row_alpha(u8 *menu, int bright)
{
    float y = *(volatile float *)(menu + 0x9c), k = bright ? 1.0f : 0.5f;
    if (y < 0.0f) y = -y;
    if (y > 0.2f) k = y > 0.475f ? 0.0f : k * (1.0f - (y - 0.2f) / 0.275f);
    return (int)((float)GAMEX_alpha * k) & 0xff;
}
static NOINL void page_top(u8 *menu)
{
    *(volatile float *)(menu + 0x94) = GAMEX_scale;
    *(volatile float *)(menu + 0x9c) = (float)-(int)*(volatile s16 *)(menu + 0xa) * GAMEX_rowstep * GAMEX_scale;
}
static NOINL void row_scale(u8 *menu) { GAMEX_text_scale = *(volatile float *)(menu + 0x94); }

/* menu table row 7 (extras) draw, was 0x10b924. In LSW1: its ten (0x236840), then LSW2's 25 from the engine's own draw, which
 * places its rows from the cursor (+0xa) and counts them in +0x90; the framework takes the page's length from that count. */
void lsw1_extras_draw(u8 *menu)
{
    volatile s16 *cur = (volatile s16 *)(menu + 0xa); volatile s32 *cnt = (volatile s32 *)(menu + 0x90);
    char b[96], *d; int i;
    if (!x_ctx) { GAMEX_page_draw(menu); return; }
    page_top(menu);
    for (i = 0; i < LSW1_EXTRAS; i++) {
        d = cat(b, b + 95, l1_name(i)); d = cat(d, b + 95, ": ");
        cat(d, b + 95, (const char *)GAMEC_text_ptrs[!owned(i) ? 88 : on(i) ? 722 : 723]);      /* 0x36f0c8 / 0x36fab0 / 0x36fab4 */
        row_scale(menu);
        GAMEX_row(menu, b, row_alpha(menu, owned(i)));
    }
    *cur -= LSW1_EXTRAS; *cnt -= LSW1_EXTRAS; cur[2] -= LSW1_EXTRAS; cur[4] -= LSW1_EXTRAS;   /* +0xe, +0x12: rows shown */
    GAMEX_page_draw(menu);
    *cur += LSW1_EXTRAS; *cnt += LSW1_EXTRAS; cur[2] += LSW1_EXTRAS; cur[4] += LSW1_EXTRAS;
}
/* menu table row 7 update, was 0x10b770 (+0x34 row, +0x68 confirm, +0x6c back); LSW1 0x236738 */
void lsw1_extras_update(u8 *menu)
{
    volatile s32 *sel = (volatile s32 *)(menu + 0x34); int i = *sel, k;
    if (!x_ctx || (i < LSW1_EXTRAS && !*(volatile s32 *)(menu + 0x68))) { GAMEX_page_update(menu); return; }
    if (i >= LSW1_EXTRAS) { *sel = i - LSW1_EXTRAS; GAMEX_page_update(menu); *sel = i; return; }
    if (!owned(i)) { GAMEX_sound("MenuNoEntry", 0); return; }
    if (row2[i] >= 0) *flag2(i) = !*flag2(i);
    else {
        lsw1_extras_bits ^= 1u << i;
        if (i >= X_BIG && on(i)) for (k = X_BIG; k <= X_SILLY; k++) if (k != i) lsw1_extras_bits &= ~(1u << k);
    }
    GAMEX_sound("MenuSelect", 0);
}

/* ------------------------------------------------------------------------------------------------ weapon models */
/* stuff\icons\lsw1_extras.psc (tools/mk_weapons.py) goes into the icon scene slot of character 255, the unused placeholder:
 * 0x110b5c looks every type-2 entry of the icon list up in those scenes for each area, 0xf7318 frees them with the level. */
#define X_SLOT 255
#define X_LEVEL_MOSEISLEY 2                   /* the Diner's level */
void lsw1_extras_level(int lv)                /* from the level load hook 0x127b14 (lsw1_pod.c): lv is being loaded */
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (lsw1_chars_models[X_SLOT] || !(lsw1_flow_is_lsw1(lv) || (lv == X_LEVEL_MOSEISLEY && fr_on()))) return;
    GAME_pool_cur = (GAME_pool_cur + 3) & ~3u;
    a.i[0] = (u32)&GAME_pool_cur; a.i[1] = GAME_pool_end; a.i[2] = (u32)"stuff\\icons\\lsw1_extras.gsc";
    bh_call((void *)GAMEX_scene_load, &a, &r);
    lsw1_chars_models[X_SLOT] = r.v0;
}

#define EX_MODEL(x) (LSW1_WEAPON_ICON + (x) - 1)      /* icon list entry, gen_icons.py: mug, brush, bigger, classic, silly, crate */

/* #166: droids called in by a script's CreateCreatures "crate_height=" (Kashyyyk_C and Maul_D's battle droid commanders:
 * crate_height=3, crate_delay=1) arrive in a crate, LSW1 0x2c2444 -> 0x257e38: the crate (model "crate", LSW1's
 * stuff\things.gsc) drops from that height over the new droid, which waits powered down inside it. LSW2's CreateCreatures
 * does the same (0x1cd834 -> 0x132ddc), but its "crate" is icon list entry 518 (type 1, slot +0x2060 of the area's model
 * list), which LSW2's things scene does not have: the call returned at once and the droids just appeared, in view.
 * The crate comes with the extras' models (mk_weapons.py, its last entry); in LSW1's areas this wrap of the call gives
 * entry 518 that model when it has none. lsw1_crate_on = 0 turns it off (check_crate_166.py A/B). */
#define CRATE_ENTRY 518
volatile s32 lsw1_crate_on = 1;
void lsw1_crate_pre(u32 *regs)
{
    u8 *area = GAME_cur_area, *ic;
    int k;
    (void)regs;
    if (!lsw1_crate_on || !area || *(volatile s32 *)(area + 0x11c) < LSW1_FIRST_AREA) return;
    ic = *(u8 *volatile *)(area + 0x1148);
    if (!ic || *(volatile u32 *)(ic + CRATE_ENTRY * 16 + 8) || !*(volatile u32 *)(ic + EX_MODEL(6) * 16 + 8)) return;
    for (k = 0; k < 16; k += 4) *(volatile u32 *)(ic + CRATE_ENTRY * 16 + k) = *(volatile u32 *)(ic + EX_MODEL(6) * 16 + k);
}
static int model_ready(int e)
{
    u8 *ic = *(u8 *volatile *)(GAME_cur_area + 0x1148);
    return ic && ic[e * 16 + 0xe] != 0;
}
/* hook 0xfddbc, weapon draw 0xfdac8: sp+0x70 = the four model entries of this hand (handle / gun, blade, glow, glow 2),
 * s7 = the one drawn at handle size, sp+0x1c4 = hand */
void lsw1_look_weapon(u32 *regs);             /* lsw1_look.c */
void lsw1_weapon_hook(u32 *regs)
{
    volatile s32 *m = (volatile s32 *)(regs[29] + 0x70); int e = 0;
    lsw1_look_weapon(regs);
    if (!x_ctx || !(lsw1_extras_bits >> X_CUPS)) return;
    if (m[0] == 0xb || m[0] == 0xc) {                                       /* (double) sabre handle */
        if (fx(X_BRUSHES)) e = EX_MODEL(2);
        else if (fx(X_CUPS)) e = EX_MODEL(1);
        if (!e || !model_ready(e)) return;
        m[0] = m[2] = m[3] = -1; m[1] = e; regs[23] = (u32)-1;
        if (!fx(X_BRUSHES) && (*(volatile s32 *)(regs[29] + 0x1c4) & 1)) m[1] = -1;      /* Grievous: cups in two hands */
        return;
    }
    if (m[0] != 7 && m[0] != 9 && m[0] != 0xa && (m[0] < 0xe || m[0] > 0x10)) return;    /* not a hand gun */
    if (fx(X_CUPS)) e = EX_MODEL(1);
    else if (fx(X_BIG)) e = EX_MODEL(3);
    else if (fx(X_CLASSIC)) e = EX_MODEL(4);
    else if (fx(X_SILLY)) e = EX_MODEL(5);
    if (e && model_ready(e)) m[0] = e;
}
/* wraps 0x18320c / 0x1832c8 (sabre trail 0x190c50 and its reflection) */
void lsw1_trail_pre(u32 *regs) { if (fx(X_CUPS) || fx(X_BRUSHES)) regs[W_SKIP] = 1; }

/* ------------------------------------------------------------------------------------------------ silhouettes */
static const float x_zero[4] __attribute__((aligned(16)));
static const float x_dir[4] __attribute__((aligned(16))) = { 1.0f, 0.0f, 0.0f, 0.0f };              /* LSW1 0x33b910 */
/* wraps 0x1d4e68 / 0x1d5298 in the character light callback 0x1d4c5c: 0x1d4758(col0, dir0, col1, dir1, col2, dir2, ambient) */
void lsw1_lights_pre(u32 *regs)
{
    if (fx(X_SILHOUETTES)) regs[W_A0] = regs[W_A2] = regs[W_T0] = regs[W_T2] = (u32)x_zero;
}
/* wrap 0x19ff9c (a cut scene character's lights, 0x1d49dc(k, position)) */
void lsw1_cut_lights_pre(u32 *regs)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (!fx(X_SILHOUETTES)) return;
    a.i[0] = a.i[2] = a.i[4] = (u32)x_dir; a.i[1] = a.i[3] = a.i[5] = (u32)x_zero;
    bh_call((void *)GAMEX_lights_dir, &a, &r);
    a.i[0] = (u32)x_zero; bh_call((void *)GAMEX_lights_amb, &a, &r);
    regs[W_SKIP] = 1;
}

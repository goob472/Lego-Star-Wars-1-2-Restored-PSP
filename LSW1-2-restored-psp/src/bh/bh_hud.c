/* bh_hud.c - Bounty Hunter on-screen code: target-face icon next to the BH countdown (PS2 002985c8 tail).
 * Ported from work\bh_map\draft_hud.c / spec_hud.md.  Other HUD pieces (time limit, counter skip,
 * title/briefing) are owned by coexist / gates, see NOTES. */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"

/* ---- game symbols (addresses in game_syms_hud.txt) ---- */
extern void GAME_hud_text(void);                 /* 0x000c7c2c HUD text; EABI regs f12-f17,a0-a3,t0 (asm only) */
extern void GAME_hud_char_icon(void);            /* 0x0013eb5c icon frame + face; EABI regs f12-f17,a0-a2 (asm only) */
extern float GAME_sin16(u32 angle);              /* 0x0000e250 sin(angle/65536 turn), int arg, result f0 */
extern volatile u32 GAME_char_base;              /* 0x0025c558 character array base (stride 0xf68) */
extern volatile s32 GAME_char_count;             /* 0x0025de9c */
extern volatile u32 GAME_player1;                /* 0x0025c0fc first active human character */
extern volatile u32 GAME_player2;                /* 0x0025c100 second active human character */
extern volatile s32 GAME_hud_slot_a;             /* 0x0025c010 PS2 DAT_003e4b48 */
extern volatile s32 GAME_hud_slot_b;             /* 0x0025c2c4 PS2 DAT_003ea444 */
extern volatile s32 GAME_hud_slot_c;             /* 0x0025deb0 PS2 DAT_005a8ef8 */
extern volatile float GAME_hud_fade;             /* 0x0025e130 HUD slide-in 0..1 */
extern volatile float GAME_hud_y_top;            /* 0x0025c630 */
extern volatile float GAME_hud_y_bot;            /* 0x0025c634 */
extern u8 *volatile GAME_cur_area;               /* 0x0025c4a0 current area struct (+0x1148 = HUD sprite table) */
extern volatile s32 GAME_hud_icon_alt;           /* 0x0025c65c DAT_0025c65c, 0 = sprite table path */
extern volatile float GAME_clock_05;             /* 0x0036ecc8 wrap clock used for the pulse */

#define CHAR_STRIDE 0xf68

/* Re-implementation of PS2 FUN_0036da30(0): nearest active character with flag bits 0 and 12 of the
 * high flag word (PSP +0x20c & 0x1001), +0x29b == 0, +0x290 == -1, to player 1. */
static u8 *find_nearest_target(void)
{
    u8 *base = (u8 *)GAME_char_base;
    u8 *p1 = (u8 *)GAME_player1;
    u8 *best = 0;
    float bestd = 1.0e6f;
    int i, n = GAME_char_count;
    if (!p1) return 0;
    for (i = 0; i < n; i++) {
        u8 *c = base + i * CHAR_STRIDE;
        /* the mission target only: active, AI-target bit 0x1000, char id (+0xf22) == record target
           (same test as winlose find_target; the old flag-only test also matched Rebel troopers) */
        if ((*(u32 *)(c + 0x20c) & 0x1001) == 0x1001 &&
            bh_mission && *(s16 *)(c + 0xf22) == bh_mission->target_char) {
            const float *a = (const float *)(p1 + 0x90), *b = (const float *)(c + 0x90);
            float dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
            float d = dx * dx + dy * dy + dz * dz;
            if (d < bestd) { bestd = d; best = c; }
        }
    }
    return best;
}

/* no libm: Allegrex has sqrt.s (integrator: __builtin_sqrtf became an undefined sqrtf call with -fno-builtin) */
static float bh_sqrtf(float x)
{
    float r;
    __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(x));
    return r;
}

static float dist2(const u8 *p, const u8 *c)
{
    const float *a = (const float *)(p + 0x90), *b = (const float *)(c + 0x90);
    float dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
    return dx * dx + dy * dy + dz * dz;
}

/* The game's HUD functions use the PSP game ABI (floats in f12.., ints in a0..), which differs from the o32 code zig emits:
 * GAME_hud_char_icon(f12..f17 = v[0..5], a0 = char id, a1 = frame base, a2 = draw face) is called through bh_call(). */
static bh_args IA;
static bh_ret  IR;
static void bh_icon_call(const float *v, int ch, int base, int face)
{
    int k;
    for (k = 0; k < 6; k++) IA.f[k] = v[k];
    IA.i[0] = (u32)ch; IA.i[1] = (u32)base; IA.i[2] = (u32)face;
    bh_call((void *)GAME_hud_char_icon, &IA, &IR);
}

/* wrap POST at 0x001442a4 (jal 0x000c7c2c, HUD timer text): runs right after the timer text was drawn (flag != 0, not the
 * 0x1b/0x1c screens).  The trampoline restores every game register afterwards, so this C code may clobber anything. */
void bh_hud_after_timer(u32 *regs)
{
    u8 *p1, *p2, *tgt;
    float y, d, d2, clk, pulse, a, v[6];
    int slot;
    (void)regs;

    if (!bh_on() || !bh_mission) return;      /* never touch the PSP minikit/challenge mode */
    /* readiness: the game's own icon code reads the HUD sprite table at area+0x1148 (when DAT_0025c65c == 0).
     * During the intro crawl / loading there is no area yet. */
    if (!GAME_cur_area || (!GAME_hud_icon_alt && !*(u32 *)(GAME_cur_area + 0x1148))) return;

    slot = (GAME_hud_slot_a == 0) ? GAME_hud_slot_b : GAME_hud_slot_c;   /* PS2 iVar1 */
    if (slot != 0) return;

    p1 = (u8 *)GAME_player1;
    if (!p1) return;
    tgt = find_nearest_target();
    if (!tgt) return;

    /* same slide-in y as the timer text (asm 0014425c..001442a8) */
    y = GAME_hud_y_bot + (GAME_hud_y_top - GAME_hud_y_bot) * GAME_sin16((u32)(int)(GAME_hud_fade * 16384.0f));

    /* pulse = sin(2*fmod(clock,0.5)*65536)*0.2+0.8 ; fmod(a,b) = a-(int)(a/b)*b (PS2 FUN_00112680) */
    clk = GAME_clock_05;
    clk = clk - (float)(int)(clk / 0.5f) * 0.5f;
    pulse = GAME_sin16((u32)(int)((clk + clk) * 65536.0f)) * 0.2f + 0.8f;

    d = dist2(p1, tgt);
    p2 = (u8 *)GAME_player2;
    if (p2) { d2 = dist2(p2, tgt); if (d2 < d) d = d2; }
    d = bh_sqrtf(d);
    if (d > 10.0f) d = 10.0f;
    a = pulse * (1.0f - d * 0.1f);
    if (a <= 0.0f) return;                    /* PS2 FUN_00295090 draws only for alpha > 0 */

    v[0] = 0.0f; v[1] = 0.055f - y; v[2] = 0.0f; v[3] = 0.25f; v[4] = a; v[5] = a;
    bh_icon_call(v, (int)bh_mission->target_char, 0x1c9, 1);
}

/* NOTES
 * Hooks kept: 1 (wrap 001442a4, POST bh_hud_after_timer; icon after the timer text, as PS2).
 * Hooks dropped, covered by a higher-priority module (same address/function):
 *   - 00144200 / 0010ee44 time-limit swap  -> coexist HK6 / HK5 (limit from bh_time_limit_secs() lives there).
 *   - 001def28 "%i/%i" counter skip        -> coexist HK7.
 *   - 0012ec9c title/briefing (00158e10)   -> gates G15a (hook inside 00158e10 at 00159048).
 * Needs from coexist: HK5/HK6 must use bh_time_limit_secs() (180); HK7 as specified.
 * Needs from gates: G15a must give the BH look: no level/episode lines, name line = text[rec+4] at 2x
 *   scale, briefing text[rec+6..] capped at 3 lines. The full replica (bh_title_draw in draft_hud.c) was
 *   not ported; it can be added as a `jal 0x0012ec9c` hook if gates drops G15a.
 * Assumptions / open: bh_record.target_char is the id drawn on the icon (PS2 record+0); icon placement
 *   (0, 0.055-y, scale 0.25) taken from PS2 constants, not visually verified; 0013eb5c has no alpha guard,
 *   added here. The game's HUD functions use game-ABI float regs, hence bh_call() for the icon draw (ABI fix: the former asm
 *   thunks bh_timer_tramp/bh_icon_thunk are gone; the --wrap trampoline saves/restores all registers around the original). fmod is inlined (no call into 0000ec3c).
 *   bh_hud_after_timer runs with the game's s-regs/f20 preserved by normal o32 callee-save rules.
 */

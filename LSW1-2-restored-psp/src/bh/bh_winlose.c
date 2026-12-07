/* bh_winlose.c - Bounty Hunter win / results / award logic (spec_winlose.md, draft_winlose.c).
 * Hooks: H1 win check, H3 results (arm + queue wrapper), H5 "Victory" preload, H7 minikit guard,
 *        H8 level-change clear, H9 10/10 award.  See hooks_winlose.txt and the NOTES at the end. */
#include "bh.h"
#include "game.h"

/* ---- game symbols owned by this module (addresses in game_syms_winlose.txt) ---- */
extern volatile float GAME_bh_timer[4];        /* 0x00384668 mission timer {cur,prev,frac,frames} (PS2 DAT_005f5530)   */
extern volatile u32   GAME_players[8];         /* 0x002498dc player slot pointers, 0 = empty (PS2 DAT_003e9278)         */
int  GAME_cur_screen(void);                    /* 0x0010ac38 id of the top screen, -1 none (PS2 FUN_002629e8)           */
void GAME_preload_sound(const char *name, void *list, void *count); /* 0x0015a3cc name -> sound preload list (PS2 FUN_001eb9e8) */
void GAME_award(int id);                       /* 0x00008ea0 unlock award (PS2 FUN_0010b7b0)                            */
extern volatile u8  GAME_results[];            /* 0x00253a90 results struct: +0x54 float timer, +0x64 u32 score, +0xf8 s16 popup id */
extern volatile u32 GAME_score_cap_lo;         /* 0x00253a88 score saturation (see 0013dc30)                            */
extern volatile u32 GAME_score_cap_hi;         /* 0x00253a8c                                                            */
extern volatile u16 GAME_save_count16;         /* 0x0036ec50 progress counter (save block +0x3d0), +2 per BH mission    */
extern volatile u8  GAME_save_count8;          /* 0x0036ec52 bricks counter (save block +0x3d2), +1 per BH mission      */
extern volatile s32 GAME_bh_award_id;          /* 0x00253bbc award id of "all 10 done" (value 7)                        */
/* shared, declared by other modules (addresses in their game_syms files): */
extern volatile u32 GAME_char_base;            /* 0x0025c558 character array base, stride 0xf68 (bh_hud.c)              */
extern volatile s32 GAME_char_count;           /* 0x0025de9c (bh_hud.c)                                                 */

#define CHAR_STRIDE 0xf68
#define PSP_SCREEN_RESULT 0x17

#define F32(p,o) (*(volatile u32 *)((u32)(p) + (o)))
#define U8(p,o)  (*(volatile u8 *)((u32)(p) + (o)))

/* results arm state: set by H3a, consumed by the 00146700 wrapper in the same 001475cc call */
static int res_armed;
static int res_first;
static int res_bonus;

/* PS2 FUN_00292108(id,0,0,1,0): active (+0x20c bit0) character with bit 0x1000 and char id (+0xf22) == id */
static u32 find_target(int id)
{
    u32 base = GAME_char_base;
    int i, n = GAME_char_count;
    for (i = 0; i < n; i++) {
        u32 c = base + (u32)i * CHAR_STRIDE;
        u32 fl = F32(c, 0x20c);
        if ((fl & 1) == 0 || (fl & 0x1000) == 0) continue;
        if (*(volatile s16 *)(c + 0xf22) != (s16)id) continue;
        return c;
    }
    return 0;
}

/* H1: end of 0013a5c4, every frame (PS2 FUN_0036db70). Target touched by a human player => flag = 2. */
#ifdef BH_DEBUG
volatile s32 bh_debug_cmd = 0;   /* test builds only */
#endif
void bh_h1_win_check(u32 *regs)
{
    u32 tlo, thi, t;
    int i;
    (void)regs;
    if (!bh_on() || bh_mission == 0) return;
    if (bh_flag_state() != 1) return;                 /* running only: no re-trigger after win / time out */
#ifdef BH_DEBUG
    /* TEST BUILDS ONLY: the tester writes 2 (force win) or 3 (force time out) into bh_debug_cmd. */
    if (bh_debug_cmd == 2 || bh_debug_cmd == 3) { int c = bh_debug_cmd; bh_debug_cmd = 0; GAME_bh_flag_set(c); return; }
#endif
    if (GAME_bh_timer[0] < 3.0f) return;              /* first 3 seconds ignored */
    if (GAME_cur_screen() == PSP_SCREEN_RESULT) return;

    t = find_target(bh_mission->target_char);
    if (t) {
        tlo = F32(t, 0x1f8);
        thi = F32(t, 0x1fc);
    } else {                                          /* fallback (copied from PS2): bits of every unowned AI char */
        u32 base = GAME_char_base;
        int n = GAME_char_count;
        tlo = thi = 0;
        for (i = 0; i < n; i++) {
            u32 c = base + (u32)i * CHAR_STRIDE;
            if ((F32(c, 0x20c) & 0x101) == 0x101 && U8(c, 0x29b) == 0 && U8(c, 0x290) == 0xff) {
                tlo |= F32(c, 0x1f8);
                thi |= F32(c, 0x1fc);
            }
        }
    }
    for (i = 0; i < 8; i++) {
        u32 p = GAME_players[i];
        if (p == 0) continue;
        if ((F32(p, 0x20c) & 0x80) == 0) continue;    /* PS2 bit 39: human player */
        if ((F32(p, 0x200) & tlo) || (F32(p, 0x204) & thi)) {
            GAME_bh_flag_set(2);                      /* win: screen 0x17, random player swap, etc. */
            return;
        }
    }
}

/* H3a @0x00147d58 in 001475cc: results block reached with flag copy == 2. If BH, bookkeeping now and
 * make the stock "bne a0,s3" skip the chapter-challenge block (a0 := 0). The score bonus is added later
 * in the 00146700 wrapper because the delay slot `sw a1,0x64(s4)` still overwrites the score copy. */
void bh_h3_results_arm(u32 *regs)
{
    res_armed = 0;
    if (regs[4] != 2 || !bh_saved) return;
    res_armed = 1;
    res_first = 0;
    res_bonus = 0x96;
    if (bh_mission) {
        int idx = bh_mission->index;
        float d = (float)bh_mission->time_limit - *(volatile float *)(GAME_results + 0x54);
        int b = (int)d * 0x96;
        res_bonus = b < 0x96 ? 0x96 : b;
        if (!bh_is_done(idx)) {
            res_first = 1;
            bh_set_done(idx);
            GAME_save_count16 = (u16)(GAME_save_count16 + 2);
            GAME_save_count8 = (u8)(GAME_save_count8 + 1);
            *(volatile s16 *)(GAME_results + 0xf8) = 0x32;   /* popup id (PS2 0x31) */
        }
    }
    regs[4] = 0;                                      /* branch to 00147e64, skipping the chapter block */
}

/* H3b: wrap at 0x00147e6c (jal 0x00146700 queue_screen(a0 = res, a1 = id, a2 = s0)): PRE edits a2 = first-time flag. */
void bh_h3_queue_screen_pre(u32 *regs)
{
    u32 id = regs[W_A1];
    if (res_armed && id == 0x1a) {
        u32 lo, sum, hi;
        res_armed = 0;
        lo = F32(GAME_results, 0x64);                 /* saturating add as in 0013dc30 (t0 == 0 path) */
        sum = lo + (u32)res_bonus;
        hi = sum < lo ? 1u : 0u;
        if (hi > GAME_score_cap_hi || (hi == GAME_score_cap_hi && sum > GAME_score_cap_lo)) sum = GAME_score_cap_lo;
        F32(GAME_results, 0x64) = sum;
        regs[W_A2] = (u32)res_first;
    }
}

/* H5 @0x0015c31c in 0015b84c (common tail of the sound-list builder): add "Victory" in BH.
 * s5 = list (sp+0x10), s4 = count (sp+0x1010); s-regs are not in regs[], derive from sp (regs[29]). */
void bh_h5_victory(u32 *regs)
{
    u32 sp = regs[29];
    if (!bh_on()) return;
    GAME_preload_sound("Victory", (void *)(sp + 0x10), (void *)(sp + 0x1010));
}

/* H7: wrap at 0x0014166c (jal 0x00110764, a0 = 2; minikit challenge completion): never end a BH mission that way. */
void bh_h7_set_state_guard_pre(u32 *regs)
{
    if (bh_on()) regs[W_SKIP] = 1;
}

/* H8 @0x000f5fd4 in 000f58e0: level load just (maybe) cleared the shared flag; forget BH if so. */
void bh_h8_level_change(u32 *regs)
{
    (void)regs;
    if (GAME_bh_flag == 0) bh_clear();
}

/* H9 @0x0014754c in 00147440: all ten done -> award (PS2 002a7010). */
void bh_h9_award(u32 *regs)
{
    (void)regs;
    if (bh_done_count() == BH_COUNT) GAME_award(GAME_bh_award_id);
}

/* NOTES
 * Hooks kept: H1 (0013c298), H3 (arm 00147d58 + jal 00147e6c), H5 (0015c31c, moved from 0015c2d0), H7 (jal 0014166c),
 *   H8 (000f5fd4), H9 (0014754c). 6 sites + 1 jal wrapper = 7 lines in hooks_winlose.txt.
 * Dropped (higher priority): H4 MissionMode/MissionWon getters -> flow G1/G2; H6 restart jal 00147364 -> flow R1;
 *   H2 time-out 001d8e6c -> coexist HK4 (001d8ec0 limit from bh_mission->time_limit; stock code then calls 00110764(3)).
 * Absorbed from gates (lower priority): G14 (Victory), G16 (win check), G20 (clear marker).
 * H5 moved: 0015c2d0 is a beq (not hookable); the tail 0015c31c/0015c320 (all chain paths join there) is used instead,
 *   so "Victory" is appended after the chain rather than before it (list order irrelevant).
 * Trampoline saves no s-regs, so: H3 cannot set s0/s1 (handled via the 00146700 wrapper, s1 stays 0 from the stock
 *   `li s1,0`), H5 derives s4/s5 from sp. GAME_find_char (001351f8) and 0013dc30 take a 5th arg in t0, which C cannot
 *   pass, so both are re-implemented in C (find_target, saturating add).
 * Assumptions: popup id 0x32, results screen id 0x17 (PSP = PS2 + 2), bh_saved (bh_coexist.c, not in bh.h) is valid when
 *   H3a runs; if bh_mission was already cleared by H8 before the results call, the BH block still skips the chapter
 *   challenge block but awards nothing (bonus 0x96, no done bit).
 * Needs from flow/others: PS2 counter recompute (00110338 must add 2/1 per done BH mission on load / new game) not done;
 *   HUD limit (HK5/HK6) is coexist's. Level records of the 10 BH levels need bit 0x10 at +0x2e (else flag cleared at load).
 */

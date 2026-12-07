/* bh_coexist.c - sharing the PSP flag GAME_bh_flag between PSP "Challenge" mode and restored Bounty Hunter.
 * Port of work\bh_map\draft_coexist.c (hooks HK1-HK11), spec: spec_coexist.md.
 * Note (integrator): the inject.py trampoline saves AND restores $f0..$f31/fcr31 via regs[34..66], so handlers may use floats;
 * register edits must go through regs[] (HK7 zeroes f12 that way).
 */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"

/* ---- game symbols of this module (addresses in game_syms_coexist.txt) ---- */
extern volatile u8 GAME_result_flag;               /* 0x00253b37 results struct + 0xa7: copy of the flag (001475cc) */
extern short *volatile GAME_music_cache;           /* 0x0025c75c cached music entry for the flag!=0 stinger (001444e0) */
extern short *GAME_music_find(int id);             /* 0x00140874 returns music table entry with that id, 0 if none  */

/* ---- module state ---- */
volatile s32 bh_saved = 0;                         /* bh_on() when 001475cc copied the flag into GAME_result_flag */
static volatile u32 hk_one = 1;                    /* fake non-zero "no collectibles" word                        */
static volatile u16 hk_limit_u16;                  /* HUD limit (seconds), read through a patched base register   */
static volatile u32 hk_limit_f32;                  /* same, IEEE single bits, read by the displaced lwc1          */

/* seconds (0..65535) -> IEEE-754 single bits without the FPU */
static u32 u16_to_float_bits(u32 v)
{
    u32 e, m;
    if (v == 0) return 0;
    e = 31;
    while (!(v & 0x80000000u)) { v <<= 1; e--; }
    m = (v >> 8) & 0x007fffffu;
    return ((e + 127u) << 23) | m;
}

/* HK1 @0x00110730: every flag start. A Challenge start drops BH state; bh_start()/retry set bh_keep_next first. */
void hk_flag_start(u32 *regs)
{
    (void)regs;
    if (!bh_keep_next)
        bh_clear();
    bh_keep_next = 0;
}

/* HK2 @0x00147350 (00147288 retry path): a BH run restarts as BH. */
void hk_retry(u32 *regs)
{
    (void)regs;
    bh_keep_next = (bh_saved && GAME_result_flag != 0) ? 1 : 0;
}

/* HK3 @0x00147718 (001475cc): snapshot taken when the flag is copied to GAME_result_flag.
 * Results code: BH results iff (GAME_result_flag != 0 && bh_saved). */
void hk_results_snapshot(u32 *regs)
{
    (void)regs;
    bh_saved = bh_on() ? 1 : 0;
}

/* HK4 @0x001d8ec0 (001d8cf0 timeout): displaced lwc1 f13,0x1a8(a0) must load the mission limit. */
void hk_timeout_limit(u32 *regs)
{
    int s = bh_time_limit_secs();
    if (s >= 0) {
        hk_limit_f32 = u16_to_float_bits((u32)s);
        regs[4] = (u32)&hk_limit_f32 - 0x1a8u;
    }
}

/* HK5 @0x0010ee44 (0010edc8) and HK6 @0x00144200 (00143bc4): displaced lhu a0,0x38(a0) reads the mission limit. */
void hk_hud_limit(u32 *regs)
{
    int s = bh_time_limit_secs();
    if (s >= 0) {
        hk_limit_u16 = (u16)s;
        regs[4] = (u32)&hk_limit_u16 - 0x38u;
    }
}

/* HK7 @0x001def28: "%i/10" counter (icon 0x1f1) is drawn only for fade f12 > 0; zero it in BH. */
void hk_counter_off(u32 *regs)
{
    /* integrator fix: the trampoline restores every $f from regs[] after the handler, so a direct mtc1 would be lost;
     * edit the saved copy instead (regs[34+12], BH_FREG(12)). */
    if (bh_on())
        regs[BH_FREG(12)] = 0;
}

/* HK8 @0x001d3998 (a3), HK9 @0x001d3fbc (a0), HK10 @0x001d2134 (a1): redirect the +0x10cc "no collectibles" load
 * to a non-zero word so the stock early return is taken (no type-9 pickups in BH). */
void hk_collect_a3(u32 *regs) { if (bh_on()) regs[7] = (u32)&hk_one - 0x10ccu; }
void hk_collect_a0(u32 *regs) { if (bh_on()) regs[4] = (u32)&hk_one - 0x10ccu; }
void hk_collect_a1(u32 *regs) { if (bh_on()) regs[5] = (u32)&hk_one - 0x10ccu; }

/* HK11 @0x00144628 (001444e0): HINT cache entry (table at 0x253540 = on-screen hint/text ids, NOT music; 0x2b9 = text 697
 * "Some Bounty Hunters can use droid access panels", 0x288 = text 648 "Collect all 10 canisters"): 0x2b9 in BH (PS2), 0x288 otherwise. */
void hk_music_cache(u32 *regs)
{
    short *want;
    (void)regs;
    if (GAME_bh_flag == 0)
        return;
    want = GAME_music_find(bh_on() ? 0x2b9 : 0x288);
    if (want != 0 && GAME_music_cache != want)
        GAME_music_cache = want;
}

/* NOTES
 * - State bh_active of the draft is replaced by bh_mode (bh_core.c); bh_start/bh_target_defeated are not here:
 *   bh_start is in bh_core.c; the win trigger (target caught -> GAME_bh_flag_set(2)) belongs to the winlose/gates modules.
 * - Exported: `volatile s32 bh_saved` (not in bh.h). Consumers (results code) use (GAME_result_flag != 0 && bh_saved).
 *   Ask lead to add `extern volatile s32 bh_saved;` to bh.h if other modules need it.
 * - HK1 calls bh_clear() (which also zeroes bh_keep_next and bh_index/bh_mission) unless bh_keep_next.
 * - Time limits use bh_time_limit_secs() (integer); bh_time_limit_f() is not called in handlers because the trampoline
 *   does not save FPU registers (f12 is live between 0x1d8eac and the displaced c.lt.s); the float bits are built by integer code.
 * - HK11 looks up a hint-table entry (GAME_music_find == FUN_00140874 walks the 0x14-byte hint table); no audio is involved (spec open q.10 resolved).
 * - HK7 (integrator fix): f12 is zeroed through regs[BH_FREG(12)] because the trampoline restores all FPRs from regs[].
 * - Static/.data words (hk_one = 1) require the blob to carry initialised data; if not, set hk_one in a init function.
 * - HK2 runs on every pass of 00147288 at 0x147350 (see spec risk 3); HK1 resets bh_keep_next so a stale value is harmless.
 * - Hooks: all 11 kept (coexist has top priority). Overlaps in other specs to be dropped by their owners:
 *   gates G01/G07/G08/G18/G19 (0x1d3fbc, 0x1d2134, 0x1d3998, 0x144200, 0x1d8ec0), hud P2a/P2b/P4 (0x144200, 0x10ee44, 0x1def28),
 *   flow S0 (0x00110730) and R1/R2 (00147288/001475cc, different addresses: R1 is the jal at 0x147364, R2 0x147714; compatible,
 *   but R1 must not clear bh_keep_next set by HK2), winlose H6.
 * - Not covered (other modules): results block of 001475cc, 17 missing gates (must use bh_on()), bh_start callers.
 */

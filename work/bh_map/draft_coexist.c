/* draft_coexist.c - sharing the PSP flag DAT_0025c324 between PSP "Challenge" mode and restored Bounty Hunter (BH).
 *
 * Plain C, no libc, no float arithmetic in hook handlers (inject.py trampolines save/restore only GPRs;
 * FPU registers are not preserved, so a handler must not run float code except the deliberate mtc1 in h_hk7).
 * All addresses are Ghidra/module-relative PSP addresses of BOOT.BIN (see spec_coexist.md).
 * Hook convention (tools\inject.py): handler(unsigned *regs), regs[n] = MIPS register n (4=a0 .. 7=a3, 5=a1),
 * edits to regs[] are written back before the 2 displaced instructions run.
 */

typedef unsigned int  u32;
typedef unsigned short u16;
typedef unsigned char u8;

/* ---------------------------------------------------------------- game globals */

/* PS2 DAT_005f5518 == PSP DAT_0025c324 (gp form iGpffff9abc, gp = 0x262868, -0x6544(gp)).
 * 0 off, 1 running, 2 success, 3 timeout, 4 parked (PSP-only, set by 00125d3c when leaving to the hub). */
#define PSP_FLAG            (*(volatile int *)0x0025c324)

/* Result struct copy of the flag, written by 001475cc at 0x00147720 (results struct 0x253a90 + 0xa7). */
#define PSP_RESULT_FLAG     (*(volatile u8 *)0x00253b37)

/* Music entry cache for the "flag != 0" stinger in 001444e0 (gp-0x610c = 0x25c75c, decompile DAT_0025c75c). */
#define PSP_MUSIC_CACHE     (*(volatile short * volatile *)0x0025c75c)

/* ---------------------------------------------------------------- game functions (Ghidra addresses) */

/* 00110730: flag = 1; FUN_001d8c54(0,&DAT_00384668) (timer reset); FUN_0010ffe0(0). Argument ignored. */
#define psp_FUN_00110730    ((void (*)(void))0x00110730)
/* 00110764(v): flag = v, state change 0x17, "MK-Panel" when v == 3. Callers: 00141384 (2), 001d8cf0 (3). */
#define psp_FUN_00110764    ((void (*)(int))0x00110764)
/* 00140874(id): returns pointer to the 0x14-byte music table entry with that id (table at 0x253540), 0 if none. */
#define psp_FUN_00140874    ((short *(*)(int))0x00140874)

/* ---------------------------------------------------------------- BH mission record (PS2 layout, see IMPL_BRIEF.md) */

typedef struct bh_record {           /* 0x18 bytes, 10 records on PS2 at 0x003f8470 */
    u16 hunter_char;                 /* +0x00 hunter character id */
    u16 level_id;                    /* +0x02 level id */
    u16 name_text;                   /* +0x04 text index (35..44 names) */
    u16 desc_text;                   /* +0x06 text index (briefings) */
    u32 unk08;                       /* +0x08 unknown (250000 on PS2) */
    u32 unk0c;                       /* +0x0c unknown (50000 on PS2) */
    u16 time_limit;                  /* +0x10 seconds (180) */
    u8  index;                       /* +0x12 own index */
    u8  pad13[5];
} bh_record;

/* ---------------------------------------------------------------- new state (lives in the injected blob's data) */

volatile u32 bh_active;              /* 1 = current run was started as a BH mission (only meaningful while PSP_FLAG != 0) */
const bh_record * volatile bh_mission;/* active mission record, owned by the mission-table spec */
volatile u32 bh_keep_next;           /* one shot: keep bh_active across the next 00110730 entry */
volatile u32 bh_saved;               /* bh_on() at the moment 001475cc copied the flag into PSP_RESULT_FLAG */
volatile u32 bh_one = 1;             /* fake non-zero word for the collectible early-return trick */
volatile u16 bh_limit_u16;           /* mission time limit in seconds, read by HUD hooks through a patched base register */
volatile u32 bh_limit_f32;           /* same value as IEEE float bits, read by lwc1 in the timeout hook */

/* ---------------------------------------------------------------- predicate */

/* The single test every BH-only branch must use. Never test PSP_FLAG alone for BH behaviour: Challenge uses it too.
 * Boss levels (maul_A, dooku_b, vader_A) and the hub always have PSP_FLAG == 0 (000f58e0 clears it, spec section 4). */
static inline int bh_on(void)
{
    return bh_active != 0 && PSP_FLAG != 0;
}

/* ---------------------------------------------------------------- public API for the other pieces */

/* Float 1.0f-style bit conversion without the FPU: seconds (0..65535) -> IEEE-754 single bits. */
static u32 bh_u16_to_float_bits(u32 v)
{
    u32 e, m;
    if (v == 0) return 0;
    e = 31;
    while (!(v & 0x80000000u)) { v <<= 1; e--; }       /* normalise: top bit at 31 */
    m = (v >> 8) & 0x007fffffu;                         /* drop the implicit 1, keep 23 bits */
    return ((e + 127u) << 23) | m;
}

/* Start BH mission `rec`. The caller (menu / launch code) must also select the level to load (rec->level_id).
 * Sequence: remember the mission, set the HUD/timeout limits, run the stock flag setter (flag = 1, timer reset),
 * then mark BH. HK1 would clear bh_active in 00110730's entry, hence bh_keep_next. */
void bh_start(const bh_record *rec)
{
    bh_mission     = rec;
    bh_limit_u16   = rec->time_limit;                   /* record +0x10: 180 s on PS2 */
    bh_limit_f32   = bh_u16_to_float_bits(rec->time_limit);
    bh_keep_next   = 1;
    psp_FUN_00110730();                                 /* flag = 1, DAT_00384668 timer reset */
    bh_active      = 1;
}

/* BH success (replacement for PS2 0036db70's state change): target defeated while the mission runs.
 * Same machine as Challenge success: 00110764(2) -> state 0x17, random player swap, flag = 2. */
void bh_target_defeated(void)
{
    if (bh_on() && PSP_FLAG == 1)
        psp_FUN_00110764(2);
}

/* BH timeout is already handled by the stock timer in 001d8cf0 (flag == 1 -> 00110764(3)), limit patched by HK4. */

/* ---------------------------------------------------------------- hook handlers (see spec section 7) */

/* HK1 @0x00110730 (displaced: addiu sp,sp,-0x20 ; li a0,1): every flag start comes through here.
 * A Challenge start (001548d4 @0x1552e0) must drop BH; bh_start / retry set bh_keep_next first. */
void h_hk1_flag_start(unsigned *regs)
{
    (void)regs;
    if (!bh_keep_next)
        bh_active = 0;
    bh_keep_next = 0;
}

/* HK2 @0x00147350 (displaced: sw s0,-0x58bc(gp) ; sw a0,-0x6570(gp)) inside 00147288 on the retry path:
 * the stock code then does `if (DAT_00253b37 != 0) jal 00110730` at 0x147364. Keep BH if that run was BH. */
void h_hk2_retry(unsigned *regs)
{
    (void)regs;
    bh_keep_next = (bh_saved && PSP_RESULT_FLAG != 0) ? 1 : 0;
}

/* HK3 @0x00147718 (displaced: lw a0,-0x6544(gp) ; sb fp,0xf4(s4)) in 001475cc: snapshot at the same moment the
 * flag is copied to DAT_00253b37. Results code: BH results iff (PSP_RESULT_FLAG != 0 && bh_saved). */
void h_hk3_results_snapshot(unsigned *regs)
{
    (void)regs;
    bh_saved = bh_on() ? 1 : 0;
}

/* HK4 @0x001d8ec0 (displaced: lwc1 f13,0x1a8(a0) ; c.lt.s f12,f13) in 001d8cf0.
 * a0 = 0x36e880 + lvl*12 (s0 + lvl*3*4); lwc1 reads a0+0x1a8 = DAT_0036ea28[lvl*3], the float limit of the level.
 * In BH the displaced lwc1 must load the mission limit instead: point a0 so that a0+0x1a8 == &bh_limit_f32.
 * The following c.lt.s f12,f13 / bc1t -> 00110764(3) stay stock. */
void h_hk4_timeout_limit(unsigned *regs)
{
    if (bh_on())
        regs[4] = (u32)&bh_limit_f32 - 0x1a8u;
}

/* HK5 @0x0010ee44 (displaced: lhu a0,0x38(a0) ; mtc1 zero,f20) in 0010edc8, and
 * HK6 @0x00144200 (same displaced pair) in 00143bc4: a0 = level table row (0x2523dc + idx*0x70),
 * lhu reads table[+0x38] = par seconds (600). In BH read the mission limit instead. */
void h_hk56_hud_limit(unsigned *regs)
{
    if (bh_on())
        regs[4] = (u32)&bh_limit_u16 - 0x38u;
}

/* HK7 @0x001def28 (displaced: addiu sp,sp,-0x80 ; lw a2,-0x6544(gp)): the "%i/10" counter with icon 0x1f1.
 * The function draws only when its first argument (fade, f12) > 0, so zero f12 in BH. PS2 draws no counter in BH.
 * Covers the three call sites (0010edc8 @0x10ef3c, 00142f40 x2). The FPU write is the only float access allowed
 * in a handler: the trampoline does not touch f12 afterwards. */
void h_hk7_counter_off(unsigned *regs)
{
    (void)regs;
    if (bh_on())
        __asm__ __volatile__("mtc1 $0, $f12");
}

/* HK8 @0x001d3998 (001d3988; a3 = game struct; displaced lw a0,0x10cc(a3)),
 * HK9 @0x001d3fbc (001d3fb8; a0 = game struct; displaced lw t0,0x10cc(a0)),
 * HK10 @0x001d2134 (001d2124; a1 = PTR_DAT_0025c4a0; displaced lw a0,0x10cc(a1)):
 * +0x10cc is the "no collectibles" word, the stock code returns early when it is non-zero. Redirect the base so the
 * load sees bh_one. PS2 BH: all collectible functions return at once; PSP would otherwise keep type-9 pickups
 * (Challenge 0x1f1) alive and could even fire the Challenge success (00141384 -> 00110764(2)). */
void h_hk8_collect_a3(unsigned *regs)
{
    if (bh_on())
        regs[7] = (u32)&bh_one - 0x10ccu;
}
void h_hk9_collect_a0(unsigned *regs)
{
    if (bh_on())
        regs[4] = (u32)&bh_one - 0x10ccu;
}
void h_hk10_collect_a1(unsigned *regs)
{
    if (bh_on())
        regs[5] = (u32)&bh_one - 0x10ccu;
}

/* HK11 @0x00144628 (displaced: lw t0,-0x616c(gp) ; li s5,0) in 001444e0: the flag!=0 stinger code that follows uses
 * the cached entry pointer DAT_0025c75c (0x25c75c, looked up once as 0x288 = Challenge music). In BH use 0x2b9 (PS2 BH
 * track). Both ids exist in the PSP track table at 0x253540. Each entry has its own played-bit, so the two coexist. */
void h_hk11_music_cache(unsigned *regs)
{
    short *want;
    (void)regs;
    if (PSP_FLAG == 0)
        return;                                         /* stinger code only runs with flag != 0 */
    want = psp_FUN_00140874(bh_on() ? 0x2b9 : 0x288);   /* 0x2b9 PS2 BH track, 0x288 PSP Challenge track */
    if (want != 0 && PSP_MUSIC_CACHE != want)
        PSP_MUSIC_CACHE = want;
}

/* Hook table for the assembler/inject step:
 *   0x00110730 = h_hk1_flag_start
 *   0x00147350 = h_hk2_retry
 *   0x00147718 = h_hk3_results_snapshot
 *   0x001d8ec0 = h_hk4_timeout_limit
 *   0x0010ee44 = h_hk56_hud_limit
 *   0x00144200 = h_hk56_hud_limit
 *   0x001def28 = h_hk7_counter_off
 *   0x001d3998 = h_hk8_collect_a3
 *   0x001d3fbc = h_hk9_collect_a0
 *   0x001d2134 = h_hk10_collect_a1
 *   0x00144628 = h_hk11_music_cache
 * Note: bh_limit_f32 / bh_limit_u16 / bh_one must live at addresses reachable as 32-bit values; the handlers form
 * "&symbol - const" with a normal relocation (la), which inject.py derives automatically.
 * Gates added by other specs (the 17 missing PS2 gates) must use bh_on(), e.g.
 *     if (bh_on()) return 0;          (0024abd0 equivalent 000f9918)
 */

/*
 * draft_winlose.c  --  Bounty Hunter (BH) win / lose / score logic for the PSP build.
 * See spec_winlose.md for the facts behind every number.  Plain C, no libc.
 * All addresses are GHIDRA addresses of BOOT.BIN (relocatable module: the
 * assembler must rebase them).  Hooks are described in the spec (section 3);
 * every "TR_*" trampoline is a few MIPS instructions that call the C functions
 * below and jump back (listed in the spec).
 *
 * New storage needed (put in the code-cave / bss area chosen by the assembler):
 *   bh_active   int      1 while a BH mission is running (own marker, so the
 *                        PSP minikit challenge that shares DAT_0025c324 is left alone)
 *   bh_rec      ptr      current mission record (PS2: DAT_005f5514)
 *   bh_table[10]         the 10 mission records (PS2: 0x003f8470, 0x18 bytes each)
 *   bh_done[10] bytes    mission completed flags (PS2: DAT_005bba14); see spec 6 for saving
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef signed long long s64;

/* ------------------------------------------------------------------ PSP globals */
/* BH/minikit-challenge mode flag. PS2 DAT_005f5518. 0 off, 1 running, 2 won, 3 time out (4 = set at hub load by 00125d3c) */
#define PSP_FLAG        (*(volatile int*)0x0025c324)
/* mission timer struct, 4 words {cur(float), prev(float), frac(float), frame counter}. PS2 DAT_005f5530. ticked by 001d8c90 */
#define PSP_TIMER       ((volatile float*)0x00384668)
/* pointer variable PTR_DAT_0025c4a0: value = game/level state struct. +0x120 = chapter index (-1 none), +0x130 = chapter record ptr (+0x2e flag byte, bit 0x10) */
#define PSP_GAME        (*(volatile int*)0x0025c4a0)
/* iGpffff9cf0 (gp-0x6310): base of character array, stride 0xf68. PS2 DAT_003f1fd8 */
#define PSP_CHARS       (*(volatile int*)0x0025c558)
/* iGpffffb634 (gp-0x49cc): number of character slots. PS2 DAT_005c4eb0 */
#define PSP_NCHARS      (*(volatile int*)0x0025de9c)
/* 8 player slot pointers (0 = empty). PS2 DAT_003e9278 */
#define PSP_PLAYERS     ((volatile int*)0x002498dc)
/* per-chapter time limit float table, stride 12 bytes (index chapter*3 floats). PS2 DAT_005bb7dc */
#define PSP_LIMIT_TAB   ((volatile float*)0x0036ea28)
/* next-level id variable (iGpffff9bb8, gp-0x6448). PS2 DAT_003f122c */
#define PSP_NEXT_LEVEL  (*(volatile int*)0x0025c420)
/* results screen struct (base s4 in 001475cc). +0x54 timer copy, +0x64 score copy, +0xf8 popup id (short) */
#define RES_BASE        0x00253a90
/* save block base (fp in 001475cc / s0 in 00147440). counters: +0x3d0 u16 (PS2 DAT_005bb9e0), +0x3d2 u8 (PS2 DAT_005bb9e2) */
#define SAVE_BASE       0x0036e880
#define SAVE_COUNT16    (*(volatile u16*)(SAVE_BASE + 0x3d0))   /* 0x0036ec50 */
#define SAVE_COUNT8     (*(volatile u8*) (SAVE_BASE + 0x3d2))   /* 0x0036ec52 */
/* award id table: PS2 DAT_003f2a84 (value 7) == PSP 0x00253bbc (value 7, read from BOOT.BIN) */
#define PSP_AWARD7      (*(volatile int*)0x00253bbc)

/* ------------------------------------------------------------------ PSP functions */
#define psp_set_state       ((void(*)(int))0x00110764)      /* PS2 FUN_0036df00: flag=n, screen 0x17, ("MK-Panel" if n==3). n==2 is exactly the PS2 win branch of FUN_0036db70 */
#define psp_start_flag      ((void(*)(void))0x00110730)     /* PS2 FUN_0036dea8 without the record: flag=1, timer reset, rand seed */
#define psp_find_char       ((int(*)(int,u32,int,int,int))0x001351f8) /* PS2 FUN_00292108(id,mask,notowned,need0x1000,notchild) */
#define psp_cur_screen      ((int(*)(void))0x0010ac38)      /* PS2 FUN_002629e8: id of top screen, -1 none */
#define psp_timer_tick      ((void(*)(volatile float*))0x001d8c90)  /* adds frame dt to a timer struct */
#define psp_add64           ((void(*)(u32 ptr,int hi,int lo,int hi2,int z))0x0013dc30) /* PS2 FUN_0029cfc0, args as PSP 001475cc passes them */
#define psp_preload_sound   ((void(*)(const char*,void*,void*))0x0015a3cc) /* PS2 FUN_001eb9e8 wrapper, used by 0015b84c */
#define psp_award           ((void(*)(int))0x00008ea0)      /* PS2 FUN_0010b7b0 */

/* the string "Victory" exists in BOOT.BIN at 0x00231c8c (also 0x00229240) */
#define STR_VICTORY ((const char*)0x00231c8c)

/* ------------------------------------------------------------------ BH data */
/* PS2 record layout, 0x18 bytes (read from SLUS_214.09 0x003f8470) */
typedef struct BhMission {
    short target_char;   /* +0x00 char-table id of the TARGET (R2D2=3, ObiWan=51, Chewie=11, Leia=18, Ackbar=206, Yoda=5, C3PO=7, Lando=23, Luke=30, Han=28) */
    short level;         /* +0x02 PS2 level id (3,12,23,34,79,144,105,107,21,77): must be remapped to PSP level ids by the "levels" helper */
    short name_txt;      /* +0x04 text id 35..44 */
    short desc_txt;      /* +0x06 text id 301,304,...,328 (3 lines each) */
    int   unk_a;         /* +0x08 250000, never read by any PS2 code */
    int   unk_b;         /* +0x0c  50000, never read */
    short time_limit;    /* +0x10 180 seconds */
    unsigned char index; /* +0x12 PS2 file image has 0 here for ALL ten (bug in retail PS2); we set the real index */
    unsigned char pad[5];
} BhMission;

extern BhMission bh_table[10];      /* initialised data, index fixed up */
extern u8        bh_done[10];       /* PS2 DAT_005bba14 */
int       bh_active;                /* new */
BhMission *bh_rec;                  /* new, PS2 DAT_005f5514 */

/* ------------------------------------------------------------------ mission start (called by the BH menu piece / restart hook) */
void bh_start(int idx)              /* PS2 FUN_0036dea8 */
{
    bh_rec    = &bh_table[idx];
    bh_active = 1;
    psp_start_flag();               /* flag=1, timer reset to 0, seed */
}

float bh_time_limit(void)           /* seconds; used by time-out, HUD (00143bc4) and results */
{
    return (float)bh_rec->time_limit;  /* PS2 003413e8: per-mission override (always 0) else table +0x10 */
}

/* ------------------------------------------------------------------ WIN: called every frame from the end of 0013a5c4 (hook H1) */
/* PS2: FUN_0036db70, gated by (flag != 0 && record != 0) in FUN_00289898 */
void bh_win_check(void)
{
    u32 tlo, thi;
    int i, t;

    if (!bh_active || bh_rec == 0) return;
    if (PSP_FLAG != 1) return;                         /* PS2 had no ==1 test; added so time-out(3)/win(2) cannot be re-triggered */
    if (PSP_TIMER[0] < 3.0f) return;                   /* PS2 "3.0 <= DAT_005f5530": ignore first 3 seconds */
    if (psp_cur_screen() == 0x17) return;              /* PS2 "!= 0x15": result screen already queued (PSP screen ids are +2) */

    t = psp_find_char(bh_rec->target_char, 0, 0, 1, 0);
    if (t) {                                           /* target entity found: its collision bit (64 bit at +0x1f8) */
        tlo = *(volatile u32*)(t + 0x1f8);
        thi = *(volatile u32*)(t + 0x1fc);
    } else {                                           /* not found: OR of the bits of every unowned AI entity */
        int base = PSP_CHARS, n = PSP_NCHARS;
        tlo = thi = 0;
        for (i = 0; i < n; i++) {
            int c = base + i * 0xf68;
            if ((*(volatile u32*)(c + 0x20c) & 0x101) == 0x101 &&   /* PS2 mask 0x100100000000 = bit32|bit40 */
                *(volatile u8*)(c + 0x29b) == 0 &&
                *(volatile u8*)(c + 0x290) == 0xff) {
                tlo |= *(volatile u32*)(c + 0x1f8);
                thi |= *(volatile u32*)(c + 0x1fc);
            }
        }
    }
    for (i = 0; i < 8; i++) {
        int p = PSP_PLAYERS[i];
        if (p == 0) continue;
        if ((*(volatile u32*)(p + 0x20c) & 0x80) == 0) continue;     /* PS2 bit 39 of +0x208 */
        /* player's "touched" set (+0x200, 64 bit) contains target's bit => target defeated/captured */
        if ((*(volatile u32*)(p + 0x200) & tlo) || (*(volatile u32*)(p + 0x204) & thi)) {
            psp_set_state(2);        /* == PS2 body of 0036db70: flag=2, rand, active-player toggle, screen 0x17, clear 0xdfbc... */
            return;
        }
    }
}

/* ------------------------------------------------------------------ LOSE: replaces the block 001d8e6c..001d8ed8 of 001d8cf0 (hook H2) */
/* PS2: part of FUN_003413e8. Original PSP code ticks the timer and compares with DAT_0036ea28[chapter*3]. */
void bh_timer_tick(void)
{
    int g, ch, rec;
    float limit;

    if (PSP_FLAG != 1) return;
    g  = PSP_GAME;
    ch = *(volatile int*)(g + 0x120);
    if (ch == -1) return;
    rec = *(volatile int*)(g + 0x130);
    if ((*(volatile u8*)(rec + 0x2e) & 0x10) == 0) return;
    psp_timer_tick(PSP_TIMER);
    limit = (bh_active && bh_rec) ? bh_time_limit() : PSP_LIMIT_TAB[ch * 3];
    if (!(PSP_TIMER[0] < limit))      /* original: c.lt.s timer,limit -> skip; else 00110764(3) */
        psp_set_state(3);             /* time out: flag=3, screen 0x17, plays "MK-Panel" */
}

/* ------------------------------------------------------------------ SCORE / RESULTS: hook H3 at 00147d6c in 001475cc */
/* Called only when the results block runs with flag == 2 (win).  Returns -1 if not a BH mission
 * (trampoline then runs the original code), else 0/1 = "first time this mission is completed"
 * (trampoline puts it in s0, zero in s1 and jumps to 00147e64). */
int bh_results(void)
{
    int first, idx;
    float par;
    int bonus;

    if (!bh_active || bh_rec == 0) return -1;
    idx   = bh_rec->index;
    first = (bh_done[idx] == 0);
    if (first) {                                    /* PS2 0029d4d8 l.297-303 */
        SAVE_COUNT16 += 2;                          /* DAT_005bb9e0 += 2 */
        SAVE_COUNT8  += 1;                          /* DAT_005bb9e2 += 1 */
        *(volatile short*)(RES_BASE + 0xf8) = 0x32; /* popup id: PS2 0x31, PSP ids are +1 (0x32 is what PSP's own win block uses) */
        bh_done[idx] = 1;
    }
    /* time bonus: (par - timer) * 150, never below 150 (PS2: 0x96) */
    par   = (float)bh_rec->time_limit;
    bonus = (int)(par - *(volatile float*)(RES_BASE + 0x54)) * 0x96;
    if ((s64)bonus < 0x96) bonus = 0x96;
    psp_add64(RES_BASE + 0x64, bonus >> 31, bonus, bonus >> 31, 0);   /* same call shape as PSP 00147e5c */
    return first;
}

/* ------------------------------------------------------------------ script variables MissionMode / MissionWon (hook H4: table getters at 0x001b83c0 / 0x001b83c8) */
/* PS2 getters: MissionMode = (flag != 0) ? 1.0 : 0.0 ; MissionWon = (flag == 2) ? 1.0 : 0.0.  PSP stubs return constant 0.0. */
float bh_get_MissionMode(void) { return (bh_active && PSP_FLAG != 0) ? 1.0f : 0.0f; }
float bh_get_MissionWon(void)  { return (bh_active && PSP_FLAG == 2) ? 1.0f : 0.0f; }

/* ------------------------------------------------------------------ preload "Victory" sound: hook H5 at 0015c2d0 (0015b84c) */
void bh_preload_victory(const char *unused, void *list, void *count)
{   /* PS2 002b2ac8: if (flag != 0) add "Victory".  s5 = list, s4 = count are live in 0015b84c */
    if (PSP_FLAG != 0)
        psp_preload_sound(STR_VICTORY, list, count);
}

/* ------------------------------------------------------------------ restart (hook H6, the jal at 00147364 in 00147288) */
void bh_restart_hook(int chapter)
{   /* PS2 002a6e20: if (BH) { FUN_0036dea8(rec idx); level = rec->level } */
    if (bh_active && bh_rec) {
        PSP_NEXT_LEVEL = bh_rec->level;      /* PSP level id (after remapping) */
        bh_start(bh_rec->index);
    } else {
        psp_start_flag();                    /* original callee, arg ignored */
    }
}

/* ------------------------------------------------------------------ keep minikit code from ending a BH mission (hook H7: jal at 0014166c in 00141384) */
void bh_set_state_guard(int s)
{
    if (!bh_active) psp_set_state(s);
}

/* ------------------------------------------------------------------ level change (hook H8 at 000f5fd4 in 000f58e0) */
void bh_level_change_hook(void)
{   /* 000f58e0 just cleared DAT_0025c324 when the destination chapter lacks bit 0x10 (PS2 FUN_00247098 same) */
    if (PSP_FLAG == 0) bh_active = 0;
}

/* ------------------------------------------------------------------ 10/10 award (hook H9 at 00147548 in 00147440) */
int bh_done_count(void)             /* PS2 FUN_0036dfc0 */
{
    int i, n = 0;
    for (i = 0; i < 10; i++) if (bh_done[i]) n++;
    return n;
}
void bh_award_check(void)           /* PS2 002a7010: if (count == 10) award DAT_003f2a84 */
{
    if (bh_done_count() == 10) psp_award(PSP_AWARD7);
}
/* NOT drafted: 00110338 (PS2 00264698) must add 2 to SAVE_COUNT16 and 1 to SAVE_COUNT8 per bh_done[i] != 0 when it recomputes the counters after load/new game. */

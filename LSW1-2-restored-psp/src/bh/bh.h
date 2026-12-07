/* bh.h - shared contract for the Bounty Hunter (BH) restore, LEGO Star Wars II PSP (ULUS10155).
 *
 * Every module (bh_<name>.c) includes this and ONLY uses the names below to talk to other
 * modules. Game functions/globals are declared in game.h and resolved by game_syms.txt
 * (Ghidra addresses of BOOT.BIN; the patcher turns them into PRX relocations).
 *
 * Rules
 *  - Never test the shared PSP flag (GAME_BH_FLAG, Ghidra 0x0025c324) alone: the PSP reuses it
 *    for Challenge mode. BH behaviour is gated on bh_on().
 *  - No gp-relative data of our own (-G0); never touch $gp.
 *  - Floats: single precision only (Allegrex FPU). No doubles, no libc.
 *  - Hook handlers have the inject.py signature: void handler(u32 *regs)  (regs[0..31] = GPRs,
 *    regs[32] = hi, regs[33] = lo; writes are restored into the CPU on return).
 */
#ifndef BH_H
#define BH_H

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef signed char    s8;
typedef short          s16;
typedef int            s32;

#define BH_COUNT 10

/* --wrap PRE/POST handlers (tools\inject.py --wrap, see BUILD.md "ABI fix"): void f(u32 *regs), regs[] = full register
 * file of the call site (same layout as --hook).  Indices of the registers the wrappers use: */
#define W_V0   2
#define W_V1   3
#define W_A0   4
#define W_A1   5
#define W_A2   6
#define W_A3   7
#define W_T0   8
#define W_T1   9
#define W_T2   10
#define W_T3   11
#define W_SKIP 67      /* PRE sets regs[W_SKIP] = 1: do not call the original; provide v0/v1/f0 (regs[34]) yourself */

/* PS2 mission record, 0x18 bytes (PS2 SLUS_214.09 @ 0x003f8470; see work\bh_map\spec_ids.md). */
typedef struct bh_record {
    s16 target_char;  /* +0x00 char-table id of the TARGET; ids identical on PSP           */
    s16 level;        /* +0x02 level id; identical on PSP (3,12,23,34,79,144,105,107,21,77) */
    s16 name_txt;     /* +0x04 text id 35..44 "MISSION n: <target>"                         */
    s16 desc_txt;     /* +0x06 first of 3 briefing paragraphs (301,304,...,328)             */
    s32 unk_a;        /* +0x08 250000, never read on PS2                                    */
    s32 unk_b;        /* +0x0c  50000, never read on PS2                                    */
    s16 time_limit;   /* +0x10 seconds (180 for all ten)                                    */
    u8  index;        /* +0x12 0 in the PS2 image (retail bug); we store the real index     */
    u8  pad[5];
} bh_record;

/* Defined in bh_core.c */
extern const bh_record bh_table[BH_COUNT];

/* Run-time state (bh_core.c). */
extern volatile s32 bh_mode;              /* 1 = the current flagged run is a BH mission           */
extern volatile s32 bh_index;             /* 0..9, -1 = none                                       */
extern const bh_record *volatile bh_mission;  /* &bh_table[bh_index] or 0                          */
extern volatile s32 bh_keep_next;         /* one-shot: keep bh_mode across the next flag-start     */
extern volatile u32 bh_shuffle_seed;      /* co-op: host-chosen seed so both PSPs shuffle the same */

/* Defined in bh_coexist.c: bh_on() as snapshotted when the results code copied the flag (001475cc).
 * Results code treats a run as BH iff (GAME_result_flag != 0 && bh_saved). */
extern volatile s32 bh_saved;

/* bh_on(): a BH mission is running = our marker AND the shared game flag is non-zero. */
int  bh_on(void);
/* Game-flag state while bh_on(): 1 running, 2 target caught (win), 3 time out, 4 leaving. */
int  bh_flag_state(void);

/* Start mission idx: sets bh_* state + keep_next, then calls the game's flag-start
 * (GAME_bh_flag_start, Ghidra 0x00110730, which sets the shared flag to 1). The caller
 * (menu or restart) then requests the level load. */
void bh_start(int idx);
/* Forget BH state (called when a non-BH flag start / hub return happens). */
void bh_clear(void);

/* Time limit for the HUD/timeout code: mission record +0x10 when bh_on(), else -1. */
int   bh_time_limit_secs(void);
float bh_time_limit_f(void);

/* Persistent completion bits: bits 0..9 of the u16 at Ghidra 0x0036ec1e in the save block
 * (see spec_save.md). Covered by the game's own checksum; new game zeroes it. */
int  bh_is_done(int idx);
void bh_set_done(int idx);
int  bh_done_count(void);

#endif

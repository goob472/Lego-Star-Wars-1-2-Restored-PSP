/* bh_crowd.c - Cantina wandering crowd, restored to the PS2 behaviour.
 *
 * PS2 (SLUS_214.09): every frame the hub calls FUN_002571d0 (from FUN_002aec88). While the player is in the
 * Cantina (area 0xb0), the game is idle, nothing is pending and the level pool still has more than 4/27 of
 * its size free, it picks ONE character that is not loaded yet and streams it in on the loader thread
 * (FUN_0010d7b0(FUN_00256f88)): first barman, jabba, moseisleycitizen, cantinaaliens, womprat, then a random
 * unlocked character (char table flag 0x2000 clear, not weirdo1/2, has a model that is not a vehicle).
 * FUN_00256f88 loads it with "keep what is loaded" set, records it as the last loaded one and clears pending.
 * The hub script (level1.scp) keeps spawning type=RandomMap creatures (up to 20/25), and the RandomMap picker
 * (PSP 001523e0) chooses among loaded characters that are not already in the room, so the crowd fills up with
 * the player's unlocked characters as they stream in.
 *
 * PSP (ULUS10155): TT kept the gate checks in FUN_001000c0 (same call site in the hub update 001569e8) and the
 * consumer of "last loaded" (00152678 -> 0015b84c), but cut the picker and the loader, so the hub only ever has
 * the two players loaded and the crowd never appears.  This module replaces 001000c0 with a port of the PS2
 * picker and queues a port of the PS2 loader on the game's own loader thread (0000a7a4), as the PS2 did.
 *
 * PS2 -> PSP map: 002629e8->0010ac38 (state), 3e4b98/4b8c/4b90 -> 0025c060/054/058 (gp-0x6808/-0x6814/-0x6810),
 * 3e9f70/f74 -> 0025c1a0/1a4 (pending/last), 3e4bf8/4c00/4aac -> 0025c0a4/0a8/bf74 (pool cur/end/size),
 * 0010d7a0/7b0 -> 0000a79c/a7a4 (loader busy/queue), 0021ee30 -> 000e1a54 (loaded), 00256730 -> 000ff7a0
 * (unlocked), 3e4db4 -> 00245418 (char flags), 005a900c -> 003708dc (model slot), 3e9f00 -> 0024a480,
 * 0026a5b8 -> 0010fdd8 (rand), 3e3264/3268/3f4424 -> 0025becc/0025bed0/0025cc38, 0021b480 -> 000e4698.
 */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"

extern volatile s32 GAME_crowd_pending;     /* 0x0025c1a0 char id being streamed, -1 none (PS2 DAT_003e9f70) */
extern volatile s32 GAME_crowd_last;        /* 0x0025c1a4 char id just loaded, -1 none (PS2 DAT_003e9f74)    */
extern volatile s32 GAME_hub_busy_a;        /* 0x0025c060 (PS2 DAT_003e4b98) must be 0                       */
extern volatile s32 GAME_hub_busy_b;        /* 0x0025c054 (PS2 DAT_003e4b8c) must be 0                       */
extern volatile s32 GAME_hub_ready;         /* 0x0025c058 (PS2 DAT_003e4b90) must be != 0                    */
extern volatile u32 GAME_pool_cur;          /* 0x0025c0a4 level pool allocation pointer                      */
extern volatile u32 GAME_pool_end;          /* 0x0025c0a8 level pool end                                     */
extern volatile s32 GAME_pool_size;         /* 0x0025bf74 level pool size                                    */
extern volatile s32 GAME_chars_keep;        /* 0x0025becc 1 = loader keeps the characters already loaded     */
extern volatile u32 GAME_chars_alt;         /* 0x0025bed0 loader mode flag, set like 000f742c does          */
extern volatile s32 GAME_chars_alt_src;     /* 0x0025cc38                                                    */
extern u8           GAME_char_table[];      /* 0x00245414 stride 0x48, +4 flags                              */
extern u8           GAME_char_runtime[];    /* 0x003708dc stride 0x11c, s16 model slot at +0                 */
extern u8 *volatile GAME_model_table_ptr;   /* 0x0024a480 entries 0x10, byte +2 = type (4 = vehicle)         */
extern u8 *volatile GAME_level_ptr;         /* 0x0025c4a0 current area, +0x11c = 0xb0 in the Cantina         */
s32 GAME_game_state(void);                  /* 0x0010ac38                                                    */
s32 GAME_loader_busy(void);                 /* 0x0000a79c                                                    */
extern void GAME_loader_queue(void);        /* 0x0000a7a4 (fn, arg, p3, p4): run fn on the loader thread     */
extern void GAME_chars_load(void);          /* 0x000e4698 (list, perm, &pool_cur, pool_end, flag)            */
extern void GAME_char_is_loaded(void);      /* 0x000e1a54 (id) -> record or 0                                */
int GAME_char_unlocked(int id);             /* 0x000ff7a0                                                    */
extern volatile u32 GAME_rand_state;        /* 0x0025c2d8 gp-0x6590, state of the game LCG 0010fdd8          */

extern volatile u32 GAME_net_coop_active;   /* 0x003ace34 co-op session running (FUN_00209094)               */
extern volatile u32 GAME_net_state;         /* 0x003ace18 session state: 5 = lost                           */
extern volatile u32 GAME_frame_counter;     /* 0x0025c0e4 lockstep frame counter (net_fix.c)                 */
extern int GAME_sceKernelDelayThread(u32 usec);

/* CO-OP: both consoles simulate the Cantina in lockstep, so the crowd must change on the same frame on both, or the
 * NPCs (and anything that touches them, players included) drift apart.  Streaming time differs per console, so in
 * co-op a character is picked on a known frame, loaded in the background, and only handed to the game
 * (GAME_crowd_last) COOP_PUBLISH_FRAMES later; a console that is not done loading by then waits for its loader.
 * The pick uses the game's own (lockstep) random state at that frame, so both consoles pick the same character. */
#define COOP_PUBLISH_FRAMES 300   /* 5 s at 60 fps: loads rarely take longer, so the other console rarely has to wait */
static volatile int coop_loaded;            /* set by the loader thread                                      */
static u32 coop_publish_at;
static volatile int coop_agreed;            /* the pending character was picked in the session that is running: it waits for its frame.
                                             * One picked alone is handed out when it is loaded; see bh_crowd_frame. */
#define IN_SESSION() (GAME_net_coop_active && GAME_net_state != 5)

#define HUB_LEVEL_ID 0xb0
#define CHR_COUNT    0xf0

static int is_loaded(int id)
{
    bh_args A = BH_ARGS0; bh_ret R;
    A.i[0] = (u32)id;
    bh_call((void *)GAME_char_is_loaded, &A, &R);
    return R.v0 != 0;
}

/* who can walk about in a hub: a character with a model that is no vehicle, unlocked in LSW2 or, in a build with LSW1, as his LSW1 self there (#145).
 * Type 4 of the model table: the vehicles, and LSW1's characters, which LSW2 has for players with a save of LSW1; on the PS2 they never walk about.
 * Here they do, if they are in LSW1's own list. */
int lsw1_twin_state(int id) __attribute__((weak));          /* lsw1_crowd.c: 0 = not in LSW1's list, 1 = locked there, 2 = unlocked, 3 = here already as that one */
int bh_crowd_can(int id)
{
    const u8 *mt = GAME_model_table_ptr; s16 slot; int twin;
    if (*(volatile u32 *)(GAME_char_table + 4u + (u32)id * 0x48u) & 0x2000u) return 0;
    if ((u32)(id - 0xa2) < 2u) return 0;                                         /* weirdo1 / Weirdo2 */
    slot = *(volatile s16 *)(GAME_char_runtime + (u32)id * 0x11cu);
    if (slot == -1 || !mt) return 0;
    twin = lsw1_twin_state ? lsw1_twin_state(id) : 0;
    if (twin == 3 || (mt[(u32)(s32)slot * 0x10u + 2u] == 4 && !twin)) return 0;
    return GAME_char_unlocked(id) || twin == 2;
}

/* PS2 FUN_00256f88, run on the loader thread */
static u16 load_list[4];
void bh_crowd_load(void)
{
    bh_args A = BH_ARGS0; bh_ret R;
    load_list[0] = (u16)GAME_crowd_pending; load_list[1] = 1; load_list[2] = 0xffff; load_list[3] = 0;
    GAME_chars_keep = 1;
    GAME_chars_alt = (GAME_chars_alt_src == 0);
    A.i[0] = (u32)load_list; A.i[1] = 0; A.i[2] = (u32)&GAME_pool_cur; A.i[3] = GAME_pool_end; A.i[4] = 1;
    bh_call((void *)GAME_chars_load, &A, &R);
    /* PS2 then loads the character's icon .gsc; the PSP hub already has stuff\icons\starwars_icons_all.gsc */
    if (coop_agreed) { coop_loaded = 1; return; }   /* co-op: published by bh_crowd_tick on a fixed frame */
    GAME_crowd_last = GAME_crowd_pending;
    GAME_crowd_pending = -1;
}

/* wrap 000f6638, every round of the main loop, also while the game is paused (bh_crowd_tick is not called then).  While a character is pending the
 * Cantina cannot be left (000f6538):
 * - one that was loaded for a session that is lost or being left is handed out, its agreed frame never comes (Quit stayed on its menu for ever);
 * - one picked alone that is still being loaded when a session begins is waited for on the session's first frame, the other console waits in
 *   lockstep: both have to leave for the common load of the Cantina, which starts the crowd anew, on the same frame.  A console that leaves later
 *   waits for buttons that nobody sends any more, until the connection counts as lost. */
void bh_crowd_frame(u32 *regs)
{
    (void)regs;
    if (coop_agreed && IN_SESSION()) return;
    coop_agreed = 0;
    while (GAME_crowd_pending != -1) {
        if (coop_loaded) { coop_loaded = 0; GAME_crowd_last = GAME_crowd_pending; GAME_crowd_pending = -1; break; }
        if (!IN_SESSION()) break;
        GAME_sceKernelDelayThread(1000);
    }
}

/* replaces PSP 001000c0 (port of PS2 FUN_002571d0) */
void bh_crowd_tick(void)
{
    static const u8 first[5] = { 0x10, 0xb2, 0xa4, 0xc5, 0xa1 };   /* barman, jabba, moseisleycitizen, cantinaaliens, womprat */
    static u16 cand[CHR_COUNT];
    s32 st = GAME_game_state();
    u32 need;
    int i, n = 0;
    if (!GAME_level_ptr || *(volatile s32 *)(GAME_level_ptr + 0x11c) != HUB_LEVEL_ID) return;
    if (GAME_hub_busy_a != 0) return;
    if (st == 0xe || st == 0xa || st == 0x10 || st == 0x11 || st == 0x12) return;   /* PSP values of PS2 0xc,0xa,0xe..0x10 (kept from 001000c0) */
    if (coop_agreed && IN_SESSION() && GAME_crowd_pending != -1) {   /* co-op: publish on the agreed frame */
        if ((s32)(GAME_frame_counter - coop_publish_at) < 0) return;
        while (!coop_loaded) GAME_sceKernelDelayThread(1000);       /* the other console waits in lockstep */
        coop_loaded = 0;
        GAME_crowd_last = GAME_crowd_pending;
        GAME_crowd_pending = -1;
        return;
    }
    if (GAME_hub_busy_b != 0 || GAME_hub_ready == 0) return;
    if (GAME_crowd_pending != -1 || GAME_crowd_last != -1) return;
    if (!GAME_net_coop_active && GAME_loader_busy() != 0) return;  /* co-op: timing-dependent, the loader queues anyway */
    need = ((u32)(s32)((float)GAME_pool_size * 0.14814815f) + 0x3ffu) & 0xfffffc00u;
    if (GAME_pool_end - GAME_pool_cur < need) return;

    for (i = 0; i < 5; i++)
        if (!is_loaded(first[i])) { cand[0] = first[i]; n = 1; break; }
    if (n == 0) {
        for (i = 0; i < CHR_COUNT; i++) if (!is_loaded(i) && bh_crowd_can(i)) cand[n++] = (u16)i;
    }
    if (n <= 0) return;
    i = 0;
    if (n > 1) {
        /* same LCG and index formula as PS2 (FUN_0026a5b8 = PSP 0010fdd8), but on a private state seeded from the
         * game's state WITHOUT advancing it: streaming finishes at different times on the two co-op consoles, and
         * the game's own random sequence must not depend on that (stock PSP co-op makes the same rand calls on both). */
        static u32 st;
        if (GAME_net_coop_active) st = 0;                            /* co-op: no per-console history */
        st = ((st ^ GAME_rand_state) * 0x24cdu + 1u) & 0xffffu;
        i = (int)(st / (0xffffu / (u32)n + 1u));
    }
    coop_agreed = IN_SESSION(); coop_loaded = 0; coop_publish_at = GAME_frame_counter + COOP_PUBLISH_FRAMES;
    GAME_crowd_pending = cand[i];
    {
        bh_args A = BH_ARGS0; bh_ret R;
        A.i[0] = (u32)bh_crowd_load;
        bh_call((void *)GAME_loader_queue, &A, &R);
    }
}

/* bh_chars.c - BH missions: hunter pool (who the players control) built in the level char loader.
 * Port of work\bh_map\draft_chars.c / spec_chars.md. */
#include "bh.h"
#include "game.h"
#include "bh_chars.h"

#define BH_TEAM_MAX 8       /* player-list cap (PS2 list A cap 8); lower if PSP RAM is short */
#define CHR_COUNT   0xf0
#define CHR_STRIDE  0x48u
#define CHR_F_BOUNTY 0x01000000u

typedef struct { u16 id; u16 flag; } bh_CharEntry;

/* ---- game symbols (addresses in game_syms_chars.txt) ---- */
extern u8           GAME_char_table[];        /* 0x00245414, stride 0x48, +4 = flag word          */
extern u8           GAME_char_runtime[];      /* 0x003708dc, stride 0x11c, s16 model slot at +0    */
extern u8 *volatile GAME_model_table_ptr;     /* 0x0024a480, entries 0x10 bytes, +2 = type         */
extern bh_CharEntry GAME_char_list_A[];       /* 0x00388128, 8 entries + terminator slot           */
extern volatile s32 GAME_char_list_A_n;       /* 0x0025e048 (gp-0x4820)                            */
s32 GAME_rand(void);                          /* 0x0010fdd8, LCG s=(s*0x24cd+1)&0xffff, returns s  */

u16 bh_pool[BH_POOL_MAX];
int bh_pool_n;

/* Pool = port of the loop at the end of PS2 FUN_0027e590. */
static int bh_collect_pool(u16 *out, int max)
{
    int i, n = 0;
    const u8 *mt = GAME_model_table_ptr;
    for (i = 0; i < CHR_COUNT && n < max; i++) {
        s16 slot;
        u32 flags = *(volatile u32 *)(GAME_char_table + 4u + (u32)i * CHR_STRIDE);
        if ((flags & CHR_F_BOUNTY) == 0)
            continue;
        slot = *(volatile s16 *)(GAME_char_runtime + (u32)i * 0x11cu);
        if (slot == -1)
            continue;
        if (mt[(u32)(s32)slot * 0x10u + 2u] == 4)
            continue;
        out[n++] = (u16)i;
    }
    return n;
}

/* rand: game LCG when *priv == 0, else private copy of the same LCG seeded by bh_shuffle_seed
 * (co-op: identical order on both consoles). State is passed in, no static data. */
static s32 bh_rand(u32 *st, int priv)
{
    if (priv) {
        *st = (*st * 0x24cdu + 1u) & 0xffffu;
        return (s32)*st;
    }
    return GAME_rand();
}

/* PS2 FUN_00306300 shuffle. */
static void bh_shuffle(u16 *p, int n, u32 seed)
{
    int k;
    u32 st = seed & 0xffffu;
    int priv = (seed != 0);
    if (n <= 2)
        return;
    for (k = n * 3; k > 0; k--) {
        s32 a = bh_rand(&st, priv) / (0xffff / n + 1);
        s32 b = bh_rand(&st, priv) / (0xffff / (n - 1) + 1);
        s32 j = (a + b) % n;
        u16 t = p[a];
        p[a] = p[j];
        p[j] = t;
    }
}

/* HOOK: loader 0019d1f8 at 0x0019d378 (after counts reset, before the level .txt parse).
 * Builds + shuffles the pool, pre-fills player list A with the hunters padded with 0xffff to 8 and
 * sets the A count to 8 so the ",player" appends (A_count < 8) never happen. */
void bh_chars_loader_hook(u32 *regs)
{
    int n, i, team;
    bh_CharEntry *A = GAME_char_list_A;
    (void)regs;

    bh_pool_n = 0;
    if (!bh_on() || bh_mission == 0)
        return;

    n = bh_collect_pool(bh_pool, BH_POOL_MAX);
    if (n <= 0)
        return;                      /* nothing flagged: leave the level's own ",player" list */

    bh_shuffle(bh_pool, n, bh_shuffle_seed);
    bh_pool_n = n;

    team = n < BH_TEAM_MAX ? n : BH_TEAM_MAX;
    for (i = 0; i < 8; i++) {
        if (i < team) {
            A[i].id   = bh_pool[i];
            A[i].flag = 1;
        } else {
            A[i].id   = 0xffff;
            A[i].flag = 0;
        }
    }
    if (team == 1) {                 /* PS2 count==1 fix-up: P2 = copy of P1 */
        A[1].id   = A[0].id;
        A[1].flag = 1;
    }
    GAME_char_list_A_n = 8;          /* blocks ",player" appends */
    A[8].id = 0xffff;                /* terminator slot (0x00388148) */
}

/* NOTES
 * - Hooks kept: 1 (0x0019d378). Dropped (owned by gates, higher priority; G02/G03/G06a/G17):
 *   0x000f991c and 0x000fab10 (gate a0 -> gates G02/G03 at 000f9960/000fab08),
 *   0x00127ab8 and 0x00127ad8 (list D selection -> gates G06a wrap_00127a84).
 *   Hook 0019d378 is in the same function as gates' G17 (0019d660) but a different address; it is the
 *   producer of bh_pool, which G17 consumes. Kept deliberately.
 * - Needs from gates: G17 (bh_post_lists) must read bh_pool/bh_pool_n (extern from bh_chars.h) and the
 *   target as bh_mission->target_char; D = [bh_pool[0..n)] [target] [list C residents]. If it resets
 *   A (count 0 then refill) that is fine, this hook only needs bh_pool filled earlier. If n==1, the
 *   P2 duplicate (A[1]=A[0]) must be kept by G17 too (PS2 fix-up). G06a must put &list D in both lists.
 * - Gates' wrap must not need bh_on() free-play: menu must clear free play (0x0025c330) before start.
 * - Pool content depends on run-time model slot/type tests; fewer than 2 survivors -> P2 = P1.
 * - If PSP RAM is short, lower BH_TEAM_MAX (and cap D in gates).
 * - A count reads 8 instead of n after the loader (only readers 0019d1f8/00127ae8: same behaviour for n>=2),
 *   unless gates' G17 rewrites it.
 * - Co-op: net layer must set bh_shuffle_seed (nonzero, identical on both PSPs) before the level load.
 * - Restart of the same level skips the loader: bh_pool stays valid from the last run; bh_pool_n is only
 *   reset when the loader hook runs.
 */

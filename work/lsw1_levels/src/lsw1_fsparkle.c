/* lsw1_fsparkle.c - Force object sparkles 0x1a79b0: measure each Force group once per frame instead of once per piece.
 * The per-frame loop asks 0x168c04(piece, 0, centre, size) for every Force object. For a piece of a group (type 1) that
 * function walks all parts of the group, so a group of n pieces costs n*n part measurements: 16384 a frame for the 128
 * piece group of Retake_B (41% of a frame). When one of the parts measured carries flag 0x200 the function replaces the
 * piece's own box by the group's box and drops the piece's matrix: centre and size are then the same for all pieces of
 * the group. Those results are kept for the rest of the pass; nothing moves in between. Every other case (single
 * objects, groups without the flag) still goes to the game function. The output is bit-identical.
 *
 * Groups without the flag (#159, most of LSW1's): 0x168c04 first puts the piece's own box at sp+0x1c / sp+0x28, but its walk
 * over the group's parts uses the same words as scratch, so for such a group it went on with the last part's box in world
 * space and moved it by the piece's matrix as well. LSW1 (0x282eb0-0x2832a4) keeps the piece's box. In LSW1's areas l1fs_rule
 * skips the walk for them; LSW2's own levels keep the game's result. */
#include "bh.h"
#include "bh_abi.h"

#define RD32(p, o) (*(u32 *)((u32)(p) + (o)))
#define RD16(p, o) (*(u16 *)((u32)(p) + (o)))

extern void GAMEL1FS_memset(void *, u32, u32), GAMEL1FS_centre(u32, u32, u32 *, u32 *);
extern u8 GAMEL1FS_worldp[];

typedef struct { u32 key, v[4]; } fs_ent;                        /* key = pass << 8 | group; v = centre xyz, size */
static fs_ent fs_tab[16];
static u32 fs_own[16];                                          /* key of a group without the flag: each piece its own box */
static u32 fs_known;                                            /* set around our own calls: 1 = the group has no flag */
extern u32 lsw1_moves_on;                                       /* lsw1_moves.c: LSW1's levels and the Diner */
static u32 fs_pass;
volatile u32 l1fs_hits, l1fs_miss;                               /* test; miss: groups with the flag only (since #159) */
volatile u32 l1fs_check, l1fs_bad;                               /* test: check != 0 compares every reuse with the game's result */

void l1fs_begin(void *p, u32 v, u32 n)                           /* 0x1a79fc: memset(flags, 0, 12) at the start of the pass */
{
    GAMEL1FS_memset(p, v, n);
    fs_pass = (fs_pass + 1) & 0xffffff;
    if (!fs_pass) fs_pass = 1;
}

static void fs_game(u32 obj, u32 ch, u32 *pos, u32 *size)        /* through bh_call: 0x168c04 -> 0xfa58 does lv.q on its stack, */
{                                                                /* which must be 16-byte aligned (a C frame here is only 8) */
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = obj; a.i[1] = ch; a.i[2] = (u32)pos; a.i[3] = (u32)size;
    bh_call((void *)GAMEL1FS_centre, &a, &r);
}

static int fs_shared(u32 g)                                      /* same part tests as 0x168c04 */
{
    u32 t = RD32(*(u32 *)GAMEL1FS_worldp, 0x808) + g * 0x350, n = RD32(t, 0x340), i;
    for (i = 0; i < n; i++) {
        u32 f = RD16(RD32(RD32(t, i * 4), 0x40), 0xc);
        if ((f & 9) && !(f & 0x800) && (f & 0x200)) return 1;
    }
    return 0;
}

/* hook 0x168d4c, before `li a1,1 ; lw a0,4(a0) ; bnel a0,a1,<no group>` (a0 = type of the piece s6): */
void l1fs_rule(u32 *regs)
{
    static const u32 none[2];
    u32 ty = regs[4];
    if (!lsw1_moves_on || RD32(ty, 4) != 1) return;
    if (fs_known || !fs_shared(RD16(ty, 0xa))) regs[4] = (u32)none;      /* type read as 0: on with the piece's own box */
}

void l1fs_centre(u32 obj, u32 ch, u32 *pos, u32 *size)           /* 0x1a7be0: 0x168c04(obj, 0, pos, size) */
{
    u32 ty = RD32(obj, 0x40), g, key, k; fs_ent *e;
    if (RD32(ty, 4) != 1 || (g = RD16(ty, 0xa)) > 255) {
        if (lsw1_moves_on && (RD16(ty, 0xc) & 0x800)) { pos[0] = pos[1] = pos[2] = 0x49742400; *size = 0x3f800000; return; }     /* no target: see below */
        fs_game(obj, ch, pos, size); return;
    }
    e = &fs_tab[g & 15]; key = fs_pass << 8 | g;
    if (e->key == key) {
        l1fs_hits++;
        if (l1fs_check) {
            fs_game(obj, ch, pos, size);
            for (k = 0; k < 3; k++) if (pos[k] != e->v[k]) l1fs_bad++;
            if (*size != e->v[3]) l1fs_bad++;
            return;
        }
        pos[0] = e->v[0]; pos[1] = e->v[1]; pos[2] = e->v[2]; *size = e->v[3];
        return;
    }
    if (fs_own[g & 15] == key || !fs_shared(g)) {                /* no flag: once per pass, not once per piece */
        fs_own[g & 15] = key;
        if (lsw1_moves_on && (RD16(ty, 0xc) & 0x800)) {          /* not a Force target (#159): no sparkle, as if far away (0x1a7bf8) */
            pos[0] = pos[1] = pos[2] = 0x49742400; *size = 0x3f800000; return;                             /* 1e6, 1 */
        }
        fs_known = 1; fs_game(obj, ch, pos, size); fs_known = 0; return;
    }
    fs_game(obj, ch, pos, size); l1fs_miss++;
    e->key = key; e->v[0] = pos[0]; e->v[1] = pos[1]; e->v[2] = pos[2]; e->v[3] = *size;
}

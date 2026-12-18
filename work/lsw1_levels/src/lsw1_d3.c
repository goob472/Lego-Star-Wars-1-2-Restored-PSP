/* lsw1_d3.c - D3 (notes/D3.md): character model / name-lookup fixes for ids >= 240.
 *
 *  M1 wrap 0x127d1c `jal 0xf742c(list, 0, level)` in the level character load 0x127ae8 (called from 0x12e5f4 when the
 *     level changes). In free play (0x25c330 = 1, always the case in FR and in the Diner) 0x127a84 hands the model
 *     loader 0xe4698 the free-play party list 0x381a70 (built by party set-up 0x117b20: players + ability picks),
 *     NOT the level resident list 0x388150 that fr_mode.c's FR7 extends with Dexter/WA-7. So 240/241 never got a
 *     model slot (charsys+0x1c u16[id] stays 0xffff) and the .ai2 creature create 0xfa5d0 returned 0 (Diner DEXCHK).
 *     While FR is on we append 240/241 to the list for this one load call (u16 id, u16 1, -1 end, max 48 entries as
 *     0x117a80) and put the terminator back afterwards, so the free-play swap list (0x150a30, reads 0x381a70 with
 *     count gp-0x6530) and later loads never see them. The loaded slots stay until the next level load.
 *     In LSW1's areas and the Diner the same call also gets the Saucer when the list has a Yoda (#163): LSW1's list
 *     builder 0x240f10 adds it for him, the model of his hover chair (lsw1_moves.c lsw1_yoda_chair).
 *  M2 replace 0x1ad810 (.ai2 creature name -> id, callback gp-0x6ad8 used by the .ai2 loader at 0xd4efc): the stock
 *     loop keeps its index in a byte (`andi s1,s1,0xff` at 0x1ad870) and compares it with charsys+0 (= 303 in this
 *     build). Ids 256..302 were never found and a name not in the table looped forever (hang at area load).
 *  M3 replace 0x1ad7c4 (script char slot -> id, callback gp-0x6adc): the stock code returns `lh & 0xff`, so a script
 *     character with id >= 256 became id-256 (another character). Same results for ids < 256; 0xff stays "none".
 * All three run at load / script time only, nothing per frame. */
#include "bh.h"
#include "chars_lsw1.h"
#include "lsw1_gen.h"

int fr_on(void);                                  /* work/diner/src/fr_mode.c */
void lsw1_crowd_load(void);
void lsw1_fr_crowd_load(void);
void lsw1_hub_speeder_load(void);
int lsw1_chair_for(volatile s16 *l, int n);     /* lsw1_moves.c: the Saucer's number if the list needs it, else -1 */
extern volatile s32 GAME_next_level_d3;           /* 0x25c420 area being loaded */

extern volatile s16 GAMED3_fp_list[];             /* 0x00381a70 free-play model list {s16 id, u16 flag}, -1 end   */
extern volatile s16 *volatile GAMED3_level_chars; /* 0x0025c47c gp-0x63ec level char list (= 0x388150) for scripts */
extern u8 *volatile GAME_cur_area;                /* 0x0025c4a0 current area struct (+0x11c area id)             */

#define D3_FP_MAX   48          /* 0x117a80: `slti count,48` */
#define D3_DEXTER   240
#define D3_WA7      241
#define AREA_CANTINA 0xb0
#define AREA_DINER  59

static volatile s16 *d3_list;   /* list we extended during the current load call, or 0 */
static int d3_end;              /* its original length (terminator index)            */

static int d3_add(volatile s16 *l, int n, s16 id)
{
    int i;
    for (i = 0; i < n; i++) if (l[i * 2] == id) return n;
    if (n >= D3_FP_MAX) return n;               /* index n + terminator at n+1 <= 48 */
    l[n * 2] = id; l[n * 2 + 1] = 1;
    l[n * 2 + 2] = -1;
    return n + 1;
}

/* M1 PRE: a0 = model list. */
void lsw1_models_pre(u32 *regs)
{
    volatile s16 *l = (volatile s16 *)regs[W_A0];
    int n0 = 0, n, id;
    s32 ar = GAME_next_level_d3;
    d3_list = 0;
    if (bh_on() || l != GAMED3_fp_list) return;
    while (n0 < D3_FP_MAX && l[n0 * 2] != -1) n0++;
    if (l[n0 * 2] != -1) return;                /* not terminated where expected: leave it alone */
    n = n0;
    if (fr_on()) { n = d3_add(l, n, D3_DEXTER); n = d3_add(l, n, D3_WA7); }
    /* #163: with a Yoda, LSW1 loads the Saucer (his hover chair, lsw1_moves.c) - in LSW1's areas and the Diner */
    if ((ar >= LSW1_FIRST_AREA || ar == AREA_DINER) && (id = lsw1_chair_for(l, n)) >= 0) n = d3_add(l, n, (s16)id);
    if (n != n0) { d3_list = l; d3_end = n0; }
}
/* M1 POST: restore the free-play list (models stay loaded). */
void lsw1_models_post(u32 *regs)
{
    (void)regs;
    if (d3_list) { d3_list[d3_end * 2] = -1; d3_list = 0; }
    if (fr_on() && !bh_on() && GAME_next_level_d3 == 59) lsw1_crowd_load();       /* lsw1_crowd.c: the Diner's guests */
    if (fr_on() && !bh_on() && GAME_next_level_d3 >= 20 && GAME_next_level_d3 <= 24) lsw1_fr_crowd_load();   /* the FR spaceport's */
    if (!bh_on() && GAME_next_level_d3 == 0xb0) lsw1_hub_speeder_load();                                     /* the hub's speeder */
}

/* M2: replaces 0x1ad810. Same contract: case-insensitive table name -> id, -1 if absent. */
int lsw1_ai2_char_id(const char *name) { return lsw1_char_id(name); }

/* M3: replaces 0x1ad7c4 (a0 = u8 slot in the level char list). Ported from 0x1ad7c4..0x1ad80c without the final
 * `andi 0xff`. In the Cantina (area 0xb0) the slot is the id itself (0x1ad604's Cantina branch), as stock. */
int lsw1_script_char_id(int slot)
{
    volatile s16 *l;
    int id;
    slot &= 0xff;
    if (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == AREA_CANTINA) return slot;
    if (slot == 0xff) return 0xff;
    l = GAMED3_level_chars;
    if (!l) return 0xff;
    id = l[slot * 2];
    return id < 0 ? 0xff : id;
}

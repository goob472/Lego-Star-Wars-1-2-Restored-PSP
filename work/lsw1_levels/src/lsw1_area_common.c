/* lsw1_area_common.c - helpers for the ported LSW1 per-area code (see lsw1_area.h). */
#include "lsw1_area.h"

u8 *l1_char_find(s32 char_id)
{
    extern char GAMEL1_char_find_fn[];
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)char_id; a.i[1] = 1; a.i[2] = 1; a.i[3] = 1; a.i[4] = 0;
    bh_call((void *)GAMEL1_char_find_fn, &a, &r);
    return (u8 *)r.v0;
}

void l1_end_cut(const char *cut_name)
{
    u8 *area = GAME_cur_area;
    if (!area) return;
    if (GAME_freeplay) GAMEL1_level_end(area);
    else GAMEL1_play_cut(0, area, cut_name);
}

void l1_end_area(s32 next_area_id)
{
    u8 *area = GAME_cur_area;
    if (!area) return;
    if (GAME_freeplay) GAMEL1_level_end(area);
    else GAMEL1_goto_area(next_area_id);
}

void l1_boss_start_var(l1_boss *b, s32 id, const char *hearts_var)
{
    b->id = id; l1_latch_reset(&b->end);
    b->hearts = GAMEL1_var_get(GAMEL1_var_ctx, hearts_var, 0);
}

void l1_boss_start(l1_boss *b, s32 id) { l1_boss_start_var(b, id, "ShowHearts"); }

int l1_boss_beaten(l1_boss *b, float delay)
{
    return l1_latch_step(&b->end, GAMEL1_boss_defeated(b->id) != 0, delay);
}

void l1_boss_hud(l1_boss *b)
{
    u8 *c = l1_char_find(b->id);
    if (c && L1_VAR(b->hearts) == 1.0f) GAMEL1_hud_hearts(c);
}

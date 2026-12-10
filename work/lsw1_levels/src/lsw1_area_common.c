/* lsw1_area_common.c - helpers for the ported LSW1 per-area code (see lsw1_area.h). */
#include "lsw1_area.h"
#include "lsw1_hud.h"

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

/* Boss hearts: PSP 0x13fc14 (= LSW1 0x261a88) through l1_hud_hearts, i.e. bh_call. The Kamino_E hang was not a missing
 * area+0x1148 table (0x110b5c builds it for every area at load, 0x12edf8) but stack alignment: 0x13fc14 -> 0x13d6d8 /
 * 0x13f650 -> 0x13d984 -> 0xfab4 do VFPU lv.q/sv.q on 16-byte stack matrices, and our hook frames left sp 8 mod 16. */
void l1_boss_hud(l1_boss *b)
{
    u8 *c = l1_char_find(b->id);
    if (c && L1_VAR(b->hearts) == 1.0f) l1_hud_hearts(c);
}

void l1_reveal_when_done(u8 *const *objs, int n, s32 group)
{
    int i;
    if (group < 0 || group >= 128 || GAMEL1_revealed[group]) return;
    for (i = 0; i < n; i++) if (!L1_SPECIAL_DONE(objs[i])) return;
    GAMEL1_reveal(group);
}

/* look up n named animated objects (0x1a2704) */
void l1_find_specials(u8 *area, u8 **out, const char *const *names, int n)
{
    int i;
    for (i = 0; i < n; i++) out[i] = GAMEL1_special_find(area, names[i], 0);
}

u32 l1_type_id(const char *name)            /* what CreateCreatures "type=" does */
{
    u32 sl = GAMEL1_aitype_slot(name);
    return sl == 0xff ? 0xff : GAMEL1_aitype_id(sl);
}

u8 *l1_locator(const char *name)
{
    u8 *area = GAME_cur_area;
    return area ? GAMEL1_locator_find(*(u8 *volatile *)(area + 0x26c), name) : 0;
}

/* spawn an AI character (PSP 0x1b45e8 = LSW1 0x2bce18). snap 1 = put on the ground: PSP t2 != 0 -> 0xf87dc; LSW1 has it
 * the other way round, t2 == 0 -> 0x230f68 (0x2bce18 end), so LSW1's 0 is 1 here */
u8 *l1_spawn_ai(u32 type, const float *pos, u32 yaw, const char *script, void *locinfo, int snap)
{
    extern char GAMEL1_spawn_ai_fn[];
    bh_args a = BH_ARGS0; bh_ret r;
    if (type == 0xff || !pos) return 0;
    a.i[0] = type; a.i[1] = (u32)pos; a.i[2] = yaw & 0xffff; a.i[3] = (u32)script;
    a.i[4] = (u32)locinfo; a.i[5] = 0; a.i[6] = snap ? 1 : 0; a.i[7] = 0;
    bh_call((void *)GAMEL1_spawn_ai_fn, &a, &r);
    return (u8 *)r.v0;
}

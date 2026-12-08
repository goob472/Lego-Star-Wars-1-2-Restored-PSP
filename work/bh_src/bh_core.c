/* bh_core.c - mission table, BH state, start/clear, time limit, completion bits. */
#include "bh.h"
#include "game.h"

/* PS2 SLUS_214.09 @ 0x003f8470, re-read in spec_ids.md; +0x12 holds the real index here. */
const bh_record bh_table[BH_COUNT] = {
    {   3,   3, 35, 301, 250000, 50000, 180, 0, {0} },  /* R2-D2           BlockadeRunner_B  */
    {  51,  12, 36, 304, 250000, 50000, 180, 1, {0} },  /* Obi-Wan Kenobi  Tatooine_B        */
    {  11,  23, 37, 307, 250000, 50000, 180, 2, {0} },  /* Chewbacca       MosEisley_D       */
    {  18,  34, 38, 310, 250000, 50000, 180, 3, {0} },  /* Princess Leia   DeathStarRescue_C */
    { 206,  79, 39, 313, 250000, 50000, 180, 4, {0} },  /* Admiral Ackbar  HothEscape_C      */
    {   5, 144, 40, 316, 250000, 50000, 180, 5, {0} },  /* Yoda            EndorBattle_A     */
    {   7, 105, 41, 319, 250000, 50000, 180, 6, {0} },  /* C-3PO           CloudCityEscape_A */
    {  30, 107, 42, 322, 250000, 50000, 180, 7, {0} },  /* Lando           CloudCityEscape_C */
    {  23,  21, 43, 325, 250000, 50000, 180, 8, {0} },  /* Luke (Tatooine) MosEisley_B       */
    {  28,  77, 44, 328, 250000, 50000, 180, 9, {0} },  /* Han Solo        HothEscape_A      */
};

volatile s32 bh_mode = 0;
volatile s32 bh_index = -1;
const bh_record *volatile bh_mission = 0;
volatile s32 bh_keep_next = 0;
volatile u32 bh_shuffle_seed = 0;

int bh_on(void) { return bh_mode && GAME_bh_flag != 0; }
int bh_flag_state(void) { return bh_on() ? GAME_bh_flag : 0; }

void bh_start(int idx)
{
    if (idx < 0 || idx >= BH_COUNT) return;
    bh_index = idx;
    bh_mission = &bh_table[idx];
    bh_mode = 1;
    bh_keep_next = 1;          /* the flag-start entry hook must not clear us */
    /* Co-op: both PSPs must shuffle the hunter pool identically. Instead of sending a seed over
     * the network, derive it from the mission index, which both players share. Non-zero always. */
    bh_shuffle_seed = (0x5a17u + (u32)idx * 0x2f1bu) & 0xffffu;
    if (bh_shuffle_seed == 0) bh_shuffle_seed = 1;
    GAME_bh_flag_start();
}

void bh_clear(void)
{
    bh_mode = 0;
    bh_index = -1;
    bh_mission = 0;
    bh_keep_next = 0;
}

int bh_time_limit_secs(void) { return bh_on() ? bh_mission->time_limit : -1; }
float bh_time_limit_f(void) { return bh_on() ? (float)bh_mission->time_limit : -1.0f; }

int bh_is_done(int idx) { return (idx >= 0 && idx < BH_COUNT) ? (GAME_save_bh_bits >> idx) & 1 : 0; }
void bh_set_done(int idx) { if (idx >= 0 && idx < BH_COUNT) GAME_save_bh_bits |= (u16)(1u << idx); }
int bh_done_count(void)
{
    int n = 0;
    for (int i = 0; i < BH_COUNT; i++) n += bh_is_done(i);
    return n;
}

/* fr_mode.h - exported entry points of the free-roam (FR) route (fr_mode.c). */
#ifndef FR_MODE_H
#define FR_MODE_H

/* 1 while FR mode is on (Mos Eisley A-E / Dexter's Diner reached through the FR route). */
int fr_on(void);

/* Enter FR mode and load Dexter's Diner (area 59) directly, from any non-hub area (e.g. at the end of an LSW1
 * level). Call it ONCE, at the point where the game would otherwise pick the next area (it sets
 * GAME_next_level = 59 itself; while FR is on, FR6 also turns the level-end's next area into 59).
 * Does nothing in Bounty Hunter mode (bh_on()) or if FR is already on (then it only sets GAME_next_level = 59).
 * Sets up exactly what the Cantina walkway entry does (fr_enter):
 *   - area 59 in play mode: its cutscene flag (area record -4, 0x20) cleared; level index -> Mos Eisley (2), so
 *     the Diner loads under Mos Eisley (Dexter/WA-7 resident hook FR7, FR crawl skip FR4, no enemies FR3);
 *   - the players keep their current characters: Free Play party setup GAME_party_setup(char1, char2, 2, -1, 1)
 *     with the chars read from the player slots (+0xf22), slot chars 0x3839f8, fp mode 0x25c114 = 2,
 *     0x25c334 = 1, free play 0x25c330 = 1 (all restored by fr_exit when an area outside the FR set starts);
 *   - Diner terrain capacities (DINER_TERLIST / DINER_PLATFORMS);
 *   - studs: FR8 sets the Diner's player counters to the counter carried from the area just left
 *     (GAME_stud_carry 0x3707d0, saved by the game at area exit), "straight to the total" like the Cantina.
 *     LIMIT: from the Cantina that carry IS the total; from an LSW1 level end it is only that level's studs
 *     unless the Status screen has banked them first. The persistent stud total is not known yet (follow-up).
 * The Mos Eisley C/D path swaps of fr_enter are also made; they are harmless here and undone by fr_exit. */
void fr_diner_enter(void);

#endif

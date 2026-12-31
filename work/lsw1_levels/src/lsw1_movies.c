/* lsw1_movies.c - LSW1's intro movie among LSW2's (issue #218).
 *
 * The movie player 0x1919a0(number, ..) takes the file's name from a table of 22 names (0x254b88). LSW1's intro, made at install
 * time from the player's disc (LSW1-PSP/tools/pmf.py: movies\ntsc\lsw1intro.pmf), is number 22 here.
 *   - Trailers list (menu 3): {movie, name text} pairs up to -1, moved into the blob (moves_movies.txt). LSW2 lists BIONICLE
 *     Heroes, Star Wars and Thrillville; its own intro (0) was not in it. Now all five, by name.
 *   - The movie shown when nobody presses a button on the title screen or in its list (and at a return to the title from a finished
 *     demo) is LSW2's intro: now that or LSW1's, by chance. The game's own random numbers are left alone. */
#include "bh.h"

#define MOVIE_LSW2 0
#define MOVIE_LSW1 22
#define TXT_LSW1   814                        /* "LEGO Star Wars" (the levels' names) */
#define TXT_LSW2   368                        /* "LEGO Star Wars II", added by lsw1_install.py */

s16 lsw1_trailers[6][2] = { {1, 337}, {MOVIE_LSW1, TXT_LSW1}, {MOVIE_LSW2, TXT_LSW2}, {2, 338}, {3, 339}, {-1, 0} };
volatile s32 lsw1_movie_last = -1;            /* the movie shown last, read by tests */

extern u32 GAME_net_time_ms(void);            /* 0xf25d0: ms since the PSP was started */

/* wrap 0x00191a04: jal 0x5068(path, name); s3 = movie */
void lsw1_movie_name_pre(u32 *regs)
{
    lsw1_movie_last = (s32)regs[19];
    if (regs[19] == MOVIE_LSW1) regs[W_A1] = (u32)"lsw1intro";
}

/* wraps of the three calls that show LSW2's intro by themselves: jal 0x1919a0(0, ..) */
void lsw1_movie_intro_pre(u32 *regs)
{
    u32 t = GAME_net_time_ms();
    t ^= t >> 15; t *= 2654435761u;           /* the last bits alone could follow the title's frame clock */
    if (regs[W_A0] == MOVIE_LSW2 && t >> 31) regs[W_A0] = MOVIE_LSW1;
}

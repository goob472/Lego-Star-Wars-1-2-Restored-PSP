/* bh_chars.h - exported by bh_chars.c (hunter pool). Used by the menu and gates modules. */
#ifndef BH_CHARS_H
#define BH_CHARS_H
#include "bh.h"

#define BH_POOL_MAX 8

/* Shuffled bounty-hunter pool (char-table ids). Valid after the loader hook ran for a BH level:
 * bh_pool[0] = player 1, bh_pool[1] = player 2 (duplicated from [0] if only one hunter qualifies,
 * bh_pool_n stays the real count). bh_pool_n = 0 when not in a BH mission or no hunter qualifies. */
extern u16 bh_pool[BH_POOL_MAX];
extern int bh_pool_n;

#endif

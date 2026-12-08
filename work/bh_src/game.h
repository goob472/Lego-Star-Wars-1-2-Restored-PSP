/* game.h - game (BOOT.BIN) functions and globals used by the BH restore.
 * Declare here with a GAME_ prefix; give each address in game_syms.txt as
 *   GAME_name 0xADDRESS   # what it is, source spec
 * (Ghidra address = segment-relative; the patcher relocates). One name, one address:
 * before adding, grep game_syms.txt, and reuse an existing name if the address is the same.
 */
#ifndef GAME_H
#define GAME_H
#include "bh.h"

extern volatile s32 GAME_bh_flag;          /* 0x0025c324 shared BH/Challenge flag (PS2 DAT_005f5518) */
extern volatile u16 GAME_save_bh_bits;     /* 0x0036ec1e save block u16, bits 0..9 = BH done        */
void GAME_bh_flag_start(void);             /* 0x00110730 flag = 1 (+ timer reset)                    */
void GAME_bh_flag_set(int state);          /* 0x00110764 flag = state (2 win, 3 time out)            */

/* Modules append their own declarations below, grouped by module, with the source spec. */

#endif

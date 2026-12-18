/* lsw1_save.h - workstream A2: LSW1 save block (SPEC.md "Save API"). Other workstreams call only what is declared here.
 *
 * The block lives in its own arrays in the blob. It is packed behind the LSW2 save data in the same save file
 * (LSW2 file: header 4 + 0x408 SAVE + checksum 4 = 0x410 bytes; ours: + LSW1_SAVE_TAIL bytes = 0x810) and
 * validated on load (magic 'LSW1', version, length, own checksum). Missing/invalid (old 0x410-byte saves) ->
 * defaults (Ep I ch1 unlocked, everything else zero). See notes/A2.md. */
#ifndef LSW1_SAVE_H
#define LSW1_SAVE_H

#define LSW1_SAVE_LEVELS  32      /* records for levels 32..63 */
#define LSW1_SAVE_AREAS   256     /* pickup bit words for areas 197..452 */
#define LSW1_SAVE_CHARS   256     /* bits for character ids 242..497 */
#define LSW1_SAVE_TAIL    0x400   /* bytes appended to the save file */

/* 12-byte LSW2-format level record (+0 unlocked, +1 story done, +2 free play done, +4..+7 minikit/red brick/true
 * jedi bytes, +8 f32 best time) for level >= 32, or 0 for any other level. */
unsigned char *lsw1_level_rec(int level);
/* u16 pickup/minikit bit word (the LSW2 SAVE+0x12+2*area equivalent) for area >= 197, or 0. */
unsigned short *lsw1_area_bits(int area);
/* LSW1-only characters (ids >= 242). Ids outside the block read 0 / are ignored. */
int  lsw1_char_unlocked(int char_id);
void lsw1_char_set_unlocked(int char_id);
int  lsw1_char_bought(int char_id);
void lsw1_char_set_bought(int char_id);

/* F1 (notes/F1.md): "level completed in free play" for level >= 32 (LSW2's 12-byte record has no such flag), set by
 * lsw1_flow.c's results post, counted in the combined % (lsw1_pct.c). Other levels read 0 / are ignored. */
int  lsw1_level_fp_done(int level);
void lsw1_level_set_fp_done(int level);

/* Dexter's shop. [0]: code entered for list entry n (LSW1 0x547b04: the character may be bought at once).
 * [1]: bits 0..12 hints bought (LSW1 0x547ad8), bits 16..25 extras owned (LSW1 0x547ae8 / 0x547b18). */
extern unsigned lsw1_save_shop[2];
#define LSW1_EXTRAS_OWNED (lsw1_save_shop[1] >> 16)
/* [1] bit 31 (#138): the game the save was last in, set at every hub change (lsw1_flow.c) and by the title's game
 * select (lsw1_gamesel.c): 1 = LSW II (Cantina), 0 = LSW1 (Diner; also every older save and a new game). */
#define LSW1_LAST_GAME_LSW2 0x80000000u

/* A2 internal (lsw1_flow.c): reset the whole block to new-game defaults. */
void lsw1_save_defaults(void);

/* E2 internal (lsw1_coop.c): the block as one checksummed image, the same layout as the save-file tail
 * (u32 'LSW1' | u16 version | u16 len | payload | u32 sum). lsw1_block_pack writes LSW1_BLOCK_IMAGE bytes;
 * lsw1_block_apply loads an image of at most `room` bytes if it is valid (returns 1) and otherwise leaves the
 * block untouched (returns 0). */
#define LSW1_BLOCK_IMAGE  0x3d8   /* 0x3cc before F1's free-play bits (version 2), 0x3d0 before the shop words (3) */
unsigned lsw1_block_pack(unsigned char *t);
int  lsw1_block_apply(const unsigned char *t, unsigned room);

#endif

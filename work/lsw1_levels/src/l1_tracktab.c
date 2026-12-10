/* l1_tracktab.c - music / cutscene tracks get a file table of their own, so the engine's table holds only samples.
 *
 * The engine keeps ONE table of sound files (records 0x329c30, 0x14 each; names 0x2a820c, 0x40 each; use counts
 * 0x2b6acc): first the tracks of audio\music.txt (count 0x25b5b0, list 0x25b5ac), then every sample file of
 * Audio\Audio.cfg. It has room for 931 files, and the load mask of a level (0x9bcfc) has 930 bits. LSW2 fits. With the
 * LSW1 music and cutscene tracks the list is 536 long and the table 1423: the names ran over the use counts and the
 * sample NAME strings (0x2b7958), the records over the table behind them, and the 503 samples whose file index was
 * above 929 could never be marked, so they were never loaded (silent, LSW2's own among them).
 *
 * Only one place reads a track through that table: the stream start 0x4edbc (called with the music.txt index), which
 * takes the file name and the loop flag of record [index]. So:
 *   l1trk_init_pre / post  around `jal 0x9ce3c` (sound init, 0xf5b20, once at boot): copies the tracks the way 0x9ce3c
 *                          does (name + ".vag", then 0x4e4b4 turns "_L.vag" into ".at3") into a table in the same
 *                          memory arena, and hides the track count from 0x9ce3c, so the sample files start at index 0
 *                          (887 files: inside every limit).
 *   l1trk_stream_pre       before `jal 0x51c44` (open stream, 0x4ef60): name and flag from the tracks' own table.
 * Nothing runs per frame. */
#include "bh.h"

extern void GAMETT_strcpy(char *dst, const char *src);           /* 0x50ac */
extern void GAMETT_strcat(char *dst, const char *src);           /* 0x5068 */
extern void GAMETT_ext_at3(u32 *table, u32 a, u32 b);            /* 0x4e4b4: ".vag" -> ".at3" for records < 0x1000 (ends at
                                                                    flag -1); also sets 0x25d3a0, which 0x9ce3c sets again */
extern u32 *volatile GAMETT_list;                                /* 0x25b5ac music.txt list, 5 words per track */
extern volatile s32 GAMETT_count;                                /* 0x25b5b0 its length */

volatile s32 l1trk_n;                                            /* tracks in our table (0 = not built) */
u32 *volatile l1trk_tab;                                         /* n + 1 records: name, kind, flag, index, 0 */
static s32 trk_saved;

static u32 trk_len(const char *s) { u32 n = 0; while (s[n]) n++; return n; }

void l1trk_init_pre(u32 *regs)                                   /* a0 = arena: *a0 is its next free address */
{
    u32 *arena = (u32 *)regs[4], *src = GAMETT_list, *rec, *tab, at;
    s32 n = GAMETT_count, i;
    char *nm;
    trk_saved = n;
    if (!arena || !src || n <= 0) return;
    at = (arena[0] + 15) & ~15u;
    tab = rec = (u32 *)at;
    nm = (char *)(tab + 5 * (n + 1));
    for (i = 0; i < n; i++, rec += 5, src += 5) {
        const char *s = (const char *)src[0];
        rec[0] = (u32)nm; rec[1] = src[1]; rec[2] = src[2]; rec[3] = (u32)i; rec[4] = src[4];
        GAMETT_strcpy(nm, s); GAMETT_strcat(nm, ".vag");
        nm += trk_len(s) + 8;                                    /* ".vag", the end mark and spare bytes */
    }
    rec[0] = rec[1] = rec[2] = rec[4] = 0; rec[3] = 0xffffffffu;
    arena[0] = ((u32)nm + 15) & ~15u;
    GAMETT_ext_at3(tab, regs[5], 0);
    l1trk_tab = tab; l1trk_n = n;
    GAMETT_count = 0;
}

void l1trk_init_post(u32 *regs) { (void)regs; GAMETT_count = trk_saved; }

void l1trk_stream_pre(u32 *regs)                                 /* a2 = index * 0x14 (0x4ef38), a1 = flags, a0 = name */
{
    u32 i = regs[6] / 0x14u, *rec;
    if (!l1trk_tab || i >= (u32)l1trk_n) return;
    rec = l1trk_tab + 5 * i;
    regs[4] = rec[0];
    regs[5] = (regs[5] & 1u) | (rec[2] ? 0u : 2u);               /* 0x4ef44..0x4ef58 */
}

/* bh_audiofix.c - make the PSP music stream pick the ATRAC codec that matches the file (spec_audiofix.md).
 *
 * Stock bug: __CreateStream (FUN_00050a90) always calls sceAtracGetAtracID(0x1000 = ATRAC3plus); the
 * results-screen track audio/_music/StatusScreen.at3 is plain ATRAC3 (RIFF fmt codec 0x0270), so
 * sceAtracSetData fails with SCE_ERROR_ATRAC_WRONG_CODECTYPE (PPSSPP sceAtrac.cpp, "atracID uses different
 * codec type than data") and the jingle never plays.
 *
 * Stream state machine (FUN_000513a8): 1 CreateStream (GetAtracID) -> 3 FUN_00050c0c reads the file head into
 * stream+0x7ffc -> 4 __WaitResetStream (FUN_00050d8c) calls sceAtracSetData(id, stream+0x7ffc, size) at 0x50e44.
 * Only here do we have the data.  PRE hook on that jal: if the RIFF fmt codec of the buffer disagrees with the
 * codec the stream's id was created with, allocate a new id of the right type, release the old one, store the
 * new one in stream+0x28114 (every later use re-reads it from there) and pass it as a0.
 *
 * Which codec the current id has is kept in a spare word at stream+0x28148 (stride is 0x28154, last used
 * field +0x28144).  POST hook on the stock GetAtracID call in CreateStream resets it to 0x1000 (what stock
 * always creates).  Release (FUN_00050b9c) and re-create (state 0->1) go through the stock code unchanged, and
 * the loop path (state 4 -> 3 -> 4 with the same id) sees marker == wanted codec and does nothing.
 * Both ids are imported stubs (sceAtracGetAtracID 0x780F88D1, sceAtracReleaseAtracID 0x61EB33F5);
 * sceAtracSetDataAndGetID is NOT imported, so no import is added.
 */
#include "bh.h"

extern int GAME_sceAtracGetAtracID(int codec);   /* 0x00218570 NID 0x780F88D1 */
extern int GAME_sceAtracReleaseAtracID(int id);  /* 0x00218560 NID 0x61EB33F5 */

#define AT_CODEC_AT3PLUS 0x1000
#define AT_CODEC_AT3     0x1001

#define ST_ID    0x28114u   /* current atracID                         */
#define ST_CODEC 0x28148u   /* spare word: codec the id was created for */
#define ST_HEAD  0x7ffcu    /* file head buffer                         */

/* RIFF/WAVE fmt codec -> atrac codec constant; 0 = unknown (leave alone). */
static int af_buf_codec(const u8 *p, u32 size)
{
    u32 off = 12;
    if (size < 24 || p[0] != 'R' || p[1] != 'I' || p[2] != 'F' || p[3] != 'F' ||
        p[8] != 'W' || p[9] != 'A' || p[10] != 'V' || p[11] != 'E')
        return 0;
    if (size > 0x400) size = 0x400;
    while (off + 10 <= size) {
        u32 csz = p[off + 4] | (p[off + 5] << 8) | (p[off + 6] << 16) | ((u32)p[off + 7] << 24);
        if (p[off] == 'f' && p[off + 1] == 'm' && p[off + 2] == 't' && p[off + 3] == ' ') {
            u32 tag = p[off + 8] | (p[off + 9] << 8);
            if (tag == 0x0270) return AT_CODEC_AT3;
            if (tag == 0xFFFE) return AT_CODEC_AT3PLUS;
            return 0;
        }
        off += 8 + ((csz + 1) & ~1u);
    }
    return 0;
}

/* wrap POST at 0x00050aac (jal sceAtracGetAtracID in __CreateStream): s0 = stream base. */
void bh_audiofix_created(u32 *regs)
{
    *(volatile u32 *)(regs[16] + ST_CODEC) = AT_CODEC_AT3PLUS;
}

/* wrap PRE at 0x00050e44 (jal sceAtracSetData in __WaitResetStream): s0 = stream base, a0 = id,
 * a1 = base+0x7ffc, a2 = size (delay slot already executed). */
void bh_audiofix_setdata(u32 *regs)
{
    u32 base = regs[16];
    volatile u32 *codec_slot = (volatile u32 *)(base + ST_CODEC);
    volatile s32 *id_slot = (volatile s32 *)(base + ST_ID);
    int want, have, nid;

    if (regs[W_A1] != base + ST_HEAD)
        return;                               /* not the call we expect: do nothing */
    want = af_buf_codec((const u8 *)regs[W_A1], regs[W_A2]);
    have = (int)*codec_slot;
    if (have != AT_CODEC_AT3 && have != AT_CODEC_AT3PLUS)
        have = AT_CODEC_AT3PLUS;
    if (want == 0 || want == have)
        return;
    nid = GAME_sceAtracGetAtracID(want);      /* allocate first: on failure keep the old id (stock behaviour) */
    if (nid < 0)
        return;
    if (*id_slot >= 0)
        GAME_sceAtracReleaseAtracID(*id_slot);
    *id_slot = nid;
    *codec_slot = (u32)want;
    regs[W_A0] = (u32)nid;
}

/* NOTES
 * - Hooks: 2 (wrap 0x00050aac POST, wrap 0x00050e44 PRE). Symbols added: GAME_sceAtracGetAtracID, GAME_sceAtracReleaseAtracID.
 * - Open: the marker word +0x28148 is assumed unused (no code in dump_psp references +0x28148/+0x2814c/+0x28150).
 * - PPSSPP 1.20.4 has 2 AT3plus + 2 AT3 ids (ids 0,1 / 2,3), so switching a stream to AT3 also frees an AT3plus id.
 * - No overlap with other modules: 0x50aac / 0x50e44 are not hooked anywhere else (grep hooks_*.txt).
 */

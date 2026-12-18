/* lsw1_sfxset.c - LSW1's sound settings in LSW1's areas (issue #121).
 *
 * The port's sound list (audio\audio.cfg) is LSW2's plus LSW1's own samples. A sample both games name keeps LSW2's
 * line, and another LSW1 recording of such a sound takes LSW2's settings too (#64), so in LSW1's areas ~90 sounds played
 * with LSW2's volume, near/far, priority and randomness instead of LSW1's: the minikit twinkle MK-Loop at 12000 near 1
 * far 4 (LSW1 16000 near 2 far 5), blasters louder, doors and force fields quieter, footsteps at a third of LSW1's.
 * Both games' parsers give a missing value the same default (volume 0x3fff, the rest 0), so LSW1's numbers mean on the
 * PSP what they meant on the PS2.
 *
 * gen_sfxset.py writes those sounds with LSW1's values (OUT/gen/l1_sfxset.h, from the player's own audio.cfg files).
 * lsw1_flow.c calls lsw1_sfxset_area at every area start (0x12d9c0, before the area starts a sound: a loop such as the
 * twinkle keeps the settings it started with) and every frame (a no-op unless the game changed), with lsw1 = an LSW1
 * area or the Diner. The area's sound choice (l1_sfx_preload.c's hook) is no place for it: entering a chapter from the
 * Cantina it does not run, and on other changes it can still see the area left. The sounds' records in the sample
 * table (0x31b2c0, 0x40 bytes each, read by every sound start 0x9c398) then get LSW1's pri / volume / fcat / pan /
 * pitch_rnd / volume_rnd / near / far; an LSW2 area gets LSW2's back (saved from the table before the first change).
 * Pitch and file are left alone: they belong to the loaded recording. */
#include "bh.h"
#include "l1_sfxset.h"

extern s32 GAMEP_sfx_id(const char *name);              /* 0x9bf08: sample index or -1 */
extern u8 GAMEP_sfx_tab[];                              /* 0x31b2c0: 0x40 bytes per sample */

typedef struct { s8 pri; u16 volume, fcat; float pan, pitch_rnd, volume_rnd, near, far; } ss_vals;
#define REC(s) (GAMEP_sfx_tab + (s) * 0x40)

volatile u32 lsw1_sfxset_on = 1;                        /* 0: LSW2's settings everywhere (the bug) */
volatile s32 lsw1_sfxset_state = -1;                    /* test: -1 not yet, 0 LSW2's settings, 1 LSW1's */
volatile u32 lsw1_sfxset_found;                         /* test: rows whose sample is in the table */
static s16 ids[L1SS_N > 0 ? L1SS_N : 1];
static ss_vals lsw2[L1SS_N > 0 ? L1SS_N : 1];
static s8 ready;

static void get(int s, ss_vals *v)
{
    u8 *r = REC(s);
    v->pri = *(volatile s8 *)(r + 0x0c); v->volume = *(volatile u16 *)(r + 0x12); v->fcat = *(volatile u16 *)(r + 0x16);
    v->pan = *(volatile float *)(r + 0x18); v->pitch_rnd = *(volatile float *)(r + 0x1c);
    v->volume_rnd = *(volatile float *)(r + 0x20); v->near = *(volatile float *)(r + 0x24); v->far = *(volatile float *)(r + 0x28);
}

static void put(int s, s8 pri, u16 volume, u16 fcat, float pan, float pitch_rnd, float volume_rnd, float near, float far)
{
    u8 *r = REC(s);
    *(volatile s8 *)(r + 0x0c) = pri; *(volatile u16 *)(r + 0x12) = volume; *(volatile u16 *)(r + 0x16) = fcat;
    *(volatile float *)(r + 0x18) = pan; *(volatile float *)(r + 0x1c) = pitch_rnd;
    *(volatile float *)(r + 0x20) = volume_rnd; *(volatile float *)(r + 0x24) = near; *(volatile float *)(r + 0x28) = far;
}

/* lsw1_flow.c, at area start and every frame: lsw1 = an LSW1 area or the Diner */
void lsw1_sfxset_area(int lsw1)
{
    int i;
    if (L1SS_N <= 0) return;
    if (!ready) {                                       /* the table as audio.cfg built it: LSW2's values */
        u32 n = 0;
        for (i = 0; i < L1SS_N; i++) {
            ids[i] = (s16)GAMEP_sfx_id(l1ss[i].name);
            if (ids[i] >= 0) { get(ids[i], &lsw2[i]); n++; }
        }
        lsw1_sfxset_found = n; ready = 1; lsw1_sfxset_state = 0;
    }
    lsw1 = lsw1 && lsw1_sfxset_on;
    if (lsw1 == lsw1_sfxset_state) return;
    for (i = 0; i < L1SS_N; i++) {
        int s = ids[i];
        if (s < 0) continue;
        if (lsw1) put(s, l1ss[i].pri, l1ss[i].volume, l1ss[i].fcat, l1ss[i].pan, l1ss[i].pitch_rnd, l1ss[i].volume_rnd,
                      l1ss[i].near, l1ss[i].far);
        else put(s, lsw2[i].pri, lsw2[i].volume, lsw2[i].fcat, lsw2[i].pan, lsw2[i].pitch_rnd, lsw2[i].volume_rnd,
                 lsw2[i].near, lsw2[i].far);
    }
    lsw1_sfxset_state = lsw1;
}

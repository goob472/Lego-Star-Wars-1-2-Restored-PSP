/* lsw1_pod_music.c - LSW1 podrace stream cue (SLUS_210.83 0x26e540, cases 0x1b B / 0x1c C / 0x1d A) on the LSW2 PSP
 * engine. Report: the podmusic port report (to be added to work/lsw1_areacode/port_podrace.md 8.3).
 *
 * LSW1 0x26e540 is the per-area hook of the music manager 0x26f070 (called every frame from 0x223980 while audio is
 * on). For the three podrace areas it returns 0 (the generic action/quiet choice of 0x26f070 applies unchanged) and,
 * unless a cutscene stream is playing (music state 0xb/0xc/0xd), CUES (pre-loads, silent) the audio of the
 * cutscene that can come next, with 0x1da668 = PSP 0x9d338:
 *   B, lap 1, dist > 182 and (laptime - 2.8) + dist - 182 > elapsed  -> 0x8a Ep1_PodRace_Tusken   (0x2e4008)
 *   C, lap 3, dist > 195 and (laptime - 2.8) + dist - 195 > elapsed  -> 0x88 Ep1_PodRace_Sebulba  (0x2e3f70)
 *   B, lap 2, elapsed > 1, mush set, crash-15 < dist <= crash+5     -> 0x8e Ep1_MawhonicCrash    (0x2e3eb8)
 *   otherwise                                                        -> 0x8c Ep1_AnakinPodExplode
 * (LSW1 stream ids index its table 0x367cf0, 0x14 per entry, _L of an _L/_R pair.) When that cut starts, the
 * cut player (PSP 0x19e498 -> 0x9d82c) finds its stream already cued and only un-pauses it.
 *
 * PSP: the same music system (state s16 0x242d00, cued id s16 0x242d02, table gp-0x72bc, count gp-0x72b8). Stream
 * ids are positions in music.txt's list, so they are looked up exactly as the cut's sfx="..." keyword does
 * (0x19f298: 0x15a52c(name, *0x25ded8, -1)) and the cue receives the same index the cut player will pass. */
#include "lsw1_area.h"

extern void GAMEPM_cue(s32 id);                                  /* 0x9d338  = LSW1 0x1da668 (cue stream)          */
extern s32  GAMEPM_state(void);                                  /* 0x9e05c  = LSW1 0x1dbf28 (lh 0x242d00)         */
extern s32  GAMEPM_find(const char *name, void *tab, s32 n);     /* 0x15a52c name -> stream index (-1 = none)      */
extern void *volatile GAMEPM_table;                              /* 0x25ded8 stream table (music.txt), gp-0x4990   */

#define PM_B 224                                                 /* LSW1 0x1b PodRace_B */
#define PM_C 225                                                 /* LSW1 0x1c PodRace_C */
#define PM_A 226                                                 /* LSW1 0x1d PodRace_A */

enum { PM_SEBULBA, PM_TUSKEN, PM_EXPLODE, PM_MAWHONIC, PM_N };   /* LSW1 0x88 / 0x8a / 0x8c / 0x8e */
static const char *const pm_name[PM_N] = {
    "Ep1_PodRace_Sebulba", "Ep1_PodRace_Tusken", "Ep1_AnakinPodExplode", "Ep1_MawhonicCrash" };   /* cut sfx= names */
s32 l1pm_id[PM_N];                                                 /* blob symbols for the memory test */
void *l1pm_tab;                                                   /* table the ids were looked up in */
s32 l1pm_last = -1;                                             /* last cue (PM_* index) */

static s32 pm_stream(int k)
{
    void *t = GAMEPM_table;
    if (!t) return -1;
    if (t != l1pm_tab) {                                           /* built once at boot (0xf58e0); cache the lookups */
        int i;
        for (i = 0; i < PM_N; i++) l1pm_id[i] = GAMEPM_find(pm_name[i], t, -1);
        l1pm_tab = t;
    }
    return l1pm_id[k];
}

/* LSW1 0x2e4008 (B, lap 1, 182) and 0x2e3f70 (C, lap 3, 195): near the end of the lap and the lap is still makeable */
static int pm_lap_end(float sd, float elapsed, float laptime, float at)
{
    if (sd <= at) return 0;
    return !((((laptime - 2.8f) + sd) - at) <= elapsed);
}

/* call once per frame in PodRace_B/C/A (from l1pod_frame, call site in lsw1_pod.c.patch). area = area id (224..226), lap = l1pod_lap,
 * sd = P1 sock distance (LSW1 0x54765c), elapsed / laptime = race block +0xb004 / +0xb00c, mush_set / mush_crash =
 * LSW1 0x36ccc4 / 0x36ccc8 (lsw1_pod.c g_mush_set / g_mush_crash). */
void l1pod_music_tick(s32 area, s32 lap, float sd, float elapsed, float laptime, int mush_set, float mush_crash)
{
    s32 st;
    int k;
    if (area != PM_B && area != PM_C && area != PM_A) return;
    st = GAMEPM_state();
    if (st == 0xb || st == 0xc || st == 0xd) return;            /* a cutscene stream is playing */
    if (area == PM_B && lap == 1 && pm_lap_end(sd, elapsed, laptime, 182.0f)) k = PM_TUSKEN;
    else if (area == PM_C && lap == 3 && pm_lap_end(sd, elapsed, laptime, 195.0f)) k = PM_SEBULBA;
    else if (area == PM_B && lap == 2 && !(elapsed <= 1.0f) && mush_set &&
             mush_crash - 15.0f < sd && !(mush_crash + 5.0f < sd)) k = PM_MAWHONIC;
    else k = PM_EXPLODE;
    l1pm_last = k;
    GAMEPM_cue(pm_stream(k));                                    /* -1 (not in music.txt) is ignored by 0x9d338 */
}

/* lsw1_music.c - LSW1's rules for the music. The change between the quiet and the action track, the ambience and the two
 * tracks of an area are LSW2's own (0x15d14c, LSW1 0x26f070); the pairs and tracks come from music.txt and the areas' texts. */
#include "bh.h"
#include "lsw1_area.h"
extern s32 GAMEPM_state(void), GAMEPM_find(const char *name, void *tab, s32 n);
extern void *volatile GAMEPM_table;
extern void GAMEMU_cue(s32 id), GAMEMU_cue_at(u32 pos), GAMEMU_uncue(void), GAMEMU_play(s32 id, s32 one);
extern s32 GAMEMU_now(void), GAMEMU_cut(void);
extern volatile u8 GAMEMU_on, GAMEMU_mgr[];
extern volatile s32 GAMEMU_other, GAMEMU_pair, GAMEMU_is, GAMEMU_want, GAMEMU_cued, GAMEMU_point, GAMEMU_nocut, GAMEMU_aftercut;
extern s16 *volatile GAMEMU_pairs;
extern void *volatile GAMEMU_entry;
extern volatile float GAMEMU_wait;
extern volatile s8 GAMEL1S_cam_index;
extern volatile s32 GAMEL1S_cam_blend;
int l1p_disco_done(void);

enum { KAMINO_A = 243, KAMINO_C = 244, FACTORY_B = 255, CRUISER_A = 270, MAUL_D = 306, MAUL_E = 307 };
enum { Q_BE, A_BE, AMB_BE, A_AF, AMB_AF, DISCO, A_FAC, Q_BON, A_BON, Q_MAUL, Q_DOOKU, A_POD, AMB_POD,
       C_MID, C_JANGO, C_DISC, C_PINTRO, C_PEXP, C_PTUS, C_PMAW, C_PSEB, TN };
static const char *const tname[TN] = { "Ep2_1_QuietB_E", "Ep2_1_ActionB_E", "Ep2_1_AmbienceB_E", "Ep2_1_ActionA_F", "Ep2_1_AmbienceA_F",
    "Ep2_1_StarWarsDisco", "Ep2_2_Action", "Ep4_Bonus_Quiet", "Ep4_Bonus_Action", "Ep1_7_Quiet", "Ep2_5_Quiet", "Ep1_4_Action", "Ep1_4_Ambience",
    "Ep2_KaminoMidtro", "Ep2_JangoIntro", "Ep2_DiscoverJango", "Ep1_PodRaceIntro", "Ep1_AnakinPodExplode", "Ep1_PodRace_Tusken",
    "Ep1_MawhonicCrash", "Ep1_PodRace_Sebulba" };
static s16 tid[TN]; static void *tid_of;
/* LSW1 0x367c60: cutscene, quiet, action, ambience, which plays after it, flag to set */
typedef struct { s16 cut, quiet, action, amb, act, pad; s32 *flag; } cutmusic;
static const s8 cm_src[8][5] = { { C_MID, Q_BE, A_BE, AMB_BE, 0 }, { C_JANGO, -1, A_AF, AMB_AF, 1 }, { C_DISC, Q_BE, A_BE, AMB_BE, 1 },
    { C_PINTRO, -1, A_POD, AMB_POD, 1 }, { C_PEXP, -1, A_POD, AMB_POD, 1 }, { C_PTUS, -1, A_POD, AMB_POD, 1 },
    { C_PMAW, -1, A_POD, AMB_POD, 1 }, { C_PSEB, -1, A_POD, AMB_POD, 1 } };
static cutmusic cm[8];
s32 l1mu_midtro;                                    /* 0x55be70: Kamino's cutscene in the middle has played */
static s32 outside, fought, bonus_done, disco, level = -1, bad;   /* 0x55be74, 0x367a64, 0x367a68, 0x367a58, -, 0x344f8c */

static int ids(void)
{
    void *t = GAMEPM_table; int i, k;
    if (!t) return 0;
    if (t == tid_of) return 1;
    for (i = 0; i < TN; i++) tid[i] = (s16)GAMEPM_find(tname[i], t, -1);
    for (i = 0; i < 8; i++) {
        s16 *d = &cm[i].cut;
        for (k = 0; k < 4; k++) d[k] = cm_src[i][k] < 0 ? -1 : tid[(int)cm_src[i][k]];
        cm[i].act = cm_src[i][4]; cm[i].flag = i ? 0 : &l1mu_midtro;
    }
    tid_of = t;
    return 1;
}
/* Maul and Dooku: LSW2's music.txt has the same tracks with other switch points; LSW1's in LSW1's levels */
static const float pt[2][5] = { { 0.0f, 38.46f, 72.21f, 118.5f, 130.68f }, { 0.0f, 14.54f, 60.65f, 79.57f, 0.0f } };
static u32 pt_kept[2][6]; static s8 pt_on;
static void points(int l1)
{
    int i, k; s16 *p; u32 *w;
    if (pt_on == l1 || !GAMEMU_pairs || !ids()) return;
    for (i = 0; i < 2; i++) {
        for (p = GAMEMU_pairs; p[0] != -1 && p[0] != tid[i ? Q_DOOKU : Q_MAUL]; p += 14) {}
        if (p[0] == -1) continue;
        w = (u32 *)p + 1;
        for (k = 0; k < 6; k++) {
            if (l1) { pt_kept[i][k] = w[k]; w[k] = k ? ((const u32 *)pt[i])[k - 1] : (u32)(i ? 4 : 5); }
            else w[k] = pt_kept[i][k];
        }
    }
    pt_on = (s8)l1;
}
static int area(void)                               /* LSW1's area, or 0 */
{
    u8 *a = GAME_cur_area; s32 id, lv;
    if (!a) return 0;
    id = *(volatile s32 *)(a + 0x11c); lv = *(volatile s32 *)(a + 0x120);
    if (id < 199 || id > 319 || !ids()) return 0;
    if (lv != level) { level = lv; l1mu_midtro = outside = fought = bonus_done = disco = 0; }   /* 0x26ff40 */
    return id;
}
void lsw1_count_bad(u32 *regs) { bad = (s32)regs[8]; }
void lsw1_music_start(u32 *regs)
{
    if (area() < 299 || (s32)regs[W_A0] != tid[A_BON]) return;
    if (bonus_done) regs[W_A0] = (u32)(s32)tid[Q_BON];
    bonus_done = 1;
}
void lsw1_music_other(u32 *regs)
{
    s8 z = GAMEL1S_cam_index;
    if (area() != KAMINO_A) return;
    if (z == 5 || z == 6) outside = 0; else if (outside < 16) outside++;
    regs[2] = outside < 16 && l1mu_midtro;
}
static __attribute__((noinline)) int below(u8 *c)   /* a player in Factory_B's pit */
{
    return c && (*(volatile u32 *)(c + 0x20c) & 0x80) && *(volatile float *)(c + 0x70) < -0.9f;
}
static __attribute__((noinline)) int fights(u8 *c)  /* as in 0x15d14c */
{
    u8 *e;
    if (!c) return 0;
    if (*(volatile s32 *)(c + 0x378)) return 1;
    e = *(u8 *volatile *)(c + 0x368);
    return e && !*(volatile u8 *)(e + 0x29b) && *(volatile float *)(c + 0x36c) < 3.0f;
}
static int kamino_c(void)
{
    s16 *p; s32 n;
    if (!GAMEMU_on) return 0;
    if (GAMEL1S_cam_index == 0x15) {                /* at the disco floor: quiet, and when it is complete the disco track */
        GAMEMU_cued = 1;
        if (l1p_disco_done() && disco) { GAMEMU_want = 1; return 1; }
        GAMEMU_want = 0;
        if (GAMEPM_state() == 4 && GAMEMU_now() == tid[Q_BE] && !disco) { GAMEMU_uncue(); GAMEMU_cue(tid[DISCO]); disco = 1; }
        return 1;
    }
    if (!disco || GAMEMU_pair < 0) return 0;
    p = GAMEMU_pairs + GAMEMU_pair * 14;
    n = fights(GAMEL1_players[0]) || fights(GAMEL1_players[1]);
    GAMEMU_uncue();
    if (!n) { GAMEMU_play(p[0], 1); GAMEMU_cue(p[1]); }
    else {
        GAMEMU_cue_at(((u32 *)p)[2 + GAMEMU_point]);
        GAMEMU_play(p[1], 1); GAMEMU_cue(p[0]);
        if (((s32 *)p)[1] > 0) GAMEMU_point = (GAMEMU_point + 1) % ((s32 *)p)[1];
    }
    GAMEMU_want = GAMEMU_is = n; GAMEMU_cued = 1; GAMEMU_wait = 1.0f; disco = 0;
    return 0;
}
static int rule(int id)
{
    switch (id) {                                   /* few, far apart: compares, no table */
    case MAUL_D:
        if (GAMEMU_other == -1) return 1;
        if (GAMEMU_is) fought = 1;
        if (!fought) return 0;
        if (bad > 1 || GAMEL1S_cam_blend) { GAMEMU_want = 1; return 1; }
        if (bad == 1) { GAMEMU_want = 0; return 1; }
        return 0;
    case MAUL_E: GAMEMU_want = 0; return 1;
    case KAMINO_C: return kamino_c();
    case CRUISER_A:
        if (GAMEMU_other == -1) return 1;
        if (GAMEL1S_cam_blend) { GAMEMU_want = 1; return 1; }
        return 0;
    case FACTORY_B:
        if (GAMEMU_other == -1) return 1;
        if (!GAMEMU_on || !(below(GAMEL1_players[0]) || below(GAMEL1_players[1]))) return 0;
        GAMEMU_other = -1; GAMEMU_cue_at(0); GAMEMU_play(tid[A_FAC], 1);
        return 1;
    }
    return 0;
}
/* Free-roam Mos Eisley D (2026-12-16): LSW2's rule for area 23 (0x15d348) turns the action track on by where the player
 * is in the hangar, for the story's shootout there. In free roam the hangar is peaceful and plays area C's track, so
 * there the action track plays only for a real fight, by the rule every area uses (0x15d26c, fights() above). */
int fr_on(void), bh_on(void);
static int fr_mos_d(void)
{
    u8 *a = GAME_cur_area;
    return a && *(volatile s32 *)(a + 0x11c) == 23 && fr_on() && !bh_on();
}
/* #90: a cutscene with holdaudio plays with the stream manager in state 0xd (0x19e560: cut +0x6a, set by holdaudio and
 * next_cut_scene= 0x19f3e0 / 0x19f4a8), which keeps the level's track running. Its update (0x9ebec) returns state 0xb to
 * 4 (playing) once the cutscene is over, but never 0xd; the quiet/action change (0x15d5d4) runs only in state 4. LSW2's
 * intros always end with a cut area without holdaudio; LSW1's last intro cut holds the audio into the first play area
 * (ep1_failedneg_intro2d -> negotiations_a, and most chapters): the music stayed quiet there for the whole area. Out of
 * the cutscene, in an LSW1 play area, the hold ends: state 0xb, so the manager's own step (0x9ebec) takes it to 4. */
static void unhold(void)
{
    u8 *a = GAME_cur_area, *r;
    if (*(volatile s16 *)GAMEMU_mgr != 0xd || *(void *volatile *)(GAMEMU_mgr + 0x20) || !a) return;
    r = *(u8 *volatile *)(a + 0x12c);                /* area record: +4 flags, 0x20 cutscene area */
    if (r && !(*(volatile u32 *)(r + 4) & 0x20)) *(volatile s16 *)GAMEMU_mgr = 0xb;
}
void lsw1_music_rule(u32 *regs)
{
    int id = area();
    points(id != 0);
    if (id) unhold();
    if (id) regs[2] = rule(id);
    else if (fr_mos_d()) {
        if (GAMEMU_other != -1) GAMEMU_want = fights(GAMEL1_players[0]) || fights(GAMEL1_players[1]);
        regs[2] = 1;
    }
}
void lsw1_music_cut(u32 *regs)
{
    s32 st, c, i, k; s16 *p;
    if (!GAMEMU_nocut || !area()) return;
    st = GAMEPM_state();
    if (st != 0xb && st != 0xc) return;
    c = GAMEMU_cut();
    for (i = 0; i < 8; i++) if (cm[i].cut == c && c >= 0) break;
    if (i == 8) return;
    GAMEMU_nocut = 0; GAMEMU_aftercut = 1; GAMEMU_entry = &cm[i];
    GAMEMU_uncue();
    GAMEMU_cue(!GAMEMU_on ? cm[i].amb : cm[i].act ? cm[i].action : cm[i].quiet);
    GAMEMU_other = -1;
    if (cm[i].quiet != -1) {
        p = GAMEMU_pairs;
        for (k = 0; p[0] != -1 && p[0] != cm[i].quiet; k++) p += 14;
        if (p[0] != -1) {
            GAMEMU_other = p[1]; GAMEMU_wait = 5.0f; GAMEMU_want = GAMEMU_is = cm[i].act;
            GAMEMU_point = 1; GAMEMU_cued = 1; GAMEMU_pair = k;
        }
    }
    regs[2] = 1; regs[W_SKIP] = 1;
}

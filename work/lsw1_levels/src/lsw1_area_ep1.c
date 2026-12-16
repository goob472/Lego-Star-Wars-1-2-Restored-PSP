/* lsw1_area_ep1.c - LSW1 Episode I per-area code ported to the PSP engine (see lsw1_area.h, analysis_ep1.md). */
#include "lsw1_area.h"
#include "lsw1_hud.h"
#include "lsw1_setpiece.h"
#include "lsw1_puzzles.h"

/* ---- Gungan_E (208; LSW1 11, 0x2540d8 / 0x254150): statue_a, statue_b, statue_c built in that order -> minikit
 * group 27 (LSW1 0x2b6d10, lsw1_puzzles.c). Rescue_E (217): LSW1 only stores the *_nipple gizmos; nothing to port. */
void lsw1_a208_start(u8 *a) { l1p_208_start(a); }  void lsw1_a208_frame(u8 *a) { l1p_208_frame(a); }

/* ---- Podrace (B 224 -> C 225 -> A 226): LSW1 podrace.c ported in lsw1_pod.c (laps, door retarget, race).
 * hud / f24 slots are called without a usable area argument (cf. lsw1_a246_hud(void)): pass the current area. */
#include "lsw1_pod.h"
void lsw1_a224_start(u8 *a) { l1pod_start(a); }  void lsw1_a224_init(u8 *a) { l1pod_init(a); }
void lsw1_a224_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a224_hud(void) { if (GAME_cur_area) l1pod_hud(GAME_cur_area); }
void lsw1_a225_start(u8 *a) { l1pod_start(a); }  void lsw1_a225_init(u8 *a) { l1pod_init(a); }
void lsw1_a225_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a225_hud(void) { if (GAME_cur_area) l1pod_hud(GAME_cur_area); }
void lsw1_a226_start(u8 *a) { l1pod_start(a); }  void lsw1_a226_init(u8 *a) { l1pod_init(a); }
void lsw1_a226_frame(u8 *a) { l1pod_frame(a); }  void lsw1_a226_hud(void) { if (GAME_cur_area) l1pod_hud(GAME_cur_area); }
void lsw1_a226_f24(void)    { if (GAME_cur_area) l1pod_f24(GAME_cur_area); }

/* ---- Retake_G (238; LSW1 41): the hangar door R2_door_01 (obstacle, lock=interface) is unlocked by R2's panel
 * -> 3 s -> story Retake_Outro (239), free play level end (0x2545e8 start, 0x242fd8 frame). LSW1 tests flag 0x20 of
 * +0x18, which its interface-unlock code sets in the same step that clears the locked bit (+0x18 & 8, PSP
 * +0x8b & 2); no script unlocks this door. Armed only once the door has been seen locked.
 * In lsw1_setpiece.c / lsw1_hud.c: guard icon HUD (TotalGuards / GuardsToRescue, 0x254618). */
static u8 *rg_door; static s8 rg_armed; static l1_latch rg_end;
void lsw1_a238_start(u8 *area) { rg_door = GAMEL1_gizmo_find(area, "R2_door_01"); rg_armed = 0; l1_latch_reset(&rg_end); }
void lsw1_a238_frame(u8 *area)
{
    if (!rg_door) rg_door = GAMEL1_gizmo_find(area, "R2_door_01");
    if (!rg_door) return;
    if (L1_GIZMO_LOCKED(rg_door)) rg_armed = 1;
    if (l1_latch_step(&rg_end, rg_armed && !L1_GIZMO_LOCKED(rg_door), 3.0f)) l1_end_area(239);
}

/* ---- Gungan_B (206; LSW1 9): the four stone columns column1..4 (obstacles; LSW1 relied on "any_contact", which the
 * PSP parser does not know) fall when a high-jump character (char flag LSW1 +0x200 bit 39 = PSP +0x20c & 0x80,
 * Jar Jar) on path 1 gets past distance 5.245 / 5.71 / 6.10 / 7.80 (DAT_003607e0) (0x254020 start, 0x242450 frame;
 * LSW1 completes them with 0x292bf0, here the PlayObstacle action's 0x188408).
 * Story: Jar Jar in trigger JarJarHint while column1 stands -> hint 0x275 (lsw1_hud.c l1h_gungan_b_*). */
static u8 *gb_col[4]; static s8 gb_fell[4];
void lsw1_a206_start(u8 *area)
{
    static const char *n[4] = { "column1", "column2", "column3", "column4" };
    int i;
    for (i = 0; i < 4; i++) { gb_col[i] = GAMEL1_gizmo_find(area, n[i]); gb_fell[i] = 0; }
}
void lsw1_a206_init(u8 *area) { l1h_gungan_b_init(area); }
void lsw1_a206_frame(u8 *area)
{
    static const float thr[4] = { 5.245f, 5.71f, 6.10f, 7.80f };
    int i, k;
    l1h_gungan_b_frame(area);
    for (i = 0; i < 4; i++) {
        if (!gb_col[i] || gb_fell[i] || GAMEL1_obstacle_done(gb_col[i])) continue;
        for (k = 0; k < 2; k++) {
            u8 *p = GAMEL1_players[k];
            if (p && (*(volatile u32 *)(p + 0x20c) & 0x80) && L1_CHAR_PATH(p) == 1 && L1_CHAR_PATHPOS(p) > thr[i]) {
                GAMEL1_obstacle_play(0, gb_col[i], 1, 0); gb_fell[i] = 1; break;
            }
        }
    }
}

/* ---- minikit reveals (LSW1 FUN_002d1400 after a set of objects is finished; PSP 0x118368) ---- */
/* Negotiations_A (199; LSW1 2, 0x2419xx frame): handles 4/29/11/31/17/33 -> group 0, 36/35/38/37/40/39 -> group 1.
 * In lsw1_setpiece.c / lsw1_hud.c: coin_door SFX. */
static u8 *na_h[12];
void lsw1_a199_start(u8 *area)
{
    static const char *const n[12] = { "handle_lod4", "handle_lod29", "handle_lod11", "handle_lod31", "handle_lod17",
        "handle_lod33", "handle_lod36", "handle_lod35", "handle_lod38", "handle_lod37", "handle_lod40", "handle_lod39" };
    l1_find_specials(area, na_h, n, 12);
    l1s_199_start(area);
}
void lsw1_a199_frame(u8 *area) { l1_reveal_when_done(na_h, 6, 0); l1_reveal_when_done(na_h + 6, 6, 1); l1s_199_frame(area); }

/* Gungan_A (205; LSW1 8, 0x241f40 / 0x2420c8): target_a1 -> group 0, trunk2_exp2 -> group 1.
 * In lsw1_setpiece.c / lsw1_hud.c: wildlife / droid spawner origin_%d -> target_%d, tree effects.
 * The Jar Jar rescue (#95): the gadget "piss" (trigger_sock=0,9.5) names cut_scene="ep1_invasionofnaboo_gungana_outro",
 * which LSW1 resolves to ep1_invasionofnaboo_gungana_outro1 (-> _outro2) and plays when the gadget activates (0x2949b0:
 * obstacle +0x70 cut id -> 0x2ae670, which only checks the area has the cut). The PSP reads cut_scene= only in doors
 * (0x198c60), so nothing played it, and Jar Jar (jarjarbinks.scp waits for CutSceneStarted "..._outro1") only joined
 * once Gungan_B had been visited. The PSP keeps the gadget's trigger_sock (+0x87 sock, +0x3c distance) but its type-2
 * test (0x18c1c0) never fired here, so LSW1's test (0x294e78..0x294ed0) is done here: a player character in camera zone
 * "sock" (char +0x641 = LSW1 +0x5e1) at least "distance" along it (+0x66c = LSW1 +0x60c) activates the gadget (0x188408
 * = 0x2948b0) and plays its cut, once per visit (LSW1: the gadget is then active and its test stops).  */
extern u8 *volatile GAMEL1_pchar[2];      /* 0x25c0fc P1 / P2 active chars */
#define GA_GSOCK(g)  (*(volatile s8 *)((g) + 0x87))
#define GA_GDIST(g)  (*(volatile float *)((g) + 0x3c))
static u8 *ga_t[2], *ga_piss; static s32 ga_piss_done, ga_chained;
/* _outro1 chains to _outro2 by next_cut_scene=, but the PSP keeps 31 characters of it (0x19f3e0: 0x191fa8 limit 0x1f), so
 * "Ep1_InvasionOfNaboo_GunganA_Out" matched no cut (0x1a0d64) and the rescue stopped after its first part: _outro2 is
 * started here when _outro1 has played to its end (the only LSW1 chain name over 31 characters). */
static const char ga_cut2[] = "ep1_invasionofnaboo_gungana_outro2";
static const char ga_cut[] = "ep1_invasionofnaboo_gungana_outro1";
void lsw1_a205_start(u8 *area)
{
    static const char *const n[2] = { "target_a1", "trunk2_exp2" };
    l1_find_specials(area, ga_t, n, 2);
    ga_piss = GAMEL1_gizmo_find(area, "piss"); ga_piss_done = 0; ga_chained = 0;
    l1s_205_start(area);
}
void lsw1_a205_frame(u8 *area)
{
    l1_reveal_when_done(ga_t, 1, 0); l1_reveal_when_done(ga_t + 1, 1, 1);
    if (ga_piss && !ga_piss_done && GA_GSOCK(ga_piss) >= 0) {
        int k;
        for (k = 0; k < 2; k++) {
            u8 *c = GAMEL1_pchar[k];
            if (!c || !(*(volatile u32 *)(c + 0x20c) & 0x80)) continue;            /* PSP 0x18c1e8, LSW1 0x294e94 */
            if (*(volatile s8 *)(c + 0x641) != GA_GSOCK(ga_piss) || *(volatile float *)(c + 0x66c) < GA_GDIST(ga_piss)) continue;
            ga_piss_done = 1;
            GAMEL1_obstacle_play(0, ga_piss, 1, 0);
            if (GAMEL1_cut_find(area, ga_cut)) GAMEL1_play_cut(0, area, ga_cut);
            break;
        }
    }
    if (ga_piss_done && !ga_chained && L1_CUT_FINISHED(GAMEL1_cut_find(area, ga_cut))) {
        ga_chained = 1;
        if (GAMEL1_cut_find(area, ga_cut2)) GAMEL1_play_cut(0, area, ga_cut2);
    }
    l1s_205_frame(area);
}

/* Retake_B (234; LSW1 37): statue -> group 10. In lsw1_setpiece.c / lsw1_hud.c: window_* blowup <-> special links, shutter2. */
static u8 *rb_statue;
void lsw1_a234_start(u8 *area) { rb_statue = GAMEL1_special_find(area, "statue", 0); l1s_234_start(area); }
void lsw1_a234_frame(u8 *area) { l1_reveal_when_done(&rb_statue, 1, 10); l1s_234_frame(area); }

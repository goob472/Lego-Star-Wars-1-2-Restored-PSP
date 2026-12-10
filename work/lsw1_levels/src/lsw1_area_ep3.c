/* lsw1_area_ep3.c - LSW1 Episode III per-area code ported to the PSP engine (see lsw1_area.h).
 * Source: work/lsw1_areacode (Ghidra of SLUS_210.83), LSW1 addresses quoted per function. */
#include "lsw1_area.h"
#include "lsw1_setpiece.h"
#include "lsw1_puzzles.h"

/* ---- Bonus_B (301; LSW1 121, 0x24d8e8 / 0x24db28): L, E, G, O built in the right order -> LEGO_pop plays once
 * (lsw1_puzzles.c) */
void lsw1_a301_start(u8 *a) { l1p_301_start(a); }  void lsw1_a301_frame(u8 *a) { l1p_301_frame(a); }

/* ---- Kashyyyk_D (area 285; LSW1 index 103): +0x10 0x24bf28 start, +0x18 0x24c770 frame ----
 * Ending: the escape-pod gadget chain's object "pod_a1" finishes (+0x20 & 0x101), 2 s later story mode plays the
 * area's outro cut ep3_kashyyyk_outro (LSW1 cut 0x51 via 0x2ae670), free play ends the level (0x2412b0).
 * The rolling-ball hazard every 8 s on splines ball1..3 (0x24c530) is l1s_285_* in lsw1_setpiece.c. (+0x1c is stream-ahead: moot.) */
static u8 *k_pod; static l1_latch k_end;
void lsw1_a285_start(u8 *area)
{
    k_pod = GAMEL1_special_find(area, "pod_a1", 0);
    l1_latch_reset(&k_end);
    l1s_285_start(area);
}
void lsw1_a285_frame(u8 *area)
{
    if (!k_pod) k_pod = GAMEL1_special_find(area, "pod_a1", 0);
    if (l1_latch_step(&k_end, L1_SPECIAL_DONE(k_pod), 2.0f)) l1_end_cut("ep3_kashyyyk_outro");
    l1s_285_frame(area);
}

/* ---- Cruiser_C (272; LSW1 90): Dooku hearts while script var DookuFight == 1 (0x255750). The fight's end is
 * script/cut driven. In lsw1_setpiece.c / lsw1_hud.c: Palpatine held on his chair locator until FreePalpatine >= 2 (0x24b028). */
static l1_boss cc;
void lsw1_a272_init(u8 *area) { l1_boss_start_var(&cc, L1_DOOKU, "DookuFight"); l1s_272_init(area); }
void lsw1_a272_hud(void) { l1_boss_hud(&cc); }

/* ---- Cruiser_F (275; LSW1 93): handle1 + handle2 finished -> 2 s -> story Cruiser_Outro1 (277), free play
 * level end (0x2557a8 start, 0x24b5a8 frame = FUN_00241390(2.0, 0, 0, 2, idx 95)). */
static u8 *cf_h[2]; static l1_latch cf_end;
void lsw1_a275_start(u8 *area)
{
    cf_h[0] = GAMEL1_special_find(area, "handle1", 0);
    cf_h[1] = GAMEL1_special_find(area, "handle2", 0);
    l1_latch_reset(&cf_end);
}
void lsw1_a275_frame(u8 *area)
{
    (void)area;
    if (l1_latch_step(&cf_end, L1_SPECIAL_DONE(cf_h[0]) && L1_SPECIAL_DONE(cf_h[1]), 2.0f)) l1_end_area(277);
}

/* ---- Grievous_A (280; LSW1 98): Grievous (55) beaten -> story cut ep3_generalgrievous_outro at once, free play
 * level end (0x24b830); hearts while ShowHearts == 1 (0x255bc0 / 0x255c00).
 * In lsw1_setpiece.c / lsw1_hud.c: rocks_02 hidden after the intro cuts (0x255b38). */
static l1_boss ga;
void lsw1_a280_init(u8 *area) { (void)area; l1_boss_start(&ga, L1_GRIEVOUS); }
/* The cut's .txt has rotate=90 (LSW1 0x2ab928 -> record +0xa -> 0x2adf00: a rotation-only cut origin). The PSP has no
 * such keyword, so the origin is set here (l1_cut_origin, lsw1_pod.c); a no-op until the cut instance exists. */
extern void l1_cut_origin(u8 *area, const char *name, float x, float y, float z, float c, float s);
void lsw1_a280_frame(u8 *area)
{
    l1s_280_frame(area);
    l1_cut_origin(area, "ep3_generalgrievous_outro", 0.0f, 0.0f, 0.0f, 0.0f, 1.0f);
    if (l1_boss_beaten(&ga, 0.0f)) l1_end_cut("ep3_generalgrievous_outro");
}
void lsw1_a280_hud(void) { l1_boss_hud(&ga); }

/* ---- Temple_C (291; LSW1 109): force_end finished -> story cut ep3_ruinofthejedi_outro at once, free play level
 * end (0x255fb0 start, 0x24cda0 frame). */
static u8 *tc_end_obj; static l1_latch tc_end;
void lsw1_a291_start(u8 *area) { tc_end_obj = GAMEL1_special_find(area, "force_end", 0); l1_latch_reset(&tc_end); }
void lsw1_a291_frame(u8 *area)
{
    if (!tc_end_obj) tc_end_obj = GAMEL1_special_find(area, "force_end", 0);
    if (l1_latch_step(&tc_end, L1_SPECIAL_DONE(tc_end_obj), 0.0f)) l1_end_cut("ep3_ruinofthejedi_outro");
}

/* ---- L1Bonus_A (300; LSW1 120): script var BonusLevelComplete == 1 -> Bonus_Status (302), story and free play
 * alike (0x2563e0 init, 0x256418 frame). */
static u8 *ba_var;
void lsw1_a300_init(u8 *area) { (void)area; ba_var = GAMEL1_var_get(GAMEL1_var_ctx, "BonusLevelComplete", 0); }
void lsw1_a300_frame(u8 *area)
{
    (void)area;
    if (L1_VAR(ba_var) == 1.0f && GAME_next_level == -1) GAMEL1_goto_area(302);
}

/* ---- minikit reveals ---- */
/* Kashyyyk_A (282; LSW1 100): mach_form_a1 finished -> group 0. In lsw1_setpiece.c / lsw1_hud.c: Yoda byte after the Order 66 cut,
 * wookie icon HUD. */
static u8 *ka_m;
void lsw1_a282_start(u8 *area) { ka_m = GAMEL1_special_find(area, "mach_form_a1", 0); l1s_282_start(area); }
void lsw1_a282_frame(u8 *area) { l1_reveal_when_done(&ka_m, 1, 0); l1s_282_frame(area); }

/* Kashyyyk_B (283; LSW1 101): scene object carrot_poop's anim stopped past time 1.0 -> group 0 (0x24bcd0).
 * In lsw1_setpiece.c / lsw1_hud.c: mine effects. */
static u32 kb_carrot[3];
void lsw1_a283_start(u8 *area) { kb_carrot[0] = kb_carrot[1] = kb_carrot[2] = 0; GAMEL1_special_obj(*(u8 **)(area + 0x144), kb_carrot, "carrot_poop", 1); l1s_283_start(area); }
void lsw1_a283_frame(u8 *area)
{
    u8 *an;
    l1s_283_frame(area);
    if (GAMEL1_revealed[0] || !(kb_carrot[1] || kb_carrot[2])) return;
    an = GAMEL1_special_anim(kb_carrot);
    if (an && !(*(volatile u32 *)(an + 0x50) & 1) && *(volatile float *)(an + 0x4c) > 1.0f) GAMEL1_reveal(0);
}

/* Kashyyyk_C (284; LSW1 102): raft1 finished -> group 2. */
static u8 *kc_raft;
void lsw1_a284_start(u8 *area) { kc_raft = GAMEL1_special_find(area, "raft1", 0); }
void lsw1_a284_frame(u8 *area) { (void)area; l1_reveal_when_done(&kc_raft, 1, 2); }

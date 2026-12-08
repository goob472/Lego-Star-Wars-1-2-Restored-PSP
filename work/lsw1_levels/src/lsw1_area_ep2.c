/* lsw1_area_ep2.c - LSW1 Episode II per-area code ported to the PSP engine (see lsw1_area.h, analysis_ep2.md). */
#include "lsw1_area.h"

/* ---- Kamino_E (246; LSW1 57): Jango Fett on the landing platform. +0x14 init 0x245f90, +0x18 frame 0x246e60,
 * +0x24 hud 0x254e50.
 * Fight start (story): the door door_bossout plays the in-area cut ep2_jango_intro; once it has played to its end
 * the game code sets script var JangoFight = 1 (jango.scp: Base waits for it, then StartFight -> SetSide baddie).
 * Free play: level.scp's FreePlayMiniCut starts it. Init zeroes JangoFight / Slave1CanFire / ResetTurrets.
 * Ending: Jango beaten -> story kamino_outro1 (248) at once, free play level end. HUD hearts while ShowHearts == 1.
 * Not ported: Slave I fly-in / firing set piece and turret reset (0x246330), R4 door / turret enabling. */
static l1_boss ke; static u8 *ke_fight, *ke_cut;
void lsw1_a246_init(u8 *area)
{
    l1_boss_start(&ke, L1_JANGO);
    ke_fight = GAMEL1_var_get(GAMEL1_var_ctx, "JangoFight", 0); L1_VAR_SET(ke_fight, 0.0f);
    L1_VAR_SET(GAMEL1_var_get(GAMEL1_var_ctx, "Slave1CanFire", 0), 0.0f);
    L1_VAR_SET(GAMEL1_var_get(GAMEL1_var_ctx, "ResetTurrets", 0), 0.0f);
    ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
}
void lsw1_a246_frame(u8 *area)
{
    if (!ke_cut) ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
    if (!GAME_freeplay && L1_VAR(ke_fight) == 0.0f && L1_CUT_FINISHED(ke_cut)) L1_VAR_SET(ke_fight, 1.0f);
    if (l1_boss_beaten(&ke, 0.0f)) l1_end_area(248);
}
void lsw1_a246_hud(void) { l1_boss_hud(&ke); }

/* ---- Factory_G (259; LSW1 70): blowups prison1..4 all triggered -> story plays ep2_droidfactory_outro at once
 * (cut goes to factory_status), free play ends the level 2 s later. (0x255140 start, 0x247458 frame)
 * Not ported: AI_ObiWan pinned in his restraint with a +-30 deg sway, restraint loop sound. */
static u8 *fg_p[4]; static l1_latch fg_end;
void lsw1_a259_start(u8 *area)
{
    static const char *n[4] = { "prison1", "prison2", "prison3", "prison4" };
    int i;
    for (i = 0; i < 4; i++) fg_p[i] = GAMEL1_special_find(area, n[i], 0);
    l1_latch_reset(&fg_end);
}
void lsw1_a259_frame(u8 *area)
{
    int i, all = 1;
    (void)area;
    for (i = 0; i < 4; i++) if (!L1_SPECIAL_DONE(fg_p[i])) all = 0;
    if (l1_latch_step(&fg_end, all, GAME_freeplay ? 2.0f : 0.0f)) l1_end_cut("ep2_droidfactory_outro");
}

/* ---- Gunship_B (266; LSW1 77): the 12 cube_*blow blowups (cube_b3blow listed twice) all destroyed -> 1 s -> story
 * plays ep2_gunshipcavalry_outro, free play ends the level (0x24a5d8 start, 0x24aa10 frame).
 * Not ported yet: at 15 s the "poop" gizmo is triggered and a 45 s countdown runs (HUD 0x2554a0); at 0 both
 * players are killed. PSP gizmo trigger / countdown HUD signatures differ from LSW1 (unverified). */
static u8 *gb_cube[12]; static l1_latch gb_end;
void lsw1_a266_start(u8 *area)
{
    static const char *n[12] = { "cube_a1blow", "cube_a2blow", "cube_b3blow", "cube_b1blow", "cube_b2blow",
        "cube_b3blow", "cube_c1blow", "cube_c2blow", "cube_c3blow", "cube_d1blow", "cube_d2blow", "cube_d3blow" };
    int i;
    for (i = 0; i < 12; i++) gb_cube[i] = GAMEL1_special_find(area, n[i], 0);
    l1_latch_reset(&gb_end);
}
void lsw1_a266_frame(u8 *area)
{
    int i, all = 1;
    (void)area;
    for (i = 0; i < 12; i++) if (!L1_SPECIAL_DONE(gb_cube[i])) all = 0;
    if (l1_latch_step(&gb_end, all, 1.0f)) l1_end_cut("ep2_gunshipcavalry_outro");
}

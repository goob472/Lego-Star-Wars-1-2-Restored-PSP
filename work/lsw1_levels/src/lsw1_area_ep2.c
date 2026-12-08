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

/* ---- Kamino_D (245; LSW1 56): lightlever_off_01..06 all finished -> minikit group 15.
 * Not ported: switch_lever_01b / close_vents vent logic. */
static u8 *kd_lev[6];
void lsw1_a245_start(u8 *area)
{
    static const char *const n[6] = { "lightlever_off_01", "lightlever_off_02", "lightlever_off_03", "lightlever_off_04",
        "lightlever_off_05", "lightlever_off_06" };
    l1_find_specials(area, kd_lev, n, 6);
}
void lsw1_a245_frame(u8 *area) { (void)area; l1_reveal_when_done(kd_lev, 6, 15); }

/* ---- Jedi_B (262; LSW1 73): Geonosis arena, phases 1..5 and 7 (6 skipped). LSW1 start 0x2482a8, init 0x2487b0,
 * frame 0x249460 (state 0 0x248d30, state 1 0x249238 via table 0x3c5950), hud 0x249e38 (decoded: analysis_jedi_b.md).
 * P1-3: 7 droids at locators phase<P>_1..7 (script phase_droids); ObjectivesLeft drops to 0 once all are dead;
 *       party.scp / freeplay_rescuee.scp then free the prisoner and set PhaseComplete = 1.
 * P4/P5: 6 objective droids. LSW1 spawns them off-screen through its generic 256-point battle spawner (not ported).
 *       PROVISIONAL STAND-IN (needs the owner's OK): spawned at phase<P-3>_1..6 with phase_droids, killed to finish.
 * P7: level.scp spawns Jango after ep2_jedibattle_midtro; beaten -> 0.1 s -> story Jedi_Outro (263), free play end.
 * Free play: the three rescuees (FreePlay_Rescuee) are spawned by the area code; LSW1 places them at the visible
 *       pillar part - here at locators JUMP1..3 (PLACEHOLDER spot, unverified).
 * Story: party.scp's story branch (FreePlay == 0, IAm PadmeClawed / Anakin_Padawan / ObiWanKenObi_JediMaster) ties
 *       the same three to Jump1..3 and sets PhaseComplete once freed; on the PSP the story party is the .txt "player"
 *       list (r2d2, Mace, Luminara, Shaak Ti), so nothing runs that branch: they are spawned here with script party.
 * Not ported: generic battle (Jedi / Luminara / Shaak Ti / Geonosians), 5 s forced hunt, prisoners pinned to their
 * pillars (Restrain* vars), HUD portraits, Jango hearts, column minikit 9 (0x2b6d10). */
#define JB_MAX 8
typedef struct { u8 *chr, *loc; u32 type; s8 st; } jb_obj;    /* st: 0 unused, 1 pending, 2 alive, 3 dead */
static jb_obj jb_o[JB_MAX]; static int jb_n;
static s16 jb_phase, jb_state; static float jb_t, jb_pend_t;
static u8 *jb_v_phase, *jb_v_done, *jb_v_left, *jb_resc[3];
static const char *const jb_rname[3] = { "PadmeClawed", "Anakin_Padawan", "ObiWanKenObi_JediMaster" };
#define D_ "destroyer"
#define S_ "BattleDroid_Security"
#define B_ "SuperBattleDroid"
static const char *const jb_tab[5][7] = {
    { D_, D_, S_, S_, S_, S_, S_ },     /* P1 (LSW1 0x360a80) */
    { D_, D_, B_, B_, B_, B_, B_ },     /* P2 (0x360ac0) */
    { B_, B_, D_, D_, D_, D_, D_ },     /* P3 (0x360b00) */
    { S_, S_, S_, S_, S_, S_, 0 },      /* P4 (0x249008: 6 x 0x40) */
    { S_, S_, S_, B_, B_, B_, 0 } };    /* P5 (3 x 0x40, 3 x 0x3e) */
#undef D_
#undef S_
#undef B_

static void jb_on_dead(u8 *c)          /* LSW1 0x248ae8; PSP calls char+0xd90 once when the char dies */
{
    int i;
    for (i = 0; i < jb_n; i++) if (jb_o[i].chr == c) { jb_o[i].chr = 0; jb_o[i].st = 3; }
}
static void jb_try(jb_obj *o)
{
    u8 *c = l1_spawn_ai(o->type, L1_LOC_POS(o->loc), L1_LOC_YAW(o->loc), "phase_droids", L1_LOC_INFO(o->loc), 0);
    if (!c) return;
    o->chr = c; o->st = 2;
    L1_CHAR_LOCATOR(c) = o->loc;
    L1_CHAR_ONDEAD(c) = jb_on_dead;
}
static void jb_spawn_phase(int p)
{
    int i, lp = p <= 3 ? p : p - 3;
    char nm[10] = { 'p', 'h', 'a', 's', 'e', 0, '_', 0, 0, 0 };
    jb_n = 0; jb_pend_t = 0.0f;
    for (i = 0; i < 7 && jb_tab[p - 1][i] && jb_n < JB_MAX; i++) {
        jb_obj *o = &jb_o[jb_n];
        nm[5] = (char)('0' + lp); nm[7] = (char)('1' + i);
        o->loc = l1_locator(nm);
        if (!o->loc) continue;                         /* LSW1: missing locator -> not counted */
        o->type = l1_type_id(jb_tab[p - 1][i]); o->chr = 0; o->st = 1;
        jb_n++;
        jb_try(o);
    }
}
static int jb_left(void)
{
    int i, n = 0;
    for (i = 0; i < jb_n; i++) {
        jb_obj *o = &jb_o[i];
        if (o->st == 2 && o->chr && L1_CHAR_DEAD(o->chr)) { o->chr = 0; o->st = 3; }
        if (o->st == 1 || o->st == 2) n++;
    }
    return n;
}
static void jb_retry(void)             /* port addition: a spawn that failed is retried for 5 s, then dropped */
{
    int i;
    jb_pend_t += GAME_dt;
    for (i = 0; i < jb_n; i++) if (jb_o[i].st == 1) {
        if (jb_pend_t > 5.0f) jb_o[i].st = 3; else jb_try(&jb_o[i]);
    }
}
void lsw1_a262_start(u8 *area)
{
    int i;
    (void)area;
    jb_phase = 0; jb_state = 0; jb_t = 0.0f; jb_n = 0;
    for (i = 0; i < JB_MAX; i++) { jb_o[i].chr = 0; jb_o[i].st = 0; }
}
void lsw1_a262_init(u8 *area)
{
    int i;
    (void)area;
    for (i = 0; i < jb_n; i++) if (jb_o[i].st == 2) { jb_o[i].chr = 0; jb_o[i].st = 1; }
    GAMEL1_remove_spawned();
    for (i = 0; i < 3; i++) jb_resc[i] = 0;
    jb_v_phase = GAMEL1_var_get(GAMEL1_var_ctx, "Phase", 0);
    jb_v_done = GAMEL1_var_get(GAMEL1_var_ctx, "PhaseComplete", 0);
    jb_v_left = GAMEL1_var_get(GAMEL1_var_ctx, "ObjectivesLeft", 0);
}
void lsw1_a262_frame(u8 *area)
{
    int i;
    (void)area;
    for (i = 0; i < 3; i++) if (!jb_resc[i]) {
        char nm[6] = { 'J', 'U', 'M', 'P', (char)('1' + i), 0 };
        u8 *loc = l1_locator(nm);
        if (loc) jb_resc[i] = l1_spawn_ai(l1_type_id(jb_rname[i]), L1_LOC_POS(loc), 0,
                                          GAME_freeplay ? "FreePlay_Rescuee" : "party", 0, 1);
    }
    if (jb_state == 0) {
        if (jb_phase >= 7) return;
        if (jb_phase + 1 < 4 || jb_t >= 3.0f) {
            jb_phase++; if (jb_phase == 6) jb_phase = 7;
            if (jb_phase <= 5) jb_spawn_phase(jb_phase); else jb_n = 0;
            L1_VAR_SET(jb_v_phase, (float)jb_phase);
            L1_VAR_SET(jb_v_left, (float)jb_left());
            L1_VAR_SET(jb_v_done, 0.0f);
            jb_state = 1; jb_t = 0.0f;
        } else jb_t += GAME_dt;
    } else if (jb_state == 1) {
        int done = 0;
        jb_t += GAME_dt;
        if (jb_phase <= 5) jb_retry();
        if (jb_phase <= 3) {
            L1_VAR_SET(jb_v_left, jb_left() ? 7.0f : 0.0f);   /* LSW1: stays 7, then drops to 0 */
            done = L1_VAR(jb_v_done) == 1.0f;
        } else if (jb_phase <= 5) done = jb_left() == 0;
        else done = GAMEL1_boss_defeated(L1_JANGO) != 0;
        if (done) { jb_state = 2; jb_t = 0.0f; }
    } else {
        if (jb_t < 0.1f) jb_t += GAME_dt;
        else {
            if (jb_phase > 6) l1_end_area(263);
            jb_state = 0; jb_t = 0.0f;
        }
    }
}

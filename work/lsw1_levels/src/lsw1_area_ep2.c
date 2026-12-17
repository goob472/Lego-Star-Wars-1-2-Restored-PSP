/* lsw1_area_ep2.c - LSW1 Episode II per-area code ported to the PSP engine (see lsw1_area.h, analysis_ep2.md). */
#include "lsw1_area.h"
#include "lsw1_vehicle.h"
#include "lsw1_setpiece.h"
#include "lsw1_puzzles.h"

/* ---- Kamino_E (246; LSW1 57): Jango Fett on the landing platform. +0x14 init 0x245f90, +0x18 frame 0x246e60,
 * +0x24 hud 0x254e50.
 * Fight start (story): the door door_bossout plays the in-area cut ep2_jango_intro; once it has played to its end
 * the game code sets script var JangoFight = 1 (jango.scp: Base waits for it, then StartFight -> SetSide baddie).
 * Free play: level.scp's FreePlayMiniCut starts it. Init zeroes JangoFight / Slave1CanFire / ResetTurrets.
 * Ending: Jango beaten -> story kamino_outro1 (248) at once, free play level end. HUD hearts while ShowHearts == 1.
 * In lsw1_setpiece.c / lsw1_hud.c: Slave I fly-in / firing set piece and turret reset (0x246330), R4 door / turret enabling. */
static l1_boss ke; static u8 *ke_fight, *ke_cut;
void lsw1_a246_init(u8 *area)
{
    l1_boss_start(&ke, L1_JANGO);
    ke_fight = GAMEL1_var_get(GAMEL1_var_ctx, "JangoFight", 0); L1_VAR_SET(ke_fight, 0.0f);
    L1_VAR_SET(GAMEL1_var_get(GAMEL1_var_ctx, "Slave1CanFire", 0), 0.0f);
    L1_VAR_SET(GAMEL1_var_get(GAMEL1_var_ctx, "ResetTurrets", 0), 0.0f);
    ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
    l1s_246_init(area);
}
void lsw1_a246_frame(u8 *area)
{
    if (!ke_cut) ke_cut = GAMEL1_cut_find(area, "ep2_jango_intro");
    if (!GAME_freeplay && L1_VAR(ke_fight) == 0.0f && L1_CUT_FINISHED(ke_cut)) L1_VAR_SET(ke_fight, 1.0f);
    if (l1_boss_beaten(&ke, 0.0f)) l1_end_area(248);
    l1s_246_frame(area);
}
void lsw1_a246_hud(void) { l1_boss_hud(&ke); }

/* #106 door cut scenes. LSW1's door handler 0x250a88 plays a door's cut_scene= (door +0x84 cut id, parsed at 0x2a1154) when the
 * door is crossed, once per level (0x54a4a0[cut]), before and instead of the area change / same-area warp. The PSP parses
 * cut_scene= (0x198c60) and throws it away; its door crossing 0x125d3c asks only 0x125960, a hard-coded picker (Mos Eisley /
 * Sarlacc pit). Kamino_A's door1in never played Taun We's cut and Kamino_E's door_bossout (cut_scene="ep2_jango_intro") therefore only moved the players onto the landing pad,
 * the cut never played, the frame above never set JangoFight and Jango waited for good. jal 0x125d94 (hooks_setpiece.txt):
 * when the picker has nothing, a same-area LSW1 door in this table hands its in-area cut record to the PSP's own door-cut
 * path (0x125dc4: pending cut gp-0x5c08, respawn at the door, restart, the restart starts it at 0x115274). Story only, as
 * the picker (free play: level.scp's FreePlayMiniCut). Once: not while the cut is playing (0x2) or after it finished (0x1000). */
extern u8 *GAMEL1_door_cut_pick(u8 *door);                 /* 0x125960 */
extern int GAMEL1_stricmp(const char *a, const char *b);
static const struct { s16 area; const char *door, *cut; } l1_door_cuts[] = {
    { 243, "door1in", "Ep2_DiscoveryOnKamino_TaunWe" },  /* Kamino_A: Taun We meets Obi-Wan inside the door */
    { 246, "door_bossout", "ep2_jango_intro" },             /* Kamino_E: Jango Fett's intro, then the fight */
};
u8 *lsw1_door_cut(u8 *door)
{
    u8 *rec = GAMEL1_door_cut_pick(door), *area = GAME_cur_area, *inst; s32 id; unsigned i;
    if (rec || !door || !area || GAME_freeplay) return rec;
    id = *(volatile s32 *)(area + 0x11c);
    if (id < 197 || *(volatile s16 *)(door + 0x80) != id) return 0;
    for (i = 0; i < sizeof l1_door_cuts / sizeof l1_door_cuts[0]; i++) {
        if (l1_door_cuts[i].area != id || GAMEL1_stricmp((const char *)door, l1_door_cuts[i].door) != 0) continue;
        rec = GAMEL1_cut_find(area, l1_door_cuts[i].cut);
        inst = rec ? *(u8 *volatile *)(rec + 4) : 0;
        if (!inst || (*(volatile u32 *)(inst + 0x88) & 0x1002)) return 0;
        return rec;
    }
    return 0;
}

/* ---- Factory_G (259; LSW1 70): blowups prison1..4 all triggered -> story plays ep2_droidfactory_outro at once
 * (cut goes to factory_status), free play ends the level 2 s later. (0x255140 start, 0x247458 frame)
 * In lsw1_setpiece.c / lsw1_hud.c: AI_ObiWan pinned in his restraint with a +-30 deg sway, restraint loop sound. */
static u8 *fg_p[4]; static l1_latch fg_end;
void lsw1_a259_start(u8 *area)
{
    static const char *n[4] = { "prison1", "prison2", "prison3", "prison4" };
    int i;
    for (i = 0; i < 4; i++) fg_p[i] = GAMEL1_special_find(area, n[i], 0);
    l1_latch_reset(&fg_end);
    l1s_259_start(area);
}
/* LSW1 init 0x2551d8, every (re)start: zeroes the end countdown 0x54a598 (its state byte stays) and the cached AI_ObiWan */
void lsw1_a259_init(u8 *area) { (void)area; fg_end.t = 0.0f; l1s_259_init(); }
void lsw1_a259_frame(u8 *area)
{
    int i, all = 1;
    for (i = 0; i < 4; i++) if (!L1_SPECIAL_DONE(fg_p[i])) all = 0;
    if (l1_latch_step(&fg_end, all, GAME_freeplay ? 2.0f : 0.0f)) l1_end_cut("ep2_droidfactory_outro");
    l1s_259_frame(area);
}

/* ---- Gunship_B (266; LSW1 77): full port in lsw1_vehicle.c (0x24a5d8 start, 0x24a8d0 init, 0x24aa10 frame, 0x2554a0
 * hud): at 15 s the "poop" gadget plays and a 45 s countdown runs; the 12 cube_*blow blowups (cube_b3blow listed
 * twice) all destroyed -> 1 s -> story plays ep2_gunshipcavalry_outro, free play ends the level; time up -> both
 * vehicles are killed. Lasers laser_a1..d2 fire until their gun_X is destroyed. */
void lsw1_a266_start(u8 *area) { l1v_266_start(area); }
void lsw1_a266_frame(u8 *area) { l1v_266_frame(area); }

/* ---- Kamino_D (245; LSW1 56, 0x245c10 / 0x245d28): lightlever_off_01..06 all finished -> consumed + minikit
 * group 15; trigger InPods / a player in a pod opens the close_vents gizmo, otherwise it closes and locks
 * (lsw1_puzzles.c). */
void lsw1_a245_start(u8 *a) { l1p_245_start(a); l1s_245_start(a); }  void lsw1_a245_frame(u8 *a) { l1p_245_frame(a); l1s_245_frame(a); }

/* ---- Kamino_C (244; LSW1 55, 0x244d18 / 0x245030 / 0x2451b0): disco floor -> minikit group 10 (lsw1_puzzles.c) */
void lsw1_a244_start(u8 *a) { l1p_244_start(a); l1s_244_start(a); }  void lsw1_a244_init(u8 *a) { l1p_244_init(a); }
void lsw1_a244_frame(u8 *a) { l1p_244_frame(a); l1s_244_frame(a); }

/* ---- Factory_B (255; LSW1 66, 0x255038 / 0x255060 / 0x2550a8 / 0x255120): juice colour mixing, three right in a
 * row -> mini_tube; belt loop sound / ConveyorStopped (lsw1_puzzles.c). f24 gets no area argument. */
void lsw1_a255_start(u8 *a) { l1p_255_start(a); }  void lsw1_a255_init(u8 *a) { l1p_255_init(a); }
void lsw1_a255_frame(u8 *a) { l1p_255_frame(a); }  void lsw1_a255_f24(void) { if (GAME_cur_area) l1p_255_f24(); }

/* ---- Jedi_B (262; LSW1 73): the Geonosis arena. Full port (phases 1-5/7, generic 256-point battle, objectives,
 * 5 s hunt, Restrain* pinning, free-play prisoners, portraits, Jango hearts, column minikit 9): lsw1_jedib.c. */
void l1j_start(u8 *area); void l1j_init(u8 *area); void l1j_frame(u8 *area); void l1j_hud(u8 *area);
void lsw1_a262_start(u8 *area) { l1j_start(area); }
void lsw1_a262_init(u8 *area) { l1j_init(area); }
void lsw1_a262_frame(u8 *area) { l1j_frame(area); }
void lsw1_a262_hud(void) { if (GAME_cur_area) l1j_hud(GAME_cur_area); }

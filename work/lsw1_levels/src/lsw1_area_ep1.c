/* lsw1_area_ep1.c - LSW1 Episode I per-area code ported to the PSP engine (see lsw1_area.h, analysis_ep1.md). */
#include "lsw1_area.h"

/* ---- Podrace (B 224 -> C 225 -> A 226, three laps). LSW1 kept the laps in its exit-door handler FUN_00250a88:
 * leaving PodRace_A through its door to PodRace_B counts a lap (DAT_0054a5e8, set to 1 at level start by
 * FUN_002504d8); on lap 3 that door instead goes to PodRace_Outro1 (story) or ends the level (free play).
 * PSP port: count the A -> B exits ourselves; from lap 3 on, PodRace_A's doors to B lead to PodRace_Outro1 (227),
 * in free play to PodRace_Status (229), which the PSP door handler 0x125d3c turns into the level end (status-area
 * flag 0x20, same as LSW1's 0x1000 rule). Doors: area+0x1c0 list, count +0x1c4, stride 0xa0, target s16 +0x80.
 * Not ported: lap timer / fail rule, countdown, set pieces (mushroom, avalanche), race HUD. */
static s32 pr_lap = 1; static s8 pr_from_a, pr_counted, pr_retargeted;
void lsw1_a224_start(u8 *area) { (void)area; if (!pr_from_a) pr_lap = 1; pr_from_a = 0; }
void lsw1_a226_start(u8 *area) { (void)area; pr_counted = 0; pr_retargeted = 0; }
void lsw1_a226_frame(u8 *area)
{
    if (!pr_retargeted && pr_lap >= 3) {
        u8 *d = *(u8 **)(area + 0x1c0); s32 n = *(s32 *)(area + 0x1c4), i;
        for (i = 0; d && i < n; i++) {
            s16 *t = (s16 *)(d + i * 0xa0 + 0x80);
            if (*t == 224) *t = GAME_freeplay ? 229 : 227;
        }
        pr_retargeted = 1;
    }
    if (!pr_counted && GAME_next_level == 224) { pr_counted = 1; pr_from_a = 1; pr_lap++; }
}

/* ---- Retake_G (238; LSW1 41): the hangar door R2_door_01 (obstacle, lock=interface) is unlocked by R2's panel
 * -> 3 s -> story Retake_Outro (239), free play level end (0x2545e8 start, 0x242fd8 frame). LSW1 tests flag 0x20 of
 * +0x18, which its interface-unlock code sets in the same step that clears the locked bit (+0x18 & 8, PSP
 * +0x8b & 2); no script unlocks this door. Armed only once the door has been seen locked.
 * Not ported: guard icon HUD (TotalGuards / GuardsToRescue, 0x254618). */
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
 * Not ported: the JarJarHint hint text (0x260b58). */
static u8 *gb_col[4]; static s8 gb_fell[4];
void lsw1_a206_start(u8 *area)
{
    static const char *n[4] = { "column1", "column2", "column3", "column4" };
    int i;
    for (i = 0; i < 4; i++) { gb_col[i] = GAMEL1_gizmo_find(area, n[i]); gb_fell[i] = 0; }
}
void lsw1_a206_frame(u8 *area)
{
    static const float thr[4] = { 5.245f, 5.71f, 6.10f, 7.80f };
    int i, k;
    (void)area;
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
 * Not ported: coin_door SFX. */
static u8 *na_h[12];
void lsw1_a199_start(u8 *area)
{
    static const char *const n[12] = { "handle_lod4", "handle_lod29", "handle_lod11", "handle_lod31", "handle_lod17",
        "handle_lod33", "handle_lod36", "handle_lod35", "handle_lod38", "handle_lod37", "handle_lod40", "handle_lod39" };
    l1_find_specials(area, na_h, n, 12);
}
void lsw1_a199_frame(u8 *area) { (void)area; l1_reveal_when_done(na_h, 6, 0); l1_reveal_when_done(na_h + 6, 6, 1); }

/* Gungan_A (205; LSW1 8, 0x241f40 / 0x2420c8): target_a1 -> group 0, trunk2_exp2 -> group 1.
 * Not ported: wildlife / droid spawner origin_%d -> target_%d, tree effects. */
static u8 *ga_t[2];
void lsw1_a205_start(u8 *area) { static const char *const n[2] = { "target_a1", "trunk2_exp2" }; l1_find_specials(area, ga_t, n, 2); }
void lsw1_a205_frame(u8 *area) { (void)area; l1_reveal_when_done(ga_t, 1, 0); l1_reveal_when_done(ga_t + 1, 1, 1); }

/* Retake_B (234; LSW1 37): statue -> group 10. Not ported: window_* blowup <-> special links, shutter2. */
static u8 *rb_statue;
void lsw1_a234_start(u8 *area) { rb_statue = GAMEL1_special_find(area, "statue", 0); }
void lsw1_a234_frame(u8 *area) { (void)area; l1_reveal_when_done(&rb_statue, 1, 10); }

/* fr_mode.c - "free roam" (FR) route: Cantina hub -> Mos Eisley Spaceport (hub mode) -> Dexter's Diner.
 *
 * Design (the owner, 2026-12-07; see work\diner\README.md):
 *  - A bridge on the outer edge of the hub island spans the pit. Its far end is a 1-way door spline
 *    "door_bridge" (data: add_bridge_door.py). Walking into it loads Mos Eisley A as a separate load.
 *  - While FR is active: no enemies (spawn gate on the AI script name), ambient NPCs, studs/minikits/
 *    breakables and ability gates unchanged; the level-start text crawl is skipped.
 *  - At the Millennium Falcon (area D) the finish door is redirected by DATA (FR copy of area D whose
 *    door_finish_in targets Episode4Ending_A = area 59, which hosts the converted Diner).
 *  - No return route yet; the Diner's episode doors lead nowhere yet.
 *
 * Performance rule: every change is made once at a transition (enter/exit), never per frame.
 * The swaps are pointer/byte writes into the game's own tables and are fully undone by fr_exit().
 */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"
#include "fr_mode.h"

extern u8 GAME_area_table[];                 /* 0x0024c164 198 x 0x80 area records          */
extern u8 GAME_level_table[];                /* 0x002523dc  28 x 0x70 level records         */
extern volatile s32 GAME_next_level;         /* 0x0025c420 next area to load (-1 = none)    */
extern volatile s32 GAME_freeplay;           /* 0x0025c330 free play flag                   */
extern u8 *volatile GAME_cur_area;           /* 0x0025c4a0 current area struct              */
extern volatile float GAME_si_crawl_len;     /* 0x0025c484 level-load crawl length (45.0)   */
extern volatile s32 GAMEFR_cur_level;        /* 0x0025c444 level being loaded / played      */
extern volatile u32 GAME_players[8];          /* 0x002498dc player slot pointers (+0xf22 s16 char id) */
extern void GAME_party_setup(s32 c1, s32 c2, s32 level, s32 m1, s32 one);   /* 0x00117b20 */
extern volatile s16 GAME_slot_char[2];        /* 0x003839f8 per-player char ids (Free Play menu choice) */
extern volatile s32 GAME_fp_mode;             /* 0x0025c114 */
extern volatile s32 GAME_mode_b;            /* 0x0025c334 */

#define AREA_REC(i)        (GAME_area_table + (i) * 0x80)
#define AREA_PATH(i)       (*(const char *volatile *)(AREA_REC(i) + 0x00))
#define AREA_LEVEL_IDX(i)  (*(volatile s8 *)(AREA_REC(i) + 0x28))
#define LEVEL_REC(i)       (GAME_level_table + (i) * 0x70)
#define LEVEL_PATH(i)      (*(const char *volatile *)(LEVEL_REC(i) + 0x04))
#define CUR_AREA_TYPE(p)   (*(volatile s32 *)((p) + 0x120))

#define HUB_TYPE      0x1c
#define LVL_MOSEISLEY 2
#define AREA_MOS_A    20
#define AREA_MOS_B    21
#define AREA_MOS_C    22
#define AREA_MOS_D    23
#define AREA_MOS_E    24
#define AREA_DINER    59
#define FR_CHAR_DEXTER 240   /* gen_chars_ext.py / chars.json */
#define FR_CHAR_WA7    241
#define AREA_FLAGS(i)      (*(volatile u32 *)(AREA_REC(i) - 4))   /* real record starts 8 bytes before the path word */
#define AREA_FL_CUTSCENE   0x20
#define CRAWL_DEFAULT 45.0f
/* Diner terrain capacities for area 59 (u16 +0x44 maxterlist, u16 +0x42 max terrain platforms; LSW2 default 256/128).
 * diner_install.py prints the values the converted map_e needs; LSW1-PSP measured ~400 groups for map_e. */
/* FR_FREEPLAY=1 (default, the owner's design): free play in FR so the players keep their own characters. Entered the
 * way the game's Free Play menu does it (001542d8): GAME_party_setup(char1, char2, level, -1, 1), fp mode 2,
 * fp flag2 1, free play 1. Setting only GAME_freeplay (first version) crashed PPSSPP a few seconds into the level
 * (stock BH build too). */
#ifndef FR_FREEPLAY
#define FR_FREEPLAY 1
#endif
#ifndef DINER_TERLIST
#define DINER_TERLIST   400
#endif
#ifndef DINER_PLATFORMS
#define DINER_PLATFORMS 0      /* 0 = keep the record's value */
#endif
#define AREA_U16(i, o)     (*(volatile u16 *)(AREA_REC(i) + (o)))

static const char fr_door_name[]  = "door_bridge";
static const char fr_d_path[]     = "episode_iv\\MosEisley_FR\\MosEisley_D";
static const char fr_c_path[]     = "episode_iv\\MosEisley_FR\\MosEisley_C";   /* FR area C: no midtro cutscene */
static const char fr_a_path[]     = "episode_iv\\MosEisley_FR\\MosEisley_A";   /* FR area A: night (make_night_area.py) */
static const char fr_b_path[]     = "episode_iv\\MosEisley_FR\\MosEisley_B";   /* FR area B: night (make_night_area.py) */

static volatile s32 fr_active;
static s32 fr_prev_area = -1;          /* FR11: the FR area started before the current one */
static s32 fr_first_area;                   /* set by fr_enter: the next FR area start takes over the Cantina studs */
static void fr_take_cantina_studs(void);
static const char *fr_saved_d_path, *fr_saved_c_path, *fr_saved_a_path, *fr_saved_b_path;
static s32 fr_saved_fp_mode, fr_saved_fp_flag2;
static s8  fr_saved_diner_level;
static s32 fr_saved_freeplay;
static u32 fr_saved_diner_flags;
static s32 fr_crawl_cut;

static int fr_lower(int c) { return (c >= 'A' && c <= 'Z') ? c + 32 : c; }
static int fr_streq_nocase(const char *a, const char *b)
{
    if (!a || !b) return 0;
    while (*a && fr_lower(*a) == fr_lower(*b)) { a++; b++; }
    return fr_lower(*a) == fr_lower(*b);
}

static void fr_enter(void)
{
    if (fr_active) return;
    fr_saved_d_path      = AREA_PATH(AREA_MOS_D);
    fr_saved_c_path      = AREA_PATH(AREA_MOS_C);
    fr_saved_a_path      = AREA_PATH(AREA_MOS_A);
    fr_saved_b_path      = AREA_PATH(AREA_MOS_B);
    fr_saved_diner_level = AREA_LEVEL_IDX(AREA_DINER);
    fr_saved_freeplay    = GAME_freeplay;
    /* No level-folder swap: the game matches areas to their level by the level folder + name text, so a
     * different moseisley.txt location crashed PPSSPP ~4 s into the level (2026-12-07). Enemies are gated by
     * fr_spawn_gate instead. */
    AREA_PATH(AREA_MOS_C)       = fr_c_path;       /* FR area C: no midtro cutscene          */
    AREA_PATH(AREA_MOS_D)       = fr_d_path;       /* FR area D: falcon door -> Diner        */
    AREA_PATH(AREA_MOS_A)       = fr_a_path;       /* FR area A: night                       */
    AREA_PATH(AREA_MOS_B)       = fr_b_path;       /* FR area B: night                       */
    AREA_LEVEL_IDX(AREA_DINER)  = LVL_MOSEISLEY;
    fr_saved_diner_flags        = AREA_FLAGS(AREA_DINER);
    AREA_FLAGS(AREA_DINER)     &= ~AREA_FL_CUTSCENE;  /* Episode4Ending_A is a cutscene slot: make the Diner a play area */
#if FR_FREEPLAY
    {   /* keep the players' own characters: the Free Play menu's own start sequence (001542d8) */
        s32 c1 = GAME_players[0] ? *(volatile s16 *)(GAME_players[0] + 0xf22) : -1;
        s32 c2 = GAME_players[1] ? *(volatile s16 *)(GAME_players[1] + 0xf22) : -1;
        fr_saved_fp_mode = GAME_fp_mode; fr_saved_fp_flag2 = GAME_mode_b;
        GAME_slot_char[0] = (s16)c1; GAME_slot_char[1] = (s16)c2;
        GAME_party_setup(c1, c2, LVL_MOSEISLEY, -1, 1);
        GAME_fp_mode = 2; GAME_mode_b = 1; GAME_freeplay = 1;
    }
#endif
    if (AREA_U16(AREA_DINER, 0x44) < DINER_TERLIST) AREA_U16(AREA_DINER, 0x44) = DINER_TERLIST;
    if (DINER_PLATFORMS && AREA_U16(AREA_DINER, 0x42) < DINER_PLATFORMS) AREA_U16(AREA_DINER, 0x42) = DINER_PLATFORMS;
    fr_first_area = 1;
    fr_prev_area = -1;
    fr_active = 1;
}

extern volatile u32 GAME_stud_carry[8];   /* 0x003707d0 per-player stud counter carried across areas (000fa314 saves it
                                              at area exit; 00101098 restores it only within the same level, else 0) */
/* Studs collected in free roam (#5, 2026-12-08). Measured with real pickups (teleport onto entries of the area stud
 * list, area+0x10d8 count area+0x1100 stride 0x34): in FR they go into the players' level counter (char +0x744), not
 * into the saved total (SAVE+0x3cc = 0x36ec4c), and FR never reaches a Status screen, so leaving through the pause
 * menu "Mos Eisley Cantina" exit or a Diner door dropped them. fr_take_cantina_studs records each counter's start
 * value; on leaving FR the gain (counter carried out of the last FR area minus that start) is added to the total. */
extern volatile u32 GAME_save_studs;      /* 0x0036ec4c SAVE+0x3cc persistent stud total (shop, HUD) */
static u32 fr_stud_start[2];
static s32 fr_stud_valid;
static void fr_bank_studs(void)
{
    s32 i; u32 add = 0;
    if (!fr_stud_valid) return;
    for (i = 0; i < 2; i++)
        if (GAME_stud_carry[i] > fr_stud_start[i]) add += GAME_stud_carry[i] - fr_stud_start[i];
    GAME_save_studs = (GAME_save_studs + add < GAME_save_studs) ? 0xffffffffu : GAME_save_studs + add;
    fr_stud_valid = 0;
}

static void fr_brawl_restore(void);
static void fr_brawl_area(u8 *area, s32 idx);
static void fr_exit(void)
{
    if (!fr_active) return;
    fr_brawl_restore();
    fr_bank_studs();
    AREA_PATH(AREA_MOS_C)      = fr_saved_c_path;
    AREA_PATH(AREA_MOS_D)      = fr_saved_d_path;
    AREA_PATH(AREA_MOS_A)      = fr_saved_a_path;
    AREA_PATH(AREA_MOS_B)      = fr_saved_b_path;
    AREA_LEVEL_IDX(AREA_DINER) = fr_saved_diner_level;
    AREA_FLAGS(AREA_DINER)     = fr_saved_diner_flags;
    GAME_freeplay = fr_saved_freeplay;
#if FR_FREEPLAY
    GAME_fp_mode = fr_saved_fp_mode; GAME_mode_b = fr_saved_fp_flag2;
#endif
    fr_active = 0;
}

int fr_on(void) { return fr_active; }

/* Direct entry into the Diner from a non-hub area (LSW1 levels thread). See fr_mode.h. Once per call, no per-frame work. */
void fr_diner_enter(void)
{
    if (bh_on()) return;
    fr_enter();
    GAME_next_level = AREA_DINER;
}

/* FR1: hook 0x00125d40, entry of the door handler 0x00125d3c(door, flag); a0 = door record
 * (+0 inline spline name). Runs before the handler's own "next area already set" check, so
 * setting GAME_next_level here makes the handler return at once. */
void fr_door_hook(u32 *regs)
{
    const char *door = (const char *)regs[W_A0];
    if (!door || !GAME_cur_area || bh_on() || GAME_next_level != -1) return;
    if (CUR_AREA_TYPE(GAME_cur_area) != HUB_TYPE) return;
    if (!fr_streq_nocase(door, fr_door_name)) return;
    fr_enter();
    GAME_next_level = AREA_MOS_A;
}

/* Owner 2026-12-09: in the free-roam spaceport the doors that a character terminal opens (protocol droid, astromech,
 * stormtrooper, bounty hunter panels) are open from the start, so the way to the Falcon needs no particular
 * character. A terminal door is an obstacle gizmo with the lock bit set (gizmo +0x8b & 2, the bit the game's
 * DoorLocked 0x1b5c34 tests and the R2 / C-3PO interface clears): in FR every locked gizmo of the area is unlocked
 * and its open animation started (0x188408, as the interface does). Gizmos: area+0x250 pointer array, count +0x1cc.
 * Story / free-play Mos Eisley outside FR is untouched. Runs once per area start. */
extern void GAMEFR_obstacle_play(u32 zero, u8 *gizmo, u32 play, u32 zero2);   /* 0x188408 */
extern u8 *GAMEFR_special_find(u8 *area, const char *name, u32 zero);   /* 0x1a2704 */
extern void GAMEFR_blowup(u8 *special, u32 effects, u8 *who);            /* 0x1a3538 */
extern void GAMEFR_consume(u8 *special);                               /* 0x1a4a68 */
volatile u32 fr_scanner_off;           /* scanner emitters consumed in area C (memory tests): 4 expected */
volatile u32 fr_doors_opened;          /* how many the last FR area start opened (memory tests) */
static void fr_open_terminal_doors(u8 *area)
{
    u8 **arr = *(u8 **volatile *)(area + 0x250);
    s32 n = *(volatile s32 *)(area + 0x1cc), k;
    fr_doors_opened = 0;
    if (!arr || n <= 0 || n > 1000) return;
    for (k = 0; k < n; k++) {
        u8 *g = arr[k];
        u32 w;
        if (!g) continue;
        w = *(volatile u32 *)(g + 0x88);
        if (!((w >> 24) & 2)) continue;
        /* Owner 2026-12-09: not the bounty-hunter door on the ledge beside the area A spawn point: opening it plays
         * its camera shot (the door breaks apart, bricks fall into the street) every time the spaceport is entered,
         * and it is not on the way to the Falcon. Area A only (area D has its own Bounty_door1). */
        if (*(volatile s32 *)(area + 0x11c) == AREA_MOS_A && fr_streq_nocase((const char *)g, "Bounty_door1")) continue;
        *(volatile u32 *)(g + 0x88) = w & ~(2u << 24);
        GAMEFR_obstacle_play(0, g, 1, 0);
        fr_doors_opened++;
    }
    /* Owner 2026-12-09: the droid scanner across the bar's entrance (area C) is off in FR. Its script (ai/level1.scp)
     * pushes DROID characters back until ForceComplete "spark1".."spark4", i.e. until the four emitters have been
     * blown up, then runs SetForceBack "FALSE" itself. The emitters are consumed here with the engine's own call
     * (special +0x20 |= 0x100, what ForceComplete reads), so the level reaches its normal "scanner destroyed" state. */
}

/* Runs on the first obstacle update of the area (the first game frame, still behind the load fade), so the player
 * never sees the scanner (owner 2026-12-09: "destroyed from the start"). */
/* Area B (owner 2026-12-15): its two scrap barricades across the street (blow-ups only an AT-ST shot breaks,
 * junk_02 / junk_04) go the same way, so they are gone from the first frame: no debris, no studs. */
static void fr_gone_specials(u8 *area, const char *const *names, s32 n)
{
    s32 k;
    for (k = 0; k < n; k++) {
        u8 *sp = GAMEFR_special_find(area, names[k], 0);
        if (!sp || (*(volatile u16 *)(sp + 0x20) & 0x100)) continue;
        GAMEFR_blowup(sp, 0, 0);                                    /* the blow-up a finished Force move ends in (0x1d5fd0), without debris */
        if (!(*(volatile u16 *)(sp + 0x20) & 0x100)) GAMEFR_consume(sp);
        fr_scanner_off++;
    }
}
static void fr_scanner_destroy(u8 *area)
{
    static const char *const spark[4] = { "spark1", "spark2", "spark3", "spark4" };
    static const char *const junk[2] = { "junk_02", "junk_04" };
    s32 idx = *(volatile s32 *)(area + 0x11c);
    fr_scanner_off = 0;
    if (idx == AREA_MOS_C) fr_gone_specials(area, spark, 4);
    if (idx == AREA_MOS_B) fr_gone_specials(area, junk, 2);
}

/* The area start (and the level script's first frames) set the locks again after FR2 runs, so the doors are opened
 * once, a moment later: bh_sit_door (the mod's existing hook in the obstacle update loop 0x18b1f4, one call per
 * obstacle per frame) calls this; FR_DOORS_WAIT calls after an FR area start it opens the doors and disarms itself.
 * Idle cost: one compare per call. */
#define FR_DOORS_ARMED  0x7fffffff
#define FR_DOORS_FRAMES 40          /* the doors: this many frames after the area start (area A: 151 obstacles) */
static u8 *volatile fr_doors_area;
static volatile s32 fr_doors_wait;
/* FR11 (owner 2026-12-15): the way out of the Cantina (area C, door_c_to_d) leads straight into the Falcon's hangar:
 * area D's long hallway (x 52..95) is skipped. When D starts right after C, the players are put at the hangar's
 * entrance (D's own locators ENDTEST and OUTOFWAY_1) from the area's first frame, behind the load fade, for
 * FR_HANGAR_FRAMES frames, so the door's walk-in does not take them back. All four position copies are written
 * (+0x6c current, +0x90 / +0x9c / +0xa8 previous and physics). The hallway is still there: the hangar door
 * (door_falcon_in / _out) and D's door back to C are unchanged. */
#define FR_HANGAR_FRAMES 20
static s32 fr_hangar_go, fr_hangar_calls;
static const float fr_hangar_pos[2][3] = { { 115.75f, -0.48f, -15.48f }, { 117.09f, -0.48f, -14.50f } };
static void fr_hangar_place(void)
{
    static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
    s32 i, k;
    for (i = 0; i < 2; i++) {
        u8 *p = (u8 *)GAME_players[i];
        if (!p) continue;
        for (k = 0; k < 4; k++) {
            volatile float *v = (volatile float *)(p + off[k]);
            v[0] = fr_hangar_pos[i][0]; v[1] = fr_hangar_pos[i][1]; v[2] = fr_hangar_pos[i][2];
        }
    }
}
void fr_obstacle_tick(u32 *regs)
{
    (void)regs;
    if (fr_hangar_calls > 0) {
        if (fr_active && GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == AREA_MOS_D) fr_hangar_place();
        else fr_hangar_calls = 1;
        fr_hangar_calls--;
    }
    if (!fr_doors_area) return;
    if (fr_doors_wait == FR_DOORS_ARMED) {                      /* first call after the area start */
        s32 n = *(volatile s32 *)(fr_doors_area + 0x1cc);
        if (fr_active && GAME_cur_area == fr_doors_area) fr_scanner_destroy(fr_doors_area);
        if (n < 1) n = 1;
        if (n > 1000) n = 1000;
        if (fr_hangar_go) { fr_hangar_go = 0; fr_hangar_calls = FR_HANGAR_FRAMES * n; fr_hangar_place(); }
        fr_doors_wait = FR_DOORS_FRAMES * n;                    /* this hook runs once per obstacle per frame */
        return;
    }
    if (--fr_doors_wait > 0) return;
    if (fr_active && GAME_cur_area == fr_doors_area) fr_open_terminal_doors(fr_doors_area);
    fr_doors_area = 0;
}

extern volatile u32 GAMEFR_hint_cur;          /* FR9, below */
/* FR2: hook 0x0012d9c4, entry of the area-start function 0x0012d9c0(area); a0 = area struct
 * (+0x11c area index). Leaving the FR set of areas (Mos Eisley A..E, Diner) ends FR mode. */
/* FR12 (owner 2026-12-15): the player's unlocked characters in the spaceport crowd, as in the Cantina.
 * The crowd scripts (make_night_area.py) create type=RandomMap creatures; CreateCreatures (0x1cc8b0) only accepts
 * that type in the Cantina (0x1ccebc: area +0x11c == 0xb0), so fr_randommap_area makes that one read see the
 * Cantina's number in the spaceport, and the pick (bh_sitters.c, after the stock picker 0x1523e0) is ours: a loaded
 * character the player has unlocked, a person (not a vehicle; char flag 0x2000 clear, not weirdo1/2), not on screen
 * already. lsw1_flow.c streams them in (bh_crowd_tick_fr) as the Cantina does. */
extern s32 (*volatile bh_randommap_fr)(void);
extern u8  GAME_char_table[];               /* 0x00245414 stride 0x48, +4 flags        */
extern u8  GAME_char_runtime[];             /* 0x003708dc stride 0x11c, s16 model slot */
extern u8 *volatile GAME_model_table_ptr;   /* 0x0024a480 entries 0x10, +2 type (4 = vehicle) */
extern u32 GAME_char_is_loaded(int id);     /* 0x000e1a54 (id) -> record or 0          */
int GAME_char_unlocked(int id);             /* 0x000ff7a0                              */
extern volatile u32 GAME_rand_state;        /* 0x0025c2d8 (read only)                  */
#define FR_CHARS      (*(u8 *volatile *)0x0025c558)   /* character array (stride 0xf68), +0x20c bit 0 in use, +0xf22 id */
#define FR_CHARS_N    (*(volatile s32 *)0x0025de9c)
static volatile s32 fr_hub_number = 0xb0;
static int fr_spaceport(void)
{
    s32 idx;
    if (!fr_active || bh_on() || !GAME_cur_area) return 0;
    idx = *(volatile s32 *)(GAME_cur_area + 0x11c);
    return idx >= AREA_MOS_A && idx <= AREA_MOS_E;
}
void fr_randommap_area(u32 *regs)   /* hook 0x1ccec0: displaced `sw s1,0x1a0(sp) ; lw a0,0x11c(a0)`, a0 = area */
{
    if (fr_spaceport()) regs[W_A0] = (u32)&fr_hub_number - 0x11c;
}
static s32 fr_randommap_pick(void)
{
    static u8 cand[0xf0];
    static u32 st;
    u8 used[0xf0];
    const u8 *mt = GAME_model_table_ptr;
    u8 *c = FR_CHARS;
    s32 i, n = 0, cnt = FR_CHARS_N;
    if (!fr_spaceport()) return -1;
    for (i = 0; i < 0xf0; i++) used[i] = 0;
    for (i = 0; c && i < cnt && i < 64; i++, c += 0xf68) {
        s16 id = *(volatile s16 *)(c + 0xf22);
        if ((*(volatile u32 *)(c + 0x20c) & 1) && id >= 0 && id < 0xf0) used[id] = 1;
    }
    for (i = 0; i < 0xf0; i++) {
        s16 slot;
        if (used[i] || (u32)(i - 0xa2) < 2u) continue;                          /* weirdo1 / Weirdo2 */
        if (*(volatile u32 *)(GAME_char_table + 4u + (u32)i * 0x48u) & 0x2000u) continue;
        slot = *(volatile s16 *)(GAME_char_runtime + (u32)i * 0x11cu);
        if (slot == -1 || !mt || mt[(u32)(s32)slot * 0x10u + 2u] == 4) continue;
        if (!GAME_char_is_loaded(i) || !GAME_char_unlocked(i)) continue;
        cand[n++] = (u8)i;
    }
    if (!n) return 0xff;                                                        /* none: no creature this time */
    st = ((st ^ GAME_rand_state) * 0x24cdu + 1u) & 0xffffu;
    return cand[st % (u32)n];
}

void fr_area_hook(u32 *regs)
{
    u8 *area = (u8 *)regs[W_A0];
    s32 idx;
    bh_randommap_fr = fr_randommap_pick;
    if (!fr_active || !area) return;
    idx = *(volatile s32 *)(area + 0x11c);
    if ((idx >= AREA_MOS_A && idx <= AREA_MOS_E) || idx == AREA_DINER) {
        if (idx != AREA_DINER) {
            fr_doors_area = area; fr_doors_wait = FR_DOORS_ARMED; GAMEFR_hint_cur = 0;   /* doors: opened once the area's own start-up is over; FR9: no tip left over */
            fr_brawl_area(area, idx);                                                   /* FR10 */
            fr_hangar_go = (idx == AREA_MOS_D && fr_prev_area == AREA_MOS_C);          /* FR11 */
        }
        fr_prev_area = idx;
        return;
    }
    fr_exit();
}

/* FR3: hook 0x001b4620 in the creature constructor 0x001b45e8; a3 = AI script name.
 * The displaced `or v0,a1,t3` is the constructor's "nothing to build" test: a1 = t3 = 0
 * makes it return 0, so the enemy is never created (no per-frame cost, no despawn pop).
 * Every enemy script of Mos Eisley A-E (their level scripts and the creatures placed in their .ai2): area B's
 * patrol (TROOP..TROOP_2), the reinforcements' SpawnAttack, and the jawa speeder thieves (thief) too. The
 * sandtroopers of the free-roam crowd use the crowd script (frcrowd, make_night_area.py), so they are built. */
static const char *const fr_enemy_scripts[] = {
    "storm", "stormreinforce", "stormgate", "stormthief", "takeover",
    "atsttrooper", "missiontrooper", "spy", "hangarattack", "patrol", "spawnattack", "thief", "sniper", 0
};
void fr_spawn_gate(u32 *regs)
{
    const char *script = (const char *)regs[W_A3];
    int i;
    if (!fr_active || bh_on() || !script) return;
    for (i = 0; fr_enemy_scripts[i]; i++)
        if (fr_streq_nocase(script, fr_enemy_scripts[i])) { regs[W_A1] = 0; regs[W_T3] = 0; return; }
}

/* FR4 (release builds only; the debug build's SI6 hook owns this address and already zeroes it):
 * hook 0x0012e338, entry of the level-load crawl loop. Skip the story crawl in FR. Only for FR's own level
 * (Mos Eisley, which the Diner joins in FR): this runs before the area start that ends FR (0xf6024 before
 * 0xf60c4 -> 0x12d9c0), so a chapter started from a Diner door after the pause menu's Diner entry still saw FR on
 * and got a crawl of length 0, gone as soon as the level had loaded (#58). */
void fr_crawl_hook(u32 *regs)
{
    (void)regs;
    if (fr_active && GAMEFR_cur_level == LVL_MOSEISLEY) { GAME_si_crawl_len = 0.0f; fr_crawl_cut = 1; }
    else if (fr_crawl_cut) { GAME_si_crawl_len = CRAWL_DEFAULT; fr_crawl_cut = 0; }
}

/* FR5: wrap of the `jal 0x001d0e9c` at 0x001d1524, the last call of the area pickup reset 0x001d12c8(area).
 * Just before it, the reset sets each minikit pickup's active byte (+0x2e) in the minikit list (area+0x10ec,
 * count area+0x1114, stride 0x34). Hidden minikits (blowups, bins, build-its) only "appear" (0x001d2770) when
 * that byte is set, so clearing it here removes every minikit of the area while FR is on, once per area load. */
#define AREA_MK_LIST(p)   (*(u8 *volatile *)((p) + 0x10ec))
#define AREA_MK_COUNT(p)  (*(volatile s32 *)((p) + 0x1114))
#define PICKUP_STRIDE     0x34
void fr_minikits_pre(u32 *regs)
{
    u8 *area = (u8 *)regs[W_A0];
    u8 *list;
    s32 i, n;
    if (!fr_active || !area) return;
    list = AREA_MK_LIST(area); n = AREA_MK_COUNT(area);
    if (!list) return;
    for (i = 0; i < n; i++) list[i * PICKUP_STRIDE + 0x2e] = 0;
}

/* FR6: hook 0x001180b8 in the level-end function 0x00118088 (displaced `lw a0,-0x6790(gp) ; sw a1,-0x6448(gp)`):
 * a1 = the next area it is about to store (the level's Status screen, area 28 for Mos Eisley). In free play the
 * Falcon door (door_finish_in -> MosEisley_Outro1, a cutscene area) ends the level here. While FR is on the next
 * area becomes the Diner (59): the normal fade-to-black load, no outro (the owner 2026-12-07: too long), no Status
 * screen, so no stud tally and no level-complete credit for Mos Eisley. Runs only at a level end. */
/* Studs "straight to the total, like the Cantina" (the owner 2026-12-07): the Cantina HUD/total IS the player's
 * counter (char +0x744), carried in GAME_stud_carry when leaving. Entering Mos Eisley is a new level, so the game
 * starts the counter at 0 and only the Status screen would add it back. In FR the first area's counters start
 * from the carried Cantina value instead; Mos Eisley A-E and the Diner are the same level, so the game's own carry
 * keeps the running total from there (pickups add to it live, the HUD shows it). Once per FR entry. */
static void fr_take_cantina_studs(void)
{
    s32 i;
    for (i = 0; i < 2; i++) {
        volatile u32 *c;
        fr_stud_start[i] = 0;
        if (!GAME_players[i]) continue;
        c = *(volatile u32 *volatile *)(GAME_players[i] + 0x744);
        if (c) *c = GAME_stud_carry[i];
        fr_stud_start[i] = c ? *c : 0;
    }
    fr_stud_valid = 1;
}
void fr_levelend_hook(u32 *regs)
{
    if (!fr_active || bh_on()) return;
    regs[W_A1] = AREA_DINER;
}

/* FR7: hook 0x0019d65c in the level .txt parser 0x0019d1f8, right after its characters_start..end block (displaced
 * `lw a0,-0x4820(gp) ; lw a2,-0x4818(gp)`; a1 = resident count already loaded, list terminators not yet written).
 * While FR is on, Dexter (240) and WA-7 (241) are appended as residents exactly as a `character="x",resident` line
 * does (both lists, u16 id + u16 1), so the Diner (area 59, loaded under Mos Eisley) has their models. The story
 * moseisley.txt is untouched and story Mos Eisley never gets them. Runs once per level load. */
extern volatile s32 GAME_res_count;      /* 0x0025e04c gp-0x481c resident list A count (max 0x30) */
extern volatile s32 GAME_res2_count;     /* 0x0025e050 gp-0x4818 resident list B count (max 0x30) */
extern volatile u16 GAME_res_list[];     /* 0x00388150 list A: u16 id, u16 flag */
extern volatile u16 GAME_res2_list[];    /* 0x00388218 list B */
static void fr_res_add(volatile u16 *l, volatile s32 *n, u16 id)
{
    s32 i;
    for (i = 0; i < *n; i++) if (l[i * 2] == id) return;
    if (*n >= 0x30) return;
    l[*n * 2] = id; l[*n * 2 + 1] = 1; (*n)++;
}
void fr_residents_hook(u32 *regs)
{
    if (!fr_active || bh_on()) return;
    fr_res_add(GAME_res_list, &GAME_res_count, FR_CHAR_DEXTER);
    fr_res_add(GAME_res_list, &GAME_res_count, FR_CHAR_WA7);
    fr_res_add(GAME_res2_list, &GAME_res2_count, FR_CHAR_DEXTER);
    fr_res_add(GAME_res2_list, &GAME_res2_count, FR_CHAR_WA7);
    regs[W_A1] = (u32)GAME_res_count;
}

/* FR8: wrap (POST) of the area-start `jal 0x00101098` at 0x0012fb78 (player stud counter init: carry within the
 * same level, else 0). Runs right after the counters are set; on the first FR area it replaces the 0 with the
 * Cantina value (see fr_take_cantina_studs). Once per area load. */
void fr_studinit_post(u32 *regs)
{
    (void)regs;
    if (!fr_active || bh_on() || !fr_first_area) return;
    fr_first_area = 0;
    fr_take_cantina_studs();
}

/* FR9 (owner 2026-12-15): no tips in the free-roam spaceport (areas A-E), e.g. "Walk up to friendly characters and
 * press [TAG] ..." (text 602) or "Approach piles of LEGO and hold [SPECIAL] to build" (604). Every tip goes through
 * hint_set 0x140bac(text id, force) (34 callers: the engine's own checks and the scripts' SetHint); for a negative id
 * it returns at once through 0x140d10, which also clears the tip on screen (gp-0x616c = 0). So while FR is on in Mos
 * Eisley the id reads -1. fr_area_hook clears a tip still up from the area before. The Diner and every other place
 * are unchanged. */
static int fr_in_spaceport(u8 *area)
{
    s32 idx;
    if (!fr_active || !area) return 0;
    idx = *(volatile s32 *)(area + 0x11c);
    return idx >= AREA_MOS_A && idx <= AREA_MOS_E;
}
void fr_hint_hook(u32 *regs)                 /* hook 0x00140bac */
{
    if (fr_in_spaceport(GAME_cur_area)) regs[W_A0] = 0xffffffffu;
}

/* FR10: the Cantina's brawl in the free-roam spaceport (owner request 2026-12-15: the crowd there, sandtroopers too,
 * behaves as the Cantina's; its script is the Cantina crowd's, make_night_area.py). The damage function 0x137694
 * has two Cantina-only rules, and the free-roam spaceport areas get both:
 *  - the side rules (0x1379bc..0x137be0) let a blow land on a neutral character when the area "behaves as" the
 *    Cantina, 176: the area record's word +0x12ec, which lsw1_areaid.c / post_areaid.py keep (only this load
 *    compares that word with 176). While FR is on the areas' words say 176; fr_exit puts their own number back.
 *  - the hit victim's script goes to "TakenHitFromPlayer" (0x230f54) when the attacker is a player
 *    (+0x20c & 0x80) and the real area +0x11c is 176 (0x137c64), else to "TakenHit" (0x230f68, 0x137ccc), with
 *    the same call after either. fr_takenhit_pre / _post wrap that second call: in the free-roam spaceport a
 *    player's hit asks for "TakenHitFromPlayer" and, if the script has no such state, for "TakenHit", as the
 *    Cantina does. The crowd script's TakenHitFromPlayer starts the brawl (SetStateArea EnterBrawl). */
#define AREA_ACTS_AS 0x12ec
#define CANTINA_AREA 176
extern int  GAMEFR_set_state(u8 *ai, const char *state);   /* 0x000cbc24 */
extern char GAMEFR_str_hit_player[], GAMEFR_str_hit[];     /* "TakenHitFromPlayer" / "TakenHit" */
static u8 *fr_brawl_areas[AREA_MOS_E - AREA_MOS_A + 1];
static s32 fr_hit_swapped;
static void fr_brawl_area(u8 *area, s32 idx)
{
    if (idx < AREA_MOS_A || idx > AREA_MOS_E) return;
    fr_brawl_areas[idx - AREA_MOS_A] = area;
    *(volatile s32 *)(area + AREA_ACTS_AS) = CANTINA_AREA;
}
static void fr_brawl_restore(void)
{
    s32 i;
    for (i = 0; i <= AREA_MOS_E - AREA_MOS_A; i++) {
        u8 *a = fr_brawl_areas[i];
        if (a && *(volatile s32 *)(a + AREA_ACTS_AS) == CANTINA_AREA) *(volatile s32 *)(a + AREA_ACTS_AS) = *(volatile s32 *)(a + 0x11c);
        fr_brawl_areas[i] = 0;
    }
}
void fr_takenhit_pre(u32 *regs)              /* wrap 0x00137ccc: jal 0xcbc24(victim AI = s7, "TakenHit"); s4 = attacker */
{
    u8 *att = (u8 *)regs[20];
    fr_hit_swapped = 0;
    if (!fr_in_spaceport(GAME_cur_area) || !att || !(*(volatile u32 *)(att + 0x20c) & 0x80)) return;
    regs[W_A1] = (u32)GAMEFR_str_hit_player; fr_hit_swapped = 1;
}
void fr_takenhit_post(u32 *regs)
{
    if (fr_hit_swapped && !regs[2]) regs[2] = (u32)GAMEFR_set_state((u8 *)regs[23], GAMEFR_str_hit);
    fr_hit_swapped = 0;
}

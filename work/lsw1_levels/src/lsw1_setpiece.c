/* lsw1_setpiece.c - LSW1 per-area set pieces and area sounds ported to the LSW2 PSP engine.
 * Source: work/lsw1_areacode/NNN_<Area>.c + work/dump_lsw1 (Ghidra of SLUS_210.83); PSP functions from work/dump_psp.
 * Report (LSW1 decode, exact numbers, PSP mapping, UNVERIFIED items, memory-only tests): port_setpieces.md.
 * Hooks: l1s_<area>_<slot>() are called from the existing weak area hooks (diffs in the report); areas without a hook
 * define their weak lsw1_a<id>_<slot> here. Level-session state (LSW1 clears it at level start 0x2504d8) is reset
 * from a wrap of the level-start call 0x12686c -> 0x1265c0 (hooks_setpiece.txt). */
#include "lsw1_setpiece.h"
#include "lsw1_puzzles.h"
#include "chars_lsw1.h"

/* ---------------------------------------------------------------- game functions / data (game_syms_setpiece.txt) */
extern void GAMEL1S_special_show(u32 *h, u32 on);          /* 0x15f78  = LSW1 0x114e50 */
extern float *GAMEL1S_special_pos(u32 *h);                 /* 0x15c50  = LSW1 0x114ee8 */
extern s32 GAMEL1S_special_mesh(u32 *h);                   /* 0x16204  = LSW1 0x1150e8 */
extern s32 GAMEL1S_plat_index(s32 mesh);                   /* 0x65c74  = LSW1 0x19e130 */
extern float GAMEL1S_anim_len(void *animset);              /* 0x24888  anim length (PSP 0x113c7c) */
extern void GAMEL1S_sfx(const char *name, float *pos);     /* 0x9c9fc  = LSW1 0x1db8f8 */
extern s32 GAMEL1S_sfx_id(const char *name);               /* 0x9bf08  = LSW1 0x1d8e90 */
extern void GAMEL1S_sfx_id_play(s32 id, float *pos);       /* 0x9c96c  = LSW1 0x1dba80 */
extern void GAMEL1S_kill(u8 *chr, s32 mode);               /* 0x1341b4 = LSW1 0x25abb8 */
extern void GAMEL1S_restart_set(s32 door);                 /* 0x1109dc = LSW1 0x2402c0 */
extern volatile s32 GAMEL1S_entry_door;                    /* 0x25dee4 = LSW1 0x547f48 */
extern volatile s32 GAMEL1S_reset_req;                     /* 0x25c2f4 = LSW1 0x345d90 */
extern volatile s32 GAMEL1S_change_req;                    /* 0x25cfac = LSW1 0x3606a8 */
extern volatile u32 GAMEL1S_reset_bits;                    /* 0x25c2f8 = LSW1 0x3606ac */
extern void GAMEL1S_save_pickups(u8 *area);                /* 0x1d169c = LSW1 0x2d0000 */
extern u8 GAMEL1S_area_blocks[];                           /* 0x3890c0 = LSW1 0x54a988 (12 x 0x3e0) */
extern char GAMEL1S_char_find_fn[];                        /* 0x1351f8 (5 args) */
extern u8 *GAMEL1S_ai_char_find(u8 *list, const char *n);  /* 0x1adc98 = LSW1 0x2bdfe8 */
extern char GAMEL1S_shake_fn[];                            /* 0x1068e8 = LSW1 0x235920 (f12) */
extern u8 GAMEL1S_camera[];                                /* 0x36ed00 = LSW1 0x5475b0 */
extern char GAMEL1S_rumble_fn[];                           /* 0xfb8cc  ~ LSW1 0x231620 (f12,f13) */
extern s32 GAMEL1S_rand(u32 *seed);                        /* 0xfe20   = LSW1 0x10ee90 */
extern u32 GAMEL1S_rand16(void);                           /* 0x10fdd8 = LSW1 0x240448 */
extern float GAMEL1S_sin(u32 angle16);                     /* 0xe250 */
extern u8 *GAMEL1S_blowup_link(u8 *area, u8 *blowup, s32 *idx, s32 *bit); /* 0x1a2ba4 = LSW1 0x2b7c40 */
extern char GAMEL1S_stud_spawn_fn[];                       /* 0x1d2b10 = LSW1 0x2cea50 (12 args) */
extern u32 GAMEL1S_pickup_type(void);                      /* 0x1d28f8 = LSW1 0x2d10d0 */
extern char GAMEL1S_cyl_add_fn[];                          /* 0xd571c  = LSW1 0x212c30 (f12 radius, a0 pos) */
extern u8 *volatile GAMEL1S_chars;                         /* 0x25c558 char array (stride 0xf68) */
extern volatile s32 GAMEL1S_nchars;                        /* 0x25de9c */
extern u8 *volatile GAMEL1S_players8[8];                   /* 0x2498dc = LSW1 0x35f4d0[8] */
extern volatile u8 GAMEL1S_scene_trig[];                   /* 0x2efe08 = LSW1 0x4aa4b0 scene-anim trigger bytes */
extern volatile s8 GAMEL1S_cam_index;                      /* 0x36ed01 = LSW1 0x547631 (cam+0x81) level camera idx */
extern volatile s32 GAMEL1S_cam_blend;                     /* 0x25de98 = LSW1 0x547848 camera blend state */
extern void GAMEL1S_cut_snap(u8 *inst);                    /* 0x46224  = LSW1 0x173450 cut instance -> end */
extern float GAMEL1S_vdist(const float *a, const float *b, float *o); /* 0xb274 distance (proximity doors) */
void l1s_rain(void);
static void l1s_246_area_start(void);
void l1s_199_cut_start(u8 *area); void l1s_199_cut_frame(u8 *area);

/* ---------------------------------------------------------------- helpers */
/* A handle is {scene, instance, object}. In every LSW1 area (PSP-format scene) the lookup 0x15730 fills the object and leaves
 * the instance 0, so LSW1's "handle + 4 != 0" tests must accept either. */
#define L1S_VALID(h) ((h)[1] != 0 || (h)[2] != 0)                                  /* LSW1 0x114db0 */
#define L1S_ANIM_T(a)  (*(volatile float *)((u8 *)(a) + 0x4c))
#define L1S_ANIM_FL(a) (*(volatile u32 *)((u8 *)(a) + 0x50))
#define L1S_ANIM_SPD(a) (*(volatile float *)((u8 *)(a) + 0x40))
#define L1S_PLAYING(a) ((L1S_ANIM_FL(a) & 1) != 0)
#define L1S_GZ_OPEN(g) (*(volatile s32 *)((u8 *)(g) + 0x24) == 2)                 /* LSW1 gizmo +0x18 & 0x1000 */
#define L1S_C(c, o, t) (*(volatile t *)((u8 *)(c) + (o)))

/* find a scene special (LSW1 0x114bd8 on area+0x1c0 = PSP 0x15808 on area+0x144) */
static void l1s_find(u8 *area, u32 *h, const char *name)
{
    h[0] = h[1] = h[2] = 0;
    if (area) GAMEL1_special_obj(*(u8 *volatile *)(area + 0x144), h, name, 1);
}
static u8 *l1s_anim(u32 *h) { return L1S_VALID(h) ? GAMEL1_special_anim(h) : 0; }
/* LSW1 reads the instance base matrix *(inst+0x40)+0x30 for most sound positions; the object path uses 0x15c50 */
static float *l1s_ipos(u32 *h)
{
    if (h[1]) return (float *)(*(u8 *volatile *)((u8 *)h[1] + 0x40) + 0x30);
    return h[2] ? GAMEL1S_special_pos(h) : 0;
}
/* LSW1 0x114e00: visible (inst +0x40 -> +0x44 & 1, obj +0xb8 & 2) */
static int l1s_visible(u32 *h)
{
    if (!h[0]) return 0;
    if (h[1]) return (*(volatile u32 *)(*(u8 *volatile *)((u8 *)h[1] + 0x40) + 0x44) & 1) != 0;
    if (h[2]) return (*(volatile u32 *)((u8 *)h[2] + 0xb8) & 2) != 0;
    return 0;
}
/* anim length: LSW1 **(scene+0x50)[anim+0x5c] -> PSP 0x24888(*(scene+0x54)[u16 anim+0x5c]) (0x113c7c) */
static float l1s_anim_end(u32 *h, u8 *an)
{
    u8 *tab = *(u8 *volatile *)((u8 *)h[0] + 0x54);
    return GAMEL1S_anim_len(*(void *volatile *)(tab + 4 * *(volatile u16 *)(an + 0x5c)));
}
static void l1s_show(u32 *h, int on) { if (h[0] && L1S_VALID(h)) GAMEL1S_special_show(h, on ? 1 : 0); }
/* PSP blowup record: special handle at +0xc (0x1a3538: 0x15f78(blowup+0xc, 0)); LSW1 +4 */
#define L1S_BLOWUP_H(b) ((u32 *)((u8 *)(b) + 0xc))
static u8 *l1s_char_find(s32 id, u32 team, u32 alive, u32 active)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)id; a.i[1] = team; a.i[2] = alive; a.i[3] = active; a.i[4] = 0;
    bh_call((void *)GAMEL1S_char_find_fn, &a, &r);
    return (u8 *)r.v0;
}
static void l1s_shake(float amount)                       /* LSW1 0x235920(amount, 0x5475b0, 0, 0) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = amount; a.i[0] = (u32)GAMEL1S_camera; a.i[1] = 0; a.i[2] = 0;
    bh_call((void *)GAMEL1S_shake_fn, &a, &r);
}
static void l1s_rumble(float amount, float t)             /* LSW1 0x231620(amount, t) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = amount; a.f[1] = t; a.i[0] = 0;
    bh_call((void *)GAMEL1S_rumble_fn, &a, &r);
}
static u32 l1s_flt(float f) { union { float f; u32 u; } x; x.f = f; return x.u; }

/* ---------------------------------------------------------------- level session (LSW1 0x2504d8 level start) */
/* in-area cuts started/played this level: LSW1 0x54a4a0[cut id] (cleared at level start, ++ when a cut runs) */
#define L1S_CUT_CRUISER_INTRO 1u        /* LSW1 cut 0x45 ep3_cruiser_intro */
#define L1S_CUT_GRIEVOUS_I1   2u        /* LSW1 cut 0x4b ep3_generalgrievous_intro1 */
#define L1S_CUT_GRIEVOUS_I2   4u        /* LSW1 cut 0x4c ep3_generalgrievous_intro2 */
static u32 l1s_cuts_played;
static u32 l1s_entry_done;              /* #153 area-entry cuts run this level, below */
static void l1s_entry_reset(void);
static float ka_last;                   /* Kamino_A brush: LSW1 0x550964 (zeroed in 0x2504d8) */
void l1s_level_reset_post(u32 *regs)    /* wrap 0x12686c (jal 0x1265c0, per-area blocks cleared) */
{
    (void)regs;
    l1s_cuts_played = 0;
    l1s_entry_done = 0;                 /* #153 */
    l1s_entry_reset();                  /* the first area may load where the last one was */
    l1p_level_reset();                  /* LSW1 0x54a6e4 = 0 (factory conveyor, lsw1_puzzles.c) */
    ka_last = 0.0f;
}
static void l1s_note_cut(u8 *area, const char *name, u32 bit)
{
    u8 *rec = GAMEL1_cut_find(area, name);
    if (L1_CUT_FINISHED(rec)) l1s_cuts_played |= bit;
}

/* ---------------------------------------------------------------- area-entry cuts (#153) */
/* LSW1's area record names a cut to play when the area is entered (record +0x38 low byte, 0xff = none). LSW1 0x2acf84
 * (area change, 0x3606a8 set): the cut is in the area, no demo (0x345cf0 / 0x345cf4) and not run this level
 * (0x54a4a0[cut]) -> 0x2adf00. The PSP lists these cuts in the area but nothing started them, so Chancellor in Peril
 * began in Cruiser_A with no opening cut. Story only: in free play LSW1's cut loader 0x2ab950 skips cuts whose record
 * +0x3c has bit 0 (all of these) in areas without flag 0x4000, so area+0x58c[cut] stays -1 and nothing plays (Cruiser_A
 * shows its starfighters directly, 0x255680). Played on the area's second frame,
 * as the podrace's entry cuts. The table is LSW1's for every ported play area (tools/audit_entry_cuts.py); Temple_A
 * names ep3_ruinofthejedi_intro2, which is not in its cut list, so LSW1 plays nothing there (Temple_Intro2 plays it). */
extern volatile s32 GAMEL1R_cutscene;                      /* 0x25dec8 ~ LSW1 0x573e00 */
static const struct { s16 area; const char *cut; } l1s_entry_cuts[] = {
    { 199, "ep1_failedneg_intro3" },                       /* Negotiations_A (LSW1 cut 0x05) */
    { 247, "ep2_kamino_jangomines" },                      /* Kamino_F (0x2c) */
    { 265, "ep2_gunshipcavalry_intro" },                   /* Gunship_A (0x38) */
    { 266, "ep2_gunshipcavalry_minideathstar" },           /* Gunship_B (0x39) */
    { 268, "ep3_battleovercoruscant_intro" },              /* Dogfight_A (0x42) */
    { 270, "ep3_cruiser_intro" },                          /* Cruiser_A (0x45) */
    { 272, "ep3_cruiser_enterdooku" },                     /* Cruiser_C (0x46) */
    { 275, "ep3_cruiser_meetgrievous" },                   /* Cruiser_F (0x48) */
    { 280, "ep3_generalgrievous_intro1" },                 /* Grievous_A (0x4b) */
    { 282, "ep3_kashyyyk_intro1" },                        /* Kashyyyk_A (0x4e) */
    { 317, "ep3_darthvader_fight1" },                      /* Vader_B (0x57) */
};
#define L1S_NENTRY ((int)(sizeof l1s_entry_cuts / sizeof l1s_entry_cuts[0]))
static u8 *l1s_entry_area; static s32 l1s_entry_id = -1, l1s_entry_frames;
static void l1s_entry_reset(void) { l1s_entry_area = 0; l1s_entry_id = -1; l1s_entry_frames = 0; }
void lsw1_entry_cut_frame(void)         /* every frame in LSW1's levels (lsw1_flow.c) */
{
    u8 *area = GAME_cur_area, *rec, *inst; s32 id; int i;
    if (!area) { l1s_entry_area = 0; l1s_entry_id = -1; return; }
    id = *(volatile s32 *)(area + 0x11c);       /* areas may load at the same address: the id tells them apart */
    if (area != l1s_entry_area || id != l1s_entry_id) { l1s_entry_area = area; l1s_entry_id = id; l1s_entry_frames = 0; }
    if (l1s_entry_frames < 3) l1s_entry_frames++;
    if (l1s_entry_frames != 2 || GAME_freeplay || GAME_next_level != -1 || GAMEL1R_cutscene) return;
    for (i = 0; i < L1S_NENTRY; i++) {
        if (l1s_entry_cuts[i].area != id || (l1s_entry_done & (1u << i))) continue;
        rec = GAMEL1_cut_find(area, l1s_entry_cuts[i].cut);
        inst = rec ? *(u8 *volatile *)(rec + 4) : 0;
        if (!inst || (*(volatile u32 *)(inst + 0x88) & 0x1002)) return;     /* missing, playing or already played */
        l1s_entry_done |= 1u << i;
        GAMEL1_play_cut(0, area, l1s_entry_cuts[i].cut);
        return;
    }
}

/* ================================================================ Cruiser_D (273; LSW1 91): the huge wall / lift
 * LSW1 +0x10 0x24b188, +0x14 0x24b290, +0x18 0x24b3c8. Special "lift" (anim speed 0.1, time saved across area loads in
 * 0x360e1c, direction 0x360e20), gizmo "r2_lift", var LiftChase. While the wall moves forward LiftChase = 1 and any
 * player death restarts the area (0x25abb8 tail, flag 0x360e18); players standing on the lift's platform or past its
 * z are crushed (0x25abb8(p, 2)); "Cru_HugeWallMoveLp" plays at the lift while it moves; R2's panel (r2_lift fully
 * open, LSW1 +0x18 & 0x1000) reverses it (speed -0.1). Area entered again after Cruiser_E was visited this level:
 * reversed wall keeps going back from the saved time, otherwise it waits at its end. */
#define L1S_CRUISER_E 274
static u32 cd_lift[3]; static u8 *cd_anim, *cd_r2, *cd_var; static s32 cd_plat = -1;
static float cd_time = 1.0f; static s32 cd_dir = 1;            /* LSW1 .data 0x360e1c = 1.0, 0x360e20 = 1 */
static s8 cd_chase, cd_dead[8], cd_restarting;
static int cd_visited(u8 *area, s32 id)                       /* LSW1 0x54ab58 + idx*0x1d8 & 1 -> PSP block +0 & 1 */
{
    u8 *lvl = *(u8 *volatile *)(area + 0x130);
    s16 *list; int i, n;
    if (!lvl) return 0;
    list = *(s16 *volatile *)lvl; n = *(volatile u8 *)(lvl + 0x3b);
    for (i = 0; list && i < n && i < 12; i++)
        if (list[i] == id) return (*(volatile u32 *)(GAMEL1S_area_blocks + i * 0x3e0) & 1) != 0;
    return 0;
}
void lsw1_a273_start(u8 *area)
{
    cd_anim = 0; cd_plat = -1;
    l1s_find(area, cd_lift, "lift");
    if (L1S_VALID(cd_lift)) { cd_anim = GAMEL1_special_anim(cd_lift); cd_plat = GAMEL1S_plat_index(GAMEL1S_special_mesh(cd_lift)); }
    cd_r2 = GAMEL1_gizmo_find(area, "r2_lift");
}
void lsw1_a273_init(u8 *area)
{
    u8 *a = cd_anim; int k;
    cd_restarting = 0; for (k = 0; k < 8; k++) cd_dead[k] = 0;   /* a restart runs _init only */
    cd_var = GAMEL1_var_get(GAMEL1_var_ctx, "LiftChase", 0);
    if (L1S_VALID(cd_lift) && a) {
        if (!cd_visited(area, L1S_CRUISER_E)) {
            L1S_ANIM_T(a) = 1.0f; cd_time = 1.0f; cd_dir = 1;
            L1S_ANIM_FL(a) |= 1; L1S_ANIM_SPD(a) = 0.1f;
        } else if (cd_dir < 0) {
            L1S_ANIM_FL(a) |= 1; L1S_ANIM_T(a) = cd_time; L1S_ANIM_SPD(a) = -0.1f;
        } else {
            L1S_ANIM_FL(a) &= ~1u; L1S_ANIM_T(a) = l1s_anim_end(cd_lift, a); L1S_ANIM_SPD(a) = 0.1f;
        }
    }
    cd_chase = 0;
}
static void cd_restart(u8 *area)                       /* LSW1 0x25abb8 tail = PSP 0x1341b4 level-0x1f restart */
{
    cd_restarting = 1;
    GAMEL1S_restart_set(GAMEL1S_entry_door);
    GAMEL1S_reset_req = 1;
    GAMEL1S_change_req = 1;
    GAMEL1S_reset_bits |= 0xf7;
    GAMEL1S_save_pickups(area);
}
static void cd_deaths(u8 *area)
{
    int k;
    for (k = 0; k < 8; k++) {
        u8 *c = GAMEL1S_players8[k];
        s8 d = (c && L1S_C(c, 0x29b, s8) != 0) ? 1 : 0;
        if (d && !cd_dead[k] && cd_chase && !cd_restarting && L1S_C(c, 0x290, s8) != -1) cd_restart(area);
        cd_dead[k] = d;
    }
}
void lsw1_a273_frame(u8 *area)
{
    u8 *a = cd_anim; int k;
    cd_deaths(area);                       /* deaths from other causes during the last frame (flag as it was then) */
    cd_chase = 0;
    if (!L1S_VALID(cd_lift) || !a || !cd_var) return;
    L1_VAR_SET(cd_var, 0.0f);
    if (cd_dir >= 0 && cd_r2 && L1S_GZ_OPEN(cd_r2)) { cd_dir = -1; L1S_ANIM_FL(a) |= 1; L1S_ANIM_SPD(a) = -0.1f; }
    if (L1S_PLAYING(a)) {
        float *lp = GAMEL1S_special_pos(cd_lift);
        if (cd_plat != -1) {
            if (cd_dir >= 0) { cd_chase = 1; L1_VAR_SET(cd_var, 1.0f); }
            for (k = 0; k < 8; k++) {
                u8 *c = GAMEL1S_players8[k];
                if (c && L1S_C(c, 0x29b, s8) == 0 &&
                    (L1S_C(c, 0x28e, s16) == cd_plat || (lp && lp[2] < L1S_C(c, 0x98, float))))
                    GAMEL1S_kill(c, 2);
            }
        }
        if (L1S_PLAYING(a)) GAMEL1S_sfx("Cru_HugeWallMoveLp", lp);
    }
    cd_time = L1S_ANIM_T(a);
    cd_deaths(area);                       /* crushes of this frame (flag already set, as in LSW1) */
}

/* ================================================================ Cruiser_C (272; LSW1 90) frame 0x24b028
 * Story: while var FreePalpatine < 2, Palpatine (LSW1 char 100, any team, dead or alive) sits on locator
 * "Palpatine": position and yaw copied every frame. Handles re-looked-up until found (init 0x255728 zeroes them). */
/* PSP id: the converted chapter_02.txt lists character="Palpatine" (party member); the engine resolves a name to the
 * first table entry with that name (0x192068, table +0xc). The same lookup over the generated table (lsw1_char_id,
 * chars_lsw1.c / gen chars_lsw1_table.c) gives the id: 68 (LSW2's own entry; the LSW1 copy 323 is "L1Palpatine" and
 * is never spawned by a level file). 0x1351f8 compares it with char +0xf22. */
static s32 cc_palp_id = -1;
static u8 *cc_free, *cc_palp, *cc_loc;
void l1s_272_init(u8 *area) { (void)area; cc_free = cc_palp = cc_loc = 0; }
void lsw1_a272_frame(u8 *area)
{
    if (!cc_free) cc_free = GAMEL1_var_get(GAMEL1_var_ctx, "FreePalpatine", 0);
    if (cc_palp_id < 0) cc_palp_id = lsw1_char_id("Palpatine");
    if (!cc_palp && cc_palp_id >= 0) cc_palp = l1s_char_find(cc_palp_id, 0, 0, 1);   /* -1 would match any char */
    if (!cc_loc) cc_loc = GAMEL1_locator_find(*(u8 *volatile *)(area + 0x26c), "Palpatine");
    if (!GAME_freeplay && cc_palp && cc_loc && cc_free && L1_VAR(cc_free) < 2.0f) {
        float *p = L1_LOC_POS(cc_loc);
        L1S_C(cc_palp, 0x6c, float) = p[0]; L1S_C(cc_palp, 0x70, float) = p[1]; L1S_C(cc_palp, 0x74, float) = p[2];
        L1S_C(cc_palp, 0x28a, s16) = *(volatile s16 *)((u8 *)cc_loc + 0x1c);
    }
}

/* ================================================================ Factory_G (259; LSW1 70) frame 0x247458 tail
 * AI_ObiWan (char found by AI name, 0x2bdfe8) pinned at (112.76, 0.75, -10.5) every frame, yaw = -0x4000 +
 * (s16)(sin(2*pi*fmod(clock, 2)/2) * 30 deg) (one sway every 2 s). "Fac_ObiRestraintLoop" plays at
 * (112.77, 0.99, -10.52) every frame until all four prison1..4 blowups have bit 0 of +0x20 set. */
static u8 *fg_obi, *fg_pr[4]; static s32 fg_cnt; static float fg_clock;
void l1s_259_start(u8 *area)
{
    static const char *const n[4] = { "prison1", "prison2", "prison3", "prison4" };
    int i;
    for (i = 0; i < 4; i++) fg_pr[i] = GAMEL1_special_find(area, n[i], 0);
    fg_obi = 0; fg_cnt = 0; fg_clock = 0.0f;
}
void l1s_259_init(void) { fg_obi = 0; }                 /* LSW1 init 0x2551d8: the char is looked up again after a restart */
void l1s_259_frame(u8 *area)
{
    static float pos[3] = { 112.77f, 0.99f, -10.52f };   /* LSW1 0x3c5770 */
    int i;
    fg_clock += GAME_dt;                                /* LSW1 area clock 0x5478a0 (zeroed at area start) */
    if (!fg_obi) fg_obi = GAMEL1S_ai_char_find(*(u8 *volatile *)(area + 0x26c), "AI_ObiWan");
    if (fg_obi) {
        float f = fg_clock - 2.0f * (float)(s32)(fg_clock * 0.5f);       /* fmod(clock, 2.0) (0x10dd70) */
        s32 ang = (s32)(f * 32768.0f);                                    /* LSW1 table index (ang >> 1) & 0x7fff */
        float s = GAMEL1S_sin((u32)(ang & 0xfffe));
        L1S_C(fg_obi, 0x6c, u32) = 0x42e1851fu;          /* 112.76 */
        L1S_C(fg_obi, 0x70, u32) = 0x3f400000u;          /* 0.75 */
        L1S_C(fg_obi, 0x74, u32) = 0xc1280000u;          /* -10.5 */
        L1S_C(fg_obi, 0x28a, s16) = (s16)((s16)(s32)(s * 30.0f * 182.04445f) - 0x4000);
    }
    if (fg_cnt != -1) {
        GAMEL1S_sfx("Fac_ObiRestraintLoop", pos);
        fg_cnt = 0;
        for (i = 0; i < 4; i++) if (fg_pr[i] && (*(volatile u16 *)(fg_pr[i] + 0x20) & 1)) fg_cnt++;
        if (fg_cnt == 4) fg_cnt = -1;
    }
}

/* ================================================================ Grievous_A (280; LSW1 98) start 0x255b38
 * rocks_02 hidden at area start in free play, or once both intro cuts (0x4b, 0x4c) have run this level. */
void lsw1_a280_start(u8 *area)
{
    u32 h[3];
    l1s_find(area, h, "rocks_02");
    if (L1S_VALID(h) && (GAME_freeplay || ((l1s_cuts_played & L1S_CUT_GRIEVOUS_I1) && (l1s_cuts_played & L1S_CUT_GRIEVOUS_I2))))
        GAMEL1S_special_show(h, 0);
}
void l1s_280_frame(u8 *area)
{
    l1s_note_cut(area, "ep3_generalgrievous_intro1", L1S_CUT_GRIEVOUS_I1);
    l1s_note_cut(area, "ep3_generalgrievous_intro2", L1S_CUT_GRIEVOUS_I2);
}

/* ================================================================ Cruiser_A (270; LSW1 88) 0x255620 / 0x2556c0
 * State: free play or intro cut already run this level -> 2 (starfighters shown), else 0 (hidden: area reset 0x23ac70
 * case 0x58 shows them only in state 2). The cut 0x45 end handler (0x2ad198 table 0x3cf830) sets state 1; the frame
 * then sets 2 and shows starfighter1/2. */
static u32 ca_sf[2][3]; static s8 ca_st;
void lsw1_a270_start(u8 *area)
{
    l1s_find(area, ca_sf[0], "starfighter1");
    l1s_find(area, ca_sf[1], "starfighter2");
    ca_st = (GAME_freeplay || (l1s_cuts_played & L1S_CUT_CRUISER_INTRO)) ? 2 : 0;
    if (L1S_VALID(ca_sf[0])) GAMEL1S_special_show(ca_sf[0], ca_st == 2);          /* 0x23ac70 case 0x58 */
    if (L1S_VALID(ca_sf[1])) GAMEL1S_special_show(ca_sf[1], ca_st == 2);
}
void lsw1_a270_frame(u8 *area)
{
    if (ca_st == 0) {
        u8 *rec = GAMEL1_cut_find(area, "ep3_cruiser_intro");
        if (L1_CUT_FINISHED(rec)) { l1s_cuts_played |= L1S_CUT_CRUISER_INTRO; ca_st = 1; }
    }
    if (ca_st == 1) {
        ca_st = 2;
        if (L1S_VALID(ca_sf[0])) GAMEL1S_special_show(ca_sf[0], 1);
        if (L1S_VALID(ca_sf[1])) GAMEL1S_special_show(ca_sf[1], 1);
    }
}

/* ================================================================ Kashyyyk_A (282; LSW1 100) init 0x255c90 / frame
 * Once the in-area cut ep3_kashyyyk_order66 (0x50) has played to its end, every player-slot Yoda gets sub-state byte
 * LSW1 *(c+0xec8)+0x7c7 = PSP c+0xd69 cleared (once per area init). */
static u8 *ka66; static s8 ka66_done;
void l1s_282_start(u8 *area) { ka66 = GAMEL1_cut_find(area, "ep3_kashyyyk_order66"); ka66_done = 0; }
void l1s_282_frame(u8 *area)
{
    int k;
    if (ka66_done) return;
    if (!ka66) ka66 = GAMEL1_cut_find(area, "ep3_kashyyyk_order66");
    if (!L1_CUT_FINISHED(ka66)) return;
    for (k = 0; k < 8; k++) {
        u8 *c = GAMEL1S_players8[k];
        if (c && (L1S_C(c, 0xf22, s16) == 5 || L1S_C(c, 0xf22, s16) == 320)) L1S_C(c, 0xd69, u8) = 0;  /* LSW1 char 15 */
    }
    ka66_done = 1;
}

/* ================================================================ Kashyyyk_B (283; LSW1 101) 0x24bbb0 / 0x24bcd0
 * mine_01..06: a dynamic collision cylinder (radius 0.75, LSW1 0x212c30 = PSP 0xd571c) at each mine while the mine is
 * visible; removed (entry cleared) once the mine is hidden, re-added if it shows again. */
static u32 kb_mine[6][3]; static u8 *kb_cyl[6];
static u8 *kb_add(u32 *h)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 0.75f; a.i[0] = (u32)GAMEL1S_special_pos(h);
    if (!a.i[0]) return 0;
    bh_call((void *)GAMEL1S_cyl_add_fn, &a, &r);
    return (u8 *)r.v0;
}
static void kb_del(u8 *e)               /* LSW1 0x212d00: clear the 0x3c entry if active; PSP entry 0x58, active +0x48 */
{
    int i;
    if (e[0x48]) for (i = 0; i < 0x58; i++) e[i] = 0;
}
void l1s_283_start(u8 *area)
{
    char nm[8] = { 'm', 'i', 'n', 'e', '_', '0', '0', 0 };
    int i;
    for (i = 0; i < 6; i++) {
        nm[6] = (char)('1' + i);
        l1s_find(area, kb_mine[i], nm);
        kb_cyl[i] = kb_mine[i][0] && L1S_VALID(kb_mine[i]) ? kb_add(kb_mine[i]) : 0;
    }
}
void l1s_283_frame(u8 *area)
{
    int i;
    (void)area;
    for (i = 0; i < 6; i++) {
        if (!l1s_visible(kb_mine[i])) { if (kb_cyl[i]) { kb_del(kb_cyl[i]); kb_cyl[i] = 0; } }
        else if (!kb_cyl[i]) kb_cyl[i] = kb_add(kb_mine[i]);
    }
}

/* ================================================================ Gungan_A (205; LSW1 8) 0x241f40 / 0x2420c8
 * Spawner: locators origin_N / target_N (N from 0, up to 32, stops at the first missing pair). Every frame the timer
 * adds dt; when it exceeds 0.5 s (and there is a pair) a random origin r is picked (0x10ee90 % pairs): with fewer than
 * 4 live neutral AI characters (team bit 4, LSW1 0x36b944) the next wildlife type of the list Kaadu, gungan,
 * Falumpaset, gungan (0x3607d0, cycles) with script "Wildlife", else battledroid ("Battledroid") or STAP ("STAP") at
 * random; spawned at the origin (pos, yaw, info), its goal locator (+0x3e4) = target_r; timer = 0.
 * Trees: branch1 anim >= 241 -> "GunA_TreeFall" once; treebit_1a playing -> "GunA_TreeLift" every frame; branch1 >=
 * 322 -> camera shake 0.3 + rumble 0.8 once. */
static u8 *ga_org[32], *ga_tgt[32]; static s32 ga_n, ga_wl; static float ga_t;
static u32 ga_branch[3], ga_tree[3]; static s8 ga_fall, ga_shook;
void l1s_205_start(u8 *area)
{
    char o[10] = { 'o', 'r', 'i', 'g', 'i', 'n', '_', 0, 0, 0 }, t[10] = { 't', 'a', 'r', 'g', 'e', 't', '_', 0, 0, 0 };
    int i;
    ga_n = 0; ga_wl = 0; ga_t = 0.0f; ga_fall = 0; ga_shook = 0;
    for (i = 0; i < 32; i++) {
        if (i < 10) { o[7] = t[7] = (char)('0' + i); o[8] = t[8] = 0; }
        else { o[7] = t[7] = (char)('0' + i / 10); o[8] = t[8] = (char)('0' + i % 10); }
        ga_org[i] = l1_locator(o); ga_tgt[i] = l1_locator(t);
        if (!ga_org[i] || !ga_tgt[i]) break;
        ga_n++;
    }
    l1s_find(area, ga_branch, "branch1");
    l1s_find(area, ga_tree, "treebit_1a");
}
static int ga_neutrals(void)            /* LSW1 0x2b93f0 count 0x36b944: live AI characters with team 4, not team 1 */
{
    int i, n = 0;
    u8 *c = GAMEL1S_chars;
    for (i = 0; c && i < GAMEL1S_nchars; i++, c += 0xf68) {
        u32 f = L1S_C(c, 0x20c, u32), t = L1S_C(c, 0x208, u32);
        if ((f & 1) && (f & 0x1000) && L1S_C(c, 0x29b, s8) == 0 && (t & 0x400) && !(t & 1) && (t & 4)) n++;
    }
    return n;
}
void l1s_205_frame(u8 *area)
{
    static const char *const wl[4] = { "Kaadu", "gungan", "Falumpaset", "gungan" };   /* 0x2e, 0x0b, 0x34, 0x0b */
    u8 *an;
    (void)area;
    ga_t += GAME_dt;
    if (ga_n && ga_t > 0.5f) {
        s32 r = GAMEL1S_rand(0) % ga_n;
        const char *type, *scr;
        u8 *loc, *c;
        if (r < 0) r = -r;
        if (ga_neutrals() < 4) { type = wl[ga_wl]; ga_wl = (ga_wl + 1) & 3; scr = "Wildlife"; }
        else if (GAMEL1S_rand(0) & 1) { type = "STAP"; scr = "STAP"; }
        else { type = "battledroid"; scr = "Battledroid"; }
        loc = ga_org[r];
        c = l1_spawn_ai(l1_type_id(type), L1_LOC_POS(loc), L1_LOC_YAW(loc), scr, L1_LOC_INFO(loc), 1);   /* 0x2422a0: t2 0 = onto the ground */
        if (c) L1_CHAR_LOCATOR(c) = ga_tgt[r];
        ga_t = 0.0f;
    }
    an = ga_branch[1] ? l1s_anim(ga_branch) : 0;
    if (!ga_fall && an && L1S_ANIM_T(an) >= 241.0f) { ga_fall = 1; GAMEL1S_sfx("GunA_TreeFall", l1s_ipos(ga_branch)); }
    if (ga_tree[1]) {
        u8 *tb = l1s_anim(ga_tree);
        if (tb && L1S_PLAYING(tb)) GAMEL1S_sfx("GunA_TreeLift", l1s_ipos(ga_tree));
    }
    if (!ga_shook && an && L1S_ANIM_T(an) >= 322.0f) { l1s_shake(0.3f); l1s_rumble(0.8f, 0.0f); ga_shook = 1; }
}

/* ================================================================ blowup <-> special links (LSW1 0x2b7c40 / 0x2b7a40)
 * PSP 0x1a2ba4(area, blowup, 0, &bit) returns the link record: +0 blowup, +0x56 u8 entry count, entries from +0x5c
 * stride 0x10 = special handle (12 bytes) + flags byte +0xc. At area init LSW1 shows each linked special whose flags
 * have (f & 0xc) == 0 and (f & 3) != 0 when the blowup is removed (+0x20 bit 8), inverted when f & 1. */
static u8 *l1s_link(u8 *area, const char *name)
{
    s32 bit; u8 *b = GAMEL1_special_find(area, name, 0);
    return b ? GAMEL1S_blowup_link(area, b, 0, &bit) : 0;
}
static void l1s_link_apply(u8 *lk)
{
    int i, n;
    if (!lk) return;
    n = *(volatile u8 *)(lk + 0x56);
    for (i = 0; i < n; i++) {
        u32 *h = (u32 *)(lk + 0x5c + i * 0x10);
        u8 f = *(volatile u8 *)(lk + 0x68 + i * 0x10);
        if ((f & 0xc) == 0 && (f & 3) != 0 && L1S_VALID(h)) {
            u32 on = (*(volatile u16 *)(*(u8 *volatile *)lk + 0x20) >> 8) & 1;
            if (f & 1) on ^= 1;
            GAMEL1S_special_show(h, on);
        }
    }
}
/* Retake_F (237; LSW1 40) start 0x243670 / init 0x2548f8: platform1..3 (ray2a / ray3a: lsw1_look.c) */
static u8 *rf_lk[3];
void lsw1_a237_start(u8 *area)
{
    rf_lk[0] = l1s_link(area, "platform1"); rf_lk[1] = l1s_link(area, "platform2"); rf_lk[2] = l1s_link(area, "platform3");
}
int l1s_237_open(int i) { return !rf_lk[i] || (*(volatile u16 *)(*(u8 *volatile *)rf_lk[i] + 0x20) & 0x101) != 0; }
void lsw1_a237_init(u8 *area) { int i; (void)area; for (i = 0; i < 3; i++) l1s_link_apply(rf_lk[i]); }
/* Retake_B (234; LSW1 37) start 0x242ab8 / init 0x254540 / +0x1c 0x242f28: 15 window links, shutter2 loop sound */
static u8 *rb_lk[15]; static u32 rb_shutter[3];
void l1s_234_start(u8 *area)
{
    static const char *const n[15] = { "window_a14", "window_a15", "window_a17", "window_b14", "window_b15", "window_b17",
        "window_e14", "window_e15", "window_e17", "window_f14", "window_f15", "window_f17", "window_g14", "window_g15",
        "window_g17" };
    int i;
    l1s_find(area, rb_shutter, "shutter2");
    for (i = 0; i < 15; i++) rb_lk[i] = l1s_link(area, n[i]);
}
void lsw1_a234_init(u8 *area) { int i; (void)area; for (i = 0; i < 15; i++) l1s_link_apply(rb_lk[i]); }
void l1s_234_frame(u8 *area)
{
    u8 *an;
    (void)area;
    if (rb_shutter[1] && (an = l1s_anim(rb_shutter)) != 0 && L1S_PLAYING(an))
        GAMEL1S_sfx("ResX_MarbColLp", l1s_ipos(rb_shutter));
}

/* ================================================================ coin door sound (NegA 199 0x2419a8, Cruiser_G 276
 * 0x24b6f0): blowup coin_door; while its anim plays, "NegA_CoinMDoorUp" once each time the time enters [35, 36). */
typedef struct { u8 *door; u32 flag; s8 in, trig; } l1s_coin;
static void coin_start(l1s_coin *c, u8 *area) { c->door = GAMEL1_special_find(area, "coin_door", 0); c->flag = 1; c->in = c->trig = 0; }
static void coin_frame(l1s_coin *c)
{
    u8 *an; float t;
    if (!c->door || !(an = l1s_anim(L1S_BLOWUP_H(c->door))) || !L1S_PLAYING(an)) return;
    t = L1S_ANIM_T(an);
    if (t < 35.0f || 36.0f <= t) { if (t < 35.0f) c->in = 0; c->trig = 0; }
    else if (!c->in) { c->in = 1; c->trig = 1; }
    else c->trig = 0;
    if (c->trig) c->flag &= ~1u;
    if (!(c->flag & 1)) { c->flag |= 1; GAMEL1S_sfx("NegA_CoinMDoorUp", (float *)(an + 0x30)); }
}
static l1s_coin na_coin, cg_coin;
void l1s_199_start(u8 *area) { coin_start(&na_coin, area); l1s_199_cut_start(area); }
void l1s_199_frame(u8 *area) { coin_frame(&na_coin); l1s_199_cut_frame(area); }
void lsw1_a276_start(u8 *area) { coin_start(&cg_coin, area); }
void lsw1_a276_frame(u8 *area) { (void)area; coin_frame(&cg_coin); }

/* ================================================================ force-field loop "FField" (NegB 200 0x253ec0 /
 * 0x253f40: while force_field_move_a is visible; NegC 201 0x253fa0 / 0x241dd8: while pad_gate1c is hidden) */
static u32 nb_h[3], nc_h[3]; static s32 nb_id = -1, nc_id = -1; static float *nb_pos, *nc_pos;
void lsw1_a200_start(u8 *area) { l1s_find(area, nb_h, "force_field_move_a"); nb_id = GAMEL1S_sfx_id("FField"); nb_pos = L1S_VALID(nb_h) ? l1s_ipos(nb_h) : 0; }
void lsw1_a200_frame(u8 *area) { (void)area; if (L1S_VALID(nb_h) && l1s_visible(nb_h) && nb_id != -1 && nb_pos) GAMEL1S_sfx_id_play(nb_id, nb_pos); }
void lsw1_a201_start(u8 *area) { l1s_find(area, nc_h, "pad_gate1c"); nc_id = GAMEL1S_sfx_id("FField"); nc_pos = L1S_VALID(nc_h) ? l1s_ipos(nc_h) : 0; }
void lsw1_a201_frame(u8 *area) { (void)area; if (L1S_VALID(nc_h) && !l1s_visible(nc_h) && nc_id != -1 && nc_pos) GAMEL1S_sfx_id_play(nc_id, nc_pos); }

/* ================================================================ Rescue_C (216; LSW1 19) 0x254390 / 0x242628
 * ring_plat3c: "ResX_MarbColLp" while its time is in [6, 27] or [38, 59]. gate_lift1a / 2a: "ResX_PoleLift_Rise" once
 * when time enters [6, 27] (re-armed in [1, 5] or [60, 64]), "ResX_PoleLift_Lower" once in [38, 59] (re-armed in
 * [28, 37]). */
static u32 rc_ring[3], rc_lift[2][3]; static s8 rc_up[2], rc_dn[2];
void lsw1_a216_start(u8 *area)
{
    l1s_find(area, rc_ring, "ring_plat3c"); l1s_find(area, rc_lift[0], "gate_lift1a"); l1s_find(area, rc_lift[1], "gate_lift2a");
    rc_up[0] = rc_up[1] = rc_dn[0] = rc_dn[1] = 0;
}
void lsw1_a216_frame(u8 *area)
{
    u8 *an; float t; int i;
    (void)area;
    if (L1S_VALID(rc_ring) && (an = l1s_anim(rc_ring)) != 0) {
        t = L1S_ANIM_T(an);
        if ((6.0f <= t && t <= 27.0f) || (38.0f <= t && t <= 59.0f)) GAMEL1S_sfx("ResX_MarbColLp", l1s_ipos(rc_ring));
    }
    for (i = 0; i < 2; i++) {
        if (!L1S_VALID(rc_lift[i]) || !(an = l1s_anim(rc_lift[i]))) continue;
        t = L1S_ANIM_T(an);
        if ((1.0f <= t && t <= 5.0f) || (60.0f <= t && t <= 64.0f)) rc_up[i] = 0;
        if (28.0f <= t && t <= 37.0f) rc_dn[i] = 0;
        if (!rc_up[i] && 6.0f <= t && t <= 27.0f) { GAMEL1S_sfx("ResX_PoleLift_Rise", l1s_ipos(rc_lift[i])); rc_up[i] = 1; }
        if (!rc_dn[i] && 38.0f <= t && t <= 59.0f) { GAMEL1S_sfx("ResX_PoleLift_Lower", l1s_ipos(rc_lift[i])); rc_dn[i] = 1; }
    }
}

/* ================================================================ portcullis / platform sounds (Retake_D 235
 * 0x254720 / 0x2430b8, Retake_E 236 0x2547e0 / 0x243460) */
/* portcullis: playing -> "ResX_PortCulLp" every frame; stopped at/after its end -> "ResX_PortCulEnd" once (re-armed
 * when stopped at time <= 1) */
static void portcul(u32 *h, u32 *flag, u32 bit)
{
    u8 *an; float t;
    if (!L1S_VALID(h) || !(an = l1s_anim(h))) return;
    if (L1S_PLAYING(an)) { GAMEL1S_sfx("ResX_PortCulLp", l1s_ipos(h)); return; }
    t = L1S_ANIM_T(an);
    if (t < l1s_anim_end(h, an) || (*flag & bit)) { if (t <= 1.0f) *flag &= ~bit; }
    else { *flag |= bit; GAMEL1S_sfx("ResX_PortCulEnd", l1s_ipos(h)); }
}
/* platform: "Ep1_5_OutdoorPlatform" once when it starts playing; re-armed when time <= 1 or >= end. Returns 1 when
 * the sound was started this frame (LSW1 then skips the rest of the function / block). */
static int platform_snd(u32 *h, s32 *latch)
{
    u8 *an; float t;
    if (!L1S_VALID(h) || !(an = l1s_anim(h))) return 0;
    if (L1S_PLAYING(an) && *latch == 0) { *latch = 1; GAMEL1S_sfx("Ep1_5_OutdoorPlatform", l1s_ipos(h)); return 1; }
    t = L1S_ANIM_T(an);
    if (t <= 1.0f || l1s_anim_end(h, an) <= t) *latch = 0;
    return 0;
}
static u32 rd_gate[3][3], rd_lift[3], rd_flag; static s32 rd_latch;
void lsw1_a235_start(u8 *area)
{
    l1s_find(area, rd_gate[0], "gate"); l1s_find(area, rd_gate[1], "gate1"); l1s_find(area, rd_gate[2], "gate2");
    l1s_find(area, rd_lift, "r2_lift");
    rd_flag = 0; rd_latch = 0;
}
void lsw1_a235_frame(u8 *area)
{
    (void)area;
    portcul(rd_gate[0], &rd_flag, 1); portcul(rd_gate[1], &rd_flag, 2); portcul(rd_gate[2], &rd_flag, 4);
    platform_snd(rd_lift, &rd_latch);
}
static u32 re_l1[3], re_l2[3], re_sh[3]; static s32 re_a, re_b, re_c;
void lsw1_a236_start(u8 *area)
{
    l1s_find(area, re_l1, "lift_r2_lift1"); l1s_find(area, re_l2, "lift_r2_lift2"); l1s_find(area, re_sh, "shutter");
    re_a = re_b = re_c = 0;
}
void lsw1_a236_frame(u8 *area)
{
    u8 *an;
    (void)area;
    platform_snd(re_l1, &re_a);
    if (L1S_VALID(re_l2) && l1s_visible(re_l2)) platform_snd(re_l2, &re_b);
    if (L1S_VALID(re_sh) && (an = l1s_anim(re_sh)) != 0) {
        if (L1S_PLAYING(an)) GAMEL1S_sfx("ResX_PortCulLp", l1s_ipos(re_sh));
        else if (re_c == 0 && l1s_anim_end(re_sh, an) <= L1S_ANIM_T(an)) { re_c = 1; GAMEL1S_sfx("ResX_PortCulEnd", l1s_ipos(re_sh)); }
    }
}

/* ================================================================ Factory_D (256; LSW1 67) 0x2477f8 / 0x2478d8:
 * bucket sounds (pot_a, pot_b, pot_a1..a4); thresholds 64, 120, 145, 258, 434, 446, 520, 125, 248 (0x360a50..) */
static u32 fd_h[6][3]; static u32 fd_f; static s8 fd_a1, fd_a2, fd_b1, fd_b2;   /* 0x5506b0, 0x360a6c..6f */
void lsw1_a256_start(u8 *area)
{
    static const char *const n[6] = { "pot_a", "pot_b", "pot_a1", "pot_a2", "pot_a3", "pot_a4" };
    int i;
    for (i = 0; i < 6; i++) l1s_find(area, fd_h[i], n[i]);
    fd_f = 0;
}
#define FD_SND(nm, h) GAMEL1S_sfx(nm, l1s_ipos(h))
void lsw1_a256_frame(u8 *area)
{
    u32 *pa = fd_h[0], *pb = fd_h[1], *a1 = fd_h[2], *a2 = fd_h[3], *a3 = fd_h[4], *a4 = fd_h[5];
    u8 *an; float t, e;
    (void)area;
    if (!(fd_f & 1) && L1S_VALID(pa)) {                                   /* pot_a: gear sound once past time 64 */
        int st = 0;
        an = l1s_anim(pa);
        if (an && L1S_PLAYING(an)) st = 64.0f <= L1S_ANIM_T(an) ? 2 : 1;
        if (st == 2) { fd_f |= 1; FD_SND("Fac_BucketGearUD", pa); }
    }
    if ((fd_f & 3) == 1 && L1S_VALID(pa) && (an = l1s_anim(pa)) != 0 && !L1S_PLAYING(an)) { fd_f |= 2; FD_SND("Fac_BucketArriveLock", pa); }
    if (L1S_VALID(pb) && (an = l1s_anim(pb)) != 0 && L1S_PLAYING(an)) {   /* pot_b: the bucket journey */
        if (L1S_ANIM_T(an) < 2.0f) fd_f &= 0xfffffe03u;
        if (64.0f <= L1S_ANIM_T(an) && !(fd_f & 4)) { fd_f |= 4; FD_SND("Fac_BucketGearUD", pb); }
        if (!(fd_f & 8) && 120.0f <= L1S_ANIM_T(an)) { fd_f |= 8; FD_SND("Fac_BucketArriveLock", pb); }
        t = L1S_ANIM_T(an);
        if ((145.0f < t && t <= 258.0f) || (310.0f <= t && t < 434.0f)) GAMEL1S_sfx("Fac_BucketLp", (float *)(an + 0x30));
        if (258.0f <= L1S_ANIM_T(an) && !(fd_f & 0x20)) { fd_f |= 0x20; GAMEL1S_sfx("Fac_BucketOpens", (float *)(an + 0x30)); }
        if (434.0f < L1S_ANIM_T(an) && !(fd_f & 0x40)) { fd_f |= 0x40; FD_SND("Fac_BucketArriveLock", pb); }
        if (446.0f <= L1S_ANIM_T(an) && !(fd_f & 0x80)) { fd_f |= 0x80; FD_SND("Fac_BucketGearUD", pb); }
        if (520.0f < L1S_ANIM_T(an) && !(fd_f & 0x100)) { fd_f |= 0x100; FD_SND("Fac_BucketArriveLock", pb); }
    }
    if (L1S_VALID(a3) && (an = l1s_anim(a3)) != 0 && L1S_PLAYING(an)) {   /* pot_a3: gear once per entry into [1, 2) */
        t = L1S_ANIM_T(an);
        if (t < 1.0f || 2.0f <= t || fd_a2) { fd_a2 = 0; fd_a1 = 0; } else fd_a1 = 1;
        if (fd_a1 && !fd_a2) { fd_f &= ~0x200u; fd_a2 = 1; }
        if (!(fd_f & 0x200)) { fd_f |= 0x200; FD_SND("Fac_BucketGearUD", a3); }
    }
    if (L1S_VALID(a4) && (an = l1s_anim(a4)) != 0 && L1S_PLAYING(an)) {   /* pot_a4: gear once per entry into [127, 129) */
        t = L1S_ANIM_T(an);
        if (t < 127.0f || 129.0f <= t || fd_b2) { fd_b2 = 0; fd_b1 = 0; } else fd_b1 = 1;
        if (fd_b1 && !fd_b2) { fd_f &= ~0x400u; fd_b2 = 1; }
        if (!(fd_f & 0x400)) { fd_f |= 0x400; FD_SND("Fac_BucketGearUD", a4); }
    }
    if (L1S_VALID(a1) && (an = l1s_anim(a1)) != 0) {                       /* pot_a1 (gear sound at pot_a2's position, as LSW1) */
        e = l1s_anim_end(a1, an);
        t = L1S_ANIM_T(an);
        if (125.0f + 42.0f < t && t < 248.0f && !(fd_f & 0x800)) { fd_f |= 0x800; if (L1S_VALID(a2)) FD_SND("Fac_BucketGearUD", a2); }
        t = L1S_ANIM_T(an);
        if ((1.0f <= t && t < 125.0f) || (248.0f <= t && t < e)) { fd_f &= ~0x800u; FD_SND("Fac_BucketLp", a1); }
    }
    if (!L1S_VALID(a2) || !(an = l1s_anim(a2))) return;                   /* pot_a2 */
    e = l1s_anim_end(a2, an);
    t = L1S_ANIM_T(an);
    if (125.0f + 42.0f < t && t < 248.0f && !(fd_f & 0x1000)) { fd_f |= 0x1000; FD_SND("Fac_BucketGearUD", a2); }
    t = L1S_ANIM_T(an);
    if ((1.0f <= t && t < 125.0f) || (248.0f <= t && t < e)) { fd_f &= ~0x1000u; FD_SND("Fac_BucketLp", a2); }
}

/* ================================================================ Factory_F (258; LSW1 69) 0x247218 / +0x1c 0x247330
 * "Fac_LaserGateLoop" every frame at (31.32, 1.65, -3.5); once 6 of maze_a1..e1 are hidden it moves for good to
 * (31.32, 15, -3.5). */
static u32 ff_h[8][3]; static s8 ff_n;
void lsw1_a258_start(u8 *area)
{
    static const char *const n[8] = { "maze_a1", "maze_b1", "maze_b2", "maze_c1", "maze_c2", "maze_d1", "maze_d2", "maze_e1" };
    int i;
    for (i = 0; i < 8; i++) l1s_find(area, ff_h[i], n[i]);
    ff_n = 0;
}
void lsw1_a258_frame(u8 *area)
{
    static float p0[3] = { 31.32f, 1.65f, -3.5f }, p1[3] = { 31.32f, 15.0f, -3.5f };
    int i;
    (void)area;
    if (ff_n == -1) { GAMEL1S_sfx("Fac_LaserGateLoop", p1); return; }
    GAMEL1S_sfx("Fac_LaserGateLoop", p0);
    ff_n = 0;
    for (i = 0; i < 8; i++) if (L1S_VALID(ff_h[i]) && !l1s_visible(ff_h[i])) ff_n++;
    if (ff_n == 6) ff_n = -1;
}

/* ================================================================ Kamino_A (243; LSW1 54) 0x254da0 / 0x244b60
 * Blowup brush4: when its anim time passes 25, 65, 85, 105, 125, 145, 165, 185, 205, 225 a pickup of value 100 x5,
 * 200 x3, 500 x2 (table 0x3608f8) of type 0x2d10d0() is thrown from (brush x, 0.1, brush z) with velocity
 * (2r-1, 2r+3, 2r-1), r = rand16/65536. Last threshold (0x550964) is cleared at level start only.
 * The rain splashes 0x2448c0 are l1s_rain(). */
static u8 *kma_brush, *kma_anim;
void lsw1_a243_start(u8 *area)
{
    kma_brush = GAMEL1_special_find(area, "brush4", 0);
    kma_anim = kma_brush ? l1s_anim(L1S_BLOWUP_H(kma_brush)) : 0;
}
static void kma_throw(float *pos, float *vel, u32 value)    /* LSW1 0x2cea50(5, 1, 2e6, v, type, pos, vel, -1, 0, 1) */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 5.0f; a.f[1] = 1.0f; a.f[2] = 2000000.0f;
    a.i[0] = value; a.i[1] = GAMEL1S_pickup_type(); a.i[2] = 0; a.i[3] = (u32)pos; a.i[4] = (u32)vel;
    a.i[5] = 0xffffffffu; a.i[6] = 0; a.i[7] = 1; a.stk[0] = 0;
    bh_call((void *)GAMEL1S_stud_spawn_fn, &a, &r);
}
void lsw1_a243_frame(u8 *area)
{
    static const float tm[10] = { 25, 65, 85, 105, 125, 145, 165, 185, 205, 225 };
    static const u32 val[10] = { 100, 100, 100, 100, 100, 200, 200, 200, 500, 500 };
    int i;
    (void)area;
    l1s_rain();                                          /* LSW1 0x244b60 first statement: 0x2448c0 */
    if (!kma_brush || !kma_anim) return;
    for (i = 0; i < 10; i++) {
        if (ka_last < tm[i] && tm[i] <= L1S_ANIM_T(kma_anim)) {
            float pos[3], vel[3], *bp = GAMEL1S_special_pos(L1S_BLOWUP_H(kma_brush));
            const float k = 1.5259022e-05f;
            ka_last = tm[i];
            if (!bp) continue;
            pos[0] = bp[0]; pos[1] = 0.1f; pos[2] = bp[2];
            vel[0] = (float)GAMEL1S_rand16() * k * 2.0f - 1.0f;
            vel[1] = (float)GAMEL1S_rand16() * k * 2.0f + 3.0f;
            vel[2] = (float)GAMEL1S_rand16() * k * 2.0f - 1.0f;
            kma_throw(pos, vel, val[i]);
        }
    }
    (void)l1s_flt;
}
/* ---- Kamino_E (246; LSW1 57) Slave I set piece + R4-door turrets (LSW1 0x245f90 init part, 0x246330 Slave I,
 * 0x246290 ResetTurrets, 0x246210 BlastHit callback, end of 0x246e60 frame). Decoded in kamino_e_notes.md.
 * Paste into lsw1_setpiece.c (which includes "lsw1_area.h"); lsw1_a246_init calls l1s_246_init(area) after its own
 * code, lsw1_a246_frame calls l1s_246_frame(area) after its own code (JangoFight is set there first, as in LSW1).
 *
 * Slave I (special object "slave1"): state 0 parked nose-up at (56.5,-2.8,8); JangoFight > 0 -> state 1, gizmo
 * slave1_debris plays; 1: 4 s sine ease up to the hover height; 2: 4 s pitch -> level; 3: 4 s yaw -> 0xc000;
 * 4: 4 s ease to the hover point (x,z), pitch -> 0xb60; 5: hover/bob, aims at the target turret (or, with
 * Slave1CanFire == 1, the nearest player) and fires two bolts every 0.15 s. Engine loop sfx every frame from state 1.
 * Turrets turret1..4 (area turret list) start "inactive"; when their door R4_door_20..23 is fully open they are
 * enabled; LSW1 makes every turret aim at Slave I (global 0x36c468, set by 0x2d3038 each frame) - the PSP turret has
 * no such global, so the port points each turret's AI target (+0x1c, a char pointer) at a char-shaped buffer whose
 * +0x90 is Slave I's position. A bolt that hits Slave I's collision makes the first live enabled turret Slave I's
 * target until it is destroyed. ResetTurrets == 1 (jango.scp) -> turrets inactive, 10 hp, doors closed + locked. */

/* ---- settings, each proven from the PSP decompile (pending/standins/REPORT.md item 5) ----
 * BOLT_TYPE: BOOT 0x256508[0] = "red" 4.0 / 2.0 / radius 0.125 (LSW1 type 3 colour 0x36071c red, fx 0).
 * BOLT_TEAM: 0x1db210 `if (a4 == 0) rec+0xfd = 0x132d50(owner)`; 0x132d50(0) = 0; then |= 0x80.
 * BOLT_FX: name tables LSW1 0x369268[0x34] = PSP 0x254440[0x31] = "K_Bolt".
 * DEF_NOTARGET: keyword "untargetable" LSW1 0x2ab070 `lui 0x80` / PSP 0x19334c `lui 8`, both or-ed into def+4.
 * TURRETS_AIM_SLAVE1: PSP turret update 0x1d6124 reads only +0x90 and +0x78 through turret +0x1c.
 * COMMIT_MATRIX: PSP 0x18b1f4 calls 0x16420 then 0x1673c (sets obj+0xb8 |= 0x400 for batched scenes only). */
#ifndef KE2_BOLT_TYPE
#define KE2_BOLT_TYPE 0            /* PSP projectile type for LSW1 type 3 (BDBlast): 0 = "red" (4.0/2.0/r 0.125 like LSW1) */
#endif
#ifndef KE2_BOLT_TEAM
#define KE2_BOLT_TEAM 0            /* 0x1db210 a4: LSW1 has no team; 0 -> engine derives it from owner 0 (= 0) */
#endif
#ifndef KE2_BOLT_FX
#define KE2_BOLT_FX 0x31           /* K_Bolt: the PSP effect table is shifted from 0x28 up (audit). LSW1 rec+0xe6 = 0x34 -> PSP rec+0xf8 impact effect index (area+0x13c list) */
#endif
#ifndef KE2_DEF_NOTARGET
#define KE2_DEF_NOTARGET 0x80000   /* LSW1 chardef+4 & 0x800000 = PSP chardef+4 & 0x80000 (PSP turret 0x1d564c, jedib) */
#endif
#ifndef KE2_TURRETS_AIM_SLAVE1
#define KE2_TURRETS_AIM_SLAVE1 1   /* emulate LSW1 0x2d3038 (turret global target) via turret +0x1c */
#endif
#ifndef KE2_COMMIT_MATRIX
#define KE2_COMMIT_MATRIX 1        /* call 0x1673c after writing Slave I's matrix (what PSP code does after moving one) */
#endif

/* ---- game symbols (kamino_e_syms.txt) ---- */
extern u8 *GAMEL1K_special_mtx(u32 *h);                 /* 0x16420  = LSW1 0x114f58 */
extern float *GAMEL1K_special_pos(u32 *h);              /* 0x15c50  = LSW1 0x114ee8 */
extern void GAMEL1K_special_show(u32 *h, u32 on);       /* 0x15f78  = LSW1 0x114e50 */
extern void GAMEL1K_special_commit(u32 *h);             /* 0x1673c  (PSP only: static-batch dirty) */
extern s32 GAMEL1K_special_mesh(u32 *h);                /* 0x16204  = LSW1 0x1150e8 */
extern s32 GAMEL1K_coll_index(s32 mesh);                /* 0x65c74  = LSW1 0x19e130 */
extern void GAMEL1K_sfx(const char *name, const float *pos); /* 0x9c9fc = LSW1 0x1db8f8 */
extern float GAMEL1K_sin(u32 angle16);                  /* 0xe250   sin of a 16-bit angle (LSW1 table 0x3ed1c8) */
extern char GAMEL1K_atan[];                             /* 0xe584   (f12 x, f13 z) -> radians = LSW1 0x10d800; bh_call */
extern float GAMEL1K_vlen(const float *v);              /* 0xafd8   |v| (vsqrt) */
extern u8 *GAMEL1K_turret_find(u8 *list, const char *name); /* 0x1d5d4c = LSW1 0x2d2f70 */
extern void GAMEL1K_gizmo_lock(u32 zero, u8 *g);        /* 0x1882d0 LockDoor */
extern void GAMEL1K_gizmo_close(u32 zero, u8 *g);       /* 0x1884ac CloseDoor = LSW1 0x293998 */
extern char GAMEL1K_proj_spawn[];                       /* 0x1db210 (owner, pos, mtx, type, team) = LSW1 0x23cda0; bh_call */
extern volatile u32 GAMEL1K_proj_nosfx;                 /* 0x25ce1c = LSW1 0x360728 */
extern u8 GAMEL1K_proj_types[];                         /* 0x256508 type table, 0x8c each */
extern u8 GAMEL1K_projs[];                              /* 0x385610 32 projectile records, 0x124 each */
extern u8 *volatile GAMEL1K_chars8[8];                  /* 0x2498dc = LSW1 0x35f4d0[8] */

/* ---- PSP offsets ---- */
#define KE2_AREA_SCENE(a)   (*(u8 *volatile *)((a) + 0x144))   /* LSW1 area+0x1c0 */
#define KE2_AREA_TURRETS(a) (*(u8 *volatile *)((a) + 0x7e0))   /* LSW1 area+0x518 */
#define KT_FL(t)   (*(volatile u16 *)((u8 *)(t) + 0xcc))      /* LSW1 turret +0x6e */
#define KT_HP(t)   (*(volatile u8 *)((u8 *)(t) + 0xd1))       /* LSW1 +0x73 */
#define KT_TGT(t)  (*(u8 *volatile *)((u8 *)(t) + 0x1c))      /* PSP AI target char (0x1d564c / 0x1d6124) */
#define KT_H(t)    ((u32 *)((u8 *)(t) + 0x20))                /* LSW1 +0x18 object handle */
#define KG_STATE(g) (*(volatile s32 *)((u8 *)(g) + 0x24))     /* 2 = fully open (DoorOpened 0x1b5c80) = LSW1 +0x18 & 0x1000 */
#define KP_N 32
#define KP_REC(i)    (GAMEL1K_projs + (i) * 0x124)
#define KP_ACTIVE(p) (*(volatile u8 *)((p) + 0xfa))           /* LSW1 +0xe3 */
#define KP_HIT(p)    (*(volatile s16 *)((p) + 0xf6))          /* LSW1 +0xe0 */
#define KP_FX(p)     (*(volatile s16 *)((p) + 0xf8))          /* LSW1 +0xe6 (byte) */
#define KP_POS(p)    ((volatile float *)((p) + 0x84))         /* position (+= velocity * dt, 0x1dcabc..0x1dcb00) */
#define KP_TFLAGS(p) (*(volatile u32 *)((p) + 0xec))           /* type +0x4c copy: turret bolts 0, Slave I's KE2_FLAGS */
#define KE2_HIT_R2   (2.0f * 2.0f)                             /* #106 hull radius around Slave I's origin (guns ~1.4 out; not measured) */
extern void GAMEL1K_proj_kill(u8 *proj, int fx);           /* 0x1d9a8c: +0xfa = 0, type +0x38 callback when fx */
#define KC_FL(c)     (*(volatile u32 *)((c) + 0x20c))         /* LSW1 +0x204 (upper word of +0x200) */
#define KC_DEF(c)    (*(u8 *volatile *)((c) + 0x64))
#define KC_OLDPOS(c) ((float *)((c) + 0x90))                  /* LSW1 +0x8c */
#define KC_GROUND(c) (*(volatile float *)((c) + 0x22c))       /* LSW1 +0x218 (0xf8610 = LSW1 0x2278c8) */

/* ---- LSW1 data (0x360960..0x3609e8, read from the ELF) ---- */
static const float ke2_home[3] = { 56.5f, -2.89f, 8.0f };    /* 0x360960 (y replaced by 0x3609ac) */
static const float ke2_gun[2][3] = { { 0.2f, -1.1f, 0.9f }, { -0.2f, -1.1f, 0.9f } };   /* 0x360978 */
#define KE2_ARM      6.5f          /* 0x36096c */
#define KE2_ORB_X0   (-3640)       /* 0x360970 0xfffff1c8 */
#define KE2_ORBIT0   0x4000        /* 0x360974 */
#define KE2_SPEED    16.0f         /* 0x360994 */
#define KE2_LIFE     0.75f         /* 0x360998 */
#define KE2_LSW1TYPE 3             /* 0x360990 */
#define KE2_FLAGS    0x78          /* call arg */
#define KE2_FIRE_DT  0.15f         /* 0x36099c */
#define KE2_TWO_GUNS 1             /* 0x3609a0 */
#define KE2_Y0       (-2.8f)       /* 0x3609ac */
#define KE2_PITCH_INIT    ((s32)0xffffc000) /* 0x3609b0 initial pitch */
#define KE2_TGT_P2   0             /* 0x3609b8 */
#define KE2_TGT_Y3   0xc000        /* 0x3609bc */
#define KE2_TGT_P4   0x0b60        /* 0x3609c0 */
#define KE2_T1       4.0f          /* 0x3609c4 */
#define KE2_T2       4.0f          /* 0x3609c8 */
#define KE2_T3       4.0f          /* 0x3609cc */
#define KE2_LEAN     30.0f         /* 0x3609d0 */
#define KE2_RATE5    1.0f          /* 0x3609d4 */
#define KE2_BOBY     0.2f          /* 0x3609d8 */
#define KE2_BOBZ     0.2f          /* 0x3609dc */
#define KE2_BOBY_T   3.0f          /* 0x3609e0 */
#define KE2_BOBZ_T   4.0f          /* 0x3609e4 */
#define KE2_TURRET_DY 0.5f         /* 0x3609e8 */
#define KE2_DEG      182.04445f    /* 0x43360b61 */
#define KE2_RAD      10430.378f    /* 0x4622f983 */

/* ---- state (LSW1 0x550ca0..0x550d17, zeroed by init) ---- */
static u8 *ke2_v_fight, *ke2_v_canfire, *ke2_v_reset, *ke2_v_minicut;   /* 0x550ca0/ca4/ca8/cb0 */
static u32 ke2_h[3];                    /* 0x550cbc slave1 handle */
static u8 *ke2_tur[4], *ke2_door[4];    /* 0x550cc8, 0x550cdc */
static u8 *ke2_target;                  /* 0x550cd8 turret Slave I shoots at */
static float ke2_pos[3];                /* 0x550cec */
static s32 ke2_pitch, ke2_yaw;          /* 0x550cf8 (X rot), 0x550cfc (Y rot) */
static s32 ke2_orb_x, ke2_orb_y;        /* 0x550d04, 0x550d08 hover-point arm angles */
static float ke2_t, ke2_bob;            /* 0x550d0c, 0x550d10 */
static s8 ke2_gunsel, ke2_st;           /* 0x550d14, 0x550d15 */
static s16 ke2_coll;                    /* 0x550d16 Slave I collision index */
static u8 ke2_pact[KP_N]; static s16 ke2_phit[KP_N];   /* projectile poll (BlastHit 0x246210 substitute) */
static u8 ke2_rst[4];                   /* #106: door closing after ResetTurrets (LSW1 clears +0x18 0x1000 at once) */
static u32 ke2_tgtbuf[0xa0 / 4];        /* char-shaped turret target: +0x90 pos, +0x78 velocity 0 */

/* LSW1 sine table: table[(a >> 1) & 0x7fff] = sin(2pi * idx / 32768) -> angle a & 0xfffe */
static float ke2_sin(s32 a) { return GAMEL1K_sin((u32)a & 0xfffe); }
static float ke2_cos(s32 a) { return GAMEL1K_sin((u32)(a + 0x4000) & 0xfffe); }
static float ke2_atan(float x, float z)  /* LSW1 0x10d800 */
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = x; a.f[1] = z;
    bh_call((void *)GAMEL1K_atan, &a, &r);
    return r.f0;
}
static s32 ke2_approach(float rate, s32 cur, s32 tgt)   /* LSW1 0x257240 */
{
    float f = rate * GAME_dt; s32 c = cur & 0xffff, d = (tgt & 0xffff) - c;
    if (1.0f < f) f = 1.0f;
    if (d >= 0x8001) d -= 0x10000; else if (d <= -0x8001) d += 0x10000;
    return (s32)((float)c + (float)d * f) & 0xffff;
}
static void ke2_mtx_rot_y(float *m, s32 a)              /* LSW1 0x10c7b0 */
{
    float c = ke2_cos(a), s = ke2_sin(a), x0 = m[0], x1 = m[1], x2 = m[2];
    m[0] = c * x0 - s * m[8]; m[1] = c * x1 - s * m[9]; m[2] = c * x2 - s * m[10];
    m[8] = s * x0 + c * m[8]; m[9] = s * x1 + c * m[9]; m[10] = s * x2 + c * m[10];
}
static void ke2_mtx_rot_x(float *m, s32 a)              /* LSW1 0x10c628 */
{
    float c = ke2_cos(a), s = ke2_sin(a), y0 = m[4], y1 = m[5], y2 = m[6];
    m[4] = c * y0 + s * m[8]; m[5] = c * y1 + s * m[9]; m[6] = c * y2 + s * m[10];
    m[8] = c * m[8] - s * y0; m[9] = c * m[9] - s * y1; m[10] = c * m[10] - s * y2;
}
static void ke2_mtx_set(float *m, const float *p)       /* LSW1 0x10bf68 */
{
    int i;
    for (i = 0; i < 16; i++) m[i] = 0.0f;
    m[0] = m[5] = m[10] = m[15] = 1.0f;
    m[12] = p[0]; m[13] = p[1]; m[14] = p[2];
}
static void ke2_xform(float *o, const float *v, const float *m, int tr)   /* LSW1 0x109d80 (tr) / 0x109ef8 */
{
    float x = v[0], y = v[1], z = v[2];
    o[0] = x * m[0] + y * m[4] + z * m[8] + (tr ? m[12] : 0.0f);
    o[1] = x * m[1] + y * m[5] + z * m[9] + (tr ? m[13] : 0.0f);
    o[2] = x * m[2] + y * m[6] + z * m[10] + (tr ? m[14] : 0.0f);
}
static int ke2_valid(void) { return ke2_h[1] != 0 || ke2_h[2] != 0; }   /* LSW1 0x114db0 */

/* LSW1 0x2d3038 equivalent: every turret in the area aims at Slave I */
static void ke2_turret_target(u8 *area, const float *p)
{
#if KE2_TURRETS_AIM_SLAVE1
    u8 *list = KE2_AREA_TURRETS(area); s32 n, i;
    float *tp = (float *)((u8 *)ke2_tgtbuf + 0x90);
    tp[0] = p[0]; tp[1] = p[1]; tp[2] = p[2];
    if (!list) return;
    n = *(volatile s32 *)list;
    for (i = 0; i < n && i < 64; i++) KT_TGT(list + 8 + i * 0xdc) = (u8 *)ke2_tgtbuf;
#else
    (void)area; (void)p;
#endif
}

/* LSW1 0x246290 (script var ResetTurrets == 1) */
static void ke2_reset_turrets(void)
{
    int i;
    ke2_target = 0;
    for (i = 0; i < 4; i++) {
        u8 *t = ke2_tur[i], *d = ke2_door[i];
        if (t) { KT_FL(t) = (u16)((KT_FL(t) & 0xff3f) | 1); KT_HP(t) = 10; }
        if (d) { GAMEL1K_gizmo_close(0, d); GAMEL1K_gizmo_lock(0, d); ke2_rst[i] = 1; }   /* 0x293998(0,d); d+0x18 = 0x18 (locked) */
    }
}

/* LSW1 0x246210 (BlastHit, area 57): a bolt hit Slave I -> first live enabled turret becomes the target */
static void ke2_blasthit(void)
{
    int i;
    for (i = 0; i < 4; i++) {
        u8 *t = ke2_tur[i];
        if (t && ke2_door[i] && (KT_FL(t) & 0xc0) == 0 && (KT_FL(t) & 1) == 0 && !ke2_target) ke2_target = t;
    }
}
/* PSP has no area hook in its BlastHit (0x1da65c), and PSP turret bolts never reach it (type flags only), so the
 * impact is detected from the projectile array: a bolt whose ray hit id (+0xf6) is Slave I's collision index and
 * that was live last frame and is dead now has struck Slave I. */
static void ke2_poll_hits(void)
{
    int i;
    for (i = 0; i < KP_N; i++) {
        u8 *p = KP_REC(i); u8 act = KP_ACTIVE(p); s16 hit = KP_HIT(p);
        /* #106: the look-ahead ray (0x1dc8dc, every 0.2 s) sets +0xf6 up to 0.2 s before the bolt dies (+0xcc); when that
         * falls inside one frame the previous poll still has the old id, so the current one counts too. */
        if (ke2_pact[i] && !act && ke2_coll != -1 && (hit == ke2_coll || ke2_phit[i] == ke2_coll)) ke2_blasthit();
        /* #106: whether the projectile ray sees Slave I's moved platform faces (face mask +0x61 in 0x5f240, instance
         * position) is not settled in code, and a bolt it misses flies through the hull. So a live bolt that is not Slave I's
         * own (+0xec type flags KE2_FLAGS) and is within KE2_HIT_R2 of it strikes it (LSW1: BlastHit 0x246210 for any bolt
         * striking it) and dies there, as the engine kills it (0x1d9a8c(p, 1)). ke2_pos is last frame's (before ke2_slave1). */
        else if (act && ke2_valid() && ke2_st != 0 && KP_TFLAGS(p) != KE2_FLAGS) {
            float dx = KP_POS(p)[0] - ke2_pos[0], dy = KP_POS(p)[1] - ke2_pos[1], dz = KP_POS(p)[2] - ke2_pos[2];
            if (dx * dx + dy * dy + dz * dz < KE2_HIT_R2) { ke2_blasthit(); GAMEL1K_proj_kill(p, 1); act = 0; hit = -1; }
        }
        ke2_pact[i] = act; ke2_phit[i] = hit;
    }
}

static s32 ke2_fire(const float *pos, float *mtx)       /* LSW1 0x23cda0(16, 0.75, 0, 0, 0, pos, mtx, 3, 0x78) */
{
    u8 *ty = GAMEL1K_proj_types + KE2_BOLT_TYPE * 0x8c;
    float sp = *(float *)(ty + 0x10), lf = *(float *)(ty + 0x14); u32 fl = *(u32 *)(ty + 0x4c);
    bh_args a = BH_ARGS0; bh_ret r;
    *(float *)(ty + 0x10) = KE2_SPEED; *(float *)(ty + 0x14) = KE2_LIFE; *(u32 *)(ty + 0x4c) = KE2_FLAGS;
    GAMEL1K_proj_nosfx = 1;                                 /* DAT_00360728 = 1 */
    a.i[0] = 0; a.i[1] = (u32)pos; a.i[2] = (u32)mtx; a.i[3] = KE2_BOLT_TYPE; a.i[4] = KE2_BOLT_TEAM;
    bh_call((void *)GAMEL1K_proj_spawn, &a, &r);
    *(float *)(ty + 0x10) = sp; *(float *)(ty + 0x14) = lf; *(u32 *)(ty + 0x4c) = fl;
    return (s32)r.v0;
}

static void ke2_find(u8 *area)
{
    u8 *scene = KE2_AREA_SCENE(area);
    ke2_h[0] = ke2_h[1] = ke2_h[2] = 0;
    if (scene && GAMEL1_special_obj(scene, ke2_h, "slave1", 1)) ke2_coll = (s16)GAMEL1K_coll_index(GAMEL1K_special_mesh(ke2_h));
}
static void ke2_find_turrets(u8 *area)
{
    static char tn[] = "turret0", dn[] = "R4_door_20";
    u8 *list = KE2_AREA_TURRETS(area); int i;
    for (i = 0; i < 4; i++) {
        tn[6] = (char)('1' + i); dn[9] = (char)('0' + i);
        if (!ke2_tur[i] && list) ke2_tur[i] = GAMEL1K_turret_find(list, tn);
        if (!ke2_door[i]) ke2_door[i] = GAMEL1_gizmo_find(area, dn);
    }
}

void l1s_246_init(u8 *area)
{
    int i;
    ke2_target = 0; ke2_pos[0] = ke2_pos[1] = ke2_pos[2] = 0.0f;
    ke2_pitch = ke2_yaw = ke2_orb_x = ke2_orb_y = 0; ke2_t = ke2_bob = 0.0f; ke2_gunsel = ke2_st = 0; ke2_coll = 0;
    for (i = 0; i < 4; i++) ke2_tur[i] = ke2_door[i] = 0;
    for (i = 0; i < KP_N; i++) { ke2_pact[i] = 0; ke2_phit[i] = -1; }
    for (i = 0; i < 4; i++) ke2_rst[i] = 0;
    for (i = 0; i < 0xa0 / 4; i++) ke2_tgtbuf[i] = 0;
    ke2_find(area);
    ke2_find_turrets(area);
    ke2_v_fight = GAMEL1_var_get(GAMEL1_var_ctx, "JangoFight", 0);
    ke2_v_canfire = GAMEL1_var_get(GAMEL1_var_ctx, "Slave1CanFire", 0);
    ke2_v_reset = GAMEL1_var_get(GAMEL1_var_ctx, "ResetTurrets", 0);
    ke2_v_minicut = GAMEL1_var_get(GAMEL1_var_ctx, "MiniCutStarted", 0);
    l1s_246_area_start();                                /* LSW1 record +0x1c 0x247140 (once per area start) */
}

/* LSW1 0x246330 */
static void ke2_slave1(u8 *area)
{
    float best = 3.4028235e38f, hov[3], tgt[3], v[3], d[3], f;
    float *m;
    s32 yaw_t = 0, pitch_t = 0; int have = 0;
    u8 *g;

    if (L1_VAR(ke2_v_reset) == 1.0f) { ke2_reset_turrets(); L1_VAR_SET(ke2_v_reset, 0.0f); }
    m = (float *)GAMEL1K_special_mtx(ke2_h);

    /* hover point: (0,0,6.5) rotated about X by orb_x, about Y by orb_y, + home; then the bob */
    {
        float s = ke2_sin(ke2_orb_x), c = ke2_cos(ke2_orb_x), y, z, x;
        y = 0.0f * c - KE2_ARM * s; z = 0.0f * s + KE2_ARM * c;   /* 0x10a0c8 on (0,0,6.5) */
        s = ke2_sin(ke2_orb_y); c = ke2_cos(ke2_orb_y);
        x = 0.0f * c + z * s; z = z * c - 0.0f * s;         /* 0x10a138 */
        hov[0] = x + ke2_home[0]; hov[1] = y + ke2_home[1]; hov[2] = z + ke2_home[2];
    }
    ke2_bob += GAME_dt;
    {
        float t360 = ke2_bob * 360.0f;
        hov[1] = hov[1] + KE2_BOBY * ((ke2_sin((s32)((t360 / KE2_BOBY_T) * KE2_DEG)) + 1.0f) * 0.5f);
        hov[2] = hov[2] + KE2_BOBZ * ((ke2_sin((s32)((t360 / KE2_BOBZ_T) * KE2_DEG)) + 1.0f) * 0.5f);
    }
    if (ke2_v_minicut && L1_VAR(ke2_v_minicut) > 0.0f) GAMEL1K_special_show(ke2_h, 1);
    if (ke2_st != 0) GAMEL1K_sfx("Kam_Slave1EngLp", ke2_pos);

    switch (ke2_st) {
    case 0:
        if (L1_VAR(ke2_v_fight) > 0.0f) {
            ke2_st = 1; ke2_t = 0.0f;
            g = GAMEL1_gizmo_find(area, "slave1_debris");
            if (g) GAMEL1_obstacle_play(0, g, 1, 0);       /* LSW1 0x2948b0(g, 0) = PlayObstacle */
        }
        ke2_pos[2] = ke2_home[2]; ke2_orb_y = KE2_ORBIT0;
        ke2_pos[0] = ke2_home[0]; ke2_pos[1] = KE2_Y0;
        ke2_pitch = KE2_PITCH_INIT; ke2_yaw = 0; ke2_orb_x = KE2_ORB_X0;
        break;
    case 1:
        ke2_t += GAME_dt;
        if (ke2_t < KE2_T1) f = (ke2_sin((s32)((((ke2_t / KE2_T1) * 180.0f) - 90.0f) * KE2_DEG)) + 1.0f) * 0.5f;
        else { f = 1.0f; ke2_st = 2; ke2_t = 0.0f; }
        ke2_pos[1] = hov[1] * f + KE2_Y0 * (1.0f - f);
        break;
    case 2:
        ke2_t += GAME_dt;
        if (ke2_t < KE2_T2) ke2_pitch = ke2_approach(ke2_t, ke2_pitch, KE2_TGT_P2);   /* rate = elapsed time */
        else { ke2_pitch = ke2_approach(KE2_T2, ke2_pitch, KE2_TGT_P2); ke2_st = 3; ke2_t = 0.0f; }
        break;
    case 3:
        ke2_t += GAME_dt;
        if (ke2_t < KE2_T3) ke2_yaw = ke2_approach(ke2_t, ke2_yaw, KE2_TGT_Y3);
        else { ke2_yaw = ke2_approach(KE2_T3, ke2_yaw, KE2_TGT_Y3); ke2_st = 4; ke2_t = 0.0f; }
        ke2_pitch = ke2_approach(KE2_T2, ke2_pitch, KE2_TGT_P2);
        break;
    case 4:
        ke2_t += GAME_dt;
        if (ke2_t < KE2_T1) f = (ke2_sin((s32)((((ke2_t / KE2_T1) * 180.0f) - 90.0f) * KE2_DEG)) + 1.0f) * 0.5f;
        else { f = 1.0f; ke2_st = 5; ke2_t = 0.0f; }
        ke2_pos[2] = hov[2] * f + ke2_home[2] * (1.0f - f);
        ke2_pos[0] = hov[0] * f + ke2_home[0] * (1.0f - f);
        ke2_pitch = ke2_approach(KE2_T2, ke2_pitch, KE2_TGT_P4);
        ke2_yaw = ke2_approach(KE2_T3, ke2_yaw, KE2_TGT_Y3);
        break;
    case 5:
        if (ke2_target) {
            float *tp = GAMEL1K_special_pos(KT_H(ke2_target));
            if (tp) { have = 1; tgt[0] = tp[0]; tgt[1] = tp[1] + KE2_TURRET_DY; tgt[2] = tp[2]; }
        } else if (L1_VAR(ke2_v_canfire) == 1.0f && m) {
            u8 *pick = 0; int i;
            for (i = 0; i < 8; i++) {
                u8 *c = GAMEL1K_chars8[i], *def;
                float dd[3], q;
                if (!c || (KC_FL(c) & 0x1001) != 0x1001) continue;
                def = KC_DEF(c);
                if (!def || (*(volatile u32 *)(def + 4) & KE2_DEF_NOTARGET)) continue;
                dd[0] = KC_OLDPOS(c)[0] - m[12]; dd[1] = KC_OLDPOS(c)[1] - m[13]; dd[2] = KC_OLDPOS(c)[2] - m[14];
                q = dd[0] * dd[0] + dd[1] * dd[1] + dd[2] * dd[2];   /* 0x10a6d8 */
                if (q < best) { pick = c; best = q; }
            }
            if (pick) { have = 1; tgt[0] = KC_OLDPOS(pick)[0]; tgt[1] = KC_GROUND(pick) + 0.1f; tgt[2] = KC_OLDPOS(pick)[2]; }
        }
        ke2_orb_x = KE2_ORB_X0;
        if (have && m) {
            float lz = tgt[2] - ke2_home[2], dist = 0.0f, h;
            if (2.5f < lz) lz = 2.5f; else if (lz < -2.5f) lz = -2.5f;
            lz = lz * 0.4f; lz = KE2_LEAN * lz; lz = lz * KE2_DEG;
            ke2_orb_y = KE2_ORBIT0 + (s32)lz;
            v[0] = 0.0f; v[1] = -ke2_gun[0][1]; v[2] = -ke2_gun[0][2];   /* (0, 1.1, -0.9) in Slave I space */
            ke2_xform(v, v, m, 0);
            v[0] = v[0] + tgt[0]; v[1] = v[1] + tgt[1]; v[2] = v[2] + tgt[2];
            d[0] = v[0] - ke2_pos[0]; d[1] = v[1] - ke2_pos[1]; d[2] = v[2] - ke2_pos[2];
            yaw_t = (s32)(ke2_atan(d[0], d[2]) * KE2_RAD);
            { float hz[3]; hz[0] = d[0]; hz[1] = 0.0f; hz[2] = d[2]; h = GAMEL1K_vlen(hz); }
            pitch_t = (s32)(ke2_atan(-d[1], h) * KE2_RAD);
            ke2_t += GAME_dt;
            if (KE2_FIRE_DT < ke2_t) {
                float gp[3], cp[16]; int k = 0, j;
                ke2_t = 0.0f;
                do {
                    for (j = 0; j < 16; j++) cp[j] = m[j];
                    ke2_xform(gp, ke2_gun[(int)ke2_gunsel], m, 1);
                    if (k == 0) { float dv[3]; dv[0] = gp[0] - tgt[0]; dv[1] = gp[1] - tgt[1]; dv[2] = gp[2] - tgt[2]; dist = GAMEL1K_vlen(dv); }
                    ke2_mtx_rot_y(cp, (s32)(ke2_atan(-ke2_gun[(int)ke2_gunsel][0], dist) * KE2_RAD));
                    {
                        s32 id = ke2_fire(gp, cp);
                        if (id >= 0 && id < KP_N) KP_FX(KP_REC(id)) = KE2_BOLT_FX;   /* LSW1: if (id != -1) */
                    }
                    ke2_gunsel = (s8)(ke2_gunsel == 0);
                } while (KE2_TWO_GUNS != 0 && ++k < 2);
                GAMEL1K_sfx("Kam_Slave1BlasterFire", gp);
            }
        } else {
            ke2_orb_y = KE2_ORBIT0;
            yaw_t = KE2_TGT_Y3; pitch_t = KE2_TGT_P4;
        }
        {
            float r = KE2_RATE5 * GAME_dt;                  /* 0x28ff38(1.0, pos, pos, hov) */
            if (1.0f < r) r = 1.0f;
            ke2_pos[0] = ke2_pos[0] + (hov[0] - ke2_pos[0]) * r;
            ke2_pos[1] = ke2_pos[1] + (hov[1] - ke2_pos[1]) * r;
            ke2_pos[2] = ke2_pos[2] + (hov[2] - ke2_pos[2]) * r;
        }
        ke2_pitch = ke2_approach(KE2_RATE5, ke2_pitch, pitch_t & 0xffff);
        ke2_yaw = ke2_approach(KE2_RATE5, ke2_yaw, yaw_t & 0xffff);
        break;
    default:
        break;
    }
    if (m) {
        ke2_mtx_set(m, ke2_pos);
        ke2_mtx_rot_y(m, ke2_yaw);
        ke2_mtx_rot_x(m, ke2_pitch);
#if KE2_COMMIT_MATRIX
        GAMEL1K_special_commit(ke2_h);
#endif
    }
    if (ke2_valid() && m) ke2_turret_target(area, m + 12);   /* LSW1 0x2d3038(mtx + 0x30) */
}

void l1s_246_frame(u8 *area)
{
    int i;
    if (!area) return;
    if (!ke2_valid()) ke2_find(area);       /* LSW1 looks it up once in init; retrying only matters if init was early */
    ke2_find_turrets(area);
    ke2_poll_hits();
    ke2_slave1(area);
    if (ke2_target && (KT_FL(ke2_target) & 0xc0) != 0) ke2_target = 0;
    for (i = 0; i < 4; i++) {
        u8 *t = ke2_tur[i], *d = ke2_door[i];
        if (t && d) {
            u16 fl = KT_FL(t);
            /* #106: after ResetTurrets the closed door's +0x24 still reads 2 until the next gizmo update (0x18b1f4); LSW1's
             * reset clears its 0x1000 at once, so the turret waits for the panel again: skip until the door has left state 2 */
            if (ke2_rst[i]) { if (KG_STATE(d) != 2) ke2_rst[i] = 0; }
            else if ((fl & 0xc0) == 0 && (fl & 1) != 0 && KG_STATE(d) == 2) KT_FL(t) = (u16)(fl & 0xfffe);
        }
    }
}
/* ---- Kashyyyk_D (285; LSW1 103) rolling boulders - faithful port of LSW1 0x24bf28 (start, ball part),
 * 0x24c770 (frame, ball part), 0x24c530 (launch), 0x24c118 (per frame), 0x24c348 (destroy), 0x2b0b70 (debris),
 * 0x23ac70 case 0x67 (pod_cut1..4 hidden at area start) and the AI action BoulderSection 0x24ca38.
 * Paste into lsw1_setpiece.c. l1s_285_start() is called at the end of lsw1_a285_start, l1s_285_frame() at the end
 * of lsw1_a285_frame. See kash_d_notes.md for the evidence behind every offset. */
#include "lsw1_area.h"

/* ---- game symbols (kash_d_syms.txt) ---- */
extern u32 GAMEL1B_special_obj(u8 *scene, u32 *h, const char *name, u32 one);  /* 0x15808  = LSW1 0x114bd8 */
extern void GAMEL1B_special_show(u32 *h, u32 on);                              /* 0x15f78  = LSW1 0x114e50 */
extern float *GAMEL1B_special_matrix(u32 *h);                                  /* 0x16420  = LSW1 0x114f58 */
extern u8 *GAMEL1B_special_anim(u32 *h);                                       /* 0x167d0  = LSW1 0x1153b8 */
extern void GAMEL1B_special_bounds(u32 *h, float *mn, float *mx);              /* 0x16270  = LSW1 0x115160 */
extern u8 *GAMEL1B_gizmo_find(u8 *area, const char *name);                     /* 0x187a1c = LSW1 0x296028 */
extern u8 *GAMEL1B_proj_create(u32 *tpl);                                      /* 0xb5610  = LSW1 0x214280 */
extern void GAMEL1B_proj_kill(u8 *slot, u32 reason);                           /* 0xb4898  = LSW1 0x216750 */
extern const u32 GAMEL1B_proj_tpl[50];                                         /* 0x242f88 = LSW1 0x3459c0 */
extern char GAMEL1B_proj_hit_chars[];                                          /* 0x111f0c = LSW1 0x23f2b0 */
extern char GAMEL1B_debris_bounce[], GAMEL1B_debris_rest[], GAMEL1B_debris_draw[]; /* 0x1cff18/0x1cfea4/0x1cfaf0 */
extern void GAMEL1B_play_sfx(const char *name, float *pos);                    /* 0x9c9fc  = LSW1 0x1db8f8 */
extern s32 GAMEL1B_sfx_id(const char *name);                                   /* 0x9bf08  = LSW1 0x1d8e90 */
extern void GAMEL1B_sfx_play_id(s32 id, float *pos);                           /* 0x9c96c  = LSW1 0x1dba80 */
extern u32 GAMEL1B_particle(u8 *table, s32 index, float *pos);                 /* 0xe0fec  = LSW1 0x200cf0 */
extern u32 GAMEL1B_rand(void);                                                 /* 0x10fdd8 = LSW1 0x240448 */
extern float GAMEL1B_sin(s32 angle);                                           /* 0xe250   (u16 angle) */
extern char GAMEL1B_rand_vel[];                                                /* 0x1110b8 = LSW1 0x23ecc0 (f12!) */
extern u8 *volatile GAMEL1B_players8[8];                                       /* 0x2498dc = LSW1 0x35f4d0 */
extern u8 *volatile GAMEL1B_pchar[2];                                          /* 0x25c0fc = LSW1 0x35f4f0 */
extern u32 GAMEL1B_char_has_cat(u8 *chr, u32 cat);                             /* 0x1174f8 = LSW1 0x2535a8 */
extern char GAMEL1B_moveto[];                                                  /* 0xda018  = LSW1 0x213088 (f12, f13!) */
extern char *GAMEL1B_stristr(const char *s, const char *sub);                  /* 0x5230   = LSW1 0x106930 */

/* LSW1 0x114db0: handle valid = inst || obj. LSW1 tested only handle[1] (its scenes only had instance specials);
 * PSP-format scenes can resolve specials to the object table (handle[2]), so the port tests both. */
#define KB2_VALID(h) ((h)[1] != 0 || (h)[2] != 0)
/* LSW1 gizmo +0x18 & 0x80 ("DoorOpen": set when the door starts opening 0x2935a8, cleared on close 0x293998).
 * PSP gizmo +0x24 = obstacle anim state, stored each frame by 0x18b1f4 from 0x1e8b84: an anim playing -> 1 (3 if any
 * speed +0x40 < 0), none playing -> 2 if any anim time +0x4c > 1.0, else 0. So {1,2} = opening or open, 3 / 0 =
 * closing / closed, as LSW1's bit (set at open start, cleared at close start); the PSP value follows one gizmo
 * update after the command. */
#define KB2_GZ_OPEN(g) (*(volatile s32 *)((u8 *)(g) + 0x24) == 1 || *(volatile s32 *)((u8 *)(g) + 0x24) == 2)
#define KB2_SLOT_FLAGS(p) (*(volatile u32 *)((p) + 0x144))   /* LSW1 +0x128, bit0 active */
#define KB2_SLOT_AGE(p)   (*(volatile float *)((p) + 0xfc))  /* same offset on both */
#define KB2_ANIM_TIME(a)  (*(volatile float *)((a) + 0x4c))
#define KB2_ANIM_FLAGS(a) (*(volatile u32 *)((a) + 0x50))
#define KB2_CHAR_PROJ(c)  (*(u8 *volatile *)((c) + 0xbd8))   /* LSW1 *(c+0xec8)+0x644 (0x23f8d8 = PSP 0x111f98) */

static u32 kb2_bit1[3];                 /* 0x54a8d8 */
static u32 kb2_ball[3][3];              /* 0x54a860 */
static u8 *kb2_anim[3];                 /* 0x550628 */
static u8 *kb2_slot[3];                 /* 0x54a6f0 */
static float kb2_prev[3][3];            /* 0x556e60 */
static float kb2_timer;                 /* 0x556e58 */
static s32 kb2_next;                    /* 0x360e5c */
static u8 *kb2_gz;                      /* 0x54a718 ball_stop */
static u32 kb2_cut[4][3];               /* 0x54a914.. pod_cut1..4 */

static const float kb2_ident[16] = { 1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1 };   /* LSW1 0x33b9b0 */
static const float kb2_zero[3] = { 0, 0, 0 };                              /* LSW1 0x35fc30 */
static const float kb2_up[3] = { 0, 1, 0 };                                /* LSW1 0x35fc50 */

/* PSP 0xb5610 rejects a model handle whose [2] (object) is 0 although its draw 0x15d0c handles instance handles
 * ([1] tested first, model = scene+0x14 [ *(inst+0x40)+0x40 ] exactly like LSW1's [9]). If the converted scene resolves
 * specials to instances, hand it a copy {scene, inst, inst} (non-null [2], never read on the instance path).
 * 0 = pass the handle unchanged (then instance-path balls/debris get no projectile at all). Settle: notes test 1. */
#define KB2_INST_HANDLE_FIX 1
static u32 kb2_hcopy[4][3];             /* [0..2] balls, [3] bit1 */
static u32 *kb2_model(u32 *h, int k)
{
    if (!KB2_INST_HANDLE_FIX || h[2] != 0 || h[1] == 0) return h;
    kb2_hcopy[k][0] = h[0]; kb2_hcopy[k][1] = h[1]; kb2_hcopy[k][2] = h[1];
    return kb2_hcopy[k];
}
static u32 kb2_f(float f) { union { float f; u32 u; } x; x.f = f; return x.u; }
static void kb2_tpl(u32 *t) { int k; for (k = 0; k < 50; k++) ((volatile u32 *)t)[k] = GAMEL1B_proj_tpl[k]; }
static int kb2_index(u8 *p) { return p == kb2_slot[0] ? 0 : p == kb2_slot[1] ? 1 : p == kb2_slot[2] ? 2 : -1; }

/* LSW1 0x240750 (anim time 1.0, stopped) and 0x2406f8 (playing) */
static void kb2_anim_stop(u32 *h) { u8 *a; if (KB2_VALID(h) && (a = GAMEL1B_special_anim(h)) != 0) { KB2_ANIM_TIME(a) = 1.0f; KB2_ANIM_FLAGS(a) &= ~1u; } }
static void kb2_anim_play(u32 *h) { u8 *a; if (KB2_VALID(h) && (a = GAMEL1B_special_anim(h)) != 0) KB2_ANIM_FLAGS(a) |= 1u; }

/* ---- LSW1 0x2b0b70 with the one parameter block 0x24c348 builds (rest of the block unused/default):
 * +4 particle 0x38, +6 -1, +0xa count 15, +0xb flags 0, +0xc sfx "Kas_BoulderExplo", +0x10 speed 2.0,
 * +0x18 gravity -5.0, +0x1c spread 0.7, entries +0x24+i*0x10 = "bit1" handle, entry flag byte 0. */
#define KB2_DEB_PARTICLE 0x35   /* rock_pop1 (LSW1 0x38; PSP effect table shifted from 0x28 up, audit) */
#define KB2_DEB_COUNT    15
#define KB2_DEB_SPEED    2.0f
#define KB2_DEB_GRAVITY  (-5.0f)
#define KB2_DEB_SPREAD   0.7f
static void kb2_rotx(float *m, u32 a)   /* LSW1 0x10c028 (sets) */
{
    float c = GAMEL1B_sin((s32)(a + 0x4000)), s = GAMEL1B_sin((s32)a); int k;
    for (k = 0; k < 16; k++) m[k] = 0.0f;
    m[0] = 1.0f; m[5] = c; m[6] = s; m[9] = -s; m[10] = c; m[15] = 1.0f;
}
static void kb2_roty(float *m, u32 a)   /* LSW1 0x10c6d8 */
{
    float c = GAMEL1B_sin((s32)(a + 0x4000)), s = GAMEL1B_sin((s32)a); int r;
    for (r = 0; r < 16; r += 4) { float x = m[r], z = m[r + 2]; m[r] = x * c + z * s; m[r + 2] = z * c - x * s; }
}
static void kb2_rotz(float *m, u32 a)   /* LSW1 0x10c860 */
{
    float c = GAMEL1B_sin((s32)(a + 0x4000)), s = GAMEL1B_sin((s32)a); int r;
    for (r = 0; r < 16; r += 4) { float x = m[r], y = m[r + 1]; m[r] = x * c - y * s; m[r + 1] = x * s + y * c; }
}
static void kb2_debris(float *pos, u32 *h)
{
    u8 *area = GAME_cur_area; float *bm, mn[3], mx[3], d[3], f14, f15; s32 id; int i, k;
    if (area) GAMEL1B_particle(*(u8 **)(area + 0x13c), KB2_DEB_PARTICLE, pos);
    id = GAMEL1B_sfx_id("Kas_BoulderExplo");
    if ((s16)id != -1) GAMEL1B_sfx_play_id(id, pos);
    bm = 0; f14 = 1.0f; f15 = 1.0f;
    if (0.0f < KB2_DEB_SPREAD) {
        bm = GAMEL1B_special_matrix(h);
        GAMEL1B_special_bounds(h, mn, mx);
        for (k = 0; k < 3; k++) d[k] = mx[k] - mn[k];
        f14 = KB2_DEB_SPREAD; f15 = (1.0f - f14) * 0.5f;
    }
    for (i = 0; i < KB2_DEB_COUNT; i++) {
        float m[16], loc[3], vel[3]; u32 t[50];
        kb2_rotx(m, GAMEL1B_rand()); kb2_roty(m, GAMEL1B_rand()); kb2_rotz(m, GAMEL1B_rand());
        if (0.0f < KB2_DEB_SPREAD) {
            for (k = 0; k < 3; k++) loc[k] = mn[k] + d[k] * f15 + d[k] * 1.5259022e-05f * (float)(s32)GAMEL1B_rand() * f14;
            if (bm) for (k = 0; k < 3; k++) m[12 + k] = loc[0] * bm[k] + loc[1] * bm[4 + k] + loc[2] * bm[8 + k] + pos[k];
            else for (k = 0; k < 3; k++) m[12 + k] = loc[k] + pos[k];
        } else for (k = 0; k < 3; k++) m[12 + k] = pos[k];   /* LSW1 0x10c1c0 (not reached: spread 0.7) */
        {   /* entry flags 0: (flags & 2) == 0 -> random launch velocity around up */
            bh_args a = BH_ARGS0; bh_ret r;
            a.f[0] = KB2_DEB_SPEED; a.i[0] = (u32)vel; a.i[1] = (u32)kb2_up;
            bh_call((void *)GAMEL1B_rand_vel, &a, &r);
        }
        kb2_tpl(t);
        t[0] = (u32)m;  t[2] = (u32)vel;
        t[5] = kb2_f(0.075f); t[6] = kb2_f(0.075f); t[7] = kb2_f(KB2_DEB_GRAVITY);
        t[9] = (u32)kb2_model(kb2_bit1, 3);                     /* LSW1 [9] model of the entry's special */
        t[0xc] = 0x90;                                          /* entry flags & 1 == 0 */
        t[0x10] = (u32)GAMEL1B_debris_bounce;                   /* LSW1 [0xf]  0x2d15f0 */
        t[0x14] = (u32)GAMEL1B_debris_rest;                     /* LSW1 [0x13] 0x2d1540 */
        t[0x16] = (u32)GAMEL1B_debris_draw;                     /* LSW1 [0x15] 0x2d1570 */
        t[0x23] = kb2_f(GAME_dt);                               /* LSW1 [0x21] */
        GAMEL1B_proj_create(t);
    }
}

/* ---- LSW1 0x24c348: ball projectile destroyed (hit, anim end, slot recycled) */
static void kb2_ball_destroy(u8 *p, s32 reason)
{
    int i = kb2_index(p), k; (void)reason;
    if (i < 0 || !p) return;
    if (KB2_VALID(kb2_bit1)) kb2_debris((float *)(p + 0x30), kb2_ball[i]);
    kb2_anim_stop(kb2_ball[i]);
    for (k = 0; k < 8; k++) { u8 *c = GAMEL1B_players8[k]; if (c && KB2_CHAR_PROJ(c) == kb2_slot[i]) KB2_CHAR_PROJ(c) = 0; }
    kb2_slot[i] = 0;
}

/* ---- LSW1 0x24c118: per frame (game calls with f12 dt, a0 slot; dt is read from the global like LSW1) */
static void kb2_ball_frame(u8 *p)
{
    int i = kb2_index(p), k; float *m, *pos = (float *)(p + 0x30), *vel = (float *)(p + 0x80); u8 *a;
    if (i < 0) { GAMEL1B_proj_kill(p, 0); return; }
    for (k = 0; k < 3; k++) kb2_prev[i][k] = pos[k];
    m = GAMEL1B_special_matrix(kb2_ball[i]);
    for (k = 0; k < 16; k++) ((float *)p)[k] = m[k];
    if (KB2_SLOT_AGE(p) < 1.0f) for (k = 0; k < 3; k++) vel[k] = kb2_zero[k];
    else { float s = 0.0f < GAME_dt ? 1.0f / GAME_dt : 0.0f; for (k = 0; k < 3; k++) vel[k] = (pos[k] - kb2_prev[i][k]) * s; }
    a = kb2_anim[i];
    if (1.0f < KB2_ANIM_TIME(a) && (KB2_ANIM_FLAGS(a) & 1) == 0) GAMEL1B_proj_kill(p, 0);
    if (KB2_SLOT_FLAGS(p) & 1) GAMEL1B_play_sfx("Kas_BoulderLoop", pos);
}

/* ---- LSW1 0x24c530: launch ball i */
static void kb2_launch(int i)
{
    u32 t[50]; u8 *p; u32 *h = kb2_ball[i];
    if (!KB2_VALID(h) || !kb2_anim[i]) return;
    kb2_anim_stop(h); kb2_anim_play(h);
    kb2_tpl(t);
    t[0] = (u32)kb2_ident; t[2] = (u32)kb2_zero; t[3] = 0;
    t[5] = kb2_f(0.3f); t[6] = kb2_f(0.3f); t[7] = kb2_f(0.0f);   /* LSW1 DAT_00360e60 = 0.3 */
    t[9] = (u32)kb2_model(h, i);                                  /* LSW1 [9] = the ball special's model */
    t[0xc] = 0x80861a;                                            /* LSW1 [0xb] type flags */
    t[0xe] = (u32)kb2_ball_frame;                                 /* LSW1 [0xd] */
    t[0x11] = (u32)GAMEL1B_proj_hit_chars;                        /* LSW1 [0x10] 0x23f2b0 */
    t[0x12] = (u32)kb2_ball_destroy;                              /* LSW1 [0x11] */
    t[0x23] = kb2_f(GAME_dt);                                     /* LSW1 [0x21] */
    p = GAMEL1B_proj_create(t);
    if (p) kb2_slot[i] = p;
}

void l1s_285_start(u8 *area)
{
    static const char *const bn[3] = { "ball1", "ball2", "ball3" };
    static const char *const cn[4] = { "pod_cut1", "pod_cut2", "pod_cut3", "pod_cut4" };
    u8 *scene = *(u8 **)(area + 0x144); int i;
    GAMEL1B_special_obj(scene, kb2_bit1, "bit1", 1);
    for (i = 0; i < 3; i++) {
        kb2_slot[i] = 0; kb2_anim[i] = 0;
        GAMEL1B_special_obj(scene, kb2_ball[i], bn[i], 1);
        if (KB2_VALID(kb2_ball[i])) { GAMEL1B_special_show(kb2_ball[i], 1); kb2_anim[i] = GAMEL1B_special_anim(kb2_ball[i]); }
    }
    kb2_timer = 0.0f; kb2_next = 0;
    kb2_gz = GAMEL1B_gizmo_find(area, "ball_stop");
    for (i = 0; i < 4; i++) GAMEL1B_special_obj(scene, kb2_cut[i], cn[i], 1);
    for (i = 0; i < 4; i++) if (KB2_VALID(kb2_cut[i])) GAMEL1B_special_show(kb2_cut[i], 0);   /* 0x23ac70 case 0x67 */
}

void l1s_285_frame(u8 *area)
{
    (void)area;
    if (kb2_timer <= 0.0f) {
        if ((!kb2_gz || !KB2_GZ_OPEN(kb2_gz)) && !kb2_slot[kb2_next]) {
            kb2_launch(kb2_next);
            if (++kb2_next == 3) kb2_next = 0;
            kb2_timer = 8.0f;
        }
    } else kb2_timer -= GAME_dt;
}

/* ---- AI action BoulderSection (LSW1 0x24ca38, action table 0x36c268). Registered through the existing ACT thunk
 * (lsw1_cmds_thunks.S): impl(creature, argv, argc, first) -> 1 done / 0 continue. See notes for the diff. */
typedef struct { u8 *cr; float range, attack, t; } kb2_bs;
static kb2_bs kb2_bss[8];
static float kb2_atof(const char *s)
{
    float v = 0.0f, d = 0.0f; int neg = 0;
    if (*s == '-') { neg = 1; s++; }
    for (; *s; s++) {
        if (*s == '.') { d = 1.0f; continue; }
        if (*s < '0' || *s > '9') break;
        if (d != 0.0f) { d *= 0.1f; v += (float)(*s - '0') * d; } else v = v * 10.0f + (float)(*s - '0');
    }
    return neg ? -v : v;
}
static kb2_bs *kb2_bs_get(u8 *cr)
{
    int i; kb2_bs *fr = 0;
    for (i = 0; i < 8; i++) { if (kb2_bss[i].cr == cr) return &kb2_bss[i]; if (!fr && !kb2_bss[i].cr) fr = &kb2_bss[i]; }
    if (!fr) fr = &kb2_bss[(u32)cr % 8];
    fr->cr = cr; fr->range = 1.0f; fr->attack = 1.0f; fr->t = 0.0f;
    return fr;
}
int kb2_boulder_section_c(u8 *cr, char **argv, int argc, int first)
{
    u8 *link, *c, *best = 0, *pad; kb2_bs *s; int i, attack = 1; float bd, *cp;
    if (!cr || !(link = *(u8 *volatile *)(cr + 0xac)) || !(c = *(u8 *volatile *)link)) return 1;
    s = kb2_bs_get(cr);
    if (first) {
        s->attack = 1.0f; s->range = 1.0f;
        for (i = 0; i < argc; i++) {
            char *w;
            if ((w = GAMEL1B_stristr(argv[i], "boulder_range=")) != 0) s->range = kb2_atof(w + 14);
            else if ((w = GAMEL1B_stristr(argv[i], "attack_time=")) != 0) s->attack = kb2_atof(w + 12);
            else *(volatile float *)(cr + 0x164) = kb2_atof(argv[i]);   /* LSW1 cr+0x124 = 0x207980(inst, word) */
        }
    }
    pad = *(u8 *volatile *)(c + 0xbb0);              /* LSW1 *(c+0xec8)+0x61c */
    if (GAME_freeplay &&                             /* LSW1 DAT_00360788 */
        !GAMEL1B_char_has_cat(c, 0) && !GAMEL1B_char_has_cat(c, 1) && !GAMEL1B_char_has_cat(c, 7)) {   /* Jedi, JediBaddie, Blaster */
        attack = 0;
        s->t -= GAME_dt;
        if (s->t < 0.0f) { s->t = 0.5f; if (pad) *(volatile u32 *)(pad + 8) |= 0x1100; }   /* LSW1 |5 = CycleCharacter */
    }
    *(volatile u32 *)(c + 0xdcc) |= 4;              /* LSW1 +0xf00 |= 8 = KeepWeaponOut */
    bd = s->range * s->range; cp = (float *)(c + 0x90);
    for (i = 0; i < 3; i++) {
        float *b, dx, dy, dz, d2;
        if (!kb2_slot[i]) continue;
        b = (float *)(kb2_slot[i] + 0x30); dx = cp[0] - b[0]; dy = cp[1] - b[1]; dz = cp[2] - b[2];
        d2 = dx * dx + dy * dy + dz * dz;
        if (d2 < bd) { best = kb2_slot[i]; bd = d2; }
    }
    if (!best) {
        /* LSW1: X = *(*(aictx+0x1380)+4); 0x213088(*(X+0x8c), cr+0x124, cr, X+0x114, X+0xfc, 1). aictx+0x1380 is the
         * leader the AI update stores each frame (0x20b2d8, from DAT_0035f4f0 = first player-controlled character);
         * +4 of a character is its creature. PSP keeps both (0xdd2ac from 0x1b10ec with 0x25c0fc[0]) and its own
         * commands make the same call with the PSP creature offsets, e.g. MoveAwayFromPlayer 0xcf1e8:
         * 0xda018(*(X+0xf4), cr+0x164, cr, X+0x154, X+0x13c, mode). */
        u8 *ar = GAME_cur_area, *ctx = ar ? *(u8 *volatile *)(ar + 0x26c) : 0;
        u8 *lead = ctx ? *(u8 *volatile *)(ctx + 0x1380) : 0, *x = lead ? *(u8 *volatile *)(lead + 4) : 0;
        if (x) {
            bh_args a = BH_ARGS0; bh_ret r;
            a.f[0] = *(volatile float *)(x + 0xf4); a.f[1] = *(volatile float *)(cr + 0x164);
            a.i[0] = (u32)cr; a.i[1] = (u32)(x + 0x154); a.i[2] = (u32)(x + 0x13c); a.i[3] = 1;
            bh_call((void *)GAMEL1B_moveto, &a, &r);
        }
    } else {
        *(u8 *volatile *)(cr + 0x1c4) = best + 0x30;   /* LSW1 cr+0x18c target (EngageObject 0x2c0c68 = 0x1bd778) */
        if (attack && pad) *(volatile u32 *)(pad + 8) |= 0x80;
    }
    return 0;
}

/* ================================================================ rain splashes (LSW1 0x2448c0)
 * Paste into lsw1_setpiece.c. Callers (LSW1): Kamino_A frame 0x244b60 (first statement), Kamino_F frame 0x254e30
 * (only statement), Kamino_E record +0x1c 0x247140 (runs once per area (re)start from 0x2247d0, not per frame).
 * Each call: one random point in a 6x6x6 cube centred on 0, rotated by the camera yaw, moved to the players' average
 * position (cutscene: x/z of camera pos + camera row2 * 1.0, y NOT offset), ground probe +-5; if the floor surface
 * type is 0x18/0x19 and no ceiling was found, one ripple of the level's FORCEFIELD ripple type (level .txt
 * rippleeffects block, Kamino: texture "ripple") is added at ground y + 0.01, oriented to the floor normal.
 * See rain_notes.md for the decode and the evidence of every PSP address (rain_syms.txt). */
extern u32 GAMEL1R_rand16(void);                                   /* 0x10fdd8 = LSW1 0x240448 */
extern void GAMEL1R_roty(float *out, const float *in, u32 ang);    /* 0xacc4   = LSW1 0x10a138 */
extern s32 GAMEL1R_player_pos(float *out, u32 zero);               /* 0xff4d4  = LSW1 0x231868 */
extern char GAMEL1R_ground_fn[];                                   /* 0x13206c ~ LSW1 0x19dd60 (f12, a0..a2) */
extern u32 GAMEL1R_floor_type(void);                               /* 0x5ebc4  = LSW1 0x19e0c8 */
extern volatile float GAMEL1R_ceil_y;                              /* 0x25db1c = LSW1 0x49e90c */
extern float GAMEL1R_floor_normal[];                               /* 0x2efd10 = LSW1 0x49e8f0 */
extern char GAMEL1R_mtx_fn[];                                      /* 0x18feec = LSW1 0x298ef0 */
extern char GAMEL1R_ripple_fn[];                                   /* 0x1d7790 = LSW1 0x2d37f8 */
extern u8 *volatile GAMEL1R_ripple_pool;                           /* 0x25cbf8 = LSW1 0x369250 */
extern volatile u8 GAMEL1R_ripple_idx[];                           /* 0x25e24c = LSW1 0x575938 [0] WATER [1] FORCEFIELD */
extern volatile s32 GAMEL1R_cutscene;                              /* 0x25dec8 ~ LSW1 0x573e00 */
extern u8 GAMEL1R_camera[];                                        /* 0x36ed00 = LSW1 0x5475b0 */

#define L1R_SIZE   6.0f          /* LSW1 0x3608ec */
#define L1R_LIFT   0.01f         /* LSW1 0x3608f0 */
#define L1R_CAMFWD 1.0f          /* LSW1 0x3608f4 */
#define L1R_MISS   2000000.0f    /* ray "no hit" (0x49f42400) */
#define L1R_CAM_YAW  0x1fc       /* LSW1 cam +0x160 (u16 yaw, read as a word like LSW1; sin/cos mask 0xffff) */
#define L1R_CAM_ROW2 0xd8        /* LSW1 cam +0x60 (camera matrix row 2) */
#define L1R_CAM_POS  0xe8        /* LSW1 cam +0x70 (camera matrix row 3 = position) */

static const float l1r_zero[4] = { 0.0f, 0.0f, 0.0f, 0.0f };      /* LSW1 0x35fc30 (ripple drift vector) */
static float l1r_mtx[16] __attribute__((aligned(16)));

/* LSW1: -size*0.5 + (float)rand16 * (1/65535) * size */
static __attribute__((noinline)) float l1r_rnd(void)
{
    return -L1R_SIZE * 0.5f + (float)(s32)GAMEL1R_rand16() * 1.5259022e-05f * L1R_SIZE;
}
/* players' average position (y too), or in a cutscene camera pos + row2 * 1.0 (x/z only, as LSW1) */
static __attribute__((noinline)) void l1r_offset(float *p)
{
    float o[3];
    o[0] = o[1] = o[2] = 0.0f;                    /* LSW1 leaves it uninitialised when no player is active */
    if (GAMEL1R_cutscene == 0) {
        GAMEL1R_player_pos(o, 0);
        p[1] += o[1];
    } else {
        const volatile float *cp = (const volatile float *)(GAMEL1R_camera + L1R_CAM_POS);
        const volatile float *cf = (const volatile float *)(GAMEL1R_camera + L1R_CAM_ROW2);
        o[0] = cp[0] + cf[0] * L1R_CAMFWD;
        o[2] = cp[2] + cf[2] * L1R_CAMFWD;
    }
    p[0] += o[0];
    p[2] += o[2];
}
/* LSW1 0x19dd60(f12 0, f13 5.0, a0 p, a1 -1) -> PSP 0x13206c(f12 5.0, a0 0 (no char), a1 p, a2 -1) -> 0x5b0e0(0, 5, 5) */
static __attribute__((noinline)) float l1r_ground(float *p)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = 5.0f; a.i[0] = 0; a.i[1] = (u32)p; a.i[2] = 0xffffffffu;
    bh_call((void *)GAMEL1R_ground_fn, &a, &r);
    return r.f0;
}
/* LSW1 0x298ef0(mtx, 0x49e8f0, p, 0, 0): rotX(pitch) rotY(yaw) of the floor normal, translate p */
static __attribute__((noinline)) void l1r_matrix(float *p)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = (u32)l1r_mtx; a.i[1] = (u32)GAMEL1R_floor_normal; a.i[2] = (u32)p; a.i[3] = 0; a.i[4] = 0;
    bh_call((void *)GAMEL1R_mtx_fn, &a, &r);
}
/* LSW1 0x2d37f8(e[3] start_radius, e[4] end_radius, e[2] life, 0.0, pool, mtx, e[0] start rgba, e[1] end rgba,
 * 0xf, e[10] texture, 0x35fc30) -> PSP 0x1d7790 same order: f12..f15, a0..a3, t0..t2 */
static __attribute__((noinline)) void l1r_ripple(const volatile u32 *e)
{
    bh_args a = BH_ARGS0; bh_ret r;
    const volatile float *ef = (const volatile float *)e;
    a.f[0] = ef[3]; a.f[1] = ef[4]; a.f[2] = ef[2]; a.f[3] = 0.0f;
    a.i[0] = (u32)GAMEL1R_ripple_pool; a.i[1] = (u32)l1r_mtx; a.i[2] = e[0]; a.i[3] = e[1];
    a.i[4] = 0xf; a.i[5] = e[10]; a.i[6] = (u32)l1r_zero;
    bh_call((void *)GAMEL1R_ripple_fn, &a, &r);
}
/* ripple type table: LSW1 *(level+0x6f8) + idx*0x2c = PSP *(area+0x1134) + idx*0x2c (count area+0x1138).
 * Guard (not in LSW1): no table / index outside the table -> nothing (LSW1 would read garbage). */
static __attribute__((noinline)) void l1r_spawn(void)
{
    u8 *area = GAME_cur_area;
    u8 *tab;
    u32 idx;
    if (!area) return;
    tab = *(u8 *volatile *)(area + 0x1134);
    idx = GAMEL1R_ripple_idx[1];
    if (!tab || (s32)idx >= *(volatile s32 *)(area + 0x1138)) return;
    l1r_ripple((const volatile u32 *)(tab + idx * 0x2c));
}
void l1s_rain(void)
{
    float p[3], y;
    p[0] = l1r_rnd();
    p[1] = l1r_rnd();
    p[2] = l1r_rnd();
    GAMEL1R_roty(p, p, *(volatile u32 *)(GAMEL1R_camera + L1R_CAM_YAW));
    l1r_offset(p);
    y = l1r_ground(p);
    if (y == L1R_MISS) return;
    if (GAMEL1R_floor_type() - 0x18u >= 2u) return;           /* floor surface 0x18 / 0x19 only (-1 = none) */
    if (GAMEL1R_ceil_y != L1R_MISS) return;                   /* nothing overhead (LSW1 0x19e110 + 0x49e90c) */
    p[1] = y + L1R_LIFT;
    l1r_matrix(p);
    l1r_spawn();
}

/* ================================================================ scene-anim triggers (LSW1 u8 0x4aa4b0[] = PSP 0x2efe08[])
 * LSW1 0x1aa030 / 0x1bb198 run scene animations whose trigger index i has 0x4aa4b0[i] != 0 (cases 1/2/3: play while
 * set, start once, loop); PSP 0x77360 / 0x89440 do the same with 0x2efe08[i] (same case 1/2/3 code). Area code sets:
 * Kamino_C (244, frame 0x2451b0 end): [2] = turret01 done (+0x20 & 0x101), [1] = turret02 done.
 * Kamino_D (245, frame 0x245d28 end): [10] = switch_lever_01b done.
 * Kamino_E (246, record +0x1c 0x247140, once per area start): [1] = cutscene playing || level camera index == 30. */
static u8 *ktc_t1, *ktc_t2, *ktd_sw;
#define L1S_DONE(b) ((b) && (*(volatile u16 *)((u8 *)(b) + 0x20) & 0x101) != 0)
void l1s_244_start(u8 *area) { ktc_t1 = GAMEL1_special_find(area, "turret01", 0); ktc_t2 = GAMEL1_special_find(area, "turret02", 0); }
void l1s_244_frame(u8 *area)
{
    (void)area;
    GAMEL1S_scene_trig[2] = L1S_DONE(ktc_t1) ? 1 : 0;
    GAMEL1S_scene_trig[1] = L1S_DONE(ktc_t2) ? 1 : 0;
}
void l1s_245_start(u8 *area) { ktd_sw = GAMEL1_special_find(area, "switch_lever_01b", 0); }
void l1s_245_frame(u8 *area) { (void)area; GAMEL1S_scene_trig[10] = L1S_DONE(ktd_sw) ? 1 : 0; }
static void l1s_246_area_start(void)            /* LSW1 0x247140 minus the stream-ahead part (DAT_003662c0) */
{
    l1s_rain();
    GAMEL1S_scene_trig[1] = (GAMEL1R_cutscene != 0 || GAMEL1S_cam_index == 0x1e) ? 1 : 0;
}

/* ================================================================ Kamino_F (247; LSW1 58) frame 0x254e30: rain only */
void lsw1_a247_frame(u8 *area) { (void)area; l1s_rain(); }
/* LSW1 area (re)start switch 0x23ac70 (run by the reset 0x224ee4 on every load and restart; PSP: the record's _init):
 * Kamino_F resets its lift, 0x292860(0, "lift_up") */
extern void GAMEL1_obstacle_reset(u8 *area, u8 *obstacle, const char *name, s32 mode);   /* 0x187e10 */
void lsw1_a247_init(u8 *area) { GAMEL1_obstacle_reset(area, 0, "lift_up", 0); }

/* ================================================================ Negotiations_A (199) start 0x241808 tail
 * If cut 5 (ep1_failedneg_intro3; LSW1 cut table 0x36a0d0 stride 0x40, name ptr 0x3cf5a8 at 0x36a210) ran this level
 * (LSW1 0x54a4a5 != 0), its in-area instance (0x2ae8f0 by id) is snapped to its end: LSW1 0x173450 = PSP 0x46224
 * (same body: +0x90 = end time, +0x88 |= 0x1000, objects posed at the end). */
#define L1S_CUT_NEGA_I3 8u
void l1s_199_cut_start(u8 *area)
{
    u8 *rec = GAMEL1_cut_find(area, "ep1_failedneg_intro3");
    u8 *inst = rec ? *(u8 *volatile *)(rec + 4) : 0;
    if ((l1s_cuts_played & L1S_CUT_NEGA_I3) && inst) GAMEL1S_cut_snap(inst);
}
void l1s_199_cut_frame(u8 *area) { l1s_note_cut(area, "ep1_failedneg_intro3", L1S_CUT_NEGA_I3); }

/* ================================================================ Rescue_E (217; LSW1 20) left/middle/right nipple
 * LSW1 proximity-door update 0x293e18: in area index 0x14 (Rescue_E), for the gizmos left_nipple, middle_nipple,
 * right_nipple (found by 0x254430 = PSP 0x187a1c), the nearest-character distance is replaced by 1e6 (never in range,
 * so the door closes) when the camera is blending (0x547848 != 0 = PSP 0x25de98) or when another of the three already
 * came in range earlier in this frame's pass (list order). The PSP proximity update (0x18b1f4 case 3) gets each
 * candidate distance from 0xb274 at 0x18bbc8 / 0x18bc18 / 0x18bebc / 0x18bf5c (one argument is gizmo + 0x10, gizmo
 * radius +0x40, compared fVar <= radius); hooks_setpiece.txt redirects those four jal to l1s_prox_dist. */
static u8 *re_nip[3]; static u8 *re_claim; static s8 re_on;
void lsw1_a217_start(u8 *area)
{
    re_nip[0] = GAMEL1_gizmo_find(area, "left_nipple");
    re_nip[1] = GAMEL1_gizmo_find(area, "middle_nipple");
    re_nip[2] = GAMEL1_gizmo_find(area, "right_nipple");
    re_claim = 0; re_on = 1;
}
void lsw1_a217_frame(u8 *area) { (void)area; re_claim = 0; }     /* LSW1 bVar4 is per pass (= per frame) */
static u8 *re_which(const u8 *p)
{
    int i;
    for (i = 0; i < 3; i++) if (re_nip[i] && p == re_nip[i] + 0x10) return re_nip[i];
    return 0;
}
float l1s_prox_dist(const float *a, const float *b, float *out)
{
    float d = GAMEL1S_vdist(a, b, out);
    u8 *g, *area = GAME_cur_area;
    if (!re_on || !area || *(volatile s32 *)(area + 0x11c) != 217) return d;
    g = re_which((const u8 *)a);
    if (!g) g = re_which((const u8 *)b);
    if (!g) return d;
    if (GAMEL1S_cam_blend != 0 || (re_claim && re_claim != g)) return 1000000.0f;
    if (!(*(volatile u32 *)(g + 0x70) & 0x20000) && d <= *(volatile float *)(g + 0x40)) re_claim = g;
    return d;
}
int lsw1_obs_nocam(u8 *obs);                            /* lsw1_obsfx.c */
float l1s_cam_dist(const float *cam, const float *giz, float *out)   /* 0x18bbc8: the camera as a door opener */
{
    return lsw1_obs_nocam((u8 *)giz - 0x10) ? 100000000.0f : l1s_prox_dist(cam, giz, out);
}
/* A blow-up's `obj="...",obstacle_trigger` entry (hit blow-ups): LSW1 0x2b5df0 lets it be shot once its gadget has STARTED
 * (type 2, +0x23 != 0); the PSP test 0x188118 wants a gadget (kind +0x76 == 2) FINISHED (state +0x24 == 2). Rescue_E's dome
 * gadgets nipple_1..3 stay at state 1 once open, so its six roof_light blow-ups could never be shot out. LSW1 areas take
 * LSW1's rule for gadgets (state 1/3 = playing, 2 = finished); doors and the rest keep the PSP test.
 * hooks_setpiece.txt: jal 0x1aacac (the blow-up hit check, a0 = the linked gizmo). */
s32 l1s_blowup_gate(u8 *g)
{
    u8 *a = GAME_cur_area;
    if (g && a && *(volatile s32 *)(a + 0x11c) >= 197 && *(volatile u8 *)(g + 0x76) == 2)
        return *(volatile s32 *)(g + 0x24) != 0;
    return GAMEL1_obstacle_done(g);                        /* 0x188118, lsw1_area.h */
}

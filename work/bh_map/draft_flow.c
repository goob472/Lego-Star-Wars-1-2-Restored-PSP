/*
 * draft_flow.c  --  Bounty Hunter (BH) mission flow for the PSP build (BOOT.BIN)
 *
 * Piece "flow": level start / restart / end, the MissionMode / MissionWon script
 * variables, hub return spawn, spawn spline, and the small "BH gates" (music,
 * cutscenes, barriers, party AI script).
 *
 * ALL ADDRESSES ARE GHIDRA ADDRESSES of BOOT.BIN as loaded (module is relocatable;
 * file offset = Ghidra address + 0x74; gp = 0x00262868, derived from
 * iGpffff9abc == DAT_0025c324).  Plain C, no libc.  See spec_flow.md for the
 * hook sites (every HOOK_xxx below is called from a small asm trampoline that
 * displaces the original instructions, see "Hook table" in the spec).
 *
 * Nothing here has been compiled or run.
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;

/* ------------------------------------------------------------------------- */
/* Existing PSP globals (all verified in dump_psp / asm_psp)                  */
/* ------------------------------------------------------------------------- */
/* Shared "timed mode" flag. PS2 DAT_005f5518 == PSP DAT_0025c324 (gp-0x6544).
 * 0 none, 1 running, 2 finished ("target caught" for BH), 3 time out, 4 = set by
 * PSP 00125d3c when leaving to level 0xb0 while flag != 0.
 * PSP minikit mode ALSO uses it (setter 00110730), hence bh_state below.        */
#define PSP_MODE_FLAG   (*(volatile int*)0x0025c324)
/* "freeplay" flag, PS2 DAT_003eba40 (gp-0x6538) */
#define PSP_FREEPLAY    (*(volatile int*)0x0025c330)
/* PS2 DAT_003eba38 (gp-0x6540): a second mode flag; PSP 0010ac90 tests it */
#define PSP_MODE2       (*(volatile int*)0x0025c328)
/* "level id to go to next": PS2 DAT_003f122c, PSP DAT_0025c420 (gp-0x6448) */
#define PSP_NEXT_LEVEL  (*(volatile int*)0x0025c420)
/* current area/level struct pointer: PS2 PTR_DAT_003f1f94, PSP PTR_DAT_0025c4a0 (gp-0x63c8) */
#define PSP_CUR_AREA    (*(volatile u8**)0x0025c4a0)
#define AREA_LEVEL_ID(p)   (*(volatile int*)((p) + 0x11c))   /* same offset PS2/PSP */
#define AREA_TYPE(p)       (*(volatile int*)((p) + 0x120))   /* 0x1c == hub area    */
#define AREA_BH_START_SLOT0(p) (*(volatile int*)((p) + 0x114c)) /* PS2 +0x1154 */
#define AREA_BH_START_SLOT1(p) (*(volatile int*)((p) + 0x1150)) /* PS2 +0x1158 */
#define AREA_SCENE(p)      (*(volatile int*)((p) + 0x144))   /* spline set, same on PS2 */
#define AREA_SEGS(p)       (*(volatile u8**)((p) + 0x1c0))   /* door/barrier segments (stride 0xa0) */
#define AREA_NSEGS(p)      (*(volatile int*)((p) + 0x1c4))

/* "name of the start spline to use" buffer: PS2 0x3f1ea8, PSP 0x002531dc (written by
 * FUN_000050ac(&DAT_002531dc, name) in 0012d9c0) */
#define PSP_START_SPLINE_NAME  ((char*)0x002531dc)

/* results struct (PS2 0x3f2898, PSP 0x253a90).  PSP bytes: +0xa7 = DAT_00253b37 = copy of
 * the shared flag (minikit mode gate), +0xa8 = DAT_00253b38 = PS2 DAT_003f2940 "BH flag
 * copy" (dead on PSP: 001475cc stores constant 0, 00147288/00148900 already test it). */
#define RES_BH_COPY     (*(volatile u8*)0x00253b38)
#define RES_FLAG_COPY   (*(volatile u8*)0x00253b37)

/* ------------------------------------------------------------------------- */
/* Existing PSP functions                                                     */
/* ------------------------------------------------------------------------- */
/* minikit mode start: sets flag=1, zeroes timer (001d8c54(0,&DAT_00384668)), 0010ffe0(0).
 * == PS2 FUN_0036dea8 minus the mission record. Called with no args. */
#define psp_start_timed_mode   ((void(*)(void))0x00110730)
/* flag = param, plays results state (000c2738(0x17,..)), "MK-Panel" if param==3 */
#define psp_set_timed_state    ((void(*)(int))0x00110764)
/* PS2 FUN_00282aa8: find door/barrier segment record by name, 0 if none.  (level_ptr, name) */
#define psp_find_door          ((int(*)(int,const char*))0x0011f710)
/* strcpy-like: FUN_000050ac(dst, src) (PS2 FUN_00109dc0) */
#define psp_strcpy             ((int(*)(char*,const char*))0x000050ac)
/* spline lookup by name: FUN_00016890(scene, name) -> short* (first short = point count) */
#define psp_find_spline        ((short*(*)(int,const char*))0x00016890)

/* ------------------------------------------------------------------------- */
/* NEW state.  Needs 12 zero-initialised bytes in a data cave (address TBD by the  */
/* patch-layout helper; do NOT assume anything about it).  Zero init == "off".     */
/* ------------------------------------------------------------------------- */
typedef struct {
    int mode;      /* 1 while a BH mission is the active timed mode, else 0                */
    int mission;   /* 0..9 index into the table below (valid while mode==1, kept for restart) */
    int ret;       /* hub return marker: 0 = none, else mission index + 1  (PS2 DAT_003f2af0, -1 == none) */
} bh_state_t;
extern volatile bh_state_t bh_state;       /* TODO: place in cave */

/* New rodata (cave): */
extern const char str_bounty_start[];      /* "bounty_start"  (PS2 0x453038)  */
extern const char str_mission_door[];      /* "mission_door"  (PS2 0x45a720)  */
extern const char str_Mission[];           /* "Mission"       (PS2 0x455bf8)  optional, see spec */

/* ------------------------------------------------------------------------- */
/* BH mission level table. PS2 0x3f8470 (10 x 0x18) offset +2 = level id.        */
/* Level ids are IDENTICAL on PSP: verified by following the name pointer at       */
/* level-table(+8) in both binaries (PS2 0x3ebdcc stride 0x78, PSP 0x24c160        */
/* stride 0x80): BlockadeRunner_B=3, Tatooine_B=12, MosEisley_D=23,                */
/* DeathStarRescue_C=34, HothEscape_C=79, EndorBattle_A=144, CloudCityEscape_A=105,*/
/* CloudCityEscape_C=107, MosEisley_B=21, HothEscape_A=77.                         */
/* ------------------------------------------------------------------------- */
static const short bh_level_id[10] = { 3, 12, 23, 34, 79, 144, 105, 107, 21, 77 };
/* PS2 record +0 (hunter/target char id; NOT checked against the PSP char table;
 * other helper): 3,51,11,18,206,5,7,30,23,28.  Time limit +0x10 = 180 s (all). */

/* ------------------------------------------------------------------------- */
/* 1. "Is a BH mission running" -- replaces the PS2 test `DAT_005f5518 != 0`    */
/* ------------------------------------------------------------------------- */
static inline int bh_active(void)
{
    /* flag != 0 covers states 1,2,3,4 exactly like PS2 (!=0); bh_state.mode
     * separates it from PSP minikit mode, which uses the same flag. */
    return PSP_MODE_FLAG != 0 && bh_state.mode != 0;
}

/* ------------------------------------------------------------------------- */
/* 2. Script variable getters  (HOOK_G1 / HOOK_G2)                              */
/*    Script var table entry = { name*, getter, setter }, 12 bytes.            */
/*    MissionMode: name 0x2366e4, entry at 0x255ac0, getter ptr at 0x255ac4    */
/*    MissionWon : name 0x2366f0, entry at 0x255acc, getter ptr at 0x255ad0    */
/*    PSP getters 0x1b83c0 / 0x1b83c8 are stubs `jr ra ; mtc1 zero,f0`.        */
/*    PS2 getters (0x3313d8 / 0x331400):                                       */
/*      MissionMode = (DAT_005f5518 != 0) ? 1.0 : 0.0                          */
/*      MissionWon  = (DAT_005f5518 == 2) ? 1.0 : 0.0                          */
/*    The engine compares the float result with the number in the script       */
/*    (`MissionMode == 1`), result returned in f0 (O32 float return).          */
/* ------------------------------------------------------------------------- */
float HOOK_G1_MissionMode(void)
{
    return bh_active() ? 1.0f : 0.0f;
}

float HOOK_G2_MissionWon(void)
{
    return (bh_active() && PSP_MODE_FLAG == 2) ? 1.0f : 0.0f;
}

/* ------------------------------------------------------------------------- */
/* 3. Start.  Replaces PS2 FUN_0036dea8(idx).  Called by the BH menu helper and */
/*    by the restart hook.                                                     */
/* ------------------------------------------------------------------------- */
void bh_start(int idx)
{
    /* psp_start_timed_mode() is hooked (HOOK_S0) to clear bh_state.mode, so set
     * our state AFTER calling it. */
    psp_start_timed_mode();          /* flag=1, timer reset, 0010ffe0(0) */
    bh_state.mission = idx;
    bh_state.mode    = 1;
    bh_state.ret     = 0;
}

/* menu helper convenience: PS2 FUN_0036d110 does FUN_0036dea8(sel);
 * DAT_003f122c = rec[+2];  (and DAT_003eba44=0, DAT_003eba40=0 = freeplay off) */
void bh_start_and_go(int idx)
{
    bh_start(idx);
    PSP_FREEPLAY = 0;                               /* PS2 DAT_003eba40 = 0 */
    PSP_NEXT_LEVEL = bh_level_id[idx];              /* PS2 DAT_003f122c = rec+2 */
    /* DAT_003eba44 = 0 has no PSP twin identified */
}

/* HOOK_S0: entry of 00110730 (minikit start). Displaced instrs: `addiu sp,sp,-0x20`, `li a0,1`. */
void HOOK_S0_clear_bh_on_minikit_start(void)
{
    bh_state.mode = 0;
}

/* ------------------------------------------------------------------------- */
/* 4. Restart.  PS2 FUN_002a6e20 branch:                                         */
/*      if (DAT_003f2940 != 0) { FUN_0036dea8(rec[+0x12]); DAT_003f122c = rec[+2]; } */
/*    PSP 00147288 calls psp_start_timed_mode() at 0x00147364 when b37 != 0.      */
/*    HOOK_R1 replaces that `jal 0x00110730`; a0 on entry = (int)DAT_00253b84     */
/*    (delay slot `lb a0,0xf4(s1)` is kept).  Runs after the PSP code has just    */
/*    done iGpffff9bb8 = FUN_00127178(level-of-area).                             */
/* ------------------------------------------------------------------------- */
void HOOK_R1_restart(int area_index)
{
    (void)area_index;
    if (RES_BH_COPY != 0 && bh_state.mode != 0) {
        /* restart the same mission.  PS2 passes rec[+0x12] (all zero in the
         * image, see spec "open questions"); we keep our own index. */
        bh_start(bh_state.mission);
        PSP_NEXT_LEVEL = bh_level_id[bh_state.mission];   /* a chapter area can hold two mission levels */
    } else {
        psp_start_timed_mode();                           /* original minikit behaviour */
    }
}

/* HOOK_R2: results struct.  001475cc at 0x00147714 stores `sb zero,0xa8(s4)`.
 * PS2 0029d4d8: DAT_003f2940 = (char)DAT_005f5518 (the STATE value, 002a3390 tests ==2).
 * Return value is stored to 0x00253b38 (s4 + 0xa8). */
u8 HOOK_R2_results_bh_copy(void)
{
    return bh_active() ? (u8)PSP_MODE_FLAG : 0;
}

/* ------------------------------------------------------------------------- */
/* 5. Hub return.                                                                */
/*    HOOK_H1 (at 0x0010acec, end of FUN_0010ac90(param_1), s0 == param_1).       */
/*    PS2 00262a98 / 00261c48:                                                    */
/*      if ((3eba38==0 || type==0x1c) && flag!=0 && rec!=0 && param==0xb0 && type!=0x1c)  */
/*          DAT_003f2af0 = rec[+0x12];                                            */
/* ------------------------------------------------------------------------- */
void HOOK_H1_hub_select(int param_1)
{
    if (PSP_MODE2 == 0 /* 0x25c328 = PS2 DAT_003eba38 */ &&
        bh_active() && param_1 == 0xb0 &&
        AREA_TYPE(PSP_CUR_AREA) != 0x1c)
        bh_state.ret = bh_state.mission + 1;
}

/* HOOK_H2 (0x0012dd00 in 0012d9c0, level_ptr == s6).  Returns 1 if the start
 * spline name was set (caller then jumps to 0x0012dd84).
 * PS2 0027c468: if (DAT_003f2aec == -1 && DAT_003f2af0 != -1) {
 *     lVar9 = FUN_00282aa8(param_1, "mission_door"); if (lVar9) strcpy(0x3f1ea8, lVar9); } */
int HOOK_H2_hub_spawn(int level_ptr)
{
    int rec;
    if (bh_state.ret == 0)
        return 0;
    rec = psp_find_door(level_ptr, str_mission_door);
    if (rec != 0)
        psp_strcpy(PSP_START_SPLINE_NAME, (const char*)rec);   /* record starts with its name, as for "door_custard" */
    return 1;   /* PS2 jumps to the common tail whether or not rec was found */
}

/* HOOK_H3 (0x0012de84): PS2 0027c468 tail: if (type==0x1c) DAT_003f2af0 = -1. */
void HOOK_H3_hub_clear(int area_type)
{
    if (area_type == 0x1c)
        bh_state.ret = 0;
}

/* ------------------------------------------------------------------------- */
/* 6. Spawn spline override. PS2 00264c98 -> PSP 001109f0.                        */
/*    HOOK_P1 at the epilogue 0x00110b30 (s0 == param_1).                         */
/*    PS2 did it inside the loop for the matching table entry (slot 0 == "start");*/
/*    PSP table entry 0 (UNK_0024ab78) is {base=0(default +0x144), "start", min 2,*/
/*    max 0, level -1, area -1}, so doing it once after the loop is equivalent.   */
/*    Only EndorBattle_A (mission 6) has a "bounty_start" spline (psc and gsc);   */
/*    for the other 9 levels this is a no-op.                                     */
/* ------------------------------------------------------------------------- */
void HOOK_P1_bounty_start(int param_1)
{
    short *spl;
    int scene;
    if (!bh_active())
        return;
    scene = AREA_SCENE(param_1);
    if (scene == 0)
        return;
    spl = psp_find_spline(scene, str_bounty_start);
    if (spl != 0 && *spl > 1) {                 /* PS2: 1 < *(short*)spline (point count) */
        AREA_BH_START_SLOT0(param_1) = (int)spl;
        AREA_BH_START_SLOT1(param_1) = 0;
    }
}

/* ------------------------------------------------------------------------- */
/* 7. Small gates (PS2 `DAT_005f5518 != 0` -> bh_active())                        */
/* ------------------------------------------------------------------------- */

/* HOOK_M1  FUN_00128d14 (PS2 00281910, music).  At 0x00128d94 the original loads
 * a0 = iGpffff9bb8 (DAT_0025c420) then li s5,-1, then `bne a0,s5,exit`.
 * PS2 condition has `&& DAT_005f5518 == 0`; so return a0 != -1 when BH. */
int HOOK_M1_music_a0(void)
{
    return bh_active() ? 0 : PSP_NEXT_LEVEL;
}

/* HOOK_C1  FUN_001a0e98 (PS2 0030bb40, cutscenes).  PS2: `|| DAT_005f5518 != 0 -> return 0`.
 * Returns nonzero => caller returns 0 (jump to 0x001a0f60). */
int HOOK_C1_no_cutscenes(void)
{
    return bh_active();
}

/* HOOK_B1  FUN_0012debc (PS2 0027d908, door/barrier segments).
 * PS2: segment is only active `if (DAT_005f5518 == 0 || seg.level == current level)`.
 * seg = s1 (record), seg+0x80 = short level tag (PS2 +0x1c of iVar4=seg+100). Return nonzero => skip. */
int HOOK_B1_skip_segment(const u8 *seg)
{
    if (!bh_active())
        return 0;
    return (int)*(const short*)(seg + 0x80) != AREA_LEVEL_ID(PSP_CUR_AREA);
}

/* HOOK_A1/A2  FUN_001149cc (PS2 00265120, per-player AI script name).
 * PS2: if (freeplay==0) { if (BH) name="Mission" (then party / GeneralParty) else weapon names }
 *      else name="Freeplay" ...;  and later the "InActive" bit is only cleared if (!freeplay && !BH).
 * Neither a "Mission" nor (in the 10 levels) a "Freeplay" script exists, so treating
 * BH like freeplay yields party -> GeneralParty, exactly what PS2 gets.
 * Returns the value to use where the PSP loads DAT_0025c330 (gp-0x6538) at 0x00114d68 / 0x00114f18. */
int HOOK_A1_freeplay_or_bh(void)
{
    return PSP_FREEPLAY != 0 || bh_active();
}

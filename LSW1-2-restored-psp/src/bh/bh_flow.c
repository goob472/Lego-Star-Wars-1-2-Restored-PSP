/* bh_flow.c - Bounty Hunter mission flow (PSP): MissionMode/MissionWon script getters, restart,
 * hub return spawn, bounty_start spawn spline, and the small gates (music, cutscenes, barriers,
 * party-AI script). Port of work\bh_map\draft_flow.c / spec_flow.md. See NOTES at the end. */
#include "bh.h"

/* ---- game symbols owned by this module (addresses in game_syms_flow.txt) ---- */
extern volatile s32 GAME_bh_flag;              /* shared flag, declared in game.h too (same name/address) */
void GAME_bh_flag_start(void);                 /* game.h: 0x00110730 */
extern volatile s32 GAME_next_level;           /* DAT_0025c420 next level id (PS2 DAT_003f122c)         */
extern volatile s32 GAME_freeplay;             /* DAT_0025c330 freeplay (PS2 DAT_003eba40)              */
extern volatile s32 GAME_mode2;                /* DAT_0025c328 (PS2 DAT_003eba38)                       */
extern u8 *volatile GAME_cur_area;             /* PTR_DAT_0025c4a0 current area/level struct            */
extern volatile s32 GAME_start_door_id;        /* DAT_0025c89c (PS2 DAT_003f2aec), -1 = none            */
extern char GAME_start_spline_name[];          /* 0x002531dc name of the start spline to use            */
extern volatile u8 GAME_res_bh_copy;           /* DAT_00253b38 results struct +0xa8 (PS2 DAT_003f2940)  */
u8 *GAME_find_door(u8 *level, const char *name);   /* 0x0011f710 PS2 FUN_00282aa8                       */
char *GAME_strcpy(char *dst, const char *src);     /* 0x000050ac                                        */
short *GAME_find_spline(u32 scene, const char *name); /* 0x00016890 first short = point count           */

#define AREA_LEVEL_ID(p) (*(volatile s32 *)((p) + 0x11c))
#define AREA_TYPE(p)     (*(volatile s32 *)((p) + 0x120))
#define AREA_SCENE(p)    (*(volatile u32 *)((p) + 0x144))
#define AREA_SLOT0(p)    (*(volatile u32 *)((p) + 0x114c))
#define AREA_SLOT1(p)    (*(volatile u32 *)((p) + 0x1150))
#define AREA_HUB_TYPE    0x1c
#define HUB_LEVEL        0xb0

/* hub-return marker: 1 = the player left a BH mission towards the hub (PS2 DAT_003f2af0 != -1) */
static volatile s32 flow_ret;

/* ---------------------------------------------------------------- script getters (word hooks) */
/* Return float in $f0. (float)int avoids a rodata constant. */
float flow_get_MissionMode(void) { return (float)bh_on(); }
float flow_get_MissionWon(void)  { return (float)(bh_flag_state() == 2); }

/* ---------------------------------------------------------------- start helper (menu convenience) */
void bh_start_and_go(int idx)
{
    if (idx < 0 || idx >= BH_COUNT) return;
    bh_start(idx);
    GAME_freeplay = 0;                         /* PS2 DAT_003eba40 = 0 */
    GAME_next_level = bh_table[idx].level;     /* PS2 DAT_003f122c = rec[+2] */
}

/* ---------------------------------------------------------------- restart: wrap at 0x00147364 (jal 0x00110730) */
void flow_restart_pre(u32 *regs)
{
    if (GAME_res_bh_copy != 0 && bh_mode && bh_index >= 0 && bh_index < BH_COUNT) {
        int idx = bh_index;
        bh_start(idx);                                  /* flag = 1, timer reset, bh state kept */
        GAME_next_level = bh_table[idx].level;          /* a chapter area can hold two mission levels */
        regs[W_SKIP] = 1;                               /* instead of the stock start */
    }                                                   /* else: the original minikit/challenge retry runs */
}

/* results struct +0xa8 = flag state when BH (PS2 003f2940 = (char)flag). hook at 0x00147720
 * (displaced: sb a0,0xa7(s4) ; sb zero,0xa2(s4)); s4 is not in regs, so write through the symbol. */
void flow_results_copy(u32 *regs)
{
    (void)regs;
    GAME_res_bh_copy = bh_on() ? (u8)GAME_bh_flag : 0;
}

/* ---------------------------------------------------------------- hub return */
/* hook at 0x0010acec in 0010ac90(param_1); param_1 was just stored in GAME_next_level. */
void flow_hub_select(u32 *regs)
{
    (void)regs;
    if (!bh_mode) return;
    if ((GAME_bh_flag != 0 || GAME_res_bh_copy != 0) && GAME_mode2 == 0 &&
        GAME_next_level == HUB_LEVEL && GAME_cur_area && AREA_TYPE(GAME_cur_area) != AREA_HUB_TYPE)
        flow_ret = 1;
}

/* wrap at 0x0012dd84 (jal 0x00125a44, no args) in 0012d9c0 (level setup): PRE, just before the start spline name is consumed. */
void flow_start_spline_apply_pre(u32 *regs)
{
    (void)regs;
    if (flow_ret && GAME_start_door_id == -1 && GAME_cur_area) {
        u8 *rec = GAME_find_door(GAME_cur_area, "mission_door");
        if (rec) GAME_strcpy(GAME_start_spline_name, (const char *)rec);  /* record starts with its name */
    }
}

/* hook at 0x0012de8c (end of 0012d9c0): a0 = area type in both paths of the beql at 0x12de84. */
void flow_hub_clear(u32 *regs)
{
    if (regs[4] == AREA_HUB_TYPE) {
        flow_ret = 0;
        bh_clear();
    }
}

/* ---------------------------------------------------------------- bounty_start spawn spline */
/* wrap at 0x0012f420 (jal 001109f0(area), a0 = s1). Only EndorBattle_A (mission 6) has a bounty_start spline.
 * PRE remembers the argument (the callee clobbers a0), POST runs after the stock setup. */
static u8 *flow_ss_area;
void flow_start_splines_pre(u32 *regs) { flow_ss_area = (u8 *)regs[W_A0]; }
void flow_start_splines_post(u32 *regs)
{
    u8 *area = flow_ss_area;
    (void)regs;
    if (bh_on() && area) {
        u32 scene = AREA_SCENE(area);
        if (scene) {
            short *spl = GAME_find_spline(scene, "bounty_start");
            if (spl && *spl > 1) {
                AREA_SLOT0(area) = (u32)spl;
                AREA_SLOT1(area) = 0;
            }
        }
    }
}

/* ---------------------------------------------------------------- music */
/* hook at 0x00128d80 in 00128d14: displaced `lw a0,0x130(a0)` ; `lbu a0,0x2e(a0)`, followed by
 * `andi a0,a0,8 ; bne a0,zero,exit`. In BH point a0 at a fake area whose +0x130 -> bytes with
 * [0x2e] = 8, so the existing exit (no music change) is taken (PS2: `&& flag == 0`). */
static u8 flow_fake_bytes[0x40];
static u8 *volatile flow_fake_ptr;
void flow_music_gate(u32 *regs)
{
    if (!bh_on()) return;
    flow_fake_bytes[0x2e] = 8;
    flow_fake_ptr = flow_fake_bytes;
    regs[4] = (u32)&flow_fake_ptr - 0x130;
}

/* ---------------------------------------------------------------- cutscenes */
/* wrap at 0x0012f360 (jal 001a0e98(a0, a1)): return 0 (no cutscene) in BH (PS2 0030bb40). */
void flow_cutscene_gate_pre(u32 *regs)
{
    if (bh_on()) { regs[W_V0] = 0; regs[W_SKIP] = 1; }
}

/* ---------------------------------------------------------------- barriers / door segments */
/* Segment record (stride 0xa0, 0x80 = s16 level tag, 0x83 bit 4 = skip). hook at 0x0012dfec
 * (displaced `lbu a1,0x83(s1) ; andi a1,a1,4`). s1 (the segment) is not in regs[], so a tiny asm
 * shim passes $s17 as the 2nd argument. In BH, segments whose tag != current level get bit 4 set
 * (so the stock code skips them); we remember them and clear the bit again outside BH. */
#define FLOW_MARKS 64
static u8 *flow_marks[FLOW_MARKS];
static s32 flow_nmarks;
static s32 flow_mark_level;

void flow_seg_hook_c(u32 *regs, u8 *seg)
{
    int i;
    s32 level;
    (void)regs;
    if (!seg || !GAME_cur_area) return;
    level = AREA_LEVEL_ID(GAME_cur_area);
    if (flow_nmarks && flow_mark_level != level) flow_nmarks = 0;    /* other level: data was rebuilt */
    if (bh_on()) {
        if (*(volatile s16 *)(seg + 0x80) != level && !(seg[0x83] & 4) && flow_nmarks < FLOW_MARKS) {
            seg[0x83] |= 4;
            flow_marks[flow_nmarks++] = seg;
            flow_mark_level = level;
        }
    } else {
        for (i = 0; i < flow_nmarks; i++) {
            if (flow_marks[i] == seg) {
                seg[0x83] &= (u8)~4;
                flow_marks[i] = flow_marks[--flow_nmarks];
                break;
            }
        }
    }
}
__asm__(
    ".pushsection .text.flow_seg_hook,\"ax\",@progbits\n"
    ".p2align 2\n"
    ".set push\n"
    ".set noreorder\n"
    ".globl flow_seg_hook\n"
    ".type flow_seg_hook,@function\n"
    "flow_seg_hook:\n"
    "  j flow_seg_hook_c\n"
    "  move $5,$17\n"
    ".size flow_seg_hook,.-flow_seg_hook\n"
    ".set pop\n"
    ".popsection\n");
void flow_seg_hook(u32 *regs);

/* ---------------------------------------------------------------- party AI script ("Mission" -> party) */
/* 001149cc reads freeplay at 0x114d68 and 0x114f18 only. In BH it must behave like freeplay there
 * (no weapon-name scripts, no InActive clear). We force freeplay=1 after each per-player call to
 * 000f8cd0 (which also reads it) and restore it before the next call and at the end. */
static volatile s32 flow_fp_forced;

static void flow_fp_restore(void)
{
    if (flow_fp_forced) { GAME_freeplay = 0; flow_fp_forced = 0; }
}

/* wrap at 0x00114d5c (jal 0x000f8cd0): PRE restores freeplay, POST forces it again. */
void flow_player_ai_init_pre(u32 *regs)  { (void)regs; flow_fp_restore(); }
void flow_player_ai_init_post(u32 *regs)
{
    (void)regs;
    if (bh_on() && GAME_freeplay == 0) { GAME_freeplay = 1; flow_fp_forced = 1; }
}

/* wrap at 0x000f632c (jal 0x001149cc; the caller passes f12 = 1.0 and more in a0..): POST restores freeplay. */
void flow_party_ai_init_post(u32 *regs) { (void)regs; flow_fp_restore(); }

/* NOTES
 * Hooks (count 13): see hooks_flow.txt. Dropped: draft S0 (00110730 entry, owned by coexist HK1).
 * Needs from coexist: HK1 at 0x00110730 must honour bh_keep_next (bh_start sets it) so BH state survives
 *   GAME_bh_flag_start; Challenge starts clear bh_mode (flow does not clear it any more).
 * Overlap notes for lower-priority modules (they must drop these):
 *   winlose H4 (getters at 001b83c0/c8; we repoint the table words 00255ac4/00255ad0 instead) and
 *   H6 (jal 0x00147364: we own it, flow_restart calls bh_start(bh_index) or the stock start);
 *   gates G05 (0010acec), G09a (00114d64/00114f18), G10 (00128d94), G11 (001a0ef8), G12 (0012e0d8);
 *   menu/hud: none known. Different window addresses were chosen because `hook` cannot redirect flow
 *   and s-registers are not in regs[]: music uses a fake-pointer trick on 00128d80, cutscenes/AI/spline/hub
 *   spawn use jal wrappers, barriers use an asm shim (flow_seg_hook) that forwards $s1.
 * Assumptions: (1) hook trampoline leaves $s0-$s7 intact before calling the handler (flow_seg_hook reads
 *   $17); (2) GAME_cur_area == the level struct passed to 0012d9c0/001109f0 (true for the 0010cf98 call);
 *   (3) 0x83 bit 4 of a segment = "skip" and is rebuilt on level load; the PS2 term was
 *   `flag==0 || seg.level==current level` (spec 0.2); (4) bounty_start exists only in EndorBattle_A.
 * The "mission_door" lookup runs before 00125a44 consumes the name; if not found the stock choice stays.
 * Restart relies on GAME_res_bh_copy (b38) being non-zero, set by flow_results_copy on the results path.
 * Open: the freeplay forcing in 001149cc also affects callees of 0xc9314/0x20cf60/0xcba2c (unchecked).
 * bh_clear() is called when the hub area finishes loading (flow_hub_clear). */

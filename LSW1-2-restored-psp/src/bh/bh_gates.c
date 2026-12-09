/* bh_gates.c - BH "gate" patches (spec_gates.md G01-G20), ported to C hook handlers.
 * Only the gates nobody of higher priority owns are kept (see NOTES).
 * Hook trampolines call the handler BEFORE running the displaced instructions, so handlers
 * change registers that the displaced code does not overwrite (or change its base register).
 */
#include "bh.h"
#include "game.h"
#include "bh_chars.h"

/* ---- game symbols of this module (addresses in game_syms_gates.txt) ---- */
extern const char *GAME_text_table[];                         /* 0x0036ef68 text id -> char*          */
void GAME_text_copy(char *dst, const char *src);              /* 0x000055d4 PS2 text copy (dst,src)  */
extern volatile u16 GAME_char_list_C[];                       /* 0x00388218 resident list {id,flag}   */
extern volatile s32 GAME_char_list_C_n;                       /* 0x0025e050 list C count              */

#define R_A0 4
#define R_S1 17
#define R_S2 18
#define R_S3 19
#define R_S4 20
#define R_S5 21
#define R_S7 23
#define R_SP 29

/* ---- G02: 000f9918 (PS2 0024abd0) spawn/place character: return 0 in BH ----
 * Hook at 000f991c (entry; a0 = param_1 tested by `beq a0,zero,000f9bb0` at 000f993c). */
void bh_g02_spawn_gate(u32 *regs)
{
    if (bh_on())
        regs[R_A0] = 0;
}

/* ---- G03: 000fab04 (PS2 0024c0c8) level character slot init: skip in BH ----
 * Hook at 000fab10; a0 -> s5 (000fab38) -> `beq s5,zero,000fad48` exits. */
void bh_g03_slots_gate(u32 *regs)
{
    if (bh_on())
        regs[R_A0] = 0;
}

/* ---- G06a: list D (PS2 DAT_005bcf50) = hunter pool + target + resident list C ---- */
#define BH_D_CAP 0x30
static u16 bh_list_D[BH_D_CAP * 2 + 2];

static void d_add(int *n, u16 id)
{
    if (*n < BH_D_CAP) {
        bh_list_D[*n * 2]     = id;
        bh_list_D[*n * 2 + 1] = 1;
        (*n)++;
    }
}

static void build_list_D(void)
{
    int n = 0, i;
    for (i = 0; i < bh_pool_n && i < BH_POOL_MAX; i++)
        d_add(&n, bh_pool[i]);
    d_add(&n, (u16)bh_mission->target_char);
    for (i = 0; i < GAME_char_list_C_n; i++)
        d_add(&n, GAME_char_list_C[i * 2]);
    bh_list_D[n * 2]     = 0xffff;
    bh_list_D[n * 2 + 1] = 0;
}

/* Wraps both `jal 00127a84(a0 = level, a1 = &list1, a2 = &list2)` (00127cbc, 00127ce8) in 00127ae8.  PRE remembers the
 * arguments (the callee clobbers a0/a1/a2), POST replaces both lists by D. */
static s32 g06_level;
static u32 *g06_list1, *g06_list2;
void bh_g06_list_wrap_pre(u32 *regs)
{
    g06_level = (s32)regs[W_A0];
    g06_list1 = (u32 *)regs[W_A1];
    g06_list2 = (u32 *)regs[W_A2];
}
void bh_g06_list_wrap_post(u32 *regs)
{
    (void)regs;
    if (bh_on() && bh_mission && g06_level != 0x1c) {
        build_list_D();
        *g06_list1 = (u32)bh_list_D;
        *g06_list2 = (u32)bh_list_D;
    }
}

/* ---- G06b: 00127ae8 character-reload path (iGpffffb674 != 0): 2nd list := 1st list.
 * Integrator move: hook at 00127d68 (`lw a0,0x24(sp) ; sw a0,-0x63ec(gp)`), reached only when list2 (sp+0x24) != 0,
 * after both paths joined. The handler runs before the displaced lw, so rewriting the stack slot is enough.
 * (The spec's site 00127c94 is an addiu with a LO16 relocation: inject.py cannot displace it.) In the wrap path
 * both slots already hold D, so the copy is a no-op there. */
void bh_g06b_reload_list(u32 *regs)
{
    if (bh_on() && bh_mission) {
        volatile u32 *sp = (volatile u32 *)regs[R_SP];
        sp[9] = sp[8];                 /* *(sp+0x24) = *(sp+0x20) */
    }
}

/* ---- G15a: 00158e10 (PS2 002b1938) title text. Hook at 00159048 (`add.s f12,f12,f20; c.lt.s`).
 * s2,s3,s4,s5 = line pointers/counters of the level-title block, s7 = description text id, s1 = -1.
 * No FPU register is touched here (000055d4 is integer only), so f12 loaded at 00159044 stays valid. */
void bh_g15a_title(u32 *regs)
{
    const bh_record *m = bh_mission;
    s32 idx;
    const char *src;

    if (!bh_on() || !m)
        return;
    regs[R_S2] = 0;
    regs[R_S3] = 0;
    regs[R_S4] = 0;
    regs[R_S5] = 0;
    regs[R_S7] = (u32)(s32)m->desc_txt;
    idx = m->name_txt;
    if (idx != -1) {
        src = GAME_text_table[idx];
        if (src) {
            char *dst = (char *)(regs[R_SP] + 0x70);
            regs[R_S5] = (u32)dst;
            GAME_text_copy(dst, src);
        }
    }
}

/* ---- G15b: 00158e10 description line cap = 3 in BH. Hook at 0015942c (`li s0,0 ; mtc1 zero,f20`). */
void bh_g15b_lines(u32 *regs)
{
    if (bh_on() && bh_mission)
        regs[R_S5] = 3;
}

/* NOTES
 * Kept (7 hook lines): G02 (000f991c), G03 (000fab10), G06a (jal x2), G06b (00127d68, moved by integrator), G15a, G15b.
 * G02/G03 are moved from the spec addresses (000f9960/000fab08, whose displaced loads overwrite the
 * register the handler would edit) to the entry points chosen by spec_chars (000f991c/000fab10); chars
 * already dropped its own hooks there. a0 = 0 triggers the existing early-exit branches.
 * G06b is done by editing a0 before the displaced `addiu a0,a0,-0x7eb0` (list2 := list1).
 * G17 (0019d660, bh_post_lists) NOT hooked: chars' loader hook (0019d378) already fills list A from
 *   bh_pool (count forced to 8, P2 duplicate included); list D is built here lazily inside the G06a wrapper
 *   (pool, target char, residents from list C = same order as PS2); the wrapper runs after the loader.
 *   Needs bh_pool/bh_pool_n from bh_chars.c (bh_chars.h). Assumes list C already holds the residents.
 * G04 dropped: only sets PS2 DAT_005ca0a8 whose sole consumer has no PSP twin.
 * Dropped, owned by higher priority:
 *   coexist: G01 (001d3fbc=HK9), G07 (001d2134=HK10), G08 (001d3998=HK8), G18 (00144200=HK6), G19 (001d8ec0=HK4).
 *   flow:    G05/G13 (0010acec=H1), G09a (00114d64=A1), G09b (00114f18=A2), G10 (00128d94=M1),
 *            G11 (001a0ef8=C1), G12 (0012e0d8, same function; flow B1 0012e100 skips segments).
 *   winlose: G14 (0015c2d0=H5 "Victory"), G16 (0013c298=H1 win check), G20 (000f58e0 clear: winlose H8/coexist).
 * Needs from flow: G05 hub-return select, G09 freeplay-or-BH AI script, G10 music, G11 cutscenes, G12/B1 segments.
 * Needs from winlose: G14 "Victory" preload (add-by-name FUN_0015a3cc("Victory"@0x00231c8c, s5, s4) then redo chain),
 *   G16 win check, G20 optional (bh_on() needs the flag, so a stale marker is harmless).
 * Needs from coexist: G01/G07/G08 pickup gates, G18/G19 timer limit.
 * Absorbed from lower priority: hud P5 (title at 0012ec9c; hud already dropped it), chars 00127ab8/00127ad8/000f991c/000fab10.
 * Open: G15a assumes s2..s5/s7/s1 register map read from asm (medium confidence); G06 treats mission==0 as off;
 *   G06b only changes list2 (list1 stays the freeplay list as in the spec); 0x0036ef68 table is filled at runtime.
 *   In G15a the original stack buffer sp+0x70 is used as in the spec (regs[sp] must be the sp at hook entry).
 */

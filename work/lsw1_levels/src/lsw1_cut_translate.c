/* LSW1 cutscene keyword `translate` (cut .txt table 0x369eec entry 4, handler 0x2ab718: static cut record +0x3c |= 8).
 *
 * LSW1 cut start 0x2adf00(cut id), slot = (s8)area[0x58c + id] = the area's cut slot (area+0x5ec + slot*0x18):
 *     rot = (s16)record[+0xa]                       ("rotate=" 0x2ab928: deg * 65536 / 360)
 *     if (rot != 0)                        origin = rotY(rot)                                  (0x10c0b0, 0x1773e8)
 *     else if (id == 0x1e || id == 0x1f)   origin = podrace table per area                     (lsw1_pod.c)
 *     else if (id == 0x3a)                 origin = gunship table per area                     (lsw1_vehicle.c)
 *     else if (record[+0x3c] & 8)          origin = identity, translation (0, slot*100 + 1000, 0)
 *                                          (0x177388: inst+0x84 |= 0x80, 0x10bf68(inst+0x18, v), centre 0x1778c0)
 * i.e. each `translate` cut of an area is moved up to its own height (1000, 1100, ...) so it plays clear of the level.
 *
 * LSW2 PSP parses `translate` (table 0x2554a0, handler 0x19f050: rec+0x48 |= 4) and copies the bit to 0x25e25c in
 * 0x19e348, but nothing reads either (0x25e25c is only cleared at 0x1a0894), and its cut start 0x19e498 has no
 * placement block: the keyword is dead on PSP. This hook gives it LSW1's meaning in LSW1 areas (ids >= 197).
 * NO shipped LSW1 cut uses `translate` (no .txt has it, no static record 0x36a0d0.. has flag 8), so this is dormant
 * with the original data; it exists so the keyword behaves as in LSW1 if a cut .txt ever carries it.
 *
 * Hook (hooks_cut_sfx.txt): PRE wrap of both `jal 0x19e498` sites (0x19e888 queued start, 0x19eb48). a0 = cut record
 * (area+0x8a8 + slot*0x100; +4 instance, +0x48 flags). 0x19e498 -> 0x4ba8c keeps inst+0x88 bit 0x80 and inst+0x18.
 * The rotate / podrace / gunship origins are set by their own area code every frame and so still win, as in LSW1. */
#include "bh.h"
#include "lsw1_area.h"

extern void GAMEP_cut_centre(u8 *inst, float *m);            /* 0x4b1c0 = LSW1 0x1778c0 (game_syms_pod.txt) */

#define L1_FIRST_AREA 197
#define CUT_RECS(a)   ((u8 *)(a) + 0x8a8)                     /* 0x100 each; count at area+0x10a8 (0x19e498 loop) */
#define CUT_COUNT(a)  (*(volatile s32 *)((u8 *)(a) + 0x10a8))

void l1cut_translate_pre(u32 *regs)
{
    u8 *rec = (u8 *)regs[4], *area = GAME_cur_area, *in;
    volatile float *m;
    s32 slot; int i;
    if (!rec || !area || *(volatile s32 *)(area + 0x11c) < L1_FIRST_AREA) return;
    if (!(*(volatile u32 *)(rec + 0x48) & 4)) return;                       /* PSP `translate` bit (0x19f050) */
    in = *(u8 *volatile *)(rec + 4);
    if (!in) return;                                                        /* 0x19e498 returns 0 without an instance */
    if (rec < CUT_RECS(area)) return;
    slot = (s32)(rec - CUT_RECS(area)) >> 8;
    if (slot >= CUT_COUNT(area) || CUT_RECS(area) + slot * 0x100 != rec) return;
    m = (volatile float *)(in + 0x18);
    for (i = 0; i < 16; i++) m[i] = 0.0f;                                   /* LSW1 0x10bf68: identity + translation */
    m[0] = m[5] = m[10] = m[15] = 1.0f;
    m[13] = (float)slot * 100.0f + 1000.0f;
    *(volatile u32 *)(in + 0x88) |= 0x80;
    GAMEP_cut_centre(in, (float *)(in + 0x18));
}

/* #108 cut character animation length. A cut character that plays its own animation slot (control-track channels 7..10:
 * slot, blend, speed, start frame) loops it in 0x19f848 (LSW1 0x2abcf8): time += dt*60*speed, then wraps at the
 * animation's length read as the float at +0 (0x19ff54 current, 0x19fe1c blend target). LSW1's version-2 animations
 * start with a float frame count; LSW2's ANI4/ANI5 start with the magic, read as 12.89 frames, so a 26-frame clone walk
 * wrapped half-way (ep2_kamino_clonearmy; also ep1_failedneg_intro2a). LSW2's own cuts use no slots. LSW1 areas: the
 * length the engine's own accessor 0x24838 gives (ANI4/ANI5: u16 +0xa + u16 +0xe frames). Hooks at 0x19fe20 / 0x19ff58
 * (displaced `c.le.s f12,f13 ; nop`) set f13 before the compare and the wrap/clamp that use it. */
static float l1cut_anim_frames(const u8 *a)
{
    u32 w = *(const u32 *)a;
    if (w == 0x414e4934u || w == 0x414e4935u) return (float)*(const u16 *)(a + 0xa) + (float)*(const u16 *)(a + 0xe);
    return *(const float *)a;
}
static void l1cut_set_len(u32 *regs, const u8 *a)
{
    union { float f; u32 u; } v;
    u8 *area = GAME_cur_area;
    if (!a || !area || *(volatile s32 *)(area + 0x11c) < L1_FIRST_AREA) return;
    v.f = l1cut_anim_frames(a);
    regs[34 + 13] = v.u;
}
void l1cut_animlen_next(u32 *regs) { l1cut_set_len(regs, (const u8 *)regs[17]); }   /* s1 (0x19fe1c) */
void l1cut_animlen_cur(u32 *regs)  { l1cut_set_len(regs, (const u8 *)regs[21]); }   /* s5 (0x19ff54) */

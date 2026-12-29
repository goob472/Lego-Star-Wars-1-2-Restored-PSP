/* lsw1_arrive.c - when GoToLocator and GoToOrigin count as arrived in LSW1's levels and the Diner (#129).
 * GoToLocator, LSW1 (0x206988): squared distance to the locator < range^2, or < 0.05 (0.224 away) when the script gives no
 * goal range. PSP (0xd3a34-0xd3a8c): < (0.1 + range + the frame's step)^2, so only 0.1 without one. L1Maul_B's floor at MAUL6
 * is 0.105 above the locator and the distance is in 3D: Maul stood there and never went on to his jump.
 * Here a walk within LSW1's distance counts as at the locator; the PSP's own test stays as well.
 * GoToOrigin, LSW1 (0x205e88-0x205ea0): the distance on the ground plan (0x10a7f0) < range, whatever the height. PSP
 * (0xd1244-0xd12b0): in 3D unless the script says xz_rangecheck, which no LSW1 script does; so an origin more than about 0.3
 * above or below the floor was never reached. Here LSW1's test counts too.
 * Where the walker is: the PSP moves a character away from the camera in full only every few frames (0x13a7f8-0x13a94c); in
 * between it is drawn ahead along its velocity, and 0x13a990-0x13a9bc puts it back at its real place (+0xf54) before the next
 * full step. The AI (0x1b10ec) runs right after that, but these tests measure from the position in the AI packet (+0x130), which
 * is still the one drawn ahead: Maul, really 0.16 from MAUL6, was measured at 0.48, turned round and paced there for ever.
 * LSW1 moves every character every frame. LSW1's tests here take x and z from the character itself (packet +0xac, +0x6c); the
 * height stays the packet's (+0x134), which both games take at the feet.
 * Characters a script sends on a big jump (BigJumpToLocator: Maul, the Jedi, Dooku, Palpatine, Grievous, the party in Retake_E/G) are moved in full every
 * frame from then on, as in LSW1: +0xdd4 bit 2, which only the update rate reads (0x13a82c) and an LSW2 script command sets.
 * Moved every few frames only, Maul missed his way between the platforms when the camera was far away.
 * The rate (0x13a7f8-0x13a930): the players' party always, the characters a level spawns (+0x208 bit 10) every tenth frame while they are not
 * drawn, near or far (+0x298 0), else by distance, as their kind has it (+0xc0, +0xd0). Those on a zip line, in a jump or on a path
 * that asks for one of these are moved in full every frame here (l1ar_rate, #207): a zip line lets go within 0.1 of its end (PSP 0x1796f0-0x17971c, LSW1 0x275dcc-0x275dec), and a
 * tenth-frame step is 0.33 there. The third Wookiee of Kashyyyk_A rode past the end and back for ever, so the five pads were never all taken. */
#include "bh.h"

#define W_A0 4
#define W_S0 16
#define W_S1 17
#define W_S2 18
#define W_S3 19
#define W_F0 34
#define CTX_JUMP 0                                       /* +0xd7d: in the air (0x13aa98) */
#define CTX_ZIP 0x11                                     /* on a zip line (0x1796b8) */
#define LINK_MOVES 0x105fu                               /* what a path asks for (0x1c27cc): JUMP 1, DBLJUMP 2, R2D2GLIDE 4, ZIPUP 8, USEHATCH 0x10, HOVERTUBE 0x40, BIGJUMP 0x1000 */
#define LINK_NOT 0x40000000u                             /* the path's action is left out (0x1b2e20-0x1b2e28) */
extern u8 *volatile GAME_cur_area;
int lsw1_flow_is_lsw1(int lvl);                          /* lsw1_flow.c */
int fr_on(void);                                         /* work/diner/src/fr_mode.c: area 59 is the Diner */
volatile u32 l1ar_count;                                 /* test: walks ended by LSW1's test, 0.1 or more away by the PSP's measure */
volatile u32 l1ar_off;                                   /* test: 1 = the PSP's behaviour alone */

static int l1ar_on(void)
{
    u8 *area = GAME_cur_area;
    if (l1ar_off || !area) return 0;
    return lsw1_flow_is_lsw1(*(volatile s32 *)(area + 0x120)) || (*(volatile s32 *)(area + 0x11c) == 59 && fr_on());
}
void l1ar_post(u32 *regs)                                /* after 0xd3a34 / 0xd3a60: f0 = squared distance; s0 = the locator's place,
                                                          * s2 = the command (+0x68 bit 1: ground plan only), s3 = the walker's AI packet */
{
    const u8 *ai = (const u8 *)regs[W_S3], *c = *(const u8 *const *)(ai + 0xac);
    const float *o = (const float *)regs[W_S0], *me = (const float *)(c + 0x6c);
    float r = *(const float *)(ai + 0x164), x, y, z, d;
    union { u32 u; float f; } was;
    if (!l1ar_on() || !c) return;
    x = o[0] - me[0]; y = *((const u8 *)regs[W_S2] + 0x68) & 2 ? 0.0f : o[1] - *(const float *)(ai + 0x134); z = o[2] - me[2];
    d = x * x + y * y + z * z;
    if (!(d < (r != 0.0f ? r * r : 0.05f))) return;
    was.u = regs[W_F0];
    if (was.f >= 0.01f) l1ar_count++;
    regs[W_F0] = 0;
}
void l1ar_origin_post(u32 *regs)                         /* after 0xd1284: f0 = squared 3D distance; s1 = the origin, s2 = the AI packet */
{
    const u8 *ai = (const u8 *)regs[W_S2], *c = *(const u8 *const *)(ai + 0xac);
    const float *o = (const float *)regs[W_S1], *me = (const float *)(c + 0x6c);
    float r = *(const float *)(ai + 0x164), x, z;
    if (!l1ar_on() || !c) return;
    x = o[0] - me[0]; z = o[2] - me[2];
    if (x * x + z * z < r * r) regs[W_F0] = 0;
}
void l1ar_bigjump_pre(u32 *regs)                         /* before 0x1bc260 (BigJumpToLocator starts its jump): a0 = the character */
{
    if (l1ar_on()) *(volatile u32 *)(regs[W_A0] + 0xdd4) |= 4;
}
volatile u32 l1ar_rate_off;                              /* test: 1 = every few frames, as the PSP */
void l1ar_rate(u32 *regs)                                /* 0x13a958: s0 = a character, s1 = he is moved in full every so many frames */
{
    u8 *c = (u8 *)regs[W_S0]; const u32 *link; u32 f; s8 ctx = *(volatile s8 *)(c + 0xd7d);
    if (regs[W_S1] <= 1 || l1ar_rate_off || !l1ar_on()) return;
    if (ctx != CTX_ZIP && ctx != CTX_JUMP) {
        link = *(const u32 *const *)(c + 0x3f8);         /* AI packet +0x140: the path he is on, +0x144: which way; +0, +4 = what it asks for */
        f = link ? link[*(volatile u8 *)(c + 0x3fc) != 0] : 0;
        if (!(f & LINK_MOVES) || (f & LINK_NOT)) return;
    }
    regs[W_S1] = 1;
    *(volatile u32 *)(c + 0xdd4) |= 2;                   /* "every frame", as 0x13a940 does */
}

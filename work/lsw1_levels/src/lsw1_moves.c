/* lsw1_moves.c - LSW1's movement values, "behaves as" numbers for LSW1's own character entries, and Yoda's hovering.
 *
 * 1. Character record +0xf64 (four unused bytes at the end of the 0xf68 byte record) = the number the character behaves as:
 *    an LSW1 copy (ids 304..) counts as the LSW2 character it was made from. Written wherever the engine writes the number
 *    (+0xf22); tools/post_baseid.py makes the engine's tests for fixed numbers read it (Grievous, bodyguard, Jar Jar, Maul ...).
 * 2. Movement values (LSW1 chars\*.txt against LSW2's): the copies always have LSW1's; LSW2's own entries, used by the Story
 *    parts of LSW1's levels, have them while an LSW1 level or the Diner runs and LSW2's everywhere else. All files are read
 *    once at boot, so the loaded values are changed at area start when the side changes.
 * 3. Yoda: in LSW1 jump makes him hover (fast), jump again ends it, jump while rising jumps; on foot he walks with his stick.
 *    LSW2 still has the routine 0x1764ec (LSW1 0x2799d0) with Yoda's number in it but never calls it for him. */
#include "chars_lsw1_gen.h"
typedef unsigned char u8; typedef signed char s8; typedef short s16; typedef unsigned short u16; typedef unsigned int u32; typedef int s32;
#define C8(c, o)  (*(volatile u8 *)((c) + (o)))
#define CS8(c, o) (*(volatile s8 *)((c) + (o)))
#define C16(c, o) (*(volatile s16 *)((c) + (o)))
#define CU16(c, o) (*(volatile u16 *)((c) + (o)))
#define C32(c, o) (*(volatile u32 *)((c) + (o)))
#define CF(c, o)  (*(volatile float *)((c) + (o)))
enum { W_A0 = 4, W_A1 = 5, W_A2 = 6, W_S0 = 16, W_S1 = 17, W_S4 = 20, W_T0 = 8, W_F12 = 34 + 12, W_SKIP = 67 };

extern u8 *volatile GAMEM_chardb;                       /* 0x25bec8: +0x20 table, 0x48 bytes per character */
extern void GAMEM_hover(u8 *c, int jump, int attack);   /* 0x1764ec */
extern int  GAMEM_anim(u8 *anim, int action, int a, int b);   /* 0xe2434: is the action playing */
extern void GAMEM_jump_sound(u8 *c, int which);         /* 0x1599f4 */
extern void GAMEM_sfx(const char *name, u8 *pos);       /* 0x9c9fc */

u32 lsw1_moves_on;                                      /* 1 in LSW1's levels and the Diner (also read by lsw1_moves_thunks.S) */

/* ---------------------------------------------------------------- 1. numbers */
static int base_of(int id)
{
    int i;
    if (id >= LSW1_CHARS_FIRST) for (i = 0; lsw1_copy_map[i][0] >= 0; i++) if (lsw1_copy_map[i][1] == id) return lsw1_copy_map[i][0];
    return id;
}
void lsw1_id_spawn(u32 *regs) { C16((u8 *)regs[W_S4], 0xf64) = base_of((s16)regs[W_S0]); }   /* 0xfa824: sh s0,0xf22(s4) */
void lsw1_id_change(u32 *regs) { C16((u8 *)regs[W_S0], 0xf64) = base_of((s16)regs[W_S1]); }  /* 0x100c50: sh s1,0xf22(s0) */
void lsw1_id_none(u32 *regs) { C16((u8 *)regs[W_A1], 0xf64) = -1; }                          /* 0xf6e0c, 0xf6e34: player slots */

/* ---------------------------------------------------------------- 2. values */
enum { P_TIPTOE = 8, P_WALK = 0xc, P_RUN = 0x10, P_GRAV = 0x18, P_GRAV2 = 0x1c, P_GRAV3 = 0x20, P_JUMP = 0x28, P_JUMP2 = 0x34,
       P_DOUBLE = 0x50, P_HOVER = 0x54, P_JUMPMOVE = 0x90, D_RADIUS = 0x100 | 0x2c, D_MAXY = 0x100 | 0x34 };
typedef struct { s16 id, at; float lsw1, lsw2; } val;
static const val vals[] = {
    { 94, P_GRAV, -7.0f, -6.0f }, { 94, P_JUMP, 2.4f, 2.3f }, { 94, P_JUMP2, 4.0f, 3.0f }, { 94, P_DOUBLE, 3.2f, 2.3f },     /* Jar Jar */
    { 5, P_WALK, 0.902f, 0.744f }, { 5, P_RUN, 1.66f, 0.8f }, { 5, P_JUMPMOVE, 1.0f, 1.2f },                                 /* Yoda */
    { 11, P_WALK, 0.4f, 0.5f }, { 67, P_WALK, 0.4f, 0.5f },                                                                  /* Chewbacca, Wookiee */
    { 95, P_TIPTOE, 0.3f, 0.225f }, { 95, P_WALK, 0.3f, 0.225f },                                                            /* PK droid */
    { 90, P_TIPTOE, 0.1f, 0.2f }, { 90, P_WALK, 0.6f, 0.4f }, { 90, P_RUN, 2.0f, 1.5f }, { 90, P_HOVER, 0.338f, 2.0f },      /* Geonosian */
    { 54, P_RUN, 1.6f, 1.2f }, { 54, P_HOVER, 0.338f, 2.0f },                                                                /* Jango Fett */
    { 59, P_GRAV, -7.0f, -6.0f }, { 59, P_JUMP, 4.0f, 3.0f }, { 59, P_JUMP2, 4.0f, 3.0f }, { 59, P_DOUBLE, 3.2f, 2.3f },     /* bodyguard */
    { 59, D_RADIUS, 0.17f, 0.1f }, { 59, D_MAXY, 0.5f, 0.42f },
    { 55, P_JUMP, 2.8f, 2.3f }, { 55, P_JUMP2, 3.6f, 3.0f }, { 55, P_DOUBLE, 2.4f, 2.3f },                                   /* Grievous */
    { 58, P_JUMP, 2.1f, 2.3f },                                                                                              /* Mace Windu, Episode III */
    { 15, P_TIPTOE, 0.23f, 0 }, { 15, P_RUN, 1.0f, 0 }, { 15, P_JUMP, 2.1f, 0 },            /* LSW1's extras: only the copies (lsw2 = 0) */
    { 8, P_TIPTOE, 0.1359f, 0 }, { 8, P_JUMP, 2.1f, 0 },
    { 18, P_TIPTOE, 0.135867f, 0 }, { 18, P_WALK, 0.5f, 0 }, { 18, P_JUMP, 2.1f, 0 }, { 18, P_JUMP2, 3.0f, 0 },
};
#define NVALS ((int)(sizeof vals / sizeof vals[0]))

static u8 *params_of(int id) { u8 *db = GAMEM_chardb; return db ? *(u8 *volatile *)((u8 *)C32(db, 0x20) + id * 0x48 + 0x20) : 0; }

/* what LSW2's loader works out from gravity and jump speed (0x196590): time in the air and height, for both jumps */
static __attribute__((noinline)) void derive(u8 *p, int v0, int out)
{
    float g = CF(p, P_GRAV), v = CF(p, v0), t = 0.0f;
    if (g != 0.0f && v != 0.0f) t = -v / g;
    CF(p, out) = t * 2.0f; CF(p, out + 4) = v * t + g * 0.5f * t * t;
}
static __attribute__((noinline)) void put(int id, const val *v, int lsw1)
{
    u8 *p = params_of(id); float x = lsw1 ? v->lsw1 : v->lsw2;
    if ((u32)p < 0x08800000) return;
    if (v->at & 0x100) { CF((u8 *)C32(GAMEM_chardb, 0x20) + id * 0x48, v->at & 0xff) = x; return; }
    CF(p, v->at) = x;
    if (v->at == P_GRAV) CF(p, P_GRAV2) = CF(p, P_GRAV3) = x;
    if (v->at == P_GRAV || v->at == P_JUMP || v->at == P_JUMP2) { derive(p, P_JUMP, 0x2c); derive(p, P_JUMP2, 0x38); }
}
static int copy_of(int id)
{
    int i;
    for (i = 0; lsw1_copy_map[i][0] >= 0; i++) if (lsw1_copy_map[i][0] == id) return lsw1_copy_map[i][1];
    return -1;
}
/* gun sounds LSW1's program plays for two vehicles whose entries are LSW2's (character record +0xe6 = sfx_shoot): the gunship
 * (LSW1 number 0x39, 0x23cda0) and the yellow Episode III starfighter (0x283800, the space battle) */
extern int GAMEO_sfx_id(const char *name);
static void own_sound(int id, int at, const char *name)            /* at: 0xe0 destroyed, 0xe6 gun */
{
    u8 *p = params_of(id);
    if ((u32)p >= 0x08800000) C16(p, at) = (s16)(name ? GAMEO_sfx_id(name) : -1);
}
static u8 copies_done;
void lsw1_moves_side(int lsw1)                          /* area start (lsw1_flow.c) */
{
    int i, k;
    if (!copies_done) {
        for (i = 0; i < NVALS; i++) if ((k = copy_of(vals[i].id)) >= 0) put(k, &vals[i], 1);
        copies_done = 1; lsw1_moves_on = 0;
    }
    if (lsw1 == (int)lsw1_moves_on) return;
    for (i = 0; i < NVALS; i++) if (vals[i].lsw2 != 0.0f) put(vals[i].id, &vals[i], lsw1);
    own_sound(209, 0xe0, lsw1 ? "GC_GunshipDeath" : 0);             /* LSW1 0x26d0e8 */
    own_sound(209, 0xe6, lsw1 ? "GC_GunshipBlasterFire" : 0); own_sound(216, 0xe6, lsw1 ? "Dog_JediStFighterGun" : 0);
    lsw1_moves_on = lsw1;
}

/* ---------------------------------------------------------------- 3. Yoda */
/* PSP fields (LSW1's in brackets): 0xd7d state (7db), 0xd69 hover (7c7), 0xd42 action (79c), 0xd65 (7ba), 0xd64 (7b9),
 * 0xc64 lightsabre out 0..1 (6b4), 0xd6a 1 = drawing it, 2 = putting it away (7c8), 0x7c vertical speed (78), 0x291 on the ground */
static int yoda(u8 *c) { return lsw1_moves_on && C16(c, 0xf64) == 5; }
static int sabre_out(u8 *c) { return C8(c, 0xd6a) == 1 || (C32(c, 0xc64) != 0 && C8(c, 0xd6a) != 2); }
static int hover_mode(u8 *c)                            /* LSW1 0x288f00: the hover routine instead of the normal jump */
{
    int st = CS8(c, 0xd7d);
    return (st == 0 && C16(c, 0xd42) == 0x4b) || st == 0x1a || st == 0x14 || st == 6 || !sabre_out(c);
}
static __attribute__((noinline)) void leap(u8 *c, u32 speed_bits)     /* LSW1 0x279e10: a jump out of the hover */
{
    C8(c, 0xd69) = 0; C8(c, 0xd7d) = 0; C8(c, 0xd65) = 0; C8(c, 0xd64) = 2;
    C32(c, 0xc4c) = 0; C32(c, 0xc44) = 0; C32(c, 0x7c) = speed_bits;
    C32(c, 0xd54) = (C32(c, 0xd54) & ~0x1000u) | 0xa0000000u;
    CU16(c, 0xd58) &= ~1; C16(c, 0xd42) = -1;
    GAMEM_jump_sound(c, 1);
}
#define F_2_0 0x40000000u   /* LSW1 0x369120 */
#define F_3_1 0x40466666u   /* LSW1 0x36911c */
/* wrap 0x185ef4 (jal 0x16ea4c, the jump routine of the Jedi update 0x185ce8): a0 char, a1 jump pressed, t0 attack pressed */
void lsw1_yoda_jump(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0]; int jump = regs[W_A1] != 0, st;
    if (!yoda(c) || !hover_mode(c)) return;
    regs[W_SKIP] = 1; st = CS8(c, 0xd7d);
    if (jump && st == 0 && !C8(c, 0x291) && !(C32(c, 0xd54) & 0x80000000u) && C16(c, 0xd42) == 0x4b && CF(c, 0x7c) > -1.25f) { leap(c, F_2_0); return; }
    if (jump && st == 0x14 && !C8(c, 0x45) && CF(c, 8) < 18.0f && GAMEM_anim(c + 8, 0x4a, 1, 0)) { leap(c, F_3_1); return; }
    GAMEM_hover(c, jump && st != 7, regs[W_T0] != 0);
}
/* wrap 0x185db4 (jal 0x16d71c, gravity; f12 = hover height): LSW1 0x369200 */
void lsw1_yoda_height(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0];
    if (yoda(c) && (C8(c, 0xd69) == 1 || (CS8(c, 0xd7d) == 0x14 && GAMEM_anim(c + 8, 0x4a, 1, 0)))) regs[W_F12] = 0x3e333333;   /* 0.175 */
}
void lsw1_fx_yoda(u8 *c);                                /* lsw1_fx.c: the dust under him */
/* wrap 0x186534 (jal 0x16cc34 at the end of the Jedi's choice of animation 0x186264), LSW1 0x289320.
 * Actions: hoverup 0x4a, hoverdown 0x4b, land4 0x4c, fly 0x25 = LSW1 "hoverforward", idle2 0xf = "hover",
 * extra_idle 0x7c = "hoveruseforce" (only Grievous uses the extra_ ones) */
void lsw1_yoda_anim(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0]; int st, a;
    if (!yoda(c)) return;
    st = CS8(c, 0xd7d);
    if (C8(c, 0xd69) == 1) {
        if (st == -1) C16(c, 0x4e) = CF((u8 *)C32(c, 0xbb0), 0x28) > 0.0f ? 0x25 : 0xf;
        else if (st == 0x1c || st == 0x1e || st == 0x13 || st == 8) C16(c, 0x4e) = 0x7c;
    } else if (st == 0x14) C16(c, 0x4e) = 0x4a;
    a = C16(c, 0x4e);
    if (!C8(c, 0x29a) && (a == 0xf || a == 0x4a || a == 0x7c || a == 0x25)) { GAMEM_sfx("Yoda_HoverLp", c + 0x90); lsw1_fx_yoda(c); }
}
/* wraps 0xe6d50 / 0x1dd3c (jal 0x1d724, the blend of two animations: a1 / a2 sampled at f12 / f13 by 0x1a530, f14 weight).
 * 0x1d724 picks its decoder by the FIRST animation's version word only (0x414e4934 = LSW2's own .an3 -> 0x1d5f4, else the
 * converted LSW1 layout) and reads the second one the same way. Yoda is the one character with both kinds (LSW2's Yoda +
 * LSW1's hover animations, lsw1_chars_install.yoda_hover): hover-land blended with his LSW2 idle read the idle's absent
 * stream (+0x14 = 0) -> NULL read at 0x1da78 (seen: Kashyyyk_A, jump to end the hover, emulator crash). Two kinds: the first
 * animation for both, i.e. one switch of pose instead of a blend over those few frames. */
#define AN3_LSW2 0x414e4934u
void lsw1_anim_mix(u32 *regs)
{
    u32 *a = (u32 *)regs[W_A1], *b = (u32 *)regs[W_A2];
    if (!a || !b || a == b) return;
    if ((*a == AN3_LSW2) != (*b == AN3_LSW2)) { regs[W_A2] = regs[W_A1]; regs[34 + 13] = regs[34 + 12]; }
}
/* wrap 0x185d5c (jal 0x16d3b0, start of the frame): it ends every hover unless the character is an astromech; LSW1 0x270a98 leaves Yoda's */
static u8 kept, *kept_c;
void lsw1_yoda_start(u32 *regs) { u8 *c = (u8 *)regs[W_A0]; kept_c = c; kept = yoda(c) ? C8(c, 0xd69) : 0; }
void lsw1_yoda_started(u32 *regs) { (void)regs; if (kept) C8(kept_c, 0xd69) = kept; }
/* wrap 0x176670 (jal 0x16457c, the end of a hover): LSW1 plays Yoda's own sound */
void lsw1_yoda_out(u32 *regs) { u8 *c = (u8 *)regs[W_A0]; if (yoda(c) && !regs[W_A1]) GAMEM_sfx("Yoda_OutHover", c + 0x90); }

/* ------------------------------------------------------------------------------------------------ stick tilt (issue #25) */
/* How far a player tilts the stick decides tiptoe / walk / run (0x102650: < 0.2 still, < 0.5 tiptoe, < 0.8 walk, else run)
 * and, for characters of type flag 0x20, the speed itself. The engine takes the tilt as the larger axis, max(|x|, |z|),
 * as LSW1 does (0x22b868), and rotates (0, 0, tilt) onto the stick's direction (jal 0xacc4 at 0x102d98). That was made for
 * the PS2 pad, whose square gate reaches (1, 1) on a diagonal: a full diagonal runs. The PSP stick's gate is round, so a
 * full diagonal is about (0.71, 0.71), read as 0.71: walk, for every character (#25, worst for the slow walkers such as
 * TC-14 at 0.5). Here the tilt is the stick's distance from the centre, at most 1: the same as LSW1 on the PS2 at full
 * tilt in every direction, the same as before along an axis and for the D-pad (its diagonal is (1, 1)). Only the human
 * player path reaches this call (the AI's speed is set before it).
 * wrap 0x102d98 (pre): a0 = sp+0x10, the stick (x at +0, z at +8); a1 = sp+0x1c, the vector (0, 0, tilt) to rotate. */
void lsw1_stick_tilt_pre(u32 *regs)
{
    volatile float *st = (volatile float *)regs[W_A0], *v = (volatile float *)regs[W_A1];
    float x = st[0], z = st[2], t = x * x + z * z;
    if (t >= 1.0f) t = 1.0f;
    else __asm__("sqrt.s %0, %1" : "=f"(t) : "f"(t));    /* the FPU's own square root (no libm here) */
    if (t > v[2]) v[2] = t;
}

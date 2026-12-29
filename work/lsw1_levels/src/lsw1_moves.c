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
#include "chars_lsw1.h"
#include "bh_abi.h"
typedef unsigned char u8; typedef signed char s8; typedef short s16; typedef unsigned short u16; typedef unsigned int u32; typedef int s32;
#define C8(c, o)  (*(volatile u8 *)((c) + (o)))
#define CS8(c, o) (*(volatile s8 *)((c) + (o)))
#define C16(c, o) (*(volatile s16 *)((c) + (o)))
#define CU16(c, o) (*(volatile u16 *)((c) + (o)))
#define C32(c, o) (*(volatile u32 *)((c) + (o)))
#define CF(c, o)  (*(volatile float *)((c) + (o)))
enum { W_A0 = 4, W_A1 = 5, W_A2 = 6, W_S0 = 16, W_S1 = 17, W_S3 = 19, W_S4 = 20, W_T0 = 8, W_F12 = 34 + 12, W_SKIP = 67 };
#ifndef W_A3
#define W_A3 7                                  /* register indices of a wrap (work/bh_src/bh.h) */
#define W_T1 9
#define W_T2 10
#define W_T3 11
#endif

extern u8 *volatile GAME_cur_area;                      /* the area running, +0x11c its number */
extern u8 *volatile GAMEM_chardb;                       /* 0x25bec8: +0x20 table, 0x48 bytes per character */
extern void GAMEM_hover(u8 *c, int jump, int attack);   /* 0x1764ec */
extern int  GAMEM_anim(u8 *anim, int action, int a, int b);   /* 0xe2434: is the action playing */
extern void GAMEM_anim_set(u8 *anim, int action);       /* 0xe2074 = LSW1 0x200928 (a leaf): start over with this action */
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
/* LSW1 has no boarding. Of the characters its levels place, only the clone walker (13: Kashyyyk_B and Kashyyyk_D) has an
 * LSW2 entry with can_take_over (parameters +0x9c & 0x40, set at 0x193558); that entry names no ride_locator, so the rider
 * hung at the walker's full height, above the clone who drives it (#165) */
#define CLONEWALKER 13
#define P_FLAGS2 0x9c
#define CAN_TAKE_OVER 0x40u
static void boarding(int id, int on)
{
    u8 *p = params_of(id);
    if ((u32)p >= 0x08800000) C32(p, P_FLAGS2) = (C32(p, P_FLAGS2) & ~CAN_TAKE_OVER) | (on ? CAN_TAKE_OVER : 0);
}
/* hit_points= of the character's text (parameters +0xf4, copied to the character +0xf34/+0xf35 at 0xf9344): the clone walker has
 * 10 in LSW1 and 5 in LSW2; a hit takes the same off in both games. The others that differ are no enemies or playable
 * characters in LSW1's levels (PORT_NOTES, #204) */
#define P_HITS 0xf4
static void hits(int id, int n)
{
    u8 *p = params_of(id);
    if ((u32)p >= 0x08800000) C8(p, P_HITS) = (u8)n;
}
static u8 copies_done;
static void chair_clear(void);                          /* Yoda's hover chair, below */
void lsw1_moves_side(int lsw1)                          /* area start (lsw1_flow.c) */
{
    int i, k;
    chair_clear();                                      /* characters of the last area are gone */
    if (!copies_done) {
        for (i = 0; i < NVALS; i++) if ((k = copy_of(vals[i].id)) >= 0) put(k, &vals[i], 1);
        copies_done = 1; lsw1_moves_on = 0;
    }
    if (lsw1 == (int)lsw1_moves_on) return;
    for (i = 0; i < NVALS; i++) if (vals[i].lsw2 != 0.0f) put(vals[i].id, &vals[i], lsw1);
    own_sound(209, 0xe0, lsw1 ? "GC_GunshipDeath" : 0);             /* LSW1 0x26d0e8 */
    own_sound(lsw1_char_id("slave1"), 0xe0, lsw1 ? "DroidDie01" : 0);        /* big_vehicle in LSW1's files (0x26d1c8), not in LSW2's */
    own_sound(lsw1_char_id("wookieflyer"), 0xe0, lsw1 ? "DroidDie01" : 0);
    own_sound(209, 0xe6, lsw1 ? "GC_GunshipBlasterFire" : 0); own_sound(216, 0xe6, lsw1 ? "Dog_JediStFighterGun" : 0);
    boarding(CLONEWALKER, !lsw1); hits(CLONEWALKER, lsw1 ? 10 : 5);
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
static __attribute__((noinline)) void leap(u8 *c, u32 speed_bits, int reset)     /* LSW1 0x279e10: a jump out of the hover */
{
    if (reset) GAMEM_anim_set(c + 8, -1);               /* the jump after hoverout: LSW1 0x279ae8 0x200928(c + 8, -1) */
    C8(c, 0xd69) = 0; C8(c, 0xd7d) = 0; C8(c, 0xd65) = 0; C8(c, 0xd64) = 2;
    C32(c, 0xc4c) = 0; C32(c, 0xc44) = 0; C32(c, 0x7c) = speed_bits;
    C32(c, 0xd54) = (C32(c, 0xd54) & ~0x1000u) | 0xa0000000u;
    CU16(c, 0xd58) &= ~1; C16(c, 0xd42) = -1;
    GAMEM_jump_sound(c, 1);
}
#define F_2_0 0x40000000u   /* LSW1 0x369120 */
#define F_3_1 0x40466666u   /* LSW1 0x36911c */
/* LSW1 Yoda's flags for the jump routine (#182). LSW1's routine 0x277d18 is PSP's 0x16ea4c; its flags a3: 1 counts jumps over
 * one jump (else the count starts again, 0x279550 = PSP 0x170280), 2 backflip (0x2793cc = 0x17012c), 8 jump in the air;
 * the Jedi pass 0xb (0x288470), PSP's 0x1b (0x185ef0, 0x10 LSW2's own: the Jedi double jump 0x16fdd8). Yoda with the sabre
 * out passes 0x18 (0x28913c): no 1, no 2 (his class has no backflip), and 0x10, PSP's 0x20, the spin: moving on the ground
 * with no jump pressed he hops (0x279164 = PSP 0x16ffb8) with spin, spin2 or spin3 at random (0x279514 = 0x17021c: +0x7d0
 * = PSP +0xd6f, 1..3; LSW1's choice 0x286338 plays his class slots 4 / 26 / 33, PSP sets the actions run / run2 / run3,
 * which LSW2's yoda.txt gives those three files). PSP's own 0x10 stays (the Jedi double jump 0x16fdd8: his jump2, as
 * LSW1's 0x279020 under its flag 8). PSP's routine has all of it; LSW2 passes 0x20 for no one. Before, his
 * sabre-out moves were LSW2's Jedi ones: no spins, a backflip LSW1 has not got. */
#define YODA_JUMP_FLAGS(a3) (((a3) & ~3u) | 0x20u)
/* wrap 0x185ef4 (jal 0x16ea4c, the jump routine of the Jedi update 0x185ce8): a0 char, a1 jump pressed, t0 attack pressed */
void lsw1_yoda_jump(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0]; int jump = regs[W_A1] != 0, st;
    if (!yoda(c)) return;
    if (!hover_mode(c)) { regs[W_A3] = YODA_JUMP_FLAGS(regs[W_A3]); return; }
    regs[W_SKIP] = 1; st = CS8(c, 0xd7d);
    if (jump && st == 0 && !C8(c, 0x291) && !(C32(c, 0xd54) & 0x80000000u) && C16(c, 0xd42) == 0x4b && CF(c, 0x7c) > -1.25f) { leap(c, F_2_0, 1); return; }
    if (jump && st == 0x14 && !C8(c, 0x45) && CF(c, 8) < 18.0f && GAMEM_anim(c + 8, 0x4a, 1, 0)) { leap(c, F_3_1, 0); return; }
    GAMEM_hover(c, jump && st != 7, regs[W_T0] != 0);
}
/* Yoda driven by the computer (#200). The AI's button step for a character (PSP 0x1b1d8c.., LSW1 0x2b9ddc..) decides whether his
 * weapon has to be out (s1; LSW1's s4) and presses attack to draw it or the special button to put it away. LSW2 added a rule
 * LSW1 has not got: its Yoda (5) and his ghost (222), in a party slot and not driven by a player, always have it out
 * (0x1b1ee8..0x1b1f1c). In LSW1 he has it out for the same reasons as everybody else (a fight, a script's KeepWeaponOut), and
 * with it away the computer makes him hover (0x2ba010, character 0xf): it presses jump to start, and jump again to stop once
 * the sabre has to be out, is out or is on its way, or in Dooku_C (LSW1 area 0x51), where he never hovers by himself.
 * hook 0x1b1f0c (`lb a0,0x290(s0) ; addiu a1,zero,-1`, displaced), reached for 5 and 222 not driven by a player only:
 * s0 = char, s1 = has to be out, a2 = 1, what 0x1b1f1c puts into s1 for a party slot. */
#define DOOKU_C 312
void lsw1_yoda_ai(u32 *regs)
{
    u8 *c = (u8 *)regs[W_S0], *area = GAME_cur_area; int st, hover;
    if (!yoda(c)) return;
    regs[W_A2] = regs[W_S1];                             /* no rule of his own */
    st = CS8(c, 0xd7d);
    hover = !regs[W_S1] && !(C32(c, 0xd54) & 0x80000u) && st != 7 && st != 6 && !C8(c, 0xd6a)
            && !(area && *(volatile s32 *)(area + 0x11c) == DOOKU_C);
    if (st == 0x14 || C8(c, 0xd69) == 1) { if (hover) return; }
    else if (C8(c, 0xd69) == 3 || !hover) return;
    C32((u8 *)C32(c, 0xbb0), 8) |= 0x40;                 /* jump pressed */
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
    u8 *c = (u8 *)regs[W_A0]; int st;
    if (!yoda(c)) return;
    st = CS8(c, 0xd7d);
    if (C8(c, 0xd69) == 1) {
        if (st == -1) C16(c, 0x4e) = CF((u8 *)C32(c, 0xbb0), 0x28) > 0.0f ? 0x25 : 0xf;
        else if (st == 0x1c || st == 0x1e || st == 0x13 || st == 8) C16(c, 0x4e) = 0x7c;
    } else if (st == 0x14) C16(c, 0x4e) = 0x4a;
    /* the double jump out of the hover (leap above: state 0, no action, jump number 2): LSW1's state-0 choice 0x286338 plays
     * jump2 (LSW1 number 11; 16 instead only for a model that has it, Yoda's has not) while rising (air phase +0x7ba = 0)
     * unless about to land (+0x7d4 = PSP +0xd58 bit 0). LSW2's 0x16a468 takes the action (-1) instead: no animation, his
     * double jump never played (#163). PSP's jump2 is action 9 (name table 0x253f34; LSW1's numbers differ). No test of the
     * ground, as 0x286338 (state 0 is in the air): a leap low in hoverin can still have it set for its first frame. */
    else if (st == 0 && C16(c, 0xd42) == -1 && !sabre_out(c) && C8(c, 0xd64) >= 2 && C8(c, 0xd65) == 0
             && !(CU16(c, 0xd58) & 1)) C16(c, 0x4e) = 9;
    /* on the ground LSW1 moves him with tiptoe at any speed, sabre out or away (0x289320: class slot 5 while moving, 0x289664);
     * his class has no run file. LSW2's yoda.txt gives its "run" file action tiptoe2 (0x41), which PSP plays with the sabre
     * out (#182) */
    else if (st == -1 && C16(c, 0x4e) == 0x41) C16(c, 0x4e) = 4;
}
#define NOINL_M __attribute__((noinline))
/* wraps 0xe6d50 / 0x1dd3c (jal 0x1d724, the blend of two animations: a0 skeleton (+0x7c bone count), a1 / a2 sampled at
 * f12 / f13, f14 the weight of a2, t0 bone table, t1 out (a model-space 4x4 per bone: bone 0 its own, the others parent x
 * own, 0xfab4), t2 / t3 the root-motion callback 0xe5f40 and its character (0 from 0x1dd30); the callback runs on bone 0
 * and keeps the root's last position in the character, +0x254 / +0x274).
 * 0x1d724 picks its decoder by the FIRST animation's version word only (0x414e4934 = LSW2's own .an3 -> 0x1d5f4, else the
 * converted LSW1 layout, 0x1a530) and reads the second one the same way. Yoda is the one character with both kinds (LSW2's
 * Yoda + LSW1's hover animations, lsw1_chars_install.yoda_hover): hover-land blended with his LSW2 idle read the idle's
 * absent stream (+0x14 = 0) -> NULL read at 0x1da78 (seen: Kashyyyk_A, jump to end the hover, emulator crash). LSW1's
 * animations are all of one kind, so LSW1 blends these as any other two (its jump2 0.2 s out of hoverin, LSW1's yoda.txt).
 * Two kinds here: 0x1d724 once per animation, each alone with its own decoder (the first into a buffer, without the
 * callback, so it runs once: with the second, the animation that stays, and the real weight, by which it blends the root
 * motion), then each bone's matrix blended by the weight and its axes made square again (axes about opposite: the nearer
 * pose). Before (#136) the first animation stood for both: the pose stood still for the whole blend and then
 * jumped to the second, half-way up Yoda's double jump out of hoverin (#163). */
#define AN3_LSW2 0x414e4934u
#define MIX_BONES 128
extern void GAMEM_blend(void);                          /* 0x1d724 */
static float mix_buf[MIX_BONES * 16] __attribute__((aligned(16)));
static NOINL_M float mix_len(const float *v) { float x = v[0] * v[0] + v[1] * v[1] + v[2] * v[2], r; __asm__("sqrt.s %0,%1" : "=f"(r) : "f"(x)); return r; }
static NOINL_M int mix_axes(float *m, const float *ln)    /* rows 0..2 (x, y, z axes): Gram-Schmidt, each to its blended length */
{
    int i, j, k; float d, l;
    for (i = 0; i < 3; i++) {
        float *r = m + 4 * i;
        for (j = 0; j < i; j++) { const float *q = m + 4 * j; d = r[0] * q[0] + r[1] * q[1] + r[2] * q[2]; for (k = 0; k < 3; k++) r[k] -= d * q[k]; }
        l = mix_len(r); if (!(l >= 1e-6f)) return 0;    /* axes about opposite (or a zero-scale bone): the caller keeps the nearer pose */
        for (k = 0; k < 3; k++) r[k] /= l;
    }
    for (i = 0; i < 3; i++) for (k = 0; k < 3; k++) m[4 * i + k] *= ln[i];
    return 1;
}
static NOINL_M void mix_pass(u32 *regs, u32 anim, float time, u32 out, u32 cb, u32 cbdata, float w)
{
    bh_args a = BH_ARGS0; bh_ret r;   /* w: the callback 0xe5f40 gets it (f12 = 0x1d724's f14) and blends the root motion by it */
    a.i[0] = regs[W_A0]; a.i[1] = anim; a.i[2] = anim; a.i[3] = regs[W_A3];
    a.i[4] = regs[W_T0]; a.i[5] = out; a.i[6] = cb; a.i[7] = cbdata;
    a.f[0] = time; a.f[1] = time; a.f[2] = w;
    bh_call((void *)GAMEM_blend, &a, &r);
}
void lsw1_anim_mix(u32 *regs)
{
    u32 *a = (u32 *)regs[W_A1], *b = (u32 *)regs[W_A2]; float w, ln[3], keep[16], *x, *y; int n, i, k;
    if (!a || !b || a == b || (*a == AN3_LSW2) == (*b == AN3_LSW2)) return;
    n = C8((u8 *)regs[W_A0], 0x7c); w = *(float *)&regs[34 + 14];
    if (n < 1 || n > MIX_BONES || !regs[W_T1]) { regs[W_A2] = regs[W_A1]; regs[34 + 13] = regs[34 + 12]; return; }
    if (!(w >= 0.0f)) w = 0.0f; else if (w > 1.0f) w = 1.0f;   /* also NaN (a blend time of 0) */
    regs[W_SKIP] = 1;
    mix_pass(regs, regs[W_A1], *(float *)&regs[34 + 12], (u32)mix_buf, 0, 0, 0.0f);
    mix_pass(regs, regs[W_A2], *(float *)&regs[34 + 13], regs[W_T1], regs[W_T2], regs[W_T3], w);
    for (i = 0; i < n; i++) {
        x = mix_buf + 16 * i; y = (float *)regs[W_T1] + 16 * i;
        for (k = 0; k < 3; k++) ln[k] = mix_len(x + 4 * k) * (1.0f - w) + mix_len(y + 4 * k) * w;
        for (k = 0; k < 16; k++) { keep[k] = w < 0.5f ? x[k] : y[k]; y[k] = x[k] + (y[k] - x[k]) * w; }
        if (!mix_axes(y, ln)) for (k = 0; k < 16; k++) y[k] = keep[k];
    }
}
/* wrap 0x185d5c (jal 0x16d3b0, start of the frame): it ends every hover unless the character is an astromech; LSW1 0x270a98 leaves Yoda's */
static u8 kept, *kept_c;
void lsw1_yoda_start(u32 *regs) { u8 *c = (u8 *)regs[W_A0]; kept_c = c; kept = yoda(c) ? C8(c, 0xd69) : 0; }
/* LSW1 0x2897c4, every frame: while the animation playing (+0x4a; in a blend +0x46, the one blended from) is hover, hoverin,
 * hoveruseforce or hoverforward (not hoverout), the dust under him and the sound Yoda_HoverLp. Here once a frame for the same
 * reason: the choice of animation (0x186264, wrap 0x186534 above) returns early in hoverin (state 0x14 takes its action
 * from +0xd42, flag 0x10 of 0x186268's table), so there he had no dust or sound (#163). */
static void yoda_dust(u8 *c)
{
    int a = C8(c, 0x45) ? C16(c, 0x46) : C16(c, 0x4a);
    if (!C8(c, 0x29a) && (a == 0xf || a == 0x4a || a == 0x7c || a == 0x25)) { GAMEM_sfx("Yoda_HoverLp", c + 0x90); lsw1_fx_yoda(c); }
}
void lsw1_yoda_started(u32 *regs) { (void)regs; if (kept) C8(kept_c, 0xd69) = kept; if (kept_c && yoda(kept_c)) yoda_dust(kept_c); }
/* wrap 0x176670 (jal 0x16457c, the end of a hover): LSW1 plays Yoda's own sound */
void lsw1_yoda_out(u32 *regs) { u8 *c = (u8 *)regs[W_A0]; if (yoda(c) && !regs[W_A1]) GAMEM_sfx("Yoda_OutHover", c + 0x90); }

/* Yoda's hover chair (#163). LSW1 draws no chair creature: when it draws Yoda (character 15), its character draw 0x22f710
 * (Yoda's part 0x22f974..0x22fbd8) also draws the model of the Saucer (character 73, its slot in the level's model table,
 * levelchars +0x1c[73]) with Yoda's own animation state and matrix, while the animation playing is one of the Saucer's five
 * (0x11 hover, 0x29 hoverforward, 0x4e hoverin, 0x4f hoverout, 0x5d hoveruseforce: the whole list of the Saucer's class,
 * 0x3512d8) and the Saucer's model has it; both animations of a blend must be. During hoverout (0x200a08(c + 8, 0x4f, 1, 1))
 * the chair keeps its last matrix, so it stays where it was while Yoda drops off it. He hovers only when he jumps with his
 * lightsabre away (0x288f00, hover_mode above), so the chair goes when he fights. The model is drawn by 0x22dfd8 with
 * no character, no bone output and layer mask 1, and the water reflection 0x257780(matrix, 2) when the character has one.
 * PSP: the same functions are 0xfd018 (model draw, same arguments), 0x13194c (reflection: f12 water height, matrix, kind,
 * out) and 0xe2434; the model table is 0x25bec8 +0x18 (0x54 per model; +0xc the animation of each action) and +0x1c (s16
 * slot of each character), as 0xfa828 fills a character's +0x60. LSW1's animations are the actions lsw1_chars_install.py
 * gives them (Yoda's and the Saucer's alike). Called from the character draw before its extras (0xff074 = LSW1 0x22fcac). */
extern void GAMEM_model_draw(void);                     /* 0xfd018 (model, anim, matrix, 0, reflection, bones, char, layers) */
extern void GAMEM_reflect(void);                        /* 0x13194c (f12 water height, matrix, kind, out) -> 1 */
#define CHAIR_ACT(a) ((a) == 0xf || (a) == 0x25 || (a) == 0x4a || (a) == 0x4b || (a) == 0x7c)
#define CHAIR_OUT 0x4b                                  /* hoverout */
#define NO_WATER 2000000.0f                             /* no water under the character (+0xee4; LSW1 +0x101c) */
static s16 saucer_id = -2;
static struct { u8 *c; float m[16]; float water; } chair[4];   /* the matrix the chair was last drawn with (LSW1 ext +0x150) */
static void chair_clear(void) { int k; for (k = 0; k < 4; k++) chair[k].c = 0; }
volatile u32 lsw1_chair_drawn;                          /* test: chairs drawn (counter) */
static int saucer(void)
{
    int id;
    if (saucer_id == -2) {
        saucer_id = -1;
        for (id = LSW1_CHARS_FIRST; id < LSW1_CHARS_TOTAL; id++) {
            const char *a = (const char *)lsw1_chars_table[id].w[3], *b = "saucer";
            while (a && *a && (*a | 0x20) == *b) { a++; b++; }
            if (a && !*a && !*b) { saucer_id = (s16)id; break; }
        }
    }
    return saucer_id;
}
/* LSW1's character list builder 0x240f10 ends with 0x200f18(list, 15, 0) -> 0x240e68(73): wherever Yoda's model is loaded,
 * the Saucer's is too (free play, the Diner; the story lists of e2_05, e3_04 and e3_05 name it themselves). lsw1_d3.c
 * asks this for the free-play list it hands the model loader: the Saucer's number if the list has a Yoda and not it. */
int lsw1_chair_for(volatile s16 *l, int n)
{
    int i, s = saucer();
    if (s < 0) return -1;
    for (i = 0; i < n; i++) if (l[2 * i] == s) return -1;
    for (i = 0; i < n; i++) if (l[2 * i] >= 0 && base_of(l[2 * i]) == 5) return s;
    return -1;
}
/* The same for the Diner's guests (lsw1_crowd.c), loaded one model at a time: the Saucer's number while a Yoda's model is
 * loaded and the Saucer's is not, else -1. */
int lsw1_chair_needed(void)
{
    int s = saucer(), id; u8 *sys = GAMEM_chardb; volatile s16 *t;
    if (s < 0 || !sys || !(t = (volatile s16 *)C32(sys, 0x1c)) || t[s] >= 0) return -1;
    for (id = 0; id < LSW1_CHARS_TOTAL; id++) if (t[id] >= 0 && base_of(id) == 5) return s;
    return -1;
}
static int chair_has(u8 *mdl, int a) { return CHAIR_ACT(a) && C32((u8 *)C32(mdl, 0xc), 4 * a) != 0; }
static int chair_slot(u8 *c, int take)
{
    int k;
    for (k = 0; k < 4; k++) if (chair[k].c == c) return k;
    if (!take) return -1;
    for (k = 0; k < 4 && chair[k].c; k++) ;
    if (k == 4) k = 0;
    chair[k].c = c; chair[k].m[15] = 0.0f;              /* new: take the matrix now even in hoverout */
    return k;
}
void lsw1_yoda_chair(u32 *regs)                         /* wrap 0xff074 (jal 0xfe264, a0 = the character just drawn) */
{
    u8 *c = (u8 *)regs[W_A0], *anim, *mdl, *sys = GAMEM_chardb;
    int id = saucer(), k; s16 sl; float *m, out[16];
    if (!c || !yoda(c)) return;
    anim = c + 8; mdl = 0;
    if (id >= 0 && sys && (sl = ((volatile s16 *)C32(sys, 0x1c))[id]) >= 0) {
        mdl = (u8 *)C32(sys, 0x18) + sl * 0x54;
        if (!C32(mdl, 0xc)) mdl = 0;
    }
    if (!mdl || (C8(anim, 0x3d) ? !(chair_has(mdl, C16(anim, 0x3e)) && chair_has(mdl, C16(anim, 0x40)))
                                : !chair_has(mdl, C16(anim, 0x42)))) {
        if ((k = chair_slot(c, 0)) >= 0) chair[k].c = 0;   /* not hovering: the next hover starts from his matrix */
        return;
    }
    k = chair_slot(c, 1); m = chair[k].m;
    if (m[15] == 0.0f || !GAMEM_anim(anim, CHAIR_OUT, 1, 1)) {
        for (id = 0; id < 16; id++) m[id] = CF(c, 0xc8 + 4 * id);
        chair[k].water = C8(c, 0xf32) && C8(c, 0xf31) == 2 ? CF(c, 0xee4) : NO_WATER;
    }
    {
        bh_args a = BH_ARGS0; bh_ret r; int refl = 0;
        if (chair[k].water != NO_WATER) {
            a.f[0] = chair[k].water; a.i[0] = (u32)m; a.i[1] = 2; a.i[2] = (u32)out;
            bh_call((void *)GAMEM_reflect, &a, &r); refl = r.v0 != 0;
        }
        a = (bh_args)BH_ARGS0;
        a.i[0] = (u32)mdl; a.i[1] = (u32)anim; a.i[2] = (u32)m; a.i[3] = 0;
        a.i[4] = refl ? (u32)out : 0; a.i[5] = 0; a.i[6] = 0; a.i[7] = 1;
        bh_call((void *)GAMEM_model_draw, &a, &r);
        lsw1_chair_drawn++;
    }
}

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

/* ------------------------------------------------------------------------------------- vents: jump in, jump out (#182) */
/* LSW1's vent state 0x12 (0x2757a0, young Anakin and young Boba only) plays class slot 48 (jumpdowntube / bobIn) standing at
 * the entrance for its length (+0x7c6 = 1), hides the character for 2.0 s while it moves to the far end (+0x7c6 = 2), then
 * plays slot 49 (jumpoutoftube / bobOut) there for its length (+0x7c6 = 3; picker 0x28b938). The PSP's vent state 0x0f
 * (0x1823ac) plays the action in +0xd42 in every phase (state flags 0x253eaa[0xf] = 0xb3, bit 0x10: +0x4e = +0xd42), crawl
 * (30) as set at 0x182ad4. Its walks wait for that action to play (0x182534) and last the segment over the animation's
 * root speed (0x160224, 0xe24ac), 1.0 s for an animation that stays in place. So +0xd42 becomes the character's jump-in
 * animation when the walk in starts and its jump-out one when the walk out starts (0x182824, before 0x160224 times it).
 * The names are looked up as OverrideAnimation does (0xe1b20: the loaded animations at +0x64 -> +0x10, 68 bytes each,
 * name and action); a character without them keeps its crawl. Only in LSW1's levels and the Diner. */
static int lower(int ch) { return ch >= 'A' && ch <= 'Z' ? ch + 32 : ch; }
static int same(const char *a, const char *b) { while (*a && lower(*a) == lower(*b)) a++, b++; return !*a && !*b; }
static int named_action(u8 *c, const char *a, const char *b)
{
    u8 *set = *(u8 *volatile *)(c + 0x64), *e;
    if (!set || !(e = *(u8 *volatile *)(set + 0x10))) return -1;
    for (; *(const char *volatile *)e; e += 68)
        if (same(*(const char *volatile *)e, a) || same(*(const char *volatile *)e, b)) return C16(e, 4);
    return -1;
}
void lsw1_vent_in(u32 *regs)        /* 0x182ad4: sh a0,0xd42(s3) ; sb zero,0xd73(s3)  (a0 = 0x1e crawl) */
{
    int a;
    if (lsw1_moves_on && (a = named_action((u8 *)regs[W_S3], "jumpdowntube", "bobin")) >= 0) regs[W_A0] = a;
}
void lsw1_vent_out(u32 *regs)       /* 0x182824: sb zero,0xd73(s3) ; addiu a1,sp,28  (the far end: walk out next) */
{
    int a;
    if (lsw1_moves_on && (a = named_action((u8 *)regs[W_S3], "jumpoutoftube", "bobout")) >= 0) C16((u8 *)regs[W_S3], 0xd42) = a;
}

/* ------------------------------------------------------------------------- the partners' scripts and distance (issue #216) */
/* The script of a party character, chosen at area start. LSW1 (0x23ad00..0x23ae74): in Free Play the level's "Freeplay"; else
 * the level's script with the character's own name, else the level's for his kind ("Droid" / "Jedi" / "NonJedi"), else the level's
 * "party", else the game's own script for his kind, from scripts\. PSP (0x114d64..0x114ee8): its kinds are "Jedi" / "Blaster" /
 * "NoWeapon", and the last resort is LSW2's "GeneralParty" for everybody. So Rescue_A/B's nonjedi.scp was never run, and a party
 * without a script in the level (Kashyyyk_B/C, Temple_A/C, Gungan_A/B/E, Factory_A/B ...) behaved as in LSW2. */
extern u8 *GAMEM_script(u8 *ai, const char *name, int def, int level, int global);      /* 0xc9314 (bh_call): 0 = no such script */
#define DROID_CLASS 0x10u                               /* character parameters +4: "droid" and "jedi" of the .txt, in both games */
#define JEDI_CLASS 8u
static int level_script(u32 ai, const char *name)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = ai; a.i[1] = (u32)name; a.i[3] = 1;
    bh_call((void *)GAMEM_script, &a, &r); return r.v0 != 0;
}
void lsw1_party_script(u32 *regs)   /* 0x114f10: jal 0xcba2c (run this script): a0 the level's AI, s1 -> the character, t0 the name */
{
    u8 *c = *(u8 *volatile *)regs[W_S1], *par; const char *name = (const char *)regs[W_T0], *kind; u32 cls;
    if (!lsw1_moves_on || !c || !(par = *(u8 *volatile *)(c + 0x64))) return;
    if (same(name, "Freeplay")) return;
    if (level_script(regs[W_A0], *(const char *volatile *)(par + 0xc))) { regs[W_T0] = C32(par, 0xc); return; }
    cls = C32(par, 4); kind = cls & DROID_CLASS ? "Droid" : cls & JEDI_CLASS ? "Jedi" : "NonJedi";
    regs[W_T0] = (u32)(!level_script(regs[W_A0], kind) && level_script(regs[W_A0], "party") ? "party" : kind);
}
/* LSW2's FollowPlayer (0x1c7140) adds a distance of its own to the script's, from a table by party slot (0x3815f0) that
 * 0x1b1290..0x1b16b0 fills anew every frame: 0 for the first computer partner, 0.2 more for each one after him (Jedi first, then
 * everybody else, then the astromechs and those who teleport), so the fifth stops 0.8 further away; 0.5 where there is none. LSW1's (0x2ce460) uses the script's distance for all. */
void lsw1_follow_range(u32 *regs)   /* 0x1c73b8: add.s f12,f12,f13 ; move a1,a3  (f12 = the script's distance, f13 = the table's) */
{
    if (lsw1_moves_on) regs[W_F12 + 1] = 0;
}

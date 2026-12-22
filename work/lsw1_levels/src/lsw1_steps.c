/* lsw1_steps.c - footsteps and landings in LSW1's areas, as LSW1 0x26cf38 / 0x26fe00: metal on Kamino, on path 1 of Factory F and beyond
 * 4.53 of path 8 of Factory G, soft elsewhere; PK droid, clone walker, Kaadu and Falumpaset have their own step. */
#include "bh.h"
#include "lsw1_area.h"
#include "chars_lsw1.h"
extern void GAMEM_sfx(const char *name, u8 *pos);       /* 0x9c9fc */
int lsw1_obsfx_area(u8 *area);
extern int GAMEW_rand(void);                           /* 0x10fdd8: 0..65535 */
extern u8 *volatile GAMEL1S_chars; extern volatile s32 GAMEL1S_nchars;
#define DROID(c) (*(volatile u32 *)(*(u8 *volatile *)((c) + 100) + 4) & 0x10)
static int kamino(void) { return *(volatile s32 *)(GAME_cur_area + 0x120) == 37; }
static __attribute__((noinline)) int past(u8 *c, float at) { return L1_CHAR_PATHPOS(c) > at; }
/* wrap 0x18fd1c (jal 0x159c58, a step): a0 = character */
void lsw1_step(u32 *regs)
{
    u8 *c = (u8 *)regs[W_A0]; int id, a, metal; const char *s;
    if (!GAME_cur_area || !lsw1_obsfx_area(GAME_cur_area)) return;
    a = *(volatile s32 *)(GAME_cur_area + 0x11c); id = *(volatile s16 *)(c + 0xf64);
    metal = kamino() || (a == 258 && L1_CHAR_PATH(c) == 1) || (a == 259 && L1_CHAR_PATH(c) == 8 && past(c, 4.53f));
    if (*(volatile u16 *)(c + 0x296)) s = "FS_WaterWade";
    else if (id == 95) s = "FS_PWalkM";
    else if (id == 13) s = "Kas_Walker_FS";
    else if (id == 259 || id == 265) s = "FS_CreaRun";
    else if (DROID(c) || id == 55) s = metal ? "FS_DWalkM" : "FS_DWalkS";
    else s = metal ? "FS_JWalkM" : "FS_JWalkS";
    GAMEM_sfx(s, c + 0x1ac); regs[W_SKIP] = 1;
}
/* hook 0x159af4 (a landing: a0 = character, a1 = kind): LSW2 takes the metal sound from bit 0x80 of the area's record */
void lsw1_land(u32 *regs)
{
    volatile u32 *f;
    if (!GAME_cur_area || !lsw1_obsfx_area(GAME_cur_area) || !kamino()) return;
    f = (volatile u32 *)(*(u8 *volatile *)(GAME_cur_area + 300) + 4);
    if (DROID((u8 *)regs[W_A0])) *f &= ~0x80u; else *f |= 0x80;      /* LSW1: a droid lands softly there too */
}
/* hook 0x1599f4 (a jump: a0 = character, a1 = kind): Grievous has his own sounds for the back flip, the lunge and the slam
 * (LSW1 0x26ce64-0x26cefc). LSW2 names them in his file and loads them, but its code plays everybody's for him too. */
void lsw1_jump_sound(u32 *regs)
{
    static const char *const his[3] = { "GrievRollBack", "GrievJumpSlam", "GrievX2Slam" };
    u8 *c = (u8 *)regs[W_A0]; u32 kind = regs[W_A1] - 2;
    if (kind > 2 || *(volatile s16 *)(c + 0xf64) != 55 || !GAME_cur_area || !lsw1_obsfx_area(GAME_cur_area)) return;
    if (!(*(volatile u32 *)(*(u8 *volatile *)(c + 100) + 4) & 8)) return;      /* only the Jedi jumps have kinds */
    GAMEM_sfx(his[kind], c + 0x1ac); regs[W_A1] = 5;                            /* no such kind: the function plays nothing */
}
/* The Kaadu barks or growls every 1.5 to 3 seconds (its class update in LSW1, 0x28caf8-0x28cbc8). Once per frame. LSW1 loads the
 * two sounds in Gungan_A alone (l1_sfx_preload_tab.h); elsewhere a Kaadu is silent there as well. */
void lsw1_kaadu_frame(void)
{
    static float left[64]; static s32 kaadu = -2; int i; u8 *c = GAMEL1S_chars;
    if (!c || !GAME_cur_area || *(volatile s32 *)(GAME_cur_area + 0x11c) != 205) return;
    if (kaadu == -2) kaadu = lsw1_char_id("Kaadu");
    for (i = 0; i < GAMEL1S_nchars && i < 64; i++, c += 0xf68) {
        if (!(*(volatile u32 *)(c + 0x20c) & 1) || *(volatile s16 *)(c + 0xf22) != kaadu) { left[i] = 0.0f; continue; }
        if (left[i] <= 0.0f) { left[i] = (float)GAMEW_rand() * 1.5259022e-05f; continue; }      /* a new one: within a second */
        if ((left[i] -= GAME_dt) > 0.0f) continue;
        GAMEM_sfx(GAMEW_rand() > 32767 ? "KaaduGrowl" : "KaaduBark", c + 0x90);
        left[i] = (float)GAMEW_rand() * 2.2888534e-05f + 1.5f;
    }
}
/* A vent crawl (LSW1 0x2757a0, AnakinOVent; LSW2 0x1823ac: state 0xf, part +0xd73 0 in, 1 inside, 2 out): LSW2 has no sound for
 * coming out again. Called once per frame. */
void lsw1_vent_frame(void)
{
    static u8 was[2]; int i; u8 *c, now;
    for (i = 0; i < 2; i++) {
        c = GAMEL1_players[i];
        now = c && *(volatile u8 *)(c + 0xd7d) == 0xf ? (u8)(1 + *(volatile u8 *)(c + 0xd73)) : 0;
        if (now == 3 && was[i] == 2) GAMEM_sfx("AnakinOVent", c + 0x90);
        was[i] = now;
    }
}
/* The crates droids jump out of (LSW1 0x25d1e0, LSW2 0x132bec): their own sound, no camera shake and no rumble */
void lsw1_crate_sound(u32 *regs) { if (GAME_cur_area && lsw1_obsfx_area(GAME_cur_area)) regs[W_A0] = (u32)"NegC_Crate"; }
void lsw1_crate_still(u32 *regs) { if (GAME_cur_area && lsw1_obsfx_area(GAME_cur_area)) regs[W_SKIP] = 1; }
/* A Tusken shot that hits a pod (LSW1 0x23c920, Podrace C): LSW2's bolt 0x1d9adc, a0 = bolt, +0x84 where it is */
void lsw1_tusk_hit(u32 *regs) { if (GAME_cur_area && *(volatile s32 *)(GAME_cur_area + 0x11c) == 225) GAMEM_sfx("Pod_TuskHit", (u8 *)regs[W_A0] + 0x84); }

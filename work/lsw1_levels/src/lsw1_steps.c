/* lsw1_steps.c - footsteps and landings in LSW1's areas, as LSW1 0x26cf38 / 0x26fe00: metal on Kamino, on path 1 of Factory F and beyond
 * 4.53 of path 8 of Factory G, soft elsewhere; PK droid, clone walker, Kaadu and Falumpaset have their own step. */
#include "bh.h"
#include "lsw1_area.h"
extern void GAMEM_sfx(const char *name, u8 *pos);       /* 0x9c9fc */
int lsw1_obsfx_area(u8 *area);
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

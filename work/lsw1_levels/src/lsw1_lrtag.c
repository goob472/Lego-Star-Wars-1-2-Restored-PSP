/* lsw1_lrtag.c - issue #114: in story, in both games' levels, L and R tag the previous / next party member.
 * Only with "L/R Character Switch: On" in the Options menu; it is off until a player chooses it (lsw1_fsparkle_opt.c).
 *
 * The normal tag is 0x1871dc (LSW1 0x28f120), run for every character each frame: Triangle pressed -> 0x17dd50 looks for the
 * party member in front of the player -> 0x16172c swaps the two -> sound "SwChar", the trails of blue light from the old
 * character to the new one (0x190040). L and R go the same way, so everything about the switch is the game's own: when
 * the player may tag at all, the half second until the next tag (+0xcd8), the hearts (they stay with the player), sound and
 * trails. Only two things are put in:
 * - lsw1_lrtag_press: L or R pressed and somebody to tag -> the function reads Triangle as pressed;
 * - lsw1_lrtag_pick: 0x17dd50's answer is then that party member instead of the one in front.
 *
 * Free Play has its own use for L and R (0x101670, the character list), which does nothing in story; nothing else reads them.
 * The order is the one the party was made in (the place in the character array). The party slots (0x2498dc, +0x290) cannot give
 * it: a tag swaps the slots too, slot 0 is always player 1, so "the next slot" would go back and forth between two.
 * Who can be tagged: as 0x17dd50 has it (there and alive, no "no tag" bit from a script, not being ridden ...), but at any
 * distance instead of in front, and never the other player. Those who wait further on to be found or rescued have that bit or
 * NotWithParty, or are not active yet; without any of it are only TC-14 in Negotiations_A, whose script waits just for the tag,
 * and R2-D2 in Factory_B and C-3PO in Bonus_B: they are left out until they are found (a variable of their scripts).
 * With two players only somebody within 3.0 of either of them: the camera is one for both, and the game brings the other player
 * after the one who is far away (measured in Negotiations_A: TC-14 tagged from 16 away, player 2 stood beside him 3 s later).
 * Not while the player falls or jumps, or studs could be saved by leaving a character that falls into a pit. "On the ground"
 * (+0x291) alone is not enough: it drops out for some frames on a step or an edge (measured: feet up to 0.035 above the floor under
 * them, +0x22c; off a ledge it is the whole depth at once) and every other frame right on the brink, where that floor is the one below
 * already but he does not sink (+0x7c 0 to -0.1; a fall is past -0.25 after a frame or two). Yoda never has it while he hovers (0.27 to
 * 0.53 above). Who is tagged may jump, as the partners do all the time at a closed door, but not fall (state 44) or be over a pit.
 * Co-op: whoever a player drives has 0x80 in +0x20c on both consoles, and the tag runs for one character after the other: of two
 * players who press in the same frame the second one finds the first one's new character taken and gets the next free one.
 * Not in the vehicle levels: LSW1's tag ends there before it looks at the button (0x28f1d0), LSW2's does not swap. Both by the
 * level's flag (0x25df20), but the podrace cannot have it here (lsw1_pod.c). Not in the hubs (the Cantina's level 0x1c, and in free roam
 * the Diner 59 and the spaceport 20-24) and not in Bounty Hunter missions.
 * Nobody who rides and nothing that is ridden (+0xbe4 links the two), on either side: at Triangle's 0.7 one changes over on purpose, at
 * 3.0 the player would leave a speeder bike in the middle of the chase. And nobody whose script says NotWithParty (+0xdd0 &
 * 0x200000, 0x1c51d0): Han and Chewbacca in the Sarlacc level before they are rescued; Triangle beside them still works. */
#include "bh.h"

#define TRIANGLE 0x10u
#define BTN_L 0x1100u                                       /* as 0x101810: the previous one */
#define BTN_R 0x2200u                                       /* as 0x101818: the next one */
#define NEAR2 9.0f                                          /* two players: 3.0 away at most */
/* who waits to be found without any mark: area, character, the script variable that says he is found */
static const struct { s16 area, id; const char *met; } hidden[] = { { 255, 3, "met_R2D2" }, { 301, 7, "Met_C3PO" } };
#define C_FLAGS(c)  (*(volatile u32 *)((c) + 0x20c))        /* 1 there, 0x80 a player drives it, 0x1000 alive */
#define C_STATE(c)  (*(const volatile s8 *)((c) + 0xd7d))
#define C_RIDE(c)   (*(const volatile u32 *)((c) + 0xbe4))  /* whom he rides, or who rides it */
#define C_F(c, o)   (*(const volatile float *)((c) + (o)))

extern u8 *volatile GAME_cur_area;
extern volatile s32 GAME_freeplay;
extern u8 *volatile GAMEL1S_players8[8];                    /* 0x2498dc party slots */
extern u8 *GAMEL1_var_get(u32 ctx, const char *name, u32 zero); extern volatile u32 GAMEL1_var_ctx;     /* script variables, as lsw1_area.h */
extern volatile u32 GAMELR_asked[4];                        /* 0x25cab0 co-op, one player asks the other to swap: whom, who asks, time left, answered */
extern volatile s32 GAMELR_vehicles;                        /* 0x25df20 the level's flag: a vehicle level */
int l1_opt_lr(void);                                        /* lsw1_fsparkle_opt.c: the Options row, off by default */
int fr_on(void);                                            /* work/diner/src/fr_mode.c: free roam */
int lsw1_story_only(int level);                             /* lsw1_diner_info.c: LSW1's three vehicle chapters */
static s32 pick = -1;                                       /* the party slot L / R asks for, from press to pick */
static u32 pad_tri[3];                                      /* the player's buttons with Triangle added */

static int hovers(const u8 *c) { return *(const volatile s16 *)(c + 0xf64) == 5 && c[0xd69] == 1; }      /* Yoda */
static float above(const u8 *c) { return C_F(c, 0x70) - C_F(c, 0x22c); }      /* the feet above the floor under them */
static int stands(const u8 *c)                              /* the player: or hovers over a floor */
{
    float h = above(c);
    if (c[0x291]) return 1;
    if (C_STATE(c) != -1) return 0;
    if (hovers(c)) return h > -0.1f && h < 0.6f;
    return (h > -0.1f && h < 0.1f) || (C_F(c, 0x7c) > -0.25f && C_F(c, 0x7c) < 0.25f);
}
static int near(const u8 *a, const u8 *b)
{
    float x = C_F(a, 0x6c) - C_F(b, 0x6c), y = C_F(a, 0x70) - C_F(b, 0x70), z = C_F(a, 0x74) - C_F(b, 0x74);
    return x * x + y * y + z * z < NEAR2;
}
static int can_tag(const u8 *c, const u8 *o, const u8 *mate, int area)         /* mate: the other player, or 0 */
{
    int i;
    if (o == c || (C_FLAGS(o) & 0x1081) != 0x1001 || o[0x29b]) return 0;
    if ((*(const volatile u32 *)(o + 0xdcc) & 0x200000) || (*(const volatile u32 *)(o + 0xdd0) & 0x40200000) || C_RIDE(o)) return 0;
    if (C_STATE(o) == 0x18 || C_STATE(o) == 0x3f) return 0;
    if (mate && !near(c, o) && !near(mate, o)) return 0;
    for (i = 0; i < 2; i++) if (area == hidden[i].area && *(const volatile s16 *)(o + 0xf64) == hidden[i].id) {
        const u8 *met = GAMEL1_var_get(GAMEL1_var_ctx, hidden[i].met, 0);
        if (!met || C_F(met, 0x28) == 0.0f) return 0;
    }
    return stands(o) || (C_STATE(o) != 44 && above(o) > -0.1f && above(o) < 1.2f);
}
/* hook 0x187360, displaced `lw a3,-0x4948(gp) ; lw a2,8(a2)`: s8 = a character a player drives, a2 = its buttons (+8 pressed) */
void lsw1_lrtag_press(u32 *regs)
{
    const u8 *c = (const u8 *)regs[30], *area = GAME_cur_area, *o, *next = 0, *end = 0, *mate = 0;
    const volatile u32 *pad = (const volatile u32 *)regs[6];
    u32 b = pad[2]; int i, k, back = (b & BTN_L) != 0, n = -1, e = -1;
    pick = -1;
    if ((b & TRIANGLE) || back == ((b & BTN_R) != 0)) return;          /* the normal tag; neither or both */
    if (!l1_opt_lr() || GAME_freeplay || bh_on() || !area || GAMELR_vehicles) return;
    i = *(const volatile s32 *)(area + 0x120);
    if (i == 0x1c || lsw1_story_only(i) || C_RIDE(c)) return;
    i = *(const volatile s32 *)(area + 0x11c);
    if ((fr_on() && (i == 59 || (i >= 20 && i <= 24))) || !stands(c)) return;
    for (k = 0; k < 8; k++) { o = GAMEL1S_players8[k]; if (o && o != c && (C_FLAGS(o) & 0x81) == 0x81) mate = o; }
    for (k = 0; k < 8; k++) {
        o = GAMEL1S_players8[k];
        if (!o || !can_tag(c, o, mate, i)) continue;
        if (back ? o < c : o > c) { if (!next || (back ? o > next : o < next)) { next = o; n = k; } }
        else if (!end || (back ? o > end : o < end)) { end = o; e = k; }   /* past the last one: from the other end */
    }
    pick = next ? n : e;
    if (pick < 0) return;
    pad_tri[0] = pad[0]; pad_tri[1] = pad[1]; pad_tri[2] = b | TRIANGLE;
    regs[6] = (u32)pad_tri;
}
/* wrap 0x1873f8 `jal 0x17dd50`: v0 = party slot of the one to tag, -1 = nobody */
void lsw1_lrtag_pick(u32 *regs)
{
    if (pick < 0) return;
    /* past the game's last refusal (0x187394, 0x1873f0): he goes, and his request with him */
    if (GAMELR_asked[1] == regs[30]) GAMELR_asked[0] = GAMELR_asked[1] = GAMELR_asked[2] = GAMELR_asked[3] = 0;
    regs[W_V0] = (u32)pick; regs[W_SKIP] = 1; pick = -1;
}

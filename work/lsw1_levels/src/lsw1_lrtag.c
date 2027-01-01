/* lsw1_lrtag.c - issue #114: in story, in both games' levels, L and R tag the previous / next party member.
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
 * Who can be tagged: as 0x17dd50 has it (there and alive, no "no tag" bit from a script, not being ridden ...), but near
 * instead of in front, and never the other player. Near, because some of LSW1's party members wait further on in the level.
 * Not while the player falls or jumps, or studs could be saved by leaving a character that falls into a pit, and never to somebody
 * who does. "On the ground" (+0x291) alone is not enough: it drops out for some frames on a step or an edge (measured: feet
 * up to 0.035 above the floor under them, +0x22c; off a ledge it is the whole depth at once) and every other frame right on the brink,
 * where that floor is the one below already but he does not sink (+0x7c 0 to -0.1; a fall is past -0.25 after a frame or two). Yoda never
 * has it while he hovers (0.27 to 0.53 above).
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
#define NEAR2 9.0f                                          /* 3.0 away at most; Triangle's own distance is 0.7 */
#define C_FLAGS(c)  (*(volatile u32 *)((c) + 0x20c))        /* 1 there, 0x80 a player drives it, 0x1000 alive */
#define C_STATE(c)  (*(const volatile s8 *)((c) + 0xd7d))
#define C_RIDE(c)   (*(const volatile u32 *)((c) + 0xbe4))  /* whom he rides, or who rides it */
#define C_F(c, o)   (*(const volatile float *)((c) + (o)))

extern u8 *volatile GAME_cur_area;
extern volatile s32 GAME_freeplay;
extern u8 *volatile GAMEL1S_players8[8];                    /* 0x2498dc party slots */
extern volatile u32 GAMELR_asked[4];                        /* 0x25cab0 co-op, one player asks the other to swap: whom, who asks, time left, answered */
extern volatile s32 GAMELR_vehicles;                        /* 0x25df20 the level's flag: a vehicle level */
int fr_on(void);                                            /* work/diner/src/fr_mode.c: free roam */
int lsw1_story_only(int level);                             /* lsw1_diner_info.c: LSW1's three vehicle chapters */
static s32 pick = -1;                                       /* the party slot L / R asks for, from press to pick */
static u32 pad_tri[3];                                      /* the player's buttons with Triangle added */

static int hovers(const u8 *c) { return *(const volatile s16 *)(c + 0xf64) == 5 && c[0xd69] == 1; }      /* Yoda */
static int stands(const u8 *c, float high)                  /* or hovers over a floor; high: still counts as standing */
{
    float h = C_F(c, 0x70) - C_F(c, 0x22c);                 /* the feet above the floor under them */
    if (c[0x291]) return 1;
    if (C_STATE(c) != -1) return 0;
    if (hovers(c)) return h > -0.1f && h < 0.6f;
    return (h > -0.1f && h < high) || (C_F(c, 0x7c) > -0.25f && C_F(c, 0x7c) < 0.25f);
}
static int can_tag(const u8 *c, const u8 *o)
{
    const float *a = (const float *)(c + 0x6c), *b = (const float *)(o + 0x6c);
    float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    if (o == c || (C_FLAGS(o) & 0x1081) != 0x1001 || o[0x29b]) return 0;
    if ((*(const volatile u32 *)(o + 0xdcc) & 0x200000) || (*(const volatile u32 *)(o + 0xdd0) & 0x40200000) || C_RIDE(o)) return 0;
    if (C_STATE(o) == 0x18 || C_STATE(o) == 0x3f) return 0;
    if (x * x + y * y + z * z >= NEAR2) return 0;
    return o[0x291] || ((y < 0.5f || hovers(o)) && stands(o, 0.6f));       /* a partner often drops off another one's head; not into a pit beside the player */
}
/* hook 0x187360, displaced `lw a3,-0x4948(gp) ; lw a2,8(a2)`: s8 = a character a player drives, a2 = its buttons (+8 pressed) */
void lsw1_lrtag_press(u32 *regs)
{
    const u8 *c = (const u8 *)regs[30], *area = GAME_cur_area, *o, *next = 0, *end = 0;
    const volatile u32 *pad = (const volatile u32 *)regs[6];
    u32 b = pad[2]; int i, back = (b & BTN_L) != 0, n = -1, e = -1;
    pick = -1;
    if ((b & TRIANGLE) || back == ((b & BTN_R) != 0)) return;          /* the normal tag; neither or both */
    if (GAME_freeplay || bh_on() || !area || GAMELR_vehicles) return;
    i = *(const volatile s32 *)(area + 0x120);
    if (i == 0x1c || lsw1_story_only(i) || C_RIDE(c)) return;
    i = *(const volatile s32 *)(area + 0x11c);
    if ((fr_on() && (i == 59 || (i >= 20 && i <= 24))) || !stands(c, 0.1f)) return;
    for (i = 0; i < 8; i++) {
        o = GAMEL1S_players8[i];
        if (!o || !can_tag(c, o)) continue;
        if (back ? o < c : o > c) { if (!next || (back ? o > next : o < next)) { next = o; n = i; } }
        else if (!end || (back ? o > end : o < end)) { end = o; e = i; }   /* past the last one: from the other end */
    }
    pick = next ? n : e;
    if (pick < 0) return;
    if (GAMELR_asked[1] == (u32)c) GAMELR_asked[0] = GAMELR_asked[1] = GAMELR_asked[2] = GAMELR_asked[3] = 0;      /* he goes: his request with him */
    pad_tri[0] = pad[0]; pad_tri[1] = pad[1]; pad_tri[2] = b | TRIANGLE;
    regs[6] = (u32)pad_tri;
}
/* wrap 0x1873f8 `jal 0x17dd50`: v0 = party slot of the one to tag, -1 = nobody */
void lsw1_lrtag_pick(u32 *regs)
{
    if (pick < 0) return;
    regs[W_V0] = (u32)pick; regs[W_SKIP] = 1; pick = -1;
}

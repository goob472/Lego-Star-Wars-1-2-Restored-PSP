/* lsw1_obsfx.c - sounds of LSW1's doors, lifts, platforms and panels.
 *
 * LSW1 names them in the area's .txt (obstacle words sfx, sfx_open, sfx_open1, sfx_close, sfx_animating) and plays them from
 * its obstacle code (0x2935a8 open, 0x293998 close, 0x2948b0 gadget, 0x293360 while moving), with default sounds for doors that
 * name none. LSW2's obstacle code has no sounds at all: LSW2 uses a separate file per area (<area>.sfx) that LSW1 has not got.
 * The words are read here while LSW2 parses the obstacle; a look at the obstacles once per frame plays them when an obstacle
 * starts to open or close, moves, or (gadgets) comes to rest. LSW2's own areas are never touched. */
#include "bh.h"
#include "bh_abi.h"
typedef struct { u8 *obs; s16 open, open1, close, anim; u16 word; u8 door, small, panel, state, going, live, all, held, was, m77; } obsfx;
enum { W_RELOCK = 1, W_NOCAM = 2, W_COMPLETE = 4, W_SURFACE = 8, W_GROUND = 16, W_NORMAL = 32, W_DROIDTRIG = 64, W_ONCE = 128, W_TRIGPLAY = 256 };
enum { NONE = -1, MUTE = -2, MAXOBS = 256 };
static obsfx tab[MAXOBS]; static int ntab, fresh;
static void droidtrig(u8 *obs) __attribute__((noinline));
static void once(obsfx *e) __attribute__((noinline));
static void trigplay(obsfx *e) __attribute__((noinline));

extern volatile u32 GAME_players[8];                     /* 0x002498dc */
extern int  GAMEO_triggers_done(u8 *obs);              /* 0x1886c8: every ,trigger object's Force record +0x20 & 0x101 */
extern u8   GAMEO_cam_shot[];                        /* 0x10640c: camera spline shot (spline, 1, 0; start, end, blend-in, blend-out) */
extern int  GAMEO_sfx_id(const char *name);             /* 0x9bf08 */
extern void GAMEO_sfx_play(int id, float *pos);         /* 0x9c96c */
extern int  GAMEO_sfx_loops(int id);                    /* 0x9c9cc */
extern void GAMEO_sfx_name(const char *name, float *pos);   /* 0x9c9fc */
extern char *GAMEO_find(const char *s, const char *sub);    /* 0x5230: first sub in s, any case */
extern u8 *volatile GAMEO_area;                         /* 0x25c4a0 */
int lsw1_obsfx_area(u8 *area);                          /* lsw1_flow.c: an LSW1 level or the Diner */

static int low(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int null_name(const char *s) { return low(s[0]) == 'n' && low(s[1]) == 'u' && low(s[2]) == 'l' && low(s[3]) == 'l' && !s[4]; }
/* value of word="..." : NONE when absent, MUTE for "null" */
static int sound(const char *text, const char *word)
{
    char name[32]; const char *p = GAMEO_find(text, word); int n = 0, c;
    if (!p) return NONE;
    while (*word) { word++; p++; }
    for (; n < 31; n++, p++) {
        c = *p;
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == ' ')) break;
        name[n] = (char)c;
    }
    name[n] = 0;
    return !n ? NONE : null_name(name) ? MUTE : GAMEO_sfx_id(name);
}
/* LSW1 0x2935a8: a pad (check_ground) smaller than 0.25 has its own default sound */
static int small_pad(const char *text)
{
    const char *p;
    if (!GAMEO_find(text, "check_ground") || (p = GAMEO_find(text, "range=")) == 0) return 0;
    p += 6; if (*p == '0') p++;
    return p[0] == '.' && (p[1] < '2' || (p[1] == '2' && p[2] < '5'));
}
/* reset_anims gadgets with triggers (#23: Negotiations' timed levers). LSW1 0x294ffc plays such a gadget once when every
 * trigger is done and latches it (+35); it rewinds it (reset_anims, +24 bit 0x10000 -> anim time 1.0) only once every
 * trigger has come back, so a lever's light stays lit and its sound plays once for as long as the lever's timer runs. The
 * PSP's reset_anims (+0x70 bit 0x10) instead resets a gadget as soon as it comes to rest (0x18b5fc: +0x70 & 0x11 == 0x10
 * and state 2 -> 0x187e10), and a trigger still done plays it again (0x18c5dc): the light anims restarted and SwLever
 * played every half second until the timer ended. Here the bit is off while any trigger is still done and back on once
 * they all are back, which rewinds the gadget then. Without the bit, the rest delay +0x54 (0 here, from +0x58) does
 * nothing at 0x18c630 (it closes only on a delay running out). */
#define RS_MAX 48
#define RS_TRIG 3
extern u8 *GAMEL1_special_find(u8 *area, const char *name, u32 zero);     /* 0x1a2704: named Force record */
static struct { u8 *obs, *rec[RS_TRIG]; char name[RS_TRIG][24]; u8 n, live; } rs[RS_MAX]; static int rs_n;
static void rs_parse(const char *t, u8 *obs)
{
    const char *p = t, *q; int i, k, n = 0; char nm[RS_TRIG][24];
    if (!GAMEO_find(t, "reset_anims") || !GAMEO_find(t, "type=gadget")) return;
    while (n < RS_TRIG && (p = GAMEO_find(p, "obj=\"")) != 0) {         /* obj="name",trigger (also in Negotiations' triggeobj=) */
        p += 5;
        for (k = 0; k < 23 && p[k] && p[k] != '"'; k++) nm[n][k] = p[k];
        nm[n][k] = 0; q = p + k;
        if (*q != '"') break;
        for (q++; *q == ' ' || *q == '\t'; q++) ;
        if (*q == ',' && low(q[1]) == 't' && low(q[2]) == 'r' && low(q[3]) == 'i' && low(q[4]) == 'g') n++;
        p = q;
    }
    if (!n) return;
    for (i = 0; i < rs_n && rs[i].obs != obs; i++) ;
    if (i == rs_n) { if (rs_n == RS_MAX) return; rs_n++; }
    rs[i].obs = obs; rs[i].n = (u8)n; rs[i].live = 0;
    for (k = 0; k < n; k++) { char *d = rs[i].name[k]; for (p = nm[k]; (*d = *p) != 0; p++, d++) ; rs[i].rec[k] = 0; }
}
static void rs_start(u8 *area, u8 **list, int cnt)
{
    int i, k, n = 0;
    for (i = 0; i < rs_n; i++) {
        for (k = 0; k < cnt && list[k] != rs[i].obs; k++) ;
        if (k == cnt) continue;
        if (n != i) rs[n] = rs[i];
        for (k = 0; k < rs[n].n; k++) rs[n].rec[k] = GAMEL1_special_find(area, rs[n].name[k], 0);
        rs[n].live = 1; n++;
    }
    rs_n = n;
}
static void rs_frame(void)
{
    int i, k, held; u8 *obs;
    for (i = 0; i < rs_n; i++) {
        if (!rs[i].live) continue;
        obs = rs[i].obs; held = 0;
        for (k = 0; k < rs[i].n; k++) if (rs[i].rec[k] && (*(volatile u16 *)(rs[i].rec[k] + 0x20) & 0x101)) held = 1;
        if (held) *(volatile u32 *)(obs + 0x70) &= ~0x10u;           /* the PSP's reset_anims: not while a trigger is done */
        else *(volatile u32 *)(obs + 0x70) |= 0x10u;
    }
}
/* wrap 0x00189aec in LSW2's obstacle parser: s5 = text of this obstacle (ends at obstacle_end), s7 = the obstacle */
void lsw1_obsfx_parse(u32 *regs)
{
    const char *t = (const char *)regs[21]; u8 *obs = (u8 *)regs[23]; obsfx *e; int i, a, b;
    for (i = 0; i < ntab && tab[i].obs != obs; i++) ;
    if (i == ntab) { if (ntab == MAXOBS) return; ntab++; }
    e = &tab[i];
    a = sound(t, "sfx=\""); b = sound(t, "sfx_open=\"");
    e->open = b != NONE ? b : a;
    e->open1 = sound(t, "sfx_open1=\""); e->close = sound(t, "sfx_close=\""); e->anim = sound(t, "sfx_animating=\"");
    e->door = GAMEO_find(t, "type=door") != 0; e->small = small_pad(t);
    e->panel = e->state = e->going = e->live = e->held = 0; e->obs = obs;
    e->was = 0;
    e->word = (GAMEO_find(t, "relock") ? W_RELOCK : 0) | (GAMEO_find(t, "no_camera_trigger") ? W_NOCAM : 0) | (GAMEO_find(t, "force_complete") ? W_COMPLETE : 0)
            | (GAMEO_find(t, "ter_type=") ? W_SURFACE : 0) | (GAMEO_find(t, "check_ground") ? W_GROUND : 0)
            | (GAMEO_find(t, "door_become_normal") ? W_NORMAL : 0);
    /* all_players (the Kamino lifts; LSW1 0x800000): only players count, and the lift waits for every one of them */
    e->all = GAMEO_find(t, "all_players") != 0;
    if (e->all) *(volatile u32 *)(obs + 0x70) |= 0x40;                     /* players_only */
    rs_parse(t, obs);
}
static __attribute__((noinline)) float apart(const float *a, const float *b)
{
    float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return x * x + y * y + z * z;
}
/* area start: keep the obstacles of this area; a door's panel is the obstacle within 0.2 of where its user stands (LSW1 0x292078) */
void lsw1_obsfx_start(u8 *area)
{
    int i, k, n = 0, cnt = *(volatile s32 *)(area + 0x1cc); u8 **list = *(u8 ***)(area + 0x250); obsfx *e, *near;
    if (cnt < 0 || cnt > MAXOBS || !lsw1_obsfx_area(area)) cnt = 0;
    for (i = 0; i < ntab; i++) {
        for (k = 0; k < cnt && list[k] != tab[i].obs; k++) ;
        if (k < cnt) { if (n != i) tab[n] = tab[i]; tab[n].live = 1; n++; }
    }
    ntab = n; fresh = 1;
    rs_start(area, list, cnt);
    /* #105 reset_anims on a door (Kamino_D's floor dots dot1/dot2, the only LSW1 doors with it): LSW1's door code (open 0x2935a8,
     * close 0x293998, update 0x293e18) never reads the flag (+0x18 bit 0x10000), only gadgets do (0x294ffc, above). The PSP's
     * (+0x70 bit 0x10) resets any gizmo as soon as it comes to rest (0x18b5f4: state 2 -> 0x187e10), so these two dots sprang
     * back up the moment they were down, never held for door_close_delay, and the twelve were never down together for the
     * doortrigger (lsw1_cmds.c). LSW1 doors drop the PSP bit (set by the parser after the obstacle wrap, so cleared here). */
    for (i = 0; i < n; i++) if (tab[i].door) *(volatile u32 *)(tab[i].obs + 0x70) &= ~0x10u;
    /* #107 droid doors with a Force-built ,trigger object (Kamino_E R4_door_10, Kamino_F r4_door1, Factory_B r2_door_06). The
     * PSP parser (0x18ab5c..0x18ac70) ranks the trigger group (+0x1c, start mode +0x77 = 5) above the lock_spline (+0x34,
     * mode 6), and mode 5 (0x18c510..0x18c5c4) opens the door as soon as the triggers are done, lock or not; the droid
     * panel (0x169dec) only offers mode-6 doors. In LSW1 the triggers never open a door: they only make its panel usable
     * (panel finder 0x285b10, trigger gate 0x285c48..0x285c7c), and the droid then unlocks and opens it (0x285df8). LSW1
     * areas: these doors run as panel doors (mode 6), held at 0 (nothing starts it) while locked and a trigger is not done. */
    if (*(volatile s32 *)(area + 0x11c) >= 197)
        for (i = 0; i < n; i++) {
            u8 *o = tab[i].obs, *grp = *(u8 *volatile *)(o + 0x1c);
            if (tab[i].door && *(u8 *volatile *)(o + 0x34) && grp && *(volatile u8 *)(grp + 0xf) > 0) {
                tab[i].word |= W_DROIDTRIG; droidtrig(o);
            }
        }
    /* #104 a gadget with only ,trigger objects (Kamino_A walkwaycam: trigger legolight01_timera, camera_spline doorcam1). LSW1
     * plays a gadget once when its triggers are done and marks it played (0x294ffc); its camera shot runs whatever the object
     * count (0x292cc8: snap 0x292d1c when start and blend-in are 0, shot 0x235a78 at 0x292dc4). The PSP starts it from mode 5
     * at state 0 (0x18c510): 0x188408 plays its own group (+0x20), here none, so the state never leaves 0 and it starts again
     * every frame; each start snaps the camera (0x188180 -> 0x10681c at 0x18820c), so every camera blend in the area was cut,
     * and the shot itself never runs (0x188218 returns on a null +0x20 before 0x10640c). LSW1 areas: on the first frame its
     * triggers are done such a gadget is held at mode 0 and its shot is started here (as 0x1882a8..0x1882bc). */
    if (*(volatile s32 *)(area + 0x11c) >= 197)
        for (i = 0; i < n; i++) {
            u8 *o = tab[i].obs, *grp = *(u8 *volatile *)(o + 0x1c);
            if (!tab[i].door && !(tab[i].word & (W_RELOCK | W_COMPLETE)) && !*(u8 *volatile *)(o + 0x20) && grp
                && *(volatile u8 *)(grp + 0xf) > 0) { tab[i].word |= W_ONCE; tab[i].was = 0; }
        }
    /* #160 a gadget started by its ,trigger objects (mode 5) with a part already at the end of its animation. LSW1 plays such a
     * gadget once when its triggers are done, whatever its animations show (0x294ffc). The PSP starts it from mode 5 only at
     * state 0 (0x18c510), and its state is 2 as soon as any part is past frame 1 (0x1e8b84). Grievous_A's rubble
     * (trigger blast_2_blowup1; blast_3_b1-9 and blast_3_b_col1, whose animation stood at its end frame 64 from area start until #205)
     * never fell: chain 5 (the same parts) never ended, and the Force-built platform blast_3_c (5,2) to Commander Cody never
     * came up. LSW1 areas, gadgets outside a chain (+0x88 == -1): on the first frame its triggers are done, such a gadget still
     * at state 2 is played (0x188408). */
    if (*(volatile s32 *)(area + 0x11c) >= 197)
        for (i = 0; i < n; i++) {
            u8 *o = tab[i].obs, *grp = *(u8 *volatile *)(o + 0x1c), *own = *(u8 *volatile *)(o + 0x20);
            if (!tab[i].door && *(volatile s8 *)(o + 0x88) == -1      /* no chain: a chain step is started by its chain */
                && !(tab[i].word & (W_RELOCK | W_COMPLETE | W_ONCE | W_SURFACE | W_NORMAL | W_DROIDTRIG))
                && own && *(volatile u8 *)(own + 0xf) > 0 && grp && *(volatile u8 *)(grp + 0xf) > 0
                && *(volatile u8 *)(o + 0x77) == 5) { tab[i].word |= W_TRIGPLAY; tab[i].was = 0; }
        }
    for (i = 0; i < n; i++) {
        u8 *line = *(u8 *volatile *)(tab[i].obs + 0x34); const float *at; float best = 0.04f, d;
        if (!tab[i].door || !(*(volatile u32 *)(tab[i].obs + 0x70) & 0xc) || !line) continue;
        at = *(const float *volatile *)(line + 8); near = 0;
        for (k = 0; at && k < n; k++) {
            e = &tab[k];
            if (k != i && (d = apart((const float *)(e->obs + 0x10), at)) < best) { best = d; near = e; }
        }
        if (near) near->panel = 1;
    }
}
/* the samples the area has to load (from l1_sfx_preload.c, after the engine marked its own list): obstacles are parsed before that */
static void want(int id, void (*list)(s32 *, void (*)(s32)), void (*mark)(s32))
{
    s32 ids[2];
    if (id < 0) return;
    ids[0] = id; ids[1] = -1; list(ids, mark);
}
void lsw1_obsfx_want(u8 *area, void (*list)(s32 *, void (*)(s32)), void (*mark)(s32))
{
    int i, k, cnt = *(volatile s32 *)(area + 0x1cc), opens = 0, closes = 0, panel = 0; u8 **obs = *(u8 ***)(area + 0x250); obsfx *e;
    /* Yoda's hover (lsw1_moves.c): LSW1 asks for these with the character (0x26d200), LSW2 does not know two of them */
    want(GAMEO_sfx_id("Yoda_IntoHover"), list, mark); want(GAMEO_sfx_id("Yoda_HoverLp"), list, mark); want(GAMEO_sfx_id("Yoda_OutHover"), list, mark);
    /* the grapple: LSW2 asks for LSW1's sound (0x1cd4b4) but has no such sample; LSW1 has it loaded everywhere */
    want(GAMEO_sfx_id("ZipUp"), list, mark);
    k = *(volatile s32 *)(area + 0x11c);                  /* guns set by lsw1_moves.c after the samples are chosen */
    if (k == 265 || k == 266) want(GAMEO_sfx_id("GC_GunshipDeath"), list, mark);
    if (k == 265 || k == 266) want(GAMEO_sfx_id("GC_GunshipBlasterFire"), list, mark);
    if (k >= 205 && k <= 208) want(GAMEO_sfx_id("StapEngLp"), list, mark);
    if (k == 268) want(GAMEO_sfx_id("Dog_JediStFighterEngLp"), list, mark);
    if (k == 268) want(GAMEO_sfx_id("Dog_JediStFighterGun"), list, mark);
    /* steps (lsw1_steps.c) */
    want(GAMEO_sfx_id("FS_JWalkS"), list, mark); want(GAMEO_sfx_id("FS_DWalkS"), list, mark); want(GAMEO_sfx_id("FS_PWalkM"), list, mark);
    if ((k >= 241 && k <= 250) || k == 258 || k == 259) { want(GAMEO_sfx_id("FS_JWalkM"), list, mark); want(GAMEO_sfx_id("FS_DWalkM"), list, mark); }
    if ((k >= 241 && k <= 250)) { want(GAMEO_sfx_id("FS_JLandM"), list, mark); want(GAMEO_sfx_id("FS_DLandM"), list, mark); }
    if (k >= 205 && k <= 208) want(GAMEO_sfx_id("FS_CreaRun"), list, mark);
    if (k >= 282 && k <= 285) want(GAMEO_sfx_id("Kas_Walker_FS"), list, mark);
    if (k < 197) want(GAMEO_sfx_id("Dex_WaitBotMoveLp"), list, mark);      /* the Diner: lsw1_crowd.c */
    if (cnt < 0 || cnt > MAXOBS) return;
    for (i = 0, e = tab; i < ntab; i++, e++) {
        for (k = 0; k < cnt && obs[k] != e->obs; k++) ;
        if (k == cnt) continue;
        want(e->open, list, mark); want(e->open1, list, mark); want(e->close, list, mark); want(e->anim, list, mark);
        if (e->door && e->open == NONE) opens = 1;
        if (e->door && e->close == NONE) closes = 1;
        if (*(volatile u32 *)(e->obs + 0x70) & 0xc) panel = 1;
    }
    if (opens) { want(GAMEO_sfx_id("DoorOpen"), list, mark); want(GAMEO_sfx_id("SwPPad"), list, mark); }
    if (closes) want(GAMEO_sfx_id("DoorClose"), list, mark);
    if (panel) { want(GAMEO_sfx_id("DPanelAct"), list, mark); want(GAMEO_sfx_id("DPanelDis"), list, mark); }
}
static void play(int id, u8 *obs) { if (id >= 0) GAMEO_sfx_play(id, (float *)(obs + 0x10)); }
static void started(obsfx *e, int opening)
{
    float *pos = (float *)(e->obs + 0x10);
    if (opening) {
        if (e->open == NONE && e->door) GAMEO_sfx_name(e->panel ? "DPanelAct" : e->small ? "SwPPad" : "DoorOpen", pos);
        else play(e->open, e->obs);
        play(e->open1, e->obs);
    } else if (e->door) {
        if (e->close != NONE) play(e->close, e->obs);
        else if (e->panel) GAMEO_sfx_name("DPanelDis", pos);
        else if (!e->small) GAMEO_sfx_name("DoorClose", pos);
    }
}
/* LSW1 0x293c08: at rest the obstacle stays locked until every player (no computer partner, +0x290 = -1) is in range */
static void wait_for_all(obsfx *e, int now)
{
    u8 *c; int i, missing = 0; volatile u32 *flags = (volatile u32 *)(e->obs + 0x70);
    for (i = 0; i < 2; i++) {
        c = (u8 *)GAME_players[i];
        if (!c || *(volatile s8 *)(c + 0x290) == -1) continue;
        if (apart((const float *)(c + 0x6c), (const float *)(e->obs + 0x10)) >= *(volatile float *)(e->obs + 0x40)) missing = 1;
    }
    if (missing && !now && !(*flags & 1)) { *flags |= 1; e->held = 1; }
    else if (!missing && e->held) { *flags &= ~1u; e->held = 0; }
}
/* LSW1 0x292e70 / 0x293e18: a player stands on the obstacle's surface (ter_type) or touches it */
static int touched(u8 *obs, int grounded)
{
    u8 *c; int i, ter = *(volatile s8 *)(obs + 0x86);
    for (i = 0; i < 8; i++) {
        c = (u8 *)GAME_players[i];
        if (!c || *(volatile u8 *)(c + 0x29b)) continue;
        if (grounded && !*(volatile u8 *)(c + 0x291)) continue;
        if (*(volatile u8 *)(c + 0xf2e) && *(volatile s8 *)(c + 0x690) == ter) return 1;
        if (*(volatile u8 *)(c + 0x291) && *(volatile s8 *)(c + 0xd81) == ter) return 1;
    }
    return 0;
}
extern int GAMEO_gizmo_close(int zero, u8 *obs);        /* 0x1884ac */
extern void GAMEO_gizmo_play(int zero, u8 *obs, int a2, int a3);   /* 0x188408 */
extern int GAMEO_same(u8 *special_handle, u8 *object);  /* 0x16818 */
/* force_complete (LSW1 0x2948b0 / 0x294b68 -> 0x2b6e78): the Force objects of a gadget that plays are done for good */
static void complete(u8 *obs)
{
    u8 *area = GAMEO_area, *group = *(u8 *volatile *)(obs + 0x20), *o, *sp; int k, i, n = *(volatile s32 *)(area + 0x7fc);
    if (!group) return;
    for (k = 0, o = *(u8 *volatile *)(group + 0x14); k < group[0xf]; k++, o += 0x1c) {
        if (*(volatile u32 *)(o + 0xc)) continue;       /* it has an animation of its own: played, not completed */
        for (i = 0, sp = *(u8 *volatile *)(area + 0x7f8); i < n; i++, sp += 200)
            if (GAMEO_same(sp + 0xc, o)) { *(volatile u16 *)(sp + 0x20) = (*(volatile u16 *)(sp + 0x20) & 0xefff) | 0x100; break; }
    }
}
/* #122 a trigger gadget (W_ONCE / W_TRIGPLAY) that was played stays played when its area is entered again. LSW1 saves one bit
 * per obstacle with the area when it is left: a gadget's played mark (0x292708: +0x23, set by 0x2948b0 as it starts), and
 * puts it back at its end on the way in, mark set, with no play and no camera shot (0x292458 -> 0x294b68). The PSP does the
 * same (0x188b24 -> 0x18853c at 0x1887ec, which also sets +0x8b bit 0x10), but its test 0x188ab4 wants the gadget at rest
 * (state 2). Factory_D's target gadgets hold pot_a, the bucket, which a chain keeps moving: never saved, so on every return
 * the target still counted as hit, the gadget at state 0 played again and its camera (shot1_cam / shot2_cam, 3.5 s) ran.
 * A saved one came back at state 2 with its triggers done, which #160 (trigplay) took for one that was never played. */
static int timed(u8 *obs) { int i; for (i = 0; i < rs_n; i++) if (rs[i].obs == obs) return 1; return 0; }    /* reset_anims (#23) */
static u8 *sv_obs;
void lsw1_obs_saved_pre(u32 *regs) { sv_obs = (u8 *)regs[W_A0]; }         /* wrap 0x188bb4: jal 0x188ab4(obstacle) in the area save */
void lsw1_obs_saved_post(u32 *regs)
{
    int i;
    if (regs[W_V0] || !GAMEO_area || *(volatile s32 *)(GAMEO_area + 0x11c) < 197) return;
    for (i = 0; i < ntab; i++)
        if (tab[i].obs == sv_obs) {
            if (tab[i].live && (tab[i].word & (W_ONCE | W_TRIGPLAY)) && tab[i].was && !timed(sv_obs)) regs[W_V0] = 1;
            return;
        }
}
static void returned(obsfx *e)                         /* put back at its end by 0x1887ec: played; nothing starts it any more */
{
    u8 *o = e->obs;
    if (e->was || !(*(volatile u8 *)(o + 0x8b) & 0x10) || timed(o)) return;
    e->was = 1;
    if (*(volatile u8 *)(o + 0x77)) { e->m77 = *(volatile u8 *)(o + 0x77); *(volatile u8 *)(o + 0x77) = 0; }
}
/* obstacle words LSW2 does not have; LSW1 areas only */
static void words(obsfx *e)
{
    u8 *obs = e->obs; int state = *(volatile s32 *)(obs + 0x24), locked = *(volatile u8 *)(obs + 0x8b) & 2;
    if (e->word & W_SURFACE) {                          /* +0x77: what starts it (4 = surface, 0 = nothing) */
        if (e->door) {                                  /* LSW1 doors: not while locked; shut again when nobody is on the surface */
            *(volatile u8 *)(obs + 0x77) = locked ? 0 : 4;
            if (!locked && state == 2 && *(volatile u8 *)(obs + 0x76) && !touched(obs, 0)) GAMEO_gizmo_close(0, obs);
        } else if (e->word & W_GROUND) *(volatile u8 *)(obs + 0x77) = touched(obs, 1) ? 4 : 0;
    }
    if (e->word & W_RELOCK) {                           /* Kamino_F's lift: shut again = locked again, its panel works anew (0x293f64) */
        if (state) e->was = 1;
        else if (e->was) { e->was = 0; *(volatile u8 *)(obs + 0x8b) |= 2; }
    }
    if ((e->word & W_NORMAL) && !locked) { *(volatile u8 *)(obs + 0x77) = 3; *(volatile u8 *)(obs + 0x76) = 1; }   /* unlocked: opens by range, shuts again */
    if (e->word & W_COMPLETE) { if (state && !e->was) complete(obs); e->was = state != 0; }
    if (e->word & W_DROIDTRIG) droidtrig(obs);         /* #107 (lsw1_obsfx_start) */
    if (e->word & (W_ONCE | W_TRIGPLAY)) returned(e);  /* #122 */
    if (e->word & W_ONCE) once(e);                     /* #104 (lsw1_obsfx_start) */
    if (e->word & W_TRIGPLAY) trigplay(e);             /* #160 (lsw1_obsfx_start) */
}
/* #104: first frame its triggers are done: held at mode 0 (LSW1's played) and its camera shot started, as 0x188180 does it
 * for a gadget with objects: 0x10640c(spline +0x30, 1, 0; start +0x44, end +0x48, blend-in +0x4c, blend-out +0x50). A start
 * by the gizmo update earlier in this frame (0xf55c8, before 0xf56e0) only snapped the camera, which the shot does anyway. */
static void once(obsfx *e)
{
    u8 *o = e->obs; bh_args a = BH_ARGS0; bh_ret r;
    if (e->was || !GAMEO_triggers_done(o)) return;
    e->was = 1; e->m77 = *(volatile u8 *)(o + 0x77); *(volatile u8 *)(o + 0x77) = 0;
    if (!*(u8 *volatile *)(o + 0x30)) return;
    a.i[0] = *(volatile u32 *)(o + 0x30); a.i[1] = 1; a.i[2] = 0;
    a.f[0] = *(volatile float *)(o + 0x44); a.f[1] = *(volatile float *)(o + 0x48);
    a.f[2] = *(volatile float *)(o + 0x4c); a.f[3] = *(volatile float *)(o + 0x50);
    bh_call((void *)GAMEO_cam_shot, &a, &r);
}
/* area restart (lsw1_cmds.c l1_area_reinit): the Force records are reset, so a W_ONCE / W_TRIGPLAY gadget plays again once its
 * triggers are done again, as after LSW1's obstacle reset. Only obstacles of this area's list: the table still holds the last
 * area's until lsw1_obsfx_start. */
void lsw1_obsfx_reinit(u8 *area)
{
    int i, k, cnt; u8 **list;
    if (!area) return;
    cnt = *(volatile s32 *)(area + 0x1cc); list = *(u8 ***)(area + 0x250);
    if (cnt < 0 || cnt > MAXOBS || !list) return;
    for (i = 0; i < ntab; i++) {
        obsfx *e = &tab[i];
        if (!(e->word & (W_ONCE | W_TRIGPLAY)) || !e->was) continue;
        for (k = 0; k < cnt && list[k] != e->obs; k++) ;
        if (k == cnt) continue;
        if (e->m77) *(volatile u8 *)(e->obs + 0x77) = e->m77;
        e->was = 0; e->m77 = 0;
    }
    fresh = 1;                     /* the restart puts doors and gadgets back: no sounds for that, as on a new area */
}
/* #160: first frame its triggers are done. At state 0 the gizmo update plays it itself (0x18c510); at state 2 it never would,
 * so it is played here (0x188408(0, obstacle, 1, 0), as mode 5 does at 0x18c5c4). Once only, as LSW1 marks it played. */
static void trigplay(obsfx *e)
{
    u8 *o = e->obs;
    if (e->was || *(volatile u8 *)(o + 0x77) != 5 || !GAMEO_triggers_done(o)) return;
    e->was = 1;
    if (*(volatile s32 *)(o + 0x24) == 2) GAMEO_gizmo_play(0, o, 1, 0);
}
/* #107: a droid door with a Force-built ,trigger runs as a panel door (mode 6), held at 0 (nothing starts it) while locked
 * and a trigger is not done */
static void droidtrig(u8 *obs)
{
    *(volatile u8 *)(obs + 0x77) = (!(*(volatile u8 *)(obs + 0x8b) & 2) || GAMEO_triggers_done(obs)) ? 6 : 0;
}
/* 0x18bbc8, LSW2's doors open for the camera too (LSW1: not with no_camera_trigger) */
int lsw1_obs_nocam(u8 *obs)
{
    int i;
    for (i = 0; i < ntab; i++) if (tab[i].obs == obs) return tab[i].live && (tab[i].word & W_NOCAM);
    return 0;
}
/* door_become_normal (two doors of Kamino_D): the panel only unlocks the door, which then opens for whoever comes near and shuts again; every
 * other one opens at once and stays open. LSW1 0x285df8; here the pre of jal 0x188408(0, obstacle, 1, 0) in the panel action 0x1704c4 */
void lsw1_obs_panel(u32 *regs)
{
    int i;
    for (i = 0; i < ntab; i++) if (tab[i].obs == (u8 *)regs[5]) { if (tab[i].live && (tab[i].word & W_NORMAL)) regs[W_SKIP] = 1; return; }
}
/* once per frame in an LSW1 area (from lsw1_autohint_pre) */
/* the engine of every STAP (LSW1 0x291000; Gungan levels only) */
extern u8 *volatile GAMEW_chars; extern volatile s32 GAMEW_nchars;      /* 0x25c558 / 0x25de9c */
static __attribute__((noinline)) void stap_engines(void)
{
    u8 *c; int i;
    for (i = 0; i < GAMEW_nchars; i++) {
        c = GAMEW_chars + i * 0xf68;
        if ((*(volatile u32 *)(c + 0x20c) & 1) && *(volatile s16 *)(c + 0xf22) == 248) GAMEO_sfx_name("StapEngLp", (float *)(c + 0x90));
    }
}
extern volatile s32 GAMEA2_cur_area_id;                 /* 0x0025c41c */
/* Door collision. LSW1's doors are solid while shut: their collision is a terrain platform that LSW1 moved with the door's
 * opening animation (IABL). LSW2 does not drive platforms from IABL animations, and with the platforms kept the player
 * still walked through a locked door (build/test/door_states.py), so the build deletes them (terfix.door_unlink) and the
 * collision is done here instead: every special named door* that has an anim instance (special +0xc4) is a slab, its
 * object's local bounds (special +0x80 min, +0x90 max) placed by its matrix (special +0x00). While the door is shut
 * (anim not playing, time +0x4c at the first frame) every player inside the slab (grown by CHAR_R) is pushed
 * back out along the slab's thinnest local axis; once it starts to open nothing is stopped. LSW1 areas and the Diner
 * only (lsw1_obsfx_frame's caller). */
extern u8 *volatile GAMEW_chars; extern volatile s32 GAMEW_nchars;      /* 0x25c558 / 0x25de9c, 0xf68 each */
#define DC_MAX 64
#define CHAR_R 0.14f
static struct { u8 *spec, *rec; float lo[3], hi[3]; } dc[DC_MAX];
static int dc_n; static u8 *dc_area, *dc_disp;
static void doorcol_bind(u8 *area)
{
    u8 *scene, *disp = 0, *sp, *e, *rec; const char *nm; int ns, k, a;
    dc_n = 0; dc_area = area;
    if ((scene = *(u8 *volatile *)(area + 0x144))) disp = *(u8 *volatile *)(scene + 0x1b8);
    dc_disp = disp;
    if (!disp) return;
    ns = *(volatile s32 *)(disp + 0x6c); sp = *(u8 *volatile *)(disp + 0x70);
    if (!sp || ns <= 0 || ns > 4000) return;
    for (k = 0; k < ns && dc_n < DC_MAX; k++) {
        e = sp + k * 0xd0; nm = *(const char *volatile *)(e + 0xb4); rec = *(u8 *volatile *)(e + 0xc4);
        if (!nm || (u32)rec < 0x08800000 || (u32)rec >= 0x0c000000) continue;
        if ((nm[0] | 0x20) != 'd' || (nm[1] | 0x20) != 'o' || (nm[2] | 0x20) != 'o' || (nm[3] | 0x20) != 'r') continue;
        dc[dc_n].spec = e; dc[dc_n].rec = rec;
        for (a = 0; a < 3; a++) { dc[dc_n].lo[a] = ((volatile float *)(e + 0x80))[a]; dc[dc_n].hi[a] = ((volatile float *)(e + 0x90))[a]; }
        if (dc[dc_n].hi[0] - dc[dc_n].lo[0] < 0.01f && dc[dc_n].hi[2] - dc[dc_n].lo[2] < 0.01f) continue;   /* no extent */
        dc_n++;
    }
}
/* local = R^T (p - t) for a row-vector matrix (rows 0..2 = local axes in the world, row 3 = position) */
static __attribute__((noinline)) void to_local(const volatile float *m, const float *p, float *l)
{
    float d0 = p[0] - m[12], d1 = p[1] - m[13], d2 = p[2] - m[14]; int a;
    for (a = 0; a < 3; a++) {
        const volatile float *r = m + 4 * a; float n = r[0] * r[0] + r[1] * r[1] + r[2] * r[2];
        l[a] = n > 1e-6f ? (d0 * r[0] + d1 * r[1] + d2 * r[2]) / n : 0.0f;
    }
}
static void doorcol_push(int i, u8 *c)
{
    const volatile float *m = (const volatile float *)dc[i].spec; volatile float *pos = (volatile float *)(c + 0x6c);
    float p[3], l[3], lo, hi, best = 1e9f, nl[3]; int a, ax = -1, sgn = 1;
    p[0] = pos[0]; p[1] = pos[1]; p[2] = pos[2];
    to_local(m, p, l);
    if (l[1] < dc[i].lo[1] - 0.5f || l[1] > dc[i].hi[1]) return;                 /* above or well below the slab */
    for (a = 0; a < 3; a += 2) {                                                   /* local x and z only */
        lo = dc[i].lo[a] - CHAR_R; hi = dc[i].hi[a] + CHAR_R;
        if (l[a] <= lo || l[a] >= hi) return;                                     /* outside */
        if (l[a] - lo < best) { best = l[a] - lo; ax = a; sgn = -1; }
        if (hi - l[a] < best) { best = hi - l[a]; ax = a; sgn = 1; }
    }
    if (ax < 0) return;
    nl[0] = l[0]; nl[1] = l[1]; nl[2] = l[2];
    nl[ax] = sgn > 0 ? dc[i].hi[ax] + CHAR_R : dc[i].lo[ax] - CHAR_R;
    for (a = 0; a < 3; a++) p[a] = m[12 + a] + nl[0] * m[a] + nl[1] * m[4 + a] + nl[2] * m[8 + a];
    for (a = 0; a < 3; a++) { pos[a] = p[a]; ((volatile float *)(c + 0x90))[a] = p[a]; }   /* current and previous */
}
extern volatile s32 GAME_next_level;                    /* 0x25c420: next area, -1 none */
#define IN_RAM(p) ((u32)(p) >= 0x08800000 && (u32)(p) < 0x0c000000)
static int dc_settle; static u8 *dc_seen;
extern u8 *volatile GAMEO_p1;                            /* 0x25c0fc: player 1's active character (0 while loading) */
static void doorcol_frame(void)
{
    int i, k; u8 *area = GAMEO_area, *r;
    /* while an area loads, and for half a second after, nothing is touched: right after the switch the old area's
     * characters can still be listed while their memory already holds the new area's terrain (writing a "position"
     * there corrupted the platform records: crash at 0x668a0 on entering the Diner). Only the players are pushed, and
     * only after the area has been loaded (player 1's character set, no area change pending) for two seconds. */
    if (!IN_RAM(area) || GAME_next_level != -1 || !IN_RAM(GAMEO_p1) || area != dc_seen) {
        dc_area = 0; dc_n = 0; dc_settle = 120; dc_seen = area; return;                         /* loading or just loaded */
    }
    if (dc_settle > 0) { dc_settle--; return; }
    if (area != dc_area || (*(u8 *volatile *)(area + 0x144) && *(u8 *volatile *)(*(u8 *volatile *)(area + 0x144) + 0x1b8) != dc_disp)) doorcol_bind(area);
    for (i = 0; i < dc_n; i++) {
        r = dc[i].rec;
        if (!IN_RAM(r) || !IN_RAM(dc[i].spec)) continue;
        if ((*(volatile u32 *)(r + 0x50) & 1) || *(volatile float *)(r + 0x4c) > 1.001f) continue;   /* opening / open / closing */
        for (k = 0; k < 8; k++) {
            u8 *c = (u8 *)GAME_players[k]; const volatile float *m = (const volatile float *)dc[i].spec, *pp;
            float dx, dz;
            if (!IN_RAM(c) || !IN_RAM(c + 0xf68) || *(volatile u8 *)(c + 0x29b)) continue;            /* none / dead */
            pp = (const volatile float *)(c + 0x6c); dx = pp[0] - m[12]; dz = pp[2] - m[14];
            if (dx * dx + dz * dz > 4.0f) continue;                                                  /* not near this door */
            doorcol_push(i, c);
        }
    }
}

void lsw1_obsfx_frame(void)
{
    obsfx *e; int i, k, n, now; u8 *group, *o, *inst;
#ifdef LSW1_DOORCOL                    /* only with terfix LSW1_UNLINK_DOOR_TER=1: LSW1's own door platforms are kept by default */
    doorcol_frame();
#endif
    if (GAMEA2_cur_area_id >= 205 && GAMEA2_cur_area_id <= 208) stap_engines();
    rs_frame();
    for (e = tab, i = 0; i < ntab; i++, e++) {
        if (e->live && e->word) words(e);
        if (!e->live || !(group = *(u8 *volatile *)(e->obs + 0x20))) continue;
        /* #59: a hidden obstacle makes no sound. LSW1 starts an auto_start gadget only when its chain step comes up
         * (0x291ff4); the PSP shows one step of a chain (0x188c9c: 0x187948 sets +0x8b bit 0 on the others) but keeps
         * running a hidden step's auto_start animation (0x18c158), silently in LSW2. Negotiations_A's hanging lifts
         * (chain 3 / 4 step 2, sfx_animating NegC_HangPlat, a loop) sounded from area start before being built.
         * A finished chain step is hidden in the frame its animation stops (0x18ddd0 -> 0x187948 at 0x18e278, before this
         * runs): its close sound still plays then, as below. */
        if (*(volatile u8 *)(e->obs + 0x8b) & 1) {
            if (e->state == 1 && !e->door) play(e->close, e->obs);
            e->state = 0; e->going = 0; continue;
        }
        n = group[0xf]; o = *(u8 *volatile *)(group + 0x14); now = 0;
        for (k = 0; k < n; k++, o += 0x1c) {
            inst = *(u8 *volatile *)(o + 0xc);
            if (!inst || !(*(volatile u32 *)(inst + 0x50) & 1) || (*(volatile u16 *)(*(u8 *volatile *)(o + 0x18) + 0x20) & 2)) continue;
            now = *(volatile s32 *)(inst + 0x40) < 0 ? 2 : 1; break;      /* sign of the playing speed */
        }
        if (e->all) wait_for_all(e, now);
        if (fresh) { e->state = now; continue; }                          /* what moves from the start was not opened */
        if (now && !e->state) started(e, now == 1);
        if (now && e->anim >= 0 && (GAMEO_sfx_loops(e->anim) || !e->going)) { play(e->anim, e->obs); e->going = 1; }
        if (!now) { if (e->state == 1 && !e->door) play(e->close, e->obs); e->going = 0; }
        e->state = now;
    }
    fresh = 0;
}

/* wrap 0x000c939c in the search for an enemy script by name (0xc9314), before the search in the global list: s2 = name. LSW1's
 * Attack, Storm and Defend differ from LSW2's scripts of the same name; LSW1 areas (197 and up) get LSW1's (install_globals). */
extern volatile s32 GAMEA2_cur_area_id;                 /* 0x0025c41c */
extern u8 *volatile GAME_cur_area;                      /* 0x0025c4a0 current area struct */
static int same_word(const char *a, const char *b) { for (; *b; a++, b++) if (low(*a) != *b) return 0; return !*a; }
void lsw1_script_name(u32 *regs)
{
    const char *n = (const char *)regs[18];
    if (!n || (GAMEA2_cur_area_id < 197 && !lsw1_obsfx_area(GAME_cur_area))) return;
    if (same_word(n, "attack")) n = "l1attack"; else if (same_word(n, "storm")) n = "l1storm"; else if (same_word(n, "defend")) n = "old_defend";
    else return;
    regs[18] = (u32)n;
}

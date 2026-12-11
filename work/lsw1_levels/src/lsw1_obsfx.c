/* lsw1_obsfx.c - sounds of LSW1's doors, lifts, platforms and panels.
 *
 * LSW1 names them in the area's .txt (obstacle words sfx, sfx_open, sfx_open1, sfx_close, sfx_animating) and plays them from
 * its obstacle code (0x2935a8 open, 0x293998 close, 0x2948b0 gadget, 0x293360 while moving), with default sounds for doors that
 * name none. LSW2's obstacle code has no sounds at all: LSW2 uses a separate file per area (<area>.sfx) that LSW1 has not got.
 * The words are read here while LSW2 parses the obstacle; a look at the obstacles once per frame plays them when an obstacle
 * starts to open or close, moves, or (gadgets) comes to rest. LSW2's own areas are never touched. */
#include "bh.h"
#include "bh_abi.h"
typedef struct { u8 *obs; s16 open, open1, close, anim; u8 door, small, panel, state, going, live, all, held, word, was; } obsfx;
enum { W_RELOCK = 1, W_NOCAM = 2, W_COMPLETE = 4, W_SURFACE = 8, W_GROUND = 16, W_NORMAL = 32 };
enum { NONE = -1, MUTE = -2, MAXOBS = 256 };
static obsfx tab[MAXOBS]; static int ntab, fresh;

extern volatile u32 GAME_players[8];                     /* 0x002498dc */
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
void lsw1_obsfx_frame(void)
{
    obsfx *e; int i, k, n, now; u8 *group, *o, *inst;
    if (GAMEA2_cur_area_id >= 205 && GAMEA2_cur_area_id <= 208) stap_engines();
    for (e = tab, i = 0; i < ntab; i++, e++) {
        if (e->live && e->word) words(e);
        if (!e->live || !(group = *(u8 *volatile *)(e->obs + 0x20))) continue;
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

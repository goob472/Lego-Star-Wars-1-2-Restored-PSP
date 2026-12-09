/* lsw1_cmds.c - LSW1 AI-script commands the LSW2 PSP engine dropped, and LSW1 door triggers (doortrigger_start
 * blocks, which the PSP .txt parser does not know). Spec: work/lsw1_areacode/analysis_script_cmds.md.
 * Tables: wraps of 0x1ae3c8 / 0x1ae3bc copy the registered tables (0x255694: 135 x {name, eval, resolve};
 * 0x255cf4: 166 x {name, fn}) and append ours. Per frame: l1cmd_frame() (from lsw1_autohint_post).
 * Unknown condition lines are dropped by the PSP parser (0xc9f48), so without these the scripts silently skip them. */
#include "lsw1_area.h"
#include "lsw1_cmds.h"
#include "lsw1_pod.h"
#include "lsw1_hud.h"
#include "lsw1_cmds2.h"
#include "lsw1_setpiece.h"

extern u8 *volatile GAMEL1_pchar[2];
extern void GAMEL1_gizmo_lock(const char *name, u8 *g);
extern void GAMEL1_gizmo_unlock(const char *name, u8 *g);
extern void GAMEL1_gizmo_close(const char *name, u8 *g);
extern void GAMEL1_gizmo_pos(u8 *g, float *out3);
extern float GAMEL1_dist2(const float *a, const float *b, float *tmp3);
extern int GAMEL1_stricmp(const char *a, const char *b);
extern char *GAMEL1_stristr(const char *s, const char *sub);
extern u8 *GAMEL1_char_by_name(u32 aictx, const char *name);
extern char GAMEL1_ai_moveto[], GAMEL1_door_resolve[], GAMEL1_act_adddebris[];
extern s32 GAMEL1_nav_locate(u8 *ter, float *pos, u8 *rec, float *outpos);   /* 0x1f58dc */
extern char l1c_gz_active[], l1c_player_on_dt[], l1c_either_on_dt[];
extern char l1a_goto_dt[], l1a_reset_dt[], l1a_set_door_fin[], kb2_boulder_section[];
void *memset(void *, int, unsigned);

#define GZ_STATE(g)  (*(volatile s32 *)((u8 *)(g) + 0x24))   /* 0 start/closed, 2 end/open (0x1880f8, 0x1b5c80) */
#define GZ_OPENER(g) (*(u8 *volatile *)((u8 *)(g) + 0x38))   /* char that opened it (0x1b5d10) */
#define GZ_OPEN(g)   ((g) && GZ_STATE(g) != 0)
#define CR_POS(cr)   ((float *)((u8 *)(cr) + 0x130))

static u8 *cr_char(u8 *cr) { u8 **pp; if (!cr) return 0; pp = *(u8 ***)(cr + 0xac); return pp ? *pp : 0; }
static float l1_atof(const char *s)
{
    float v = 0.0f, d = 0.0f; int neg = 0;
    if (*s == '-') { neg = 1; s++; }
    for (; *s; s++) {
        if (*s == '.') { d = 1.0f; continue; }
        if (*s < '0' || *s > '9') break;
        if (d != 0.0f) { d *= 0.1f; v += (float)(*s - '0') * d; } else v = v * 10.0f + (float)(*s - '0');
    }
    return neg ? -v : v;
}

/* ---------------- door triggers (= LSW1 config parse 0x2a75d0 + update 0x294650) ---------------- */
typedef struct l1_dt { const l1_dt_def *def; u8 *door, *pad[DT_MAXPAD], *force[2]; u8 done; float resv[DT_MAXPAD]; } l1_dt;
#define L1_MAX_DT 8
static l1_dt g_dt[L1_MAX_DT]; static int g_ndt;
/* accessors keep the array address in one lui/addiu pair (inject.py's relocation probe cannot follow a hoisted lui
 * that is only used through addu) */
__attribute__((noinline)) static l1_dt *dt_at(int i) { return &g_dt[i]; }
static u8 *g_b_area; static s32 g_b_id = -1; static void *g_b_gz;

typedef struct { u8 *cr; l1_dt *dt; s8 pad; float wait; float tgt[3]; } l1_ai;
#define L1_MAX_AI 24
static l1_ai g_ai[L1_MAX_AI];
__attribute__((noinline)) static l1_ai *ai_at(int i) { return &g_ai[i]; }

static void l1_bind(void)   /* (re)bind door-trigger records and reset per-creature state on area change */
{
    u8 *a = GAME_cur_area; s32 id; void *gz; int i, k;
    if (!a) { g_ndt = 0; return; }
    id = *(volatile s32 *)(a + 0x11c); gz = *(void *volatile *)(a + 0x250);
    if (a == g_b_area && id == g_b_id && gz == g_b_gz) return;
    g_b_area = a; g_b_id = id; g_b_gz = gz;
    memset(g_ai, 0, sizeof g_ai); g_ndt = 0;
    for (i = 0; i < l1_dt_ndefs && g_ndt < L1_MAX_DT; i++) {
        const l1_dt_def *d = &l1_dt_defs[i]; l1_dt *t = dt_at(g_ndt);
        if (d->area != id) continue;
        memset(t, 0, sizeof *t); t->def = d;
        if (!(t->door = GAMEL1_gizmo_find(a, d->door))) continue;
        for (k = 0; k < d->npads; k++) t->pad[k] = GAMEL1_gizmo_find(a, d->pad[k]);
        for (k = 0; k < d->nforce; k++) t->force[k] = GAMEL1_special_find(a, d->force[k], 0);
        g_ndt++;
    }
}
static l1_dt *dt_by_door(const char *door)
{
    int i; l1_bind();
    if (door) for (i = 0; i < g_ndt; i++) if (GAMEL1_stricmp(dt_at(i)->def->door, door) == 0) return dt_at(i);
    return 0;
}
static void dt_frame(float dt)
{
    int i, k, n;
    for (i = 0; i < g_ndt; i++) {
        l1_dt *t = dt_at(i); const l1_dt_def *d = t->def; int need = d->npads;
        for (k = 0; k < d->npads; k++) { t->resv[k] -= dt; if (t->resv[k] < 0.0f) t->resv[k] = 0.0f; }
        if (t->done) continue;
        if (GAME_freeplay && d->fp_count > 0 && d->fp_count < need) need = d->fp_count;
        for (n = 0, k = 0; k < d->npads; k++) if (GZ_OPEN(t->pad[k])) n++;
        if (n < need) continue;
        for (k = 0; k < d->nforce; k++) if (t->force[k] && !L1_SPECIAL_DONE(t->force[k])) break;
        if (k < d->nforce) continue;
        GAMEL1_gizmo_unlock(0, t->door);
        GAMEL1_obstacle_play(0, t->door, 1, 0);
        if (!d->no_finish) {
            t->done = 1;
            for (k = 0; k < d->npads; k++) if (t->pad[k]) GAMEL1_obstacle_play(0, t->pad[k], 1, 0);
        }
    }
}
static l1_ai *ai_find(u8 *cr, int alloc)
{
    int i; l1_ai *fr = 0;
    if (!cr) return 0;
    l1_bind();
    for (i = 0; i < L1_MAX_AI; i++) { l1_ai *x = ai_at(i); if (x->cr == cr) return x; if (!x->cr && !fr) fr = x; }
    if (!alloc || !fr) return 0;
    memset(fr, 0, sizeof *fr); fr->cr = cr; fr->pad = -1;
    return fr;
}

/* ---------------- conditions (o32 impls behind the .S thunks) ---------------- */
u8 *l1r_doortrig(u32 aictx, const char *door) { (void)aictx; return (u8 *)dt_by_door(door); }
float l1c_gz_active_c(u8 *g, u8 *cr) { (void)cr; return GZ_OPEN(g) ? 1.0f : 0.0f; }
static int dt_on(const l1_dt *t, u8 *pc)
{
    int k; if (!t || !pc) return 0;
    for (k = 0; k < t->def->npads; k++) { u8 *p = t->pad[k]; if (p && GZ_OPEN(p) && GZ_OPENER(p) == pc) return 1; }
    return 0;
}
float l1c_player_on_dt_c(l1_dt *t, u8 *cr) { (void)cr; return dt_on(t, GAMEL1_pchar[0]) ? 1.0f : 0.0f; }
float l1c_either_on_dt_c(l1_dt *t, u8 *cr) { (void)cr; return (dt_on(t, GAMEL1_pchar[0]) || dt_on(t, GAMEL1_pchar[1])) ? 1.0f : 0.0f; }

/* ---------------- actions ---------------- */
int l1a_goto_dt_c(u8 *cr, char **argv, int argc, int first)       /* LSW1 0x2be4a0 */
{
    l1_ai *s; l1_dt *t; u8 *me; int i, best = -1; float bd = 3.4e38f, pp[3], tmp[3];
    if (!cr || !(s = ai_find(cr, 1))) return 1;
    if (first) {
        s->dt = 0; s->pad = -1; s->wait = 0.0f;
        for (i = 0; i < argc; i++) {
            char *w;
            if (GAMEL1_stricmp(argv[i], "name") == 0 && i + 1 < argc) s->dt = dt_by_door(argv[++i]);
            else if ((w = GAMEL1_stristr(argv[i], "waittime=")) != 0) s->wait = l1_atof(w + 9);
        }
    }
    if (!(t = s->dt)) return 1;
    me = cr_char(cr);
    if (t->done || GZ_OPEN(t->door)) {
        if (s->pad < 0 || s->wait <= 0.0f) { s->pad = -1; return 1; }
        s->wait -= GAME_dt; return 0;
    }
    if (s->pad >= 0) { u8 *p = t->pad[s->pad]; if (!p || (GZ_OPEN(p) && GZ_OPENER(p) && GZ_OPENER(p) != me)) s->pad = -1; }
    if (s->pad < 0) {
        for (i = 0; i < t->def->npads; i++) {
            u8 *p = t->pad[i]; float d;
            if (!p || t->resv[i] > 0.0f) continue;
            if (GZ_OPEN(p) && GZ_OPENER(p) && GZ_OPENER(p) != me) continue;
            GAMEL1_gizmo_pos(p, pp); d = GAMEL1_dist2(CR_POS(cr), pp, tmp);
            if (d < bd) { bd = d; best = i; }
        }
        if (best < 0) return 1;
        s->pad = (s8)best;
    }
    t->resv[s->pad] = 0.25f;
    GAMEL1_gizmo_pos(t->pad[s->pad], s->tgt);
    {   /* LSW1 creatures walk up onto the pad (its stand-on test presses it); PSP movers stall at the foot of a raised
         * pad: within 0.55 (xz) step the creature's char onto the pad top so the engine's own stand-on test fires */
        float *c = CR_POS(cr), dx = c[0] - s->tgt[0], dz = c[2] - s->tgt[2];
        u8 *p = t->pad[s->pad];
        if (me && dx * dx + dz * dz < 0.55f * 0.55f && !GZ_OPEN(p)) {
            static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };   /* char pos + previous/physics copies */
            int k;
            for (k = 0; k < 4; k++) {
                float *q = (float *)(me + off[k]);
                q[0] = s->tgt[0]; q[1] = s->tgt[1] + 0.2f; q[2] = s->tgt[2];
            }
        }
    }
    {
        /* The mover's third pointer is a 0x18-byte nav location record of the target (audit: LSW1 0x213088 / PSP
         * 0xda018 copy it into the creature; GoToDoorTrigger 0x2be4a0 passes the pad's located record). The PSP's
         * locator for a bare position is 0x1f58dc(ter = *(area+0x26c), pos, rec, 0), located = u16 rec+0xe bit 0
         * (as PSP 0x1c7960 does before 0xda018). Located: the creature routes over the nav mesh. Not located (pad off
         * the converted mesh): a clean empty record, the straight line the port walked before. */
        bh_args a = BH_ARGS0; bh_ret r; static u8 rec[0x18]; int k; u8 *ar = GAME_cur_area;
        for (k = 0; k < 0x18; k++) rec[k] = 0;
        if (ar && *(u8 *volatile *)(ar + 0x26c)) GAMEL1_nav_locate(*(u8 *volatile *)(ar + 0x26c), s->tgt, rec, 0);
        if (!(*(volatile u16 *)(rec + 0xe) & 1)) for (k = 0; k < 0x18; k++) rec[k] = 0;
        a.i[0] = (u32)cr; a.i[1] = (u32)s->tgt; a.i[2] = (u32)rec; a.i[3] = 1;
        a.f[0] = 0.0f; a.f[1] = 0.2f;
        bh_call((void *)GAMEL1_ai_moveto, &a, &r);
    }
    return 0;   /* LSW1 returned 1 (persistent mover); PSP movers are refreshed per frame */
}
int l1a_reset_dt_c(u8 *cr, char **argv, int argc, int first)      /* LSW1 0x2c8fd0 -> 0x2963b8 */
{
    int i, k; (void)cr;
    if (!first) return 1;
    for (i = 0; i + 1 < argc; i++) if (GAMEL1_stricmp(argv[i], "name") == 0) {
        l1_dt *t = dt_by_door(argv[++i]);
        if (!t) continue;
        t->done = 0;
        GAMEL1_gizmo_lock(0, t->door); GAMEL1_gizmo_close(0, t->door);
        for (k = 0; k < t->def->npads; k++) if (t->pad[k]) GAMEL1_gizmo_close(0, t->pad[k]);
    }
    return 1;
}
int l1a_set_door_fin_c(u8 *cr, char **argv, int argc, int first)  /* LSW1 0x2ccc18 */
{
    const char *door = 0; int on = 1, i; l1_dt *t; (void)cr;
    if (!first) return 1;
    for (i = 0; i < argc; i++) { if (GAMEL1_stricmp(argv[i], "FALSE") == 0) on = 0; else door = argv[i]; }
    if (door && (t = dt_by_door(door)) != 0) t->done = (u8)on;
    return 1;
}

/* test hook (inert unless a memory-only test writes a char pointer here): kill it exactly like the Kill action */
extern void GAMEL1_char_kill(u8 *c, s32 how);
static volatile u32 l1_test_kill;
void l1cmd_frame(void)
{
    float dt = GAME_dt;
    l1_bind();
    l1_hint_tick();
    if (l1_test_kill) { u8 *c = (u8 *)l1_test_kill; l1_test_kill = 0; GAMEL1_char_kill(c, 2); }
    dt_frame(dt);
    l1cmd2_frame();     /* ForceFreeze hold/release (lsw1_cmds2.c) */
}

/* ---------------- table registration (wrap PRE) ---------------- */
typedef struct { const char *name; void *eval; void *resolve; } l2_cond;
typedef struct { const char *name; void *fn; } l2_act;
#define N_NEW 32   /* x_cond / x_act below + lsw1_cmds2.c (3 conditions, 6 actions) */
static l2_cond g_cond[135 + N_NEW + 1];
static l2_act g_act[166 + N_NEW + 1];
#define NCOND ((int)(sizeof g_cond / sizeof g_cond[0]))
#define NACT ((int)(sizeof g_act / sizeof g_act[0]))

/* the extra entries as data tables (a long run of stores ran the compiler out of registers: it took $gp) */
static const l2_cond x_cond[] = {
    { "GadgetActive", (void *)l1c_gz_active, (void *)GAMEL1_door_resolve },
    { "DoorOpen", (void *)l1c_gz_active, (void *)GAMEL1_door_resolve },
    { "PlayerOnDoorTrigger", (void *)l1c_player_on_dt, (void *)l1r_doortrig },
    { "EitherPlayerOnDoorTrigger", (void *)l1c_either_on_dt, (void *)l1r_doortrig },
    { "RaceLap", (void *)l1p_c_racelap, 0 },
};
static const l2_act x_act[] = {
    { "GoToDoorTrigger", (void *)l1a_goto_dt },
    { "ResetDoorTrigger", (void *)l1a_reset_dt },
    { "SetDoorFinished", (void *)l1a_set_door_fin },
    { "BoulderSection", (void *)kb2_boulder_section },
    { "MakeExplosion", (void *)GAMEL1_act_adddebris },   /* same parser / behaviour as PSP AddDebris */
    { "CreatePod", (void *)l1p_a_createpod }, { "SetLapTime", (void *)l1p_a_setlaptime },
    { "MushroomCollapse", (void *)l1p_a_mushroom }, { "FollowSpline", (void *)l1p_a_followspline },
    { "FollowSock", (void *)l1p_a_followsock }, { "RaceOpponent", (void *)l1p_a_raceopp },
    { "SetPlayType", (void *)l1p_a_setplaytype }, { "UseCurrentSpeed", (void *)l1p_a_usecurspeed },
    { "Sebulba", (void *)l1p_a_sebulba },
};
#define NX(a) ((int)(sizeof a / sizeof a[0]))
typedef char l1_cond_fit[NX(x_cond) <= N_NEW ? 1 : -1];
typedef char l1_act_fit[NX(x_act) <= N_NEW ? 1 : -1];

void l1cmd_conds_pre(u32 *regs)
{
    const l2_cond *src = (const l2_cond *)regs[4]; int n = 0, k;
    if (!src) return;
    while (src[n].name && n < NCOND - N_NEW - 1) { g_cond[n] = src[n]; n++; }
    for (k = 0; k < NX(x_cond); k++) g_cond[n++] = x_cond[k];
    n = l1cmd2_add_conds(g_cond, n, NCOND - 1);
    g_cond[n].name = 0; g_cond[n].eval = 0; g_cond[n].resolve = 0;
    regs[4] = (u32)g_cond;
}
void l1cmd_acts_pre(u32 *regs)
{
    const l2_act *src = (const l2_act *)regs[4]; int n = 0, k;
    if (!src) return;
    while (src[n].name && n < NACT - N_NEW - 1) { g_act[n] = src[n]; n++; }
    for (k = 0; k < NX(x_act); k++) g_act[n++] = x_act[k];
    n = l1cmd2_add_acts(g_act, n, NACT - 1);
    g_act[n].name = 0; g_act[n].fn = 0;
    regs[4] = (u32)g_act;
}

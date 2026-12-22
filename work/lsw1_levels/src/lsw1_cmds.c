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
#include "lsw1_puzzles.h"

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
/* a pad counts while somebody is on it: LSW1 obstacle +0x18 & 0x80 is set on contact and cleared when he leaves (0x293764);
 * PSP pad states 0 up, 1 going down, 2 down, 3 coming back up (~16 frames after the last one stepped off, measured) */
#define GZ_PRESSED(g) ((g) && (GZ_STATE(g) == 1 || GZ_STATE(g) == 2))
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
typedef struct l1_dt { const l1_dt_def *def; u8 *door, *pad[DT_MAXPAD], *force[2]; u8 done, latched, m_door, m_pad[DT_MAXPAD];
                       float resv[DT_MAXPAD]; } l1_dt;   /* m_*: play modes (+0x76) before the latch */
#define L1_MAX_DT 8
static l1_dt g_dt[L1_MAX_DT]; static int g_ndt;
/* accessors keep the array address in one lui/addiu pair (inject.py's relocation probe cannot follow a hoisted lui
 * that is only used through addu) */
__attribute__((noinline)) static l1_dt *dt_at(int i) { return &g_dt[i]; }
static u8 *g_b_area; static s32 g_b_id = -1; static void *g_b_gz;

typedef struct { u8 *cr; l1_dt *dt; s8 pad; float wait; float tgt[3]; float snapt, lastd, stall, straight; } l1_ai;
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
/* LSW1 counts a pad only while somebody is in contact with it (+0x18 & 0x80, set by the contact scan 0x294118 for a
 * character that may open doors, +0x1038 & 1). The PSP pad's state also moves when another obstacle animates the same
 * piece: Maul_D's pad2 (the button platform the droidekas ride up on, OpenDoor "pad2" in StartDroidekas) carries
 * pad_gate1 / pad_gate2, the pieces of mini_pad_1 / mini_pad_2, and both pads read pressed with nobody on them; the
 * far_path trigger fired. So a pressed pad also needs a live character that may open doors (+0xf04 & 1, the PSP scan's
 * own test 0x18bc98; see l1_door_rights), activated (+0x20c & 0x1000, 0x18bc6c), on it: within 0.4 (xz) and 1.0 (height)
 * of its first piece (GAMEL1_gizmo_pos, which follows the animation: Maul_D's pads ride up on button_plat_2), or within
 * the pad's range + 0.1 of the point the engine's own press measures (0x18bc44: char +0x1ac to gizmo +0x10, the centre of
 * its pieces' box, against +0x40 = range squared; Negotiations_C's pod buttons have range 0.4). */
static float pin_sqrt(float v);
extern u8 *volatile GAMEL1S_chars; extern volatile s32 GAMEL1S_nchars;
static int pad_contact(u8 *p)
{
    u8 *arr = GAMEL1S_chars; s32 n = GAMEL1S_nchars, i; float pp[3], *pc = (float *)(p + 0x10), r;
    if (!p || !arr) return 0;
    if (n > 64) n = 64;
    GAMEL1_gizmo_pos(p, pp);
    r = *(volatile float *)(p + 0x40); r = (r > 0.0f ? pin_sqrt(r) : 0.0f) + 0.1f;
    for (i = 0; i < n; i++) {
        u8 *c = arr + i * 0xf68; float *q = (float *)(c + 0x6c), *e = (float *)(c + 0x1ac), dx, dy, dz;
        u32 live = *(volatile u32 *)(c + 0x20c);
        if (!(live & 1) || !(live & 0x1000) || *(volatile s8 *)(c + 0x29b) || !(*(volatile u32 *)(c + 0xf04) & 1)) continue;
        dx = q[0] - pp[0]; dy = q[1] - pp[1]; dz = q[2] - pp[2];
        if (dx * dx + dz * dz < 0.4f * 0.4f && dy > -1.0f && dy < 1.0f) return 1;
        dx = e[0] - pc[0]; dy = e[1] - pc[1]; dz = e[2] - pc[2];
        if (dx * dx + dy * dy + dz * dz < r * r) return 1;
    }
    return 0;
}
static void dt_frame(float dt)
{
    int i, k, n;
    /* the snap timers count here, once a frame: the game can call a creature's GoToDoorTrigger several times in one frame
     * (Retake_B: a Jedi's snap count rose 9 in 1.4 s although each snap waits 0.5 s), so a per-call countdown placed him
     * again every ~10 frames, before he had fallen onto the pad, and he hung in the air for good */
    for (i = 0; i < L1_MAX_AI; i++) { l1_ai *x = ai_at(i); if (x->cr && x->snapt > 0.0f) x->snapt -= dt; }
    for (i = 0; i < g_ndt; i++) {
        l1_dt *t = dt_at(i); const l1_dt_def *d = t->def; int need = d->npads;
        for (k = 0; k < d->npads; k++) { t->resv[k] -= dt; if (t->resv[k] < 0.0f) t->resv[k] = 0.0f; }
        if (t->done) continue;
        if (GAME_freeplay && d->fp_count > 0 && d->fp_count < need) need = d->fp_count;
        for (n = 0, k = 0; k < d->npads; k++) if (GZ_PRESSED(t->pad[k]) && pad_contact(t->pad[k])) n++;
        if (n < need) continue;
        for (k = 0; k < d->nforce; k++) if (t->force[k] && !L1_SPECIAL_DONE(t->force[k])) break;
        if (k < d->nforce) continue;
        GAMEL1_gizmo_unlock(0, t->door);
        /* LSW1 0x294650 latches a finished trigger: door and pads get +0x18 |= 0x20 (0x2947f4, 0x294850), and the obstacle
         * update 0x293fc8 returns early for 0x20, so they stay open / down for the rest of the area. The PSP's play
         * (0x188408) only starts the animation; its door update closes an open door again unless its play mode +0x76 is 0
         * (play_once: parser 0x189ec8, update 0x18bb78). Maul_D's far_path (no play_once) rose and sank again, the trigger
         * stayed done, and the level could not go on (Maul's Flee waits on DoorOpened "far_path"). */
        if (!d->no_finish) {
            t->latched = 1; t->m_door = *(volatile u8 *)(t->door + 0x76); *(volatile u8 *)(t->door + 0x76) = 0;
        }
        GAMEL1_obstacle_play(0, t->door, 1, 0);
        if (!d->no_finish) {
            t->done = 1;
            for (k = 0; k < d->npads; k++) if (t->pad[k]) {
                t->m_pad[k] = *(volatile u8 *)(t->pad[k] + 0x76); *(volatile u8 *)(t->pad[k] + 0x76) = 0;
                GAMEL1_obstacle_play(0, t->pad[k], 1, 0);
            }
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
/* who stands on a pad: LSW1 keeps the contact per pad (+0x18 & 0x80); the PSP's opener (+0x38) is only filled once the pad is
 * fully down (state 2, measured in Retake_B: 0 while it goes down), so a pad pressed a moment ago looked free to the other AIs
 * and two of them walked into the same pad. A character counts as on a pressed pad within 0.4 of its centre (pads are >= 0.64
 * apart: Retake_E's palace_window_1 pads; the circles overlap there, but one pressing a pad (range 0.2) is >= 0.44 from the next). */
static int on_pad(u8 *p, u8 *ch)
{
    float pp[3], *c, dx, dz;
    if (!p || !ch || !GZ_PRESSED(p)) return 0;
    if (GZ_OPENER(p)) return GZ_OPENER(p) == ch;
    GAMEL1_gizmo_pos(p, pp); c = (float *)(ch + 0x6c); dx = c[0] - pp[0]; dz = c[2] - pp[2];
    return dx * dx + dz * dz < 0.4f * 0.4f;
}
/* as lsw1_look.c */
__attribute__((noinline)) static float pin_sqrt(float v) { float r; __asm__("sqrt.s %0, %1" : "=f"(r) : "f"(v)); return r; }
#define PAD_TAKEN(p, me) (GZ_PRESSED(p) && !on_pad((p), (me)))
/* a player character (other than this AI) within 0.4 of the pad, whatever the pad's state: P1 placed on a pad that was still
 * coming up (Retake_E) left it unpressed for a few frames; an AI 0.4 away took it for its own, was snapped onto it and knocked
 * P1 off (3 runs in 12) */
static int player_on(u8 *p, u8 *me)
{
    float pp[3], *c, dx, dz; int k;
    if (!p) return 0;
    GAMEL1_gizmo_pos(p, pp);
    for (k = 0; k < 2; k++) {
        u8 *ch = GAMEL1_pchar[k];
        if (!ch || ch == me) continue;
        c = (float *)(ch + 0x6c); dx = c[0] - pp[0]; dz = c[2] - pp[2];
        if (dx * dx + dz * dz < 0.4f * 0.4f) return 1;
    }
    return 0;
}
/* something breakable still stands on the pad: a Force record of LSW1 type 25 (PSP static type 0x1000: it blows up when hit)
 * that is not done and whose box (live +0x78 min, +0x84 max) lies over the pad's centre. Vader_B's pads carry the pots
 * press_1 / press_2, the only ones found (43 of LSW1's 55 door pads checked; the other 12, Kamino_C's, no AI is sent to).
 * They are solid: LSW1's AI walks against them, its stuck timer runs, and the script smashes them (party.scp SmashPot).
 * Placing the AI on the pad put Anakin inside the pot (#173). */
__attribute__((noinline)) static int pad_covered(u8 *p)
{
    u8 *a = GAME_cur_area, *r; float pp[3]; s32 n, i;
    if (!p || !a || !(r = *(u8 *volatile *)(a + 0x7f8))) return 0;
    n = *(volatile s32 *)(a + 0x7fc); if (n > 2000) n = 2000;
    GAMEL1_gizmo_pos(p, pp);
    for (i = 0; i < n; i++, r += 200) {
        u8 *st = *(u8 *volatile *)(r + 0x40); float *lo = (float *)(r + 0x78), *hi = (float *)(r + 0x84);
        if (!st || !(*(volatile u32 *)(st + 4) & 0x1000) || L1_SPECIAL_DONE(r)) continue;
        if (pp[0] > lo[0] && pp[0] < hi[0] && pp[2] > lo[2] && pp[2] < hi[2] && hi[1] > pp[1] && lo[1] < pp[1] + 0.6f) return 1;
    }
    return 0;
}
static int dt_on(const l1_dt *t, u8 *pc)
{
    int k; if (!t || !pc) return 0;
    for (k = 0; k < t->def->npads; k++) if (on_pad(t->pad[k], pc)) return 1;
    return 0;
}
/* LSW1 0x2c7f80 reads the pad's contact (+0xa0), which the contact scan no longer fills once the trigger has finished (pads
 * latched, 0x293fc8): 0 from then on, so a partner waiting in GoToPad goes back to its base state */
float l1c_player_on_dt_c(l1_dt *t, u8 *cr) { (void)cr; return (t && !t->done && dt_on(t, GAMEL1_pchar[0])) ? 1.0f : 0.0f; }
float l1c_either_on_dt_c(l1_dt *t, u8 *cr) { (void)cr; return (t && !t->done && (dt_on(t, GAMEL1_pchar[0]) || dt_on(t, GAMEL1_pchar[1]))) ? 1.0f : 0.0f; }

/* ---------------- actions ---------------- */
int l1a_goto_dt_c(u8 *cr, char **argv, int argc, int first)       /* LSW1 0x2be4a0 */
{
    l1_ai *s; l1_dt *t; u8 *me; int i, best = -1; float bd = 3.4e38f, pp[3], tmp[3];
    if (!cr || !(s = ai_find(cr, 1))) return 1;
    if (first) {
        s->dt = 0; s->pad = -1; s->wait = 0.0f; s->snapt = s->straight = s->stall = s->lastd = 0.0f;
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
    /* its own pad is only lost to someone the engine names (opener set): a pad it walked onto off-centre (> 0.4) while going down
     * has no opener yet and would otherwise look taken by somebody else (review 2026-12-12) */
    if (s->pad >= 0) {
        u8 *p = t->pad[s->pad];
        if (!p || (GZ_PRESSED(p) && GZ_OPENER(p) && GZ_OPENER(p) != me) || player_on(p, me)) s->pad = -1;
    }
    if (s->pad < 0) {
        for (i = 0; i < t->def->npads; i++) {
            u8 *p = t->pad[i]; float d;
            if (!p || t->resv[i] > 0.0f) continue;
            if (PAD_TAKEN(p, me) || player_on(p, me)) continue;
            GAMEL1_gizmo_pos(p, pp); d = GAMEL1_dist2(CR_POS(cr), pp, tmp);
            if (d < bd) { bd = d; best = i; }
        }
        /* none free now: look again next frame while the door is shut (LSW1 0x2be690 ends the action, but each pad holds the AI
         * that claimed it (+0xa0, read at 0x2be62c) besides the contact bit (+0x18 & 0x80); here a pad going down has no opener
         * yet, and Kashyyyk_A's Chewbacca, pushed next to P1, took P1's pad, lost it a frame later and found the last free pad
         * reserved by a party member still far away: he stood idle for good) */
        if (best < 0) return 0;
        s->pad = (s8)best; s->lastd = 0.0f; s->stall = 0.0f;
    }
    t->resv[s->pad] = 0.25f;
    GAMEL1_gizmo_pos(t->pad[s->pad], s->tgt);
    {   /* LSW1 creatures walk up onto the pad (its stand-on test presses it); PSP movers stall at the foot of a raised
         * pad: within 0.55 (xz) step the creature's char onto the pad top so the engine's own stand-on test fires (not while a
         * breakable stands on it: pad_covered) */
        float *c = CR_POS(cr), dx = c[0] - s->tgt[0], dz = c[2] - s->tgt[2];
        u8 *p = t->pad[s->pad];
        /* once every 0.5 s, then let him land (snapt counts down in dt_frame): re-placing him every frame while the pad was still
         * up kept him in the air and the pad never went down (Retake_B). Onto the raised top, +0.2 above the pad base */
        if (s->snapt <= 0.0f && me && dx * dx + dz * dz < 0.55f * 0.55f && !GZ_PRESSED(p) && !player_on(p, me) && !pad_covered(p)) {
            s->snapt = 0.5f;
            static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };   /* char pos + previous/physics copies */
            float *c0 = (float *)(me + 0x6c), d[3];
            int k;
            /* the four copies moved by the same amount: they are not all at the feet (standing, +0x90 / +0xa8 are 0.21 above
             * +0x6c / +0x9c) */
            d[0] = s->tgt[0] - c0[0]; d[1] = s->tgt[1] + 0.2f - c0[1]; d[2] = s->tgt[2] - c0[2];
            for (k = 0; k < 4; k++) {
                float *q = (float *)(me + off[k]);
                q[0] += d[0]; q[1] += d[1]; q[2] += d[2];
            }
            /* and no longer standing: a char marked as standing (+0x291 != 0) has its fall skipped (PSP 0x104908 sets +0x20c bit 2,
             * 0x104918 jumps past the physics), so now and then a Jedi stayed where it was placed, over the pad but not on its
             * platform (+0x28e -1), and the pad never went down (Retake_B from the start: 2 runs in 45; 0 in 80 with this) */
            *(volatile u8 *)(me + 0x291) = 0;
        }
        /* on its own pad while it is down: kept within 0.1 of the centre (x/z only, it still lands). Kashyyyk_A: Chewbacca landed
         * on mini_pad_2's centre, then slid 0.2-0.27 off it to rest on the rim (y 0.2 above the pad base, three runs at the same
         * spot), out of the pad's range=0.2, and the pad came up again with the gate one pad short. Pulled back to 0.1, not set on
         * the centre: Retake_E's pads are 0.64 apart, and an AI held exactly on its centre pushed P1 off the next pad (3 runs in 12).
         * Only when it is known to be this character's pad: going down (no opener yet) a player standing there wins (review:
         * otherwise an AI pushed next to P1 was pulled onto P1's pad) */
        if (me && GZ_PRESSED(p) && (GZ_OPENER(p) ? GZ_OPENER(p) == me
                                 : on_pad(p, me) && (GAMEL1_pchar[0] == me || !on_pad(p, GAMEL1_pchar[0]))
                                                 && (GAMEL1_pchar[1] == me || !on_pad(p, GAMEL1_pchar[1])))) {
            static const u16 off[4] = { 0x6c, 0x90, 0x9c, 0xa8 };
            float *q = (float *)(me + 0x6c), ex = q[0] - s->tgt[0], ez = q[2] - s->tgt[2], e2 = ex * ex + ez * ez;
            int k;
            if (e2 > 0.1f * 0.1f && e2 < 0.4f * 0.4f) {   /* not from afar: knocked off, it walks back (review) */
                float r = 0.1f / pin_sqrt(e2), mx = s->tgt[0] + ex * r - q[0], mz = s->tgt[2] + ez * r - q[2];   /* each copy moved alike */
                for (k = 0; k < 4; k++) { q = (float *)(me + off[k]); q[0] += mx; q[2] += mz; }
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
        {   /* no progress for 1.5 s on the nav route (Retake_B: a creature stood still 1.3 m from a free pad with a clear straight
             * line, over several runs at the same spot): walk the straight line for 2 s, then try the route again */
            float *c = CR_POS(cr), dx = c[0] - s->tgt[0], dz = c[2] - s->tgt[2], d = dx * dx + dz * dz;
            if (s->lastd == 0.0f || d < s->lastd - 0.01f || d < 0.2f * 0.2f) { s->lastd = d; s->stall = 0.0f; } else s->stall += GAME_dt;
            if (s->stall > 1.5f) { s->straight = 2.0f; s->stall = 0.0f; s->lastd = d; }
            if (s->straight > 0.0f) { s->straight -= GAME_dt; *(volatile u16 *)(rec + 0xe) = 0; }
        }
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
        /* LSW1 0x2963b8 clears the latch (+0x18 &= ~0x20) on the door and the pads: their play modes back (Negotiations_C
         * gate_door is reset by droideka.scp, then pressed again with both pads) */
        if (t->latched) {
            t->latched = 0; *(volatile u8 *)(t->door + 0x76) = t->m_door;
            for (k = 0; k < t->def->npads; k++) if (t->pad[k]) *(volatile u8 *)(t->pad[k] + 0x76) = t->m_pad[k];
        }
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

/* ---------------- who opens doors (LSW1 can_open_doors) ----------------
 * LSW1's obstacle contact scan (0x294118) counts a character only with +0x1038 & 1, which LSW1 sets at creation for
 * character types whose .txt has can_open_doors (type flag 0x400, keyword handler 0x2ab118; 0x22998c, 0x2bcf08), for the
 * party (0x2295bc, the AI partner too) and by the script's CanOpenDoors. The PSP's scan (0x18bc98, the bit's only reader)
 * tests +0xf04 & 1, which its creature setup sets for every creature (0xfac54; again at 0x1b4738 for spawns): in LSW1
 * levels enemies opened doors and pressed pads they cannot in LSW1. Maul_D: the two droidekas rise on the button platform
 * onto mini_pad_1 / mini_pad_2 and fired the far_path trigger before the players got there. Hooked right after those two
 * stores, so it is cleared at creation as LSW1 sets it there; the party setup sets it again afterwards (0x1012e8) and a
 * later CanOpenDoors (0x1c42f8) wins. LSW1 types with can_open_doors: darthmaul, pkdroid, RebelScum (LSW2 ids 56, 95, 8,
 * and their LSW1 copies 337, 330, 357), Kamino, LamaSu, TaunWe (269, 289, 290) - ids from chars_lsw1.json, stable. */
extern int lsw1_flow_ctx(void);
static int opens_doors(s32 id)
{
    static const s16 ok[] = { 56, 95, 8, 337, 330, 357, 269, 289, 290 };
    int i;
    for (i = 0; i < (int)(sizeof ok / sizeof ok[0]); i++) if (ok[i] == id) return 1;
    return 0;
}
void l1_door_rights(u32 *regs)   /* hooks 0xfac58 / 0x1b473c, right after sw a0,0xf04(s0); s0 = the new creature */
{
    u8 *c = (u8 *)regs[16];
    if (!c || lsw1_flow_ctx() < 0) return;
    if (*(volatile s8 *)(c + 0x290) != -1) return;          /* a party slot (0x1012c8) */
    if (opens_doors(*(volatile s16 *)(c + 0xf22))) return;
    *(volatile u32 *)(c + 0xf04) &= ~1u;
}

/* ---------------- OpenDoor "stayopen" (#156) ----------------
 * LSW1's OpenDoor (0x2cca98) passes "stayopen" to the open (0x2935a8), which sets obstacle flag 0x20 (0x293840): a door
 * with range= then stays open with nobody near it. The PSP's OpenDoor (0x1c3b40) reads the word and passes it on, but its
 * open (0x188408) never uses it; the range-door update (0x18c0f4) closes the door once its open time +0x54 has run out
 * (OpenDoor and every re-open by contact set it to +0x58, 0 for most) with nobody within range. Cruiser_C's door_1
 * (range 1.3) opened after Dooku and shut again at once, and the players cannot get that close to it; 20 range doors and
 * pads in LSW1's scripts are opened this way. In LSW1's levels the engine's OpenDoor / CloseDoor actions are wrapped
 * (l1cmd_acts_pre, thunks in lsw1_cmds_thunks.S): OpenDoor with "stayopen" lists the obstacle, CloseDoor (or any
 * close: state 0) takes it off, and a listed one has its open time kept up (at once and every frame). The list
 * is per area visit (LSW1's flag lives in the obstacle, which an area load rebuilds). */
void *l1_open_door_orig, *l1_close_door_orig;           /* the engine's handlers, called by the thunks */
extern char l1a_open_door_w[], l1a_close_door_w[];
#define L1_STAY_MAX 16
static u8 *stay_g[L1_STAY_MAX]; static u8 stay_age[L1_STAY_MAX]; static int stay_n;
static u8 *stay_area, *stay_list; static s32 stay_id = -1;
static void stay_sync(void)             /* keyed as l1_bind: area, id and its obstacle array (+0x250) */
{
    u8 *a = GAME_cur_area, *l = a ? *(u8 *volatile *)(a + 0x250) : 0; s32 id = a ? *(volatile s32 *)(a + 0x11c) : -1;
    if (a != stay_area || id != stay_id || l != stay_list) { stay_area = a; stay_id = id; stay_list = l; stay_n = 0; }
}
static void stay_drop(int i) { stay_n--; stay_g[i] = stay_g[stay_n]; stay_age[i] = stay_age[stay_n]; }
void l1_door_post(char **argv, int argc, int first, int open)   /* after the engine's OpenDoor / CloseDoor */
{
    const char *name = 0; int i, stay = 0; u8 *g;
    if (!first || lsw1_flow_ctx() < 0 || !GAME_cur_area || argc <= 0) return;
    if (open) {
        for (i = 0; i < argc; i++) { if (GAMEL1_stricmp(argv[i], "stayopen") == 0) stay = 1; else name = argv[i]; }
        if (!stay) return;                                  /* LSW1 0x293828: a plain open leaves 0x20 as it is */
    } else name = argv[0];                                  /* CloseDoor (0x1c3b0c) takes argv[0] */
    if (!name || !(g = GAMEL1_gizmo_find(GAME_cur_area, name))) return;
    stay_sync();
    for (i = 0; i < stay_n; i++) if (stay_g[i] == g) { stay_drop(i); break; }
    if (!open || stay_n >= L1_STAY_MAX) return;
    stay_g[stay_n] = g; stay_age[stay_n] = 0; stay_n++;
    *(volatile float *)(g + 0x54) = 1.0e9f;     /* now: the obstacle update (0x18b1f4) runs before l1cmd_frame */
}
static void stay_frame(void)            /* a listed obstacle closed by anything else (state 0) leaves the list, as LSW1
                                         * clears 0x20 on a close; 30 frames' grace while it starts to open */
{
    int i;
    stay_sync();
    for (i = 0; i < stay_n; i++) {
        if (stay_age[i] < 30) stay_age[i]++;
        else if (*(volatile s32 *)(stay_g[i] + 0x24) == 0) { stay_drop(i--); continue; }
        *(volatile float *)(stay_g[i] + 0x54) = 1.0e9f;
    }
}

/* Area (re)init: wrap PRE of both `jal 0x1a7ea0` (Force records reset) in the engine's area init 0x1149cc, which runs on every
 * area load and on every restart after a death (LSW1 restarts Darth Vader's areas on any player's death, 0x25abb8 level 18;
 * podrace, set pieces and vehicles restart too). A restart keeps the area and its obstacle list, so l1_bind kept the state of
 * the run before: a door trigger finished then stayed done, its pads and door latched (LSW1's reset clears that latch,
 * 0x2963b8 / 0x292280), GoToDoorTrigger ended at once and the door never opened again. Vader_B (#168): after the first death
 * Anakin stood at the start (GoToDoorTrigger / SmashPot), the door stayed shut with both pads pressed, and the start plates
 * dropped him into the lava again and again. Cleared here as on a new area: triggers, the AIs' pad state, the stayopen list
 * and lsw1_obsfx's play-once marks. */
void lsw1_obsfx_reinit(u8 *area);
void l1_area_reinit(u32 *regs)
{
    int i, k;
    l1_bind();
    for (i = 0; i < g_ndt; i++) {
        l1_dt *t = dt_at(i);
        if (t->latched) {
            t->latched = 0; *(volatile u8 *)(t->door + 0x76) = t->m_door;
            for (k = 0; k < t->def->npads; k++) if (t->pad[k]) *(volatile u8 *)(t->pad[k] + 0x76) = t->m_pad[k];
        }
        t->done = 0;
        for (k = 0; k < DT_MAXPAD; k++) t->resv[k] = 0.0f;
    }
    memset(g_ai, 0, sizeof g_ai);
    stay_sync(); stay_n = 0;
    lsw1_obsfx_reinit((u8 *)regs[4]);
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
    l1p_blowsteps_frame();   /* chain steps of blown-up type 25/26 objects (lsw1_puzzles.c) */
    l1cmd2_frame();     /* ForceFreeze hold/release (lsw1_cmds2.c) */
    stay_frame();       /* OpenDoor "stayopen" (#156) */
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
    while (src[n].name && n < NACT - N_NEW - 1) {
        g_act[n] = src[n];
        if (GAMEL1_stricmp(src[n].name, "OpenDoor") == 0 && src[n].fn != (void *)l1a_open_door_w) {
            l1_open_door_orig = src[n].fn; g_act[n].fn = (void *)l1a_open_door_w;
        } else if (GAMEL1_stricmp(src[n].name, "CloseDoor") == 0 && src[n].fn != (void *)l1a_close_door_w) {
            l1_close_door_orig = src[n].fn; g_act[n].fn = (void *)l1a_close_door_w;
        }
        n++;
    }
    for (k = 0; k < NX(x_act); k++) g_act[n++] = x_act[k];
    n = l1cmd2_add_acts(g_act, n, NACT - 1);
    g_act[n].name = 0; g_act[n].fn = 0;
    regs[4] = (u32)g_act;
}

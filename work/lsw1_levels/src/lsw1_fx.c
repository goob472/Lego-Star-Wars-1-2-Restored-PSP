/* lsw1_fx.c - effects LSW1's own code plays and LSW2's code does not any more, and Count Dooku's force lightning.
 *
 * The effects themselves are LSW1's records, copied into each LSW1 area's .ptl by tools/lsw1_install.py (LSW2's general.ptl lacks them).
 * Every effect is looked up by name once per area: an area without the record plays nothing.
 *   Yoda's hover dust (0x289320), the Gungans' jump (0x277d18), Episode III starfighter thrust (0x290f48), the pods' dust and
 *   haze (0x296ee0), the gunships' dust (0x297458), force lightning (0x2820e8, 0x281ab8, 0x281f80). */
#include "lsw1_area.h"
#include "bh_abi.h"
#define NOINL __attribute__((noinline))
typedef unsigned short u16_; typedef signed short s16_;
extern char GAMEF_emit[], GAMEF_rate60[], GAMEF_rate[], GAMEF_beam[], GAMEF_proj_tpl[], GAMEF_hit_chars[], GAMEF_unforce[], GAMEF_thrown_broke[];
extern void GAMEF_hands(u8 *c, float *a, float *b);
extern u8 *GAMEF_proj_create(u32 *t);
extern void GAMEF_proj_kill(u8 *slot, s32 reason);
extern u8 *volatile GAMEF_slots, *volatile GAMEF_chars;
extern volatile s32 GAMEF_nslots, GAMEF_nchars;
extern char GAMEL1V_emit_fn[], GAMEL1V_emit_mtx_fn[];
extern float GAMEL1V_sin16(u32 a);
extern u32 GAMEL1B_rand(void);
extern u8 *volatile GAMEL1_players[2];
extern volatile s32 GAMEA2_cur_area_id;
extern int GAMEL1_stricmp(const char *a, const char *b);
extern void GAMEM_sfx(const char *name, u8 *pos);
extern u16_ *volatile GAMEL1Q_state_flags;
extern s32 lsw1_effect_index(const char *name);
float lsw1_pod_race_scale(void);
#define F(p, o)   (*(volatile float *)((u8 *)(p) + (o)))
#define I(p, o)   (*(volatile s32 *)((u8 *)(p) + (o)))
#define B(p, o)   (*(volatile s8 *)((u8 *)(p) + (o)))
#define H(p, o)   (*(volatile s16_ *)((u8 *)(p) + (o)))
#define P(p, o)   (*(u8 *volatile *)((u8 *)(p) + (o)))

enum { FX_YODA, FX_JAR, FX_JS, FX_POD, FX_HAZE, FX_DUST10, FX_GUN, FX_BALL, FX_N };
static const char *const fx_name[FX_N] = { "YODA_HOVER_01", "JAR_JUMP", "JS_THRUST", "POD_DUST", "PodHaze", "PodDust10", "GUNSHIP_02", "DOOKU_BALL" };
static s32 fx_idx[FX_N];
static s32 em[4] = { -1, -1, -1, -1 };                 /* haze P1, P2, dust P1, P2 */
static s32 fx_area = -1;
static u8 was_up[64];                                  /* Gungans: in a jump last frame */

static u8 *fx_tab(void) { u8 *a = GAME_cur_area; return a ? P(a, 0x13c) : 0; }
s32 lsw1_effect_index(const char *name)
{
    u8 *t = fx_tab(), *e; int i, n;
    if (!t) return -1;
    n = I(t, 4); e = P(t, 8);
    for (i = 0; i < n; i++, e += 0x14) if (I(e, 0) != -1 && GAMEL1_stricmp((char *)e + 4, name) == 0) return i;
    return -1;
}
static s32 fx_type(int k) { u8 *t = fx_tab(); return t && fx_idx[k] >= 0 ? I(P(t, 8), fx_idx[k] * 0x14) : -1; }
/* LSW1's 0x200e50 spawns `count` particles now: 0x1a8f10 passes the spawn routine 0x1a3b18 count x 60 a second over a 1/60 s
 * window. LSW2's 0xe1338 -> 0x6ccd0 passes count x 30 a second (its 30 Hz frames) over the frame's own time (0x25b1f8, the
 * window of 0x6c11c): at the port's 60 Hz every LSW1 effect came out at half (Yoda's hover dust 48 a second, not 96) and a
 * count of 1 spawned on every other frame only (an explosion could show nothing). The count that spawns LSW1's number now: */
extern volatile float GAMEF_ptl_dt;
s32 lsw1_fx_count(s32 n)
{
    float dt = GAMEF_ptl_dt, c;
    if (n < 1 || !(dt > 0.0f)) return n;
    c = (float)n / (30.0f * dt) + 0.5f;
    return c < 1.0f ? 1 : c > 3000.0f ? 3000 : (s32)c;
}
static void emit(int k, float *pos, s32 count, float *vel)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (fx_idx[k] < 0 || count < 1) return;
    a.i[0] = (u32)fx_tab(); a.i[1] = (u32)fx_idx[k]; a.i[2] = (u32)pos; a.i[3] = (u32)lsw1_fx_count(count); a.i[4] = (u32)vel;
    bh_call((void *)GAMEF_emit, &a, &r);
}
static NOINL s32 rate(void *fn, float per)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.f[0] = per; a.f[1] = GAME_dt; bh_call(fn, &a, &r); return (s32)r.v0;
}
static NOINL float rnd01(void) { return (float)(s32)GAMEL1B_rand() * 1.5259022e-05f; }
static NOINL void between(float *o, const float *a, const float *b, float f) { int k; for (k = 0; k < 3; k++) o[k] = a[k] + (b[k] - a[k]) * f; }
static NOINL float len3(const float *v) { float x = v[0] * v[0] + v[1] * v[1] + v[2] * v[2], r; __asm__("sqrt.s %0,%1" : "=f"(r) : "f"(x)); return r; }
static NOINL void toward(float *vel, const float *from, const float *to, float speed)
{
    float l; int k;
    for (k = 0; k < 3; k++) vel[k] = to[k] - from[k];
    l = len3(vel); l = l > 0.0f ? speed / l : 0.0f;
    for (k = 0; k < 3; k++) vel[k] *= l;
}
static void hands(u8 *c, float *o)                     /* between both hands, or the one it has, or its middle */
{
    float b[3]; int k;
    GAMEF_hands(c, o, b);
    if (b[1] < 9.0e8f) for (k = 0; k < 3; k++) o[k] = (o[k] + b[k]) * 0.5f;
}

/* ---- Yoda hovers (lsw1_moves.c, when a hover animation plays): LSW1 0x289320: 96/s under his feet */
void lsw1_fx_yoda(u8 *c)
{
    float p[3]; s32 n = rate(GAMEF_rate, 96.0f);
    if (fx_area != GAMEA2_cur_area_id || n < 1) return;
    p[0] = F(c, 0x1ac); p[1] = F(c, 0x1b0) - 0.13125f; p[2] = F(c, 0x1b4);   /* 0.175 * 0.75 */
    emit(FX_YODA, p, n, 0);
}
/* ---- Episode III starfighters: thrust at attachment points 2 and 3 with the ship's own velocity */
static void thrust(u8 *c)
{
    s32 n = rate(GAMEF_rate60, 1.0f); u8 *m = P(c, 0x60); float v[3], p[3]; int i, k;
    if (n < 1 || !B(c, 0x29c) || !m) return;
    for (k = 0; k < 3; k++) v[k] = F(c, 0x78 + 4 * k);
    for (i = 2; i < 4; i++) {
        if (!I(m, 0x14 + 4 * i)) continue;
        for (k = 0; k < 3; k++) p[k] = F(c, 0x780 + 0x40 * i + 4 * k);
        emit(FX_JS, p, n, v);
    }
}
/* ---- the Gungans kick up dust when they jump */
static void gungan(u8 *c, int i)
{
    int up = B(c, 0xd7d) == 0 && !B(c, 0x291) && F(c, 0x7c) > 0.0f; float p[3]; int k;
    if (up && !was_up[i]) { for (k = 0; k < 3; k++) p[k] = F(c, 0x1ac + 4 * k); emit(FX_JAR, p, 1, 0); }
    was_up[i] = (u8)up;
}
/* ---- gunships over the ground: LSW1 0x297458 level 10 */
static void gunship(u8 *c)
{
    float now[3], old[3], p[3], run, sp; s32 n; u8 *d = P(c, 100);
    if (F(c, 0x22c) >= 1.0e6f || !d || !P(d, 0x20)) return;
    run = F(P(d, 0x20), 0x18); if (run <= 0.0f || GAME_dt <= 0.0f) return;
    now[0] = F(c, 0x6c); now[1] = 0.0f; now[2] = F(c, 0x74);
    old[0] = F(c, 0x9c); old[1] = 0.0f; old[2] = F(c, 0xa4);
    { float d3[3]; d3[0] = now[0] - old[0]; d3[1] = 0.0f; d3[2] = now[2] - old[2]; sp = len3(d3) / GAME_dt; }
    n = rate(GAMEF_rate, 75.0f * (sp / run));
    now[1] = F(c, 0x22c); old[1] = F(c, 0x228) < 1.0e6f ? F(c, 0x228) : now[1];
    for (; n > 0; n--) { between(p, old, now, rnd01()); emit(FX_GUN, p, 1, 0); }
}
/* ---- the podrace: LSW1 0x296ee0 */
static float emtx[16] __attribute__((aligned(16)));
static void emitter(int e, int k)
{
    bh_args a = BH_ARGS0; bh_ret r; s32 t = fx_type(k);
    if (em[e] == -1) { if (t == -1) return; a.i[0] = (u32)&em[e]; a.i[1] = (u32)t; bh_call((void *)GAMEL1V_emit_fn, &a, &r); }
    else { a.i[0] = (u32)em[e]; a.i[1] = (u32)emtx; bh_call((void *)GAMEL1V_emit_mtx_fn, &a, &r); }
}
static void pod(u8 *c)
{
    static const u8 at[2] = { 1, 2 };
    float pt[2][3], back[3], p[3], old[3], ground = F(c, 0x22c), h; u8 *m = P(c, 0x60); int i, k, n = 0, pl; s32 cnt;
    if (ground >= 1.0e6f) return;
    pl = c == GAMEL1_players[0] ? 0 : c == GAMEL1_players[1] ? 1 : -1;
    if (!(I(c, 0x20c) & 0x80)) pl = -1;
    for (i = 0; i < 2; i++) {
        u8 *a = c + 0x750 + 0x40 * at[i];                                    /* matrix; position in its last row */
        if (!B(c, 0x29c) || !m || !I(m, 0x14 + 4 * at[i])) continue;
        pt[n][0] = F(a, 0x30); pt[n][1] = ground + 0.1f; pt[n][2] = F(a, 0x38); n++;
        if (pl < 0) continue;
        for (k = 0; k < 4; k++) { emtx[k] = F(a, 4 * k); emtx[4 + k] = F(a, 0x20 + 4 * k); emtx[8 + k] = -F(a, 0x10 + 4 * k); emtx[12 + k] = F(a, 0x30 + 4 * k); }
        emitter(pl, FX_HAZE);
        {
            u32 yaw = (u16_)H(c, 0x28a); float s = GAMEL1V_sin16(yaw), co = GAMEL1V_sin16((yaw + 0x4000) & 0xffff);
            emtx[0] = -co; emtx[1] = 0.0f; emtx[2] = s; emtx[4] = -s; emtx[5] = 0.0f; emtx[6] = -co; emtx[8] = 0.0f; emtx[9] = 1.0f; emtx[10] = 0.0f;
            emtx[13] = ground + 0.1f;
        }
        emitter(2 + pl, FX_DUST10);
    }
    if (!n) { pt[0][0] = F(c, 0x90); pt[0][1] = ground; pt[0][2] = F(c, 0x98); n = 1; }
    for (k = 0; k < 3; k++) back[k] = F(c, 0x9c + 4 * k) - F(c, 0x6c + 4 * k);
    h = 100.0f * lsw1_pod_race_scale() * (1.0f - (F(c, 0x18c) - ground) * 0.5f);
    for (i = 0; i < n; i++) {
        for (k = 0; k < 3; k++) old[k] = pt[i][k] + back[k];
        for (cnt = rate(GAMEF_rate, h); cnt > 0; cnt--) { between(p, old, pt[i], rnd01()); emit(FX_POD, p, 1, 0); }
    }
}

/* ---------------- Count Dooku's force lightning (script: SetForceLightningTarget / UsingForceLightning) ----------------
 * LSW1 state 0x27 is not in LSW2; the attacker keeps LSW2's force-push state 0x1e (same pose, same cancel by a hit) with no object. */
#define ST_PUSH 0x1e
#define SPEED   2.5f
static u8 *lt_c, *lt_tgt; static u8 lt_phase; static float lt_t;
void lsw1_lightning_target(u8 *c, u8 *tgt) { if (c != lt_c) { lt_phase = 0; lt_t = 0.0f; } lt_c = c; lt_tgt = tgt; }
int lsw1_lightning_on(u8 *c) { return c && c == lt_c && lt_phase != 0; }
static void ball_frame(u8 *p)                          /* 0x281ab8 */
{
    u8 *t = P(p, 0xd8), *o = P(p, 0xd4); float to[3], me[3], d[3], old[3], q[3], s; int k, n = 0; u8 by; s32 cnt, i;
    float *pos = (float *)(p + 0x30), *vel = (float *)(p + 0x80);
    if (!t || !o) { GAMEF_proj_kill(p, 0); return; }
    if (!(I(p, 0x108) & 0x8000)) {                     /* half a metre out of his hands it can be pushed */
        for (k = 0; k < 3; k++) d[k] = pos[k] - F(o, 0x90 + 4 * k);
        if (len3(d) > 0.5f) I(p, 0x108) |= 0x8000;
    }
    by = *(volatile u8 *)(p + 0x206);
    if (by != 0xff) n = (by & 1) + (by >> 1 & 1) + (by >> 2 & 1);
    hands(t, to);
    if (n) { hands(o, me); if (n < 2) between(to, to, me, 0.5f); else for (k = 0; k < 3; k++) to[k] = me[k]; }
    toward(vel, pos, to, SPEED);
    for (k = 0; k < 3; k++) { old[k] = pos[k]; pos[k] += vel[k] * GAME_dt; }
    GAMEM_sfx("Dooku_LightningLp", p + 0x30);
    cnt = rate(GAMEF_rate, 150.0f);
    for (i = 1; i <= cnt; i++) { s = (float)i / (float)cnt; between(q, old, pos, s); emit(FX_BALL, q, cnt, 0); }
}
static s32 ball_draw(u8 *p)                            /* 0x281f80: the beam from his hands to the ball */
{
    u8 *o = P(p, 0xd4); float me[3], d[3]; int k; bh_args a = BH_ARGS0; bh_ret r;
    if (!o) return 0;
    hands(o, me);
    for (k = 0; k < 3; k++) d[k] = F(p, 0x30 + 4 * k) - me[k];
    a.f[0] = 0.02f; a.f[1] = 0.1f; a.f[2] = 0.01f; a.f[3] = 0.1f; a.f[4] = len3(d);
    a.i[0] = 0; a.i[1] = (u32)me; a.i[2] = (u32)d; a.i[3] = 0xff808040u;
    bh_call((void *)GAMEF_beam, &a, &r);
    return 0;
}
static u32 fbits(float f) { union { float f; u32 u; } x; x.f = f; return x.u; }
static int ball_start(u8 *c)
{
    static float m[16] __attribute__((aligned(16))), v[4] __attribute__((aligned(16)));
    float to[3]; u32 t[50]; u8 *p; int k;
    hands(c, &m[12]); hands(lt_tgt, to);
    for (k = 0; k < 12; k++) m[k] = k % 5 ? 0.0f : 1.0f;
    m[15] = 1.0f; toward(v, &m[12], to, SPEED);
    for (k = 0; k < 50; k++) ((volatile u32 *)t)[k] = ((const u32 *)GAMEF_proj_tpl)[k];
    t[0] = (u32)m; t[2] = (u32)v; t[3] = (u32)c; t[4] = (u32)lt_tgt;
    t[5] = t[6] = fbits(0.15f); t[7] = 0; t[0xc] = 0x29b;
    t[0xe] = (u32)ball_frame; t[0x11] = (u32)GAMEF_hit_chars; t[0x12] = (u32)GAMEF_unforce; t[0x16] = (u32)ball_draw;
    t[0x23] = fbits(GAME_dt);
    if (!(p = GAMEF_proj_create(t))) return 0;
    *(volatile u8 *)(p + 0x206) = 8;
    return 1;
}
static int ball_alive(void)
{
    u8 *p = GAMEF_slots; int i; u8 by;
    for (i = 0; p && i < GAMEF_nslots; i++, p += 0x220)
        if ((I(p, 0x144) & 1) && (by = *(volatile u8 *)(p + 0x206)) != 0xff && (by & 8)) return 1;
    return 0;
}
static void lt_end(u8 *c) { if (B(c, 0xd7d) == ST_PUSH) B(c, 0xd7d) = -1; lt_tgt = 0; lt_phase = 0; }
static void lightning(void)                            /* 0x2820e8 */
{
    u8 *c = lt_c; int st;
    if (!c) return;
    st = B(c, 0xd7d);
    if (!lt_phase) {
        if (!lt_tgt || !B(c, 0x291) || B(c, 0x29b)) return;
        if (st != -1 && st != 6 && st != 7 && !(GAMEL1Q_state_flags[st] & 4)) return;
        B(c, 0xd7d) = ST_PUSH; I(c, 0xbd8) = 0; F(c, 0xc4c) = 0.0f; F(c, 0xc54) = 0.3f; lt_t = 0.0f; lt_phase = 1; return;
    }
    if (st != ST_PUSH) { lt_tgt = 0; lt_phase = 0; return; }    /* hit: the state was cancelled */
    F(c, 0xc54) = 0.3f; lt_t += GAME_dt;
    if (lt_phase == 1) {
        if (lt_t < 1.0f) return;
        if (lt_tgt && ball_start(c)) lt_phase = 2; else lt_end(c);
    } else if (!lt_tgt || B(lt_tgt, 0x29b) || !ball_alive()) lt_end(c);
}
/* RemoveThrownForceObjects: LSW1 0x2cb5d8 */
void lsw1_remove_thrown(void)
{
    u8 *p = GAMEF_slots; int i;
    for (i = 0; p && i < GAMEF_nslots; i++, p += 0x220) if ((I(p, 0x144) & 1) && P(p, 0x1c4) == (u8 *)GAMEF_thrown_broke) GAMEF_proj_kill(p, 0);
}

/* ---- area start and every frame (lsw1_flow.c, LSW1's areas and the Diner only) */
void lsw1_fx_start(void)
{
    int i;
    for (i = 0; i < 4; i++) em[i] = -1;
    for (i = 0; i < 64; i++) was_up[i] = 1;
    lt_c = lt_tgt = 0; lt_phase = 0; fx_area = -1;
}
void lsw1_fx_frame(void)
{
    s32 area = GAMEA2_cur_area_id; u8 *c = GAMEF_chars; int i, n = GAMEF_nchars, id, flying;
    if (GAME_dt <= 0.0f) return;
    if (fx_area != area) { for (i = 0; i < FX_N; i++) fx_idx[i] = lsw1_effect_index(fx_name[i]); fx_area = area; }
    lightning();
    if (!c) return;
    flying = area >= 224 && area <= 226 ? 1 : area == 265 || area == 266 ? 2 : 0;
    if (n > 64) n = 64;
    for (i = 0; i < n; i++, c += 0xf68) {
        if (!(I(c, 0x208) | I(c, 0x20c)) || B(c, 0x29b) || !P(c, 100)) continue;
        id = H(c, 0xf64);
        if (id == 94 || id == 243 || id == 249) gungan(c, i);
        else if (id == 216 || id == 282) thrust(c);
        else if (flying == 1) pod(c);
        else if (flying == 2 && B(c, 0x29c)) gunship(c);
    }
}

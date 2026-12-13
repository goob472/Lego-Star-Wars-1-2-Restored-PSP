/* lsw1_area.h - shared helpers for LSW1's per-area code, ported to the LSW2 PSP engine (src/lsw1_area_*.c).
 *
 * LSW1 kept part of each area's logic in code hooked from its area record (init / per frame / HUD). Our LSW1 area
 * records (gen_lsw1_tables.py) point their hook slots at weak symbols lsw1_a<area id>_<slot>; a port defines them:
 *   _start  record +0x14  area start (0x12f958), a0 = area          (LSW1 record +0x10)
 *   _init   record +0x18  area init  (0x1149cc), a0 = area          (LSW1 +0x14)
 *   _frame  record +0x1c  every frame (0x1263f0), a0 = area, f12 dt (LSW1 +0x18)
 *   _f24    record +0x24  (0x1264bc)                                (LSW1 +0x20)
 *   _hud    record +0x28  HUD draw (0x143bc4)                      (LSW1 +0x24)
 * TT ported LSW1's Maul/Dooku/Vader areas the same way (PSP Dooku_C: 0x12500c / 0x1250a0 / 0x1250fc).
 *
 * LSW1 endings (from the decompiled LSW1 code, work/lsw1_areacode): when the area's condition is met (boss beaten,
 * object destroyed, ...), after a short delay, story mode plays the area's outro cut (LSW1 cut files end with
 * goto_level="map", which the engine treats as level complete -> status area) or goes to the next area; free play
 * ends the level at once (LSW1 0x2412b0 = PSP 0x118088). */
#ifndef LSW1_AREA_H
#define LSW1_AREA_H
#include "bh_abi.h"

typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef signed char s8; typedef short s16; typedef int s32;

extern u8 *volatile GAME_cur_area;        /* 0x25c4a0 current area struct (+0x11c area id, +0x120 level id) */
extern volatile s32 GAME_freeplay;        /* 0x25c330 */
extern volatile s32 GAME_next_level;      /* 0x25c420 next area id */
extern volatile float GAME_dt;            /* 0x25de28 frame time */

/* engine functions (game_syms_area.txt) */
extern void GAMEL1_play_cut(u32 zero, u8 *area, const char *name);   /* 0x19e7bc: PlayCutScene "name=" */
extern void GAMEL1_level_end(u8 *area);                                /* 0x118088: level complete -> status */
extern void GAMEL1_goto_area(s32 area_id);                             /* 0x1180d4: NEXT_LEVEL = id, change flag */
extern u8 *GAMEL1_boss_defeated(s32 char_id);                          /* 0x118644: char beaten (TT's boss test) */
extern u8 *GAMEL1_special_find(u8 *area, const char *name, u32 zero);   /* 0x1a2704 = LSW1 0x2b7700 */
/* LSW1 and PSP both test an animated object's state with (+0x20 u16 & 0x101) != 0 (finished / triggered) */
#define L1_SPECIAL_DONE(o) ((o) && (*(volatile u16 *)((u8 *)(o) + 0x20) & 0x101) != 0)
u8 *l1_char_find(s32 char_id);            /* 0x1351f8(id, 1, 1, 1, 0) (5 args: bh_call) */
extern u8 *GAMEL1_var_get(u32 ctx, const char *name, u32 zero);
extern volatile u32 GAMEL1_var_ctx;
extern void GAMEL1_hud_hearts(u8 *chr);
extern u8 *GAMEL1_gizmo_find(u8 *area, const char *name);              /* 0x187a1c = LSW1 0x296028 */
#define L1_GIZMO_LOCKED(g) ((*(volatile s8 *)((u8 *)(g) + 0x8b) & 2) != 0)  /* LSW1 +0x18 & 8 */
extern void GAMEL1_obstacle_play(u32 zero, u8 *gizmo, u32 play, u32 zero2); /* 0x188408 */
extern s32 GAMEL1_obstacle_done(u8 *gizmo);                                 /* 0x188118 */
extern u8 *volatile GAMEL1_players[2];                                       /* 0x2498dc */
/* character on a path: spline index s8 +0x641, distance float +0x66c (LSW1 +0x5e1 / +0x60c). Verified in game
 * (Gungan_B, build/test/check_columns.py): +0x66c grows along spline 1 (+0x644 = its fractional part). */
#define L1_CHAR_PATH(c) (*(volatile s8 *)((u8 *)(c) + 0x641))
#define L1_CHAR_PATHPOS(c) (*(volatile float *)((u8 *)(c) + 0x66c))
extern void GAMEL1_reveal(s32 group);                                        /* 0x118368 */
extern volatile u8 GAMEL1_revealed[128];                                      /* 0x387df0 (.bss) */
extern u8 *GAMEL1_special_obj(u8 *scene, u32 *handle, const char *name, u32 one); /* 0x15808 */
extern u8 *GAMEL1_special_anim(u32 *handle);                                  /* 0x167d0 */
/* reveal a minikit group once all objects of a set are finished (LSW1 pattern: FUN_002d1400 after the set) */
void l1_reveal_when_done(u8 *const *objs, int n, s32 group);
void l1_find_specials(u8 *area, u8 **out, const char *const *names, int n);
extern u8 *GAMEL1_locator_find(u8 *list, const char *name);
extern u32 GAMEL1_aitype_slot(const char *name);
extern u32 GAMEL1_aitype_id(u32 slot);
extern void GAMEL1_char_remove(u8 *chr);
extern void GAMEL1_remove_spawned(void);
#define L1_LOC_POS(l)  ((float *)((u8 *)(l) + 0x10))
#define L1_LOC_YAW(l)  (*(volatile u32 *)((u8 *)(l) + 0x1c))
#define L1_LOC_INFO(l) ((void *)((u8 *)(l) + 0x20))
#define L1_CHAR_LOCATOR(c) (*(u8 *volatile *)((u8 *)(c) + 0x3e4))            /* LSW1 +0x384 */
#define L1_CHAR_ONDEAD(c)  (*(void (*volatile *)(u8 *))((u8 *)(c) + 0xd90))  /* LSW1 +0xed0; game calls once */
#define L1_CHAR_DEAD(c) (*(volatile s8 *)((u8 *)(c) + 0x29b) != 0 || *(volatile s8 *)((u8 *)(c) + 0xf35) == 0)
u32 l1_type_id(const char *name);
u8 *l1_locator(const char *name);
u8 *l1_spawn_ai(u32 type, const float *pos, u32 yaw, const char *script, void *locinfo, int snap);
extern u8 *GAMEL1_cut_find(u8 *area, const char *name);                /* 0x19e708 */
/* in-area cut has played to its end: record +4 instance, +0x88 & 0x1000 (PSP 0x4b83c = LSW1 0x177340 +0x84) */
#define L1_CUT_FINISHED(rec) ((rec) && *(u8 *volatile *)((u8 *)(rec) + 4) &&     (*(volatile u32 *)(*(u8 *volatile *)((u8 *)(rec) + 4) + 0x88) & 0x1000) != 0)
#define L1_VAR_SET(h, v) do { if (h) *(volatile float *)((u8 *)(h) + 0x28) = (v); } while (0)
#define L1_VAR(h) ((h) ? *(volatile float *)((u8 *)(h) + 0x28) : 0.0f)
/* LSW2 type ids of the LSW1 bosses as the converted levels spawn them (chars_lsw1.json lsw2_id) */
#define L1_JANGO 54
#define L1_GRIEVOUS 55
#define L1_DOOKU 98
/* "after condition, wait, then fire once" - LSW1's 3-state end pattern (state 0 test, 1 count, 2 done) */
typedef struct { s8 st; float t; } l1_latch;
static inline void l1_latch_reset(l1_latch *l) { l->st = 0; l->t = 0.0f; }
/* returns 1 exactly once: `cond` seen true, then `delay` seconds later */
static inline int l1_latch_step(l1_latch *l, int cond, float delay)
{
    if (l->st == 0) { if (!cond) return 0; l->st = 1; l->t = 0.0f; }
    if (l->st == 1) { l->t += GAME_dt; if (l->t >= delay) { l->st = 2; return 1; } }
    return 0;
}

/* the LSW1 ending: story -> outro cut (or area), free play -> level end */
void l1_end_cut(const char *cut_name);     /* bare cut name: the area stores "ep3_kashyyyk_outro", no lsw1\ prefix (checked in game) */
void l1_end_area(s32 next_area_id);

/* boss fight: ending + hearts HUD exactly like TT's Dooku_C port (0x1250a0 / 0x1250fc) */
typedef struct { s32 id; u8 *hearts; l1_latch end; } l1_boss;
void l1_boss_start(l1_boss *b, s32 id);          /* hearts while script var ShowHearts == 1 */
void l1_boss_start_var(l1_boss *b, s32 id, const char *hearts_var);
int l1_boss_beaten(l1_boss *b, float delay);    /* 1 once: boss beaten, delay s later */
void l1_boss_hud(l1_boss *b);

#endif

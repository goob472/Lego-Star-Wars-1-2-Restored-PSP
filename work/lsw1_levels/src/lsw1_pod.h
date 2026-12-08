/* lsw1_pod.h - LSW1 podrace (Boonta Eve Classic: PodRace_B 224 -> PodRace_C 225 -> PodRace_A 226, 3 laps) ported to
 * the LSW2 PSP engine. Spec / numbers / PSP mapping: work/lsw1_areacode/port_podrace.md. */
#ifndef LSW1_POD_H
#define LSW1_POD_H
#include "lsw1_area.h"

/* one LSW1 .fsp spline (LSW1 race-block record, 0x530 bytes: points +0, count +0x400, length +0x410,
 * cumulative lengths +0x414, id +0x524) */
typedef struct {
    const float (*pt)[4];   /* x, y, z, w (w = roll, 1/65536 turn) */
    const float *cum;       /* cumulative length at the end of segment i (t = (i+1)/npt) */
    s16 npt, id;
    float len;
} l1pod_spline;
typedef struct { s32 area; s32 n; const l1pod_spline *sp; } l1pod_fsp;
extern const l1pod_fsp l1pod_fsp_tab[];   /* generated: <OUT>/gen/lsw1_pod_fsp.c (tools/gen_pod_fsp.py); weak empty */
extern const int l1pod_fsp_n;             /* fallback in lsw1_pod.c when the .fsp files were missing at build */

/* race lap 1..3 (LSW1 DAT_0054a5e8: 1 at level start in 0x2504d8, ++ in the exit-door handler 0x250a88 when
 * PodRace_A's door to PodRace_B is taken). Read by the RaceLap condition. */
extern s32 l1pod_lap;

/* area hooks (called from lsw1_area_ep1.c's lsw1_a22x_* weak-symbol hooks, see port_podrace.md diffs) */
void l1pod_start(u8 *area);   /* LSW1 area record +0x10 (B 2e3c98 / C 2e2d40 / A 2e3b08) */
void l1pod_init(u8 *area);    /* LSW1 +0x14 (B 2e2970 / C 2e3d58 / A 2e2678) + area-entry switch 0x23ac70 */
void l1pod_frame(u8 *area);   /* LSW1 +0x18 (B 2e2ab0 / C 2e3e18 / A 2e3b88) */
void l1pod_f24(u8 *area);     /* LSW1 +0x20 (A 2e3bc0: mine draw) */
void l1pod_hud(u8 *area);     /* LSW1 +0x24 (2e1fc8) + the race part of the global HUD tick 0x25e480 (2e2298) */

/* script commands (game-ABI thunks in lsw1_pod_thunks.S; register them in lsw1_cmds.c, see port_podrace.md) */
extern char l1p_c_racelap[];
extern char l1p_a_createpod[], l1p_a_setlaptime[], l1p_a_mushroom[], l1p_a_followspline[], l1p_a_followsock[],
            l1p_a_raceopp[], l1p_a_setplaytype[], l1p_a_usecurspeed[], l1p_a_sebulba[];
#endif

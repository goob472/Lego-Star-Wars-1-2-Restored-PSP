/* lsw1_setpiece.h - LSW1 per-area set pieces / sounds ported to the PSP engine (lsw1_setpiece.c).
 * Report, LSW1 decode, PSP mapping and memory-only tests: work/lsw1_areacode/port_setpieces.md.
 * l1s_<area>_<slot>() are called from the existing weak area hooks in lsw1_area_ep1/2/3.c (diffs in the report);
 * areas that had no hook get their lsw1_a<id>_<slot> defined directly in lsw1_setpiece.c. */
#ifndef LSW1_SETPIECE_H
#define LSW1_SETPIECE_H
#include "lsw1_area.h"

/* Negotiations_A 199: coin_door sound */
void l1s_199_start(u8 *area);  void l1s_199_frame(u8 *area);
/* Gungan_A 205: wildlife / droid spawner, tree sounds, camera shake */
void l1s_205_start(u8 *area);  void l1s_205_frame(u8 *area);
/* Retake_B 234: window_* blowup <-> special links, shutter2 sound */
void l1s_234_start(u8 *area);  void l1s_234_frame(u8 *area);
/* Kamino_C 244 / Kamino_D 245: scene-anim triggers (LSW1 0x4aa4b0) */
void l1s_244_start(u8 *area);  void l1s_244_frame(u8 *area);
void l1s_245_start(u8 *area);  void l1s_245_frame(u8 *area);
/* Rescue_E 217: proximity-distance hook (jal redirect in hooks_setpiece.txt) */
float l1s_prox_dist(const float *a, const float *b, float *out);
/* Kamino_E 246: Slave I, turret reset, R4 door turrets (fragment by the Kamino_E sub-port) */
void l1s_246_init(u8 *area);   void l1s_246_frame(u8 *area);
/* Factory_G 259: AI_ObiWan restraint + restraint loop sound */
void l1s_259_start(u8 *area);  void l1s_259_frame(u8 *area);
/* Cruiser_C 272: Palpatine held on his chair locator */
void l1s_272_init(u8 *area);
/* Grievous_A 280: intro cuts remembered for rocks_02 */
void l1s_280_frame(u8 *area);
/* Kashyyyk_A 282: Yoda byte after the Order 66 cut */
void l1s_282_start(u8 *area);  void l1s_282_frame(u8 *area);
/* Kashyyyk_B 283: mine collision cylinders */
void l1s_283_start(u8 *area);  void l1s_283_frame(u8 *area);
/* Kashyyyk_D 285: rolling boulders (fragment by the Kashyyyk_D sub-port) */
void l1s_285_start(u8 *area);  void l1s_285_frame(u8 *area);

#endif

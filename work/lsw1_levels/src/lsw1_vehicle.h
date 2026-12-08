/* lsw1_vehicle.h - LSW1 vehicle areas (Gunship_A 265, Gunship_B 266, Dogfight_A 268) ported to the LSW2 PSP engine.
 * Code: src/lsw1_vehicle.c; analysis + test plan: work/lsw1_areacode/port_vehicles.md. */
#ifndef LSW1_VEHICLE_H
#define LSW1_VEHICLE_H
#include "lsw1_area.h"

/* countdown HUD, written by the HUD agent (src/lsw1_hud.c). LSW1 (0x2554a0 -> 0x260158) shows (int)secs_left + 1
 * while visible; secs_left is LSW1's raw countdown (45 s -> 0). */
extern void l1_hud_countdown(float secs_left, int visible) __attribute__((weak));   /* weak: links before lsw1_hud.c exists */
/* LSW1 0x367410: countdown digit scale, set to 1.0 when the countdown starts and to 1.25 on every whole second
 * (the HUD shrinks it back; LSW1's decay lives in its HUD code). Exported for lsw1_hud.c, optional. */
extern float l1v_cd_pulse;

/* Gunship_B (266): its start/frame hooks live in lsw1_area_ep2.c and call these (diff in port_vehicles.md). */
void l1v_266_start(u8 *area);
void l1v_266_frame(u8 *area);

/* one LSW1 dogfight enemy-wave spline (dogfight_a.fsp record, chris.c layout +0x400..+0x524) */
typedef struct {
    s16 first, np;          /* first point in l1v_fsp_pt, point count (+0x400) */
    s16 type;               /* LSW1 character type (+0x524): 84/85 Jedi starfighters, 86 tri-fighter, 87 vulture, 54 droid starfighter */
    s16 rep;                /* repeat count (+0x514): 0 = forever when interval != 0 */
    s16 link;               /* target (+0x51c): -1 none, -2 a player, -3 fire straight ahead, >= 0 ship flying spline id */
    s16 id;                 /* spline id (+0x520) other splines' link refers to */
    float t;                /* spawn time on the dogfight spline clock (+0x408) */
    float itv;              /* repeat interval (+0x40c) */
} l1v_spline;

#endif

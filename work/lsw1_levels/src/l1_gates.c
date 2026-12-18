/* l1_gates.c - which areas a gated --wrap runs its handlers in (tools/inject.py `PRE,POST@area:l1_gate_area:MASK`).
 * Indexed by the area id (GAME_cur_area + 0x11c) & 0x3ff. A wrap whose bit is clear here goes straight to the original
 * call; each bit must cover every area in which its handlers can do anything (their own early-outs, cited below). */
#define G_CRUISER_E 0x01   /* lsw1_look.c lsw1_floor_pre/post: area 274 only */
#define G_JEDI_B    0x02   /* lsw1_look.c lsw1_look_quiet: area 262 only */
#define G_TEMPLE_C  0x04   /* lsw1_look.c lsw1_pal_pre/post: area 291 only */
#define G_VEHICLE   0x08   /* lsw1_pod.c in_race() (pl_of, partner_of, l1pod_move_pre, unseen_scrape): the race area
                            * g_area, one of 224-226; unseen_scrape also 265; lsw1_vehicle.c l1v_move_post /
                            * l1v_grav_pre / l1v_fire_rate: 265, 266, 268; l1v_aim_dir / l1v_aim_pt: 268 */
const unsigned char l1_gate_area[1024] = {
    [274] = G_CRUISER_E,
    [262] = G_JEDI_B,
    [291] = G_TEMPLE_C,
    [224] = G_VEHICLE, [225] = G_VEHICLE, [226] = G_VEHICLE,
    [265] = G_VEHICLE, [266] = G_VEHICLE, [268] = G_VEHICLE,
};

/* lsw1_area_ch7.c - area code of LSW1's own Darth Maul (304-308), Count Dooku (311-312) and Darth Vader (316-318).
 *
 * LSW2 has the same three levels (29-31), but without minikits and with other studs, fights and looks; the Diner played those
 * until these were added. TT ported LSW1's area code for LSW2 and left out its sounds: TT's functions are used as they are
 * (game_syms_ch7.txt), the sounds come from LSW1's code (addresses at each function). LSW1's slot +0x1c only tells its disc
 * loader which area comes next and has no use here. */
#include "lsw1_area.h"

extern void TT_maul_a_start(u8 *), TT_maul_a_init(void), TT_maul_a_frame(void), TT_maul_a_hud(void);
extern void TT_maul_b_start(u8 *), TT_maul_b_frame(void), TT_maul_f_start(u8 *), TT_maul_f_frame(u8 *), TT_maul_f_hud(void);
extern void TT_dooku_c_init(u8 *), TT_dooku_c_hud(void), TT_force_glow(u32 *);
extern u32 TT_dooku_force[3];
extern void TT_vader_a_start(u8 *), TT_vader_a_init(u8 *), TT_vader_a_frame(u8 *), TT_vader_a_hud(void), TT_vader_b_init(void);
extern void TT_vader_c_start(u8 *), TT_vader_c_init(void), TT_vader_c_frame(u8 *), TT_vader_c_hud(void);
extern void GAMEL1S_sfx(const char *name, float *pos);           /* 0x9c9fc */
extern float *GAMEL1S_special_pos(u32 *h);                       /* 0x15c50 */

typedef u32 handle[3];
#define PLAYS(a) ((a) && (*(volatile u32 *)((a) + 0x50) & 1))
#define TIME(a)  (*(volatile float *)((a) + 0x4c))
static u8 *anim(u32 *h) { return h[1] || h[2] ? GAMEL1_special_anim(h) : 0; }
static void sfx(const char *name, u32 *h) { if (h[1] || h[2]) GAMEL1S_sfx(name, GAMEL1S_special_pos(h)); }
static void find(u8 *area, u32 *h, const char *name) { GAMEL1_special_obj(*(u8 *volatile *)(area + 0x144), h, name, 1); }
static u32 *handle_of(u8 *special) { return (u32 *)(special + 0xc); }
static int late(u8 *a, float t) { return a && TIME(a) >= t; }
static int past_start(u8 *a) { return a && TIME(a) > 1.0f; }

/* ---- Maul_A (304; LSW1 45): the hangar. LSW1 0x2437b8 start, 0x243948 frame, 0x254a58 hud */
enum { RACK_R, RACK_L, SF_3B, SF_3C, DOOR_L, DOOR_R, MA_N };
static handle ma[MA_N]; static u8 *ma_sf1;
static u8 ma_rack[2], ma_power, ma_hover, ma_door[2], ma_left, ma_sf1_went, ma_sf1_hover;
void lsw1_a304_start(u8 *area)
{
    static const char *const n[MA_N] = { "right_droid_rack_b", "left_droid_rack_b", "starfighter_3b", "starfighter_3c", "door_left6", "door_right6" };
    int i;
    TT_maul_a_start(area);
    for (i = 0; i < MA_N; i++) find(area, ma[i], n[i]);
    ma_sf1 = GAMEL1_special_find(area, "starfighter_1", 0);
    ma_rack[0] = ma_rack[1] = ma_power = ma_hover = ma_door[0] = ma_door[1] = ma_left = ma_sf1_went = ma_sf1_hover = 0;
}
void lsw1_a304_init(u8 *area) { (void)area; TT_maul_a_init(); }
void lsw1_a304_frame(u8 *area)
{
    static const char *const door_sfx[2] = { "Ep1_7_BigDoubleDoor", "Ep1_7_BiDoubleDoor" };
    u8 *a; int i, on[2];
    (void)area; TT_maul_a_frame();
    for (i = 0; i < 2; i++) {
        a = anim(ma[i]);
        if (PLAYS(a) && late(a, 80.0f) && !ma_rack[i]) { ma_rack[i] = 1; sfx("Ep1_7_BDroidPlatf", ma[i]); }
    }
    a = anim(ma[SF_3B]);
    if (PLAYS(a)) {
        if (!ma_power) { ma_power = 1; sfx("Ep1_7_SFPowerUp", ma[SF_3B]); }
        if (late(a, 24.0f)) ma_hover = 1;
    }
    if (ma_hover) sfx("Ep1_7_SFHoverLp", ma[SF_3B]);
    for (i = 0; i < 2; i++) {
        a = anim(ma[DOOR_L + i]); on[i] = PLAYS(a) != 0;
        if (on[i] && !ma_door[i]) { ma_door[i] = 1; sfx(door_sfx[i], ma[DOOR_L + i]); }
    }
    if (ma_door[0] && ma_door[1] && !on[0] && !on[1] && !ma_left) { ma_left = 1; ma_hover = 0; sfx("Ep1_7_SFTakeOff", ma[SF_3C]); }
    if (ma_sf1) {
        a = anim(handle_of(ma_sf1));
        if (a && !PLAYS(a) && past_start(a)) ma_sf1_went = 1;
        if (a && !PLAYS(a) && ma_sf1_went) ma_sf1_hover = 1;
        if (ma_sf1_hover) sfx("Ep1_7_SFHoverLp", handle_of(ma_sf1));
    }
}
void lsw1_a304_hud(void) { TT_maul_a_hud(); }

/* ---- Maul_B (305; LSW1 46): ten platforms reveal a minikit. 0x243f08 start, 0x254b00 frame */
void lsw1_a305_start(u8 *area) { TT_maul_b_start(area); }
void lsw1_a305_frame(u8 *area) { (void)area; TT_maul_b_frame(); }

/* ---- Maul_D (306; LSW1 47): the rising platform's sound. 0x254ca8 start, 0x2445c8 frame */
static handle md_from, md_path; static u8 md_rose;
void lsw1_a306_start(u8 *area) { find(area, md_from, "path_1a"); find(area, md_path, "path_1b"); md_rose = 0; }
void lsw1_a306_frame(u8 *area)
{
    (void)area;
    if (!md_rose && PLAYS(anim(md_path))) { md_rose = 1; sfx("Ep1_7_FloatPlatRise", md_from); }
}

/* ---- Maul_E (307; LSW1 48): the laser gates hum until both of a gate's pots are gone. 0x2446a8 start, 0x2447d0 frame */
static u8 *me_pot[8], me_gate[4];
void lsw1_a307_start(u8 *area)
{
    static const char *const n[8] = { "pot_shot", "pot_shot8", "pot_shot1", "pot_shot9", "pot_shot2", "pot_shot10", "pot_shot3", "pot_shot11" };
    int i;
    for (i = 0; i < 8; i++) me_pot[i] = GAMEL1_special_find(area, n[i], 0);
    for (i = 0; i < 4; i++) me_gate[i] = 1;
}
#define GONE(p) ((p) && (*(volatile u16 *)((p) + 0x20) & 1))
void lsw1_a307_frame(u8 *area)
{
    int i;
    (void)area;
    for (i = 0; i < 4; i++) {
        if (GONE(me_pot[2 * i]) && GONE(me_pot[2 * i + 1])) me_gate[i] = 0;
        if (me_gate[i] && me_pot[2 * i]) sfx("Ep1_7_RedLaserGateLp", handle_of(me_pot[2 * i]));
    }
}

/* ---- Maul_F (308; LSW1 49): the fight. 0x244000 start, 0x244178 frame, 0x254bc0 hud */
static u8 *mf_bend[3]; static handle mf_form[3]; static u8 mf_bent, mf_formed;
void lsw1_a308_start(u8 *area)
{
    static const char *const c[3] = { "form_pipe_1_c_1", "form_pipe_2_c_1", "form_pipe_3_c_1" }, *const b[3] = { "form_pipe_1_b_1", "form_pipe_2_b_1", "form_pipe_3_b_1" };
    int i;
    TT_maul_f_start(area);
    for (i = 0; i < 3; i++) { mf_bend[i] = GAMEL1_special_find(area, c[i], 0); find(area, mf_form[i], b[i]); }
    mf_bent = mf_formed = 0;
}
void lsw1_a308_frame(u8 *area)
{
    u8 *a; int i, bit;
    TT_maul_f_frame(area);
    for (i = 0, bit = 1; i < 3; i++, bit <<= 1) {
        a = mf_bend[i] ? anim(handle_of(mf_bend[i])) : 0;
        if (a) {
            if (!PLAYS(a)) { if (!past_start(a)) mf_bent &= (u8)~bit; }
            else if (!(mf_bent & bit)) { mf_bent |= (u8)bit; sfx("Ep1_7_SteamPipeBend", handle_of(mf_bend[i])); }
        }
        a = anim(mf_form[i]);
        if (a) {
            if (PLAYS(a)) sfx("LegoForm", mf_form[i]);
            else if (past_start(a) && !(mf_formed & bit)) { mf_formed |= (u8)bit; sfx("LegoClicks", mf_form[i]); }
        }
    }
}
void lsw1_a308_hud(void) { TT_maul_f_hud(); }

/* ---- Dooku_C (312; LSW1 81): beaten -> the outro area (story) or the level's end. 0x2554f8 init, 0x24ae20 frame, 0x255598 hud */
static l1_boss dc;
void lsw1_a312_init(u8 *area) { TT_dooku_c_init(area); l1_boss_start(&dc, L1_DOOKU); }
void lsw1_a312_frame(u8 *area)
{
    (void)area;
    if (l1_boss_beaten(&dc, 0.0f)) l1_end_area(313);
    TT_force_glow(TT_dooku_force);
}
void lsw1_a312_hud(void) { TT_dooku_c_hud(); }

/* ---- Vader_A (316; LSW1 112): the collapsing control room. 0x256148, 0x256200, 0x24d1f8, 0x256250 */
void lsw1_a316_start(u8 *area) { TT_vader_a_start(area); }
void lsw1_a316_init(u8 *area) { TT_vader_a_init(area); }
void lsw1_a316_frame(u8 *area) { TT_vader_a_frame(area); }
void lsw1_a316_hud(void) { TT_vader_a_hud(); }

/* ---- Vader_B (317; LSW1 113): script variable VaderBComplete -> Vader_C. 0x2562a8 init, 0x2562e0 frame */
static u8 *vb_done;
void lsw1_a317_init(u8 *area) { (void)area; TT_vader_b_init(); vb_done = GAMEL1_var_get(GAMEL1_var_ctx, "VaderBComplete", 0); }
void lsw1_a317_frame(u8 *area) { (void)area; if (L1_VAR(vb_done) == 1.0f) GAMEL1_goto_area(318); }

/* ---- Vader_C (318; LSW1 114): the rocks and the last fight. 0x24d588, 0x256348, 0x24d6e0, 0x256358 */
void lsw1_a318_start(u8 *area) { TT_vader_c_start(area); }
void lsw1_a318_init(u8 *area) { (void)area; TT_vader_c_init(); }
void lsw1_a318_frame(u8 *area) { TT_vader_c_frame(area); }
void lsw1_a318_hud(void) { TT_vader_c_hud(); }

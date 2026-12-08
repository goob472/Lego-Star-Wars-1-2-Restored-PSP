/* lsw1_hud.h - LSW1's HUD layer (boss hearts, icon rows, countdown, hints) on the LSW2 PSP engine.
 * Spec + tests: work/lsw1_areacode/port_jedib_hud.md. Code: src/lsw1_hud.c, symbols: src/game_syms_hud.txt.
 *
 * Every draw goes through bh_call: the PSP HUD code does VFPU lv.q/sv.q on 16-byte stack matrices (0xfab4), and our
 * hook frames do not keep sp 16-aligned (that, not a missing area+0x1148 table, hung Kamino_E's hearts).
 * Call the draw functions from a HUD hook (area record +0x28, lsw1_a<id>_hud), never from a frame hook. */
#ifndef LSW1_HUD_H
#define LSW1_HUD_H
#include "lsw1_area.h"

/* LSW1 0x261a88 -> PSP 0x13fc14 (char): boss hearts + portrait (draws only while the HUD gate *0x25cf80 == -0.1) */
void l1_hud_hearts(u8 *chr);

/* LSW1 0x261b28 -> PSP 0x13fd9c (s16 ids[n], u8 done[n], n): a row of character portraits; done[i] != 0 = dimmed
 * (alpha 0.25). ids are PSP character ids (l1_type_id / table ids). */
void l1_hud_icons(const s16 *ids, const u8 *done, int n);

/* LSW1 0x260158 ((int)secs + 1, 0, 0) as Gunship_B's HUD 0x2554a0 calls it: centred number at y 0.6125, scale 0.75,
 * fades in at 2/s. visible = 0 resets the fade (LSW1 0x260158 with param_3 != 0). Call from a HUD hook. */
void l1_hud_countdown(float secs_left, int visible);

/* ---- hints (LSW1 0x260b58 / 0x261ee8 / 0x261f08 / 0x261fa8 -> PSP 0x140bac / 0x140944 / 0x140b38 / 0x140d20).
 * LSW1 hint ids (0x26a, 0x275, 0x27e, 600..639, 682) are LSW1 TEXT ids; lsw1_install.py gives each a new text id
 * (map in build/lsw1/lsw1_hint_map.h). Ids that are not in the PSP hint table 0x253540 (all the LSW1 ones: the
 * table holds 600-628, 630-659, 696, 697) are run from our own 0x14-byte records with LSW1's timings. */
int  l1_hint_text(int lsw1_id);               /* installed text id, -1 = not installed */
void l1_hint_show(int lsw1_id, int force);    /* 0x260b58 */
int  l1_hint_current(void);                   /* 0x261ee8: LSW1 id of the active hint, -1 none */
void l1_hint_complete(int lsw1_id);           /* 0x261f08: never show again */
void l1_hint_cancel(void);                    /* 0x261fa8: fade the active hint out */
/* the same on installed text ids (SetHint script command replacement) */
void l1_hint_show_text(int text_id, int force);
void l1_hint_complete_text(int text_id);
void l1_hint_tick(void);                      /* per frame: cooldowns of our records (PSP 0x1444e0 does the table's) */
/* SetHint / SetHintComplete replacements (game action ABI; see hooks in port_jedib_hud.md) */
void l1h_act_sethint(void);
void l1h_act_sethintcomplete(void);

/* Gungan_B (206) JarJarHint: LSW1 frame 0x242450 tail. init: trigger lookup; frame: show / complete. */
void l1h_gungan_b_init(u8 *area);
void l1h_gungan_b_frame(u8 *area);

#endif

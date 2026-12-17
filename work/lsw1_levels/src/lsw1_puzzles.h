/* lsw1_puzzles.h - LSW1 minikit puzzles (lsw1_puzzles.c; spec work/lsw1_areacode/port_cmds_puzzles.md) */
#ifndef LSW1_PUZZLES_H
#define LSW1_PUZZLES_H
#include "lsw1_area.h"
void l1p_build_order(u8 *const *objs, int n, s32 group);   /* LSW1 0x2b6d10 */
void l1p_complete_gizmo(u8 *g, u8 *chr);                     /* LSW1 0x292bf0 */
typedef struct { s32 area, type; const char *name; } l1p_gztype;
extern const l1p_gztype l1p_gizmo_types[];                    /* lsw1_gizmo_types.c (generated) */
int l1p_gizmo_type(u8 *g);                                     /* LSW1 gizmo +0x22: 1 door, 2 gadget, 0 other */
typedef struct { s16 area; u8 chain, step; const char *objs; u8 autostart; } l1p_blowstep;   /* PSP chain / step (gizmo +0x88 / +0x89), "a\0b\0", 1 = auto_start step */
extern const l1p_blowstep l1p_blowsteps[];                    /* gen/lsw1_blowsteps.c (gen_blowsteps.py) */
extern const int l1p_nblowsteps;
void l1p_blowsteps_frame(void);                                /* finishes type-25/26-only chain steps when they come up */
void l1p_level_reset(void);                                    /* LSW1 0x2504d8 part: conveyor state = 0 */
u8 *l1p_vent_find_c(u8 *chr, u32 req);                         /* jal 0x179bbc via l1p_vent_find */
void l1p_belt(u8 *chr, float *vel);                            /* jal 0x1806ec */
void l1p_208_start(u8 *area);  void l1p_208_frame(u8 *area);                                   /* Gungan_E */
void l1p_244_start(u8 *area);  void l1p_244_init(u8 *area);  void l1p_244_frame(u8 *area);     /* Kamino_C */
void l1p_245_start(u8 *area);  void l1p_245_frame(u8 *area);                                   /* Kamino_D */
void l1p_255_start(u8 *area);  void l1p_255_init(u8 *area);  void l1p_255_frame(u8 *area);     /* Factory_B */
void l1p_255_f24(void);
void l1p_301_start(u8 *area);  void l1p_301_frame(u8 *area);                                   /* Bonus_B */
extern u8 l1p_kd_lever01b_done;          /* LSW1 0x4aa4ba */
extern volatile s32 l1p_fb_conveyor;     /* LSW1 0x54a6e4: 0 running, 1 stop requested, 2 stopped */
#endif

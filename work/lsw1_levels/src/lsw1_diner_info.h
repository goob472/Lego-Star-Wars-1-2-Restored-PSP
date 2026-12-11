/* helpers of lsw1_diner_info.c that lsw1_diner_kits.c uses too */
#ifndef LSW1_DINER_INFO_H
#define LSW1_DINER_INFO_H
#define NDOORS 18                                         /* lsw1_doors rows with a chapter (the 19th is a second spline of E1_06) */
#define TEXT(id) ((const char *)GAMEC_text_ptrs[id])
extern u32 GAMEC_text_ptrs[];
extern int GAMEI_sprintf(char *out, const char *fmt, ...);
extern volatile float GAMEI_y1, GAMEI_s1, GAMEI_y2, GAMEI_s2;
int  lsw1_door_ep(int i);
int  lsw1_find_open(u8 **obs, int n);
void lsw1_hold_others(u8 **obs, int n, u32 shut, int hold, int keep);
int  lsw1_no_fade(void);
void lsw1_put_text(const char *s, volatile float *y, volatile float *size, const float *alpha);
void lsw1_put_pink(const char *s, volatile float *y, volatile float *size, const float *alpha);
void lsw1_put_meter(const float *alpha, int big);         /* big: below, 1.25 times the size (superkit) */
void lsw1_put_kits(const float *alpha, int beside, int n, int max);
#endif

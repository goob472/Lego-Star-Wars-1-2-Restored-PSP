/* psp.h - tiny helpers for injected C code (freestanding). */
#ifndef PSP_H
#define PSP_H
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef signed char s8; typedef short s16; typedef int s32;
typedef unsigned int uint32_t; typedef int int32_t; typedef unsigned short uint16_t; typedef unsigned char uint8_t;
typedef unsigned int size_t;
#define NULL ((void *)0)
/* regs[] layout passed to --hook handlers */
enum { R_ZERO, R_AT, R_V0, R_V1, R_A0, R_A1, R_A2, R_A3, R_T0, R_T1, R_T2, R_T3, R_T4, R_T5, R_T6, R_T7,
       R_S0, R_S1, R_S2, R_S3, R_S4, R_S5, R_S6, R_S7, R_T8, R_T9, R_K0, R_K1, R_GP, R_SP, R_FP, R_RA, R_HI, R_LO };
#endif

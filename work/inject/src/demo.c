/* demo.c - proof of the C -> PRX injection path (tools\inject.py).  Behaviour-neutral on purpose:
 *   --hook    0x144200=demo_hook          (spec_gates G18 site; logs a0, reads the game flag)
 *   --jal     0x147364=demo_restart       (spec_winlose H6; forwards to the original jal target)
 *   --word    0x255ad0=demo_get_won       (spec_flow G2 MissionWon getter slot; still returns 0.0f)
 *   --replace 0x1b83c0=demo_get_mode      (spec_winlose H4 MissionMode stub; still returns 0.0f)
 */
#include "psp.h"
#include "bh_abi.h"

extern u32 game_bh_flag;                                /* game global in seg1 (0x25c324) */
extern u32 game_restart_110730(u32, u32, u32, u32);     /* game function in seg0 (0x110730) */

u32 demo_log[16];                                       /* .bss, global so it is kept */
static u32 demo_log_n;
char demo_buf[48];                                      /* .bss */
static volatile float demo_zero_f = 0.0f;               /* .data, float */
static const char demo_msg[] = "LSW2 inject demo";      /* .rodata string */
const char *demo_names[2] = { demo_msg, "second string" };   /* .data pointers -> R_MIPS_32 */
u32 demo_magic = 0x4c535732;                            /* initialised .data */
float demo_gain = 1.5f;                                 /* initialised .data (float) */
u32 demo_calls;                                         /* .bss, global */

static float demo_scale(float x) { return x * demo_gain + demo_zero_f; }

void demo_hook(u32 *regs) {
    u32 i = demo_log_n++ & 15;
    demo_log[i] = regs[R_A0] ^ game_bh_flag ^ demo_magic;
    BH_F(regs, 12) = BH_F(regs, 12);                    /* float regs are in regs[34..65] and restored */
    if (i == 0) {
        const char *s = demo_names[demo_log_n & 1];
        u32 n = 0;
        while (s[n] && n < sizeof(demo_buf) - 1) { demo_buf[n] = s[n]; n++; }
        demo_buf[n] = 0;
    }
    demo_calls++;
}

u32 demo_restart(u32 a0, u32 a1, u32 a2, u32 a3) {
    demo_calls++;
    return game_restart_110730(a0, a1, a2, a3);         /* jal into seg0 */
}

float demo_get_won(void) { return demo_scale(1.0f) * demo_zero_f; }   /* mul.s / add.s, result is 0.0f */
float demo_get_mode(void) { return demo_scale((float)game_bh_flag) * demo_zero_f; }  /* cvt.s.w, still 0 */

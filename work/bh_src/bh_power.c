/* bh_power.c - run the game at the PSP's full 333 MHz CPU clock (bus 166 MHz) instead of the default 222 MHz.
 *
 * Since 2026-12-07: smoother frame rate (headroom for more Cantina NPC traffic etc.).  Every PSP model
 * (1000/2000/3000/Go/E1000) supports 333/333/166 from user mode.
 * BOOT.BIN only imports scePowerRegisterCallback from scePower, so the scePower import entry (0x00218b0c) gets a
 * second function: its NID and stub arrays are re-pointed at bh_power_nids / bh_power_stubs (--word on +0xc/+0x10,
 * existing R_MIPS_32 relocs), the function count at +0xa goes 1 -> 2 (tools\apply_power.py, after inject), and the
 * game's two calls to the old stub (0x00206bcc boot power setup, 0x0004d67c "CheckPowerFn" thread) are redirected
 * to bh_power_register(), which registers the callback through the new stub and then sets the clock.
 * The NID is the firmware's current call (6.30 and newer). 0x737486F2, used before, is kept there for games built with
 * an SDK before 2.80: it can wait for 60 seconds, and it leaves the 222 MHz limit on while WLAN is in use (co-op). */
#include "bh.h"

extern int GAME_sceDisplaySetMode(int mode, int w, int h);
extern int GAME_sceDisplaySetFrameBuf(u32 addr, int width, int format, int sync);
extern int GAME_sceCtrlReadBufferPositive(u32 *pad, int n);
extern u32 GAME_sceKernelMaxFreeMemSize(void);
extern void GAME_sceKernelExitGame(void);

int bh_pwr_stub_regcb(int slot, int cbid);
int bh_pwr_stub_setclock(int cpu, int ram, int bus);

const u32 bh_power_nids[2] = { 0x04B7766Eu, 0x469989ADu };   /* same order as bh_power_stubs.S */

#ifdef BH_DEBUG
volatile int bh_power_dbg[3];   /* test builds: calls, last RegisterCallback result, last SetClockFrequency result */
#endif

/* Start of the two threads our code runs on, the main one (0x10c) and the background loader (0xa668). A PSP thread starts
 * with the FPU set to raise an exception on x/0, an invalid operation and overflow: the game would stop there. Neither the
 * PS2, where most of our code comes from, nor PPSSPP does that. Clear the enable, cause and flag bits; keep the rest. */
void bh_fpu_no_traps(u32 *regs)
{
    regs[66] &= ~0x0003FFFCu;
}

/* The game needs the PSP-2000's extra memory (about 40 to 50 MB free here; 19 MB without it). Custom firmware turns it on for an .iso
 * only when it is set by hand. Without it the game crashed while it started: say what is missing instead (#12). */
#define MEM_NEEDED 0x1c00000u          /* 28 MB: between the two */
static const u8 msg_font[26][5] = {    /* A to Z, 5 columns each, bit 0 = top */
    {0x7e,0x11,0x11,0x11,0x7e}, {0x7f,0x49,0x49,0x49,0x36}, {0x3e,0x41,0x41,0x41,0x22}, {0x7f,0x41,0x41,0x22,0x1c},
    {0x7f,0x49,0x49,0x49,0x41}, {0x7f,0x09,0x09,0x09,0x01}, {0x3e,0x41,0x49,0x49,0x7a}, {0x7f,0x08,0x08,0x08,0x7f},
    {0x00,0x41,0x7f,0x41,0x00}, {0x20,0x40,0x41,0x3f,0x01}, {0x7f,0x08,0x14,0x22,0x41}, {0x7f,0x40,0x40,0x40,0x40},
    {0x7f,0x02,0x0c,0x02,0x7f}, {0x7f,0x04,0x08,0x10,0x7f}, {0x3e,0x41,0x41,0x41,0x3e}, {0x7f,0x09,0x09,0x09,0x06},
    {0x3e,0x41,0x51,0x21,0x5e}, {0x7f,0x09,0x19,0x29,0x46}, {0x46,0x49,0x49,0x49,0x31}, {0x01,0x01,0x7f,0x01,0x01},
    {0x3f,0x40,0x40,0x40,0x3f}, {0x1f,0x20,0x40,0x20,0x1f}, {0x3f,0x40,0x38,0x40,0x3f}, {0x63,0x14,0x08,0x14,0x63},
    {0x07,0x08,0x70,0x08,0x07}, {0x61,0x51,0x49,0x45,0x43},
};
static const char msg_text[] =
    "THIS GAME NEEDS EXTRA MEMORY\n\n"
    "TURN ON EXTRA MEMORY IN THE SETTINGS\n"
    "OF YOUR CUSTOM FIRMWARE\n"
    "THEN START THE GAME AGAIN\n\n"
    "IT NEEDS A PSP NEWER THAN THE FIRST\n"
    "MODEL\n\n"
    "PRESS ANY BUTTON TO QUIT";

static void need_memory(void)
{
    volatile u32 *fb = (volatile u32 *)0x44000000u;      /* VRAM, uncached: 512 pixels a line, 8888 */
    u32 pad[4]; int i, x = 24, y = 50, c, r;
    for (i = 0; i < 512 * 272; i++) fb[i] = 0xff000000u;
    for (i = 0; msg_text[i]; i++) {
        int ch = msg_text[i] - 'A';
        if (msg_text[i] == '\n') { x = 24; y += 18; continue; }
        if (0 <= ch && ch < 26)
            for (c = 0; c < 10; c++) for (r = 0; r < 14; r++)
                if (msg_font[ch][c >> 1] >> (r >> 1) & 1) fb[(y + r) * 512 + x + c] = 0xffffffffu;
        x += 12;
    }
    GAME_sceDisplaySetMode(0, 480, 272);
    GAME_sceDisplaySetFrameBuf(0x44000000u, 512, 3, 1);
    for (i = 0; ; i++) {
        pad[1] = 0;
        GAME_sceCtrlReadBufferPositive(pad, 1);          /* waits for the next frame */
        if (60 < i && pad[1] & 0xf3f9u) GAME_sceKernelExitGame();
    }
}

/* Start of the main thread: as above, then the memory check */
void bh_main_start(u32 *regs)
{
    regs[66] &= ~0x0003FFFCu;
    if (GAME_sceKernelMaxFreeMemSize() < MEM_NEEDED) need_memory();
}

int bh_power_register(int slot, int cbid)
{
    int r = bh_pwr_stub_regcb(slot, cbid);
    int c = bh_pwr_stub_setclock(333, 333, 166);
#ifdef BH_DEBUG
    bh_power_dbg[0]++; bh_power_dbg[1] = r; bh_power_dbg[2] = c;
#else
    (void)c;
#endif
    return r;
}

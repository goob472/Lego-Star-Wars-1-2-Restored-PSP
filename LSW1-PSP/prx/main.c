/* lsw1.prx - runtime helpers for the LSW1 port, loaded by a hook in EBOOT start-up.
   module_start receives the game's load base (args = 4 bytes) and patches game code. */
#include <pspkerneltypes.h>
#include <pspmoduleinfo.h>
#include <psputils.h>

PSP_MODULE_INFO("LSW1PORT", 0, 1, 0);
PSP_NO_CREATE_MAIN_THREAD();

static u32 base;

#define DISP_SPECIAL_VIS 0x10000   /* DISP header +0x74: engine draws specials by visibility table */

/* Replacement for BOOT 0x15f78 (show/hide a scene object or DISP special by handle).
   Same behaviour as the original, plus: when the level's DISP header does not use the
   visibility table (all LSW1 levels), hidden specials get their draw matrix collapsed so
   stacked on/off pairs (progress lights, lock covers, shop items) stop z-fighting. */
void showhide(u32 *h, int on)
{
    if (!h || !h[0]) return;
    if (h[1]) {
        u8 *obj = (u8 *)h[1];
        u8 *x = *(u8 **)(obj + 0x40);
        if (x) *(u32 *)(x + 0x44) = (*(u32 *)(x + 0x44) & ~1u) | (on & 1);
        if (on) *(u32 *)(obj + 0x48) |= 0x200; else *(u32 *)(obj + 0x48) &= ~0x200u;
        return;
    }
    u8 *sp = (u8 *)h[2];
    if (!sp) return;
    if (on) *(u32 *)(sp + 0xb8) |= 0x202; else *(u32 *)(sp + 0xb8) &= ~0x202u;
    u8 *hdr = *(u8 **)((u8 *)h[0] + 0x1b8);
    if (*(u32 *)(hdr + 0x74) & DISP_SPECIAL_VIS) {
        s8 *v = (s8 *)(*(u8 **)(hdr + 0x48) + *(u32 *)(sp + 0xc0));
        if (on) *v |= 1; else *v &= ~1;
        return;
    }
    float *src = (float *)sp, *dst = (float *)(sp + 0x40);
    int i;
    for (i = 0; i < 12; i++) dst[i] = on ? src[i] : 0.0f;
    sceKernelDcacheWritebackRange(dst, 48);
}

static void hook(u32 at, void *fn)
{
    u32 *p = (u32 *)(base + at);
    p[0] = 0x08000000 | (((u32)fn >> 2) & 0x03ffffff);   /* j fn */
    p[1] = 0;                                              /* nop */
    sceKernelDcacheWritebackInvalidateRange(p, 8);
    sceKernelIcacheInvalidateRange(p, 8);
}

int module_start(SceSize args, void *argp)
{
    if (args < 4) return 1;
    base = *(u32 *)argp;
    hook(0x15f78, showhide);
    return 0;
}

int module_stop(SceSize args, void *argp) { return 0; }

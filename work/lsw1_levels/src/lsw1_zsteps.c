/* lsw1_zsteps.c - depth lifts that follow an animation.
 * The converter (LSW1-PSP/tools/lifts.py) draws surfaces that lie close over another one a little nearer, by the viewport's Z scale
 * and centre (GE 0x44, 0x47) in the part's own mesh list. How much an animated part needs changes on its way: it comes to lie on
 * something, or leaves it and would be drawn through what is a little in front of it. lifts.py works that out for each of its
 * poses; here the two commands are changed as the animation gets there.
 * The table is at the end of the scene's DISP chunk (gen_disp, 'ZSTP'): the chunk's last 16 bytes are 'ZSTP', the table's
 * offset in the chunk, the number of parts, 0. LSW2's scenes have none, so nothing changes for them.
 * hook 0x31c30: the end of the engine's scene animation update (0x316cc(scene, dt)), s6 = the scene: +0x44 record count,
 * +0x48 its IABL records (96 bytes; +0x58 = the frame the matrix was last made for), +0x1b8 the DISP data (chunk + 8).
 * The GE may still be drawing the frame before from these lists then (its matrices were copied into that frame's own list,
 * 0xfcb4). So the scene is only noted there, and the commands are changed once the GE is done with that frame and before the
 * new one is sent: behind the wait at 0x2f3e8 in the frame's end (0x2f384). */
#include "lsw1_area.h"

typedef struct { u32 at; u16 rec, n; struct { float from; s32 lift; } step[1]; } zcmd;      /* at: the first command, the other follows it */
volatile u32 lsw1_zsteps_n;                                /* test: parts changed so far */

static u32 ge(u32 op, float v) { union { float f; u32 u; } x; x.f = v; return op << 24 | x.u >> 8; }

/* cache 0x1b, 0($a0): write the line back, the GE reads memory */
static void flush(volatile u32 *p)
{
    register u32 a0 __asm__("$4") = (u32)p & ~63u;
    __asm__ volatile(".word 0xbc9b0000" : : "r"(a0) : "memory");
}

#define SCENES 8
static struct { u8 *chunk, *end, *iabl; u32 nrec; } todo[SCENES]; static u32 ntodo;

void lsw1_zsteps(u32 *regs)
{
    u8 *scene = (u8 *)regs[22], *disp, *chunk, *end, *iabl; u32 k;
    if (!scene || !(disp = *(u8 **)(scene + 0x1b8)) || !(iabl = *(u8 **)(scene + 0x48))) return;
    chunk = disp - 8;
    if (*(u32 *)chunk != 0x50534944u) return;              /* "DISP" */
    end = chunk + *(u32 *)(chunk + 4) - 16;
    if (*(u32 *)end != 0x5054535au) return;                /* "ZSTP" */
    for (k = 0; k < ntodo && todo[k].chunk != chunk; k++) ;
    if (k == SCENES) return;                               /* the engine has a handful at most */
    todo[k].chunk = chunk; todo[k].end = end; todo[k].iabl = iabl; todo[k].nrec = *(u32 *)(scene + 0x44);
    if (k == ntodo) ntodo++;
}

void lsw1_zsteps_go(u32 *regs)
{
    u32 j, k; (void)regs;
    for (j = 0; j < ntodo; j++) {
        u8 *chunk = todo[j].chunk, *end = todo[j].end; const zcmd *z;
        if (*(u32 *)chunk != 0x50534944u || *(u32 *)end != 0x5054535au) continue;      /* gone since */
        z = (const zcmd *)(chunk + *(u32 *)(end + 4));
        for (k = *(u32 *)(end + 8); k; k--, z = (const zcmd *)&z->step[z->n]) {
            volatile u32 *p = (volatile u32 *)(chunk + z->at); float t; u32 i, c; s32 n;
            if (z->rec >= todo[j].nrec) continue;
            t = *(float *)(todo[j].iabl + 96 * z->rec + 0x58);
            for (i = 1; i < z->n && z->step[i].from <= t; i++) ;
            n = z->step[i - 1].lift; c = ge(0x47, (float)(32767 + 9 * n));      /* lifts.command() */
            if (p[1] == c || p[1] >> 24 != 0x47 || p[0] >> 24 != 0x44) continue;
            p[0] = ge(0x44, (float)-(32768 + 8 * n)); p[1] = c; lsw1_zsteps_n++;
            flush(p); if (((u32)p ^ (u32)(p + 1)) & ~63u) flush(p + 1);
        }
    }
    ntodo = 0;
}

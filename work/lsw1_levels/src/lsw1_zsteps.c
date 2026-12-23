/* lsw1_zsteps.c - depth steps that follow an animation.
 * The converter (LSW1-PSP/tools/gen_disp.py depth_layers) draws a part that lies on another object's surface some depth steps
 * nearer, by a viewport Z command (GE 0x47) in the part's own mesh list. An animated part takes that along, and away from its
 * surface it was drawn through what is a little in front of it. moverank.py works out what each such part needs along its
 * animation; here the command is changed as the animation gets there.
 * The same for the bits of fixed surfaces drawn again over such a part (coverpatch.py): rec is then the part's record.
 * The table is at the end of the scene's DISP chunk (gen_disp, 'ZSTP'): the chunk's last 16 bytes are 'ZSTP', the table's
 * offset in the chunk, the number of commands, 0. LSW2's scenes have none, so nothing changes for them.
 * hook 0x31c30: the end of the engine's scene animation update (0x316cc(scene, dt)), s6 = the scene: +0x44 record count,
 * +0x48 its IABL records (96 bytes; +0x58 = the frame the matrix was last made for), +0x1b8 the DISP data (chunk + 8). */
#include "lsw1_area.h"

typedef struct { u32 at; u16 rec, n; struct { float from; u32 cmd; } step[1]; } zcmd;
volatile u32 lsw1_zsteps_n;                                /* test: commands changed so far */

void lsw1_zsteps(u32 *regs)
{
    u8 *scene = (u8 *)regs[22], *disp, *chunk, *end, *iabl; const zcmd *z; u32 k, nrec;
    if (!scene || !(disp = *(u8 **)(scene + 0x1b8)) || !(iabl = *(u8 **)(scene + 0x48))) return;
    chunk = disp - 8;
    if (*(u32 *)chunk != 0x50534944u) return;              /* "DISP" */
    end = chunk + *(u32 *)(chunk + 4) - 16;
    if (*(u32 *)end != 0x5054535au) return;                /* "ZSTP" */
    nrec = *(u32 *)(scene + 0x44);
    z = (const zcmd *)(chunk + *(u32 *)(end + 4));
    for (k = *(u32 *)(end + 8); k; k--, z = (const zcmd *)&z->step[z->n]) {
        volatile u32 *p = (volatile u32 *)(chunk + z->at); float t; u32 i;
        if (z->rec >= nrec) continue;
        t = *(float *)(iabl + 96 * z->rec + 0x58);
        for (i = 1; i < z->n && z->step[i].from <= t; i++) ;
        if (*p == z->step[i - 1].cmd || *p >> 24 != 0x47) continue;
        *p = z->step[i - 1].cmd; lsw1_zsteps_n++;
        {   /* cache 0x1b, 0($a0): write the line back, the GE reads memory */
            register u32 a0 __asm__("$4") = (u32)p & ~63u;
            __asm__ volatile(".word 0xbc9b0000" : : "r"(a0) : "memory");
        }
    }
}

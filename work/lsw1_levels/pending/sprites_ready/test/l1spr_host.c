/* Host harness for l1sprites.c (32-bit, zig cc -target x86-windows-gnu, see run_test.py).
 * Loads a DISP image, relocates it as the PSP loader does for the fields the hook reads (scene header +8 / +0x14,
 * instance table rel pointers, master record targets), sets the camera, then per sprite block:
 *   static: l1spr_static_pre(a0 = pb+8 or pb+0x40, a2 = pb+0x80)   dynamic: l1spr_dyn_pre/post on a fake 0x33600 list
 *   (even table entries: a3 = mesh and t0 = a previous list, as 0x14b58 passes it - PRE must clear t0, the fake 0x33600
 *   writes nothing when t0 is still set; odd entries: a3 = 0 and s2 = mesh through l1spr_dynclip_pre, as 0x3f494)
 * and writes the image + the fake lists + base addresses out for run_test.py to check.
 * usage: l1spr_host disp.bin out.bin cam8 cam10 parity */
#define L1SPR_HOST 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef signed char s8; typedef short s16; typedef int s32;
#define LSW1_AREA_H
volatile float GAMEL1G_camera[16];
#include "../l1sprites.c"

static s32 tgt(u8 *d, u32 r)
{
    s32 v = (s32)((u32)d[r + 2] << 24 | (u32)d[r + 6] << 16 | (u32)d[r + 5] << 8 | d[r + 4]);
    return (s32)r + v;
}

int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb"); long n; u8 *raw, *d, *sc, *master, *itab; u32 nrec, ninst, i, k, par;
    static u32 lists[L1SPR_MAXMESH][20];
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
    raw = malloc(n + 128); d = (u8 *)(((u32)raw + 63) & ~63u); fread(d, 1, n, f); fclose(f);
    GAMEL1G_camera[8] = (float)atof(argv[3]); GAMEL1G_camera[10] = (float)atof(argv[4]); par = atoi(argv[5]);
    sc = d + 8;
    nrec = *(u32 *)(sc + 4); ninst = *(u32 *)(sc + 0x10);
    master = sc + 8 + *(s32 *)(sc + 8); itab = sc + 0x14 + *(s32 *)(sc + 0x14);
    for (i = 0; i < nrec; i++) {                       /* record targets -> absolute (loader 0x30970) */
        u32 r = (u32)(master - d) + 8 * i, a;
        if (d[r] != 0x82 && d[r] != 0x83) continue;
        a = (u32)(d + tgt(d, r));
        d[r + 2] = a >> 24; d[r + 6] = a >> 16; *(u16 *)(d + r + 4) = (u16)a;
    }
    for (i = 0; i < ninst; i++) {
        u8 *e = itab + 12 * i;
        *(u32 *)(e + 4) = (u32)(e + 4 + *(s32 *)(e + 4)); *(u32 *)(e + 8) = (u32)(e + 8 + *(s32 *)(e + 8));
    }
    *(u32 *)(sc + 8) = (u32)master; *(u32 *)(sc + 0x14) = (u32)itab;
    *(u32 *)(sc + 0x74) = par ? 0x8000 : 0;
    { u32 regs[68] = {0}; regs[4] = (u32)sc; l1spr_scene_pre(regs); }
    printf("base %u tabmeshes %u\n", (u32)d, l1spr_n);
    for (k = 0; k < l1spr_n; k++) {
        u32 *dd = l1spr_tab[k].d, regs[68] = {0};
        u8 *pb = (u8 *)dd - 0xc0;
        /* static vs dynamic: the hook does not know; the harness uses t48 (sc+0x48 rel) like 0x13bc8 */
        u8 *t48 = sc + 0x48 + *(s32 *)(sc + 0x48);
        u32 ii = 0xffffffffu, j;
        for (j = 0; j < ninst; j++) {
            u8 *e = itab + 12 * j, *rec, *p;
            if (!*(u32 *)e) continue;
            rec = master + 8 * **(u32 **)(e + 8);
            p = (u8 *)((u32)rec[-6] << 24 | (u32)rec[-2] << 16 | *(u16 *)(rec - 4));
            if (p == pb) { ii = j; break; }
        }
        if (ii == 0xffffffffu) continue;
        if (t48[ii] & 1) {
            if (k && l1spr_tab[k - 1].d == dd) continue;
            regs[4] = (u32)(pb + (par ? 0x40 : 8)); regs[6] = (u32)(pb + 0x80);
            l1spr_static_pre(regs);
            printf("static %u %u\n", ii, (u32)pb);
        } else {
            u32 *L = lists[k], *pp = L + 18;
            *pp = (u32)L;
            regs[4] = (u32)pp; regs[5] = (u32)(pb + 0x80);
            if (k & 1) { regs[7] = 0; regs[18] = (u32)l1spr_tab[k].mesh; l1spr_dynclip_pre(regs); }
            else { regs[7] = (u32)l1spr_tab[k].mesh; regs[8] = (u32)(L + 19); l1spr_dyn_pre(regs); }
            /* what 0x33600 does: matrix list + RET, list pointer advanced; nothing when t0 (reuse) is set */
            if (!regs[8]) {
                L[0] = 0x3a000000; for (j = 1; j < 13; j++) L[j] = 0x3b000000; L[13] = 0x0b000000;
                *pp = (u32)(L + 14);
            }
            l1spr_dyn_post(regs);
            printf("dynamic %u %u %u %u %u %u\n", ii, (u32)pb, (u32)l1spr_tab[k].mesh, (u32)(L + 13), L[13], L[14]);
            printf("dynlist %u %u %u %u\n", L[13], L[14], L[15], *pp - (u32)L);
        }
    }
    printf("stat"); for (i = 0; i < 12; i++) printf(" %u", l1spr_stat[i]); printf("\n");
    f = fopen(argv[2], "wb"); fwrite(d, 1, n, f); fclose(f);
    return 0;
}

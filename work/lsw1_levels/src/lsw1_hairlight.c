/* lsw1_hairlight.c - one light for a hairpiece made of two materials (issue #158).
 * Some hairpieces are drawn in two halves: one with a hair texture, one with a plain material of that texture's average
 * colour (Anakin, Episode III: texture 103,52,5 and material 0.396,0.196,0 = 101,50,0). On the PS2 light reaches 2.0 on
 * both, so the seam does not show. The PSP clamps light x material at 1.0: TT's PSP files give a textured material the
 * colour 1.0, so the textured half clamps at the texture's own brown, while the plain half (far below 1.0) goes on
 * taking the light's tint - a yellow-green patch with a jagged edge under Cruiser_C's teal lights.
 * As for the scenery (gen_disp LIT2X): the textured half gets the PS2's colour scale (0.5) and the GE's texture colour
 * doubling, which the engine's material builder switches on by its second argument (0x37430, TFUNC 0xc9010100). */
#include "bh.h"

extern void GAMEHL_mat_build(u32 mat, const s32 *doubled);

static const struct { const char *name; u8 nmat, mat[4]; } HL[] = {    /* the textured materials of the split hairpieces */
    { "anakin_jedi", 20, { 13, 15, 0xff, 0xff } },                     /* LSW2's own model */
    { "l1anakin_jedi", 20, { 12, 14, 0xff, 0xff } },
    { "l1obiwankenobi_jedimaster", 20, { 13, 15, 0xff, 0xff } },
    { "bobafett_boy", 14, { 5, 7, 0xff, 0xff } },                      /* LSW2's own model */
    { "l1bobafett_boy", 20, { 15, 17, 0xff, 0xff } },
    { "bob", 29, { 11, 13, 15, 17 } },                                 /* LSW1's generic Jedi */
    { "padme", 18, { 12, 13, 0xff, 0xff } },                           /* LSW2's own model */
    { "l1padme", 18, { 0, 1, 0xff, 0xff } },
    { "padmeclawed", 22, { 13, 15, 0xff, 0xff } },                     /* LSW2's own model */
    { "l1padmeclawed", 22, { 0, 2, 0xff, 0xff } },
    { "l1padmebattle", 22, { 0, 2, 0xff, 0xff } },
    { "l1padmegeo", 24, { 0, 2, 0xff, 0xff } },
    { "padmeuptheduff", 17, { 0, 2, 0xff, 0xff } },
    { "padmeuptheduff_mustafar", 21, { 0, 2, 0xff, 0xff } },
    { "quigonjinn", 15, { 11, 12, 0xff, 0xff } },                      /* LSW2's own model */
    { "l1quigonjinn", 15, { 13, 14, 0xff, 0xff } },
    { "l1princessleia", 12, { 5, 7, 8, 0xff } },
    { "babyleia", 15, { 1, 3, 4, 0xff } },
};
#define HL_N ((int)(sizeof(HL) / sizeof(HL[0])))

static s32 hl_model;                       /* the model being loaded: index in HL, -1 = none of them */
volatile u32 l1hl_done;                    /* test: materials switched */

void l1hl_pre(u32 *regs)                   /* 0x3224c(path, heap, end): the model's file name without folder and extension */
{
    const char *p = (const char *)regs[W_A0], *b = p;
    int i, k;
    hl_model = -1;
    if (!p) return;
    for (; *p; p++) if (*p == '/' || *p == '\\') b = p + 1;
    for (i = 0; i < HL_N; i++) {
        for (k = 0; HL[i].name[k]; k++) {
            char c = b[k];
            if (c >= 'A' && c <= 'Z') c += 32;
            if (c != HL[i].name[k]) break;
        }
        if (!HL[i].name[k] && (!b[k] || b[k] == '.')) { hl_model = i; return; }
    }
}

void l1hl_post(u32 *regs)                  /* v0 = the loaded model: +8 material table, +0xc count */
{
    static const s32 on = 1;
    u32 m = regs[W_V0];
    int i = hl_model, k;
    hl_model = -1;
    if (i < 0 || !m || *(volatile u32 *)(m + 0xc) != HL[i].nmat) return;
    for (k = 0; k < 4 && HL[i].mat[k] != 0xff; k++) {
        u32 r = (*(u32 **)(m + 8))[HL[i].mat[k]];
        volatile float *c = (volatile float *)(r + 0x284);
        if (c[0] != 1.0f || c[1] != 1.0f || c[2] != 1.0f) continue;    /* only a neutral textured material */
        c[0] = c[1] = c[2] = 0.5f;
        GAMEHL_mat_build(r, &on);
        l1hl_done++;
    }
}

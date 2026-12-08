/*
 * draft_hud.c -- Bounty Hunter (BH) on-screen code for the PSP build (piece "hud").
 * See spec_hud.md.  All addresses are GHIDRA addresses of BOOT.BIN (relocatable module);
 * the integration step must apply the module relocation to every absolute address and
 * to every j/jal target emitted below.  Plain C, no libc.  Allegrex hard-float is used
 * (the game itself does).
 *
 * Shared symbols that other pieces must provide (do NOT define them here):
 *     bh_active   : int, nonzero while a BH mission is the current mode.  PSP reuses the
 *                   PS2 flag (0x0025c324) for its own minikit mode, so HUD code must test
 *                   this marker as well as the flag.
 *     bh_mission  : pointer to the current mission record (PS2 DAT_005f5514), or 0.
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef signed short   s16;

/* ---------------------------------------------------------------------------------- */
/* Shared BH state (provided by the "state/menu" piece)                                */
/* ---------------------------------------------------------------------------------- */
/* PS2 mission record, 0x18 bytes, 10 of them at PS2 0x003f8470 (read from SLUS_214.09). */
typedef struct bh_mission_rec {
    u16 hunter_char;    /* +0x00 hunter character id (3,51,11,18,206,5,7,30,23,28)        */
    u16 level;          /* +0x02 level id the mission is played in                        */
    s16 name_txt;       /* +0x04 text id of "MISSION n: ..." (35..44)                     */
    s16 desc_txt;       /* +0x06 text id of first briefing line (301,304,...,328)         */
    int reward_a;       /* +0x08 250000 (not used by the HUD)                             */
    int reward_b;       /* +0x0c 50000  (not used by the HUD)                             */
    u16 time_limit;     /* +0x10 180 seconds (same for all 10 missions)                   */
    u8  index;          /* +0x12 "own index" (0 in the PS2 file image, see spec)          */
    u8  pad[5];
} bh_mission_rec;

extern volatile int            bh_active;
extern volatile bh_mission_rec *bh_mission;

/* ---------------------------------------------------------------------------------- */
/* PSP functions (Ghidra addresses)                                                    */
/* ---------------------------------------------------------------------------------- */
/* float fmod(a,b)  == PS2 FUN_00112680 (a - (int)(a/b)*b) */
#define psp_fmodf        ((float (*)(float, float))0x0000ec3c)
/* float sin(angle): angle is 0..65535 = one full turn, ==PS2 table 0x491648 lookup */
#define psp_sin16        ((float (*)(unsigned short))0x0000e250)
/* HUD text: (x,y,z, sx,sy,sz, char *text, 0, r,g,b)  == PS2 FUN_00211398 (used for the timer) */
#define psp_draw_text    ((void (*)(float,float,float,float,float,float,char*,int,int,int,int))0x000c7c2c)
/* seconds -> text: (float secs, int hours=0, int minutes=1, int hundredths=1, char *buf) == PS2 FUN_00341ba0 */
#define psp_fmt_time     ((void (*)(float,int,int,int,char*))0x001d8a60)
/* HUD icon + frame: (x,y,z, scale, alphaFace, alphaFrame, charId, frameIconBase, drawFace)
 * == PS2 FUN_00295090 (func_map 0.75, verified by reading both bodies and by PSP callers
 * that pass 0x1c9 / 0x1c5 / 0x1c7 exactly like the PS2 callers). */
#define psp_draw_char_icon ((void (*)(float,float,float,float,float,float,int,int,int))0x0013eb5c)

/* title-screen text engine (PSP names of the 0x158e10 callees) */
#define psp_set_font_scale2 ((void (*)(float,float))0x000269c4)                /* PS2 FUN_0011c3f0 */
#define psp_matmul          ((void (*)(void*,void*,void*))0x0000ccbc)            /* PS2 FUN_0010ee58 */
#define psp_view_matrix     ((void* (*)(void))0x000214d8)                        /* PS2 FUN_001235d8 */
#define psp_font_begin      ((void (*)(void*))0x00027d64)                        /* PS2 FUN_0011c5e0 */
#define psp_font_setmat     ((void (*)(void*,void*))0x00026af4)                  /* PS2 FUN_0011c760 */
#define psp_font_a          ((void (*)(int))0x000261c4)                          /* PS2 FUN_0011c430 */
#define psp_font_b          ((void (*)(int))0x00026250)                          /* PS2 FUN_0011b1e0 */
#define psp_font_color      ((void (*)(void*,unsigned))0x00027e98)               /* PS2 FUN_0011c700 */
#define psp_gate_351e8      ((int  (*)(void))0x000351e8)                         /* PSP-only gate, keep */
#define psp_font_scale      ((void (*)(float,float,void*))0x00027e08)            /* PS2 FUN_0011c650 */
#define psp_text_decode     ((void (*)(char*,char*))0x000c7504)                  /* PS2 FUN_0020faa8 */
#define psp_text_width      ((float (*)(void*,char*))0x000265d0)                 /* PS2 FUN_0011b470 */
#define psp_font_pos        ((void (*)(float,float,float,void*))0x00027e50)      /* PS2 FUN_0011c6a8 */
#define psp_font_print      ((void (*)(void*,char*))0x00027ed4)                  /* PS2 FUN_0011c330 */
#define psp_font_height     ((float (*)(void*))0x0002695c)                       /* PS2 FUN_0011c548 */
#define psp_font_wrapped    ((float (*)(float,float,float,float,float,float,float,void*,char*,unsigned,void*))0x00027994) /* PS2 FUN_0011c398 */
#define psp_font_end        ((void (*)(void))0x000261f8)                         /* PS2 FUN_0011c470 */
#define psp_strcopy_xlat    ((void (*)(char*,char*))0x000055d4)                  /* PS2 FUN_0010a2f8 */

#define ORIG_TITLE_DRAW     ((void (*)(float,float,int,int))0x00158e10)

/* ---------------------------------------------------------------------------------- */
/* PSP globals                                                                          */
/* ---------------------------------------------------------------------------------- */
#define G_INT(a)   (*(volatile int*)(a))
#define G_FLT(a)   (*(volatile float*)(a))
#define G_UINT(a)  (*(volatile unsigned*)(a))

#define PSP_BH_FLAG        G_INT(0x0025c324)  /* iGpffff9abc, PS2 DAT_005f5518; also PSP minikit mode */
#define PSP_BH_TIMER       G_FLT(0x00384668)  /* PS2 DAT_005f5530 (elapsed seconds, 001d8c90 ticks it) */
#define PSP_GAME           G_UINT(0x0025c4a0) /* PTR_DAT_0025c4a0 (PS2 PTR_DAT_003f1f94) : game struct ptr value */
#define PSP_CHAR_BASE      G_UINT(0x0025c558) /* iGpffff9cf0, PS2 DAT_003f1fd8, array of characters */
#define PSP_CHAR_COUNT     G_INT (0x0025de9c) /* iGpffffb634, PS2 DAT_005c4eb0 */
#define PSP_CHAR_STRIDE    0xf68              /* same on PS2 and PSP (001351f8) */
#define PSP_PLAYER1        G_UINT(0x0025c0fc) /* iGpffff9894 = PS2 DAT_003e9298 (first active human char) */
#define PSP_PLAYER2        G_UINT(0x0025c100) /* iGpffff9898 = PS2 DAT_003e929c (second active human char) */
#define PSP_SLOT_A         G_INT(0x0025c010)  /* iGpffff97a8, PS2 DAT_003e4b48 */
#define PSP_SLOT_B         G_INT(0x0025c2c4)  /* iGpffff9a5c, PS2 DAT_003ea444 */
#define PSP_SLOT_C         G_INT(0x0025deb0)  /* iGpffffb648, PS2 DAT_005a8ef8 */
#define PSP_HUD_FADE       G_FLT(0x0025e130)  /* fGpffffb8c8, PS2 DAT_005ca0e0 (HUD slide-in 0..1) */
#define PSP_HUD_Y_TOP      G_FLT(0x0025c630)  /* fGpffff9dc8, PS2 DAT_003f2218 */
#define PSP_HUD_Y_BOT      G_FLT(0x0025c634)  /* fGpffff9dcc, PS2 DAT_003f221c */
#define PSP_CLOCK_05       G_FLT(0x0036ecc8)  /* PS2 DAT_005e90a0 (wrap clock used with fmod 0.5) */

/* ---------------------------------------------------------------------------------- */
/* 1. Target-face icon (PS2 002985c8 tail, FUN_0036da30 + FUN_00295090)                 */
/* ---------------------------------------------------------------------------------- */

/* Re-implementation of PS2 FUN_0036da30(0): nearest "active, non-human-slot, alive" character
 * to player 1.  PS2 flag test (ulong at +0x208) 0x100100000000 == high word bits 0 and 12
 * -> PSP uint at +0x20c, mask 0x1001 (PSP 00100730 / 001351f8 use the same bits).        */
static u8 *bh_find_nearest_target(void)
{
    u8 *base = (u8 *)PSP_CHAR_BASE;
    u8 *p1   = (u8 *)PSP_PLAYER1;
    u8 *best = 0;
    float bestd = 1.0e6f;                         /* PS2: fVar1 = 1e+06 */
    int i, n = PSP_CHAR_COUNT;
    if (!p1) return 0;
    for (i = 0; i < n; i++) {
        u8 *c = base + i * PSP_CHAR_STRIDE;
        if ((*(u32 *)(c + 0x20c) & 0x1001) == 0x1001 &&   /* PS2 +0x208 & 0x100100000000 */
            *(char *)(c + 0x29b) == 0 &&                  /* PS2 +0x29b == 0   */
            *(char *)(c + 0x290) == -1) {                 /* PS2 +0x290 == -1  */
            float *a = (float *)(p1 + 0x90), *b = (float *)(c + 0x90);
            float dx = a[0]-b[0], dy = a[1]-b[1], dz = a[2]-b[2];
            float d  = dx*dx + dy*dy + dz*dz;             /* PS2 FUN_0010e770(a,b,0) */
            if (d < bestd) { bestd = d; best = c; }
        }
    }
    return best;
}

static float bh_dist2(const u8 *p, const u8 *c)
{
    const float *a = (const float *)(p + 0x90), *b = (const float *)(c + 0x90);
    float dx = a[0]-b[0], dy = a[1]-b[1], dz = a[2]-b[2];
    return dx*dx + dy*dy + dz*dz;
}

/* Called from the trampoline right AFTER the timer text was drawn in 00143bc4
 * (inside:  flag != 0, not the 0x1b/0x1c screens, iGpffffb680 == 0).
 * PS2 equivalent block (002985c8):
 *   if (iVar1==0 && (t=FUN_0036da30(0)) && DAT_003e9298) { ... FUN_00295090(...) }       */
void bh_hud_after_timer(void)
{
    u8 *p1, *p2, *tgt;
    float fade, y, d, d2, pulse, a;
    int slot;

    if (!bh_active || !bh_mission) return;           /* never touch the PSP minikit mode */

    /* PS2: iVar1 = (DAT_003e4b48==0) ? DAT_003ea444 : DAT_005a8ef8; must be 0 */
    slot = (PSP_SLOT_A == 0) ? PSP_SLOT_B : PSP_SLOT_C;
    if (slot != 0) return;

    p1 = (u8 *)PSP_PLAYER1;
    if (!p1) return;
    tgt = bh_find_nearest_target();
    if (!tgt) return;

    /* fVar13: same slide-in y used by the timer text (see asm 0014425c..001442a8) */
    fade = psp_sin16((unsigned short)(int)(PSP_HUD_FADE * 16384.0f));
    y = PSP_HUD_Y_BOT + (PSP_HUD_Y_TOP - PSP_HUD_Y_BOT) * fade;

    /* pulse: sin(2*fmod(t,0.5)*65536)*0.2+0.8 */
    pulse = psp_fmodf(PSP_CLOCK_05, 0.5f);
    pulse = psp_sin16((unsigned short)(int)((pulse + pulse) * 65536.0f)) * 0.2f + 0.8f;

    d = bh_dist2(p1, tgt);
    p2 = (u8 *)PSP_PLAYER2;
    if (p2) { d2 = bh_dist2(p2, tgt); if (d2 < d) d = d2; }
    d = __builtin_sqrtf(d);
    if (d > 10.0f) d = 10.0f;
    a = pulse * (1.0f - d * 0.1f);                    /* fades out with distance (0..10 units) */
    if (a <= 0.0f) return;                            /* PS2 FUN_00295090 tests 0.0 < alpha */

    /* (0, 0.055 - y, 0, scale 0.25, a, a, hunter char id, frame icons 0x1c9/0x1ca, draw face) */
    psp_draw_char_icon(0.0f, 0.055f - y, 0.0f, 0.25f, a, a,
                       (int)bh_mission->hunter_char, 0x1c9, 1);
}

/* ---------------------------------------------------------------------------------- */
/* 2. Time limit source                                                                 */
/* ---------------------------------------------------------------------------------- */
/* C reference of what the asm stubs below do.  PSP code reads the limit as
 *   (float)(u16)*(rec + 0x38)   with rec = 0x002523dc + level*0x70   (0x252414 + lvl*0x70)
 * For BH it must be bh_mission->time_limit (PS2: *(short*)(DAT_003f8470+0x10+idx*0x18) = 180). */
unsigned bh_time_limit_secs(const u8 *level_rec)
{
    if (bh_active && bh_mission) return bh_mission->time_limit;
    return *(const u16 *)(level_rec + 0x38);
}

/* ---------------------------------------------------------------------------------- */
/* 3. Mission title / briefing (PS2 002b1938 BH branch -> replica of PSP 00158e10)       */
/* ---------------------------------------------------------------------------------- */
#define TXT_TABLE  ((char **)0x0036ef68)   /* PS2 DAT_005cab40: text id -> char* (filled at runtime) */

/* Same as PSP 00158e10 but the BH branch of PS2 002b1938:
 *   line 1/2 (level/episode titles) empty; no "%s %i" line;
 *   big line  = text[mission+4]  (copied through FUN_000055d4 like the original does for name text);
 *   briefing  = text[mission+6 ..] , at most 3 lines (PS2: iVar8 = 3 when flag && record).
 * Arguments are those of the single caller (0012e338 @0012ec9c):
 *   f12 = dt, f13 = alpha, a0 = level id (unused in BH), a1 = 0 (param_4).                 */
void bh_title_draw(float param_1, float param_2, int param_3, int param_4)
{
    char  name_buf[80];           /* auStack_8d0 */
    char  line_buf[2048];         /* auStack_840 */
    unsigned char mat[64];        /* auStack_880 */
    char *name = 0;
    int   desc, nlines, cnt;
    float y, w, h, f, f2;
    unsigned col, g, b;
    void *font;
    (void)param_3;

    psp_set_font_scale2(1.2f, 1.2f);                          /* 0x3f99999a == 1.2 */
    if (G_INT(0x0025bc80) == 0) return;                       /* font object */
    if (G_INT(0x0025c9b0) == 0) return;
    if (param_4 == 0 && 60.0f <= G_FLT(0x0025bc98)) return;

    /* --- BH selection of strings (PS2 002b1938 else-branch) --- */
    if (bh_mission->name_txt != -1 && TXT_TABLE[bh_mission->name_txt]) {
        psp_strcopy_xlat(name_buf, TXT_TABLE[bh_mission->name_txt]);
        name = name_buf;
    }
    desc = (int)bh_mission->desc_txt;

    G_FLT(0x0025bc98) = G_FLT(0x0025bc98) + param_1;          /* title timer */
    if (60.0f <= G_FLT(0x0025bc98)) {
        if (param_4 == 0) return;
        G_FLT(0x0025bc98) = 0.0f;
    }
    psp_matmul(mat, (void *)0x002c107c, psp_view_matrix());
    font = (void *)G_UINT(0x0025bc80);
    psp_font_begin(font);
    psp_font_setmat(font, mat);
    psp_font_a(4);
    psp_font_b(4);

    f  = 128.0f;
    col = G_UINT(0x0025c9a8);   /* PSP: 3 colour words, same as the original */
    g   = G_UINT(0x0025c9a4);
    if (param_4 == 0) {
        if (G_FLT(0x0025bc98) < 55.0f) {
            param_2 = param_2 * 128.0f;
        } else {
            float k = 1.0f - (G_FLT(0x0025bc98) - 55.0f) / 5.0f;
            f   = k * 128.0f;
            col = (unsigned)((float)col * k);
            g   = (unsigned)((float)g * k);
            param_2 = f * param_2;
        }
    } else {
        param_2 = f * param_2;
    }
    b = ((unsigned)(int)param_2 << 24) | ((g & 0xff) << 16) | ((col & 0xff) << 8) |
        (G_UINT(0x0025c9a0) & 0xff);
    psp_font_color(font, b);

    y = (G_FLT(0x0025bc98) * 0.5f - 5.0f) * 0.75f;
    if (psp_gate_351e8() != 0) {
        if (name) {                                           /* big (2x) mission name line */
            psp_font_scale(G_FLT(0x0025c990), G_FLT(0x0025c994) * 2.0f, font);
            psp_text_decode(name, line_buf);
            w = psp_text_width(font, line_buf);
            psp_font_pos(w * -0.5f, y, 0.0f, font);
            psp_font_print(font, line_buf);
            h = psp_font_height(font);
            y = y + h * 1.5f;
        }
        if (desc != -1) {                                     /* briefing, max 3 lines */
            psp_font_scale(G_FLT(0x0025c990), G_FLT(0x0025c994), font);
            nlines = 3;                                       /* PS2: iVar8 = 3 in BH */
            cnt = 0;
            while (cnt < nlines && TXT_TABLE[desc] && *TXT_TABLE[desc]) {
                psp_text_decode(TXT_TABLE[desc], line_buf);
                f2 = psp_font_wrapped(G_FLT(0x0025c998) * -0.5f, y, 0.0f,
                                      G_FLT(0x0025c990), G_FLT(0x0025c994),
                                      G_FLT(0x0025c998), G_FLT(0x0025c99c),
                                      font, line_buf, b, mat);
                h = psp_font_height(font);
                y = y + f2 + h;
                cnt++; desc++;
            }
        }
    }
    psp_font_end();
}

/* ---------------------------------------------------------------------------------- */
/* 4. Hook stubs (MIPS, GNU as syntax).  Addresses of patched instructions in the table */
/*    of spec_hud.md section 3.  Symbols bh_active / bh_mission are the shared ones.   */
/* ---------------------------------------------------------------------------------- */
__asm__(
"   .set push\n"
"   .set noreorder\n"
"   .set noat\n"

/* P1: 00143bc4 @001442a4  was: jal 0x000c7c2c  (HUD timer text).  Now: jal bh_timer_tramp.
 * The delay slot at 001442a8 (add.s f13,f13,f18) still runs before us: harmless.        */
"   .globl bh_timer_tramp\n"
"bh_timer_tramp:\n"
"   addiu $sp,$sp,-16\n"
"   sw    $ra,0($sp)\n"
"   jal   0x000c7c2c\n"             /* original callee, all args still in regs        */
"   nop\n"
"   jal   bh_hud_after_timer\n"     /* extra drawing (no-op unless bh_active)         */
"   nop\n"
"   lw    $ra,0($sp)\n"
"   addiu $sp,$sp,16\n"
"   jr    $ra\n"
"   nop\n"

/* P2: 00143bc4 @00144200 and 0010edc8 @0010ee44  was: lhu a0,0x38(a0)  (a0 = level row).
 * Now: jal bh_limit_stub.  Original delay-slot-next instruction (mtc1 zero,f20) executes first.
 * Returns the limit in a0 (the next instruction is mtc1 a0,f12).  Uses only v0.         */
"   .globl bh_limit_stub\n"
"bh_limit_stub:\n"
"   lui   $v0,%hi(bh_active)\n"
"   lw    $v0,%lo(bh_active)($v0)\n"
"   beq   $v0,$zero,1f\n"
"   nop\n"
"   lui   $v0,%hi(bh_mission)\n"
"   lw    $v0,%lo(bh_mission)($v0)\n"
"   beq   $v0,$zero,1f\n"
"   nop\n"
"   jr    $ra\n"
"   lhu   $a0,0x10($v0)\n"          /* mission record +0x10 = 180 */
"1: jr    $ra\n"
"   lhu   $a0,0x38($a0)\n"          /* displaced original instruction */

/* P4: 001def28 (minikit/"%i/%i" counter HUD, drawn by 00142f40 and 0010edc8): skip in BH.
 * Patch: 001def28 'addiu sp,sp,-0x80' -> 'j bh_counter_stub'.  001def2c (lw a2,-0x6544(gp))
 * stays in place and executes as the delay slot.                                         */
"   .globl bh_counter_stub\n"
"bh_counter_stub:\n"
"   lui   $v0,%hi(bh_active)\n"
"   lw    $v0,%lo(bh_active)($v0)\n"
"   bne   $v0,$zero,2f\n"
"   nop\n"
"   addiu $sp,$sp,-0x80\n"          /* displaced instruction */
"   j     0x001def30\n"             /* continue original body */
"   nop\n"
"2: jr    $ra\n"
"   nop\n"

/* P5: 0012e338 @0012ec9c  was: jal 0x00158e10 (title/briefing text, only caller).
 * Now: jal bh_title_tramp.  Delay slot (li a1,0) is kept.  f12,f13,a0,a1 are the args. */
"   .globl bh_title_tramp\n"
"bh_title_tramp:\n"
"   lui   $v0,%hi(bh_active)\n"
"   lw    $v0,%lo(bh_active)($v0)\n"
"   beq   $v0,$zero,3f\n"
"   nop\n"
"   lui   $v0,%hi(bh_mission)\n"
"   lw    $v0,%lo(bh_mission)($v0)\n"
"   beq   $v0,$zero,3f\n"
"   nop\n"
"   j     bh_title_draw\n"
"   nop\n"
"3: j     0x00158e10\n"
"   nop\n"
"   .set pop\n"
);

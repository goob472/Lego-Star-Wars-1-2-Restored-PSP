/*
 * draft_menu.c -- Bounty Hunter (BH) mission-select menu for the PSP build (BOOT.BIN)
 *
 * Piece "menu".  Companion spec: spec_menu.md (read it first; every number below is explained there).
 * Replaces PS2 FUN_0036d110 (update), FUN_0036d478 (draw), FUN_0036ddb8 (init), FUN_0036cfc0 (layout),
 * FUN_0036dd38 (all-hunters-unlocked test) and the PS2 hub trigger "block C" of FUN_002aec88.
 *
 * ALL ADDRESSES ARE GHIDRA ADDRESSES of BOOT.BIN as loaded (module-relative, base 0).
 * gp = 0x00262868 (derived from iGpffff9abc == DAT_0025c324).  File offset = address + 0x74 below
 * 0x0025a874, address + 0x70 above (segment 2).  Plain C, no libc.  NOTHING HERE WAS COMPILED OR RUN.
 *
 * ABI NOTE (verified in asm_psp/0010dfc0.asm): PSP EABI.  Float arguments go to $f12..$f19 in order of the
 * float parameters, integer arguments to $a0..$t3 in order of the integer parameters, the rest on the stack.
 * Ghidra lists them interleaved in call order; the prototypes below are written as the real C types so a
 * psp-gcc build produces the same register assignment as the game's own calls.
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;
typedef signed char    s8;
typedef short          s16;

/* ========================================================================== */
/* 1. Things OWNED BY OTHER PIECES (names must be reconciled when assembling)  */
/* ========================================================================== */
/* mission record, layout of draft_winlose.c (PS2 0x003f8470, 0x18 bytes); +0 is the TARGET's char id        */
typedef struct BhMission {
    s16 target_char;   /* +0x00 char-table id of the target (R2D2=3, ObiWan=51, ...). Portrait on the menu.  */
    s16 level;         /* +0x02 level id (same ids on PSP, verified in spec_flow)                           */
    s16 name_txt;      /* +0x04 text id 35..44 (mission name)                                               */
    s16 desc_txt;      /* +0x06 text id 301,304,..,328 (briefing; NOT used by the menu)                      */
    int unk_a, unk_b;  /* +0x08 / +0x0c  250000 / 50000, never read                                         */
    s16 time_limit;    /* +0x10 180                                                                          */
    u8  index;         /* +0x12 real mission index (0 in the PS2 image for ALL records; set it to 0..9)       */
    u8  pad[5];
} BhMission;
extern BhMission bh_table[10];     /* draft_winlose.c: initialised data                                      */
extern u8        bh_done[10];      /* draft_winlose.c: PS2 DAT_005bba14, mission completed flags              */
extern void      bh_start(int idx);/* draft_flow.c / draft_winlose.c: PS2 FUN_0036dea8 (flag=1, record, timer reset) */
extern u16       bh_pool[8];       /* draft_chars.c: PS2 DAT_005f5520, hunter ids (2,54,165,192,207,208,220,236) */
extern int       bh_pool_n;        /* draft_chars.c: PS2 DAT_005f5510                                          */

/* ========================================================================== */
/* 2. Existing PSP globals                                                    */
/* ========================================================================== */
#define PSP_DT              (*(volatile float*)0x0025de28)   /* PS2 DAT_005e906c: frame dt (fGpffffb5c0)      */
#define PSP_NEXT_LEVEL      (*(volatile int*)  0x0025c420)   /* PS2 DAT_003f122c: pending level id (iGpffff9bb8) */
#define PSP_FREEPLAY        (*(volatile int*)  0x0025c330)   /* PS2 DAT_003eba40                               */
#define PSP_MODE_B          (*(volatile int*)  0x0025c334)   /* PS2 DAT_003eba44 (set to 0 together with freeplay) */
#define PSP_PLAYERS         ((volatile u8**)   0x002498dc)   /* PS2 DAT_003e9278: player object pointers       */
#define PSP_SELECT_MASK     (*(volatile u32*)  0x0025de88)   /* PS2 DAT_005e9040 (0x40 default, set by 000f4404) */
#define PSP_BACK_MASK       (*(volatile u32*)  0x0025de8c)   /* PS2 DAT_005e9044 (0x20 default)                 */
#define PSP_PAD_BASE        0x0036d080                       /* PS2 0x5e7840 (+0x60 per pad); w2=+8, w4=+0x10   */
#define PSP_PAD_W(i,k)      (*(volatile u32*)(PSP_PAD_BASE + 0x60*(i) + 4*(k)))
#define PAD_LEFT   4u                                       /* normalised bits in w2/w4 (PS2 0x8000 / 0x2000)  */
#define PAD_RIGHT  8u
/* per-player slots filled by 0014ed50 (PS2 FUN_002a7338): char icon id, active flag, ready flag              */
#define SLOT_CHAR(i)        (((volatile s16*)0x003839f8)[i])  /* PS2 DAT_005ca7e0/2                           */
#define SLOT_ACTIVE(i)      (((volatile u8*) 0x003839fc)[i])  /* PS2 DAT_005ca7e4/5                           */
#define SLOT_READY(i)       (((volatile u8*) 0x00383a00)[i])  /* PS2 DAT_005ca7e8/9 (cleared by 0014ed50)      */
#define PSP_DIM             (*(volatile int*)  0x0025de24)   /* PS2 DAT_005a41b0 (dim selected portrait)        */
/* menu framework                                                                                              */
#define MENU_CREATING       (*(volatile int*)  0x0025b984)   /* PS2 DAT_003e22b4: 1 while the draw cb runs for item counting */
#define MENU_DEPTH          (*(volatile int*)  0x0025b988)   /* PS2 DAT_003e22b8                                */
#define MENU_COUNT          (*(volatile int*)  0x0025b990)   /* PS2 DAT_003e22c0: number of entries in the runtime table */
#define MENU_FADE           (*(volatile float*)0x0025b9d0)   /* PS2 DAT_003e2300: 0..1 fade-in                  */
#define MENU_ALPHA          (*(volatile int*)  0x0025b9d4)   /* PS2 DAT_003e2304: 0..128 text alpha             */
#define MENU_STACK          0x0034aac0                        /* PS2 0x5a38c8, entry size 0xe4                   */
#define MENU_TABLE          0x002430b8                        /* PS2 0x3e2480, entry size 0x1c, capacity 100      */
#define TXT_TABLE           ((char**)0x0036ef68)              /* PS2 DAT_005cab40: text id -> char*              */

/* ========================================================================== */
/* 3. Existing PSP functions                                                  */
/* ========================================================================== */
#define psp_sound         ((void(*)(const char*,int))0x0009c9fc)     /* PS2 FUN_001ee658; second arg 0        */
#define psp_menu_push     ((void*(*)(int,int,int))0x000c2738)        /* PS2 FUN_002081d8(id,-1,-1)             */
#define psp_menu_top_id   ((int(*)(void))0x0010ac38)                 /* PS2 FUN_002629e8: -1 = no menu         */
#define psp_item_menu_top ((int(*)(void))0x000c639c)                 /* PS2 FUN_0020e1e8: 1000..0x401 menu on top */
#define psp_menu_save_cur ((void(*)(void*))0x000c26d0)               /* PS2 FUN_0020e0e0                        */
#define psp_menu_clear    ((void(*)(void))0x000c268c)                /* PS2 FUN_0020e088: drop the whole stack  */
#define psp_ui_enter      ((void(*)(void))0x0014ed50)                /* PS2 FUN_002a7338: fill SLOT_* arrays    */
#define psp_ui_leave      ((void(*)(void))0x00140d20)                /* PS2 FUN_0029d328                         */
#define psp_char_unlocked ((int(*)(int))0x000ff7a0)                  /* PS2 FUN_00256730: !=0 unlocked           */
#define psp_approach      ((float(*)(float,float,float))0x00132688)  /* PS2 FUN_00287ca8: cur+(tgt-cur)*min(1,rate*dt) */
#define psp_orig_000c2268 ((void(*)(void*))0x000c2268)               /* "Menus used" log call that HOOK_REG displaces */
#define psp_orig_001fb934 ((void(*)(void))0x001fb934)                /* call that HOOK_TICK displaces            */

/* text:  PS2 FUN_00210748 -> PSP 000c8350.  Floats (x,y,z,sx,sy,sz,size) then ints.                           */
#define psp_text ((void(*)(float,float,float,float,float,float,float, const char*,int,int,int,int,int,int,int,int)) 0x000c8350)
/* portrait/icon:  PS2 FUN_00295090 -> PSP 0013eb5c (x,y,z,scale,a,b, charId, spriteBase, 1)                    */
#define psp_icon ((void(*)(float,float,float,float,float,float,int,int,int))0x0013eb5c)
/* spinning HUD icon:  PS2 FUN_002ad3d8 -> PSP 0014ee14 (x,y,alpha, iconIdx, cur, total)                         */
#define psp_hud_icon ((void(*)(float,float,float,int,int,int))0x0014ee14)
/* button prompts:  PS2 FUN_002954c8 -> PSP 001428fc (1.0,1.0, act0,a,b,c,d, act1,a,b,c,d)                        */
#define psp_prompts ((void(*)(float,float,int,int,int,int,int,int,int,int,int,int))0x001428fc)

/* ========================================================================== */
/* 4. New state                                                               */
/* ========================================================================== */
#define BH_MENU_ID  0x18            /* free id in the game-menu table (0x00..0x17 used); see spec section 6 */
#define BH_N        10

int   bh_menu_sel      = 0;         /* PS2 DAT_003f8560 (static, starts 0, remembered between openings)      */
float bh_menu_fade     = 0.0f;      /* PS2 DAT_005f5540                                                      */
float bh_menu_focus[BH_N];          /* PS2 DAT_005f5548[10]                                                  */
float bh_menu_x[BH_N];              /* PS2 DAT_005f5598[10] animated x                                       */
float bh_menu_tx[BH_N];             /* PS2 DAT_005f5570[10] target x                                         */
u8    bh_trig_flag     = 0;         /* PS2 DAT_005bd5fb (re-open lock, cleared when the player leaves the pad) */
float bh_trig_timer    = 0.0f;      /* PS2 DAT_005bcbcc (0.6 s after a cancel)                               */

static const char s_MenuSelect[] = "MenuSelect";   /* the game has several copies (0x22744c, ...), own copy is simpler */
static const char s_MenuBack[]   = "MenuBack";
static const char s_MenuMove[]   = "MenuMove";

/* PS2 constants (data addresses in SLUS_214.09, values read from the ELF) */
#define K_GAP      0.035f   /* PS2 DAT_003f856c */
#define K_STEP     0.12f    /* PS2 DAT_003f8570 */
#define K_SZ_OFF   0.125f   /* PS2 DAT_003f8564 portrait size, unfocused */
#define K_SZ_ON    0.2f     /* PS2 DAT_003f8568 portrait size, focused   */
#define K_ICON_Y  (-0.725f) /* PS2 DAT_003f8574 */
#define K_NAME_Y  (-0.525f) /* PS2 DAT_003f8578 */
#define K_TXT_SC   0.625f   /* PS2 DAT_003f857c */
#define K_TITLE_Y  0.525f   /* PS2 literal 0x3f066666 */
#define K_ARROW_X  0.775f   /* PS2 DAT_003f2224 == PSP 0x0025c63c (value verified identical) */
#define K_ARROW_Y  0.745f   /* PS2 DAT_003f2218 == PSP 0x0025c630 */
#define K_ARROW_SC 0.16f    /* PS2 DAT_003f2220 == PSP 0x0025c638 */
#define K_DONE_Y  (-0.495f) /* PS2 DAT_003f2be8 (-0.595) + 0.1 */

/* ========================================================================== */
/* 5. "all hunters unlocked"  (PS2 FUN_0036dd38; NO PSP twin: func_map 0001673c is wrong) */
/* ========================================================================== */
int bh_all_unlocked(void)
{
    int i;
    for (i = 0; i < bh_pool_n; i++)
        if (psp_char_unlocked(bh_pool[i]) == 0) return 0;
    return 1;                           /* PS2 also returns 1 for an empty pool */
}

/* ========================================================================== */
/* 6. layout   PS2 FUN_0036cfc0(param)  (param 1 = snap, 0 = glide)             */
/* ========================================================================== */
static void bh_menu_layout(int snap)
{
    int i;
    float x = (-(K_STEP * 4.5f) - K_GAP * 0.5f) - K_GAP * 0.5f;      /* -0.575 */
    for (i = 0; i < BH_N; i++) {
        if (i == 0 && bh_menu_sel == 0) x += K_GAP;
        bh_menu_tx[i] = x;
        if (!snap) bh_menu_x[i] = psp_approach(bh_menu_x[i], x, 5.0f);
        else       bh_menu_x[i] = x;
        x += K_STEP;
        if (i == bh_menu_sel - 1 || (i < 9 && i == bh_menu_sel)) x += K_GAP;
    }
}

/* ========================================================================== */
/* 7. init callback (table slot +4)   PS2 FUN_0036ddb8                          */
/*    called after creation and every time a menu above it is closed             */
/* ========================================================================== */
void bh_menu_init(void *menu)
{
    int i;
    (void)menu;
    bh_menu_fade = 0.0f;
    for (i = 0; i < BH_N; i++) bh_menu_focus[i] = (i == bh_menu_sel) ? 1.0f : 0.0f;
    bh_menu_layout(1);
}

/* ========================================================================== */
/* 8. draw callback (table slot +8)   PS2 FUN_0036d478                          */
/* ========================================================================== */
void bh_menu_draw(void *menu)
{
    int i, a0, a1, v0[2], v2[2];
    float fade, b0, b1, bright, bright_sel;
    int   ai = MENU_ALPHA;                      /* text alpha 0..128 (PSP passes it as 16th arg of 000c8350) */
    (void)menu;

    if (MENU_CREATING) return;                  /* PS2: if (DAT_003e22b4 == 0) */
    fade = MENU_FADE;                           /* PS2 DAT_003e2300 */

    /* mission name (orange 255,191,0) and title 345 (white) */
    psp_text(0.0f, K_NAME_Y, 1.0f, K_TXT_SC, K_TXT_SC, K_TXT_SC, 1.7f,
             TXT_TABLE[bh_table[bh_menu_sel].name_txt], 0, 0xff, 0xbf, 0x00, 1, 0, 0, ai);
    psp_text(0.0f, K_TITLE_Y, 1.0f, K_TXT_SC, K_TXT_SC, K_TXT_SC, 1.25f,
             TXT_TABLE[345], 0, 0xff, 0xff, 0xff, 1, 0, 0, ai);

    /* "completed" spinning icon (PS2 icon 499) above the portraits */
    if (bh_done[bh_menu_sel] != 0 && 0.0f < bh_menu_fade * fade)
        psp_hud_icon(0.0f, K_DONE_Y, bh_menu_fade * fade, 499, -1, -1);

    /* the ten target portraits */
    for (i = 0; i < BH_N; i++) {
        bright     = fade * (bh_menu_focus[i] * 0.3f + 0.7f);
        bright_sel = bright;
        if (i == bh_menu_sel && PSP_DIM != 0) bright_sel = bright * 0.7f;
        psp_icon(bh_menu_x[i], K_ICON_Y, 0.0f,
                 K_SZ_OFF + (K_SZ_ON - K_SZ_OFF) * bh_menu_focus[i],
                 bright, bright_sel,
                 bh_table[i].target_char, 0x1c9, 1);
    }

    /* arrows with the two players' icons; an inactive player gets brightness (int)0.25 == 0 */
    b0 = SLOT_ACTIVE(0) ? 1.0f : 0.0f;
    b1 = SLOT_ACTIVE(1) ? 1.0f : 0.0f;
    psp_icon(-K_ARROW_X, K_ARROW_Y, 0.0f, K_ARROW_SC, b0, b0, SLOT_CHAR(0), 0x1c7, 1);
    psp_icon( K_ARROW_X, K_ARROW_Y, 0.0f, K_ARROW_SC, b1, b1, SLOT_CHAR(1), 0x1c5, 1);

    /* button prompts: 0x2d6 = "select" glyph, 0x2c5 = "back" glyph, 0x2d8 = "ready" marker */
    a0 = SLOT_ACTIVE(0); a1 = SLOT_ACTIVE(1);
    if (!a0 || !a1) {
        v0[0] = v0[1] = 0x2d6;  v2[0] = v2[1] = 0x2c5;
    } else {
        for (i = 0; i < 2; i++) {
            if (SLOT_READY(i) == 0) { v0[i] = 0x2d6; v2[i] = 0x2c5; }
            else                    { v0[i] = -1;    v2[i] = 0x2d8; }
        }
    }
    psp_prompts(1.0f, 1.0f, a0, v0[0], -1, v2[0], -1, a1, v0[1], -1, v2[1], -1);
}

/* ========================================================================== */
/* 9. update callback (table slot +0xc)   PS2 FUN_0036d110                      */
/*    called every frame by 000c6498 while this menu is on top                   */
/* ========================================================================== */
void bh_menu_update(void *menu)
{
    int i, old = bh_menu_sel;
    int go = 0, back = 0, left = 0, right = 0;      /* PS2 bVar2, bVar3, bVar4, bVar5 */
    (void)menu;

    for (i = 0; i < 2; i++) {
        if (SLOT_ACTIVE(i)) {
            u32 w2 = PSP_PAD_W(i, 2), w4 = PSP_PAD_W(i, 4);   /* PS2 DAT_005e7848 / DAT_005e7850 */
            if (w2 & PSP_SELECT_MASK) {
                if (!SLOT_ACTIVE(0) || !SLOT_ACTIVE(1)) go = 1;             /* one player: confirm at once */
                else if (!SLOT_READY(i)) {
                    SLOT_READY(i) = 1;
                    if (!SLOT_READY(0) || !SLOT_READY(1)) psp_sound(s_MenuSelect, 0);
                    else go = 1;                                             /* both ready */
                }
            } else if (w2 & PSP_BACK_MASK) {
                if (!SLOT_ACTIVE(0) || !SLOT_ACTIVE(1)) back = 1;
                else if (!SLOT_READY(i)) back = 1;
                else {
                    SLOT_READY(i) = 0;
                    if (!SLOT_READY(0) && !SLOT_READY(1)) back = 1;
                    else psp_sound(s_MenuBack, 0);
                }
            } else if ((w4 | w2) & PAD_LEFT)  left  = 1;
            else if   ((w4 | w2) & PAD_RIGHT) right = 1;
        }
        if (go || back) break;                    /* PS2 loop exit tests */
    }

    if (go) {
        /* PS2: FUN_0036dea8(sel); MenuSelect; DAT_003eba44 = DAT_003eba40 = 0; DAT_003f122c = rec[sel].level */
        bh_start(bh_menu_sel);
        psp_sound(s_MenuSelect, 0);
        PSP_MODE_B   = 0;
        PSP_FREEPLAY = 0;
        PSP_NEXT_LEVEL = bh_table[bh_menu_sel].level;
    } else if (back) {
        psp_sound(s_MenuBack, 0);
        bh_trig_flag  = 1;                        /* PS2 DAT_005bd5fb = 1 */
        bh_trig_timer = 0.6f;                     /* PS2 DAT_005bcbcc = 0x3f19999a */
        psp_menu_save_cur((void*)(MENU_STACK + MENU_DEPTH * 0xe4));
        psp_menu_clear();
        /* PS2 also zeroes DAT_005e910c (a level clock); no PSP twin identified, not needed */
    } else if (left) {
        if (bh_menu_sel > 0) bh_menu_sel--;
    } else if (right && bh_menu_sel < 9) {
        bh_menu_sel++;
    }

    if (bh_menu_sel == old) {
        bh_menu_fade += PSP_DT + PSP_DT;
        if (bh_menu_fade > 1.0f) bh_menu_fade = 1.0f;
    } else {
        psp_sound(s_MenuMove, 0);
        bh_menu_fade = 0.0f;
    }
    for (i = 0; i < BH_N; i++)
        bh_menu_focus[i] = psp_approach(bh_menu_focus[i], (i == bh_menu_sel) ? 1.0f : 0.0f, 5.0f);
    bh_menu_layout(0);
}

/* ========================================================================== */
/* 10. HOOK_REG: register the menu in the runtime table                        */
/*     Patch: 0x000c2600  `jal 0x000c2268`  ->  `jal HOOK_REG`  (delay slot `move a0,s4` stays)  */
/*     000c2534 has just stored MENU_COUNT = n + 0x1a (0x000c25f0).                */
/* ========================================================================== */
typedef struct MenuEntry {
    int   id;          /* +0x00 */
    void *init;        /* +0x04 slot called after creation / after a child menu closes */
    void *draw;        /* +0x08 slot called with DAT_0025b984=1 during creation and every frame for drawing */
    void *update;      /* +0x0c per-frame input callback (000c6498) */
    void *close;       /* +0x10 called on pop */
    s16   cur_x, cur_y;/* +0x14,+0x16 remembered cursor, -1 */
    int   flag;        /* +0x18 0 */
} MenuEntry;

void HOOK_REG(void *a0)
{
    int n = MENU_COUNT;
    if (n < 100) {
        volatile MenuEntry *e = (volatile MenuEntry*)(MENU_TABLE + n * 0x1c);
        e->id     = BH_MENU_ID;
        e->init   = (void*)bh_menu_init;
        e->draw   = (void*)bh_menu_draw;
        e->update = (void*)bh_menu_update;
        e->close  = 0;
        e->cur_x  = -1;
        e->cur_y  = -1;
        e->flag   = 0;
        MENU_COUNT = n + 1;
    }
    psp_orig_000c2268(a0);                       /* the displaced call */
}

/* ========================================================================== */
/* 11. HOOK_TICK: open the menu when a player stands on terrain type 0x14       */
/*     Patch: 0x00156f40  `jal 0x001fb934`  ->  `jal HOOK_TICK` (delay slot `move s0,s2` stays) */
/*     Runs once per frame inside the hub area callback 001569e8 only.           */
/*     PS2 original: block C of FUN_002aec88 (state 0x14, flag DAT_005bd5fb, timer DAT_005bcbcc) */
/* ========================================================================== */
void HOOK_TICK(void)
{
    int i, on = 0;
    psp_orig_001fb934();                         /* the displaced call */

    for (i = 0; i < 2; i++) {
        volatile u8 *p = PSP_PLAYERS[i];
        if (p && (*(volatile u32*)(p + 0x20c) & 0x80)      /* active human (PS2 +0x208 bit 39) */
              && *(volatile s8*)(p + 0x291) != 0
              && *(volatile s8*)(p + 0xd7d) == -1          /* not in a cutscene / special action */
              && *(volatile s8*)(p + 0x295) == 0x14)       /* terrain type under the player: BH pad */
            on = 1;
    }
    if (bh_trig_flag == 0) {
        if (bh_trig_timer > 0.0f) {
            if (psp_item_menu_top() == 0) bh_trig_timer -= PSP_DT;
        } else if (psp_menu_top_id() == -1 && on) {
            psp_ui_enter();                      /* fills SLOT_CHAR/ACTIVE, clears SLOT_READY */
            psp_menu_push(BH_MENU_ID, -1, -1);
            psp_ui_leave();
        }
    } else if (!on) {
        bh_trig_flag = 0;
    }
}

/* ========================================================================== */
/* 12. HOOK_DOOR: keep the hub door "door_bounty" closed until all hunters are unlocked */
/*     (PS2 FUN_002eb740: `iVar8 == DAT_005bd06c -> bVar4 = !FUN_0036dd38()` at level 0xb0)  */
/*     PSP 0018b1f4 has the e5/e6 gate tests but lost the 4th one (DAT_00387e8c).           */
/*     Patch: 0x0018bad0 `bnel s3,a0,0x0018bb00` -> `j bh_door_stub`.  Stub in the comment  */
/*     below (MIPS, unassembled).  C part: returns 1 when the door must stay closed.          */
/* ========================================================================== */
int bh_door_locked(void)
{
    return bh_all_unlocked() ? 0 : 1;
}
/*
bh_door_stub:                         # entered by `j`; the displaced delay slot `lbu a0,0x77(s3)` has run (a0 = type)
    lw    v0, 8(t1)                   # t1 = 0x24(sp) value = &DAT_00387e80 (gate pointers); [2] = gate_e6
    beq   s3, v0, 0x0018bad8          # obstacle == e6: continue the original e6 code
    nop
    lw    v0, 0xc(t1)                 # [3] = DAT_00387e8c = "bounty" obstacle
    bne   s3, v0, 0x0018bb00          # any other obstacle: same as the original (a0 already = type byte)
    nop
    addiu sp, sp, -0x20               # save the caller-saved regs the rest of 0018b1f4 still needs
    sw    ra, 0x1c(sp)
    sw    t0, 0x18(sp)
    sw    t1, 0x14(sp)
    sw    t2, 0x10(sp)
    sw    t3, 0x0c(sp)
    jal   bh_door_locked
    nop
    lw    ra, 0x1c(sp)
    lw    t0, 0x18(sp)
    lw    t1, 0x14(sp)
    lw    t2, 0x10(sp)
    lw    t3, 0x0c(sp)
    addiu sp, sp, 0x20
    beq   v0, zero, 0x0018bb00        # unlocked: behave as before
    lbu   a0, 0x77(s3)                #   (delay slot: reload the type byte clobbered by the call)
    j     0x0018bafc                  # locked: bVar4 = 1 (a3 = s6 = 1) then `lbu a0,0x77(s3)` and the switch
    move  a3, s6
*/

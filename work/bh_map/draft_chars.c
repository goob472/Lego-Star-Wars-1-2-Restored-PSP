/*
 * draft_chars.c  -  Bounty Hunter (BH) missions, PSP port: which characters the players control,
 *                   which characters are loaded (incl. the mission target).
 *
 * Plain C, no libc.  Spec: work\bh_map\spec_chars.md  (read it first, every number is sourced there).
 *
 * ADDRESS CONVENTION
 *   All 0x00xxxxxx constants below are GHIDRA / module-relative addresses of BOOT.BIN (the module is
 *   relocatable).  Anything used as an ADDRESS (pointer deref, function pointer, address-of) must be
 *   emitted as a relocated reference by the injection tool (list it in game_syms.txt / use la+lo).
 *   Macro G() marks such constants; GBASE is 0 for the "Ghidra view" and is replaced by the toolchain.
 *   gp (Ghidra) = 0x00262868 : gp-relative game globals are written here as absolute addresses
 *   (e.g. iGpffffb7e0 = gp-0x4820 = 0x0025e048).
 *
 * HOOKS (inject.py "ADDR=SYMBOL": the 2 instructions at ADDR are displaced and run AFTER the handler,
 * handler gets uint32_t regs[34], index = MIPS register number, only regs 1-15,24,25,31 are restored
 * from regs[], i.e. the handler may change those):
 *   0x0019d378 = lsw2_hook_chars_loader     (loader 0019d1f8, once the level path string is built)
 *   0x00127ab8 = lsw2_hook_list_primary     (helper 00127a84, "*param_2 = &list" in the normal path)
 *   0x00127ad8 = lsw2_hook_list_secondary   (helper 00127a84, "*param_3 = &list" in the normal path)
 *   0x000f991c = lsw2_hook_gate_a0          (FUN_000f9918 = PS2 0024abd0, entry)
 *   0x000fab10 = lsw2_hook_gate_a0          (FUN_000fab04 = PS2 0024c0c8, entry)
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef short          s16;
typedef unsigned int   u32;
typedef int            s32;

#ifndef GBASE
#define GBASE 0u
#endif
#define G(a) ((u32)(a) + GBASE)

/* ------------------------------------------------------------------------------------------------
 * State owned by OTHER pieces (mission menu / start code).  Names must be reconciled when assembling.
 * ---------------------------------------------------------------------------------------------- */
/* PS2 DAT_005f5518 replacement: nonzero while a BH mission is selected/running.  MUST be a separate
 * marker, the PSP reuses 0x0025c324 for its minikit mode.  Cleared when the game leaves a BH level
 * (PS2 FUN_00247098 clears the flag at level change; the PSP port of that must clear this too, and it
 * must do it BEFORE the loader 0019d1f8 runs for the next level, i.e. in 000f58e0 as PS2 does). */
extern volatile s32 bh_active;
/* PS2 DAT_005f5514: pointer to the current 0x18-byte mission record (table of 10).
 * Only +0x00 (u16, id of the TARGET character, index into the character table) is used here. */
extern const volatile u16 *volatile bh_mission_rec;

/* Optional: seed for the hunter shuffle.  0 = use the game's own rand (PS2 behaviour).
 * Ad-hoc co-op: host picks a 16-bit nonzero seed, sends it to the client, both set it before the
 * level load, then both PSPs get the identical player order (see spec "co-op").  */
extern volatile u32 bh_shuffle_seed;

/* ------------------------------------------------------------------------------------------------
 * Data owned by this piece (blob .data/.bss, zero-initialised)
 * ---------------------------------------------------------------------------------------------- */
#define BH_POOL_MAX   8     /* PS2 pool array DAT_005f5520 is 16 bytes = 8 u16 (8 candidates exist) */
#define BH_TEAM_MAX   8     /* player-list cap (PS2 list A cap 8).  Lower (e.g. 4) if PSP RAM is short */
#define BH_LIST_CAP   0x30  /* PS2 list D cap: 0x30 entries (PS2 DAT_005bcf4c < 0x30) */

typedef struct { u16 id; u16 flag; } CharEntry;      /* 4-byte list entry, same as lists A/B/C */

extern u16       bh_pool[BH_POOL_MAX];   /* PS2 DAT_005f5520, shuffled order of the loader hook */
extern s32       bh_pool_n;              /* PS2 DAT_005f5510 (only valid after the loader hook ran) */
extern CharEntry bh_list_D[BH_LIST_CAP + 1]; /* PS2 DAT_005bcf50 (+terminator); 0xC4 bytes */

/* ------------------------------------------------------------------------------------------------
 * PSP game addresses (Ghidra)
 * ---------------------------------------------------------------------------------------------- */
/* character table: 0xf0 entries, stride 0x48, entry+4 = flag word (bit 0x1000000 = "bounty_hunter",
 * set by the char .txt keyword handler 0x001932e8).  Same indices as PS2 (239/240 names equal). */
#define CHR_TABLE        0x00245414u
#define CHR_STRIDE       0x48u
#define CHR_COUNT        0xf0
#define CHR_F_BOUNTY     0x01000000u
#define CHR_FLAGS(i)     (*(volatile u32 *)G(CHR_TABLE + 4u + (u32)(i) * CHR_STRIDE))
/* per-character runtime record (stride 0x11c); +0xec = s16 model-table slot (-1 = none).
 * PS2: 0x5a8f20 + i*0x11c + 0xec ; PSP: 0x3707f0 + i*0x11c + 0xec = 0x003708dc + i*0x11c */
#define CHR_MODELSLOT(i) (*(volatile s16 *)G(0x003708dcu + (u32)(i) * 0x11cu))
/* model table pointer (PSP PTR_DAT_0024a480; entries 0x10 bytes, byte +2 = type, 4 = excluded) */
#define MODEL_TABLE_PTR  (*(volatile u8 * volatile *)G(0x0024a480u))

/* character lists: array of CharEntry {id, flag}, terminated by id 0xffff, count in a gp variable */
#define LIST_A           ((CharEntry *)G(0x00388128u))               /* "player" list, cap 8   */
#define LIST_A_N         (*(volatile s32 *)G(0x0025e048u))           /* gp-0x4820 iGpffffb7e0  */
#define LIST_B           ((CharEntry *)G(0x00388150u))               /* all level chars cap 0x30*/
#define LIST_C           ((CharEntry *)G(0x00388218u))               /* ",resident" chars      */
#define LIST_C_N         (*(volatile s32 *)G(0x0025e050u))           /* gp-0x4818 iGpffffb7e8  */
/* PSP FUN_0010fdd8 = PS2 FUN_0026a5b8: rand, LCG s = (s*0x24cd+1)&0xffff, returns new s in v0 */
#define psp_rand         ((s32 (*)(void))G(0x0010fdd8u))

#define BH_RANDOM_NATIVE 0

static int bh_is_mission(void)
{
    return bh_active != 0 && bh_mission_rec != 0;
}

/* ------------------------------------------------------------------------------------------------
 * Pool of bounty hunters: port of the loop at the end of PS2 FUN_0027e590.
 *   for (i = 0; i < 0xf0; i++)
 *     if ((flags[i] & 0x1000000) && modelslot[i] != -1 && modeltable[modelslot[i]*0x10 + 2] != 4)
 *         pool[n++] = i;
 * Statically (flag set by txt parse) the candidates are 2 bobafett, 54 jangofett, 165 greedo,
 * 192 ig88, 207 bossk, 208 dengar, 220 4lom, 236 niennumb.  Which survive the model tests is only
 * known at run time.
 * ---------------------------------------------------------------------------------------------- */
static int bh_collect_pool(u16 *out, int max)
{
    int i, n = 0;
    volatile u8 *mt = MODEL_TABLE_PTR;
    for (i = 0; i < CHR_COUNT && n < max; i++) {
        s16 slot;
        if ((CHR_FLAGS(i) & CHR_F_BOUNTY) == 0)
            continue;
        slot = CHR_MODELSLOT(i);
        if (slot == -1)
            continue;
        if (mt[(u32)(s32)slot * 0x10u + 2u] == 4)
            continue;
        out[n++] = (u16)i;
    }
    return n;
}

/* rand source: game LCG (identical to PS2) or private copy seeded by bh_shuffle_seed */
static u32 bh_lcg_state;
static int bh_use_private;
static s32 bh_rand(void)
{
    if (bh_use_private) {
        bh_lcg_state = (bh_lcg_state * 0x24cdu + 1u) & 0xffffu;   /* same LCG as FUN_0010fdd8 */
        return (s32)bh_lcg_state;
    }
    return psp_rand();
}

/* PS2 FUN_00306300 shuffle, exactly:
 *   if (n > 2) { k = n*3; do { a = rand()/(0xffff/n + 1); b = rand()/(0xffff/(n-1) + 1);
 *                              swap(p[a], p[(a+b) % n]); } while (--k); }               */
static void bh_shuffle(u16 *p, int n)
{
    int k;
    if (n <= 2)
        return;
    for (k = n * 3; k > 0; k--) {
        s32 a = bh_rand() / (0xffff / n + 1);
        s32 b = bh_rand() / (0xffff / (n - 1) + 1);
        s32 j = (a + b) % n;
        u16 t = p[a];
        p[a] = p[j];
        p[j] = t;
    }
}

/* ------------------------------------------------------------------------------------------------
 * HOOK 1: loader 0019d1f8, at 0x0019d378 (displaced: move a0,s1 ; move a1,s5).
 * Runs after the list counts were reset (A/B/C count = 0, first entry 0xffff) and BEFORE the level
 * .txt is read.  PS2 equivalent: the head of FUN_00306300 (pool shuffle + pool -> list A when BH),
 * and the "flag==0" test on ",player".
 *
 * Trick for the ",player" test: the PSP code only appends a ",player" character to list A while
 * A_count < 8 (slti a2,a0,8 at 0x0019d534).  We fill A completely (pool entries + 0xffff padding)
 * and set A_count = 8, so no ",player" entry can be appended.  The terminator/copy code after the
 * parse (0x0019d6dc..0x0019d720) then writes A[8]=0xffff and copies A[0..7] to 0x00383888; the
 * 0xffff padding entries terminate the copy for every consumer (they stop at the first 0xffff).
 * ---------------------------------------------------------------------------------------------- */
void lsw2_hook_chars_loader(u32 *regs)
{
    int n, i, team;
    CharEntry *A = LIST_A;
    (void)regs;

    bh_pool_n = 0;
    if (!bh_is_mission())
        return;

    n = bh_collect_pool(bh_pool, BH_POOL_MAX);
    if (n <= 0)
        return;                      /* no hunter flagged: leave the level's own ",player" list alone */

    if (bh_shuffle_seed != 0) {
        bh_lcg_state = bh_shuffle_seed & 0xffffu;
        bh_use_private = 1;
    } else {
        bh_use_private = 0;
    }
    bh_shuffle(bh_pool, n);
    bh_pool_n = n;

    team = n < BH_TEAM_MAX ? n : BH_TEAM_MAX;
    for (i = 0; i < 8; i++) {
        if (i < team) {
            A[i].id   = bh_pool[i];
            A[i].flag = 1;           /* PS2: (&DAT_005bcd82)[..] = 1 */
        } else {
            A[i].id   = 0xffff;
            A[i].flag = 0;
        }
    }
    if (team == 1) {                 /* PS2 count==1 fix-up: second slot = copy of first */
        A[1].id   = A[0].id;
        A[1].flag = 1;
    }
    LIST_A_N = 8;                    /* blocks ",player" appends, see above */
    A[8].id = 0xffff;                /* terminator slot (0x00388148), the game rewrites it anyway */
}

/* ------------------------------------------------------------------------------------------------
 * List D (PS2 DAT_005bcf50): [hunter pool in shuffled order] [mission target] [all ",resident" chars].
 * Built lazily when the character lists are selected (cheap).  PS2 builds it inside the loader; the
 * order and the cap (0x30) are the same.
 * ---------------------------------------------------------------------------------------------- */
static void bh_list_D_add(int *n, u16 id)
{
    if (*n < BH_LIST_CAP) {
        bh_list_D[*n].id   = id;
        bh_list_D[*n].flag = 1;
        (*n)++;
    }
}

static void bh_build_list_D(void)
{
    int n = 0, i, team;
    CharEntry *C = LIST_C;

    team = bh_pool_n < BH_TEAM_MAX ? bh_pool_n : BH_TEAM_MAX;
    for (i = 0; i < team; i++)
        bh_list_D_add(&n, bh_pool[i]);

    if (bh_mission_rec != 0)                       /* PS2 tail of the pool block in FUN_00306300 */
        bh_list_D_add(&n, bh_mission_rec[0]);      /* *DAT_005f5514 = target character id */

    for (i = 0; i < LIST_C_N && C[i].id != 0xffff; i++)
        bh_list_D_add(&n, C[i].id);                /* ",resident" entries (PS2 adds them to D as well) */

    bh_list_D[n].id   = 0xffff;                    /* terminator, PS2: (&DAT_005bcf50)[count*2] = 0xffff */
    bh_list_D[n].flag = 0;
}

/* ------------------------------------------------------------------------------------------------
 * HOOK 2/3: helper 00127a84 (called by 00127ae8 = PS2 FUN_0027ea98), "normal" branch.
 *
 *   0x00127ab8  addiu t0,t0,-0x7eb0   ; t0 = 0x00390000 (hi, from lui at 0x00127aa4)
 *   0x00127abc  sw    t0,0(a1)        ; *param_2 = &list B (0x00388150)  -> local_20 (primary list)
 *
 *   0x00127ad8  addiu a0,a0,-0x7eb0   ; a0 = 0x00390000 (hi, from lui at 0x00127ac4)
 *   0x00127adc  sw    a0,0(a2)        ; *param_3 = &list B (0x00388150)  -> local_1c (secondary)
 *
 * PS2 0027ea98 in BH uses list D instead of B for the primary list (3 places) and then, because
 * `BH && mission` it stores the SAME list as the secondary list (003f1f70).
 * The displaced addiu has a relocated immediate, so we do not assume its value: we add
 * (D - B) to the register, whatever the immediate is.
 * The 0x1c level path (separate stores at 0x00127a90/0x00127ac8) is deliberately not touched
 * (PS2 keeps list 5b9d20 for level 0x1c as well).
 * ---------------------------------------------------------------------------------------------- */
void lsw2_hook_list_primary(u32 *regs)
{
    if (!bh_is_mission())
        return;
    bh_build_list_D();
    regs[8] += (u32)bh_list_D - (u32)LIST_B;      /* t0 */
}

void lsw2_hook_list_secondary(u32 *regs)
{
    if (!bh_is_mission())
        return;
    /* list D was just built by the primary hook (always called first, same call of 00127a84) */
    regs[4] += (u32)bh_list_D - (u32)LIST_B;      /* a0 */
}

/* ------------------------------------------------------------------------------------------------
 * HOOK 4/5: pure gates (PS2 flag test `DAT_005f5518 == 0` missing on the PSP).
 *   FUN_000f9918 (PS2 0024abd0): "return 0" in BH.  Entry hook at 0x000f991c: set a0 (param_1) = 0,
 *       the function's own `param_1 == 0 -> return 0` test (beq a0,zero,0x000f9bb0 at 0x000f993c) fires.
 *   FUN_000fab04 (PS2 0024c0c8): skip body in BH.  Entry hook at 0x000fab10: a0 = 0, the function's
 *       own `param_1 == 0` test (beq s5,zero,0x000fad48 at 0x000fab3c, s5 = a0 set at 0x000fab38) fires.
 * Both displaced pairs are plain `sw` instructions, no branch target in the second slot.
 * ---------------------------------------------------------------------------------------------- */
void lsw2_hook_gate_a0(u32 *regs)
{
    if (bh_is_mission())
        regs[4] = 0;
}

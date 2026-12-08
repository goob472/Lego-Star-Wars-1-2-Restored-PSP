/* draft_gates.c -- C side of the BH "gate" patches (see spec_gates.md, stubs in draft_gates.S).
 * Plain C, no libc.  PSP addresses are Ghidra addresses of BOOT.BIN (relocation: see spec).
 * Compile flags: -mno-gpopt (do not use $gp relative addressing for our new globals), -G0.
 */
typedef unsigned char  u8;
typedef unsigned short u16;
typedef short          s16;
typedef unsigned int   u32;
typedef int            s32;

/* ------------------------------------------------------------------------------------------
 * New globals (allocate in the new code/data block; all zero-initialised except BH_SELECT).
 * Names are the symbols the .S file uses.
 * ---------------------------------------------------------------------------------------- */
volatile u32 BH_ACTIVE;          /* PS2 DAT_005f5518 != 0.  The shared PSP flag DAT_0025c324 is also set by the
                                    minikit mode, so we cannot use it to mean "BH".  Set to 1 where BH starts
                                    (together with calling psp_FUN_00110730), cleared in stub_000f58e0 and by
                                    the BH end-of-mission code. */
volatile u32 BH_MISSION_PTR;     /* PS2 DAT_005f5514: pointer into bh_mission_table[] (our own copy of PS2 0x003f8470) */
volatile s32 BH_SELECT = -1;     /* PS2 DAT_003f2af0 (mission index to return to / level-script override). Consumer is
                                    PS2 0027c468 -> PSP 0012d9c0 (not in this spec). MUST be initialised to -1. */
/* PS2 DAT_005ca0a8 needs NO new global: PSP word 0x0025e170 (= gp-0x46f8) exists, is zeroed by the PSP reset function
 * 001408b4 (PS2 00299420) at 001408dc and is otherwise unused (the Ghidra dump has no DAT_ name for it because it is only
 * stored through gp).  Neighbours: 0x25e16c = PS2 005ca0a4, 0x25e174 = 005ca0ac, 0x25e178 = 005ca0b0. */
#define BH_A0A8 (*(volatile u32 *)0x0025e170)

/* List D (PS2 DAT_005bcf4c count / DAT_005bcf50 array): array of {u16 id; u16 flag} pairs, cap 0x30, 0xffff terminator.
 * Layout identical to PSP list B at 0x00388150. */
u16 BH_LIST_D[0x30 * 2 + 2];
u32 BH_LIST_D_COUNT;

/* Hunter pool (PS2 DAT_005f5510 count, DAT_005f5520[8] shorts), built by the BH-select code (other spec). */
u16 BH_POOL[8];
u32 BH_POOL_COUNT;

const char str_Mission[] = "Mission";   /* animation-set name, PS2 string 0x00455bf8 */

/* ------------------------------------------------------------------------------------------
 * PSP list globals used by 0019d1f8 (PS2 00306300).  gp = 0x00262868.
 *   A (player list)  : count iGpffffb7e0 = gp-0x4820 = 0x0025e048, array 0x00388128 (cap 8)
 *   B (all chars)    : count iGpffffb7e4 = gp-0x481c = 0x0025e04c, array 0x00388150 (cap 0x30)
 *   C (resident)     : count iGpffffb7e8 = gp-0x4818 = 0x0025e050, array 0x00388218 (cap 0x30)
 * ---------------------------------------------------------------------------------------- */
#define PSP_A_COUNT (*(volatile s32 *)0x0025e048)
#define PSP_B_COUNT (*(volatile s32 *)0x0025e04c)
#define PSP_C_COUNT (*(volatile s32 *)0x0025e050)
#define PSP_A_LIST  ((volatile u16 *)0x00388128)
#define PSP_B_LIST  ((volatile u16 *)0x00388150)
#define PSP_C_LIST  ((volatile u16 *)0x00388218)

/* Win check = PS2 FUN_0036db70 (no PSP counterpart, see batch1/2 notes). Provided by the BH-logic spec. */
extern void bh_win_check(void);

static void listD_add(u16 id)
{
    if (BH_LIST_D_COUNT < 0x30) {
        BH_LIST_D[BH_LIST_D_COUNT * 2]     = id;
        BH_LIST_D[BH_LIST_D_COUNT * 2 + 1] = 1;   /* PS2 sets flag 1 for D entries */
        BH_LIST_D_COUNT++;
    }
}

/* Called from stub_0019d1f8, i.e. right after the level .txt "characters_start/_end" parse and before the PSP
 * A-list fix-ups (0019d664..).  Emulates the 3 PS2 changes in FUN_00306300:
 *  1. pool of hunters is added to list D and (BH) to the player list A (PS2 caps A at 8, D at 0x30);
 *  2. the mission's own hunter (first short of the mission record) is added to D;
 *  3. in BH the level's ",player" characters are NOT in A  -> we simply rebuild A from the pool only.
 * D additionally gets the ",resident" characters (PS2 writes residents to B, C and D) -> copy list C.
 * Ordering differs slightly from PS2 (pool, mission hunter, then residents); PS2 order was pool shuffled first,
 * mission hunter, then residents in file order, so it is the same.
 */
void bh_post_lists(void)
{
    u32 i;
    if (!BH_ACTIVE)
        return;

    /* A := pool (already shuffled by the select code; PS2 shuffles inside 00306300 with rand 0026a5b8 = PSP 0010fdd8) */
    PSP_A_COUNT = 0;
    for (i = 0; i < BH_POOL_COUNT && PSP_A_COUNT < 8; i++) {
        PSP_A_LIST[PSP_A_COUNT * 2]     = BH_POOL[i];
        PSP_A_LIST[PSP_A_COUNT * 2 + 1] = 1;
        PSP_A_COUNT++;
    }

    BH_LIST_D_COUNT = 0;
    for (i = 0; i < BH_POOL_COUNT; i++)
        listD_add(BH_POOL[i]);
    if (BH_MISSION_PTR)
        listD_add(*(volatile u16 *)BH_MISSION_PTR);        /* record +0 = hunter character id */
    for (i = 0; i < (u32)PSP_C_COUNT; i++)
        listD_add(PSP_C_LIST[i * 2]);
    BH_LIST_D[BH_LIST_D_COUNT * 2] = 0xffff;                /* terminator */
}

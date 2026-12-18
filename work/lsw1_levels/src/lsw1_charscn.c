/* lsw1_charscn.c - LSW1's vehicle character scenes (issue #30).
 *
 * Some LSW1 vehicles are two files: chars\X\X.ghg (the animated pieces: doors, racks, ramps) and chars\X\X.gsc, a
 * one-instance scene with the whole body (MTT: the hull, 18k vertices). LSW1's area set-up (SLUS 0x252450) loads the
 * scenes of mtt, att, republicgunship, gunganbongo and royalnaboostarship into level slots when the area record's flag
 * word (word 1) has 0x80 / 0x100 / 0x400 / 0x800 / 0x2000 (0x2317b8), and registers each scene's special under the
 * character's name; a character of that name (failedneg_outro's "MTT", ...) is then drawn with it. LSW2 has the same
 * pair for its own three vehicles only: 0xff2c0 / 0xff240 load chars\<name>\<name>.psc into one of three slots of the
 * area (+0x170 / +0x180 / +0x190, freed by 0xff3f8) for 0x21 Millennium Falcon, 6 Slave I and 0xc1 imperial shuttle
 * (0x12f384..0x12f3c4), and 0x15808 registers it. Without the scenes the port drew only the .ghg pieces: Negotiations'
 * outro showed the MTT's door and droid rack with no hull around them.
 *
 * Loading: right after those three loads (hook 0x12f3d8, past the set-up's abort test) an LSW1 area loads the scenes
 * its LSW1 flags ask for (l1cs_mask, generated from the ELF by tools/mk_charscn.py: 16 areas, at most two each) into
 * free slots with 0xff240 itself (same path, registration and free as TT's three). A slot whose global handle is set
 * (0x12f374 skips it then; see below) counts as taken. LSW2 areas are untouched. The scenes are LSW1's .gsc converted
 * by lsw1_install.py (royalnaboostarship too, over TT's unused .psc: #120; republicgunship: no area sets 0x400).
 *
 * Drawing: LSW1 draws a vehicle's scene with the character, at its model matrix (0x22f754 / 0x2ac620 -> 0x231ae0
 * (level, type, matrix, reflection matrix): type -> slot -> 0x114d48). The port has the same function, 0xfd9d4
 * (called from the character draw 0xfe8c0 and the cutscene's 0x1a009c / 0x1a0690), with LSW2's three types: 0x21 ->
 * the handle at area+0x174, 6 -> +0x184, 0xc1 -> +0x194 (each unless its global 0x2498fc / 0x24990c / 0x24991c
 * holds one). Hook 0xfd9d4: an LSW1 vehicle whose scene this area loaded into slot k is passed on as the LSW2 type
 * of slot k, so the game's own code draws it, exactly where it draws TT's three. */
#include "bh.h"
#include "bh_abi.h"
#include "lsw1_gen.h"
#include "l1charscn_mask.h"

extern void GAMECS_load(void);   /* 0xff240 (type, slot, area+0x104, *(area+0x108)); saves none of s0-s3: bh_call */
extern volatile u32 GAMECS_global_handle[3][4];               /* 0x2498fc / 0x24990c / 0x24991c (+0 != 0: in use) */

#define CS_SLOT0 0x170              /* three 16-byte slots {scene, special handle...} */
#define CS_SLOTS 3

/* l1cs_mask bit i: mtt, att, republicgunship, gunganbongo, royalnaboostarship */
static const s16 cs_types[] = { 251, 268, 209, 247, 215 };
static const s32 cs_slot_lsw2[CS_SLOTS] = { 0x21, 6, 0xc1 };   /* 0xfd9d4's type for slot k */
volatile u32 lsw1_charscn_on = 1;
volatile u32 lsw1_charscn_loaded;                             /* test: scenes loaded (bit i = cs_types[i]), last area */
volatile u32 lsw1_charscn_full;                               /* test: scenes left out for want of a slot */
volatile u32 lsw1_charscn_drawn;                              /* test: draws passed on (counter) */
volatile u32 lsw1_charscn_drawn_bits;                         /* test: bit i = cs_types[i] was drawn */
static s32 cs_slot_type[CS_SLOTS];                            /* LSW1 type loaded into slot k by this file, 0 = none */
static u8 cs_slot_idx[CS_SLOTS];                              /* its index in cs_types */
static u32 cs_slot_scene[CS_SLOTS];                           /* the scene it loaded there (the slot is still ours) */

void lsw1_charscn_hook(u32 *regs)
{
    u8 *area = (u8 *)regs[17];                                /* s1: the area being set up */
    s32 id;
    u32 i, k, m, done = 0, full = 0;
    for (k = 0; k < CS_SLOTS; k++) { cs_slot_type[k] = 0; cs_slot_scene[k] = 0; }
    if (!lsw1_charscn_on || !area) return;
    id = *(volatile s32 *)(area + 0x11c);
    if (id < L1CS_FIRST_AREA || id >= L1CS_FIRST_AREA + L1CS_NUM_AREAS) return;
    m = l1cs_mask[id - L1CS_FIRST_AREA];
    for (i = 0; i < sizeof cs_types / sizeof cs_types[0]; i++) {
        u32 *slot = 0;
        if (!(m >> i & 1)) continue;
        for (k = 0; k < CS_SLOTS; k++)
            if (!*(volatile u32 *)(area + CS_SLOT0 + 16 * k) && !GAMECS_global_handle[k][0]) {
                slot = (u32 *)(area + CS_SLOT0 + 16 * k); break;
            }
        if (!slot) { full |= 1u << i; continue; }
        {   /* 0xff240 uses s0-s3 without saving them (its only caller 0xff2c0 does): call it through bh_call */
            bh_args a = BH_ARGS0; bh_ret r;
            a.i[0] = (u32)cs_types[i]; a.i[1] = (u32)slot;
            a.i[2] = (u32)(area + 0x104); a.i[3] = *(volatile u32 *)(area + 0x108);
            bh_call((void *)GAMECS_load, &a, &r);
        }
        if (*slot) {
            done |= 1u << i;
            cs_slot_type[k] = cs_types[i]; cs_slot_idx[k] = (u8)i; cs_slot_scene[k] = *slot;
        }
    }
    lsw1_charscn_loaded = done; lsw1_charscn_full = full;
}

void lsw1_charscn_draw_hook(u32 *regs)                        /* hook 0xfd9d4 (area, type, matrix, matrix2) */
{
    u8 *area = (u8 *)regs[4]; s32 t = (s32)regs[5]; u32 k;
    if (!lsw1_charscn_on || !area || t < 0) return;
    for (k = 0; k < CS_SLOTS; k++)
        if (cs_slot_type[k] == t && cs_slot_scene[k] && *(volatile u32 *)(area + CS_SLOT0 + 16 * k) == cs_slot_scene[k]
            && !GAMECS_global_handle[k][0]) {
            regs[5] = (u32)cs_slot_lsw2[k]; lsw1_charscn_drawn++; lsw1_charscn_drawn_bits |= 1u << cs_slot_idx[k];
            return;
        }
}

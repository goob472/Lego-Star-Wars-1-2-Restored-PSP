/* lsw1_variants.c - LSW1 plays one of several recordings for the sounds below; LSW2's sound list has fewer of them, or just the first.
 * In LSW1's areas the choice is made here among all of LSW1's, in LSW2's everything stays as it is.
 * Steps, landings and water (own[], #152): both games have these names with different recordings. LSW2's are up to 9 times as loud
 * and go with LSW2's lower volumes: at LSW1's volume they drowned LSW1's own second recordings, so steps seemed to be missing.
 * LSW1's recordings are added under other names (install_lsw1_levels.py OWN_TAKES); LSW1's areas and the Diner play those. */
#include "bh.h"
#include "lsw1_area.h"
extern s32 GAMEP_sfx_id(const char *name);              /* 0x9bf08 */
extern u8 GAMEP_sfx_tab[];                              /* 0x31b2c0: 0x40 bytes per sample, +4 flags and file number, +0x14 group */
extern u16 GAMEP_sfx_mask[];                            /* 0x329b40: files the area wants */
extern s16 *volatile GAMEP_sfx_bank_of;                 /* gp var 0x25d3a4: per file number its bank, -1 = not loaded */
extern u8 *volatile GAMEP_sfx_banks;                    /* gp var 0x25b120: 0x10 bytes per bank, +4 the sample data (0 while it loads) */
extern volatile s32 lsw1_sfxset_state;                  /* lsw1_sfxset.c: 1 = an LSW1 area or the Diner is on */
int lsw1_obsfx_area(u8 *area);
static const char *const list[] = {                     /* leader, the others, 0 */
    "JForcePush", "JForcePush2", 0, "SaberMove01", "SaberMove02", "SaberMove03", "SaberMove04", 0,
    "SaberSaber01", "SaberSaber02", "SaberSaber03", "SaberSaber04", 0, "SaberSmack01", "SaberSmack02", "SaberSmack03", "SaberSmack05", 0,
    "SabDefBlas", "SabDefBlas2", "SabDefBlas3", "SabDefBlas4", 0, "SabFField", "SabFField2", 0,
    "FS_JWalkM", "FS_JWalkM2", 0, "FS_JWalkS", "FS_JWalkS2", 0, "FS_DWalkM", "FS_DWalkM2", 0, "FS_DWalkS", "FS_DWalkS2", 0,
    "FS_PWalkM", "FS_PWalkM2", 0, "FS_WaterWade", "FS_WaterWade2", 0,
    "LegoSingle", "LegoSmall_2", "LegoSmall_3", "LegoSmall_4", "LegoMedium_1", "LegoMedium_2", "LegoMedium_3", "LegoMedium_4", 0,
    "LegoClicks", "LegoClicks2", "LegoClicks3", 0, "FallApart01", "FallApart02", "FallApart03", "FallApart04", 0,
    "BlastHit", "BlastHit2", "BlastHit3", "BlastHit4", "BlastHit5", "BlastHit6", 0, "DroidDie01", "DroidDie02", 0,
    "R2D201", "R2D202", "R2D203", "R2D204", 0, "Ami_Hurt", "Ami_Hurt2", "Ami_Hurt3", 0, "Ana_Hurt", "Ana_Hurt2", "Ana_Hurt3", 0,
    "AnB_Hurt", "AnB_Hurt2", 0, "Obi_Hurt", "Obi_Hurt2", "Obi_Hurt3", 0, "Qui_Hurt", "Qui_Hurt2", 0, "C3_Hurt", "C3_Hurt2", "C3_Hurt3", 0,
    "C3_Death", "C3_Death2", 0, "TC_Hurt", "TC_Hurt2", "TC_Hurt3", 0, "TC_Death", "TC_Death2", 0, "JJ_Hurt", "JJ_Hurt2", 0,
    "JJ_Death", "JJ_Death2", 0, "MaulHurt", "MaulHurt2", "MaulHurt3", 0, "YodaHurt", "YodaHurt2", "YodaHurt3", 0,
    "Explode1", "Explode2", "Explode3", "Explode4", 0,
    "TrainDroidMove", "TrainDroidMove3", "TrainDroidMove4", "TrainDroidMove5", 0, "TrainDroidBlast", "TrainDroidBlast2", 0 };
static const char *const own[][2] = {                   /* the name the game plays, LSW1's recording of it */
    { "FS_JWalkM", "L1_FS_JWalkM" }, { "FS_JWalkS", "L1_FS_JWalkS" }, { "FS_JLandM", "L1_FS_JLandM" }, { "FS_JLandS", "L1_FS_JLandS" },
    { "FS_DWalkM", "L1_FS_DWalkM" }, { "FS_DWalkS", "L1_FS_DWalkS" }, { "FS_DLandM", "L1_FS_DLandM" }, { "FS_DLandS", "L1_FS_DLandS" },
    { "FS_PWalkM", "L1_FS_PWalkM" }, { "FS_WaterWade", "L1_FS_WaterWade" }, { "FS_WaterJump", "L1_FS_WaterJump" },
    { "FS_WaterOut", "L1_FS_WaterOut" } };
#define OWN ((int)(sizeof own / sizeof own[0]))
#define N ((int)(sizeof list / sizeof list[0]))
#define GROUPS 34
static s16 id[N], own_id[OWN][2]; static u8 first[GROUPS], count[GROUPS]; static s16 kept[GROUPS]; static s8 ready, on; static u32 seed = 1;
#define FLAGS(s) (*(volatile u32 *)(GAMEP_sfx_tab + (s) * 0x40 + 4))
#define GROUP(s) (*(volatile s16 *)(GAMEP_sfx_tab + (s) * 0x40 + 0x14))
#define FILENO(s) (((int)(FLAGS(s) << 17)) >> 17)
static int wanted(int s) { int f = FILENO(s); return f >= 0 && (GAMEP_sfx_mask[f >> 4] >> (f & 15) & 1); }
static int loaded(int s)
{
    int f = FILENO(s), b;
    if (f < 0 || !GAMEP_sfx_bank_of || !GAMEP_sfx_banks) return 0;
    b = GAMEP_sfx_bank_of[f];
    return b >= 0 && *(volatile u32 *)(GAMEP_sfx_banks + b * 0x10 + 4);
}
/* while an area chooses its samples (end of lsw1_obsfx_want): with a sound come all its versions; LSW2's areas get LSW2's groups back */
void lsw1_variants_area(int lsw1, void (*mark)(s32))
{
    int i, k, g = 0;
    if (!ready) {
        for (i = 0; i < N && g < GROUPS; g++) {
            first[g] = (u8)i; count[g] = 0;
            for (; i < N && list[i]; i++) { id[i] = (s16)GAMEP_sfx_id(list[i]); count[g]++; }
            i++; kept[g] = id[first[g]] >= 0 ? GROUP(id[first[g]]) : -1;
        }
        for (i = 0; i < OWN; i++) for (k = 0; k < 2; k++) own_id[i][k] = (s16)GAMEP_sfx_id(own[i][k]);
        ready = 1;
    }
    for (g = 0; g < GROUPS; g++) {
        k = id[first[g]];
        if (k < 0) continue;
        GROUP(k) = lsw1 ? -1 : kept[g];
        if (!lsw1 || !(wanted(k) || (FLAGS(k) & 0x20000))) continue;
        for (i = 1; i < count[g]; i++) if (id[first[g] + i] >= 0) mark(id[first[g] + i]);
    }
    for (i = 0; lsw1 && i < OWN; i++) {
        k = own_id[i][0];
        if (k >= 0 && own_id[i][1] >= 0 && (wanted(k) || (FLAGS(k) & 0x20000))) mark(own_id[i][1]);
    }
    on = (s8)lsw1;
}
/* hook 0x9c398 (every sound starts here): a0 = sample */
void lsw1_variant(u32 *regs)
{
    int g, s = (s32)regs[W_A0], v;
    if (!on || s < 0 || lsw1_sfxset_state != 1) return;  /* `on` is set while the area loads, the state when it starts */
    for (g = 0; g < GROUPS; g++) if (id[first[g]] == s) break;
    if (g < GROUPS) {
        v = id[first[g] + (int)((seed = seed * 0x19660du + 0x3c6ef35fu, seed >> 16) % count[g])];
        if (v >= 0) s = v;
    }
    for (g = 0; g < OWN; g++) if (own_id[g][0] == s) { if (own_id[g][1] >= 0 && loaded(own_id[g][1])) s = own_id[g][1]; break; }
    regs[W_A0] = (u32)s;
}

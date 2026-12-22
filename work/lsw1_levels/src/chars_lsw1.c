/* chars_lsw1.c - workstream C (LSW1 characters). See work/lsw1_levels/notes/C.md.
 *
 * 1. Per-character arrays re-homed for 242 + N entries (src/moves_chars.txt retargets every relocated reference):
 *      state array   seg1 0x115f78 (vaddr 0x3707f0), 0x11c bytes per character  -> lsw1_chars_state
 *      model array   seg1 0x1269b8 (vaddr 0x381230), 4 bytes per character      -> lsw1_chars_models
 *      pointer array seg1 0x1430c8 (vaddr 0x39d940), 4 bytes per character      -> lsw1_chars_ptrs
 *    (the table 0x245414 itself is generated: OUT/gen/chars_lsw1_table.c). All .bss, zero at start like the originals.
 * 2. Unlock routing. LSW2 keeps character unlocks in 256-bit fields (save +0x380 / +0x3a0) and an s16[128] list, so
 *    ids >= 242 must never reach them. The three functions that touch them are replaced (src/hooks_chars.txt):
 *      0x0ff61c  grid record if the character may be picked / bought (lsw1_char_avail)
 *      0x0ff7a0  non-zero if the character is usable (lsw1_char_usable; also BH code's GAME_char_unlocked)
 *      0x0ff964  unlock (lsw1_char_unlock)
 *    Each is a 1:1 C port of the original for ids < 242 (addresses in the comments) plus the LSW1 branch:
 *    ids >= 242 use lsw1_char_unlocked/_bought/_set_unlocked/_set_bought (A2, src/lsw1_save.h).
 * 3. Dexter's shop: lsw1_shop_enter()/lsw1_shop_leave() + the purchase wrap (0x1dfc24) and the type-6 / LSW1-level
 *    rules in lsw1_char_avail. Opened by D1's counter trigger (src/lsw1_shop2.c).
 * 4. E1 (notes/E1.md): every LSW1 roster character has its OWN entry >= 242 (LSW2-named ones as copies 304..), so the
 *    story unlocks, Dexter's list and the grid records only ever carry LSW1 ids; LSW2's bits/list are never written by
 *    LSW1 play. Id 255 is an unused placeholder (0xff = "none" in scripts). The grid holds 126 + 56 records (more than
 *    the stock 128: cap and draw position array raised by post_chars.py / moves_chars.txt).
 */
#include "chars_lsw1_gen.h"
#include "chars_lsw1.h"
#if __has_include("lsw1_save.h")
#include "lsw1_save.h"
#else   /* A2's header not there yet: same declarations as the SPEC save API */
unsigned char *lsw1_level_rec(int level);
int  lsw1_char_unlocked(int char_id);
void lsw1_char_set_unlocked(int char_id);
int  lsw1_char_bought(int char_id);
void lsw1_char_set_bought(int char_id);
#endif

typedef unsigned char u8; typedef signed char s8; typedef short s16; typedef unsigned short u16;
typedef unsigned int u32; typedef int s32;

#define STATE_SZ 0x11c
u8    lsw1_chars_state[LSW1_CHARS_TOTAL * STATE_SZ] __attribute__((aligned(16)));   /* was 0x3707f0 */
void *lsw1_chars_models[LSW1_CHARS_TOTAL] __attribute__((aligned(16)));            /* was 0x381230 */
void *lsw1_chars_ptrs[LSW1_CHARS_TOTAL] __attribute__((aligned(16)));              /* was 0x39d940 */
/* BH code (game_syms_all.txt GAME_char_runtime 0x3708dc = state +0xec, s16 grid slot) reads the live array. */
__asm__(".globl GAME_char_runtime\n.set GAME_char_runtime, lsw1_chars_state + 0xec\n");

/* weak fallbacks so the blob links before/without A2's lsw1_save.c (A2's strong definitions win) */
__attribute__((weak)) unsigned char *lsw1_level_rec(int level) { (void)level; return 0; }
__attribute__((weak)) int  lsw1_char_unlocked(int c) { (void)c; return 0; }
__attribute__((weak)) void lsw1_char_set_unlocked(int c) { (void)c; }
__attribute__((weak)) int  lsw1_char_bought(int c) { (void)c; return 0; }
__attribute__((weak)) void lsw1_char_set_bought(int c) { (void)c; }

extern u8   GAMEC_save[];                 /* 0x36e880 */
extern s16  GAMEC_unlock_list[];          /* 0x24a37c s16[128] */
extern s32  GAMEC_unlock_count;           /* 0x25df18 = gp-0x4950 */
extern u8   GAMEC_grid_ptr[];             /* 0x24a480 */
extern u8   GAMEC_bonus_state[];          /* 0x381f60 */
extern u8   GAMEC_extra_chars[];          /* 0x24a4b8 u8[133] */
extern u8   GAMEC_shop_items[];           /* 0x382180 */
extern char GAMEC_shop_buy_ret[];         /* 0x1dfa54 */
int GAMEC_minikit_level(int c);           /* 0x126c88 */
int GAMEC_bonus_index(int c);             /* 0x126cc0 */
int GAMEC_episode_done(int ep, int x);    /* 0x1270f4 */
int GAMEC_type5_check(void);              /* 0x1de6cc */

#define SAVE_W(off)   (*(volatile u32 *)(GAMEC_save + (off)))
#define CHARBIT(base, id) (SAVE_W((base) + (((id) >> 5) << 2)) & (1u << ((id) & 31)))
#define GRID_SLOT(id) (*(volatile s16 *)(lsw1_chars_state + (u32)(id) * STATE_SZ + 0xec))
#define LSW1(id)      ((id) >= LSW1_CHARS_FIRST)

static int lsw1_has(int id) { return lsw1_char_unlocked(id) || lsw1_char_bought(id); }

/* #92: characters unlocked by this results screen, shown locked on the grid until the unlock page has flown them there */
#define NEW_MAX 8
s16 lsw1_chars_new_ids[NEW_MAX]; u8 lsw1_chars_new_landed[NEW_MAX]; static int new_count;   /* not static: tests read them */
extern volatile u8 GAMEF1_results[];      /* 0x253a90: +0x99 pages, +0x9a page shown, +0xb4 page list */
void lsw1_chars_new_clear(void) { new_count = 0; }
int lsw1_chars_new(int k) { return k >= 0 && k < new_count ? lsw1_chars_new_ids[k] : -1; }
static int unlock_page_ahead(void)        /* the status screen has its unlock page (5) still to show or showing */
{
    int i, n = GAMEF1_results[0x99];
    if (n > 24) return 0;
    for (i = GAMEF1_results[0x9a]; i < n; i++) if (GAMEF1_results[0xb4 + i] == 5) return 1;
    return 0;
}
static int waits_to_land(int id)
{
    int k;
    for (k = 0; k < new_count; k++) if (lsw1_chars_new_ids[k] == id) return !lsw1_chars_new_landed[k] && unlock_page_ahead();
    return 0;
}
static int lsw1_shown(int id) { return lsw1_has(id) && !waits_to_land(id); }

/* story flag (record +1) of a level: LSW2 records in the save block for 0..31 (incl. native 29-31), A2's LSW1 records */
static int level_story_done(int lvl)
{
    if (lvl < 0) return 0;
    if (lvl < 32) return GAMEC_save[0x1a0 + lvl * 12 + 1] != 0;
    { unsigned char *r = lsw1_level_rec(lvl); return r && r[1]; }
}

static int all_lsw1_chapters_done(void)
{
    const signed char *p;
    for (p = lsw1_story_levels; *p >= 0; p++) if (!level_story_done(*p)) return 0;
    return 1;
}

int lsw1_shop_active;
static const u8 *shop_rec(int id)          /* Dexter's list record of a character, or 0 */
{
    const struct lsw1_grid_rec *r;
    for (r = lsw1_shop_grid; *(const s16 *)r != -1; r++) if (*(const s16 *)r == id) return (const u8 *)r;
    return 0;
}

/* type rules of a grid record (0x0ff6a4..0x0ff770) + our type 6 and LSW1 level gates */
static int rec_rule(const u8 *rec)
{   /* bit tests on purpose: a switch / if-chain on one value becomes a jump table, which inject.py cannot relocate */
    u32 m = rec[2] < 32 ? 1u << rec[2] : 0;
    if (m & (1u << 0)) return 1;                                          /* buy any time */
    if (m & (1u << 2)) return (s8)rec[3] != -1 && level_story_done((s8)rec[3]);   /* after level story (+0x1a1) */
    if (m & (1u << 3)) return GAMEC_episode_done(0, 0) && GAMEC_episode_done(1, 0) && GAMEC_episode_done(2, 0);
    if (m & (1u << 5)) return GAMEC_type5_check();
    if (m & (1u << 6)) return all_lsw1_chapters_done();                  /* LSW1 "special" (Darth Sidious) */
    return 0;                                                             /* 1, 4: unlock bit only */
}

/* --replace 0x0ff61c: grid record pointer if id may be picked (or bought), else 0. */
void *lsw1_char_avail(int id)
{
    s16 slot;
    const u8 *rec;
    if (id < 0 || id >= LSW1_CHARS_TOTAL) return 0;
    slot = GRID_SLOT(id);                                                 /* 0x0ff644 lh +0xec */
    if (slot == -1) return 0;
    rec = (const u8 *)lsw1_grid + slot * 16;                              /* *(0x24a480) + slot*16 */
    if (lsw1_shop_active) {                                               /* Dexter's counter: LSW1 rules */
        const u8 *s = shop_rec(id);
        if (LSW1(id) ? lsw1_has(id) : CHARBIT(0x3a0, id)) return (void *)rec;
        if (s && (lsw1_save_shop[0] >> ((const struct lsw1_grid_rec *)s - lsw1_shop_grid)) & 1) return (void *)rec;   /* code entered (LSW1 0x22fd28) */
        return (s && rec_rule(s)) ? (void *)rec : 0;
    }
    if (LSW1(id)) return lsw1_shown(id) ? (void *)rec : 0;
    if (CHARBIT(0x3a0, id)) return (void *)rec;                           /* 0x0ff680 bits B */
    return rec_rule(rec) ? (void *)rec : 0;
}

/* --replace 0x0ff7a0: usable (unlocked / bought / minikit vehicle / bonus); 1..4 = how, 0 = no. */
int lsw1_char_usable(int id)
{
    int k, i;
    if (LSW1(id)) return (id < LSW1_CHARS_TOTAL && lsw1_shown(id)) ? 3 : 0;
    k = GAMEC_minikit_level(id);                                          /* 0x0ff7b0 */
    if (k != -1) return GAMEC_save[0x1a0 + k * 12 + 4] ? 1 : 0;           /* rec +4 all minikits */
    k = GAMEC_bonus_index(id);                                            /* 0x0ff800 */
    if (k != -1) {
        if (GAMEC_bonus_state[0]) return 0;
        return GAMEC_bonus_state[k * 8 + 0x113] ? 2 : 0;
    }
    for (i = 0; GAMEC_unlock_list[i] != -1; i++)                          /* 0x0ff850 unlocked list */
        if (GAMEC_unlock_list[i] == id) return 3;
    for (i = 0; i < 133; i++)                                             /* 0x0ff894 */
        if (GAMEC_extra_chars[i] == id) {
            if (GAMEC_bonus_state[0]) return 0;
            return (*(volatile u32 *)(GAMEC_bonus_state + 0x1d8 + ((i >> 5) << 2)) >> (i & 31)) & 1 ? 4 : 0;
        }
    return 0;
}

/* --replace 0x0ff964: unlock (story / purchase). Returns 1 when newly unlocked. */
int lsw1_char_unlock(int id)
{
    int n;
    if (LSW1(id)) {
        void *ra = __builtin_return_address(0);
        int k;
        for (k = 0; k < new_count; k++) if (lsw1_chars_new_ids[k] == id && !lsw1_chars_new_landed[k]) { lsw1_chars_new_landed[k] = 1; return 1; }   /* #92 its icon landed */
        if (id >= LSW1_CHARS_TOTAL || lsw1_has(id)) return 0;
        if (ra == (void *)GAMEC_shop_buy_ret) lsw1_char_set_bought(id); else lsw1_char_set_unlocked(id);
        return GRID_SLOT(id) != -1;
    }
    if (id < 0 || GRID_SLOT(id) == -1) return 0;                          /* 0x0ff988 */
    if (lsw1_char_usable(id)) return 0;                                   /* 0x0ff9a4 */
    n = GAMEC_unlock_count;
    if (n == 0x80) return 0;                                              /* 0x0ff9bc list full */
    GAMEC_unlock_list[n] = (s16)id; GAMEC_unlock_count = n + 1; GAMEC_unlock_list[n + 1] = -1;
    SAVE_W(0x3a0 + ((id >> 5) << 2)) |= 1u << (id & 31);                  /* 0x0ffa20 bits B */
    SAVE_W(0x380 + ((id >> 5) << 2)) |= 1u << (id & 31);                  /* 0x0ffa28 bits A */
    return 1;
}

/* ------------------------------------------------------------------------------------------------ API */
static int lower(int c) { return (c >= 'A' && c <= 'Z') ? c + 32 : c; }

int lsw1_char_id(const char *name)
{
    int i;
    if (!name) return -1;
    for (i = 0; i < LSW1_CHARS_TOTAL; i++) {
        const char *a = (const char *)lsw1_chars_table[i].w[3], *b = name;
        if (!a || !lsw1_chars_table[i].w[2]) continue;                      /* defensive: no name pointer */
        while (*a && lower(*a) == lower(*b)) { a++; b++; }
        if (!*a && !*b) return i;
    }
    return -1;
}

/* E1: LSW1 story wins never write LSW2's character bits. A name of the manifest "unlocks" (LSW1/LSW2
 * spelling, e.g. "quigonjinn") resolves to its LSW1 own entry: an LSW1-only id (darthsidious 242) directly, an
 * LSW2 id through lsw1_copy_map (generated: LSW2 id -> LSW1 copy id >= 242). Its state goes to the LSW1 save block
 * (lsw1_char_set_unlocked). A name without an LSW1 entry is ignored (never routed to 0xff964). */
static int lsw1_own_id(int id)
{
    int i;
    if (id >= LSW1_CHARS_FIRST && id < LSW1_CHARS_TOTAL && id != LSW1_CHAR_UNUSED) return id;
    for (i = 0; lsw1_copy_map[i][0] >= 0; i++) if (lsw1_copy_map[i][0] == id) return lsw1_copy_map[i][1];
    return -1;
}

int lsw1_chars_story_unlock(int id)
{
    id = lsw1_own_id(id);
    if (id < 0 || lsw1_has(id)) return 0;
    lsw1_char_set_unlocked(id);
    if (new_count < NEW_MAX) { lsw1_chars_new_landed[new_count] = 0; lsw1_chars_new_ids[new_count++] = (s16)id; }
    return 1;
}

int lsw1_chars_story_unlock_name(const char *name) { return lsw1_chars_story_unlock(lsw1_char_id(name)); }

/* ------------------------------------------------------------------------------------------------ Dexter's shop */
#define GRID_U16(off) (*(volatile u16 *)(GAMEC_grid_ptr + (off)))
#define ITEM(i)       (GAMEC_shop_items + (i) * 0x5c)
extern s32 GAMEC_shop_item_count;         /* 0x25e28c = gp-0x45dc, shop page items (<= 64) */
extern u32 GAMEC_text_ptrs[];             /* 0x36ef68 text id -> string */
static void *saved_ptr; static u16 saved_cnt, saved_cnt2, saved_first;

static void str_copy(char *d, const char *s, int max) { while (--max > 0 && *s) *d++ = *s++; *d = 0; }

/* Swap the engine grid for Dexter's list and fill the character page the way the Cantina's builder (0x1e2684..)
 * does for its items, without the Cantina-scene calls: +0..0x47 name (text id or table name), +0x48 id, +0x4a 0,
 * +0x4b bought = usable now (never LSW2's shop bits +0x358), +0x4c LSW1 price. */
void lsw1_shop_enter(void)
{
    int i, n = 0;
    if (lsw1_shop_active) return;
    saved_ptr = *(void **)GAMEC_grid_ptr; saved_cnt = GRID_U16(6); saved_cnt2 = GRID_U16(8); saved_first = GRID_U16(10);
    *(void **)GAMEC_grid_ptr = lsw1_shop_grid;
    GRID_U16(6) = LSW1_SHOP_COUNT; GRID_U16(8) = LSW1_SHOP_COUNT; GRID_U16(10) = 0;
    lsw1_shop_active = 1;
    for (i = 0; i < LSW1_SHOP_COUNT && n < 64; i++) {
        const u8 *r = (const u8 *)&lsw1_shop_grid[i];
        int id = *(const s16 *)r;
        u8 *it = ITEM(n);
        u32 tid = (u32)lsw1_chars_table[id].w[0];
        const char *nm = (tid != 0xffffffffu && GAMEC_text_ptrs[tid]) ? (const char *)GAMEC_text_ptrs[tid]
                                                                    : (const char *)lsw1_chars_table[id].w[3];
        str_copy((char *)it, nm ? nm : "?", 0x48);
        *(s16 *)(it + 0x48) = (s16)id; it[0x4a] = 0; it[0x4b] = lsw1_char_usable(id) ? 1 : 0;
        *(u32 *)(it + 0x4c) = *(const u32 *)(r + 4);
        n++;
    }
    GAMEC_shop_item_count = n;
}

void lsw1_shop_leave(void)
{
    if (!lsw1_shop_active) return;
    *(void **)GAMEC_grid_ptr = saved_ptr;
    GRID_U16(6) = saved_cnt; GRID_U16(8) = saved_cnt2; GRID_U16(10) = saved_first;
    lsw1_shop_active = 0;
}

/* --wrap 0x1dfc24 (purchase: `jal 0x1df78c(page, idx, pay)` after a successful unlock). In Dexter's shop the item's
 * type is shown as 2 for the duration of the call so 0x1df78c sets no LSW2 shop bit (+0x358, indexed by item
 * position), and the +1 the caller added to save +0x3d0 (LSW2 progress count) is taken back. Studs are paid and
 * +0x4b set by the original as usual. Inactive outside Dexter's shop. */
static u8 *buy_item;
void lsw1_shop_buy_pre(u32 *regs)
{
    u8 *it;
    buy_item = 0;
    if (!lsw1_shop_active) return;
    it = (u8 *)regs[4] + regs[5] * 0x5c;                                  /* a0 page, a1 index */
    if (it[0x4a] != 0) return;
    it[0x4a] = 2; buy_item = it;
    if (*(volatile u16 *)(GAMEC_save + 0x3d0)) (*(volatile u16 *)(GAMEC_save + 0x3d0))--;
}

void lsw1_shop_buy_post(u32 *regs)
{
    (void)regs;
    if (buy_item) { buy_item[0x4a] = 0; buy_item = 0; }
}

/* AI link mask (char +0x48c, built by 0xf8968 from the definition's base word +0x40 and its flags; the route planner
 * 0xd6a40 takes a nav link only if link flags & mask). LSW1 (0x227a60) starts from its definition's +0x5c, which is 0x23
 * for jarjarbinks (JUMP | DBLJUMP | JARJARJUMP); LSW2's record the port uses for him (id 0xb6) has base 0x1, so his AI
 * never took DBLJUMP links: Gungan_B mosaic_a -> mosaic_b, his way to the JumpPrompt locator, stopped at the gap (#96).
 * In LSW1 areas he gets DBLJUMP back. The PSP planner has no JARJARJUMP (0x20) link type, so that bit is left out.
 * wrap 0xf8d04 (jal 0xf8968 in the character set-up 0xf8cd0; s0 = the character). */
extern u8 *volatile GAME_cur_area;
void lsw1_jjmask_post(u32 *regs)
{
    u8 *c = (u8 *)regs[16], *d, *a = GAME_cur_area;
    const char *n;
    if (!c || !a || *(volatile s32 *)(a + 0x11c) < 197) return;
    d = *(u8 *volatile *)(c + 0x64);
    if (!d || !(n = *(const char *volatile *)(d + 8))) return;
    {   static const char jj[] = "jarjarbinks"; int i;
        if ((n[0] | 0x20) == 'l' && n[1] == '1') n += 2;      /* the LSW1 copy (L1jarjarbinks, gen_chars.py) too */
        for (i = 0; jj[i]; i++) if ((n[i] | 0x20) != jj[i]) return;
        if (n[i]) return; }
    *(volatile u32 *)(c + 0x48c) |= 0x2;
}

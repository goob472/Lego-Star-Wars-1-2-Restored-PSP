/* lsw1_save.c - workstream A2: LSW1 save block + guards of the stock SAVE address arithmetic (notes/A2.md).
 *
 * LSW2 save (analysis/save_flow.md 1.1/1.2): SAVE = 0x36e880, 0x408 bytes. File = u32 header + 0x408 SAVE + u32
 * checksum (sum of the 0x408 data words) = 0x410 bytes. Staging buffer gp-0x6c1c (0x40c bytes: data + checksum).
 * We append LSW1_SAVE_TAIL (M) bytes behind the stock checksum, i.e. at staging+0x40c / file+0x410:
 *     +0   u32 magic 'LSW1'      +4 u16 version      +6 u16 len (payload bytes)
 *     +8   payload: levels[32][12], area bits u16[256], char unlocked bits[32], char bought bits[32],
 *          (version 2, F1) free-play-completed bits[4] for levels 32..63 (a version-1 payload ends before it: zero)
 *     +8+len u32 checksum (sum of the words +0 .. +8+len)      rest zero up to M
 * The LSW2 0x408 block, its layout and its checksum are untouched; the savedata sizes all grow by M together:
 *     init 0x4d694 (a2 0x408 -> 0x408+M): gp-0x5520 = 0x40c+M, dataBufSize (param+0x78) = 0x410+M
 *     staging alloc (0x40c -> 0x40c+M), save request dataSize = (0x40c+M)+4 = 0x410+M, load request 0x40c+M.
 * Old 0x410-byte saves: the stock checksum covers only the first 0x408 bytes, so they still load; the tail then
 * reads as the zeroes we cleared -> magic mismatch -> defaults. */
#include "bh.h"
#include "lsw1_save.h"
#include "lsw1_gen.h"

extern u8 GAMEA2_save[];                      /* 0x0036e880 LSW2 SAVE (0x408)                                  */
extern volatile u8 GAMEA2_sd_param[];         /* 0x002a2780 SceUtilitySavedataParam (+0x74 dataBuf, +0x78 size) */
extern volatile s32 GAMEA2_sd_state;          /* 0x0025d350 gp-0x5518 savedata state, 0xf = idle (0x4dde0)      */

extern void *memset(void *, int, __SIZE_TYPE__);
extern void *memcpy(void *, const void *, __SIZE_TYPE__);
extern int memcmp(const void *, const void *, __SIZE_TYPE__);

#define LSW1_MAGIC   0x3157534cu  /* "LSW1" */
#define LSW1_VERSION 4      /* 2 (F1): + free-play-completed bits; version-1 payloads still load (bits zero);
                            * 3: + Dexter's shop words (entered codes, hints and extras bought);
                            * 4: LSW1's own Maul / Dooku / Vader (50-52); older files are not converted (nobody had one) */
#define LSW1_HDR     8

/* the block (lsw1_save_levels is also the target of A1's level records +0x40, lsw1_gen.h) */
__attribute__((aligned(16))) unsigned char lsw1_save_levels[LSW1_SAVE_LEVELS][12];
__attribute__((aligned(16))) static u16 lsw1_save_area[LSW1_SAVE_AREAS];
__attribute__((aligned(16))) static u8  lsw1_save_unl[LSW1_SAVE_CHARS / 8];
__attribute__((aligned(16))) static u8  lsw1_save_bought[LSW1_SAVE_CHARS / 8];
__attribute__((aligned(16))) static u8  lsw1_save_fp[LSW1_SAVE_LEVELS / 8];   /* F1: level completed in free play */
unsigned lsw1_save_shop[2];          /* Dexter's shop: see lsw1_save.h */
#define PAYLOAD_LEN (sizeof(lsw1_save_levels) + sizeof(lsw1_save_area) + sizeof(lsw1_save_unl) + sizeof(lsw1_save_bought) \
                     + sizeof(lsw1_save_fp) + sizeof(lsw1_save_shop))
typedef char lsw1_tail_fits[(LSW1_HDR + PAYLOAD_LEN + 4 <= LSW1_SAVE_TAIL && (PAYLOAD_LEN & 3) == 0) ? 1 : -1];

/* sinks for out-of-range indices (written by stock code that we redirect; never saved) */
__attribute__((aligned(16))) static u8  lsw1_dummy_rec[16];
__attribute__((aligned(16))) static u16 lsw1_dummy_bits[8];

/* ---------------------------------------------------------------- API (SPEC.md) */
unsigned char *lsw1_level_rec(int level)
{
    if (level < LSW1_FIRST_LEVEL || level >= LSW1_FIRST_LEVEL + LSW1_SAVE_LEVELS) return 0;
    return lsw1_save_levels[level - LSW1_FIRST_LEVEL];
}
unsigned short *lsw1_area_bits(int area)
{
    if (area < LSW1_FIRST_AREA || area >= LSW1_FIRST_AREA + LSW1_SAVE_AREAS) return 0;
    return &lsw1_save_area[area - LSW1_FIRST_AREA];
}
#define CHAR_FIRST 242
static int char_ok(int id) { return id >= CHAR_FIRST && id < CHAR_FIRST + LSW1_SAVE_CHARS; }
int lsw1_char_unlocked(int id)
{ return char_ok(id) ? (lsw1_save_unl[(id - CHAR_FIRST) >> 3] >> ((id - CHAR_FIRST) & 7)) & 1 : 0; }
void lsw1_char_set_unlocked(int id)
{ if (char_ok(id)) lsw1_save_unl[(id - CHAR_FIRST) >> 3] |= (u8)(1 << ((id - CHAR_FIRST) & 7)); }
int lsw1_char_bought(int id)
{ return char_ok(id) ? (lsw1_save_bought[(id - CHAR_FIRST) >> 3] >> ((id - CHAR_FIRST) & 7)) & 1 : 0; }
void lsw1_char_set_bought(int id)
{ if (char_ok(id)) lsw1_save_bought[(id - CHAR_FIRST) >> 3] |= (u8)(1 << ((id - CHAR_FIRST) & 7)); }
/* F1: "completed in free play" per LSW1 level (LSW2's record has no such byte; notes/F1.md) */
static int lvl_ok(int l) { return l >= LSW1_FIRST_LEVEL && l < LSW1_FIRST_LEVEL + LSW1_SAVE_LEVELS; }
int lsw1_level_fp_done(int l)
{ return lvl_ok(l) ? (lsw1_save_fp[(l - LSW1_FIRST_LEVEL) >> 3] >> ((l - LSW1_FIRST_LEVEL) & 7)) & 1 : 0; }
void lsw1_level_set_fp_done(int l)
{ if (lvl_ok(l)) lsw1_save_fp[(l - LSW1_FIRST_LEVEL) >> 3] |= (u8)(1 << ((l - LSW1_FIRST_LEVEL) & 7)); }

/* new-game state, mirroring LSW2's new game 0x11004c for our records: all zero, rec+8 = (float) level[+0x38]
 * (best-time target; A1 pre-fills 600), new_game_unlocked levels (Ep I ch1) get rec+0 = 1. */
extern const signed char lsw1_new_game_unlocked[];   /* lsw1_flow_gen.c (tools/gen_flow.py), -1 terminated */
void lsw1_save_defaults(void)
{
    int i;
    memset(lsw1_save_levels, 0, sizeof(lsw1_save_levels));
    memset(lsw1_save_area, 0, sizeof(lsw1_save_area));
    memset(lsw1_save_unl, 0, sizeof(lsw1_save_unl));
    memset(lsw1_save_bought, 0, sizeof(lsw1_save_bought));
    memset(lsw1_save_fp, 0, sizeof(lsw1_save_fp));
    memset(lsw1_save_shop, 0, sizeof(lsw1_save_shop));
    for (i = 0; i < LSW1_NUM_LEVELS && i < LSW1_SAVE_LEVELS; i++) {
        float t = (float)*(volatile u16 *)(LSW1_LEVEL_REC(LSW1_FIRST_LEVEL + i) + 0x38);
        if (t <= 0.0f) t = 600.0f;
        memcpy(lsw1_save_levels[i] + 8, &t, 4);
    }
    for (i = 0; lsw1_new_game_unlocked[i] >= 0; i++) {
        u8 *r = lsw1_level_rec(lsw1_new_game_unlocked[i]);
        if (r) r[0] = 1;
    }
}

/* ---------------------------------------------------------------- serialisation */
static u32 get32(const u8 *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((u32)p[3] << 24); }
static void put32(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }
static u32 sum32(const u8 *p, u32 n) { u32 s = 0, i; for (i = 0; i < n; i += 4) s += get32(p + i); return s; }

typedef char lsw1_image_size[(LSW1_HDR + PAYLOAD_LEN + 4 == LSW1_BLOCK_IMAGE) ? 1 : -1];

/* header + payload + checksum: LSW1_BLOCK_IMAGE bytes (the save tail adds zero padding up to LSW1_SAVE_TAIL) */
unsigned lsw1_block_pack(u8 *t)
{
    u8 *p = t + LSW1_HDR;
    put32(t, LSW1_MAGIC);
    t[4] = LSW1_VERSION; t[5] = 0; t[6] = (u8)PAYLOAD_LEN; t[7] = (u8)(PAYLOAD_LEN >> 8);
    memcpy(p, lsw1_save_levels, sizeof(lsw1_save_levels)); p += sizeof(lsw1_save_levels);
    memcpy(p, lsw1_save_area, sizeof(lsw1_save_area));     p += sizeof(lsw1_save_area);
    memcpy(p, lsw1_save_unl, sizeof(lsw1_save_unl));       p += sizeof(lsw1_save_unl);
    memcpy(p, lsw1_save_bought, sizeof(lsw1_save_bought)); p += sizeof(lsw1_save_bought);
    memcpy(p, lsw1_save_fp, sizeof(lsw1_save_fp));         p += sizeof(lsw1_save_fp);
    memcpy(p, lsw1_save_shop, sizeof(lsw1_save_shop));     p += sizeof(lsw1_save_shop);
    put32(p, sum32(t, LSW1_HDR + PAYLOAD_LEN));
    return LSW1_BLOCK_IMAGE;
}
static void lsw1_pack(u8 *t)
{
    memset(t, 0, LSW1_SAVE_TAIL);
    lsw1_block_pack(t);
}

static void unpack_part(void *dst, u32 size, const u8 **src, u32 *left)
{
    u32 n = *left < size ? *left : size;
    memset(dst, 0, size);
    memcpy(dst, *src, n);
    *src += n; *left -= n;
}

/* magic, version, length (within `room` bytes of image) and checksum */
static int lsw1_image_ok(const u8 *t, u32 room)
{
    u32 len = t[6] | (t[7] << 8);
    return room >= LSW1_HDR + 16 + 4 && get32(t) == LSW1_MAGIC && (t[4] | (t[5] << 8)) >= 1 && len >= 16
        && len <= room - LSW1_HDR - 4 && !(len & 3) && get32(t + LSW1_HDR + len) == sum32(t, LSW1_HDR + len);
}
/* a valid image -> the block (1); otherwise nothing changes (0) */
int lsw1_block_apply(const u8 *t, unsigned room)
{
    u32 len;
    if (!lsw1_image_ok(t, room)) return 0;
    len = t[6] | (t[7] << 8);
    /* a shorter (older) payload: copy what is there, the rest stays zero; a longer (newer) one: ignore the extra */
    t += LSW1_HDR;
    unpack_part(lsw1_save_levels, sizeof(lsw1_save_levels), &t, &len);
    unpack_part(lsw1_save_area, sizeof(lsw1_save_area), &t, &len);
    unpack_part(lsw1_save_unl, sizeof(lsw1_save_unl), &t, &len);
    unpack_part(lsw1_save_bought, sizeof(lsw1_save_bought), &t, &len);
    unpack_part(lsw1_save_fp, sizeof(lsw1_save_fp), &t, &len);
    unpack_part(lsw1_save_shop, sizeof(lsw1_save_shop), &t, &len);
    return 1;
}
/* save-file tail: valid -> loaded (1); missing/invalid (old 0x410 saves) -> defaults (0) */
static int lsw1_unpack(const u8 *t)
{
    if (lsw1_block_apply(t, LSW1_SAVE_TAIL)) return 1;
    lsw1_save_defaults();
    return 0;
}

/* ---------------------------------------------------------------- save/load hooks */
/* S1 wrap 0x001140a4 `jal 0x4d694` (savedata init; delay slot swc1): a2 = 0x408 data size -> +M.
 *    0x4d694 stores gp-0x5520 = a2+4 and dataBufSize gp-0x551c / param+0x78 = a2+8 and allocates dataBuf with it. */
void lsw1_levels_boot(void);   /* lsw1_flow.c: once-at-boot level table set-up (E2 single-scene arena) */
void lsw1_sd_init_pre(u32 *regs) { regs[W_A2] += LSW1_SAVE_TAIL; lsw1_levels_boot(); }

/* S2 wrap 0x000c6c50 `jal 0x4898` (staging alloc in 0xc6c14; a0 = size+4 = 0x40c): room for the tail. */
void lsw1_staging_alloc_pre(u32 *regs) { regs[W_A0] += LSW1_SAVE_TAIL; }

/* S3 wrap 0x000c7150 `jal 0x4de2c(slot, staging, size+4, header)` (save request; delay slot a2 += 4 already ran):
 *    staging = SAVE copy + stock checksum (0x40c bytes); our tail goes right behind it, then the length grows. */
void lsw1_save_req_pre(u32 *regs)
{
    u8 *staging = (u8 *)regs[W_A1];
    if (!staging || regs[W_A2] != 0x40c) return;     /* only the registered SAVE (size 0x408) */
    lsw1_pack(staging + 0x40c);
    regs[W_A2] += LSW1_SAVE_TAIL;
}

/* S4 wrap 0x000c6f10 `jal 0x4dde0(slot, staging, size+4)` (load request; delay slot a0 = slot ran).
 *    The utility copies size+4 bytes from dataBuf+4 to staging (0x4cd9c) but never clears dataBuf, so a shorter old
 *    file would leave the tail of an earlier save there: clear dataBuf (only if the request will be accepted, i.e.
 *    state 0xf, same test as 0x4dde0) and the staging tail first. */
void lsw1_load_req_pre(u32 *regs)
{
    u8 *staging = (u8 *)regs[W_A1];
    if (!staging || regs[W_A2] != 0x40c) return;
    memset(staging + 0x40c, 0, LSW1_SAVE_TAIL);
    if (GAMEA2_sd_state == 0xf) {
        u8 *buf = *(u8 *volatile *)(GAMEA2_sd_param + 0x74);
        u32 n = *(volatile u32 *)(GAMEA2_sd_param + 0x78);
        if (buf && n <= 0x410 + LSW1_SAVE_TAIL) memset(buf, 0, n);
    }
    regs[W_A2] += LSW1_SAVE_TAIL;
}

/* S5 hook 0x000c6fbc (load: stock checksum matched, right before memcpy(SAVE, staging, 0x408) at 0xc6fc4);
 *    displaced `lw a0,-0x6c20(gp) ; or a1,t1,zero`; t1 = staging, t0 = 0x408. Tail at staging + 0x408 + 4. */
int lsw1_save_loaded;   /* 1 = last load had a valid LSW1 block (debug/info) */
void lsw1_load_hook(u32 *regs)
{
    const u8 *staging = (const u8 *)regs[W_T1];
    if (!staging || regs[W_T0] != 0x408) return;
    lsw1_save_loaded = lsw1_unpack(staging + 0x40c);
}

/* S6 wrap 0x001100e4 `jal 0x20d2a4(SAVE, 0, 0x408)` (memset at the start of new game 0x11004c): reset ours too. */
void lsw1_newgame_post(u32 *regs) { (void)regs; lsw1_save_defaults(); lsw1_save_loaded = 0; }

/* ---------------------------------------------------------------- guards of SAVE+0x1a0+12*level / SAVE+0x12+2*area
 * Every guarded site computes `X + BASE` (BASE = SAVE, or fp = SAVE in the results function) and then accesses
 * 0x1a0+k(..) or 0x12(..). The hook runs before that addu and replaces X so the same arithmetic lands in our
 * arrays: X' = target - 0x1a0 - BASE. Levels/areas below the LSW1 range are left alone (no cost but the compare). */
#define R_S0 16
#define R_S1 17
#define R_S3 19
#define R_S5 21
#define R_FP 30

static void fix12(u32 *r, int x, int base, int neg_dummy)
{
    s32 v = (s32)r[x];
    u8 *rec;
    if (v >= 0 && v < 12 * LSW1_FIRST_LEVEL) return;
    if (v < 0) {
        if (!neg_dummy || v != -12) return;
        rec = lsw1_dummy_rec;                            /* next level -1 (0x148374 hazard) */
    } else {
        if (v % 12) return;
        rec = lsw1_level_rec(v / 12);
        if (!rec) rec = lsw1_dummy_rec;
    }
    r[x] = (u32)rec - 0x1a0 - r[base];
}
/* X holds the raw level and BASE is the constant SAVE loaded after the hook: X' with 12*X' == target-0x1a0-SAVE. */
static void fixraw(u32 *r, int x)
{
    s32 lvl = (s32)r[x];
    u8 *rec;
    u32 d;
    if (lvl < LSW1_FIRST_LEVEL) return;
    rec = lsw1_level_rec(lvl);
    if (!rec) rec = lsw1_dummy_rec;
    d = (u32)rec - 0x1a0 - (u32)GAMEA2_save;            /* multiple of 4 */
    r[x] = (d >> 2) * 0xAAAAAAABu;                      /* 3 * 0xAAAAAAAB == 1 (mod 2^32) */
}
static void fixarea(u32 *r, int x, int base)
{
    s32 v = (s32)r[x];
    u16 *b;
    if (v < 2 * LSW1_FIRST_AREA || (v & 1)) return;
    b = lsw1_area_bits(v >> 1);
    if (!b) b = lsw1_dummy_bits;
    r[x] = (u32)b - 0x12 - r[base];
}

#define G12(name, x, base)  void name(u32 *r) { fix12(r, x, base, 0); }
#define GRAW(name, x)       void name(u32 *r) { fixraw(r, x); }
#define GAREA(name, x, base) void name(u32 *r) { fixarea(r, x, base); }

/* results 0x1475cc (fp = SAVE, s4 = results 0x253a90) */
G12(lsw1_g147b54, W_A2, R_FP)   /* addu a2,a2,fp ; lwc1 f13,0x1a8(a2)  best time            */
G12(lsw1_g147c04, W_A2, R_FP)   /* addu a2,a2,fp ; swc1 f12,0x1a8(a2)  best time write      */
G12(lsw1_g147c28, W_A0, R_FP)   /* addu a0,a0,fp ; lbu a1,0x1a1(a0)    story done           */
G12(lsw1_g147d80, W_A0, R_FP)   /* addu a0,a0,fp ; lbu t0,0x1a7(a0)                          */
G12(lsw1_g147dd0, W_A1, R_FP)   /* addu a1,a1,fp ; sb t0,0x1a7(a1)                           */
G12(lsw1_g14821c, W_A0, R_FP)   /* addu a0,a0,fp ; lbu a1,0x1a1(a0)    story block           */
void lsw1_g148370(u32 *r) { fix12(r, W_A0, R_FP, 1); }   /* addu a0,a0,fp ; sb s0,0x1a0(a0) unlock next (res+0xf5) */
G12(lsw1_g148458, W_A0, R_FP)   /* addu a0,a0,fp ; lbu a0,0x1a6(a0)                          */
G12(lsw1_g148494, W_A0, R_FP)   /* addu a0,a0,fp ; sb a1,0x1a6(a0)                           */
G12(lsw1_g1486a4, W_A0, R_FP)   /* addu a0,a0,a2(freeplay) ; lbu a3,0x95(s4) ; addu a0,a0,fp ; lbu a1,0x1a2(a0) */
G12(lsw1_g148798, W_A1, R_FP)   /* addu a1,a1,fp ; lbu a3,0x1a4(a1)                          */
GAREA(lsw1_g1481e0, W_A3, R_FP) /* addu a3,a3,fp ; sh t1,0x12(a3)      area bits write       */
/* current level (base = SAVE in a register) */
G12(lsw1_g1108e8, W_A0, W_A2)   /* addu a0,a0,a2 ; lbu a0,0x1a5(a0)                          */
G12(lsw1_g14162c, W_A0, W_A2)   /* HUD minikit icon arrives 0x1415cc (a2 = SAVE from 0x141390): counter + 1 capped at
                                 * addu a0,a0,a2 ; lbu a0,0x1a5(a0), the record's count; LSW2's bytes kept it 0 (#93) */
G12(lsw1_g1424bc, W_A0, W_A1)   /* addu a0,a0,a1 ; lbu a0,0x1a6(a0)                          */
G12(lsw1_g1441b4, W_A0, W_A1)   /* addu a0,a0,a1 ; lwc1 f14,0x1a8(a0)  HUD best time         */
G12(lsw1_g14bc2c, W_A0, W_A2)   /* addu a0,a0,a2 ; lui a2,0x3f80 ; lbu a0,0x1a5(a0)          */
G12(lsw1_g14bfb8, W_A0, R_FP)   /* results minikit page (0x14b540 case 4, fp = SAVE): addu a0,a0,fp ;
                                 * add.s f13,f18,f16 ; lbu a0,0x1a5(a0)  the kit's pieces (#93)  */
G12(lsw1_g14c05c, W_A0, R_FP)   /* same page, its n/10: addu a0,a0,fp ; lbu a0,0x1a5(a0) (#93) */
G12(lsw1_g14c114, W_A0, R_S1)   /* addu a0,a0,s1 ; lbu a0,0x1a5(a0)                          */
G12(lsw1_g14c14c, W_A0, R_S1)   /* addu a0,a0,s1 ; lbu a0,0x1a5(a0)                          */
G12(lsw1_g14f5ac, W_A1, W_A2)   /* menu 0x10 init: addu a1,a1,a2 ; lbu a1,0x1a1(a1) (free play allowed) */
G12(lsw1_g14f5fc, W_A1, W_A2)   /* addu a1,a1,a2 ; lbu a1,0x1a1(a1)                          */
G12(lsw1_g14fb44, R_S3, W_A0)   /* addu s3,s3,a0 ; lbu a1,0x1a1(s3)                          */
G12(lsw1_g153fa0, W_A3, W_T0)   /* menu 0x10 input, cursor down: addu s0,a3,t0 ; lbu s0,0x1a1(s0) (story done = Free Play
                                 * offered); missed, so the cursor could not go down from Replay Story (#109) */
G12(lsw1_g1d14cc, W_A0, W_A2)   /* pickups: addu a0,a0,a2 ; lbu a2,0x1a6(a0)                 */
G12(lsw1_g1d1ddc, W_A0, R_S1)   /* addu a0,a0,s1 ; lbu a0,0x1a6(a0)                          */
G12(lsw1_g1dee90, W_A0, W_A1)   /* addu a1,a0,a1 ; lbu a0,0x1a5(a1)                          */
/* raw level index, SAVE loaded after the hook */
GRAW(lsw1_g14924c, W_A1)        /* addu a2,a1,a1 ; addu a1,a1,a2 ; sll ; addu a1,a1,SAVE ; lbu a1,0x1a5(a1) */
GRAW(lsw1_g14bd6c, W_A0)        /* addu a3,a0,a0 ; addu a0,a0,a3 ; ... lbu a0,0x1a5(a0)      */
GRAW(lsw1_g14be40, W_A0)        /* addu a2,a0,a0 ; addu a0,a0,a2 ; ... lbu a0,0x1a5(a0)      */
/* E2 (review_D2 #2): Challenge time limit in 0x1d8cf0 (s0 = SAVE from 0x1d8d34, not changed before the site):
 * 0x1d8ea8 lw a0,0x120(cur area) (level) ; 0x1d8eb0 addu a1,a0,a0 ; addu a0,a0,a1 ; sll a0,a0,2 ; addu a0,a0,s0 ;
 * 0x1d8ec0 lwc1 f13,0x1a8(a0) -> rec+8 (best-time target). BH HK4 (hook 0x1d8ec0) may still replace a0 after us.
 * a1 (= 2*X') is not read again before it is overwritten (0x110764 / 0x141384 take a0 only). */
GRAW(lsw1_g1d8eb0, W_A0)        /* addu a1,a0,a0 ; addu a0,a0,a1     raw level index         */
/* area bits (X = 2*area) */
GAREA(lsw1_g1268e8, W_A1, R_S1) /* level start: addu a1,a1,s1 ; lhu a1,0x12(a1)              */
GAREA(lsw1_g1a3a60, W_A1, W_A3) /* addu a1,a1,a3 ; lhu a1,0x12(a1)                           */
GAREA(lsw1_g1a45fc, W_A2, R_S5) /* addu a2,a2,s5 ; lhu a2,0x12(a2)                           */
GAREA(lsw1_g2028f4, W_A1, W_A2) /* addu a1,a1,a2 ; lhu a1,0x12(a1)                           */
GAREA(lsw1_g202a94, W_A0, W_A2) /* addu a0,a0,a2 ; lhu a0,0x12(a0)                           */
GAREA(lsw1_g202dcc, W_A2, W_A3) /* addu a2,a2,a3 ; lhu a2,0x12(a2)                           */
GAREA(lsw1_g203170, W_A2, W_A3) /* addu a2,a2,a3 ; lhu a2,0x12(a2)                           */

/* ---------------------------------------------------------------- level-start snapshot (0x384678)
 * Level start 0x126848 copies SAVE -> 0x384678 (0x408 bytes, 0x126a00..0x126a28); the level loop's restore
 * 0x1265c0(level, 1) (called at 0xf6b14 when a level is quit/restarted) copies that level's record and its areas'
 * bit words back. For an LSW1 level those live in our block: keep our own snapshot. */
static int  lsw1_snap_level = -1;
static u8   lsw1_snap_rec[12];
static u16  lsw1_snap_bits[16];
extern volatile s32 GAMEA2_cur_level;        /* 0x0025c444 gp-0x6424 current level index */

static int lvl_areas(int level, const s16 **list)
{
    u8 *lr = LSW1_LEVEL_REC(level);
    *list = *(const s16 *volatile *)(lr + 0);            /* +0 s16 area list, +0x3b u8 count */
    return *list ? *(volatile u8 *)(lr + 0x3b) : 0;
}

/* wrap 0x00126a30 `jal 0x15b3ac` right after the SAVE -> 0x384678 copy */
void lsw1_snap_take_pre(u32 *regs)
{
    s32 lvl = GAMEA2_cur_level;
    u8 *rec = lsw1_level_rec(lvl);
    const s16 *l;
    int i, n;
    (void)regs;
    if (!rec || lvl >= LSW1_LEVEL_TOTAL) { lsw1_snap_level = -1; return; }
    memcpy(lsw1_snap_rec, rec, 12);
    n = lvl_areas(lvl, &l);
    for (i = 0; i < n && i < 16; i++) { u16 *b = lsw1_area_bits(l[i]); lsw1_snap_bits[i] = b ? *b : 0; }
    lsw1_snap_level = lvl;
}

/* wrap 0x000f6b14 `jal 0x1265c0(level, 1)` (delay slot a0 = cur_area+0x120 = level): for an LSW1 level restore
 * our snapshot and pass a1 = 0 so the stock code only does its non-save part. */
void lsw1_snap_restore_pre(u32 *regs)
{
    s32 lvl = (s32)regs[W_A0];
    u8 *rec = lsw1_level_rec(lvl);
    const s16 *l;
    int i, n;
    if (!rec || regs[W_A1] == 0) return;
    regs[W_A1] = 0;
    if (lvl != lsw1_snap_level) return;
    memcpy(rec, lsw1_snap_rec, 12);
    n = lvl_areas(lvl, &l);
    for (i = 0; i < n && i < 16; i++) { u16 *b = lsw1_area_bits(l[i]); if (b) *b = lsw1_snap_bits[i]; }
}

/* ---------------------------------------------------------------- "save changes?" after the shop (review_D2 #5)
 * Shop open (Cantina 0x156d84..0x156db4, Dexter's lsw1_shop2.c shop_open) copies SAVE (0x408) to the shadow
 * 0x383e48 and then pushes menu mode 0xe (0x156dd8 / D1's GAMED1_menu_push). On close the shop update 0x10d4f4 runs
 * memcmp(shadow, SAVE, 0x408) at 0x10d57c; a difference sets gp-0x5f8c and offers to save. The LSW1 block has no
 * shadow, so an LSW1-only change (e.g. an unlock without a stud change) was not offered.
 *  - hook 0x000c2738 (menu_push entry, displaced `addiu sp,sp,-48 ; lw t2,-0x6ee0(gp)`; a0 = mode): mode 0xe with
 *    SAVE equal to the shadow (= the copy was just taken, in both open paths) -> remember a hash of the block.
 *    Any later push of 0xe inside the same shop session sees SAVE != shadow after a change and keeps the old hash.
 *  - jal 0x0010d57c (was jal 0x20d218 memcmp(shadow, SAVE, 0x408), delay slot ori a2,zero,0x408 stays):
 *    stock result, or 1 if it is 0 and the block's hash differs from the one taken at shop open.
 * Event-based (shop open / close only). FNV-1a (32 bit) over the four arrays: a missed change needs a hash
 * collision (2^-32). */
extern volatile u8 GAMEE2_save_shadow[];     /* 0x00383e48 SAVE copy taken at shop open                         */
extern int GAMEE2_memcmp(const void *a, const void *b, u32 n);   /* 0x0020d218 */
static u32 lsw1_shadow_hash;
static int lsw1_shadow_valid;
static u32 fnv(u32 h, const u8 *p, u32 n) { while (n--) { h ^= *p++; h *= 16777619u; } return h; }
static u32 lsw1_block_hash(void)
{
    u32 h = 2166136261u;
    h = fnv(h, (const u8 *)lsw1_save_levels, sizeof(lsw1_save_levels));
    h = fnv(h, (const u8 *)lsw1_save_area, sizeof(lsw1_save_area));
    h = fnv(h, lsw1_save_unl, sizeof(lsw1_save_unl));
    h = fnv(h, lsw1_save_bought, sizeof(lsw1_save_bought));
    h = fnv(h, lsw1_save_fp, sizeof(lsw1_save_fp));
    return fnv(h, (const u8 *)lsw1_save_shop, sizeof(lsw1_save_shop));
}
void lsw1_menu_push_hook(u32 *regs)
{
    if (regs[W_A0] != 0xe) return;
    if (memcmp((const void *)GAMEE2_save_shadow, GAMEA2_save, 0x408)) return;   /* not a fresh shop open */
    lsw1_shadow_hash = lsw1_block_hash();
    lsw1_shadow_valid = 1;
}
int lsw1_save_cmp(const void *shadow, const void *save, u32 n)
{
    int r = GAMEE2_memcmp(shadow, save, n);
    if (r == 0 && n == 0x408 && lsw1_shadow_valid && lsw1_block_hash() != lsw1_shadow_hash) r = 1;
    return r;
}

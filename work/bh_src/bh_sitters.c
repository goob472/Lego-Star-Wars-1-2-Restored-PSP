/* bh_sitters.c - Han Solo + Greedo seated at the table next to the BH menu trigger (hub "map", level 0xb0).
 * Set dressing only.  See work\bh_map\spec_sitters.md.
 *
 * Mechanism: the hub's CreateCreatures action only accepts type=Barman / type=JABBA / type=randommap
 * (PSP 001cc8b0, level == 0xb0 branch), so Han/Greedo cannot be placed from level1.scp alone.  We
 *   - hook the hub level init (0x00152798) to arm a "spawn once" flag,
 *   - retarget the `jal 0x001523e0` (RandomMap char picker, called by every type=RandomMap spawn in the hub)
 *     to bh_sit_randommap(): call the original, then (once per hub load, hub only) create the two sitters
 *     with the game's own creature constructor (0x001b45e8, the same call CreateCreatures makes).
 * Behaviour (seated loop, invulnerable, no AI, not in party) comes from the data script
 * levels\map\map\ai\waitress.scp (work\hubmod), attached by name through the constructor's script argument.
 * No change to bh_on()/BH state: purely cosmetic.  Nothing here touches counters, unlocks or saves.
 */
#include "bh.h"
#include "game.h"
#include "bh_abi.h"

/* ---- game symbols (addresses in game_syms_sitters.txt) ---- */
extern u32 GAME_randommap_pick(void);                         /* 0x001523e0 returns char id or 0xff            */
extern int GAME_create_creature(int id, float *pos, u32 angle, const char *script, void *loc,
                                int zip, int on_surface, int p8, int s0, int s1, int s2); /* 0x001b45e8 */
int GAME_char_unlocked(int id);                                 /* 0x000ff7a0 non-zero = unlocked */
extern u8 *volatile GAME_chardb_ptr;                          /* 0x0025bec8 char db; +0x20 -> table stride 0x48 */
extern u8 *volatile GAME_level_ptr;                           /* 0x0025baa0 current level struct; +0x11c = id  */

/* ---- parameters (confirm in game, see spec_sitters.md section 6) ---- */
#define CHAR_HANSOLO  28      /* "HanSolo" (classic Mos Eisley Han; Skiff/Hood/Hoth/Endor are 136/137/138/201) */
#define CHAR_BARMAN   16      /* "barman" (Wuher): stock hub script level1.scp Spawn_MainRoomBarman, type=Barman */
#define CHAR_GREEDO   165     /* "greedo"                                                                      */
#define HUB_LEVEL_ID  0xb0    /* *(cur_area+0x11c) once the hub is the current area */
#define HUB_AREA_IDX  0x1c    /* area index in the loader 00127ae8 (s3), same value bh_gates tests */
#define SIT_Y_OFFSET  0.2f    /* chars stand 0.2 above the floor y 0.010 (Leia/Han idle at y 0.21); spawning at 0.01 made the creature settle/get pushed out of the chair */

/* heading in game s16 units (0x10000 = 360 deg); convention assumed heading = atan2(dx, dz).
 * Precomputed (no libm): facing the table centre (24.498,-20.821). If they look the wrong way, add 0x8000. */
typedef struct { s16 id; float x, y, z; u32 ang; } sitter_t;
static const sitter_t sitters[2] = {
    { CHAR_HANSOLO, 24.649f, 0.097f, -20.601f, 37685 },   /* chair A front edge: physics rests him at y 0.32 like Greedo's 0.30 (spawn on the chair centre lifts him onto the seat, y 0.44 = floating) */
    { CHAR_GREEDO,  24.735f, 0.097f, -20.991f, 54910 },   /* chair B (z -20.99): faces table, ~301.7 deg */
};

#ifdef BH_DEBUG
volatile u32 bh_sit_dbg[16];   /* test builds only: 0 init,1 randommap,2 pre,3 pre-hub,4 list,5 n,6 post,7 spawn,8 ld28,9 ld165,10 ret0,11 ret1,12 level@pre,13 level@spawn */
#define DBG(i, v) (bh_sit_dbg[i] = (v))
#define DBGI(i) (bh_sit_dbg[i]++)
#else
#define DBG(i, v) ((void)0)
#define DBGI(i) ((void)0)
#endif
static volatile int spawned;
static u8 *volatile cre[2];       /* creature pointers returned by the constructor (valid only while still in the char array) */      /* reset on hub init */

static int char_loaded(int id)
{
    u8 *db = GAME_chardb_ptr;
    s16 *map;
    if (!db) return 0;
    map = *(s16 *volatile *)(db + 0x1c);            /* id -> slot, -1 = not loaded (same test 001cc8b0 uses for Barman/JABBA) */
    if (!map) return 0;
    return map[id] != -1;
}

/* ---- force-load of the two models (load set only) ----
 * 00127ae8 (level char loader) picks the list to load into local_20 (sp+0x20) and calls 000f742c(list,0,level)
 * + 001fbef4(list).  In the hub that list is the one the loader walks to the 0xffff terminator.  Before the load
 * (hook 00127d14) we append {28,1},{165,1} behind the last entry (if absent, room left, hub only); after the
 * load/finalise (hook 00127d94, reached on every path) we put the original 0xffff terminator back, so the list
 * (and hence the free-play/unlock list or the RandomMap ambient pool built from it) is exactly what the game made.
 * The models stay resident (chars are tracked by the id->slot map, not by the list). */
#define LIST_MAX 0x2e           /* never grow a list past 0x2e entries (caps are 0x30) */
static u16 *volatile saved_list;
static volatile int saved_n;
static u16 saved_words[6];   /* the 3 entries (id,flag pairs) at list[n..n+2] we overwrite: restored afterwards */

static int list_has(const u16 *l, int n, int id)
{
    int i;
    for (i = 0; i < n; i++) if (l[i * 2] == id) return 1;
    return 0;
}

void bh_sit_load_pre(u32 *regs)
{
    u16 *l = *(u16 **)(regs[29] + 0x20);            /* local_20 = list about to be loaded (0 if level unchanged) */
    int n = 0, k;
    static const u16 ids[3] = { CHAR_HANSOLO, CHAR_GREEDO, CHAR_BARMAN };
    saved_list = 0; DBGI(2);
    DBG(12, regs[19]);
    if (!l || (s32)regs[19] != HUB_AREA_IDX) return;   /* s3 = area index being loaded (hub "map" = 0x1c) */
    while (n < 0x30 && l[n * 2] != 0xffff) n++;
    if (n >= 0x30) return;
    saved_list = l; saved_n = n; DBGI(3); DBG(4, (u32)l); DBG(5, n);
    for (k = 0; k < 6; k++) saved_words[k] = l[n * 2 + k];   /* memory past the terminator may belong to other data */
    for (k = 0; k < 3; k++) {
        /* Han/Greedo only once unlocked normally (owner design 2026-12-07); the barman always (the hub
         * script already spawns him behind the counter when his model is resident, PS2 behaviour) */
        if (k < 2 && !GAME_char_unlocked(ids[k])) continue;
        if (list_has(l, n, ids[k]) || n + 1 > LIST_MAX) continue;
        l[n * 2] = ids[k]; l[n * 2 + 1] = 1; n++;
    }
    l[n * 2] = 0xffff;
}

void bh_sit_load_post(u32 *regs)
{
    (void)regs; DBGI(6);
    if (saved_list) {
        int k;
        for (k = 0; k < 6; k++) saved_list[saved_n * 2 + k] = saved_words[k];   /* restore everything we wrote:
            the terminator AND the words after it (they belonged to other data: overwriting them left only
            Han/Greedo as Cantina walkers on a 100% save, found live 2026-12-07) */
        saved_list = 0;
    }
}

static void spawn_all(void)
{
    int i;
    if (spawned) return;
    if (GAME_level_ptr) DBG(13, *(s32 *)(GAME_level_ptr + 0x11c));
    if (!GAME_level_ptr || *(s32 *)(GAME_level_ptr + 0x11c) != HUB_LEVEL_ID) return;
    DBGI(7); DBG(8, char_loaded(28)); DBG(9, char_loaded(165));
    spawned = 1;                                    /* one attempt per hub load, success or not */
    for (i = 0; i < 2; i++) {
        float pos[3];
        if (!GAME_char_unlocked(sitters[i].id)) continue;  /* owner design: only once unlocked normally */
        if (!char_loaded(sitters[i].id)) continue;  /* never create a creature whose model is not loaded */
        pos[0] = sitters[i].x; pos[1] = sitters[i].y + SIT_Y_OFFSET; pos[2] = sitters[i].z;
        {   /* 11 integer args: game ABI (a0-a3,t0-t3 + 3 stack words) -> must go through bh_call */
            bh_args A = BH_ARGS0;
            bh_ret R;
            A.i[0] = (u32)sitters[i].id; A.i[1] = (u32)pos; A.i[2] = sitters[i].ang; A.i[3] = (u32)"waitress";
            A.i[4] = 0; A.i[5] = 0; A.i[6] = 0; A.i[7] = 0;   /* locator, zip, on_surface, 0 ; stack args 0,0,0 */
            bh_call((void *)GAME_create_creature, &A, &R);
            cre[i] = (u8 *)R.v0;
            DBG(10 + i, R.v0);
        }
    }
}

/* hook at 0x0018bb00 (obstacle update loop 0018b1f4, once per obstacle per frame; s3 = obstacle, a0 = type byte).
 * Owner: "piggyback off the entrance trigger".  When the hub's "bounty" obstacle (door_bounty, GAME_hub_gates[3],
 * levels/map/map/map.txt) is processed and a human player is within ENTER_RADIUS of that door (= entering the BH room),
 * spawn the sitters once.  Re-armed on every hub init (bh_sit_hub_init). */
extern volatile u32 GAME_hub_gates[4];
extern volatile u32 GAME_char_base;
extern volatile s32 GAME_char_count;
extern volatile u32 GAME_players[2];
#define DOOR_X     21.39f
#define DOOR_Z    -22.45f
#define ENTER_R2   25.0f      /* 5 m squared */

/* ---- one-shot seating (owner: centred in the chairs, no per-frame pinning) ----
 * The creature constructor lets physics settle the sitters against the chair/table colliders, which leaves them
 * off-centre. ~0.5 s after the spawn we move each one ONCE to its seat: the game keeps ~16 copies of a character's
 * position in its struct (physics/anim/shadow/foot probes); moving only some makes it snap back, so every copy that
 * matches the current position is shifted by the same delta. Measured live: both then stay put. */
static const float seat_pos[2][3] = {
    { 24.649f, 0.297f, -20.601f },   /* Han: chair A centre at seat height */
    { 24.760f, 0.297f, -20.991f },   /* Greedo: chair B centre at seat height */
};
#define SEAT_DELAY_FRAMES 30
#define SIT_NO_COLLIDE_RADIUS (-0.5f)
static volatile int seat_timer;      /* frames since spawn, -1 = done */
static float absf(float v) { return v < 0 ? -v : v; }
static void seat_one(u8 *c, const float *t)
{
    float *p = (float *)c, px = p[0x90 / 4], py = p[0x94 / 4], pz = p[0x98 / 4];
    int o;
    for (o = 0; o + 12 <= 0xf68; o += 4) {
        float *q = (float *)(c + o);
        if (absf(q[0] - px) < 0.05f && absf(q[2] - pz) < 0.05f) {
            q[0] = t[0] + (q[0] - px); q[1] = t[1] + (q[1] - py); q[2] = t[2] + (q[2] - pz);
        }
    }
}
static void seat_tick(void)
{
    int i, n = GAME_char_count;
    if (seat_timer < 0 || !spawned) return;
    ++seat_timer;
    /* a few one-shot placements while the spawn physics settles (live tests: a single early write can be undone
     * by the settling step; once settled a write sticks). 5 writes in ~8 s, then never again: not per-frame. */
    if (seat_timer != 30 && seat_timer != 90 && seat_timer != 180 && seat_timer != 300 && seat_timer != 480) return;
    if (seat_timer >= 480) seat_timer = -1;
    for (i = 0; i < 2; i++) {
        u8 *c = cre[i];
        /* only if the pointer is still a live entry of the character array */
        if (!c || (u32)c < GAME_char_base || (u32)c >= GAME_char_base + (u32)n * 0xf68u) continue;
        if (*(s16 *)(c + 0xf22) != sitters[i].id) continue;
        seat_one(c, seat_pos[i]);
        /* Ambient NPCs walking past shoved the sitters off their chairs (owner, 2026-12-09). The engine rebuilds each
         * character's collision box every frame: 0x132b6c  +0xbc = (+0xecc) * scale(+0xb8), 0x132a9c  +0x1ec = +0xbc,
         * 0x133d50  box = pos -/+ (+0x1ec); 0x139ecc only pairs characters whose boxes overlap. +0xecc is the
         * character's own radius value and nothing rewrites it after creation (writes to +0xbc / +0x1ec are undone
         * the next frame; a private type record does not feed it either: all three tried live). A negative value
         * gives an empty (inverted) box: nobody is ever paired with a sitter, so they are not pushed and push
         * nobody. One write per seating step, nothing per frame; other Han / Greedo characters are untouched.
         * Live check: player teleported onto each sitter 4 times: moved 0.000; 90 s in the room: 0.000. */
        *(volatile float *)(c + 0xecc) = SIT_NO_COLLIDE_RADIUS;
    }
}

void bh_sit_door(u32 *regs)
{
    int i;
    if (regs[19] && regs[19] == GAME_hub_gates[3]) seat_tick();   /* once per frame (this obstacle only) until seated */
    if (!regs[19] || regs[19] != GAME_hub_gates[3]) return;
    /* the game can clear our creatures after we spawned them (seen live: starting/joining a co-op session
     * rebuilds the hub's creature list without a hub re-init). If either sitter's slot no longer holds it,
     * allow a fresh spawn the next time a player is at the room entrance. Two compares per frame. */
    if (spawned) {
        int lost = 0;
        for (i = 0; i < 2; i++) {
            u8 *c = cre[i];
            if (c && *(s16 *)(c + 0xf22) != sitters[i].id) lost = 1;
        }
        if (!lost) return;
        spawned = 0; cre[0] = cre[1] = 0; seat_timer = 0;
    }
    for (i = 0; i < 2; i++) {
        volatile float *p = (volatile float *)GAME_players[i];
        float dx, dz;
        if (!p) continue;
        dx = p[0x90 / 4] - DOOR_X; dz = p[0x98 / 4] - DOOR_Z;
        if (dx * dx + dz * dz < ENTER_R2) { spawn_all(); return; }
    }
}


/* ---- keep Han/Greedo out of the hub's wandering (RandomMap) crowd until the player has unlocked them ----
 * Our force-load makes their models resident in the hub, which would let the stock RandomMap picker
 * (001523e0, called from 001cc8b0 at 0x001cced4) choose them as ambient walkers. Owner rule: not in the
 * ambient pool until properly unlocked. POST of a --wrap on that call: if the pick is a locked sitter,
 * re-roll a few times, else return 0xff (= no walker for that slot, the picker's own "none" value). */
extern volatile u32 GAME_char_bits_a[8];   /* 0x0036ec00 save: character bitfield (unlocked) */
extern volatile u32 GAME_char_bits_b[8];   /* 0x0036ec20 save: second character bitfield    */
static int sitter_locked(u32 id)
{
    /* owner design 2026-12-07: Han/Greedo are only ever the seated set dressing, never crowd walkers
     * (when we load their models for the table, the stock picker would otherwise send them wandering) */
    return id == CHAR_HANSOLO || id == CHAR_GREEDO;
}
void bh_sit_randommap_post(u32 *regs)
{
    int tries = 0;
    u32 id = regs[2] & 0xff;
    while (sitter_locked(id) && tries++ < 8) id = GAME_randommap_pick() & 0xff;
    if (sitter_locked(id)) id = 0xff;
    regs[2] = id;
}

/* hook at the hub level init entry 0x00152798 (displaced addiu sp,sp,-0xa0 ; sw s3,0x78(sp)) */
void bh_sit_hub_init(u32 *regs)
{
    (void)regs; DBGI(0);
    spawned = 0; cre[0] = cre[1] = 0; seat_timer = 0;
}

/* NOTES
 * - All creature-field facts come from decompile 001b45e8 / 001cc8b0; nothing run. Unverified: angle convention,
 *   whether Han(28)/Greedo(165) models are resident in the hub, whether creating a creature inside a CreateCreatures
 *   call is safe (we call after the picker returns, before the caller's own constructor call), script lookup by
 *   name "waitress" (needs script.txt entry, done in hubmod), and that the ride_generic anim reads as sitting.
 * - Force-load (owner Q1): load list is temporarily extended, see bh_sit_load_pre/post. char_loaded() stays as a safety net
 *   (list full / hub list variant unknown -> sitter silently absent). RAM: +~0.66 MB of char files (hansolo fpk+phg 345 KB, greedo 318 KB), unmeasured.
 * - Gate: only when level id == 0xb0 (hub). Script name "waitress" repurposes the unused PS2 waitress script slot.
 * - Hooks: 3 hooks + 1 jal. Does not edit hooks_all.txt/build_bh.sh (lead merges).
 */

/* net_delay.c - OPTIONAL co-op input delay (lockstep smoothing) for LEGO Star Wars II PSP (ULUS10155).
 *
 * Stock co-op is strict lockstep with no input delay: at the start of frame N each console sends its frame-N
 * packet (pad 0xd4 bytes + host frame time + pause/screen flags, 0xd8 bytes) and then waits until the other
 * console's frame-N packet has arrived (main loop 0xf58e0).  Every frame therefore stalls for one network trip.
 *
 * With NET_INPUT_DELAY = D both consoles play frame N with the packets of frame N-D (their own and the other
 * player's).  The packet for frame N is sent D frames before it is needed, so up to D frames of network delay are
 * hidden.  Cost: D frames of extra button lag for both players.  Both consoles MUST run the same D (same EBOOT).
 *
 * How (all integer-only `jal` shims, see hooks_delay.txt):
 *  - net_delay_rx     jal 0x0020850c  dispatcher case 0 (remote frame packet): queue it instead of writing the
 *                                     game's 3-slot ring; net_delay.py patch makes that case stop advancing the
 *                                     ring write index (0x208524) and pending count (0x208540).
 *  - net_delay_feed   called before the game looks at / consumes the ring (pending check 0x2090b0, consume
 *                     0x20901c): when the ring is empty, move the oldest queued packet into it exactly as case 0 did.
 *  - net_delay_tx     jal 0x00208ff4  after the game built + sent its frame packet in the static buffer 0x2c9c48,
 *                                     remember it and put the packet of frame N-D back into that buffer: every
 *                                     local reader (own pad 0x207cd8, host frame time 0x207e24, pause flag 0x208dc8)
 *                                     then sees frame N-D, exactly like the other console sees it.
 *  - net_delay_reset  jal 0x002090f0  the game's "RESET Network" (between the two frame-sync barriers at a level
 *                                     load): empty both queues.
 *  Start-up: the first packet after a reset is used D+1 times on both sides (local FIFO and remote queue), so the
 *  first D frames repeat frame 0's input on both consoles identically.
 *
 * OPTION: "Co-op Input Delay: Off / 2 / 3 / 4 frames" in the title-screen Options menu (menu id 6), stored in the spare byte +9 of
 * the game's 13-byte saved option block (live 0x36e88d, edit copy 0x36ef51; old saves read 0).
 *  - net_opt_draw_pre  wrap 0x0010b730  before the menu's 2nd item (Accept/Back) is added, add our item, so the
 *                                       order is Music, Co-op Input Delay, [opt_extra_* rows], Accept/Back.  The game's own 13-byte
 *                                       compare/commit/save already covers the byte.
 *  - net_opt_update    word 0x0024a724  menu 6 update: index 1 toggles our byte; indices 2.. are rows other modules
 *                                       add (opt_extra_*, below); the last index runs the original Accept/Back
 *                                       handling (which expects index 1).
 *  - net_lobby_name    jal 0x00206ab8   lobby ad-hoc group name: "STARWARS" with the option off (stock), "STARWDL2"
 *                                       with it on, so players with different settings never see each other's games.
 *  D is latched per session (at RESET Network / first use): On = NET_INPUT_DELAY frames, Off = 0 (stock timing).
 *  With NET_STREAM the option is Auto (the default) or Off, and the groups are STARWNTA / STARWNT0: see `option byte` below.
 */
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
void *memcpy(void *, const void *, unsigned int);

#ifndef NET_INPUT_DELAY
#define NET_INPUT_DELAY 2
#endif
#define PKT 0xd8
#ifdef NET_STREAM
#define QN 32                                    /* > 2*DMAX+1 (remote queue peak, plus a change in progress) */
#else
#define QN 16                                    /* >= 2*D+2 */
#endif

extern u32  GAME_net_session[];                  /* 0x003acdf8: +0x4c ring pending count */
extern unsigned char GAME_net_ring[];            /* 0x002c9d20: 3 x 0xd8 remote frame packets */
extern u32  GAME_net_ring_w;                     /* 0x0025d18c: ring write index (0..2) */
extern unsigned char GAME_net_local_pkt[];       /* 0x002c9c48: this console's frame packet (0xd8) */
extern void GAME_net_send_frame(void *session, void *pad);           /* 0x002077e4 */
extern void GAME_net_consume(void *session, void *dst, u32 which);   /* 0x00207cd8 */
extern u32  GAME_net_pending(void *session);                          /* 0x00208430 */
extern void GAME_net_reset(void *session);                            /* 0x0020845c */

extern volatile unsigned char GAME_opt_coop_delay;      /* 0x0036e88d live, saved */
extern volatile unsigned char GAME_opt_coop_delay_edit; /* 0x0036ef51 copy edited by the Options menu */
extern unsigned char *GAME_txt_on, *GAME_txt_off;       /* 0x0036fab0 / 0x0036fab4 text table slots "On"/"Off" */
extern void GAME_menu_add_item(void *menu, const char *text, u32 alpha);   /* 0x000c2e24 */
extern u32  GAME_menu_sfx(const char *name);            /* 0x0009bf08 returns a handle (menu+0x50) */
extern void GAME_opt_update(void *menu);                /* 0x0010b3e0 original menu-6 update */
extern char *GAME_strcpy(char *d, const char *s);       /* 0x000050ac */

static u32 opt_toggled, opt_shadow, opt_shadow_set;   /* a choice made in the Options menu this boot */
/* The 13 option bytes live inside the save block, so loading a save overwrites them with the save's values (a save whose
 * player never chose: 0).  A choice the player made in the Options menu wins for the rest of the session and is written back into
 * the save block, so the next in-game save keeps it. */
static u32 opt_value(void)
{
    if (opt_shadow_set) { GAME_opt_coop_delay = (unsigned char)opt_shadow; return opt_shadow; }
    return GAME_opt_coop_delay;
}
static int D = -1;                               /* latched delay for the current session, -1 = not yet */
#ifdef NET_STREAM
static u32 opt_own_set, opt_own;                 /* this console's setting when it entered the lobby (net_lobby_name) */
#endif
/* option byte: 0 Off, 1 = 2 frames, 2 = 3 frames, 3 = 4 frames.  With NET_STREAM only Auto and Off: OPT_OFF is Off, any
 * other value Auto, also the 0 of a save whose player never chose (until 2026-12 that was Off).  Auto starts at AUTO_START
 * frames, then follows the measured link (auto_measured). */
#ifdef NET_STREAM
#define AUTO_START 3
#define OPT_OFF 0x80
#define IS_OFF(v) ((v) == OPT_OFF)
static int delay_of(u32 v) { return IS_OFF(v) ? 0 : AUTO_START; }
/* At a join the client gets the host's whole save block (lsw1_coop.c, 0x10de8c), and the option byte with it.  Until 2026-12
 * 0 was Off, so an older build would read this build's bytes wrong and play with another delay than the host: the games drift
 * apart at once.  So the block travels with the old values (0 Off, 1 Auto), and afterwards both have their own byte again. */
void net_opt_transfer(int done)
{
    u32 v = opt_own_set ? opt_own : opt_value();
    GAME_opt_coop_delay = (unsigned char)(done ? v : IS_OFF(v) ? 0 : 1);
}
#else
#define IS_OFF(v) ((v) == 0)
static int delay_of(u32 v) { return v == 0 ? 0 : (v > 3 ? 4 : (int)v + 1); }
#endif
#ifdef NET_STREAM
static int auto_on;                              /* Auto latched with D */
static int cur_delay(void) { if (D < 0) { u32 v = opt_value(); D = delay_of(v); auto_on = !IS_OFF(v); } return D; }
#else
static int cur_delay(void) { if (D < 0) D = delay_of(opt_value()); return D; }
#endif

static int is_host(void)                         /* as 0x207cd8 picks player 0 = this console */
{
    u32 st = GAME_net_session[0x20 / 4];
    return st == 1 || st == 3 || (st == 0 && GAME_net_session[0x24 / 4] == 3);
}

/* ---- options the host decides for both consoles (issue #127: LSW1's "Reverse up/down") ---------------------------
 * Both consoles simulate both players from the same packets, so a setting that changes the simulation must be the
 * same on both: the host's.  It travels in byte +1 of the 0xd8 frame packet.  That byte is free: the builder 0x2077e4
 * writes only +0 (0) and +4..+0xd7 (memcpy of the pad record, then +0xa4/+0xa8/+0xd0..+0xd4), and no reader looks at
 * +1..+3 (consume 0x207cd8 copies +4.. out, 0x207e24 reads +0xa4, 0x208dc8 reads +0xd0); the packet is moved whole
 * (stock dispatcher case 0 0x20850c, net_stream.c, the queues here), so +1 arrives as sent.
 *  - each console puts its own bits (net_opt_shared(), weak: lsw1_fsparkle_opt.c) into its packet BEFORE 0x2077e4
 *    builds and sends it (the stock build sends inside 0x2077e4; the buffer keeps +1, the builder never clears it),
 *    so the sent copy and the delayed local copy carry the same byte;
 *  - the consume of player 0 (0x207cd8 which = 0: the host's packet on both consoles, this console's own on the host,
 *    the ring slot at the read index on the client) latches its +1 into net_host_opt.  Both consoles consume the same
 *    host packet on the same frame, so they switch on the same frame;
 *  - RESET Network (between the two frame-sync barriers of every level load, on both consoles) sets it back to 0,
 *    so until the level's first consume both read 0, never their own setting. */
#define PKT_OPT 1
#define NET_RING_R ((&GAME_net_ring_w)[-1])      /* 0x0025d188 (gp-0x56e0): ring read index 0..2 (0x207d44) */
u32 net_opt_shared(void) __attribute__((weak));
volatile u32 net_host_opt;                       /* the host's bits, latched; read by lsw1_fsparkle_opt.c */
static void opt_put(void) { GAME_net_local_pkt[PKT_OPT] = (unsigned char)(net_opt_shared ? net_opt_shared() : 0); }
static void opt_latch(u32 which)                 /* right before 0x207cd8 consumes, after feed() */
{
    const unsigned char *src;
    if (which != 0) return;
    src = is_host() ? GAME_net_local_pkt : GAME_net_ring + (NET_RING_R % 3) * PKT;
    net_host_opt = src[PKT_OPT];
}

#ifndef NET_STREAM
static unsigned char rq[QN][PKT]; static u32 rq_head, rq_n, rq_started;   /* remote packets not yet in the ring */
static unsigned char lq[QN][PKT]; static u32 lq_head, lq_n, lq_started;   /* own packets, delayed */
u32 net_delay_overflow;                /* (read by the test harness) */

static void rq_push(const void *p)
{
    if (rq_n == QN) { net_delay_overflow++; rq_head = (rq_head + 1) % QN; rq_n--; }
    memcpy(rq[(rq_head + rq_n) % QN], p, PKT); rq_n++;
}

void net_delay_rx(void *dst, const void *src, u32 n)           /* replaces memcpy(ring slot, packet, 0xd8) */
{
    u32 i;
    (void)dst; (void)n;
    if (!rq_started) { rq_started = 1; for (i = 0; i < (u32)cur_delay(); i++) rq_push(src); }
    rq_push(src);
}

static void feed(void)
{
    u32 w;
    if ((int)GAME_net_session[0x4c / 4] > 0 || rq_n == 0) return;
    w = GAME_net_ring_w;
    memcpy(GAME_net_ring + w * PKT, rq[rq_head], PKT);
    rq_head = (rq_head + 1) % QN; rq_n--;
    GAME_net_ring_w = (w + 1 < 3) ? w + 1 : 0;
    GAME_net_session[0x4c / 4] += 1;
}

u32 net_delay_pending(void *session) { feed(); return GAME_net_pending(session); }

void net_delay_consume(void *session, void *dst, u32 which) { feed(); opt_latch(which); GAME_net_consume(session, dst, which); }

void net_delay_tx(void *session, void *pad)
{
    u32 i;
    opt_put();                                   /* byte +1: this console's shared options (see opt_latch) */
    GAME_net_send_frame(session, pad);           /* builds 0x2c9c48 and sends it */
    if (!lq_started) {
        lq_started = 1;
        for (i = 0; i < (u32)cur_delay(); i++) { memcpy(lq[(lq_head + lq_n) % QN], GAME_net_local_pkt, PKT); lq_n++; }
    }
    memcpy(lq[(lq_head + lq_n) % QN], GAME_net_local_pkt, PKT); lq_n++;
    if (lq_n > (u32)cur_delay()) {                /* always true after the start-up fill */
        memcpy(GAME_net_local_pkt, lq[lq_head], PKT);
        lq_head = (lq_head + 1) % QN; lq_n--;
    }
}

void net_delay_reset(void *session)
{
    GAME_net_reset(session);
    rq_head = rq_n = rq_started = 0;
    lq_head = lq_n = lq_started = 0;
    D = -1;                                      /* re-latch the option for the next session */
    net_host_opt = 0;                            /* 0 on both consoles until the host's first packet is consumed */
}

#else
/* ---- NET_STREAM: the packets arrive from net_stream.c, each with a meta byte, and the delay can change ----------
 * Auto: the host (only) puts a change in the meta byte of one of its own packets (1..DMAX = that many frames more,
 * META_DOWN | k = k frames less).  That packet is consumed on the same frame N on both consoles, and both apply the change
 * from frame N+1 on, to both players' packets: +k plays the previous frame's packets k more times (frames N+1..N+k),
 * -k drops one extra packet of each player on each of frames N+1..N+k.
 * Both consoles therefore keep consuming identical packets on identical frames. */
static unsigned char rq[QN][PKT], rq_meta[QN]; static u32 rq_head, rq_n, rq_started;   /* remote, not yet in the ring */
static unsigned char lq[QN][PKT], lq_meta[QN]; static u32 lq_head, lq_n, lq_started;   /* own, delayed */
static unsigned char last_out[PKT], last_fed[PKT];
static u32 tx_n, fd_n;                           /* frames of this session: own packets put out / remote packets fed */
static int chg, chg_delta; static u32 chg_at; static int chg_tx, chg_fd;   /* a change in progress */
static int rep_tx, rep_fd;                       /* repeats of a +k change done so far on each stream */
#define DMAX 12                                  /* 200 ms of input delay; QN = 32 holds 2*DMAX+4 */
#define META_DOWN 0x80                           /* | k: k frames less */
/* Auto measures, on each console, whether the other console's packet was already there when a frame needed it:
 * per WIN frames (half a second, or WIN_MS when the frame rate is down) the frames that had to wait (stalls), how long they waited on average, and the
 * fewest packets queued ahead (depth).  The client sends its last window in every datagram (net_stream.c); the
 * host decides for both.  In lockstep one console runs a little ahead and paces itself by waiting for the other:
 * its stalls alone say nothing about the link.  The link is too slow for the delay when BOTH consoles wait: then
 * the console that waited less shows the shortfall, and the delay grows at once by that many frames (rounded up,
 * at least one), so a worse link costs about half a second instead of a frame per second.  Less delay after
 * DOWN_WINDOWS windows (5 s) in which at least one console never waited and the two consoles' depths add up to 4 or
 * more: by the surplus over one spare packet each, (depth sum - 2) / 2 frames at once.  A step back up soon after a step down
 * doubles the time needed for the next step down (no see-saw). */
#define WIN 30                                   /* frames, or WIN_MS, whichever comes first */
#define WIN_MS 500
#define WAIT_CAP 100
#define DOWN_WINDOWS 10
extern u32 GAME_net_time_ms(void);               /* 0x000f25d0 */
static u32 want_meta, fd_checked = 0xffffffffu, win_n, win_stalls, win_min, win_wait, stall_t0, win_t0;
static int stall_open;
static u32 down_streak, down_need = DOWN_WINDOWS, hold_windows, since_down = 1000;
u32 net_delay_overflow, net_delay_now, net_delay_changes, net_delay_win[3];   /* (read by the test harness) */
static int win_valid;

void net_stream_send_frame(const unsigned char *pkt, u32 meta);   /* net_stream.c */
void net_stream_reset(void);
int  net_stream_ppsspp(void);
int  net_stream_peer_window(u32 *stalls, u32 *depth, u32 *wait);  /* the other console's last window, 0 = none yet */

static void schedule(u32 meta, u32 at)           /* a consumed packet carried a change: from frame `at` on */
{
    if (!meta || chg) return;
    chg = 1; chg_delta = meta & META_DOWN ? -(int)(meta & 0x7f) : (int)meta; chg_at = at; chg_tx = chg_fd = 0; rep_tx = rep_fd = 0;
}

#ifdef NET_TRACE                                 /* test only: net_trace.c */
void net_trace_tx(u32 frame, u32 delay); void net_trace_go(u32 depth); void net_trace_reset(void);
#define TRACE(x) x
#else
#define TRACE(x)
#endif

static int decided;
static u32 bh_n;                                 /* pairs of measured blocks (below) */
static u32 last_d;                               /* the delay this connection had last, + 1 (0 = none yet) */
static void change_done(void)
{
    if (!chg || !chg_tx || !chg_fd) return;
    D += chg_delta; net_delay_now = (u32)D; net_delay_changes++;
    last_d = (u32)D + 1;
    chg = 0; decided = 0; hold_windows = 2;      /* the next window still sees the change itself, and the other
                                                    console's report of it arrives a window later */
}

/* host, Auto, at the end of each of its windows */
static void auto_decide(u32 stalls, u32 depth, u32 wait)
{
    u32 ps, pd, pw, k;
    if (!auto_on || !is_host() || decided || chg) return;
    if (hold_windows) { hold_windows--; return; }
    if (!net_stream_peer_window(&ps, &pd, &pw)) return;
    if (bh_n) return;                             /* the other console measures arrivals too: auto_measured decides */
    if (ps < stalls) { stalls = ps; wait = pw; }  /* the console that waited less shows the shortfall */
    depth += pd;
    since_down++;
    if (stalls >= 2 && D < DMAX) {
        k = (wait * 3 + 49) / 50;                 /* ms -> 60 Hz frames, rounded up */
        if (k < 1) k = 1;
        if ((u32)D + k > DMAX) k = DMAX - (u32)D;
        if (since_down <= 20 && down_need < 4 * DOWN_WINDOWS) down_need *= 2;
        want_meta = k; decided = 1; down_streak = 0;
    } else if (stalls == 0 && depth >= 4 && D > 1) {
        if (++down_streak >= down_need) {        /* the surplus over one spare packet each, at once */
            k = (depth - 2) / 2;
            if (k > (u32)D - 1) k = (u32)D - 1;
            want_meta = META_DOWN | k; decided = 1; down_streak = 0; since_down = 0;
        }
    } else down_streak = 0;
    if (since_down > 60 && down_need > DOWN_WINDOWS) down_need = DOWN_WINDOWS;   /* 30 s steady: forget the see-saw */
}

/* ---- the delay from measured arrivals ----------------------------------------------------------------------------
 * Every frame's packet: how long after the frame's start on the other console it was here ("late", in the two clocks' difference:
 * the unknown offset between the clocks is the same with opposite signs on the two consoles). Per block of 8 frames each console
 * keeps the smallest and the largest. The client sends its last blocks along; the host puts the two consoles' blocks of the same
 * frames together, takes half the difference of the two smallest as the clocks' offset, and so has both directions' largest
 * one-way times. It counts them over the last BN pairs (12 s) in 2 ms steps and takes the delay with the smallest cost:
 *     T_ALPHA per frame of delay  +  1 per block a minute that would still come too late.
 * A delay of D frames covers a and b (the two directions) when a + b <= 2 * D * the frame time: the consoles' starts settle between. */
#define BLK 8
#define BN 90
#define BINS 128                                 /* 2 ms each */
#ifdef NET_TRACE                                 /* test builds: changed by net_bench.py while the game runs */
extern u32 net_tune[8];
#define T_ALPHA net_tune[4]
#define T_SLACK net_tune[5]
#else
#define T_ALPHA 16u
#define T_SLACK 12u                              /* ms a packet may be too late: PPSSPP makes up for so short a wait */
#endif
struct blk { u32 id; u16 ref; short min, max; };   /* smallest, largest: relative to the block's first value */
static struct blk bl_own[16], bl_cur;            /* own finished blocks, by id & 15; the one being filled (id: frame / 8 + 1) */
static u32 bl_done, bl_paired;
static u8 bh_h[BN], bh_c[BN]; static u32 bh_w;            /* the window: both directions' largest one-way time, 2 ms steps */
static u32 low_n, low_best, prev_need;
u32 net_delay_dbg[3];                            /* (test harness) pairs, best delay, the last pair's need */

void net_delay_arrive(u32 frame, u32 late)
{
    short v; u32 id = frame / BLK + 1;
    if (bl_cur.id != id) {
        if (bl_cur.id) { bl_own[bl_cur.id & 15] = bl_cur; bl_done = bl_cur.id; }
        bl_cur.id = id; bl_cur.ref = (u16)late; bl_cur.min = bl_cur.max = 0;
    } else { v = (short)(u16)(late - bl_cur.ref); if (v < bl_cur.min) bl_cur.min = v; if (v > bl_cur.max) bl_cur.max = v; }
}

u32 net_delay_blocks_out(u8 *o)                  /* client: its last three blocks (id, smallest, spread) */
{
    u32 k, n = 0;
    if (is_host()) return 0;
    for (k = 0; k < 3 && bl_done > k; k++) {
        const struct blk *b = &bl_own[(bl_done - k) & 15]; u32 m = (u16)(b->min + b->ref), s = (u32)(b->max - b->min);
        if (b->id != bl_done - k) break;
        o[n++] = (u8)b->id; o[n++] = (u8)m; o[n++] = (u8)(m >> 8); o[n++] = (u8)(s > 255 ? 255 : s);
    }
    return n;
}

/* how long a frame takes without the waits, in 1/3 ms (50 = 60 Hz): below 60 frames per second a frame of delay covers more time.
 * Averaged over 8 frames; the slower console sets the pace of both (net_delay_period goes along in every datagram). */
static u32 per3 = 50, per_n, per_t0, per_wait, per_tx, per_open;
u32 net_delay_period(void) { return per3; }
u32 net_stream_peer_period(void);                /* net_stream.c: the other console's, 0 = unknown */
static void period_tx(void)
{
    u32 now = GAME_net_time_ms();
    if (per_n == 0) { per_t0 = now; per_wait = 0; }
    else if (per_n == 8) {
        u32 t = (now - per_t0 - per_wait) * 3 / 8;
        per3 = (per3 * 3 + (t < 50 ? 50 : t > 200 ? 200 : t) + 2) / 4;
        per_n = 0; per_t0 = now; per_wait = 0;
    }
    per_n++; per_tx = now; per_open = 1;
}
static void period_go(void) { if (per_open) { per_open = 0; per_wait += GAME_net_time_ms() - per_tx; } }

static u32 bin(int ms) { return ms < 0 ? 0 : ms >= 2 * BINS ? BINS - 1 : (u32)ms / 2; }

static u32 pace(void) { u32 p = net_stream_peer_period(); return p > per3 ? p : per3; }

__attribute__((noinline)) static u32 cheapest(void)
{
    static u16 lh[BINS + 1], lc[BINS + 1];        /* how many of the window are larger than bin i */
    int pc = net_stream_ppsspp();
    u32 i, d, usual, best = DMAX, bestc = 0xffffffffu, n = bh_n < 12 ? 12 : bh_n, p = pace();
    for (i = 0; i <= BINS; i++) lh[i] = lc[i] = 0;
    for (i = 0; i < bh_n; i++) { if (bh_h[i]) lh[bh_h[i] - 1]++; if (bh_c[i]) lc[bh_c[i] - 1]++; }
    for (i = BINS - 1; i-- > 0; ) { lh[i] += lh[i + 1]; lc[i] += lc[i + 1]; }
    for (usual = 0; usual < BINS && lh[usual] > bh_n / 2; usual++) ;      /* the middle of each direction's values */
    for (i = 0; i < BINS && lc[i] > bh_n / 2; i++) ;
    usual += i;
    for (d = pc ? 0 : 1; d < DMAX; d++)           /* the slack below is for the odd late packet, not for a link that is always so slow */
        if (usual <= (d ? d * p / 3 : 3)) break;
    for (; d <= DMAX; d++) {
        u32 tot = (d * p * 2 / 3 + (pc ? T_SLACK : 0)) / 2, e = 0xffff, x, c;   /* a + b <= tot steps of 2 ms */
        for (x = 0; x <= tot && x < BINS; x++) { u32 y = tot - x < BINS ? tot - x : BINS - 1, l = (u32)lh[x] + lc[y]; if (l < e) e = l; }
        c = T_ALPHA * d * n + e * 450;            /* 450 blocks a minute */
        if (c < bestc) { bestc = c; best = d; }
    }
    return best;
}

__attribute__((noinline)) static void auto_measured(u32 need)              /* host: a new pair of blocks, which needs this delay */
{
    u32 b = cheapest(), k;
    net_delay_dbg[0] = bh_n; net_delay_dbg[1] = b;
    net_delay_dbg[2] = need;
    k = need < prev_need ? need : prev_need; prev_need = need;
    if (b < k) b = k;                            /* two pairs in a row are late: the link has changed, no waiting for the window */
    if (!auto_on || decided || chg || bh_n < 2) return;
    if (b > (u32)D) { want_meta = b - (u32)D; decided = 1; low_n = 0; return; }
    if (b == (u32)D) { low_n = 0; return; }
    if (!low_n || b > low_best) low_best = b;
    if (++low_n < 15) return;                    /* less only after 2 s in which less would have done */
    want_meta = META_DOWN | ((u32)D - low_best); decided = 1; low_n = 0;
}

void net_delay_blocks_in(const u8 *p, u32 n)     /* host: the client's blocks */
{
    u32 i, i_need;
    if (!is_host()) return;
    for (i = n / 4; i-- > 0; ) {                 /* oldest first */
        const u8 *q = p + i * 4; u32 id = (bl_done & ~0xffu) | q[0]; const struct blk *o; int m, off;
        if (id > bl_done) id -= 256;
        if ((int)id <= (int)bl_paired || bl_done - id > 15) continue;
        o = &bl_own[id & 15]; if (o->id != id) continue;
        bl_paired = id;
        m = (short)(u16)((q[1] | q[2] << 8) + (u16)(o->min + o->ref));   /* both smallest: the offset is gone, two one-way times */
        off = m / 2;
        bh_h[bh_w] = (u8)bin(off + o->max - o->min); bh_c[bh_w] = (u8)bin(off + q[3]);
        m = bh_h[bh_w] + bh_c[bh_w];                 /* 2 ms steps -> frames, rounded up */
        if (net_stream_ppsspp()) m = m > 3 ? m - 3 : 0;   /* (half the slack) */
        else if (m < 1) m = 1;
        i_need = ((u32)m * 3 + pace() - 1) / pace(); if (i_need > DMAX) i_need = DMAX;
        bh_w = (bh_w + 1) % BN; if (bh_n < BN) bh_n++;
        auto_measured(i_need);
    }
}

static void blocks_reset(int all)                /* a new level: the frame numbers start again; the link stays what it was */
{
    bl_cur.id = bl_done = bl_paired = 0; low_n = prev_need = 0; per_n = 0;
    if (all) { bh_n = bh_w = 0; last_d = 0; }
}
void net_delay_link_lost(void)                   /* net_stream.c: ad hoc is gone */
{
    blocks_reset(1);
    if (opt_own_set && !opt_shadow_set) GAME_opt_coop_delay = (unsigned char)opt_own;   /* the host's byte came, but the transfer did not end */
}

static u32 auto_meta(void) { u32 m = want_meta; want_meta = 0; return m; }   /* goes into this frame's packet */

int net_delay_window(u32 *stalls, u32 *depth, u32 *wait)   /* this console's last window, for the datagrams */
{
    *stalls = net_delay_win[0]; *depth = net_delay_win[1]; *wait = net_delay_win[2]; return win_valid;
}

/* first look at frame fd_n's remote packet: count it into the window */
static void window_count(void)
{
    u32 depth = rq_n;
    if (fd_checked == fd_n) return;
    fd_checked = fd_n;
    if (chg && !chg_fd && fd_n >= chg_at && chg_delta > 0) depth++;   /* a repeat needs no packet */
    if (!win_n || depth < win_min) win_min = depth;
    if (!win_n) win_t0 = GAME_net_time_ms();
    if (!depth) { stall_t0 = GAME_net_time_ms(); stall_open = 1; }   /* counted when its packet arrives */
    if (++win_n < WIN && GAME_net_time_ms() - win_t0 < WIN_MS) return;
    net_delay_win[0] = win_stalls; net_delay_win[1] = win_min;
    net_delay_win[2] = win_stalls ? win_wait / win_stalls : 0; win_valid = 1;
    win_n = win_stalls = win_wait = 0;
    auto_decide(net_delay_win[0], net_delay_win[1], net_delay_win[2]);
}

static void rq_push(const void *p, u32 meta)
{
    u32 t;
    if (rq_n == QN) { net_delay_overflow++; rq_head = (rq_head + 1) % QN; rq_n--; }
    t = (rq_head + rq_n) % QN; memcpy(rq[t], p, PKT); rq_meta[t] = (unsigned char)meta; rq_n++;
}

void net_delay_push_remote(const unsigned char *p, u32 meta)   /* from net_stream.c, in frame order */
{
    u32 i;
    if (!rq_started) { rq_started = 1; for (i = 0; i < (u32)cur_delay(); i++) rq_push(p, 0); }
    rq_push(p, meta);
}

void net_delay_rx(void *dst, const void *src, u32 n)           /* stock channel: unused here (no frame packets) */
{
    (void)dst; (void)n; net_delay_push_remote(src, 0);
}

static void ring_put(const unsigned char *p)
{
    u32 w = GAME_net_ring_w;
    memcpy(GAME_net_ring + w * PKT, p, PKT);
    GAME_net_ring_w = (w + 1 < 3) ? w + 1 : 0;
    GAME_net_session[0x4c / 4] += 1;
}

static void feed(void)
{
    u32 m;
    if ((int)GAME_net_session[0x4c / 4] > 0) return;
    window_count();
    if (chg && !chg_fd && fd_n >= chg_at) {
        if (chg_delta > 0) {                     /* once more, k times */
            ring_put(last_fed); fd_n++;
            if (++rep_fd >= chg_delta) chg_fd = 1;
            change_done(); return;
        }
        if (rq_n < 2) return;                    /* drop one: wait until the next one is here too */
        rq_head = (rq_head + 1) % QN; rq_n--;
        if (++rep_fd >= -chg_delta) chg_fd = 1;
    }
    if (rq_n == 0) return;
    if (stall_open) {                            /* one console pausing (a load, the emulator) makes only the other
                                                    one wait, once: the both-waited rule ignores it, and one long
                                                    wait adds at most WAIT_CAP ms to the average */
        u32 w = GAME_net_time_ms() - stall_t0;
        win_stalls++; win_wait += w < WAIT_CAP ? w : WAIT_CAP;
        stall_open = 0;
    }
    memcpy(last_fed, rq[rq_head], PKT); m = rq_meta[rq_head];
    rq_head = (rq_head + 1) % QN; rq_n--;
    ring_put(last_fed);
    fd_n++;
    schedule(m, fd_n);
    change_done();
}

u32 net_delay_pending(void *session) { feed(); return GAME_net_pending(session); }

void net_delay_consume(void *session, void *dst, u32 which)
{
    feed(); period_go(); TRACE(net_trace_go(rq_n);)
    opt_latch(which); GAME_net_consume(session, dst, which);
}

static void lq_push(const void *p, u32 meta)
{
    u32 t = (lq_head + lq_n) % QN;
    memcpy(lq[t], p, PKT); lq_meta[t] = (unsigned char)meta; lq_n++;
}

void net_delay_tx(void *session, void *pad)
{
    u32 i, meta, m;
    TRACE(net_trace_tx(tx_n, (u32)cur_delay());)
    period_tx();
    if (tx_n == 0 && auto_on && last_d && is_host() && last_d - 1 != (u32)D && !decided) {   /* a new level: at once to the delay the last one had */
        want_meta = last_d - 1 > (u32)D ? last_d - 1 - (u32)D : META_DOWN | ((u32)D + 1 - last_d); decided = 1;
    }
    opt_put();                                   /* byte +1: this console's shared options (see opt_latch) */
    GAME_net_send_frame(session, pad);           /* builds 0x2c9c48 (its own network send is a nop, net_stream.py) */
    meta = auto_meta();
    net_stream_send_frame(GAME_net_local_pkt, meta);
    if (!lq_started) { lq_started = 1; for (i = 0; i < (u32)cur_delay(); i++) lq_push(GAME_net_local_pkt, 0); }
    if (lq_n == QN) { net_delay_overflow++; lq_head = (lq_head + 1) % QN; lq_n--; }
    lq_push(GAME_net_local_pkt, meta);
    if (chg && !chg_tx && tx_n >= chg_at) {
        if (chg_delta > 0) {                     /* once more, k times: the previous frame's own packet */
            memcpy(GAME_net_local_pkt, last_out, PKT);
            if (++rep_tx >= chg_delta) chg_tx = 1;
            tx_n++; change_done(); return;
        }
        lq_head = (lq_head + 1) % QN; lq_n--;    /* drop one (k frames in a row) */
        if (++rep_tx >= -chg_delta) chg_tx = 1;
    }
    memcpy(GAME_net_local_pkt, lq[lq_head], PKT); m = lq_meta[lq_head];
    lq_head = (lq_head + 1) % QN; lq_n--;
    memcpy(last_out, GAME_net_local_pkt, PKT);
    tx_n++;
    schedule(m, tx_n);
    change_done();
}

void net_delay_reset(void *session)
{
    GAME_net_reset(session);
    rq_head = rq_n = rq_started = 0;
    lq_head = lq_n = lq_started = 0;
    tx_n = fd_n = 0; chg = decided = 0; want_meta = 0; fd_checked = 0xffffffffu; rep_tx = rep_fd = 0;
    win_wait = 0; stall_open = 0;
    win_n = win_stalls = 0; win_valid = 0; down_streak = 0; down_need = DOWN_WINDOWS; hold_windows = 0; since_down = 1000;
    D = -1;                                      /* re-latch the option for the next session */
    net_host_opt = 0;                            /* 0 on both consoles until the host's first packet is consumed */
    blocks_reset(0);
    net_delay_now = (u32)cur_delay(); TRACE(net_trace_reset();)
    net_stream_reset();
}
#endif

/* ---- Options menu item ------------------------------------------------------------------------------- */
static char opt_label[48];

/* Rows other modules add after ours, before Accept/Back (weak: builds without such a module have none).
 * opt_extra_rows() = how many; opt_extra_draw() adds them with GAME_menu_add_item; opt_extra_select(menu, k) acts on
 * row k (0-based) when it is chosen. opt_extra_accept() runs when Accept is chosen, just before the game commits the
 * edit copy (a module compares its edit byte with the live one to see whether the player changed it); opt_extra_after_load()
 * runs right after a save load, where net_after_load / net_load_copy re-apply our own choice (a module re-applies its own).
 * LSW1 build: Force Sparkles (work/lsw1_levels/src/lsw1_fsparkle_opt.c). */
int  opt_extra_rows(void) __attribute__((weak));
void opt_extra_draw(void *menu, u32 alpha) __attribute__((weak));
void opt_extra_select(void *menu, u32 row) __attribute__((weak));
void opt_extra_accept(void) __attribute__((weak));
void opt_extra_after_load(void) __attribute__((weak));
static u32 extra_rows(void) { return opt_extra_rows ? (u32)opt_extra_rows() : 0; }

void net_opt_draw_pre(u32 *regs)                 /* regs = the game's call c2e24(menu, "Accept"/"Back", alpha) */
{
    char *p = GAME_strcpy(opt_label, "Co-op Input Delay: ");
    (void)p;
    {   /* "Off" from the game's own text table, else "N frames" */
        u32 n = 0, v = GAME_opt_coop_delay_edit;
        while (opt_label[n]) n++;
        if (IS_OFF(v)) {
            const unsigned char *t = GAME_txt_off;
            while (*t && n < sizeof opt_label - 1) opt_label[n++] = (char)*t++;
#ifdef NET_STREAM
        } else {
            const char *t = "Auto";
#else
        } else {
            const char *t = " frames";
            opt_label[n++] = (char)('0' + delay_of(v));
#endif
            while (*t && n < sizeof opt_label - 1) opt_label[n++] = *t++;
        }
        opt_label[n] = 0;
    }
    GAME_menu_add_item((void *)regs[4], opt_label, regs[6]);
    if (opt_extra_draw && extra_rows()) opt_extra_draw((void *)regs[4], regs[6]);
}

void net_opt_update(void *menu)
{
    volatile u32 *idx = (volatile u32 *)((char *)menu + 0x34);
    u32 sel = *(volatile u32 *)((char *)menu + 0x68), back = *(volatile u32 *)((char *)menu + 0x6c);
    if (*idx == 1 && !back) {                    /* our item: the original must not see index 1 (= Accept) */
        *idx = 7; GAME_opt_update(menu); *idx = 1;   /* run its per-frame work with an index it ignores */
        if (sel) {
#ifdef NET_STREAM
            GAME_opt_coop_delay_edit = (unsigned char)(IS_OFF(GAME_opt_coop_delay_edit) ? 1 : OPT_OFF);   /* Auto, Off */
#else
            GAME_opt_coop_delay_edit = (unsigned char)((GAME_opt_coop_delay_edit + 1) & 3);   /* Off, 2, 3, 4 frames */
#endif
            opt_toggled = 1;
            *(volatile u32 *)((char *)menu + 0x50) = GAME_menu_sfx("MenuSelect");
        }
        return;
    }
    if (*idx >= 2 && *idx < 2 + extra_rows() && !back) {   /* another module's row */
        u32 k = *idx;
        *idx = 7; GAME_opt_update(menu); *idx = k;
        if (sel && opt_extra_select) opt_extra_select(menu, k - 2);
        return;
    }
    if (*idx == 2 + extra_rows()) {
        u32 k = *idx;
        if (sel && !back && opt_extra_accept) opt_extra_accept();   /* the original commits below (index 1, no Back) */
        *idx = 1; GAME_opt_update(menu); *idx = k;
        if (sel && !back && opt_toggled) {           /* Accept committed the edit copy */
            opt_shadow = GAME_opt_coop_delay; opt_shadow_set = 1; opt_toggled = 0;
        }
        return;
    }
    if (back) opt_toggled = 0;                       /* Back discards the edit */
    GAME_opt_update(menu);
}

void net_lobby_name(char *dst, const char *src)  /* replaces strcpy(session+0x6c, "STARWARS") */
{
#ifdef NET_STREAM
    static char name[9] = "STARWNT0";              /* input stream builds: one group per setting, 0 Off, A Auto */
    (void)src;
    opt_own = opt_value(); opt_own_set = 1;
    name[7] = IS_OFF(opt_own) ? '0' : 'A';
    GAME_strcpy(dst, name);
#else
    static char name[9] = "STARWDL2";              /* one ad-hoc group per delay setting: 2, 3, 4 */
    int d = delay_of(opt_value());
    if (d == 0) { GAME_strcpy(dst, src); return; }
    name[7] = (char)('0' + d);
    GAME_strcpy(dst, name);
#endif
}

/* NOTES
 * - Determinism: frame N on both consoles uses host packet N-D and client packet N-D (pad, host frame time,
 *   pause/screen flags), the same pairing stock uses with D = 0.
 * - Ring capacity: the other console can be at most D frames ahead of what we consume, so the queue holds
 *   <= 2D+1 packets; QN = 16 allows D <= 7.  net_delay_overflow counts (should stay 0).
 * - Sessions that never pass through "RESET Network" start with empty queues (static init), same as a reset.
 */

/* jal 0x0010dea8 in the save-load routine 0x10dca0 (was jal 0x000ffa58, right after the save block was loaded):
 * put an Options-menu choice made this boot back into the freshly loaded option block, so it applies now and is
 * stored by the next save. */
extern void GAME_load_replay_chars(void);        /* 0x000ffa58 */
void net_after_load(void) { GAME_load_replay_chars(); (void)opt_value(); if (opt_extra_after_load) opt_extra_after_load(); }

/* jal 0x000c6fc4 in the memory-stick load 0xc6cb8 (was jal memcpy(save block, staging, 0x408) after the checksum
 * check): same re-apply right after a normal save load. */
void *net_load_copy(void *dst, const void *src, u32 n)
{
    memcpy(dst, src, n); (void)opt_value();
    if (opt_extra_after_load) opt_extra_after_load();
    return dst;
}

/* used by net_smooth.c: the double-send and frame-time smoothing only run with the Co-op Input Delay setting on
 * (the setting is the same on both consoles, because each value has its own lobby). */
int net_delay_enabled(void) { return delay_of(opt_value()) > 0; }

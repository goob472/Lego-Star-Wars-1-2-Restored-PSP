/* net_delay.c - co-op input delay (lockstep smoothing) for LEGO Star Wars II PSP (ULUS10155).
 *
 * Stock co-op is strict lockstep with no input delay: at the start of frame N each console sends its frame-N
 * packet (pad 0xd4 bytes + host frame time + pause/screen flags, 0xd8 bytes) and then waits until the other
 * console's frame-N packet has arrived (main loop 0xf58e0).  Every frame therefore stalls for one network trip.
 *
 * With a delay of D frames both consoles play frame N with the packets of frame N-D (their own and the other
 * player's).  The packet for frame N is sent D frames before it is needed, so up to D frames of network delay are
 * hidden.  Cost: D frames of extra button lag for both players.  Both consoles MUST run the same D.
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
 * OPTION: "Co-op Input Delay: 2 / 4 / 6 frames" in the Options menu (menu id 6), from the title screen and from the pause menu (0x10ccac), also in a
 * game with another player.  Stored in the spare byte +9 of the game's 13-byte saved option block (live 0x36e88d, edit copy 0x36ef51): see `option byte`.
 *  - net_opt_draw_pre  wrap 0x0010b730  before the menu's 2nd item (Accept/Back) is added, add our item, so the
 *                                       order is Music, Co-op Input Delay, [opt_extra_* rows], Accept/Back.  The game's own 13-byte
 *                                       compare/commit/save already covers the byte.
 *  - net_opt_update    word 0x0024a724  menu 6 update: index 1 goes to the next number of frames; indices 2.. are rows other modules
 *                                       add (opt_extra_*, below); the last index runs the original Accept/Back
 *                                       handling (which expects index 1).
 *  - net_lobby_name    jal 0x00206ab8   lobby ad-hoc group name: with NET_STREAM one group per version of the game, else one per number of frames.
 *  D is latched at every RESET Network (a level) / first use.  With NET_STREAM the host's option counts for both from the join to the end of the
 *  game, whatever is chosen in Options meanwhile (opt_host).  The delay never changes by itself: on a link that needs more than D frames the
 *  game waits for the other console's packet, as LSW2 does without a delay.
 */
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
void *memcpy(void *, const void *, unsigned int);

#define PKT 0xd8
#define QN 16                                    /* >= 2*D+2 */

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
static u32 opt_host;                             /* once a player has joined: the host's option byte then + 1, on both consoles */
static int is_host(void);
#endif
/* option byte: OPT_FRAMES + the number of frames: 2, 4 or 6.  Anything else is FRAMES_DEFAULT: 0 (a save whose player never chose) and what older
 * versions wrote (1 to 3: 2 to 4 frames, or Smooth; 0x80 Off). */
#define OPT_FRAMES 0x10
#define FRAMES_STEP 2
#define FRAMES_MAX 6
#define FRAMES_DEFAULT 2
_Static_assert(2 * FRAMES_MAX + 2 <= QN, "the queues hold this");
static int delay_of(u32 v) { v -= OPT_FRAMES; return v && v <= FRAMES_MAX && v % FRAMES_STEP == 0 ? (int)v : FRAMES_DEFAULT; }
#ifdef NET_STREAM
#ifndef COOP_ID
#error "COOP_ID: three characters, from coop_id.py (build_lsw1.sh)"
#endif
_Static_assert(sizeof COOP_ID == 4, "COOP_ID: three characters");
/* At a join the client gets the host's whole save block (lsw1_coop.c, 0x10de8c), and the option byte with it.  Both keep the
 * host's setting of that moment for the whole session, and the client has its own byte again.  The live byte does not count until the
 * next join: the pause menu's Options can change it on either console in the middle of a game, and two consoles that start a level with
 * different delays wait for each other for ever or drift apart. */
/* Other modules' saved option bytes come with the host's save block too (weak: lsw1_fsparkle_opt.c): 0 = a session is opened, remember this
 * console's own; 1 = the host's may be here, put the own back; 2 = this is the host, nothing to put back. */
void opt_extra_session(int step) __attribute__((weak));
void net_opt_transfer(int done)
{
    u32 v = opt_own_set ? opt_own : opt_value();
    if (done) opt_host = (is_host() ? v : GAME_opt_coop_delay) + 1u;
    GAME_opt_coop_delay = (unsigned char)v;
    if (done && opt_extra_session) opt_extra_session(is_host() ? 2 : 1);
}
#endif
static int cur_delay(void)
{
    if (D < 0) {
        u32 v = opt_value();
#ifdef NET_STREAM
        if (opt_host) v = opt_host - 1;
#endif
        D = delay_of(v);
    }
    return D;
}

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

static unsigned char rq[QN][PKT]; static u32 rq_head, rq_n, rq_started;   /* remote packets not yet in the ring */
static unsigned char lq[QN][PKT]; static u32 lq_head, lq_n, lq_started;   /* own packets, delayed */
u32 net_delay_overflow, net_delay_now;           /* (read by the test harness) */
#ifdef NET_STREAM
void net_stream_send_frame(const unsigned char *pkt);   /* net_stream.c */
void net_stream_reset(void);
#endif
#ifdef NET_TRACE                                 /* test only: net_trace.c */
static u32 tx_n;
void net_trace_tx(u32 frame, u32 delay); void net_trace_go(u32 depth); void net_trace_reset(void);
#define TRACE(x) x
#else
#define TRACE(x)
#endif

static void rq_push(const void *p)
{
    if (rq_n == QN) { net_delay_overflow++; rq_head = (rq_head + 1) % QN; rq_n--; }
    memcpy(rq[(rq_head + rq_n) % QN], p, PKT); rq_n++;
}

void net_delay_push_remote(const unsigned char *p)             /* from net_stream.c, in frame order */
{
    u32 i;
    if (!rq_started) { rq_started = 1; for (i = 0; i < (u32)cur_delay(); i++) rq_push(p); }
    rq_push(p);
}

/* replaces memcpy(ring slot, packet, 0xd8); with NET_STREAM no frame packet comes this way */
void net_delay_rx(void *dst, const void *src, u32 n) { (void)dst; (void)n; net_delay_push_remote(src); }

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

void net_delay_consume(void *session, void *dst, u32 which)
{
    feed(); TRACE(net_trace_go(rq_n);)
    opt_latch(which); GAME_net_consume(session, dst, which);
}

void net_delay_tx(void *session, void *pad)
{
    u32 i;
    TRACE(net_trace_tx(tx_n++, (u32)cur_delay());)
    opt_put();                                   /* byte +1: this console's shared options (see opt_latch) */
    GAME_net_send_frame(session, pad);           /* builds 0x2c9c48 and sends it (with NET_STREAM its own send is a nop, net_stream.py) */
#ifdef NET_STREAM
    net_stream_send_frame(GAME_net_local_pkt);
#endif
    if (!lq_started) {
        lq_started = 1;
        for (i = 0; i < (u32)cur_delay(); i++) { memcpy(lq[(lq_head + lq_n) % QN], GAME_net_local_pkt, PKT); lq_n++; }
    }
    memcpy(lq[(lq_head + lq_n) % QN], GAME_net_local_pkt, PKT); lq_n++;
    memcpy(GAME_net_local_pkt, lq[lq_head], PKT);
    lq_head = (lq_head + 1) % QN; lq_n--;
}

static void empty_queues(void *session)
{
    GAME_net_reset(session);                     /* the game's own ring */
    rq_head = rq_n = rq_started = 0;
    lq_head = lq_n = lq_started = 0;
    D = -1;                                      /* re-latch the option for the next session */
}

void net_delay_reset(void *session)
{
    empty_queues(session);
    net_host_opt = 0;                            /* 0 on both consoles until the host's first packet is consumed */
    net_delay_now = (u32)cur_delay(); TRACE(tx_n = 0; net_trace_reset();)
#ifdef NET_STREAM
    net_stream_reset();
#endif
}

/* A session is opened (net_lobby_name): nothing of the last one may be left.  A Quit leaves without RESET Network, and after a loss the error screen goes
 * on building packets (0xf45c0 -> 0x1d7f3c) until the title: the next game's first frames would be played from those, with that game's delay.  +0xd0 of
 * the frame packets says that a cutscene runs there (0x208dc8): left over on one console, it leaves for the common level later than the other one. */
#define PKT_SCENE 0xd0
static void forget_session(void)
{
    u32 i;
    empty_queues(GAME_net_session);
    for (i = 0; i < 2; i++) {
        GAME_net_local_pkt[PKT_SCENE + i] = 0;
        GAME_net_ring[PKT_SCENE + i] = GAME_net_ring[PKT + PKT_SCENE + i] = GAME_net_ring[2 * PKT + PKT_SCENE + i] = 0;
    }
}

#ifdef NET_STREAM
void net_delay_link_lost(void)                   /* net_stream.c: ad hoc is gone */
{
    opt_host = 0;
    if (opt_own_set && !opt_shadow_set) GAME_opt_coop_delay = (unsigned char)opt_own;   /* the host's byte came, but the transfer did not end */
    if (opt_extra_session) opt_extra_session(1);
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
    {
        u32 n = 0, d = (u32)delay_of(GAME_opt_coop_delay_edit);
        const char *t = " frames";
        while (opt_label[n]) n++;
        opt_label[n++] = (char)('0' + d);
        while (*t) opt_label[n++] = *t++;
#ifdef NET_STREAM
        if (opt_host && (u32)delay_of(opt_host - 1) != d)     /* a game with another player is on: this one's setting was fixed when he joined */
            for (t = " (next game)"; *t; ) opt_label[n++] = *t++;
#endif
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
            u32 d = (u32)delay_of(GAME_opt_coop_delay_edit);
            GAME_opt_coop_delay_edit = (unsigned char)(OPT_FRAMES + (d < FRAMES_MAX ? d + FRAMES_STEP : FRAMES_STEP));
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

void net_lobby_name(char *dst, const char *src)  /* replaces strcpy(session+0x6c, "STARWARS"), once when a session is opened (0x2069b8) */
{
    forget_session();
#ifdef NET_STREAM
    /* One group per version of the game.  Both consoles simulate everything from the same buttons, so a change to what the game
     * does makes two versions drift apart without a word (0.7.3 and 0.7.4: in the Diner within seconds).  COOP_ID is made from the sources
     * (coop_id.py).  Groups of builds before 2026-12-26 end in NT0 / NTA; the HD build has STARH. */
    static char name[9] = "STARWNT0"; static const char id[] = COOP_ID;
    int i;
    (void)src;
    opt_own = opt_value(); opt_own_set = 1; opt_host = 0;
    if (opt_extra_session) opt_extra_session(0);
    for (i = 0; i < 3; i++) name[5 + i] = id[i];
    GAME_strcpy(dst, name);
#else
    static char name[9] = "STARWDL2";              /* one ad-hoc group per number of frames */
    (void)src;
    name[7] = (char)('0' + delay_of(opt_value()));
    GAME_strcpy(dst, name);
#endif
}

/* NOTES
 * - Determinism: frame N on both consoles uses host packet N-D and client packet N-D (pad, host frame time,
 *   pause/screen flags), the same pairing stock uses with D = 0.
 * - Ring capacity: the other console can be at most D frames ahead of what we consume, so the queue holds
 *   <= 2D+1 packets.  net_delay_overflow counts (should stay 0).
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

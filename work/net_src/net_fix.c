/* net_fix.c - ad-hoc co-op robustness fixes for LEGO Star Wars II PSP (ULUS10155) BOOT.BIN.
 *
 * Self-contained module (does not use the Bounty Hunter contract bh.h), so it can be built alone
 * (work/net_src/build_net.sh) or added as one more --src to the BH build (see work/net_src/README.md).
 * Raw instruction patches (timeouts, resend interval, rx queue, buffer-pool NULL paths) live in
 * net_patch.py; this file holds the fixes that need logic.  Analysis: the "LSW2 PSP ad-hoc networking
 * review" report (findings 3, 5 and 6).
 *
 * N3  connect watchdog   wrap 0x00207574 (jal 0x550a0, the per-frame adhocctl poll inside 0x207554)
 *     sceNetAdhocctlConnect puts the wrapper in state 2 and takes the network lock (sema 0x25aeb0); nothing
 *     ever times that out, so a missing CONNECT event hangs "accessing network" (and HOME > Exit Game, which
 *     waits on the same lock).  After NET_CONNECT_TIMEOUT_MS in state 2 we call the game's disconnect
 *     wrapper (state 4, releases the lock) and set the session's connect-retry counter to 5, so the session
 *     code (0x207164) raises its own "could not connect" error (code 2) when the state returns to 0.
 *     If a disconnect also never completes (state 4 for NET_DISCONNECT_TIMEOUT_MS) we force state 0.
 *
 * N5  advert clamp        wrap 0x000f0074 (jal memcpy in the session handler 0xeff98, host advert)
 *     The advert length comes from the packet and is copied into a 128-byte stack buffer.  Clamp to 128
 *     (the game's own advert is 0x4c bytes) and write the clamped length back to the local at 0x28(sp)
 *     that is later stored with the advert record.
 *
 * N6  sync-wait watchdog  wrap the sceKernelDelayThread calls of the two waits that should finish within a
 *     round trip: the frame-sync barrier 0x208034 (0x002080a4, 0x002080d8) and the per-frame input wait
 *     in the main loop 0xf58e0 (0x000f6608).  They only exit when the session reaches error state 5, which
 *     otherwise needs the 30 s peer timeout - or never, if a message was dropped while the peer stays alive.
 *     If one wait lasts NET_SYNC_TIMEOUT_MS we raise the game's own "connection lost" error (0x207120,
 *     code 3, the same call the peer-left handler 0x208bcc makes).  The bulk-transfer waits (0x208264)
 *     are deliberately not capped: a long transfer is legitimately many round trips.
 */

typedef unsigned int u32;

/* ---- tunables (milliseconds) ---------------------------------------------------------------- */
#ifndef NET_CONNECT_TIMEOUT_MS
#define NET_CONNECT_TIMEOUT_MS     10000u   /* adhocctl state 2 (joining a group) */
#endif
#ifndef NET_DISCONNECT_TIMEOUT_MS
#define NET_DISCONNECT_TIMEOUT_MS   5000u   /* adhocctl state 4 (leaving a group) */
#endif
#ifndef NET_SYNC_TIMEOUT_MS
#define NET_SYNC_TIMEOUT_MS        20000u   /* one frame/barrier wait */
#endif
#ifndef NET_ADVERT_MAX
#define NET_ADVERT_MAX               0x80u  /* size of the stack buffer in 0xeff98 */
#endif

/* ---- game symbols (game_syms_net.txt) ------------------------------------------------------- */
extern u32  GAME_net_time_ms(void);              /* 0x000f25d0 ms from sceKernelGetSystemTime */
extern u32  GAME_adhoc_state;                    /* 0x0025b1a0 wrapper state 0 idle,2 connecting,3 connected,4 disconnecting */
extern void GAME_adhoc_change_state(u32 st);     /* 0x000549e8 sets state; leaving 2 releases the network lock */
extern u32  GAME_adhoc_disconnect(void);         /* 0x000551cc sceNetAdhocctlDisconnect + change_state(4) */
extern u32  GAME_net_session[];                  /* 0x003acdf8 session object (+0x20 state, +0x30 connect retries) */
extern void GAME_net_set_error(void *session, const void *msg, u32 code);   /* 0x00207120 */
extern char GAME_net_lost_msg[];                 /* 0x0025d1b4 message the peer-left handler passes */
extern volatile u32 GAME_frame_counter;          /* 0x0025c0e4 main-loop counter, +1 after each co-op frame wait (0xf58e0) */
extern volatile unsigned char GAME_sync_local;   /* 0x0025d199 frame-sync barrier: local counter, +1 per barrier (0x208034) */

#define SESSION_RETRIES  (0x30 / 4)

extern void GAME_adhoc_poll(void);               /* 0x000550a0 per-frame adhocctl event poll (called from 0x207554) */
extern int  GAME_sceKernelDelayThread(u32 usec); /* 0x002187e8 import stub */
#ifdef NET_LAGSIM
void lagsim_flush(void);                          /* test-only latency simulator, net_lagsim.c */
#define LAGSIM_FLUSH() lagsim_flush()
#else
#define LAGSIM_FLUSH() ((void)0)
#endif

/* ---- N3 connect watchdog: jal 0x00207574 (was jal GAME_adhoc_poll) ---------------------------
 * Called once per network update.  Outside states 2/4 it costs two loads and a compare. */
#ifdef NET_STREAM
void net_stream_poll(void);                       /* net_stream.c */
#endif
static u32 n3_since;      /* ms when the current state 2/4 was first seen, 0 = not timing */
static u32 n3_state;      /* state that n3_since belongs to */

void net_adhoc_poll(void)
{
    u32 st, now;
    GAME_adhoc_poll();
#ifdef NET_STREAM
    net_stream_poll();
#endif
    LAGSIM_FLUSH();
    st = GAME_adhoc_state;
    if (st != 2 && st != 4) { n3_since = 0; return; }
    now = GAME_net_time_ms();
    if (n3_since == 0 || n3_state != st) { n3_since = now ? now : 1; n3_state = st; return; }
    if (st == 2 && now - n3_since > NET_CONNECT_TIMEOUT_MS) {
        GAME_net_session[SESSION_RETRIES] = 5;          /* next pass of 0x207164 reports error 2 */
        GAME_adhoc_disconnect();                         /* state 4, lock released */
        n3_since = 0;                                    /* first: 0x549e8 overwrites s0 / s1 (tools/check_clobbers.py) */
        if (GAME_adhoc_state == 2)                       /* sceNetAdhocctlDisconnect failed */
            GAME_adhoc_change_state(0);
    } else if (st == 4 && now - n3_since > NET_DISCONNECT_TIMEOUT_MS) {
        n3_since = 0;
        GAME_adhoc_change_state(0);                      /* give up waiting for the DISCONNECT event */
    }
}

/* ---- N5 advert clamp: wrap 0x000f0074 (runs only when a host advert arrives, ~1/s in the lobby) -- */
void net_advert_clamp_pre(u32 *regs)
{
    if (regs[6] > NET_ADVERT_MAX) {                      /* a2 = length (unsigned: negatives are huge) */
        regs[6] = NET_ADVERT_MAX;
        *(volatile u32 *)(regs[29] + 0x28) = NET_ADVERT_MAX;   /* the length later passed to 0xefeb4 */
    }
}

/* ---- N6 sync-wait watchdog: jal at 0x002080a4, 0x002080d8, 0x000f6608 (were jal sceKernelDelayThread) --
 * These sleeps only run while the game is idle, waiting for the other console.  Per sleep the check is a few
 * loads and compares; the clock is read on every 16th sleep of one wait only.  A wait has ended when the
 * main-loop frame counter or the local barrier counter has moved. */
#ifdef NET_STREAM
void net_stream_idle(void);                       /* net_stream.c */
int  net_stream_spin(void);
#endif
static u32 n6_start, n6_calls, n6_progress;
u32 net_sync_max_ms;                             /* longest single wait seen (diagnostics for the test harness) */

int net_sleep_watch(u32 usec)
{
    u32 progress = GAME_frame_counter ^ ((u32)GAME_sync_local << 24);
    if (progress != n6_progress) {                       /* a new wait */
        n6_progress = progress; n6_calls = 0; n6_start = 0;
    } else if ((n6_calls++ & 15) == 0) {
        u32 now = GAME_net_time_ms();
        if (n6_start == 0) {
            n6_start = now ? now : 1;
        } else {
            u32 d = now - n6_start;
            if (d > net_sync_max_ms) net_sync_max_ms = d;
            if (d > NET_SYNC_TIMEOUT_MS && GAME_net_session[0x20 / 4] != 5) {
                GAME_net_set_error(GAME_net_session, GAME_net_lost_msg, 3);
                n6_start = now ? now : 1;                      /* don't re-raise every sleep */
            }
        }
    }
    LAGSIM_FLUSH();
#ifdef NET_STREAM
    net_stream_idle();                                   /* repeat our latest input datagram while waiting */
    if (usec == 5 && net_stream_spin()) return 0;        /* the main loop's wait (5 us), PPSSPP only */
#endif
    return GAME_sceKernelDelayThread(usec);
}

/* NOTES
 * - GAME_net_time_ms is the network manager's own wall clock helper (sceKernelGetSystemTime based), so
 *   timers keep running inside the busy-wait loops.  It wraps after ~49 days; unsigned differences are fine.
 * - N3 resets whenever the state leaves 2/4, so a slow but successful connect is untouched.
 * - N3/N6 are plain `jal` retargets (integer-only C, no floats, so the o32/game ABI difference does not
 *   matter): no register-file save per call.  N5 keeps `wrap` because it must edit the caller's stack.
 * - Measured in co-op on PPSSPP (2026-12-07): longest normal wait 1.1 s (level load barrier), limit 20 s.
 */

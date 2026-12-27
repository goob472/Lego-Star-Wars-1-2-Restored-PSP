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
 * N7  ad hoc requests off the drawing thread, PPSSPP only   jal 0x00054f60, 0x00055180, 0x000551dc (were the import stubs
 *     sceNetAdhocctlInit, _Connect, _Disconnect).  A PSP starts these and returns; PPSSPP lets the calling thread wait for its
 *     ad hoc server, 5 s when it does not answer: the picture stood still.  A second thread makes the calls, one after the
 *     other, and the wrapper stays in state 2 / 4 meanwhile.  What follows from that:
 *      - a join that failed (PPSSPP's server refused the connection, or did not take it for 5 s) is over at once and not
 *        after the time-out of N3; the server counts as gone after NET_JOIN_TRIES such joins, NET_JOIN_EVERY_MS apart;
 *      - a join the server took is under way: its answer may be late, NET_ANSWER_MS;
 *      - the session's shutdown (0x206c14) waits for wrapper state 0, so sceNetAdhocctlTerm never comes while PPSSPP is
 *        still connecting: 1.20 would stop the whole emulator until that is over.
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
 *     code 3, the same call the peer-left handler 0x208bcc makes).  The waits of the bulk transfer 0x208264
 *     (0x0020838c, 0x002083d4: the save block, 0x408 and 0x210 bytes at a join) count as one wait.
 */
#include "bh_abi.h"

typedef unsigned int u32;

/* ---- tunables (milliseconds) ---------------------------------------------------------------- */
#ifndef NET_CONNECT_TIMEOUT_MS
#define NET_CONNECT_TIMEOUT_MS     10000u   /* adhocctl state 2 (joining a group) */
#endif
#ifndef NET_DISCONNECT_TIMEOUT_MS
#define NET_DISCONNECT_TIMEOUT_MS   5000u   /* adhocctl state 4 (leaving a group) */
#endif
#ifndef NET_ANSWER_MS
#define NET_ANSWER_MS              30000u   /* PPSSPP: the server took the join, its answer is missing */
#endif
#define NET_JOIN_TRIES                 3u
#define NET_LOCK_MS                 8000u   /* PPSSPP: so long a join may keep HOME > Exit Game waiting (as N3 on a PSP: 10 s) */
#define NET_JOIN_EVERY_MS           2000u
#ifndef NET_SYNC_TIMEOUT_MS
#define NET_SYNC_TIMEOUT_MS        20000u   /* one frame/barrier wait */
#endif
#ifndef NET_ADVERT_MAX
#define NET_ADVERT_MAX               0x80u  /* size of the stack buffer in 0xeff98 */
#endif

/* ---- game symbols (game_syms_net.txt) ------------------------------------------------------- */
extern u32  GAME_net_time_ms(void);              /* 0x000f25d0 ms from sceKernelGetSystemTime */
extern u32  GAME_adhoc_state;                    /* 0x0025b1a0 wrapper state 0 idle,2 connecting,3 connected,4 disconnecting */
extern void GAME_adhoc_change_state(u32 st);     /* 0x000549e8 sets state; entering 2 takes the network lock, leaving 2 releases it */
extern volatile u32 GAME_adhoc_locked;           /* 0x0025b1a8 1 = taken by it */
extern volatile u32 GAME_net_lock;               /* 0x0025aeb0 the lock's number; HOME > Exit Game waits for it (0x434a0) */
extern void GAME_unlock(u32 lock);               /* 0x0000a4f4 */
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

/* ---- N7: jal 0x00054f60, 0x00055180, 0x000551dc --------------------------------------------- */
extern void GAMEK_CreateThread(void);            /* 0x002187b8 (name, entry, priority, stack, attr, option) */
extern int  GAMEK_StartThread(int id, u32 len, void *arg);          /* 0x00218778 */
extern void GAMEK_CreateSema(void);              /* 0x00218748 (name, attr, count, max, option) */
extern int  GAMEK_SignalSema(int id, int n);     /* 0x002187a8 */
extern int  GAMEK_WaitSema(int id, int n, u32 *timeout);            /* 0x002187c0 */
extern int  GAMEK_priority(void);                /* 0x00218818 sceKernelGetThreadCurrentPriority */
extern void GAMEK_devctl(void);                  /* 0x00218928 sceIoDevctl (6 arguments) */
extern int  GAMEK_ctl_init(int stack, int priority, const void *id);   /* 0x00218430 sceNetAdhocctlInit */
extern int  GAMEK_ctl_connect(const void *group);                   /* 0x002183e8 sceNetAdhocctlConnect */
extern int  GAMEK_ctl_disconnect(void);          /* 0x002183f8 sceNetAdhocctlDisconnect */
extern int  GAMEK_ctl_term(void);                /* 0x00218420 sceNetAdhocctlTerm */
extern int  GAMEK_ctl_scan(void);                /* 0x002183e0 sceNetAdhocctlScan */
extern int  GAMEK_ctl_state(int *state);         /* 0x00218410 sceNetAdhocctlGetState: 0 not in a group, 1 in one, 2 scanning */
extern int  GAMEK_ctl_scan_info(u32 *bytes, void *buf);   /* 0x00218418 sceNetAdhocctlGetScanInfo */
extern int  GAMEK_ctl_add_handler(void (*fn)(int, int, void *), void *arg);   /* 0x002183f0 sceNetAdhocctlAddHandler */
extern void GAME_adhoc_event(int, int, void *);  /* 0x000548c4 the game's event handler, as 0x54ed0 adds it */
extern volatile int GAME_adhoc_handler;          /* 0x0025b190 its id, for 0x54e0c */

#define S_LEAVING   GAME_net_session[0x08 / 4]   /* 1 from 0x206cc0 to the shutdown */
#define S_WANT      GAME_net_session[0x24 / 4]
#define S_NET       GAME_net_session[0x28 / 4]   /* the network this console is in / wants to be in */
#define S_NETWANT   GAME_net_session[0x2c / 4]

enum { OP_INIT, OP_JOIN, OP_LEAVE };
#define CQ 4
static struct { u32 op, a, b, c; } ctl_q[CQ];
static volatile u32 ctl_put, ctl_done;           /* requests given to the thread / finished by it */
static volatile int ctl_ret;                     /* result of the last one */
static int ctl_init_stack, ctl_init_prio; static const void *ctl_init_id;   /* as the game started adhocctl */
static int ctl_on, ctl_sema;                     /* 0 not known yet, 1 the thread is there, 2 direct calls */
u32 net_ctl_longest, net_ctl_failed;             /* longest request, ms; joins that failed (diagnostics for the test harness) */

static int ctl_call(u32 op, u32 a, u32 b, u32 c)
{
    return op == OP_INIT ? GAMEK_ctl_init((int)a, (int)b, (const void *)c) : op == OP_JOIN ? GAMEK_ctl_connect((const void *)a) : GAMEK_ctl_disconnect();
}

/* PPSSPP stays "busy" after a join without a server and refuses every further one without looking for the server.  In 1.20 a
 * disconnect ends that; 2.0 refuses the disconnect too, and only starting adhocctl again helps (the sockets are not its). */
static __attribute__((noinline)) void ctl_free(void)
{
    if (GAMEK_ctl_disconnect() >= 0 || ctl_init_id == 0) return;
    GAMEK_ctl_term();
    GAMEK_ctl_init(ctl_init_stack, ctl_init_prio, ctl_init_id);
    GAME_adhoc_handler = GAMEK_ctl_add_handler(GAME_adhoc_event, 0);
}

/* Before the lobby's group is joined: is anybody in the lobby of another version (net_delay.c net_lobby_name)?  Those two never see
 * each other's games, and the games would drift apart; lsw1_netmsg.c says so.  Out of a group only: a console in one cannot
 * scan.  < 0: the server did not take it; SCAN_LATE: it did, and has not answered for NET_ANSWER_MS. */
#define SCAN_LATE (-2)
volatile u32 net_ctl_other;                      /* 1 = the last scan found such a lobby */
static __attribute__((noinline)) int ctl_scan(const char *group)
{
    static struct { u32 next; int channel; char name[8], bssid[8]; int mode; } list[24];
    const char *lobby = (const char *)&GAME_net_session[0x6c / 4];
    int i, k, n, st = 0, r = -1; u32 t = GAME_net_time_ms(), bytes = sizeof list;
    for (i = 0; i < 8; i++) if (group[i] != lobby[i]) return 0;   /* not the lobby's */
    for (i = 0; i < 6 && r < 0 && !S_LEAVING; i++) {   /* "busy" for a moment after a disconnect */
        if (i) GAME_sceKernelDelayThread(100000);
        if ((r = GAMEK_ctl_scan()) < 0 && GAME_net_time_ms() - t >= 1000) break;
    }
    if (r < 0) return r;
    while (GAMEK_ctl_state(&st) >= 0 && st == 2) {
        if (S_LEAVING) return -1;
        if (GAME_net_time_ms() - t > NET_ANSWER_MS) return SCAN_LATE;
        GAME_sceKernelDelayThread(20000);
    }
    if (GAMEK_ctl_scan_info(&bytes, list) < 0) return 0;
    n = (int)(bytes / sizeof list[0]);
    for (i = k = 0; i < n && i < 24; i++) {
        const char *a = list[i].name; u32 j, same = 1;
        if (a[0] != group[0] || a[1] != group[1] || a[2] != group[2] || a[3] != group[3]) continue;   /* another game's, or LSW2's own */
        for (j = 4; j < 8; j++) if (a[j] != group[j]) same = 0;
        if (!same) k = 1;
    }
    net_ctl_other = (u32)k;
    return 0;
}

static int ctl_thread(u32 len, void *arg)
{
    (void)len; (void)arg;
    for (;;) {
        u32 k, t, i; int r;
        if (GAMEK_WaitSema(ctl_sema, 1, 0) < 0) { GAME_sceKernelDelayThread(10000); continue; }
        k = ctl_done % CQ; t = GAME_net_time_ms();
        r = 0;
        if (ctl_q[k].op == OP_JOIN) r = S_LEAVING ? -1 : ctl_scan((const char *)ctl_q[k].a);
        if (r >= 0 && !(ctl_q[k].op == OP_JOIN && S_LEAVING)) r = ctl_call(ctl_q[k].op, ctl_q[k].a, ctl_q[k].b, ctl_q[k].c);
        if (ctl_q[k].op == OP_JOIN) {
            for (i = 0; i < 5 && r < 0 && r != SCAN_LATE && !S_LEAVING && GAME_net_time_ms() - t < 1000; i++) {   /* "busy" for a moment after a disconnect */
                GAME_sceKernelDelayThread(100000); r = ctl_call(OP_JOIN, ctl_q[k].a, 0, 0);
            }
            if (r < 0 && !S_LEAVING) { net_ctl_failed++;   /* (leaving: the shutdown ends adhocctl, 0x54e0c) */
                ctl_free(); GAME_sceKernelDelayThread(500000);   /* 1.20: a join made before its login thread is through gets lost */
            }
        }
        t = GAME_net_time_ms() - t; if (t > net_ctl_longest) net_ctl_longest = t;
        ctl_ret = r; ctl_done++;
    }
}

int net_ppsspp(void)
{
    static u32 pc;
    if (!pc) {
        bh_args a = BH_ARGS0; bh_ret r;
        a.i[0] = (u32)"kemulator:"; a.i[1] = 3;             /* EMULATOR_DEVCTL__IS_EMULATOR; an unknown device elsewhere */
        r.v0 = ~0u; bh_call((void *)GAMEK_devctl, &a, &r);
        pc = r.v0 == 0 ? 1 : 2;
    }
    return pc == 1;
}

static __attribute__((noinline)) int ctl_ready(void)
{
    bh_args a = BH_ARGS0; bh_ret r; int prio;
    if (ctl_on) return ctl_on == 1;
    ctl_on = 2;
    if (!net_ppsspp()) return 0;
    a.i[0] = (u32)"NetCtl"; a.i[3] = CQ;
    bh_call((void *)GAMEK_CreateSema, &a, &r); ctl_sema = (int)r.v0;
    prio = GAMEK_priority();                     /* above the caller's: a request that does not wait is done when it returns */
    if (ctl_sema < 0 || prio < 0x12) return 0;
    a.i[1] = (u32)ctl_thread; a.i[2] = (u32)prio - 1; a.i[3] = 0x1000; a.i[4] = a.i[5] = 0;
    bh_call((void *)GAMEK_CreateThread, &a, &r);
    if ((int)r.v0 < 0 || GAMEK_StartThread((int)r.v0, 0, 0) < 0) return 0;
    ctl_on = 1;
    return 1;
}

static int ctl_busy(void) { return ctl_put != ctl_done; }

static int ctl_request(u32 op, u32 a, u32 b, u32 c)
{
    u32 k = ctl_put % CQ;
    if (!ctl_ready()) return ctl_call(op, a, b, c);
    if (ctl_put - ctl_done >= CQ) return -1;
    ctl_q[k].op = op; ctl_q[k].a = a; ctl_q[k].b = b; ctl_q[k].c = c;
    ctl_put++; GAMEK_SignalSema(ctl_sema, 1);
    return ctl_busy() || op == OP_JOIN ? 0 : ctl_ret;   /* a join that failed: net_adhoc_poll ends it */
}

int net_ctl_init(int stack, int priority, const void *id)
{
    ctl_init_stack = stack; ctl_init_prio = priority; ctl_init_id = id;
    return ctl_request(OP_INIT, (u32)stack, (u32)priority, (u32)id);
}
int net_ctl_leave(void) { return ctl_request(OP_LEAVE, 0, 0, 0); }
int net_ctl_join(const void *group)
{
    if (S_WANT == 5) return -1;                  /* 0x207164 asks once more in the moment it raises "no network" */
    return ctl_request(OP_JOIN, (u32)group, 0, 0);
}

/* ---- N3 connect watchdog: jal 0x00207574 (was jal GAME_adhoc_poll) ---------------------------
 * Called once per network update.  Outside states 2/4 it costs a few loads and compares. */
#ifdef NET_STREAM
void net_stream_poll(void);                       /* net_stream.c */
#endif
static u32 n3_since;      /* ms when the current state 2/4 was first seen, 0 = not timing */
static u32 n3_quiet;      /* ms since which only the answer is missing */
static u32 n3_state;      /* state that n3_since belongs to */

/* GAME_adhoc_change_state and GAME_adhoc_disconnect overwrite s0 / s1 (tools/check_clobbers.py): last thing each time */
void net_adhoc_poll(void)
{
    u32 st, now;
    GAME_adhoc_poll();
#ifdef NET_STREAM
    net_stream_poll();
#endif
    LAGSIM_FLUSH();
    st = GAME_adhoc_state;
    if (st != 2 && st != 4) {
        n3_since = 0;
        if (st == 3 && S_NET == 0 && S_NETWANT == 0 && !ctl_busy()) GAME_adhoc_disconnect();   /* joined when nobody wanted it any
                                                                    more: 0x207164 does nothing then and the shutdown would wait for ever */
        return;
    }
    now = GAME_net_time_ms();
    if (n3_since == 0 || n3_state != st) { n3_since = n3_quiet = now ? now : 1; n3_state = st; return; }
    if (st == 2 && ctl_on == 1 && GAME_adhoc_locked == 1 && now - n3_since > NET_LOCK_MS) {   /* PPSSPP can be ended in the middle of a join */
        GAME_adhoc_locked = 0; GAME_unlock(GAME_net_lock);   /* (0x549e8 releases it only while the flag is 1) */
    }
    if (ctl_busy()) { n3_quiet = now; return; }   /* PPSSPP ends every request by itself, after 5 s at most */
    if (st == 2 && ctl_on == 1 && ctl_ret < 0) {  /* no connection to the server */
        if (!S_LEAVING && now - n3_since < NET_JOIN_EVERY_MS) return;
        n3_since = 0;
        if (ctl_ret == SCAN_LATE || GAME_net_session[SESSION_RETRIES] >= NET_JOIN_TRIES) GAME_net_session[SESSION_RETRIES] = 5;
        GAME_adhoc_change_state(0);
    } else if (st == 2 && (now - n3_quiet > (ctl_on == 1 ? NET_ANSWER_MS : NET_CONNECT_TIMEOUT_MS) || (ctl_on == 1 && S_LEAVING))) {
        n3_since = 0;
        GAME_net_session[SESSION_RETRIES] = 5;          /* next pass of 0x207164 reports error 2 */
        GAME_adhoc_disconnect();                         /* state 4, lock released */
        if (GAME_adhoc_state == 2)                       /* sceNetAdhocctlDisconnect failed */
            GAME_adhoc_change_state(0);
    } else if (st == 4 && now - n3_quiet > NET_DISCONNECT_TIMEOUT_MS) {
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

/* ---- N6 sync-wait watchdog: jal at 0x002080a4, 0x002080d8, 0x0020838c, 0x002083d4, 0x000f6608 (were jal sceKernelDelayThread) --
 * These sleeps only run while the game is idle, waiting for the other console.  Per sleep the check is a few
 * loads and compares; the clock is read on every 16th sleep of one wait only.  A wait has ended when the
 * main-loop frame counter or the local barrier counter has moved, or when nobody slept here for NET_SYNC_GAP_MS. */
#define NET_SYNC_GAP_MS 2000u
#ifdef NET_STREAM
void net_stream_idle(void);                       /* net_stream.c */
int  net_stream_spin(void);
#endif
void net_waiting(u32 ms) __attribute__((weak));  /* lsw1_netmsg.c: this wait has lasted so long, every 16th sleep */
static u32 n6_start, n6_calls, n6_progress, n6_last;
u32 net_sync_max_ms;                             /* longest single wait seen (diagnostics for the test harness) */

int net_sleep_watch(u32 usec)
{
    u32 progress = GAME_frame_counter ^ ((u32)GAME_sync_local << 24);
    if (progress != n6_progress) {                       /* a new wait */
        n6_progress = progress; n6_calls = 0; n6_start = 0;
    } else if ((n6_calls++ & 15) == 0) {
        u32 now = GAME_net_time_ms();
        if (n6_start == 0 || now - n6_last > NET_SYNC_GAP_MS) {
            n6_start = now ? now : 1; if (net_waiting) net_waiting(0);
        } else {
            u32 d = now - n6_start;
            if (d > net_sync_max_ms) net_sync_max_ms = d;
            if (d > NET_SYNC_TIMEOUT_MS && GAME_net_session[0x20 / 4] != 5) {
                GAME_net_set_error(GAME_net_session, GAME_net_lost_msg, 3);
                n6_start = now ? now : 1;                      /* don't re-raise every sleep */
            }
            if (net_waiting) net_waiting(d);
        }
        n6_last = now;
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
 * - N3/N6/N7 are plain `jal` retargets (integer-only C, no floats, so the o32/game ABI difference does not
 *   matter): no register-file save per call.  N5 keeps `wrap` because it must edit the caller's stack.
 * - Measured in co-op on PPSSPP (2026-12-07): longest normal wait 1.1 s (level load barrier), limit 20 s.
 */

/* net_lagsim.c - TEST-ONLY network condition simulator (built only with -DNET_LAGSIM; never in a release).
 *
 * Wraps the game's one PDP send call (0x00055658: jal sceNetAdhocPdpSend inside the wrapper 0x5561c) and holds
 * each outgoing datagram for delay +/- jitter ms, drops loss_permille of them, then sends it for real.  Both
 * consoles run it, so the round trip is about 2 x delay.  The held packets are flushed from the per-frame network
 * poll and from the co-op wait loops (net_fix.c), so they also leave while the game is waiting.
 * The values are plain globals: the test harness can change them live (lagsim_delay_ms etc. in blob_symbols.txt).
 */
#ifdef NET_LAGSIM
#include "bh_abi.h"
typedef unsigned int u32;

#ifndef LAGSIM_DELAY_MS
#define LAGSIM_DELAY_MS 40
#endif
u32 lagsim_delay_ms = LAGSIM_DELAY_MS;   /* one-way delay added by this console */
u32 lagsim_jitter_ms = 10;               /* +/- uniform */
u32 lagsim_loss_permille = 0;            /* random drops per 1000 packets */
u32 lagsim_sent, lagsim_dropped, lagsim_overflow, lagsim_max_queued;

extern u32 GAME_net_time_ms(void);
extern int GAME_sceNetAdhocPdpSend(void);       /* 0x00218488 import stub, 7 args (a0-a3, t0-t2): game ABI */
void *memcpy(void *, const void *, unsigned int);

#define QN 160
#define QMAX 0x100
struct pkt { u32 due, id, port, len, timeout, nonblock; unsigned char mac[8]; unsigned char data[QMAX]; };
static struct pkt q[QN];
static unsigned char used[QN];
static u32 rng = 0x1234567u;

static u32 rnd(void) { rng = rng * 1103515245u + 12345u; return rng >> 8; }

static void send_now(struct pkt *p)
{
    bh_args a = BH_ARGS0; bh_ret r;
    a.i[0] = p->id; a.i[1] = (u32)p->mac; a.i[2] = p->port; a.i[3] = (u32)p->data;
    a.i[4] = p->len; a.i[5] = p->timeout; a.i[6] = p->nonblock;
    bh_call((void *)GAME_sceNetAdhocPdpSend, &a, &r);
    lagsim_sent++;
}

void lagsim_flush(void)
{
    u32 now = GAME_net_time_ms(), i, n = 0;
    for (;;) {                                   /* send due packets oldest-due first */
        int best = -1;
        for (i = 0; i < QN; i++)
            if (used[i] && (int)(now - q[i].due) >= 0 && (best < 0 || (int)(q[i].due - q[best].due) < 0)) best = i;
        if (best < 0) break;
        send_now(&q[best]); used[best] = 0;
    }
    for (i = 0; i < QN; i++) n += used[i];
    if (n > lagsim_max_queued) lagsim_max_queued = n;
}

/* --wrap PRE at 0x00055658: a0 id, a1 mac*, a2 port, a3 data*, t0 len, t1 timeout, t2 nonblock */
void lagsim_send_pre(u32 *regs)
{
    u32 i, len = regs[8], j;
    if (lagsim_delay_ms == 0 && lagsim_loss_permille == 0) { lagsim_flush(); return; }   /* pass through */
    regs[67] = 1; regs[2] = len;                 /* skip the real call, report success */
    if (lagsim_loss_permille && rnd() % 1000 < lagsim_loss_permille) { lagsim_dropped++; return; }
    if (len > QMAX) { regs[67] = 0; return; }    /* too big to hold: send directly */
    for (i = 0; i < QN && used[i]; i++) ;
    if (i == QN) { lagsim_overflow++; regs[67] = 0; return; }
    j = lagsim_jitter_ms ? rnd() % (2 * lagsim_jitter_ms + 1) : 0;
    q[i].due = GAME_net_time_ms() + lagsim_delay_ms + j - lagsim_jitter_ms;
    q[i].id = regs[4]; q[i].port = regs[6]; q[i].len = len; q[i].timeout = regs[9]; q[i].nonblock = regs[10];
    memcpy(q[i].mac, (void *)regs[5], 6);
    memcpy(q[i].data, (void *)regs[7], len);
    used[i] = 1;
    lagsim_flush();
}
#endif

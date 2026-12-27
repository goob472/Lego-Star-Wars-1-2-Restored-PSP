/* net_stream.c - co-op input stream for LEGO Star Wars II PSP (ULUS10155), built only with -DNET_STREAM (build_lsw1.sh).
 *
 * Stock co-op sends each frame's input packet (0xd8 bytes, built in 0x2c9c48 by 0x2077e4) through the network
 * manager's reliable channel: sequence numbers, acks, a resend after 100 ms (net_patch.py N2) and in-order delivery.
 * In lockstep one lost datagram then stalls both consoles until the resend, and every later packet waits behind it.
 *
 * Here the frame packets leave the reliable channel (net_stream.py turns the manager send in 0x2077e4, the jalr at
 * 0x207914, into a nop) and travel in our own datagrams on the same PDP socket and peer port:
 *  - every datagram carries ALL of this console's frame packets the peer has not confirmed yet (oldest first, as
 *    many as fit in MAXDG bytes, the rest in more datagrams), so a lost datagram is covered by the next one, one frame later, with no resend;
 *  - each packet is sent as the bytes that differ from the previous frame's packet (lossless; the pad record
 *    changes little from frame to frame), typically a few bytes instead of 0xd8;
 *  - each datagram carries the peer's next expected frame (the ack), a send time and an echo of the peer's last
 *    send time (round trip time, diagnostics), the age of its newest frame and this console's frame time (so the
 *    other one can measure how late a frame arrives), this console's last window of waits and queue depth (for the
 *    Auto delay with a build that has no measured arrivals), and from the client its last measured blocks (net_delay.c);
 *  - while the game waits for the other console (main-loop sleep, net_fix.c net_sleep_watch) the latest datagram
 *    is sent again every 5 ms (a real PSP: 15), so two consoles waiting on each other's lost datagram never deadlock;
 *  - in PPSSPP every frame's datagram goes out once more after the drawing (net_stream_late), and a waiting game
 *    looks at the socket all the time instead of sleeping (net_stream_spin, where the reason is).
 * Received packets are decoded in frame order and handed to net_delay.c (net_delay_push_remote), which queues them
 * exactly as the stock dispatcher case 0 did (input delay included).  Everything the game simulates is unchanged:
 * both consoles still consume the same packets on the same frames.
 *
 * Hooks (hooks_stream.txt):  wrap 0x000eee08 net_recv_pre  - the manager's PdpRecv call in its receive loop 0xeec2c:
 *                            our datagrams are taken out here, everything else goes on to the manager unchanged.
 * Sessions: frame numbers restart at every "RESET Network" (net_delay_reset -> net_stream_reset), which both consoles
 * run between the two frame-sync barriers of a level load.  Each datagram carries the sender's reset count (epoch);
 * after a reset a datagram is only taken from a later epoch than any seen before it, so packets still in flight
 * from before the reset are never mistaken for new ones.  Everything is cleared while ad hoc is not connected.
 */
#include "bh_abi.h"
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
void *memcpy(void *, const void *, unsigned int);

#define PKT    0xd8
#define HIST   64                       /* frames kept on each side (power of two) */
#define MAXDG  0x1e0                    /* datagram size cap (every version reads up to RXDG) */
#define RXDG   0x200
#define MQDG   0x100                    /* the game's own datagrams are <= 0xff */
#define TRAILER 12                      /* room for net_delay_blocks_out after the frames */
#define HDR    28
#define ENC_MAX (PKT + 2)               /* the longest encoding of a packet, every byte changed (net_size_test.py) */
#define MORE   4                        /* datagrams per send at most */
_Static_assert(HDR + 1 + ENC_MAX + TRAILER <= MAXDG && MAXDG <= RXDG, "any frame must fit into a datagram");
#define MAGIC  0x324e534cu              /* "LSN2" (28-byte header) */
#ifdef NET_TRACE                        /* test builds: changed by net_bench.py (TUNE=) while the game runs */
u32 net_tune[9] = { 80, 135, 5, 1, 16, 12, 0, 1, 1 }, net_spin_n;   /* [6]: 1 = every frame is sent at its largest */
#define T_CALM   net_tune[8]
#define T_LOOSE  net_tune[7]
#define SPIN_COUNT net_spin_n++
#define T_POLLS  net_tune[0]
#define T_LONG   net_tune[1]
#define RESEND_MS net_tune[2]
#define T_SECOND net_tune[3]
#else
#define T_POLLS  80u                    /* PPSSPP: looks at the socket per turn of the wait loop. The game's clock against the PC's while
                                           it waits (net_wait_clock.py): 0-40 looks 1.5 x, 80 1.2 x, 160 0.7 x; 0: as on a PSP */
#define T_LOOSE  1u                     /* looks per turn in a wait that is not held tight: about the processor time of sleeping only */
#define T_LONG   135u                   /* PPSSPP: after so long a wait (in 1/8 ms, 16 ms) only T_LOOSE looks; and from the start of the
                                           wait after two waits in a row that were longer than that, until some short ones: on a link
                                           that is always slow (delay Off) the game must not run in slow motion */
#define RESEND_MS 5u                    /* PPSSPP: while waiting, the latest datagram again after so long (a PSP: 15) */
#define SPIN_COUNT ((void)0)
#define T_CALM   1                      /* long_waits() */
#define T_SECOND 1                      /* PPSSPP: every frame's datagram once more after the drawing */
#endif

extern u32  GAME_net_time_ms(void);                 /* 0x000f25d0 */
extern void GAME_net_pdp_send(void);                /* 0x0005561c (sock, data, len, mac*, port in t0) */
extern void GAME_net_pdp_recv(void);                /* 0x00055570 (sock, buf, len, mac* out, port* out in t0) */
extern u8   GAME_net_peer_addr[];                   /* 0x003acbb0: the peer's MAC (6) and port (u16 at +6) */
extern volatile u32 GAME_adhoc_state;               /* 0x0025b1a0: 3 = connected */
void net_delay_push_remote(const u8 *pkt, u32 meta);  /* net_delay.c */
void net_delay_arrive(u32 frame, u32 late);           /* net_delay.c: ms from the frame's start there to its arrival here (mod 65536) */
u32  net_delay_blocks_out(u8 *o);                      /* net_delay.c: this console's last measurements, bytes written */
void net_delay_blocks_in(const u8 *p, u32 n);
void net_delay_link_lost(void);
u32  net_delay_period(void);                          /* this console's frame time without waits, 1/3 ms */
extern int GAMES_devctl(void);                       /* 0x00218928 sceIoDevctl(dev, cmd, in, inlen, out, outlen) */
int  net_delay_window(u32 *stalls, u32 *depth, u32 *wait);   /* net_delay.c: this console's last window */

#define MQ 8
/* all state in one structure (one base address: the blob relocator wants few distinct lui/lo groups) */
static struct ns {
    u8  txh[HIST][PKT], rxh[HIST][PKT], zero[PKT], dg[MAXDG], rb[RXDG], txm[HIST];
    u32 tx_next, peer_ack, rx_next;              /* frames sent / confirmed by the peer / received in order */
    u32 echo_at, last_send;
    int peer_epoch_set, min_set, seen_any, sock, live, have_echo;
    int srtt8, rttvar4, rtt_n;                   /* round trip (ms x 8, deviation ms x 4), as TCP does (diagnostics) */
    int peer_win; u8 peer_stalls, peer_depth, peer_wait;   /* the other console's last window (Auto input delay) */
    u16 my_epoch, peer_epoch, min_epoch, seen_max, echo_t;
    u32 looked, peer_per, tx_at, turns, turn_frame, slow, pc, second;

} S = { .sock = -1 };
static struct { u8 mq[MQ][MQDG], mq_mac[MQ][8]; u32 mq_len[MQ], mq_port[MQ], mq_n, mq_r; } Q;   /* the manager's datagrams, read while spinning */

/* diagnostics (read by the test harness): sent, received, frames in, old epoch, bad, resent, largest datagram,
 * round trip ms, deviation ms; frame pacing, counted per co-op frame here: frames, gaps over 25 ms (a missed 60 Hz
 * frame), over 50 ms, the longest gap, the lowest frame rate over any second (0xffffffff = none yet; the harness
 * resets these by writing 0 / 0xffffffff) */
enum { NS_SENT, NS_RECV, NS_FRAMES_IN, NS_OLD_EPOCH, NS_BAD, NS_RESENT, NS_BYTES_MAX, NS_RTT, NS_RTTVAR,
       NS_FRAMES, NS_GAP25, NS_GAP50, NS_GAP_MAX, NS_MIN_SEC, NS_N };
u32 ns_stat[NS_N] = { [NS_MIN_SEC] = 0xffffffffu };
static u32 pace_last, pace_sec_start, pace_sec_n;
static void pace(u32 now)                           /* once per co-op frame */
{
    u32 gap = now - pace_last;
    if (pace_last && gap < 5000) {
        ns_stat[NS_FRAMES]++;
        if (gap > 25) ns_stat[NS_GAP25]++;
        if (gap > 50) ns_stat[NS_GAP50]++;
        if (gap > ns_stat[NS_GAP_MAX]) ns_stat[NS_GAP_MAX] = gap;
        pace_sec_n++;
        if (now - pace_sec_start >= 1000) {
            u32 fps = pace_sec_n * 1000 / (now - pace_sec_start);   /* a window stretched by a long gap counts as slow */
            if (fps < ns_stat[NS_MIN_SEC]) ns_stat[NS_MIN_SEC] = fps;
            pace_sec_start = now; pace_sec_n = 0;
        }
    } else { pace_sec_start = now; pace_sec_n = 0; }
    pace_last = now;
}

static u32 rd32(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
static u16 rd16(const u8 *p) { return (u16)(p[0] | p[1] << 8); }
static void wr32(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }
static void wr16(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }

static void clear_session(void)                     /* one level's stream (frame numbers, history) */
{
    S.tx_next = S.peer_ack = S.rx_next = 0; S.peer_epoch_set = 0; S.peer_win = 0;
}

static void check_live(void)                        /* outside a connection: forget everything */
{
    if (GAME_adhoc_state == 3) { if (!S.live) { S.live = 1; S.my_epoch = (u16)GAME_net_time_ms(); } return; }
    if (!S.live) return;
    S.live = 0; clear_session(); net_delay_link_lost(); Q.mq_n = Q.mq_r = 0; S.min_set = S.seen_any = 0; S.sock = -1; S.have_echo = 0; S.srtt8 = S.rttvar4 = S.rtt_n = 0;
}

void net_stream_poll(void) { check_live(); }         /* every network update (net_fix.c): the end of a connection is seen also when the
                                                       socket is closed before ad hoc is, as when a player leaves through the menu */

int net_stream_ppsspp(void);

void net_stream_reset(void)                         /* from net_delay_reset (RESET Network) */
{
    clear_session();
    S.my_epoch++;
    S.min_set = S.seen_any; S.min_epoch = (u16)(S.seen_max + 1);   /* the peer has not sent anything newer yet (barriers) */
}

/* the bytes of cur that differ from base: tokens [same count][new count][new bytes], covering PKT bytes.
 * A single equal byte after a change stays inside the literal, so a token never costs more than it covers but for the 2 bytes
 * of the first one: ENC_MAX. */
__attribute__((noinline)) static int encode(u8 *o, int cap, const u8 *cur, const u8 *base)
{
    int i = 0, n = 0;
    while (i < PKT) {
        int z = 0, s, l;
        while (i < PKT && cur[i] == base[i]) { z++; i++; }
        s = i;
        while (i < PKT && (cur[i] != base[i] || i + 1 == PKT || cur[i + 1] != base[i + 1])) i++;
        l = i - s;
        if (n + 2 + l > cap) return -1;
        o[n++] = (u8)z; o[n++] = (u8)l; memcpy(o + n, cur + s, l); n += l;
    }
    return n;
}

/* returns the bytes read, -1 if malformed; out may be 0 (skip) */
__attribute__((noinline)) static int decode(const u8 *p, int len, u8 *out, const u8 *base)
{
    int i = 0, n = 0;
    while (i < PKT) {
        int z, l;
        if (n + 2 > len) return -1;
        z = p[n]; l = p[n + 1]; n += 2;
        if (i + z + l > PKT || n + l > len) return -1;
        if (out) { memcpy(out + i, base + i, z); memcpy(out + i + z, p + n, l); }
        i += z + l; n += l;
    }
    return n;
}

/* the frames from `first` on, as many as fit; returns the first one that did not */
__attribute__((noinline)) static u32 send_from(u32 first)
{
    bh_args a = BH_ARGS0; bh_ret r;
    u32 k, now = GAME_net_time_ms(); int pos = HDR, cnt = 0;
    for (k = first; k < S.tx_next && cnt < 255; k++) {
        const u8 *base = k ? S.txh[(k - 1) & (HIST - 1)] : S.zero;
        int n;
#ifdef NET_TRACE
        static u8 other[PKT];
        if (net_tune[6]) { for (n = 0; n < PKT; n++) other[n] = (u8)~S.txh[k & (HIST - 1)][n]; base = other; }   /* (all literal: read without a base) */
#endif
        n = pos + 1 + 2 <= MAXDG - TRAILER ? encode(S.dg + pos + 1, MAXDG - TRAILER - pos - 1, S.txh[k & (HIST - 1)], base) : -1;
        if (n < 0) break;
        S.dg[pos] = S.txm[k & (HIST - 1)]; pos += 1 + n; cnt++;
    }
    wr32(S.dg, MAGIC); wr16(S.dg + 4, S.my_epoch); S.dg[6] = (u8)cnt; S.dg[7] = (u8)S.have_echo;
    wr32(S.dg + 8, first); wr32(S.dg + 12, S.rx_next);
    wr16(S.dg + 16, now); wr16(S.dg + 18, S.echo_t); wr16(S.dg + 20, now - S.echo_at);
    {   u32 st, dp, wt, age;                            /* this console's last window: stalls, depth, average wait ms */
        if (net_delay_window(&st, &dp, &wt)) {          /* (0xff = none yet) */
            S.dg[22] = (u8)(st > 254 ? 254 : st); S.dg[23] = (u8)(dp > 254 ? 254 : dp); S.dg[24] = (u8)(wt > 255 ? 255 : wt);
        } else S.dg[22] = S.dg[23] = S.dg[24] = 0xff;
        age = now - S.tx_at + (S.tx_next - k) * net_delay_period() / 3;   /* the newest frame's age (in here: a frame time earlier for */
        S.dg[25] = (u8)(age > 254 ? 255 : age + 1); S.dg[27] = (u8)(net_delay_period() / 2);   /* each left out); not 0: this build measures arrivals */
        S.dg[26] = (u8)net_delay_blocks_out(S.dg + pos); pos += S.dg[26]; }
    if ((u32)pos > ns_stat[NS_BYTES_MAX]) ns_stat[NS_BYTES_MAX] = pos;
    a.i[0] = (u32)S.sock; a.i[1] = (u32)S.dg; a.i[2] = (u32)pos; a.i[3] = (u32)GAME_net_peer_addr; a.i[4] = rd16(GAME_net_peer_addr + 6);
    bh_call((void *)GAME_net_pdp_send, &a, &r);
    S.last_send = now; ns_stat[NS_SENT]++;
    return k;
}

__attribute__((noinline)) static void send_dg(void)
{
    u32 first = S.peer_ack, n;
    if (S.sock < 0 || S.tx_next == 0) return;
    if (S.tx_next - first > HIST - 1) first = S.tx_next - (HIST - 1);
    for (n = 0; n < MORE; n++) if ((first = send_from(first)) >= S.tx_next) break;
}

/* net_delay_tx: this frame's packet (after the game built it in 0x2c9c48) with net_delay's meta byte */
void net_stream_send_frame(const u8 *pkt, u32 meta)
{
    check_live();
    pace(GAME_net_time_ms());
    memcpy(S.txh[S.tx_next & (HIST - 1)], pkt, PKT); S.txm[S.tx_next & (HIST - 1)] = (u8)meta; S.tx_next++;
    S.tx_at = GAME_net_time_ms(); S.second = 1;
    send_dg();
}

/* Every wait is long (net_stream_spin): a slow link without a delay for it.  There nothing is gained by looking more often, and more datagrams can hold
 * each other up (PPSSPP's relay is a TCP connection: one that is late holds all behind it), so all is as it was in 0.7.3 and on a PSP.
 * With looks and the extra datagrams the buttons were 1 to 2 ms slower at 35 and 60 ms one way. */
static int long_waits(void) { return S.slow >= 4 && T_CALM; }

/* net_sleep_watch (the game is waiting for the other console): repeat the latest datagram every RESEND_MS */
void net_stream_idle(void)
{
    if (S.tx_next && S.sock >= 0 && GAME_net_time_ms() - S.last_send >= (net_stream_ppsspp() && !long_waits() ? RESEND_MS : 15)) { ns_stat[NS_RESENT]++; send_dg(); }
}

__attribute__((noinline)) static void rtt_sample(int m)
{
    if (m < 0 || m > 3000) return;
    if (!S.rtt_n) { S.srtt8 = m << 3; S.rttvar4 = m << 1; }
    else {
        int e = m - (S.srtt8 >> 3);
        S.srtt8 += e;
        S.rttvar4 += (e < 0 ? -e : e) - (S.rttvar4 >> 2);
    }
    S.rtt_n++; ns_stat[NS_RTT] = S.srtt8 >> 3; ns_stat[NS_RTTVAR] = S.rttvar4 >> 2;
}

u32 net_stream_rtt(void) { return S.rtt_n < 30 ? 9999u : (u32)(S.srtt8 >> 3); }

int net_stream_peer_window(u32 *stalls, u32 *depth, u32 *wait)
{
    if (!S.peer_win) return 0;
    *stalls = S.peer_stalls; *depth = S.peer_depth; *wait = S.peer_wait; return 1;
}

__attribute__((noinline)) static void process(const u8 *d, int len)
{
    u32 now = GAME_net_time_ms(), first, a, k; u16 e = rd16(d + 4); int cnt = d[6], pos = HDR, i;
    if (!S.seen_any || (short)(e - S.seen_max) > 0) S.seen_max = e;
    S.seen_any = 1;
    if (!S.peer_epoch_set) {
        /* older than expected: a datagram from before the reset (the epoch just below), unless it is far off and starts
         * at frame 0: then the peer re-joined ad hoc and seeded a new epoch from its clock */
        short off = (short)(e - S.min_epoch);
        if (S.min_set && off < 0 && (off > -64 || rd32(d + 8) != 0)) { ns_stat[NS_OLD_EPOCH]++; return; }
        S.peer_epoch = e; S.peer_epoch_set = 1;
    } else if (e != S.peer_epoch) {
        if ((short)(e - S.peer_epoch) > 0 && S.rx_next == 0) S.peer_epoch = e;   /* a newer epoch before any frame of ours */
        else { ns_stat[NS_OLD_EPOCH]++; return; }
    }
    ns_stat[NS_RECV]++;
    a = rd32(d + 12);
    if (a > S.peer_ack && a <= S.tx_next) S.peer_ack = a;
    if (d[7]) rtt_sample((u16)((u16)now - rd16(d + 18)) - rd16(d + 20));
    S.echo_t = rd16(d + 16); S.echo_at = now; S.have_echo = 1;
    if (d[22] != 0xff) { S.peer_stalls = d[22]; S.peer_depth = d[23]; S.peer_wait = d[24]; S.peer_win = 1; }
    first = rd32(d + 8);
    if (d[25]) S.peer_per = d[27] * 2;
    if (d[25] && d[26] && d[26] <= len - HDR) net_delay_blocks_in(d + len - d[26], d[26]);
    if (first > S.rx_next || S.rx_next - first > HIST - 1) { ns_stat[NS_BAD]++; return; }   /* no base to decode against */
    for (i = 0, k = first; i < cnt; i++, k++) {
        const u8 *base = k ? S.rxh[(k - 1) & (HIST - 1)] : S.zero;
        u8 meta; int n;
        if (pos >= len) { ns_stat[NS_BAD]++; return; }
        meta = d[pos++];
        n = decode(d + pos, len - pos, k == S.rx_next ? S.rxh[k & (HIST - 1)] : 0, base);
        if (n < 0) { ns_stat[NS_BAD]++; return; }
        pos += n;
        if (k == S.rx_next) {
            if (d[25] && S.tx_next && k >= 8 && now - S.looked <= 50 + net_delay_period() / 3) {   /* (not when this console itself stood still) */
                /* its start there: the newest frame's, a 60 Hz frame earlier for each before it */
                u32 j = first + cnt - 1 - k, at = now - S.looked <= 20 ? S.looked : now;
                /* it came at some time since the last look at the socket; when it was waited for, that is a moment ago */
                net_delay_arrive(k, (u16)(at - rd16(d + 16) + (d[25] - 1) + (j * (d[27] ? d[27] * 2 : 50) + 1) / 3));
            }
            net_delay_push_remote(S.rxh[k & (HIST - 1)], meta); S.rx_next++; ns_stat[NS_FRAMES_IN]++; }
    }
}

__attribute__((noinline)) static int same_mac(const u8 *m) { int i; for (i = 0; i < 6; i++) if (m[i] != GAME_net_peer_addr[i]) return 0; return 1; }

/* wrap 0x000eee08 (pre, original skipped): the manager's receive call 0x55570(S.sock, buf, 0xff, mac*, port*).
 * Reads datagrams until one is not ours and gives that one to the manager, as the original call would have. */
void net_recv_pre(u32 *regs)
{
    int i;
    check_live();
    S.sock = (int)regs[4];
    regs[67] = 1;
    if (Q.mq_n) {                                       /* read while spinning: in their order, before anything newer */
        u32 q = Q.mq_r, m = Q.mq_len[q] < regs[6] ? Q.mq_len[q] : regs[6];
        memcpy((void *)regs[5], Q.mq[q], m); memcpy((void *)regs[7], Q.mq_mac[q], 6);
        *(u16 *)regs[8] = (u16)Q.mq_port[q];
        Q.mq_r = (q + 1) % MQ; Q.mq_n--; regs[2] = m; return;
    }
    for (i = 0; i < 32; i++) {
        bh_args a = BH_ARGS0; bh_ret r; int n;
        a.i[0] = regs[4]; a.i[1] = (u32)S.rb; a.i[2] = sizeof S.rb; a.i[3] = regs[7]; a.i[4] = regs[8];
        bh_call((void *)GAME_net_pdp_recv, &a, &r);
        n = (int)r.v0;
        if (n >= 24 && (rd32(S.rb) & 0x00ffffffu) == (MAGIC & 0x00ffffffu)) {   /* ours ("LSN" + version): never
                                                    reaches the manager; another version's is dropped */
            if (rd32(S.rb) != MAGIC || n < HDR) continue;
            if (S.live && same_mac((const u8 *)regs[7])) process(S.rb, n);
            continue;
        }
        if (n > 0) {
            u32 m = (u32)n < regs[6] ? (u32)n : regs[6];
            memcpy((void *)regs[5], S.rb, m); regs[2] = m;
            return;
        }
        S.looked = GAME_net_time_ms();
        regs[2] = r.v0;
        return;
    }
    regs[2] = 0x80000001u;                              /* "nothing to read" for the manager this time */
}

/* the socket once: 1 = something was there.  Ours is taken in, the manager's waits in Q.mq for its own receive loop */
__attribute__((noinline)) static int poll_once(void)
{
    static u8 mac[8]; static u32 port;
    bh_args a = BH_ARGS0; bh_ret r; int n;
    a.i[0] = (u32)S.sock; a.i[1] = (u32)S.rb; a.i[2] = sizeof S.rb; a.i[3] = (u32)mac; a.i[4] = (u32)&port;
    bh_call((void *)GAME_net_pdp_recv, &a, &r);
    n = (int)r.v0;
    if (n <= 0) return 0;
    if (n >= 24 && (rd32(S.rb) & 0x00ffffffu) == (MAGIC & 0x00ffffffu)) {
        if (rd32(S.rb) == MAGIC && n >= HDR && same_mac(mac)) process(S.rb, n);
    } else {
        u32 q = (Q.mq_r + Q.mq_n) % MQ;
        if (n > MQDG) n = MQDG;
        memcpy(Q.mq[q], S.rb, n); memcpy(Q.mq_mac[q], mac, 6); Q.mq_len[q] = (u32)n; Q.mq_port[q] = port & 0xffff; Q.mq_n++;
    }
    return 1;
}

u32 net_stream_peer_period(void) { return S.peer_per; }

int net_stream_ppsspp(void)
{
    if (!S.pc) {
        bh_args a = BH_ARGS0; bh_ret r;
        a.i[0] = (u32)"kemulator:"; a.i[1] = 3;             /* EMULATOR_DEVCTL__IS_EMULATOR */
        bh_call((void *)GAMES_devctl, &a, &r);
        S.pc = r.v0 == 0 ? 1 : 2;
    }
    return S.pc == 1 && T_POLLS > 0;
}

/* the main loop waits for the other console's packet: look at the socket at once and often.
 * In PPSSPP a thread delay of 5 us costs the game 0.2 ms of its time and the PC almost none. So the game's clock ran ahead of the real
 * one while it waited, until PPSSPP held it at the next picture but one: a wait of 1 ms could cost a whole picture. Reading the socket
 * costs the PC time and the game little, so the two clocks stay together and only the wait itself is lost.
 * 1 = the packet is here: go on without the delay. */
int net_stream_spin(void)
{
    u32 i, n, tight, have = S.rx_next;
    SPIN_COUNT;
    if (!S.live || S.sock < 0 || !T_POLLS || !net_stream_ppsspp()) return 0;
    if (S.turn_frame != S.tx_next) {                    /* a new frame's wait: was the last one long? */
        if (S.turns > T_LONG + 10) S.slow = S.slow > 5 ? 8 : S.slow + 3; else if (S.slow) S.slow--;
        S.turn_frame = S.tx_next; S.turns = 0;
    }
    tight = S.slow < 4 && S.turns < T_LONG; n = tight ? T_POLLS : long_waits() ? 0 : T_LOOSE;
    S.turns += tight ? 3 : 2;                           /* 1/8 ms of the PC's time (net_wait_clock.py) */
    for (i = 0; i < n && Q.mq_n < MQ; i++)
        if (poll_once() && S.rx_next != have) return 1;
    if (n) S.looked = GAME_net_time_ms();
    return 0;
}

/* wrap 0x000f67c4 (pre): the frame is simulated and drawn. Its datagram once more: a lost one is covered some ms later, not only
 * with the next frame; and a look at the socket, so arrivals are timed twice per frame */
void net_stream_late(u32 *regs)
{
    int i;
    (void)regs;
    if (!S.live || S.sock < 0 || !S.second) return;
    S.second = 0;
    for (i = 0; i < 4 && Q.mq_n < MQ && poll_once(); i++) ;
    S.looked = GAME_net_time_ms();
    if (T_SECOND && !long_waits() && net_stream_ppsspp()) send_dg();     /* (what 60 more sends a second cost a PSP is not known) */
}

/* net_stream.c - co-op input stream for LEGO Star Wars II PSP (ULUS10155), built only with -DNET_STREAM (build_lsw1.sh).
 *
 * Stock co-op sends each frame's input packet (0xd8 bytes, built in 0x2c9c48 by 0x2077e4) through the network
 * manager's reliable channel: sequence numbers, acks, a resend after 100 ms (net_patch.py N2) and in-order delivery.
 * In lockstep one lost datagram then stalls both consoles until the resend, and every later packet waits behind it.
 *
 * Here the frame packets leave the reliable channel (net_stream.py turns the manager send in 0x2077e4, the jalr at
 * 0x207914, into a nop) and travel in our own datagrams on the same PDP socket and peer port:
 *  - every datagram carries ALL of this console's frame packets the peer has not confirmed yet (oldest first, as
 *    many as fit in 0x100 bytes), so a lost datagram is covered by the next one, one frame later, with no resend;
 *  - each packet is sent as the bytes that differ from the previous frame's packet (lossless; the pad record
 *    changes little from frame to frame), typically a few bytes instead of 0xd8;
 *  - each datagram carries the peer's next expected frame (the ack), a send time and an echo of the peer's last
 *    send time, from which the round trip time is measured (diagnostics), and this console's last 60-frame
 *    window of waits and queue depth (for the Auto input delay, net_delay.c);
 *  - while the game waits for the other console (main-loop sleep, net_fix.c net_sleep_watch) the latest datagram
 *    is sent again every 15 ms, so two consoles waiting on each other's lost datagram never deadlock.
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
#define MAXDG  0x100                    /* datagram size cap (the game's own are <= 0xff) */
#define HDR    28
#define MAGIC  0x324e534cu              /* "LSN2" (28-byte header) */
#define RESEND_MS 15

extern u32  GAME_net_time_ms(void);                 /* 0x000f25d0 */
extern void GAME_net_pdp_send(void);                /* 0x0005561c (sock, data, len, mac*, port in t0) */
extern void GAME_net_pdp_recv(void);                /* 0x00055570 (sock, buf, len, mac* out, port* out in t0) */
extern u8   GAME_net_peer_addr[];                   /* 0x003acbb0: the peer's MAC (6) and port (u16 at +6) */
extern volatile u32 GAME_adhoc_state;               /* 0x0025b1a0: 3 = connected */
void net_delay_push_remote(const u8 *pkt, u32 meta);  /* net_delay.c */
int  net_delay_window(u32 *stalls, u32 *depth, u32 *wait);   /* net_delay.c: this console's last window */

/* all state in one structure (one base address: the blob relocator wants few distinct lui/lo groups) */
static struct ns {
    u8  txh[HIST][PKT], rxh[HIST][PKT], zero[PKT], dg[MAXDG], rb[0x200], txm[HIST];
    u32 tx_next, peer_ack, rx_next;              /* frames sent / confirmed by the peer / received in order */
    u32 echo_at, last_send;
    int peer_epoch_set, min_set, seen_any, sock, live, have_echo;
    int srtt8, rttvar4, rtt_n;                   /* round trip (ms x 8, deviation ms x 4), as TCP does (diagnostics) */
    int peer_win; u8 peer_stalls, peer_depth, peer_wait;   /* the other console's last window (Auto input delay) */
    u16 my_epoch, peer_epoch, min_epoch, seen_max, echo_t;
} S = { .sock = -1 };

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
    S.live = 0; clear_session(); S.min_set = S.seen_any = 0; S.sock = -1; S.have_echo = 0; S.srtt8 = S.rttvar4 = S.rtt_n = 0;
}

void net_stream_reset(void)                         /* from net_delay_reset (RESET Network) */
{
    clear_session();
    S.my_epoch++;
    S.min_set = S.seen_any; S.min_epoch = (u16)(S.seen_max + 1);   /* the peer has not sent anything newer yet (barriers) */
}

/* the bytes of cur that differ from base: tokens [same count][new count][new bytes], covering PKT bytes.
 * A single equal byte between changes stays inside the literal, so a token never costs more than it covers. */
__attribute__((noinline)) static int encode(u8 *o, int cap, const u8 *cur, const u8 *base)
{
    int i = 0, n = 0;
    while (i < PKT) {
        int z = 0, s, l;
        while (i < PKT && cur[i] == base[i]) { z++; i++; }
        s = i;
        while (i < PKT && (cur[i] != base[i] || (i + 1 < PKT && cur[i + 1] != base[i + 1]))) i++;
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

__attribute__((noinline)) static void send_dg(void)
{
    bh_args a = BH_ARGS0; bh_ret r;
    u32 k, first, now = GAME_net_time_ms(); int pos = HDR, cnt = 0;
    if (S.sock < 0 || S.tx_next == 0) return;
    first = S.peer_ack;
    if (S.tx_next - first > HIST - 1) first = S.tx_next - (HIST - 1);
    for (k = first; k < S.tx_next && cnt < 255; k++) {
        const u8 *base = k ? S.txh[(k - 1) & (HIST - 1)] : S.zero;
        int n;
        if (pos + 1 >= MAXDG) break;
        n = encode(S.dg + pos + 1, MAXDG - pos - 1, S.txh[k & (HIST - 1)], base);
        if (n < 0) break;
        S.dg[pos] = S.txm[k & (HIST - 1)]; pos += 1 + n; cnt++;
    }
    wr32(S.dg, MAGIC); wr16(S.dg + 4, S.my_epoch); S.dg[6] = (u8)cnt; S.dg[7] = (u8)S.have_echo;
    wr32(S.dg + 8, first); wr32(S.dg + 12, S.rx_next);
    wr16(S.dg + 16, now); wr16(S.dg + 18, S.echo_t); wr16(S.dg + 20, now - S.echo_at);
    {   u32 st, dp, wt;                                 /* this console's last window: stalls, depth, average wait ms */
        if (net_delay_window(&st, &dp, &wt)) {          /* (0xff = none yet) */
            S.dg[22] = (u8)(st > 254 ? 254 : st); S.dg[23] = (u8)(dp > 254 ? 254 : dp); S.dg[24] = (u8)(wt > 255 ? 255 : wt);
        } else S.dg[22] = S.dg[23] = S.dg[24] = 0xff;
        S.dg[25] = S.dg[26] = S.dg[27] = 0; }
    if ((u32)pos > ns_stat[NS_BYTES_MAX]) ns_stat[NS_BYTES_MAX] = pos;
    a.i[0] = (u32)S.sock; a.i[1] = (u32)S.dg; a.i[2] = (u32)pos; a.i[3] = (u32)GAME_net_peer_addr; a.i[4] = rd16(GAME_net_peer_addr + 6);
    bh_call((void *)GAME_net_pdp_send, &a, &r);
    S.last_send = now; ns_stat[NS_SENT]++;
}

/* net_delay_tx: this frame's packet (after the game built it in 0x2c9c48) with net_delay's meta byte */
void net_stream_send_frame(const u8 *pkt, u32 meta)
{
    check_live();
    pace(GAME_net_time_ms());
    memcpy(S.txh[S.tx_next & (HIST - 1)], pkt, PKT); S.txm[S.tx_next & (HIST - 1)] = (u8)meta; S.tx_next++;
    send_dg();
}

/* net_sleep_watch (the game is waiting for the other console): repeat the latest datagram every RESEND_MS */
void net_stream_idle(void)
{
    if (S.tx_next && S.sock >= 0 && GAME_net_time_ms() - S.last_send >= RESEND_MS) { ns_stat[NS_RESENT]++; send_dg(); }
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
    if (first > S.rx_next || S.rx_next - first > HIST - 1) { ns_stat[NS_BAD]++; return; }   /* no base to decode against */
    for (i = 0, k = first; i < cnt; i++, k++) {
        const u8 *base = k ? S.rxh[(k - 1) & (HIST - 1)] : S.zero;
        u8 meta; int n;
        if (pos >= len) { ns_stat[NS_BAD]++; return; }
        meta = d[pos++];
        n = decode(d + pos, len - pos, k == S.rx_next ? S.rxh[k & (HIST - 1)] : 0, base);
        if (n < 0) { ns_stat[NS_BAD]++; return; }
        pos += n;
        if (k == S.rx_next) { net_delay_push_remote(S.rxh[k & (HIST - 1)], meta); S.rx_next++; ns_stat[NS_FRAMES_IN]++; }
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
        regs[2] = r.v0;
        return;
    }
    regs[2] = 0x80000001u;                              /* "nothing to read" for the manager this time */
}

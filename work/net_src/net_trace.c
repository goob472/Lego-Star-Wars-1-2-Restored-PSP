/* net_trace.c - TEST ONLY (built with -DNET_TRACE, NET_TRACE=1 sh work/lsw1_levels/build_lsw1.sh; never in a release).
 * One record per co-op frame, called from net_delay.c: when this console's packet left, when the other console's packet of
 * that frame was there, the input delay, the packets still queued, and a check value of the simulation's state at the
 * start of the frame (both players' places and the random state), so the two consoles can be compared frame by frame.
 * net_bench.py reads the ring. */
#ifdef NET_TRACE
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
extern void GAME_sys_time(void *clock);                             /* 0x00218758 sceKernelGetSystemTime */
extern void GAME_sys_time2usec(const void *clock, u32 *s, u32 *us); /* 0x00218838 sceKernelSysClock2USec */
extern volatile u32 GAME_rand_state;                                /* 0x0025c2d8 */
extern u32 *GAMET_players;                                          /* 0x0025c558 players, 0xf68 each, place at +0x6c */
#define TN 4096
struct net_trace { u32 frame, tx_us, go_us; u16 hash; u8 delay, depth; };
struct net_trace net_trace_rec[TN];
u32 net_trace_n, net_trace_session;

static u32 now_us(void) { u32 c[2], s, u; GAME_sys_time(c); GAME_sys_time2usec(c, &s, &u); return s * 1000000u + u; }

void net_trace_tx(u32 frame, u32 delay)
{
    struct net_trace *t = &net_trace_rec[net_trace_n & (TN - 1)]; u32 h = GAME_rand_state, i, k;
    if (GAMET_players) for (i = 0; i < 2; i++) for (k = 0; k < 3; k++) h = h * 16777619u ^ GAMET_players[(i * 0xf68 + 0x6c) / 4 + k];
    t->frame = frame; t->hash = (u16)(h ^ h >> 16); t->delay = (u8)delay; t->go_us = 0; t->depth = 0;
    t->tx_us = now_us();
    net_trace_n++;
}

void net_trace_go(u32 depth)
{
    struct net_trace *t = &net_trace_rec[(net_trace_n - 1) & (TN - 1)];
    if (net_trace_n && !t->go_us) { t->go_us = now_us(); t->depth = (u8)depth; }
}

void net_trace_reset(void) { net_trace_session++; }
#endif

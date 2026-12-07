/* net_smooth.c - co-op smoothing that adds no input delay.  Active only while the "Co-op Input Delay" setting is on
 * (net_delay_enabled(); both consoles have the same setting).  net_smooth_enable = 0 turns both off (test harness).
 *  - net_dup_send_pre  wrap 0x000ee414 (NetBuffer::Send -> PdpSend wrapper 0x5561c): every datagram is sent twice.
 *    The reliable layer drops the duplicate by sequence number (and acks it), so a single lost packet no longer
 *    stalls both consoles for the 100 ms resend.
 *  - net_dt_smooth_pre wrap 0x000f6904 (jal 0x209030: this frame's dt goes into the frame packet): the host's frame
 *    time, which both consoles use, is smoothed (EMA 1/4; big jumps are followed at once) so uneven network waits do
 *    not turn into uneven movement steps.  Deterministic: both consoles use the host's (smoothed) value.
 *  Diagnostics (always counted, read by the test harness): net_frames, net_hitches (frames > 50 ms), net_frame_max_ms.
 */
#include "bh_abi.h"
typedef unsigned int u32;
extern void GAME_net_pdp_send(void);               /* 0x0005561c (sock, data, len, mac*, port in t0) */
extern u32  GAME_net_time_ms(void);
int net_delay_enabled(void);

u32 net_smooth_enable = 1, net_dup_count, net_frames, net_hitches, net_frame_max_ms;
static u32 last_ms;

void net_dup_send_pre(u32 *regs)
{
    bh_args a = BH_ARGS0; bh_ret r;
    if (!net_smooth_enable || !net_delay_enabled()) return;
    a.i[0] = regs[4]; a.i[1] = regs[5]; a.i[2] = regs[6]; a.i[3] = regs[7]; a.i[4] = regs[8];
    bh_call((void *)GAME_net_pdp_send, &a, &r);    /* first copy; the original call sends the second */
    net_dup_count++;
}

static float dt_avg;
void net_dt_smooth_pre(u32 *regs)
{
    u32 now = GAME_net_time_ms(), d = now - last_ms;
    float dt = BH_F(regs, 12);
    if (last_ms && d < 2000) { net_frames++; if (d > 50) net_hitches++; if (d > net_frame_max_ms) net_frame_max_ms = d; }
    last_ms = now;
    if (!net_smooth_enable || !net_delay_enabled()) { dt_avg = 0.0f; return; }
    if (!(dt > 0.0f) || dt > 0.2f) return;          /* leave odd values (pause, load) alone */
    if (dt_avg <= 0.0f || dt > dt_avg * 3.0f || dt < dt_avg * 0.33f) dt_avg = dt;   /* big change: follow at once */
    else dt_avg += (dt - dt_avg) * 0.25f;
    BH_F(regs, 12) = dt_avg;
}

"""net_stream.c's datagrams at their largest, without an emulator: the C file itself is compiled for this computer, its socket is a
list here and it plays both consoles (what it sends comes back to it as the other one's).

  python net_size_test.py [CC]        CC: a C compiler (default: cc, else zig cc)

1. encode/decode: every pattern of changed runs that can cost something, and random ones: never longer than ENC_MAX, read back exactly.
2. every frame with all bytes changed, and with every second, third .. byte: each arrives, unchanged and in order, also when
   datagrams are lost, and when 40 frames wait for a confirmation; no datagram is longer than MAXDG."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef memcpy
#define memcpy game_memcpy
#include "SRC"
void *game_memcpy(void *d, const void *s, unsigned n) { return memmove(d, s, n); }
#ifndef ENC_MAX                     /* the file as it was before issue #215 */
#define ENC_MAX (PKT + 3)
#endif
static unsigned clk = 1000; u32 GAME_net_time_ms(void) { return clk; }
void GAME_net_pdp_send(void) {} void GAME_net_pdp_recv(void) {} int GAMES_devctl(void) { return 0; }
u8 GAME_net_peer_addr[8]; volatile u32 GAME_adhoc_state = 3;
static u8 wire[4096][512]; static int wlen[4096]; static unsigned wn, longest;
/* the pointers do not fit into bh_args here: the datagram is always S.dg */
void bh_call(void *fn, const bh_args *a, bh_ret *r) {
    if (fn != (void *)GAME_net_pdp_send) { r->v0 = 0; return; }
    if (a->i[2] > MAXDG) { printf("datagram of %u bytes\n", a->i[2]); exit(1); }
    if (a->i[2] > longest) longest = a->i[2];
    memcpy(wire[wn], S.dg, a->i[2]); wlen[wn++] = (int)a->i[2]; }
static u8 sent[4096][PKT]; static unsigned got;
void net_delay_push_remote(const u8 *p, u32 meta) { if (memcmp(p, sent[got], PKT) || meta != (got & 15)) { printf("frame %u is wrong\n", got); exit(1); } got++; }
void net_delay_arrive(u32 f, u32 l) {} u32 net_delay_blocks_out(u8 *o) { memset(o, 0xaa, 12); return 12; } void net_delay_blocks_in(const u8 *p, u32 n) {}
void net_delay_link_lost(void) {} u32 net_delay_period(void) { return 50; } int net_delay_window(u32 *a, u32 *b, u32 *c) { return 0; }
static int worst; static void one(const u8 *cur, const u8 *base) {
    u8 o[PKT * 2 + 8], back[PKT]; int n = encode(o, sizeof o, cur, base);
    if (n > worst) worst = n;
    if (n > ENC_MAX || encode(o, ENC_MAX, cur, base) != n || decode(o, n, back, base) != n || memcmp(back, cur, PKT)) { printf("encoding of %d bytes\n", n); exit(1); } }
static void stream(int kind, int loss, int hold) {      /* hold: so many frames before the other one's first datagram arrives */
    unsigned f, i, end = 300; memset(&S, 0, sizeof S); S.sock = 1; S.live = 1; got = 0; wn = 0;
    for (f = 0; f < end || got < end; f++) {
        if (f > 60000) { printf("kind %d loss %d: only %u of %u frames arrive\n", kind, loss, got, end); exit(1); }
        clk += 17; if (S.tx_next < end && S.tx_next - S.peer_ack < 40) { u8 *p = sent[S.tx_next];
            for (i = 0; i < PKT; i++) p[i] = S.tx_next == 0 ? 255 : (u8)(sent[S.tx_next - 1][i] + (kind == 0 || (i % (kind + 1)) == 0 ? 1 + rand() % 255 : 0));
            net_stream_send_frame(p, S.tx_next & 15); }
        else net_stream_idle();
        if (f < (unsigned)hold) { wn = 0; continue; }
        for (i = 0; i < wn; i++) if (rand() % 100 >= loss) process(wire[i], wlen[i]);
        wn = 0; }
    printf("kind %d, %2d %% lost, %2d held back: %u frames arrived in %u steps, longest datagram %u of %u\n", kind, loss, hold, got, f, longest, MAXDG); }
int main(void) {
    static u8 a[PKT], b[PKT]; int i, j, k, n;
    for (i = 0; i < PKT; i++) for (j = i; j <= PKT; j++) for (k = 1; k < 6; k++) {   /* bytes i..j changed, or every k-th of them */
        memset(a, 0, PKT); memset(b, 0, PKT); for (n = i; n < j; n++) if (k == 1 || n % k) a[n] = 1; one(a, b);
        for (n = 0; n < PKT; n++) a[n] = !a[n]; one(a, b); }
    for (n = 0; n < 2000000; n++) { int p = 1 + rand() % 100; for (i = 0; i < PKT; i++) a[i] = rand() % 100 < p; one(a, b); }
    printf("longest encoding %d of %d allowed\n", worst, ENC_MAX); if (worst != ENC_MAX) return 1;
    for (k = 0; k < 5; k++) for (n = 0; n <= 30; n += 15) { stream(k, n, 0); stream(k, n, 40); }
    return 0; }
'''


def main():
    cc = sys.argv[1:] or ([shutil.which('cc')] if shutil.which('cc') else [shutil.which('zig'), 'cc'])
    src = os.environ.get('NET_STREAM_C', os.path.join(HERE, 'net_stream.c'))          # another version of the file: the test must fail for the old one
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, 't.c'); open(c, 'w').write(C.replace('SRC', src))
        subprocess.run([*cc, '-O1', '-w', '-DNET_STREAM', '-I', os.path.join(HERE, '..', '..', 'tools', 'rt'), '-o', os.path.join(d, 't'), c], check=True)
        r = subprocess.run([os.path.join(d, 't')]).returncode
    print('RESULT:', 'FAIL' if r else 'PASS'); return r


if __name__ == '__main__': sys.exit(main())

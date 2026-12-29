"""coop_sim_test.py [part ..]: two consoles in co-op without an emulator. net_delay.c and net_stream.c are compiled as they are, once for each
console; the game around them is a few lines here (the frame packet, the 3-slot ring, RESET Network, the Options menu), the link and both
consoles' 60 Hz pictures are simulated. Every packet both consoles play must be the same on the same frame, and no wait may last for ever.

  settings   every pair of Co-op Input Delay settings, changed in the pause menu by the host, the client, both or nobody
  links      60 links with jitter and loss, up to 110 ms one way, 4 levels each
  steady     2, 4 and 6 frames for 3 minutes on links from 1 to 100 ms: the delay stays, the queues hold it, lag and pictures a second
  psp        6 frames the way of a real PSP (no emulator there: no looks at the socket while waiting, no second datagram)
  again      a second game after the connection was lost in the middle of the first, or left: nothing of the first one is played in it
  bytes      what the option byte of older saves becomes, and the row the menu goes on to
SRC= another folder with net_delay.c and net_stream.c of the same interface, CC= the C compiler."""
import ctypes, itertools, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.environ.get('SRC', HERE)
F2, F4, F6 = 0x12, 0x14, 0x16; ALL = F2, F4, F6; FRAMES = lambda v: v - 16 if v in ALL else 2      # net_delay.c OPT_FRAMES, FRAMES_DEFAULT
CON = r'''
#include <string.h>
#undef memcpy
#define memcpy game_memcpy
#include "STREAM"
void *game_memcpy(void *d, const void *s, unsigned n) { return memmove(d, s, n); }
unsigned *clk; int clk_off, psp; void (*out)(const void *, int); int (*in)(void *);
u32 GAME_net_time_ms(void) { return *clk / 1000 + clk_off; }
void GAME_net_pdp_send(void) {} void GAME_net_pdp_recv(void) {} int GAMES_devctl(void) { return 0; }
u8 GAME_net_peer_addr[8]; volatile u32 GAME_adhoc_state = 3;
void bh_call(void *fn, const bh_args *a, bh_ret *r) {              /* (pointers do not fit into bh_args here: the buffers are always these) */
    if (fn == (void *)GAME_net_pdp_send) { out(S.dg, (int)a->i[2]); r->v0 = 0; } else if (fn == (void *)GAME_net_pdp_recv) r->v0 = (u32)in(S.rb); else r->v0 = (u32)psp; }
'''
GAME = r'''
#include <string.h>
#undef memcpy
#define memcpy game_memcpy
#include "DELAY"
u32 GAME_net_session[1024]; unsigned char GAME_net_ring[3 * PKT], GAME_net_local_pkt[PKT];
struct { u32 r, w; } ring;                                        /* the read index lies right before the write index: net_delay.c NET_RING_R */
void GAME_net_send_frame(void *s, void *pad) { GAME_net_local_pkt[0] = 0; memmove(GAME_net_local_pkt + 4, pad, PKT - 4); }
void GAME_net_consume(void *s, void *dst, u32 which) {
    if ((GAME_net_session[8] == 3) == (which == 0)) { memmove(dst, GAME_net_local_pkt + 4, PKT - 4); return; }
    memmove(dst, GAME_net_ring + ring.r * PKT + 4, PKT - 4); ring.r = (ring.r + 1) % 3; GAME_net_session[0x4c / 4]--; }
u32 GAME_net_pending(void *s) { return (int)GAME_net_session[0x4c / 4] > 0; }
void GAME_net_reset(void *s) { ring.r = ring.w = 0; GAME_net_session[0x4c / 4] = 0; }
volatile unsigned char GAME_opt_coop_delay, GAME_opt_coop_delay_edit;
static char row[64]; void GAME_menu_add_item(void *m, const char *t, u32 a) { strcpy(row, opt_label); } u32 GAME_menu_sfx(const char *n) { return 1; }
void GAME_opt_update(void *m) { if (((u32 *)m)[13] == 1 && ((u32 *)m)[26]) GAME_opt_coop_delay = GAME_opt_coop_delay_edit; }
char *GAME_strcpy(char *d, const char *s) { return strcpy(d, s); } void GAME_load_replay_chars(void) {}
extern volatile u32 GAME_adhoc_state; extern int poll_once_(void); extern void sock_(void); void net_stream_poll(void), net_stream_idle(void), net_stream_late(u32 *);
void c_init(int host, int opt) { char b[16]; sock_(); GAME_net_session[8] = host ? 3 : 4; GAME_opt_coop_delay = (u8)opt; net_lobby_name(b, ""); net_stream_poll(); }
int c_opt(void) { return GAME_opt_coop_delay; } void c_setopt(int v) { GAME_opt_coop_delay = (u8)v; } void c_transfer(int d) { net_opt_transfer(d); }
void c_reset(void) { net_delay_reset(GAME_net_session); } int c_delay(void) { return cur_delay(); } int c_queue(void) { return (int)rq_n; }
void c_lost(int gone) { GAME_adhoc_state = gone ? 0 : 3; net_stream_poll(); } int c_left(void) { u32 i; for (i = 0; i < 4 && !(i < 3 ? GAME_net_ring + i * PKT : GAME_net_local_pkt)[0xd0]; i++) ; return (int)(rq_n + lq_n + rq_started + lq_started + (i < 4)); } void c_error(int n) { static u8 pad[PKT]; u32 s = GAME_net_session[8]; GAME_net_session[8] = 5; memset(pad, 1, sizeof pad); while (n--) { net_delay_tx(GAME_net_session, pad); GAME_net_session[0x4c / 4]--; } GAME_net_session[8] = s; } int c_over(void) { return (int)net_delay_overflow; } void c_begin(void *pad) { net_delay_tx(GAME_net_session, pad); }
const char *c_menu(int to) { u32 m[64], i; memset(m, 0, sizeof m); GAME_opt_coop_delay_edit = GAME_opt_coop_delay;     /* pause > Options: our row until it says so, then Accept */
    for (i = 0; i < 3 && GAME_opt_coop_delay_edit != to; i++) { m[13] = 1; m[26] = 1; net_opt_update(m); }
    { u32 g[70]; memset(g, 0, sizeof g); net_opt_draw_pre(g); } m[13] = 2; m[26] = 1; net_opt_update(m); return row; }
int c_wait(void *p0, void *p1) { while (poll_once_()) ; net_stream_poll();
    if (net_delay_pending(GAME_net_session)) { net_delay_consume(GAME_net_session, p0, 0); net_delay_consume(GAME_net_session, p1, 1); return 1; } net_stream_idle(); return 0; }
void c_late(void) { net_stream_late(0); } void c_idle(void) { while (poll_once_()) ; net_stream_poll(); net_stream_idle(); }
'''
GLUE = '\nint poll_once_(void) { return poll_once(); } void sock_(void) { S.sock = 1; }\n'
DRV = r'''
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; enum { PAD = 0xd4, QL = 8192 };
typedef struct { void (*begin)(void *); int (*wait)(void *, void *); void (*late)(void), (*idle)(void); int (*delay)(void), (*queue)(void); void (*reset)(void); } con;
static con C[2]; unsigned us; static struct { unsigned at; int n; u8 d[512]; } q[2][QL]; static unsigned qh[2], qt[2], last[2];
int one_way = 5000, jitter, loss, order = 1; static u8 rec[2][4096][2][PAD];
void link_(int o, int j, int l, int ordered) { one_way = o; jitter = j; loss = l; order = ordered; }
static void snd(int c, const void *d, int n) { int o = !c; unsigned at = us + one_way + (jitter ? rand() % (2 * jitter) - jitter : 0), i;
    if (rand() % 1000 < loss) return; if (order && (int)(at - last[o]) < 0) at = last[o]; last[o] = at;
    for (i = qt[o]; i != qh[o] && (int)(q[o][(i - 1) % QL].at - at) > 0; i--) q[o][i % QL] = q[o][(i - 1) % QL];
    q[o][i % QL].at = at; q[o][i % QL].n = n; memcpy(q[o][i % QL].d, d, n); qt[o]++; }
void snd0(const void *d, int n) { snd(0, d, n); } void snd1(const void *d, int n) { snd(1, d, n); }
static int rcv(int c, void *b) { int n; if (qh[c] == qt[c] || (int)(q[c][qh[c] % QL].at - us) > 0) return -1; n = q[c][qh[c] % QL].n; memcpy(b, q[c][qh[c] % QL].d, n); qh[c]++; return n; }
int rcv0(void *b) { return rcv(0, b); } int rcv1(void *b) { return rcv(1, b); }
void con_(int i, con *c) { C[i] = *c; } void seed(int s) { srand(s); }
static int st[2]; static unsigned t0[2], tw[2], work_[2]; static long fr[2]; static unsigned nxt[2], start[2][4096], t_wait; static double lag; static long lags; static u8 pad[2][PAD];
double mean_lag(void) { double x = lags ? lag / lags / 1000 : 0; lag = 0; lags = 0; return x; } long frames(void) { return fr[0]; } unsigned now(void) { return us; }
void level(void) { int i; C[0].reset(); us += rand() % 30000; C[1].reset(); us += 40000; for (i = 0; i < 2; i++) { st[i] = 0; fr[i] = 0; nxt[i] = us + rand() % 16000; } }
void empty(void) { int i; for (i = 0; i < 2; i++) qh[i] = qt[i]; } void begin_(void) { int i; for (i = 0; i < 2; i++) { st[i] = 0; fr[i] = 0; nxt[i] = us + rand() % 16000; } lag = 0; lags = 0; }
/* both play for ms: 0 all right, 1 a wait of 3 s, 2 + n: frame n differs */
long play(int ms) { unsigned end = us + ms * 1000u; int i, c; t_wait = us;
    for (; (int)(end - us) > 0; us += 250) { if (us - t_wait > 3000000) return 1;
        for (c = 0; c < 2; c++) { if ((int)(us - nxt[c]) < 0) continue;
            if (st[c] == 0) { for (i = 0; i < 6; i++) pad[c][rand() % PAD] = (u8)rand(); start[c][fr[c] % 4096] = t0[c] = us; { long k = fr[c] - 1 - C[c].delay(); if (k > 0) { lag += us - start[c][k % 4096]; lags++; } } C[c].begin(pad[c]); st[c] = 1; }
            else if (st[c] == 1) { if (C[c].wait(rec[c][fr[c] % 4096][0], rec[c][fr[c] % 4096][1])) { st[c] = 2; tw[c] = us - t0[c]; work_[c] = 4000 + rand() % 1500; nxt[c] = us + work_[c]; t_wait = us;
                if (fr[!c] > fr[c] || (fr[!c] == fr[c] && st[!c] == 2)) if (memcmp(rec[0][fr[c] % 4096], rec[1][fr[c] % 4096], 2 * PAD)) return 2 + fr[c]; } }
            else { C[c].late(); fr[c]++; st[c] = 0; 
                /* the game's next picture: its clock runs about a tenth fast while it waits (net_wait_clock.py), and PPSSPP holds it there */
                nxt[c] = t0[c] + ((tw[c] / 10 * 11 + work_[c]) / 16667 + 1) * 16667; if ((int)(us - nxt[c]) > 0) nxt[c] = us; } } }
    return 0; }
'''
FAIL = []


def build(d):
    cc = [os.environ['CC']] if os.environ.get('CC') else [shutil.which('cc')] if shutil.which('cc') else [shutil.which('zig'), 'cc']; so = '.dll' if os.name == 'nt' else '.so'
    f = [*cc, '-O1', '-w', '-fPIC', '-shared', '-DNET_STREAM', '-DCOOP_ID="SIM"', '-I', os.path.join(HERE, '..', '..', 'tools', 'rt')] + (['-Wl,-undefined,dynamic_lookup'] if sys.platform == 'darwin' else [])
    w = os.path.join(d, 'ring.S' if sys.platform == 'darwin' else 'ring_.S'); u = '_' if sys.platform == 'darwin' else ''
    for n, t in (('s.c', CON.replace('STREAM', os.path.join(SRC, 'net_stream.c')) + GLUE), ('g.c', GAME.replace('DELAY', os.path.join(SRC, 'net_delay.c')).replace('struct { u32 r, w; } ring;', 'extern struct { u32 r, w; } ring;')), ('d.c', DRV),
                 (os.path.basename(w), '.data\n.p2align 3\n.globl {0}ring\n{0}ring: .long 0\n.globl {0}GAME_net_ring_w\n{0}GAME_net_ring_w: .long 0\n'.format(u))): open(os.path.join(d, n), 'w').write(t)
    for i in 'ab': subprocess.run([*f, '-o', os.path.join(d, i + so), os.path.join(d, 's.c'), os.path.join(d, 'g.c'), w], check=True)
    subprocess.run([*f, '-o', os.path.join(d, 'd' + so), os.path.join(d, 'd.c')], check=True); return so


class Pair:
    """two consoles that have just joined; each has its own copy of all variables"""
    n = 0
    def __init__(self, d, so, own, seed=1):
        Pair.n += 1; self.own = own; L = []
        for x in 'abd': p = os.path.join(d, '%s%d%s' % (x, Pair.n, so)); shutil.copyfile(os.path.join(d, x + so), p); L.append(ctypes.CDLL(p)); os.remove(p) if os.name != 'nt' else None
        self.c, self.d = L[:2], L[2]; self.d.mean_lag.restype = ctypes.c_double; self.d.play.restype = self.d.frames.restype = ctypes.c_long; self.d.now.restype = ctypes.c_uint
        P = ctypes.c_void_p; adr = lambda l, n: ctypes.cast(getattr(l, n), P).value; self.d.seed(seed)
        for i, l in enumerate(self.c):
            P.in_dll(l, 'clk').value = ctypes.addressof(ctypes.c_uint.in_dll(self.d, 'us')); ctypes.c_int.in_dll(l, 'clk_off').value = (5000, 91234)[i]
            P.in_dll(l, 'out').value = adr(self.d, 'snd%d' % i); P.in_dll(l, 'in').value = adr(self.d, 'rcv%d' % i); l.c_menu.restype = ctypes.c_char_p
            self.d.con_(i, (P * 7)(*[adr(l, 'c_' + n) for n in ('begin', 'wait', 'late', 'idle', 'delay', 'queue', 'reset')])); l.c_init(int(i == 0), own[i])
        for l in self.c: l.c_transfer(0)
        self.c[1].c_setopt(self.c[0].c_opt())                    # the host's save block goes to the client
        for l in self.c: l.c_transfer(1)
    def link(self, ow, jit=0, loss=0, ordered=1): self.d.link_(int(ow * 1000), int(jit * 1000), int(loss * 10), ordered)
    def delays(self): return [l.c_delay() for l in self.c]


def why(r): return 'same on every frame' if r == 0 else 'a wait that does not end' if r == 1 else 'DIFFERENT from frame %d' % (r - 2)


def check(ok, *a):
    if not ok: FAIL.append(a)
    print('ok   ' if ok else 'WRONG', *a, flush=True); return ok


def settings(mk):
    n = 0
    for own in itertools.product(ALL, repeat=2):
        res = []
        for who, to in [((), None)] + [(w, t) for w in ((0,), (1,), (0, 1)) for t in ALL]:
            for ow, jit in ((3, 1), (24, 5), (80, 10)):
                p = mk(own, n); p.link(ow, jit); n += 1; rows = {}
                for lv in range(3):
                    p.d.level(); start = p.delays(); r = p.d.play(5000); end = p.delays()
                    if r or not start == end == [FRAMES(own[0])] * 2: res.append((FRAMES(to) if to else '-', who, '%g ms' % ow, 'level %d' % lv, why(r), start, end)); break
                    if lv == 0:
                        for i in who: rows[i] = p.c[i].c_menu(to).decode()
                keeps = [p.c[i].c_opt() for i in (0, 1)]; want = [to if i in who else own[i] for i in (0, 1)]
                if keeps != want: res.append(('own setting', keeps, want))
                for i, t in rows.items():
                    if t != 'Co-op Input Delay: %d frames' % FRAMES(to) + (' (next game)' if to != own[0] else ''): res.append(('menu says', t))
        check(not res, 'host %d client %d frames: %d games, 3 levels each, the setting changed after the first' % (FRAMES(own[0]), FRAMES(own[1]), 30), *res[:3])


def links(mk):
    rnd = random.Random(5); res = []; over = 0
    for n in range(60):
        own = rnd.choice(ALL), rnd.choice(ALL); l = (rnd.uniform(0.5, 110), rnd.uniform(0, 15), rnd.choice((0, 0, 1, 5)), rnd.choice((0, 1))); p = mk(own, 100 + n)
        for lv in range(4):
            p.link(max(l[0], l[1]), *l[1:]); p.d.level(); r = p.d.play(8000); over += sum(c.c_over() for c in p.c)
            if r or p.delays() != [FRAMES(own[0])] * 2: res.append((own, l, lv, why(r), p.delays())); break
    check(not res and not over, '60 random links, 4 levels each: same packets on the same frames, no queue too short', *res[:3])


def steady(mk):
    for ow, jit in ((1, 0), (5, 2), (15, 4), (24, 5), (35, 8), (60, 12), (80, 12), (100, 12)):
        out = []
        for v in ALL:
            p = mk((v, v), 300 + ow); p.link(ow, jit); p.d.level(); r = p.d.play(5000); p.d.mean_lag(); f = p.d.frames(); d = set()
            for _ in range(36): r = r or p.d.play(5000); d |= set(p.delays())
            out.append((r, d == {FRAMES(v)}, sum(c.c_over() for c in p.c) == 0, round(p.d.mean_lag(), 1), round((p.d.frames() - f) / 180, 1)))
        check(all(x[0] == 0 and x[1] and x[2] for x in out), '%3d +- %2d ms, 3 minutes: %s' % (ow, jit, '; '.join('%d frames %s ms, %s pictures' % (FRAMES(v), x[3], x[4]) for v, x in zip(ALL, out))), *[(FRAMES(v), why(x[0])) for v, x in zip(ALL, out) if x[0]])


def psp(mk):
    for ow, jit, loss in ((1, 0, 0), (24, 5, 1), (60, 12, 0), (80, 12, 1)):
        p = mk((F6, F6), 40 + ow)
        for l in p.c: ctypes.c_int.in_dll(l, 'psp').value = 1; assert not l.net_stream_ppsspp()
        p.link(ow, jit, loss, 0); p.d.level(); r = p.d.play(5000); p.d.mean_lag(); f = p.d.frames(); r = r or p.d.play(60000)
        check(not r and p.delays() == [6, 6], 'as on a PSP, 6 frames, %d +- %d ms, %d %% lost, a minute: %s, %.0f ms, %.1f pictures' % (ow, jit, loss, why(r), p.d.mean_lag(), (p.d.frames() - f) / 60))


def again(mk):
    res = []; n = 0
    for own in itertools.product(ALL, repeat=2):
        for new in ALL:
            p = mk(own, 900 + n); n += 1; p.link(24, 5); p.d.level(); r = p.d.play(4000)
            for l in p.c: l.c_lost(1)
            if n % 2:                                                    # lost, not left: the error screen goes on building packets
                for l in p.c: l.c_error(20)
            now = (new, own[1])
            for i, l in enumerate(p.c): l.c_lost(0); l.c_init(int(i == 0), now[i])
            left = [l.c_left() for l in p.c]
            for l in p.c: l.c_transfer(0)
            p.c[1].c_setopt(p.c[0].c_opt())
            for l in p.c: l.c_transfer(1)
            p.d.empty(); p.d.begin_(); r = r or p.d.play(1500)           # the first frames come before the level change's RESET Network
            d = p.delays(); p.d.level(); r = r or p.d.play(3000)
            if r or left != [0, 0] or d != [FRAMES(new)] * 2 or p.delays() != d: res.append((own, new, why(r), left, d))
    check(not res, 'a second game after one that was left or lost, %d pairs of settings: its own delay from the first frame, nothing left over' % n, *res[:4])


def bytes_(mk):
    res = []
    for v in range(256):
        p = mk((v, F4), 1); p.link(3, 1); p.d.level(); r = p.d.play(300); want = FRAMES(v)
        if r or p.delays() != [want] * 2: res.append((hex(v), p.delays()))
    check(not res, 'the option byte: 0x12, 0x14 and 0x16 are 2, 4 and 6 frames, every other value is the default, 2', *res[:4])
    p = mk((0x80, 0x80), 1); rows = []
    for to in (F4, F6, F2): rows.append((p.c[0].c_menu(to).decode(), p.c[0].c_opt()))
    check([x[1] for x in rows] == [F4, F6, F2] and [x[0].split(': ')[1].split(' (')[0] for x in rows] == ['4 frames', '6 frames', '2 frames'], 'the row goes on from the default to 4, 6 and 2 frames', *rows)


def main():
    parts = dict(settings=settings, links=links, steady=steady, psp=psp, again=again, bytes=bytes_)
    with tempfile.TemporaryDirectory() as d:
        so = build(d); mk = lambda own, seed: Pair(d, so, own, seed)
        for n in sys.argv[1:] or parts: print('--', n); parts[n](mk)
    print('RESULT:', 'FAIL (%d)' % len(FAIL) if FAIL else 'PASS'); return 1 if FAIL else 0


if __name__ == '__main__': sys.exit(main())

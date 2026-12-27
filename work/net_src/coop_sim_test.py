"""coop_sim_test.py [part ..]: two consoles in co-op without an emulator. net_delay.c and net_stream.c are compiled as they are, once for each
console; the game around them is a few lines here (the frame packet, the 3-slot ring, RESET Network, the Options menu), the link and both
consoles' 60 Hz pictures are simulated. Every packet both consoles play must be the same on the same frame, and no wait may last for ever.

  settings   every pair of Co-op Input Delay settings, changed in the pause menu by the host, the client, both or nobody
  links      the default on 40 links with jitter and loss, 4 levels each
  auto       Auto: which delay it takes on which link, how often it changes in 5 minutes, and that it gives the frame back when the link gets better
  forged     a delay change outside 0..DMAX in a packet is ignored
SRC= another folder with net_delay.c and net_stream.c (the version before must fail `settings`), CC= the C compiler."""
import ctypes, itertools, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.environ.get('SRC', HERE)
AUTO, SMOOTH, OFF = 0, 1, 0x80; NAME = {AUTO: 'Auto', SMOOTH: 'Smooth', OFF: 'Off'}
CON = r'''
#include <string.h>
#undef memcpy
#define memcpy game_memcpy
#include "STREAM"
void *game_memcpy(void *d, const void *s, unsigned n) { return memmove(d, s, n); }
unsigned *clk; int clk_off; void (*out)(const void *, int); int (*in)(void *);
u32 GAME_net_time_ms(void) { return *clk / 1000 + clk_off; }
void GAME_net_pdp_send(void) {} void GAME_net_pdp_recv(void) {} int GAMES_devctl(void) { return 0; }
u8 GAME_net_peer_addr[8]; volatile u32 GAME_adhoc_state = 3;
void bh_call(void *fn, const bh_args *a, bh_ret *r) {              /* (pointers do not fit into bh_args here: the buffers are always these) */
    if (fn == (void *)GAME_net_pdp_send) { out(S.dg, (int)a->i[2]); r->v0 = 0; } else if (fn == (void *)GAME_net_pdp_recv) r->v0 = (u32)in(S.rb); else r->v0 = 0; }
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
volatile unsigned char GAME_opt_coop_delay, GAME_opt_coop_delay_edit; static unsigned char off_[] = "Off"; unsigned char *GAME_txt_on = off_, *GAME_txt_off = off_;
int c_quiet; int net_quiet(void) { return c_quiet; } static char row[64]; void GAME_menu_add_item(void *m, const char *t, u32 a) { strcpy(row, opt_label); } u32 GAME_menu_sfx(const char *n) { return 1; }
void GAME_opt_update(void *m) { if (((u32 *)m)[13] == 1 && ((u32 *)m)[26]) GAME_opt_coop_delay = GAME_opt_coop_delay_edit; }
char *GAME_strcpy(char *d, const char *s) { return strcpy(d, s); } void GAME_load_replay_chars(void) {}
extern int poll_once_(void); extern void sock_(void), looked_(void); void net_stream_poll(void), net_stream_idle(void), net_stream_late(u32 *);
void c_init(int host, int opt) { char b[16]; sock_(); GAME_net_session[8] = host ? 3 : 4; GAME_opt_coop_delay = (u8)opt; net_lobby_name(b, ""); net_stream_poll(); }
int c_opt(void) { return GAME_opt_coop_delay; } void c_setopt(int v) { GAME_opt_coop_delay = (u8)v; } void c_transfer(int d) { net_opt_transfer(d); }
void c_reset(void) { net_delay_reset(GAME_net_session); } int c_delay(void) { return cur_delay(); } int c_queue(void) { return (int)rq_n; }
void c_forge(int m) { want_meta = (u32)m; } void c_begin(void *pad) { net_delay_tx(GAME_net_session, pad); }
const char *c_menu(int to) { u32 m[64], i; memset(m, 0, sizeof m); GAME_opt_coop_delay_edit = GAME_opt_coop_delay;     /* pause > Options: our row until it says so, then Accept */
    for (i = 0; i < 3 && GAME_opt_coop_delay_edit != to; i++) { m[13] = 1; m[26] = 1; net_opt_update(m); }
    { u32 g[70]; memset(g, 0, sizeof g); net_opt_draw_pre(g); } m[13] = 2; m[26] = 1; net_opt_update(m); return row; }
int c_wait(void *p0, void *p1) { while (poll_once_()) ; looked_(); net_stream_poll();
    if (net_delay_pending(GAME_net_session)) { net_delay_consume(GAME_net_session, p0, 0); net_delay_consume(GAME_net_session, p1, 1); return 1; } net_stream_idle(); return 0; }
void c_late(void) { net_stream_late(0); } void c_idle(void) { while (poll_once_()) ; net_stream_poll(); net_stream_idle(); }
'''
GLUE = '\nint poll_once_(void) { return poll_once(); } void sock_(void) { S.sock = 1; } void looked_(void) { S.looked = GAME_net_time_ms(); }\n'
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
    def quiet(self, on):
        for l in self.c: ctypes.c_int.in_dll(l, 'c_quiet').value = on
    def delays(self): return [l.c_delay() for l in self.c]
    def changes(self): return ctypes.c_uint.in_dll(self.c[0], 'net_delay_changes').value


def why(r): return 'same on every frame' if r == 0 else 'a wait that does not end' if r == 1 else 'DIFFERENT from frame %d' % (r - 2)


def check(ok, *a):
    if not ok: FAIL.append(a)
    print('ok   ' if ok else 'WRONG', *a, flush=True); return ok


def settings(mk):
    bad = 0; n = 0
    for own in itertools.product((AUTO, SMOOTH, OFF), repeat=2):
        res = []
        for who, to in [((), None)] + [(w, t) for w in ((0,), (1,), (0, 1)) for t in (AUTO, SMOOTH, OFF)]:
            for ow, jit in ((3, 1), (14, 2), (35, 8)):
                p = mk(own, n); p.link(ow, jit); n += 1; rows = {}
                for lv in range(3):
                    p.d.level(); start = p.delays(); r = p.d.play(5000); end = p.delays()
                    mode = {AUTO: lambda d: max(d) <= 1, SMOOTH: lambda d: True, OFF: lambda d: max(d) == 0}[own[0]]
                    if r or start[0] != start[1] or not mode(end): res.append((NAME[to] if to is not None else '-', who, '%g ms' % ow, 'level %d' % lv, why(r), start, end)); break
                    if lv == 0:
                        for i in who: rows[i] = p.c[i].c_menu(to).decode()
                keeps = [p.c[i].c_opt() for i in (0, 1)]; want = [to if i in who else own[i] for i in (0, 1)]
                if keeps != want: res.append(('own setting', keeps, want))
                for i, t in rows.items():
                    if t != 'Co-op Input Delay: ' + NAME[to] + (' (next game)' if to != own[0] else ''): res.append(('menu says', t))
        check(not res, 'host %-6s client %-6s: %d games, 3 levels each, the setting changed after the first' % (NAME[own[0]], NAME[own[1]], 30), *res[:3])


def links(mk):
    rnd = random.Random(5); res = []
    for n in range(40):
        own = rnd.choice((AUTO, SMOOTH, OFF)), rnd.choice((AUTO, SMOOTH, OFF)); l = (rnd.uniform(0.5, 80), rnd.uniform(0, 15), rnd.choice((0, 0, 1, 5)), rnd.choice((0, 1))); p = mk(own, 100 + n)
        for lv in range(4):
            p.link(max(l[0], l[1]), *l[1:]); p.d.level(); r = p.d.play(8000)
            if r or p.delays()[0] != p.delays()[1]: res.append((own, l, lv, why(r), p.delays())); break
    check(not res, '40 random links, 4 levels each: same packets on the same frames', *res[:3])


def auto(mk):
    for ow, jit in ((3, 1), (6, 1), (9, 1), (11, 2), (13, 2), (15, 2), (15, 4), (17, 3), (20, 4), (35, 8), (60, 12)):
        ch, lag, off, d1, bad = [], [], [], [], []
        for s in range(4):
            p = mk((AUTO, AUTO), 200 + s); p.link(ow, jit); p.d.level(); r = p.d.play(20000); p.d.mean_lag(); c = p.changes(); one = 0
            for _ in range(60): r = r or p.d.play(5000); one += p.delays()[0]
            if r: bad.append((200 + s, why(r)))
            ch.append(p.changes() - c); lag.append(p.d.mean_lag()); d1.append(one / 60)
            q = mk((OFF, OFF), 200 + s); q.link(ow, jit); q.d.level(); q.d.play(20000); q.d.mean_lag(); q.d.play(300000); off.append(q.d.mean_lag())
        a, b = sum(lag) / 4, sum(off) / 4
        check(not bad and a <= b + 1.0 and max(ch) <= 6, 'Auto at %2d +- %2d ms: buttons %.1f ms, Off %.1f; one frame of delay %3d %% of the time; changes in 5 minutes %s' % (ow, jit, a, b, 100 * sum(d1) / 4, ch), *bad)
    for a, b in ((17, 15), (17, 13), (17, 9), (17, 4)):                     # the link gets better: the frame has to go, and soon
        t = []
        for s in range(36):
            p = mk((AUTO, AUTO), 300 + s); p.link(a, 3); p.d.level(); k = 0
            while p.delays()[0] != 1 and k < 60: p.d.play(1000); k += 1
            if k == 60: continue
            p.d.play(20000)
            if p.delays()[0] != 1: continue
            p.link(b, min(3, b - 1)); k = 0
            while p.delays()[0] == 1 and k < 140: p.d.play(1000); k += 1
            p.d.play(10000); p.d.mean_lag(); p.d.play(30000); x = p.d.mean_lag(); t.append((k, round(x, 1), p.delays()[0]))
        u = sorted(t)
        check(len(t) >= 24 and all(k <= 130 and d == 0 for k, x, d in t) and u[len(u) // 2][0] <= 20, 'the link gets better, %d -> %d ms, %d games: the frame is given back after %d s in the middle, %d at most; buttons then %.1f to %.1f ms' % (
            a, b, len(t), u[len(u) // 2][0], u[-1][0], min(x[1] for x in t), max(x[1] for x in t)), *[x for x in t if x[0] > 130 or x[2]])
    looks(mk)
    res = []                                                     # after a try nothing is left behind that the link did not bring: Off and Auto on average, no packet too many
    for s in range(24):
        for own in ((OFF, OFF), (AUTO, AUTO)):
            p = mk(own, 400 + s); p.link(17, 3); p.d.level(); p.d.play(90000); n = p.changes(); p.link(60, 0); p.d.play(90000); p.d.mean_lag(); p.d.play(20000); res.append((n, p.d.mean_lag(), max(l.c_queue() for l in p.c), p.delays()))
    o, a = res[::2], [x for x in res[1::2] if x[0]]; m = lambda v: sum(x[1] for x in v) / len(v)
    check(len(a) > 10 and all(x[2] == 0 and x[3] == [0, 0] for x in a) and m(a) <= m(o) + 1.5, 'after %d games with tries at 17 ms, then 60 ms: buttons %.1f ms on average (%.0f to %.0f), Off %.1f (%.0f to %.0f: how the two consoles\' pictures lie to each other); no packet waits' %
          (len(a), m(a), min(x[1] for x in a), max(x[1] for x in a), m(o), min(x[1] for x in o), max(x[1] for x in o)))


def looks(mk):
    """Auto has its frame of delay: when does it look whether that is still needed? (30 instead of 60 pictures a second for 3 to 5 s)"""
    def with_frame(s):
        p = mk((AUTO, AUTO), 500 + s); p.link(17, 3); p.d.level(); k = 0
        while k < 90 and (p.delays()[0] != 1 or p.d.play(20000) or p.delays()[0] != 1): p.d.play(1000); k += 1
        return p if k < 90 else None
    def run(p, secs, quiet=lambda t: 0):
        """the seconds without the frame: [(second, seconds)]"""
        out, was = [], 1
        for i in range(secs * 5):
            p.quiet(quiet(i / 5)); r = p.d.play(200)
            if r: return why(r)
            d = p.delays()[0]
            if d == 0: out[-1:] = [(out[-1][0], round(out[-1][1] + 0.2, 1))] if was == 0 else out[-1:] + [(round(i / 5, 1), 0.2)]
            was = d
        return out
    g = [p for p in map(with_frame, range(20)) if p]
    a = [run(p, 540) for p in g[:4]]; check(len(a) == 4 and all(isinstance(x, list) and len(x) <= 4 and all(n <= 5 for t, n in x) for x in a), 'nobody pauses for 9 minutes: it looks only when the link seems 1 ms better (from second, for seconds)', a)
    b = [run(p, 100) for p in g[:4]]; check(any(b), '... and then once by the clock', b)
    q = lambda t: 150 <= t < 170; c = [run(p, 300, q) for p in g[4:8]]; good = [x for x in c if any(150 <= t < 160 and t + n <= 171 for t, n in x)]
    check(len(c) == 4 and len(good) >= 3, 'a pause of 20 s after 2.5 minutes: it looks in the pause', c)
    q = lambda t: 150 <= t < 151 or 200 <= t < 220; d = [run(p, 240, q) for p in g[4:10]]; cut = [x for x in d if any(149 < t < 152 for t, n in x)]
    check(len(d) == 6 and cut and all(all(n <= 1.5 or not 149 < t < 152 for t, n in x) and any(152 < t < 212 and n > 3 for t, n in x) for x in cut), 'a pause of 1 s: not finished in it, the frame is back at once, and it looks again within a minute', d)
    e = []
    for p in g[10:12]: p.quiet(0); run(p, 130); was = p.delays(); p.d.level(); e.append((was, p.delays(), run(p, 20)))
    check(len(e) == 2 and any(x[0] == [1, 1] for x in e) and all(x[1] == [0, 0] for x in e), 'a new level after 2 minutes: it begins without the frame', e)
    slow = dict(pause=[], level=[]); stay = []                   # how long a look costs pictures
    for ow, jit in ((17, 3), (18, 3), (20, 4)):
        for s in range(8):
            p = mk((AUTO, AUTO), 700 + s); p.link(ow, jit); p.d.level(); k = 0
            while k < 90 and p.delays()[0] != 1: p.d.play(1000); k += 1
            for how in slow:
                p.quiet(0); r = p.d.play(120000); p.d.mean_lag(); r = r or p.d.play(30000); lag = p.d.mean_lag()
                if r: slow[how].append(99); break
                if p.delays()[0] != 1: continue
                if how == 'pause': p.quiet(1)
                else: p.d.level()
                n, f = 0, p.d.frames()
                for i in range(60): r = r or p.d.play(500); g = p.d.frames(); n += 0.5 * ((g - f) * 2 < 50 and p.delays()[0] == 0); f = g
                x = p.d.mean_lag()
                if n > 5 and how == 'level' and not r: stay.append((how, ow, n, round(lag, 1), round(x, 1)))
                else: slow[how].append(99 if r else n)
    for how, x in slow.items(): check(len(x) >= 10 and max(x) <= 5, 'a look in a %s, 17 to 20 ms: seconds below 50 pictures a second, of 30' % how, sorted(x))
    # (a new level shifts the two consoles' pictures against each other: the frame can be the slower one then, or has to be tried anew)
    check(len(stay) * 5 <= len(stay) + len(slow['level']), '... longer after the start of a level, at most one in five (link, seconds, buttons before, buttons now)', stay)


def forged(mk):
    for own in ((AUTO, AUTO), (SMOOTH, SMOOTH), (OFF, OFF)):
        for m in (0x82, 0x8c, 0xff, 13, 0x7f, 0x80):
            p = mk(own, 7); p.link(5, 1); p.d.level(); p.d.play(500); a = p.delays(); p.c[0].c_forge(m); r = p.d.play(300); b = p.delays(); r = r or p.d.play(5000)
            legal = 0 <= a[0] + (-(m & 0x7f) if m & 0x80 else m) <= 12
            check(r == 0 and p.delays()[0] == p.delays()[1] and 0 <= p.delays()[0] <= 12 and (legal or b == a or own[0] == SMOOTH), 'a packet asks for %#x at delay %d: %s, delay %s' % (m, a[0], why(r), b))


def main():
    parts = dict(settings=settings, links=links, auto=auto, forged=forged)
    with tempfile.TemporaryDirectory() as d:
        so = build(d); mk = lambda own, seed: Pair(d, so, own, seed)
        for n in sys.argv[1:] or parts: print('--', n); parts[n](mk)
    print('RESULT:', 'FAIL (%d)' % len(FAIL) if FAIL else 'PASS'); return 1 if FAIL else 0


if __name__ == '__main__': sys.exit(main())

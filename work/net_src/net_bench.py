"""net_bench.py GAME_DIR LABEL [out.json]: how co-op feels under given network conditions, measured with two emulators and
net_relay.py between them.  GAME_DIR needs a NET_TRACE=1 build; its blob_symbols.txt is given in SYMS.

For each link both players walk; from the game's own trace (net_trace.c), per console:
  fps      frames per second            stall   share of the frames that had to wait over 2 ms for the other console, on
                                        the game's clock (that runs fast while an older build waits: not for comparing builds)
  p99/max  frame time, ms               judder  frames per minute that took over 25 ms (a missed 60 Hz picture)
  lag      from taking a player's buttons to the frame that plays them, ms (mean / p95)
  settle   seconds from the change of the link to the first second without a frame over 25 ms (either console)
  sync     every frame's check value is the same on both consoles
and from the relay: datagrams and bytes per second, one way.   env LINKS="lan far" picks links, SECS= the time measured on each, after WARM= s on it (16:
Auto looks back 12 s, so the link before is forgotten), OPTION= the option byte of
Co-op Input Delay (128 Off, 1 Auto; in builds before that 0 Off), SEED= another pattern of losses,
LEVEL= links on which both change the level first,
GAME2= SYMS2= another build for player 2, OPTION2= its option byte."""
import json, os, struct, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('LSW_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for d in (HERE, os.path.join(ROOT, 'tools', 'harness'), os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test')): sys.path.insert(0, d)
sys.argv, ARGV = [sys.argv[0], sys.argv[1], 'bench'], sys.argv
import coop, killmine
from fast import Fast
from net_relay import Relay, SERVER, clock
import check_netmsg_209 as N
SECS = float(os.environ.get('SECS', 14)); ST, SES = N.ST, N.SES; WARM = float(os.environ.get('WARM', '16'))
LINKS = {                                   # one way, each direction: ms, +- ms, loss
    'lan':     dict(delay=0.5, jitter=0.4),
    'wifi':    dict(delay=3, jitter=3, loss=0.01),
    'badwifi': dict(delay=5, jitter=5, loss=0.02, burst=0.12, burst_ms=60),
    'near':    dict(delay=15, jitter=4, loss=0.003),
    'far':     dict(delay=35, jitter=10, loss=0.005),
    'lossy':   dict(delay=35, jitter=10, loss=0.05),
    'world':   dict(delay=75, jitter=15, loss=0.02),
    'spiky':   dict(delay=20, jitter=5, loss=0.005, spike=0.12, spike_ms=120),
}


def launch(game):
    """as coop.launch, but with the relay as the ad-hoc server of both"""
    ps = []
    for n in (1, 2):
        ini = open(os.path.join(coop.HDIR, 'p%d.ini' % n)).read().replace('EnableAdhocServer = False\n', '')
        ini = ini.replace('[Network]\n', '[Network]\nEnableAdhocServer = False\nproAdhocServer = %s\n' % SERVER)
        # sound on, but silent: with the sound off PPSSPP does not pace the time in which a game shows no picture (DoFrameIdleTiming)
        ini = ini.replace('UISound = False\n', '') + '\n[Sound]\nEnable = %s\nGameVolume = 0\nUIVolume = 0\n' % os.environ.get('SOUND', 'True')
        cfg = os.path.join(coop.HDIR, '_net%d.ini' % n); open(cfg, 'w').write(ini)
        exe = coop.EXE if n == 1 else os.path.join(coop.HDIR, 'PPSSPP2', 'PPSSPPWindows64.exe')
        p = subprocess.Popen([exe, '--appendconfig=' + cfg, '--windowed', os.environ.get('GAME2', game) if n == 2 else game]); killmine.own(p.pid); ps.append(p.pid)
        time.sleep(4)
    fs = []
    for n, pid in zip((1, 2), ps):
        for _ in range(60):
            try: f = Fast.attach(45000 + n); break
            except Exception: time.sleep(1)
        f.pid = pid; fs.append(f)
    for f in fs: f.call('broadcast.config.set', disallowed={'logger': True})
    return fs


def syms(path): return {l.split()[1]: int(l.split()[0], 16) for l in open(path) if len(l.split()) == 2}
def sy(f, S): return getattr(f, 'S', S)            # (player 2 may run another build: GAME2=, SYMS2=)


INIS = [os.path.join(coop.HDIR, d, 'memstick', 'PSP', 'SYSTEM', 'ppsspp.ini') for d in ('PPSSPP', 'PPSSPP2')]


def keep_settings():
    """PPSSPP saves the relay's address and the volume 0 as its own: the next test would look for a server that is gone"""
    was = [(p, open(p, 'rb').read()) for p in INIS if os.path.exists(p)]
    def back():
        time.sleep(2)
        for p, b in was: open(p, 'wb').write(b)
    return back


def connect(ps, S):
    p1, p2 = ps; GAMES = SES + 0x82c
    for kv in filter(None, os.environ.get('TUNE', '').split(',')):         # net_tune[] in net_stream.c: "3=0,4=12"
        for f in ps: f.write_u32(S['net_tune'] + 4 * int(kv.split('=')[0]), int(kv.split('=')[1]))
    opt = os.environ.get('OPTION', '1')
    for f, v in zip(ps, (opt, os.environ.get('OPTION2', opt))): N.hub(f); f.call('memory.write_u8', address=N.BASE + 0x36e88d, value=int(v))
    for f in ps: N.lobby(f)
    for f in ps: N.until(lambda: f.read_u32(ST) == 2 and f.read_u32(SES + 0x28) == 1, 25, 'the list')
    p1.press('cross', 6); N.until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); N.until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6)
    return N.until(lambda: all(f.read_u32(ST) == s and f.menu_depth() == 0 for f, s in zip(ps, (3, 4))), 60, 'both in the game')


def trace(f, S, since):
    n = f.read_u32(sy(f, S)['net_trace_n']); since = max(since, n - 4095); d = f.read(sy(f, S)['net_trace_rec'], 4096 * 16)
    return [struct.unpack_from('<IIIHBB', d, (i & 4095) * 16) for i in range(since, n - 1)]     # (the last one may be open)


def byframe(t):
    """{(level changes since the start of the record, frame): check value}: the frame numbers restart with every level"""
    o = {}; lv = 0; last = -1
    for x in t:
        if x[0] < last: lv += 1
        last = x[0]; o[lv, x[0]] = x[3]
    return o


def pct(v, q): v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else 0


def starts(relay, n):
    """when each frame of console n began, on the PC's clock (ms): the first datagram that carries it passes the relay then"""
    out = {}
    for to, t_in, _, size, d in relay:
        if to == 3 - n and d[:3] == b'LSN' and d[6]:
            k = struct.unpack_from('<I', d, 8)[0] + d[6] - 1
            if k not in out: out[k] = t_in * 1e3
    return out


def measure(t, st):
    """t: records (frame, tx, go, hash, delay, depth), st: starts().  lag: from taking the buttons to the next frame's start, when
    the picture that shows them is done; speed: the game's time against the PC's, %"""
    t = [r for r in t if r[0] in st and r[0] + 1 in st and r[0] - r[4] in st]
    ft = [st[r[0] + 1] - st[r[0]] for r in t]; lag = [st[r[0] + 1] - st[r[0] - r[4]] for r in t]
    wait = [((r[2] - r[1]) & 0xffffffff) / 1e3 for r in t if r[2]]
    secs = (st[t[-1][0]] - st[t[0][0]]) / 1e3; speed = (t[-1][1] - t[0][1]) / 1e4 / secs
    return dict(fps=round((t[-1][0] - t[0][0]) / secs, 1), speed=round(speed), stall=round(100 * sum(w > 2 for w in wait) / max(1, len(wait)), 1), p99=round(pct(ft, .99), 1),
                max=round(max(ft), 1), judder=round(60 * sum(x > 25 for x in ft) / secs), lag=round(sum(lag) / max(1, len(lag)), 1), lag95=round(pct(lag, .95), 1),
                delay=round(sum(r[4] for r in t) / len(t), 2))


def settle(sts):
    """seconds until the first second in which neither console had a frame over 25 ms; and how many such frames in the first 4 s"""
    best = n = 0
    for st in sts:
        v = sorted(st.items()); t0 = last = v[0][1]
        n += sum(b[1] - a[1] > 25 * (b[0] - a[0]) for a, b in zip(v, v[1:]) if b[1] - t0 < 4000)
        for a, b in zip(v, v[1:]):
            if b[1] - a[1] > 25 * (b[0] - a[0]):
                if b[1] - last > 1000 + (b[1] - a[1]): break
                last = b[1]
        best = max(best, (last - t0) / 1e3)
    return round(best, 1), n // 2


SESS = lambda S: S.get('net_trace_session', S['net_trace_n'])      # (builds without it: no check that the frames restarted)


def change_level(ps, S, r, link):
    """both go to the Diner (or from there back to the Cantina) through the pause menu's own entry, with that link: how long until
    both play there, and the first 8 s.  Before any walking: that may end in the bar's shop"""
    p1, p2 = ps; r.link(**LINKS[link]); time.sleep(8); area = lambda f: (lambda p: f.read_u32(p + 0x11c) if 0x08800000 <= p < 0x0c000000 else -1)(f.read_u32(0x25c4a0))
    was = p1.read_u32(SESS(S)); D0 = p1.read_u32(S['net_delay_now'])
    a0 = area(p1)
    p1.press('start', 6)
    if not N.until(lambda: all(f.menu_depth() > 0 for f in ps), 10, 'paused'): return None
    time.sleep(1)
    print('pause menu: Diner entry', [f.read_u32(sy(f, S)['lsw1_pd_index']) for f in ps], 'areas', [area(f) for f in ps], flush=True)
    for _ in range(min(p1.read_u32(S['lsw1_pd_index']), 9)): p1.press('down', 6); p1.wait_frames(18)
    r.trace.clear(); r.keep = True; t0 = time.time(); p1.press('cross', 6)
    ok = N.until(lambda: all(area(f) not in (-1, a0) and f.read_u32(0x25c420) == 0xffffffff and f.read_u32(SESS(sy(f, S))) != was for f in ps), 90, 'both in the new level')
    secs = time.time() - t0; time.sleep(8); r.keep = False
    if not ok: print('areas', [area(f) for f in ps], 'next', [hex(f.read_u32(0x25c420)) for f in ps], 'menu', [f.menu_depth() for f in ps], 'state', [f.read_u32(ST) for f in ps], 'sessions', was, [f.read_u32(SESS(sy(f, S))) for f in ps]); return None
    ts = [trace(f, S, 0) for f in ps]
    for i, t in enumerate(ts):                              # only the new level's frames: they count from 0 again
        k = max([j for j in range(1, len(t)) if t[j][0] < t[j - 1][0]] or [0]); ts[i] = t[k:]
    a, b = [{x[0]: x[3] for x in t} for t in ts]; both = a.keys() & b.keys(); bad = [x for x in both if a[x] != b[x]]
    ds = [x[4] for x in ts[0]]; first = [(ds[i], i) for i in range(len(ds)) if i == 0 or ds[i] != ds[i - 1]]
    sts = [starts([x for x in r.trace], i) for i in (1, 2)]; sts = [{k: v for k, v in st.items() if k in c} for st, c in zip(sts, (a, b))]
    print('level change on %s: %.1f s, before it D %d, then (D, from frame) %s, late frames in the first 4 s %d, sync %d/%d' % (link, secs, D0, first[:8], settle(sts)[1], len(both) - len(bad), len(both)), flush=True)
    return not bad and len(both) > 100


def leave(ps, S):
    """the host leaves through the pause menu's Quit: what net_delay.c knows of this connection must be gone"""
    p1 = ps[0]; was = [p1.read_u32(S[k]) for k in ('bh_n', 'last_d')]; p1.press('start', 6)
    if not N.until(lambda: p1.menu_depth() > 0, 10, 'paused'): return False
    time.sleep(1)
    for _ in range(min(p1.read_u32(S['lsw1_pd_index']), 9) + 1): p1.press('down', 6); p1.wait_frames(18)
    p1.press('cross', 6); p1.wait_frames(40); p1.press('up', 6); p1.wait_frames(18); p1.press('cross', 6)
    ok = N.until(lambda: p1.read_u32(ST) not in (3, 4), 20, 'the host has left'); time.sleep(4)
    now = [p1.read_u32(S[k]) for k in ('bh_n', 'last_d')]; print('left: pairs, last delay + 1:', was, '->', now, flush=True)
    return ok and was[0] > 0 and now == [0, 0]


def main():
    game, label = os.path.abspath(ARGV[1]), ARGV[2]
    S = syms(os.environ['SYMS'])
    back = keep_settings(); r = Relay(seed=int(os.environ.get('SEED', '1'))).start(); out = {}
    try:
        ps = launch(game); p1, p2 = ps
        if os.environ.get('SYMS2'): p2.S = syms(os.environ['SYMS2'])
        if not connect(ps, S): print('RESULT: FAIL (no connection)'); return 1
        time.sleep(6)
        print('option bytes in the game', [f.read(0x36e88d, 1)[0] for f in ps], 'delay', [f.read_u32(sy(f, S)['net_delay_now']) for f in ps], flush=True)
        walk = [((1, 0), (0, 1)), ((0, 1), (-1, 0)), ((-1, 0), (0, -1)), ((0, -1), (1, 0))]
        lv = [change_level(ps, S, r, l) for l in os.environ.get('LEVEL', '').split()]
        if not all(lv): print('RESULT: FAIL (level change)'); return 1
        if os.environ.get('LEAVE') and not leave(ps, S): print('RESULT: FAIL (leaving)'); return 1
        for name in ([] if os.environ.get('LEAVE') else os.environ.get('LINKS', ' '.join(LINKS)).split()):
            n0 = [f.read_u32(sy(f, S)['net_trace_n']) for f in ps]; r.link(**LINKS[name]); r.trace.clear(); r.keep = True; t0 = time.time(); k = 0
            while time.time() - t0 < WARM + SECS:
                for f, d in zip(ps, walk[k % 4]): f.stick(*d)
                k += 1; time.sleep(2)
            for f in ps: f.stick(0, 0)
            r.keep = False; el = time.time() - t0; ts = [trace(f, S, n) for f, n in zip(ps, n0)]
            a, b = [byframe(t) for t in ts]; both = a.keys() & b.keys(); bad = sorted(x for x in both if a[x] != b[x])
            if bad: print('  differ at (level, frame)', bad[:10], 'of levels', [max(k[0] for k in v) + 1 for v in (a, b)], flush=True)
            for i, t in enumerate(ts):                      # a door went to another level: the times are of the last one only
                k = max([j for j in range(1, len(t)) if t[j][0] < t[j - 1][0]] or [0])
                if k: print('  P%d: the level changed in the run, %d frames before it' % (i + 1, k), flush=True); ts[i] = t[k:]
            sts = [starts(r.trace, i) for i in (1, 2)]; sts = [{k: v for k, v in st.items() if k in {x[0] for x in t}} if len(t) < len(st) - 2 else st for st, t in zip(sts, ts)]
            se = settle(sts); res = dict(settle=se[0], early=se[1], sync='%d/%d' % (len(both) - len(bad), len(both)))
            late = [[x for x in t if sts[i].get(x[0], 0) - min(sts[i].values()) > WARM * 1e3] for i, t in enumerate(ts)]   # (the delay of the link before is gone by then)
            if any(f.read_u32(SES + 0x54) or f.read_u32(ST) == 5 for f in ps): print('RESULT: FAIL (connection lost)'); return 1
            if min(map(len, late)) < 60: print('%-8s sync %s, too few frames for the times' % (name, res['sync'])); out[name] = res; continue
            for i, t in enumerate(late): res['P%d' % (i + 1)] = measure(t, sts[i])
            res['net'] = dict(dg_s=round(len(r.trace) / 2 / el), bytes_s=round(sum(x[3] for x in r.trace) / 2 / el))
            out[name] = res
            print('%-8s settle %4.1f (%2d) sync %-9s| ' % (name, res['settle'], res['early'], res['sync']) + ' | '.join('%5.1f fps %3d%% stall %4.1f%% p99 %5.1f max %5.1f judder %4d lag %5.1f/%5.1f D %.1f' % tuple(
                res[p][q] for q in ('fps', 'speed', 'stall', 'p99', 'max', 'judder', 'lag', 'lag95', 'delay')) for p in ('P1', 'P2')) + ' | %(dg_s)d/s %(bytes_s)d B/s' % res['net'], flush=True)
            if os.environ.get('KEEP'): json.dump(dict(ts=ts, relay=[[x[0], x[1], x[2], x[3], x[4].hex()] for x in r.trace]), open(os.environ['KEEP'] + '_' + name + '.json', 'w'))
            gone = [sum(x[0] not in st for x in t) for t, st in zip(late, sts)]
            if max(gone) > 1: print('  frames whose start the relay did not see (not in the times):', gone, flush=True)
        if len(ARGV) > 3: json.dump(dict(label=label, links=out), open(ARGV[3], 'w'), indent=1)
        good = all(len(set(v['sync'].split('/'))) == 1 and int(v['sync'].split('/')[0]) > 60 for v in out.values()); print('RESULT:', 'PASS' if good else 'FAIL (the consoles differ, or nothing to compare)'); return 0 if good else 1
    finally:
        killmine.killmine(); r.stop(); back()
        for n in (1, 2):
            try: os.remove(os.path.join(coop.HDIR, '_net%d.ini' % n))
            except OSError: pass


if __name__ == '__main__': sys.exit(main())

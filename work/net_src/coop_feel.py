"""coop_feel.py GAME_DIR: lag, frame rate, stutter, the game's speed and the computer's work in co-op, for the versions and settings
given, on slow links and on slow computers. Two emulators (tools/harness/coop.py) with coop_link.py between them and the relay.

  SYMS=            the build's blob_symbols.txt        LINKFILE= FRAMELOG=   the files coop_link.py was started with
  LINKS=35:10:0.005,..   one way ms : +- ms : loss     DELAYS=0,1,2,auto,smooth   input delays (0 = Off), keep = as the build starts
  START=35:0             the link they connect on: how the two emulators' pictures lie to each other is kept from there on a link without jitter
  SECS=12                measured per line, after WARM=3 s on the link (smooth: 16, it looks back 12 s; auto: 24, it tries)
  SLOW=1,2 DUTY=2:2      these consoles' emulators run on a slow computer: 2 ms stopped after every 2 ms
  TUNES=0=80/0=10        net_tune[] of net_stream.c (NET_TRACE=1 builds), one line for each value
  PAUSE=0,60:8           each line measured so: 0 = nobody pauses, 60:8 = number 1 opens the pause menu for 8 s every 60 s
  WALK=1                 both players walk to and fro (after some minutes they are in the bar's shop, whose menu stops them)
On the computer's clock, from the datagrams: fps; lag, from taking the buttons to the end of the frame that plays them, mean and 95 %;
stutter, frames over 25 ms a minute (at a steady 60) and the longest one. speed: the game's time against the computer's. cpu: the
emulator's processor time, % of a core. Round trip as the game sees it, with the relay's own time; changes of the delay while it was measured,
delays: from which second on which one, quick: seconds without a delay (Auto looks whether it is still needed)."""
import json, os, signal, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); T = os.path.join(HERE, '..', 'lsw1_levels', 'build', 'test')
for d in (os.path.join(HERE, '..', '..', 'tools', 'harness'), T): sys.path.insert(0, d)
sys.argv = [sys.argv[0], sys.argv[1], 'feel']
import check_netwait as W
from check_netwait import N, coop, killmine, Fast, hub, connect, in_step, GAME
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ['SYMS']) if len(l.split()) == 2}
SECS = float(os.environ.get('SECS', 12))


def link(s): open(os.environ['LINKFILE'], 'w').write(' '.join(s.split(':')))
def cpu(pid):
    t = subprocess.run(['ps', '-o', 'time=', '-p', str(pid)], capture_output=True, text=True).stdout.strip().replace('-', ':').split(':')
    return sum(float(x) * m for x, m in zip(reversed(t), (1, 60, 3600, 86400)))
def pct(v, q): v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else 0


def measure(ps, pids, pause='0'):
    every, hold = (int(x) for x in pause.split(':')) if ':' in pause else (0, 0); paused = 0
    log = open(os.environ['FRAMELOG']); log.seek(0, 2); D = []; ch = ps[0].read_u32(S['net_delay_changes'])
    a = [(time.time(), f.call('cpu.status')['us'], cpu(p)) for f, p in zip(ps, pids)]
    for k in range(int(SECS / 2) * 2):
        if os.environ.get('WALK'): W.walk(ps, -1 if k % 2 else 1)              # to and fro
        if every and k % every in (every - hold, 0) and k >= every - hold: ps[0]._send('input.buttons.press', dict(button='start', duration=6))
        D.append((time.time(), ps[0].read_u32(S['net_delay_now']))); paused += ps[0].menu_depth() > 0 if every else 0; time.sleep(1)
    if every and ps[0].menu_depth(): ps[0].press('start', 6)
    b = [(time.time(), f.call('cpu.status')['us'], cpu(p)) for f, p in zip(ps, pids)]; W.walk(ps, 0)
    st = {}
    for l in log.read().split('\n')[:-1]: t, who, k = l.split(); st.setdefault(who, {})[int(k)] = float(t) * 1000
    best = max(st.values(), key=len) if st else {}; ks = sorted(best); ft, lag = [], []
    for k in ks:
        if k + 1 not in best: continue
        ft.append(best[k + 1] - best[k]); d = [x for t, x in D if t * 1000 <= best[k]] or [D[0][1]]
        if k - d[-1] in best: lag.append(best[k + 1] - best[k - d[-1]])
    secs = (best[ks[-1]] - best[ks[0]]) / 1000 if len(ks) > 1 else 1
    return dict(fps=round((ks[-1] - ks[0]) / secs, 1) if ks else 0, lag=round(sum(lag) / max(1, len(lag)), 1), lag95=round(pct(lag, .95), 1), stutter=round(60 * sum(x > 25 for x in ft) / secs), longest=round(max(ft or [0])),
                D=round(sum(x for _, x in D) / len(D), 2), speed=[round((y[1] - x[1]) / 1e4 / (y[0] - x[0])) for x, y in zip(a, b)], cpu=[round(100 * (y[2] - x[2]) / (y[0] - x[0]), 1) for x, y in zip(a, b)],
                round_trip=[f.read_u32(S['ns_stat'] + 28) for f in ps], one_way=ps[0].read_u32(S['one_way']) if 'one_way' in S else None, changes=ps[0].read_u32(S['net_delay_changes']) - ch, paused=paused,
                quick=sum(x == 0 for _, x in D), delays=[(round(t - D[0][0]), x) for i, (t, x) in enumerate(D) if not i or D[i - 1][1] != x][:40])


def set_delay(ps, d):
    """a fixed delay: the host sends the change as Auto would"""
    if d == 'keep': return True
    p1 = ps[0]; auto = {'auto': 1, 'smooth': 2}.get(d, 0)              # net_delay.c auto_on
    for f in ps: f.write_u32(S['auto_on'], auto)
    for _ in range(4):
        now = p1.read_u32(S['net_delay_now'])
        if auto or now == int(d): return True
        k = int(d) - now; p1.write_u32(S['want_meta'], k if k > 0 else 0x80 | -k); time.sleep(2)
    return p1.read_u32(S['net_delay_now']) == int(d)


def slow(pid):
    run, stop = (float(x) / 1000 for x in os.environ.get('DUTY', '2:2').split(':'))
    try:
        while True: os.kill(pid, signal.SIGSTOP); time.sleep(stop); os.kill(pid, signal.SIGCONT); time.sleep(run)
    except ProcessLookupError: pass


def main():
    link(os.environ.get('START', '1:0')); coop.launch(GAME); ps = [Fast.attach(45001), Fast.attach(45002)]
    for f in ps: f.call('broadcast.config.set', disallowed={'logger': True})
    for f in ps: hub(f); f.call('memory.write_u8', address=N.BASE + 0x36e88d, value=int(os.environ.get('OPTION', '1'), 0))
    connect(ps); time.sleep(5); in_step(ps, 'in the game')
    pids = [p['pid'] for p in json.load(open(coop.SESSION))['players']]
    for n in filter(None, os.environ.get('SLOW', '').split(',')): threading.Thread(target=slow, args=(pids[int(n) - 1],), daemon=True).start(); print('console', n, 'is slow now', flush=True)
    for l in os.environ.get('LINKS', '35:0,35:10').split(','):
        link(l)
        for tune in os.environ.get('TUNES', '').split('/'):
            for kv in filter(None, tune.split(',')):
                for f in ps: f.write_u32(S['net_tune'] + 4 * int(kv.split('=')[0]), int(kv.split('=')[1]))
            for d, pause in ((d, p) for d in os.environ.get('DELAYS', '0,1,2,3,auto,smooth').split(',') for p in os.environ.get('PAUSE', '0').split(',')):
                ok = set_delay(ps, d); time.sleep(float(os.environ.get('WARM', {'auto': 24, 'smooth': 16}.get(d, 3)))); r = measure(ps, pids, pause)
                print('%-12s %-10s D %-4s %s%s%s' % (l, tune, d, '' if pause == '0' else 'pauses %s ' % pause, json.dumps(r), '' if ok else ' DELAY NOT SET'), flush=True)
    link('1:0'); time.sleep(4); in_step(ps, 'still in step')
    print('RESULT:', 'PASS' if N.res and all(N.res) else 'FAIL'); return 0 if all(N.res) else 1


if __name__ == '__main__':
    try: rc = main()
    finally: killmine.killmine()
    sys.exit(rc)

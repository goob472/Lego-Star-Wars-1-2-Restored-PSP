"""Issue #209: the Wireless Lobby's messages. PASS/FAIL from the strings the game hands to its text draw (0xc8350, read at
a breakpoint), no screenshot.

  python check_netmsg_209.py GAME_DIR one     one emulator: every state's text. The states that need a second player or a
                                              lost network are set in the session object for the look only.
  python check_netmsg_209.py GAME_DIR two     two emulators (tools/harness/coop.py, own ad-hoc server): host, search,
                                              join, both start the game; then a join that nobody answers
  add `old` for a build without #209: prints what LSW2 shows, checks nothing.
Needs a save on the harness's memory sticks (the hub is loaded from it).
"""
import json, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'tools', 'harness'))
import coop, killmine
from fast import Fast, BASE
GAME, MODE, OLD = os.path.abspath(sys.argv[1]), sys.argv[2], 'old' in sys.argv
SES, TEXT = 0x3acdf8, 0xc8350
ST, WANT, NET, ERR, ADHOC, JOINING = SES + 0x20, SES + 0x24, SES + 0x28, SES + 0x54, SES + 0x68, 0x25d1a4
WRAP = 0x25b1a0                      # the ad-hoc wrapper's state: 0 idle, 2 connecting, 3 connected, 4 disconnecting
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def cstr(f, a):
    return f.read(a, 160).split(b'\0')[0].decode('utf-8', 'replace') if 0x08800000 <= a < 0x0c000000 else None


def drawn(f, n=14):
    """the strings of the next n text draws (the lobby draws its title and one message a frame)"""
    f.pausing = True; ws = f.ws; ws.settimeout(20); stops = []; out = []

    def rpc(ev, **p):
        ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
        while True:
            m = json.loads(ws.recv())
            if m.get('ticket') == ev or m.get('event') == ev: return m
            if m.get('event') == 'cpu.stepping': stops.append(m)

    def stop():
        while not stops:
            m = json.loads(ws.recv())
            if m.get('event') == 'cpu.stepping': stops.append(m)
        stops.pop()
    try:
        rpc('cpu.breakpoint.add', address=BASE + TEXT, enabled=True)
        for k in range(n):
            stop()
            c = rpc('cpu.getAllRegs')['categories'][0]
            s = cstr(f, dict(zip(c['registerNames'], c['uintValues']))['a0'])
            if s and s not in out: out.append(s)
            if k == n - 1: rpc('cpu.breakpoint.remove', address=BASE + TEXT)
            rpc('cpu.resume')
    finally:
        f.pausing = False; f._last_tick = None
    return out


def watch(f, ids):
    """stop at the first draw of one of these text ids (a stop for every text would slow the console down too much)"""
    a = [x for x in (f.read_u32(0x36ef68 + 4 * i) for i in ids) if x]
    f.pausing = True
    f.call('cpu.breakpoint.add', address=BASE + TEXT, enabled=True, condition=' || '.join('a0 == 0x%x' % x for x in a))


def stopped(f): return f.call('cpu.status')['stepping']


def unwatch(f):
    """the text it stopped at, or None; the console runs on"""
    hit = stopped(f); s = cstr(f, f.call('cpu.getReg', name='a0')['uintValue']) if hit else None
    f.call('cpu.breakpoint.remove', address=BASE + TEXT)
    if hit: f._send('cpu.resume', {}); time.sleep(0.2)
    f.read_u32(ST); f.pausing = False; f._last_tick = None
    return s


def shows(f, name, want, never=()):
    d = drawn(f)
    if os.environ.get('SHOTS'): f.wait_frames(20); f.shot(os.path.join(os.environ['SHOTS'], name.split(' (')[0].replace(' ', '_').replace(',', '') + '.png'), method='window')
    if OLD: print('%-52s %s' % (name, d), flush=True); return
    check(name, want in d and not set(never) & set(d), drawn=d)


def text(f, i): return cstr(f, f.read_u32(0x36ef68 + 4 * i))


def until(pred, secs, what):
    t = time.time()
    while time.time() - t < secs:
        if pred(): return True
        time.sleep(0.2)
    check('in time: ' + what, False); return False


def hub(f):
    for k in range(60):
        if f.player(): break
        f.press('cross', 6); f.wait_frames(60)
    f.wait_frames(240)


def lobby(f):
    """pause menu -> Wireless Lobby, found by the menu's own strings (0xc2e24 adds the rows)"""
    f.press('start', 6); f.wait_frames(40)
    for k in range(3): f.press('down', 6); f.wait_frames(10)
    f.press('cross', 6)
    return until(lambda: f.read_u32(SES + 4) == 1, 10, 'the lobby is open')


def main():
    os.environ['COOP_PLAYERS'] = '1' if MODE == 'one' else '2'
    coop.launch(GAME)
    ps = [Fast.attach(45000 + k) for k in range(1, 2 if MODE == 'one' else 3)]
    for f in ps: hub(f)
    p1 = ps[0]
    T = {i: text(p1, i) for i in (360, 361, 362, 363, 364, 365, 1508, 1509, 1510, 1512, 1513, 1515, 1517, 1518, 1528)}
    print(T, flush=True)
    (one if MODE == 'one' else two)(ps, T)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'nothing checked' if OLD else 'FAIL', sum(res), len(res)), flush=True)
    return 0 if OLD or res and all(res) else 1


def one(ps, T):
    f = ps[0]; U, W = f.read_u32, f.write_u32
    lobby(f)
    if U(ST) == 0: shows(f, 'joining the network', T[1508])
    else: print('joining the network: over before the look, not checked', flush=True)
    until(lambda: U(ST) == 2, 20, 'the list')
    shows(f, 'list, no game', T[361])
    W(JOINING, 1); shows(f, 'list, join under way (set)', T[1510], [T[361]]); W(JOINING, 0)
    W(WRAP, 0); f.wait_frames(5); shows(f, 'list, network lost (set)', T[1509], [T[361]])
    for k in range(6): f.write(0x3acec0 + 0x58 * k, b'Player %d\0' % (k + 1))     # no search now: a list of six stays
    W(SES + 0x82c, 6); W(JOINING, 1); f.wait_frames(5); shows(f, 'list, six games (set)', T[1509])
    W(SES + 0x82c, 0); W(JOINING, 0); W(WRAP, 3); f.wait_frames(10)
    f.press('cross', 6); until(lambda: U(ST) == 1, 10, 'hosting')
    shows(f, 'hosting', T[360], [T[1512]])
    W(WRAP, 0); f.wait_frames(5); shows(f, 'hosting, network lost (set)', T[1509], [T[360]]); W(WRAP, 3)
    f.press('circle', 6); until(lambda: U(ST) == 2, 10, 'back to the list'); f.wait_frames(5)
    shows(f, 'back from hosting to the list', T[361], [T[1509], T[1510]])
    f.press('cross', 6); until(lambda: U(ST) == 1, 10, 'hosting again')
    # state = wanted state: the session update leaves it alone
    for name, st, err, want, never in (
            ('host, a player joined (set)', 3, 0, 362, [1513]), ('client, accepted (set)', 4, 0, 363, [1513]),
            ('error 1 WLAN off (set)', 5, 1, 1518, []), ('error 2 no network (set)', 5, 2, 1517, []),
            ('error 3 player gone (set)', 5, 3, 1528, []), ('error 4 not joined (set)', 5, 4, 364, [1515]),
            ('error 5 sleep mode (set)', 5, 5, 365, [1509])):
        W(ERR, err); W(WANT, st); W(ST, st); f.wait_frames(5)
        shows(f, name, T[want], [T[x] for x in never])


def two(ps, T):
    p1, p2 = ps
    for f in ps: lobby(f)
    for f in ps: until(lambda: f.read_u32(ST) == 2, 25, 'the list')
    p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    shows(p1, 'P1 hosts', T[360], [T[1512]])
    until(lambda: p2.read_u32(SES + 0x82c) == 1, 20, 'P2 finds the game')
    d = drawn(p2)
    if OLD: print('P2, a game in the list', d, flush=True)
    else: check('P2: a game in the list, no search line', T[361] not in d, drawn=d)
    p2.press('down', 6); p2.wait_frames(20)
    if os.environ.get('SHOTS'): p2.shot(os.path.join(os.environ['SHOTS'], 'p2_found.png'), method='window')
    # nobody answers: the host's CPU stands still while P2 joins
    p1.pausing = True; p1._send('cpu.stepping', {}); time.sleep(0.5); p2.press('cross', 6)
    shows(p2, 'P2 joins, no answer yet', T[1510], [T[361]])
    t = time.time(); watch(p2, (1509, 361))              # neither may show on the way to the error
    until(lambda: p2.read_u32(ST) == 5 or stopped(p2), 60, 'P2 gives up'); way = unwatch(p2)
    if not OLD: check('P2, no wrong text on the way to the error', way is None, drawn=way)
    print('gave up after %.1f s, error %d' % (time.time() - t, p2.read_u32(ERR)), flush=True)
    shows(p2, 'P2 gives up', T[364], [T[1515]])
    p1._send('cpu.resume', {}); time.sleep(0.5); p1.read_u32(ST); p1.pausing = False; p1._last_tick = None
    p2.press('circle', 6); until(lambda: p2.read_u32(SES + 4) == 0, 15, 'P2 leaves the error screen'); p2.wait_frames(60)
    while p2.menu_depth() > 0: p2.press('circle', 6); p2.wait_frames(40)      # the pause menu, if it is still open
    lobby(p2); until(lambda: p2.read_u32(ST) == 2 and p2.read_u32(SES + 0x82c) == 1, 40, 'P2 finds the game again')
    p2.press('down', 6); p2.wait_frames(20)
    for f, i in ((p1, 362), (p2, 363)): watch(f, (i, 1513))
    p2.press('cross', 6, wait=False); saw = [None, None]; t = time.time()
    while time.time() - t < 30 and None in saw:          # the first text of either state, on each console
        for k, f in enumerate(ps):
            if saw[k] is None and stopped(f): saw[k] = unwatch(f)
        time.sleep(0.05)
    for k, f in enumerate(ps):
        if saw[k] is None: unwatch(f)
    if OLD: print('P1 / P2 once connected', saw, flush=True)
    else: check('P1 is told that a player joined', saw[0] == T[362], drawn=saw[0]); check('P2 is told that it is connected', saw[1] == T[363], drawn=saw[1])
    until(lambda: all(f.read_u32(ST) == s and f.menu_depth() == 0 for f, s in ((p1, 3), (p2, 4))), 60, 'both in the game')
    check('both consoles are in the game', p1.read_u32(ST) == 3 and p2.read_u32(ST) == 4)
    time.sleep(5); killmine._kill(p1.pid if p1.pid else json.load(open(coop.SESSION))['players'][0]['pid'])
    until(lambda: p2.read_u32(ST) == 5, 60, 'P2 notices that P1 is gone'); p2.wait_frames(60)
    shows(p2, 'P1 is gone', T[1528])


if __name__ == '__main__':
    try: rc = main()
    finally: killmine.killmine()
    sys.exit(rc)

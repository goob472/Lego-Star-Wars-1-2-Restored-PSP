"""The lobby while the ad-hoc server is slow or gone (issue #215), with two emulators whose server is behind
work/net_src/adhoc_proxy.py; PROXY = its mode file. PASS/FAIL from the game's memory and the strings it draws.
In every case the picture must keep moving: the counter of finished pictures never stands still for STILL s.

  python check_netgone.py GAME_DIR refuse   the server is gone while number 1 hosts: it says so after several tries, not
                                            after one; the lobby can be left, also while it tries; then the lobby without a server
  python check_netgone.py GAME_DIR mute     the same with a server that takes the connection and never answers
  python check_netgone.py GAME_DIR nobody   the first way into the lobby, the server's address does not answer (ADHOC_IP=192.0.2.1)
  python check_netgone.py GAME_DIR late12   every answer of the server comes 12 s late while number 1 hosts and checks its network:
                                            it is not told that anything is lost, and number 2 joins its game afterwards
  python check_netgone.py GAME_DIR back     the server is gone for 3 s in the middle of a check and comes back: nothing is lost
  python check_netgone.py GAME_DIR silent12 the first way into the lobby, the server takes the connection and answers after 12 s only: this join
                                            and the next one work, and a game after them
  python check_netgone.py GAME_DIR exit     HOME > Exit Game while the lobby waits for a silent server: the game ends within NET_LOCK_MS
  python check_netgone.py GAME_DIR waypause Back on the list, while it tries, and on the error screen, START pressed or held down all the time;
                                            wayspot: the lobby opened by the spot on the Cantina's floor, where nothing is paused
"""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_netmsg_209 as N
from check_netwait import *
STILL = 0.5
OPEN = SES + 4
FAILS = symbol('net_ctl_failed', SYMS)


def proxy(m): open(os.environ['PROXY'], 'w').write(m)


def follow(f, secs, until_=lambda: False):
    """watch f for secs or until until_(): the longest time without a new frame, and what the session went through"""
    t = last = time.time(); n = f.read_u32(PICS); still = 0.0; way = []
    while time.time() - t < secs:
        k = f.read_u32(PICS); now = time.time()
        if k != n: n = k; last = now
        still = max(still, now - last)
        s = (f.read_u32(ST), f.read_u32(ERR) if f.read_u32(ST) == 5 else 0, f.read_u32(WRAP))
        if not way or way[-1][1:] != s: way.append((round(now - t, 1),) + s)
        if until_(): break
        time.sleep(0.03)
    return dict(still=round(still, 2), secs=round(time.time() - t, 1), way=way)


def moving(name, r, good=True, **kw): report(name, good and r['still'] < STILL, **r, **kw)


def tries(f):                        # joins that failed since the last call (net_fix.c N7)
    n = f.read_u32(FAILS); f.write_u32(FAILS, 0); return n


def say(f, i, secs=4):
    s, d = seen(f, (i, ), secs); return s == text(f, i)


def leave_(f, name):
    f.press('circle', 6, wait=False); r = follow(f, 20, lambda: f.read_u32(OPEN) == 0); moving(name, r, f.read_u32(OPEN) == 0)
    f.wait_frames(60)
    while f.menu_depth() > 0: f.press('circle', 6); f.wait_frames(40)


def hosting(ps):
    p1, p2 = ps; to_list(ps); p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')


def gone_(ps, m):
    p1, p2 = ps; hosting(ps); proxy(m)
    r = follow(p1, 100, lambda: p1.read_u32(ST) == 5)
    moving('the server is gone (%s): P1 stops hosting' % m, r, p1.read_u32(ST) == 5 and p1.read_u32(ERR) == 2)
    n = tries(p1); report('... after three tries, or 30 s without an answer', n == 3 or m == 'mute' and r['way'][-1][0] - next(w[0] for w in r['way'] if w[3] == 2) > 28, tries=n)
    report('... and says that the network is lost', say(p1, 1509))
    leave_(p1, 'P1 leaves the error screen')
    # P2 was on the list, and its game went from it: it tried too
    r = follow(p2, 60, lambda: p2.read_u32(ST) == 5); moving('P2, on the list, is told too', r, p2.read_u32(ERR) == 2)
    leave_(p2, 'P2 leaves the error screen')
    tries(p2); lobby(p2); r = follow(p2, 60, lambda: p2.read_u32(ST) == 5)
    moving('the lobby again, still no server: "Connect to network failed"', r, p2.read_u32(ERR) == 2, tries=tries(p2))
    report('... and says so', say(p2, 1517)); leave_(p2, 'P2 leaves')
    proxy('pass'); lobby(p2); r = follow(p2, 30, lambda: p2.read_u32(ST) == 2 and p2.read_u32(NET) == 1)
    moving('the server is back: the list', r, p2.read_u32(ST) == 2)
    leave_(p2, 'P2 leaves the list')
    lobby(p2); until(lambda: p2.read_u32(ST) == 2 and p2.read_u32(NET) == 1, 30, 'P2 is on the list'); proxy(m)
    r = follow(p2, 60, lambda: p2.read_u32(WRAP) == 2); time.sleep(0.5)
    moving('gone again, P2 tries', r, p2.read_u32(WRAP) == 2 or m == 'refuse', state=p2.read_u32(ST)); leave_(p2, 'P2 leaves while it tries')
    proxy('pass'); lobby(p2); r = follow(p2, 30, lambda: p2.read_u32(ST) == 2 and p2.read_u32(NET) == 1)
    moving('and gets back to the list', r, p2.read_u32(ST) == 2)


def refuse(ps): gone_(ps, 'refuse')
def mute(ps): gone_(ps, 'mute')


def nobody(ps):
    p1, p2 = ps; lobby(p1); r = follow(p1, 60, lambda: p1.read_u32(ST) == 5)
    moving('nobody answers: "Connect to network failed"', r, p1.read_u32(ERR) == 2, tries=tries(p1)); report('... and says so', say(p1, 1517))
    leave_(p1, 'P1 leaves')


def joined(ps, name):
    p1, p2 = ps; until(lambda: p2.read_u32(GAMES) == 1, 60, 'P2 finds the game')
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6)
    ok = until(lambda: ingame(ps), 60, 'both in the game'); report(name, ok)
    if ok: time.sleep(5); in_step(ps, name)


def late(ps, secs):
    p1, p2 = ps; hosting(ps); proxy('late %g' % secs)
    r = follow(p1, 60, lambda: p1.read_u32(WRAP) != 3); r2 = follow(p1, 15 + secs * 2, lambda: p1.read_u32(WRAP) == 3 or p1.read_u32(ST) == 5)
    r['way'] += r2['way']; r['still'] = max(r['still'], r2['still'])
    proxy('pass')
    moving('the server answers %g s late: P1 still hosts' % secs, r, all(w[1] == 1 for w in r['way']) and p1.read_u32(WRAP) == 3 and any(w[3] == 2 for w in r['way']))
    report('... and tells the player that it waits', say(p1, 360))
    joined(ps, 'P2 joins after that')


def back(ps):
    p1, p2 = ps; hosting(ps); follow(p1, 60, lambda: p1.read_u32(WRAP) == 4); proxy('refuse')
    r = follow(p1, 3); proxy('pass'); r2 = follow(p1, 20, lambda: p1.read_u32(WRAP) == 3); r['way'] += r2['way']; r['still'] = max(r['still'], r2['still'])
    moving('no server for 3 s in a check: P1 still hosts', r, p1.read_u32(ST) == 1 and p1.read_u32(WRAP) == 3)
    # P2 lost the server too. The game goes from its list after 10 s without an advert; then it checks at once and finds the game again
    gone = until(lambda: p2.read_u32(GAMES) == 0, 20, 'the game goes from P2\'s list'); r = follow(p2, 40, lambda: p2.read_u32(GAMES) == 1)
    moving('P2 finds the game again by itself', r, gone and p2.read_u32(GAMES) == 1); joined(ps, 'and joins')


def silent(ps, secs):
    p1, p2 = ps; proxy('mute'); lobby(p1); r = follow(p1, secs, lambda: p1.read_u32(ST) == 5); waiting = p1.read_u32(ST) != 5 and p1.read_u32(NET) != 1; proxy('pass')
    r2 = follow(p1, 40, lambda: p1.read_u32(ST) == 5 or p1.read_u32(ST) == 2 and p1.read_u32(NET) == 1); r['way'] += r2['way']; r['still'] = max(r['still'], r2['still'])
    moving('the server answers after %g s: P1 is on the list' % secs, r, waiting and p1.read_u32(ST) == 2, tries=tries(p1)); leave_(p1, 'P1 leaves')
    lobby(p1); r = follow(p1, 30, lambda: p1.read_u32(ST) == 2 and p1.read_u32(NET) == 1); moving('the next join', r, p1.read_u32(ST) == 2 and p1.read_u32(NET) == 1, tries=tries(p1))
    lobby(p2); until(lambda: p2.read_u32(ST) == 2 and p2.read_u32(NET) == 1, 30, 'the list of P2')
    p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); joined(ps, 'and a game')


def reached(f, a, secs, then=None, **regs):
    """stops f at the code address a, puts these registers there and lets it run on; after how long it got there, or None. then: the next address
    to stop at, set before it runs on"""
    f.pausing = True; f.call('cpu.breakpoint.add', address=N.BASE + a, enabled=True); t = time.time()
    while not stopped(f) and time.time() - t < secs: time.sleep(0.02)
    ok = stopped(f); d = round(time.time() - t, 1)
    for k, v in regs.items() if ok else (): f.call('cpu.setReg', name=k, value=v)
    f.call('cpu.breakpoint.remove', address=N.BASE + a)
    if then: f.call('cpu.breakpoint.add', address=N.BASE + then, enabled=True)
    if ok: f._send('cpu.resume', {})
    if ok and not then: time.sleep(0.1)
    f.pausing = False; f._last_tick = None; return d if ok else None


def home_exit(f, secs):
    """what HOME > Exit Game does: the exit callback 0x434a0 on the thread that registered it (it sleeps in the loop at 0x4357c). It waits for the
    network's lock and calls sceKernelExitGame (0x43504): after how long, or None"""
    if reached(f, 0x43584, 5, 0x43504, pc=N.BASE + 0x434a0, ra=N.BASE + 0x43584) is None: return None
    return reached(f, 0x43504, secs)


def exit_(ps):
    p1, p2 = ps; d = home_exit(p2, 12); report('HOME > Exit Game in the hub (the test itself works)', d is not None and d < 2, after=d)
    proxy('mute'); lobby(p1); r = follow(p1, 2); lock = p1.read_u32(NET); d = home_exit(p1, 15)
    report('HOME > Exit Game while the lobby waits for a silent server', lock != 1 and d is not None and d <= 9, after=d, net=lock, way=r['way'])


PAUSED = 0x25c258                      # the lobby was opened from the pause menu


def spot(f):
    """a character stands on the lobby's spot on the Cantina's floor (floor type 0x18, found by the loop before 0x156fcc)"""
    ok = reached(f, 0x157014, 10, s3=1) is not None and until(lambda: f.read_u32(SES + 4) == 1, 10, 'the lobby is open'); time.sleep(0.5); return ok


def ways(ps, from_pause):
    f = ps[0]; leaving = symbol('nm_leaving', SYMS); was = None
    if not from_pause:
        if area(f) != 176: to_diner((f, )); until(lambda: area(f) == 176 and f.read_u32(NEXT) == 0xffffffff, 60, 'the Cantina'); time.sleep(6)
    for state in ('list', 'trying', 'error'):
        for held in (False, True):
            name = '%s, from %s, START %s' % ({'list': 'Back on the list', 'trying': 'Back while it tries', 'error': 'Back on the error screen'}[state], 'the pause menu' if from_pause else 'the spot', 'held' if held else 'pressed')
            proxy('pass'); ok = lobby(f) if from_pause else spot(f)
            ok = ok and until(lambda: f.read_u32(ST) == 2 and f.read_u32(NET) == 1, 30, 'the list') and f.read_u32(PAUSED) == from_pause
            if state == 'trying': proxy('mute'); ok = ok and until(lambda: f.read_u32(WRAP) == 2, 60, 'it tries'); time.sleep(0.5)
            if state == 'error': proxy('refuse'); ok = ok and until(lambda: f.read_u32(ST) == 5, 100, 'the error screen'); time.sleep(1)
            seen_ = [0]; was = area(f); f._send('input.buttons.press', dict(button='circle', duration=6))

            def out(): seen_[0] += f.read_u32(leaving) != 0; return f.read_u32(SES + 4) == 0
            r = follow(f, 25, pressing(f, out, held=held)); f.hold('start', False); proxy('pass')
            moving(name, r, ok and f.read_u32(SES + 4) == 0, looks_while_leaving=seen_[0]); f.wait_frames(90); m = f.menu_depth()      # (a START that came after the end may have paused the game)
            for _ in range(4):
                if not f.menu_depth(): break
                f.press('circle', 6); f.wait_frames(50)
            report('... nothing is left of it, the game goes on', not f.menu_depth() and f.read_u32(leaving) == 0 and area(f) == was and walks(f), menus_after=m, area=area(f))


def main():
    ONE = MODE in ('nobody', 'waypause', 'wayspot'); os.environ['COOP_PLAYERS'] = '1' if ONE else '2'; coop.launch(GAME)
    ps = [Fast.attach(45000 + k) for k in range(1, int(os.environ['COOP_PLAYERS']) + 1)]
    for f in ps: f.call('broadcast.config.set', disallowed={'logger': True})
    for f in ps: hub(f)
    if len(ps) == 1: ps.append(None)
    late(ps, float(MODE[4:])) if MODE.startswith('late') else silent(ps, float(MODE[6:])) if MODE.startswith('silent') else {'exit': exit_, 'waypause': lambda q: ways(q, True), 'wayspot': lambda q: ways(q, False), 'refuse': refuse, 'mute': mute, 'nobody': nobody, 'back': back}[MODE](ps)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if N.res and all(N.res) else 'FAIL', sum(N.res), len(N.res)), flush=True)
    return 0 if N.res and all(N.res) else 1


if __name__ == '__main__':
    try: rc = main()
    finally: killmine.killmine()
    sys.exit(rc)

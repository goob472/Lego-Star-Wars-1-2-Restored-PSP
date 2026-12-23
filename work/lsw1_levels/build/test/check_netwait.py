"""The two ad-hoc cases #209 left open, both caused for real with two emulators (tools/harness/coop.py; number 1 runs the
ad-hoc server). PASS/FAIL from the strings the game hands to its text draw and from its memory, no screenshot.

  python check_netwait.py GAME_DIR wait     in a co-op game one console's CPU stands still: the other says that it waits,
                                            only then; both go on in step; a console that stays away still ends the game
  python check_netwait.py GAME_DIR alive    the lobby's check of the network with the server alive: not seen, and joining works
  python check_netwait.py GAME_DIR join0.5  number 2 joins 0.5 s after number 1, hosting, began such a check
  python check_netwait.py GAME_DIR create   number 2 chooses Create Game the moment its check leaves the network; back: hosting,
                                            it goes back to the list then; leave: it leaves the lobby during a check
  python check_netwait.py GAME_DIR host     number 1 is closed and the server with it (no event reaches the game): number 2,
                                            hosting, says that the network is lost, and can leave
  python check_netwait.py GAME_DIR list     the same on the list; then the lobby again without a server
  add `old` for a build without this: prints what it shows, checks nothing. SHOTS=folder: window pictures for the layout.
"""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_netmsg_209 as N
from check_netmsg_209 import coop, killmine, Fast, check, cstr, hub, lobby, stopped, text, until, unwatch, watch, SES, ST, WANT, NET, ERR, WRAP, OLD, GAME, MODE
FRAME = 0x25c0e4                      # the co-op frame counter
GAMES = SES + 0x82c


def halt(f): f.pausing = True; f._send('cpu.stepping', {}); time.sleep(0.3)
def go(f): f._send('cpu.resume', {}); time.sleep(0.3); f.read_u32(ST); f.pausing = False; f._last_tick = None


def shot(f, name):
    if os.environ.get('SHOTS'): f.shot(os.path.join(os.environ['SHOTS'], name + '.png'), method='window')


def seen(f, ids, secs):
    """the first of these texts drawn within secs, and after how long"""
    watch(f, ids); t = time.time()
    while time.time() - t < secs and not stopped(f): time.sleep(0.05)
    d = time.time() - t; return unwatch(f), d


def report(name, good, **kw):
    if OLD: print('%-52s %s' % (name, kw), flush=True)
    else: check(name, good, **kw)


def ingame(ps): return all(f.read_u32(ST) == s and f.menu_depth() == 0 for f, s in zip(ps, (3, 4)))


def connect(ps):
    p1, p2 = ps
    for f in ps: lobby(f)
    for f in ps: until(lambda: f.read_u32(ST) == 2, 25, 'the list')
    p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6)
    until(lambda: ingame(ps), 60, 'both in the game')


def places(f):
    b = f.read_u32(0x25c558); return [f.read(b + i * 0xf68 + 0x6c, 12).hex() for i in range(2)]


def walk(ps, on):                      # away from the bar and back: its shop opens a menu, and then nobody walks
    for f, d in zip(ps, ((1, -0.4), (1, -0.2))): f.stick(d[0] * on, d[1] * on)


def in_step(ps, name, way=1):
    """both players walk: the frame counters run on together, and on one same frame both consoles have both at the same place"""
    old = places(ps[0]); walk(ps, way); a = [f.read_u32(FRAME) for f in ps]; time.sleep(3); b = [f.read_u32(FRAME) for f in ps]
    report(name + ': both run on', all(y - x > 30 for x, y in zip(a, b)) and abs(b[0] - b[1]) < 12, frames=[y - x for x, y in zip(a, b)])
    for f in ps: f.pausing = True; f.call('cpu.breakpoint.add', address=N.BASE + 0x128c7c, enabled=True)
    time.sleep(0.6); c = [f.read_u32(FRAME) for f in ps]
    for k in range(60):
        if c[0] == c[1] and all(stopped(f) for f in ps): break
        i = 0 if c[0] < c[1] else 1
        for f in ((ps[i],) if stopped(ps[i]) else (ps[1 - i],)): f._send('cpu.resume', {})
        time.sleep(0.15); c = [f.read_u32(FRAME) for f in ps]
    p = [places(f) for f in ps]; moved = [x != y for x, y in zip(old, p[0])]
    for f in ps: f.call('cpu.breakpoint.remove', address=N.BASE + 0x128c7c)
    for f in ps: go(f)
    report(name + ': same frame, same places', c[0] == c[1] and p[0] == p[1] and all(moved) and not ps[0].menu_depth(), frame=c, moved=moved, menu=ps[0].menu_depth())
    walk(ps, 0)


def wait(ps):
    p1, p2 = ps; connect(ps); time.sleep(6)
    for f in ps: watch(f, (366, )) if not OLD else None
    t = time.time(); p1.press('right', 60, wait=False); time.sleep(15)
    if not OLD: check('15 s of play: nobody says that he waits', not any(stopped(f) for f in ps)); [unwatch(f) for f in ps]
    for a, b, n in ((p1, p2, 'P1 stands still, P2'), (p2, p1, 'P2 stands still, P1')):
        halt(a); ids = (366, ) if not OLD else (1523, 1528)
        s, d = seen(b, ids, 6); time.sleep(1.5); fr = b.read_u32(FRAME)
        shot(b, 'wait_' + n[-2:]); time.sleep(0.5)
        report(n + ' says that it waits', s == text(b, 366) and 1.0 < d < 3.5, drawn=s, after=round(d, 1))
        report(n + ' really waits', b.read_u32(FRAME) == fr and b.read_u32(ST) != 5)
        go(a); time.sleep(2); in_step(ps, n, 1 if a is p1 else -1)
        time.sleep(1); shot(b, 'after_' + n[-2:])
    halt(p1); t = time.time(); until(lambda: p2.read_u32(ST) == 5, 40, 'P2 gives up')
    report('P1 stays away: the game ends as before', p2.read_u32(ERR) == 3 and 15 < time.time() - t < 30, after=round(time.time() - t, 1))
    go(p1)


def to_list(ps):
    for f in ps: lobby(f)
    for f in ps: until(lambda: f.read_u32(ST) == 2 and f.read_u32(NET) == 1, 25, 'the list')


def rejoins(f, other=None, times=1):
    """until f has left and joined the network so often and 3 s went by (a watch() slows its clock down: 120 s at most for
    each); how often, the longest time out of it, and when other did not see a game (seconds from the
    start; three reads, because 0x207310 counts the list anew from 0 on every update)"""
    n, longest, since, t, last, lost = 0, 0.0, None, time.time(), None, []
    while time.time() - t < 120 * times and not stopped(f) and not (last and n >= times and not since and time.time() - last > 3):
        out = f.read_u32(WRAP) != 3
        if out and since is None: since = time.time(); n += 1
        if not out and since: longest = max(longest, time.time() - since); since = None; last = time.time()
        if other and all(other.read_u32(GAMES) != 1 for _ in range(3)): lost.append((round(time.time() - t, 1), other.read_u32(WRAP), f.read_u32(WRAP)))
        time.sleep(0.25)           # reading more often slows the emulator down to a crawl
    return dict(times=n, longest=round(longest, 1), back=since is None, game_lost=lost, secs=round(time.time() - t))


def alive(ps):
    p1, p2 = ps; to_list((p2, )); words = (1508, 1509, 1517)
    watch(p2, words); r = rejoins(p2); w = unwatch(p2)
    report('empty list: checked, nothing shown', r['times'] == 1 and r['back'] and w is None, drawn=w, **r)
    r = rejoins(p2, times=2); report('empty list: twice more', r['times'] == 2 and r['back'] and p2.read_u32(ST) == 2 and r['secs'] > 45, **r)
    lobby(p1); until(lambda: p1.read_u32(ST) == 2 and p1.read_u32(NET) == 1, 25, 'the list'); p1.press('cross', 6)
    until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')
    watch(p1, words); r = rejoins(p1, p2); w = unwatch(p1)
    report('hosting: checked, nothing shown, still on the list', r['times'] == 1 and r['back'] and not r['game_lost'] and w is None and p1.read_u32(ST) == 1, drawn=w, **r)
    r = rejoins(p1, p2, 2); report('hosting: twice more', r['times'] == 2 and r['back'] and not r['game_lost'] and p1.read_u32(ST) == 1 and r['secs'] > 45, **r)
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6); until(lambda: ingame(ps), 60, 'both in the game')
    report('joining works after that', ingame(ps)); time.sleep(5); in_step(ps, 'after a check')


def join(ps, after):
    """P2 chooses the game while P1, hosting, is out of the network: `after` seconds from the start of its check"""
    p1, p2 = ps; to_list(ps); p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game'); p2.press('down', 6); p2.wait_frames(20)
    until(lambda: p1.read_u32(WRAP) != 3, 60, 'P1 checks the network'); time.sleep(after); w = p1.read_u32(WRAP); p2.press('cross', 6)
    ok = until(lambda: ingame(ps), 60, 'both in the game')
    report('joined %.1f s into the check' % after, ok, wrapper=w)
    if ok: time.sleep(5); in_step(ps, 'after that')


def create(ps, back=False):
    """P2 chooses Create Game (or, hosting, Back) in the very moment its check leaves the network: PPSSPP makes no socket then"""
    p1, p2 = ps; to_list(ps); SOCK = 0x34b8e0
    if back: p2.press('cross', 6); until(lambda: p2.read_u32(ST) == 1, 10, 'P2 hosts')
    p2.pausing = True; p2.call('cpu.breakpoint.add', address=N.BASE + 0x551cc, enabled=True)
    until(lambda: stopped(p2), 60, 'P2 checks the network')
    p2.call('cpu.breakpoint.remove', address=N.BASE + 0x551cc); p2.write_u32(WANT, 2 if back else 1); go(p2)
    seen_ = set(); t = time.time()
    while time.time() - t < 5: seen_.add(p2.read_u32(SOCK)); time.sleep(0.1)
    name = 'Back' if back else 'Create Game'
    report(name + ' as the check begins: the state follows, a socket is there', p2.read_u32(ST) == p2.read_u32(WANT) == (2 if back else 1) and p2.read_u32(SOCK) < 256 and 0xffffffff in seen_,
           sockets=sorted(seen_), before_table=[p2.read_u32(x) for x in (0x2a7b70, 0x2a7b74)])     # (0x5549c(-1) reads these two: 0 = harmless)
    if back: p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    a = p2 if back else p1; ok = until(lambda: a.read_u32(GAMES) == 1, 20, 'the game is found')
    report(name + ': the other one\'s list is right after it', ok)


def leave(ps):
    """P2 leaves the lobby while its check is under way: out in time, and the lobby works again"""
    p1, p2 = ps; to_list(ps); until(lambda: p2.read_u32(WRAP) != 3, 60, 'P2 checks the network'); t = time.time(); p2.press('circle', 6)
    ok = until(lambda: p2.read_u32(SES + 4) == 0, 15, 'P2 leaves the lobby'); report('left during a check', ok, secs=round(time.time() - t, 1))
    p2.wait_frames(60)
    while p2.menu_depth() > 0: p2.press('circle', 6); p2.wait_frames(40)
    to_list((p2, )); p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    report('the lobby again: finds the game', until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game'))


def close_p1(p1): killmine._kill(p1.pid or json.load(open(coop.SESSION))['players'][0]['pid'])


def host(ps):
    p1, p2 = ps; to_list(ps); p2.press('cross', 6); until(lambda: p2.read_u32(ST) == 1, 10, 'P2 hosts')
    until(lambda: p1.read_u32(GAMES) == 1, 20, 'P1 finds the game'); close_p1(p1)
    gone(p2, 'hosting', 50)


def list_(ps):
    p1, p2 = ps; to_list(ps); p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts')
    until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game'); close_p1(p1)
    gone(p2, 'on the list', 30)
    lobby(p2); s, d = seen(p2, (1509, 1517), 90)
    report('the lobby again, still no server: LSW2\'s own text', s == text(p2, 1517), drawn=s, after=round(d, 1))


def gone(f, where, secs):
    s, d = seen(f, (1509, ), secs)
    report('the server is gone: P2, %s, says it' % where, s == text(f, 1509), drawn=s, after=round(d, 1), game_thinks=f.read_u32(WRAP))
    print('   on the screen:', N.drawn(f), flush=True); shot(f, 'loss_' + where.split()[-1])
    t = time.time(); f.press('circle', 6)
    if OLD and f.read_u32(WANT) == 2 and where == 'hosting': f.wait_frames(20); f.press('circle', 6)
    until(lambda: f.read_u32(SES + 4) == 0, 20, 'P2 leaves the lobby')
    report('P2 can leave', f.read_u32(SES + 4) == 0 and time.time() - t < 10, after=round(time.time() - t, 1))
    f.wait_frames(60)
    while f.menu_depth() > 0: f.press('circle', 6); f.wait_frames(40)


def main():
    os.environ['COOP_PLAYERS'] = '2'; coop.launch(GAME)
    ps = [Fast.attach(45001), Fast.attach(45002)]
    for f in ps: f.call('broadcast.config.set', disallowed={'logger': True})      # a log line may hold raw bytes: no valid JSON
    for f in ps: hub(f)
    print('text 366:', text(ps[0], 366), flush=True)
    join(ps, float(MODE[4:])) if MODE.startswith('join') else {'create': create, 'back': lambda q: create(q, True), 'leave': leave, 'wait': wait, 'alive': alive, 'host': host, 'list': list_}[MODE](ps)
    print('RESULT: %s (%d of %d checks)' % ('nothing checked' if OLD else 'PASS' if N.res and all(N.res) else 'FAIL', sum(N.res), len(N.res)), flush=True)
    return 0 if OLD or N.res and all(N.res) else 1


if __name__ == '__main__':
    try: rc = main()
    finally: killmine.killmine()
    sys.exit(rc)

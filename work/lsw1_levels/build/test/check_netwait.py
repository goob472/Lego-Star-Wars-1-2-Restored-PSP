"""The two ad-hoc cases #209 left open, both caused for real with two emulators (tools/harness/coop.py; number 1 runs the
ad-hoc server). PASS/FAIL from the strings the game hands to its text draw and from its memory, no screenshot.

  python check_netwait.py GAME_DIR wait     in a co-op game one console's CPU stands still: the other says that it waits,
                                            only then; both go on in step; a console that stays away still ends the game
  python check_netwait.py GAME_DIR load     both go to another level, and one console stands still at each of the points where they
                                            wait for each other: the other says that it waits there too; then it stays away: lost
  python check_netwait.py GAME_DIR langs    the message in each language (look at the pictures: SHOTS=)
  python check_netwait.py GAME_DIR texts    all new texts in all languages on the list screen, inside the picture (SHOTS=)
  python check_netwait.py GAME_DIR save     the same where the host's save block is sent at a join; savelost: the other one stays away;
                                            fadelost: it is gone the moment a level change was chosen
  python check_netwait.py GAME_DIR version  number 1 is in the lobby of another version: number 2 is told, on the list and hosting
  python check_netwait.py GAME_DIR set6,2   number 1 has Co-op Input Delay 6 frames, number 2 has 2 (also 4, and 0, 1, 128: older saves): they meet all the same
  python check_netwait.py GAME_DIR quit     Quit in a game with another player, and a new game after it; quitsilent: the other one says nothing any
                                            more; quitno: No first, then the next Quit waits for its own answer
  python check_netwait.py GAME_DIR hubs176,59  number 1 is in the Cantina (176) when they meet, number 2 in the Diner (59);
                                            20 to 24 Mos Eisley in free roam, 1059 the Diner right after an LSW1 level
  python check_netwait.py GAME_DIR twice    a second session after a Quit and a third one after a loss, from different hubs
  python check_netwait.py GAME_DIR crowdjoin  a character of the Cantina's crowd, picked alone, is still being loaded when the session begins;
                                            crowdjoin2 number 2 loads it, crowdjoin8 and crowdjoin28 for 8 s
  python check_netwait.py GAME_DIR presses  short presses in the menus and the shop, on both consoles; scenequit, scenelost: a second game after one left or lost
                                            in a cutscene
                                            (any mode with FRAMES=6: with that Co-op Input Delay)
  python check_netwait.py GAME_DIR five     five level changes in a row on a slow link (LINKFILE=)
  python check_netwait.py GAME_DIR single   one console alone: START in the menus, the shop and a cutscene, Quit
  python check_netwait.py GAME_DIR optfit   the Options row in every language, inside the picture (SHOTS=)
  python check_netwait.py GAME_DIR optchange  Co-op Input Delay chosen in the pause menu in the middle of a game, then a new level
  python check_netwait.py GAME_DIR alive    the lobby's check of the network with the server alive: not seen, and joining works
  python check_netwait.py GAME_DIR join0.5  number 2 joins 0.5 s after number 1, hosting, began such a check
  python check_netwait.py GAME_DIR create   number 2 chooses Create Game the moment its check leaves the network; back: hosting,
                                            it goes back to the list then; leave: it leaves the lobby during a check
  python check_netwait.py GAME_DIR host     number 1 is closed and the server with it (no event reaches the game): number 2,
                                            hosting, says that the network is lost, and can leave
  python check_netwait.py GAME_DIR list     the same on the list; then the lobby again without a server
  add `old` for a build without this: prints what it shows, checks nothing. SHOTS=folder: window pictures for the layout.
"""
import json, math, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_netmsg_209 as N
from check_netmsg_209 import coop, killmine, Fast, check, cstr, hub, lobby, stopped, text, until, unwatch, watch, SES, ST, WANT, NET, ERR, WRAP, OLD, GAME, MODE
from fast import symbol
FRAME = 0x25c0e4                      # the co-op frame counter
GAMES = SES + 0x82c
PICS = 0x2db8bc                       # +1 for every finished picture (0x8a3c)
SYMS = os.path.join(HERE, '..', '..', '..', 'inject', 'out_lsw1', 'blob_symbols.txt')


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


def walk(ps, on):                      # away from the bar, or back
    for f, d in zip(ps, ((1, -0.4), (1, -0.2))): f.stick(d[0] * on, d[1] * on)


def walk_back(ps, old):
    """each player to the place where he was, by his place and not by time: the camera looks about 12 degrees past the room's axis, and walls
    push a player aside, so the same time there and back leaves him nearer to the bar each time"""
    xz = lambda h: (struct.unpack('<f', bytes.fromhex(h[:8]))[0], struct.unpack('<f', bytes.fromhex(h[16:]))[0]); to = [xz(h) for h in old]; t = time.time(); left = {0, 1}
    while left and time.time() - t < 4:
        for i, h in enumerate(places(ps[0])):
            if i not in left: continue
            q = xz(h); x, z = to[i][0] - q[0], to[i][1] - q[1]; d = math.hypot(x, z)
            if d < 0.12: ps[i].stick(0, 0); left.discard(i)
            else: ps[i].stick((x * 0.978 - z * 0.208) / d, (x * 0.208 + z * 0.978) / d)
        time.sleep(0.02)
    walk(ps, 0)


def opt_byte(frames): return 0x10 + frames if frames in (2, 4, 6) else frames           # net_delay.c OPT_FRAMES; others: as an older save has it
def frames_of(byte): return byte - 0x10 if byte in (0x12, 0x14, 0x16) else 2            # ... FRAMES_DEFAULT


SAVE, SAVE_N, SAVE_OPT = 0x36e880, 0x408, 0x36e88d        # the save block; each player keeps his own Co-op Input Delay in it


def saves_differ(ps):
    a, b = (f.read(SAVE, SAVE_N) for f in ps); return [hex(SAVE + i) for i in range(SAVE_N) if a[i] != b[i] and SAVE + i != SAVE_OPT]


def in_step(ps, name, save=False):
    """both players walk: the frame counters run on together, and on one same frame both consoles have both at the same place.
    Away from the bar, back to where they were, and away again until the consoles are stopped; afterwards back: the bar's shop
    opens a menu in which nobody walks, and any step towards it that is left over adds up"""
    old = places(ps[0]); a = [f.read_u32(FRAME) for f in ps]
    walk(ps, 1); time.sleep(1); walk_back(ps, old); walk(ps, 1); time.sleep(1)
    b = [f.read_u32(FRAME) for f in ps]
    report(name + ': both run on', all(y - x > 30 for x, y in zip(a, b)) and abs(b[0] - b[1]) < 12, frames=[y - x for x, y in zip(a, b)])
    for f in ps: f.pausing = True; f.call('cpu.breakpoint.add', address=N.BASE + 0x128c7c, enabled=True)
    time.sleep(0.6); c = [f.read_u32(FRAME) for f in ps]
    for k in range(60):
        if c[0] == c[1] and all(stopped(f) for f in ps): break
        i = 0 if c[0] < c[1] else 1
        for f in ((ps[i],) if stopped(ps[i]) else (ps[1 - i],)): f._send('cpu.resume', {})
        time.sleep(0.15); c = [f.read_u32(FRAME) for f in ps]
    p = [places(f) for f in ps]; r = [f.read_u32(0x25c2d8) for f in ps]; moved = [x != y for x, y in zip(old, p[0])]
    d = saves_differ(ps) if save and c[0] == c[1] else None
    for f in ps: f.call('cpu.breakpoint.remove', address=N.BASE + 0x128c7c)
    for f in ps: go(f)
    if save: report(name + ': the same save block, studs too', d == [], differs=d[:12] if d is not None else 'not on one frame')
    report(name + ': same frame, same places, same random state', c[0] == c[1] and p[0] == p[1] and r[0] == r[1] and all(moved) and not ps[0].menu_depth(), frame=c, moved=moved, menu=ps[0].menu_depth(), **({} if p[0] == p[1] and r[0] == r[1] else dict(random=[hex(x) for x in r], places=[[[round(v, 3) for v in struct.unpack('<3f', bytes.fromhex(h))] for h in q] for q in p])))
    walk_back(ps, old)


def wait(ps):
    p1, p2 = ps; connect(ps); time.sleep(6)
    for f in ps: watch(f, (366, )) if not OLD else None
    t = time.time(); p1.press('right', 60, wait=False); time.sleep(2); p1.press('left', 60, wait=False); time.sleep(13)
    if not OLD: check('15 s of play: nobody says that he waits', not any(stopped(f) for f in ps)); [unwatch(f) for f in ps]
    for a, b, n in ((p1, p2, 'P1 stands still, P2'), (p2, p1, 'P2 stands still, P1')):
        halt(a); ids = (366, ) if not OLD else (1523, 1528)
        s, d = seen(b, ids, 6); time.sleep(1.5); fr = b.read_u32(FRAME)
        shot(b, 'wait_' + n[-2:]); time.sleep(0.5)
        report(n + ' says that it waits', s == text(b, 366) and 1.0 < d < 3.5, drawn=s, after=round(d, 1))
        report(n + ' really waits', b.read_u32(FRAME) == fr and b.read_u32(ST) != 5)
        go(a); time.sleep(2); in_step(ps, n)
        time.sleep(1); shot(b, 'after_' + n[-2:])
    halt(p1); t = time.time(); until(lambda: p2.read_u32(ST) == 5, 40, 'P2 gives up')
    report('P1 stays away: the game ends as before', p2.read_u32(ERR) == 3 and 15 < time.time() - t < 30, after=round(time.time() - t, 1))
    go(p1)


BARRIER, NEXT = 0x208034, 0x25c420      # the wait for each other before and after a level is loaded; the level to go to


def area(f): p = f.read_u32(0x25c4a0); return f.read_u32(p + 0x11c) if 0x08800000 <= p < 0x0c000000 else -1


def to_diner(ps):
    """the pause menu's own entry (work/lsw1_levels/src/lsw1_pausediner.c), chosen by P1"""
    p1 = ps[0]; p1.press('start', 6)
    if not until(lambda: all(f.menu_depth() > 0 for f in ps), 10, 'paused'): return
    time.sleep(1)
    for _ in range(min(p1.read_u32(symbol('lsw1_pd_index', SYMS)), 9)): p1.press('down', 6); p1.wait_frames(18)
    p1.press('cross', 6, wait=False)


def load(ps):
    p1, p2 = ps; connect(ps); time.sleep(6); was = area(p1); n = 0
    p2.pausing = True; p2.call('cpu.breakpoint.add', address=N.BASE + BARRIER, enabled=True); to_diner(ps); t = time.time()
    while time.time() - t < 60 and not (n and area(p1) not in (-1, was) and p1.read_u32(NEXT) == 0xffffffff):
        if not stopped(p2): time.sleep(0.05); continue
        n += 1; s, d = seen(p1, (366, ), 12); time.sleep(1); shot(p1, 'load_%d' % n)
        report('P2 stands still at barrier %d, P1 says that it waits' % n, s == text(p1, 366), drawn=s, after=round(d, 1)); p2._send('cpu.resume', {}); time.sleep(0.2)
    p2.call('cpu.breakpoint.remove', address=N.BASE + BARRIER)
    if stopped(p2): p2._send('cpu.resume', {})
    p2.read_u32(ST); p2.pausing = False; p2._last_tick = None
    ok = until(lambda: all(area(f) not in (-1, was) and f.read_u32(NEXT) == 0xffffffff for f in ps), 60, 'both in the new level')
    report('both go on into the new level', ok and n >= 2, barriers=n); time.sleep(6); in_step(ps, 'after the load')
    was = area(p1); p2.pausing = True; p2.call('cpu.breakpoint.add', address=N.BASE + BARRIER, enabled=True); to_diner(ps)
    until(lambda: stopped(p2), 30, 'P2 stands still at a barrier'); s, d = seen(p1, (1509, 1528), 45)
    report('P2 stays away: P1 says that the other one is lost', s == text(p1, 1528), drawn=s, after=round(d, 1), state=p1.read_u32(ST), error=p1.read_u32(ERR))
    time.sleep(10); k = p1.read_u32(PICS); time.sleep(2)
    report('... and its game goes on', p1.read_u32(PICS) - k > 30, pictures=p1.read_u32(PICS) - k, menu=p1.menu_depth(), area=(was, area(p1)))
    d = N.drawn(p1); shot(p1, 'load_lost'); report('... with the message on its screen', text(p1, 1528) in d, drawn=d)


def langs(ps):
    """the message in every language of src/text_netmsg.json, put into the game's text table in turn (its own language is the disc's)"""
    p1, p2 = ps; connect(ps); time.sleep(6); room, slot = p1.read_u32(0x36ef68 + 4 * 365), 0x36ef68 + 4 * 366
    for lang, t in json.load(open(os.path.join(HERE, '..', '..', 'src', 'text_netmsg.json'), encoding='utf-8'))['366'].items():
        p1.write(room, t.encode('utf-8') + b'\0'); p1.write_u32(slot, room); halt(p2); s, d = seen(p1, (366, ), 8); time.sleep(1); shot(p1, 'lang_' + lang)
        report('the message in ' + lang, s == t, drawn=s); go(p2); time.sleep(2)
    in_step(ps, 'after that')


def texts(ps):
    """every new text in every language on the list screen, at the size all of them have (SHOTS= and a renderer): inside the picture, and
    look at the pictures for the special characters"""
    f = ps[1]; to_list((f, )); T = json.load(open(os.path.join(HERE, '..', '..', 'src', 'text_netmsg.json'), encoding='utf-8'))
    room, slot = f.read_u32(0x36ef68 + 4 * 365), 0x36ef68 + 4 * 361
    from PIL import Image, ImageChops
    f.write(room, b' \0'); f.write_u32(slot, room); f.wait_frames(20); shot(f, 'text_none'); none = Image.open(os.path.join(os.environ['SHOTS'], 'text_none.png')).convert('L')
    for i, langs_ in T.items():
        for lang, t in langs_.items():
            f.write(room, t.encode('utf-8') + b'\0'); f.wait_frames(12); n = 'text_%s_%s' % (i, lang); shot(f, n)
            d = ImageChops.difference(Image.open(os.path.join(os.environ['SHOTS'], n + '.png')).convert('L').crop((0, 150, 480, 272)), none.crop((0, 150, 480, 272))).point(lambda v: 255 if v > 90 else 0).getbbox()
            report('text %s in %s is inside the picture' % (i, lang), d is not None and d[0] >= 6 and d[2] <= 474, box=d)


def save(ps, stays=False):
    """P2 stands still where the host's save block is sent to it, right after it has joined (0x208264)"""
    p1, p2 = ps; to_list(ps); p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6); p2.pausing = True; p2.call('cpu.breakpoint.add', address=N.BASE + 0x208264, enabled=True)
    ok = until(lambda: stopped(p2), 30, 'P2 gets the save block'); s, d = seen(p1, (366, ), 12); time.sleep(1); shot(p1, 'save')
    report('P2 stands still at the save block, P1 says that it waits', ok and s == text(p1, 366), drawn=s, after=round(d, 1))
    if stays:
        s, d = seen(p1, (1509, 1528), 45); report('P2 stays away: P1 says that the other one is lost', s == text(p1, 1528), drawn=s, after=round(d, 1))
        for t in (3, 10):
            time.sleep(t); k = p1.read_u32(PICS); time.sleep(2); k = p1.read_u32(PICS) - k; d = N.drawn(p1); shot(p1, 'save_lost%d' % t)
            report('... its game goes on, with the message (after %d s)' % t, k > 30 and text(p1, 1528) in d, drawn=d, state=p1.read_u32(ST), menu=p1.menu_depth(), area=area(p1), pictures=k)
        alone(p1); return
    p2.call('cpu.breakpoint.remove', address=N.BASE + 0x208264); go(p2)
    ok = until(lambda: ingame(ps), 60, 'both in the game'); report('both go on into the game', ok)
    if ok: time.sleep(5); in_step(ps, 'after that')


def settings(ps, own):
    """each player has his own Co-op Input Delay (2, 4 or 6 frames, or a byte of an older save): they meet, play with the host's, and keep their own"""
    OPT = 0x36e88d; own = [opt_byte(v) for v in own]; now = lambda n: [f.read_u32(symbol(n, SYMS)) for f in ps]
    for f, v in zip(ps, own): f.call('memory.write_u8', address=N.BASE + OPT, value=v)
    connect(ps); report('they find each other and play', ingame(ps), settings=own, group=group(ps[0])); time.sleep(3)
    first = now('net_delay_now'); time.sleep(20); last = now('net_delay_now')
    report('both with the host\'s setting, all the time', first == last == [frames_of(own[0])] * 2, delay=(first, last))
    report('each keeps his own', [f.read(OPT, 1)[0] for f in ps] == own); in_step(ps, 'after that')


def group(f): return f.read(SES + 0x6c, 8).decode('latin1')


def version(ps):
    """P1 is another version of the game (its lobby's name is changed to 0.7.3's, unless it is one: GAME2 of the Mac's launcher): P2 is told"""
    p1, p2 = ps
    if not p2.read_u32(0x36ef68 + 4 * 367):    # game files from before this text
        room = p2.read_u32(0x36ef68 + 4 * 365); p2.write(room, b'A player here has another version of the game.\0'); p2.write_u32(0x36ef68 + 4 * 367, room)
    to_list((p2, )); s, d = seen(p2, (367, ), 8); report('nobody else there: nothing about versions', s is None, group=group(p2))
    mine = p2.read(SES + 0x71, 3) + b'\0'; base, size = 0x3ad700, 0x90000; at = p1.read(base, size).find(mine)
    if at >= 0: p1.write(base + at, b'NT0\0')
    lobby(p1); until(lambda: p1.read_u32(ST) == 2 and p1.read_u32(NET) == 1, 25, 'the list of P1')
    t = time.time(); other = symbol('net_ctl_other', SYMS); ok = until(lambda: p2.read_u32(other) == 1, 45, 'a check finds it'); t = time.time() - t; s, d = seen(p2, (367, ), 12)      # (watching every text all the time slows the game's clock)
    report('P2, on the list, is told within a check', ok and s == text(p2, 367) and group(p1) != group(p2), drawn=s, after=round(t, 1), groups=(group(p1), group(p2))); shot(p2, 'version_list')
    p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); time.sleep(12); report('neither sees the other\'s game', p2.read_u32(GAMES) == 0)
    s, d = seen(p2, (361, ), 12); report('... in turns with the usual line', s == text(p2, 361))
    p2.press('cross', 6); until(lambda: p2.read_u32(ST) == 1, 10, 'P2 hosts'); s, d = seen(p2, (367, ), 12); report('told while hosting too', s == text(p2, 367), drawn=s); shot(p2, 'version_host')
    p1.press('circle', 6); until(lambda: p1.read_u32(ST) == 2, 10, 'P1 is on the list'); p1.press('circle', 6); until(lambda: p1.read_u32(SES + 4) == 0, 15, 'P1 is out')
    ok = until(lambda: p2.read_u32(other) == 0, 45, 'a check without it'); s, d = seen(p2, (367, ), 9); report('it leaves: nothing about it any more', ok and s is None and p2.read_u32(ST) == 1, drawn=s)


def fadelost(ps):
    """P2 is gone the moment a level change has been chosen: P1 gets into the new level alone, with the message"""
    p1, p2 = ps; connect(ps); time.sleep(6); was = area(p1); to_diner(ps); ok = until(lambda: p1.read_u32(NEXT) != 0xffffffff, 10, 'the change is asked for'); halt(p2)
    until(lambda: p1.read_u32(ST) == 5, 40, 'P1 gives up'); ok = until(lambda: area(p1) not in (-1, was) and p1.read_u32(NEXT) == 0xffffffff, 40, 'P1 is in the new level')
    time.sleep(4); d = N.drawn(p1); shot(p1, 'fade_lost'); report('lost during a level change: P1 is in the new level, with the message', ok and text(p1, 1528) in d, drawn=d, area=(was, area(p1)))
    alone(p1)


def still(f, pred, secs):
    """until pred() is true: whether it was in time, how long that took, and the longest time without a new picture"""
    t = last = time.time(); n = f.read_u32(PICS); worst = 0.0
    while time.time() - t < secs:
        ok = pred(); k = f.read_u32(PICS); now = time.time()
        if k != n: n = k; last = now
        worst = max(worst, now - last)
        if ok: return True, round(now - t, 1), round(worst, 2)
        time.sleep(0.03)
    return False, secs, round(worst, 2)


def pressing(f, pred, button='start', every=0.4, held=False, when=lambda: True):
    """pred, and meanwhile this button again and again, or held down: START closes the pause menu (0x1d8894), which must not stop a way out;
    from when() on: before the way out has begun START closes the menu rightly"""
    t = [0.0]
    def p():
        if not t[0] and not when(): pass
        elif held:
            if not t[0]: t[0] = 1; f.buttons[button] = True; f._send('input.buttons.send', dict(buttons=dict(f.buttons)))
        elif time.time() - t[0] > every: t[0] = time.time(); f._send('input.buttons.press', dict(button=button, duration=3))
        return pred()
    return p


def still_all(fs, pred, secs):
    """still() for several consoles at once: in time, seconds, the longest time without a new picture on each (at most: the looks
    are up to 0.3 s apart, and the whole time since the last one with a new picture counts)"""
    t = time.time(); n = [f.read_u32(PICS) for f in fs]; last = [t] * len(fs); worst = [0.0] * len(fs)
    while time.time() - t < secs:
        ok = pred()
        for i, f in enumerate(fs):
            k = f.read_u32(PICS); now = time.time()
            worst[i] = max(worst[i], now - last[i])
            if k != n[i]: n[i] = k; last[i] = now
        if ok: return True, round(time.time() - t, 1), [round(w, 2) for w in worst]
        time.sleep(0.02)
    return False, secs, [round(w, 2) for w in worst]


MENU = 0x34aac0                       # the menus on top of each other, 0xe4 bytes each: +0x12 last row, +0x14 which one, +0x34 the row chosen
TITLE, QUIT, CROWD = 0xc2, 9 + 26, 0x25c1a0      # CROWD: the character being loaded, -1 none


def menu(f): m = MENU + f.menu_depth() * 0xe4; return int.from_bytes(f.read(m + 0x14, 2), 'little', signed=True) if f.menu_depth() else -1      # menu_push's number + 26
def row(f): return f.read_u32(MENU + f.menu_depth() * 0xe4 + 0x34)


def last_row(f, wait=20):
    for _ in range(12):
        if row(f) == int.from_bytes(f.read(MENU + f.menu_depth() * 0xe4 + 0x12, 2), 'little'): return True
        f.press('down', 6); f.wait_frames(wait)
    return False


def close_menus(f):
    """circle back to the pause menu, START out of it"""
    for _ in range(6):
        if not f.menu_depth(): return True
        f.press('circle' if f.menu_depth() > 1 else 'start', 6); f.wait_frames(50)
    return not f.menu_depth()


def people(f):
    """where the first 12 characters stand"""
    b, n = f.read_u32(0x25c558), min(f.read_u32(0x25de9c), 12); return f.read_u32s([b + i * 0xf68 + o for i in range(n) for o in (0x6c, 0x70, 0x74)])


def ask_quit(f, fs, in_hub=True):
    """pause > Quit: the question is there, its cursor on No"""
    for _ in range(4):                 # right after a join START does nothing yet
        f.press('start', 6); t = time.time()
        while time.time() - t < 3 and not all(q.menu_depth() > 0 for q in fs): time.sleep(0.1)
        if f.menu_depth(): break
    if not until(lambda: all(q.menu_depth() > 0 for q in fs), 5, 'paused'): return False
    time.sleep(1); d = f.menu_depth()
    if in_hub:
        for _ in range(min(f.read_u32(symbol('lsw1_pd_index', SYMS)), 9) + 1): f.press('down', 6); f.wait_frames(18)
    else: last_row(f)
    f.press('cross', 6); f.wait_frames(40)
    return f.menu_depth() == d + 1 and menu(f) == QUIT and row(f) == 1


def at_title(f): return area(f) == TITLE and f.read_u32(SES + 4) == 0


def new_game(f):
    """from the title into the hub, as hub() after the start; the cursor may be on Load Game, which has nothing to load"""
    there = lambda: area(f) not in (-1, 0, TITLE) and f.player() > 0x08800000 and f.read_u32(NEXT) == 0xffffffff
    f.wait_frames(300); f.wait_frames(300)
    for k in range(120):
        if there(): break
        if k % 30 == 29: f.press('circle', 6); f.wait_frames(60); f.press('up', 6); f.wait_frames(30)
        f.press('cross', 6); f.wait_frames(60)
    ok = there(); f.wait_frames(240); return ok


def once_more(ps, name):
    """both from the title into a game with each other again"""
    ok = [new_game(f) for f in ps]; report(name + ': both get from the title into the game', all(ok), area=[area(f) for f in ps])
    if not all(ok): return False
    connect(ps); ok = ingame(ps); report(name + ': they meet and play again', ok)
    if ok: time.sleep(6); in_step(ps, name)
    return ok


def quit_(ps, silent=False):
    """Quit > Yes in a game with another player, START pressed again and again (silent: held down): both consoles leave, each to the title, the
    menu stays till then and nothing moves behind it; then a new game together. It is done while a character for the Cantina's crowd is being
    loaded, in the first half minute there: such a one kept both consoles on the menu for ever (bh_crowd.c). silent: P2 stands still in the moment it leaves"""
    p1, p2 = ps; connect(ps); time.sleep(6); until(lambda: p1.read_u32(CROWD) != 0xffffffff, 30, 'a character is being loaded')
    if silent: p2.pausing = True; p2.call('cpu.breakpoint.add', address=N.BASE + 0x206cc0, enabled=True)
    fs = (p1, ) if silent else ps
    report('Quit asks, while a character is being loaded', ask_quit(p1, fs) and p1.read_u32(CROWD) != 0xffffffff, menu=menu(p1), row=row(p1), character=hex(p1.read_u32(CROWD))); shot(p1, 'quit_ask'); p1.press('up', 6); p1.wait_frames(18)
    # a leave is over after some frames: P1 is stopped at each of them (its GAMENM_shutdown), and START goes down and up from one to the next
    p1.pausing = True; p1.call('cpu.breakpoint.add', address=N.BASE + 0x208ed8, enabled=True); p1._send('input.buttons.press', dict(button='cross', duration=6))
    menus, where, pics, t = set(), set(), [], time.time()
    while time.time() - t < 25 and p1.read_u32(SES + 4):
        if not stopped(p1): time.sleep(0.005); continue
        menus.add(menu(p1)); where.add(tuple(people(p1))); pics.append(p1.read_u32(PICS)); p1.hold('start', True if silent else len(pics) % 2 == 1); p1._send('cpu.resume', {}); time.sleep(0.01)
    p1.call('cpu.breakpoint.remove', address=N.BASE + 0x208ed8)
    if p1.call('cpu.status')['stepping']: p1._send('cpu.resume', {})
    time.sleep(0.2); p1.pausing = False; p1._last_tick = None; ok, secs, worst = still_all(fs, lambda: all(f.read_u32(SES + 4) == 0 for f in fs), 25); p1.hold('start', False)
    name = 'Quit%s, START %s: ' % ((', P2 silent', 'held') if silent else ('', 'pressed'))
    report(name + 'the session is left, with a picture on every frame', ok and len(pics) > 0 and all(b > a for a, b in zip(pics, pics[1:])) and max(worst) < 0.5, frames=len(pics), pictures=pics[-1] - pics[0] if pics else 0, still=worst)
    report('... the menu stays, nothing moves behind it', menus == {QUIT} and len(where) == 1, menus=sorted(menus), places=len(where))
    if silent: report('P2 stood still in its own Quit', stopped(p2)); p2.call('cpu.breakpoint.remove', address=N.BASE + 0x206cc0); go(p2)
    for f, n in ((p1, 'P1'), (p2, 'P2')): report(n + ' gets to the title', until(lambda: at_title(f), 40, 'the title'), state=f.read_u32(ST), area=hex(area(f)))
    once_more(ps, 'after that')


def quitno(ps):
    """Quit, then No (and once more, with circle), and playing on; the next Quit waits for its own answer"""
    p1, p2 = ps; connect(ps); time.sleep(6); was = area(p1)
    for button in ('cross', 'circle'):
        ok = ask_quit(p1, ps); d = p1.menu_depth(); p1.press(button, 6); p1.wait_frames(40)
        report('Quit > No (%s): back in the pause menu' % button, ok and p1.menu_depth() == d - 1 and p1.read_u32(symbol('nm_quitting', SYMS)) == 0, menu=menu(p1))
        p1.press('start', 6); report('... START goes on with the game', until(lambda: all(f.menu_depth() == 0 for f in ps), 5, 'the game goes on') and ingame(ps)); time.sleep(3); in_step(ps, '... and')
    ok = ask_quit(p1, ps); d = p1.menu_depth(); time.sleep(6)
    report('Quit again: it waits for its own answer', ok and p1.menu_depth() == d and menu(p1) == QUIT and all(f.read_u32(SES + 4) == 1 and area(f) == was for f in ps) and p1.read_u32(symbol('nm_quitting', SYMS)) == 0,
           menu=menu(p1), row=row(p1), session=[f.read_u32(SES + 4) for f in ps])
    p1.press('up', 6); p1.wait_frames(18); p1._send('input.buttons.press', dict(button='cross', duration=6))
    ok, secs, worst = still_all(ps, lambda: all(f.read_u32(SES + 4) == 0 for f in ps), 25); report('Yes: the pictures keep moving', ok and max(worst) < 0.5, secs=secs, still=worst)
    for f, n in ((p1, 'P1'), (p2, 'P2')): report(n + ' gets to the title', until(lambda: at_title(f), 40, 'the title'), area=hex(area(f)))


def option(ps, who, to):
    """pause > Options > Co-op Input Delay until it says `to`, then Accept, pressed on console `who`; what the row says at the end"""
    f = ps[who]; f.press('start', 6)
    if not until(lambda: f.menu_depth() > 0, 10, 'paused'): return None
    time.sleep(1); f.press('down', 6); f.wait_frames(20); f.press('cross', 6); f.wait_frames(50)
    for _ in range(4):                 # the row chosen last time is chosen again
        if row(f) == 1: break
        f.press('down' if row(f) < 1 else 'up', 6); f.wait_frames(30)
    for _ in range(3):
        if f.read(0x36ef51, 1)[0] == to: break
        f.press('cross', 6); f.wait_frames(40)
    says = cstr(f, N.BASE + symbol('opt_label', SYMS)); shot(f, 'option_%d' % to); last_row(f)
    f.press('cross', 6); f.wait_frames(50)
    close_menus(f)
    return says


def changed(ps, was, name, frames=2):
    """both are in another level; the next steps wait until its start is over"""
    ok = until(lambda: all(area(f) not in (-1, was) and f.read_u32(NEXT) == 0xffffffff for f in ps), 60, 'both in the new level'); time.sleep(6)
    d = [f.read_u32(symbol('net_delay_now', SYMS)) for f in ps]; o = [f.read_u32(symbol('net_delay_overflow', SYMS)) for f in ps]
    report(name, ok and d == [frames] * 2 and o == [0, 0], area=(was, area(ps[0])), delay=d, overflow=o); return ok


def optchange(ps):
    """Co-op Input Delay chosen in the pause menu in the middle of a game, on either console, and then a new level: both still with the setting
    of the join. After leaving, the next game has the new one"""
    OPT = 0x36e88d
    for f in ps: f.call('memory.write_u8', address=N.BASE + OPT, value=0)
    connect(ps); time.sleep(6); now = lambda: [f.read_u32(symbol('net_delay_now', SYMS)) for f in ps]
    for who, to in ((0, 4), (1, 6)):
        says = option(ps, who, opt_byte(to)); live = [f.read(OPT, 1)[0] for f in ps]
        report('P%d chooses %d frames: taken, for the next game' % (who + 1, to), says is not None and says.endswith(': %d frames (next game)' % to) and live == [opt_byte(to)] * 2, says=says, live=live)
        was = area(ps[0]); to_diner(ps); changed(ps, was, '... the next level starts with the 2 frames of the join on both'); in_step(ps, '... and')
    ask_quit(ps[0], ps); yes(ps[0])
    if not until(lambda: all(at_title(f) for f in ps), 60, 'both at the title') or not all([new_game(f) for f in ps]): report('into the game again', False); return
    live = [f.read(OPT, 1)[0] for f in ps]; print('   the setting after the title and New Game, without a save:', live, flush=True)
    if live[0] != opt_byte(6): says = option(ps, 0, opt_byte(6)); report('P1 chooses 6 frames again, alone: no "(next game)"', says is not None and says.endswith('6 frames') and ps[0].read(OPT, 1)[0] == opt_byte(6), says=says)
    connect(ps); time.sleep(6); report('the next game has the new setting, on both', ingame(ps) and now() == [6, 6], delay=now()); in_step(ps, '... and')


AFTER_LEVEL = 1000                     # added to a place: he has just come there from an LSW1 level


def cruiser(f):
    """alone from a hub into the LSW1 level with area 272, as check_dooku_hair_157.py, until its cutscene is over"""
    go_to(f, 176); lv = next(l for l in json.load(open(os.path.join(HERE, '..', 'manifest.json')))['levels'] if 272 in l['areas']); t = time.time()
    while time.time() - t < 90 and area(f) != 272: f.write_u32(symbol('from_diner', SYMS), lv['id']); f.write_u32(NEXT, 272); until(lambda: area(f) == 272, 30, 'the level')
    started = lambda: f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000; t = time.time()
    while time.time() - t < 90 and not started():        # the chapter's opening text holds the start until START
        time.sleep(4)
        if not started(): f.press('start', 6)
    until(started, 5, 'its start'); time.sleep(8); close_menus(f); until(lambda: not f.read_u32(0x25dec8), 60, 'its cutscene is over'); time.sleep(2)


def yes(f): f.press('up', 6); f.wait_frames(18); f._send('input.buttons.press', dict(button='cross', duration=6))


def go_to(f, want):
    """alone into the Diner (59) or the Cantina (176) by the pause menu's entry, into free roam's Mos Eisley (20 to 24) from the Diner, or
    (+ AFTER_LEVEL) out of a level by its Quit; then until the crowd is loaded"""
    there = lambda a: area(f) == a and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000
    if want >= AFTER_LEVEL: want -= AFTER_LEVEL; cruiser(f); ask_quit(f, (f, ), False); yes(f); until(lambda: there(59), 60, 'the Diner after the level'); time.sleep(6)
    if 20 <= want <= 24:
        go_to(f, 59); f.write_u32(NEXT, want); until(lambda: there(want), 90, 'Mos Eisley'); time.sleep(4); until(lambda: not f.read_u32(0x25dec8), 60, 'its cutscene is over')
    elif area(f) != want: to_diner((f, )); until(lambda: there(want), 60, 'the other hub')
    time.sleep(10)


def to_lobby(f):
    """pause > Wireless Lobby, the row above the way to the other hub, wherever that is"""
    for _ in range(5):
        f.press('start', 6); f.wait_frames(50)
        if f.menu_depth(): break
    for _ in range(min(f.read_u32(symbol('lsw1_pd_index', SYMS)), 9) - 1): f.press('down', 6); f.wait_frames(15)
    f.press('cross', 6); return until(lambda: f.read_u32(SES + 4) == 1, 10, 'the lobby is open')


def runs(ps): return ingame(ps) and all(f.read_u32(NEXT) == 0xffffffff and f.read_u32(FRAME) > 30 for f in ps)         # the lobby closes before the common level is loaded


def join_game(ps):
    """number 1 hosts, number 2 joins; until the session has begun"""
    p1, p2 = ps
    for f in ps: to_lobby(f)
    for f in ps: until(lambda: f.read_u32(ST) == 2 and f.read_u32(NET) == 1, 30, 'the list')
    p1.press('cross', 6); until(lambda: p1.read_u32(ST) == 1, 10, 'P1 hosts'); until(lambda: p2.read_u32(GAMES) == 1, 20, 'P2 finds the game')
    p2.press('down', 6); p2.wait_frames(20); p2.press('cross', 6); return until(lambda: p1.read_u32(SES + 0x3c) == 1, 30, 'the session begins')


def hubs(ps, own, name=''):
    """each player stands in a place of his own when they meet: 59 the Diner, 176 the Cantina, 20 to 24 Mos Eisley in free roam. Their saves differ before"""
    for f, a in zip(ps, own): go_to(f, a)
    for f, v in zip(ps, (1, 0)): f.write(0x36ea20 + 12 * 3, bytes([1, 1, v, 0, 0, 7]))       # a level's record
    report(name + 'where they are', [area(f) for f in ps] == [a % AFTER_LEVEL for a in own], area=[area(f) for f in ps], loading=[hex(f.read_u32(CROWD)) for f in ps], saves_differ=len(saves_differ(ps)))
    join_game(ps); t = time.time()
    until(lambda: 5 in [f.read_u32(ST) for f in ps] or runs(ps), 60, 'both in the common Cantina'); ok = runs(ps)
    report(name + 'they meet and play', ok, secs=round(time.time() - t, 1), state=[f.read_u32(ST) for f in ps], error=[f.read_u32(ERR) for f in ps], area=[area(f) for f in ps])
    if not ok: return False
    time.sleep(4); in_step(ps, name + 'after that', True); time.sleep(36); in_step(ps, name + 'with the whole crowd', True)
    n = [f.read_u32(0x25de9c) for f in ps]; report(name + 'as many characters on both', n[0] == n[1], characters=n); return True


def twice(ps):
    """a second session after a Quit, a third one after a lost connection, the two in different hubs each time"""
    connect(ps); time.sleep(6); in_step(ps, 'the first game')
    report('Quit', ask_quit(ps[0], ps)); yes(ps[0]); report('both at the title', until(lambda: all(at_title(f) for f in ps), 60, 'the title'))
    if not all([new_game(f) for f in ps]) or not hubs(ps, (176, 59), 'after a Quit: '): return
    p1, p2 = ps; halt(p2); until(lambda: p1.read_u32(ST) == 5, 40, 'P1 gives up'); go(p2); until(lambda: p2.read_u32(ST) == 5, 40, 'P2 gives up'); time.sleep(4)
    for f in ps: f.press('circle', 6)
    report('the connection is lost, both at the title', until(lambda: all(at_title(f) for f in ps), 60, 'the title'), area=[area(f) for f in ps])
    if all([new_game(f) for f in ps]): hubs(ps, (59, 176), 'after a loss: ')


def loader_return(f):
    """where bh_crowd_load (bh_crowd.c) goes on when its character is loaded: behind the call of bh_call, the only one in it"""
    a, call = symbol('bh_crowd_load', SYMS), 0x0c000000 | (N.BASE + symbol('bh_call', SYMS)) >> 2 & 0x3ffffff
    return next(a + 4 * i + 8 for i in range(80) if f.read_u32(a + 4 * i) == call)


def crowdjoin(ps, who=0, hold=1):
    """one of them, alone in the Cantina, is loading a character for the crowd when he goes into the lobby, and the load ends `hold` seconds after the
    session has begun; the other one is in the Diner. They get into the common Cantina and are in step, and a long wait is told. The load is held at
    its end by a loop `while (flag) DelayThread(10000)` in the room of text 365"""
    f, other = ps[who], ps[1 - who]; there = lambda a: area(f) == a and f.read_u32(NEXT) == 0xffffffff
    if area(f) == 176: to_diner((f, )); until(lambda: there(59), 60, 'the Diner'); time.sleep(6)
    to_diner((f, )); until(lambda: area(f) == 176, 60, 'the Cantina')
    end = N.BASE + loader_return(f); room = f.read_u32(0x36ef68 + 4 * 365) + 3 & ~3; flag = room + 48; hi = lambda a: a + 0x8000 >> 16 & 0xffff; lo = lambda a: a & 0xffff; old = f.read(room, 52)
    f.write(room, struct.pack('<13I', 0x3c080000 | hi(flag), 0x8d080000 | lo(flag), 0x11000005, 0, 0x0c000000 | (N.BASE + 0x2187e8) >> 2 & 0x3ffffff, 0x34042710, 0x1000fff9, 0,
                              0x3c090000 | end >> 16, 0x35290000 | lo(end), 0x01200008, 0, 1))
    f.pausing = True; f.call('cpu.breakpoint.add', address=end, enabled=True); ok = until(lambda: stopped(f), 60, 'a character is loaded')
    char = f.read_u32(CROWD); f.call('cpu.breakpoint.remove', address=end)
    if ok: f.call('cpu.setReg', name='pc', value=room); f._send('cpu.resume', {})
    time.sleep(0.3); f.pausing = False; f._last_tick = None; time.sleep(4)
    report('P%d alone in the Cantina, a character is being loaded' % (who + 1), ok and f.read_u32(CROWD) == char != 0xffffffff, character=hex(char), area=[area(q) for q in ps])
    begun = join_game(ps); t = time.time(); held = f.read_u32(CROWD)
    if hold > 3: s, d = seen(other, (366, ), hold); report('the other one says that he waits', s == text(other, 366), drawn=s, after=round(d, 1))
    while time.time() - t < hold: time.sleep(0.1)
    f.write_u32(flag, 0); t = time.time(); time.sleep(1)
    ok = until(lambda: 5 in [q.read_u32(ST) for q in ps] or runs(ps), 60, 'both in the common Cantina'); t = time.time() - t
    report('its load ends %g s into the session: both get into the game' % hold, begun and held == char and ok and runs(ps) and t < 15, secs=round(t, 1), state=[q.read_u32(ST) for q in ps], error=[q.read_u32(ERR) for q in ps])
    if f.read_u32(CROWD) != char or runs(ps): f.write(room, old)      # (nobody is in the loop any more)
    if runs(ps): time.sleep(40); n = [q.read_u32(0x25de9c) for q in ps]; report('the crowd is the same on both', n[0] == n[1], characters=n); in_step(ps, 'after that', True)


def at_once(ps, fn):
    """fn() while both consoles stand on the same frame: what it writes on both is the same for the game"""
    for f in ps: f.pausing = True; f.call('cpu.breakpoint.add', address=N.BASE + 0x128c7c, enabled=True)
    time.sleep(0.6); c = [f.read_u32(FRAME) for f in ps]
    for _ in range(60):
        if c[0] == c[1] and all(stopped(f) for f in ps): break
        i = 0 if c[0] < c[1] else 1
        for f in ((ps[i],) if stopped(ps[i]) else (ps[1 - i],)): f._send('cpu.resume', {})
        time.sleep(0.15); c = [f.read_u32(FRAME) for f in ps]
    ok = c[0] == c[1]
    if ok: fn()
    for f in ps: f.call('cpu.breakpoint.remove', address=N.BASE + 0x128c7c)
    for f in ps: go(f)
    return ok


def put(ps, who, xyz):
    """player `who` to this place, on both consoles at once"""
    def w():
        for f in ps:
            c = f.read_u32(0x25c558) + who * 0xf68; b = bytearray(f.read(c + 0x6c, 0x48))
            for o in (0x6c, 0x90, 0x9c, 0xa8): b[o - 0x6c:o - 0x6c + 12] = struct.pack('<3f', *xyz)
            f.write(c + 0x6c, bytes(b))
    return at_once(ps, w)


def presses(ps):
    """FRAMES=6: button presses of 2 pictures in the pause menu, in Options and in the shop, on either console: none is lost or counted twice"""
    connect(ps); time.sleep(6); print('   delay', [f.read_u32(symbol('net_delay_now', SYMS)) for f in ps], flush=True)
    def series(f, buttons, state, name):
        got = []; a = state(f)
        for b in buttons: f.press(b, 2); f.wait_frames(30); got.append(state(f))
        steps = [abs(y - x) for x, y in zip([a] + got, got)]; report(name, steps == [1] * len(buttons) and [state(q) for q in ps] == [got[-1]] * 2, steps=steps)
    for f, n in zip(ps, ('P1', 'P2')):
        f.press('start', 2); ok = until(lambda: all(q.menu_depth() == 1 for q in ps), 3, 'paused'); report(n + ' pauses with a press of 2 pictures', ok); time.sleep(1)
        series(f, ['down'] * 4 + ['up'] * 4 + ['down', 'up'] * 4, row, n + ': 16 presses in the pause menu'); f.press('start', 2)
        report('... and goes on with one', until(lambda: all(q.menu_depth() == 0 for q in ps), 3, 'the game goes on')); time.sleep(2)
    p1 = ps[0]; vec = lambda a: struct.unpack('<3f', p1.read(a, 12)); c, t = vec(p1.read_u32(0x25df78)), vec(p1.read_u32(0x25df7c)); dx, dz = t[0] - c[0], t[2] - c[2]
    for k, q in ((k, q) for k in (0, .25, .5, -.25, -.5, .75, 1.0, -1.0) for q in (0, .4, -.4, .8, -.8)):      # the Cantina's counter, as in single()
        if not put(ps, 0, (c[0] + dx * k - dz * q, c[1] - 0.4, c[2] + dz * k + dx * q)): report('both consoles on one frame', False)
        time.sleep(0.6)
        if p1.read(p1.player() + 0x295, 1)[0] == 0xe or p1.menu_depth(): break
    report('the shop opens on both', until(lambda: all(f.menu_depth() > 0 for f in ps), 10, 'the shop'), menu=[menu(f) for f in ps]); time.sleep(2)
    m = lambda f: f.read_u32(0x25ced8); got = [[m(f) for f in ps]]         # the shop's main menu: the page left last (one press behind)
    for b in ['right'] * 3 + ['left'] * 3: p1.press(b, 2); time.sleep(1.5); got.append([m(f) for f in ps])
    st = [x for x, _ in got]; print('   the shop before, after three times right and three times left', st, flush=True)
    report('... 6 presses: each one step, the same on both', all(x == y for x, y in got) and st == [st[0] + k for k in (0, 0, 1, 2, 3, 2, 1)], differ=[k for k, (x, y) in enumerate(got) if x != y])
    for _ in range(5):
        if not p1.menu_depth(): break
        p1.press('circle', 2); p1.wait_frames(60)
    report('... and it is left with circle', all(f.menu_depth() == 0 for f in ps), menu=[menu(f) for f in ps])


def scenelost(ps):
    """as scenequit, but the first game is lost: P2 is gone, P1 goes on building packets behind the error screen, which may take the mark out of its own one again;
    the other player's keep it"""
    p1, p2 = ps; connect(ps); time.sleep(6); halt(p2); time.sleep(1); marks = lambda: [p1.read(a + 0xd0, 2).hex() for a in PACKETS]
    for a in PACKETS: p1.write(a + 0xd0, b'\1\0')
    ok = until(lambda: p1.read_u32(ST) == 5, 40, 'P1 gives up'); go(p2); until(lambda: p2.read_u32(ST) == 5, 40, 'P2 gives up'); time.sleep(4)
    for a in PACKETS: p1.write(a + 0xd0, b'\1\0')
    for f in ps: f.press('circle', 6)
    report('lost with the mark of a cutscene in the packets', ok and until(lambda: all(at_title(f) for f in ps), 60, 'the title')); m = marks(); report('... a mark is still there at the title: the next game has to clear it', any(x != '0000' for x in m), marks=m)
    second_game(ps)


PACKETS = 0x2c9c48, 0x2c9d20, 0x2c9d20 + 0xd8, 0x2c9d20 + 2 * 0xd8        # the console's own frame packet, the three of the other one


def second_game(ps):
    if not all([new_game(f) for f in ps]): return
    connect(ps); ok = until(lambda: 5 in [f.read_u32(ST) for f in ps] or runs(ps), 60, 'the second game'); report('the second game begins', ok and runs(ps), state=[f.read_u32(ST) for f in ps]); time.sleep(5); in_step(ps, '... and')


def scenequit(ps):
    """the first game is left while its frame packets say that a cutscene runs there (+0xd0, 0x208dc8), on one console: the second game begins all the same"""
    p1, p2 = ps; connect(ps); time.sleep(6)
    report('Quit asks', ask_quit(p1, ps)); p1.pausing = True; p1.call('cpu.breakpoint.add', address=N.BASE + 0x206cc0, enabled=True); yes_ = lambda: p1._send('input.buttons.press', dict(button='cross', duration=6))
    p1.pausing = False; p1.press('up', 6); p1.wait_frames(18); p1.pausing = True; yes_(); ok = until(lambda: stopped(p1), 10, 'P1 leaves')
    for a in PACKETS: p1.write(a + 0xd0, b'\1\0')
    p1.call('cpu.breakpoint.remove', address=N.BASE + 0x206cc0); go(p1); report('left with the mark of a cutscene in the packets', ok and until(lambda: all(at_title(f) for f in ps), 60, 'the title'))
    print('   the marks at the title', [p1.read(a + 0xd0, 2).hex() for a in PACKETS], flush=True)
    second_game(ps)


def optfit(ps):
    """the Options row with each number of frames, at its longest, inside the picture (one console; SHOTS= and a renderer; look at the pictures too). The
    row is the same in every language"""
    f = ps[0]; from PIL import Image, ImageChops
    host, label = symbol('opt_host', SYMS), N.BASE + symbol('opt_label', SYMS); edit = lambda v: f.call('memory.write_u8', address=N.BASE + 0x36ef51, value=v)
    f.press('start', 6); until(lambda: f.menu_depth() > 0, 10, 'paused'); time.sleep(1); f.press('down', 6); f.wait_frames(20); f.press('cross', 6); f.wait_frames(50); f.press('down', 6); f.wait_frames(30)
    pic = lambda n: (shot(f, n), Image.open(os.path.join(os.environ['SHOTS'], n + '.png')).convert('L'))[1]
    f.write_u32(host, 0); edit(0); f.wait_frames(12); none = pic('optfit_none'); report('a save whose player never chose', cstr(f, label) == 'Co-op Input Delay: 2 frames', says=cstr(f, label))
    seen_ = []
    for _ in range(3): f.press('cross', 6); f.wait_frames(40); seen_.append(cstr(f, label))
    report('the row goes on to 4, 6 and 2 frames, nothing else', seen_ == ['Co-op Input Delay: %d frames' % n for n in (4, 6, 2)], says=seen_)
    for n in (2, 4, 6):
        f.write_u32(host, opt_byte(4 if n == 2 else 2) + 1); edit(opt_byte(n)); f.wait_frames(12); says = cstr(f, label)
        d = ImageChops.difference(pic('optfit_%d' % n), none).point(lambda x: 255 if x > 90 else 0).getbbox()
        report('Options row, %d frames' % n, says == 'Co-op Input Delay: %d frames (next game)' % n and d is not None and d[0] >= 6 and d[2] <= 474, says=says, box=d)
    f.write_u32(host, 0)


def five(ps):
    """five level changes in a row on a slow link (LINKFILE= of work/net_src/coop_link.py, LINK= its line, FRAMES= the setting): one delay, same places, same random state"""
    link = lambda t: open(os.environ['LINKFILE'], 'w').write(t)
    frames = int(os.environ.get('FRAMES', 2))
    for f in ps: f.call('memory.write_u8', address=N.BASE + 0x36e88d, value=opt_byte(frames))
    link(os.environ.get('LINK', '13 3')); connect(ps); time.sleep(30); in_step(ps, 'before'); print('   delay', [f.read_u32(symbol('net_delay_now', SYMS)) for f in ps], flush=True)
    for k in range(1, 6):
        was = area(ps[0]); to_diner(ps)
        if not changed(ps, was, 'level change %d' % k, frames): break
        in_step(ps, 'level %d' % k)
    link('1 0')


def walks(f):
    old = places(f)[0]; f.stick(1, -0.4); time.sleep(1); f.stick(-1, 0.4); time.sleep(0.6); f.stick(0, 0); time.sleep(0.3); return places(f)[0] != old


def single(ps):
    """one console, nobody else: START in the pause menu, in Options, in the shop and in a cutscene (it does nothing there: 0x19ebb8), Quit in a level and in the Cantina. The same lines
    as with the version before (GAME=): the changes for two players are not seen here"""
    f = ps[0]; S = lambda n: symbol(n, SYMS); up = lambda: f.menu_depth() == 0
    def starts(name): f.press('start', 6); ok = until(up, 5, name); report(name + ': START closes it, the game goes on', ok and walks(f), menu=f.menu_depth())
    # the crowd: which characters are handed to the loader in the first 40 s after leaving the Diner (each load is over within some pictures, too short to be polled)
    a = N.BASE + S('bh_crowd_load'); crowd = []; to_diner(ps); f.pausing = True; f.call('cpu.breakpoint.add', address=a, enabled=True); t = time.time()
    while time.time() - t < 40:
        if stopped(f): crowd.append(f.read_u32(CROWD)); f._send('cpu.resume', {})
        time.sleep(0.02)
    f.call('cpu.breakpoint.remove', address=a)
    if stopped(f): f._send('cpu.resume', {})
    time.sleep(0.3); f.pausing = False; f._last_tick = None; report('the Cantina loads its crowd, one after the other', area(f) == 176 and len(crowd) > 2 and len(set(crowd)) == len(crowd) and f.read_u32(CROWD) == 0xffffffff, characters=[hex(x) for x in crowd])
    f.press('start', 6); until(lambda: f.menu_depth() > 0, 5, 'paused'); time.sleep(1); starts('pause menu')
    f.press('start', 6); until(lambda: f.menu_depth() > 0, 5, 'paused'); time.sleep(1); f.press('down', 6); f.wait_frames(20); f.press('cross', 6); f.wait_frames(50); report('Options is open', f.menu_depth() == 2, menu=menu(f)); starts('Options')
    vec = lambda a: struct.unpack('<3f', f.read(a, 12)); c, t = vec(f.read_u32(0x25df78)), vec(f.read_u32(0x25df7c)); dx, dz = t[0] - c[0], t[2] - c[2]; old = vec(f.player() + 0x6c)
    for k, q in ((k, q) for k in (0, .25, .5, -.25, -.5, .75, 1.0, -1.0) for q in (0, .4, -.4, .8, -.8)):      # as cantina_shop.py: the counter's floor is of type 0xe
        f.teleport(c[0] + dx * k - dz * q, c[1] - 0.4, c[2] + dz * k + dx * q, hold=0.15); f.wait_frames(14)
        if f.read(f.player() + 0x295, 1)[0] == 0xe or f.menu_depth(): break
    ok = until(lambda: f.menu_depth() > 0, 10, 'the shop'); time.sleep(2); m = menu(f); f.press('start', 6); time.sleep(2); print('   shop: menu %d, after START %d' % (m, menu(f)), flush=True)
    for _ in range(6):
        if up(): break
        f.press('circle', 6); f.wait_frames(50)                # (the shop is no pause menu)
    f.teleport(*old, hold=0.3); time.sleep(1); report('the shop: opens, can be left, the game goes on', ok and up() and walks(f), menu=menu(f))
    lv = next(l for l in json.load(open(os.path.join(HERE, '..', 'manifest.json')))['levels'] if 272 in l['areas']); CUT = 0x25dec8      # as check_dooku_hair_157.py
    t = time.time()
    while time.time() - t < 90 and area(f) != 272: f.write_u32(S('from_diner'), lv['id']); f.write_u32(NEXT, 272); until(lambda: area(f) == 272, 30, 'the level')
    t = time.time(); k = 0
    while time.time() - t < 60 and not f.read_u32(CUT):
        k += 1; f.wait_frames(3)
        if f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 and k % 60 == 20: f.write_u32(S('l1s_entry_done'), 0); f.write_u32(S('l1s_entry_frames'), 1)
    cut = f.read_u32(CUT); f.wait_frames(90); f.press('start', 6); f.wait_frames(60); quiet = up(); t = time.time(); ok = until(lambda: not f.read_u32(CUT), 150, 'the cutscene is over'); t = time.time() - t; time.sleep(3)
    report('a cutscene: START opens no menu, it ends, the game goes on', cut and quiet and ok and up() and walks(f), area=area(f), menu=menu(f), secs=round(t))
    f.press('start', 6); ok = until(lambda: f.menu_depth() > 0, 5, 'paused'); time.sleep(1); starts('pause menu in a level')
    ok = ask_quit(f, ps, False); f.press('up', 6); f.wait_frames(18); f._send('input.buttons.press', dict(button='cross', duration=6))
    good, secs, worst = still(f, lambda: area(f) in (59, 176) and f.read_u32(NEXT) == 0xffffffff, 60); report('Quit in a level: back in the hub', ok and good, area=area(f), secs=secs); time.sleep(6)
    ok = ask_quit(f, ps); d = f.menu_depth(); f.press('cross', 6); f.wait_frames(40); report('Quit > No in the hub', ok and f.menu_depth() == d - 1, menu=menu(f)); starts('after that')
    ok = ask_quit(f, ps); f.press('up', 6); f.wait_frames(18); f._send('input.buttons.press', dict(button='cross', duration=6))
    report('Quit > Yes in the hub: the title', ok and until(lambda: at_title(f), 40, 'the title'), area=hex(area(f))); report('... and a new game from there', new_game(f) and walks(f), area=area(f))


def alone(p1):
    """LSW2 goes from this message to the title (0x10df84)"""
    p1.press('circle', 6, wait=False); ok, secs, worst = still(p1, lambda: p1.read_u32(SES + 4) == 0, 25); report('... the picture keeps moving on the way out of it', ok and worst < 0.5, secs=secs, still=worst); p1.wait_frames(60)
    ok = ok and until(lambda: area(p1) == 0xc2, 30, 'the title'); time.sleep(3); k = p1.read_u32(PICS); time.sleep(2)
    report('... and it can be left, to the title as in LSW2', ok and p1.read_u32(PICS) - k > 30, state=p1.read_u32(ST), menu=p1.menu_depth())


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
    ok = until(pressing(p2, lambda: p2.read_u32(SES + 4) == 0), 15, 'P2 leaves the lobby'); report('left during a check, START pressed meanwhile', ok, secs=round(time.time() - t, 1))
    p2.wait_frames(60); report('... and all menus can be closed', close_menus(p2), menu=menu(p2))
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
    f.wait_frames(60); report('... and all menus can be closed', close_menus(f), menu=menu(f))


def main():
    n = 1 if MODE in ('single', 'optfit') else 2; os.environ['COOP_PLAYERS'] = str(n); coop.launch(GAME)
    ps = [Fast.attach(45000 + i) for i in range(1, n + 1)]
    for f in ps: f.call('broadcast.config.set', disallowed={'logger': True})      # a log line may hold raw bytes: no valid JSON
    for f in ps: hub(f)
    if os.environ.get('FRAMES'):                   # any mode with another Co-op Input Delay
        for f in ps: f.call('memory.write_u8', address=N.BASE + 0x36e88d, value=opt_byte(int(os.environ['FRAMES'])))
    print('text 366:', text(ps[0], 366), flush=True)
    join(ps, float(MODE[4:])) if MODE.startswith('join') else settings(ps, tuple(int(x) for x in MODE[3:].split(','))) if MODE.startswith('set') else hubs(ps, tuple(int(x) for x in MODE[4:].split(','))) if MODE.startswith('hubs') else {'create': create, 'back': lambda q: create(q, True), 'leave': leave, 'wait': wait, 'load': load, 'langs': langs, 'texts': texts, 'save': save, 'version': version, 'quit': quit_, 'quitsilent': lambda q: quit_(q, True), 'quitno': quitno, 'optchange': optchange, 'optfit': optfit, 'presses': presses, 'scenequit': scenequit, 'scenelost': scenelost, 'crowdjoin': crowdjoin, 'crowdjoin2': lambda q: crowdjoin(q, 1), 'crowdjoin8': lambda q: crowdjoin(q, 0, 8), 'crowdjoin28': lambda q: crowdjoin(q, 1, 8), 'twice': twice, 'five': five, 'single': single, 'fadelost': fadelost, 'savelost': lambda q: save(q, True), 'alive': alive, 'host': host, 'list': list_}[MODE](ps)
    print('RESULT: %s (%d of %d checks)' % ('nothing checked' if OLD else 'PASS' if N.res and all(N.res) else 'FAIL', sum(N.res), len(N.res)), flush=True)
    return 0 if OLD or N.res and all(N.res) else 1


if __name__ == '__main__':
    try: rc = main()
    finally: killmine.killmine()
    sys.exit(rc)

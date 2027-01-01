"""Issue #114 with two consoles (ad hoc, both clients launched by tools/harness/coop.py launch): L and R in co-op.
In LSW1's Retake_D and in LSW2's area 43, six in the party each:
  - the option: at the join the client keeps his own saved bytes, the host's setting counts for both, and either player's choice in
    the pause menu changes it for both
  - player 1, then player 2 goes through the party with R and L: the other player's character never changes hands, each press
    takes somebody free, the one left behind is free again
  - both press in the same frame, the same and different buttons: never the same character for both. Every swap the game makes is
    logged with its frame: whom it takes has no player (+0x20c & 0x80) at that very moment
  - player 1 has asked to swap and presses R: he gets a free one, the request is gone, player 2 stays who he is
  - somebody far from both players is passed over; in Negotiations_A nobody goes to TC-14, 16 away
  - nobody free: nothing happens, and no request to swap with the other player (0x25cab0 / b4 / b8) is made
After every press both consoles agree on who plays whom; at the end everybody stands at the same place on both.
usage: KEEP_EMU=1 coop.py launch GAME, coop_lrtag_114.py OUT [235|43 ...], coop.py kill. PASS/FAIL from memory"""
import os, re, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "coop_checks.py"), encoding="utf-8").read()
OPT = 0x36e890                                               # saved option byte: bit 0 = Force Sparkles off, bit 1 = L/R Character Switch on
src = src.split("# ---- A: bounty table", 1)[0]; at = "lobby(p1); until("; assert src.count(at) == 1
src = src.replace(at, "p1.write(OPT, bytes([2])); p2.write(OPT, bytes([1])); p2.write(OPT - 1, bytes([1]))\n" + at)      # the host has it on, the client has other settings
exec(compile(src, "coop_checks:join", "exec"))
ROOT = os.path.join(HERE, '..', '..', '..', '..')
SY = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
MAN = json.load(open(os.path.join(HERE, '..', 'manifest.json')))
SLOTS, CHARS, NCHARS, ASK, res = 0x2498dc, 0x25c558, 0x25de9c, (0x25cab0, 0x25cab4, 0x25cab8), []


def check(name, good, **kw):
    res.append(bool(good)); log('%-70s %s %s' % (name, 'ok' if good else 'WRONG', kw if kw else ''))


def slots(f):
    """the party as places in the character array, slot 0 and 1 are the players"""
    b = f.read_u32(CHARS); return [(p - b) // 0xf68 if p else -1 for p in struct.unpack('<8I', f.read(SLOTS, 32))]


def char(f, i): return f.read_u32(CHARS) + i * 0xf68
def fl(f, a): return struct.unpack('<f', f.read(a, 4))[0]
def humans(f): return [i for i in slots(f) if i >= 0 and f.read_u32(char(f, i) + 0x20c) & 0x80]
def asked(f): return [f.read_u32(a) for a in ASK]


def gather():
    """the whole party around player 1, both consoles in the same frame; all of them well for the next minutes"""
    def w():
        for f in ps:
            s = [i for i in slots(f) if i >= 0]; p = HOME
            for k, i in enumerate(s):
                q = struct.pack('<3f', p[0] + 0.3 * (k % 3 - 1), p[1] + 0.03, p[2] + 0.3 * (k // 3)); c = char(f, i)
                for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, q)
                f.write(c + 0xed0, struct.pack('<f', 600.0))
    ok = synced(w, 'gather'); time.sleep(1.2); return ok


def press(who, button):
    """press on one console or on both; returns the players before and after as both consoles have them"""
    a = [slots(f)[:2] for f in ps]
    def send():
        for f, b in zip(ps, button if isinstance(button, tuple) else [button if k == who else None for k in (0, 1)]):
            if b: f._send('input.buttons.press', dict(button=b, duration=6))
    if isinstance(button, tuple): synced(send, 'both press')
    else: send()
    time.sleep(1.3); z = [slots(f)[:2] for f in ps]
    return a[0], z[0], a[0] == a[1] and z[0] == z[1] and sorted(humans(p1)) == sorted(z[0]) == sorted(humans(p2))


asks = []                                                    # requests to swap players, by either console (0x187584)
swaps = ([], [])                                             # per console: (frame, who, whom, whom's flags)


def listen(f, out):
    recv = f.ws.recv                                         # here, as events of the console not looked at may be read and dropped elsewhere

    def hear(*a, **k):
        m = recv(*a, **k); x = m.decode('utf-8', 'replace') if isinstance(m, bytes) else m
        if 'SWAP ' in x and '"log"' in x: out.append(tuple(int(w, 16) for w in re.findall(r'[0-9a-f]+', x.split('SWAP ')[1])[:4]))
        if 'ASKS ' in x and '"log"' in x: asks.append(1)
        return m
    f.ws.recv = hear
    f.call('log.channel.set', channel='JIT', enabled=True, level='notice')
    f.call('cpu.breakpoint.add', address=B_ + 0x187598, enabled=False, log=True, logFormat='SWAP {[0x%x]:x} {s0:x} {s1:x} {[s1+0x20c]:x}' % (B_ + FRAME_CTR))
    f.call('cpu.breakpoint.add', address=B_ + 0x187584, enabled=False, log=True, logFormat='ASKS {s0:x} {s1:x}')


def logged(f):
    """read what has come in (any call does)"""
    for _ in range(3): f.read_u32(FRAME_CTR); time.sleep(.05)


for f, out in zip(ps, swaps): listen(f, out)
byte = lambda f: f.read(OPT, 1)[0]
check("after the join each has his own option bytes, and the host's setting is on", (byte(p1), byte(p2), p2.read(OPT - 1, 1)[0]) == (2, 1, 1), bytes_=(byte(p1), byte(p2), p2.read(OPT - 1, 1)[0]))
p2.write(OPT - 1, bytes([0]))
for AREA in [int(x) for x in sys.argv[2:]] or (235, 43):
    lv = next((l for l in MAN['levels'] if AREA in l['areas']), None)

    def go():
        for f in ps:
            f.write_u32(0x25c330, 0)
            if lv: f.write_u32(0x08804000 + SY['from_diner'], lv['id'])
            f.write_u32(NEXT, AREA)
    synced(go, 'to area %d' % AREA)
    there = until(lambda: all(area(f) == AREA and f.read_u32(NEXT) == 0xffffffff and f.player() for f in ps), 90, 'area %d on both' % AREA); time.sleep(6)
    for _ in range(12):                                      # until the cut scene is over: both pads count
        q = struct.unpack('<3f', p1.read(char(p1, slots(p1)[0]) + 0x6c, 12)); p1.stick(1, 0); time.sleep(.5); p1.stick(0, 0); time.sleep(.5)
        r = struct.unpack('<3f', p1.read(char(p1, slots(p1)[0]) + 0x6c, 12))
        if abs(q[0] - r[0]) + abs(q[2] - r[2]) > 0.01: break
        p1.press('start'); time.sleep(1.5)
        if p1.menu_depth(): p1.press('cross'); time.sleep(1)
    HOME = struct.unpack('<3f', p1.read(char(p1, slots(p1)[0]) + 0x6c, 12)); party = [i for i in slots(p1) if i >= 0]
    check('area %d: both consoles, two players, a party of six' % AREA, there and healthy() and len(party) == 6 and len(humans(p1)) == 2, party=party, humans=humans(p1))
    def working():
        out = []; same = True
        for who in (0, 1):
            for b in ('rtrigger', 'ltrigger'): gather(); a, z, agree = press(who, b); same &= agree; out.append(z[who] != a[who])
        return out, same
    q = working(); check("the host's setting counts for both players", q == ([True] * 4, True), got=q)
    def change(f):
        """player f turns the row over in the pause menu, which is one for both consoles"""
        top = lambda g: 0x08804000 + 0x34aac0 + g.menu_depth() * 0xe4; idx = lambda: f.read_u32(top(f) + 0x34); last = lambda: struct.unpack('<h', f.read(top(f) + 0x12, 2))[0]
        def to(k):
            for _ in range(8):
                if idx() == k: return
                f.press('down' if idx() < k else 'up'); time.sleep(.7)
        f.press('start'); time.sleep(1.5); found = False
        for k in range(1, 5):
            to(k); d = f.menu_depth(); f.press('cross'); time.sleep(1.5)
            if f.menu_depth() == d + 1 and last() == 4: found = True; break
            while f.menu_depth() > d: f.press('circle'); time.sleep(1.2)
        rows = []
        if found:
            to(3); row = lambda: [cstr_(g) for g in ps]; rows.append(row()); f.press('cross'); time.sleep(1); rows.append(row()); to(4); f.press('cross'); time.sleep(1.5)
        for _ in range(4):
            if not f.menu_depth(): break
            to(0); f.press('cross'); time.sleep(1.5)
        return rows
    cstr_ = lambda g: g.read(0x08804000 + SY['lr_row'], 40).split(b'\0')[0].decode('latin-1')[-3:].strip(' :')
    for n, (f, want) in enumerate(((p2, 0), (p1, 1))):
        rows = change(f); bits = [byte(g) >> 1 & 1 for g in ps]; q = working(); w = ['Off', 'On']
        check('player %d turns it %s in the pause menu: for both, the row the same on both' % (2 - n, w[want].lower()), rows == [[w[1 - want]] * 2, [w[want]] * 2] and bits == [want] * 2 and q == ([bool(want)] * 4, True) and healthy(), rows=rows, bits=bits, got=q)
    check("the client's Force Sparkles stays his own", byte(p2) & 1 == 1 and byte(p1) & 1 == 0, bytes_=(byte(p1), byte(p2)))
    for who in (0, 1):
        for b in ('rtrigger', 'ltrigger'):
            other = taken = same = True; seen = []
            for n in range(5):
                gather(); a, z, agree = press(who, b); seen.append(z[who]); same &= agree
                other &= z[1 - who] == a[1 - who]; taken &= z[who] != a[who] and z[who] not in a
            check("player %d, %s: takes free ones, never the other player's" % (who + 1, b[0].upper()), other and taken, seen=seen, other=z[1 - who])
            check('  both consoles agree after every press', same)
    both = agreed = True; pairs = []; same_frame = 0
    for bb in (('rtrigger', 'rtrigger'), ('ltrigger', 'ltrigger'), ('rtrigger', 'ltrigger'), ('ltrigger', 'rtrigger'), ('rtrigger', 'rtrigger')):
        gather(); [logged(f) for f in ps]; n0 = len(swaps[0]); a, z, agree = press(None, bb); [logged(f) for f in ps]; fr = [x[0] for x in swaps[0][n0:]]
        pairs.append((tuple(a), tuple(z), 'frames', fr)); agreed &= agree; same_frame += len(fr) == 2 and fr[0] == fr[1]; both &= len(fr) == 2 and z[0] != z[1] and z[0] != a[0] and z[1] != a[1]
    check('both press in the same frame: each gets one of his own', both and agreed and same_frame >= 3, same_frame=same_frame, pairs=pairs)
    gather(); s_ = slots(p1); free = [i for i in party if i not in s_[:2]]; order = sorted(party); far_ = next(i for i in order[order.index(s_[0]) + 1:] + order if i in free)

    where = lambda i: struct.unpack('<3f', p1.read(char(p1, i) + 0x6c, 12)); apart = lambda i, j: sum((a - b) ** 2 for a, b in zip(where(i), where(j))) ** .5; out = 0
    for dx, dz in ((4, 0), (-4, 0), (0, 4), (0, -4), (3, 3), (-3, 3), (3, -3), (-3, -3)) * 2:      # the next one of player 1 stands on the floor more than 3 from both players
        def away():
            for f in ps:
                for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(char(f, far_) + o, struct.pack('<3f', HOME[0] + dx, HOME[1] + .02, HOME[2] + dz))
        synced(away, 'one far away'); time.sleep(.1); out = min(apart(far_, i) for i in s_[:2])
        if out > 3.1 and p1.read(char(p1, far_) + 0x291, 1)[0] and not p1.read(char(p1, far_) + 0x29b, 1)[0]: break
        gather(); out = 0
    p1._send('input.buttons.press', dict(button='rtrigger', duration=3)); time.sleep(.35); z = slots(p1)[:2]
    check('with two players one who is far from both is passed over', out > 3.1 and z[0] not in (far_, s_[0]) and z[1] == s_[1], away=round(out, 1), far=far_, before=s_[:2], now=z); time.sleep(3)
    gather(); free = [i for i in party if i not in slots(p1)[:2]]; was = {}

    def block(on):
        def w():
            for f in ps:
                for i in free:
                    c = char(f, i) + 0xdcc; v = f.read_u32(c)
                    if on: was[f, i] = v & 0x200000
                    f.write_u32(c, v | 0x200000 if on else v & ~0x200000 | was[f, i])
                for a_ in ASK: f.write_u32(a_, 0)
        return w
    synced(block(1), 'nobody free'); quiet = True; [logged(f) for f in ps]; asks.clear()
    for who in (0, 1):
        for b in ('rtrigger', 'ltrigger'): a, z, agree = press(who, b); quiet &= a == z and agree
    [logged(f) for f in ps]; check('nobody free: nothing, and no request to swap players', quiet and not asks, requests=len(asks))
    for dx, dz in ((.3, 0), (-.3, 0), (0, .3), (0, -.3)) * 2:    # the other way round: Triangle with the other player in front does ask
        def beside():
            for f in ps:
                x = slots(f); q = struct.unpack('<3f', f.read(char(f, x[0]) + 0x6c, 12))
                for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(char(f, x[1]) + o, struct.pack('<3f', q[0] + dx, q[1] + .02, q[2] + dz))
        synced(beside, 'player 2 beside player 1'); time.sleep(.2); a, z, agree = press(0, 'triangle'); [logged(f) for f in ps]
        if asks: break
    check('Triangle still asks him, and he stays who he is', asks and a == z and agree, requests=len(asks)); synced(block(0), 'free again')
    gather()

    def ask():                                               # for 1000 s, so that it cannot run out by itself before it is looked at
        for f in ps:
            x = slots(f)
            for a_, v in zip(ASK, (char(f, x[1]), char(f, x[0]), 0x447a0000)): f.write_u32(a_, v)
    synced(ask, 'player 1 has asked player 2 to swap'); a, z, agree = press(0, 'rtrigger')
    check('who has asked to swap and leaves with R takes the request along', agree and z[0] not in a and z[1] == a[1] and not any(asked(p1) + asked(p2)), before=a, now=z)
    [logged(f) for f in ps]; mine = [[x[3] & 0x80 for x in o] for o in swaps]
    check('no swap ever took a character somebody plays, on either console', len(mine[0]) == len(mine[1]) >= 30 and not any(mine[0] + mine[1]), swaps=[len(x) for x in mine]); [o.clear() for o in swaps]
    at = []
    synced(lambda: at.extend([struct.unpack('<3f', f.read(char(f, i) + 0x6c, 12)) for i in party] for f in ps), 'places')
    check('everybody at the same place on both consoles', len(at) == 2 and at[0] == at[1] and healthy(), places=None if at and at[0] == at[1] else at)
# Negotiations_A: TC-14 waits 16 away. If player 1 went there, the game would bring player 2 after him
lv = next(l for l in MAN['levels'] if 199 in l['areas'])
def neg():
    for f in ps: f.write_u32(0x25c330, 0); f.write_u32(0x08804000 + SY['from_diner'], lv['id']); f.write_u32(NEXT, 199)
synced(neg, 'to area 199'); until(lambda: all(area(f) == 199 and f.read_u32(NEXT) == 0xffffffff and f.player() for f in ps), 90, 'area 199 on both'); time.sleep(6)
spot = lambda i: struct.unpack('<3f', p1.read(char(p1, i) + 0x6c, 12))
for _ in range(14):
    q = spot(slots(p1)[0]); p1.stick(1, 0); time.sleep(.5); p1.stick(0, 0); time.sleep(.5)
    if sum(abs(a - b) for a, b in zip(q, spot(slots(p1)[0]))) > .05: break
    p1.press('start'); time.sleep(1.5)
    if p1.menu_depth(): p1.press('cross'); time.sleep(1)
s0 = slots(p1)[:3]; q = spot(s0[1]); d = sum((a - b) ** 2 for a, b in zip(spot(s0[2]), q)) ** .5
for k in (0, 1):
    for b in ('rtrigger', 'ltrigger'): press(k, b)
time.sleep(3); m = sum((a - b) ** 2 for a, b in zip(spot(s0[1]), q)) ** .5
check('Negotiations_A: nobody goes to TC-14, and nobody is pulled there', d > 10 and slots(p1)[:3] == s0 == slots(p2)[:3] and m < 2 and healthy(), tc14=round(d, 1), player_2_moved=round(m, 1))
print('RESULT: %s (%d of %d checks)' % ('PASS' if R['connect'] and res and all(res) else 'FAIL', sum(res), len(res)), net(), flush=True)

"""Issue #159: the Force glow sits on the piece the Force is aimed at, as in LSW1. PASS/FAIL from memory.

LSW1 lights the middle of a whole build pile only if a part of it has a flag of the .for file (its v0x10 byte: 51 of its 236
piles have it, 47 on a part that counts); else the piece aimed at. The port flagged every pile. Grievous_A's rubble (blast_1_b, group 8) has eight parts 2-3.4
below the platform, so its glow was at -1.33, under the platform (src/lsw1_fsparkle.c l1fs_rule, LSW1-PSP/tools/forcefile.py).
1. Grievous_A: no part of the rubble has the whole-pile flag (static +0xc & 0x200), as in LSW1's file.
2. The player stands at the rubble and aims at each brick on the platform in turn (his Force target +0xc3c is set each time):
   the glow (+0xb80) is on that brick, within 0.1.
3. Negotiations_C, build group 16 (LSW1's 8; LSW1 flags one part): the glow is still at the middle of the whole pile.
4. Kamino_C, build group 16 (LSW1's 8: arcade_handle01 and coin_null, a part LSW1 keeps from being a target): beside it the
   player aims at the handle by himself, never at coin_null, the glow is on the handle, and holding the Force builds both.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_glow_159.py [control]
  control: the flag is put on the rubble's bricks again (the old conversion); 1 and 2 must fail
"""
import math, os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
CONTROL = 'control' in sys.argv; res = []
FL = lambda a, n: struct.unpack('<%df' % n, f.read(a, 4 * n))
s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
JEDI = lambda c: U(U(U(G(0x25bec8)) + 0x20) + s16(c + 0xf22) * 0x48 + 0x14) == G(0x185ce8)     # his update is the Jedi's
H = lambda a: struct.unpack('<H', f.read(a, 2))[0]


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def go(name):
    a = next(x['id'] for x in C.man['areas'] if x['name'].lower() == name)
    f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if a in l['areas']))
    for k in range(1500):
        if k % 240 == 0 and lt.area(f) != a: f.write_u32(lt.NEXT_LEVEL, a)
        if lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(4)
    for k in range(200):                               # the Force set-up runs after the opening crawl
        if U(U(lt.CUR_AREA) + 0x848): break
        if k % 10 == 0: f.press('start')
        f.wait_frames(5)
    for k in range(60):                                # the opening scene: wait until the stick moves him
        a0 = FL(f.player() + 0x6c, 3); f.stick(1, 0); f.wait_frames(15); f.stick(0, 0); f.wait_frames(15)
        if dist(a0, FL(f.player() + 0x6c, 3)) > 0.05: return
        if k % 4 == 3: f.press('start'); f.wait_frames(10)
    raise SystemExit('no control in ' + name)


def jedi():
    """play a character with the Force (player 1 is one in both areas; else tag to one)"""
    for k in range(12):
        me = f.player(); f.wait_frames(20)
        if JEDI(me): return
        o = [c for c in (U(G(0x2498dc) + 4 * i) for i in range(8)) if c > 0x08800000 and c != me and JEDI(c)]
        if o: x, y, z = FL(o[0] + 0x6c, 3); f.teleport(x + 0.4, y + 0.1, z, hold=0.2)
        f.press('triangle'); f.wait_frames(50)
    raise SystemExit('no Jedi to play')


def parts(g):
    """[(record, name, flags, box centre in the world, radius)] of build group g"""
    t = U(U(G(0x25c4a0)) + 0x808) + g * 0x350; out = []
    for i in range(U(t + 0x340)):
        r = U(t + 4 * i); h2 = U(r + 0x14); v = U(h2 + 0xc4)
        m = FL(h2 + 0x40 if v in (0, 0xffffffff) else v, 16); lo, hi = FL(h2 + 0x80, 3), FL(h2 + 0x90, 3); c = [(a + b) / 2 for a, b in zip(lo, hi)]
        w = [c[0] * m[j] + c[1] * m[4 + j] + c[2] * m[8 + j] + m[12 + j] for j in range(3)]
        out.append((r, C.cstr(f, U(r + 8), 20).lower(), H(U(r + 0x40) + 0xc), w, FL(h2 + 0xac, 1)[0] * .75))
    return out


def middle(ps):
    return [(min(p[3][j] - p[4] for p in ps) + max(p[3][j] + p[4] for p in ps)) / 2 for j in range(3)]


def glow(r):
    """aim player 1's Force at record r and read where the glow is (a marker shows when the game has placed it anew)"""
    p = f.player(); f.write(p + 0xb80, struct.pack('<3f', 9999, 9999, 9999))
    for _ in range(240):
        f.write_u32(p + 0xc3c, r); f.write_u32(p + 0xc40, r); f.write(p + 0xd61, b'\0\0'); f.write(p + 0xcb8, struct.pack('<3f', 1.0, 1.0, 0.0)); f.wait_frames(1)
        if FL(p + 0xb80, 1)[0] != 9999: break
    return FL(p + 0xb80, 3)


dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) ** .5
try:
    go('grievous_a'); jedi(); g = parts(8)
    if CONTROL:
        for r, *_ in g: st = U(r + 0x40) + 0xc; f.write(st, struct.pack('<H', H(st) | 0x200))
        g = parts(8)
    low = [p for p in g if p[3][1] < -1]
    check('Grievous_A: the rubble, with bricks below the platform', len(g) > 20 and len(low) >= 4, parts=len(g), below=len(low))
    check('1. no whole-pile flag, as in LSW1', not any(p[2] & 0x200 for p in g), flagged=sum(bool(p[2] & 0x200) for p in g))
    top = [p for p in g if -0.5 < p[3][1] < 0.5]; x, y, z = top[0][3]
    f.teleport(x, y + 0.2, z, hold=0.3); f.wait_frames(30); got = [(p[1], glow(p[0]), p[3]) for p in top[:8]]
    far = [dist(a, b) for _, a, b in got]
    check('2. the glow is on the brick aimed at', max(far) < 0.1, bricks=len(got), worst=round(max(far), 2), glow_y=[round(a[1], 2) for _, a, _ in got], mid_y=round(middle(g)[1], 2))
    go('negotiations_c'); jedi(); g = parts(16); cnt = [p for p in g if p[2] & 9 and not p[2] & 0x800]
    check('3. Negotiations_C: this pile has the flag in LSW1', any(p[2] & 0x200 for p in cnt), parts=len(g), flagged=sum(bool(p[2] & 0x200) for p in g))
    m = middle(cnt); a = max(cnt, key=lambda q: dist(q[3], m)); at = glow(a[0])
    check('3. ... and its glow is at the middle of the whole pile', dist(at, m) < 0.15 and dist(a[3], m) > 0.4, off=round(dist(at, m), 2), brick_off=round(dist(a[3], m), 2))
    go('kamino_c'); jedi(); g = parts(16); h = next(p for p in g if p[1] == 'arcade_handle01'); coin = next(p for p in g if p[1] == 'coin_null')
    p = f.player(); aimed = set(); at = None; done = False
    # stand by it, turned to it, and hold circle; if he did not start, let go and again from the next side: the line from
    # him to the handle must be clear (#167), and from some sides the cabinet is in between
    spots = []
    for go_ in range(16):
        an = go_ * math.pi / 4 - math.pi / 2; dx, dz = 0.7 * math.sin(an), 0.7 * math.cos(an)
        f.teleport(h[3][0] + dx, h[3][1] + 0.2, h[3][2] + dz, hold=0.3); f.write(p + 0x28a, struct.pack('<H', int(math.atan2(-dx, -dz) / math.pi * 32768) & 0xffff)); f.wait_frames(45); aimed.add(U(p + 0xc40)); f.hold('circle')
        for k in range(100):
            f.wait_frames(3); t = U(p + 0xc3c); aimed.add(t)
            if t == h[0] and at is None: at = FL(p + 0xb80, 3)
            done = all(H(q[0] + 0x20) & 0x101 == 0x101 for q in g)
            if done or k > 25 and not H(h[0] + 0x20) & 2: break
        f.hold('circle', False); f.wait_frames(20); spots.append((round(math.degrees(an)), [round(v, 1) for v in FL(p + 0x6c, 3)], at is not None))
        if done: break
    check('4. Kamino_C: the handle is the target, the other part never', h[0] in aimed and coin[0] not in aimed, handle=h[0] in aimed, presses=go_ + 1, spots=spots, coin=coin[0] in aimed)
    check('4. ... the glow is on the handle', at is not None and dist(at, h[3]) < 0.15, off=at and round(dist(at, h[3]), 2))
    check('4. ... and the Force builds the whole pile', done, state=[hex(H(q[0] + 0x20)) for q in g])
finally:
    __import__('killmine').killmine()
good = len(res) == 8 and all(res)
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)

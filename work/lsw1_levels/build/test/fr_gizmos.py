import struct
"""Free-roam Mos Eisley: new game -> walkway door (real door, stick) -> Mos Eisley A, then list the area's gizmos with
their lock bit (+0x8b & 2). With argv 'walk': also try the A -> B door afterwards. One client, memory only."""
import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
def ppos(): return struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
def walk_to(start, target, done, secs=6):
    f.teleport(*start, hold=0.4); time.sleep(0.5)
    want = (target[0] - start[0], target[1] - start[2]); best = None
    for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
        p0 = ppos(); f.stick(sx, sy); time.sleep(0.2); f.stick(0, 0); time.sleep(0.15); p = ppos()
        d = (p[0] - p0[0]) * want[0] + (p[2] - p0[2]) * want[1]
        if best is None or d > best[0]: best = (d, sx, sy)
        if done(): return True
        f.teleport(*start, hold=0.25); time.sleep(0.2)
    f.stick(best[1], best[2]); t = time.time()
    while time.time() - t < secs and not done(): time.sleep(0.1)
    f.stick(0, 0); return done()
def changed(a): return lambda: lt.area(f) != a or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff
ok = walk_to((67.65, 0.05, -1.65), (68.6, -1.65), changed(176))
t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 20 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
time.sleep(12); print("walkway door fired", ok, 'area', lt.area(f), flush=True)
def cstr(a, n=32):
    b = f.read(a, n); return b.split(b'\0')[0].decode('latin-1', 'replace')
def gizmos():
    area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc); out = []
    for k in range(min(n, 500)):
        g = f.read_u32(arr + 4 * k)
        if g: out.append((cstr(g), (f.read_u32(g + 0x88) >> 24) & 0xff, f.read(g + 0x20, 1)[0] if False else 0))
    return out
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc); doors = []
for k in range(min(n, 500)):
    g = f.read_u32(arr + 4 * k)
    if g and 'door' in cstr(g).lower(): doors.append((cstr(g), 'lock %d' % ((f.read_u32(g + 0x88) >> 25) & 1), 'state %d' % f.read_u32(g + 0x24)))
print('fr_doors_opened counter:', f.read_u32(S['fr_doors_opened']), '| door gizmos (state 0 closed, 2 open):', doors, flush=True)
G = gizmos(); print(len(G), 'gizmos; locked (+0x8b & 2):', [(n, hex(b)) for n, b, _ in G if b & 2], flush=True)
print('all names:', [n for n, b, _ in G][:120], flush=True)
if 'unlock' in sys.argv:
    area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc)
    for k in range(min(n, 500)):
        g = f.read_u32(arr + 4 * k)
        if g and (f.read_u32(g + 0x88) >> 24) & 2: f.write_u32(g + 0x88, f.read_u32(g + 0x88) & ~(2 << 24))
    time.sleep(1.0); print('after clearing: still locked:', [(n, hex(b)) for n, b, _ in gizmos() if b & 2], flush=True)
def report(tag):
    area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc); d = []
    for k in range(min(n, 500)):
        g = f.read_u32(arr + 4 * k)
        if g and 'door' in cstr(g).lower(): d.append((cstr(g), (f.read_u32(g + 0x88) >> 25) & 1, f.read_u32(g + 0x24)))
    print('%s: area %d, opened by FR %d, door gizmos (name, locked, state): %s' % (tag, lt.area(f), f.read_u32(S['fr_doors_opened']), d), flush=True)
def arrive(a, secs=120):
    t0 = time.time()
    while time.time() - t0 < secs and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(12); return lt.area(f) == a
if 'walk' in sys.argv:
    steps = [('A -> B', 20, 21, (8.2, 0.05, -15.4), (9.6, -15.4)), ('B -> C', 21, 22, (32.6, 0.35, 3.4), (34.2, 3.4)),
             ('C -> D', 22, 23, (-4.9, 0.25, 0.4), (-6.6, 0.3))]
    for tag, a0, a1, st, tg in steps:
        ok = walk_to(st, tg, changed(a0), secs=5)
        if not ok: ok = walk_to((2 * tg[0] - st[0], st[1], 2 * tg[1] - st[2]), (st[0], st[2]), changed(a0), secs=5)   # other side
        print(tag, 'door by walking:', ok, flush=True)
        if ok and a1 == 22:
            import wincap as _w
            _t = time.time()
            while time.time() - _t < 60 and lt.area(f) != 22: time.sleep(0.05)
            for _k in range(8): _w.grab(os.path.join(os.environ.get('SHOTDIR', '.'), 'early%d.png' % _k), 0.4); time.sleep(0.6)
        if not ok or not arrive(a1): print('STOP at', tag, 'area', lt.area(f)); break
        report('in area %d' % a1)
        if a1 == 22:
            import wincap
            area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250)
            def obj0(g):
                ol = f.read_u32(g + 0x20); sp = f.read_u32(ol + 0x24) if ol else 0; q = f.read_u32(sp + 0xb4) if sp else 0
                return cstr(q) if q else ''
            D = os.environ.get('SHOTDIR', '.'); p0 = ppos()
            print('scanner: fr_scanner_off =', f.read_u32(S['fr_scanner_off']), flush=True)
            _a = f.read_u32(lt.CUR_AREA); _p = f.read_u32(_a + 0x7f8); print('spark flags (+0x20):', [hex(f.read_u32(_p + i * 200 + 0x20) & 0xffff) for i in range(5)], flush=True)
            wincap.grab(os.path.join(D, 'scan0.png'), 0.6)
            for i, dz in enumerate((-2.0, -4.0, -6.0)):
                f.teleport(p0[0], p0[1] + 0.05, p0[2] + dz, hold=0.4); time.sleep(2.5); wincap.grab(os.path.join(D, 'scan%d.png' % (i + 1)), 0.6)
            if 'probe' in sys.argv: break
    else:
        import steer; ok = False
        for st in ((123.4, -0.45, -13.7), (123.2, -0.45, -14.8)):          # outside, in front of the ramp door
            f.teleport(*st, hold=0.4); time.sleep(0.6); lg = []
            ok = steer.walk(f, ppos, (120.9, -14.4), changed(23), secs=8, log=lg)
            print('   from', st, 'path', lg[:3], '...', lg[-2:], '->', ok, flush=True)
            if ok: break
        print('Falcon door -> Diner by walking:', ok, flush=True)
        print('   after Falcon attempt: area', lt.area(f), 'next', hex(f.read_u32(lt.NEXT_LEVEL)), 'pos', [round(v, 2) for v in ppos()], flush=True)
        import wincap; wincap.grab(os.path.join(os.environ.get('SHOTDIR', '.'), 'falcon.png'), 0.6)
        if ok: print('arrived in the Diner (area 59):', arrive(59))
__import__('killmine').killmine()

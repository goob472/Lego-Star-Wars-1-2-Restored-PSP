"""prof.py AREANAME [min_pct] [x y z]: where a frame's emulated CPU cycles go. Stops at each call of a function, reads the cycle counter before/after, descends into the dearest
callees. Cycles are emulated, so host speed and the stops do not matter. Output: tree of callees, cycles per frame and % of the frame."""
import os, sys, time, json, struct, base64, bisect, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; MINP = float(sys.argv[2]) if len(sys.argv) > 2 else 6
FN = sorted(int(x[:-2], 16) for x in os.listdir(os.path.join(C.ROOT, 'work', 'dump_psp')) if len(x) == 10 and x.endswith('.c'))
SY = sorted((int(l.split()[0], 16), l.split()[1]) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2)
def nm(a):
    if a is None: return 'indirect'
    if a >= 0x3ad700: i = bisect.bisect_right(SY, (a, '~')) - 1; return '%x blob:%s' % (a, SY[i][1])
    return '%x' % a
f = C.start(); aid = int(sys.argv[1]) if sys.argv[1].isdigit() else C.AREA[sys.argv[1]]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(10)
if len(sys.argv) > 5: f.teleport(*map(float, sys.argv[3:6]), hold=1.0); time.sleep(2)
n0 = f.read_u32(0x25b104); t = time.time(); time.sleep(4); print('fps', round((f.read_u32(0x25b104) - n0) / (time.time() - t), 1), flush=True)
f.ws.settimeout(15)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
        if m.get('event') == 'error' and 'not stepping' not in m.get('message', ''): raise RuntimeError(m)
def req(ev, **p): tx(ev, **p); return rx(ev)
def code(a, n): return struct.unpack('<%dI' % (n // 4), base64.b64decode(req('memory.read', address=B + a, size=n)['base64']))
STOCK = open(os.path.join(C.ROOT, 'work', 'inject', 'in', 'BOOT.BIN'), 'rb').read()
def calls(lo, hi):
    r = {}
    for a in range(lo, hi, 4):
        x, = struct.unpack_from('<I', STOCK, a + 0x74)
        if x >> 26 == 3: r[a] = (x & 0x3ffffff) << 2
        elif x >> 26 == 0 and x & 0x3f == 9: r[a] = None
    return r
FRAME = 0xf6638          # first call of the main loop body, once per frame
P = None; BASE = 0; cur = None
def hits(a, frames=6, cap=900):
    """ticks of every stop at a over `frames` frames. Only the newest breakpoint fires in this PPSSPP build, so one point at a time."""
    global cur
    tx('cpu.stepping'); rx('cpu.stepping')
    if cur is not None: req('cpu.breakpoint.remove', address=B + cur)
    req('cpu.breakpoint.add', address=B + a, enabled=True); cur = a; tx('cpu.resume'); r = []; t0 = time.time(); f.ws.settimeout(0.6)
    try:
        while len(r) < cap and time.time() - t0 < 20:
            try: m = rx('cpu.stepping')
            except Exception: break                       # not reached in 0.6 s: not part of the frame
            if m['pc'] - B == a and (not r or r[-1] != m['ticks']): r.append(m['ticks'])
            if len(r) > 1 and r[-1] - r[0] > (frames + 1) * 5600000: break
            tx('cpu.resume')
    finally:
        f.ws.settimeout(15); tx('cpu.resume')
    return r
def phase(a, frames=6):
    """-> (sum of positions in the frame, hits) per frame, whole frames only"""
    h = hits(a, frames)
    if not h: return None
    k0 = int((h[0] - BASE) // P) + 1; h = [x for x in h if k0 <= (x - BASE) // P < k0 + frames]
    return sum((x - BASE) % P for x in h) / frames, len(h) / frames
def run(cs):
    global P, BASE
    if P is None:
        h = hits(FRAME, 60); P = (h[-1] - h[0]) / (len(h) - 1); BASE = h[-1] - 0.02 * P
        print('frame: %.0f cycles = %.2f ms at 333 MHz' % (P, P / 333333.0), flush=True)
    acc = {}
    for a in cs:
        x = phase(a)
        if not x or x[1] == 0: continue
        y = phase(a + 8)
        if not y or abs(y[1] - x[1]) > 0.4: acc[a] = [-1, x[1]]; continue
        c = y[0] - x[0]; acc[a] = [c if c >= -0.05 * P else c + P, x[1]]
    return P, acc
seen = set(); tot = None
PTS = 'f6638 f6640 f6648 f6650 f665c f6670 f6678 f6680 f66a4 f66ac f66dc f66e4 f66ec f6758 f6760 f6768 f6770 f6794 f679c f67a4 f67ac f67b4 f67bc f67c4 f67cc'
def fend(a): i = bisect.bisect_right(FN, a); return FN[i] if i < len(FN) else a + 0x400
seen = set(); tot = None
PTS = 'f6638 f6640 f6648 f6650 f665c f6670 f6678 f6680 f66a4 f66ac f66dc f66e4 f66ec f6758 f6760 f6768 f6770 f6794 f679c f67a4 f67ac f67b4 f67bc f67c4 f67cc'
def drill(lo, hi, depth, label):
    global tot
    cs = calls(lo, hi)
    if not cs: return
    try: fr, acc = run(cs)
    except Exception as e: print('  ' * depth, 'ERR', type(e).__name__, str(e)[:80], flush=True); return
    if tot is None: tot = fr
    by = collections.defaultdict(lambda: [0, 0])
    for s, (c, n) in acc.items(): by[(cs[s], s if cs[s] is None else 0)][0] += c; by[(cs[s], s if cs[s] is None else 0)][1] += n
    for (t, s), (c, n) in sorted(by.items(), key=lambda k: -k[1][0]):
        p = 100 * c / tot
        if p < MINP / 2: continue
        print('  ' * depth + '%5.1f%% %8.0f cyc x%-5.1f %s%s' % (p, c, n, nm(t), ' at %x' % s if t is None else ''), flush=True)
        if p >= MINP and t is not None and t not in seen and depth < 7 and t < 0x3ad700: seen.add(t); drill(t, fend(t), depth + 1, nm(t))
h = hits(FRAME, 60); P = (h[-1] - h[0]) / (len(h) - 1); BASE = h[-1] - 0.02 * P; print('P', P, len(h), flush=True)
def summ(a, fr=5):
    h = hits(a, fr, 2500)
    if len(h) < 2: return None
    k0 = int((h[0] - BASE) // P) + 1; h = [x for x in h if k0 <= (x - BASE) // P < k0 + fr]
    return (sum((x - BASE) % P for x in h) / fr, len(h) / fr) if h else None
done = set()
def tree(lo, depth, label):
    cs = calls(lo, fend(lo)); T = time.time(); acc = {}
    for a in cs:
        if time.time() - T > 150: print('  ' * depth, '(time limit)'); break
        x = summ(a)
        if not x: continue
        y = summ(a + 8)
        if y and abs(x[1] - y[1]) < 0.3: k = cs[a] if cs[a] is not None else -a; q = acc.setdefault(k, [0, 0]); q[0] += y[0] - x[0]; q[1] += x[1]
    for k, (c, n) in sorted(acc.items(), key=lambda z: -z[1][0]):
        pc = 100 * c / P
        if pc < 1.5: break
        print('  ' * depth + '%5.1f%% x%-6.1f %s' % (pc, n, nm(k) if k >= 0 else 'indirect at %x' % -k), flush=True)
        if pc >= 5 and 0 <= k < 0x3ad700 and k not in done and depth < 6: done.add(k); tree(k, depth + 1, nm(k))
tree(0xf5090, 0, 'logic')
__import__('killmine').killmine()

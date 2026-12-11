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
f = C.start(); aid = C.AREA[sys.argv[1]]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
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
        if m.get('event') == 'error': raise RuntimeError(m)
def req(ev, **p): tx(ev, **p); return rx(ev)
def code(a, n): return struct.unpack('<%dI' % (n // 4), base64.b64decode(req('memory.read', address=B + a, size=n)['base64']))
def calls(lo, hi):
    w = code(lo, hi - lo); r = {}
    for i, x in enumerate(w):
        if x >> 26 == 3: r[lo + 4 * i] = ((x & 0x3ffffff) << 2) - B
        elif x >> 26 == 0 and x & 0x3f == 9: r[lo + 4 * i] = None
    return r
FRAME = 0xf6638          # first call of the main loop body, once per frame
def run(cs, frames=3, cap=6000):
    """-> (cycles per frame, {site: [cycles, count]})"""
    pts = {FRAME} | set(cs) | {a + 8 for a in cs}
    for a in pts: req('cpu.breakpoint.add', address=B + a, enabled=True)
    acc = collections.defaultdict(lambda: [0, 0]); st = {}; fs = []; stops = 0; last = None
    try:
        while len(fs) <= frames and stops < cap:
            m = rx('cpu.stepping'); pc = m['pc'] - B; tk = m['ticks']; stops += 1
            if (pc, tk) == last: tx('cpu.stepInto'); continue
            last = (pc, tk)
            if stops < 45: print(hex(pc), tk, m.get('reason'), flush=True)
            if stops > 60: raise SystemExit
            if pc == FRAME: fs.append(tk); st = {}
            if fs:
                if pc - 8 in st: s = st.pop(pc - 8); acc[pc - 8][0] += tk - s; acc[pc - 8][1] += 1
                if pc in cs: st[pc] = tk
            if len(fs) <= frames and stops < cap: tx('cpu.resume')
    finally:
        for a in pts: req('cpu.breakpoint.remove', address=B + a)
        tx('cpu.resume')
    if len(fs) < 2: print('DEBUG stops', stops, 'frames', len(fs), 'last pc', hex(pc), 'ticks', tk, 'hits', {hex(k): v for k, v in list(acc.items())[:30]}, flush=True)
    n = max(1, len(fs) - 1) if len(fs) > 1 else 1
    return ((fs[-1] - fs[0]) / n if len(fs) > 1 else 0), {k: [v[0] / n, v[1] / n] for k, v in acc.items()}
def fend(a): i = bisect.bisect_right(FN, a); return FN[i] if i < len(FN) else a + 0x400
seen = set(); tot = None
def drill(lo, hi, depth, label):
    global tot
    cs = calls(lo, hi)
    if not cs: return
    try: fr, acc = run(cs)
    except Exception as e: print('  ' * depth, 'ERR', type(e).__name__, str(e)[:80], flush=True); return
    if tot is None: tot = fr; print('frame: %.0f cycles' % tot, flush=True)
    by = collections.defaultdict(lambda: [0, 0])
    for s, (c, n) in acc.items(): by[(cs[s], s if cs[s] is None else 0)][0] += c; by[(cs[s], s if cs[s] is None else 0)][1] += n
    for (t, s), (c, n) in sorted(by.items(), key=lambda k: -k[1][0]):
        p = 100 * c / tot
        if p < MINP / 2: continue
        print('  ' * depth + '%5.1f%% %8.0f cyc x%-5.1f %s%s' % (p, c, n, nm(t), ' at %x' % s if t is None else ''), flush=True)
        if p >= MINP and t is not None and t not in seen and depth < 7 and t < 0x3ad700: seen.add(t); drill(t, fend(t), depth + 1, nm(t))
drill(0xf6638, 0xf67c8, 0, 'main loop')
__import__('killmine').killmine()

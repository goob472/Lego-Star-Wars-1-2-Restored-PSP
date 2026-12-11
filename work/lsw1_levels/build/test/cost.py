"""prof.py AREANAME [min_pct] [x y z]: where a frame's emulated CPU cycles go. Stops at each call of a function, reads the cycle counter before/after, descends into the dearest
callees. Cycles are emulated, so host speed and the stops do not matter. Output: tree of callees, cycles per frame and % of the frame."""
import os, sys, time, json, struct, base64, bisect, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; MINP = 6
FN = sorted(int(x[:-2], 16) for x in os.listdir(os.path.join(C.ROOT, 'work', 'dump_psp')) if len(x) == 10 and x.endswith('.c'))
SY = sorted((int(l.split()[0], 16), l.split()[1]) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2)
def nm(a):
    if a is None: return 'indirect'
    if a >= 0x3ad700: i = bisect.bisect_right(SY, (a, '~')) - 1; return '%x blob:%s' % (a, SY[i][1])
    return '%x' % a
f = C.start()
f.ws.settimeout(15)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
        if m.get('event') == 'error' and 'not stepping' not in m.get('message', ''): raise RuntimeError(m)
def req(ev, **p): tx(ev, **p); return rx(ev)
def code(a, n): return struct.unpack('<%dI' % (n // 4), base64.b64decode(req('memory.read', address=B + a, size=n)['base64']))
def calls(lo, hi):
    w = code(lo, hi - lo); r = {}
    for i, x in enumerate(w):
        if x >> 26 == 3: r[lo + 4 * i] = ((x & 0x3ffffff) << 2) - B
        elif x >> 26 == 0 and x & 0x3f == 9: r[lo + 4 * i] = None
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

def req2(ev, **p):
    try: return req(ev, **p)
    except Exception as e: return {'err': str(e)[:80]}
def load(aid):
    f.ws.settimeout(10); f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 100:
        if lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: return True
        time.sleep(0.5)
    return False
import re
first = True
for a in sys.argv[1:]:
    try:
        aid = int(a) if a.isdigit() else C.AREA[a]['id']
        if not load(aid): print(a, 'NOT LOADED', flush=True); continue
        time.sleep(9)
        n0 = f.read_u32(0x25b104); t = time.time(); time.sleep(3); fps = (f.read_u32(0x25b104) - n0) / (time.time() - t)
        f.ws.settimeout(15); G = []
        for _ in range(6):
            g = req2('gpu.stats.get'); i = g.get('info', ''); v = [int((re.findall(q, i) or [-1])[0]) for q in (r'Draw: (\d+)', r'flushes (\d+)', r'clears (\d+)', r'Vertices: (\d+)', r'GPU cycles: (\d+)')]
            G.append((f.read_u32(0x25b104), v)); time.sleep(0.35)
        if first: print('GPU SERIES', G, flush=True); first = False
        inc = [(y[0] - x[0], [q - r for q, r in zip(y[1], x[1])]) for x, y in zip(G, G[1:])]; inc = [(n, d) for n, d in inc if n > 0 and all(q >= 0 for q in d) and d[2] > 0]
        pf = [round(sum(d[k] for n, d in inc) / sum(n for n, d in inc)) for k in range(5)] if inc else G[-1][1]; acc = bool(inc)
        h = hits(FRAME, 40); P = (h[-1] - h[0]) / (len(h) - 1); BASE = h[-1] - 0.02 * P; m = {}; RAW = {}; RAW[FRAME] = [((v - BASE) % P) / P * 100 for v in h]
        for q in (0xf66dc, 0xf66e4, 0xf6794, 0xf679c, 0xf67cc):
            x = [((v - BASE) % P) / P * 100 for v in hits(q, 30)]; RAW[q] = x; m[q] = (sum(x) / len(x), max(x)) if x else (float('nan'),) * 2
        tx('cpu.stepping'); rx('cpu.stepping'); req('cpu.breakpoint.remove', address=B + cur); cur = None; tx('cpu.resume'); time.sleep(0.2)
        row = dict(area=a, fps=round(fps), logic=m[0xf66e4][0] - m[0xf66dc][0], draw=m[0xf679c][0] - m[0xf6794][0], all=m[0xf67cc][0] - 2, worst=m[0xf67cc][1] - 2, accum=acc, draws=pf[0], flushes=pf[1], clears=pf[2], verts=pf[3], gpucyc=pf[4])
        print(time.strftime('%H:%M:%S'), 'AREA', json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in row.items()}), flush=True)
        if a.startswith('gunship'):
            for q in RAW: print('RAW %x' % q, [round(v) for v in RAW[q]], flush=True)
    except Exception as e:
        print(a, 'EXC', type(e).__name__, str(e)[:100], flush=True); f = C.start(); cur = None; f.ws.settimeout(15)
__import__('killmine').killmine()

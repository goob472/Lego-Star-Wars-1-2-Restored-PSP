"""Gloss texgen: recompute LSW1's matrix in double precision from the camera + level direction and compare with the GE words the game wrote."""
import os, sys, time, struct, math, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; res = []
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
def f24(w): return struct.unpack('<f', struct.pack('<I', (w & 0xffffff) << 8))[0]
BASE = 0x08804000; st = sorted(set(S.values())); e0 = S['l1gloss_post']; e1a = next(x for x in st if x > e0)
code = struct.unpack('<%dI' % ((e1a - e0) // 4), f.read(BASE + e0, (e1a - e0) // 4 * 4)); rets = [BASE + e0 + 4 * i for i, w in enumerate(code) if w == 0x03e00008]
print('returns', [hex(x) for x in rets], flush=True)
def check():
    c = struct.unpack('<12f', f.read(S['l1g_cam'], 48)); d = struct.unpack('<3f', f.read(S['l1gloss_dirs'] + (lt.area(f) - 197) * 12, 12)); cam = struct.unpack('<12f', f.read(0x2dbda0, 48))
    out, mt = U(S['l1g_out']), U(S['l1g_mtx'])
    o = [sum(d[j] * c[i * 4 + j] for j in range(3)) for i in range(3)]; h = [o[0] / 2, o[1] / 2, o[2] / 2 - .5]; H = [sum(h[r] * c[r * 4 + k] for r in range(3)) for k in range(3)]
    l = math.sqrt(sum(x * x for x in H)); H = [x / l for x in H]; r = math.hypot(H[0], H[2]); ax = math.atan2(-H[1], r); ay = math.atan2(H[0], -r)
    E = [[float(i == j) for j in range(3)] for i in range(3)]
    for R in E: p, q = R[1], R[2]; R[1] = p * math.cos(ax) - q * math.sin(ax); R[2] = p * math.sin(ax) + q * math.cos(ax)
    for R in E: p, q = R[0], R[2]; R[0] = p * math.cos(ay) + q * math.sin(ay); R[2] = q * math.cos(ay) - p * math.sin(ay)
    E[2] = [-x for x in E[2]]; W = struct.unpack('<12f', f.read(mt, 48)); w = struct.unpack('<26I', f.read(out, 104)); e2 = 0
    for i in range(3):
        n = math.sqrt(sum(x * x for x in W[i * 4:i * 4 + 3])) or 1
        for j in range(2): e2 = max(e2, abs(sum(W[i * 4 + k] / n * E[k][j] for k in range(3)) - f24(w[0xe + i * 3 + j])))
    return e2, w[0xd] == 0x40000000 and all(x >> 24 == 0x41 for x in w[0xe:0x1a]), max(abs(x - y) for x, y in zip(cam, c)) == 0, f24(w[0x17]) == .5 and f24(w[0x18]) == .5 and f24(w[0x19]) == 1
none = []
for a in ([int(x) for x in sys.argv[1:]] or [200, 201, 210, 239, 264, 272]):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 60 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
    if lt.area(f) != a: print('G', a, 'not loaded', flush=True); continue
    time.sleep(3); f.write(S['l1g_out'], bytes(4)); time.sleep(.5)
    if not U(S['l1g_out']): none.append(a); continue
    f.ws.settimeout(15); r = []
    for x in rets: tx('cpu.breakpoint.add', address=x, enabled=True)
    for x in rets: rx('cpu.breakpoint.add')
    try:
        for k in range(8):
            rx('cpu.stepping')
            v = check() if U(S['l1g_out']) else None
            r.append(v); tx('cpu.resume'); rx('cpu.resume')
    except Exception as e: print('G', a, 'stopped early', repr(e)[:80], flush=True)
    for x in rets: tx('cpu.breakpoint.remove', address=x)
    for x in rets: rx('cpu.breakpoint.remove')
    tx('cpu.resume'); time.sleep(.3)
    good = len(r) > 0 and all(v and v[0] < .012 and v[1] and v[2] and v[3] for v in r); res.append(good)
    print('G', a, 'PASS' if good else 'FAIL', len(r), 'draws, worst word error', round(max([v[0] for v in r if v] or [9]), 5), 'bad', [v for v in r if not v or not (v[0] < .012 and v[1] and v[2] and v[3])][:2], flush=True)
print('not drawn at the start camera:', none)
print('RESULT', 'PASS' if res and all(res) else 'FAIL', len(res)); __import__('killmine').killmine()

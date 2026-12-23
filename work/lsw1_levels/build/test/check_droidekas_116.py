"""Issue #116, enemies on door pads: Negotiations_C's two droidekas (ai/droideka.scp) open their own gate. When player 1 comes into
START_DROIDEKA they go to pad_gate1 / pad_gate2 with GoToDoorTrigger, the gate opens, they come through, and the pads are handed to
the Jedi (ResetDoorTrigger, gate_switches phase=1). Nothing is placed but player 1.
PASS: both start away from the pads and roll there (no jump), the gate opens, both leave OpenGate, the gate shuts again.
usage: check_droidekas_116.py"""
import base64, os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
AREA = (6.02, -1.21, -19.37)                             # START_DROIDEKA in negotiations_c.ai2: middle
f = C.start(); U = f.read_u32
V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
aid = C.AREA['negotiations_c']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True); f.wait_frames(120)
a = U(lt.CUR_AREA); arr = U(a + 0x250)
gz = {C.cstr(f, g, 32).lower(): g for g in struct.unpack('<%dI' % U(a + 0x1cc), f.read(arr, 4 * U(a + 0x1cc)))}
D = gz['gate_door']; pads = ['pad_gate1', 'pad_gate2']; P = {p: V(gz[p] + 0x10) for p in pads}
state = lambda c: C.cstr(f, U(U(c + 0x2c0) + 0x18), 24) if 0x08800000 < U(c + 0x2c0) < 0x0c000000 else None
base = U(C.CHARS); every = [base + i * C.CSTRIDE for i in range(min(U(C.NCHARS), 64))]
near = lambda c: min(((V(c + 0x6c)[0] - v[0]) ** 2 + (V(c + 0x6c)[2] - v[2]) ** 2) ** .5 for v in P.values())
kind = lambda c: struct.unpack('<h', f.read(c + 0xf22, 2))[0]
script = lambda c: state(c) in ('Base', 'OpenGate', 'GoThroughGate', 'Guard', 'Engage')
two = sorted((c for c in every if U(c + 0x20c) & 1 and script(c)), key=near)[:2]          # they wait behind the gate, next to the pads
print('pads', P, 'gate', U(D + 0x24), [(kind(c), state(c), [round(x, 2) for x in V(c + 0x6c)], round(near(c), 2)) for c in two], flush=True)
p1 = U(0x2498dc); prev = {c: V(c + 0x6c) for c in two}; far = {c: near(c) for c in two}; fast_ = 0.0; on = {}; opened = shut = None; left = set()
f.teleport(AREA[0], AREA[1] + .1, AREA[2], hold=0.0); import fast
sec = lambda: f.ticks() / fast.TICKS_PER_FRAME / 60; t0 = last = sec(); said = -9
while True:
    r = f.call_many([('memory.read', dict(address=x, size=n)) for x, n in [(D + 0x24, 4)] + [(gz[p] + 0x24, 4) for p in pads] + [(c + 0x6c, 12) for c in two]])
    now = sec(); dt = max(now - last, 1 / 60); last = now; t = now - t0
    r = [base64.b64decode(x['base64']) for x in r]; d, *pp = [struct.unpack('<I', x)[0] for x in r[:3]]
    for c, b in zip(two, r[3:]):
        q = struct.unpack('<3f', b); st = sum((q[i] - prev[c][i]) ** 2 for i in range(3)) ** .5; prev[c] = q
        if st > .3: fast_ = max(fast_, st / max(dt, 1 / 20))
        if min(((q[0] - v[0]) ** 2 + (q[2] - v[2]) ** 2) ** .5 for v in P.values()) < .2: on.setdefault(c, round(t, 2))
        if state(c) not in ('Base', 'OpenGate', None): left.add(c)
    if t - said > (.25 if t < 6 else 3): said = t; print('%5.2f' % t, 'gate', d, 'pads', pp, [(state(c), [round(x, 2) for x in prev[c]]) for c in two], flush=True); f.write(p1 + 0xf35, bytes([4])); f.write(p1 + 0xed0, struct.pack('<f', 10.0))
    if d == 2 and opened is None: opened = t; print('%5.2f open' % t, flush=True)
    if opened is not None and shut is None and d == 0: shut = t; print('%5.2f shut again' % t, flush=True)
    if t > 60 or shut is not None and len(left) == 2 and t > shut + 3: break
ok = [len(two) == 2, len(on) == 2, opened is not None, len(left) == 2, shut is not None, all(v > .5 for v in far.values()), fast_ < 6]
print('RESULT', 'PASS' if all(ok) else 'FAIL', ok, 'fastest %.1f a second' % fast_, 'on the pads at', list(on.values()), 'pads now', [U(gz[p] + 0x24) for p in pads], flush=True)
sys.exit(not all(ok))

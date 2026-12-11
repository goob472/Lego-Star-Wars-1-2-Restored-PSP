"""Pod against pod: pause the CPU on the contact wrap, put rival k on P1, set full speed, and watch speed/touch per frame."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); B = 0x08804000
F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); W = lambda a, *v: f.write(a, struct.pack('<%df' % len(v), *v))
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
        if m.get('event') == 'error' and 'not stepping' not in m.get('message', ''): raise RuntimeError(m)
f.write_u32(lt.NEXT_LEVEL, 224); lt.wait_area(f, 224, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120:
    p1 = f.read_u32(0x2498dc)
    if p1 > 0x08800000 and F(S['R'] + 4)[0] > 3.0: break
    time.sleep(.3)
R = S['R'] + 0x20; pods = [(i, f.read_u32(R + i * 0x9c + 0x90)) for i in range(16) if f.read_u32(R + i * 0x9c + 0x94)]
def info(c): return dict(fl=hex(f.read_u32(c + 0x20c)), dead=f.read(c + 0x29b, 1)[0], v298=f.read(c + 0x298, 1)[0], f2f=f.read(c + 0xf2f, 1)[0], r=[round(v, 2) for v in F(c + 0x1ec, 2)], own=[hex(f.read_u32(c + 0x1f8 + 4 * k)) for k in range(4)], box=[round(v, 1) for v in F(c + 0x188, 6)], pos=[round(v, 1) for v in F(c + 0x90, 3)], d54=hex(f.read_u32(c + 0xd54)), ign=hex(f.read_u32(c + 0x2b0)))
print('P1', info(p1)); [print('rival', i, info(c)) for i, c in pods[:2]]
if len(sys.argv) > 1: __import__('killmine').killmine(); sys.exit()
f.ws.settimeout(15); tx('cpu.stepping'); rx('cpu.stepping'); tx('cpu.breakpoint.add', address=B + 0x139ecc, enabled=True); rx('cpu.breakpoint.add'); good = 0
for k in range(3):
    i, c = pods[k]; rows = []
    for fr in range(14):
        tx('cpu.resume'); rx('cpu.stepping')
        rows.append((round(F(p1 + 0xd08)[0], 2), f.read_u32(S['l1pod_touches']), f.read(p1 + 0xf35, 1)[0], [round(v, 1) for v in F(p1 + 0x90, 3)]))
        if fr == 2: base = f.read_u32(S['l1pod_touches'])
        if 2 <= fr < 8:                                      # touching for 6 frames
            W(p1 + 0xed0, 5.0); x, y, z = F(p1 + 0x90, 3); W(R + i * 0x9c + 0x30, x, y, z); W(c + 0x90, x + .3, y, z); b = F(p1 + 0x188, 6); W(c + 0x188, *b)
            if fr == 2: W(p1 + 0xd08, 1.6)
    n = rows[-1][1] - base; ok = n >= 1 and rows[3][0] < 0.85; good += ok
    print('rival', i, 'new touches', n, 'ok', ok, [r[:3] for r in rows], flush=True)
print('RESULT', 'PASS' if good == 3 else 'FAIL', flush=True)
__import__('killmine').killmine()

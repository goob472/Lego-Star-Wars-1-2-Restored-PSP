import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]; B = 0x08804000
f.write_u32(lt.NEXT_LEVEL, 224); lt.wait_area(f, 224, 150, presses_max=0); t0 = time.time()
while F(S['R'] + 4) < 3 and time.time() - t0 < 100: time.sleep(.2)
f.write(S['R'] + 4, struct.pack('<f', 1000.0)); t0 = time.time()
while f.read(S['g_death_st'], 1)[0] == 0 and time.time() - t0 < 20: time.sleep(.1)
pts = {0x1109dc: 'restart', 0x1149cc: 'reset+init', 0x1ace60: 'level scripts', S['l1pod_init']: 'l1pod_init', S['l1p_a_createpod_c']: 'createpod', S['l1pod_start']: 'l1pod_start'}
f.ws.settimeout(2)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev, to=15):
    t = time.time()
    while time.time() - t < to:
        try: m = json.loads(f.ws.recv())
        except Exception as e:
            if 'timed out' not in str(e): print('L exc', repr(e)[:120], flush=True); time.sleep(.5)
            continue
        if m.get('event') == ev: return m
        print('L other', ev, str(m)[:160], flush=True)
tx('cpu.stepping'); rx('cpu.stepping')
for a in pts: tx('cpu.breakpoint.add', address=B + a, enabled=True); rx('cpu.breakpoint.add')
n = 0; t0 = time.time()
while n < 25 and time.time() - t0 < 60:
    tx('cpu.resume'); m = rx('cpu.stepping', 25)
    if not m:
        f.ws.settimeout(10); print('L none; death', f.read(S['g_death_st'], 1)[0], 'el', F(S['R'] + 4), 'bps', str(f.call('cpu.breakpoint.list'))[:600], flush=True); break
    pc = m.get('pc', 0) - B; tx('cpu.getAllRegs'); r = rx('cpu.getAllRegs')['categories'][0]; R = dict(zip(r['registerNames'], r['uintValues']))
    print('L', n, pts.get(pc, hex(pc)), {k: hex(R[k]) for k in ('a0', 'a1', 'a2', 'a3', 'ra')}, 'bits', hex(U(0x25c2f8)), flush=True); n += 1
__import__('killmine').killmine()

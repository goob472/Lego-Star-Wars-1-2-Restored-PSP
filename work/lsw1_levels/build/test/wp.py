"""bp.py AREA ADDR [N]: warp, stop at ghidra ADDR (Nth hit), print regs, code pointers on the stack and the area record"""
import os, sys, time, json, struct, base64
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; f = C.start(); ad = int(sys.argv[2], 16); want = int(sys.argv[3]) if len(sys.argv) > 3 else 1
f.ws.settimeout(45)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev + str(p.get('address', '')))))
def rx(ev, t=None):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev and (t is None or m.get('ticket') == t): return m
        if m.get('event') == 'error': print('ERR', m); return m
f.write_u32(lt.NEXT_LEVEL, int(sys.argv[1]))
tx('memory.breakpoint.add', address=B + ad, size=4, enabled=True, read=False, write=True, change=True)
for k in range(want):
    m = rx('cpu.stepping'); tx('cpu.getAllRegs'); q = rx('cpu.getAllRegs')['categories'][0]; R = dict(zip(q['registerNames'], q['uintValues'])); print(k, {n: hex(R[n]) + '(%x)' % (R[n] - B) for n in ('pc', 'ra', 'a0', 'a1', 'a2', 'v0', 's0', 's1', 's2')}, flush=True)
    if k < want - 1: tx('cpu.resume')
tx('cpu.getAllRegs'); m = rx('cpu.getAllRegs'); c = m['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
print({k: hex(v) + ('(%x)' % (v - B) if B <= v < B + 0x480000 else '') for k, v in R.items()})
def rd(a, n):
    tx('memory.read', address=a, size=n); m = rx('memory.read'); return base64.b64decode(m['base64'])
ar, = struct.unpack('<I', rd(B + 0x25c4a0, 4)); raw = rd(ar, 0x1200); w = struct.unpack('<%dI' % (len(raw) // 4), raw); print('area', hex(ar), hex(ar - B), raw[0x80:0xc0])
for o in range(0, 0x1200, 16):
    q = w[o // 4:o // 4 + 4]
    if any(q): print(hex(o), [hex(x) for x in q])
st = struct.unpack('<256I', rd(R['sp'], 1024)); print('stack', [(hex(4 * i), hex(v - B)) for i, v in enumerate(st) if B + 0x100 <= v < B + 0x22e000][:24])
__import__('killmine').killmine()

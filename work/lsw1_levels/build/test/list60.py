"""At f71e0 (icon load for the level's characters): dump the list it gets, and the selectors that chose it."""
import os, sys, time, json, struct, base64
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; f = C.start(); f.ws.settimeout(60)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(*ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') in ev or m.get('event') == 'error': return m
def rd(a, n): tx('memory.read', address=a, size=n); return base64.b64decode(rx('memory.read')['base64'])
tx('cpu.breakpoint.add', address=B + 0xf71e0, enabled=True); rx('cpu.breakpoint.add')
tx('memory.write_u32', address=B + lt.NEXT_LEVEL, value=int(sys.argv[1])); rx('memory.write_u32')
m = rx('cpu.stepping'); tx('cpu.getAllRegs'); c = rx('cpu.getAllRegs')['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
print('a0', hex(R['a0']), hex(R['a0'] - B), 'ra', hex(R['ra'] - B), 's3 level', R['s3'])
u = lambda a: struct.unpack('<i', rd(B + a, 4))[0]
print('b674 %x b654 %d b7e0 %d b680 %d cons %d,%d' % (u(0x25b674) if 0 else u(0x25dedc), u(0x25debc), u(0x25e048), u(0x25dee8), u(0x388128), u(0x38812c)))
L = struct.unpack('<2800h', rd(R['a0'], 5600)); n = next((i for i in range(0, 2800, 2) if L[i] == -1), None); print('entries before -1:', None if n is None else n // 2); print([(L[i], L[i + 1]) for i in range(0, 80, 2)])
__import__('killmine').killmine()

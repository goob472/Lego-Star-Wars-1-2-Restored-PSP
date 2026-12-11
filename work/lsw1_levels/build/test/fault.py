"""fault.py AREA: warp with fast memory off; report the faulting pc, ra, registers and code pointers on the stack."""
import os, sys, time, json, struct, base64
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; f = C.start(); f.ws.settimeout(60); f.write_u32(lt.NEXT_LEVEL, int(sys.argv[1]))
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(*ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') in ev: return m
        if m.get('event') == 'error': return m
try:
    m = rx('cpu.stepping'); print('STOP', json.dumps(m)[:300])
    tx('cpu.getAllRegs'); c = rx('cpu.getAllRegs')['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
    print({k: hex(v) + ('(%x)' % (v - B) if B <= v < B + 0x480000 else '') for k, v in R.items()})
    tx('memory.read', address=R['sp'], size=2048); st = struct.unpack('<512I', base64.b64decode(rx('memory.read')['base64']))
    print('stack', [(hex(4 * i), hex(v - B)) for i, v in enumerate(st) if (B + 0x100 <= v < B + 0x218c00 or B + 0x3ad700 <= v < B + 0x44b000) and v % 4 == 0][:30])
except Exception as e: print('no stop:', type(e).__name__, e)
__import__('killmine').killmine()

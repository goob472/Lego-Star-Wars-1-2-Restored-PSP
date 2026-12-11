"""PodRace_B: conditional breakpoint at 0xfab4 (a2 == -1): ra, regs, backtrace. No presses."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
B = 0x08804000
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
f.pausing = True
print(f.call('cpu.breakpoint.add', address=B + 0xfab4, enabled=True, log=False))
t0 = time.time(); hit = None
f.ws.settimeout(2)
while time.time() - t0 < 20:
    try: m = json.loads(f.ws.recv())
    except Exception: continue
    if m.get('event') == 'cpu.stepping': hit = m; break
f.ws.settimeout(10)
print('hit', hit)
print('P1 pos', struct.unpack('<3f', f.read(f.read_u32(0x2498dc) + 0x6c, 12)) if hit else 'n/a')
if hit:
    r = f.call('cpu.getAllRegs')
    gpr = r['categories'][0]
    for n, v in zip(gpr['registerNames'], gpr['uintValues']): print(n, hex(v), hex(v - B) if B <= v < B + 0x400000 else '')
    try: print(json.dumps(f.call('hle.backtrace', thread=None))[:3000])
    except Exception as e: print('bt err', e)
    try:
        sp = [v for n, v in zip(gpr['registerNames'], gpr['uintValues']) if n == 'sp'][0]
        words = struct.unpack('<64I', f.read(sp, 256))
        print('stack code ptrs', [hex(w - B) for w in words if B + 0x1000 < w < B + 0x220000])
    except Exception as e: print('stack err', e)
__import__('killmine').killmine()

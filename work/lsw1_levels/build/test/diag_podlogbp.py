"""PodRace_B: near x<125 add a non-breaking logging breakpoint at 0xfab4 (a0 a1 a2 ra); print the log tail at the fault."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
B = 0x08804000
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
LOGS = []
_n = f._note
def _note(m):
    if m.get('event') == 'log': LOGS.append(m.get('message', '').rstrip())
    _n(m)
f._note = _note
p1 = f.read_u32(0x2498dc); t1 = time.time()
while time.time() - t1 < 90 and struct.unpack('<f', f.read(p1 + 0x6c, 4))[0] > 112.0: time.sleep(0.1)
print('armed at x', struct.unpack('<f', f.read(p1 + 0x6c, 4))[0], flush=True)
print(f.call('cpu.breakpoint.add', address=B + 0xfab4, enabled=False, log=True, logFormat='FAB4 a0={a0:x} a1={a1:x} a2={a2:x} ra={ra:x}'))
f.ws.settimeout(1); t1 = time.time()
while time.time() - t1 < 300:
    try: f._note(json.loads(f.ws.recv()))
    except Exception: pass
    if any('Bad memory' in l for l in LOGS[-50:]): time.sleep(2); break
for _ in range(20):
    try: f._note(json.loads(f.ws.recv()))
    except Exception: break
fl = [l for l in LOGS if 'FAB4' in l or 'Bad memory' in l or 'MEMMAP' in l]
print('log lines', len(LOGS)); print('\n'.join(fl[-25:]))
__import__('killmine').killmine()

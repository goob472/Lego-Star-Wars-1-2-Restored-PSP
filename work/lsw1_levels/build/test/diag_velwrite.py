"""PodRace_B: who writes P1 velocity +0x78? memory write breakpoint, 40 hits (no presses)."""
import os, sys, time, struct, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(12)
p1 = f.read_u32(0x2498dc); A = p1 + 0x78
f.pausing = True
f.call('memory.breakpoint.add', address=A, size=12, enabled=True, log=False, read=False, write=True, change=False)
hits = []; t0 = time.time()
while len(hits) < 60 and time.time() - t0 < 60:
    msg = json.loads(f.ws.recv())
    if msg.get('event') != 'cpu.stepping': continue
    pc = msg.get('pc'); r = f.call('cpu.getReg', category=0, register=31)
    v = struct.unpack('<3f', f.read(A, 12))
    hits.append((pc - 0x08804000, r.get('uintValue', 0) - 0x08804000, tuple(round(x, 3) for x in v)))
    f._send('cpu.resume', {})
f.call('memory.breakpoint.remove', address=A, size=12)
f._send('cpu.resume', {})
for h in hits: print('pc %06x ra %06x vel %s' % h)
print(collections.Counter(h[0] for h in hits))
__import__('killmine').killmine()

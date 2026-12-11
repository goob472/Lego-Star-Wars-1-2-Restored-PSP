"""Pod area: write breakpoint on P1 +0x29b (dead) and +0xf35 (hp): pc, ra, stack code pointers of each write (no presses)."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
B = 0x08804000
f = C.start(); aid = C.AREA[os.environ.get('POD_AREA', 'podrace_a')]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(5)
p1 = f.read_u32(0x2498dc)
f.pausing = True
for a, n in ((p1 + 0x29b, 1), (p1 + 0xf35, 1)):
    f.call('memory.breakpoint.add', address=a, size=n, enabled=True, log=False, read=False, write=True, change=True)
hits = 0; t0 = time.time(); f.ws.settimeout(2)
while hits < 6 and time.time() - t0 < 90:
    try: m = json.loads(f.ws.recv())
    except Exception: continue
    if m.get('event') != 'cpu.stepping': continue
    hits += 1
    f.ws.settimeout(10)
    r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
    words = struct.unpack('<96I', f.read(g['sp'], 384))
    print('HIT pc %x ra %x  dead %d hp %d  pos %s  stack %s' % (m['pc'] - B, g['ra'] - B, f.read(p1 + 0x29b, 1)[0], f.read(p1 + 0xf35, 1)[0],
          tuple(round(x) for x in struct.unpack('<3f', f.read(p1 + 0x6c, 12))), [hex(w - B) for w in words if B + 0x1000 < w < B + 0x480000][:12]), flush=True)
    f._send('cpu.resume', {}); f.ws.settimeout(2)
print('hits', hits)
__import__('killmine').killmine()

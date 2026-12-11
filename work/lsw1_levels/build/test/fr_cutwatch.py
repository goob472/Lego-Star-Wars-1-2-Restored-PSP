"""Enter free-roam Mos Eisley A through the walkway door and report which cutscenes play in the first 25 s."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start()
def ppos(): return struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
st = (67.65, 0.05, -1.65); f.teleport(*st, hold=0.4); time.sleep(0.5); best = None
for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
    p0 = ppos(); f.stick(sx, sy); time.sleep(0.2); f.stick(0, 0); time.sleep(0.15); d = ppos()[0] - p0[0]
    if best is None or d > best[0]: best = (d, sx, sy)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: break
    f.teleport(*st, hold=0.25); time.sleep(0.2)
if f.read_u32(lt.NEXT_LEVEL) == 0xffffffff:
    f.stick(best[1], best[2]); t = time.time()
    while time.time() - t < 6 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and lt.area(f) == 176: time.sleep(0.1)
    f.stick(0, 0)
import wincap
t0 = time.time()
while time.time() - t0 < 120 and lt.area(f) != 20: time.sleep(0.1)
D = os.environ.get('SHOTDIR', '.')
for k in range(10):
    wincap.grab(os.path.join(D, 'frcut%d.png' % k), 0.35); time.sleep(1.3)
print('shots done, next', hex(f.read_u32(lt.NEXT_LEVEL)))
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
doors = {'Bounty_door1': (3.6, -6.1), 'storm_door2': (-7.5, -1.2), 'R2_door1': (4.9, -10.5), 'C3PO_door1': (8.96, -15.47), 'storm_door1a': (9.07, -19.55)}
import math
tl = []; t1 = time.time()
while time.time() - t1 < 22:
    m = struct.unpack('<16f', f.read(0x2dbda0, 64)); p = ppos(); cx, cz = m[12], m[14]
    tgt = (cx + m[8] * 6, cz + m[10] * 6)                       # a point 6 units along the camera's forward axis
    near = min(doors, key=lambda k: math.hypot(doors[k][0] - tgt[0], doors[k][1] - tgt[1]))
    tl.append((round(time.time() - t1, 1), round(math.hypot(cx - p[0], cz - p[2]), 1), near, round(math.hypot(doors[near][0] - tgt[0], doors[near][1] - tgt[1]), 1)))
    time.sleep(0.5)
print('camera timeline (t, camera-to-player distance, door nearest to where the camera looks, distance):')
last = None
for t, d, n, dd in tl:
    key = (d > 9, n if d > 9 else '')
    if key != last: print('  t=%4.1f cam-player %.1f %s' % (t, d, ('LOOKING NEAR %s (%.1f)' % (n, dd)) if d > 9 else 'on the player')); last = key
seen = {}; t0 = time.time()
while time.time() - t0 < 2:
    area = f.read_u32(lt.CUR_AREA); n = f.read_u32(area + 0x10a8)
    for i in range(min(n, 16)):
        rec = area + 0x8a8 + i * 0x100; inst = f.read_u32(rec + 4)
        if inst and f.read_u32(inst + 0x88) & 1:
            nm = f.read(rec + 8, 48).split(b'\0')[0].decode('latin-1'); seen.setdefault(nm, round(time.time() - t0, 1))
    time.sleep(0.25)
print('area', lt.area(f), 'doors opened by FR:', f.read_u32(S['fr_doors_opened']), '| cutscenes that played (name: seconds after arrival):', seen)
__import__('killmine').killmine()

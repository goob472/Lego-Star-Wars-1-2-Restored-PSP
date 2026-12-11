import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start()
f.write_u32(lt.NEXT_LEVEL, 20); lt.wait_area(f, 20, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(4); sp = struct.unpack('<3f', f.read(f.player() + 0x6c, 12)); print('player spawn', [round(v, 2) for v in sp])
area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc)
for k in range(min(n, 500)):
    g = f.read_u32(arr + 4 * k)
    if not g: continue
    nm = f.read(g, 32).split(b'\0')[0].decode('latin-1')
    if 'door' not in nm.lower(): continue
    raw = f.read(g, 0x180); cand = []
    for o in range(0x20, 0x174, 4):
        x, y, z = struct.unpack_from('<3f', raw, o)
        if all(abs(v) < 150 and (abs(v) > 0.05 or v == 0) for v in (x, y, z)) and (abs(x) > 1.5 or abs(z) > 1.5) and -3 < y < 8:
            cand.append((o, round(x, 1), round(y, 1), round(z, 1), round(math.hypot(x - sp[0], z - sp[2]), 1)))
    if nm in ('Bounty_door1', 'R2_door1', 'storm_door2'): print(nm, 'candidates', cand[:10])
    ptrs = [struct.unpack_from('<I', raw, o)[0] for o in range(0x20, 0x100, 4)]
    best = None
    for o in range(0x20, 0xf4, 4):
        x, y, z = struct.unpack_from('<3f', raw, o)
        if all(abs(v) < 120 for v in (x, y, z)) and abs(x) > 0.3 and abs(z) > 0.3 and -2 < y < 6 and abs(x - round(x)) > 1e-4:
            d = math.hypot(x - sp[0], z - sp[2])
            if best is None: best = (o, round(x, 2), round(y, 2), round(z, 2), round(d, 1))
    print(nm, 'lock', (f.read_u32(g + 0x88) >> 25) & 1, 'first plausible position (offset, x, y, z, distance to spawn):', best)
__import__('killmine').killmine()

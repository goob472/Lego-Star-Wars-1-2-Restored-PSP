import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; aid = int(sys.argv[1])
f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(8); a = U(lt.CUR_AREA); n = U(a + 0x1100); L = U(a + 0x10d8); raw = lambda: f.read(L, n * 0x34)
R = raw()
for i in (0, 1, 2, n - 1): print(i, [round(x, 2) for x in struct.unpack_from('<3f', R, i * 0x34)], R[i * 0x34 + 12:i * 0x34 + 0x34].hex(' ', 4))
near = sorted(range(n), key=lambda i: sum((x - y) ** 2 for x, y in zip(struct.unpack_from('<3f', R, i * 0x34), (0.53, 0, -6.03))))[:3]; print('near the droid spot', [(i, [round(x, 2) for x in struct.unpack_from('<3f', R, i * 0x34)]) for i in near])
k = near[0] if len(sys.argv) < 3 else int(sys.argv[2]); p = struct.unpack_from('<3f', R, k * 0x34); st = lambda: U(U(f.player() + 0x744))
print('player studs', st(), 'active', [R[i * 0x34 + 0x2e] for i in range(n)].count(1)); f.teleport(p[0], p[1] + 0.05, p[2], hold=1.0); t0 = time.time(); last = None
while time.time() - t0 < 25:
    R2 = raw(); k2 = (tuple(i for i in range(n) if not R2[i * 0x34 + 0x2e]), st())
    if k2 != last: print('%.1f' % (time.time() - t0), 'inactive', k2[0], 'player studs', k2[1], flush=True); last = k2
    time.sleep(0.4)
__import__('killmine').killmine()

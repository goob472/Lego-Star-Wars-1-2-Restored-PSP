"""Emulated frames per second in areas, with no polling in between. usage: fps.py area ..."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
def rate(secs=5):
    n0 = U(0x25b104); t = time.time(); time.sleep(secs); return round((U(0x25b104) - n0) / (time.time() - t), 1)
print('hub', rate(), flush=True)
for n in sys.argv[1:]:
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
    time.sleep(8); print(n, aid, [rate() for _ in range(4)], flush=True)
__import__('killmine').killmine()

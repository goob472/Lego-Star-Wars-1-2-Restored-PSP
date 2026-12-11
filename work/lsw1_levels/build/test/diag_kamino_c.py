"""kamino_a -> kamino_c: watch area id / next level / player position for 25 s to see why the area is left."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start()
def go(n):
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0); t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.2)
    return aid
ids = {n: C.AREA[n]['id'] for n in ('kamino_a', 'kamino_c', 'kamino_d')}; print('ids', ids, flush=True)
order = sys.argv[1:] or ['kamino_a', 'kamino_c']
for n in order[:-1]: go(n); time.sleep(8)
aid = go(order[-1]); last = None; t0 = time.time()
while time.time() - t0 < 25:
    a = lt.area(f); nx = f.read_u32(lt.NEXT_LEVEL); p = f.player()
    pos = [round(v, 2) for v in struct.unpack('<3f', f.read(p + 0x6c, 12))] if p > 0x08800000 else None
    key = (a, nx)
    if key != last or int((time.time() - t0) * 2) % 6 == 0: print('t=%.1f area %d next %s pos %s' % (time.time() - t0, a, hex(nx), pos), flush=True)
    last = key; time.sleep(0.5)
__import__('killmine').killmine()

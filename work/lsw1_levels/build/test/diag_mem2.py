import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
def g(tag):
    vals = [(hex(a), hex(f.read_u32(a))) for a in range(0x25c080, 0x25c0c0, 4)]
    print(tag, vals, 'gp-26868', hex(f.read_u32(0x25bf74)), flush=True)
g('hub')
for n in ('podrace_a', 'negotiations_a' if 'negotiations_a' in C.AREA else None):
    if not n: continue
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    f.wait_frames(60); g(n)
__import__('killmine').killmine()

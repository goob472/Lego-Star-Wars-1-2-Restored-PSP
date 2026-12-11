"""diag: warp to an area (story), wait the load, print both players' positions and area/NEXT_LEVEL each second"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
area = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
f = C.start(); aid = C.AREA[area]['id']
f.write_u32(lt.NEXT_LEVEL, aid)
lt.wait_area(f, aid, 150, presses_max=0)
def ppos(p):
    if p < 0x08800000: return None
    return [round(f.read_f32(p + o), 2) for o in (0x6c, 0x70, 0x74)]
for i in range(n):
    ps = [f.read_u32(0x2498dc + 4 * k) for k in range(2)]
    print('t=%d area %d next %x p1 %s p2 %s' % (i, lt.area(f), f.read_u32(lt.NEXT_LEVEL), ppos(ps[0]), ppos(ps[1])), flush=True)
    if lt.area(f) != aid: break
    time.sleep(1)
__import__('killmine').killmine()

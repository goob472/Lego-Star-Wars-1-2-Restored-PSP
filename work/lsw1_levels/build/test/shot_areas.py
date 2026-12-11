"""Window-capture areas of the game in LT_GAME. usage: shot_areas.py OUTDIR PREFIX area [area ...]"""
import os, sys, time, traceback
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, wincap
lt = C.lt; D, pre = sys.argv[1], sys.argv[2]
print('game', lt.GAME, flush=True); f = C.start()
for n in sys.argv[3:]:
    try:
        aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0); t0 = time.time()
        while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
        time.sleep(9); wincap.grab(os.path.join(D, '%s_%s.png' % (pre, n)), 1.0); time.sleep(5)
        print('shot', n, 'alive', lt.area(f) == aid, flush=True)
    except Exception: print('EXC', n); traceback.print_exc()
__import__('killmine').killmine()

import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C
lt = C.lt; f = C.start()
f.write_u32(lt.NEXT_LEVEL, 22); lt.wait_area(f, 22, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(5)
import field_shots; field_shots.run(f, lt, 'story')
__import__('killmine').killmine()

"""Boot the test build with sound, new game -> hub, warp to PodRace_B (race start) and leave it running for play."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
os.environ.setdefault('PTEST_INI', 'ptest_snd.ini')
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA[sys.argv[1] if len(sys.argv) > 1 else 'podrace_b']['id']
f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
print('loaded area', lt.area(f), 'pid', f.pid, flush=True)

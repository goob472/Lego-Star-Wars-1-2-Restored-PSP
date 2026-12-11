"""frame rate over time: fps_long.py AREA [seconds]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; A = int(sys.argv[1]); T = float(sys.argv[2]) if len(sys.argv) > 2 else 60
try:
    f.write_u32(lt.NEXT_LEVEL, A); t = time.time()
    while time.time() - t < 90 and not (lt.area(f) == A and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
    t0 = time.time(); out = []
    while time.time() - t0 < T and lt.area(f) == A:
        n = U(0x25b104); t = time.time(); time.sleep(2); out.append(round((U(0x25b104) - n) / (time.time() - t)))
    print('AREA', A, 'fps every 2 s', out, 'lowest', min(out), 'mean', round(sum(out) / len(out), 1))
finally: __import__('killmine').killmine()

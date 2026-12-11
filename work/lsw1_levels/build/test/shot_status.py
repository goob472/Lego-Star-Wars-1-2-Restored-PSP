import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, wincap
ok = C.run('retake_g', C.CASES['retake_g']); f = C.lt.attach(); D = sys.argv[1]
for k, t in enumerate((6, 6, 6, 6, 6)):
    time.sleep(t)
    try: f.press('cross')
    except Exception as e: print('press err', e)
    time.sleep(1.5); wincap.grab(os.path.join(D, 'status%d.png' % k), 0.5); print(k, 'area', C.lt.area(f), 'two', f.read(0x253b26, 1)[0], flush=True)
__import__('killmine').killmine()

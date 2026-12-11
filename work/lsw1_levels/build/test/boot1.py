import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
t=time.time()
try: f = C.start(); print('START OK', time.time()-t, 'area', C.lt.area(f))
except BaseException as e: print('START FAIL', type(e).__name__, str(e)[:300])
__import__('killmine').killmine()

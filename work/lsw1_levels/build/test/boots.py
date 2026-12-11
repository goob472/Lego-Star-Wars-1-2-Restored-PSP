"""boots.py N: boot N times to the hub, one launch each, no retries; print every outcome."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lt
from fast import Fast
ok = 0
for k in range(int(sys.argv[1])):
    t = time.time(); st = 'launch'
    try:
        f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini')); st = 'title'
        f.wait_frames(1000, timeout=60); f.press('cross'); f.wait_frames(240); f.press('up'); f.wait_frames(15); st = 'newgame'; f.press('cross')
        f.wait_until(lambda: (f.press('cross', wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=60, poll=0, desc='spawn')
        st = 'hub'; f.wait_frames(300); ok += 1; print(k, 'OK area', lt.area(f), '%.0fs' % (time.time() - t), flush=True)
    except Exception as e: print(k, 'FAIL in', st, '%.0fs' % (time.time() - t), type(e).__name__, str(e)[:170], flush=True)
    __import__('killmine').killmine(); time.sleep(3)
print('BOOTS OK', ok, flush=True)

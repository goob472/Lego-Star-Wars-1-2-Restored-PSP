"""Warp to an area id and watch the load; when the debugger stops answering, capture the window and the process state."""
import os, sys, time, struct, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start()
for aid in map(int, sys.argv[1:]):
    f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time(); last = None
    try:
        while time.time() - t0 < 60:
            k = (lt.area(f), hex(f.read_u32(lt.NEXT_LEVEL)))
            if k != last: print('%.1f' % (time.time() - t0), k, flush=True); last = k
            if k == (aid, '0xffffffff') and time.time() - t0 > 25: break
            time.sleep(0.2)
        print('area', aid, 'ok', flush=True)
    except Exception as e:
        print('%.1f HANG' % (time.time() - t0), type(e).__name__, flush=True)
        wincap.grab(os.path.join(os.environ['SHOTDIR'], 'hang.png'), 0.5)
        print(subprocess.run('powershell -NoProfile -Command "Get-Process PPSSPPWindows64 | Select Id,Responding,CPU,WorkingSet64 | Format-List"', capture_output=True, text=True).stdout)
        time.sleep(4); print(subprocess.run('powershell -NoProfile -Command "(Get-Process PPSSPPWindows64).CPU"', capture_output=True, text=True).stdout)
        break
__import__('killmine').killmine()

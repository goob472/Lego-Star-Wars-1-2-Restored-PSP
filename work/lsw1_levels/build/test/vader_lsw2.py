"""The Vader_C ending trigger of check_level_end.py (rocks, duel, opponent's hearts to zero) on LSW2's own Vader_C (the Cantina's
Darth Vader, LSW2 level 31), which runs the same code: tells whether a FAIL of the LSW1 case is the port or the test.
usage: vader_lsw2.py [AREA]   (default: finds the area after LSW2's Vader_B by name)"""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
C.AREA['l1vader_c'] = dict(C.AREA['l1vader_c'], id=int(sys.argv[1]) if len(sys.argv) > 1 else 192)   # the hit loop checks this area
try:
    aid = int(sys.argv[1]) if len(sys.argv) > 1 else 192
    f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.5)
    a = f.read_u32(lt.CUR_AREA); print('area', lt.area(f), 'name', f.read(a, 32).split(b'\0')[0], flush=True); f.wait_frames(120)
    note = C.vader_duel(f); seen = []; t0 = time.time()
    while time.time() - t0 < 120:
        s = (lt.area(f), f.read_u32(lt.NEXT_LEVEL))
        if not seen or seen[-1] != s: seen.append(s)
        if lt.area(f) not in (aid, -1) and lt.area(f) != aid: break
        time.sleep(.5)
    print(note, 'seen', seen, 'RESULT', 'ENDED' if seen[-1][0] != aid else 'STAYED')
finally: __import__('killmine').killmine()

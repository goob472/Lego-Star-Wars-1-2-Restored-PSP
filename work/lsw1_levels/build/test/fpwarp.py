"""fpwarp.py AREA [noterm]: hub -> free-play area with a terminated party list (what party set-up 0x117b20 always leaves), 3 rounds."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; aid = int(sys.argv[1])
for k in range(2):
    f = C.start(); t0 = time.time()
    f.write_u32(0x381a70, 0x00010000); f.write_u32(0x381a74, 0x00010001); f.write_u32(0x381a78, 0x0000ffff)
    f.write_u32(lt.NEXT_LEVEL, aid); r = 'no'
    try:
        while time.time() - t0 < 70:
            if lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: time.sleep(6); r = 'OK player %x now %d' % (f.player(), lt.area(f)); break
            time.sleep(0.4)
    except Exception as e: r = 'CRASH ' + type(e).__name__
    print('RUN', k, aid, r, '%.0fs' % (time.time() - t0), flush=True)
__import__('killmine').killmine()

import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
for aid in map(int, sys.argv[1:]):
    f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 80 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
    time.sleep(5); a = U(lt.CUR_AREA); mask = f.read(0x2c12bc, 0x76); h = struct.unpack('<930h', f.read(U(0x25d3a4), 1860)); on = [i for i in range(930) if mask[i >> 3] >> (i & 7) & 1]
    cur = struct.unpack('<h', f.read(0x242d06, 2))[0]; n0 = U(0x25b104); time.sleep(2)
    print(aid, C.cstr(f, a + 0x80, 60), 'loaded', lt.area(f) == aid, 'sounds', len(on), 'missing', sum(h[i] == -1 for i in on), 'pickups', sum(struct.unpack('<10i', f.read(a + 0x1100, 40))), 'track', cur, 'fps', (U(0x25b104) - n0) // 2, flush=True)
__import__('killmine').killmine()

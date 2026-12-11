import os, sys, time, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start(); U = f.read_u32
for n in sys.argv[1:]:
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
    time.sleep(5); a = U(lt.CUR_AREA); base = U(a + 0x10d0); raw = f.read(base, 0x3400)
    ty = collections.Counter(struct.unpack_from('<b', raw, i * 0x34 + 0x32)[0] for i in range(256)); act = collections.Counter(struct.unpack_from('<b', raw, i * 0x34 + 0x32)[0] for i in range(256) if raw[i * 0x34 + 0x2e])
    print(n, 'flag10cc', U(a + 0x10cc), 'counts', struct.unpack('<10i', f.read(a + 0x1100, 40)), 'types', dict(ty), 'active', dict(act), 'y above ground', sorted(round(struct.unpack_from('<f', raw, i * 0x34 + 4)[0] - struct.unpack_from('<f', raw, i * 0x34 + 0x14)[0], 2) for i in range(256) if raw[i * 0x34 + 0x32] != 255)[::12], flush=True); wincap.grab(os.path.join(os.environ['SHOTDIR'], 'stud_%s.png' % n), 0.5)
__import__('killmine').killmine()

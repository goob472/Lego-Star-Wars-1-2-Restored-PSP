import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; ok = lambda x: 0x08800000 < x < 0x0c000000
def cs(p): return f.read(p, 40).split(b'\0')[0].decode('latin1') if ok(p) else '?'
f.write_u32(lt.NEXT_LEVEL, 205); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 205 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
time.sleep(5); ar = U(lt.CUR_AREA); p, n = U(ar + 0x7f8), U(ar + 0x7fc); print('B', 'area', U(ar + 0x11c), 'count', n, [cs(U(p + i * 200 + 8)) for i in range(min(n, 200))])
b = U(U(ar + 0x144) + 0x1b8); n, p = U(b + 0x6c), U(b + 0x70); L = [cs(U(p + i * 0xd0 + 0xb4)) for i in range(min(n, 900))]; print('B specials', n, [x for x in L if 'trunk' in x or 'target' in x or 'branch' in x])
__import__('killmine').killmine()

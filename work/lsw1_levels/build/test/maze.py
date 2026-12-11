import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 258); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 258 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.2)
for k in range(8): print('N', struct.unpack('<b', f.read(S['ff_n'], 1))[0], [hex(U(U(S['ff_h'] + 12 * i + 8) + 0xb8)) for i in range(8)], flush=True); time.sleep(1)
__import__('killmine').killmine()

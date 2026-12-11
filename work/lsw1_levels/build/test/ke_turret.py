import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); f.write_u32(lt.NEXT_LEVEL, 246)
t0 = time.time()
while time.time() - t0 < 100 and not (lt.area(f) == 246 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.5)
time.sleep(5); a = U(lt.CUR_AREA); tl = U(a + 0x7e0); n = U(tl); p1 = U(0x2498dc)
print('blob target buffer at', hex(0x08804000 + S['ke2_tgtbuf']), 'turrets', n, 'h', [hex(U(S['ke2_h'] + 4 * k)) for k in range(3)], 'p1', hex(p1))
def row(): return 'st %d pos %s tgt %s fl %s' % (U(S['ke2_st']) & 0xff, [round(v, 1) for v in F(S['ke2_tgtbuf'] + 0x90, 3)], [hex(U(tl + 8 + i * 0xdc + 0x1c)) for i in range(min(n, 6))], [hex(struct.unpack('<H', f.read(tl + 8 + i * 0xdc + 0xd4, 2))[0]) for i in range(min(n, 4))])
print(row()); f.write(U(S['ke2_v_fight']) + 0x28, struct.pack('<f', 1.0))
for _ in range(14): time.sleep(1); print(row(), flush=True)
__import__('killmine').killmine()

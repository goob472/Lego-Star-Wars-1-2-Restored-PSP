import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 246); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 246 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
time.sleep(3); A = U(lt.CUR_AREA); tl = U(A + 0x7e0); f.write_u32(U(S['ke2_v_fight']) + 0x28, 0x3f800000)
print('K sym', hex(S['ke2_tgtbuf']), 'list', hex(tl), 'n', U(tl))
for k in range(20):
    print('K st', f.read(S['ke2_st'], 1)[0], 'h', [hex(U(S['ke2_h'] + 4 * i)) for i in range(3)], 'tgt', [hex(U(tl + 8 + i * 0xdc + 0x1c)) for i in range(4)], 'fl', [f.read(tl + 8 + i * 0xdc + 0xcc, 2).hex() for i in range(4)], 'buf', [round(x, 1) for x in struct.unpack('<3f', f.read(S['ke2_tgtbuf'] + 0x90, 12))], 'pos', [round(x, 1) for x in struct.unpack('<3f', f.read(S['ke2_pos'], 12))], flush=True); time.sleep(1)
__import__('killmine').killmine()

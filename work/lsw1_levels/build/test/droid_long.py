"""4 minutes: position of both droids and their target stud every 4 s"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; v3 = lambda a: [round(x, 2) for x in struct.unpack('<3f', f.read(a, 12))]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f.write_u32(lt.NEXT_LEVEL, 199); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 199 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(8); a = U(lt.CUR_AREA); arr = U(0x25c558); dr = [arr + k * 0xf68 for k in (7, 8)]; L = U(a + 0x10d8); f.teleport(3.94, 0.05, 0.0, hold=1.0); t0 = time.time()
while time.time() - t0 < 240:
    w = struct.unpack('<%dI' % (16 * 4), f.read(S['g2_ai'], 256)); row = []
    for c in dr:
        cr = U(c + 4); k = next((i for i in range(4) if w[16 * i] == cr), None); t = w[16 * k + 7] if k is not None else 0
        row.append((C.cstr(f, U(U(cr + 8) + 24), 24), v3(c + 0x6c), ((t - L) // 0x34, v3(t)) if t else None))
    print('%3.0f' % (time.time() - t0), row, 'taken', U(S['l1c2_droid_studs']), flush=True); time.sleep(4)
__import__('killmine').killmine()

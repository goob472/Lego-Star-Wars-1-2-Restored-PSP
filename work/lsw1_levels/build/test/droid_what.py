import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; v3 = lambda b, o=0: [round(x, 2) for x in struct.unpack_from('<3f', b, o)]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f.write_u32(lt.NEXT_LEVEL, 199); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 199 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(8); a = U(lt.CUR_AREA); arr = U(0x25c558); dr = [arr + k * 0xf68 for k in (7, 8)]
cnt = struct.unpack('<10i', f.read(a + 0x1100, 40)); lst = struct.unpack('<10I', f.read(a + 0x10d8, 40)); print('counts', cnt)
def snap(): return {t: f.read(lst[t], cnt[t] * 0x34) for t in range(7) if cnt[t]}
B = snap()
for t in (1, 2): print('type', t, [(v3(B[t], i * 0x34), 'group', struct.unpack_from('<h', B[t], i * 0x34 + 0x2a)[0]) for i in range(cnt[t])])
f.teleport(3.94, 0.05, 0.0, hold=1.0); t0 = time.time(); last = None
while time.time() - t0 < 60:
    X = snap(); off = [(t, i) for t in X for i in range(cnt[t]) if not X[t][i * 0x34 + 0x2e]]; taken = U(S['l1c2_droid_studs'])
    ai = f.read(S['g2_ai'], 64 * 24); w = [struct.unpack_from('<16I', ai, k * 64) for k in range(4)]
    st = [C.cstr(f, U(U(U(c + 4) + 8) + 24), 24) for c in dr]; k = (tuple(off), taken, tuple(st))
    if k != last: print('%.1f' % (time.time() - t0), st, [v3(f.read(c + 0x6c, 12)) for c in dr], 'off', off, 'taken', taken, 'ai', [(hex(x[0]), hex(x[7]), x[9]) for x in w if x[0]], flush=True); last = k
    time.sleep(0.5)
__import__('killmine').killmine()

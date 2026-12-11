"""Negotiations_A: the power droids collect placed silver studs (LocatedCollectable / GoToCollectable) and carry them off."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; v3 = lambda a: [round(x, 2) for x in struct.unpack('<3f', f.read(a, 12))]
f.write_u32(lt.NEXT_LEVEL, 199); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 199 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
time.sleep(8); arr = U(0x25c558); a = U(lt.CUR_AREA); dr = []
for i in range(40):
    c = arr + i * 0xf68
    if not (0x08800000 <= U(c + 0x64) < 0x0c000000 and 0x08800000 <= U(c + 4) < 0x0c000000): continue
    cr = U(c + 4); sc = U(cr)
    try: nm = C.cstr(f, U(sc), 24), C.cstr(f, U(U(cr + 8) + 24), 24)
    except Exception: continue
    ty = struct.unpack('<h', f.read(c + 0xf22, 2))[0]; print(i, hex(c), 'type', ty, nm, v3(c + 0x6c), flush=True)
    if nm[1] in ('Base', 'Update') and 'droid' in (nm[0] + str(ty)).lower(): dr.append((c, cr))
if len(sys.argv) > 1: dr = [(arr + int(k) * 0xf68, U(arr + int(k) * 0xf68 + 4)) for k in sys.argv[1:]]
silver = lambda: (lambda n, raw: sum(1 for i in range(n) if raw[i * 0x34 + 0x2e]))(U(a + 0x1100), f.read(U(a + 0x10d8), 0x34 * 56))
print('watching', [hex(c) for c, _ in dr], 'silver active', silver(), flush=True)
if dr:
    f.teleport(3.94, 0.05, 0.0, hold=1.5)
t0 = time.time(); last = None; nd = 3
while dr and time.time() - t0 < 80:
    if time.time() - t0 > nd:
        nd += 6
        S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
        raw = f.read(S['g2_ai'], 1536); fl = f.read(S['g2_coin_fl'], 64); L = U(a + 0x10d8)
        for k in range(24):
            w = struct.unpack_from('<16I', raw, k * 64)
            if w[0] and w[0] in [cr for _, cr in dr]: print('   ai', hex(w[0]), 'coin', (w[7] - L) / 0x34 if w[7] else None, v3(w[7]) if w[7] else '', 'cc/start', hex(w[8]), 'studs', w[9], 'rec graph %x edge %x side %x step/flags %x' % (w[10], w[11], w[12], w[13]), flush=True)
        g = U(U(U(a + 0x26c) + 0xc) + 8); print('   flags', fl[:56].hex(), 'graph', hex(g), 'nodes', f.read(g + 0x10, 1)[0], flush=True)
    time.sleep(1.0); st = tuple(C.cstr(f, U(U(cr + 8) + 24), 24) for c, cr in dr); s = silver()
    if (st, s) != last or int(time.time() - t0) % 15 == 0: print('%.0f' % (time.time() - t0), st, [v3(c + 0x6c) for c, _ in dr], 'silver', s, flush=True); last = (st, s)
__import__('killmine').killmine()

"""Restored droid routine, whole loop, light sampling: states seen per droid, studs taken, silver left, radius/values used."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start(); U = f.read_u32; v3 = lambda a: [round(x, 2) for x in struct.unpack('<3f', f.read(a, 12))]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f.write_u32(lt.NEXT_LEVEL, 199); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 199 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(8); a = U(lt.CUR_AREA); arr = U(0x25c558); dr = [arr + k * 0xf68 for k in (7, 8)]; cr = [U(c + 4) for c in dr]
for t in range(3): print('type', t, 'radius', struct.unpack('<f', f.read(0x2562a0 + t * 0x34, 4))[0], 'value', U(0x25628c + t * 0x34), 'flag', f.read(0x256292 + t * 0x34, 1)[0] & 1)
n = U(a + 0x1100); lst = U(a + 0x10d8); silver = lambda: f.read(lst, n * 0x34)[0x2e::0x34].count(1); oth = lambda: struct.unpack('<10i', f.read(a + 0x1100, 40))
print('silver', silver(), 'of', n, 'player studs', U(U(f.player() + 0x744)), flush=True)
f.teleport(3.94, 0.05, 0.0, hold=1.5); t0 = time.time(); last = None; trans = [[], []]; shot = 0
while time.time() - t0 < 120:
    st = tuple(C.cstr(f, U(U(x + 8) + 24), 24) for x in cr); s = silver()
    for i in (0, 1):
        if not trans[i] or trans[i][-1] != st[i]: trans[i].append(st[i])
    if (st, s) != last: print('%.0f' % (time.time() - t0), st, [v3(c + 0x6c) for c in dr], 'silver', s, 'taken', U(S['l1c2_droid_studs']), flush=True); last = (st, s)
    if 'GotoRecycleBin' in st and shot < 3: wincap.grab(os.path.join(os.environ['SHOTDIR'], 'droid%d.png' % shot), 0.6); shot += 1
    time.sleep(0.6)
n0 = U(0x25b104); t = time.time(); time.sleep(3); print('fps %.0f' % ((U(0x25b104) - n0) / (time.time() - t)), 'player studs', U(U(f.player() + 0x744)))
for i in (0, 1): print('RESULT droid', i, 'loops', trans[i].count('Recycle'), trans[i][:14])
__import__('killmine').killmine()

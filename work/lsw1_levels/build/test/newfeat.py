import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]
def go(a):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
    time.sleep(2)
for a, n in ((265, 14), (266, 8)):
    go(a); seen = [set() for _ in range(n)]; bad = 0; tot = 0; hp = []
    for k in range(40):
        r = f.read(S['l1v_las'], 20 * n)
        for i in range(n):
            t, on, off, h0, h1, h2 = struct.unpack_from('<fhhIII', r, i * 20); v = (U(h2 + 0xb8) >> 1) & 1 if h2 else -1
            seen[i].add(on); tot += 1; bad += v != on
        p = U(0x2498dc); hp.append(f.read(p + 0xf35, 1)[0]); time.sleep(.15)
    print('N lasers', a, 'blink', sum(len(s) == 2 for s in seen), 'of', n, 'visible != on', bad, 'of', tot, '(a few = mid-frame)', 'hp', sorted(set(hp)), flush=True)
go(225); t0 = time.time()
while F(S['R'] + 4) < 1 and time.time() - t0 < 60: time.sleep(.3)
B = lambda: [((U(U(S['g_boost'] + 12 * i + 8) + 0xb8) >> 1) & 1) if U(S['g_boost'] + 12 * i + 8) else None for i in range(10)]
print('N boosts area', lt.area(f), 'state', f.read(S['g_boost_st'], 1)[0], 'shown', B(), flush=True)
go(226); time.sleep(3); print('N mines area', lt.area(f), 'radius %.3f' % F(S['g_mine_r']), flush=True)
go(258); print('N factory_f maze hidden count', struct.unpack('<b', f.read(S['ff_n'], 1))[0], flush=True)
go(255); print('N factory_b target', struct.unpack('<i', f.read(S['fb'] + 13 * 12 + 8 * 4, 4))[0], 'buttons shown', [(U(U(S['fb'] + (6 + i) * 12 + 8) + 0xb8) >> 1) & 1 for i in range(3)], flush=True)
__import__('killmine').killmine()

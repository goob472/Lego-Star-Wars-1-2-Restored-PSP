"""Force sparkles: with l1fs_check on, every reused group centre/size is compared bit for bit with the game's own result."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start()
for a in sys.argv[1:]:
    aid = int(a) if a.isdigit() else C.AREA[a]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 90 and not (lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.5)
    time.sleep(6); f.write_u32(S['l1fs_check'], 1); r = lambda: [f.read_u32(S[k]) for k in ('l1fs_hits', 'l1fs_miss', 'l1fs_bad')] + [f.read_u32(0x25b104)]
    x = r(); time.sleep(10); y = r(); f.write_u32(S['l1fs_check'], 0); d = [(q - p) for p, q in zip(x, y)]; n = max(1, d[3])
    print('CHECK', a, 'loaded', lt.area(f) == aid, 'frames', d[3], 'reused/frame %.1f measured/frame %.1f mismatches %d' % (d[0] / n, d[1] / n, d[2]), flush=True)
__import__('killmine').killmine()

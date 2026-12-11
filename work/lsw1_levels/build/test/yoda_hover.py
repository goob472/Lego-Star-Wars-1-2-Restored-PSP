"""Yoda's hover: jump -> hover state, height, the actions LSW1 uses and whether their animations are loaded; jump again ends it.
usage: yoda_hover.py AREA..   (an LSW2 area: must stay an ordinary jump)"""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
B = 0x08804000
HOVER = dict(up=0x4a, down=0x4b, land=0x4c, fly=0x25, idle=0xf, force=0x7c)
ok = lambda p: 0x08800000 < p < 0x0c000000
s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
txt = lambda a: f.read(a, 24).split(bytes(1))[0].decode('latin1') if ok(a) else hex(a)
def ch(c): return dict(st=struct.unpack('<b', f.read(c + 0xd7d, 1))[0], hov=f.read(c + 0xd69, 1)[0], act=s16(c + 0x4e), cur=s16(c + 0x4c), play=s16(c + 0x4a),
                       y=round(f.read_f32(c + 0x70), 3), ground=f.read(c + 0x291, 1)[0])
def trace(c, n):
    out = []
    for _ in range(n):
        v = ch(c)
        if not out or any(out[-1][k] != v[k] for k in ('st', 'hov', 'act', 'play')): out.append(v)
        f.wait_frames(3)
    return out
try:
    for a in [int(x) for x in sys.argv[1:]]:
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(8); ids = []
        for i in range(8):
            c = f.read_u32(B + 0x2498dc + 4 * i)
            if c: ids.append((i, s16(c + 0xf22), s16(c + 0xf64), struct.unpack('<b', f.read(c + 0x290, 1))[0], c))
        print('AREA', a, 'now', lt.area(f), [x[:4] for x in ids])
        y = [x for x in ids if x[2] == 5]
        if not y: print('  no Yoda'); continue
        c = y[0][4]; d = f.read_u32(f.read_u32(B + 0x25bec8) + 0x20) + y[0][1] * 0x48
        L = f.read_u32(d + 0x10); es = []; k = 0
        while ok(L) and k < 120:
            q = f.read_u32(L + k * 0x44)
            if not q: break
            es.append((txt(q), hex(s16(L + k * 0x44 + 4) & 0xffff))); k += 1
        print('  def', [hex(x) for x in struct.unpack('<18I', f.read(d, 0x48))], txt(f.read_u32(d)))
        print('  list', len(es), es[-12:])
        an = f.read_u32(c + 0x60); tb = struct.unpack('<160I', f.read(f.read_u32(an + 0xc), 640))
        print('  hover animations loaded', {n: ok(tb[k]) for n, k in HOVER.items()})
        if y[0][3] != 0: print('  not player 1'); continue
        print('  before', ch(c)); f.press('cross', wait=False); print('  jump  ', trace(c, 40))
        f.stick(0, 1); print('  stick ', trace(c, 15)); f.stick(0, 0)
        f.press('cross', wait=False); print('  again ', trace(c, 40))
finally: __import__('killmine').killmine()

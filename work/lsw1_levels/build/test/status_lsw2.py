"""LSW2 status screen unchanged by lsw1_statuskits.c: Blockade Runner -> its status area"""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'status_pages.py'), encoding='utf-8').read()
exec(src[:src.index("# name: (area")]); f = C.start()
def go(a):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 70 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
    time.sleep(1); return f.read_u32(f.read_u32(lt.CUR_AREA) + 0x12c)
try:
    r1 = go(1); r2 = go(2); st = r2 - r1; ids = [i for i in range(1, 30) if f.read_u32(r1 + st * (i - 1) + 4) & 0x40]; print('stride', hex(st), 'status areas', ids)
    f.write_u32(f.read_u32(f.player() + 0x744), 50000); f.write_u32(0x25e0e8, 1)
    f.write_u32(lt.NEXT_LEVEL, ids[0]); t0 = time.time(); seen = []; last = None; done = 0
    while time.time() - t0 < 60:
        n, i, sub = f.read(0x253b29, 3); p = list(f.read(0x253b44, 24)); cur = p[i] if i < 24 else None; k = (cur, sub)
        if lt.area(f) == ids[0] and n and k != last:
            if not seen: t1 = time.time()
            seen.append((round(time.time() - t0, 1),) + k); last = k
        if seen and not done and time.time() - t1 > 2: done = 1; a = f.read_u32(lt.CUR_AREA); print('level', f.read(0x253b84, 1)[0], 'pages', p[:n], 'kit', hex(f.read_u32(a + 0x158)), f.read(a + 0x160, 1)[0], 'idx', f.read(a + 0x161, 1)[0], 'superkit', hex(f.read_u32(S['sk.0'])))
        if k in ((1, 2), (4, 1), (9, 0)) and f.read_f32(0x253ac4) > .6: wincap.grab(os.path.join(D, 'l2_%d_%d.png' % k), 0.6)
        if cur == 9 and f.read_f32(0x253ac4) > 1: break
        time.sleep(.1)
    print(seen)
except Exception as e: print('EXC', repr(e)[:300])
finally: __import__('killmine').killmine()

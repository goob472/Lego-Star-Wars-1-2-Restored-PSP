"""LSW2's own Free Play character list opened at a Cantina door: are the Strangers' portraits empty there too? env SHOTDIR"""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
try:
    for l in range(0, 18): f.write(REC(l), bytes([1, 1, 1, 0, 0, 0]))
    ar = f.read_u32(lt.CUR_AREA); N = [s(f.read_u32(ar + 0x1c0) + i * 0xa0) for i in range(f.read_u32(ar + 0x1c4))]; print(N)
    import sys as _s
    n = (_s.argv[1:] or [x for x in N if '4' in x and ('01' in x or '_1' in x)])[0]; P = door(n); x = sum(p[0] for p in P[:4]) / 4; z = sum(p[2] for p in P[:4]) / 4; print(n, P)
    xs = [p[0] for p in P[:4]]; zs = [p[2] for p in P[:4]]; alongx = max(xs) - min(xs) > max(zs) - min(zs)
    for sg in (-1, 1):
        for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            f.teleport(x + (0 if alongx else .45 * sg), P[0][1] + .05, z + (.45 * sg if alongx else 0), hold=.3); f.wait_frames(40); f.walk(*d, 40); f.wait_frames(50)
            if f.menu_depth() > 0 or lt.area(f) != 176: break
        if f.menu_depth() > 0: break
    print('menu', f.menu_depth(), 'area', lt.area(f)); f.wait_frames(60); shot('cg_0')
    f.press('down'); f.wait_frames(25); shot('cg_1'); f.press('cross'); f.wait_frames(90); shot('cg_2'); print('menu', f.menu_depth())
    f.press('cross'); f.wait_frames(90); shot('cg_3'); print('menu', f.menu_depth())
except Exception as e: print('EXC', repr(e)[:300])
finally: __import__('killmine').killmine()

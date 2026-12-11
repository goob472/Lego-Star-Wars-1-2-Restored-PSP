"""The character grid in two pages (src/lsw1_grid2.c). grid_pages.py diner|cantina [cross]
Opens the Free Play grid at a door, reads page / count / cursor / positions, turns the page with R and L, checks the cursor,
then picks a character (cross: one of the other game's page) and checks who plays the level."""
import os, sys
WHERE = sys.argv[1]; CROSS = 'cross' in sys.argv[2:]; sys.argv = sys.argv[:1]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
import struct, time
h16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
fails = []
def need(name, ok, *more):
    print('  %-46s %s' % (name, 'OK' if ok else 'WRONG'), *more, flush=True)
    if not ok: fails.append(name)
def grid():
    p, n = f.read_u32(0x24a48c), f.read_u32(0x24a490) >> 16
    raw = f.read(p, 16 * (n + 1)); ids = [struct.unpack_from('<h', raw, 16 * i)[0] for i in range(n + 1)]
    raw = f.read(S['lsw1_grid_pos'], 8 * n); pos = [struct.unpack_from('<2f', raw, 8 * i) for i in range(n)]
    return dict(page=f.read_u32(S['lsw1_grid_page']), n=n, ids=ids, top=round(pos[0][1], 3), low=round(min(q[1] for q in pos), 3), state=f.read_u32(0x25d788),
                who=(h16(0x3839f8), h16(0x3839fa)), cur=(f.read_u32(0x2c0e48), f.read_u32(0x2c0e4c)), act=f.read(0x3839fc, 2).hex(), conf=f.read_u32(0x2c0e50))
def show(tag, g): print(tag, {k: v for k, v in g.items() if k != 'ids'}, flush=True)
def checks(tag, g, page):
    show(tag, g)
    need(tag + ': page', g['page'] == page); need(tag + ': only this game', all((i >= 242) == (page == 1) for i in g['ids'][:-1]) and g['ids'][-1] == -1)
    need(tag + ': cursor = character', g['ids'][g['cur'][0]] == g['who'][0], g['who'][0]); need(tag + ': on the screen', g['low'] > -0.9, g['low'])
def tap(b, n=1):
    for _ in range(n): f.press(b); f.wait_frames(25)
try:
    for l in [32, 33, 34, 35, 36, 50, 37, 38, 39, 40, 51, 41, 42, 43, 44, 45, 52]: f.write(REC(l), bytes([1, 1, 1, 0, 0, 7]))
    for l in range(0, 18): f.write(REC(l), bytes([1, 1, 1, 0, 0, 0]))
    f.write_u32(S['lsw1_save_unl'], 0x0f0f0f0f)
    if WHERE == 'diner': enter(); n = os.environ['DOOR']; hub = 59
    else:
        hub = 176; ar = f.read_u32(lt.CUR_AREA); N = [s(f.read_u32(ar + 0x1c0) + i * 0xa0) for i in range(f.read_u32(ar + 0x1c4))]; print([x for x in N if '_to_' in x]); n = os.environ['DOOR']
    P = door(n); x = sum(p[0] for p in P[:4]) / 4; z = sum(p[2] for p in P[:4]) / 4; xs = [p[0] for p in P[:4]]; zs = [p[2] for p in P[:4]]; alongx = max(xs) - min(xs) > max(zs) - min(zs)
    for sg in (-1, 1):
        for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            f.teleport(x + (0 if alongx else .45 * sg), P[0][1] + .05, z + (.45 * sg if alongx else 0), hold=.3); f.wait_frames(50); f.walk(*d, 70); f.wait_frames(60)
            if f.menu_depth() > 0 or lt.area(f) != hub: break
        if f.menu_depth() > 0: break
    print('door', n, 'menu', f.menu_depth(), 'area', lt.area(f)); tap('down'); f.press('cross'); t0 = time.time()
    while time.time() - t0 < 15 and f.read_u32(0x25d788) != 1 or time.time() - t0 < 2: f.wait_frames(10)
    f.wait_frames(40)
    V = lambda: dict(level=f.read_u32(0x25d798), state=f.read_u32(0x25d788), n=f.read_u32(0x24a49c) >> 16, page=f.read_u32(S['lsw1_grid_page']), who=h16(0x3839f8), cur=f.read_u32(0x2c0e48), conf=f.read_u32(0x2c0e50))
    v = V(); print('vehicle grid', v); ids = [struct.unpack_from('<h', f.read(f.read_u32(0x24a498), 16 * v['n']), 16 * i)[0] for i in range(v['n'])]; print('ids', ids); shot('gv_%s_0' % WHERE)
    need('opened', v['state'] == 1); need('cursor on the vehicle list', v['cur'] < v['n'] and ids[v['cur']] == v['who'])
    for b in ('rtrigger', 'ltrigger'): tap(b); w = V(); need(b + ' does nothing', w == v, w)
    tap('right'); w = V(); need('moves in the vehicle list', ids[w['cur']] == w['who'], w)
    for k in range(30):
        tap('cross'); w = V()
        if w['conf'] or w['state'] != 1: break
        tap('right')
    need('confirmed', w['conf'] == 1 or w['state'] != 1, w); t0 = time.time()
    if w['state'] == 1: tap('cross')
    while time.time() - t0 < 90 and (lt.area(f) in (hub, -1) or f.read_u32(0x25ce9c if False else lt.NEXT_LEVEL if hasattr(lt, 'NEXT_LEVEL') else lt.CUR_AREA) == 0): time.sleep(1)
    time.sleep(6); need('level started', lt.area(f) not in (hub, -1), 'area', lt.area(f), 'player', f.read_u32(f.player() + 0xf20) >> 16, 'pick', w['who'])
    print('RESULT', 'PASS' if not fails else 'FAIL %s' % fails)
except Exception as e: print('EXC', repr(e)[:400])
finally: __import__('killmine').killmine()

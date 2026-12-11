"""LSW2's own Cantina shop: find the counter (floor type 0xe), open it, capture the pages. env SHOTDIR"""
import os, sys, time, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.'); f = C.start(); R = {}
def press(b, n=24): f.press(b, 4); f.wait_frames(n)
v3 = lambda a: [round(x, 2) for x in struct.unpack('<3f', f.read(a, 12))]
try:
    cam, to = f.read_u32(0x25df78), f.read_u32(0x25df7c); print('shop_cam', v3(cam), v3(to)); c, t = v3(cam), v3(to); found = 0
    dx, dz = t[0] - c[0], t[2] - c[2]
    for k in (0, .25, .5, -.25, -.5, .75, 1.0, -1.0):
        for s in (0, .4, -.4, .8, -.8):
            x, z = c[0] + dx * k - dz * s, c[2] + dz * k + dx * s
            P = f.teleport(x, c[1] - 0.4, z, hold=0.15); f.wait_frames(14); ty = f.read(P + 0x295, 1)[0]
            if ty == 0xe or f.menu_depth(): print('counter', round(x, 2), round(z, 2), 'type', ty); found = 1; break
        if found: break
    t0 = time.time()
    while time.time() - t0 < 6 and not f.menu_depth(): time.sleep(0.2)
    f.wait_frames(60); print('open', f.menu_depth(), hex(f.read_u32(0x25d844))); wincap.grab(os.path.join(D, 'c1.png'), 0.6)
    if f.menu_depth():
        for n in range(4):
            press('cross', 50); wincap.grab(os.path.join(D, 'c%d.png' % (n + 2)), 0.6); print('page', f.read_u32(0x25e294), [f.read_u32(a) for a in (0x25e010, 0x25e28c, 0x25e290)], flush=True)
            press('circle', 40); press('right', 25)
        R['cantina pages'] = f.read_u32(0x25e010) != 13 and f.read_u32(0x25e290) == 24
except Exception as e: print('EXC', repr(e)[:300]); R['exc'] = False
finally: __import__('killmine').killmine()
print('RESULT', 'PASS' if R and all(R.values()) else 'FAIL', R)

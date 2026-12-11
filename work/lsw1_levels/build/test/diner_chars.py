"""Dexter's Diner: who is in it, do Dexter (240) and WA-7 (241) move, and does the counter open the shop.
Enters the Diner the way a player does (pause menu entry), then only reads memory.
usage: SHOTDIR=dir python diner_chars.py"""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.'); f = C.start()
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def listing(tag):
    base, n = f.read_u32(C.CHARS), f.read_u32(C.NCHARS); out = {}
    pl = [f.read_u32(0x2498dc + 4 * k) for k in range(2)]
    for k in range(min(n, 64)):
        c = base + k * C.CSTRIDE
        if not f.read_u32(c + 0x20c) & 1: continue
        e = f.read_u32(c + 0x64); nm = C.cstr(f, f.read_u32(e + 0xc), 40) if e > 0x08800000 else '?'
        pos = [round(f.read_f32(c + o), 2) for o in (0x6c, 0x70, 0x74)]
        out[k] = (nm, pos); print(tag, k, 'P%d' % pl.index(c) if c in pl else '--', nm, (f.read_u32(c + 0xf20) >> 16) & 0xffff, pos, flush=True)
    return out


try:
    f.press('start'); f.wait_frames(50); idx = f.read_u32(S['lsw1_pd_index'])
    if idx > 100: raise SystemExit('no Diner entry in the pause menu')
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(30); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    print('area', lt.area(f), flush=True); time.sleep(5)
    cs = f.read_u32(0x25bec8); slots = f.read_u32(cs + 0x1c)
    w = f.read_u32(slots + 240 * 2); print('model slots 240/241:', hex(w & 0xffff), hex(w >> 16), flush=True)
    print('serving locators (Cantina table, 0 = none): menu', f.menu_depth())
    for k in range(4): listing('t%d' % (k * 6)); time.sleep(6)
    wincap.grab(os.path.join(D, 'diner_counter.png'), 0.6)
    f.teleport(-7.8, 0.05, 0.6, hold=0.5); f.wait_frames(60); t0 = time.time()
    while time.time() - t0 < 8 and f.menu_depth() == 0: time.sleep(0.3)
    print('counter: menu depth', f.menu_depth(), 'shop items', f.read_u32(0x25e28c), flush=True); time.sleep(1.5)
    wincap.grab(os.path.join(D, 'diner_shop.png'), 0.6)
finally:
    __import__('killmine').killmine()

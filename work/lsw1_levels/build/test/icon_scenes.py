"""Diner: every scene the HUD icon table points at, its per-pass bit, and which icons it supplies."""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C, time
lt = C.lt; f = C.start(); S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
try:
    f.press('start'); f.wait_frames(50)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); t0 = time.time()
    while time.time() - t0 < 60 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(2); a = f.read_u32(lt.CUR_AREA); t = f.read_u32(a + 0x1148); d = {}
    for i in range(0x231):
        e = struct.unpack('<4I', f.read(t + 16 * i, 16))
        if e[2]: d.setdefault(e[0], []).append(i)
    L = [f.read_u32(0x381230 + 4 * i) for i in range(0xf0)]; ents = f.read_u32(f.read_u32(0x25bec8) + 0x20)
    for c in (18, 202): print('char', c, 'icon', hex(f.read_u32(ents + c * 0x48 + 0x3c) >> 16))
    for s, ic in d.items(): ds = f.read_u32(s + 0x1b8); print(hex(s), 'display', hex(ds), 'flags', hex(f.read_u32(ds + 0x74)), 'char scene' if s in L else 'area154' if s == f.read_u32(a + 0x154) else '', 'icons', [hex(x) for x in ic[:14]], len(ic))
    for n, p in (('25c07c', 0x25c07c), ('25c080', 0x25c080), ('25c078', 0x25c078), ('25c088', 0x25c088), ('area144', a + 0x144)): print(n, hex(f.read_u32(p)))
finally: __import__('killmine').killmine()

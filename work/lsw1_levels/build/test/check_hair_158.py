"""Issue #158: Anakin's (Episode III) hairpiece takes the light evenly. PASS/FAIL from memory.

Cruiser_C (area 272): his hairpiece is a textured half (materials 13, 15) and a plain half (14). The textured half has
the PS2's colour scale (0.5) and the GE's texture colour doubling (TFUNC 0xc9010100, src/lsw1_hairlight.c), so that both
halves take light up to 2.0; the plain half and his other textured materials stay as TT made them.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_hair_158.py [capture.png]
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA, ANAKIN, NMAT, NTEX = 272, 91, 20, 9
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def ptrs(a, n): return [x for x in struct.unpack('<%dI' % (n // 4), f.read(a, n)) if 0x08804000 <= x < 0x0bff0000 and not x & 3]


def model(ch):
    """the character's loaded model: {texture ids, count 9, materials, count 20, 1}, one or two pointers away"""
    for x in ptrs(ch, 0x400):
        for y in [x] + ptrs(x, 0x40):
            h = struct.unpack('<5I', f.read(y, 20))
            if h[1] == NTEX and h[3] == NMAT and h[4] == 1: return y
    return 0


def mat(m, i):
    r = U(U(m + 8) + 4 * i); w = struct.unpack('<144I', f.read(r, 576))
    return dict(colour=[round(x, 3) for x in struct.unpack('<3f', f.read(r + 0x284, 12))],
                tfunc=[hex(x) for x in w if x >> 24 == 0xc9], light=[hex(x) for x in w if x >> 24 in (0x55, 0x56)][:2])


try:
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(600):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    ps = [p for p in (U(0x2498dc + 4 * i) for i in range(4)) if p]
    an = next((p for p in ps if struct.unpack('<h', f.read(p + 0xf22, 2))[0] == ANAKIN), 0)
    m = model(an) if an else 0
    check('Cruiser_C: Anakin (91) and his model', m, area=lt.area(f), model=hex(m))
    if m:
        for i in (13, 15):
            x = mat(m, i); check('hair, textured half (material %d): doubled' % i, x['colour'] == [0.5] * 3 and x['tfunc'] == ['0xc9010100'] and x['light'] == ['0x557f7f7f', '0x567f7f7f'], **x)
        x = mat(m, 14); check('hair, plain half (14): as TT made it', x['colour'] == [0.396, 0.196, 0.0] and x['tfunc'] == ['0xc9000100'], **x)
        for i in (8, 9):
            x = mat(m, i); check('another textured material (%d): as TT made it' % i, x['colour'] == [1.0] * 3 and x['tfunc'] == ['0xc9000100'], **x)
        print('materials switched so far', U(G(S['l1hl_done'])))
    if len(sys.argv) > 1:
        import wincap
        for k in range(14):
            if not U(0x25dec8): break
            f.press('start'); f.wait_frames(40)
        f.wait_frames(120); wincap.grab(sys.argv[1], 1.0)
finally:
    __import__('killmine').killmine()
good = all(res) and len(res) == 6
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)

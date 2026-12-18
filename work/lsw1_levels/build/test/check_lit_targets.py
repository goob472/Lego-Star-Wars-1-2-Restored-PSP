"""Shot targets turn lit, not invisible (issue #101). PASS/FAIL from GE frame dumps, no screenshots.

LSW1's shooting targets are Force lights (.for type 11 -> LSW2 0x8). When one is done, the engine hides it and draws its
partner (name up to the first '_' + "b": target_a1 -> target_b, the same mesh with bright vertex colours) at the
target's own matrix every frame (0x1a758c -> 0x15d0c). In Rescue_B the target hangs in a wall socket: gen_disp's
depth_layers draws target_a1 DECAL_ZBIAS + 8 steps nearer (rank 3, GE 0x47 = 32767 + 24) so it wins over the socket,
but target_b, parked at x -38, got no rank, so at the target's place its face lost to the socket and only the rim
showed. gen_disp now gives the partner its lights' rank.

The check, at the issue's spot (Rescue_B, (12.2, 7.3, -12.1), facing the target): GE frame dump, then the target is
finished as 0x1a3538 leaves it (record +0x20: clear 0x1002, set 0x101; special +0xb8: clear 0x202), then a second dump.
Each dump counts the draws with the target's depth bias (viewport Z position 32767 + DECAL_ZBIAS + 8). PASS when the
first dump has some and the second has as many: the lit target is drawn with the same bias where the dim one was.
Before the fix the second dump had fewer (the target's own draws gone, none for the partner).
env: LT_AREA (215), LT_NAME (target_a1), LT_VIEW (x,y,z of the place to stand), LT_RANK (3).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_lit_targets.py
"""
import os, sys, struct, base64
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C, ge_dump
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = int(os.environ.get('LT_AREA', '215')); NAME = os.environ.get('LT_NAME', 'target_a1')
VIEW = tuple(map(float, os.environ.get('LT_VIEW', '12.2,7.3,-12.1').split(',')))
RANK = int(os.environ.get('LT_RANK', '3'))
ZB = 32767.0 + 16.0 + 4 * (RANK - 1)


def cstr(p):
    b = f.read(p, 48); return b[:b.index(0)].decode('latin1') if 0 in b else b.decode('latin1')


def biased():
    r = f.call('gpu.record.dump'); uri = r.get('uri', '') if isinstance(r, dict) else ''
    if not uri: return None
    ps = ge_dump.prims(base64.b64decode(uri.split(',', 1)[1]))
    return sum(1 for R in ps if abs(ge_dump.f24(R[0x47]) - ZB) < 0.5)


ok = False
try:
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(12):                                   # the chapter's opening crawl
        if U(G(0x25c49c)) != 1 and k > 1: break
        f.press('start'); f.wait_frames(30)
    for k in range(400):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(120)
    for _ in range(8):
        f.teleport(*VIEW, hold=2.0); f.wait_frames(90)
        q = struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
        if abs(q[0] - VIEW[0]) + abs(q[2] - VIEW[2]) < 1.5: break
    print('area', lt.area(f), 'player at', ['%.2f' % x for x in q], flush=True)
    L = U(G(0x25c4a0)); base, n = U(L + 0x7f8), U(L + 0x7fc); ent = None
    for i in range(min(n, 400)):
        e = base + 200 * i
        if U(e + 8) > 0x08800000 and cstr(U(e + 8)) == NAME: ent = e
    if ent is None: print('FAIL: no Force record', NAME); sys.exit(1)
    lit = struct.unpack('<3I', f.read(ent + 0x24, 12)); typ = U(U(ent + 0x40) + 4)
    print('record %x type %x, lit partner %s' % (ent, typ, 'found' if lit[2] else 'MISSING'), flush=True)
    b0 = biased(); f.wait_frames(10); b0b = biased()
    fl = struct.unpack('<H', f.read(ent + 0x20, 2))[0]; f.write(ent + 0x20, struct.pack('<H', (fl & 0xeffd) | 0x101))
    si = U(ent + 0x14); f.write_u32(si + 0xb8, U(si + 0xb8) & ~0x202)
    f.wait_frames(30); b1 = biased(); f.wait_frames(10); b1b = biased()
    print('draws with the target\'s depth bias (Z position %.0f): dim %s %s, after the hit %s %s' % (ZB, b0, b0b, b1, b1b), flush=True)
    ok = typ == 8 and bool(lit[2]) and None not in (b0, b0b, b1, b1b) and min(b0, b0b) > 0 and min(b1, b1b) >= min(b0, b0b)
finally:
    __import__('killmine').killmine()
print('PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)

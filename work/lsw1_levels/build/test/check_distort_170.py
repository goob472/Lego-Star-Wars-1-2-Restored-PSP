"""Issue #170: no dust under Yoda's hover chair. PASS/FAIL from the particles taken and the GE's own list.

YODA_HOVER_01 is one of LSW1's distortion particles (kind 7): drawn in layer 2 from a copy of the picture. LSW2's PSP engine
never draws layer 2. src/lsw1_distort.c draws it after layer 1, takes 0x415c0's quads for these particles out of the list and
draws each one as a fan that bends the picture behind it (from a copy in the free block at the end of video memory).
This loads Kashyyyk_A (area 282, Yoda is player 1), makes him hover (cross) and, twice:
  - with the fix off (lsw1_distort_on = 0): no particle is taken and the frame has no fan;
  - with it on: particles are taken (lsw1_distort_n) and the frame draws them: triangle fans of the fan vertex type textured
    from the free block, near Yoda's feet on the picture, with depth tested, after the copy into the free block; and 0x415c0's
    own quads for them (vertex type 0x19e, a grey cloud) are not drawn: no more 0x19e draws than with it off.
Screenshots of both go to OUTD (default: the scratch folder of the test harness) for a look.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_distort_170.py
"""
import os, sys, struct, base64
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
import ge_dump
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
B = 0x08804000
G = lambda x: x + B
OUTD = os.environ.get('OUTD', os.path.join(C.ROOT, 'work', 'lsw1_levels', 'build', 'test', 'out'))
FAN, SPARE = 0x80011f, 0x1bc000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def fans(raw):
    """the frame's draws with the fan vertex type: (count, textured from the free block, depth tested, vertices' mean x, y);
    also .quads (draws of 0x415c0's vertex type 0x19e), .copy (draw index of the first sprite draw into the free block),
    .first (draw index of the first fan) and .back (the target is the picture again at the first fan)"""
    o = 24; n, _ = struct.unpack_from('<II', raw, o); o += 8; blocks = []
    for _ in range(2):
        L = struct.unpack_from('<I', raw, o)[0]; blocks.append(ge_dump._unz(raw[o + 4:o + 4 + L])); o += 4 + L
    cmds, buf = blocks; R = [0] * 256; vert = b''; out = []; fans.quads = 0; fans.copy = fans.first = None; fans.back = False; nd = 0
    for i in range(n):
        typ, sz, ptr = struct.unpack_from('<BII', cmds, i * 9)
        if typ == 0:
            W = struct.unpack_from('<512I', buf + bytes(2048), ptr); k = 17
            for a, b in ge_dump.RANGES:
                for c in range(a, b + 1): R[c] = W[k] & 0xffffff; k += 1
        elif typ == 2: vert = buf[ptr:ptr + sz]
        elif typ == 1:
            for w in struct.unpack_from('<%dI' % (sz // 4), buf, ptr):
                c, v = w >> 24, w & 0xffffff; R[c] = v
                if c == 0x04:
                    nd += 1; fbp = ((R[0x9d] & 0xff0000) << 8 | R[0x9c]) & 0x1fffff
                    if R[0x12] == 0x19e and v & 0xffff: fans.quads += 1
                    if R[0x12] == 0x800103 and fbp == SPARE and fans.copy is None: fans.copy = nd
                    if R[0x12] == FAN and fans.first is None: fans.first = nd; fans.back = fbp == 0x88000
                if c == 0x04 and R[0x12] == FAN and (v >> 16) & 7 == 4:
                    tex = ((R[0xa8] & 0x0f0000) << 8 | R[0xa0]) & 0x1fffff
                    xy = [struct.unpack_from('<2h', vert, j * 20 + 12) for j in range(min(v & 0xffff, len(vert) // 20))]
                    out.append((v & 0xffff, tex == SPARE, R[0x23] & 1, sum(p[0] for p in xy) / max(1, len(xy)), sum(p[1] for p in xy) / max(1, len(xy))))
    return out


try:
    os.makedirs(OUTD, exist_ok=True)
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    AREA = 282; lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(12):                                 # the level's intro: skipped
        if U(G(0x25c49c)) != 1 and k > 1: break
        f.press('start'); f.wait_frames(30)
    for k in range(600):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(240)
    p = U(0x2498dc)
    for k in range(40):                                 # until Yoda answers the stick (the intro is over)
        a0 = struct.unpack('<3f', f.read(p + 0x6c, 12)); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20)
        a1 = struct.unpack('<3f', f.read(p + 0x6c, 12))
        if abs(a1[0] - a0[0]) + abs(a1[2] - a0[2]) > 0.01: break
    f.wait_frames(60)
    check('in Kashyyyk_A', lt.area(f) == AREA, area=lt.area(f))
    sys.path.insert(0, os.path.join(C.ROOT, 'tools', 'harness')); import vramshot
    HOVER = 0x4a
    act = lambda: struct.unpack('<H', f.read(p + 0x4e, 2))[0]
    quads = {}
    for on in (0, 1):
        f.write_u32(G(S['lsw1_distort_on']), on); f.write_u32(G(S['lsw1_distort_n']), 0)
        for tries in range(5):                          # standing first (a while), then a jump: the hover (action 0x4a)
            for k in range(30):
                if act() not in (HOVER, 1): break
                f.wait_frames(20)
            f.wait_frames(60)
            f.press('cross')                            # Yoda's jump goes into the hover by itself (sabre away)
            for k in range(12):
                f.wait_frames(5)
                if act() == HOVER: break
            if act() == HOVER: break
        f.wait_frames(20)
        check('%s: hovering' % ('on' if on else 'off'), act() == HOVER, act=hex(act()))
        n = U(G(S['lsw1_distort_n']))
        f.ws.settimeout(240); r = f.call('gpu.record.dump'); f.ws.settimeout(30)
        fl = fans(base64.b64decode(r['uri'].split(',', 1)[1]))
        vramshot.shot(f, os.path.join(OUTD, 'distort_170_%s.png' % ('on' if on else 'off')), 0, '8888')
        quads[on] = fans.quads
        if not on:
            check('off: no particle taken, no fan', n == 0 and not fl, taken=n, fans=len(fl))
        else:
            check('on: particles taken', n > 0, taken=n)
            check('on: one fan each, from the free block, depth tested', len(fl) > 0 and all(x[0] == 10 and x[1] and x[2] for x in fl),
                  fans=len(fl), first=fl[:2])
            mx = sum(x[3] for x in fl) / max(1, len(fl)); my = sum(x[4] for x in fl) / max(1, len(fl))
            check('on: the fans are near the middle-bottom of the picture', 150 < mx < 360 and 200 < my < 416, x=round(mx), y=round(my))
            check('on: the copy into the free block comes first, then the fans on the picture',
                  fans.copy is not None and fans.first is not None and fans.copy < fans.first and fans.back, copy=fans.copy, first=fans.first)
            check("on: 0x415c0's own quads for them are not drawn (no more 0x19e draws than off)", quads[1] <= quads[0], off=quads[0], on=quads[1])
    for k in range(120): f.wait_frames(5)               # a while with it on: no crash
    check('still running', f.player() > 0x08800000 and lt.area(f) == AREA)
finally:
    print('PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)), flush=True)
    __import__('killmine').killmine()

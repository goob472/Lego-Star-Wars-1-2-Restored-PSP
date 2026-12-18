"""Issue #163: Yoda's hover chair in Defense of Kashyyyk. PASS/FAIL from memory.

LSW1 has no chair creature: its character draw (0x22f974) draws the Saucer's model (character 73) with Yoda's animation
state while he plays a hover animation, and he hovers when he jumps with his lightsabre away (0x288f00).
1. Kashyyyk_A: no character of the area is the Saucer (it was player 2, taggable); player 1 is Yoda, player 2 Chewbacca.
2. The Saucer's model is loaded (model table 0x25bec8 +0x1c) and has the five hover actions (+0xc: 0xf, 0x25, 0x4a, 0x4b,
   0x7c), as Yoda's.
3. Sabre away, jump: he hovers and the chair is drawn (lsw1_chair_drawn counts up, lsw1_moves.c lsw1_yoda_chair).
4. Sabre out, on the ground and after a jump: no chair (no hover).
5. Sabre away, jump twice: the double jump out of the hover plays jump2 (LSW1 0x286338; it played nothing before).
  tools/venv-mac/bin/python work/lsw1_levels/build/test/check_chair_163.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    AREA = 282; lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(12):
        if U(G(0x25c49c)) != 1 and k > 1: break
        f.press('start'); f.wait_frames(30)
    for k in range(600):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(240)
    # the Saucer's number: the character table entry named Saucer (0x25bec8 +0x20, 0x48 each, +0xc name)
    sys_ = U(G(0x25bec8)); tab = U(sys_ + 0x20); saucer = -1
    for i in range(U(sys_)):
        if C.cstr(f, U(tab + i * 0x48 + 0xc), 16).lower() == 'saucer': saucer = i; break
    check('the Saucer has a character number', saucer > 0, saucer=saucer)
    base = U(G(0x25c558)); n = U(G(0x25de9c))
    types = [s16(base + i * 0xf68 + 0xf22) for i in range(min(n, 64))]
    check('1. no character of Kashyyyk_A is the Saucer', saucer not in types, n=n)
    p1, p2 = U(G(0x2498dc)), U(G(0x2498dc) + 4)
    check('1. player 1 is Yoda', s16(p1 + 0xf64) == 5, p1=s16(p1 + 0xf64))
    check('1. player 2 is Chewbacca, not the Saucer', p2 > 0x08800000 and s16(p2 + 0xf64) == 11 and s16(p2 + 0xf22) != saucer,
          p2=s16(p2 + 0xf22) if p2 > 0x08800000 else None)
    sl = s16(U(sys_ + 0x1c) + 2 * saucer); acts = []
    if sl >= 0:
        m = U(sys_ + 0x18) + sl * 0x54; at = U(m + 0xc)
        acts = [a for a in (0xf, 0x25, 0x4a, 0x4b, 0x7c) if U(at + 4 * a)]
    check('2. the Saucer model is loaded with its five hover actions', sl >= 0 and len(acts) == 5, slot=sl, acts=[hex(a) for a in acts])
    # control: the area's intro may still run; wait until the stick moves him, then let him stop
    pos = lambda: struct.unpack('<3f', f.read(p1 + 0x6c, 12))
    for k in range(40):
        a0 = pos(); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20)   # his walk with the stick is slow (0.144)
        if abs(pos()[0] - a0[0]) + abs(pos()[2] - a0[2]) > 0.01: break
    check('the player has control', k < 39, waited=k)
    drawn = lambda: U(G(S['lsw1_chair_drawn']))
    c0 = drawn(); f.wait_frames(60)
    check('3. no chair standing (sabre away)', drawn() == c0, d=drawn() - c0)
    f.press('cross'); f.wait_frames(40); c1 = drawn()
    check('3. jump with the sabre away: hover, chair drawn', c1 - c0 > 10, d=c1 - c0, act=hex(s16(p1 + 0x4e) & 0xffff))
    f.press('cross'); f.wait_frames(150)          # jump again ends the hover; land
    # 5. jump, and jump again while rising into the hover: LSW1's double jump out of it (0x279d44), animation jump2
    f.press('cross'); f.wait_frames(4); f.press('cross'); seen = set()
    for _ in range(30): seen.add(s16(p1 + 0x4e)); f.wait_frames(1)
    check('5. double jump with the sabre away plays jump2 (action 9)', 9 in seen, seen=sorted(seen))
    f.wait_frames(150)
    # 6. the dust under him (LSW1 0x2897c4, 96 a second): alive through hoverin too; the particle group of YODA_HOVER_01
    #    (types gp-0x763c, the type's group +0x3d0, groups gp-0x7654 0x2f0 each, live count +0x146)
    GP = 0x262868
    t = U(U(lt.CUR_AREA) + 0x13c); ty = next(struct.unpack('<i', f.read(U(t + 8) + i * 0x14, 4))[0] for i in range(U(t + 4))
                                             if C.cstr(f, U(t + 8) + i * 0x14 + 4, 16).upper() == 'YODA_HOVER_01')
    tp = U(U(G(GP - 30268)) + 4 * ty)
    def dust():
        gi = struct.unpack('<h', f.read(tp + 0x3d0, 2))[0]
        return 0 if gi < 0 else struct.unpack('<h', f.read(U(G(GP - 30260)) + gi * 0x2f0 + 0x146, 2))[0]
    f.press('cross'); rise = []; hov = []
    for _ in range(40):
        f.wait_frames(2); a = s16(p1 + 0x4e)
        (rise if a == 0x4a else hov).append(dust())
    check('6. dust under him while he rises (hoverin)', max(rise or [0]) > 0, rise=rise[:12])
    check('6. dust at LSW1\'s rate in the hover (about twice the 14 of half rate)', max(hov or [0]) >= 22, hover=hov[-8:])
    f.press('cross'); f.wait_frames(150)
    # 7. the double jump out of hoverin blends hoverin into jump2 (two kinds of animation): no jump of the pose. His body
    #    point (+0x1b0) against his position (+0x70) moved 0.36 in one frame when the blend ended (the first pose stood still)
    f.press('cross', frames=10); f.wait_frames(8); f.press('cross', frames=12, wait=False); off = []; acts = set()
    for _ in range(50):
        y = struct.unpack('<f', f.read(p1 + 0x70, 4))[0]; b0 = struct.unpack('<f', f.read(p1 + 0x1b0, 4))[0]
        acts |= {s16(p1 + 0x46), s16(p1 + 0x48), s16(p1 + 0x4a)}
        off.append(round(b0 - y, 3)); f.wait_frames(1)
    jumps = [abs(off[i + 1] - off[i]) for i in range(len(off) - 1)]
    check('7. double jump out of hoverin: hoverin then jump2 played', 0x4a in acts and 9 in acts, acts=sorted(acts))
    check('7. ... and the pose blends (no jump of its body point)', max(jumps) < 0.12, most=round(max(jumps), 3), off=off[::5])
    f.wait_frames(150)
    f.press('square'); f.wait_frames(60)          # sabre out
    c2 = drawn(); f.press('cross'); f.wait_frames(40); c3 = drawn()
    check('4. jump with the sabre out: no hover, no chair', c3 == c2, d=c3 - c2, act=hex(s16(p1 + 0x4e) & 0xffff))
    print('PASS' if all(res) else 'FAIL', '%d of %d' % (sum(res), len(res)))
finally:
    __import__('killmine').killmine()

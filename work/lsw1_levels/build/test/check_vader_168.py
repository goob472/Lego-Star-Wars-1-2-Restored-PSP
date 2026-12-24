"""Issue #168: Darth Vader B (L1Vader_B, area 317) can be played through with the AI Anakin. PASS/FAIL from memory.

1. The walkway traps (type-26 Force records dummy_boob4/8/10/12) have LSW1's reach (the .for "speed" float, not 10.0), and
   the ones up the walkway (boob8/10/12) have not started 3 s after the intro (boob4, by the door pads, may: Anakin walks
   up to pad2 within its reach).
2. A restart (player 1 left on the start plates, dummy_1, which drop as in LSW1) clears the door trigger: Anakin goes
   back to the pad (GoToDoorTrigger), and with player 1 on pad1 the door opens again and he goes on to Part2.
3. Anakin walks to Wait2 on the unfolded walkway (party.scp Part2 GoToLocator; the .ai2 node PLAT1_B rides on door_1a).
4. Player 1 holds the Force on tap_1: Anakin goes to tap_2, uses it, and the steam puzzle completes (Part3 or a cell state).
5. Player 1 holds the Force on cell_1 while Anakin holds cell_2: the arm moves and he goes to Part4.
  LT_PORT=... tools/venv-mac/bin/python work/lsw1_levels/build/test/check_vader_168.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
from door_walk import walk
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = 317
PAD1 = (-36.22, -1.55, -21.33)
REACH = {'dummy_boob4': 1.801, 'dummy_boob8': 1.505, 'dummy_boob10': 1.573, 'dummy_boob12': 1.239}   # LSW1 vader_b.for
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-58s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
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
    p1, p2 = U(G(0x2498dc)), U(G(0x2498dc) + 4)

    def st(c):
        sp = U(c + 0x2c0); return C.cstr(f, U(sp + 0x18), 24) if 0x08800000 < sp < 0x0c000000 else None
    pos = lambda c: [round(x, 2) for x in struct.unpack('<3f', f.read(c + 0x6c, 12))]
    F = lambda x: round(struct.unpack('<f', f.read(x, 4))[0], 3)
    at = pos(p2)
    for t in range(60):                    # the intro cut: Anakin starts walking when it ends
        if abs(pos(p2)[2] - at[2]) > 0.1: break
        f.wait_frames(30)
    a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
    rec = {C.cstr(f, U(bp + i * 200 + 8), 24): bp + i * 200 for i in range(bn)}
    arr = U(a + 0x250); gz = {C.cstr(f, U(arr + 4 * k), 16): U(arr + 4 * k) for k in range(U(a + 0x1cc))}
    flag = lambda n: U(rec[n] + 0x20) & 0x1103

    # 1. trap reach, nothing started yet (player 1 held at the start, off the plates' reach)
    f.teleport(-35.04, -1.6, -23.07, hold=0.05); f.wait_frames(90)
    reach = {n: F(U(rec[n] + 0x40) + 40) for n in REACH}
    started = {n: hex(flag(n)) for n in REACH if flag(n) and n != 'dummy_boob4'}
    check('1. traps: LSW1 reach, none started', all(abs(reach[n] - REACH[n]) < 0.01 for n in REACH) and not started,
          reach=reach, started=started)

    # 2. a restart: player 1 stays on the start plates (dummy_1) until they drop him
    died = False
    for t in range(80):
        if f.read(p1 + 0xf35, 1)[0] == 0 or pos(p1)[1] < -2.5: died = True; break
        f.wait_frames(10)
    for t in range(80):                    # back at the start, Anakin in his first state again
        if died and abs(pos(p1)[2] + 23.07) < 0.2 and f.read(p1 + 0xf35, 1)[0] > 0: break
        f.wait_frames(10)
    f.wait_frames(60)
    seen = set()
    for t in range(90):                    # player 1 on pad1, Anakin to pad2: the door opens and he goes on
        f.teleport(*PAD1, hold=0.05); seen.add(st(p2))
        if st(p2) == 'Part2': break
        f.wait_frames(15)
    check('2. after a restart the door opens again', died and 'GoToDoorTrigger' in seen and st(p2) == 'Part2'
          and U(gz['door_1'] + 0x24) != 0, died=died, states=sorted(s for s in seen if s), door=U(gz['door_1'] + 0x24))

    # 3. Wait2 (-35.62, -17.25)
    for t in range(80):
        f.teleport(*PAD1, hold=0.05)
        if abs(pos(p2)[2] + 17.2) < 0.25: break
        f.wait_frames(15)
    check('3. Anakin walks to Wait2', abs(pos(p2)[2] + 17.2) < 0.25 and abs(pos(p2)[0] + 35.62) < 0.3, p2=pos(p2), state=st(p2))

    # 4. the steam puzzle: player 1 holds the Force on tap_1 (-36.3, -17.57)
    got = walk(f, (-35.75, -1.75, -18.3), (-35.95, -17.75), frames=200)
    walk(f, got, (-36.05, -17.65), frames=40)
    f.hold('circle'); seen = set()
    for t in range(80):
        f.wait_frames(15); seen.add(st(p2))
        if st(p2) in ('Part3', 'UseCell1', 'UseCell2', 'Part4'): break
    f.hold('circle', False)
    check('4. steam puzzle: Anakin uses tap_2, moves on', st(p2) in ('Part3', 'UseCell1', 'UseCell2', 'Part4')
          and flag('tap_2') & 0x101 != 0, states=sorted(s for s in seen if s), tap_1=hex(flag('tap_1')), tap_2=hex(flag('tap_2')))

    # 5. the cells: Anakin on cell_2 from CELL (-36.04, -14.45), player 1 on cell_1 (-36.12, -15.28)
    for t in range(30):
        if st(p2) == 'UseCell2' and abs(pos(p2)[2] + 14.8) < 0.35: break
        f.wait_frames(15)
    for gx in (-36.3, -36.0):
        walk(f, (-35.55, -1.75, -14.45), (gx, -14.45), frames=60)
        f.hold('circle')
        for t in range(16):
            f.wait_frames(15)
            if st(p2) == 'Part4': break
        f.hold('circle', False)
        if st(p2) == 'Part4': break
    check('5. arm puzzle: Anakin goes to Part4', st(p2) == 'Part4', state=st(p2), arm=U(gz['arm_puzzle'] + 0x24))
finally:
    print('PASS' if len(res) == 5 and all(res) else 'FAIL', res, flush=True)
    __import__('killmine').killmine()

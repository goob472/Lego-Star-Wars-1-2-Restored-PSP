"""Issue #173: Darth Vader B (L1Vader_B, area 317): the AI Anakin smashes the pots on the door pads. PASS/FAIL from memory.

LSW1's pots press_1 / press_2 (type-25 Force records, solid) stand on the pads pad1 / pad2; party.scp sends Anakin to a pad
and, once he is stuck against a pot (L1StuckTime > 0), into SmashPot. The port used to place an AI on its pad from 0.55 away,
which put him inside the pot; since #116 he walks onto it. Player 1 waits beside the pads and presses nothing:
1. both pots stand on their pads when the intro ends;
2. Anakin is never inside a pot that still stands (within 0.18 of its centre; its collision reaches 0.2);
3. he goes into SmashPot and a pot breaks;
4. he then stands on that pad and it goes down;
5. player 1 on the other pad (its pot marked done if Anakin has not broken it: both_by_anakin): the door opens.
usage: python check_pots_173.py [freeplay]      freeplay: the same in Free Play, with the party of the level's first area (a new save has none). No intro then:
  he walks to the first pot at once, so the game is stopped while the test reads, and looked at frame by frame
"""
import os, sys, math, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = 317
WAIT = (-36.3, -1.7, -22.0)          # beside the pads, off the start plates that drop
PADS = {'press_1': (-36.225, -1.55, -21.325), 'press_2': (-36.225, -1.55, -20.925)}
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
    if 'freeplay' in sys.argv:
        other = next(x for x in lv['areas'] if x != AREA); f.write_u32(lt.NEXT_LEVEL, other)
        print('first', other, lt.wait_area(f, other, 150, presses_max=0)); f.wait_frames(300); f.write_u32(C.FREEPLAY, 1)
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    fp = 'freeplay' in sys.argv
    for k in range(12):
        if U(G(0x25c49c)) != 1 and k > 1 or fp: break                      # Free Play: no intro, he walks at once
        f.press('start'); f.wait_frames(30)
    for k in range(600):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and min(U(G(0x2498dc)), U(G(0x2498dc) + 4)) > 0x08800000: break
        f.wait_frames(1 if fp else 5)

    def still(on):
        """Free Play: the game stands still (on) while the test reads, or goes on"""
        if not fp or on == f.pausing: return
        if on: f.pausing = True
        f._send('cpu.stepping' if on else 'cpu.resume', {})
        for k in range(2000):
            if bool(f.call('cpu.status').get('stepping')) == on: break
        if not on: f.pausing = False; f._last_tick = None
    still(True); p1, p2 = U(G(0x2498dc)), U(G(0x2498dc) + 4)
    if fp and U(C.FREEPLAY) != 1: raise SystemExit('FAIL: not in Free Play')

    def st(c):
        sp = U(c + 0x2c0); return C.cstr(f, U(sp + 0x18), 24) if 0x08800000 < sp < 0x0c000000 else None
    V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
    pos = lambda c: V(c + 0x6c)
    a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
    rec = {C.cstr(f, U(bp + i * 200 + 8), 24): bp + i * 200 for i in range(bn)}
    arr = U(a + 0x250); gz = {C.cstr(f, U(arr + 4 * k), 16): U(arr + 4 * k) for k in range(U(a + 0x1cc))}
    done = lambda n: U(rec[n] + 0x20) & 0x101
    pad_of = {'press_1': 'pad1', 'press_2': 'pad2'}
    for t in range(200):                   # the intro cut: Anakin starts walking when it ends
        if fp or abs(pos(p2)[2] + 22.93) > 0.3: break
        f.wait_frames(6)
    box = {n: (V(rec[n] + 0x78), V(rec[n] + 0x84)) for n in PADS}
    check('1. both pots stand on their pads', all(not done(n) and box[n][0][0] < PADS[n][0] < box[n][1][0]
          and box[n][0][2] < PADS[n][2] < box[n][1][2] for n in PADS), box={n: [[round(x, 2) for x in v] for v in box[n]] for n in PADS})

    # 2-4: every frame-pair, up to 3000 of them
    inside = []; seen = set(); first = None; down = None; near = 9.0; ys = []
    for t in range(3000):
        if t and first is None: still(True)
        if t % 3 == 0 and near >= 0.4 and not fp or first and t % 3 == 0: f.teleport(*WAIT, hold=0.02)
        q = pos(p2); s = st(p2); seen.add(s)
        for n in PADS:
            d = ((q[0] - PADS[n][0]) ** 2 + (q[2] - PADS[n][2]) ** 2) ** .5
            if not done(n):
                near = min(near, d)
                if d < 0.18 and q[1] < PADS[n][1] + 0.6: inside.append((t, n, round(d, 3)))
            elif first is None: first = (t, n, s)
        still(False)
        if first:
            down = next((n for n in PADS if done(n) and U(gz[pad_of[n]] + 0x24) in (1, 2)
                         and ((q[0] - PADS[n][0]) ** 2 + (q[2] - PADS[n][2]) ** 2) < 0.16), None)
            if down: break
        if fp and not first:
            if math.dist((q[0], q[2]), PADS['press_1'][::2]) < 0.6: ys.append(q[1])
            f.wait_frames(1); continue
        if first is None and near < 0.4: ys.append(q[1])
        if first is None and near < 0.4:                 # SmashPot lasts one frame (its last action goes back): his state only
            for k in range(12): seen.add(st(p2))
        else: f.wait_frames(2)
    check('2. Anakin never inside a standing pot', not inside and near < 0.6, frames=len(inside), first=inside[:1], nearest=round(near, 3))
    rise = round(max(ys) - min(ys), 2) if ys else 0       # SmashPot jumps first (PressJumpButton): it lasts one frame, the jump is seen
    check('3. stuck, he smashes a pot', first and ('SmashPot' in seen or rise > 0.15), broken=first, jumped=rise, states=sorted(s for s in seen if s))
    check('4. then he stands on the pad and it goes down', down, pad=down, p2=[round(x, 2) for x in pos(p2)])

    # 5. player 1 on the other pad
    other = 'press_2' if down == 'press_1' else 'press_1'; own = done(other)
    if not own: f.write_u32(rec[other] + 0x20, U(rec[other] + 0x20) | 0x100)
    opened = False
    for t in range(80):
        f.teleport(*PADS[other], hold=0.05)
        if U(gz['door_1'] + 0x24) != 0 and st(p2) == 'Part2': opened = True; break
        f.wait_frames(10)
    check('5. with player 1 on the other pad the door opens', opened, door=U(gz['door_1'] + 0x24), state=st(p2), both_by_anakin=bool(own))
finally:
    print('PASS' if len(res) == 5 and all(res) else 'FAIL', '%d/5' % sum(res), res, flush=True)
    __import__('killmine').killmine()

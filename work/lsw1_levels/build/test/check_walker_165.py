"""Issue #165: nobody boards the clone walker in LSW1's levels. PASS/FAIL from memory.

LSW1 has no boarding. LSW2's entry of the walker has can_take_over but no ride_locator, so a player who pressed Triangle
beside it drove it while his figure hung 1.3 (the walker's height) above it. src/lsw1_moves.c clears the setting (character
parameters +0x9c & 0x40) in LSW1's levels.
1. The hub (LSW2): the setting is on, as in LSW2's file.
2. The LSW1 areas with walkers (Kashyyyk_B 283, Kashyyyk_D 285): walkers are there and the setting is off.
3. Kashyyyk_B: Triangle beside the walker, 12 times: player 1 stays the same character on foot, nobody rides the walker.
4. The walker is still there and walks. Then the setting is put back in memory: the same presses must board it (so the
   tries of 3 were good ones), with the rider 1.3 above.
5. Back in the hub the setting is on again.
#204: the walker has LSW1's 10 hit points there (parameters +0xf4, character +0xf34 / +0xf35) and LSW2's 5 in the hub.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_walker_165.py [control]
  control: the setting is put back on in Kashyyyk_B; then 3 must fail, with the rider 1.3 above the walker
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
CONTROL = 'control' in sys.argv; WALKER = 13; HUB = 176
AREAS = [a['id'] for n in ('Kashyyyk_D', 'Kashyyyk_B') for a in C.man['areas'] if a['name'] == n]
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
pos = lambda c: struct.unpack('<3f', f.read(c + 0x6c, 12))
p1 = lambda: U(G(0x2498dc))
flags = lambda: U(U(U(G(0x25bec8)) + 0x20) + WALKER * 0x48 + 0x20) + 0x9c      # address of the walker's parameters +0x9c
boardable = lambda: bool(U(flags()) & 0x40)
hits = lambda: f.read(flags() - 0x9c + 0xf4, 1)[0]


def go(area):
    lv = next((l['id'] for l in C.man['levels'] if area in l['areas']), None)
    f.write_u32(G(S['from_diner']), 0xffffffff if lv is None else lv)
    for k in range(1500):
        if k % 240 == 0 and lt.area(f) != area: f.write_u32(lt.NEXT_LEVEL, area)
        if lt.area(f) == area and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(4)
    f.wait_frames(60); return lt.area(f) == area


def walkers():
    base = U(G(0x25c558))
    return [c for c in (base + i * 0xf68 for i in range(min(U(G(0x25de9c)), 128))) if s16(c + 0xf22) == WALKER and U(c + 0x64) > 0x08800000]


try:
    name = C.cstr(f, U(U(U(G(0x25bec8)) + 0x20) + WALKER * 0x48 + 0xc), 16)
    check('character 13 is the clone walker', name.lower() == 'clonewalker', is_=name)
    check('1. hub: can be boarded, as LSW2 has it', lt.area(f) == HUB and boardable(), area=lt.area(f)); check('#204 hub: 5 hit points', hits() == 5, hits=hits())
    for a in AREAS:
        check('2. area %d: cannot be boarded' % a, go(a) and not boardable() and len(walkers()) > 0, walkers=len(walkers()))
        hp = [tuple(f.read(c + 0xf34, 2)) for c in walkers()]
        check('#204 area %d: every walker has 10 hit points' % a, hits() == 10 and hp and all(m == 10 and 0 < n <= 10 for m, n in hp), now=hp)
    f.wait_frames(240); w = walkers()
    if CONTROL: f.write_u32(flags(), U(flags()) | 0x40)
    c = w[0]; me = p1(); who = s16(me + 0xf22); path = [pos(c)]

    face = lambda: (struct.unpack('<f', f.read(me + 0xe00, 4))[0], struct.unpack('<f', f.read(me + 0xe08, 4))[0])

    def tries(n):
        """Triangle beside the walker up to n times -> (times beside it and facing it, how high the rider sits above it or
        None). The engine boards only what the player faces (0x16e958: his direction +0xe00 / +0xe08)."""
        near = 0
        for k in range(n):
            x, y, z = pos(c); d = face(); f.teleport(x - 0.7 * d[0], y + 0.1, z - 0.7 * d[1], hold=0.2); f.wait_frames(3)
            q, v, d = pos(me), pos(c), face(); e = (v[0] - q[0], v[2] - q[2])
            near += e[0] ** 2 + e[1] ** 2 < 1 and abs(v[1] - q[1]) < 1 and e[0] * d[0] + e[1] * d[1] > 0
            f.press('triangle'); f.wait_frames(50); path.append(pos(c))
            if U(c + 0xbe4) or p1() == c: return near, round(pos(U(c + 0xbe4) or me)[1] - pos(c)[1], 2)
        return near, None

    near, rode = tries(12)
    check('3. Triangle beside the walker: nobody boards it', rode is None and p1() == me and s16(me + 0xf22) == who, beside=near, rider_above=rode)
    check('3. beside it and facing it', near >= (1 if CONTROL else 6), beside=near)
    step = sum(abs(b[0] - a[0]) + abs(b[2] - a[2]) for a, b in zip(path, path[1:]))
    check('4. the walker is there and walks', c in walkers() and step > 0.5, alive=c in walkers(), walked=round(step, 2))
    if not CONTROL: f.write_u32(flags(), U(flags()) | 0x40); near, rode = tries(12)
    check('4. with the setting put back the same presses board it', rode is not None and 1.2 < rode < 1.4, beside=near, rider_above=rode)
    check('5. back in the hub: can be boarded again', go(HUB) and boardable(), area=lt.area(f))
finally:
    __import__('killmine').killmine()
good = len(res) == 8 + 2 * len(AREAS) and all(res)
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)

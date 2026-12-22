"""Issue #167: Temple_C (area 291, the archive): the Force doesn't reach a lever through its red field. PASS/FAIL from memory.

laser_wall_2 / laser_wall_5 stand before the levers switch_2 / switch_5 and are taken away by the pads pad_laser_wall_2 / _5.
LSW1's levers have the line-of-sight test on (.for v0xe byte 0), the wall panels beside them off (1). For both fields:
1. the lever has the test, a wall panel hasn't (static +0xc bit 0x40);
2. from in front of the closed field, turned to the lever and within reach, the engine tests it, refuses it and doesn't target it;
3. holding the Force there does nothing to the lever;
4. from behind the field, the lever is targeted;
5. with the field open (its solid part gone, as after the pad), the lever is targeted from the spot in front;
6. holding the Force there now works the lever (its record changes; in 3 it did not).
usage: python check_fields_167.py [control]     control: the levers get the bit the old converter set: 1-3 fail (3: the
lever is worked through the closed field), and with it 4-6, whose lever has then been used
"""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = 291
CONTROL = 'control' in sys.argv[1:]
#         lever       field           in front              behind
SPOTS = {'switch_2': ('laser_wall_2', (-37.93, 2.9, -24.8), (-37.5, 2.9, -25.35)),
         'switch_5': ('laser_wall_5', (-37.93, 2.9, -8.42), (-37.45, 2.9, -7.85))}
PADS = {'switch_2': (-37.45, 3.89, -25.39), 'switch_5': (-37.46, 3.89, -7.84)}   # pad_laser_wall_2 / _5
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 200 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(200)
    p1 = U(G(0x2498dc)); V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
    a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
    rec = {C.cstr(f, U(bp + i * 200 + 8), 24): bp + i * 200 for i in range(bn)}; name_of = {v: k for k, v in rec.items()}
    stat = lambda n: U(rec[n] + 0x40) + 0xc
    panel = next(n for n in rec if n.startswith('pull_out_4'))
    if CONTROL:
        for n in SPOTS: f.write_u32(stat(n), U(stat(n)) | 0x40)

    def look(n, xyz, frames=40, hold=None):
        """player 1 at xyz, turned to lever n: (tested: distance < reach, refused bit, target, lever flags changed)"""
        r = rec[n]; idx = U(r + 4) & 0xffff; before = f.read(r + 0x20, 4) + f.read(r + 0x44, 0x20)
        f.write_u32(p1 + 0xf34, U(p1 + 0xf34) & 0xffff00ff | 0x400)           # full health
        f.teleport(*xyz, hold=0.2); f.wait_frames(10)
        c = V(r + 0x6c); tg = set(); lead = 10 if hold else 0        # first landed and turned to it, then the button
        for k in range(lead + frames // 4):
            if hold and k == lead: f.press(hold, frames=frames, wait=False)
            q = V(p1 + 0x90); y = int(math.atan2(c[0] - q[0], c[2] - q[2]) / math.pi * 32768) & 0xffff
            f.write_u32(p1 + 0x68, U(p1 + 0x68) & 0xffff | y << 16); f.wait_frames(4)
            if k > 4: tg.add(name_of.get(U(p1 + 0xc30)))
        q = V(p1 + 0x90); near = sum((x - z) ** 2 for x, z in zip(c, q)) < V(r + 0x68, 1)[0]
        return dict(within=near, refused=U(U(p1 + 0x74c) + 4 * (idx >> 5)) >> (idx & 31) & 1, targets=sorted(map(str, tg)),
                    used=f.read(r + 0x20, 4) + f.read(r + 0x44, 0x20) != before, at=[round(v, 2) for v in q])

    for n, (field, front, behind) in SPOTS.items():
        check('1. %s has the line-of-sight test, %s not' % (n, panel), not U(stat(n)) & 0x40 and U(stat(panel)) & 0x40)
        s = look(n, front)
        check('2. %s refused through the closed %s' % (n, field), s['within'] and s['refused'] and n not in s['targets'], **s)
        s = look(n, front, 90, 'circle')
        check('3. the Force held there does nothing to it', s['within'] and not s['used'] and n not in s['targets'], **s)
        f.wait_frames(30)
        s = look(n, behind)
        check('4. %s targeted from behind the field' % n, s['within'] and not s['refused'] and n in s['targets'], **s)
        pad = PADS[n]
        for k in range(40):                                                 # stand on the pad above as a player would
            f.teleport(pad[0], pad[1] + 0.05, pad[2], hold=0.05); f.wait_frames(6)
        f.wait_frames(90)
        s = look(n, front)
        check('5. %s targeted from the front once the pad opened the field' % n, s['within'] and not s['refused'] and n in s['targets'], **s)
        s = look(n, front, 120, 'circle')
        check('6. and the Force held there works it', s['used'], **s)
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)))
sys.exit(0 if res and all(res) else 1)

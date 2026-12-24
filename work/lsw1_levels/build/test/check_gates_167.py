"""Issue #167: Maul_E's four laser gates, from the Force's side. PASS/FAIL from memory.

A gate is shut until the Force has worked both of its pots. For each gate, in order:
1. shut, it stops the engine's collision ray (movement, shots and the Force's line of sight use it) all over its middle;
2. player 1 himself uses the Force on one pot, and it stays shut; then on the other, and all the rays pass.
The next gate's pots are 3.5 away from in front of a shut one, and the Force reaches 3 (3.36 for one pot): none can be used through a gate.
Maul_F's red walls (laser_01_*, laser_door) have no solid part in LSW1's .ter: nothing to stop there.
usage: python check_gates_167.py"""
import os, sys, math, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; res = []; G = lambda x: x + 0x08804000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
GATES = (('laser_01', (19.03, 3.5, -84.11), ('pot_shot8', 'pot_shot')), ('laser_02', (19.03, 3.5, -87.67), ('pot_shot1', 'pot_shot9')),      # the walls' middles, from the .ter
         ('laser_04', (19.03, 3.5, -91.29), ('pot_shot2', 'pot_shot10')), ('laser_06', (19.03, 3.4, -94.95), ('pot_shot3', 'pot_shot11')))
f = C.start(); U = f.read_u32; H = lambda a: struct.unpack('<H', f.read(a, 2))[0]
V = lambda a, n=3: struct.unpack('<%df' % n, f.read(a, 4 * n))


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def ray(o, d):
    """is something hit from o along d (its length is the ray's)?"""
    f.write(G(S['lsw1_test_ray']), struct.pack('<8f', *o, 0.0, *d, 0.0)); f.write_u32(G(S['lsw1_test_ray_req']), 1)
    for k in range(30):
        f.wait_frames(1); r = U(G(S['lsw1_test_ray_req']))
        if r != 1: return r == 2
    raise RuntimeError('the ray was not cast')


through = lambda m: [ray((m[0] + dx, m[1] + dy, m[2] + s * .5), (0.0, 0.0, -s * 1.0)) for dx in (-.5, 0, .5) for dy in (-.4, .3) for s in (1, -1)]


def face(p, x, z):
    q = V(p + 0x6c); f.write(p + 0x6a, struct.pack('<H', int(math.atan2(x - q[0], z - q[2]) / math.pi * 32768) & 0xffff))


try:
    aid = C.AREA['l1maul_e']['id']; f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if aid in l['areas'])); f.write_u32(lt.NEXT_LEVEL, aid)
    check('in Maul_E', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(200)
    for k in range(60):                                   # the opening scene: wait until the stick moves him
        a0 = V(f.player() + 0x6c); f.stick(1, 0); f.wait_frames(15); f.stick(0, 0); f.wait_frames(15)
        if math.dist(a0, V(f.player() + 0x6c)) > .05: break
        if k % 4 == 3: f.press('start'); f.wait_frames(10)
    check('player 1 can move', k < 59)
    a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc); rec = {C.cstr(f, U(bp + i * 200 + 8), 24): bp + i * 200 for i in range(bn)}
    p = f.player(); mate = next(c for c in (U(G(0x2498dc) + 4 * i) for i in range(1, 8)) if c > 0x08800000)
    pos = {n: V(rec[n] + 0x6c) for g in GATES for n in g[2]}; print(pos)
    done = lambda n: H(rec[n] + 0x20) & 0x101 == 0x101
    for gate, mid, pots in GATES:
        f.teleport(mid[0], 2.7, mid[2] + 1.2, hold=.3); f.wait_frames(40); at = V(p + 0x6c)
        x, y, z = at; f.write(mate + 0x6c, struct.pack('<3f', x + .4, y + .1, z + .3)); f.wait_frames(60)
        hit = through(mid); check('%s: shut, it stops the ray' % gate, all(hit), hit=sum(hit), of=len(hit), him=[round(v, 2) for v in at])
        tries = 0; used = []; half = None
        for s in range(8):
            left = [q for q in pots if not H(rec[q] + 0x20) & 0x100]
            if not left: break
            t = left[s % len(left)]; side = .55 if pos[t][0] < mid[0] else -.55; tries += 1       # from the middle of the corridor
            f.teleport(pos[t][0] + side, y + .05, pos[t][2] + .55, hold=.1); f.wait_frames(20)
            for j in range(20):                               # the button counts once the pot is his target
                face(p, pos[t][0], pos[t][2]); f.wait_frames(3)
                if U(p + 0xc30) == rec[t]: break
            his = False; f.hold('circle', True)
            for j in range(60):                               # held until the pot is done, as a player does: a pot the partner let go of swings back first, and takes longer
                f.wait_frames(5); his |= U(p + 0xbbc) == rec[t]
                if H(rec[t] + 0x20) & 0x100: break
            f.hold('circle', False); f.wait_frames(30)
            if his and H(rec[t] + 0x20) & 0x100: used.append(t)
            if len(used) == 1 and len(left) == 2: f.wait_frames(150); half = sum(through(mid))      # as long as after both
        f.wait_frames(150); hit = through(mid)
        check('%s: one pot is not enough, both open it' % gate, len(used) == 2 and half == 12 and not any(hit) and lt.area(f) == aid, tries=tries, after_one=half, after_both=sum(hit), used=used)
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if res and all(res) else 1)

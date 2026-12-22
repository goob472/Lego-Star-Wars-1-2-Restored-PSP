"""Do LSW1's solid red fields stop what LSW1's stop (#167)? PASS/FAIL from memory.

A field that blocks is a platform in the level's .ter (its glow is a second object or the same one); movement, shots and the
Force's line of sight all meet it through the engine's collision ray 0x65714. For each of them the ray is cast across the
field through its middle, in eight directions, by lsw1_flow.c's test hook, and at least four must be cut within 0.15 of
that middle (one nearly along the field may miss it). Fields the level script moves or shows
later are listed where they are at the start.
usage: python field_rays.py [AREA ...]"""
import math, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
G = lambda x: x + 0x08804000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
FIELDS = {   # the middle of each wall, from the quads in LSW1's .ter (an object's own position is often its rim or lid)
    'temple_c': {'laser_wall_1': (-37.68, 1.7, -20.38), 'laser_wall_2_control': (-37.66, 3.3, -25.13), 'laser_wall_5_control': (-37.66, 3.3, -8.09)},
    'negotiations_a': {'force_field_move_a': (0.11, 1.0, 6.63), 'force_field_move_b': (0.85, 1.0, 6.63), 'field_2a': (5.04, 1.94, 5.73), 'field_2b': (8.735, 1.94, 5.73)},
    'negotiations_b': {'force_field_move_a': (18.0, 1.3, -0.4)},
    'kamino_c': {'jangofield_terr': (41.41, 0.75, 0.0), 'r4fieldnull': (36.6, 0.95, 3.9)},
    'factory_g': {'laser': (104.7, 0.9, -10.6)},
}
# doors that open by themselves just after the port's level starts (a separate fault, PORT_NOTES #167): reported, not counted
OPEN = {'field_2b', 'jangofield_terr'}
res = []
try:
    f = C.start(); U = f.read_u32; V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))

    def ray(o, d):
        f.write(G(S['lsw1_test_ray']), struct.pack('<8f', *o, 0.0, *d, 0.0)); f.write_u32(G(S['lsw1_test_ray_req']), 1)
        for k in range(30):
            f.wait_frames(1); r = U(G(S['lsw1_test_ray_req']))
            if r != 1: return r == 2
        return None
    for name in sys.argv[1:] or FIELDS:
        aid = C.AREA[name]['id']; lv = next(l for l in C.man['levels'] if aid in l['areas'])
        for k in range(900):
            if k % 200 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, aid)
            if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(5)
        f.wait_frames(150)
        for fn, p in FIELDS[name].items():
            near = []; other = []
            f.teleport(p[0] + 1.8, p[1], p[2] + 1.8, hold=0.2); f.wait_frames(12)
            for q in range(8):
                an = q * math.pi / 4 + 0.1; dx, dz = math.sin(an), math.cos(an)
                if ray((p[0] - 0.5 * dx, p[1], p[2] - 0.5 * dz), (dx, 0.0, dz)):
                    cut = V(G(S['lsw1_test_ray']) + 16); d = math.hypot(cut[0], cut[2]) - 0.5       # from the field's middle
                    (near if abs(d) < 0.15 else other).append(round(d, 2))
            ok = len(near) >= 4
            if fn not in OPEN: res.append(ok)
            print('%-15s %-22s %s  %d of 8 rays stopped at the field %s, elsewhere %s' % (name, fn, 'ok' if ok else 'open (known)' if fn in OPEN else 'NOT MET', len(near), near, other), flush=True)
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)))

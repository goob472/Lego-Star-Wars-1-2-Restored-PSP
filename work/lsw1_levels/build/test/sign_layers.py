"""Issues #57 / #56: the Diner's chapter-door signs show their numbers, the episode doors their light U. No emulator: the converter's own layer ranking.

Each chapter door's sign (LSW1 map_e) is a face (obj 205-like, material 27: back plate, raised panel), a status light
(lock_E_C_on / _off specials, materials 94 / 95) and the chapter number (its own static, material 93, texture 53),
1.5 cm in front of the panel. The PSP's 16-bit depth buffer cannot separate such layers from a few metres, so
gen_disp.depth_layers draws parts that lie on other instances' surfaces some depth steps nearer, per part (xrank).
The face was ranked 3 for its back plate (coplanar with the light's back), which moved its raised panel 24 steps
nearer; the number had no rank, so from a few metres the face hid it. The front guard gives a part in front of a ranked
part (parallel, facing the same side, overlapping, within GEN_GUARD_GAP) at least that rank.
PASS: every material-93 number part on a lock sign is biased at least as much as every ranked part behind it on that
sign (checked from the scene's own triangles: overlap in the sign's plane, behind = farther along its facing), and the
guard ties or inverts no layer pair of depth_layers (front part not biased above its back part) that the conversion
without it keeps apart (compared with a run of this script with GEN_GUARD_GAP=0 in a subprocess).
#56: each episode door (objs 359, 29, 23, 487: dark opening material 16, arch material 18 a decal over it, the light U
material 20, a solid whose face is 1.3 cm in front of the arch) must bias the U at least as much as the arch; and no
same-object decal (order_decals pair) may end up biased below the part it lies on.
GEN_GUARD_GAP=0 (the conversion without the guard): fails on 9 of the 17 chapter signs (the other 8 numbers are ranked
by their own neighbours) and on every episode door.
usage: python sign_layers.py   (about a minute: the Diner scene is converted in memory, nothing is written)"""
import os, sys, struct, math
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import gen_disp, emit
from nu20 import chunks

GSC = os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', 'map', 'map_e', 'map_e.gsc')
gb = open(GSC, 'rb').read()
c = {t: (p, s) for t, p, s in chunks(gb)[0]}
ip = c['INST'][0]; ninst = struct.unpack_from('<I', gb, ip + 8)[0]
M = [struct.unpack_from('<16f', gb, ip + 16 + i * 80) for i in range(ninst)]
OBJ = [struct.unpack_from('<I', gb, ip + 16 + i * 80 + 64)[0] & 0xffff for i in range(ninst)]
np_, sp = c['NTBL'][0], c['SPEC'][0]
SPEC = {}
for i in range(struct.unpack_from('<I', gb, sp + 8)[0]):
    tail = struct.unpack_from('<4I', gb, sp + 16 + i * 80 + 64)
    SPEC[tail[0]] = gb[np_ + 0xc + tail[1]:gb.index(b'\0', np_ + 0xc + tail[1])].decode().lower()

got = {}; PARTS = []; MATS = []
orig = gen_disp.depth_layers
def capture(insts, parts, draws, mats, *alike):
    r = orig(insts, parts, draws, mats, *alike)
    PARTS.append(parts); MATS.append(mats)
    for d in draws:
        p = parts[d['part']]
        bias = max(1 if p.get('decal_front') else 0, p.get('xrank', 0))
        got.setdefault(d['inst'], {})[p['mat']] = (bias, p)
    return r
gen_disp.depth_layers = capture
gen_disp.gen(gb, name='map_e')


def tris(i, mat):
    """world triangles of instance i's part with material mat, each with its facing (+1 / -1 along its raw normal)"""
    m = M[i]; out = []
    det = m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8])
    for st in got.get(i, {}).get(mat, (0, {'strips': []}))[1]['strips']:
        W = [(v[0] * m[0] + v[1] * m[4] + v[2] * m[8] + m[12], v[0] * m[1] + v[1] * m[5] + v[2] * m[9] + m[13],
              v[0] * m[2] + v[1] * m[6] + v[2] * m[10] + m[14]) for v in st]
        out += [(W[k], W[k + 1], W[k + 2], (1 if k % 2 == 0 else -1) * (1 if det >= 0 else -1)) for k in range(len(W) - 2)]
    return out


def normal(t):
    A, B, C = t[0], t[1], t[2]
    u = [B[a] - A[a] for a in range(3)]; w = [C[a] - A[a] for a in range(3)]
    n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]); l = math.sqrt(sum(x * x for x in n))
    return None if l < 1e-12 else tuple(x / l * t[3] for x in n)     # the side the triangle shows


res = []
locks = sorted(i for i, n in SPEC.items() if n.startswith('lock_') and n.endswith('_on') and n.count('_') == 3)
print('chapter lock signs:', len(locks))
for li in locks:
    lt = tris(li, 94)
    if not lt: print('  %-14s no light draw' % SPEC[li]); res.append(False); continue
    cen = [sum(v[a] for t in lt for v in t[:3]) / (3 * len(lt)) for a in range(3)]
    nums = []
    for i in got:
        if 93 not in got[i] or i == li: continue
        ts = tris(i, 93); cn = [sum(v[a] for t in ts for v in t[:3]) / (3 * len(ts)) for a in range(3)]
        if math.dist(cn, cen) < 0.12: nums.append(i)
    if len(nums) != 1: print('  %-14s numbers found: %s' % (SPEC[li], nums)); res.append(False); continue
    n = nums[0]; nb = got[n][93][0]; nt = tris(n, 93)
    # the number's front: its largest facing plane; the viewer is on the side it shows
    fn = {}
    for t in nt:
        q = normal(t)
        if q: k = tuple(round(x, 1) for x in q); fn[k] = fn.get(k, 0) + 1
    F = max(fn, key=fn.get); F = tuple(x / math.sqrt(sum(y * y for y in F)) for x in F)
    depth = lambda v: -(F[0] * v[0] + F[1] * v[1] + F[2] * v[2])          # larger = farther from the viewer
    ax = max(range(3), key=lambda a: abs(F[a])); oth = [a for a in range(3) if a != ax]
    front = min(depth(v) for t in nt for v in t[:3])
    nlo = [min(v[a] for t in nt for v in t[:3]) for a in range(3)]; nhi = [max(v[a] for t in nt for v in t[:3]) for a in range(3)]
    worst = []
    for i in got:
        if i == n: continue
        for mat, (b, p) in got[i].items():
            if b <= nb: continue
            for t in tris(i, mat):
                q = normal(t)
                if not q or q[0] * F[0] + q[1] * F[1] + q[2] * F[2] < 0.99: continue     # a face showing to the same side
                d = min(depth(v) for v in t[:3])
                if not front + 0.004 < d <= front + 0.06: continue                      # behind the number, on its sign
                if all(max(v[a] for v in t[:3]) > nlo[a] and min(v[a] for v in t[:3]) < nhi[a] for a in oth):
                    worst.append((i, SPEC.get(i, 'obj %d' % OBJ[i]), mat, b)); break
    ok = not worst
    res.append(ok)
    print('  %-14s number inst %d bias %d  %s' % (SPEC[li], n, nb, 'ok' if ok else 'WRONG: biased more, behind it: %s' % worst), flush=True)
def ties():
    """(front, back) part pairs of depth_layers whose front is not biased above its back, and same-object decal pairs
    (order_decals, drawn in order) whose front is biased less than its back"""
    P = PARTS[0]
    eff = lambda pi: max(1 if P[pi].get('decal_front') else 0, P[pi].get('xrank', 0))
    return sorted([[fr, b] for fr, bs in gen_disp.depth_layers.pairs.items() for b in bs if eff(b) >= eff(fr)] +
                  [[fr, b, 'd'] for b, p in enumerate(P) for fr in p.get('dfronts', ()) if eff(b) > eff(fr)])


P0 = PARTS[0]; mats0 = MATS[0]
eff0 = lambda pi: max(1 if P0[pi].get('decal_front') else 0, P0[pi].get('xrank', 0))
for ob in (359, 29, 23, 487):
    b = {}                                       # every part of the door, by its PS2 material (copies included)
    for pi, p in enumerate(P0):
        if p.get('obj') == ob and p.get('strips'):
            m = mats0[p['mat']].get('src', p['mat']); b.setdefault(m, []).append(eff0(pi))
    ok = 18 in b and 20 in b and min(b[20]) >= max(b[18])
    b = {m: (min(v) if m == 20 else max(v)) for m, v in b.items()}
    res.append(ok)
    print('  episode door obj %-4d U (20) bias %s, arch (18) bias %s  %s' % (ob, b.get(20), b.get(18), 'ok' if ok else 'WRONG'), flush=True)


import json, subprocess
if os.environ.get('SIGN_TIES_ONLY'):
    print('TIES', json.dumps(ties())); sys.exit(0)
mine = {tuple(x) for x in ties()}
env = dict(os.environ, GEN_GUARD_GAP='0', SIGN_TIES_ONLY='1')
out = subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, capture_output=True, text=True).stdout
base = {tuple(x) for x in json.loads(next(l for l in out.splitlines() if l.startswith('TIES '))[5:])}
new = sorted(mine - base)
res.append(not new)
print('%-38s %s (with the guard %d, without %d)' % ('layer pairs tied or inverted by the guard', 'none' if not new else 'WRONG %s' % new[:10],
                                                     len(mine), len(base)), flush=True)
print('RESULT', 'PASS' if res and all(res) else 'FAIL', '(%d checks)' % len(res))

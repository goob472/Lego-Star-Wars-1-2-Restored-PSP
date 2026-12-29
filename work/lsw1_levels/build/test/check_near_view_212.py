"""Issue #212: does the near clip cut away something the camera sees? PASS/FAIL, emulator (memory only; needs the scenes of LSW1-PSP/work/lsw1).

In each play area the player is put all over the floor and then walked or driven about, and the camera's matrix is read (0x2dbda0). Each camera
that stands still is then put into the scene's triangles (offline): the share of the picture that lies nearer than the area's near clip
(lsw1_install.PSP_NEARCLIP) is what is missing in it. More than 1/500 of the picture is a FAIL where the near clip is above 0.15, the engine's own
value (a camera that passes through a wall comes as near as it likes).
  python work/lsw1_levels/build/test/check_near_view_212.py [--keep DIR] [area ..]      (default: every play area; DIR keeps the recordings
and uses those that are there)
"""
import os, pickle, random, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, *['..'] * 4)); sys.path[:0] = [ROOT + '/tools', HERE]
import make_lifts
import check_level_end as C
import full_build, lifts, lsw1_install
lt = C.lt; G = 0x08804000
TAN = 0.6051, 0.3404                      # half the picture's width and height at distance 1, from the projection of a GE frame dump
ACROSS, DOWN = 60, 34                      # rays
NEAREST = 0.7                              # how far out things are looked for
IDS = {(a.get('lsw1_name') or a['name']).lower(): a['id'] for a in C.man['areas'] if a.get('kind') == 'play'}


def go(f, aid):
    sym = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
    for k in range(1200):
        if k % 240 == 0: f.write_u32(G + sym['from_diner'], next(l['id'] for l in C.man['levels'] if aid in l['areas'])); f.write_u32(lt.NEXT_LEVEL, aid)
        if lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    else: return False
    for k in range(12):
        if f.read_u32(G + 0x25c49c) != 1 and k > 1: break
        f.press('start'); f.wait_frames(20)
    f.wait_frames(60); return f.player() > 0x08800000


def record(f, an, scene):
    """[the camera's matrix], one behind the other"""
    aid = IDS[an]; rows = []; back = 0; pts = {}; dice = random.Random(3)
    if not go(f, aid): return None

    def snap(n, gap):
        for _ in range(n):
            C.safe(f); f.wait_frames(gap)
            if lt.area(f) != aid or f.player() < 0x08800000: return False
            rows.append(struct.unpack('<16f', f.read(0x2dbda0, 64)))
        return True
    ter = scene[:-4] + '.ter'
    for x, X, _y, Y, z, Z in lifts.floors(open(ter, 'rb').read()) if os.path.exists(ter) else ():
        for a in np.arange(x + .2, max(X - .2, x + .21), 2.5):
            for b in np.arange(z + .2, max(Z - .2, z + .21), 2.5): pts.setdefault((round(a / 2.5), round(Y), round(b / 2.5)), (a, Y + .1, b))
    pts = list(pts.values()); dice.shuffle(pts)
    for q in sorted(pts[:260], key=lambda p: (round(p[0] / 8), p[2])):
        if back > 12: break
        f.teleport(*q, hold=.05)
        if not (snap(1, 25) and snap(2, 15)): back += 1; go(f, aid)
    for leg in range(40):
        f.stick(*((0, 1) if leg % 3 == 0 else dice.choice([(1, 1), (-1, 1), (1, 0), (-1, 0), (0, -1), (1, -1), (-1, -1), (0, 1)])))
        if not snap(12, 4):
            f.stick(0, 0); back += 1
            if back > 16 or not go(f, aid): break
    f.stick(0, 0); return rows


def triangles(scene):
    """every triangle of the scene at rest"""
    got = []

    def plan(*a, norm=None, name='', **k): got.append(lifts.Plan(*a, name=name, **k)); raise make_lifts.Done
    was, lifts.plan = lifts.plan, plan
    try: make_lifts.convert(scene)
    except make_lifts.Done: pass
    finally: lifts.plan = was
    P = got[0]; T = P.gather([(e, P.matrix(i, 1.0) if i in P.anims else P.insts[i]['m']) for e, (i, _q) in enumerate(P.E)])[0][0]; return T.astype('f8')


def missing(rows, T, near):
    """[(share of the picture nearer than the near clip, the nearest thing)] of the cameras that stand still"""
    x, y = np.meshgrid((np.arange(ACROSS) + .5) / ACROSS * 2 - 1, (np.arange(DOWN) + .5) / DOWN * 2 - 1); ray = np.stack([x.ravel() * TAN[0], y.ravel() * TAN[1], np.ones(x.size)], 1)
    mid = T.mean(1); r = np.linalg.norm(T - mid[:, None], axis=2).max(1); M = np.array(rows).reshape(-1, 4, 4); seen = set(); out = []
    for k in range(1, len(M) - 1):
        c = M[k, 3, :3]; key = tuple(np.round(M[k].ravel() * 20).astype(int))
        if key in seen or max(np.linalg.norm(c - M[j, 3, :3]) for j in (k - 1, k + 1)) > .25: continue
        seen.add(key); z = np.full(len(ray), 9.0)
        for j in np.nonzero(np.linalg.norm(mid - c, axis=1) < r + NEAREST * 1.3)[0]:
            v = (T[j] - c) @ M[k, :3, :3].T; n = np.cross(v[1] - v[0], v[2] - v[0])
            if v[:, 2].min() > NEAREST or v[:, 2].max() < .021: continue
            with np.errstate(all='ignore'): t = (v[0] @ n) / (ray @ n)
            on = (t > .021) & (t < z)
            for a in range(3): on &= (ray * t[:, None] - v[a]) @ np.cross(v[(a + 1) % 3] - v[a], n) <= 1e-9
            z[on] = t[on]
        out.append(((z < near).mean(), z.min()))
    return np.array(out).reshape(-1, 2)


def main():
    a = sys.argv[1:]; keep = None
    if '--keep' in a: k = a.index('--keep'); keep = a[k + 1]; del a[k:k + 2]; os.makedirs(keep, exist_ok=True)
    full_build.fastlib(); scene = {make_lifts.area(s): s for s in make_lifts.scenes()}; f = None; bad = 0
    try:
        for an in [x.lower() for x in a] or sorted(IDS):
            o = keep and os.path.join(keep, an + '.pkl'); near = lsw1_install.PSP_NEARCLIP.get(an, 0.1)
            if o and os.path.exists(o): rows = pickle.load(open(o, 'rb')); rows = [r[0] if len(r) == 2 else r for r in rows]
            else:
                f = f or C.start(); rows = record(f, an, scene[an])
                if rows and o: pickle.dump(rows, open(o, 'wb'))
            if not rows or len(rows) < 50: print('%-16s FAIL  not reached' % an, flush=True); bad += 1; continue
            m = missing(rows, triangles(scene[an]), near); n = int((m[:, 0] > .002).sum()); wrong = len(m) == 0 or n and near > .1501; bad += bool(wrong)
            print('%-16s %s  near clip %.2f, %d cameras, %d with something missing (at most %.1f%% of the picture), nearest thing %s' % (
                an, 'FAIL' if wrong else 'ok  ', near, len(m), n, 100 * m[:, 0].max() if len(m) else 0, '%.2f' % m[:, 1].min() if len(m) and m[:, 1].min() < NEAREST else 'farther than %g' % NEAREST), flush=True)
    finally:
        if f: __import__('killmine').killmine()
    print('FAIL: %d' % bad if bad else 'PASS'); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())

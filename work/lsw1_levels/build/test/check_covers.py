"""Surfaces drawn again over moving parts (coverpatch.py): are they their originals? PASS/FAIL, no emulator.

For each area given, every bit drawn again must
  * lie on a triangle of the surface it stands for (0.3 mm), with that surface's colour and texture place there;
  * face the side the moving part is covered from (it is drawn one-sided);
  * belong to the same instance and material, in every pass the original has;
  * have the original's depth steps while the moving part is elsewhere, and never fewer;
  * hide nothing that stands still in front of it (parallel, or 25 cm^2 of a tilted one), in any frame it is on: seen from 10 units, that has steps enough itself, or is
    drawn again there too.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_covers.py [area ...]      (default: rescue_a negotiations_c)
"""
import contextlib, glob, io, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..', '..', '..')
sys.path[:0] = [os.path.join(ROOT, 'LSW1-PSP', 'tools'), os.path.join(HERE, '..', '..', 'tools')]
import numpy as np
import gen_disp as g, coverpatch, lsw1_install


def weights(p, T):
    """barycentric weights of p in triangle T (3 x 3), and how far p is from its plane"""
    a, b = T[1] - T[0], T[2] - T[0]; n = np.cross(a, b); l = n @ n
    if l < 1e-20: return None, 9
    v = p - T[0]; w1, w2 = np.cross(v, b) @ n / l, np.cross(a, v) @ n / l
    return np.array([1 - w1 - w2, w1, w2]), abs(v @ n) / l ** .5



def over(e, e3, a, b, o, ax, side):
    """how far face group e3 is in front of e where a line across e meets both (24 x 24 lines between a and b), and the area each stands for"""
    n, n3 = np.array(e[0]), np.array(e3[0]); cell = float((b[o] - a[o]).prod()) / 576 / abs(n[ax])
    if (b[o] <= a[o]).any(): return np.array([]), 0
    u = (np.arange(24) + .5) / 24; X = a[o] + (b[o] - a[o]) * np.stack(np.meshgrid(u, u), -1).reshape(-1, 2)
    far = ((e3[1] - X @ n3[o]) / n3[ax] - (e[1] - X @ n[o]) / n[ax]) * n[ax] * side; X, far = X[far > 0], far[far > 0]
    for F in (e, e3):                                        # the angle sum around a point in a triangle is a full turn
        ok = np.zeros(len(X), bool)
        for t in np.array(F[6], float)[:, :, o]:
            v = t - X[:, None]; w = np.roll(v, -1, 1); turn = np.arctan2(v[..., 0] * w[..., 1] - v[..., 1] * w[..., 0], (v * w).sum(2)).sum(1); ok |= np.abs(turn) > 6
        X, far = X[ok], far[ok]
    return far, cell


def inside(c):
    """the largest piece of a cover's surface in one of its boxes (none where a box only reaches past a triangle's corner)"""
    out = [0.0]
    for e, lo, hi in c['planes']:
        o = [a for a in range(3) if a != int(np.argmax(np.abs(e[0])))]
        for t in coverpatch.triangles(e):
            Y = [(np.array(v, float), np.zeros(3)) for v in t]
            for a in o: Y = coverpatch.cut(coverpatch.cut(Y, a, lo[a], True), a, hi[a], False) if len(Y) > 2 else []
            v = [y[0] for y in Y]; out.append(sum(np.linalg.norm(np.cross(v[k] - v[0], v[k + 1] - v[0])) / 2 for k in range(1, len(v) - 1)))
    return max(out)


def up(T, e3, a, b, o):
    """are the triangles of e3 that reach into the box a..b all among those raised (T)?"""
    return all(tuple(map(tuple, t)) in T for t in coverpatch.clipped(e3, a, b, o)[6])


def hides(P, C):
    """[(surface drawn again, record, frames, what it would hide)]"""
    out = []; fixed = [(k, e) for k, e in P.all[0] if len(k) == 2 and not P.insts[k[0]].get('anim')]
    N, D, lo3, hi3 = (np.array([e[a] for _k, e in fixed], float).reshape(len(fixed), -1) for a in (0, 1, 2, 3)); top = np.array([P.top(k[1]) for k, _e in fixed])
    again = {}
    for (key, rec, side, _on), c in C.out.items():
        for e, lo, hi in c['planes']: again.setdefault((key, rec, id(e)), []).append((lo, hi, side * np.array(e[0]), c['on']))
    for (key, rec, side, _on), c in C.out.items():
        for e, lo, hi in c['planes']:
            n = np.array(e[0]); ax = int(np.argmax(abs(n))); o = [a for a in range(3) if a != ax]; l, h = np.maximum(lo, e[2]), np.minimum(hi, e[3])
            for x in np.nonzero((abs(N @ n) >= .3) & (lo3[:, o] < h[o] - .005).all(1) & (hi3[:, o] > l[o] + .005).all(1))[0]:
                k3, e3 = fixed[x]; tilt = abs(N[x] @ n) < .9999; a, b = np.maximum(l, e3[2]), np.minimum(h, e3[3]); m = (a + b) / 2
                if k3 == key or abs(N[x, ax]) < .05: continue
                m[ax] = (D[x, 0] - sum(N[x, i] * m[i] for i in o)) / N[x, ax]
                far, cell = over(e, e3, a, b, o, ax, side) if tilt else (np.array([float(n @ m - e[1]) * side]), 1)
                if not (far > 1e-3).any() or not P.g.shapes_overlap(coverpatch.clipped(e3, lo, hi, o), coverpatch.clipped(e, lo, hi, o), ax): continue
                for fr, s in c['on'].items():
                    if far.min() > C.reach(s - top[x]): continue
                    has = max([f for (k4, T), (r2, on) in C.soft.items() if k4 == k3 and r2 == rec and (T is None or up(T, e3, a, b, o)) for (u, v), f in on.items() if u <= fr[0] and v >= fr[1]] + [
                        f for lo2, hi2, n2, on in again.get((k3, rec, id(e3)), ()) if n2 @ n * side > 0 and (lo2[o] <= a[o] + 1e-3).all() and (hi2[o] >= b[o] - 1e-3).all()
                        for (u, v), f in on.items() if u <= fr[0] and v >= fr[1]] + [top[x]])
                    hid = (far > 1e-3) & (far <= C.reach(s - has))
                    if hid.sum() * cell >= .0025: out.append((key, rec, fr, k3, s, has, round(float(far[hid].min()), 4), round(float(hid.sum() * cell), 4)))
    return out


def area(an):
    gsc = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', an, an + '.gsc'), recursive=True)[0]
    g.gen.near = lsw1_install.scene_near(gsc[:-4] + '.txt', an); g.gen.covers = None; got = {}; ap = coverpatch.apply
    def keep(P, C, *a): got['n'] = len(P.parts); got['r'] = ap(P, C, *a); got['P'] = P; return got['r']
    coverpatch.apply = keep
    try:
        with contextlib.redirect_stdout(io.StringIO()): g.gen(open(gsc, 'rb').read(), an + '.gsc', keep_names=g.force_names(gsc) | g.obstacle_names(gsc), src_path=gsc)
    finally: coverpatch.apply = ap
    if not got: print('%-16s nothing drawn again' % an); return True
    P = got['P']; parts = P.parts; bad = {}; tris = 0; cov = [q for q in range(got['n'], len(parts)) if parts[q].get('oneside')]
    no = lambda what, x: bad.setdefault(what, []).append(x)
    C = {}
    for (key, rec, side, _on), c in sorted(g.gen.covers.out.items(), key=lambda x: x[0]): C.setdefault(key, []).append((side, c))
    for q in cov:
        p = parts[q]; o = p['like']; ds = [d for d in P.draws if d['part'] == q]; i = ds[0]['inst']; do = [d for d in P.draws if d['part'] == o and d['inst'] == i]
        if {d['inst'] for d in ds} != {i} or [d['mat'] for d in ds] != [d['mat'] for d in do]: no('draws', q)
        st = p['zsteps'][1]; base = P.top(o)
        if min(n for _t, n in st) < base or max(n for _t, n in st) <= base or st[0][0] > 0: no('steps', (q, st))
        V = [(np.array([x[:3] for x in s[k:k + 3]], float), s[k:k + 3]) for s in parts[o]['strips'] for k in range(len(s) - 2)]
        lo, hi = np.array([t.min(0) for t, _s in V]), np.array([t.max(0) for t, _s in V])
        sides = {}                                           # the surface's triangle, in the world -> the sides it is covered from
        for s, c in C[i, o]:
            for e, _l, _h in c['planes']:
                for t in np.asarray(e[6]).tolist(): sides.setdefault(tuple(map(tuple, t)), []).append(np.array(e[0]) * s)
        m_ = P.insts[i]['m']; xf = lambda v: tuple(v[0] * m_[a] + v[1] * m_[4 + a] + v[2] * m_[8 + a] + m_[12 + a] for a in range(3))
        for s in p['strips']:
            for k in range(len(s) - 2):
                A = np.array([x[:3] for x in s[k:k + 3]], float); m = A.mean(0); tris += 1; on = []
                if np.linalg.norm(np.cross(A[1] - A[0], A[2] - A[0])) < 1e-9: continue
                for x in np.nonzero(((lo <= m + 1e-3) & (hi >= m - 1e-3)).all(1))[0]:
                    T, S = V[x]; W = [weights(a, T) for a in A]
                    if any(w is None or w.min() < -1e-3 or d > 3e-4 for w, d in W): continue
                    uv = np.array([y[3:5] for y in S], float); col = np.array([y[5] for y in S], float)
                    if all(np.abs(w @ uv - s[k + z][3:5]).max() < 2e-3 and np.abs(w @ col - s[k + z][5]).max() <= 1 for z, (w, _d) in enumerate(W)): on.append(tuple(xf(y) for y in S))
                if not on: no('not on its surface', (q, k)); continue
                R = np.array(P.insts[i]['m'], float).reshape(4, 4); w = A @ R[:3, :3] + R[3, :3]; n = np.cross(w[1] - w[0], w[2] - w[0]) * (1 if k % 2 == 0 else -1); n /= np.linalg.norm(n)
                if not any(n @ v > .99 for at in on for v in sides.get(at, ())): no('faces the wrong way', (q, k))
    none = [k for k, c in g.gen.covers.odd.get('empty', ()) if inside(c) > 1e-5]
    if none: bad['nothing of it in its box'] = none
    hid = hides(P, g.gen.covers)
    if hid: bad['hides something'] = hid
    print('%-16s %3d bits, %4d triangles %s' % (an, len(cov), tris, {k: (len(v), v[:3]) for k, v in bad.items()} or 'ok'), flush=True)
    return not bad and got['r'] == len(cov)


if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as p: res = list(p.map(area, [a.lower() for a in sys.argv[1:]] or ['rescue_a', 'negotiations_c']))
    print('RESULT: %s (%d of %d areas)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res))); sys.exit(0 if all(res) else 1)

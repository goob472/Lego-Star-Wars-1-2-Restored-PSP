"""Issue #212: is anything drawn through what should hide it? PASS/FAIL, no emulator.

Draws each animated instance that has depth steps, and all around it, twice from twelve sides, about 10 units away: with a 16-bit
depth buffer and the final parts' depth steps, as the PSP does, and with exact depth. Where the two pictures show different instances
by more than the buffer's own rounding, one comes through the other. Counted both ways, as area: animated parts through still ones,
still ones through animated parts (a part that lost steps it needed), animated ones through each other. LIMITS has what is known to be
left per area, with some room; more is a failure. Own visibility and own depth: nothing of moverank's or coverpatch's plans is asked,
only the poses. Frame 1 of the animations, opaque parts.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_depth_picture_212.py [area ...]      (others than LIMITS': only printed)
"""
import contextlib, glob, io, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..', '..', '..')
sys.path[:0] = [os.path.join(ROOT, 'LSW1-PSP', 'tools'), os.path.join(HERE, '..', '..', 'tools')]
from multiprocessing import Pool
import numpy as np
import gen_disp as g, coverpatch, lsw1_install

N, FAR = 110, 10.0     # points along a picture's side; how far away the camera is
LEAST = 1e-3           # a pair of instances under 10 cm^2 is let be
LIMITS = {'rescue_a': (.022, .012, .1), 'cruiser_c': (.01, .027, .005), 'grievous_a': (.04, .008, .04), 'retake_d': (.035, .08, .01), 'kamino_d': (.034, .055, .028)}


def picture(X, nn, Z, one, C, axes, dist, r, near):
    """(index of the triangle in front with the PSP's depth, with exact depth, 1 / its exact distance), N x N each"""
    u, v, w = axes; Y = X - C; d = Y @ w; at = np.nonzero((d > .05).all(1))[0]; d = d[at]
    xy = np.stack([Y[at] @ u, Y[at] @ v], -1) / d[:, :, None] * dist / r * (N / 2) + N / 2
    k = (xy.min(1) < N).all(1) & (xy.max(1) > 0).all(1); at, xy, iz = at[k], xy[k], 1 / d[k]
    zb = np.full((N, N), -1e18); psp = np.full((N, N), -1); tz = np.zeros((N, N)); true = np.full((N, N), -1)
    for n, p, z in zip(at, xy, iz):
        if one[n] and nn[n] @ (C - X[n, 0]) <= 0: continue                    # a cover is drawn from its side only
        (x0, y0), (x1, y1) = np.maximum(p.min(0).astype(int), 0), np.minimum(p.max(0).astype(int) + 1, N - 1)
        if x1 < x0 or y1 < y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); a, b, c = p
        t = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(t) < 1e-9: continue
        l1 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / t; l2 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / t; l3 = 1 - l1 - l2
        on = (l1 >= 0) & (l2 >= 0) & (l3 >= 0); q = l1 * z[0] + l2 * z[1] + l3 * z[2]; s = np.s_[y0:y1 + 1, x0:x1 + 1]
        z16 = np.floor(q * near * 65536) + Z[n]; k = on & (z16 >= zb[s]); zb[s] = np.where(k, z16, zb[s]); psp[s] = np.where(k, n, psp[s])
        if not one[n]: k = on & (q >= tz[s] * (1 + 1e-7)); tz[s] = np.where(k, q, tz[s]); true[s] = np.where(k, n, true[s])
    return psp, true, tz


def look(f, P, near, recs):
    """{(instance drawn, instance that should be): area} from the converter's variables f at the end of its planning"""
    parts, insts, mats = f['parts'], f['insts'], f['mats']; order = {x: i for i, x in enumerate(sorted({m['group'] for m in mats}))}; L = {}; view = P.view
    for d in f['draws']:
        i, q = d['inst'], d['part']; p = parts[q]; M = mats[p['mat']]
        if p.get('sprite') or not p.get('strips') or p.get('refl_back') or 'block' in p or g.floor_mirror(insts[i]['m']) or M.get('blend') or M.get('glass'): continue
        L[i, q] = (order[M['group']], M.get('ord', p['mat']), p['mat'])
    X, I, Z, one = [], [], [], []
    for i, q in sorted(L, key=L.get):
        m = P.matrix(i, 1.0)[0] if i in recs else insts[i]['m']
        if m is None: continue
        p = parts[q]; m = np.array(m, float).reshape(4, 4); t = np.array([st[k:k + 3] if k % 2 == 0 else [st[k + 1], st[k], st[k + 2]] for st in ([v[:3] for v in s] for s in p['strips']) for k in range(len(st) - 2)], float).reshape(-1, 3, 3)
        t = t @ m[:3, :3] + m[3, :3]
        if np.linalg.det(m[:3, :3]) < 0: t = t[:, [1, 0, 2]]
        z = [n for a, n in p['zsteps'][1] if a <= 1][-1] if p.get('zsteps') else g.zbias(max(1 if p.get('decal_front') else 0, p.get('xrank', 0)))
        X.append(t); I += [i] * len(t); Z += [z] * len(t); one += [bool(p.get('oneside'))] * len(t)
    X = np.concatenate(X); nn = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); k = np.linalg.norm(nn, axis=1) > 1e-12
    X, nn, I, Z, one = X[k], nn[k], np.array(I)[k], np.array(Z, float)[k], np.array(one)[k]; out = {}
    for i in sorted({i for i, _q in L if i in recs and any(parts[q].get('xrank') or parts[q].get('decal_front') or parts[q].get('zsteps') for j, q in L if j == i)}):
        V = X[I == i].reshape(-1, 3)
        if not len(V): continue
        c = (V.min(0) + V.max(0)) / 2; r = min(max(.15, np.linalg.norm(V.max(0) - V.min(0)) / 2 * 1.05), 2.5); size = (2 * r / N) ** 2
        for az in range(0, 360, 60):
            for el in (15, 45):
                a, e = math.radians(az + 7), math.radians(el); to = np.array([math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a)])
                w = -to; u = np.cross([0, 1, 0], w); u /= np.linalg.norm(u); v = np.cross(w, u)
                dist = r + coverpatch.first((c + to * r)[None], to, view, FAR - r)[0][1] - .05      # as far back as it is free
                if dist < 4: continue
                C = c + to * dist; psp, true, tz = picture(X, nn, Z, one, C, (u, v, w), dist, r, near); bad = (psp >= 0) & (true >= 0) & (I[psp] != I[true])
                y, x = np.nonzero(bad)
                if not len(y): continue
                n = psp[y, x]; t = true[y, x]; ray = w + ((x + .5 - N / 2) * 2 * r / N / dist)[:, None] * u + ((y + .5 - N / 2) * 2 * r / N / dist)[:, None] * v
                gap = ((X[n, 0] - C) * nn[n]).sum(1) / (ray * nn[n]).sum(1) - 1 / tz[y, x]; big = gap > FAR ** 2 / (near * 65536) * 1.5
                pairs, count = np.unique(np.stack([I[n[big]], I[t[big]]], 1), axis=0, return_counts=True)
                for (j, j2), k in zip(pairs.tolist(), count.tolist()): out[j, j2] = max(out.get((j, j2), 0), k * size)
    return out


def area(an):
    gsc = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', an, an + '.gsc'), recursive=True)[0]
    near = g.gen.near = lsw1_install.scene_near(gsc[:-4] + '.txt', an); buf = g.Buf; got = []
    def first(*a):                                                             # the first buffer it writes to: all is planned
        f = sys._getframe(1).f_locals
        if not got and 'draws' in f and g.gen.covers:
            recs = {f['ent_first'][li]: x[0] for li, x in g.gen.anims.items() if li in f['ent_first']}; got.append((look(f, g.gen.covers.P, near, recs), recs))
        return buf(*a)
    g.Buf = first
    try:
        with contextlib.redirect_stdout(io.StringIO()): g.gen(open(gsc, 'rb').read(), an + '.gsc', keep_names=g.force_names(gsc) | g.obstacle_names(gsc), src_path=gsc)
    finally: g.Buf = buf
    if not got: return an, None, []
    out, recs = got[0]; s = [0.0, 0.0, 0.0]
    for (j, j2), w in out.items():
        if w > LEAST and (j in recs or j2 in recs): s[0 if j2 not in recs else 1 if j not in recs else 2] += w
    return an, s, sorted(out.items(), key=lambda x: -x[1])[:3]


if __name__ == '__main__':
    ok = True
    with Pool(int(os.environ.get('N', '4'))) as p:
        for an, s, worst in p.imap_unordered(area, sys.argv[1:] or sorted(LIMITS)):
            if s is None: print('%-16s nothing in it changes its steps' % an, flush=True); ok &= an not in LIMITS; continue
            lim = LIMITS.get(an); bad = lim is not None and any(a > b for a, b in zip(s, lim)); ok &= not bad
            print('%-16s animated through still %.3f, still through animated %.3f, animated through animated %.3f  %s' % (an, *s, 'TOO MUCH, at most %s: %s' % (lim, [(k, round(w, 4)) for k, w in worst]) if bad else 'ok' if lim else ''), flush=True)
    print('RESULT: ' + ('PASS' if ok else 'FAIL')); sys.exit(0 if ok else 1)

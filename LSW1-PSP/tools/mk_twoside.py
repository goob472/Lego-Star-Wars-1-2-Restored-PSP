"""Which materials of LSW1's character models must be drawn on both sides on the PSP -> char_twoside.json (used by ghg2phg.py).

The PS2 draws both sides of every character triangle; LSW2's PSP engine culls back faces by material (attribute bits 12-13: 0 = cull,
2 = both sides, BOOT 0x37430). For LSW2 TT marked the capes of their models; LSW1's files never had the mark, so the inside of the
capes was missing on the PSP. Every model is drawn here in its rest pose (10 views, every detail level) with and without culling; a
material that shows a difference, or that moves with a cape, gets the mark. All others keep the culling, which costs nothing.
Keys: md5 of the .ghg. Run: tools/venv python, from LSW1-PSP: python tools/mk_twoside.py"""
import collections, glob, hashlib, json, math, multiprocessing, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import chargeom, ghg2phg as G
U = G.U; N = 144; LIMIT = 4      # LIMIT: pixels over the 10 views (less = rounding at an edge)


def tris(g, parts):
    P = chargeom.parts(g); nb = [x.split('|')[-1].lower() for x in G.bone_names(g)]; out = []
    for pi in parts:
        if pi >= len(P): continue
        for gm in P[pi]['geoms']:
            for m in chargeom.geom_meshes(g, gm['ptr']):
                mat = U(g, m + 4); at = U(g, U(g, U(g, 0x14) + 4 * mat) + 0x16c); SB = chargeom.skinned_batches(g, m)
                if SB: st = [s for b in SB for s in b['strips']]
                else:
                    RB = chargeom.rigid_batches(g, m)
                    if not RB: continue
                    st = G.rigid_to_skinned(g, RB, gm['bone'] or 0)
                for s in G.orient_strips(st):
                    for k in range(2, len(s)):
                        t = (s[k - 2], s[k - 1], s[k]) if k % 2 == 0 else (s[k - 1], s[k - 2], s[k])
                        if len({v['pos'] for v in t}) < 3: continue
                        bones = {nb[b] for v in t for b in v['w']}
                        out.append(([v['pos'] for v in t], mat, bool(at & 0xf), (at >> 12) & 3,
                                    any('cloak' in b or 'cape' in b for b in bones)))
    return out


def measure(g, parts):
    """-> {material: pixels where the PS2 shows a back face of it}, {materials on cape bones}"""
    T = tris(g, parts); px = collections.Counter(); cape = {t[1] for t in T if t[4]}
    if not T: return px, cape
    P = np.array([t[0] for t in T], float) / 2048
    gn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])          # orient_strips: the front is where this points
    c = (P.min((0, 1)) + P.max((0, 1))) / 2; r = np.abs(P - c).max() * 1.05
    order = sorted(range(len(T)), key=lambda i: T[i][2])         # see-through materials after the solid ones
    for v in range(10):
        a = v * math.pi / 4 if v < 8 else (v - 8) * math.pi; el = .2 if v < 8 else .9
        R = np.array([[1, 0, 0], [0, math.cos(el), -math.sin(el)], [0, math.sin(el), math.cos(el)]]) @ \
            np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
        Q = (P - c) @ R.T / r; back = (gn @ R.T)[:, 2] < 0
        X = (Q[..., 0] + 1) * N / 2; Y = (1 - Q[..., 1]) * N / 2; Z = Q[..., 2] * r
        both = np.full((N, N), -9.); front = np.full((N, N), -9.); idx = np.full((N, N), -1)
        for i in order:
            x, y, z = X[i], Y[i], Z[i]; d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(d) < 1e-9: continue
            x0, x1 = max(0, int(x.min())), min(N - 1, int(x.max()) + 1); y0, y1 = max(0, int(y.min())), min(N - 1, int(y.max()) + 1)
            if x1 < x0 or y1 < y0: continue
            gy, gx = np.mgrid[y0:y1 + 1, x0:x1 + 1] + .5
            l = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / d
            m = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / d; k = 1 - l - m
            ok = (l >= -1e-6) & (m >= -1e-6) & (k >= -1e-6); zz = l * z[0] + m * z[1] + k * z[2]
            w = (slice(y0, y1 + 1), slice(x0, x1 + 1))
            if T[i][2]:                                          # hides nothing itself: counts where its back would be seen
                if back[i]: px[T[i][1]] += int((ok & (zz > both[w] + .004)).sum())
                continue
            q = ok & (zz > both[w]); both[w][q] = zz[q]; idx[w][q] = i
            if not back[i]: q = ok & (zz > front[w]); front[w][q] = zz[q]
        for i, n in collections.Counter(idx[(both - front > .004) & (idx >= 0)].tolist()).items(): px[T[i][1]] += n
    return px, cape


def one(p):
    g = open(p, 'rb').read()
    try: n = len(chargeom.parts(g))
    except Exception: return p, None, None
    sets = set()
    if os.path.exists(p[:-4] + '.txt'):
        for x in re.findall(r'(?im)^\s*layers_\w+\s*=\s*([\d, ]+)', open(p[:-4] + '.txt', encoding='latin-1').read()):
            sets.add(tuple(sorted({int(y) for y in x.replace(' ', '').split(',') if y})))
    left = set(range(n)) - {x for s in sets for x in s}
    if left: sets.add(tuple(sorted(left)))
    px = collections.Counter(); cape = set()
    for s in sets:
        a, b = measure(g, s); cape |= b
        for k, v in a.items(): px[k] = max(px[k], v)
    return p, hashlib.md5(g).hexdigest(), sorted({k for k, v in px.items() if v >= LIMIT} | cape)


if __name__ == '__main__':
    F = sorted(glob.glob('work/lsw1/chars/**/*.ghg', recursive=True)); out = {}; names = []
    with multiprocessing.Pool(8) as pool:
        for p, h, mats in pool.imap(one, F):
            if h is None: print('no character model:', p); continue
            if mats: out[h] = mats; names.append('%s %s' % (os.path.basename(p), mats))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'char_twoside.json'), 'w'), indent=0, sort_keys=True)
    print('\n'.join(names)); print(len(F), 'models,', len(out), 'with two-sided materials,', sum(map(len, out.values())), 'materials')

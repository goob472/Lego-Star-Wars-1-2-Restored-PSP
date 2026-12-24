"""Issue #212: parts cut in pieces (facesplit.py, and blended ones in coverpatch.apply): the same picture? PASS/FAIL, no emulator.

For each area given, the pieces of a part must together be the part: every triangle that has an area once and only once, with the
corners, texture place, colour and side it had; one draw per piece and instance, with the part's material; and the normal the
converter gives a corner (emit._normals) is the one it had in the whole part.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_split_212.py [area ...]
"""
import collections, contextlib, glob, io, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..', '..', '..')
sys.path[:0] = [os.path.join(ROOT, 'LSW1-PSP', 'tools'), os.path.join(HERE, '..', '..', 'tools')]
from multiprocessing import Pool
import numpy as np
import gen_disp as g, facesplit, emit, lsw1_install


def tris(p, normal=None):
    """{triangle (corners in turn, each with all it carries): how often}; normal: what a corner without one gets"""
    out = collections.Counter()
    for st in p['strips']:
        for k in range(len(st) - 2):
            t = [tuple(v) for v in st[k:k + 3]]; x = np.array([v[:3] for v in t], float)
            if np.linalg.norm(np.cross(x[1] - x[0], x[2] - x[0])) <= 1e-9: continue
            t = [v[:6] + (tuple(np.round(v[6] if len(v) > 6 else normal(v[:3]) if normal else (), 4)),) for v in t]
            if k % 2: t = [t[1], t[0], t[2]]
            i = min(range(3), key=lambda a: t[a:] + t[:a]); out[tuple(t[i:] + t[:i])] += 1
    return out


def area(an):
    gsc = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', an, an + '.gsc'), recursive=True)[0]
    g.gen.near = lsw1_install.scene_near(gsc[:-4] + '.txt', an); bad = []; n = [0, 0]; cut = facesplit.pieces
    def pieces(p, mark, like, norm, mats):
        new = cut(p, mark, like, norm, mats)
        if len(new) > 1:
            n[0] += 1; cen, half = norm[p['obj']]; lit = all(v[5][:3] == (0, 0, 0) for s in p['strips'] for v in s) or mats[p['mat']].get('env')
            get = emit._normals(p['strips'], (cen, -1 if max(half) > 4.0 else 1)) if lit and len(p['strips'][0][0]) < 7 else None
            a = tris(p, get); b = sum((tris(x) for x in new.values()), collections.Counter()); n[1] += sum(a.values())
            if a != b: bad.append(('triangles', like, len(a), sum((a - b).values()), sum((b - a).values())))
            if any(x['mat'] != p['mat'] or x['obj'] != p['obj'] for x in new.values()): bad.append(('material', like))
        return new
    made = facesplit.made
    def both(base, cuts, norm, mats):
        parts, draws = made(base, cuts, norm, mats); own = lambda q: parts[q]['like'] if 'cut' in parts[q] and q >= len(base[0]) else q      # (what facesplit.still cut before is a part of its own)
        D = collections.Counter((d['inst'], own(d['part']), d['part'], d['mat']) for d in draws)
        want = collections.Counter((d['inst'], d['part'], d['mat']) for d in base[1]); got = collections.Counter((i, q, m) for i, q, _p, m in D)
        if set(want) != set(got) or any(D[x] != want[x[0], x[1], x[3]] for x in D): bad.append('draws')
        if any(len({p for i, q, p, _m in D if (i, q) == k}) not in (1, 2) for k in cuts): bad.append('a cut part is not two')      # one: none of its faces needs steps
        return parts, draws
    facesplit.pieces, facesplit.made = pieces, both
    try:
        with contextlib.redirect_stdout(io.StringIO()): g.gen(open(gsc, 'rb').read(), an + '.gsc', keep_names=g.force_names(gsc) | g.obstacle_names(gsc), src_path=gsc)
    finally: facesplit.pieces, facesplit.made = cut, made
    return an, n, bad


if __name__ == '__main__':
    ok = True; tot = 0
    with Pool(4) as p:
        for an, n, bad in p.imap_unordered(area, sys.argv[1:] or ['rescue_a', 'dooku_c', 'factory_f', 'grievous_a']):
            print('%-16s %4d times a part was cut, %6d triangles, %d wrong %s' % (an, *n, len(bad), bad[:4]), flush=True); ok &= not bad; tot += n[0]
    ok &= tot > 0; print('RESULT: ' + ('PASS' if ok else 'FAIL')); sys.exit(0 if ok else 1)

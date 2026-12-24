"""Issue #89: the lights over the Diner's doors are drawn from across the room, and nothing around them is drawn wrong. PASS/FAIL, no emulator.

Every lock light (lock_1_1_on .. ) is looked at from up to twelve places in front of it, 2 to 6 units away, twice: with a 16-bit depth
buffer and the final parts' depth steps, as the PSP does, and with exact depth. Once with the lit lights of all doors, once with the dark
ones. Of each light 9 of 10 points that exact depth shows must be there, and of everything else 99.5 of 100.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_door_lights_89.py
"""
import contextlib, glob, io, multiprocessing, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from check_depth_picture_212 import ROOT, N, picture
import numpy as np
import gen_disp as g, lsw1_install, coverpatch, fastlib, types
from nu20 import chunks

SMALL = 6              # a light that shows fewer points than this from a place is not judged from there


def scene():
    """the Diner's parts, draws, instances, materials at the end of the planning, and the instances' names"""
    p = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', 'map_e', 'map_e.gsc'), recursive=True)[0]; gb = open(p, 'rb').read(); got = {}; buf = g.Buf
    g.gen.near = lsw1_install.scene_near(p[:-4] + '.txt', 'map_e')
    def first(*a):
        f = sys._getframe(1).f_locals
        if not got and 'draws' in f and 'parts' in f: got.update({k: f[k] for k in ('parts', 'draws', 'insts', 'mats', 'ent_log', 'specs')})
        return buf(*a)
    g.Buf = first
    try:
        with contextlib.redirect_stdout(io.StringIO()): g.gen(gb, 'map_e.gsc', keep_names=g.force_names(p) | g.obstacle_names(p), src_path=p)
    finally: g.Buf = buf
    c = {t: o for t, o, _s in chunks(gb)[0]}; sp, nt = c['SPEC'], c['NTBL'] + 12; names = {}
    for k in range(struct.unpack_from('<I', gb, sp + 8)[0]):
        i, at = struct.unpack_from('<2I', gb, sp + 16 + 80 * k + 64); names[i] = gb[nt + at:gb.index(b'\0', nt + at)].decode('latin-1').lower()
    return got, names


def load():
    global X, nn, I, Z, one, lights, insts
    S, names = scene(); parts, insts, mats = S['parts'], S['insts'], S['mats']; nm = lambda i: names.get(S['ent_log'][i], '')
    order = {x: i for i, x in enumerate(sorted({m['group'] for m in mats}))}; L = {}
    for d in S['draws']:
        i, q = d['inst'], d['part']; p = parts[q]; M = mats[p['mat']]
        if p.get('sprite') or not p['strips'] or p.get('refl_back') or 'block' in p or g.floor_mirror(insts[i]['m']) or M.get('blend') or M.get('glass'): continue
        L[i, q] = (order[M['group']], M.get('ord', p['mat']), p['mat'])
    X, I, Z, one = [], [], [], []
    for i, q in sorted(L, key=L.get):
        p = parts[q]; m = np.array(insts[i]['m'], float).reshape(4, 4)
        t = np.array([st[k:k + 3] if k % 2 == 0 else [st[k + 1], st[k], st[k + 2]] for st in ([v[:3] for v in s] for s in p['strips']) for k in range(len(st) - 2)], float) @ m[:3, :3] + m[3, :3]
        if np.linalg.det(m[:3, :3]) < 0: t = t[:, [1, 0, 2]]
        X.append(t); I += [i] * len(t); one += [bool(p.get('oneside'))] * len(t)
        Z += [[n for a, n in p['zsteps'][1] if a <= 1][-1] if p.get('zsteps') else g.zbias(max(1 if p.get('decal_front') else 0, p.get('xrank', 0)))] * len(t)
    X = np.concatenate(X); nn = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); k = np.linalg.norm(nn, axis=1) > 1e-12
    X, nn, I, Z, one = X[k], nn[k], np.array(I)[k], np.array(Z, float)[k], np.array(one)[k]
    lights = {i: nm(i) for i in range(len(insts)) if nm(i).startswith('lock_')}


def look(i):
    """one light: (name, how much of it is there at each place, points of the rest, wrong ones)"""
    name = lights[i]; other = '_off' if name.endswith('_on') else '_on'; k = ~np.isin(I, [j for j, n in lights.items() if other in n]); x, n, ii, z, o = X[k], nn[k], I[k], Z[k], one[k]
    lo, hi = x.min(1), x.max(1); h = fastlib.tris(x, lo, hi) if fastlib.lib else None; v = types.SimpleNamespace(st=x, lo=lo, hi=hi, tris=lambda *_a: h)
    V = x[ii == i].reshape(-1, 3); c = (V.min(0) + V.max(0)) / 2; rest = wrong = 0; per = []
    for a in range(0, 360, 20):
        to = np.array([np.cos(np.radians(a)), 0., np.sin(np.radians(a))]); free = min(coverpatch.first((c + to * .15)[None], to, v, 6.)[0][1], 6.) + .1
        for D in (2., 4., 6.):
            if D > free: continue
            w = -to; u = np.cross([0, 1, 0], w); u /= np.linalg.norm(u)
            C = c + to * D + [0, -.15, 0]; psp, true, tz = picture(x, n, z, o, C, (u, np.cross(w, u), w), D, .9, g.gen.near); s = (true >= 0) & (psp >= 0)
            t = s & (ii[true] == i); e = s & ~t & (ii[psp] != ii[true])
            if t.sum() < SMALL: continue
            yy, xx = np.nonzero(e); f = psp[yy, xx]; ray = w + ((xx + .5 - N / 2) * 1.8 / N / D)[:, None] * u + ((yy + .5 - N / 2) * 1.8 / N / D)[:, None] * np.cross(w, u)
            far = ((x[f, 0] - C) * n[f]).sum(1) / (ray * n[f]).sum(1) - 1 / tz[yy, xx]; e[yy, xx] = far > D ** 2 / (g.gen.near * 65536) * 1.5     # not what only the buffer's rounding decides
            per.append((t & (ii[psp] == i)).sum() / t.sum()); rest += int((s & ~t).sum()); wrong += int(e.sum())
    return name, per, rest, wrong


if __name__ == '__main__':
    load(); bad = judged = 0
    with multiprocessing.get_context('fork').Pool(int(os.environ.get('N', '4'))) as pool:
        for name, per, rest, wrong in pool.imap(look, sorted((i for i, n in lights.items() if n.endswith(('_on', '_off'))), key=lights.get)):
            if not per: continue
            judged += 1; ok = min(per) >= .9 and wrong <= .005 * rest; bad += not ok
            print('%-14s %3d places: at the worst one %5.1f %% of it there; of the rest %.2f %% wrong  %s' % (name, len(per), 100 * min(per), 100 * wrong / max(rest, 1), 'ok' if ok else 'WRONG'), flush=True)
    print('RESULT: %s (%d of %d lights)' % ('PASS' if judged >= 30 and not bad else 'FAIL', judged - bad, judged)); sys.exit(bool(bad) or judged < 30)

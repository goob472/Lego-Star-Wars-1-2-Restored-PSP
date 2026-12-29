"""Issues #89, #212 (and #57, #101, #115, #150): does anything show through what is in front of it? PASS/FAIL, no emulator.

The parts as the converter hands them to the emitter (with the depth lifts of tools/release_data/lifts) are looked at from around every
object, 3 to 10 units away, in poses of what moves, with the lit partner in a Force light's place and with each step of the level's chains:
once with the PSP's 16-bit depth, once with exact depth. The directions are none of those the lifts were made with
(liftlab.LOOKS, AROUND, MORE); only where a check found something was its own direction taken in too (LIFTS_ALSO): such a scene is to be
checked from another one of liftlab.CHECKS.
Counted, between two surfaces in one picture: places two pixels wide or wider, of more than 25 cm^2 together; lines where two surfaces
meet, of more than 100 cm^2. Neither may be there. And every mesh drawn in pieces is read back from its GE commands: the same corners, with the
depth and the side they were given, and the engine's own settings after it; together the pieces are the whole part, once from each side. So are the meshes in the finished scene that use another one's
corners: the same corners, within the 1 MB the engine can remember.
  python work/lsw1_levels/build/test/check_lifts_212.py [--jobs N] [--turn AROUND,LOW,HIGH] [--show] [--control] [area ..]      (default: every scene)
--control looks at the same parts with every lift taken as 0: that must FAIL. One scene is looked at like that in every run, so a PASS cannot
come from a test that sees nothing.
"""
import math, os, struct, sys, time
from multiprocessing import Pool
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *['..'] * 4)); sys.path[:0] = [ROOT + '/tools']
import make_lifts
import numpy as np
os.environ.pop('LIFTS_GUARD', None)      # the whole limits here
import disp, emit, lifts, liftlab

TURN = liftlab.CHECKS[0]
SEEN = 'retake_b', 'grievous_a', 'jedi_b'      # scenes with much to put right, for the control
CONTROL = False


def cut(p):
    """a finished part's triangles: their corners, the piece each is of; the pieces: record and lifts, side + 1 (0: drawn from both), is it a cover.
    Drawn with a side, a triangle is seen only as the PSP's front: each second one of a strip is turned"""
    C = [np.array([v[:3] for v in s], 'f8').reshape(-1, 3) for s in p['strips']]; X, of, S = [], [], []
    for z, (s, k, n, side, how) in enumerate(p.get('segs') or [(s, 0, len(c) - 2, None, (p.get('liftrec'), p.get('lift') or ((-1.0, 0),))) for s, c in enumerate(C)]):
        S.append((how, 0 if side is None else 1 + side, z < p.get('covers', 0)))
        for j in range(k, k + n): X.append(C[s][[j + 1, j, j + 2]] if j % 2 else C[s][j:j + 3]); of.append(z)
    return np.array(X, 'f8').reshape(-1, 3, 3), np.array(of, 'i4'), S


class Built(liftlab.State):
    """the triangles as the finished parts have them, in the poses of one case"""
    def __init__(self, P, poses, away=(), world=None, show={}, near=None, only=None):
        far = lambda e, i: near and i not in P.anims and not (world and e in world) and math.dist((b := liftlab.ball(P, e))[0], near[0]) > near[1] + b[1]      # as in liftlab.State
        there = [e for e, (i, _q) in enumerate(P.E) if i not in away and (only is None or e in only) and not far(e, i) and not any(show.get(c, P.first[c]) not in s for c, s in P.states[e].items())]; self.poses = poses
        at = {P.anims[i][0]: P.sit[i][p] for i, p in poses.items()}; lift = lambda rec, t: 0 if CONTROL else [n for a, n in t if a <= max(at.get(rec, 1.0), 1.0)][-1]; got = []
        for e in there:
            i, q = P.E[e]; m = world[e] if world and e in world else P.matrix(i, P.sit[i][poses.get(i, 0)]) if i in P.anims else P.insts[i]['m']
            if m is None: continue
            if P.made[i, q] not in P.cuts: P.cuts[P.made[i, q]] = cut(P.parts[P.made[i, q]])
            X, of, S = P.cuts[P.made[i, q]]
            if not len(X): continue
            m = np.array(m, 'f8').reshape(4, 4); X = X @ m[:3, :3] + m[3, :3]; k = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1) > 1e-9
            got.append((X[k], np.full(k.sum(), e), *(np.array(v)[of[k]] for v in ([lift(*h) for h, _s, _c in S], [x for _h, x, _c in S], [c for _h, _s, c in S]))))
        T, e, up, one, extra = (np.concatenate(x) for x in zip(*got)); c = lambda x, t: np.ascontiguousarray(x, t); self.T = c(T, 'f4')
        t = self.T.astype('f8'); N = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); self.N = c(N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None], 'f8')
        self.of = self.ent = c(e, 'i4'); self.up = np.repeat(c(up, 'u1'), 2).reshape(-1, 2).copy(); self.one = c(one, 'u1'); self.extra = c(extra, 'u1'); self.clear = c(P.clear[self.of], 'u1')


KEYS = 0x44, 0x47, 0x1d, 0x9b, 0xe7


def lent(data, blk, org, base, new):
    """a mesh that uses another one's corners (emit.share_corners), in the finished DISP chunk: does its list still draw the same?"""
    def draws(b, org):
        k = org + 4; vsz = at = 0; out = []
        while b[k + 3] != 0x0b:
            w, = struct.unpack_from('<I', b, k); c = w >> 24
            if c == 0x12: vsz = disp.vlayout(w & 0xffffff)[0]
            elif c == 0x01: at = org + (w & 0xffffff) - 0x1000000
            elif c == 0x04: out.append(bytes(b[at:at + (w & 0xffff) * vsz]) if 0 <= at and abs(at - k) < 0xfffff else None)
            else: out.append(w)
            k += 4
        return out
    a = draws(blk, org); return None not in a and a == draws(data, base + new)


def commands(blk, org, vt, strips, segs):
    """is what a mesh's GE list draws what segs say? The first strip is the dummy (emit.encode_mesh)"""
    vsz, F = disp.vlayout(vt); o, f, _n = F['p']; W = struct.unpack_from('<%dI' % ((len(blk) - org) // 4), blk, org); W = W[:next((k for k, w in enumerate(W) if w >> 24 == 0x0b), 0) + 1]; now = {}; at = 0; got = []
    for w in W[1:]:
        c = w >> 24
        if c == 0x01: at = org + ((w & 0xffffff ^ 0x800000) - 0x800000)
        elif c == 0x04: got.append((w & 0xffff, at, {k: now.get(k) for k in KEYS}))
        elif c: now[c] = w
    if len(got) != len(segs) + 1 or [now.get(k) for k in KEYS] != [0x44 << 24 | emit.f24(-32768.0), 0x47 << 24 | emit.f24(32767.0), 0x1d000001, 0x9b000001, 0xe7000001 if segs[0][3][-1] >> 24 == 0xe7 else None]: return False
    for (n, at, has), (s, k, m, cmds, _fresh) in zip(got[1:], segs):
        if n != m + 2 or any(has[c >> 24] != c for c in cmds): return False
        if f == 'f' and any(max(abs(a - b) for a, b in zip(struct.unpack_from('<3f', blk, at + j * vsz + o), strips[s][k + j][:3])) > 1e-4 * max(1, *map(abs, strips[s][k + j][:3])) for j in range(n)): return False
    return True


def once(P, n):
    """is part n, drawn in pieces, all of the part it was made from, once for each side? Its covers do not count: those are drawn a second time"""
    p = P.parts[n]; corners = lambda s: np.array([v[:3] for v in s], 'f8').reshape(-1, 3); C = [corners(s) for s in p['strips']]; full = area = 0.0; both = np.zeros(3)
    flat = lambda X, k, m: [np.cross(X[j + 1] - X[j], X[j + 2] - X[j]) * (.5 - (j & 1)) for j in range(k, k + m)]      # area vectors, away from side 0
    for s in P.parts[p['of']]['strips']: full += sum(map(np.linalg.norm, flat(corners(s), 0, len(s) - 2)))
    for s, k, m, side, _t in p['segs'][p.get('covers', 0):]:
        V = flat(C[s], k, m); area += sum(map(np.linalg.norm, V)) * (2 if side is None else 1)
        if side is not None and V: both += sum(V) * (-1 if side else 1)
    glass = any(s >= p['own'] for s, *_x in p['segs'][p.get('covers', 0):]); by = 1e-4 + 2e-6 * len(p['segs']) if glass else 1e-6 + 1e-9 * full
    return abs(area - 2 * full) <= by and np.abs(both).max() <= by      # what is there on one side and not on the other shows in `both`


def one(job):
    global CONTROL
    f, turn, CONTROL = job; an = make_lifts.area(f); t0 = time.time(); got = {}; draw = lifts.Plan.apply; enc = emit.encode_mesh; share = emit.share_corners; bad = []; lend = []
    def apply(P, norm, found=None):
        got['kept'] = not P.new; was = [(d['inst'], d['part']) for d in P.draws]; draw(P, norm, found); P.made = dict(zip(was, (d['part'] for d in P.draws))); got['P'] = P
    def mesh(strips, vt, *a, segs=None, **k):
        r = enc(strips, vt, *a, segs=segs, **k)
        if segs: got['meshes'] = got.get('meshes', 0) + 1; bad.append(1) if not commands(*r, vt, strips, segs) else None
        return r
    def shared(blk, org, own, base, at): r = share(blk, org, own, base, at); lend.append((blk, org, base, r[1], r[0])); return r
    emit.encode_mesh = mesh; emit.share_corners = shared; lifts.Plan.apply = apply
    s = make_lifts.up_to_date(f)
    if s: return an, None, 'its lifts are %s (tools/make_lifts.py)' % s, 0
    data = make_lifts.convert(f); P = got.get('P'); lend = [x[:4] for x in lend if data[x[2]:x[2] + len(x[4])] == x[4]]      # not those too far away, which kept their own
    if not all(lent(data, *x) for x in lend): return an, None, 'meshes with the corners of another one do not draw what they should', 0
    if bad: return an, None, '%d of %d meshes in pieces do not draw what they should' % (len(bad), got['meshes']), 0
    if P is None or not P.E: return an, (0, 0, 0.0, 0), '', time.time() - t0
    bad = [P.parts[n]['of'] for n in sorted({d['part'] for d in P.draws}) if P.parts[n].get('segs') and 'of' in P.parts[n] and not once(P, n)]
    if bad: return an, None, '%d parts in pieces are not drawn once from each side: %s' % (len(bad), bad[:8]), 0
    P.times(); P.cuts = {}; liftlab.State = Built; P.over = []; P.T0, P.T0own = P.gather([(e, P.matrix(i, 1.0) if i in P.anims else P.insts[i]['m']) for e, (i, _q) in enumerate(P.E)])[0][:2]; lab = liftlab.Lab(P); found = lab.all_poses(turn); assert all(x[3] == turn for x in found), 'looked from elsewhere'; best, _back = lab.spots(found); c = lab.count(best); txt = ''
    for (a, b), (z, st, _at, d, gap, _d) in sorted(best.items(), key=lambda x: -x[1][0][0]):
        if z[0] > liftlab.SPOT or z[1] > liftlab.LINE: txt += '    %6.1f cm2 + %5.1f of lines: %s shows through %s, %.1f mm in front of it, from %.0f units  %s\n' % (z[0] * 1e4, z[1] * 1e4, P.E[a], P.E[b], gap * 1000, d, dict(list(found[st][4][0].items())[:2]) or '')
    return an, c, txt, time.time() - t0


def main():
    a = sys.argv[1:]; jobs = max(1, (os.cpu_count() or 2) // 2); turn = TURN; bad = 0; t = [0, 0, 0, 0.0]
    if '--jobs' in a: k = a.index('--jobs'); jobs = int(a[k + 1]); del a[k:k + 2]
    if '--turn' in a: k = a.index('--turn'); turn = tuple(map(float, a[k + 1].split(','))); del a[k:k + 2]
    show = '--show' in a; control = '--control' in a; want = [x.lower() for x in a if x not in ('--show', '--control')]; L = [f for f in make_lifts.scenes() if not want or make_lifts.area(f) in want]
    if not L: print('no scenes: run tools/full_build.py first (its stage lsw1 unpacks them)'); return 1
    import full_build; full_build.fastlib()
    with Pool(jobs, maxtasksperchild=1) as p:
        probe = [] if control else [next(f for a in SEEN for f in make_lifts.scenes() if make_lifts.area(f) == a)]; seen = p.map_async(one, [(f, turn, True) for f in probe])
        for an, c, txt, s in p.imap_unordered(one, [(f, turn, control) for f in L], chunksize=1):
            if c is None: bad += 1; print('WRONG %-18s %s' % (an, txt), flush=True); continue
            ok = not c[0] and not c[3]; bad += not ok; t = [x + y for x, y in zip(t, (c[0], c[1], c[3], c[2]))]
            print('%s %-18s %d places (%d over 10 cm2), %d lines  (%.0f s)' % ('ok   ' if ok else 'WRONG', an, c[0], c[1], c[3], s), flush=True)
            if show or not ok: print(txt, end='', flush=True)
        for an, c, txt, s in seen.get():
            ok = c is not None and c[0] > 3; bad += not ok; print('%s control: %s without its lifts: %s places, %s lines  (%.0f s)' % ('ok   ' if ok else 'WRONG', an, *((c[0], c[3]) if c else ('no', txt)), s), flush=True)
    print('RESULT: %s  %d of %d scenes with something wrong; %d places, %d over 10 cm2 (%.4f square units), %d lines' % ('FAIL' if bad else 'PASS', bad, len(L), *t[:2], t[3], t[2])); return bool(bad)


if __name__ == '__main__': sys.exit(main())

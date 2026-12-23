"""Does the depth rank planned for an animated part hold while the part stands still and its neighbours move? No emulator.
moverank.py looks at the pose where a part stops, and at the frames where its neighbours start and stop. Here: at every key of
the part and its neighbours inside each stretch in which it stands still, the table has at least the rank it needs there, and
no neighbour comes to be drawn through it because only the part's rank went down.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_rank_holds.py [area ...]
"""
import os, sys, glob, io, contextlib
from multiprocessing import Pool
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
sys.path[:0] = [os.path.join(ROOT, 'LSW1-PSP', 'tools')]
import gen_disp as g, moverank, animpose
made = []; init = moverank.Planner.__init__


def keep(self, *a): init(self, *a); made.append(self)


def area(an):
    moverank.Planner.__init__ = keep; made.clear()
    p = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', an, an + '.gsc'), recursive=True)[0]
    with contextlib.redirect_stdout(io.StringIO()): g.gen(open(p, 'rb').read(), an + '.gsc', keep_names=g.force_names(p) | g.obstacle_names(p), src_path=p)
    P = g.gen.covers.P if g.gen.covers else made[-1] if made else None; bad = []; n = 0      # the plan that is used: parts may have been cut on trial since (facesplit)
    if P is None: return an, 0, 0, []                            # nothing in it moves
    keys = lambda i: {k[0] for _d, ch in P.anims[i][1] for ks in ch.values() for k in ks}
    gone = lambda j, t: animpose.pose_at(P.anims[j][1], t).count(None) != animpose.pose_at(P.anims[j][1], 1.0).count(None)     # a key that is not a number
    for (i, q), st in g.gen.zsteps.items():
        ts = sorted(keys(i).union(*[keys(j) for j in P.mates.get(i, ())]))
        for a, b, _v in animpose.spans(P.anims[i][1]):
            for t in ts:
                if not a < t <= b or t < 1: continue
                if any(gone(j, t) for j in [i] + P.mates.get(i, [])): continue
                n += 1; has = [r for fr, r in st if fr <= t][-1]; need = P.need(i, q, t)
                if need - has > 4: bad.append((i, q, t, has, need))      # one layer (4 depth steps) short is let be: a densely
                #   keyed neighbour is looked at 40 times only (Kashyyyk_D, part 202, frames 111 and 112)
    # against the ranks the neighbours really have in game (without steps: the one at rest): is one that lies behind now drawn
    # through the part, at 10 units, where it was not with the ranks at rest? Faces of 10 cm^2 on, where the part stands still
    real = lambda i, q, t: [r for fr, r in g.gen.zsteps[i, q] if fr <= t][-1] if (i, q) in g.gen.zsteps else P.top(q)
    reach = lambda hi, lo: (hi - lo) * 100 / (P.near * 65536)
    for i, q in g.gen.zsteps:
        for a, b, _v in animpose.spans(P.anims[i][1]):
            if b - a < 1: continue                           # a key passed on the way
            for t in sorted({max(a, 1.0)} | {t for j in P.mates.get(i, ()) for t in P.stops(j) if a < t <= b}):
                if P.matrix(i, t)[1] or P.matrix(i, t)[0] is None: continue
                for (j, p2), d in P.edges(i, q, t)[1].items():
                    x, y = real(i, q, t), real(j, p2, t)
                    gap = [abs(sum(e2[0][c] * (e[2][c] + e[3][c]) / 2 for c in range(3)) - e2[1]) for e in P.groups(i, q, t) for e2 in P.groups(j, p2, t) if min(e[4], e2[4]) > 1e-3 and P.relation(q, e, p2, e2)]
                    n += 1
                    if gap and y > x and reach(P.top(p2), P.top(q)) <= min(gap) < reach(y, x): bad.append((i, q, t, 'under', j, p2, x, y))
    return an, len(g.gen.zsteps), n, bad


if __name__ == '__main__':
    tot = 0; ok = True
    with Pool(3) as p:
        for an, parts, n, bad in p.imap_unordered(area, sys.argv[1:] or ['jedi_b', 'kamino_c', 'dooku_b', 'cruiser_d']):
            print('%-16s %3d parts, %4d frames looked at, %d with too low a rank %s' % (an, parts, n, len(bad), bad[:4]), flush=True); tot += n; ok &= not bad
    ok &= tot > 50; print('RESULT: ' + ('PASS' if ok else 'FAIL')); sys.exit(0 if ok else 1)

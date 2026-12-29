"""Finds the depth lifts of an area for good (issues #89, #212): lifts.py works them out, pictures of the result are taken from around every object,
what is still wrong in them goes back into the work with the area and the difference of lifts it takes. What is left then is put right one
place after the other: small changes are tried, and one is kept only if pictures of it from many directions, and of every place around it that
was ever wrong, show less than before (Lab.mend). So on until pictures from directions not looked from before show nothing any more that counts (SPOT, LINE), three times in a row, up to eight in small scenes, and in as many looks in a row as it takes to show every pose. Then what differs without need is taken away again (Lab.simpler: it costs time on the PSP), and the places are mended once more. Slow; done once, by tools/make_lifts.py, which keeps the result (tools/release_data/lifts)."""
import math, os, pickle, time
import numpy as np
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
import fastlib, lifts
from lifts import _at

HIT = np.dtype([('s', 'i4'), ('r', 'i4'), ('ss', 'i4'), ('sr', 'i4'), ('need', 'i4'), ('at', 'i4'), ('dir', 'i4'), ('area', 'f4'), ('gap', 'f4'), ('d', 'f4'), ('p', 'f4', 3), ('thick', 'f4'), ('far', 'i4')])
THREADS = 4
SPOT = 2.5e-3                              # a place that wrong (square units) between two surfaces counts: six pixels at ten units. Places are two pixels wide at least;
LINE = 1e-2                                # thinner ones are lines where two surfaces meet: this much of those
NOTHING = .2                               # simpler(): this much of a spot or a line is as good as nothing
SHORT = 6                                  # and a stretch of so many triangles is short
GUARD = float(os.environ.get('LIFTS_GUARD', 1))      # make_lifts: a scene is worked on until nothing shows more than this share of both; the check measures the whole. From another direction one just below is a little more
SPOT, LINE = SPOT * GUARD, LINE * GUARD
LOOK = 6e-4                                # and from this on it goes back into the work
DIST = 3.0, 6.0, 10.0
TURNS = (7, 12, 42), (29.5, 6, 27), (18, 20, 58), (40.5, 12, 35), (1, 3, 50), (34, 16, 45), (12.5, 9, 31), (23, 25, 65), \
    (4.2, 10, 38), (26.3, 15, 61), (37.6, 4, 29), (9.7, 19, 48), (31.9, 8, 55), (15.2, 22, 35), \
    (43.1, 11, 57), (20.8, 5, 33), (2.6, 17, 63), (35.7, 21, 40), (13.4, 7, 52), (27.9, 13, 30), (39.2, 24, 60), (6.1, 3, 44), (24.6, 18, 37), (17.3, 9, 66)      # around by, heights: one after the other, one for each pass
SMALL = 7                                  # from this look on small ones are left as they are


def directions(n, but, k=0, by=3.0):
    """n more like TURNS, none of them within `by` degrees of those in `but`; a little less where there is no more room"""
    out = []; tries = 0
    while len(out) < n:
        k += 1; tries += 1; by = by if tries % 4000 else by * .8; a, H = round(k * 19.37 % 45, 2), (round(2 + k * 7.31 % 23, 2), round(27 + k * 11.83 % 39, 2))
        if all(abs(x - y) >= by or min(abs(a - t[0]), 45 - abs(a - t[0])) * math.cos(math.radians(max(x, y))) >= by for t in but for x in H for y in t[1:]): out.append((a, *H))
    return tuple(out)


CHECKS = (5.5, 14, 48), (21.22, 11.86, 45.98), (41.77, 6.51, 28.43)      # what check_lifts_212.py looks from, and two more: nothing is put right or judged from near them, unless one showed something (LIFTS_ALSO)
AROUND = directions(8, TURNS + CHECKS)      # directions a small change is judged from, with the last ones used
LOOKS = TURNS + directions(100, TURNS + CHECKS + AROUND, 3000)      # one for each pass
FRESH = (0.84, 11.2, 27.19), (15.09, 9.34, 31.82), (40.18, 9.55, 31.37), (35.22, 18.62, 57.74), (17.45, 6.97, 45.26), (29.97, 14.5, 57.16)      # and six more kept for checks after that
LOOKS += directions(300, LOOKS + CHECKS + AROUND + FRESH, 40000, 2.0)      # a scene taken up again and again gets that far
KEPT = 1                                   # of what work_out() keeps: another one when the numbering of the lifts, the poses or what is kept changes
MARGIN = .7                                 # of SPOT and LINE: what is put right is put right so far. Else the next direction shows what was just below them
LATE = 20, .35                              # from this pass on more of them: a scene that does not come to an end has hundreds just below that
THIN = .5                                   # and of LINE for thin lines: from the next direction one just below the limit is a bit longer, and there are many of them
MOST = 10
ROOM = 4000000                              # triangles kept to put scenes together from (150 bytes each)
KIN = 12                                    # a place found is looked for in so many poses next to it, and at so many equal objects
LINKS = 12                                  # so many surfaces behind each other are put up or down together at most (along())
TRADES = 3                                  # so often in a pass two triangles may be put right for another place that is wrong then, when nothing makes fewer
AHEAD = 3                                  # looks more, from directions of their own, before things are put right again: one is far quicker than that, and what is right from one side only goes wrong elsewhere
MORE = directions(240, TURNS + CHECKS, 100)         # and those for looks before mending
POSES = lifts.POSES                        # poses of one object looked at in one go


def ball(P, e):
    """(middle, radius) of what stands still"""
    if e not in P.balls: V = P.world(P.E[e][1], P.insts[P.E[e][0]]['m']).reshape(-1, 3).astype('f8'); a, b = (V.min(0) + V.max(0)) / 2 if len(V) else np.zeros(3), 0.0; P.balls[e] = tuple(a), float(np.linalg.norm(V - a, axis=1).max()) if len(V) else b
    return P.balls[e]


class State:
    """the triangles as they stand in one pose: what (entry or -1 - number of a cover), pose, triangle"""
    def __init__(self, P, poses, away=(), world=None, show={}, near=None, only=None):
        """poses: {instance: number of its pose}; world: {entry: matrix} instead; show: what of the things that are not always there (Plan.states), else the first of them;
        near: (place, how far) only what is there, of what stands still; only: these entries"""
        self.poses = poses; self.lit = bool(world); own = {}; tiles = P.tiles(); firm = P.opaque(); got = []
        for n, o in enumerate(P.over): own.setdefault(o[0][0], []).append((n, o)) if firm[o[0][0]] else None
        for e, (i, q) in enumerate(P.E):
            if only is not None and e not in only: continue
            if i in away or any(show.get(c, P.first[c]) not in s for c, s in P.states[e].items()): continue
            if near and i not in P.anims and not (world and e in world):
                b = ball(P, e)
                if math.dist(b[0], near[0]) > near[1] + b[1]: continue
            p = poses.get(i, 0); mine = own.get(e, []); cut = tiles.get(e); L = P.lift(e, p); high = []      # high: the lifts of its covers here, None: not above its triangle in its own pose: it is not emitted either (Plan.covers)
            for _n, (A, B, u, _G) in mine:
                j = P.E[B[0]][0]; high.append(None if u <= P.lift(e, A[1] if i in P.anims else 0)[A[2], A[3]] else u if (i not in P.anims or i == j or p == A[1]) and (j not in P.anims or i in P.anims or poses.get(j, 0) == B[1]) else P.idle(e, int(L[A[2], A[3]])))
            on_ = cut and [P.over[n][2] for Q in cut.values() for n, _g in Q if n is not None]; old = None if world else P.blocks.get((e, p))      # the same as in an earlier picture: most of it is
            if old and (old[0] is L or np.array_equal(old[0], L)) and (old[1] is cut or old[1] == cut) and old[2] == (high, on_) and len(old[3]) == len(mine) and all(a[0] == b[0] and a[1] is b[1] for a, b in zip(old[3], mine)):
                old[0] = L; old[1] = cut
                if old[4]: got.append(old[4])
                continue
            m = world[e] if world and e in world else P.matrix(i, P.sit[i][p]) if i in P.anims else P.insts[i]['m']
            z = None if m is None else self.block(P, e, i, q, p, m, L, mine, high, cut, firm[e], bool(world))
            if not world:
                P.room += (len(z[0]) if z else 0) - (len(old[4][0]) if old and old[4] else 0)
                if P.room > ROOM: P.blocks.clear(); P.room = len(z[0]) if z else 0
                P.blocks[e, p] = [L, cut, (high, on_), mine, z]
            if z: got.append(z)
        self.T, self.F, self.N, self.ent, self.tri, self.pose, self.up, self.one, self.of, self.clear, self.extra = (np.ascontiguousarray(np.concatenate(x)) for x in zip(*got)) if got else (np.zeros(n, t) for n, t in (((0, 3, 3), 'f4'), ((0, 3, 3), 'f4'), ((0, 3), 'f8'), (0, 'i4'), (0, 'i4'), (0, 'i4'), ((0, 2), 'u1'), (0, 'u1'), (0, 'i4'), (0, 'u1'), (0, 'u1')))      # nothing of it is there in this case

    @staticmethod
    def block(P, e, i, q, p, m, L, mine, high, cut, firm, world):
        """the triangles of one entry as they stand: its covers, its pieces, the rest"""
        T, F, ent, tri, up, one = [], [], [], [], [], []            # F: the whole triangle of what is a piece of one
        if i in P.anims or world: t = P.world(q, m)
        else: t = P.stood.get(e); t = P.stood.setdefault(e, P.world(q, m)) if t is None else t      # what stands still is worked out once
        for (n, (A, _B, _u, G)), k in zip(mine, high):
            for g in G if k is not None else ():
                w = np.array([w for _p, w in g]); v = (w @ t[A[2]].astype('f8')).astype('f4')
                for h in range(1, len(v) - 1): T.append(v[[0, h, h + 1]][None]); F.append(T[-1]); ent.append([-1 - n]); tri.append([A[2]]); up.append([[k, k]]); one.append([1 + A[3]])
        k = np.zeros(len(t), 'i4'); there = np.ones(len(t), bool)
        for (u, s), Q in (cut or {}).items():                       # its pieces instead of the triangle; the other side stays
            there[u] = k[u] == 0; k[u] = 2 - s
            for n, g in Q:
                v = (np.array([w for _p, w in g]) @ t[u].astype('f8')).astype('f4'); x = int(L[u, s]) if n is None else P.over[n][2]
                for h in range(1, len(v) - 1): T.append(v[[0, h, h + 1]][None]); F.append(t[u][None]); ent.append([e if n is None else -1 - n]); tri.append([u]); up.append([[x, x]]); one.append([1 + s])
        T.append(t[there]); F.append(t[there]); ent.append(np.full(there.sum(), e)); tri.append(np.nonzero(there)[0]); up.append(L[there]); one.append(k[there])
        cat = lambda x, t: np.concatenate(x).astype(t); T, ent = cat(T, 'f4'), cat(ent, 'i4'); t = T.astype('f8'); N = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); n = len(T)
        return T, cat(F, 'f4'), N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None], ent, cat(tri, 'i4'), np.full(n, p, 'i4'), cat(up, 'u1'), cat(one, 'u1'), np.full(n, e, 'i4'), np.full(n, P.clear[e], 'u1'), ((ent < 0) & firm).astype('u1')

    def targets(self, ents):
        """the balls to look at, for the entries of one object"""
        V = self.T[np.isin(self.of, ents)].reshape(-1, 3)
        if not len(V) or not np.isfinite(V).all(): return []
        lo, hi = V.min(0).astype('f8'), V.max(0).astype('f8'); e = (hi - lo) / 2; r = float(np.linalg.norm(e)) * 1.05
        if r <= .01: return []
        if r <= 2.5: return [(*((lo + hi) / 2), max(r, .15))]
        k = [max(1, int(math.ceil(x / 1.6))) for x in e]
        while np.prod(k) > 12: k[int(np.argmax(k))] -= 1
        return [(*(lo + (np.array([a, b, c]) + .5) / k * (hi - lo)), min(float(np.linalg.norm(e / k)) * 1.05, 4.0)) for a in range(k[0]) for b in range(k[1]) for c in range(k[2])]

    def look(self, P, S, targets, turn, dist):
        """pictures of these -> HIT, one line for each two triangles in each picture. A target: middle, radius, and if only some pictures are asked for, a bit for each (seen_from(), and how far from its middle something was wrong)"""
        return self.done(self.start(P, S, targets, turn, dist))

    def start(self, P, S, targets, turn, dist):
        """has these pictures drawn -> what done() waits for"""
        if not len(targets): return []
        X = np.array([t[:4] for t in targets], 'f8'); W = np.array([seen_from(t) for t in targets], 'u8'); el = np.array(turn[1:], 'f8'); ds = np.array(dist, 'f8')

        def go(h):
            C, R, w = np.ascontiguousarray(X[h::THREADS, :3]), np.ascontiguousarray(X[h::THREADS, 3]), np.ascontiguousarray(W[h::THREADS])
            most = 200000; slot = SLOTS.get()                       # S has room for THREADS at a time
            try:
                while True:
                    out = np.empty(most, HIT); n = fastlib.lib.lsw_lift_pictures(S.h, len(self.T), _at(self.T), _at(self.N), _at(self.of), _at(self.clear), _at(self.one), _at(self.extra), _at(self.up), _at(C), _at(R), len(R), float(turn[0]), _at(el), _at(ds), len(ds), P.near, _at(w), _at(out), most, slot)
                    if n < most: out = out[:n].copy(); out['at'] = out['at'] * THREADS + h; return out
                    most *= 4
            finally: SLOTS.put(slot)
        return [POOL.submit(go, h) for h in range(min(THREADS, len(targets)))]

    @staticmethod
    def done(parts):
        for p in parts: p.exception()                               # all of them have ended, whatever one of them says
        return np.concatenate([p.result() for p in parts]) if parts else np.zeros(0, HIT)


POOL = ThreadPoolExecutor(THREADS); SLOTS = SimpleQueue()
for _h in range(THREADS): SLOTS.put(_h)


class Seen:
    """of a State only the triangles with something wrong: hundreds of them are kept at a time, and all of each is more than a computer has room for"""
    @classmethod
    def of_(cls, s, h):
        """-> it, and the hits with their numbers in it"""
        z = cls(); k, n = np.unique(np.concatenate([h['s'], h['r']]), return_inverse=True); n = n.ravel(); h = h.copy(); h['s'], h['r'] = n[:len(h)], n[len(h):]; z.lit = getattr(s, 'lit', False)
        for a in ('F', 'ent', 'tri', 'pose', 'up', 'of'):
            if hasattr(s, a): setattr(z, a, getattr(s, a)[k])      # the check's own has not all of them
        return z, h


ALL = (1 << 64) - 1


def seen_from(x):
    """the pictures to take of a target, a bit each, direction * 4 + number of the distance: from all 16 directions and all distances if it does not say"""
    return x[4] if len(x) > 4 else ALL


def extent(x):
    """how far from its middle something was wrong in the pictures of a target: near their edge that is more than its radius"""
    return max(x[3], x[5] if len(x) > 5 else max(3 * x[3], x[3] + 3))


def cost(tg):
    """what pictures of these cost, one target from all 16 directions and the three distances being 1"""
    return sum(1 if len(x) < 5 or x[4] == ALL else bin(x[4]).count('1') / 48 for x in tg)


def just(tg, h):
    """the targets that these hits were seen at, each with the pictures it was seen in only, and how far from its middle"""
    D = {}
    for a, d, p in zip(h['at'].tolist(), (h['dir'] * 4 + h['far']).tolist(), h['p'].tolist()): w, l = D.get(a, (0, 0.0)); D[a] = w | 1 << d, max(l, math.dist(p, tg[a][:3]))
    return sorted((*tg[a][:4], w, round(l + .1, 1)) for a, (w, l) in D.items())


def worst(bits):
    """{place: the most any picture of it shows}"""
    out = {}
    for b in bits: out[b[1]] = max(b[0], out.get(b[1], 0))
    return out


def more_than(now, most):
    n, m, _a = now; return n > most[0] or (n == most[0] and most[1] is not None and m > most[1])


def where(own):
    """a picture of one target, whatever the direction"""
    case, tg, turn = own; return repr((case[:3], case[4:], tg[0][:4], turn))


def both(a, b):
    """pictures of one target, from the directions of a and of b"""
    return a[0], [(*a[1][0][:4], seen_from(a[1][0]) | seen_from(b[1][0]), max(extent(a[1][0]), extent(b[1][0])))], a[2]


def without(V, own):
    """pictures without those of own, a picture of one target"""
    out = []; k = where(own); m = seen_from(own[1][0])
    for case, tg, turn in V:
        L = [x if where((case, [x], turn)) != k else (*x[:4], seen_from(x) & ~m, extent(x)) for x in tg]; L = [x for x in L if seen_from(x)]
        if L: out.append((case, L, turn))
    return out


def on(p, T):
    """points beside triangles -> the weights of the corners there"""
    p, T = p.astype('f8'), T.astype('f8'); a, b, c = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0], p - T[:, 0]; aa, ab, bb, ac, bc = ((x * y).sum(1) for x, y in ((a, a), (a, b), (b, b), (a, c), (b, c)))
    d = np.maximum(aa * bb - ab * ab, 1e-18); v, w = (bb * ac - ab * bc) / d, (aa * bc - ab * ac) / d; return np.stack([1 - v - w, v, w], 1)


class Lab:
    thin = THIN

    def __init__(self, P, say=None):
        self.P = P; P.balls = {}; P.stood = {}; P.blocks = {}; P.room = 0; self.shots = 0; self.vain = set(); self.often = {}; self.end = False; self.say = say or (lambda *a: None); self.S = lifts.Scene(P.T0, P.T0own, P.clear[P.T0own], P.T0own, P.floor)
        self.dist = DIST + ((P.views[0][0],) if P.views[0][0] > 10 else ()); self.turns = 2      # clean looks it takes: two, or more where an object has more poses than two looks show

    def pictures(self, jobs):
        """(state, targets, turn, case) .. -> each with its hits, in this order; the next ones are drawn meanwhile"""
        jobs = iter(jobs); wait = deque(); n = 0
        try:
            while True:
                while n < 2 * THREADS:
                    job = next(jobs, None)
                    if job is None: n = 1 << 30; break
                    parts = job[0].start(self.P, self.S, job[1], job[2], self.dist); wait.append((job, parts)); n += len(parts)
                if not wait: return
                job, parts = wait.popleft(); n -= len(parts); yield (*job, State.done(parts))
        finally:                                                    # no more are asked for: S may be freed next
            for _job, parts in wait:
                for p in parts: p.cancel() or p.exception()

    def take(self, jobs, most=None):
        """pictures() -> [(what was seen of the state, hits, targets, turn, case)], those with hits; most: worse than that (over()), and no more are looked at"""
        out = []; now = 0, 0, 0
        for s, tg, turn, case, h in self.pictures(jobs):
            self.shots += cost(tg); self.looked += len(tg)
            if not len(h): continue
            out.append((*Seen.of_(s, h), tg, turn, case))
            if most is not None:
                now = tuple(a + b for a, b in zip(now, self.wrong(out[-1:])))
                if more_than(now, most): break
        return out

    def cases(self, seed):
        """[(poses, away, matrices, entries to look at)]: the scene at rest; each moving object in some of its poses; a light's partner in its place"""
        P = self.P; needs = [tuple(sorted((c, P.first[c] if P.first[c] in s else s[0]) for c, s in z.items())) for z in P.states]; still = [L for i, L in P.of.items() if i not in P.anims]; out = [({}, (), None, still + [P.of[i] for i in P.anims])]
        for i in sorted(P.anims):
            ns = [n for n, t in P.sit[i].items() if n and P.matrix(i, t) is not None]; self.turns = max(self.turns, -(-len(ns) // POSES)); long = {n for a, b, n in P.when[i] if b - a >= lifts.STAY}; ns.sort(key=lambda n: n not in long)
            if len(ns) > POSES: k = seed * POSES % len(ns); ns = (ns[k:] + ns[:k])[:POSES]
            show = dict(needs[P.of[i][0]])
            for j in P.mates[i]:                                    # with those next to it that can be there then
                if all(show.get(c, k) == k for c, k in needs[P.of[j][0]]): show.update(needs[P.of[j][0]])
            for n in ns:
                t = P.sit[i][n]; out.append(({i: n, **{j: P.number(j, t) for j in P.mates[i]}}, (), None, [P.of[i]], show))
        for p, ls in P.lights: out += [({}, (l,), {e: P.insts[l]['m'] for e in P.of[p]}, [P.of[p]]) for l in ls if p in P.of and l in P.of]
        later = {}
        for e, z in enumerate(needs):
            if any(k != P.first[c] for c, k in z): later.setdefault(z, []).append(e)
        out += [({}, (), None, [L], dict(z)) for z, L in later.items()]
        last = {c: max(s[-1] for z in P.states for d, s in z.items() if d == c) for c in P.first}      # and all as it is in the end
        if len(later) > 1: out.append(({}, (), None, [L for L in later.values()], last))
        return out

    def reach(self, tg):
        """as far as pictures of these balls show anything"""
        X = np.array([x[:4] for x in tg], 'f8'); c = X[:, :3].mean(0); return tuple(c), float((np.linalg.norm(X[:, :3] - c, axis=1) + 2 * X[:, 3]).max()) + max(self.dist) + 6

    def round(self, seed, only=None, turn=None):
        """pictures in direction LOOKS[seed] (or turn) of all, or of what was wrong before (only: [(case, targets, turn)]) -> [(state, hits, targets, turn, case)]"""
        self.looked = 0; return self.take(self.looks(seed, only, turn))

    def looks(self, seed, only, turn):
        last = s = whole = None
        for case, tg, turn in only if only is not None else [(c, None, turn or LOOKS[seed % len(LOOKS)]) for c in self.cases(seed)]:
            if tg is not None and len(tg) < 4: s, last = State(self.P, *case[:3], *case[4:] or ({},), near=self.reach(tg)), None      # a place or two: what is around it is enough
            elif case is not last:
                near = whole = None
                if tg is None and case[0]:                          # something moves: what is around it is enough. Where that is
                    a = State(self.P, *case[:3], *case[4:] or ({},), only={e for L in case[3] for e in L}); whole = [x for L in case[3] for x in a.targets(L)]; near = self.reach(whole) if whole else None
                s = State(self.P, *case[:3], *case[4:] or ({},), near=near); last = case
            if tg is None: whole = tg = whole or [x for L in case[3] for x in s.targets(L)]
            yield s, tg, turn, case

    def kind(self, s, j):
        """the two parts of these hits, whichever is in front and at whatever object"""
        return tuple(sorted(self.P.E[int(s.of[j[0][c]])][1] for c in ('s', 'r')))

    def kin(self, over):
        """places of bits() -> the same places in the poses next to it, and at objects that stand to each other in the same way: [(case, [target], turn)]"""
        P, out, had = self.P, [], set(); M = lambda i: np.array(P.insts[i]['m'], 'f8').reshape(4, 4); like = {}; turned = {}
        for i, q in P.E: like.setdefault(q, []).append(i)

        def back(i):
            """its matrix the other way round, None: it is flat"""
            if i not in turned:
                m = M(i); turned[i] = np.linalg.inv(m) if np.isfinite(m).all() and abs(np.linalg.det(m[:3, :3])) > 1e-9 else None
            return turned[i]

        def moved(own, a, b, case):
            """the picture of own where what a (matrix) shows is at b"""
            x, turn = own[1][0], own[2]
            if abs(np.linalg.det(a[:3, :3])) < 1e-9: return
            D = np.linalg.inv(a) @ b; k = int(math.log2(seen_from(x))) // 4; e, az = (math.radians(v) for v in (turn[1 + k % 2], k // 2 * 45 + turn[0]))
            d = np.array([math.cos(e) * math.cos(az), math.sin(e), math.cos(e) * math.sin(az)]) @ D[:3, :3]; l = np.linalg.norm(d); c = np.array([*x[:3], 1.0]) @ D
            if not np.isfinite(D).all() or abs(l - 1) > .05: return
            e = round(math.degrees(math.asin(max(-1.0, min(1.0, d[1] / l)))), 1)
            if not 1 <= e <= 66: return                              # nothing else looks from there (directions())
            t = (round((math.degrees(math.atan2(d[2], d[0])) - k // 2 * 45) % 360, 1), *((e, turn[2]) if k % 2 == 0 else (turn[1], e))); y = (*(round(float(v), 2) for v in c[:3]), *x[3:]); n = repr((case[:3], case[4:], y, t))
            if n not in had: had.add(n); out.append((case, [y], t))
        for _x, _p, s, j, own, _o in over:
            case = own[0]; ea, eb = (int(s.of[j[0][c]]) for c in ('s', 'r')); (a, qa), (b, qb) = P.E[ea], P.E[eb]
            if case[2]: continue                                    # a light's partner stands where the light is
            for i in {a, b}:
                p = case[0].get(i, 0)
                if i not in P.anims or not p: continue
                ns = [n for n, t in P.sit[i].items() if n and n != p and P.matrix(i, t) is not None]; ns.sort(key=lambda n: (abs(n - p), n)); at = P.matrix(i, P.sit[i][p])
                for n in ns[:KIN] if at is not None else ():
                    t = P.sit[i][n]; moved(own, np.array(at, 'f8'), np.array(P.matrix(i, t), 'f8'), ({i: n, **{m: P.number(m, t) for m in P.mates[i]}}, (), None, [P.of[i]], *case[4:]))
            if case[0]: continue
            if back(a) is None: continue
            rel = M(b) @ back(a); n = 0; there = np.array([M(l) for l in like[qb]])
            for i in like[qa]:
                if i == a or n >= KIN or back(i) is None: continue
                if a == b or np.nanmin(np.abs(there @ back(i) - rel).max((1, 2))) < .02: moved(own, M(a), M(i), case); n += 1
        return out

    def places(self, back):
        """what spots() found in self.found, to be looked at again: [(case, targets, turn)], from the directions it was seen from"""
        return [(self.found[n][4], just(self.found[n][2], h), self.found[n][3]) for n, h in back]

    def all_poses(self, turn):
        """pictures of all from one direction, what moves in every pose it has, not POSES of them as in one round()"""
        out = self.round(0, turn=turn); n = max([1] + [-(-len(P_) // POSES) for P_ in self.P.sit.values()])
        for k in range(1, n): out += self.round(k, [(c, None, turn) for c in self.cases(k) if c[0]])
        return out

    def spots(self, found):
        """the wrong places between two surfaces, each as large as in the picture that shows most of it -> {(entry, entry, moving): (area, state number, target, distance, gap)}; what goes back"""
        P, best, back = self.P, {}, []; self.lines = {}
        for n, (s, h, tg, _turn, _case) in enumerate(found):
            a, b = s.of[h['s']].astype('i8'), s.of[h['r']].astype('i8'); view = h['at'].astype('i8') * 16 + h['dir']; key = (view << 40) + (np.round(h['d'] * 100).astype('i8') << 26); E = len(P.E)
            _u, g = np.unique(np.stack([key, a * E + b], 1), axis=0, return_inverse=True); g = g.ravel(); far = np.minimum(1, (10 / np.bincount(g, h['d']) * np.bincount(g)) ** 2); area, thick = (np.bincount(g, h[c]) * far for c in ('area', 'thick')); first = np.unique(g, return_index=True)[1]
            for x, l, y in zip(thick.tolist(), (area - thick).tolist(), first.tolist()):
                k = int(a[y]), int(b[y])
                if (x, l) > best.get(k, ((-1, 0),))[0]: best[k] = (x, l), n, int(h['at'][y]), float(h['d'][y]), float(h['gap'][y]), int(h['dir'][y])
                self.lines[k] = max(l, self.lines.get(k, 0))
            keep = (thick[g] > LOOK) | (area[g] > SPOT)
            if keep.any(): back.append((n, h[keep]))
        return best, back

    def rows(self, found, back, boost):
        """what was seen, as pairs for Plan.feed()"""
        P = self.P; L, X, R, V = [], [], [], []
        whole = lambda s, z: np.array([P.face(*P.over[-1 - e][0][:3]) if e < 0 else t for e, t in zip(s.ent[z].tolist(), s.F[z])], 'f8').reshape(-1, 3, 3)      # of a cover the triangle it is a bit of
        for n, h in back:
            s = found[n][0]; world = found[n][4][2]; lit = np.array(sorted(world), 'i4') if world else np.zeros(0, 'i4'); col = np.clip(1 - h['need'], 0, len(P.bands[0]) - 1); r, z = h['r'], h['s']
            pr, pz = s.pose[r], s.pose[z]; k = P.alone(s.of[r], pr, s.of[z], pz); no = np.isin(s.of[r], lit) | np.isin(s.of[z], lit)      # a light's partner in its place: no covers for that
            L.append(np.stack([s.of[r], np.where(k, 0, pr), s.tri[r], h['sr'], s.ent[z], np.where(k, 0, pz), s.tri[z], h['ss'], col, no], 1).astype('i8')); X.append((h['thick'] + (h['area'] - h['thick']) / 4) * np.minimum(1, (10 / h['d']) ** 2)); R.append(np.concatenate([on(h['p'], s.F[r]), on(h['p'], whole(s, z))], 1)); V.append(np.stack([np.full(len(h), n), h['at'], h['dir'], np.round(h['d'] * 100)], 1).astype('i8'))
        A, w, R = np.concatenate(L), np.concatenate(X), np.concatenate(R); v = np.unique(np.concatenate([A, np.concatenate(V)], 1), axis=0, return_inverse=True)[1].ravel(); one = w; w = np.bincount(v, w)[v]      # all of it in one picture: a line comes in many bits
        order = np.lexsort((-one, -w)); A, w, R = A[order], w[order], R[order]; U, first, g = np.unique(A, axis=0, return_index=True, return_inverse=True); m = np.zeros(len(U)); np.maximum.at(m, g.ravel(), w); m *= boost
        W = np.zeros((len(U), lifts.BANDS), 'f4'); W[np.arange(len(U)), U[:, 8]] = m; R = R[first]; covers = {}; more = []; seen = {}; over = {(a, b) for a, b, _u, _g in P.over}; k = np.ones(len(U), bool)
        for x, u in enumerate(U.tolist()):                          # what has to do with covers. The right one is never one itself: where it has one, that is not far enough in front, or not there
            a, b = tuple(u[:4]), tuple(u[4:8]); p, q = tuple(R[x, :3].tolist()), tuple(R[x, 3:].tolist())
            if u[4] < 0: k[x] = False; c = P.over[-1 - u[4]][:2]; covers.setdefault(c, []).append((False, ('t',) + a, W[x], q)); more.append((*a, *c[0], x))
            else: seen.setdefault((a, b), []).append(p)
            if (a, b) in over: k[x] = False; covers.setdefault((a, b), []).append((True, ('t',) + b, W[x], p))
        u, w = U[k], W[k]; no = u[:, 9] > 0
        if more: x = np.array(more, 'i8'); u = np.concatenate([u, np.concatenate([x[:, :8], np.zeros((len(x), 2), 'i8')], 1)]); w = np.concatenate([w, W[x[:, 8]]]); no = np.concatenate([no, np.zeros(len(x), bool)])      # over the cover: over what it is a cover of
        return dict(na=np.where(no, -1, u[:, 0]), ka_=u[:, 0], kb_=u[:, 4], pa=u[:, 1], ua=u[:, 2], sa=u[:, 3], nb=np.where(no, -1, u[:, 4]), pb=u[:, 5], ub=u[:, 6], sb=u[:, 7], W=w), covers, seen

    def count(self, best):
        """-> places, small places, their area, lines"""
        a = [x[0][0] for x in best.values()]; return sum(x > SPOT for x in a), sum(x > SPOT / 2.5 for x in a), sum(x for x in a if x > SPOT / 2.5), sum(x > LINE for x in self.lines.values())

    def run(self, passes=50, inner=6, go=None, keep=None, also=(), least=0):
        """looks, puts right, looks from elsewhere, .. until enough looks in a row show no spot and no line -> (spots, small ones, their area, lines, clean looks in a row at the end, or 0: not finished)
        of the state P is left in: the worst that any look at that state showed, the short looks between two passes too (bad);
        go: what an earlier run gave to keep() after a pass, to go on from; also: directions to take in before the next mending"""
        P, t0 = self.P, time.time(); top = None; same = False; seen = []; clean = 0; bad = None; took = self.shots = 0; order = lambda c: (c[0], c[3], c[2]); stuck = 0; last = None; first = 0; was_clean = False
        also = list(also)
        if go: first = go['seed'] + 1; seen = go['seen'] if go.get('far') else [(c, [(*x[:4], sum(15 << 4 * k for k in range(16) if x[4] >> k & 1), *x[5:]) if len(x) > 4 else x for x in tg], t) for c, tg, t in go['seen']]; bad, self.turns, was_clean = go['bad'], go['turns'], go['clean']; self.often = dict(go.get('often', {})); self.restore(go)      # what is known to be wrong stays so
        if go and seen:                                             # a state taken up again: its known places first, another version may draw them otherwise. Where they do not say which pictures (an older version), only what still shows something is kept, as it is seen: all of each would be drawn for every change
            split = lambda f: [(c, L, t) for c, tg, t in seen for L in [[x for x in tg if f(x)]] if L]; self.found = self.views(seen); c = self.count(self.spots(self.found)[0]); bad = max(bad or c, c, key=order) if c[0] or c[3] else bad
            old = split(lambda x: len(x) < 5)
            if old: self.found = self.views(old); seen = split(lambda x: len(x) > 4) + self.places(self.spots(self.found)[1])
        note = lambda: keep and keep(dict(far=1, seed=seed, seen=seen, bad=bad, turns=self.turns, clean=was_clean, end=self.end, often=dict(self.often), state=self.keep(), hot=self.P.hot.copy()))
        for seed in range(first, first + passes + 1):
            if seed == len(LOOKS): self.say('   all %d directions are used: from here on they come a second time, and a clean look says less' % seed)
            self.thin = (THIN if seed - first < LATE[0] else LATE[1]) / GUARD      # the same size whatever GUARD is; counted from where it was taken up: what could not be helped then is tried again first
            self.found = self.round(seed); self.best, back = self.spots(self.found); c = self.count(self.best); self.say('pass %d: %d spots, %d small, %.4f, %d lines  (%d looked at, %.0f s)' % (seed, *c, self.looked, time.time() - t0))
            clean = 0 if c[0] or c[3] or bad else clean + 1; self.turns = max(self.turns, least, 3 + bool(was_clean and not clean), min(8, 12000 // max(self.looked, 1))); was_clean = bool(clean)      # it can look clean by luck
            if bad: c = max(c, bad, key=order)
            if same: now = max(now[0], c, key=order), now[1]          # nothing was changed since the last look: the worse of the two counts
            else: top = min(now, top or now, key=lambda s: order(s[0])) if seed > first else None; now = c, self.keep()      # top: the best of the states before this one
            if clean >= self.turns and not also: self.end = True; note(); self.S.free(); return (*now[0], clean)    # as it is now, not as it was earlier: this is what was seen clean
            same = not bad and not (also and seed) and (not back or c[1] + c[3] == 0 or (c[0] + c[3] == 0 and seed >= SMALL))      # what is left is too small to count (small ones are worked on in the first half only): nothing is changed, so that the next look is one more at the same
            if seed == first + passes or stuck > 3: break
            if same: continue
            for t in also if seed else ():
                more = self.all_poses(t); self.found += [more[n] for n, _h in self.spots(more)[1]]; self.best, back = self.spots(self.found); now = max(now[0], self.count(self.best), key=order), now[1]
            also = [] if seed else also; t1 = self.shots
            for j in range(MOST if seed else 0):                    # not the first time: then most of it is wrong from everywhere
                if j >= AHEAD and self.shots - t1 > took / 3: break      # as long as looking costs little against mending: counted in pictures, so that it is the same every time
                k = seed * MOST + j; more = self.round(len(TURNS) + k, turn=MORE[k % len(MORE)]); more = [more[n] for n, _h in self.spots(more)[1]]
                self.found += more; self.best, back = self.spots(self.found); now = max(now[0], self.count(self.best), key=order), now[1]
            if seed:                                                # the same place at the next object like this one, and a little later: not left to chance
                over = [b for b in self.bits(self.found, SPOT) if b[5]]
                for k in {self.kind(s, j) for _x, _p, s, j, _o, _b in over}: self.often[k] = self.often.get(k, 0) + 1
                more = self.views(self.kin(over)); more = [more[n] for n, _h in self.spots(more)[1]]
                self.found += more; self.best, back = self.spots(self.found); now = max(now[0], self.count(self.best), key=order), now[1]
            if seed:                                               # few are left: one after the other, and nothing that is right is given up for it
                seen += self.places(back); self.done = {}; self.note(seen)
                if bad: self.found = self.views(seen)
                clean = 0; self.seen = seen; t1 = self.shots
                had = {}
                for go in range(4):                                # what was put right is looked at again as it was seen
                    left = self.mend(seed, LOOKS[max(0, seed - 2):seed + 1] + AROUND, SPOT * MARGIN if seed >= SMALL else SPOT / 2.5); self.found = self.views(seen); self.remember(self.found); self.best, back = self.spots(self.found); c = self.count(self.best); bad = c if c[0] or c[3] else None
                    if not bad or self.done == had: break          # nothing helps any more
                    had = dict(self.done)
                took = self.shots - t1; self.say('   %d: %d spots, %d small, %.4f, %d lines  (%d looked at, %.0f s)  %d as they were; %s' % (seed, *c, self.looked, time.time() - t0, left, self.done)); n = self.wrong(self.found)[0]; stuck = stuck + 1 if bad and last and n >= last else 0; last = n      # it gets no better
                note(); continue
            seen += self.places(back)
            good, worse, still, clean = None, False, 0, 0             # something is changed: looks at the state before do not count
            for k in range(inner):
                b = 10.0 * 1.3 ** k; P.feed(*self.rows(self.found, back, b), b / 10)
                if worse: self.back(good[1])                         # on from the best state, with what this one taught
                P.solve(6, wide=k == 0)                              # the first time all of it, then only around what was wrong
                self.found = self.round(seed, [(q, [x[:4] for x in tg], t) for q, tg, t in seen]); self.best, back = self.spots(self.found); c = self.count(self.best)
                self.say('   %d.%d: %d spots, %d small, %.4f, %d lines  (%d looked at, %.0f s)  %s' % (seed, k, *c, self.looked, time.time() - t0, P.hist[-1]))
                worse = good is not None and (c[0], c[3], c[2]) > good[0]
                still = 0 if good is None or (c[0], c[3], c[2]) < good[0] else still + 1
                if not worse: good = (c[0], c[3], c[2]), self.keep(), c, self.places(back)
                if not back or c[1] + c[3] == 0 or (good[0][:2] == (0, 0) and still > 1): break      # small ones may be left when they do not get fewer
            self.back(good[1]); bad = good[2] if good[0][:2] != (0, 0) else None; seen += good[3]      # and what is wrong there now, maybe from other directions than before
            note()
        self.S.free(); c, z = min(now, top or now, key=lambda s: order(s[0])); self.back(z); return (*c, 0)

    # ---- one place after the other: small changes, kept only where pictures from many directions show less wrong than before
    def wrong(self, found):
        """-> how many surfaces show through too much, over all pictures; how many more than MARGIN allows; how much shows in all"""
        n, m, area = 0, 0, 0.0
        for s, h, _tg, _turn, _case in found:
            k = np.stack([h['at'], h['dir'], np.round(h['d'] * 100), s.of[h['s']], s.of[h['r']]], 1).astype('i8'); g = np.unique(k, axis=0, return_inverse=True)[1].ravel(); far = np.minimum(1, (10 / np.bincount(g, h['d']) * np.bincount(g)) ** 2)
            a, t = (np.bincount(g, h[c]) * far for c in ('area', 'thick')); n += int(((t > SPOT) | (a - t > LINE)).sum()); m += int(((t > SPOT * MARGIN) | (a - t > LINE * self.thin)).sum()); area += float((t + (a - t) / 4).sum())
        return n, m, round(area, 5)

    def shows(self, found, pair):
        """how much of these two parts shows in these pictures, whichever is in front, as wrong() weighs it"""
        t = 0.0
        for s, h, _tg, _turn, _case in found: h = h[np.isin(s.of[h['s']], pair) & np.isin(s.of[h['r']], pair)]; t += float(((h['thick'] + (h['area'] - h['thick']) / 4) * np.minimum(1, (10 / np.maximum(h['d'], 1e-6)) ** 2)).sum())
        return t

    def over(self, found, most):
        """is it worse than `most` (what wrong() gave before; its second number None: that does not matter)?"""
        return more_than(self.wrong(found), most)

    def bits(self, found, least):
        """every picture of a pair of parts here: how much of what is allowed it shows, what it is, the hits, the picture -> [(x, place, state, hits, (case, [target], turn))]"""
        for s, h, tg, turning, case in found:
            view = np.stack([h['at'], h['dir'], np.round(h['d'] * 100), s.of[h['s']], s.of[h['r']]], 1).astype('i8'); g = np.unique(view, axis=0, return_inverse=True)[1].ravel(); far = np.minimum(1, (10 / np.bincount(g, h['d']) * np.bincount(g)) ** 2); a, t = (np.bincount(g, h[c]) * far for c in ('area', 'thick')); x = np.maximum(t / least, (a - t) / (LINE * self.thin))
            for k in np.nonzero((x > 1) | (t > SPOT) | (a - t > LINE))[0].tolist():
                j = h[g == k]; q = just(tg, j)[0]; yield float(x[k]), repr((case[:3], case[4:], q[:4], turning, int(s.of[j[0]['s']]), int(s.of[j[0]['r']]))), s, j, (case, [q], turning), bool(t[k] > SPOT or a[k] - t[k] > LINE)

    def note(self, seen):
        """what is known already, each picture with how far out"""
        self.noted = {}; self.traded = {}; self.chained = {}
        for c, tg, t in seen:
            for x in tg:
                for d in range(64):
                    if seen_from(x) >> d & 1: k = repr((c[:3], c[4:], [(*x[:4], 1 << d)], t)); self.noted[k] = max(extent(x), self.noted.get(k, 0))

    def remember(self, found):
        """what is over the limit in these pictures is looked at again at the end, each picture once"""
        for _x, _p, _s, _j, (case, tg, turn), over in self.bits(found, SPOT):
            key = repr((case[:3], case[4:], [tg[0][:5]], turn))
            if over and self.noted.get(key, 0) < extent(tg[0]): self.noted[key] = extent(tg[0]); self.seen.append((case, tg, turn))      # or again, farther out than before

    def box(self, g):
        V = np.array([p for p, *_w in g], 'f8'); return tuple(V.min(0).tolist()), tuple(V.max(0).tolist())

    def about(self, seed, T, turns, zone=None, most=None, case=None):
        """pictures of the triangles T {(entry, triangle)} from these directions, in every pose that shows them, or of the boxes `zone` only, or only in these cases -> what round() gives;
        most: worse than that (over()), and the rest is not looked at any more"""
        E = {e for e, _u in T}
        if zone:
            Z = list(zone); lo, hi = np.min([a for a, _b in Z], 0), np.max([b for _a, b in Z], 0)
            if np.linalg.norm(hi - lo) < 4: Z = [(lo, hi)]
            tg = set()
            for a, b in Z:
                a, b = np.array(a), np.array(b); n = np.maximum(1, np.ceil((b - a) / 2.5)).astype(int); d = (b - a) / n; tg |= {(*(np.round(a + (np.array(q) + .5) * d, 1)).tolist(), round(min(max(float(np.linalg.norm(d)) / 2 * 1.05, .3), 4.0) + .05, 1)) for q in np.ndindex(*n)}
            V = [(q_, sorted(tg), t) for q_ in (case[:1] + case[1:] * bool(case[0][0]) if case else self.cases(seed)) if case or any(e in E for L in q_[3] for e in L) for t in turns]; return self.views(V, most)

        def jobs():
            for case in self.cases(seed):
                L = E & {e for L in case[3] for e in L}
                if not L: continue
                c = [ball(self.P, e) for e in L if self.P.E[e][0] not in self.P.anims]; m = np.mean([x[0] for x in c], 0) if c else None
                s = State(self.P, *case[:3], *case[4:] or ({},), near=(tuple(m), max(math.dist(m, x[0]) + x[1] for x in c) + max(self.dist) + 14) if len(c) == len(L) and not case[2] else None)      # a light's partner stands elsewhere than it rests: then all is there
                k = np.isin(s.of, list(L)); k[k] = [(e, u) in T for e, u in zip(s.of[k].tolist(), s.tri[k].tolist())]; V = s.T[k].reshape(-1, 3).astype('f8')
                if not len(V): continue
                lo, hi = V.min(0), V.max(0); n = np.maximum(1, np.ceil((hi - lo) / 2.5)).astype(int); tg = []
                c = s.T[k].mean(1); cell = np.minimum(((c - lo) / np.maximum(hi - lo, 1e-9) * n).astype(int), n - 1)
                for q in np.unique(cell, axis=0):
                    W = s.T[k][(cell == q).all(1)].reshape(-1, 3).astype('f8'); a, b = W.min(0), W.max(0); tg.append((*((a + b) / 2), min(max(float(np.linalg.norm(b - a)) / 2 * 1.05, .3), 4.0)))
                for t in turns: yield s, tg, t, case
        n = self.looked; out = self.take(jobs(), most); self.looked = n; return out

    def views(self, V, most=None):
        """these pictures again: [(case, targets, turn)], each case set up once, with what is around; most: as in about()"""
        by = {}; self.looked = 0
        for case, tg, turn in V: by.setdefault(repr(case[:3]) + repr(case[4:]), (case, {}))[1].setdefault(turn, []).extend(tg)

        def jobs():
            for case, D in by.values():
                s = State(self.P, *case[:3], *case[4:] or ({},), near=self.reach([x for tg in D.values() for x in tg]))
                for turn, tg in D.items():
                    for k in range(0, len(tg), 24): yield s, tg[k:k + 24], turn, case
        return self.take(jobs(), most)

    def known(self, at, T, zone=None, case=None):
        """where something was wrong once, of all that the triangles T touch as they stand in the case `at`, or the boxes `zone`, or only in the cases for which case() says so: pictures no change may make worse"""
        if zone: V = np.array(zone, 'f8')
        else: s = State(self.P, *at[:3], *at[4:] or ({},), only={e for e, _u in T}); V = s.T[np.isin(s.of.astype('i8') * 1000003 + s.tri, [e * 1000003 + u for e, u in T])].astype('f8')
        if not len(V): return []
        lo, hi = V.min(1), V.max(1); out = []; had = {}
        for q_, tg, turn in self.seen:
            L = []; key = repr(q_[:3]) + repr(q_[4:])
            if case and not case(q_): continue
            for x in tg:
                c = np.array(x[:3]); d = np.linalg.norm(np.maximum(np.maximum(lo - c, c - hi), 0), axis=1)
                k = key, turn, *x[:4]; w = seen_from(x) & ~had.get(k, 0)      # each picture once, however often it was noted
                if w and (d < extent(x)).any(): had[k] = had.get(k, 0) | w; L.append((*x[:4], w, extent(x)))
            if L: out.append((q_, L, turn))
        return out

    def active(self, o, case):
        """is a cover (A, B) there in this case? As State has it"""
        P, (A, B) = self.P, o; i, j = P.E[A[0]][0], P.E[B[0]][0]; return (i not in P.anims or i == j or case[0].get(i, 0) == A[1]) and (j not in P.anims or i in P.anims or case[0].get(j, 0) == B[1])

    def lifted(self, e, p, u, side, up):
        """triangle u of entry e has the lift `up` on that side from now on"""
        P = self.P; k = int(P.key[e])
        if (P.key == k).sum() > 1: P.split(np.array([e])); k = int(P.key[e])
        if not P.opaque()[e] and P.over: P.over = list(P.over)      # tiles() goes by what is higher than the part itself
        P.forget(e); P.hot[k] = True; P.n[(k * P.np_ + (p if P.apart[k * P.np_ + p] else 0)) * P.C + 3 + 2 * u + side] = int(up)

    def ways(self, s, h, own=None):
        """what might put right the hits h (of one pair of parts, in the state s), what reaches least far first -> [(name, f(): does it, the boxes it reaches; 'new': of the covers it adds)], and the triangles these touch"""
        P = self.P; R, Q, both = {}, {}, {}; w = h['thick'] + (h['area'] - h['thick']) / 4
        for j, x in zip(h, w.tolist()):                              # R: what is to be in front, Q: what is in front: how high it is, how high it may be or has to be
            r, z, a, b = int(j['r']), int(j['s']), int(j['sr']), int(j['ss']); ur, uz, need = int(s.up[r, a]), int(s.up[z, b]), int(j['need'])
            kr = ('c', -1 - int(s.ent[r])) if s.ent[r] < 0 else ('t', int(s.ent[r]), int(s.pose[r]), int(s.tri[r]), a); kz = ('c', -1 - int(s.ent[z])) if s.ent[z] < 0 else ('t', int(s.ent[z]), int(s.pose[z]), int(s.tri[z]), b)
            R[kr] = max(R.get(kr, (0, ur))[0], uz + need), ur; Q[kz] = min(Q.get(kz, (99, uz))[0], ur - need), uz
            o = P.over[kz[1]][0] if kz[0] == 'c' else kz[1:]; er, pr, pz = int(s.of[r]), int(s.pose[r]), int(s.pose[z])
            if P.alone(np.array([er]), np.array([pr]), np.array([o[0]]), np.array([pz]))[0]: pr = pz = 0      # one object by itself: as it rests
            both.setdefault(((er, pr, int(s.tri[r]), a), (int(o[0]), pz, int(o[2]), int(o[3]))), []).append((on(j['p'][None], s.F[r][None])[0].tolist(), uz + max(need, 1), r))
        touched = {(int(s.of[x]), int(s.tri[x])) for c in ('r', 's') for x in h[c]}

        def put(D):
            over = None
            for k, up in D.items():
                if k[0] == 't': self.lifted(*k[1:], up)
                else:
                    over = over or list(P.over); A, B, _u, G = over[k[1]]; over[k[1]] = A, B, up, G
            if over: P.over = over
        clip = lambda x, hi: max(0, min(hi, x)); top = lambda k: lifts.CAP + 1 if k[0] == 'c' else lifts.CAP
        up_, down = {k: clip(v, top(k)) for k, (v, _o) in R.items()}, {k: clip(v, top(k)) for k, (v, _o) in Q.items()}; old = {k: o for D in (R, Q) for k, (_v, o) in D.items()}
        still = P.may(P.opaque(), np.zeros(1, 'i4'), np.zeros(1, 'i4')) is not None and not s.lit and all(P.still[e] for e, _u in touched)

        def zone(*D):
            """the boxes of what these change; None: it moves, or is lit: then all its triangles as they stand"""
            return [self.box([(p,) for p in P.face(k[1], 0, k[3])]) if k[0] == 't' else self.box([q for g in P.over[k[1]][3] for q in g]) for d in D for k in d] if still else None
        out = [('lower a step', lambda: put({k: clip(old[k] - 1, top(k)) for k in Q}), zone(Q)), ('raise a step', lambda: put({k: clip(old[k] + 1, top(k)) for k in R}), zone(R)), ('lower', lambda: put(down), zone(Q)), ('raise', lambda: put(up_), zone(R)),
               ('a step each', lambda: put({**{k: clip(old[k] - 1, top(k)) for k in Q}, **{k: clip(old[k] + 1, top(k)) for k in R}}), zone(Q, R))]
        C = {k[1] for k in Q if k[0] == 'c'}

        def around(V, T, by):
            """planes: no further than by around the points V on triangle T"""
            c = V.mean(0); N = lifts.upright(T, 0); x = np.linalg.svd(V - c)[2][0] if len(V) > 1 else np.array(lifts.minus(T[1], T[0])); x = x - np.dot(x, N) * np.array(N)
            if np.linalg.norm(x) < 1e-6: x = np.array(lifts.minus(T[1], T[0]))      # all points are one, or lie one behind the other
            x /= np.linalg.norm(x); y = np.cross(N, x); return [(tuple(z), float(((V - c) @ z).min() + c @ z) - by) for z in (x, -x, y, -y)]

        def holes(by):
            """what of the covers shows where it should not is cut out of them, that far around the points where it was seen"""
            at = {}
            for j in h:
                z = int(j['s'])
                if s.ent[z] < 0: at.setdefault(-1 - int(s.ent[z]), []).append((int(s.pose[z]), j['p'], (int(s.of[j['r']]), int(s.pose[j['r']]), int(s.tri[j['r']])), int(j['sr'])))
            cut(at, by)

        def cut(at, by):
            """at: {number of the cover: [(pose, point, what is right there: (entry, pose, triangle), its side)]}; by None: exactly where that is in front of it, and a little beside"""
            over = list(P.over)
            for n, L in at.items():
                A, B, u, G = over[n]; T = P.face(*A[:3]); had = G
                if by is None and P.still[A[0]]:
                    for X, side in {q[2:] for q in L if P.still[q[2][0]]}:
                        x = P.face(*X); M = lifts.upright(x, 1 - side); H = [(M, lifts.inner(M, x[0]) - .001)] + lifts.sides(x, lifts.upright(T, 0), lifts.RIM[0]); G = [q for g in G for q in (lifts.without(g, H) if len(lifts.within(g, H)) > 2 else [g])]
                if by is not None or len(G) == len(had) and all(a is b for a, b in zip(G, had)):
                    V = np.array([lifts.spot(T, on(np.array(q[1])[None], np.array(P.face(A[0], q[0], A[2]))[None])[0].tolist()) for q in L], 'f8'); H = around(V, T, by or .03); G = [q for g in G for q in (lifts.without(g, H) if len(lifts.within(g, H)) > 2 else [g])]
                over[n] = A, B, u, G
            P.over = [o for o in over if o[3]]
        if C: out.insert(0, ('without the covers', lambda: setattr(P, 'over', [o for n, o in enumerate(P.over) if n not in C]), zone([k for k in Q if k[0] == 'c']))); out[1:1] = [(n, lambda by=by: holes(by), zone([k for k in Q if k[0] == 'c'])) for n, by in (('covers cut back', None), ('holes in the covers', .03), ('larger holes', .12)) if not s.lit]
        firm = P.opaque(); can = [(A, B, L) for (A, B), L in both.items() if not s.lit and P.may(firm, A[0], B[0])]

        for A, B, L in can: P.seen.setdefault((A, B), []).extend(w for w, _u, _r in L)      # region() reaches as far as that

        def cover(low, by=None, strip=False, can=can):
            """by: no further than that around the points where it was seen; strip: all along where the two meet, but only as far as they are no further apart than there"""
            over = list(P.over); more = []
            for A, B, L in can:
                g = P.region(A, B)
                if strip and len(g) > 2:                        # in front of B by d at most
                    T = P.face(*A[:3]); O = P.face(*B[:3]); M = lifts.upright(O, B[3]); d = lifts.inner(M, O[0]); far = max(lifts.inner(M, lifts.spot(T, w)) - d for w, _u, _r in L)
                    g = lifts.within(g, [(tuple(-x for x in M), -(d + max(far, 0) * 1.2 + .002))])
                if by and len(g) > 2:
                    V = np.array([lifts.spot(P.face(*A[:3]), w) for w, _u, _r in L], 'f8'); H = around(V, P.face(*A[:3]), by); g = lifts.within(g, H)
                if len(g) > 2: more.append((A, B, max(1, min(lifts.CAP + 1, max(u for _p, u, _r in L) - low)), [g]))
            P.over = over + more
        # a cover of or over something that moves is there in one pose only: it is looked at in this picture's case, with the scene at rest, and at the known places of all cases that have that pose. One of a moving object over itself is there in all its poses, a see-through one a step above it too (Plan.idle): then all its triangles as they stand
        new = 'new' if still else 'here' if all(P.E[A[0]][0] != P.E[B[0]][0] and not P.clear[A[0]] for A, B, _L in can) else None
        if can: out = [('short strips', lambda: cover(0, .35, True), new), ('small patches', lambda: cover(0, .04), new), ('strips', lambda: cover(0, strip=True), new), ('strips, a step lower', lambda: cover(1, strip=True), new), ('patches', lambda: cover(0, .12), new), ('patches, a step lower', lambda: cover(1, .12), new)] + out + [('covers', lambda: cover(0), new), ('covers, a step lower', lambda: cover(1), new)]
        alike = {}
        if own and not s.lit: high = {A[0] for A, _B, _L in can} | {int(s.of[r]) for r in h['r']}; out += [(n + ', and what is before it', *self.along(do, z, own, high, touched if not still else None, alike)) for n, do, z in out if n in ('short strips', 'strips', 'patches', 'covers', 'raise a step', 'raise')]
        if own and not s.lit: out += [(n + ', and what is behind it', *self.along(do, z, own, {int(s.of[z_]) for z_ in h['s']}, touched if not still else None, alike, True)) for n, do, z in out if n in ('lower a step', 'lower')]
        if own and still: both_ = {e for e, _u in touched}; out += [(n + ', and cut to fit', *self.along(do, z, own, both_, None, alike, cut=(cut, lambda D: cover(0, .35, True, [(A, B, L) for (A, B), L in D.items() if P.may(firm, A[0], B[0])])))) for n, do, z in out if n in ('covers cut back', 'holes in the covers', 'short strips', 'strips', 'strips, a step lower', 'patches, a step lower')]
        return out, touched

    def along(self, do, zone, own, high, moves, alike, down=False, cut=None):
        """three lie behind each other: what is put higher than the last one shows through the first one then. That goes up too, wherever it is known to be seen -> high: what the way puts up; down: the other way round, it puts that down, and what shows through it then goes down too; cut: nothing goes up or down, but covers that show where they should not then, of these parts or over them, are cut, and over what is no cover a short strip is laid (two functions of ways()); moves: the triangles of the two parts, where something moves: there are no boxes then; f(): does it, f(): the boxes it reaches; self.raised: what else than the two parts"""
        P = self.P; boxes = []

        def go():
            n = len(P.over); boxes.clear(); self.raised = set(); do()
            if moves is None: boxes.extend([self.box(g[0]) for _A, _B, _u, g in P.over[n:]] if zone == 'new' else zone)
            over = set(high); at = 0; last = moves or set(); left = {}; least = None; new = repr(P.over[n:])
            if len(P.over) > n and alike.setdefault((new, bool(cut)), do) is not do: return      # another way gave the same covers
            for link in range(LINKS if boxes or moves else 0):         # all known places around once; then those that are not right yet, and those around what was put up or down last
                up = {}; K = list(left.values()) + without(self.known(own[0][0], last, boxes[at:]), own[0]); at = len(boxes); left = {}; now = set(); lay = {}
                if cost(tg_ for _c, tg, _t in K for tg_ in tg) > 150: self.raised = set(); break      # a large part, seen in thousands of pictures: that takes too long
                for _x, _p, s, j, o, _b in self.bits(self.views(own) + self.views(K), SPOT * MARGIN):
                    if where(o) != where(own[0]): left[where(o), seen_from(o[1][0])] = o
                    if cut:
                        for x in j if not s.lit and {int(s.of[j[0]['s']]), int(s.of[j[0]['r']])} & over else ():
                            z = int(x['s'])
                            if s.ent[z] < 0: up.setdefault(-1 - int(s.ent[z]), []).append((int(s.pose[z]), x['p'], (int(s.of[x['r']]), int(s.pose[x['r']]), int(s.tri[x['r']])), int(x['sr']))); now.add((int(s.of[z]), int(s.tri[z])))
                            else:
                                r = int(x['r']); k = (int(s.of[r]), 0, int(s.tri[r]), int(x['sr'])), (int(s.of[z]), 0, int(s.tri[z]), int(x['ss']))
                                if P.still[k[0][0]] and P.still[k[1][0]]: lay.setdefault(k, []).append((on(x['p'][None], s.F[r][None])[0].tolist(), int(s.up[z, x['ss']]) + max(int(x['need']), 1), r)); now.add(k[0][::2])
                        continue
                    for x in j if int(s.of[j[0]['r' if down else 's']]) in over and not s.lit else ():      # a light's partner stands elsewhere than its boxes
                        r, a = (int(x['s']), int(x['ss'])) if down else (int(x['r']), int(x['sr'])); k = ('c', -1 - int(s.ent[r])) if s.ent[r] < 0 else ('t', int(s.ent[r]), int(s.pose[r]), int(s.tri[r]), a); v = int(s.up[x['r'], x['sr']]) - int(x['need']) if down else int(s.up[x['s'], x['ss']]) + int(x['need'])
                        if (P.still[s.of[r]] or moves) and (0 <= v < int(s.up[r, a]) if down else int(s.up[r, a]) < v <= lifts.CAP + (k[0] == 'c')): up[k] = min(v, up.get(k, 9)) if down else max(v, up.get(k, 0)); now.add((int(s.of[r]), int(s.tri[r])))
                least = len(left) if least is None else min(least, len(left))
                if not up and not lay: break
                if link > 3 and len(left) > 2 * least + 20: self.raised = set(); break      # one that comes to an end goes up and down before, but not for longer than that
                if cut: boxes.extend([self.box([q for g in P.over[k][3] for q in g]) for k in up]); cut[0](up, None); n = len(P.over); cut[1](lay); boxes.extend([self.box(g[0]) for _A, _B, _u, g in P.over[n:]]); self.raised |= now; over |= {e for e, _u in now}; continue
                list_ = list(P.over); self.raised |= now; over |= {e for e, _u in now}; last = moves | now if moves is not None else ()
                for k, v in up.items():
                    if k[0] == 'c': A, B, _u, G = list_[k[1]]; list_[k[1]] = A, B, v, G
                    if moves is not None: continue
                    if k[0] == 'c': boxes.append(self.box([q for g in G for q in g]))
                    else: boxes.append(self.box([(q,) for q in P.face(k[1], 0, k[3])]))
                P.over = list_
                for k, v in up.items(): self.lifted(*k[1:], v) if k[0] == 't' else None
        return go, lambda: [] if not self.raised else list(boxes) if moves is None else None      # nothing to put up: it is the way alone

    def mend(self, seed, turns, least):
        """the places self.found shows, the worst first: the first way that helps and makes nothing else worse is taken -> places left as they were"""
        P, best, left = self.P, {}, 0; P.forget()                    # what was changed one by one is written down from here on
        for x, place, s, j, own, over in self.bits(self.found, least):
            pair = where(own), int(s.of[j[0]['s']]), int(s.of[j[0]['r']]); was = best.get(pair, ((False, 0), None, None, [own])); own = [both(was[3][0], own)]      # with all directions it was seen from in this look
            best[pair] = ((over, x), s, j, own) if (over, x) > was[0] else (*was[:3], own)
        jobs = list(best.values())
        for x, s, j, own in sorted(jobs, key=lambda q: q[0], reverse=True):
            T = set(); now = None
            for turn in range(16):                                  # each time it is less: it comes to an end
                s, j, own = self.worst(now if turn else self.views(own), least)      # as it is now: something else may have changed it since
                if j is None: break
                place = repr((own[0][0][:3], own[0][0][4:], own[0][1][0][:4], own[0][2], int(s.of[j[0]['s']]), int(s.of[j[0]['r']])))
                W, more = self.ways(s, j, own); T |= more
                if self.often.get(self.kind(s, j), 0) > 1: W.sort(key=lambda w: {'strips': 0, 'covers': 1, 'patches': 2}.get(w[0], 3))      # these two were wrong elsewhere before: all along where they meet, not where it was just seen
                shown = self.views(own); one = here = self.wrong(shown); z = self.keep(); best = None; tried = []; was = {}; alike = {}
                pair = int(s.of[j[0]['s']]), int(s.of[j[0]['r']]); much = self.shows(shown, pair); later = []; even = []; spot = frozenset((int(s.of[j[0][c]]), int(s.tri[j[0][c]])) for c in ('s', 'r')); todo = [(way, 0) for way in W if ', and ' not in way[0] or (one[0] and self.chained.get(place, 0) < 2)]      # chains take long: only for what is over the limit, and not where they were in vain twice in this pass
                while todo or later or even:                                # the first that helps where it was seen, and makes nothing worse that it reaches: neither at known places nor from other directions
                    if not todo and later: todo = [(way, 1) for _a, _n, way in sorted(later, key=lambda q: q[:2])]; later = []      # none helps much: then the one that helps most
                    if not todo:                                    # none makes fewer: then one place for another, it may lead on. Not for ever
                        todo, even = [(way, 2) for way in even if self.traded.get(spot, 0) < TRADES], []
                        if not todo: break
                    way, stage = todo.pop(0); name, do, zone = way; do()
                    too = set()
                    if callable(zone): zone, too = zone(), self.raised
                    posed = zone == 'here'
                    if zone in ('new', 'here'): zone = [self.box(g[0]) for _A, _B, _u, g in P.over[len(z[4]):]]
                    if zone == [] or (zone is None and [(o[2], id(o[3])) for o in P.over] == [(o[2], id(o[3])) for o in z[4]] and P.n == z[0]): self.back(z); continue      # it does nothing
                    if len(P.over) > len(z[4]) and alike.setdefault((repr(P.over[len(z[4]):]), repr(sorted(too))), name) != name: self.back(z); continue      # the same covers as another way
                    shown = self.views(own); a = self.wrong(shown); tried.append((name, *a[:2]))
                    if not a < one: self.back(z); continue
                    if not stage and a[:2] >= one[:2] and (less := much - self.shows(shown, pair)) < much / 4:      # it takes little away: not while something else takes more
                        self.back(z)
                        if less >= much / 64: later.append((a, len(later), way))      # a small patch on a large gap would go on without end
                        continue
                    y = self.keep(); new_ = P.over[len(z[4]):] if posed else (); case = (lambda q_, C_=[o[:2] for o in new_]: any(self.active(o, q_) for o in C_)) if posed else None; key = repr((zone, posed, sorted(too) if zone is None else 0))
                    if key not in was: self.back(z); K = without(self.known(own[0][0], T | too, zone, case), own[0]); was[key] = [K, self.wrong(self.views(K)), None]; self.back(y)
                    K, w0, w1 = was[key]; free = a[0] < one[0]            # one less that counts is worth some more that do not
                    gain = max(0, one[0] - a[0]); m0 = w0[0] + gain, None if free else w0[1]
                    b = self.views(K, m0); tried[-1] += (w0[:2], self.wrong(b)[:2])
                    if self.over(b, m0): self.back(z); continue
                    if stage < 2 and gain and self.wrong(b)[0] == m0[0]: self.back(z); even.append(way); continue      # as many as before in all known pictures together
                    if w1 is None:                                  # from all around before the change: only for what the known places do not refuse
                        self.back(z); there = self.about(seed, T | too, turns, zone, case=case and (own[0][0], ({}, (), None, [[]]))); self.remember(there); w1 = was[key][2] = self.wrong(there); self.back(y)
                    m1 = w1[0], None if free else w1[1]
                    new = self.about(seed, T | too, turns, zone, m1, case and (own[0][0], ({}, (), None, [[]]))); tried[-1] += (w1[:2], self.wrong(new)[:2])
                    if self.over(new, m1): self.back(z); continue
                    best = a; self.traded[spot] = self.traded.get(spot, 0) + (stage == 2); self.done[name] = self.done.get(name, 0) + 1; now = self.views(own) + new; self.remember(now); break
                if best is None:
                    self.chained[place] = self.chained.get(place, 0) + 1
                    a, b = (self.P.E[int(s.of[j[0][c]])] for c in ('s', 'r')); w = j[np.argmax(j['area'])]; left += here[0] > 0
                    if not here[0]: self.vain.add(place)
                    else: self.say('      stays: %s over %s, %.0f cm2 of it thick %.0f, gap %.1f mm, need %d, lifts %d>%d, d %.0f, %d pairs of triangles; there %s; %s' % (a, b, j['area'].sum() * 1e4, j['thick'].sum() * 1e4, w['gap'] * 1e3, w['need'], s.up[w['s'], w['ss']], s.up[w['r'], w['sr']], w['d'], len(j), here, tried))
                    break
                if not self.wrong(now)[1]: break
        return left

    def worst(self, found, least):
        """the worst place of these pictures: its state, its hits, the picture that shows it; not one below the limit where nothing helped before"""
        L = [b for b in self.bits(found, least) if b[5] or b[1] not in self.vain]; top = max(L, key=lambda b: (b[5], b[0]), default=None)      # what is over the limit first
        if not top: return None, None, None
        own, k = top[4], where(top[4])
        for b in L:
            if where(b[4]) == k: own = both(own, b[4])               # from all directions it is seen from: it is not to go from one to the other
        return top[2], top[3], [own]

    def keep(self): P = self.P; return dict(P.n), P.sided.copy(), P.apart.copy(), P.out.copy(), list(P.over), dict(P.pieces), set(P.tried), P.count, P.key.copy(), {c: len(L) for c, L in P.seen.items()}, (P.time, len(P.changed))

    def restore(self, go):
        P, z = self.P, go['state']; P.hot = go['hot'].copy(); P.n, P.sided, P.apart, P.out, P.over, P.pieces, P.tried, P.count, P.key = dict(z[0]), z[1].copy(), z[2].copy(), z[3], list(z[4]), dict(z[5]), set(z[6]), z[7], z[8].copy(); P.forget()

    def back(self, z):
        P = self.P; n, had = P.known_; same = n is P.n and z[10][0] == P.time      # only single entries have changed since: the lifts of the others are still right
        P.n, P.sided, P.apart, P.out, P.over, P.pieces, P.tried, P.count = dict(z[0]), z[1].copy(), z[2].copy(), z[3], list(z[4]), dict(z[5]), set(z[6]), z[7]; P.parted(z[8])
        if same:
            E = set(P.changed[z[10][1]:]); P.changed += sorted(E); P.known_ = P.n, {k: L for k, L in had.items() if k[0] not in E}
        else: P.forget()
        P.wide |= {c for c, L in P.seen.items() if len(L) > z[9].get(c, 0)}      # what was learned since: these covers still have to reach further


    def telling(self, V, share=.4):
        """those of these pictures that still show that much of what counts (of a line, that much times self.thin): where everything went back to what it was, there is nothing to watch over"""
        out = []
        for k in range(0, len(V), 2000):
            some = V[k:k + 2000]; keep = {repr((o[4][0], o[4][1][0][:4], o[4][2])) for o in self.bits(self.views(some), SPOT * share)}; out += [v for v in some if repr((v[0], v[1][0][:4], v[2])) in keep]
        return out

    # ---- what costs time on the PSP: as few different lifts as the pictures allow
    def simpler(self, seen, seed=0, looks=4, most=100):
        """Each triangle that has another lift on its other side is drawn twice, each change of lift along a strip begins a new one, and a lift that follows an animation is
        looked at in every frame. So all of that is taken away at once, by the higher lift each time, and given back, step by step, to the triangles in the pictures that then show
        something: more than NOTHING, not only what is over the limit. seen: the pictures known from before; it ends when these and `looks` new looks in a row show nothing new.
        -> (the pictures known now, the number of the last look)"""
        P = self.P; np_, C = P.np_, P.C; shared = {}; old, new, level = {}, {}, {}; thin, self.thin = self.thin, NOTHING; before = worst(self.bits(self.views(seen), SPOT * NOTHING))      # thin: lines as well
        for e in range(len(P.E)): shared.setdefault(int(P.key[e]), e)
        for k, e in shared.items():
            if not P.hot[k]: continue
            poses = [p for p in range(np_) if not p or P.apart[k * np_ + p]]; L = np.stack([P.lift(e, p) for p in poses]); top = L.max((0, 2)); flat = L.max(2); at = P.shape(P.E[e][1])[0]
            nt = len(top); R = []                                   # stretches of one lift: [strip, from, to, lift]; a short one beside a higher one goes up to it
            for u in range(nt):
                if R and R[-1][0] == at[u][0] and R[-1][3] == top[u]: R[-1][2] = u + 1
                else: R.append([at[u][0], u, u + 1, int(top[u])])
            i = 0
            while i < len(R):
                near = [q[3] for q in R[max(0, i - 1):i + 2] if q is not R[i] and q[0] == R[i][0] and q[3] > R[i][3]]
                if not near or R[i][2] - R[i][1] > SHORT: i += 1; continue
                R[i][3] = min(near)
                for a in (i, i - 1):                                # and is one with those beside it that have the same now
                    if 0 <= a < len(R) - 1 and R[a][0] == R[a + 1][0] and R[a][3] == R[a + 1][3]: R[a][2] = R[a + 1][2]; del R[a + 1]; i = min(i, a)
                i = max(0, i - 1)
            run = np.concatenate([np.full(b - a, v) for _s, a, b, v in R])
            for u in range(nt):
                V = [L[:, u], np.repeat(flat[:, u:u + 1], 2, 1), np.full((len(poses), 2), top[u]), np.full((len(poses), 2), run[u])]      # from what it was to the simplest
                W = [V[0]]
                for v in V[1:]:
                    if not np.array_equal(v, W[-1]): W.append(v)
                if len(W) > 1: old[k, u] = [(k * np_ + p) * C + 3 + 2 * u for p in poses], W; level[k, u] = len(W) - 1
        P.n = dict(P.n)

        def put(U, as_was=False):
            for x in U:
                at, W = old[x]
                for a, v in zip(at, W[0 if as_was else level[x]]): P.n[a], P.n[a + 1] = int(v[0]), int(v[1])
            P.over = list(P.over); P.forget()
        put(old); given = 0; clean = 0; left = set(); known = list(seen); t0 = time.time()
        for n in range(most):
            again = n < 6 and not n % 2 or not n % 8; found = self.views(known) if again else self.round(seed + n); U = set(); worse = big = stay = 0
            L = [b for b in self.bits(found, SPOT * NOTHING) if b[0] > max(before.get(b[1], 0) * 1.05, 1)]; ask = [b[4] for b in L if b[1] not in before]
            if ask:                                                 # was it there before?
                put(old, True); was = worst(self.bits(self.views(ask), SPOT * NOTHING)); put(old)
                for b in L: before.setdefault(b[1], was.get(b[1], 0))
            for x, place, s, j, own, over in L:
                if x <= max(before[place] * 1.05, 1): continue
                T = {(int(P.key[int(s.of[int(a)])]), int(s.tri[int(a)])) for a in j['s'] if s.ent[int(a)] >= 0}; T = {t for t in T if level.get(t)} or {t for a in j['r'] for t in [(int(P.key[int(s.of[int(a)])]), int(s.tri[int(a)]))] if level.get(t)}
                if not T and place in left: continue               # known already: run() has to see to it
                left |= {place} if not T else set(); U |= T; worse += 1; big += over; stay += not T; again or known.append(own)
            for k, u in list(U):                                    # and the stretch of the strip around it that was changed in the same way: the strip is interrupted here as it is
                at = P.shape(P.E[shared[k]][1])[0]; same = lambda v: level.get((k, v)) == level[k, u] and all(np.array_equal(a, b) for a, b in zip(old[k, v][1], old[k, u][1])) and len(old[k, v][1]) == len(old[k, u][1])
                for by in (1, -1):
                    v = u + by
                    while 0 <= v < len(at) and at[v][0] == at[u][0] and same(v): U.add((k, v)); v += by
            for x in U: level[x] -= 1; given += 1
            if U: put(U); clean = 0
            elif not worse: clean += not again
            else: clean = 0
            self.say('   simpler %d: %d places worse, %d over the limit, %d triangles given back, %d with nothing to give back, %.0f s' % (n, worse, big, len(U), stay, time.time() - t0))
            if clean >= looks and again: break
        else: self.say('   simpler: %d looks, and the last ones still showed something' % most)
        for k, e in shared.items():                                 # poses that are as it is at rest again share its lifts again: what is mended later is then the same in all
            for p in range(1, np_):
                if P.apart[k * np_ + p] and np.array_equal(P.lift(e, p), P.lift(e, 0)): P.apart[k * np_ + p] = False
        P.forget(); n0 = len(seen); known = known[:n0] + self.telling(known[n0:]); self.thin = thin; self.say('   simpler: %d triangles, %d given back' % (sum(1 for v in level.values() if v), given)); return known, seed + n


def work_out(P, say=None):
    """-> what Plan.export() gives, what is still wrong. With LIFTS_STATE, a folder, the work is kept there after each pass and goes on
    from there, in new directions; LIFTS_ALSO: directions (around,low,high ..) in which a check found something, taken in too"""
    P.times(); P.collect(); P.ready(); f = go = None
    if P.E and os.environ.get('LIFTS_STATE'):
        key = '%d %s' % (KEPT, P.print()); f = os.path.join(os.environ['LIFTS_STATE'], P.name.lower().split('.')[0] + '.state')
        try:
            with open(f, 'rb') as h: go = pickle.load(h)
        except (OSError, EOFError, pickle.UnpicklingError): pass
        if go and go['key'] != key: go = None

    done = {}

    def keep(d):
        done.clear(); done.update(d, key=f and key, simple=simple)
        if not f: return
        with open(f + '.new', 'wb') as h: pickle.dump(done, h, 4)
        os.replace(f + '.new', f)
    simple = bool(go and go.get('simple')); also = [tuple(map(float, t.split(','))) for t in os.environ.get('LIFTS_ALSO', '').split()]
    if not P.E: return P.export(), (0, 0, 0.0, 0, 2)
    if not go: P.solve()
    if not go or not simple and not go.get('end', go['clean']) and not os.environ.get('LIFTS_SIMPLER'):      # LIFTS_SIMPLER: a state that is not finished goes to the next step as it is
        lab = Lab(P, say); lab.run(go=go, keep=keep, also=also); go = dict(done, state=lab.keep(), hot=P.hot.copy())      # the best one, not always the last
    if not simple:                                                  # then as little as possible that differs, and what that has left open is put right
        lab = Lab(P, say); lab.restore(go); known, seed = lab.simpler(go['seen'], go['seed'] + 1); simple = True; go = dict(go, seen=known, seed=seed, bad=None, clean=False, end=False, state=lab.keep(), hot=P.hot.copy()); keep(go)
    left = Lab(P, say).run(go=go, keep=keep, also=also, least=8, passes=120); return P.export(), left

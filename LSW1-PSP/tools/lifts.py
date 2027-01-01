"""Depth lifts: which surfaces are drawn a little nearer than they are, and by how much (issues #89, #212).

The PS2 keeps 24 bits of depth, the PSP 16. Ten units from the camera one of its steps is 3 mm (near clip 0.5) to 15 mm (0.1), and what lies
closer to another surface than that flickers or is hidden by it: signs, lamps, decals, doors in their frames. A surface that needs it is drawn
with a lift of n: n + 8 n (near / 0.5) / d steps nearer, d being its distance. The second term covers what the PSP's rounding of screen
places costs close by; far away, where a step reaches deep into the scene, hardly more than the one step is left that decides
who is in front. (Until December 2026 it was 16 steps and more at any distance: a quarter of a metre at ten units with near clip 0.1.)

What needs a lift, and how much of one is harmless, follows from the scene. For every two triangles that lie close over each other,
where a camera can see them, it is known which is in front in LSW1 (of two in one plane: the one drawn later) and over how large an area
the picture is wrong when their lifts differ by so and so much, looked at from the distances VIEWS. plan() finds the lifts that leave the
least wrong altogether. A part keeps one lift as long as that will do; where it does not, its two sides get their own (it is drawn
once for each, the other one culled), and where that is not enough its triangles. An animated part has lifts for each of its poses
(lsw1_zsteps.c changes them as it moves). Where two surfaces cross, the piece of the front one is drawn a second time over the other: a
cover. Nothing changes its place or look.

What the geometry says is not the last word: liftlab.py looks at the scene with these lifts, once with the PSP's depth and once with exact
depth, and what is wrong in a picture counts in the next solution, until there is nothing. That takes minutes for a scene, so it is done
once (tools/make_lifts.py) and kept (KEPT); a build reads it.

The work is done by tools/fastlib (lsw_lift_*); there is no Python version of it."""
import hashlib, json, math, os, struct, time, types, zlib
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import emit, fastlib, terfix
from animpose import FLT_MAX, pose_at, pose_matrix, spans

VIEWS = (10.0, 1.0, 8), (25.0, .16, 4)     # (distance looked at from, what a wrong place there counts, differences of lifts looked at: at first all there can be)
NEAR_VIEWS = (10.0, 1.0, 8), (14.0, .5, 4)  # near clip under 0.4: no longer views, and a step reaches far there
FAR = {'dogfight_a': 40.0}                 # areas looked at from this far as well (what is flown past)
PIXELS = 415                               # pixels of the PSP's picture across a view as wide as it is far
MARGIN = 1.05                              # steps that must be between two surfaces
CAP = 6                                    # highest lift
HIDDEN = .02                               # what counts of an area that no camera seems to see
TINY = 2e-5                                # areas under this do not count at all (square units: 0.2 square centimetres)
HIGH = 0, 1e-5, 2e-5, 5e-4, 1.2e-3, 2.2e-3, 3.5e-3, 5e-3      # what each lift itself counts, for each variable (square units). A high one reaches far: through what pictures from elsewhere show
SPLIT = 1e-3                               # a part that has more than this wrong at it gets a lift for each side
NEXT = 0.05                                # animated instances this close at rest may move together
MAX_SAMPLES = 40                           # stretches of a densely keyed animation looked at, about
POSES = 24                                 # poses of one instance looked at, about; more only of those it stays in for STAY frames
STAY = 20
THREADS = 4
ALIKE = 1e-4                               # a triangle, a pose is made different only for more than this (a pixel at ten units is four times that)
SIDE = .2                                  # the same for the two sides of a part, for each of its triangles
REACH = 2                                  # how far around what pictures showed the work begins again (best())
ROUNDS = 9                                 # of taking parts apart, at most
BANDS = 12                                 # differences looked at in all
COVER = 1e9, 3e-4                       # a pair of triangles that stays more wrong than this gets a cover: at first, and once pictures showed it
COVERS = 6                                 # rounds of finding covers and leaving out those that do not pay
RIM = .012, .04                            # covers go this far beyond the other surface's edge, at least and at most: it is not looked at straight on
LEAST = 1e-3                               # what a cover has to be good for that no picture asked for
BESIDE = False
CHAIN = 3, 2
CUTS = 3                                   # times a cover is cut in two
STILL = 1e-4                               # what it counts that a lift changes once there are pictures: what is right in them stays as it is
ONE_OF = (('lap_1', 'lap_2', 'lap_3'),)         # names of specials that stand in one place and of which only one is ever shown
KEPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'release_data', 'lifts')      # worked out beforehand, one file an area
FORMAT = 1                                 # of print() and pack()
PAIR = np.dtype([('ta', 'i4'), ('tb', 'i4'), ('sa', 'i4'), ('sb', 'i4'), ('vis', 'i4'), ('tie', 'i4'), ('par', 'i4'), ('sine', 'f4'), ('ar', 'f4', BANDS), ('c', 'f4', 3), ('v', 'f4', 3), ('d', 'f4', (2, 3))])
_at = lambda a: a.ctypes.data


def samples(nodes):
    """[(from, to)] frames at which the pose is looked at: the stretches in which nothing moves, and points of the movements"""
    sp = spans(nodes)
    if not sp: return []
    if len(sp) > MAX_SAMPLES:                   # densely keyed: every stretch that lasts, some of the keys passed on the way
        touch = [k for k in range(1, len(sp) - 1) if sp[k][1] - sp[k][0] < 1]
        keep = set(touch[::max(1, math.ceil(len(touch) / MAX_SAMPLES))])
        sp = [s for k, s in enumerate(sp) if k not in touch or k in keep] if len(touch) < 2000 else sp[:1] + [sp[k] for k in sorted(keep)] + sp[-1:]
    out = []
    for (a, b, _v), nx in zip(sp, sp[1:] + [None]):
        out.append((a, b))
        if nx is None or nx[0] - b < 8: continue
        n = min(4, max(1, int((nx[0] - b) / 20)))
        out += [(b + (nx[0] - b) * (i + 1) / (n + 1),) * 2 for i in range(n)]
    return out


def floors(ter):
    """boxes (x, X, y, Y, z, Z) of the level quads of a .ter (terfix.parse; a few files end in nodes nobody can read yet: up to there)"""
    out = []; pos = 4
    while pos + 20 <= len(ter) and struct.unpack_from('<I', ter, pos)[0] != terfix.MARK:
        a, n = struct.unpack_from('<hh', ter, pos)
        if a == n == -1: pos += 4; continue
        if a < 0 or n <= 0 or pos + 20 + 100 * n > len(ter): break
        Q = np.frombuffer(ter, '<f4', 25 * n, pos + 20).reshape(n, 25); out.append(Q[np.abs(Q[:, 19]) > .6][:, :6]); pos += 20 + 100 * n
    return np.concatenate(out).astype(float) if out else np.zeros((0, 6))


def command(n):
    """the GE commands' values for lift n: (viewport Z scale, centre)"""
    return -(32768.0 + 8 * n), 32767.0 + 9 * n


def steps(n, near, d):
    """how many depth steps nearer lift n is at distance d"""
    return n * (1 + 8 * (near / .5) / d)


def corners(p):
    """-> ([(strip, first corner)], triangles (n, 3, 3), turned the way the strips turn them)"""
    at, T = [], []
    for s, st in enumerate(p['strips']):
        for k in range(len(st) - 2): at.append((s, k)); T.append([st[k + 1][:3], st[k][:3], st[k + 2][:3]] if k % 2 else [v[:3] for v in st[k:k + 3]])
    return at, np.array(T, 'f8').reshape(-1, 3, 3)


class Scene:
    """triangles for lsw_lift_*; owner: the entry each belongs to, order: its place in the drawing order"""
    def __init__(self, T, owner, clear, order, floor):
        self.T, self.owner, self.clear, self.order = (np.ascontiguousarray(a, t) for a, t in ((T, 'f4'), (owner, 'i4'), (clear, 'u1'), (order, 'i4')))
        self.floor = np.ascontiguousarray(floor, 'f4'); self.n = len(self.T)
        self.h = fastlib.lib.lsw_lift_scene(_at(self.T), _at(self.clear), self.n, _at(self.floor), len(self.floor))

    def free(self): fastlib.lib.lsw_lift_free(self.h); self.h = None

    def pairs(self, other, a, b, skip, top):
        """pairs of this one's triangles a .. b with those of `other` (which may be itself)"""
        most = max(300000, 60 * (b - a)); top = np.ascontiguousarray(top, 'f8')
        while True:
            out = np.empty(most, PAIR)
            n = fastlib.lib.lsw_lift_pairs(other.h, self.h, a, b, None if skip is None else _at(skip), _at(self.order), _at(other.order), _at(top), len(top), _at(out), most)
            if n <= most: return out[:n].copy()
            most = n


def look(S, Q, skip, X, ix):
    """sets X['vis'] of the pairs ix; those at the same place, seen from the same side, are asked once"""
    if not len(ix): return
    f = 6 if Q is None else 3; c = np.clip(np.round(X['c'][ix] * f).astype('i8') + 131072, 0, 262143); v = np.round(X['v'][ix] * 3).astype('i8') + 3; k = (c[:, 0] << 45) + (c[:, 1] << 27) + (c[:, 2] << 9) + (v[:, 0] << 6) + (v[:, 1] << 3) + v[:, 2]      # an object on its way: less finely
    _k, first, inv = np.unique(k, return_index=True, return_inverse=True); f = ix[first].astype('i4')
    ask = lambda h: (lambda y: fastlib.lib.lsw_lift_seen(S.h, Q and Q.h, None if skip is None else _at(skip), _at(X), _at(y), len(y), h))(np.ascontiguousarray(f[h::THREADS]))
    if len(f) < 200: fastlib.lib.lsw_lift_seen(S.h, Q and Q.h, None if skip is None else _at(skip), _at(X), _at(f), len(f), 0)
    else:
        with ThreadPoolExecutor(THREADS) as p: list(p.map(ask, range(THREADS)))
    X['vis'][ix] = X['vis'][f][inv.ravel()]


class Plan:
    """g: gen_disp; anims: {instance: (its IABL record, animpose.anim_nodes)}; lights: [(partner instance, [Force lights it stands in for])]"""
    still = firm = None; tiled = None, {}; balls = None; known_ = None, {}                          # worked out when asked for: may(), opaque(), tiles()

    def __init__(self, g, insts, parts, draws, mats, anims, near, ter, name='', lights=(), chains=None):
        self.name = name; self.apart_ = {}; self.time = 0; self.changed = []; self.g, self.insts, self.parts, self.draws, self.mats, self.near, self.lights = g, insts, parts, draws, mats, near, lights
        self.floor = floors(ter or b''); self.tri, self.at, self.pose, self.box = {}, {}, {}, {}
        views = VIEWS if near >= .4 else NEAR_VIEWS; far = FAR.get(name.lower().split('.')[0])
        if far: views = (far, 1.0, 8), (10.0, 1.0, 4)
        B = [(1 - k, (MARGIN + k * steps(1, near, d)) * d * d / (near * 65536), v, k) for v, (d, _w, n) in enumerate(views) for k in range(n)]; B.sort(key=lambda b: b[1])
        self.top = [b[1] for b in B]; self.views = views; self.of = {}
        # weights: of the area up to a band's depth, what the band before it of the same view has not
        self.bands = [[(next(i for i, b in enumerate(B) if b[2:] == (v, k)), 1 - k) for k in range(n)] for v, (_d, _w, n) in enumerate(views)]
        self.need = np.array([w for b in self.bands for _i, w in b], 'i4')
        order = {x: i for i, x in enumerate(sorted({m['group'] for m in mats}))}; first = {}
        for h, d in enumerate(draws):
            p = parts[d['part']]; k = d['inst'], d['part']
            if k in first or p.get('sprite') or 'block' in p or not p['strips'] or p.get('refl_back') or p['mat'] in g.gen.sky_mats or g.floor_mirror(insts[k[0]]['m']): continue
            if self.base(k[1]) != k[1]: continue
            M = mats[p['mat']]; first[k] = (order[M['group']], M.get('ord', p['mat']), p['mat'], h)
        self.E = sorted(first, key=first.get); self.anims = {i: x for i, x in anims.items() if any(e[0] == i for e in self.E)}
        self.mat = np.array([parts[q]['mat'] for _i, q in self.E], 'i4'); self.clear = np.array([not mats[m].get('solid', not (mats[m].get('blend') or mats[m].get('glass'))) for m in self.mat], 'u1')
        for e, (i, _q) in enumerate(self.E): self.of.setdefault(i, []).append(e)
        # one object in two states (a light, dark and lit): the same triangles at the same place, both switched by the game. Only one is shown
        two = {}; self.twin = np.zeros(len(self.E), 'i4')
        for e, (i, q) in enumerate(self.E):
            if insts[i]['flags'] & 0x20 and not self.clear[e]: two.setdefault((tuple(round(x, 3) for x in insts[i]['m']), self.shape(q)[1].tobytes()), []).append(e)
        named = [[[e for e, (i, _q) in enumerate(self.E) if insts[i].get('spec') == nm] for nm in g] for g in ONE_OF]; self.which = np.zeros(len(self.E), 'i4')      # twin: which group of such objects, which: the how manieth of it
        for n, g in enumerate([[[e] for e in x] for x in two.values() if len(x) > 1] + [[m for m in g if m] for g in named]):
            for k, l in enumerate(g): self.twin[l] = n + 1; self.which[l] = k
        # when is an entry there: {what changes: the states it is there in}. Such a group, or a chain of the level's obstacles, of which one step is shown
        self.states = [({('one', int(t)): [int(w)]} if t else {}) | {('chain', c): s for c, s in (chains or {}).get(str(insts[i].get('spec')).lower(), {}).items()} for (i, _q), t, w in zip(self.E, self.twin, self.which)]
        self.never = np.zeros((len(self.E),) * 2, bool); self.first = {}; has = {}      # never: two that are never there together; first: the state it all begins in
        for e, z in enumerate(self.states):
            for c, s in z.items(): has.setdefault(c, {}).setdefault(tuple(s), []).append(e); self.first[c] = min(self.first.get(c, s[0]), s[0])
        for L in has.values():
            for s, a in L.items():
                for t, b in L.items():
                    if not set(s) & set(t): self.never[np.ix_(a, b)] = True

    def base(self, q):
        """the part whose triangles part q draws again (an overlay copy), or q"""
        b = self.parts[q].get('ovbase')
        if b is None: return q
        a, c = self.shape(q)[1], self.shape(b)[1]
        return b if a.shape == c.shape and np.array_equal(a, c) and self.shape(q)[0] == self.shape(b)[0] else q

    def shape(self, q):
        if q not in self.tri: self.tri[q] = corners(self.parts[q])
        return self.tri[q]

    def world(self, q, m):
        T = self.shape(q)[1]; m = np.ascontiguousarray(m, 'f8').ravel(); out = np.empty((len(T), 3, 3), 'f4')
        fastlib.lib.lsw_lift_world(_at(T), len(T), _at(m), _at(out)); return out

    def matrix(self, i, t):
        """instance i's matrix at frame t of its animation, None: shrunk to nothing"""
        if (i, t) not in self.pose:
            m = np.array(self.insts[i]['m'], float).reshape(4, 4); mm = pose_matrix(m, pose_at(self.anims[i][1], max(t, 1.0)))
            if np.abs(mm - m).max() < 1e-3: mm = m
            self.pose[i, t] = None if min(math.sqrt(sum(float(x) * float(x) for x in r)) for r in mm[:3, :3]) < 1e-4 else mm
        return self.pose[i, t]

    def gather(self, of):
        """[(entry, matrix)] -> Scene arguments, {entry: where its triangles are}"""
        T, own, at, n = [np.zeros((0, 3, 3), 'f4')], [np.zeros(0, 'i4')], {}, 0
        for e, m in of:
            t = self.world(self.E[e][1], m) if m is not None else np.zeros((0, 3, 3), 'f4')
            T.append(t); own.append(np.full(len(t), e, 'i4')); at[e] = n, n + len(t); n += len(t)
        own = np.concatenate(own); return (np.concatenate(T), own, self.clear[own] if len(own) else own, own), at

    def beside(self, codes):
        """the triangles' sides `codes` (numbers as in solve) and those that go on from them in the same plane -> two arrays of codes"""
        A, B = [codes[:0]], [codes[:0]]; ks = codes // self.C // self.np_
        for k in np.unique(ks).tolist():
            if k not in self.next:
                T = self.shape(self.E[int(np.nonzero(self.key == k)[0][0])][1])[1]; N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); l = np.linalg.norm(N, axis=1); ok = l > 1e-9; N = N / np.maximum(l, 1e-12)[:, None]
                _v, v = np.unique(np.round(T.reshape(-1, 3) * 2000).astype('i8'), axis=0, return_inverse=True); v = v.reshape(-1, 3).astype('i8')
                e = np.concatenate([np.sort(v[:, x], 1) for x in ((0, 1), (1, 2), (2, 0))]); u = np.tile(np.arange(len(T)), 3); e = e[:, 0] * (int(v.max()) + 1) + e[:, 1]
                o = np.argsort(e, kind='stable'); e, u = e[o], u[o]; L = []
                for g in range(1, 4):                               # edges shared by more than two: all of them
                    x = np.nonzero(e[g:] == e[:-g])[0]; a, b = u[x], u[x + g]; d = (N[a] * N[b]).sum(1); y = (np.abs(d) > .999) & ok[a] & ok[b] & (a != b); L += [np.stack([a[y], b[y], d[y] < 0], 1), np.stack([b[y], a[y], d[y] < 0], 1)]
                L = np.unique(np.concatenate(L), axis=0).astype('i8'); self.next[k] = L, np.searchsorted(L[:, 0], np.arange(len(T) + 1))
            L, st = self.next[k]; c = codes[ks == k]; f = c % self.C - 3; u, s = f // 2, f % 2; n = st[u + 1] - st[u]; r = np.repeat(np.arange(len(c)), n)
            j = np.arange(len(r)) - np.repeat(np.cumsum(n) - n, n) + st[u][r]; A.append(c[r]); B.append(c[r] - f[r] + 2 * L[j, 1] + (s[r] ^ L[j, 2]))
        return np.concatenate(A), np.concatenate(B)

    def times(self):
        """self.when: {animated instance: [(from, to, number of the pose)]}, self.sit: {instance: {number: a frame at which it is so}}; 0 is how it rests"""
        near = {}
        for i in self.anims:
            m = self.matrix(i, 1.0); m = np.array(self.insts[i]['m'], float).reshape(4, 4) if m is None else m
            T = [self.world(self.E[e][1], m).reshape(-1, 3) for e in self.of[i]]; near[i] = np.min([t.min(0) for t in T], 0), np.max([t.max(0) for t in T], 0)
        self.mates = {i: [j for j in near if j != i and not self.never[np.ix_(self.of[i], self.of[j])].all() and (near[i][0] - NEXT <= near[j][1]).all() and (near[j][0] - NEXT <= near[i][1]).all()] for i in near}
        self.when, self.sit = {}, {}; own = {i: samples(x[1]) or [(1.0, FLT_MAX)] for i, x in self.anims.items()}
        stops = {i: sorted({t for ab in s for t in ab if 1 <= t < FLT_MAX}) for i, s in own.items()}
        key = lambda m: None if m is None else tuple(np.round(m, 3).ravel().tolist())
        for i, sm in own.items():
            sm = [(1.0, max(sm[0][1], 1.0))] + [(a, b) for a, b in sm[1:] if b >= 1]; others = sorted({t for j in self.mates[i] for t in stops[j]}); s2 = []
            for a, b in sm:                                      # while it stands still a neighbour may come close to it, or leave
                T = [a] + [t for t in others if a < t < b] + ([b] if a < b < FLT_MAX else [])
                s2 += [(t, t) for t in T[:-1]] + [(T[-1], b)]
            if len(s2) > POSES:                          # all in which it stays a while, and some of those it passes through
                still = [k for k, (a, b) in enumerate(s2) if b - a >= STAY or not k][:3 * POSES]; way = sorted(set(range(len(s2))) - set(still)); n = max(POSES - len(still), 8)
                keep = set(still) | {way[k * len(way) // n] for k in range(n) if way}; s2 = [x for k, x in enumerate(s2) if k in keep]
            known, out = {}, []
            for a, b in s2: out.append((a, b, known.setdefault((key(self.matrix(i, a)),) + tuple(key(self.matrix(j, a)) for j in self.mates[i]), len(known))))
            self.when[i] = out; self.sit[i] = {}
            for a, _b, n in out: self.sit[i].setdefault(n, a)

    def number(self, i, t):
        """the number of the pose instance i is in at frame t"""
        return [n for a, _b, n in self.when[i] if a <= max(t, 1.0)][-1]

    def collect(self):
        """all pairs, of the scene at rest and of each pose -> pairs, per pair and side: entry, number of the pose, triangle; and what looks at them"""
        rest = lambda i: self.matrix(i, 1.0) if i in self.anims else self.insts[i]['m']
        a, self.start = self.gather([(e, rest(i)) for e, (i, _q) in enumerate(self.E)]); S = self.S = Scene(*a, self.floor)
        self.sets = []; self.inner = {}; self.once = set(); self.key = np.zeros(len(self.E), 'i8'); known = {}      # key: entries that share their lifts, a part that stands still at several places
        for e, (i, q) in enumerate(self.E): self.key[e] = known.setdefault(('e', e) if i in self.anims else ('q', q), len(known))
        self.hot = np.zeros(len(known), bool); self.plain = True; X = S.pairs(S, 0, S.n, None, self.top); n0 = np.array([self.start[e][0] for e in range(len(self.E))], 'i4'); zero = np.zeros(S.n, 'i4'); u0 = np.arange(S.n, dtype='i4') - n0[S.owner] if S.n else zero
        self.add(X, S.owner, zero, u0, None, None)
        for i in sorted(self.anims):
            for n, t in self.sit[i].items():
                if n and self.matrix(i, t) is not None: self.also([(e, self.matrix(i, t), n) for e in self.of[i]], [(e, self.matrix(j, t), self.number(j, t)) for j in self.mates[i] for e in self.of[j]], {i, *self.mates[i]}, u0)
        for p, ls in self.lights:                                    # the engine draws a finished light's partner in the light's place
            for l in ls:
                if p in self.of and l in self.of: self.plain = False; self.also([(e, self.insts[l]['m'], 0) for e in self.of[p]], [], {p, l}, u0)

    def also(self, moved, mates, away, u0):
        """the pairs of the entries `moved` ([(entry, matrix, number of the pose)]) with the rest of the scene, instances `away` taken out, and with `mates`"""
        S = self.S; L = sorted(moved) + sorted(mates, key=lambda x: x[0]); num = {e: n for e, _m, n in L}; a, at = self.gather([x[:2] for x in L]); end = at[L[len(moved) - 1][0]][1]
        if not end: return
        Q = Scene(*a, np.zeros((0, 6))); skip = np.zeros(S.n, 'u1')
        for i in away:
            for e in self.of.get(i, ()): skip[slice(*self.start[e])] = 1
        p, o = np.array([num[e] for e in Q.owner], 'i4'), np.array([at[e][0] for e in Q.owner], 'i4'); own = np.concatenate([Q.owner, S.owner]); pose = np.concatenate([p, np.zeros(S.n, 'i4')]); tri = np.concatenate([np.arange(Q.n, dtype='i4') - o, u0])
        # with what does not move along. The pairs within the object are the same in all its poses: looked for once, taken in where it comes near something
        mask = np.zeros(Q.n, 'u1'); mask[:end] = 1; X = np.concatenate([Q.pairs(Q, 0, end, mask, self.top) if end < Q.n else np.empty(0, PAIR), Q.pairs(S, 0, end, skip, self.top)])
        if len(X) and self.add(X, own, pose, tri, Q, skip):
            k = moved[0][0]
            if k not in self.inner:
                X = Q.pairs(Q, 0, end, 1 - mask, self.top); self.inner[k] = self.sets.pop() if len(X) and self.add(X, own, pose, tri, None, None, Q) else None
            z = self.inner[k]; p = moved[0][2]
            if z: self.sets += [dict(z, pa=np.full(len(z['pa']), p, 'i4'), pb=np.full(len(z['pb']), p, 'i4'), inner=np.ones(len(z['pa']), 'u1'))] + ([dict(z, pa=z['pa'] * 0, pb=z['pb'] * 0)] if k not in self.once else []); self.once.add(k)
        Q.free()

    def add(self, X, own, pose, tri, Q, skip, alone=None):
        """weighs the pairs and keeps those that count; alone: seen with nothing else around -> how many it kept"""
        S = alone or self.S
        a, b = X['ta'], X['tb']; ea, eb = own[a], own[b]
        k = ~((X['tie'] == 1) & (self.mat[ea] == self.mat[eb])) & ~self.never[ea, eb]
        X, a, b, ea, eb = X[k], a[k], b[k], ea[k], eb[k]
        # its weights, band by band
        W = np.zeros((len(X), BANDS), 'f4'); c = 0
        for v, bands in enumerate(self.bands):
            before = 0; far, w = self.views[v][:2]; wide = np.where(X['par'] == 1, 1e9, 1 / np.maximum(X['sine'], .01))
            for h, (at, _need) in enumerate(bands):
                # two that meet at an angle: the line where they meet moves. That counts as far as one can see it (a pixel: 1 / PIXELS of the distance)
                seen = np.clip(self.top[at] * wide / (1.5 * far / PIXELS), .05, 1)
                W[:, c + h] = np.where(X['tie'] == 1, X['ar'][:, at] if not h else 0, X['ar'][:, at] - before) * w * seen; before = X['ar'][:, at]
            W[X['par'] == 0, c] *= .5      # less than a step between them: the one or the other
            c += len(bands)
        W = np.maximum(W, 0); k = W.sum(1) > (TINY if Q is None else 2.5 * TINY); X, W, a, b, ea, eb = X[k], W[k], a[k], b[k], ea[k], eb[k]; ka, kb = self.key[ea], self.key[eb]; c = [0, len(self.bands[0])]
        # where a lift might be needed: asked first; of the rest only what has to do with those counts
        k = (W[:, c].sum(1) > 1e-5) & (ka != kb); look(S, Q, skip, X, np.nonzero(k)[0]); self.hot[ka[k & (X['vis'] == 1)]] = True; lazy = Q is None and not alone
        if Q is not None and not (k & (X['vis'] == 1)).any() and not (self.hot[ka] | self.hot[kb]).any(): return 0      # nowhere near anything, and drawn as it is
        if lazy:
            for _ in range(3): self.hot[ka[self.hot[kb] & (X['par'] == 1) & (X['vis'] != 0) & (W[:, :2].sum(1) > 1e-5)]] = True
        else: look(S, Q, skip, X, np.nonzero(X['vis'] < 0)[0]); W *= np.where(X['vis'] == 1, 1, HIDDEN).astype('f4')[:, None]
        k = np.ones(len(X), bool) if lazy else W.sum(1) > TINY; z = dict(lazy=lazy, inner=np.zeros(int(k.sum()), 'u1'), X=X[k] if lazy else None, W=W[k], ka=ka[k].astype('i4'), kb=kb[k].astype('i4'), par=X['par'][k] == 1, tie=X['tie'][k] == 1, near=W[k, :2].sum(1) > 1e-5, sa=X['sa'][k].astype('i1'), sb=X['sb'][k].astype('i1'))
        z.update(pa=pose[a[k]], pb=pose[b[k]], ua=tri[a[k]], ub=tri[b[k]], ea=(ea[k] if self.plain else ea[k] * 0 - 1).astype('i4'), eb=eb[k].astype('i4'), oa=ea[k].astype('i4'), ob=eb[k].astype('i4')); self.sets.append(z); return len(z['ka'])

    def ready(self):
        """puts the pairs found together, those that count -> self.P: what solve() works on, and goes on from when more are added (liftlab.py)"""
        L = self.sets; hot, nk = self.hot, len(self.hot)
        for _ in range(3):                                          # and what lies on those
            for s in L: hot[s['ka'][hot[s['kb']] & s['par'] & s['near']]] = True
        for s in L:
            k = hot[s['ka']] | hot[s['kb']]
            if s['lazy']: X = s['X']; look(self.S, None, None, X, np.nonzero(k & (X['vis'] < 0))[0]); s['W'] *= np.where(X['vis'] == 1, 1, HIDDEN).astype('f4')[:, None]; k &= s['W'].sum(1) > TINY
            for c in ('ka', 'kb', 'pa', 'pb', 'ua', 'ub', 'sa', 'sb', 'ea', 'eb', 'oa', 'ob', 'inner', 'tie', 'W'): s[c] = s[c][k]
            s['X'] = None
        cat = lambda c: np.concatenate([s.pop(c) for s in L]); ka, kb, pa, pb, ua, ub, sa, sb, W = (cat(c) for c in ('ka', 'kb', 'pa', 'pb', 'ua', 'ub', 'sa', 'sb', 'W')); na, nb, oa, ob, inner, tie = cat('ea'), cat('eb'), cat('oa'), cat('ob'), cat('inner') > 0, cat('tie'); L.clear(); ka, kb = ka.astype('i8'), kb.astype('i8')
        self.T0, self.T0own = self.S.T, self.S.owner; self.S.free(); self.np_ = max([n + 1 for s in self.sit.values() for n in s], default=1); self.C = 3 + 2 * max((len(self.shape(q)[0]) for _i, q in self.E), default=1)
        self.P = types.SimpleNamespace(ka=ka, kb=kb, pa=pa, pb=pb, ua=ua, ub=ub, sa=sa, sb=sb, W=W, na=na, nb=nb, oa=oa, ob=ob, inner=inner, tie=tie, W0=W.copy(), g=np.ones(len(ka), 'f4')); self.fed = {}      # W0: what the geometry says, g: how often that counts now
        self.seat, self.faces, self.planes = {}, {}, {}; self.stands, self.standing, self.stand = np.full(len(self.E) * self.np_ + 1, -1, 'i8'), 0, np.empty((1000, 3, 3), 'f4'); self.apart = np.zeros(nk * self.np_, bool); self.sided = np.zeros(nk, bool); self.out = np.zeros(0, 'i8'); self.n = {}; self.next = {}; self.hist = []; self.over = []
        self.raised = np.zeros(len(ka), bool); self.round_ = self.raised; self.pieces, self.tried, self.count, self.seen, self.wide, self.loose = {}, set(), 0, {}, set(), set()      # pairs that pictures showed, and with those around them; the covers (cover()), the pairs one was looked for, how many pairs there were then; loose: what parts shared until split() took some out

    def solve(self, rounds=ROUNDS, wide=False):
        """wide: all of it is worked on, not only what is near what pictures showed (best())"""
        P, hot, nk, np_, C = self.P, self.hot, len(self.hot), self.np_, self.C; ka, kb, pa, pb, ua, ub, sa, sb, na, nb, inner = P.ka, P.kb, P.pa, P.pb, P.ua, P.ub, P.sa, P.sb, P.na, P.nb, P.inner
        # a variable: a part in a pose; or one side of it; or a triangle's side, taken out of it. Only where something stays wrong it goes that far
        full = lambda k, p, u, s_: (k * np_ + p) * C + 3 + 2 * u.astype('i8') + s_
        # All poses of an object share their lifts (number 0) but those in which that goes wrong: apart
        xa, xb, W_ = ka * np_ + pa, kb * np_ + pb, P.W; apart = self.apart; live = pa + pb > 0

        limit = np.full(nk * np_, 4 * SPLIT)                         # one it only passes through may be a little more wrong than one it stays in
        for i in self.anims:
            for q in {n for a, b, n in self.when[i] if b - a >= STAY}:
                for e in self.of[i]: limit[int(self.key[e]) * np_ + q] = SPLIT / 2

        def number():
            qa, qb = np.where(apart[xa], pa, 0), np.where(apart[xb], pb, 0); W = np.where(inner & ~apart[xa] & ~apart[xb], 0, 1).astype('f4')[:, None] * W_ if inner.any() else W_
            return full(ka, qa, ua, sa), full(kb, qb, ub, sb), [(ka * np_ + qa) * C, (kb * np_ + qb) * C], W, W[:, self.need <= 0].sum(1)
        fa, fb, T0, W, m = number()
        sided, out, old = self.sided, self.out, self.n; a, b = self.beside(out); k = (a < b) & np.isin(b, out); join = a[k], b[k]; spot = None; left = rounds; firm = self.opaque(); count = np.zeros(nk)
        for e, k in enumerate(self.key.tolist()): count[k] = len(self.shape(self.E[e][1])[0])
        last = 1e9; tries = 0
        for again in range(3):
            while True:
                left -= 1; go = left > 0
                t0 = time.time(); isa, isb = (np.isin(f, out) for f in (fa, fb))
                a = np.where(isa, fa, T0[0] + np.where(sided[ka], 1 + sa, 0)); b = np.where(isb, fb, T0[1] + np.where(sided[kb], 1 + sb, 0))
                V, inv = np.unique(np.concatenate([a, b, T0[0] + np.where(sided[ka], 1 + sa, 0), T0[1] + np.where(sided[kb], 1 + sb, 0), out, out - out % C + np.where(sided[out // C // np_], 1 + (out % C - 1) % 2, 0)]), return_inverse=True); inv = inv.ravel(); ia, ib = inv[:len(a)], inv[len(a):2 * len(a)]; k = ia != ib
                E, ei = np.unique(ia[k].astype('i8') * len(V) + ib[k], return_inverse=True); w = np.zeros((len(E), BANDS)); ei = ei.ravel()
                for c in range(BANDS): w[:, c] = np.bincount(ei, W[k, c].astype('f8'), len(E))
                ea, eb = E // len(V), E % len(V); real = len(ea); vk, vp, vc = V // C // np_, V // C % np_, V % C
                # what costs nothing stays alike: a triangle and its part, the two sides, the poses (fewer meshes, fewer changes)
                at = lambda x: np.searchsorted(V, x); one = vc >= 3; g = V - vc + np.where(sided[vk], 1 + (vc - 1) % 2, 0); ties = [(np.nonzero(one)[0], at(g[one]), ALIKE)]; h = np.nonzero(one & (vc % 2 == 1))[0]; y = at(V[h] + 1); z = V[np.minimum(y, len(V) - 1)] == V[h] + 1; ties.append((h[z], y[z], ALIKE))
                for ok, other, x in ((vc == 1, V + 1, ALIKE * (5 + SIDE * count[vk])), ((vp > 0) & ~one, V - vp * C, ALIKE)):
                    h = np.nonzero(ok)[0]; y = at(other[h]); z = V[np.minimum(y, len(V) - 1)] == other[h]; ties.append((h[z], y[z], x if np.isscalar(x) else x[h[z]]))
                x, y = (at(j) for j in join); ties.append((x, y, ALIKE))
                tie = [np.concatenate([np.concatenate([x, y]) for x, y, _c in ties]), np.concatenate([np.concatenate([y, x]) for x, y, _c in ties]),
                       np.concatenate([np.tile(np.broadcast_to(np.asarray(c, 'f8'), len(x)), 2) for x, _y, c in ties])[:, None] * ((self.need == 0) & (np.arange(BANDS) < len(self.bands[0])))]
                ea, eb, w = (np.concatenate(z) for z in zip((ea, eb, w), tie))
                fresh = np.array([v not in old for v in V.tolist()], bool) | np.isin(vk, list(self.loose)); r = np.nonzero(self.round_)[0]; fresh[ia[r]] = fresh[ib[r]] = True
                n = np.array([next((old[z] for z in (v, h, v - c, v - q * C, h - q * C, v - c - q * C) if z in old), 0) for v, h, c, q in zip(V.tolist(), g.tolist(), vc.tolist(), vp.tolist())], 'i4')
                self.best(n, ea, eb, w, ~hot[vk], CAP, bool(self.raised.any()), None if wide else fresh); old = dict(zip(V.tolist(), n.tolist()))
                d = n[ia] - n[ib]; cost = np.zeros(len(d))
                for c in range(BANDS): cost += np.where(d < self.need[c], W[:, c], 0)
                cost[~k] = 0; self.hist.append((len(V), len(E), round(float(cost.sum()), 4), round(time.time() - t0, 1)))
                tries += 1; seen = cost if not self.raised.any() else np.where(self.round_, cost, 0)      # once there are pictures: only around what they showed
                wrong = np.bincount(ka, seen, nk) + np.bincount(kb, seen, nk); more = (wrong > SPLIT) & hot & ~sided
                if tries < 4 and live.any():
                    l = live & ~inner; z = (np.bincount(xa[l], seen[l], nk * np_) + np.bincount(xb[l], seen[l], nk * np_) > limit) & ~apart & hot[np.arange(nk * np_) // np_]; z[::np_] = False
                    if z.any(): apart |= z; fa, fb, T0, W, m = number(); sided |= more; continue
                if tries < 4 and more.any(): sided |= more; continue
                spot = np.unique(T0[0] * (len(self.E) * np_ + 1) + T0[1] // C, return_inverse=True)[1].ravel() if spot is None else spot; bad = (cost > ALIKE / 2) & (np.bincount(spot, cost)[spot] > 5 * ALIKE) & (self.round_ if self.raised.any() else True); new = np.unique(np.concatenate([fa[bad & hot[ka]], fb[bad & hot[kb]]]))
                x, y = np.isin(fa, new), np.isin(fb, new); new = np.unique(np.concatenate([new, fa[y & (m > 1e-4) & hot[ka]], fb[x & (m > 1e-4) & hot[kb]]]))      # and what lies over and under these
                new = np.union1d(new, self.beside(new)[1]); new = np.setdiff1d(new, out)
                if not go or not len(new) or cost.sum() < 1e-3 or cost.sum() > .98 * last: break
                last = cost.sum()
                out = np.union1d(out, new); a, b = self.beside(out); k = (a < b) & np.isin(b, out); join = a[k], b[k]
            self.n, self.sided, self.out = old, sided, out
            cost = self.cover(np.nonzero((cost > COVER[int(self.raised.any())]) & (na >= 0) & (nb >= 0) & (ka != kb))[0], cost, firm, na, nb, pa, pb, ua, ub, sa, sb, fa, fb, ia, ib, k, W, V, n, tie, np.ascontiguousarray(~hot[vk], 'u1'), wide)
            new = np.setdiff1d(np.fromiter(self.wish, 'i8', len(self.wish)), out)      # what was in the way of a cover, as part of something larger
            if not len(new): break
            out = np.union1d(out, np.union1d(new, self.beside(new)[1])); a, b = self.beside(out); k = (a < b) & np.isin(b, out); join = a[k], b[k]; left = 1; last = 1e9
        self.out = out; self.cost = cost; self.loose.clear()

    def best(self, n, a, b, w, fixed, cap, warm, near=None):
        """the lifts n that leave the least wrong; warm: a change counts too, and only what is near (variables) is worked on, with REACH steps around it:
        the rest was at its best before. Where the outermost of these change, it goes on from there"""
        if warm and near is not None:
            near = near.copy(); home = n.copy()
            for _ in range(20):
                was = near.copy()
                for _k in range(REACH): was = near.copy(); t = near[a] | near[b]; near[a[t]] = True; near[b[t]] = True      # was: all but the outermost
                if near.all(): break
                t = np.nonzero(was[a] | was[b])[0]; v = np.nonzero(near)[0]; to = np.zeros(len(n), 'i4'); to[v] = np.arange(len(v)); m = n[v].astype('i4'); f = np.asarray(fixed, bool)[v] | ~was[v]
                self.best(m, to[a[t]], to[b[t]], w[t], f, cap, warm); moved = v[m != n[v]]; n[v] = m; rim = np.zeros(len(n), bool); rim[moved] = True; t = rim[a] | rim[b]; e = np.zeros(len(n), bool); e[a[t]] = True; e[b[t]] = True
                if not (e & ~was).any(): return                     # nothing that touches what stayed out has changed
            n[:] = home
        a, b, w, m, fixed = (np.ascontiguousarray(x, t) for x, t in ((a, 'i4'), (b, 'i4'), (w, 'f4'), (n, 'i4'), (fixed, 'u1'))); high = np.ascontiguousarray(HIGH[:cap + 1], 'f8')
        fastlib.lib.lsw_lift_solve(len(m), len(a), _at(a), _at(b), _at(w), _at(self.need), BANDS, _at(fixed), _at(high), STILL if warm else 0.0, cap, _at(m)); n[:] = m

    def alone(self, ea, pa, eb, pb):
        """pairs of entries in poses: is it one object by itself, all its poses alike? That is looked at as it rests"""
        inst = np.array([i for i, _q in self.E]); return (inst[ea] == inst[eb]) & (pa == pb) & ~self.apart[self.key[ea] * self.np_ + pa] & ~self.apart[self.key[eb] * self.np_ + pb]

    def feed(self, rows, covers, seen, boost=0.0):
        """what pictures of the result showed, and how much what the geometry says of these triangles counts more now (w: where on the cover's triangle, the weights of its corners) (liftlab.py). rows: arrays na, pa, ua, sa (what is to be in front), nb, pb, ub, sb, W by band, ka_, kb_: the entries;
        covers: {(A, B) of a cover: [(is the cover to be in front, ('t', entry, pose, triangle, side), W, w)]}; seen: {(A, B): [where A was to be in front of B, w]}"""
        P = self.P; z = types.SimpleNamespace(**rows); self.split(np.concatenate([z.ka_, z.kb_])); z.oa, z.ob = z.ka_, z.kb_; z.ka, z.kb = self.key[z.ka_], self.key[z.kb_]; z.inner = np.zeros(len(z.na), bool); z.tie = z.inner; self.hot[z.ka] = self.hot[z.kb] = True
        # known pairs weigh more from now on, others are new. Only what is wrong now is worked on: what was put right before keeps its weight and stays as it is
        self.raised = np.zeros_like(self.raised); self.forget()
        M = (len(self.E) + 1, self.np_, self.C, 2); code = lambda e, p, u, t: (((e.astype('u8') + 1) * M[0 + 1] + p.astype('u8')) * M[2] + u.astype('u8')) * M[3] + t.astype('u8'); full = lambda o: code(o.na, o.pa, o.ua, o.sa) * np.uint64(0x9E3779B97F4A7C15) ^ code(o.nb, o.pb, o.ub, o.sb)
        have = full(P); back = types.SimpleNamespace(**{a + 'ab'[i]: getattr(z, a + 'ba'[i]) for a in 'npus' for i in (0, 1)}); no = P.tie & np.isin(have, full(back)); P.W[no] = 0; P.W0[no] = 0      # it had been taken for one place, where what is drawn later wins: it is not
        o = np.argsort(have, kind='stable'); have = have[o]; f = full(z); f, g = np.unique(f, return_inverse=True); g = g.ravel(); w = np.zeros((len(f), BANDS), 'f4'); np.add.at(w, g, z.W); first = np.unique(g, return_index=True)[1]
        at = np.minimum(np.searchsorted(have, f), max(len(have) - 1, 0)); old = have[at] == f if len(have) else np.zeros(len(f), bool); P.W[o[at[old]]] += w[old]; self.raised[o[at[old]]] = True; z.W = np.zeros_like(z.W); z.W[first] = w; new = first[~old]
        z.W0 = np.zeros_like(z.W); z.g = np.ones(len(z.W), 'f4')
        for c, v in vars(P).items(): setattr(P, c, np.concatenate([v, np.asarray(getattr(z, c)[new], v.dtype).reshape((-1,) + v.shape[1:])]))
        self.raised = np.concatenate([self.raised, np.ones(len(new), bool)])
        a, b = ((k.astype('i8') * self.np_ + q) * self.C + u for k, q, u in ((P.ka, P.pa, P.ua), (P.kb, P.pb, P.ub))); T = np.unique(np.concatenate([a[self.raised], b[self.raised]])); self.round_ = self.raised | np.isin(a, T) & np.isin(b, T)
        k = np.nonzero(self.round_ & (P.g < 1 + boost))[0]; P.W[k] += P.W0[k] * (1 + boost - P.g[k])[:, None]; P.g[k] = 1 + boost      # or what is put right in one place goes wrong beside it
        for c, L in covers.items(): self.fed.setdefault(c, []).extend(L)
        for c, L in seen.items(): self.seen.setdefault(c, []).extend(L); self.wide.add(c)      # wide: pairs whose cover has to reach further now

    def parted(self, key):
        """back at the lifts of an earlier round, when the entries shared them as in key: those with lifts of their own since then start from the shared ones"""
        C, np_ = self.C, self.np_; m = len(self.sided); src = np.zeros(len(self.hot) - m, 'i8'); own = np.nonzero(self.key != key)[0]; own = own[self.key[own] >= m]; src[self.key[own] - m] = key[own]
        if not len(src): return
        self.loose |= set(src.tolist())
        V, N = np.array(list(self.n), 'i8'), list(self.n.values()); K, O = V // C // np_, self.out // C // np_; out = [self.out]
        for i, k in enumerate(src.tolist()): by = (m + i - k) * np_ * C; out.append(self.out[O == k] + by); self.n.update({int(V[j]) + by: N[j] for j in np.nonzero(K == k)[0].tolist()})
        self.out = np.unique(np.concatenate(out)); self.sided = np.concatenate([self.sided, self.sided[src]]); self.apart = np.concatenate([self.apart, self.apart.reshape(-1, np_)[src].ravel()])

    def split(self, ents):
        """of parts that stand at several places those that pictures showed to be wrong get lifts of their own"""
        P = self.P; many = np.bincount(self.key, minlength=len(self.hot)); C, np_ = self.C, self.np_; V, N = np.array(list(self.n), 'i8'), list(self.n.values()); K = V // C // np_; new = {}
        for e in np.unique(ents).tolist():
            k = int(self.key[e])
            if many[k] < 2: continue
            many[k] -= 1; self.loose.add(k); to = len(self.hot); self.key[e] = to; new[e] = to; self.hot, self.sided = np.append(self.hot, self.hot[k]), np.append(self.sided, self.sided[k]); self.apart = np.concatenate([self.apart, self.apart[k * np_:(k + 1) * np_]])
            by = (to - k) * np_ * C; self.out = np.union1d(self.out, self.out[self.out // C // np_ == k] + by); self.n.update({int(V[j]) + by: N[j] for j in np.nonzero(K == k)[0].tolist()})
        if new:
            to = np.full(len(self.E), -1, 'i8'); to[list(new)] = list(new.values())
            for k, o in ((P.ka, P.oa), (P.kb, P.ob)): at = to[o] >= 0; k[at] = to[o[at]]

    def opaque(self):
        """the entries a part of which may be drawn a second time: they write depth, so what is drawn first there, and nearer, keeps the other out"""
        if self.firm is None: self.firm = np.array([bool(self.mats[m].get('writes', not self.clear[e])) for e, m in enumerate(self.mat)], bool)
        return self.firm

    def may(self, firm, a, b):
        """may entries a have covers over entries b? What writes no depth is not drawn twice but taken apart (tiles()): only where neither ever moves"""
        if self.still is None: self.still = np.array([i not in self.anims for i, _q in self.E])
        return firm[a] | self.still[a] & self.still[b]

    def tiles(self):
        """parts that write no depth, where they have covers: {entry: {(triangle, side): [(number of the cover, or None: of the part itself, polygon)]}}. The highest
        cover has its place first; the pieces together are the triangle, once"""
        if self.tiled[0] is not self.over:
            firm = self.opaque(); own = {}; out = {}
            for n, ((e, p, u, s), _B, up, G) in enumerate(self.over):
                if not firm[e] and up > self.lift(e, p)[u, s]: own.setdefault((e, p, u, s), []).append((up, n, G))
            for (e, p, u, s), L in own.items():
                L.sort(key=lambda x: (-x[0], x[1])); old = self.apart_.get((e, p, u, s))      # the same covers in the same order: the same pieces
                if old and len(old[0]) == len(L) and all(a is b for a, (_u, _n, b) in zip(old[0], L)): out.setdefault(e, {})[u, s] = [(None if k is None else L[k][1], g) for k, g in old[1]]; continue
                T = self.face(e, p, u); N = upright(T, 0); rest = [list(zip(T, CORNERS))]; got = []
                for n, (_up, _n, G) in enumerate(L):
                    for g in G:
                        c = tuple(sum(q[0][k] for q in g) / len(g) for k in range(3)); H = []
                        for (a, _w), (b, _x) in zip(g, g[1:] + g[:1]):
                            v = cross(N, minus(b, a)); l = math.sqrt(inner(v, v))
                            if l > 1e-7: v = tuple(x / l for x in v); v = v if inner(v, minus(c, a)) > 0 else tuple(-x for x in v); H.append((v, inner(v, a)))
                        got += [(n, q) for q in (within(q, H) for q in rest) if tri_area(q) > 1e-9]; rest = [z for q in rest for z in without(q, H, 1e-9)]      # next to nothing is lost
                got = joined(got + [(None, q) for q in rest], N); self.apart_[e, p, u, s] = [G for _up, _n, G in L], got; out.setdefault(e, {})[u, s] = [(None if k is None else L[k][1], g) for k, g in got]
            self.tiled = self.over, out
        return self.tiled[1]

    def choose(self, bad, cost, ok, na, nb, fa, fb):
        """two surfaces that go through each other at a small angle, or a large one that needs different lifts at different places: no lifts are right.
        The front one is drawn once more where it is in front (covers()). bad: pairs that stay wrong -> the pairs to be put right that way"""
        k = self.may(ok, na[bad], nb[bad]); out = set(bad[k].tolist()); rest = bad[~k & self.may(ok, nb[bad], na[bad])]
        if len(rest):                                               # the front one is blended: then the other is, where that is in front
            want = {(int(fb[x]), int(fa[x]), int(nb[x]), int(na[x])) for x in rest}; k = np.nonzero(np.isin(fa, fb[rest]) & np.isin(fb, fa[rest]))[0]
            out |= {x for x, *q in zip(k.tolist(), fa[k].tolist(), fb[k].tolist(), na[k].tolist(), nb[k].tolist()) if tuple(q) in want}
        return np.array(sorted(out), 'i8')

    def region(self, A, B):
        """where A (entry, pose, triangle, side) is in front of B -> [(corner, its weights)]"""
        T, O = self.face(*A[:3]), self.face(*B[:3]); N, M = upright(T, A[3]), upright(O, B[3])
        look = N[0] + M[0], N[1] + M[1], N[2] + M[2]; d = inner(M, O[0]); g = within(list(zip(T, CORNERS)), [(M, d)] + sides(O, look, RIM[1])); high = max((inner(M, p) - d for p, _w in g), default=0.0)
        rim = min(max(RIM[0], 1.5 * high), RIM[1]); L = self.seen.get((A, B), ())      # and as far as pictures showed it to be
        if L:
            H = sides(O, look, 0); d -= max([d - inner(M, spot(T, w)) + .002 for w in L] + [0.0]); rim = max([rim] + [d_ - inner(n_, spot(T, w)) + .006 for w in L for n_, d_ in H])
        return within(list(zip(T, CORNERS)), [(M, d)] + sides(O, look, rim))

    def over_it(self, T, X, side):
        """where the side of triangle X is in front of T: planes. Both: (entry, pose, triangle)"""
        k = T, X, side
        if k not in self.planes: t, x = self.face(*T), self.face(*X); M = upright(x, 1 - side); self.planes[k] = [(M, inner(M, x[0]))] + sides(x, upright(t, 0), 0)
        return self.planes[k]

    def face(self, e, p, u):
        """one triangle's corners in the world"""
        k = e, p, u
        if k not in self.faces: self.faces[k] = tuple(map(tuple, self.corner(e, p)[u].tolist()))
        return self.faces[k]

    def seats(self, e, p):
        """where in self.stand the triangles of the entries e in their poses p begin"""
        k = e.astype('i8') * self.np_ + p; new = np.unique(k[self.stands[k] < 0]) if len(k) else k
        if len(new):
            L = [self.corner(*divmod(int(x), self.np_)) for x in new]; n = [len(t) for t in L]; self.stands[new] = self.standing + np.cumsum([0] + n[:-1]); self.standing += sum(n)
            while self.standing > len(self.stand): self.stand = np.concatenate([self.stand, np.empty((max(len(self.stand), 1000), 3, 3), 'f4')])
            self.stand[self.standing - sum(n):self.standing] = np.concatenate(L)
        return self.stands[k]

    def corner(self, e, p):
        """the triangles of entry e in pose p, in the world"""
        k = e, p
        if k not in self.seat: (i, q) = self.E[e]; m = self.matrix(i, self.sit[i][p]) if i in self.anims else self.insts[i]['m']; self.seat[k] = self.world(q, m).astype('f8')
        return self.seat[k]

    def cover(self, bad, cost, firm, na, nb, pa, pb, ua, ub, sa, sb, fa, fb, ia, ib, k, W, V, n, tie, fixed, wide=False):
        """Two surfaces that go through each other at a small angle: no lifts are right. The front one is drawn once more where it is in front, each such
        cover with a lift of its own: solved together with the others. One that costs more than it gains is cut in two, where it is in the way of
        something and where not; a piece that is of no use is left out again. Once there are covers they stay, and only what pictures showed since
        (feed()) changes: what is right must not move -> what stays wrong"""
        hot = self.round_; warm = bool(hot.any()); order = np.argsort(fb, kind='stable'); sort = fb[order]; best = None; W0 = W; self.wish = set(); nv = len(V); cut = []; stuck = set(); plain = np.where(k, self.now(n, ia, ib, W0), 0)
        can = self.may(firm, na, nb)
        C, of, known, start = {}, {}, {x for x in self.tried if not hot[x]} if warm else set(), {}                                # piece: (pair, its number) -> [polygons, what lies over it, its share of the place, cuts]; pair -> its pieces; pairs tried
        who = lambda x, f: tuple(int(v[x]) for v in ((na, pa, ua, sa) if f else (nb, pb, ub, sb)))

        def both(xs):
            """the pairs that say of the same two triangles that the other one is in front (elsewhere). With a cover for each of the two both can stay low"""
            if not len(xs): return []
            k = np.nonzero(np.isin(fa, fb[xs]) & np.isin(fb, fa[xs]) & (W0[:, 0] > COVER[1]) & (na >= 0) & (nb >= 0))[0]; want = {(who(x, 0), who(x, 1)) for x in xs.tolist()}; return [y for y in k.tolist() if can[y] and (who(y, 1), who(y, 0)) in want]

        def front(x, y):
            """where y's front one is in front of x's: planes"""
            return self.over_it((int(na[x]), int(pa[x]), int(ua[x])), (int(na[y]), int(pa[y]), int(ua[y])), int(sa[y]))

        def held(x):
            """pair x stays wrong, with a cover too: the other one is up for the sake of something else. The pairs that keep it up: with covers there it can be low"""
            y = np.nonzero(fa == fb[x])[0]; y = y[(na[y] >= 0) & (nb[y] >= 0) & can[y]]; d = int(n[ia[x]]) - 1 - n[ib[y]]
            v = sum(np.where(d < self.need[c], W0[y, c], 0) for c in range(BANDS)); o = np.argsort(-v, kind='stable')[:8]; return [int(y[j]) for j in o if v[j] > LEAST]

        def apart(g, planes):
            """polygons -> what of them is within any of the lots of planes, and what is not"""
            had = []
            for H in planes:
                if len(g) > 12: break
                got = [within(q, H) for q in g]
                if sum(map(tri_area, got)) > TINY: had += [q for q in got if tri_area(q) > TINY]; g = [z for q, t in zip(g, got) for z in (without(q, H) if tri_area(t) > TINY else [q])]
            return had, g

        def above(x, g, over):
            """what lies over the polygons of pair x, and how much of what is over the whole triangle"""
            o = np.array(over, 'i8'); k = na[o] >= 0 if len(o) else np.zeros(0, bool); L = [(y, 1.0) for y in o[~k].tolist()] if len(o) else []; o = o[k]
            if not len(o): return L
            f = np.empty(len(o)); c = np.array([p for q in g for p, _w in q]); n_ = np.array([len(q) for q in g], 'i4'); X = np.ascontiguousarray(self.seats(na[o], pa[o]) + ua[o], 'i8'); z = np.ascontiguousarray(sa[o], 'u1')
            t = int(self.seats(na[x:x + 1], pa[x:x + 1])[0] + ua[x]); fastlib.lib.lsw_lift_share(_at(self.stand), t, _at(X), _at(z), len(o), _at(c), _at(n_), len(n_), _at(f))
            return L + [(y, h) for y, h in zip(o.tolist(), f.tolist()) if h > .01]

        def put(x, g, over, share, cuts):
            self.last = getattr(self, 'last', 0) + 1; c = x, self.last; of.setdefault(x, []).append(c); C[c] = [g, above(x, g, over), share, cuts]

        def at_(x, q, beside=.02):
            """which piece of pair x is at the point q or that close beside it, or None"""
            c = max(((inside(q, g), c) for c in of.get(x, ()) if c in C for g in C[c][0]), default=(-1, None)); return c[1] if c[0] > -beside else None

        if warm:
            late = {}                                               # pairs found since then, by what they lie over
            for y in range(self.count, len(na)): late.setdefault(who(y, 0), []).append(y)
            for c, (g, L, share, cuts, up) in self.pieces.items():
                key = who(c[0], 1), who(c[0], 0)
                if key in self.wide and any(all(inside(spot(self.face(*key[0][:3]), w), q) < -1e-4 for q in (q for d, z in self.pieces.items() if d[0] == c[0] for q in z[0])) for w in self.seen[key]): known.discard(c[0]); continue      # anew
                y = late.get(who(c[0], 1)); known.add(c[0]); of.setdefault(c[0], []).append(c); C[c] = [g, L + above(c[0], g, y) if y else list(L), share, cuts]; start[c] = up
        self.wide.clear(); pair = {}; must = set()                                     # what is in the way of a cover may need one itself, over the same surface
        if self.fed:
            code = lambda e, p, u: (e * self.np_ + p) * self.C + u
            for x in np.nonzero((na >= 0) & np.isin(code(nb.astype('i8'), pb.astype('i8'), ub), np.array([code(*A[:3]) for A, _B in self.fed], 'i8')))[0].tolist(): pair[who(x, 1), who(x, 0)] = x
        for turn in range(COVERS):
            fresh = 0; now = set(must); must.clear()
            pick = self.choose(bad[self.raised[bad] | (BESIDE & hot[bad] & (cost[bad] > LEAST * self.P.g[bad]))] if warm else bad, cost, firm, na, nb, fa, fb)
            for x in pick.tolist() + [y for y in both(pick) if y not in set(pick.tolist())] + sorted(now):
                if x in known: continue
                known.add(x); g = self.region(who(x, 1), who(x, 0))
                if len(g) < 3 or tri_area(g) < 5e-5: continue
                over = [y for y in order[np.searchsorted(sort, fa[x]):np.searchsorted(sort, fa[x], 'right')].tolist() if W0[y].sum() > TINY]      # what lies over the triangle
                # no cover where nothing of it is to be seen: under something that faces the same way (what stands at an angle is not in front for all cameras)
                N = upright(self.face(*who(x, 1)[:3]), sa[x]); g = apart([g], [slim(front(x, y)) for y in over if na[y] >= 0 and not self.clear[na[y]] and pa[y] == 0 == pa[x] and inner(N, upright(self.face(*who(y, 1)[:3]), sa[y])) > .97])[1] if (who(x, 1), who(x, 0)) not in self.seen else [g]
                if sum(map(tri_area, g)) < 5e-5: continue
                put(x, g, over, 1.0, 0); fresh += 1
            if not C or (turn and not fresh and not drop and not cut): break
            at = {c: nv + j for j, c in enumerate(C)}; W = W0.copy(); name = {(who(x, 1), who(x, 0)): x for x in of}; here = {x: [c for c in L if c in C] for x, L in of.items()}
            for x, L in here.items(): W[x] = W0[x] * max(0.0, 1 - sum(C[c][2] for c in L))
            xa, xb, xw, xo = [], [], [], []; ya, yb, yw, yo = [], [], [], []; za, zw, zo = [], [], []      # y: what a piece over another one is good for; z: where pictures showed that it is needed
            for c, (_g, L, share, _n) in C.items():
                x = c[0]; j = at[c] - nv; xa.append(at[c]); xb.append(ib[x]); xw.append(W0[x] * share); xo.append(j)
                for y, f in L:
                    z = here.get(y) or (); some = 0
                    for d in z: some += C[d][2]; xa.append(at[d]); xb.append(at[c]); xw.append(W0[y] * (f * C[d][2])); xo.append(j); ya.append(ia[y]); yb.append(at[c]); yw.append(xw[-1]); yo.append(at[d] - nv)
                    if some < .99: xa.append(ia[y]); xb.append(at[c]); xw.append(W0[y] * (f * (1 - some))); xo.append(j)
            for key, L in self.fed.items():
                x = name.get(key)
                if x is None: continue
                for up, z, w_, w in L:
                    p = spot(self.face(*key[0][:3]), w); c = at_(x, p, 1e-4 if up else .02)      # what is not covered is not right, however close
                    if c is None: W[x] += w_ if up else 0; continue
                    if up: za.append(x); zw.append(w_); zo.append(at[c] - nv)
                    y = self.place(V, *z[1:]); d = None if up else at_(pair.get((z[1:5], key[0]), -1), p)
                    if d is not None: ya.append(y); yb.append(at[c]); yw.append(w_); yo.append(at[d] - nv); y = at[d]
                    if y >= 0: xa.append(at[c] if up else y); xb.append(y if up else at[c]); xw.append(w_); xo.append(at[c] - nv)
            E, ei = np.unique(ia[k].astype('i8') * nv + ib[k], return_inverse=True); ei = ei.ravel(); w = np.stack([np.bincount(ei, W[k, c].astype('f8'), len(E)) for c in range(BANDS)], 1)
            xa, xb, xw = np.array(xa, 'i4'), np.array(xb, 'i4'), np.array(xw, 'f8'); ea, eb, ew = np.concatenate([E // nv, tie[0], xa]), np.concatenate([E % nv, tie[1], xb]), np.concatenate([w, tie[2], xw])
            m = np.concatenate([n[:nv], np.array([start[c] if c in start else min(CAP + 1, max(n[ib[c[0]]] + 1, n[ia[c[0]]])) for c in C], 'i4')]).astype('i4'); fx = np.concatenate([fixed, np.zeros(len(C), 'u1')]); r = np.zeros(len(m), bool); r[ia[hot]] = r[ib[hot]] = True; r[nv:] = True; h = [*of, *(c[0] for c in self.pieces)]; r[ia[h]] = r[ib[h]] = True; self.best(m, ea, eb, ew, fx, CAP + 1, warm, None if wide else r); wrong = lambda d, w_: sum(np.where(d < self.need[c], w_[:, c], 0) for c in range(BANDS)).astype('f8')
            own = np.zeros(len(C)); np.add.at(own, np.array(xo, 'i4'), wrong(m[xa] - m[xb], xw)); xs = [x for x, _j in C]
            was = wrong(m[ia[xs]] - m[ib[xs]], W0[xs]) * np.array([c[2] for c in C.values()])
            if ya: y_ = np.array(ya, 'i4'); np.add.at(was, np.array(yo, 'i4'), np.where(y_ >= 0, wrong(m[y_] - m[np.array(yb, 'i4')], np.array(yw, 'f8')), 0))
            if za: np.add.at(was, np.array(zo, 'i4'), wrong(m[ia[za]] - m[ib[za]], np.array(zw, 'f8')))
            open_ = [not warm or bool(hot[x]) for x in xs]; drop = [c for c, o, z, q in zip(C, own, was, open_) if q and o > .7 * z]; slight = {c for c, z, q in zip(C, was, open_) if q and z < LEAST * self.P.g[c[0]] and not self.raised[c[0]]}; drop += [c for c in C if c in slight and c not in set(drop)]; gone = set(drop); gain = dict(zip(C, was.tolist())); n = m[:nv]; start = dict(zip(C, m[nv:].tolist()))
            cut = [c for c, o in zip(C, own) if o > COVER[1] and C[c][3] < CUTS and c not in gone and c not in stuck and ((who(c[0], 1), who(c[0], 0)) in self.fed or any(hot[y] for y, _f in C[c][1]))] if warm else []
            c1 = wrong(m[ia] - m[ib], W); c1[~k] = 0; total = float(c1.sum() + own.sum()); self.hist.append((len(m), len(ea), round(total, 4), len(C)))
            if best is None or total < best[0]: best = total, m.copy(), {c: list(C[c]) for c in C}, at, c1
            if turn == COVERS - 1: break
            for c in drop + cut:                                    # once more in two: where it is in the way of something, and where not
                x = c[0]; g, L, share, cuts = C[c]
                if c in slight: del C[c]; known.add(x); continue
                up = m[at[c]]; low = m[ib[x]] + 1; whole = sum(map(tri_area, g)); me = who(x, 1); fed = []; two = None
                for u, z, _w, w in self.fed.get((me, who(x, 0)), ()):
                    if not u and at_(x, spot(self.face(*me[:3]), w)) == c: fed.append(z[1:5])
                hit = [(wrong(np.array([min([m[at[d]] for d in here.get(y) or ()] or [m[ia[y]]]) - max(up, low)]), W0[[y]] * f)[0], y) for y, f in L if na[y] >= 0]; grave = {y: v for v, y in hit}; hit = [y for v, y in sorted(hit, reverse=True) if v > 1e-5]; first = [y for y in hit if grave.get(y, 0) > LEAST][:CHAIN[0]] if warm else hit      # what else gets covers for its sake: not everything, or a few of them end in hundreds
                if hot[x] and turn < CHAIN[1]: self.wish.update(int(fa[y]) for y in hit); must.update(y for y in first + [pair.get((z, me), -1) for z in fed] if y >= 0 and y not in known and can[y])
                if cuts < CUTS:                                     # what pictures showed, or else what weighs most
                    for H in ([[self.over_it(me[:3], z[:3], z[3]) for z in set(fed)]] if fed else []) + [[front(x, y)] for y in hit]:
                        two = [(q, sum(map(tri_area, q))) for q in apart(g, H)]
                        if min(t for _q, t in two) > 5e-5: break
                        two = None
                if two:
                    del C[c]
                    for q, t in two:
                        if warm or gain[c] * t / whole > COVER[1]: put(x, q, [y for y, _f in L], share * t / whole, cuts + 1)
                elif c in gone:
                    del C[c]; known.add(x)
                    if self.raised[x] and turn < CHAIN[1]: must.update(y for y in held(x) if y not in known)
                else: stuck.add(c)                                  # nothing to be cut off
            cost = c1; bad = np.nonzero((c1 > COVER[warm]) & (na >= 0) & (nb >= 0))[0]
        if best is None and warm: self.over, self.pieces = [], {}      # none is left
        if best is None or (best[0] > float(plain.sum()) and not warm): return plain
        _t, m, C, at, cost = best; self.pieces = {c: (*z, int(m[at[c]])) for c, z in C.items()}; self.tried, self.count = known, len(na); self.n = dict(zip(V.tolist(), m[:nv].tolist())); self.over = [(who(c[0], 1), who(c[0], 0), int(m[at[c]]), z[0]) for c, z in C.items()]; return cost

    def place(self, V, e, p, u, s):
        """where in V the variable is that a side of a triangle has now, or -1"""
        k = int(self.key[e]); at = (k * self.np_ + (p if self.apart[k * self.np_ + p] else 0)) * self.C
        for c in (at + 3 + 2 * u + s, at + 1 + s, at):
            j = int(np.searchsorted(V, c))
            if j < len(V) and V[j] == c: return j
        return -1

    def now(self, n, ia, ib, W):
        d = n[ia] - n[ib]; return sum(np.where(d < self.need[c], W[:, c], 0) for c in range(BANDS)).astype('f8')

    def idle(self, e, n):
        """a cover's lift in poses that do not need it, n: its triangle's. Of a see-through part it stays above that: both would be blended"""
        return min(n + 1, 7) if self.clear[e] else n

    def covers(self):
        """-> {(instance, part): {(record, lifts): [(triangle, side, polygon: weights of its corners)]}}"""
        out = {}; cut = self.tiles()
        for A, B, up, G in self.over:
            (e, p, u, s), (o, po, _uo, _so) = A, B; (i, q), (j, _q) = self.E[e], self.E[o]; poses = lambda z: range(max(n for _a, _b, n in self.when[z]) + 1); rec = None; t = ((-1.0, up),)
            mine = [int(self.lift(e, k)[u, s]) for k in (poses(i) if i in self.anims else (0,))]; was = mine[p if i in self.anims else 0]
            if up <= was or e in cut: continue
            if i in self.anims: t = self.table(i, [up if k == p or i == j else self.idle(e, n) for k, n in enumerate(mine)]); rec = self.anims[i][0]
            elif j in self.anims: t = self.table(j, [up if k == po else self.idle(e, was) for k in poses(j)]); rec = self.anims[j][0]
            out.setdefault((i, q), {}).setdefault((rec if len(t) > 1 else None, t), []).extend((u, s, [tuple(round(float(x), 5) + 0.0 for x in w) for _p, w in g]) for g in G)
        for e, D in cut.items():                                    # all of these triangles, also what is as high as before: make() leaves the triangle itself out
            was = self.lift(e, 0); K = {(u, s): joined([(int(was[u, s]) if n is None else self.over[n][2], g) for n, g in L], upright(self.face(e, 0, u), 0)) for (u, s), L in D.items()}
            for (u, s), L in K.items():
                for up, g in sealed(L): out.setdefault(tuple(self.E[e]), {}).setdefault((None, ((-1.0, up),)), []).append((u, s, [tuple(round(float(x), 5) + 0.0 for x in w) for _p, w in g]))
        return out

    def lift(self, e, p):
        """the lifts of entry e in pose p: (triangles, sides). Kept as long as self.n is the same one; who changes that in place forgets them (forget())"""
        if self.known_[0] is not self.n: self.forget(); self.known_ = self.n, {}
        got = self.known_[1].get((e, p))
        if got is None: got = self.known_[1][e, p] = self._lift(e, p); got.setflags(write=False)
        return got

    def forget(self, e=None):
        """the kept lifts of entry e, or all. changed: the entries forgotten one by one since all were, for the time'th time (liftlab.Lab.back())"""
        if e is None: self.known_ = None, {}; self.time += 1; self.changed = []
        else:
            self.changed.append(e)
            for k in [k for k in self.known_[1] if k[0] == e]: del self.known_[1][k]

    def _lift(self, e, p):
        k = int(self.key[e]); p = p if self.apart[k * self.np_ + p] else 0; nt = len(self.shape(self.E[e][1])[0]); at = (k * self.np_ + p) * self.C; g = self.n.get
        if not self.hot[k]: return np.zeros((nt, 2), 'i4')
        L = [g(at + 1 + s, 0) if self.sided[k] else g(at, 0) for s in (0, 1)]
        return np.array([[g(at + 3 + 2 * u + s, L[s]) for s in (0, 1)] for u in range(nt)], 'i4').reshape(-1, 2)

    def table(self, i, L):
        """what instance i's lifts are over time, L[number of the pose] -> [(from frame, lift)]"""
        w = self.when[i]; out = []
        for k, (a, b, n) in enumerate(w):
            out.append((a if k else -1.0, L[n]))
            if k + 1 < len(w): out.append((b + 0.01, min(L[n], L[w[k + 1][2]])))      # on the way: the lower of the two
        res = []
        for t, n in out:
            if res and t <= res[-1][0]: res[-1] = (res[-1][0], n)
            else: res.append((t, n))
        return tuple(x for k, x in enumerate(res) if not k or x[1] != res[k - 1][1])

    def marks(self, e):
        """per triangle of entry e: the lifts of its two sides, as table() gives them"""
        i = self.E[e][0]
        if i not in self.anims: return [((-1.0, a),) if a == b else (((-1.0, a),), ((-1.0, b),)) for a, b in self.lift(e, 0).tolist()]
        P = max(n for _a, _b, n in self.when[i]) + 1; A = np.stack([self.lift(e, p) for p in range(P)]); known = {}; out = []
        for u in range(A.shape[1]):
            k = A[:, u].tobytes()
            if k not in known: a, b = (self.table(i, A[:, u, s].tolist()) for s in (0, 1)); known[k] = a if a == b else (a, b)
            out.append(known[k])
        return out

    def export(self):
        """what solve() found -> {(instance, part): (per triangle the lifts of its two sides as marks() has them, its covers)}"""
        out = {}; K = self.covers()
        for e, k in enumerate(self.E):
            c = K.get(k, {}); M = self.marks(e) if self.hot[self.key[e]] else [((-1.0, 0),)] * len(self.shape(k[1])[0])
            if c or set(M) != {((-1.0, 0),)}: out[k] = M, c
        return out

    def print(self):
        """a number for all that the lifts follow from: what was worked out once (tools/release_data/lifts) holds for the same scene only"""
        h = hashlib.sha256(b'%d ' % FORMAT + np.array([self.near], '<f8').tobytes()); known = {}
        for e, (i, q) in enumerate(self.E):
            if q not in known: known[q] = hashlib.sha256(self.shape(q)[1].astype('<f4').tobytes() + repr(self.shape(q)[0]).encode()).digest()
            M = self.mats[self.mat[e]]; h.update(known[q] + repr((i, q, int(self.mat[e]), int(self.clear[e]), bool(M.get('writes', 1)))).encode() + np.array(self.insts[i]['m'], '<f4').tobytes())
        for i in sorted(self.anims): h.update(repr((i, self.anims[i])).encode())
        h.update(np.asarray(self.floor, '<f4').tobytes() + repr((self.lights, [sorted(s.items()) for s in self.states])).encode()); return h.hexdigest()

    def apply(self, norm, found=None):
        """makes the parts and draws. A part's 'lift': the lift all of it has; or 'segs': what is drawn of it and how, in this order: (strip, first
        triangle, triangles, side: 0 or 1, None: both, (IABL record or None, [(from frame, lift)])). It stays one mesh with one set of corners"""
        parts, draws = self.parts, self.draws; put, made = {}, {}; also = {}; self.count = dict(lifted=0, cut=0, sided=0, moving=0, covers=0); found = self.export() if found is None else found
        for q in {d['part'] for d in draws}:
            if self.base(q) != q: also.setdefault(self.base(q), []).append(q)
        ent = {tuple(k): e for e, k in enumerate(self.E)}
        for (i, q), (M, c) in found.items():
            rec = self.anims[i][0] if i in self.anims else None; self.count['covers'] += sum(map(len, c.values()))
            for x in [q] + also.get(q, []):
                firm = bool(self.opaque()[ent[i, q]]); k = x, rec, tuple(M), repr(c), firm
                if k not in made: made[k] = self.make(x, M, rec, {h: [(u, s, [even(w) for w in W]) for u, s, W in L] for h, L in c.items()} if firm or not c else self.closed(q, M, c), self.shape(q)[0], norm, firm)      # a shine copy goes by the part itself: where a cover is nearer, the copy's triangle is kept out too
                put[i, x] = made[k]
        draws[:] = [dict(d, part=put.get((d['inst'], d['part']), d['part'])) for d in draws]

    def closed(self, q, M, covers):
        """the pieces of a part taken apart, with the corners each has on the edge to the next triangle given to that one too, on the side that is seen with it"""
        T = [tuple(tuple(float(x) for x in p) for p in t) for t in np.asarray(self.shape(q)[1], 'f8').reshape(-1, 3, 3)]; K = {}; more = {}; out = {}; size = 0.0
        for how, L in covers.items():
            for u, s, W in L: K.setdefault((u, s), []).append((how, [(spot(T[u], w), w) for w in map(even, W)]))
        side = lambda t, k: minus(t[(k + 1) % 3], t[k]); long = lambda e: math.sqrt(inner(e, e))
        for (u, s), L in K.items():
            Q = [z[0] for _h, g in L for z in g]
            for v, t in enumerate(T):
                if v == u: continue
                for z, w in edge_points(t, Q, 3e-4):
                    e = side(t, w.index(0.0) - 2); f = max((side(T[u], k) for k in range(3)), key=lambda f: abs(inner(e, f)) / (long(f) or 1.0)); c = inner(e, f) / ((long(e) * long(f)) or 1.0)
                    if abs(c) > .999: more.setdefault((v, 1 - s if c > 0 else s), []).append((spot(t, w), w))      # both run the same way along it: they are turned opposite ways
        for k, X in more.items():
            if k not in K: m = M[k[0]]; K[k] = [((None, m[k[1]] if isinstance(m[0][0], tuple) else m), list(zip(T[k[0]], CORNERS)))]
        for (u, s), L in K.items():
            N = upright(T[u], 0)
            for how, g in sealed(L, more.get((u, s), ())):
                for g in undented(g, N): out.setdefault(how, []).append((u, s, [w for _p, w in g]))
        return out

    def make(self, q, M, rec, covers, at, norm, firm):
        """part q with the marks M and its covers -> the new part's number; firm: it writes depth and is drawn whole, or else in the pieces it is taken apart into (tiles())"""
        p = self.parts[q]; p = {k: v for k, v in p.items() if k != 'ovbase'}; p['of'] = q; c = self.count; c['lifted'] += 1; own = lambda t: (rec if len(t) > 1 else None, t)
        if not covers and len(set(M)) == 1 and not isinstance(M[0][0][0], tuple): p['lift'] = M[0]; r = own(M[0])[0]; first = []; rest = []
        else:
            runs = {}; r = None; whole = not covers or firm; gone = set() if whole else {(u, side) for L in covers.values() for u, side, _w in L}
            for u, ((s, k), m) in enumerate(zip(at, M)):
                for side, t in enumerate(m) if isinstance(m[0][0], tuple) else ((None, m),) if not {(u, 0), (u, 1)} & gone else ((0, m), (1, m)):
                    if (u, side) in gone: continue                  # it writes no depth: its pieces take its place (tiles())
                    L = runs.setdefault((side, own(t)), [])
                    if L and L[-1][0] == s and L[-1][1] + L[-1][2] == k: L[-1][2] += 1
                    else: L.append([s, k, 1])
            rest = [(s, k, n, side, t) for (side, t), L in runs.items() for s, k, n in L]; first = []; S = list(p['strips'])
            if covers:                                              # first: what is behind them there is then kept out
                one = with_normals(p, norm, self.mats); S = [[one(v) for v in st] for st in S]
                for (rc, t), L in covers.items():
                    for u, side, W in L:
                        s, k = at[u]; V = S[s][k:k + 3]; V = [V[1], V[0], V[2]] if k % 2 else V
                        X = [mix(V, w) for w in (W[::-1] if side else W)]; z = [X[0], X[1]]; a, b = 1, len(X)      # the polygon as one strip
                        while b - a > 1:
                            b -= 1; z.append(X[b])
                            if b - a > 1: a += 1; z.append(X[a])
                        (first if whole else rest).append((len(S), 0, len(z) - 2, 0, (rc, t))); S.append(z)
            p['own'] = len(p['strips'])
            turn = lambda x: (x[4][1], x[4][0] or 0, -1 if x[3] is None else x[3] ^ x[1] & 1, x[0], x[1]); p['strips'] = S
            p['segs'] = sorted(first, key=turn) + sorted(rest, key=turn); p['covers'] = len(first); c['cut'] += 1; c['sided'] += any(x[3] is not None for x in rest)
        if r is not None: p['liftrec'] = r
        elif any(x[4][0] is not None for x in first + rest): p['liftrec'] = -1
        c['moving'] += 'liftrec' in p; self.parts.append(p); return len(self.parts) - 1


def with_normals(p, norm, mats):
    """-> f(corner): with the normal it has in the whole part, where emission would work one out"""
    lit = all(v[5][:3] == (0, 0, 0) for s in p['strips'] for v in s) or mats[p['mat']].get('env')
    if not lit or len(p['strips'][0][0]) >= 7: return tuple
    cen, half = norm[p['obj']]; get = emit._normals(p['strips'], (cen, -1 if max(half) > 4.0 else 1)); return lambda v: tuple(v) + (tuple(get(v[:3])),)


def cut(poly, n, d):
    """what of the polygon [(corner, weights)] lies on the side n x >= d"""
    out = []; (x, y, z) = n; h = [p[0] * x + p[1] * y + p[2] * z - d for p, _w in poly]
    if min(h) >= 0: return poly
    for k, a in enumerate(h):
        j = k + 1 if k + 1 < len(h) else 0; b = h[j]
        if a >= 0: out.append(poly[k])
        if (a > 0 and b < 0) or (a < 0 and b > 0):
            f = a / (a - b); (p, w), (q, v) = poly[k], poly[j]
            out.append(((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, p[2] + (q[2] - p[2]) * f), (w[0] + (v[0] - w[0]) * f, w[1] + (v[1] - w[1]) * f, w[2] + (v[2] - w[2]) * f)))
    return out


def cross(a, b): return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
def minus(a, b): return a[0] - b[0], a[1] - b[1], a[2] - b[2]
def inner(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


CORNERS = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def upright(t, side):
    """the unit vector away from the side of the triangle"""
    n = cross(minus(t[1], t[0]), minus(t[2], t[0])); l = math.sqrt(inner(n, n)) or 1.0; l = -l if side else l; return n[0] / l, n[1] / l, n[2] / l


def sides(O, v, rim):
    """the planes (n, d) between which triangle O lies, seen along v, or up to rim beside it: n x >= d"""
    out = []
    for k in range(3):
        g = cross(minus(O[(k + 1) % 3], O[k]), v); l = math.sqrt(inner(g, g))
        if l < 1e-12: return [(g, 1.0)]
        l = l if inner(g, minus(O[(k + 2) % 3], O[k])) > 0 else -l; g = g[0] / l, g[1] / l, g[2] / l; out.append((g, inner(g, O[k]) - rim))
    return out


def within(poly, planes):
    """what of the polygon lies on the right side of all planes"""
    for g, d in planes:
        if len(poly) > 2: poly = cut(poly, g, d)
    return poly if len(poly) > 2 else []


def slim(planes, by=.012):
    """the same place, that much narrower"""
    return planes[:1] + [(n, d + by) for n, d in planes[1:]]


def spot(T, w):
    """the place on triangle T with the weights w"""
    return tuple(sum(w[i] * T[i][h] for i in range(3)) for h in range(3))


def inside(p, poly):
    """how far point p is from the nearest edge of the polygon [(corner, weights)], negative: outside"""
    N = (0.0, 0.0, 0.0); o = poly[0][0]
    for (a, _w), (b, _x) in zip(poly[1:], poly[2:]): c = cross(minus(a, o), minus(b, o)); N = N[0] + c[0], N[1] + c[1], N[2] + c[2]
    best = 1e9; l = math.sqrt(inner(N, N))
    if l < 1e-12: return -1e9
    for (a, _w), (b, _x) in zip(poly, poly[1:] + poly[:1]):
        e = minus(b, a); q = math.sqrt(inner(e, e))
        if q > 1e-6: best = min(best, inner(cross(N, e), minus(p, a)) / (l * q))
    return best


def without(poly, planes, least=TINY):
    """what of it does not -> polygons"""
    out = []
    for g, d in planes:
        if len(poly) < 3: break
        out.append(cut(poly, (-g[0], -g[1], -g[2]), -d)); poly = cut(poly, g, d)
    return [q for q in out if tri_area(q) > least]


def bulging(g, N):
    """has the polygon no dent, and does it nowhere run back on itself? Corners on the same spot count once: between two of them a dent would not show"""
    z = []
    for q in g:
        if not z or max(map(abs, minus(q[0], z[-1][0]))) > 2e-5: z.append(q)
    while len(z) > 1 and max(map(abs, minus(z[0][0], z[-1][0]))) <= 2e-5: z.pop()
    E = [minus(z[(n + 1) % len(z)][0], z[n][0]) for n in range(len(z))]; T = [(inner(N, cross(E[n - 1], E[n])), inner(E[n - 1], E[n]), math.sqrt(inner(E[n - 1], E[n - 1]) * inner(E[n], E[n]))) for n in range(len(z))]
    return len(z) > 2 and all(c > -min(2e-5 * l, 2e-6) and (d > 0 or c > 1e-6 * l) for c, d, l in T) and sum(math.atan2(max(c, 0.0), d) for c, d, _l in T) < 7


def undented(g, N):
    """a polygon with a dent as triangles, one without as it is"""
    if bulging(g, N): return [g]
    z = [q for n, q in enumerate(g) if max(map(abs, minus(q[0], g[n - 1][0]))) > 1e-7]; out = []
    while len(z) > 3:
        best = None
        for n in range(len(z)):
            a, b, c = z[n - 1], z[n], z[(n + 1) % len(z)]; e, f = minus(b[0], a[0]), minus(c[0], b[0]); x = inner(N, cross(e, f))
            if x <= 1e-12 or any(min(inner(N, cross(minus(v[0], u[0]), minus(q[0], u[0]))) for u, v in ((a, b), (b, c), (c, a))) > 1e-10 for q in z if q is not a and q is not b and q is not c): continue
            y = x / (max(inner(e, e), inner(f, f)) or 1.0)          # the roundest first
            if best is None or y > best[0]: best = y, n
        if best is None: break
        n = best[1]; out.append([z[n - 1], z[n], z[(n + 1) % len(z)]]); del z[n]
    return out + ([z] if len(z) > 2 else [])


def joined(L, N):
    """[(what it is, polygon)], beside each other and turned the same way about N: two of the same with an edge in common become one, where that has no dent"""
    at = lambda q: (round(q[0][0], 5), round(q[0][1], 5), round(q[0][2], 5)); L = [(k, list(g)) for k, g in L]; i = 0
    while i < len(L):
        k, g = L[i]; edges = {(at(a), at(b)): x for x, (a, b) in enumerate(zip(g, g[1:] + g[:1]))}; hit = None
        for j, (k2, h) in enumerate(L):
            if j == i or k2 != k: continue
            for y, (b, a) in enumerate(zip(h, h[1:] + h[:1])):
                x = edges.get((at(a), at(b)))
                if x is None: continue
                z = g[x + 1:] + g[:x + 1] + (h[y + 2:] + h[:y] if y + 2 <= len(h) else h[1:y])      # round g from b to a, then round h
                if bulging(z, N): hit = j, z; break
            if hit: break
        if hit: L[i] = k, hit[1]; del L[hit[0]]; i = 0
        else: i += 1
    return L


def even(w):
    """weights of a corner as a table has them, rounded: they add up to 1 again (else a corner far from the origin is millimetres off), and one on an edge stays on it"""
    k = max(range(3), key=lambda k: w[k]); w = list(w); w[k] = 1.0 - w[k - 1] - w[k - 2]; return tuple(w)


def edge_points(T, Q, by=2e-5):
    """those of the points that lie on an edge of triangle T, not at its corners -> [(point, weights)]"""
    out = []
    for k in range(3):
        a, b = T[k], T[(k + 1) % 3]; e = minus(b, a); l = inner(e, e)
        for q in Q:
            f = minus(q, a); t = inner(e, f) / l if l > 1e-12 else 0.0
            if 0 < t < 1 and max(abs(f[c] - e[c] * t) for c in range(3)) < by and min(max(map(abs, minus(q, o))) for o in (a, b)) > by: w = [0.0, 0.0, 0.0]; w[k] = 1 - t; w[(k + 1) % 3] = t; out.append((q, tuple(w)))
    return out


def sealed(L, also=()):
    """the same polygons, each with a corner wherever another one has one on its edge, and at the points `also`: nothing opens between them"""
    P = []; out = []; M = []
    for _k, g in L:
        z = []
        for q in g:
            n = next((n for n, o in enumerate(P) if max(abs(q[0][c] - o[0][c]) for c in range(3)) < 2e-5), None)
            if n is None: n = len(P); P.append(q)
            if n not in z: z.append(n)
        M.append(z)
    P += [q for q in also if not any(max(abs(q[0][c] - o[0][c]) for c in range(3)) < 3e-4 for o in P)]
    for (k, _g), m in zip(L, M):
        z = []
        for a, b in zip(m, m[1:] + m[:1]):
            o = P[a][0]; e = minus(P[b][0], o); l = inner(e, e) or 1.0; on = []
            for n, q in enumerate(P):
                f = minus(q[0], o); t = inner(e, f) / l
                if 0 < t < 1 and n not in (a, b) and max(abs(f[c] - e[c] * t) for c in range(3)) < 2e-5: on.append((t, n))
            z += [a] + [n for _t, n in sorted(on)]
        if len(z) > 2: out.append((k, [P[n] for n in z]))
    return out


def tri_area(poly):
    if len(poly) < 3: return 0.0
    a = b = c = 0.0; o = poly[0][0]
    for (p, _w), (q, _x) in zip(poly[1:], poly[2:]): x, y, z = cross(minus(p, o), minus(q, o)); a += x; b += y; c += z
    return math.sqrt(a * a + b * b + c * c) / 2


def mix(T, w):
    """the corner with weights w between the corners T"""
    f = lambda g: float(sum(x * g(v) for x, v in zip(w, T)))
    return tuple(f(lambda v: v[k]) for k in range(5)) + (tuple(int(round(f(lambda v: v[5][k]))) for k in range(4)),) + ((tuple(f(lambda v: v[6][k]) for k in range(3)),) if len(T[0]) > 6 else ())


def pack(found, key, left=(), simple=1):
    """what export() gives, as a file: zlib of JSON. Lifts over time and what triangles have are numbered, equal neighbours counted"""
    T, S, E = {}, {}, []; n = lambda D, x: D.setdefault(x, len(D)); t = lambda x: n(T, tuple(x))
    for (i, q), (M, c) in found.items():
        L = []
        for m in M:
            k = n(S, (t(m[0]), t(m[1])) if isinstance(m[0][0], tuple) else (t(m),))
            if L and L[-2] == k: L[-1] += 1
            else: L += [k, 1]
        E.append([i, q, L, [[rec, t(x), P] for (rec, x), P in c.items()]])
    return zlib.compress(json.dumps(dict(key=key, left=left, simple=simple, times=list(T), marks=list(S), parts=E), separators=(',', ':')).encode(), 9)


def unpack(b):
    """-> (what export() gave, the key)"""
    d = json.loads(zlib.decompress(b)); T = [tuple((float(a), n) for a, n in t) for t in d['times']]; S = [T[m[0]] if len(m) == 1 else (T[m[0]], T[m[1]]) for m in d['marks']]
    return {(i, q): ([S[k] for k, n in zip(L[::2], L[1::2]) for _ in range(n)], {(rec, T[t]): [(u, s, [tuple(w) for w in W]) for u, s, W in P] for rec, t, P in c}) for i, q, L, c in d['parts']}, d['key']


def files(name):
    """the tables kept for a scene: <name>.lifts, and <name>@<release>.lifts where another release of LSW1's disc has another scene (#185)"""
    n = name.lower().split('.')[0]
    try: return [os.path.join(KEPT, f) for f in sorted(os.listdir(KEPT)) if f == n + '.lifts' or (f.startswith(n + '@') and f.endswith('.lifts'))]
    except OSError: return []


def _read(name, key):
    """(what the table for this very scene says, unpacked), or None"""
    for f in files(name):
        try:
            with open(f, 'rb') as h: t = zlib.decompress(h.read())
            if json.loads(t)['key'] == key: return t
        except (OSError, ValueError, KeyError, TypeError, zlib.error): pass
    return None


def kept(name, key):
    """the lifts tools/make_lifts.py worked out for this very scene, or None"""
    t = _read(name, key); return unpack(zlib.compress(t, 1))[0] if t else None


def finished(name, key):
    """how many looks in a row showed nothing wrong at the end of the work on the lifts kept for this scene; 0: they are not finished"""
    left = json.loads(_read(name, key))['left']; return left[4] if len(left) > 4 else 0


def simple(name, key):
    """was what differs without need taken out of the lifts kept for this scene (liftlab.Lab.simpler())?"""
    return bool(json.loads(_read(name, key)).get('simple'))


def mark(name, key):
    """-> a number for all that the table kept for this scene says, spots and lines that are still wrong with it"""
    t = _read(name, key); n = json.loads(t)['left']; return hashlib.sha256(t).hexdigest()[:16], n[0], n[3]


def work_out(P):
    """the lifts, from nothing"""
    if not fastlib.lib: raise RuntimeError('gen_disp: tools/fastlib is needed for the depth lifts and could not be used%s. Run tools/full_build.py, which makes it.' % (fastlib.error and ' (%s)' % fastlib.error or ''))
    P.times(); P.collect(); P.ready(); P.solve(); return P.export()


rough = []                                 # the scenes of this process that had no lifts worked out beforehand


def plan(*a, norm=None, name='', **k):
    """-> the Plan, applied: parts and draws are changed"""
    P = Plan(*a, name=name, **k); found = kept(name, P.print()); P.new = found is None
    if P.new and P.E: rough.append(name); print('NOTE: %s has no depth lifts in tools/release_data/lifts, or for another scene: they are worked out roughly now. Run tools/make_lifts.py %s for the real ones' % (name, name.split('.')[0].lower()), flush=True)
    P.apply(norm, work_out(P) if P.new else found); return P

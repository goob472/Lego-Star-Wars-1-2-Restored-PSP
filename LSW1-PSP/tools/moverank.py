"""Depth ranks that follow an animation. gen_disp.depth_layers gives a part that lies on another instance's surface a rank (it
is drawn some depth steps nearer), found where the scene starts. An animated part takes its rank along, and away from that
surface the steps draw it through whatever is a little in front of it. plan() works out the rank such a part needs along its
animation; the converter writes the changes into the scene (gen_disp, 'ZSTP' table) and lsw1_zsteps.c applies them by the
frame the animation is at. A part never gets more than the rank gen_disp gave it (coverpatch
may raise it after that). It gets less only in poses where it would show
through a surface that can be seen (pierces). That goes for the pose it rests in as well: instances share parts, and the rank
may be there for another one's sake.

What a part needs in a pose (need): at least
  * 1 for a decal of its own object (order_decals), and what the part it lies on needs;
  * what a ranked part of its own instance closely behind it needs (the front guard);
  * one more than the surface it lies on there, if that contact can be seen (contact_view, in_sight, buried);
  * the rank of a ranked part of another instance closely behind it (the front guard); farther behind, as much of it as
    keeps that one from coming through (ahead).
Other instances are looked at as they rest, and animated ones that rest next to it also at the same frame of their own
animation (a door's sign and lock light move with the door)."""
import math
import numpy as np
import fastlib
from animpose import spans, pose_at, pose_matrix, FLT_MAX

NEAR = 0.05            # an animated instance this close at rest may move along
MAX_SAMPLES = 40
MIN_AREA = 0.0025      # less than 25 cm^2 of a part showing through is let be (audit_nearclip's measure, a few pixels)
SMALL = 5e-4           # faces under 5 cm^2 are not looked at (ahead): the stud of a brick counts
FIRST = 16             # depth steps a part needs over a surface that has none (gen_disp.DECAL_ZBIAS)
LAYER = 4              # depth steps one layer needs over the next (gen_disp.zbias: what lies between two ranks)
VIEW_DIST = 10.0       # how far away the camera is thought to be: farther off the steps reach deeper
LIES = {0: 'even', 1: 'on', 2: None}      # what depth_layers' front() says
BODY = .5              # what has the instance's own body this close on its inner side is seen from the outer side only
INNER = np.array([(1 / 3, 1 / 3, 1 / 3), (.6, .2, .2), (.2, .6, .2), (.2, .2, .6)])      # points of a triangle, not at its edges


def above(n):
    """the depth steps of what lies on something drawn with n"""
    return n + LAYER if n else FIRST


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


def untie(up):
    """{part: {part it goes over: 1 one rank above, 0 at least the same}} without demands that can't be met: parts that each
    need to be over the other (faces of one lie on the other and the reverse) would push each other up to the top. Those
    get the same rank: then their own depth decides, as in LSW1."""
    reach = {}
    for x in up:
        S, todo = set(), list(up[x])
        while todo:
            y = todo.pop()
            if y in up and y not in S: S.add(y); todo += up[y]
        reach[x] = S
    return {x: {y: 0 if y in reach[x] and x in reach.get(y, ()) else d for y, d in up[x].items()} for x in up}


class Planner:
    def __init__(self, g, ctx, insts, parts, draws, mats, anims):
        self.g, self.c, self.insts, self.parts, self.mats, self.anims = g, ctx, insts, parts, mats, anims
        self.view = ctx['view']; self.draws = draws; self.fill, self.body = {}, {}; self.sight = {}; self.high = self.sides = None      # sides: coverpatch.Covers, which side of a surface can be seen
        self.of = {}                                             # instance -> its parts
        for d in draws:
            l = self.of.setdefault(d['inst'], [])
            if d['part'] not in l and (d['inst'], d['part']) in ctx['surf'] or (d['inst'], d['part'], 'shown') in ctx['surf'] and d['part'] not in l: l.append(d['part'])
        self.under = {}                                          # part -> parts of its object it is drawn over
        for b, p in enumerate(parts):
            for q in p.get('dfronts') or (): self.under.setdefault(q, set()).add(b)
            if 'ovbase' in p: self.under.setdefault(b, set()).add(p['ovbase'])
        # parts shrunk to a point at rest that show later (Kamino_C's dots): as they first show
        self.first, self.area, self.gr, self.mt = {}, {}, {}, {}
        for i, q in sorted({(d['inst'], d['part']) for d in draws if d['inst'] in anims}):
            if q in self.of.get(i, ()) or parts[q].get('sprite') or not parts[q]['strips'] or g.floor_mirror(insts[i]['m']): continue
            for t, _b in samples(anims[i][1]):
                m, still = self.matrix(i, max(t, 1.0))
                G = [] if still or m is None else g.plane_groups(parts[q], m)
                if G: self.first[i, q] = G; self.area[q] = max(self.area.get(q, 0), sum(e[4] for e in G)); self.of.setdefault(i, []).append(q); break
        L = [(k, e) for k, G in ctx['surf'].items() for e in G]; self.all = self.table(L); self.near = 0.1
        solid = lambda q: not mats[parts[q]['mat']].get('blend') and not mats[parts[q]['mat']].get('glass')
        self.still = self.table([(k, e) for k, e in L if not insts[k[0]].get('anim') and solid(k[1])])      # opaque, and stands still
        self.ranks, self.st = {}, {}
        self.memo, self.guard, self.cov, self.fixed = {}, {}, {}, set()       # fixed: parts without steps, they keep their rank
        box = {}
        for i in anims:
            G = [e for q in self.of.get(i, ()) for e in self.rest(i, q)]
            if G: box[i] = (np.min([e[2] for e in G], 0), np.max([e[3] for e in G], 0))
        self.mates = {i: [j for j in box if j != i and (box[i][0] - NEAR <= box[j][1]).all() and (box[j][0] - NEAR <= box[i][1]).all()] for i in box}

    def eff(self, q): return max(1 if self.parts[q].get('decal_front') else 0, self.parts[q].get('xrank', 0))

    def top(self, q): return self.g.zbias(self.eff(q))           # its depth steps at rest

    def rest(self, i, q):
        """the part's face groups at rest (one that rests collapsed: as it shows)"""
        s = self.c['surf']; return s.get((i, q, 'shown')) or s.get((i, q)) or self.first.get((i, q)) or []

    def matrix(self, i, t):
        """-> (matrix as a list or None, at rest?)"""
        k = (i, t)
        if k not in self.mt:
            m = np.array(self.insts[i]['m'], float).reshape(4, 4); mm = pose_matrix(m, pose_at(self.anims[i][1], t))
            if np.abs(mm - m).max() < 1e-3: self.mt[k] = (self.insts[i]['m'], True)
            else: self.mt[k] = (None if (np.linalg.norm(mm[:3, :3], axis=1) < 1e-4).any() else [float(x) for x in mm.ravel()], False)     # None: collapsed, not to be seen
        return self.mt[k]

    def groups(self, i, q, t):
        k = (i, q, t)
        if k not in self.gr:
            m, rest = self.matrix(i, t)
            self.gr[k] = self.rest(i, q) if rest else [] if m is None else self.g.plane_groups(self.parts[q], m)
        return self.gr[k]

    def relation(self, q, e, q2, e2):
        """'on': face group e of part q lies on e2 of q2; 'front': closely in front of it; 'even': in its plane, neither is the layer; None"""
        g, n, n2 = self.g, e[0], e2[0]
        if fastlib.lib:
            r = fastlib.relations(e, fastlib.addresses((e2,)), g.XDECAL_GAP, g.GUARD_GAP)[0]
            return self.met(r, q, e, q2, e2)
        dt = n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2]
        if abs(dt) < 0.995: return None
        c = [(e[2][a] + e[3][a]) / 2 for a in range(3)]
        off = n2[0] * c[0] + n2[1] * c[1] + n2[2] * c[2] - e2[1]
        if abs(off) > g.GUARD_GAP: return None
        ax = max(range(3), key=lambda a: abs(n[a]))
        if not all(min(e[3][a], e2[3][a]) - max(e[2][a], e2[2][a]) > 0.005 for a in range(3) if a != ax): return None
        if abs(off) <= g.XDECAL_GAP:
            r = LIES[self.c['front'](q, e, q2, e2, self.area.get(q), self.area.get(q2))]
        else: r = 'front' if dt > 0 and e[5] and e2[5] and (e[5] > 0) == (e2[5] > 0) and off * (1 if e[5] > 0 else -1) > 0 else None
        return r if r and g.shapes_overlap(e, e2, ax) else None

    def met(self, r, q, e, q2, e2):
        """relation() from what fastlib.relations found"""
        return 'front' if r == 2 else LIES[self.c['front'](q, e, q2, e2, self.area.get(q), self.area.get(q2))] if r else None

    def own_guards(self, i, q):
        """parts of the same instance closely behind q that are ranked"""
        if (i, q) not in self.guard and self.parts[q].get('cut') is False: import facesplit; self.guard[i, q] = facesplit.guards(self, i, q)
        if (i, q) not in self.guard and fastlib.lib:
            A = lambda q2: fastlib.addresses(self.rest(i, q2)); a = A(q); g = self.g
            self.guard[i, q] = [q2 for q2 in self.of.get(i, ()) if q2 != q and self.eff(q2) and fastlib.any_front(a, A(q2), g.XDECAL_GAP, g.GUARD_GAP)]
        if (i, q) not in self.guard:
            self.guard[i, q] = [q2 for q2 in self.of.get(i, ()) if q2 != q and self.eff(q2)
                                and any(self.relation(q, e, q2, e2) == 'front' for e in self.rest(i, q) for e2 in self.rest(i, q2))]
        return self.guard[i, q]

    def table(self, L):
        """face groups [(key, group)] for close()"""
        return (L, fastlib.table(L)) if fastlib.lib else self.arrays(L)

    def arrays(self, L):
        """face groups [(key, group)] and their normals, planes, low and high corners as arrays"""
        return (L,) + tuple(np.array([e[a] for _k, e in L], float).reshape(len(L), 1 if a == 1 else 3) for a in range(4))

    def close(self, T, G, reach, par=0.995):
        """for each face group of G: those of table T parallel to it, over or under it and at most reach away"""
        if fastlib.lib:
            L, h = T; near = [[] for _e in G]
            for j, x, off in fastlib.close(h, G, reach, par) if L and G else (): near[j].append((L[x], off))
            yield from zip(G, near)
            return
        L, n, d, lo, hi = T
        if not len(L) or not G: return
        k = np.nonzero((lo <= np.max([e[3] for e in G], 0) + reach).all(1) & (hi >= np.min([e[2] for e in G], 0) - reach).all(1))[0]
        if not len(k): return
        n, d, lo, hi = n[k], d[k], lo[k], hi[k]
        for e in G:
            en, elo, ehi = np.array(e[0]), np.array(e[2]), np.array(e[3]); o = [a for a in range(3) if a != max(range(3), key=lambda a: abs(e[0][a]))]
            off = d[:, 0] - n @ ((elo + ehi) / 2)                # how far the plane is from the part's face, along its normal
            hit = (np.abs(off) <= reach) & (np.abs(n @ en) >= par) & (np.minimum(ehi[o], hi[:, o]) - np.maximum(elo[o], lo[:, o]) > 0.005).all(1)
            yield e, [(L[k[x]], float(off[x])) for x in np.nonzero(hit)[0]]

    def edges(self, i, q, t):
        """what the part needs at frame t: (least depth steps, {(instance, part): 1 a layer above that one at the same frame})"""
        k = (i, q, t)
        if k in self.memo: return self.memo[k]
        top = self.top(q); m, _rest = self.matrix(i, t)          # at rest too: parts are shared, and it may be another instance that needs them
        if not top or m is None or (i, q) in self.fixed or not self.any_pierces(i, t): self.memo[k] = (top, {}); return self.memo[k]
        r = min(top, LAYER) if self.parts[q].get('decal_front') else 0; up = {}      # same matrix as what it lies on: a layer will do
        for q2 in list(self.under.get(q, ())) + self.own_guards(i, q):
            if q2 in self.of.get(i, ()): up.setdefault((i, q2), 0)
        r, u2 = self.asked(i, q, t, self.groups(i, q, t), r); self.memo[k] = (min(top, r), {**up, **{x: max(n, up.get(x, 0)) for x, n in u2.items()}})
        return self.memo[k]

    def asked(self, i, q, t, G, r=0):
        """what face groups G of the part need at frame t for the sake of other instances (as edges)"""
        top = self.top(q); m = self.matrix(i, t)[0]; up = {}; key = (i, q, ('t', t)); mates = {j for j in self.mates.get(i, ()) if self.matrix(j, t)[1]}; G0 = G
        for e, near in self.close(self.all, G, self.g.GUARD_GAP) or ():
            if r >= top: break
            for (k2, e2), off in near:                           # the others as they rest
                if k2[0] == i or k2[1] == q: continue
                b = self.top(k2[1])
                if r >= min(top, above(b)): continue
                w = self.relation(q, e, k2[1], e2)
                if (b and w or w == 'on') and not (self.seen(key, m, e, k2, e2) or self.in_sight(i, t, e, e2, off)): continue
                if w and self.buried(i, t, e, k2[0], 1.0, k2[1], e2, off): continue
                if w and b and k2[0] in mates and k2[1] in self.of[k2[0]]: up[k2[:2]] = max(up.get(k2[:2], 0), int(w == 'on')); continue      # it has then what it needs itself
                if w in ('front', 'even'): r = max(r, min(top, b))      # the same steps: their own depth decides
                elif w == 'on': r = max(r, min(top, above(b)))
        if r < top and fastlib.lib:
            M = [(j, q2, e2) for j in self.mates.get(i, ()) if not self.matrix(j, t)[1] for q2 in self.of.get(j, ()) if q2 != q for e2 in self.groups(j, q2, t)]
            A = fastlib.addresses([x[2] for x in M])
            for e in G if M else ():
                R = fastlib.relations(e, A, self.g.XDECAL_GAP, self.g.GUARD_GAP)
                for x in np.nonzero(R)[0].tolist():
                    j, q2, e2 = M[x]
                    if up.get((j, q2)) == 1: continue
                    w = self.met(R[x], q, e, q2, e2)
                    if w and self.buried(i, t, e, j, t, q2, e2, self.apart(e, e2)): continue
                    if w: up[j, q2] = max(up.get((j, q2), 0), int(w == 'on'))
            G = ()
        for e in G if r < top else ():
            for j in self.mates.get(i, ()):                      # the ones that may move along, at the same frame
                if self.matrix(j, t)[1]: continue
                for q2 in self.of.get(j, ()):
                    if q2 == q or up.get((j, q2)) == 1: continue
                    for e2 in self.groups(j, q2, t):
                        w = self.relation(q, e, q2, e2)
                        if w and self.buried(i, t, e, j, t, q2, e2, self.apart(e, e2)): continue
                        if w: up[j, q2] = max(up.get((j, q2), 0), int(w == 'on'))
        return self.ahead(i, q, t, G0, r) if r < top else r, up

    def apart(self, e, e2):
        """how far the plane of e2 is from face group e, along e2's normal (as close())"""
        return e2[1] - sum(e2[0][a] * (e[2][a] + e[3][a]) / 2 for a in range(3))

    def filled(self, i, t, e, s):
        """has instance i in its pose at frame t its own (opaque) body close to face group e, all over the side s of e's normal?"""
        f = self.flesh(i, t)
        if f is None: return False
        k = f[0] + (id(e), 'side', s)
        if k not in self.fill:
            import coverpatch
            S = np.einsum('sk,tkd->tsd', INNER, np.array(e[6], float).reshape(-1, 3, 3)).reshape(-1, 3); n = np.array(e[0]) * s
            self.fill[k] = all(self.view.hit(S + n * 1e-3, d, *f[1], BODY).all() for d in coverpatch.fan(n))
        return self.fill[k]

    def flesh(self, i, t):
        """(key, the opaque triangles of instance i in its pose at frame t, their low and high corners), None without any"""
        if self.matrix(i, t)[0] is None or not self.view.own.get(i): return None
        k = (i, 'rest' if self.matrix(i, t)[1] else t)
        if k not in self.body: T = np.concatenate([self.view.world(q, self.matrix(i, t)[0]) for q in self.view.own[i]]); self.body[k] = T, T.min(1), T.max(1)
        return k, self.body[k]

    def ahead(self, i, q, t, G, r=0):
        """the least steps with which no raised surface farther behind face groups G than the front guard looks comes through them"""
        if self.high is None:
            L = [x for x in self.all[0] if self.top(x[0][1])] if len(self.all[0]) else []; self.high = self.table(L), max([self.top(k[1]) for k, _e in L] or [0])
        top = self.top(q); T, most = self.high; one = VIEW_DIST ** 2 / (self.near * 65536)
        for e, near in self.close(T, G, most * one) or ():
            ax = max(range(3), key=lambda a: abs(e[0][a]))
            for (k2, e2), off in near:
                if k2[0] == i or k2[1] == q or abs(off) <= self.g.GUARD_GAP or min(e[4], e2[4]) < SMALL: continue
                x = min(top, math.ceil((self.top(k2[1]) - abs(off) / one) / LAYER) * LAYER)
                if x <= r or not self.g.shapes_overlap(e, e2, ax): continue
                side = (-1 if off > 0 else 1) * (1 if float(np.dot(e[0], e2[0])) > 0 else -1)      # of e's normal: where e is in front
                if not self.filled(i, t, e, side) and (self.sides is None or self.sides.side_open(e, e2, side)): r = x
        return r

    def buried(self, i, t, e, j, t2, q2, e2, off):
        """face group e of instance i lies on surface e2 (of part q2 of instance j): is there no side from which e is to be seen in front
        of it? Not from where i has its own body before e (a box from above, whose bottom is 2 mm in the floor), nor where e2 is in
        front of e, nor, for a face with i's body behind it, where e2 can't be seen itself (from under the floor)"""
        M = self.mats[self.parts[q2]['mat']]; d = 1 if float(np.dot(e[0], e2[0])) > 0 else -1
        if M.get('blend') or M.get('glass'): return False
        solid = j in self.anims and j in self.of
        for s in (1, -1):                                        # sides of e2
            if off * s > 5e-4 or self.filled(i, t, e, s * d) or abs(off) <= 5e-4 and solid and self.filled(j, t2, e2, s): continue
            if self.sides is None or self.sides.side_open(e2, e, s) or not self.filled(i, t, e, -s * d): return False
        return True

    def seen(self, k, m, e, k2, e2):
        """contact_view.seen with what is at rest, each once"""
        x = (k, id(e), k2, id(e2))
        if x not in self.sight: self.sight[x] = self.view.seen(k, m, e, k2, self.c['pose_m'][k2], e2), e
        return self.sight[x][0]

    def in_sight(self, i, t, e, e2, off):
        """is e in front of surface e2 on a side where one can walk with a view of it? contact_view.seen misses what only has the sky over it"""
        return self.sides is not None and any(off * s <= 5e-4 and self.sides.side_open(e2, e, s) and not self.filled(i, t, e, s if float(np.dot(e[0], e2[0])) > 0 else -s) for s in (1, -1))

    def need(self, i, q, t):
        """the depth steps the part needs at frame t: its own least, raised over the parts it lies on until nothing changes"""
        if t not in self.ranks: self.ranks[t] = {}
        R = self.ranks[t]
        if (i, q) in R: return R[i, q]
        todo, got = [(i, q)], {}
        while todo:
            x = todo.pop()
            if x in got or x in R: continue
            got[x] = self.edges(x[0], x[1], t); todo += got[x][1]
        up = untie({x: got[x][1] for x in got}); got = {x: (got[x][0], up[x]) for x in got}
        for x in got: R[x] = got[x][0]
        while True:                                              # they only rise and none passes its steps at rest: it ends
            ch = False
            for x, (_r, up) in got.items():
                w = min(self.top(x[1]), max([above(R[y]) if d else R[y] for y, d in up.items()] or [0]))
                if w > R[x]: R[x] = w; ch = True
            if not ch: return R[i, q]

    def covers(self, i, q, t):
        """opaque surfaces the part would be drawn through at frame t with its rank from rest: [(face group of the surface,
        the part's, side)]"""
        reach = self.g.zbias(self.eff(q)) * VIEW_DIST ** 2 / (self.near * 65536); out = []
        if fastlib.lib:
            G = self.groups(i, q, t); L, h = self.still
            return [(L[x][1], G[j], 1 if off > 0 else -1) for j, x, off in fastlib.close(h, G, reach, 0.9, True)] if L and G else out
        for e, near in self.close(self.still, self.groups(i, q, t), reach, 0.9) or ():
            ax = max(range(3), key=lambda a: abs(e[0][a]))
            out += [(e2, e, 1 if off > 0 else -1) for (_k, e2), off in near if abs(off) > 5e-4 and self.g.shapes_overlap(e, e2, ax)]
        return out

    def pierces(self, i, q, t):
        """with its rank from rest, would the part show at frame t through a surface that can be seen? Where not, it keeps it"""
        k = (i, q, tuple(round(x, 4) for x in self.matrix(i, t)[0] or ()))
        if k not in self.cov:
            C = sorted(((min(x[0][4], x[1][4]), n, x) for n, x in enumerate(self.covers(i, q, t))), reverse=True)
            left, seen = sum(c[0] for c in C), 0.0               # not looked at yet; to be seen: largest first, until it is clear
            for w, _n, x in C:
                if seen >= MIN_AREA or seen + left < MIN_AREA: break
                left -= w; seen += w if self.open_side(*x) else 0
            self.cov[k] = seen >= MIN_AREA
        return self.cov[k]

    def any_pierces(self, i, t):
        """does any part of the instance? The others may lie under it and have to come down with it then"""
        return any(self.pierces(i, q, t) for q in self.of.get(i, ()) if self.eff(q))

    def open_side(self, e, below, sg):
        """can the surface be seen where it covers the part (rays from it, away from the part, as contact_view's)?"""
        v = self.view
        if fastlib.lib: return bool(fastlib.lib.lsw_open_side(e[7], below[7], sg, v.tris(v.st, v.lo, v.hi), self.g.XDECAL_GAP + 1e-3, v.RAY))
        S = v.points(e, below)
        if not len(S): return False
        n = np.array(e[0]); a = np.eye(3)[int(np.argmin(np.abs(n)))]; a = np.cross(n, a); a /= np.linalg.norm(a); b = np.cross(n, a)
        lo, hi = S.min(0) - v.RAY - .1, S.max(0) + v.RAY + .1; x = np.nonzero((v.lo <= hi).all(1) & (v.hi >= lo).all(1))[0]; near = v.st[x], v.lo[x], v.hi[x]
        for tilt, turn in [(0, 0)] + [(t, i * math.pi / 3 + t) for t in (0.61, 1.13) for i in range(6)]:
            dr = sg * n * math.cos(tilt) + (a * math.cos(turn) + b * math.sin(turn)) * math.sin(tilt)
            if not v.hit(S + sg * n * (self.g.XDECAL_GAP + 1e-3), dr, *near, v.RAY).all(): return True
        return False

    def stops(self, i):
        """the frames at which instance i starts or stops moving, and those looked at on the way"""
        if i not in self.st: self.st[i] = sorted({t for ab in samples(self.anims[i][1]) for t in ab if 1 <= t < FLT_MAX})
        return self.st[i]

    def steps(self, i, q):
        """[(from frame, depth steps)], the first from the start; one entry: they never change"""
        sm = samples(self.anims[i][1]); top = self.top(q); out = []
        sm[:1] = [(1.0, sm[0][1])] if sm else []
        cov = [self.matrix(i, a)[0] is not None and self.any_pierces(i, a) for a, b in sm]
        if not any(cov): return []
        # while it stands still a neighbour may come to lie close to it, or leave: looked at there too
        near, todo = {i}, [i]                                    # and what lies on that, and so on
        while todo: new = set(self.mates.get(todo.pop(), ())) - near; near |= new; todo += new
        at = sorted({t for j in near - {i} for t in self.stops(j)}); s2 = []
        for (a, b), c in zip(sm, cov):
            T = [a] + ([t for t in at if a < t < b] if c else []) + ([b] if a < b < FLT_MAX else [])
            s2 += [(t, t) for t in T[:-1]] + [(T[-1], b)]
        sm = s2
        rk = [self.need(i, q, a) for a, b in sm]
        for k, (a, b) in enumerate(sm):
            out.append((a if k else -1.0, rk[k]))
            if k + 1 < len(sm): out.append((b + 0.01, min(rk[k], rk[k + 1])))    # moving: the lower of the two
        if min(rk) >= top: return []
        res = []
        for t, r in out:
            if res and t <= res[-1][0]: res[-1] = (res[-1][0], r)
            elif not res or res[-1][1] != r: res.append((t, r))
        return [x for n, x in enumerate(res) if not n or x[1] != res[n - 1][1]]


def plan(g, ctx, insts, parts, draws, mats, anims, skip=(), near=0.1, ter=None):
    """anims: {instance: (its IABL record, animpose.anim_nodes)}. -> {(instance, part): steps} of the parts whose rank
    changes, if that matters: those that would show through something somewhere. near: the area's near clip distance"""
    if ctx['view'] is None: ctx['view'] = g.contact_view(insts, parts, draws, mats)
    P = plan.planner = Planner(g, ctx, insts, parts, draws, mats, anims); P.near = near; todo = []; P.given = set()
    if ter is not None:
        import coverpatch
        P.floor = coverpatch.floors(ter); P.sides = coverpatch.Covers(P, {}, near)
    for i in sorted(anims):
        for q in P.of.get(i, ()):
            if i in skip or g.floor_mirror(insts[i]['m']) or parts[q].get('sprite') or 'block' in parts[q] or parts[q].get('refl_back'): P.given.add((i, q))      # nothing changes their steps
            if (i, q) in P.given or not P.eff(q): P.fixed.add((i, q))
            else: todo.append((i, q))
    # what gets no steps keeps the rank it has at rest, and the others have to reckon with that: again until it stays so
    while True:
        out = {}
        for i, q in todo:
            s = P.steps(i, q)
            if s and (len(s) > 1 or s[0][1] != P.top(q)): out[i, q] = s
        rest = [k for k in todo if k not in out]
        if not rest: return out
        P.fixed |= set(rest); P.memo.clear(); P.ranks.clear(); todo = [k for k in todo if k in out]

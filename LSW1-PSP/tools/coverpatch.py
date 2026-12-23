"""Surfaces drawn again over a moving part. An animated part that lies on something is drawn some depth steps nearer
(gen_disp.depth_layers, moverank). Where the same part passes or rests closely behind a fixed surface, those steps draw it
through that surface; one offset per part can't serve both. So the bit of the fixed surface that covers the part is drawn a
second time, with the part's steps or a layer more, while the part is there (the 'ZSTP' table, lsw1_zsteps.c). It is the
same triangles with the same material at the same place: nothing but the depth order changes, and the rest of the time it
lies on its original.

What lies on the surface there, or closely in front of it, would be covered as well: it is drawn again too, a decal one layer
above it. A blended one can't be drawn twice: it is drawn with more steps itself for that time, if it then shows through
nothing; else nothing is drawn again for that pose. Nor when an animated part is in the
way, unless raising that part as well leaves less showing through altogether (plan). The bits are drawn one-sided (the
engine's back-face culling left on, the triangles turned to the side the part is covered from): from behind the part is in
front.

plan() returns the covers and changes zsteps for the parts raised; apply() makes the parts and draws."""
import math, struct, types
import numpy as np
from animpose import FLT_MAX
import moverank, emit, terfix, fastlib

MOST = 12              # pieces of one demand at most
TOP = 48               # depth steps at most
ROUNDS, ONE = 6, 12    # how often parts in the way are raised and all is planned again; how many tries each time
ALONG = 30             # animated parts raised for one surface at most
LAYER = moverank.LAYER
CLOSE, POINTS = .3, 40  # rays that find out whether a surface can be seen: how long, and from how many points
AWAY, SIGHT = 9.0, 16.0 # how far in front of a surface a camera is looked for, and how far from there floor to walk on
LOOK = [np.array([math.sin(t) * math.cos(a), -math.cos(t), math.sin(t) * math.sin(a)]) for t, a in [(0, 0)] + [(t, i * math.pi / 4 + t) for t in (.5, .9, 1.25) for i in range(8)]]
TILT = .1              # surfaces that are not quite parallel: how much nearer they may be where they overlap
LEAN = .3              # surfaces at a steeper angle than this (its cosine) to a bit are not looked for in front of it: little of them is near
GRID = np.array([((i + .5) / 9, (j + .5) / 9) for i in range(9) for j in range(9)])
SLIVER = 1e-4          # a common area under 1 cm^2 is left alone
CLEAR = 2.5            # surfaces this many depth steps apart (at moverank.VIEW_DIST) need no layer: with the same steps their own depth decides


def inside(X, T):
    """which of points X (n x 2) lie in one of triangles T (m x 3 x 2)?"""
    c = [(T[:, (i + 1) % 3, 0] - T[:, i, 0]) * (X[:, None, 1] - T[:, i, 1]) - (T[:, (i + 1) % 3, 1] - T[:, i, 1]) * (X[:, None, 0] - T[:, i, 0]) for i in range(3)]
    return (((c[0] >= 0) & (c[1] >= 0) & (c[2] >= 0)) | ((c[0] <= 0) & (c[1] <= 0) & (c[2] <= 0))).any(1)


def fan(n):
    """unit vector n and twelve directions around it, tilted 35 and 65 degrees (as contact_view)"""
    a = np.eye(3)[int(np.argmin(np.abs(n)))]; a = np.cross(n, a); a /= np.linalg.norm(a); b = np.cross(n, a)
    return [n * math.cos(t) + (a * math.cos(x) + b * math.sin(x)) * math.sin(t) for t, x in [(0, 0)] + [(t, i * math.pi / 3 + t) for t in (0.61, 1.13) for i in range(6)]]


def around(v, S, L):
    """the triangles of the still scenery v within L of points S (fastlib finds them by itself: all)"""
    if fastlib.lib: return v
    S = np.atleast_2d(S); k = np.nonzero((v.lo <= S.max(0) + L).all(1) & (v.hi >= S.min(0) - L).all(1))[0]
    return types.SimpleNamespace(st=v.st[k], lo=v.lo[k], hi=v.hi[k])


def first(S, dr, v, L):
    """[(the triangle of the still scenery v each ray S + t dr meets first or -1, t)], 0 < t <= L"""
    if fastlib.lib: return fastlib.first(v.tris(v.st, v.lo, v.hi), S, dr, L)
    E = S + dr * L; k = np.nonzero(((v.lo <= np.maximum(S, E).max(0)) & (v.hi >= np.minimum(S, E).min(0))).all(1))[0]
    T = v.st[k]; a, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; h = np.cross(dr, e2); d = (e1 * h).sum(1); ok = np.abs(d) > 1e-12
    k, a, e1, e2, h, f = k[ok], a[ok], e1[ok], e2[ok], h[ok], 1 / d[ok]
    if not len(k): return [(-1, L)] * len(S)
    s = S[:, None] - a[None]; u = f * (s * h).sum(2); q = np.cross(s, e1[None]); w = f * (q @ dr); t = f * (q * e2[None]).sum(2)
    t = np.where((u >= 0) & (w >= 0) & (u + w <= 1) & (t > 0) & (t <= L), t, np.inf); x = t.argmin(1)
    return [(int(k[c]), float(t[n, c])) if t[n, c] < np.inf else (-1, L) for n, c in enumerate(x)]


def floors(ter):
    """boxes (x, X, y, Y, z, Z) of the level quads of a .ter (terfix.parse; a few files end in nodes nobody can read yet: up to there)"""
    out = []; pos = 4
    while pos + 20 <= len(ter) and struct.unpack_from('<I', ter, pos)[0] != terfix.MARK:
        a, n = struct.unpack_from('<hh', ter, pos)
        if a == n == -1: pos += 4; continue
        if a < 0 or n <= 0 or pos + 20 + 100 * n > len(ter): break
        Q = np.frombuffer(ter, '<f4', 25 * n, pos + 20).reshape(n, 25); out.append(Q[np.abs(Q[:, 19]) > .6][:, :6]); pos += 20 + 100 * n
    return np.concatenate(out).astype(float) if out else np.zeros((0, 6))


def steps_at(P, zsteps, i, q, a, b):
    """the most depth steps part q of instance i is drawn with from frame a to b"""
    s = zsteps.get((i, q))
    if not s: return P.top(q)
    return max(r for k, (t, r) in enumerate(s) if t <= b and (k + 1 == len(s) or s[k + 1][0] > a))


def behind(P, e2, sg, V, reach):
    """the corners (in the plane's two axes) of what lies closely behind plane e2, seen from side sg: triangles V; and the margin in them"""
    n = np.array(e2[0]); d = (V @ n - e2[1]) * sg                   # in front +, behind -
    k = (d.min(1) < -5e-4) & (d.max(1) > -reach)
    if not k.any(): return None
    W = V[k].reshape(-1, 3); g = min(reach, float(max(0, -d[k].min()))) * 2 + 0.01      # seen at a slant: a margin
    return W.min(0) - g, W.max(0) + g, g


class Covers:
    def __init__(self, P, zsteps, near, old=None):
        self.P, self.z, self.near, self.out, self.odd = P, zsteps, near, {}, {}
        self.k = moverank.VIEW_DIST ** 2 / (near * 65536)            # one depth step at that distance
        mat = lambda q: P.mats[P.parts[q]['mat']]
        self.blend = lambda q: bool(mat(q).get('blend') or mat(q).get('glass'))
        self.fixed = P.arrays([(k, e) for k, e in P.all[0] if len(k) == 2 and not P.insts[k[0]].get('anim')])
        self.tops = np.array([P.top(k[1]) for k, _e in self.fixed[0]])
        self.cuts, self.room, self.look = P.c.setdefault('views', ({}, {}, {}))      # of the scenery only: for every attempt and cut
        # (room and look go by rounded places, the first caller's points decide: the order of the calls is part of the result)
        self.by = {}; self.more = 0.0                                # how much shows through: per part, and by raising others
        self.soft = {}; self.bits = {}; self.ov = old.ov if old else {}; self.rise, self.faces = (old.rise, old.faces) if old else ({}, {})
        self.open, self.seen, self.box, self.made, self.asks, self.left = old.open if old else {}, old.seen if old else {}, old.box if old else {}, old.made if old else {}, {}, 0.0      # asks: part -> [{part in the way: {frames: steps}}, how much shows through]

    def reach(self, n): return n * self.k

    def side_open(self, e2, e, sg):
        """can surface e2 be seen, from side sg, where it covers face e (moverank.open_side; only what is close by is in the way)?"""
        k = (id(e2), id(e), sg)
        if k in self.open: return self.open[k]
        v = self.P.view; S = v.points(e2, e); self.open[k] = False
        if len(S) > POINTS: S = S[np.linspace(0, len(S) - 1, POINTS).astype(int)]
        if not len(S): return False
        n = np.array(e2[0]); S = S + sg * n * (self.P.g.XDECAL_GAP + 1e-3); lo, hi = S.min(0) - CLOSE, S.max(0) + CLOSE
        x = slice(None) if fastlib.lib else np.nonzero((v.lo[:, 0] <= hi[0]) & (v.hi[:, 0] >= lo[0]) & (v.lo[:, 1] <= hi[1]) & (v.hi[:, 1] >= lo[1]) & (v.lo[:, 2] <= hi[2]) & (v.hi[:, 2] >= lo[2]))[0]
        near = (v.st, v.lo, v.hi) if fastlib.lib else (v.st[x], v.lo[x], v.hi[x])
        for dr in fan(sg * n):
            if not v.hit(S, dr, *near, CLOSE).all(): self.open[k] = self.in_play(S, sg * n); break
        return self.open[k]

    def trim(self, e2, sg, lo, hi, g, ax):
        """the box lo..hi around a part behind surface e2, its margin g only as far as the surface goes on in the open: what is
        drawn again behind a wall that stands on it would show through along the wall's edge"""
        k = (id(e2), sg, tuple(lo), tuple(hi))
        if k not in self.cuts:
            n = np.array(e2[0]); o = [a for a in range(3) if a != ax]; lo, hi = lo.copy(), hi.copy(); l, h = np.maximum(lo + g, e2[2]), np.minimum(hi - g, e2[3])
            for a, b in (o, o[::-1]):
                if (h[o] <= l[o]).any(): break
                for s, edge in ((1, h[a]), (-1, l[a])):
                    d = np.zeros(3); d[a] = s; d[ax] = -n[a] * s / n[ax]      # along the surface, one unit of axis a
                    S = np.zeros((5, 3)); S[:, a] = edge; S[:, b] = l[b] + (h[b] - l[b]) * np.array([.02, .25, .5, .75, .98]); S[:, ax] = (e2[1] - S[:, o] @ n[o]) / n[ax]
                    m = min(t for _x, t in first(S + sg * n * .01, d, self.P.view, g))
                    if s > 0: hi[a] = min(hi[a], edge + m)
                    else: lo[a] = max(lo[a], edge - m)
            self.cuts[k] = lo, hi
        return self.cuts[k]

    def in_play(self, S, n):
        """can a camera see points S of a surface from its side n: is there a place in front of it, in the open, with floor to walk
        on in sight? Not so behind the walls and under the floors of the area"""
        if not len(self.P.floor): return True
        k = (tuple(np.round(S.mean(0) * 20).astype(int)), tuple(np.round(n * 2).astype(int)))
        if k in self.room: return self.room[k]
        S = S[np.linspace(0, len(S) - 1, min(len(S), 3)).astype(int)]; self.room[k] = False; v = around(self.P.view, S, AWAY)
        for dr in fan(n):
            for p, (_x, t) in zip(S, first(S, dr, v, AWAY)):
                if any(d < t and self.lookout(p + dr * d) for d in (AWAY - .5, AWAY / 2, 2.0)): self.room[k] = True; return True
        return False

    def lookout(self, c):
        """is floor to walk on in sight from place c?"""
        k = tuple(np.round(c * 4).astype(int))
        if k in self.look: return self.look[k]
        F = self.P.floor; self.look[k] = False; v = around(self.P.view, c, SIGHT)
        for dr in LOOK:
            x, t = first(c[None], dr, v, SIGHT)[0]
            if x < 0: continue
            q = c + dr * t
            if ((F[:, 0] <= q[0]) & (F[:, 1] >= q[0]) & (F[:, 2] - .35 <= q[1]) & (F[:, 3] + .35 >= q[1]) & (F[:, 4] <= q[2]) & (F[:, 5] >= q[2])).any(): self.look[k] = True; break
        return self.look[k]

    def movers(self, rec, t):
        """the face groups of the animated parts: those that may move along with instance rec at frame t of it, the others at rest"""
        P = self.P; near = {rec} | set(P.mates.get(rec, ())); sp = lambda q: P.parts[q].get('sprite')
        if 'rest' not in self.box: self.box['rest'] = P.arrays([((j, q), e) for j in P.anims for q in P.of.get(j, ()) if not sp(q) for e in P.rest(j, q)])
        if (rec, t) not in self.box: self.box[rec, t] = P.arrays([((j, q), e) for j in near for q in P.of.get(j, ()) if not sp(q) for e in P.groups(j, q, t)])
        return (self.box[rec, t], None), (self.box['rest'], near)

    def moving(self, rec, t, e2, lo, hi, sg, steps, o, ax):
        """animated parts closely in front of the bit of surface: ((instance, part), at rest?, how far, the bit's steps)"""
        P = self.P; n = np.array(e2[0]); l2, h2 = np.maximum(lo, e2[2])[o], np.minimum(hi, e2[3])[o]
        for (L, d, _p, lo3, hi3), near in self.movers(rec, t):
            if not len(L): continue
            a, b = o; near2 = np.nonzero((lo3[:, a] < h2[0]) & (lo3[:, b] < h2[1]) & (hi3[:, a] > l2[0]) & (hi3[:, b] > l2[1]))[0]      # few are
            if not len(near2): continue
            off = (((lo3[near2] + hi3[near2]) / 2) @ n - e2[1]) * sg
            for y in np.nonzero((np.abs(d[near2] @ n) >= .9) & (off > 5e-4) & (off <= self.reach(steps)))[0]:
                (j, q), e = L[near2[y]]
                if near and j in near: continue
                if overlap(P, e, lo, hi, o, e2, ax): yield (j, q), bool(near), float(off[y]), steps

    def covered(self, M, t):
        """those of moving's parts that have too few steps now"""
        for (j, q), rest, off, steps in M:
            s = self.z.get((j, q)); n = (min(x[1] for x in s) if s else self.P.top(q)) if rest else steps_at(self.P, self.z, j, q, t, t)
            if n < steps and off <= self.reach(steps - n): yield (j, q), rest, steps

    def add(self, key, e2, lo, hi, sg, steps, rec, t, fr, who):
        """surface e2 of (instance, part) = key, drawn again between lo and hi with so many steps in the frames fr of instance
        rec's animation (looked at in frame t), and what is on it or closely in front of it. All of it or, where that would
        cover something that can't be raised along, nothing. -> None or the reason"""
        k = (key, id(e2), tuple(lo), tuple(hi), sg, steps, rec, t)
        if k not in self.made: self.made[k] = self.pile(key, e2, lo, hi, sg, steps, rec, t)
        new, M, soft = self.made[k]
        if new is None: return M
        if any(self.held_by(x) - {rec} for x in soft): return 'blend'      # follows another animation
        lift = list(self.covered(M, t))
        if lift:                                                     # plan() may raise those parts and try again
            for part, rest, n in lift: f = (-1.0, FLT_MAX) if rest else fr; u = self.asks.setdefault(who, [{}, 0.0])[0].setdefault(part, {}); u[f] = max(n, u.get(f, 0))
            return 'moving'
        for x, n in soft.items(): on = self.soft.setdefault(x, (rec, {}))[1]; on[fr] = max(n, on.get(fr, 0))
        for (key, sg, _e), (e2, lo, hi, steps) in new.items():
            on = self.bits.setdefault((key, rec, sg, id(e2), tuple(np.round(lo, 5)), tuple(np.round(hi, 5))), (e2, lo, hi, {}))[3]
            on[fr] = max(steps, on.get(fr, 0))

    def held_by(self, x):
        """the animations that raise blended (part, triangles or None: all of it) or something of it"""
        k, T = x; mine = set(T or ())
        return {r for (k2, T2), (r, _on) in self.soft.items() if k2 == k and (not T or not T2 or mine & set(T2))}

    def some_rise(self, k, e, lo, hi, o, steps, rec, t):
        """may_rise for only those triangles of face group e of part k that reach into the box -> (them, the moving parts) or None"""
        T = tuple(tuple(map(tuple, x)) for x in clipped(e, lo, hi, o)[6]); x = (k, T, steps, rec, t)
        if x not in self.rise:
            if (k, T) not in self.faces: self.faces[k, T] = self.P.g.plane_groups(dict(strips=[list(y) for y in T]), (1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.))
            G = self.faces[k, T]; self.rise[x] = None if not G or showing(self, k[0], G, steps)[0] else (T, [y for e2 in G for y in self.over(rec, t, e2, steps)])
        return self.rise[x]

    def may_rise(self, k, steps, rec, t):
        """still part k, blended, drawn with so many steps at frame t of rec's animation: None if it shows through something
        that stands still, else the moving parts in front of it"""
        x = (k, steps, rec, t)
        if x not in self.rise:
            G = self.faces.get(k) or self.faces.setdefault(k, [e for k3, e in self.fixed[0] if k3 == k]); self.rise[x] = None
            if not showing(self, k[0], G, steps)[0]: self.rise[x] = [y for e in G for y in self.over(rec, t, e, steps)]
        return self.rise[x]

    def over(self, rec, t, e, steps):
        """moving(), for the whole of face group e and on both sides of it"""
        k = (rec, t, id(e), steps)
        if k not in self.ov:
            ax = int(np.argmax(np.abs(np.array(e[0])))); o = [a for a in range(3) if a != ax]
            self.ov[k] = [x for sg in (1, -1) for x in self.moving(rec, t, e, np.array(e[2]), np.array(e[3]), sg, steps, o, ax)]
        return self.ov[k]

    def along(self, up):
        """a part raised above what it had is drawn over the animated parts in front of it: those are raised with it. What
        can't be counts as showing through (left). -> False if they are too many"""
        P = self.P; todo = sorted(up); done = set(); all_ = set(up)
        while todo:
            i, q = todo.pop()
            if (i, q) in done or i not in P.anims: continue
            done.add((i, q))
            for a, b, fr in held(P, i):
                n = steps_at(P, self.z, i, q, a, b)
                if n <= P.top(q) or P.matrix(i, a)[0] is None: continue
                for e in P.groups(i, q, a):
                    for (j, q2), rest, _n in list(self.covered(self.over(i, a, e, n), a)):
                        if (j, q2) == (i, q): continue
                        if n > TOP or (j, q2) in P.given: self.left += min(e[4], P.area.get(q2, e[4])); continue
                        self.z[j, q2] = raise_steps(self.z.get((j, q2)) or [(-1.0, P.top(q2))], {(-1.0, FLT_MAX) if rest else fr: n})
                        if (j, q2) in done: done.discard((j, q2))
                        todo.append((j, q2)); all_.add((j, q2))
                        if len(all_) > ALONG: return False
        return len(all_) <= ALONG

    def close(self):
        """the bits asked for -> out: what is on in the same frames with the same steps is one part. Each was looked at with
        its own box, steps and frames, so nothing else may be put together; one that another covers all the time is left out"""
        by = {}
        for (key, rec, sg, _e, _lo, _hi), b in self.bits.items(): by.setdefault((key, rec, sg, _e), []).append(b)
        for (key, rec, sg, _e), L in by.items():
            L.sort(key=lambda b: (-float(np.prod(b[2] - b[1] + 1e-3)), sorted(b[3].items()))); keep = []
            for b in L:
                if any((c[1] <= b[1] + 1e-6).all() and (c[2] >= b[2] - 1e-6).all() and all(any(f[0] <= fr[0] and f[1] >= fr[1] and m >= n for f, m in c[3].items()) for fr, n in b[3].items()) for c in keep): continue
                keep.append(b)
            for e2, lo, hi, on in keep:
                self.out.setdefault((key, rec, sg, tuple(sorted(on.items()))), dict(inst=key[0], part=key[1], rec=rec, planes=[], on=on, base=self.P.top(key[1]), side=sg))['planes'].append((e2, lo, hi))

    def hidden(self, e3, e2, lo, hi, sg, o, ax, reach):
        """how much of surface e2, between lo and hi, has the tilted e3 in front of it, closer than reach"""
        l, h = np.maximum(np.maximum(lo, e2[2]), e3[2])[o], np.minimum(np.minimum(hi, e2[3]), e3[3])[o]
        if (h <= l).any(): return 0.0
        if fastlib.lib:
            L, H = np.zeros(3), np.zeros(3); L[o], H[o] = l, h
            return fastlib.lib.lsw_hidden(e3[7], e2[7], ax, sg, reach, L.ctypes.data, H.ctypes.data) / len(GRID) * float((h - l).prod()) / abs(e2[0][ax])
        X = l + GRID * (h - l); far = lambda e: (e[1] - X @ np.array(e[0])[o]) / e[0][ax]      # where the line through X along axis ax meets the plane
        off = (far(e3) - far(e2)) * e2[0][ax] * sg; k = (off > 5e-4) & (off <= reach)
        for e in (e2, e3):
            if not k.any(): return 0.0
            k[k] = inside(X[k], np.array(e[6], float)[:, :, o])
        return float(k.mean() * (h - l).prod() / abs(e2[0][ax]))

    def upon(self, key, e2, lo, hi, sg, steps, n, ax, o):
        """what is on surface e2 between lo and hi, or closely in front of it: [(surface, face group, steps, corners, side)], only the first
        three of a blended one. The same in every attempt and with every cut (facesplit): nothing in it moves"""
        k = (key, id(e2), lo.tobytes(), hi.tobytes(), sg, steps); kept = self.P.c.setdefault('upon', {})
        if k not in kept: kept[k] = self.look_upon(key, e2, lo, hi, sg, steps, n, ax, o), e2
        return kept[k][0]

    def look_upon(self, key, e2, lo, hi, sg, steps, n, ax, o):
        P = self.P; base = P.top(key[1]); out = []
        L, tops = self.fixed, self.tops; a, b = o; l2, h2 = np.maximum(lo, e2[2]), np.minimum(hi, e2[3])
        near = np.nonzero((tops < steps + LAYER) & (L[3][:, a] < h2[a]) & (L[3][:, b] < h2[b]) & (L[4][:, a] > l2[a]) & (L[4][:, b] > l2[b]))[0]      # few are
        if not len(near): return out
        L, tops = [L[0]] + [y[near] for y in L[1:]], tops[near]
        d3 = L[1] @ n; mid = (np.maximum(lo, e2[2]) + np.minimum(hi, e2[3])) / 2
        far = (L[2][:, 0] - L[1] @ mid) / np.where(np.abs(d3) < .5, 1, d3) - (e2[1] - n @ mid)      # of parallel ones: how far apart, here; tilted ones are looked at below
        mid3, half = (L[3] + L[4]) / 2 @ n * sg - e2[1] * sg, (L[4] - L[3]) / 2 @ np.abs(n)
        flat = (np.abs(d3) >= .9) & ((np.abs(d3) >= .9999) | (np.abs(mid3) <= half + self.reach(steps)))
        lean = (np.abs(d3) >= LEAN) & (np.abs(d3) < .9999) & (np.abs(L[1][:, ax]) > .05) & (tops < steps) & (mid3 + half > 5e-4) & (mid3 - half < self.reach(steps))
        for x in np.nonzero((flat | lean) & ((np.abs(d3) < .9999) | (np.abs(far) < self.reach(steps) + .01)))[0]:
            k3, e3 = L[0][near[x]]; r3 = P.top(k3[1])
            if k3 == key or r3 >= steps + LAYER: continue
            l3, h3 = np.maximum(lo, e3[2]), np.minimum(hi, e3[3]); c3 = (l3 + h3) / 2
            c3[ax] = (e3[1] - sum(e3[0][a] * c3[a] for a in o)) / e3[0][ax]
            off = float(n @ c3 - e2[1]) * sg
            want = steps + (LAYER if r3 > base and off <= P.g.XDECAL_GAP else 0)         # lies on it: a layer above
            if lean[x] and self.hidden(e3, e2, lo, hi, sg, o, ax, self.reach(steps - r3)) >= moverank.MIN_AREA / 2: want = max(want if flat[x] and 0 <= off <= P.g.XDECAL_GAP else 0, steps)
            elif not flat[x] or r3 >= want or not -5e-4 <= off <= self.reach(steps - r3): continue
            elif off <= 5e-4 and r3 <= base and P.c['front'](k3[1], e3, key[1], e2, P.area.get(k3[1]), P.area.get(key[1])) != 1: continue
            if not overlap(P, e3, lo, hi, o, e2, ax): continue
            if self.blend(k3[1]): out.append((k3, e3, want)); continue
            l, h = lo.copy(), hi.copy(); l[ax], h[ax] = min(lo[ax], e3[2][ax]), max(hi[ax], e3[3][ax])      # all of it across the bit: it may lean out of the box
            out.append((k3, e3, want, l, h, sg if n @ np.array(e3[0]) > 0 else -sg))
        return out

    def pile(self, key, e2, lo, hi, sg, steps, rec, t):
        """-> {(surface, side, face group): (group, corners, steps)}, the moving parts in front of them; or None and the reason"""
        P = self.P; todo = [(key, e2, lo, hi, sg, steps)]; new = {}; M = []; soft = {}; turns = 0
        while todo:
            turns += 1
            key, e2, lo, hi, sg, steps = todo.pop(); k = (key, sg, id(e2))
            if steps > TOP: return None, 'top', None
            if len(new) > MOST or turns > 4 * MOST: return None, 'many', None
            if k in new:
                if (new[k][1] <= lo + 1e-6).all() and (new[k][2] >= hi - 1e-6).all() and new[k][3] >= steps: continue
                lo, hi, steps = np.minimum(lo, new[k][1]), np.maximum(hi, new[k][2]), max(steps, new[k][3])
            new[k] = (e2, lo, hi, steps)
            n = np.array(e2[0]); ax = int(np.argmax(np.abs(n))); o = [a for a in range(3) if a != ax]
            M += self.moving(rec, t, e2, lo, hi, sg, steps, o, ax)
            for x in self.upon(key, e2, lo, hi, sg, steps, n, ax, o):
                k3, e3, want = x[:3]
                if len(x) == 3:                                            # blended, can't be drawn twice: raised itself, if it can be
                    up = self.may_rise(k3, want, rec, t); T = None
                    if up is None:                                         # not all of it: then what of it is here
                        T, up = self.some_rise(k3, e3, lo, hi, o, want, rec, t) or (None, None)
                        if up is None: return None, 'blend', None
                    M += up; soft[k3, T] = max(want, soft.get((k3, T), 0))
                else: todo.append((k3, e3) + x[3:] + (want,))
        few = {}                                                     # per part and steps: the closest
        for k, rest, off, n in M: few[k, rest, n] = min(off, few.get((k, rest, n), 9))
        return new, [(k, rest, off, n) for (k, rest, n), off in few.items()], soft


def triangles(e):
    """the face group's triangles as a list (fastlib has them as an array)"""
    return e[6] if isinstance(e[6], list) else e[6].tolist()


def clipped(e, lo, hi, o):
    """face group e with only the triangles that reach into the box"""
    T = [t for t in triangles(e) if all(min(v[a] for v in t) < hi[a] and max(v[a] for v in t) > lo[a] for a in o)]
    return e[:6] + [T]


def overlap(P, e, lo, hi, o, e2, ax):
    """does face group e, clipped to the box, cover some of e2?"""
    if fastlib.lib and len(e) > 7 and len(e2) > 7:
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        return bool(fastlib.lib.lsw_clipped_overlap(e[7], e2[7], ax, lo.ctypes.data, hi.ctypes.data))
    return P.g.shapes_overlap(clipped(e, lo, hi, o), e2, ax)


def showing(C, i, G, steps):
    """[(still surface, its face group, side, steps it needs above the part)] that face groups G (of instance i) would be drawn
    through with so many steps, and how much of them"""
    P = C.P; v = P.view; out = []; near = []; big = {}; reach = C.reach(steps)
    for e, close in P.close(P.still, G, reach + TILT, .9) or ():
        ax = max(range(3), key=lambda x: abs(e[0][x]))
        for (k2, e2), off in close:
            if len(k2) > 2 or k2[0] == i or P.top(k2[1]) >= steps: continue
            deep = C.reach(steps - P.top(k2[1])); d = float(np.dot(e[0], e2[0]))
            w = min(e[4], e2[4], math.prod(max(0, min(e[3][x], e2[3][x]) - max(e[2][x], e2[2][x])) for x in range(3) if x != ax) / max(.3, abs(e[0][ax])))
            if w <= SLIVER: continue
            if abs(d) > .9999:
                if 5e-4 < abs(off) <= deep: near.append((w, len(near), k2, e2, (1 if off > 0 else -1) * (1 if d > 0 else -1), e, abs(off), ax))
                continue
            S = v.points(e, e2)                                  # tilted: as far as they are apart where one lies over the other
            if not len(S): continue
            h = e2[1] - S @ np.array(e2[0])
            for s2 in (1, -1):
                x = (h * s2 > 5e-4) & (h * s2 <= deep)
                if x.any(): near.append((w * float(x.mean()), len(near), k2, e2, s2, e, float(np.median(h[x] * s2)), ax))
    if sum(x[0] for x in near) >= moverank.MIN_AREA:
        for w, _n, k2, e2, s2, e, off, ax in near:
            if not P.g.shapes_overlap(e, e2, ax) or not C.side_open(e2, e, s2): continue
            out.append((k2, e2, s2, 0 if off >= CLEAR * C.k else LAYER)); big[id(e)] = min(e[4], big.get(id(e), 0.0) + w)
    tot = sum(big.values())                                          # a face behind several surfaces shows once
    top = {}
    for k2, e2, s2, over in out: x = top.setdefault((k2, id(e2), s2), [k2, e2, s2, 0]); x[3] = max(x[3], over)      # several faces, one surface
    return (list(top.values()), tot) if tot >= moverank.MIN_AREA else ([], 0)


def hits(C, i, q, t, steps):
    """showing() for part q of instance i at frame t of its animation"""
    key = (i, q, t, steps)
    if key not in C.seen: C.seen[key] = showing(C, i, C.P.groups(i, q, t), steps)
    return C.seen[key]


def held(P, i):
    """[(from, to, (frame before, frame after))] the poses instance i stays in: at the start, at the end and while two keys are
    the same. The ones it only passes are not looked at: there the part is on its way for a moment"""
    sm = moverank.samples(P.anims[i][1])
    sm = [(1.0, max(1.0, sm[0][1]))] + sm[1:] if sm else [(1.0, FLT_MAX)]
    return [(a, b, (sm[n - 1][1] + .01 if n else -1.0, sm[n + 1][0] if n + 1 < len(sm) else FLT_MAX)) for n, (a, b) in enumerate(sm) if not n or b > a]


def raise_steps(old, up):
    """steps [(from, n)] with at least n in the frames {(from, to): n}"""
    at = sorted({t for t, _n in old} | {x for fr in up for x in fr if x < FLT_MAX}); out = []
    for t in at:
        n = max([[n for f, n in old if f <= t][-1]] + [n for (a, b), n in up.items() if a <= t < b])
        if not out or out[-1][1] != n: out.append((t, n))
    return out


def plan(P, zsteps, near, ter=b''):
    """-> Covers. Animated parts in front of a surface to be drawn again are raised to its steps (in zsteps) where that leaves
    less showing through altogether. ter: the area's .ter, where one can walk"""
    P.floor = floors(ter); best = attempt(P, dict(zsteps), near); tried = set()
    for _ in range(ROUNDS):
        for who in sorted(best.asks, key=lambda k: (-best.asks[k][1], k))[:ONE]:      # what one part needs at a time
            up = best.asks[who][0]; key = tuple(sorted((k, tuple(sorted(v.items()))) for k, v in up.items()))
            if key in tried or any(k in P.given for k in up): continue
            tried.add(key); z = dict(best.z); ks = list(up)
            for k in ks: z[k] = raise_steps(z.get(k) or [(-1.0, P.top(k[1]))], {f: min(n, TOP) for f, n in up[k].items()})
            C = attempt(P, z, near, best, ks)
            if C: best = C; break
        else: break
    zsteps.clear(); zsteps.update(best.z)
    return best


def attempt(P, zsteps, near, old=None, up=()):
    """-> Covers; None as soon as it is clear that no less shows through than in the attempt before (old). up: the parts raised
    since. Only what shows of those and of the parts that asked for it can change, so these come first"""
    C = Covers(P, zsteps, near, old)
    if not C.along(up): return None
    zsteps = C.z; skip = lambda q: P.parts[q].get('sprite') or P.parts[q].get('refl_back')
    keys = [(i, q) for i in sorted(P.anims) if not P.g.floor_mirror(P.insts[i]['m']) for q in P.of.get(i, ()) if not skip(q) and (P.eff(q) or (i, q) in zsteps)]
    if old:
        new = {k for k in zsteps if zsteps[k] != old.z.get(k)}; first = new | {k for k, (u, _w) in old.asks.items() if new & set(u)}
        most = sum(old.by.get(k, 0.0) for k in first) - 1e-4; keys.sort(key=lambda k: (k not in new, k not in first))
    for k in keys:
        if old and k in first and sum(C.by.values()) + C.left >= most: return None
        look(C, *k)
    if old and sum(C.by.get(k, 0.0) for k in first) + C.left >= most: return None
    C.left += sum(C.by.values()) + (old.more if old else 0.0); C.more = C.left - sum(C.by.values())
    if old and C.left >= old.left - 1e-4: return None                # a blended part went to another record
    C.close()
    return C


def look(C, i, q):
    """asks for what part q of instance i needs drawn again; what can't be is counted (by)"""
    P = C.P
    for a, b, fr in held(P, i):
        m, _rest = P.matrix(i, a)
        n = steps_at(P, C.z, i, q, a, b) if m is not None else 0
        H, big = hits(C, i, q, a, n) if n else ([], 0)
        if not H: continue
        V = P.view.world(q, m); bad = False
        for k2, e2, s2, over in H:
            box = behind(P, e2, s2, V, C.reach(n))
            ax = int(np.argmax(np.abs(np.array(e2[0]))))
            if box: box = C.trim(e2, s2, *box, ax)
            if not box or any(box[0][x] >= e2[3][x] or box[1][x] <= e2[2][x] for x in range(3) if x != ax): continue      # not behind it after all
            why = C.add(k2, e2, box[0], box[1], s2, n + over, i, a, fr, (i, q))
            if why: C.odd.setdefault(why, []).append((i, q, a, k2)); bad = True
        if bad:
            C.by[i, q] = C.by.get((i, q), 0.0) + big
            if (i, q) in C.asks: C.asks[i, q][1] += big


def cut(poly, a, x, up):
    """polygon of (corner, weights) cut at coordinate a = x: what is above it (up) or below"""
    out = []; s = 1 if up else -1
    for (p, w), (p2, w2) in zip(poly, poly[1:] + poly[:1]):
        d, d2 = s * (p[a] - x), s * (p2[a] - x)
        if d >= 0: out.append((p, w))
        if (d > 0 and d2 < 0) or (d < 0 and d2 > 0): f = d / (d - d2); out.append((p + (p2 - p) * f, w + (w2 - w) * f))
    return out


def bits(P, c, normal):
    """the triangles of a cover as strips, turned to its side"""
    p = P.parts[c['part']]; m = P.insts[c['inst']]['m']; want = {}; out = []
    for e, lo, hi in c['planes']:
        for t in triangles(e): want.setdefault(tuple(map(tuple, t)), []).append((e, lo, hi))
    xf = lambda v: (v[0] * m[0] + v[1] * m[4] + v[2] * m[8] + m[12], v[0] * m[1] + v[1] * m[5] + v[2] * m[9] + m[13], v[0] * m[2] + v[1] * m[6] + v[2] * m[10] + m[14])
    def mix(T, w):
        s = lambda k: float(sum(x * v[k] for x, v in zip(w, T))); r = [tuple(sum(x * v[5][k] for x, v in zip(w, T)) for k in range(4))]
        n = [normal(v) for v in T] if normal else [v[6] for v in T] if len(T[0]) > 6 else None
        return tuple(s(k) for k in range(5)) + (tuple(int(round(x)) for x in r[0]),) + ((tuple(float(sum(x * v[k] for x, v in zip(w, n))) for k in range(3)),) if n else ())
    for st in p['strips']:
        W = [xf(v) for v in st]; run = None                          # run: triangles in a row that are taken whole stay one strip
        for i in range(len(st) - 2):
            L = want.pop((W[i], W[i + 1], W[i + 2]), ())
            for e, lo, hi in L:
                T = st[i:i + 3]; ax = max(range(3), key=lambda a: abs(e[0][a])); poly = [(np.array(W[i + k]), np.eye(3)[k]) for k in range(3)]
                n = np.cross(poly[1][0] - poly[0][0], poly[2][0] - poly[0][0]); turned = n @ np.array(e[0]) * c['side'] < 0
                if all(lo[a] <= q[a] <= hi[a] for q, _w in poly for a in range(3) if a != ax):
                    if len(L) == 1 and run and run[1] == i and run[2] == (turned ^ (i - run[0]) % 2): run[1] = i + 1; continue
                    if run: out.append(run)
                    run = [i, i + 1, turned]; continue
                for a in range(3):
                    if a == ax: continue
                    poly = cut(poly, a, lo[a], True)
                    if len(poly) > 2: poly = cut(poly, a, hi[a], False)
                    if len(poly) < 3: break
                if len(poly) < 3: continue
                if turned: poly = poly[::-1]
                V = [mix(T, w) for _p, w in poly]; s = [V[0], V[1]]; k, l = 1, len(V)          # the polygon as one strip
                while l - k > 1:
                    l -= 1; s.append(V[l])
                    if l - k > 1: k += 1; s.append(V[k])
                out.append(s)
            if run and run[1] <= i: out.append(run); run = None
        if run: out.append(run)
        one = lambda v: mix([v, v, v], (1.0, 0.0, 0.0))
        out = [x if isinstance(x[0], tuple) else [one(st[x[0]])] * bool(x[2]) + [one(v) for v in st[x[0]:x[1] + 2]] for x in out]
    return out


def apply(P, C, anims, ent_log):
    """makes the parts and draws of the covers. -> how many"""
    parts, draws = P.parts, P.draws; nd = 0
    for (key, rec, _s, _on), c in sorted(C.out.items(), key=lambda x: x[0]):
        p = parts[c['part']]; o = p['obj']; cen, half = P.norm[o]
        lit = all(v[5][:3] == (0, 0, 0) for s in p['strips'] for v in s) or P.mats[p['mat']].get('env')
        get = emit._normals(p['strips'], (cen, -1 if max(half) > 4.0 else 1)) if lit and len(p['strips'][0][0]) < 7 else None
        S = bits(P, c, (lambda v: get(v[:3])) if get else None)
        if not S: C.odd.setdefault('empty', []).append((key, c)); continue
        q = len(parts); nd += 1
        parts.append(dict(p, strips=S, like=c['part'], oneside=True, zsteps=(anims[ent_log[rec]][0], raise_steps([(-1.0, c['base'])], c['on']))))
        for k in ('dfronts', 'ovbase'): parts[q].pop(k, None)
        for d in [d for d in draws if d['inst'] == c['inst'] and d['part'] == c['part']]: draws.append(dict(d, part=q))
    import facesplit
    for i, q in sorted({k for k, _T in C.soft}):                     # blended ones raised for that time, or some triangles of them
        whole = C.soft.get(((i, q), None)); by = {}
        for (k, T), (rec, on) in C.soft.items():
            for t in T or () if k == (i, q) else (): x = by.setdefault(t, (rec, {})); x[1].update({f: max(n, x[1].get(f, 0)) for f, n in on.items()})
        def steps(x):
            on = dict(whole[1]) if whole else {}
            if x: on.update({f: max(n, on.get(f, 0)) for f, n in x[1].items()})
            return (x or whole)[0], tuple(sorted(on.items()))
        _at, W = facesplit.corners(parts[q]); key = lambda t: tuple(tuple(round(float(v), 4) for v in c) for c in t)
        by = {key(t): x for t, x in by.items()}
        mark = [steps(by.get(key(t))) if key(t) in by or whole else None for t in facesplit.placed(W, P.insts[i]['m'])]
        new = facesplit.pieces(parts[q], mark, q, P.norm, P.mats); at = []
        for x, p in new.items():
            if x: p['zsteps'] = (anims[ent_log[x[0]]][0], raise_steps([(-1.0, P.top(q))], dict(x[1])))
            at.append(len(parts)); parts.append(p)
        out = []
        for d in draws: out += [dict(d, part=n) for n in at] if d['inst'] == i and d['part'] == q else [d]
        draws[:] = out
    return nd

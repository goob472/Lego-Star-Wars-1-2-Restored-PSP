"""Animated parts whose faces need different depth steps, made two parts (issue #212).

An animated part that lies on something is drawn some depth steps nearer (gen_disp.depth_layers, moverank), all of it: the
steps are in its mesh's command list. A lamp of a hundred faces got them for the one face that touches a wall, and its other
faces then came through whatever is a little in front of them. coverpatch draws what covers them again, but not where too much
lies in front, or something blended or moving. Here such a part is cut in two: the faces that lie on something in one of its
poses, or stand closely in front of such a face, keep the part's steps; the others are a part of their own that gets what it
needs by itself (moverank), mostly none. The same triangles at the same place, each drawn once.

plan() cuts the parts coverpatch leaves something of, plans all again and keeps the cuts that leave less."""
import math, types
import numpy as np
import moverank, coverpatch, emit

ROUNDS = 3             # how often parts are cut, at most
GAIN = 5e-4            # a cut must leave this much less (square units)
LEAST = 5e-4           # a face this much in front of one with steps goes with it (square units)
VIEWS = 3.0, 6.0, 10.0 # still parts: how far away they are looked at (units)
SHOWS = 2e-3           # ... and how much less a cut must leave wrong there (square units)
DIRS = [np.array([math.sin(t) * math.cos(a), math.cos(t), math.sin(t) * math.sin(a)]) for t, n in ((0, 1), (.6, 6), (1.1, 10), (math.pi / 2, 12), (math.pi - 1.1, 10), (math.pi - .6, 6), (math.pi, 1)) for a in [i * 2 * math.pi / n + t for i in range(n)]]


def corners(p):
    """[(strip, first corner)] and the triangles (n x 3 x 3) of part p, without the ones that have no area"""
    at, T = [], []
    for s, st in enumerate(p['strips']):
        for k in range(len(st) - 2):
            t = np.array([v[:3] for v in st[k:k + 3]], float)
            if np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) > 1e-9: at.append((s, k)); T.append(t)
    return at, np.array(T).reshape(-1, 3, 3)


def placed(T, m):
    m = np.array(m, float).reshape(4, 4); return T @ m[:3, :3] + m[3, :3]


def poses(P, i):
    """the frames instance i is looked at: where it stays, and on the way"""
    return sorted({max(1.0, a) for a, _b in moverank.samples(P.anims[i][1])} | {1.0})


def where(G, W):
    """for each face group of G the triangles of W (one part, in the same pose) it consists of"""
    out = []
    for e in G:
        t = np.asarray(e[6], float); d = np.abs(t[:, None] - W[None]).max((2, 3)) if len(t) * len(W) < 4e6 else np.array([np.abs(x - W).max((1, 2)) for x in t])
        out.append(np.nonzero(d.min(0) < 1e-4)[0])
    return out


def lying(P, i, q, W0):
    """the triangles W0 of part q whose face lies on something, or closely in front of something with steps, in one of its poses"""
    need = np.zeros(len(W0), bool)
    for t in poses(P, i):
        m, _r = P.matrix(i, t)
        if m is None: continue
        G = P.groups(i, q, t)
        for e, w in zip(G, where(G, placed(W0, m))):
            if not need[w].all() and any(P.asked(i, q, t, [e])): need[w] = True
    return need


def before(T, near, own, still, reach):
    """how much of the triangles near is seen with each of the triangles T closely (at most reach) in front of it, from outside: T, near in one
    pose; own: all triangles of the instance, the first of them T; still: contact_view (the scenery)"""
    out = np.zeros(len(T))
    if not len(T) or not len(near): return out
    n = np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]); a = np.linalg.norm(n, axis=1); k = a > 1e-9; near, n, a = near[k], n[k] / a[k, None], a[k] / 2
    w = np.array([(1 / 3, 1 / 3, 1 / 3), (.8, .1, .1), (.1, .8, .1), (.1, .1, .8)])
    if len(near) > 400: k = np.argsort(-a, kind='stable')[:400]; near, n, a = near[k], n[k], a[k]
    S = np.einsum('sk,tkd->tsd', w, near).reshape(-1, 3); n = np.repeat(n, len(w), 0); a = np.repeat(a / len(w), len(w))
    lo, hi = own.min(1), own.max(1); v = types.SimpleNamespace(st=own, lo=lo, hi=hi, tris=still.tris)
    for d in DIRS:
        c = np.abs(n @ d) > .35
        if not c.any(): continue
        hit = np.zeros(len(T)); X = S[c] + d * 1e-3; F = coverpatch.first(X, d, v, reach); k = [x for x, (t, _u) in enumerate(F) if 0 <= t < len(T)]
        if not k: continue
        Y = np.array([X[x] + d * (F[x][1] + 1e-3) for x in k])                # and on from there: nothing else in the way
        free = ~still.hit(Y, d, own, lo, hi, still.RAY) & ~still.hit(Y, d, still.st, still.lo, still.hi, still.RAY)
        np.add.at(hit, [F[x][0] for x, f in zip(k, free) if f], [a[c][x] for x, f in zip(k, free) if f]); out = np.maximum(out, hit)
    return out


def stays(P, i):
    """the poses instance i stays in, each once"""
    out = {}
    for a, _b, _fr in coverpatch.held(P, i):
        m, _r = P.matrix(i, a)
        if m is not None: out.setdefault(tuple(round(x, 3) for x in m), m)
    return list(out.values())


def under(P, i, q, q2, W0=None, W2=None):
    """the triangles W0 of part q that stand closely in front of part q2 (W2) of the same instance, whose steps would show q2 through them"""
    W0 = corners(P.parts[q])[1] if W0 is None else W0; W2 = corners(P.parts[q2])[1] if W2 is None else W2; hit = np.zeros(len(W0), bool)
    reach = P.top(q2) * moverank.VIEW_DIST ** 2 / (P.near * 65536)
    for m in stays(P, i):
        if hit.all(): break
        T = placed(W0, m); own = np.concatenate([T, placed(W2, m)] + [P.view.world(x, m) for x in P.view.own.get(i, ()) if x != q and x != q2])
        hit |= before(T, placed(W2, m), own, P.view, reach) > LEAST
    return hit


def guards(P, i, q):
    """moverank.own_guards for the half of a cut part that lies on nothing: the parts with steps it has to keep up with"""
    return [q2 for q2 in P.of.get(i, ()) if q2 != q and P.eff(q2) and under(P, i, q, q2).any()]


def halves(P, i, q):
    """which triangles of part q keep its steps (in corners()'s order), or None: not to be cut"""
    p = P.parts[q]
    if (i, q) in P.given or p.get('sprite') or 'block' in p or P.under.get(q) or 'cut' in p or any(x.get('ovbase') == q for x in P.parts): return None
    _at, W0 = corners(p); keep = lying(P, i, q, W0)
    while not keep.all() and keep.any():                             # what stands closely in front of those goes with them
        free = np.nonzero(~keep)[0]; b = under(P, i, q, q, W0[free], W0[keep])
        if not b.any(): break
        keep[free[b]] = True
    return None if keep.all() else keep


def pieces(p, mark, like, norm, mats):
    """part p as one part per mark (what is given for each triangle, in corners()'s order) -> {mark: part}. The normals are the whole part's"""
    cen, half = norm[p['obj']]; at, _T = corners(p); on = dict(zip(at, mark)); marks = list(dict.fromkeys(mark))
    if len(marks) == 1: return {marks[0]: dict(p)}
    lit = all(v[5][:3] == (0, 0, 0) for s in p['strips'] for v in s) or mats[p['mat']].get('env')
    get = emit._normals(p['strips'], (cen, -1 if max(half) > 4.0 else 1)) if lit and len(p['strips'][0][0]) < 7 else None
    one = (lambda v: tuple(v) + (tuple(get(v[:3])),)) if get else tuple; out = {}
    for want in marks:
        S = []
        for s, st in enumerate(p['strips']):
            k = 0
            while k < len(st) - 2:
                if (s, k) not in on or on[s, k] != want: k += 1; continue
                b = k
                while k < len(st) - 2 and (s, k) in on and on[s, k] == want: k += 1
                S.append([one(v) for v in ([st[b]] if b % 2 else []) + list(st[b:k + 2])])      # an odd one turned: first corner twice
        out[want] = dict(p, strips=S, like=like)
    return out


def made(base, cuts, norm, mats):
    """-> (parts, draws) of the scene with the cuts {(instance, part): which triangles keep their steps}"""
    parts, draws = list(base[0]), [dict(d) for d in base[1]]
    for (i, q), keep in sorted(cuts.items(), key=lambda x: x[0]):
        n = len(parts); parts += [dict(x, cut=k, like=q) for k, x in sorted(pieces(parts[q], [bool(k) for k in keep], q, norm, mats).items(), reverse=True)]; N = range(n, len(parts)); out = []
        for d in draws:
            if d['inst'] == i and d['part'] == q: out += [dict(d, part=x) for x in N]
            else: out.append(d)
        draws = out
    return parts, draws


def surfaces(g, ctx, insts, parts, draws, cuts):
    """depth_layers.ctx for them: the cut parts' face groups instead of the whole ones'"""
    surf = {}; names = {}
    for d in draws:
        if 'cut' in parts[d['part']]: names.setdefault((d['inst'], parts[d['part']]['like']), set()).add(d['part'])
    for k, G in ctx['surf'].items():
        if k[:2] in cuts:
            for q in sorted(names[k[:2]]):
                G2 = g.plane_groups(parts[q], ctx['pose_m'][k])
                if G2: surf[(k[0], q) + k[2:]] = G2
        else: surf[k] = G
    pose = dict(ctx['pose_m'])
    for k in surf:
        if k not in pose: pose[k] = ctx['pose_m'][(k[0], parts[k[1]]['like']) + k[2:]]
    whole = lambda q: parts[q]['like'] if q < len(parts) and 'cut' in parts[q] else q                  # which one lies on the other: by the whole parts
    front = lambda q, e, q2, e2, aq=None, aq2=None: ctx['front'](whole(q), e, whole(q2), e2, aq, aq2)
    return dict(ctx, surf=surf, pose_m=pose, front=front, view=g.contact_view(insts, parts, draws, ctx['mats']))


def plan(g, ctx, insts, parts, draws, mats, anims, given, near, ter, norm):
    """-> (zsteps, coverpatch's covers); parts and draws are changed where parts are cut"""
    ctx = dict(ctx, mats=mats, upon={}, views=({}, {}, {})); base = parts, draws
    def run(cuts):
        ps, ds = made(base, cuts, norm, mats) if cuts else base; c = surfaces(g, ctx, insts, ps, ds, cuts) if cuts else ctx
        z = moverank.plan(g, c, insts, ps, ds, mats, anims, given, near, ter); P = moverank.plan.planner
        return z, coverpatch.plan(P, z, near, ter), ps, ds
    best = run({}); cuts = {}; tried = set()
    for _ in range(ROUNDS):
        z, C, ps, ds = best; P = C.P; new = {}
        for (i, q), w in sorted(C.by.items()):
            if w < GAIN or (i, q) in tried or q >= len(parts): continue
            tried.add((i, q)); k = halves(P, i, q)
            if k is not None: new[i, q] = k
        if not new: break
        r = run({**cuts, **new})
        # what a cut part leaves now, both halves: cuts that are no use are undone
        def left(R, x): return sum(w for (i, q), w in R[1].by.items() if i == x[0] and (q == x[1] or R[2][q].get('cut') is not None and R[2][q]['like'] == x[1]))
        bad = [x for x in new if left(r, x) > left(best, x) - GAIN]
        if bad:
            new = {x: k for x, k in new.items() if x not in bad}
            if not new: continue
            r = run({**cuts, **new})
        if r[1].left < best[1].left - GAIN: best = r; cuts.update(new)
    z, C, ps, ds = best
    if cuts: parts[:] = ps; draws[:] = ds; C.P.parts, C.P.draws = parts, draws
    plan.cuts = cuts
    return z, C


def wrong(g, insts, parts, near, which):
    """after depth_layers: {(instance, whole part) of what is behind, of what is in front: area} where a still surface has so many more steps than
    one in front of it that it comes through, looked at from VIEWS (their mean); only pairs with one of the parts `which` (instance, whole part)"""
    root = lambda q: parts[q]['like'] if 'cut' in parts[q] else q; ctx = g.depth_layers.ctx; unit = 1 / (near * 65536)
    F = [(k, e) for k, G in ctx['surf'].items() if len(k) == 2 and not insts[k[0]].get('anim') for e in G if e[5]]
    if not F: return {}
    steps = np.array([g.zbias(max(1 if parts[k[1]].get('decal_front') else 0, parts[k[1]].get('xrank', 0))) for k, _e in F], float); reach = steps.max() * VIEWS[-1] ** 2 * unit
    n = np.array([e[0] for _k, e in F]); d = np.array([e[1] for _k, e in F]); lo = np.array([e[2] for _k, e in F]); hi = np.array([e[3] for _k, e in F]); c = (lo + hi) / 2
    f = np.array([1. if e[5] > 0 else -1. for _k, e in F]); mine = np.array([(k[0], root(k[1])) in which for k, _e in F]); view = None; out = {}
    near_by = {}
    for a in np.nonzero(mine)[0]:
        i = F[a][0][0]
        if i not in near_by:                                         # what is near the instance at all
            own = np.array([y for y in np.nonzero(mine)[0] if F[y][0][0] == i]); near_by[i] = np.nonzero(((lo <= hi[own].max(0) + reach) & (hi >= lo[own].min(0) - reach)).all(1))[0]
        N = near_by[i]; ax = int(np.argmax(np.abs(n[a]))); o = [x for x in range(3) if x != ax]
        k = N[((lo[N] <= hi[a] + reach) & (hi[N] >= lo[a] - reach)).all(1) & ((np.minimum(hi[N], hi[a]) - np.maximum(lo[N], lo[a]))[:, o] > .005).all(1) & (steps[N] != steps[a])]
        k = k[(k > a) | ~mine[k]]; dot = n[k] @ n[a]; k = k[(np.abs(dot) > .995) & (np.sign(dot) * f[k] == f[a])]
        for b, t in zip(k.tolist(), (f[a] * (c[k] @ n[a] - d[a])).tolist()):              # how far b lies in front of a
            x, y = (a, b) if t > 0 else (b, a); more = (steps[x] - steps[y]) * unit
            if abs(t) <= g.XDECAL_GAP or more * VIEWS[-1] ** 2 <= abs(t): continue        # one plane: depth_layers' ranks; x behind y
            (kx, ex), (ky, ey) = F[x], F[y]
            if not g.shapes_overlap(ey, ex, ax): continue
            if view is None: view = g.contact_view(insts, parts, ctx['draws'], ctx['mats'])
            if not view.seen(ky, ctx['pose_m'][ky], ey, kx, ctx['pose_m'][kx], ex): continue
            w = (kx[0], root(kx[1])), (ky[0], root(ky[1])); out[w] = out.get(w, 0) + min(ex[4], ey[4]) * sum(more * v * v > abs(t) for v in VIEWS) / len(VIEWS)
    return out


def still(g, insts, parts, draws, mats, obj_parts, norm, whole=()):
    """gen_disp.depth_layers, with parts of still objects cut in two where one rank is not enough (issue #89): a lock light of the Diner is
    a black plate and the lamps on it. The sign's face lies on the plate and has more steps than it, and the lamps, 7 mm in front of that
    face, had the plate's: from 4 units away the face hid them. The faces something lies on, or that lie on something, are one part; the
    others are one of their own that the front guard can raise. Where such a part has a twin (the same triangles in the same place, both
    switched by the game: the light, lit and dark), they need no steps over each other, only one of them is shown.
    Both only where less is wrong afterwards (wrong()); all else is as depth_layers alone makes it. whole: parts that stay as they are (a Force
    light and its lit partner take one rank together). -> what depth_layers returns; parts, draws, obj_parts are changed"""
    near = getattr(g.gen, 'near', 0.1); at = {}
    for d in draws: at.setdefault(d['part'], set()).add(d['inst'])
    moving = {q for q, I in at.items() if any(insts[i].get('anim') for i in I)}; refused = moving | set(whole) | {p['ovbase'] for p in parts if 'ovbase' in p}
    def run(todo):
        """todo: {part: which triangles are its first half, None: not cut}, with their twins -> depth_layers' result, parts, draws, new numbers, ranks"""
        ps, ds = [dict(p) for p in parts], [dict(d) for d in draws]; names = {}
        for q, keep in sorted(todo.items()):
            if keep is None: continue
            names[q] = []
            for k, x in sorted(pieces(ps[q], [bool(k) for k in keep], q, norm, mats).items(), reverse=True): names[q].append(len(ps)); ps.append(dict(x, cut=k, like=q))
        ds = [dict(d, part=x) for d in ds for x in names.get(d['part'], (d['part'],))]
        r = g.depth_layers(insts, ps, ds, mats, {(a, b) for a in todo for b in twins(a)} | {(b, a) for a in todo for b in twins(a)}); g.depth_layers.ctx.update(mats=mats, draws=ds)
        return r, ps, ds, names, {q: tuple(ps[x].get('xrank', 0) for x in names.get(q, (q,))) for q in range(len(parts))}
    same = {}
    def twins(q):
        if q not in same:
            key = lambda x: [[v[:3] for v in s] for s in parts[x]['strips']]; clear = lambda x: mats[parts[x]['mat']].get('blend') or mats[parts[x]['mat']].get('glass'); same[q] = []
            near_ = lambda x: any(insts[i]['flags'] & insts[j]['flags'] & 0x20 and max(abs(u - v) for u, v in zip(insts[i]['m'], insts[j]['m'])) <= 1e-3 for i in at[q] for j in at[x])
            if not clear(q): same[q] = [x for x in at if x != q and x not in moving and len(parts[x]['strips']) == len(parts[q]['strips']) and not clear(x) and near_(x) and key(x) == key(q)]
        return same[q]
    def halves_(q, touch):
        """the first half of part q: its faces that lie on another part's or another part's on them (None: it has only such, or none)"""
        p = parts[q]
        if q in refused or p.get('sprite') or p.get('decal_front') or p.get('dfronts') or 'block' in p or 'ovbase' in p: return None
        _at, W0 = corners(p); keep = np.zeros(len(W0), bool)
        for m, t in touch: keep[where([[None] * 6 + [t]], placed(W0, m))[0]] = True
        return keep if keep.any() and not keep.all() else None
    def change(todo):
        """{pair: how much more is wrong with todo than without}, over all parts that get other steps"""
        r = run(todo); a = r[4]; which = {(i, q) for q in at for i in at[q] if a[q] != ranks[q] or q in todo}
        if not which <= old[0]: old[0] |= which; b = run({}); old[1] = wrong(g, insts, b[1], near, old[0]); r = run(todo)
        now = wrong(g, insts, r[1], near, which); was = {x: v for x, v in old[1].items() if x[0] in which or x[1] in which}
        return {x: now.get(x, 0) - was.get(x, 0) for x in {**now, **was}}
    r = run({}); ranks = r[4]; old = [set(), {}]; lost = sorted(q for q in g.depth_layers.left if q not in refused); done = {}
    if lost:
        w = {}; pose = g.depth_layers.ctx['pose_m']; touch = {q: [(pose[k], np.array(e[6], float)) for k, e, q2 in g.depth_layers.touch.get(q, ()) if q2 not in twins(q)] for q in lost}      # (copies: the next run frees them)
        old[:] = [{(i, q) for q in lost for i in at[q]}, None]; old[1] = wrong(g, insts, r[1], near, old[0])
        for (_b, x), v in old[1].items(): w[x[1]] = w.get(x[1], 0) + v
        new = {}
        for q in lost:
            if w.get(q, 0) < SHOWS: continue
            h = halves_(q, touch[q])
            if h is not None: new[q] = h
        for q in list(new):
            for x in twins(q):
                if x not in new and x not in refused: new[x] = halves_(x, [(pose_, t) for pose_, t in touch.get(q, ())])
        new = {q: h for q, h in new.items() if h is not None}
        while new:
            ch = change(new); gain = lambda x: (sum(v for v in x if v > 0), -sum(v for v in x if v < 0)); own = {q: gain([v for y, v in ch.items() if {q, *twins(q)} & {y[0][1], y[1][1]}]) for q in new}
            bad = {q for q, (more, less) in own.items() if less - more < SHOWS or more > less / 10}
            if bad: new = {q: h for q, h in new.items() if not {q, *twins(q)} & bad}; continue
            more, less = gain(ch.values())
            if less - more >= SHOWS and more <= less / 10: done = new
            break
    r, ps, ds, names, _ranks = run(done)                              # again: what comes next takes depth_layers' own
    parts[:] = ps; draws[:] = ds; still.cuts = done
    for q, n in names.items():
        o = parts[q]['obj']; obj_parts[o] = [x for y in obj_parts[o] for x in (n if y == q else (y,))]
    return r

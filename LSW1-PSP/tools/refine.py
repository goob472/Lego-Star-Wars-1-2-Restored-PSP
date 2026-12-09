"""Edge-conforming triangle refinement near the podrace track (gen_disp).

The PS2 clips a triangle that crosses the camera's near plane; the PSP GE drops it whole (LSW2's engine already has
GU_CLIP_PLANES on, BOOT 0x420d0). LSW1's podrace floor is built from triangles up to 18 units across, and the race
camera rides 1.5 units above it, so every floor triangle the camera passed over vanished at once: a hole in the
ground behind and under the pod. LSW2's own PSP scenes avoid this with small triangles; this splits LSW1's large
ones the same way, only where the camera can go (near the area's race splines, the .fsp next to the .gsc).

An edge is split at its midpoint when it is longer than MAX_EDGE, lies within NEAR of a spline (horizontal
distance, world space through every instance of the object) and its low end is at most ABOVE over that spline point
(floors and the foot of walls: what the camera passes over or beside). The rule depends only on the edge's two end points,
so both triangles sharing an edge split it identically (no T-junction cracks); repeated until no edge qualifies.
Midpoints interpolate every vertex attribute (position, UV, colour, normal). Winding is preserved: each output
triangle is a 3-vertex strip in its original orientation. Nothing is removed or moved.
"""
import math, os, struct

MAX_EDGE = float(os.environ.get('GEN_REFINE_EDGE', '4.0'))
NEAR = float(os.environ.get('GEN_REFINE_NEAR', '14.0'))
ABOVE = float(os.environ.get('GEN_REFINE_ABOVE', '3.0'))   # up to this far above the track (the camera rides 1.5 up)


def fsp_points(path, step=2.0):
    """Spline points of an LSW1 .fsp (format: work/lsw1_levels/tools/gen_pod_fsp.py), densified to `step` units."""
    d = open(path, 'rb').read(); o = 8
    ver, n = struct.unpack_from('<ii', d, 0); pts = []
    for _ in range(n):
        npt = struct.unpack_from('<i', d, o)[0]; o += 12
        if ver >= 2: o += 8
        if ver >= 3: o += 8
        sp = [struct.unpack_from('<4f', d, o + 16 * k)[:3] for k in range(npt)]; o += 16 * npt
        for a, b in zip(sp, sp[1:]):
            m = max(1, int(math.dist(a, b) / step))
            pts += [tuple(a[i] + (b[i] - a[i]) * t / m for i in range(3)) for t in range(m)]
        if sp: pts.append(tuple(sp[-1]))
    return pts


BACKDROP = 60.0      # whole-scene mode: edges longer than this are skies / space backdrops, never split
BUDGET = float(os.environ.get('GEN_REFINE_BUDGET', '0.8')) * 1e6   # whole-scene mode: estimated added bytes allowed
VERT_BYTES = 23      # measured: podrace_b grew 2.4 MB for 103k added vertices


class _Everywhere:
    def near(self, *a): return True


class Grid:
    def __init__(self, pts, cell):
        self.c = cell; self.g = {}
        for x, y, z in pts: self.g.setdefault((int(x // cell), int(z // cell)), []).append((x, y, z))

    def near(self, x, y, z, r):
        cx, cz = int(x // self.c), int(z // self.c); r2 = r * r
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for px, py, pz in self.g.get((cx + i, cz + j), ()):
                    if (px - x) ** 2 + (pz - z) ** 2 <= r2 and y <= py + ABOVE: return True
        return False


def _mid(a, b):
    if b < a: a, b = b, a            # same float result whichever triangle asks
    v = [(a[i] + b[i]) * 0.5 for i in range(5)]
    v.append(tuple(int(round((a[5][i] + b[5][i]) * 0.5)) for i in range(4)))
    for k in range(6, len(a)):       # data normal(s)
        n = [(a[k][i] + b[k][i]) * 0.5 for i in range(3)]; ln = math.sqrt(sum(x * x for x in n)) or 1.0
        v.append(tuple(x / ln for x in n))
    return tuple(v)


def refine_strips(strips, xforms, grid):
    """strips -> (strips, n_split_edges). xforms: the object's instance matrices (16 floats, row-vector)."""
    if not xforms or not strips: return strips, 0
    tris = []
    for s in strips:
        for k in range(2, len(s)):
            t = (s[k - 2], s[k - 1], s[k]) if k % 2 == 0 else (s[k - 1], s[k - 2], s[k])
            if t[0][:3] != t[1][:3] and t[1][:3] != t[2][:3] and t[0][:3] != t[2][:3]: tris.append(t)   # skip strip padding
    memo = {}

    def want(a, b):
        key = (a[:3], b[:3]) if a[:3] <= b[:3] else (b[:3], a[:3])
        r = memo.get(key)
        if r is None:
            r = False
            if math.dist(a[:3], b[:3]) > MAX_EDGE and (math.dist(a[:3], b[:3]) <= BACKDROP or not isinstance(grid, _Everywhere)):
                mx, my, mz = ((a[i] + b[i]) * 0.5 for i in range(3))
                for m in xforms:
                    wx = mx * m[0] + my * m[4] + mz * m[8] + m[12]; wz = mx * m[2] + my * m[6] + mz * m[10] + m[14]
                    wy = min(a[1], b[1]) * m[5] + mx * m[1] + mz * m[9] + m[13]
                    if grid.near(wx, wy, wz, NEAR + math.dist(a[:3], b[:3]) * 0.5): r = True; break
            memo[key] = r
        return r

    nsplit = 0
    for _ in range(12):
        out = []; changed = False
        for a, b, c in tris:
            e = [want(a, b), want(b, c), want(c, a)]
            if not any(e): out.append((a, b, c)); continue
            changed = True; nsplit += sum(e)
            # rotate so the pattern starts at a fixed edge; winding (a, b, c) is kept throughout
            if e == [True, True, True]:
                ab, bc, ca = _mid(a, b), _mid(b, c), _mid(c, a)
                out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]; continue
            while not e[0] or (sum(e) == 2 and not e[1]):
                a, b, c = b, c, a; e = e[1:] + e[:1]
            if sum(e) == 1:                 # edge ab
                ab = _mid(a, b); out += [(a, ab, c), (ab, b, c)]
            else:                           # edges ab and bc
                ab, bc = _mid(a, b), _mid(b, c)
                out += [(ab, b, bc), (a, ab, bc), (a, bc, c)]
        tris = out
        if not changed: break
    return stripify(tris), nsplit


def stripify(tris):
    """Greedy re-stripping of oriented triangles (exact vertex tuples), winding kept: strip triangle k is
    (S[k], S[k+1], S[k+2]) for even k and (S[k+1], S[k], S[k+2]) for odd k, as the GE draws it."""
    by_edge = {}
    for i, (a, b, c) in enumerate(tris):
        for p, q, r in ((a, b, c), (b, c, a), (c, a, b)): by_edge.setdefault((p, q), []).append((i, r))
    used = [False] * len(tris); out = []

    def take(p, q):
        for i, r in by_edge.get((p, q), ()):
            if not used[i]: used[i] = True; return r
        return None

    for i, t in enumerate(tris):
        if used[i]: continue
        used[i] = True; S = list(t)
        while True:
            k = len(S) - 2
            x = take(S[-2], S[-1]) if k % 2 == 0 else take(S[-1], S[-2])
            if x is None: break
            S.append(x)
        out.append(S)
    return out


def refine_scene(gsc_path, insts, parts, obj_parts):
    """Refine every part near the area's race splines (no .fsp next to the scene: nothing changes)."""
    fsp = os.path.splitext(gsc_path)[0] + '.fsp'
    if os.environ.get('GEN_REFINE', '1') != '1': return None
    xf = {}
    for ins in insts: xf.setdefault(ins['obj'], []).append(ins['m'])
    if os.path.exists(fsp) and os.path.basename(fsp).lower().startswith('podrace'):   # ground race (dogfight's splines are flight paths)
        grid = Grid(fsp_points(fsp), NEAR + 10.0)
    else:
        # No race splines: split every large triangle (LSW2's own PSP scenes are built this small), when the
        # scene can afford it. Flying levels and big cutscene sets (dogfight_a +28 MB) are left as they are, like
        # LSW2's Hoth Battle; backdrop triangles (an edge over BACKDROP) are never split.
        if os.environ.get('GEN_REFINE_ALL', '1') != '1': return None
        add = 0
        for k, lst in enumerate(obj_parts):
            if k not in xf: continue
            for pi in lst:
                for s in parts[pi]['strips']:
                    for j in range(2, len(s)):
                        e = sorted((math.dist(s[j - 2][:3], s[j - 1][:3]), math.dist(s[j - 1][:3], s[j][:3]),
                                    math.dist(s[j - 2][:3], s[j][:3])))
                        e = [x for x in e if x <= BACKDROP]          # backdrop edges are not split, the others are
                        if e and e[0] > 1e-6 and e[-1] > MAX_EDGE:
                            add += math.ceil(e[-1] / MAX_EDGE) * max(1, math.ceil(e[-2] / MAX_EDGE) if len(e) > 1 else 1) - 1
        if not add or add * 1.5 * VERT_BYTES > BUDGET: return dict(tris_before=0, tris_after=0, edges=0, skipped=add)
        grid = _Everywhere()
    st = dict(tris_before=0, tris_after=0, edges=0)
    old = {}; dv = 0
    for k, lst in enumerate(obj_parts):
        for pi in lst:
            P = parts[pi]
            n0 = sum(max(0, len(s) - 2) for s in P['strips'])
            new, ns = refine_strips(P['strips'], xf.get(k), grid)
            if ns:
                old[pi] = P['strips']; dv += sum(len(s) for s in new) - sum(len(s) for s in P['strips']); P['strips'] = new
            st['tris_before'] += n0; st['tris_after'] += sum(max(0, len(s) - 2) for s in P['strips']); st['edges'] += ns
    if isinstance(grid, _Everywhere) and dv * VERT_BYTES > BUDGET:      # the real result is over budget: undo
        for pi, s0 in old.items(): parts[pi]['strips'] = s0
        return dict(tris_before=0, tris_after=0, edges=0, skipped=st['tris_after'] - st['tris_before'])
    return st

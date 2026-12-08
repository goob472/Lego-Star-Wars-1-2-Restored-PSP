"""Generate a PSP DISP chunk (+ matching MS00) from PS2 scene data (OBJ0 + INST + MS00).

Layout follows the engine loader (BOOT.BIN 0x30970) and the observed LSW2 files; see PORT_NOTES.md.
All pointers are relative to their own field (0 = null). Positions are written as s16 normalized per
object bounding box (VTYPE 0x116) and the per-instance matrix list re-applies centre/half-extent.

Specials (+0x6c/+0x70) are written empty for now (static geometry only).
"""
import struct, math, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import geom, emit, ms00
from nu20 import chunks

NORM = 32443.0
FLOATPOS = os.environ.get('GEN_FLOAT', '1') == '1'   # float positions (TT hub style); s16 path renders wrong


class Buf:
    def __init__(self):
        self.b = bytearray(); self.fix = []  # (field_off, label) relative pointers
        self.labels = {}

    def here(self): return len(self.b)
    def align(self, n): self.b += bytes((-len(self.b)) % n)
    def label(self, name): self.labels[name] = len(self.b)
    def u32(self, v): self.b += struct.pack('<I', v & 0xffffffff)
    def i32(self, v): self.b += struct.pack('<i', v)
    def f32(self, v): self.b += struct.pack('<f', v)
    def u16(self, v): self.b += struct.pack('<H', v & 0xffff)
    def raw(self, x): self.b += x
    def ptr(self, label):
        self.fix.append((len(self.b), label)); self.b += bytes(4)
    def ptr_at(self, off, label): self.fix.append((off, label))
    def resolve(self):
        for off, lab in self.fix:
            if lab is None: continue
            t = lab if isinstance(lab, int) else self.labels[lab]
            struct.pack_into('<i', self.b, off, t - off)


def f24(x): return struct.unpack('<I', struct.pack('<f', x))[0] >> 8


def ge_rec(buf, rtype, cmd, target_label=None):
    """8-byte master-list record; target filled later via special fixup list"""
    at = buf.here()
    buf.b += bytes([rtype, 0, 0, 0 if cmd != 0x10 else 0x10, 0, 0, 0, cmd])
    # first word for BASE+JUMP/CALL style records carries GE BASE cmd byte at [3]
    return at


def gen(gsc_bytes, name='generated', scene=None, keep_names=()):
    if scene is not None:
        return _gen_core(name=name, **scene)
    c = {t: (p, s) for t, p, s in chunks(gsc_bytes)[0]}
    op, osz = c['OBJ0']; o = gsc_bytes[op:op + osz]
    objs = geom.ps2_objects(o, op)
    ip, isz = c['INST']; ninst = struct.unpack_from('<I', gsc_bytes, ip + 8)[0]
    insts = []
    for i in range(ninst):
        r = ip + 16 + i * 80
        m = struct.unpack_from('<16f', gsc_bytes, r); t = struct.unpack_from('<4I', gsc_bytes, r + 64)
        insts.append(dict(m=m, obj=t[0] & 0xffff, flags=t[1], anim=t[2] != 0))
    mp, msz = c['MS00']; nmat = struct.unpack_from('<I', gsc_bytes, mp + 8)[0]
    mats = []
    for i in range(nmat):
        g = gsc_bytes[mp + 16 + i * 464: mp + 16 + (i + 1) * 464]
        tex = struct.unpack_from('<i', g, 0x1a4)[0]
        grp = struct.unpack_from('<h', g, 0x1a8)[0]
        # blob shadows (under stools, tables, booths): untextured, colour 0,0,0,0, alpha-blend flag (0x16c low
        # nibble 1), black vertices with alpha 0..40. The engine-lit path below would draw them opaque black.
        shadow = tex < 0 and struct.unpack_from('<4f', g, 0x180) == (0.0, 0.0, 0.0, 0.0) and g[0x16c] & 0xf == 1
        # additive glass (blend nibble 2: Dexter's shelf jars, drinks dispenser, cups): black prelight with a low
        # vertex alpha. As engine-lit meshes they drew solid black; they keep their alpha with the material colour
        # as vertex colour instead (see the vertex-type choice below).
        glass = g[0x16c] & 0xf == 2 and os.environ.get('GEN_GLASS', '1') == '1'
        # environment-mapped (PS2 0x1af bit 1: the hub's episode lock discs, drinks dispenser): the engine generates
        # their UVs from vertex normals at runtime (material 0x2c8 = 0xf), so they need normals in the vertex
        # experiment (GEN_ENV_NORMALS=1): did not fix the black lock discs, so off by default
        env = bool(g[0x1af] & 2) and os.environ.get('GEN_ENV_NORMALS', '0') == '1'
        mats.append(dict(tex=tex, group=grp, shadow=shadow, glass=glass, env=env, col=struct.unpack_from('<3f', g, 0x180),
                         blend=g[0x16c] & 0xf))

    # flatten parts -> global draw-able "mesh" index
    parts = []  # (obj index, part index, material, strips)
    obj_parts = []
    for k, ob in enumerate(objs):
        lst = []
        for p in ob['parts']:
            st = emit.ps2_strips(p)
            if os.environ.get('GEN_TRIVIAL') and st:
                v = st[0][0]; st = [[v, (v[0] + 0.01,) + v[1:], (v[0], v[1] + 0.01) + v[2:]]]
            mi = p['material'] if p['material'] < nmat else 0
            if mats[mi]['shadow'] and os.environ.get('GEN_SHADOW', 'alpha') == 'drop': st = []
            # Untextured alpha-blended parts whose vertices all have alpha 0 draw nothing on PS2: LSW1's collision
            # and helper blocks (terr_cube, pick_col*, *_col, dummy*, terrnull*...). Converted they drew as solid
            # silver cubes. 442 parts in 56 scenes; textured ones (15) are kept in case their alpha changes at runtime.
            if (mats[mi]['blend'] == 1 and mats[mi]['tex'] < 0 and st and os.environ.get('GEN_KEEP_CLEAR') != '1'
                    and all(v[-1][3] == 0 for s in st for v in s)): st = []
            lst.append(len(parts)); parts.append(dict(obj=k, mat=mi, strips=st))
        obj_parts.append(lst)

    mode = os.environ.get('GEN_DECAL_MODE', 'order')   # 'lift' = old behaviour (floating table-top squares)
    if os.environ.get('GEN_DECAL_PUSH', '1') != '1':
        pass
    elif mode == 'lift':      # old behaviour: lift every decal to DECAL_GAP (visible floating plates, e.g. diner tables)
        n = sum(push_decals([parts[pi] for pi in lst]) for lst in obj_parts)
        if n: print('  decals pushed off their surfaces: %d parts' % n)
    else:
        order_decals(parts, obj_parts, mats)

    # Mirrored instances (negative determinant, e.g. LSW1's reflected room under the shiny Dexter's Diner floor,
    # y scale -1) flip triangle winding, so the PSP's back-face culling drops them. Give them a private copy of
    # their object whose strips start with a duplicated vertex (flips strip parity = reversed winding).
    if os.environ.get('GEN_MIRROR_TWINS') == '1':   # off: converted meshes are drawn two-sided (emit.py)
        def det3(m):
            return (m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8])
                    + m[2] * (m[4] * m[9] - m[5] * m[8]))
        objs = list(objs); twin = {}
        for ins in insts:
            k = ins['obj']
            if k >= len(objs) or det3(ins['m']) >= 0: continue
            if k not in twin:
                twin[k] = len(objs); objs.append(objs[k]); lst = []
                for pi in obj_parts[k]:
                    lst.append(len(parts))
                    parts.append(dict(parts[pi], strips=[[s[0]] + s for s in parts[pi]['strips'] if s]))
                obj_parts.append(lst)
            ins['obj'] = twin[k]

    # object normalization (centre, half extent) from actual vertices (fallback: trailer bounds)
    norm = []
    for k, ob in enumerate(objs):
        pts = [v for pi in obj_parts[k] for s in parts[pi]['strips'] for v in s]
        if pts:
            mn = [min(v[i] for v in pts) for i in range(3)]; mx = [max(v[i] for v in pts) for i in range(3)]
        else:
            bd = ob.get('bounds') or (-1, -1, -1, 1, 1, 1); mn, mx = list(bd[:3]), list(bd[3:6])
        cen = [(mn[i] + mx[i]) / 2 for i in range(3)]; half = [max((mx[i] - mn[i]) / 2, 1e-4) for i in range(3)]
        norm.append((cen, half))

    specs = []
    if 'SPEC' in c:
        sp_, _ = c['SPEC']; nspec = struct.unpack_from('<I', gsc_bytes, sp_ + 8)[0]
        for i in range(nspec):
            r = sp_ + 16 + i * 80
            specs.append(dict(m=struct.unpack_from('<16f', gsc_bytes, r), tail=struct.unpack_from('<4I', gsc_bytes, r + 64)))
        bound, _ = anim_plan(gsc_bytes, keep_names)
        for spc in specs: spc['bind'] = spc['tail'][0] in bound
    return _gen_core(name=name, objs=objs, insts=insts, mats=mats, parts=parts, obj_parts=obj_parts, norm=norm, specs=specs)


DECAL_GAP = float(os.environ.get('GEN_DECAL_GAP', '0.03'))


def _tris(strips):
    import numpy as np
    out = []
    for st in strips:
        for j in range(len(st) - 2):
            t = [st[j][:3], st[j + 1][:3], st[j + 2][:3]]
            out.append(t if j % 2 == 0 else [t[0], t[2], t[1]])     # strip parity -> consistent winding
    return np.array(out, dtype=float).reshape(-1, 3, 3)


def push_decals(ps):
    """Flat decal parts (neon signs, labels, panel inlays) that lie within DECAL_GAP of another part of the same
    object. LSW1 places them 0-1.3 cm off their surface, which the PS2's 24-bit depth buffer separates but the
    PSP's 16-bit one cannot at room distance (and the GE has no depth bias): they z-fight with the surface.
    Move each such part along its own facing so it sits DECAL_GAP in front of whatever it overlaps.
    Returns the number of parts moved."""
    import numpy as np
    T = [_tris(p['strips']) for p in ps]
    moved = 0
    for a, pa in enumerate(ps):
        ta = T[a]
        if not len(ta) or len(ta) > 64: continue
        na = np.cross(ta[:, 1] - ta[:, 0], ta[:, 2] - ta[:, 0]); la = np.linalg.norm(na, axis=1)
        if (la < 1e-9).any(): ta, na, la = ta[la >= 1e-9], na[la >= 1e-9], la[la >= 1e-9]
        if not len(ta): continue
        na = na / la[:, None]; n0 = na[0]
        if (na @ n0 < 0.995).any(): continue                     # not a flat one-sided decal
        da = ta.reshape(-1, 3) @ n0
        if da.max() - da.min() > 0.002: continue
        d0 = da.mean(); ca = ta.mean(1)
        need = 0.0
        for b, tb in enumerate(T):
            if b == a or not len(tb): continue
            nb = np.cross(tb[:, 1] - tb[:, 0], tb[:, 2] - tb[:, 0]); lb = np.linalg.norm(nb, axis=1)
            keep = lb >= 1e-9; tb, nb = tb[keep], nb[keep] / lb[keep, None]
            par = np.abs(nb @ n0) > 0.995
            if not par.any(): continue
            tb = tb[par]
            sd = d0 - tb.mean(1) @ n0                            # how far a sits in front of b along a's facing
            close = np.abs(sd) < DECAL_GAP
            if not close.any(): continue
            for t, g in zip(tb[close], sd[close]):
                # overlap: a vertex/centroid of either triangle inside the other, in a's plane
                if any(_inside(q, t, n0) for q in list(ca) + list(ta.reshape(-1, 3))) or                    any(_inside(q, tt, n0) for tt in ta for q in list(t) + [t.mean(0)]):
                    need = max(need, DECAL_GAP - g)
        if need > 0:
            off = n0 * need
            pa['strips'] = [[(v[0] + off[0], v[1] + off[1], v[2] + off[2]) + tuple(v[3:]) for v in st]
                            for st in pa['strips']]
            T[a] = _tris(pa['strips']); moved += 1
    return moved


DECAL_MIN = float(os.environ.get('GEN_DECAL_MIN', '0.003'))


def decal_relations(ps):
    """Same tests as push_decals, without moving anything: [(decal a, base b, signed gap of a in front of b)]."""
    import numpy as np
    T = [_tris(p['strips']) for p in ps]
    # bounding boxes: pairs that cannot overlap within DECAL_GAP are skipped (speed only; same result)
    BB = [(t.reshape(-1, 3).min(0) - DECAL_GAP, t.reshape(-1, 3).max(0) + DECAL_GAP) if len(t) else None for t in T]
    out = []
    for a, pa in enumerate(ps):
        ta = T[a]
        if not len(ta) or len(ta) > 64: continue
        amn, amx = BB[a]
        na = np.cross(ta[:, 1] - ta[:, 0], ta[:, 2] - ta[:, 0]); la = np.linalg.norm(na, axis=1)
        if (la < 1e-9).any(): ta, na, la = ta[la >= 1e-9], na[la >= 1e-9], la[la >= 1e-9]
        if not len(ta): continue
        na = na / la[:, None]; n0 = na[0]
        if (na @ n0 < 0.995).any(): continue
        da = ta.reshape(-1, 3) @ n0
        if da.max() - da.min() > 0.002: continue
        d0 = da.mean(); ca = ta.mean(1)
        for b, tb in enumerate(T):
            if b == a or not len(tb): continue
            if (BB[b][0] > amx).any() or (BB[b][1] < amn).any(): continue
            nb = np.cross(tb[:, 1] - tb[:, 0], tb[:, 2] - tb[:, 0]); lb = np.linalg.norm(nb, axis=1)
            keep = lb >= 1e-9; tb, nb = tb[keep], nb[keep] / lb[keep, None]
            par = np.abs(nb @ n0) > 0.995
            if not par.any(): continue
            tb = tb[par]
            sd = d0 - tb.mean(1) @ n0
            close = np.abs(sd) < DECAL_GAP
            if not close.any(): continue
            fac = np.sign(nb[par] @ n0)                          # +1 same facing, -1 back-to-back (thin slab)
            tc, gc, fc = tb[close], sd[close], fac[close]
            # a's centroids/corners inside t, or t's corners/centroid inside one of a's triangles (all at once)
            qa = np.concatenate([ca, ta.reshape(-1, 3)])
            hit = _inside_any(qa[None, :, :], tc, n0).any(1)
            qt = np.concatenate([tc, tc.mean(1)[:, None, :]], 1)              # (k, 4, 3)
            hit |= _inside_any(qt.reshape(-1, 3)[None, :, :], ta, n0).any(0).reshape(len(tc), 4).any(1)
            if hit.any():
                g = gc[hit]; i = int(np.argmin(np.abs(g)))                    # first smallest |gap|, as before
                out.append((a, b, float(g[i]), n0, 1 if fc[hit].sum() >= 0 else -1))
    return out


def _inside_any(P, T, n):
    """P (1, m, 3) points, T (k, 3, 3) triangles -> (k, m): point strictly inside the triangle (projected on n).
    Same sums as _inside, written out per component."""
    import numpy as np
    a, b, c = T[:, 0][:, None, :], T[:, 1][:, None, :], T[:, 2][:, None, :]

    def s(u, v):        # dot(cross(u, v), n), np.cross component formulas
        x = u[..., 1] * v[..., 2] - u[..., 2] * v[..., 1]
        y = u[..., 2] * v[..., 0] - u[..., 0] * v[..., 2]
        z = u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
        return x * n[0] + y * n[1] + z * n[2]
    s0, s1, s2 = s(b - a, P - a), s(c - b, P - b), s(a - c, P - c)
    e = 1e-7
    return ((s0 > e) & (s1 > e) & (s2 > e)) | ((s0 < -e) & (s1 < -e) & (s2 < -e))


def order_decals(parts, obj_parts, mats):
    """Decals (flat parts 0-3 cm off a parallel part of the same object: inlays, signs, labels, table-top squares)
    z-fight on the PSP's 16-bit depth buffer. The engine draws the world with depth test GEQUAL, so the FRONT part of
    a pair wins wherever it is drawn AFTER the back part. Old 'lift' mode moved every decal 3 cm off its surface
    (floating table-top squares, signs standing off walls, 4-6 cm when stacked). Here LSW1's positions are kept and the
    draw list is ordered: within a material group the front part's material follows the back part's (parts sharing a
    material get a per-part rank). Pairs under DECAL_MIN apart are nudged to DECAL_MIN (3 mm). Only a pair whose
    front part is drawn in an EARLIER group than its back part (or a material cycle) is separated by the old gap.
    Back-to-back pairs (two faces of a thin slab) are left exactly as LSW1 has them."""
    flat = {}                                   # flat part -> its facing normal
    pairs = {}                                  # (front, back) -> (gap >= 0, normal pointing from back to front)
    for lst in obj_parts:
        for a, b, g, n0, s in decal_relations([parts[pi] for pi in lst]):
            A, Bp = lst[a], lst[b]; flat[A] = n0
            if s < 0: continue
            if abs(g) < 0.0005:   # coplanar: PS2 resolves ties by draw order (later material wins); same rule here
                ka, kb = (parts[A]['mat'], A), (parts[Bp]['mat'], Bp)
                fr, bk = (A, Bp) if ka > kb else (Bp, A); n = n0   # same facing: n0 points to the viewer side
                g = 0.0
            else:
                fr, bk, n = (A, Bp, n0) if g >= 0 else (Bp, A, n0)
            k = (fr, bk)
            if k not in pairs or abs(g) < pairs[k][0]: pairs[k] = (abs(g), n)
    for (fr, bk) in list(pairs):                # mutual flat pairs show up twice; keep one direction
        if (bk, fr) in pairs and pairs[(bk, fr)][0] < pairs[(fr, bk)][0]: del pairs[(fr, bk)]
    grp = lambda pi: mats[parts[pi]['mat']]['group']
    split = set()                               # pairs that cannot be ordered: separated geometrically
    while True:
        edges = {}
        for (fr, bk) in pairs:
            if (fr, bk) in split: continue
            mf, mb = parts[fr]['mat'], parts[bk]['mat']
            if mf != mb and grp(fr) == grp(bk): edges.setdefault(mb, set()).add(mf)
        nodes = set(edges) | {m for s_ in edges.values() for m in s_}
        indeg = {m: 0 for m in nodes}
        for s_ in edges.values():
            for m in s_: indeg[m] += 1
        ready = [m for m in nodes if indeg[m] == 0]; seen = set()
        while ready:
            m = ready.pop(); seen.add(m)
            for x in edges.get(m, ()):
                indeg[x] -= 1
                if indeg[x] == 0: ready.append(x)
        cyc = nodes - seen
        bad = [k for k in pairs if k not in split and (grp(k[0]) < grp(k[1]) or
               (parts[k[0]]['mat'] in cyc and parts[k[1]]['mat'] in cyc and parts[k[0]]['mat'] != parts[k[1]]['mat']))]
        if not bad: break
        split |= set(bad[:1]) if not any(grp(k[0]) < grp(k[1]) for k in bad) else {k for k in bad if grp(k[0]) < grp(k[1])}
    # material order inside each group: index order, except that a front material waits for its back materials
    import heapq
    for gid in sorted({M['group'] for M in mats}):
        ms = [mi for mi, M in enumerate(mats) if M['group'] == gid]
        indeg = {m: 0 for m in ms}
        for m in ms:
            for x in edges.get(m, ()):
                if x in indeg: indeg[x] += 1
        h = [m for m in ms if indeg[m] == 0]; heapq.heapify(h); k = 0
        while h:
            m = heapq.heappop(h); mats[m]['ord'] = k; k += 1
            for x in edges.get(m, ()):
                if x in indeg:
                    indeg[x] -= 1
                    if indeg[x] == 0: heapq.heappush(h, x)
        assert k == len(ms), 'material order cycle in group %d' % gid
    # per-part rank for front parts sharing their back part's material (chain depth)
    rank = {}
    for _ in range(16):
        ch = False
        for (fr, bk) in pairs:
            if (fr, bk) in split or parts[fr]['mat'] != parts[bk]['mat']: continue
            r = rank.get(bk, 0) + 1
            if rank.get(fr, 0) < r and r < 16: rank[fr] = r; ch = True
        if not ch: break
    for pi, r in rank.items(): parts[pi]['drank'] = r
    # moves: move the flat FRONT part forward (or, if only the back part is flat, the back part backward)
    move = {}
    for (fr, bk), (gap, n) in pairs.items():
        need = (DECAL_GAP if (fr, bk) in split else DECAL_MIN) - gap
        if need <= 0: continue
        pi, d = (fr, n * need) if fr in flat else (bk, -n * need)
        if pi not in move or (move[pi] ** 2).sum() < (d ** 2).sum(): move[pi] = d
    for pi, off in move.items():
        parts[pi]['strips'] = [[(v[0] + off[0], v[1] + off[1], v[2] + off[2]) + tuple(v[3:]) for v in st]
                               for st in parts[pi]['strips']]
    if os.environ.get('GEN_DECAL_DEBUG'):
        for (fr, bk) in sorted(split):
            print('    split: front part %d (obj %d mat %d grp %d) back part %d (mat %d grp %d) gap %.1f mm' % (
                fr, parts[fr]['obj'], parts[fr]['mat'], grp(fr), bk, parts[bk]['mat'], grp(bk), pairs[(fr, bk)][0] * 1000))
    big = max([float((o ** 2).sum()) ** .5 for o in move.values()] or [0])
    st = dict(pairs=len(pairs), ordered=len(pairs) - len(split), split=len(split),
              nudged=sum(1 for k in pairs if k not in split and pairs[k][0] < DECAL_MIN), max_move_mm=round(big * 1000, 1))
    print('  decals: %(pairs)d pairs, %(ordered)d kept in place by draw order (%(nudged)d nudged to 3 mm), '
          '%(split)d separated by the old gap; largest move %(max_move_mm)s mm' % st)
    order_decals.stats = st


def _inside(p, tri, n):
    import numpy as np
    a, b, c = tri
    s = (np.dot(np.cross(b - a, p - a), n), np.dot(np.cross(c - b, p - b), n), np.dot(np.cross(a - c, p - c), n))
    e = 1e-7
    return (s[0] > e and s[1] > e and s[2] > e) or (s[0] < -e and s[1] < -e and s[2] < -e)



# Draws left out on purpose, per source scene: {gsc file name: {(instance, PS2 material)}}.
SCENE_SKIP_DRAWS = {
    # Dexter's Diner: the neon sign (mat 209, tex 12) of the window unit on the wall the camera rail runs along
    # (instance 1146, x 57.96-58.41, z 50.5). The camera sits ~0.2 m from it (measured at 58.29,0.58,50.31 in game)
    # and never looks that way, so the sign only shows as huge pink blotches. the owner 2026-12-07: remove only this copy.
    'map_e.gsc': {(1146, 209)},
}


def _gen_core(name, objs, insts, mats, parts, obj_parts, norm, specs):
    ninst = len(insts); nmat = len(mats)
    # draws: one per (instance, part) ; sorted instances go into material blocks, dynamic into trailing list
    draws = []
    skip = {int(q) for q in os.environ.get('GEN_SKIP_INST', '').split(',') if q}   # debug: hide instances
    nodyn = {int(q) for q in os.environ.get('GEN_NODYN', '').split(',') if q}   # debug: draw these as static
    skip_part = {tuple(int(x) for x in q.split(':')) for q in os.environ.get('GEN_SKIP_PART', '').split(',') if q}
    skip_part |= SCENE_SKIP_DRAWS.get(name.lower(), set())
    dummy = {}
    for ii, ins in enumerate(insts):
        if ins['obj'] >= len(objs) or ii in skip: continue
        live = [q for q in obj_parts[ins['obj']] if parts[q]['strips']]
        if os.environ.get('GEN_DYN_DUMMY') == '1' and ins['flags'] & 0x20 and ii not in nodyn and live:
            k = ins['obj']
            if k not in dummy:   # degenerate triangle: draws nothing, takes the instance's first record
                q0 = min(live, key=lambda q: parts[q]['mat']); v = parts[q0]['strips'][0][0]
                dummy[k] = len(parts); parts.append(dict(obj=k, mat=parts[q0]['mat'], strips=[[v, v, v]]))
            draws.append(dict(inst=ii, part=dummy[k], mat=parts[dummy[k]]['mat'], dyn=True))
        for pi in sorted(obj_parts[ins['obj']], key=lambda q: (mats[parts[q]['mat']].get('ord', parts[q]['mat']),
                                                               parts[q]['mat'], parts[q].get('drank', 0))):
            if (ii, parts[pi]['mat']) in skip_part: continue
            if parts[pi]['strips']:
                draws.append(dict(inst=ii, part=pi, mat=parts[pi]['mat'],
                                  dyn=bool(ins['flags'] & 0x20) and ii not in nodyn))

    lim = int(os.environ.get('GEN_MAX_DRAWS', '0'))
    if lim: draws = draws[:lim]
    groups = sorted(set(m['group'] for m in mats))
    mat_order = [mi for gid in groups for mi in sorted((m for m in range(nmat) if mats[m]['group'] == gid),
                                                       key=lambda m: (mats[m].get('ord', m), m))]

    B = Buf()
    B.raw(b'DISP'); B.u32(0)            # size patched later
    S0 = 8
    # ---------------- header (s0 .. s0+0x90) ----------------
    H = B.here(); B.raw(bytes(0x90))

    def hptr(off, label): B.ptr_at(H + off, label)

    def hval(off, v): struct.pack_into('<I', B.b, H + off, v & 0xffffffff)

    # ---------------- master list ----------------
    B.align(16); B.label('master')
    rec_index = {}     # draw id -> index of its 0x82 record
    mat_block = {}; mat_8b = {}
    recs = []          # (at, type, target_label or None, gecmd, hi_base)

    def rec(t, cmd, tgt=None, base=0):
        at = B.here(); B.b += bytes(8); recs.append((at, t, tgt, cmd, base)); return at
    nrec = 0
    by_mat = {}
    for di, dr in enumerate(draws):
        if not dr['dyn']: by_mat.setdefault(dr['mat'], []).append(di)
    for gid in groups:
        gm = [mi for mi in mat_order if mats[mi]['group'] == gid]
        for j, mi in enumerate(gm):
            start = rec(0x85, 0x08, ('blockend', mi), 0x10); mat_block[mi] = start
            if mats[mi]['tex'] >= 0: rec(0x87, 0x00); rec(0x87, 0x00)
            rec(0x80, 0x0a, ('mat', mi), 0x10)
            mat_8b[mi] = rec(0x8b, 0x08, None, 0x10)
            for di in by_mat.get(mi, []):
                rec(0x83, 0x00, ('mtx', draws[di]['inst']))
                rec_index[di] = len(recs); rec(0x82, 0x00, ('mesh', draws[di]['part']))
            if j == len(gm) - 1:
                B.labels[('blockend', mi)] = B.here()   # last block of a group: skip lands on the group's RET
                rec(0x84, 0x0b)
            else:
                B.labels[('blockend', mi)] = B.here()
    rec(0x87, 0x00)
    for di, dr in enumerate(draws):
        if dr['dyn']:
            rec(0x83, 0x00, ('mtx', dr['inst']))
            rec_index[di] = len(recs); rec(0x82, 0x00, ('mesh', dr['part']))
    # instances with no draws: BOOT 0x3404c still reads record recarr[0]-1 as the instance's 0x83 matrix record and
    # writes through its target, so give each one a private mtx record (+ a 0x87 filler) inside the list, where the
    # loader relocates it (records after the 0x8e end are left unrelocated)
    has = {dr['inst'] for dr in draws}
    erec = {}
    for ii in range(ninst):
        if ii not in has:
            rec(0x83, 0x00, ('mtx', ii)); erec[ii] = len(recs); rec(0x87, 0x00)
    rec(0x8e, 0x00)
    hval(0x04, len(recs)); hptr(0x08, 'master')

    # ---------------- name ----------------
    B.label('name'); B.raw(name.encode() + b'\x00'); B.align(4); hptr(0x00, 'name')

    # ---------------- instance tables ----------------
    inst_draws = [[di for di, dr in enumerate(draws) if dr['inst'] == ii] for ii in range(ninst)]
    flat = [di for ii in range(ninst) for di in inst_draws[ii]]
    starts = []; acc = 0
    for ii in range(ninst): starts.append(acc); acc += len(inst_draws[ii])
    B.label('insttab')
    for ii in range(ninst):
        B.u32(len(inst_draws[ii])); B.ptr(('matarr', starts[ii])); B.ptr(('erec', ii) if ii in erec else ('recarr', starts[ii]))
    hval(0x10, ninst); hptr(0x14, 'insttab')
    B.label('nparts'); [B.u16(len(inst_draws[ii])) for ii in range(ninst)]; B.align(4); hptr(0x18, 'nparts')
    B.label('starts'); [B.u16(starts[ii]) for ii in range(ninst)]; B.align(4); hptr(0x1c, 'starts')
    B.label('recarr')
    for k, di in enumerate(flat): B.labels[('recarr', k)] = B.here(); B.u32(rec_index[di])
    B.labels[('recarr', len(flat))] = B.here()
    for ii in sorted(erec): B.labels[('erec', ii)] = B.here(); B.u32(erec[ii])
    hptr(0x20, 'recarr')
    B.label('matarr')
    for k, di in enumerate(flat): B.labels[('matarr', k)] = B.here(); B.u32(draws[di]['mat'])
    B.labels[('matarr', len(flat))] = B.here()
    hptr(0x24, 'matarr')
    # scratch / runtime tables sized from counts (generous)
    B.label('t28'); B.raw(bytes(4 * ninst + 16)); hptr(0x28, 't28')
    B.label('t2c'); B.f32(20.0); B.raw(bytes(4 * ninst + 16)); hptr(0x2c, 't2c')
    # bitsets cleared by BOOT.BIN 0x102c4: sizes in 16-byte units, from #inst and #mat
    n30 = 16 * ((((ninst + 7) // 8) * 2) // 16 + 1)
    n58 = 16 * (((nmat + 7) // 8) // 16 + 1)
    B.align(16); B.label('t30'); B.raw(bytes(n30)); hptr(0x30, 't30')
    B.label('t34'); B.raw(bytes(n30)); hptr(0x34, 't34')
    B.label('t58'); B.raw(bytes(n58)); hptr(0x58, 't58')
    B.label('t5c'); B.raw(bytes(n58)); hptr(0x5c, 't5c')
    B.label('t48'); B.raw(bytes(4 if insts[ii]['flags'] & 0x20 else 5 for ii in range(ninst))); B.align(16)
    hptr(0x48, 't48')

    # ---------------- per-material structs ----------------
    ndyn = {mi: 0 for mi in range(nmat)}
    for dr in draws:
        if dr['dyn']: ndyn[dr['mat']] += 1
    nslot = {mi: 1 + 2 * ndyn[mi] for mi in range(nmat)}   # material struct +0x38
    for mi in range(nmat):
        B.label(('mstruct', mi))
        base = B.here()
        B.ptr_at(base + 0x00, None); B.raw(bytes(0x40))
        B.fix.append((base + 0x00, S0))
        B.fix.append((base + 0x08, ('m8', mi)))
        B.fix.append((base + 0x0c, mat_block.get(mi)))
        B.fix.append((base + 0x10, ('m10', mi)))
        B.fix.append((base + 0x18, mat_8b.get(mi)))
        struct.pack_into('<I', B.b, base + 0x20, 1)
        B.fix.append((base + 0x28, ('m28', mi)))
        B.fix.append((base + 0x2c, ('m2c', mi)))
        struct.pack_into('<I', B.b, base + 0x04, mi)
        struct.pack_into('<I', B.b, base + 0x38, nslot[mi])
    B.label('matptrs')
    for mi in range(nmat): B.ptr(('mstruct', mi))
    hval(0x4c, nmat); hptr(0x54, 'matptrs')
    for mi in range(nmat): B.label(('m8', mi)); B.raw(bytes(0x34))
    B.align(8)
    for mi in range(nmat): B.label(('m10', mi)); B.u32(0x1000008d); B.u32(0x08000000)
    for mi in range(nmat):
        n = nslot[mi]
        B.label(('m28', mi)); B.raw(bytes(8 * n)); B.label(('m2c', mi)); B.raw(bytes(8 * n))

    # ---------------- material groups ----------------
    B.align(4); B.label('groups')
    first = 0
    for gid in groups:
        gm = [mi for mi in mat_order if mats[mi]['group'] == gid]
        e = B.here()
        B.i32(gid); B.ptr(mat_block[gm[0]]); B.u32(0); B.u32(0)
        B.ptr(e); B.u32(1); B.u32(0); B.ptr(S0)
        B.u32(len(gm) | (first << 16)); first += len(gm)
    hval(0x60, len(groups)); hptr(0x64, 'groups')

    # ---------------- specials + misc ----------------
    B.align(16); B.label('specials')
    name_fixes = []  # (offset of +0xb4 field, NTBL name offset) resolved at file assembly
    for i, spc in enumerate(specs):
        e = B.here(); ii = spc['tail'][0]
        for _ in range(2):
            for v in spc['m']: B.f32(v)
        ob = insts[ii]['obj'] if ii < ninst else 0
        cen, half = norm[ob] if ob < len(norm) else ([0, 0, 0], [1, 1, 1])
        for k in range(3): B.f32(cen[k] - half[k])
        B.f32(1.0)
        for k in range(3): B.f32(cen[k] + half[k])
        B.f32(1.0)
        for k in range(3): B.f32(cen[k])
        B.f32(math.sqrt(sum(h * h for h in half)))
        B.ptr(('instent', ii) if ii < ninst else None)
        if spc['tail'][1] is not None: name_fixes.append((B.here(), spc['tail'][1]))
        B.u32(0)
        # IABL index: LSW1's IABL (version 0) has one record per animated instance (INST tail word 2 != 0),
        # in instance order; the loader (BOOT 0x25b78) turns this index into a pointer and binds the record.
        ia = sum(1 for q in insts[:ii] if q.get('anim')) if ii < ninst and insts[ii].get('anim') and spc.get('bind') and os.environ.get('GEN_NO_IABL') != '1' else -1
        B.u32(6); B.ptr(('specslot', i)); B.u32(ii); B.i32(ia); B.u32(0); B.u32(0)
    hval(0x6c, len(specs)); hptr(0x70, 'specials')
    for i in range(len(specs)): B.labels[('specslot', i)] = B.here(); B.u32(0)
    B.u32(0); B.align(16)
    for ii in range(ninst): B.labels[('instent', ii)] = B.labels['insttab'] + ii * 12
    hval(0x68, sum(1 for i in insts if not i['flags'] & 0x20))
    B.label('t80'); B.raw(bytes(416)); hptr(0x80, 't80')
    B.label('t88'); B.u32(0x00fffe00); B.raw(bytes(12 + 16 * (ninst // 128))); hptr(0x88, 't88')
    B.label('t7c'); B.u32(1); B.u32(ninst); B.raw(bytes(0x68)); hptr(0x7c, 't7c')
    B.fix.append((B.labels['t7c'] + 0x14, 't7cbuf'))
    hval(0x84, ninst)

    # ---------------- meshes ----------------
    # LSW1 scenes repeat byte-identical meshes under different parts (Bonus_A: 321 copies, 497 KB); the area arena
    # is ~5.3 MB and the level's 64-slot 0x3da00 table is allocated after the scene, so emit each mesh once and
    # point every part that uses it at the same block (GEN_DEDUP=0 restores one copy per part).
    dedup = os.environ.get('GEN_DEDUP', '1') == '1'; mesh_at = {}

    def put_mesh(pi, blk, org):
        k = (bytes(blk), org)
        if dedup and k in mesh_at: B.labels[('mesh', pi)] = mesh_at[k]; return
        B.align(16); base = B.here(); B.raw(blk); B.labels[('mesh', pi)] = mesh_at[k] = base + org
    for pi, p in enumerate(parts):
        if 'block' in p:
            put_mesh(pi, *p['block'])
            continue
        if not p['strips']: continue
        cen, half = norm[p['obj']]
        B.align(16)
        hdr = bytearray(0x44)
        # +4 is a lighting/material-override pointer (null in LSW2 hub meshes)
        struct.pack_into('<f', hdr, 0x0c, math.sqrt(sum(h * h for h in half)))
        struct.pack_into('<3f', hdr, 0x24, *cen); struct.pack_into('<3f', hdr, 0x30, *half)
        xf = lambda x, y, z, c=cen, h=half: tuple((q - c[i]) / h[i] * NORM for i, q in enumerate((x, y, z)))
        if FLOATPOS: xf = lambda x, y, z: (x, y, z)
        # LSW2's engine discards vertices with partial alpha (a PS2 alpha of 113/128 = 226 makes the whole Dexter's
        # Diner floor vanish; 254 draws it). LSW1 gives mostly-opaque surfaces partial alpha so the reflected room
        # shows through; on PSP they would disappear, so alpha >= GEN_OPAQUE_A (PS2 scale, 0x80 = 1.0) is made
        # opaque. Faint layers (shadow/blend overlays) keep their alpha.
        thr = int(os.environ.get('GEN_OPAQUE_A', '0x60'), 0)
        M = mats[p['mat']]
        # experiment (2026-12-07): keep the PS2 vertex alpha for these PS2 material ids (e.g. Dexter's Diner floor = 0)
        if str(p['mat']) in os.environ.get('GEN_KEEP_ALPHA_MATS', '').split(','): thr = 0
        glass = M.get('glass') and all(v[5][0] < 0x20 and v[5][1] < 0x20 and v[5][2] < 0x20 for s_ in p['strips'] for v in s_)
        if glass:
            rgb = tuple(min(0x80, int(round(x * 0x80))) for x in M['col'])
            p['strips'] = [[v[:5] + (rgb + (min(v[5][3], 0x7d),),) + v[6:] for v in s_] for s_ in p['strips']]
        elif thr:
            p['strips'] = [[v[:5] + ((v[5][0], v[5][1], v[5][2], 0x80 if thr <= v[5][3] < 0x80 else v[5][3]),) + v[6:]
                            for v in s_] for s_ in p['strips']]
        # 8888 vertex colour when the mesh uses partial alpha (glass, fog, shadows); 5551 otherwise
        cols = [v[5] for s_ in p['strips'] for v in s_]
        # all-black prelight = engine-lit (material colour). LSW1 often stores alpha 0 with it (opaque on PS2,
        # where the material decides blending), so alpha is ignored here (those floors/walls were invisible).
        if mats[p['mat']].get('shadow') and os.environ.get('GEN_SHADOW', 'alpha') == 'alpha':
            vt = 0x11e          # translucent black: 8888 colour keeps the PS2 vertex alpha
        elif all(c_[0] == 0 and c_[1] == 0 and c_[2] == 0 for c_ in cols):
            vt = 0x122          # engine-lit on PS2 (black prelight, no normals in the data)
            if os.environ.get('GEN_LIT', '1') != '1':
                # PS2 has no normals for these; render prelit with neutral grey instead of guessing normals
                p['strips'] = [[v[:5] + ((0x60, 0x60, 0x60, v[5][3]),) for v in s_] for s_ in p['strips']]
                vt = 0x116
        elif any(c_[3] < 0x7e for c_ in cols):
            vt = 0x11e          # partial alpha: 8888 colour
        else:
            vt = 0x116          # prelit: 5551 colour
        if M.get('env') and vt in (0x116, 0x11e): vt |= 0x20      # + 8-bit normals (0x136 / 0x13e)
        tint = os.environ.get('GEN_DEBUG_TINT')     # debug: flat colour per vertex class (shadow/lit/alpha)
        if tint:
            cls = {0x11e: 'alpha' if not mats[p['mat']].get('shadow') else 'shadow', 0x122: 'lit'}.get(vt, 'prelit')
            rgb = {'shadow': (0x80, 0, 0), 'lit': (0, 0x80, 0), 'alpha': (0, 0, 0x80), 'prelit': (0x80, 0, 0x80)}[cls] \
                if tint in ('1', cls) else None
            if rgb:
                p['strips'] = [[v[:5] + (rgb + (0x80,),) + v[6:] for v in s_] for s_ in p['strips']]
                vt = 0x116
        if FLOATPOS: vt = {0x122: 0x1a2, 0x11e: 0x19e, 0x116: 0x19e, 0x136: 0x1be, 0x13e: 0x1be}[vt]   # TT hub style: float positions
        orient = None
        if os.environ.get('GEN_NORMALS', 'heur') == 'heur':
            big = max(half) > float(os.environ.get('GEN_SHELL', '4.0'))
            orient = (cen, -1 if big else 1)      # environment shells face inward, props outward
        notex = mats[p['mat']]['tex'] < 0 and os.environ.get('GEN_NOTEX_TME', '0') == '1'
        blk, org = emit.encode_mesh(p['strips'], vt, bytes(hdr), xf, orient, notex)
        put_mesh(pi, blk, org)

    # ---------------- matrix lists ----------------
    for ii, ins in enumerate(insts):
        if ins['obj'] >= len(objs): continue
        cen, half = norm[ins['obj']]
        s = [h * 32768.0 / NORM for h in half]
        if FLOATPOS: s, cen = [1.0, 1.0, 1.0], [0.0, 0.0, 0.0]
        m = ins['m']
        # world = S(scale) * T(cen) * INST  (row-vector convention, PS2/PSP both row-major 4x3)
        R = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]; t = [m[12], m[13], m[14]]
        W = [[R[r][k] * s[r] for k in range(3)] for r in range(3)]
        T = [t[k] + sum(cen[r] * R[r][k] for r in range(3)) for k in range(3)]
        vals = [W[0][0], W[0][1], W[0][2], W[1][0], W[1][1], W[1][2], W[2][0], W[2][1], W[2][2], T[0], T[1], T[2]]
        B.align(16); B.labels[('mtx', ii)] = B.here()
        for _ in range(2):
            pass
        B.u32(0x10000000); B.u32(0x08000000)
        for _ in range(2):
            B.u32(0x3a000000)
            for v in vals: B.u32(0x3b000000 | f24(v))
            B.u32(0x0b000000)
        B.u32(0xdeadbeef); B.u32(0xdeadbeef)
        for r in range(3):
            for k in range(3): B.u32(f24(W[r][k]) << 8)
            B.u32(0)
        for k in range(3): B.u32(f24(T[k]) << 8)
        B.f32(1.0)
    for ii in sorted(erec):            # empty instances without an object: identity matrix block
        if ('mtx', ii) in B.labels: continue
        B.align(16); B.labels[('mtx', ii)] = B.here()
        vals = [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0, 0, 0, 0]
        B.u32(0x10000000); B.u32(0x08000000)
        for _ in range(2):
            B.u32(0x3a000000)
            for v in vals: B.u32(0x3b000000 | f24(v))
            B.u32(0x0b000000)
        B.u32(0xdeadbeef); B.u32(0xdeadbeef)
        for r in range(3):
            for k in range(3): B.u32(f24(1.0 if r == k else 0.0) << 8)
            B.u32(0)
        for k in range(3): B.u32(0)
        B.f32(1.0)
    B.align(16)
    B.label('t7cbuf'); B.raw(bytes(4 * ninst + 16))   # runtime u32[count] buffer of the +0x7c struct

    # ---------------- resolve ----------------
    for (at, t, tgt, cmd, base) in recs:
        B.b[at] = t; B.b[at + 7] = cmd
        if base: B.b[at + 3] = base
        if tgt is not None:
            if tgt[0] == 'mat':
                continue  # filled by caller (needs MS00 position)
            T = B.labels[tgt]; v = (T - at) & 0xffffffff
            B.b[at + 2] = v >> 24; B.b[at + 4] = v & 0xff; B.b[at + 5] = (v >> 8) & 0xff; B.b[at + 6] = (v >> 16) & 0xff
    # map int/None fix targets
    fixed = []
    for off, lab in B.fix:
        if lab is None: continue
        fixed.append((off, lab))
    B.fix = fixed
    B.resolve()
    struct.pack_into('<I', B.b, 4, len(B.b))
    mat_recs = [(at, tgt[1]) for (at, t, tgt, cmd, base) in recs if tgt is not None and tgt[0] == 'mat']
    gen.name_fixes = name_fixes
    gen.labels = dict(B.labels); gen.draws = draws; gen.parts = parts
    # PSP BNDS: one 32-byte record per instance {world centre xyz, radius, |half| xyz, 1.0}
    bn = bytearray(b'BNDS' + bytes(4) + struct.pack('<II', 0x80000001, ninst))
    for ins in insts:
        cen, half = norm[ins['obj']] if ins['obj'] < len(norm) else ([0, 0, 0], [1, 1, 1])
        bd = objs[ins['obj']].get('bounds') if ins['obj'] < len(objs) else None
        if bd: cen = [(bd[i] + bd[i + 3]) / 2 for i in range(3)]; half = [(bd[i + 3] - bd[i]) / 2 for i in range(3)]
        m = ins['m']; R = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
        wc = [m[12 + k] + sum(cen[r] * R[r][k] for r in range(3)) for k in range(3)]
        wh = [sum(abs(R[r][k]) * half[r] for r in range(3)) for k in range(3)]
        bn += struct.pack('<8f', *wc, math.sqrt(sum(h * h for h in wh)), *wh, 1.0)
    struct.pack_into('<I', bn, 4, len(bn)); gen.bnds = bytes(bn)
    return bytes(B.b), mat_recs, dict(specs=len(specs), objs=len(objs), parts=len(parts), draws=len(draws), inst=ninst, mats=nmat, groups=groups)


ALIB_FULL_MAX = 0x20000   # bigger LSW1 animation libraries (e.g. Negotiations A, 462 KB) exhaust PSP memory


def force_names(gsc_path):
    """Lower-case special names of the area's Force objects (the .for next to the .gsc), for anim_plan."""
    import forcefile
    fp = os.path.splitext(gsc_path)[0] + '.for'
    if not gsc_path or not os.path.exists(fp): return set()
    d = open(fp, 'rb').read()
    return {e['name'].lower() for e in forcefile.read_lsw1(d)} if len(d) > 8 and d[0] > 6 else set()


def special_names(gb):
    """Lower-case names of a scene's specials (SPEC + NTBL)."""
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    if 'SPEC' not in c or 'NTBL' not in c: return set()
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    out = set()
    for i in range(ns):
        no = struct.unpack_from('<I', gb, sp + 16 + i * 80 + 68)[0]
        out.add(gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower())
    return out


def obstacle_fix(txt, gb):
    """Repair obstacle obj= names the scene does not have, when the scene has exactly one unreferenced special of
    the same numbered family of 8+ pieces: Negotiations A's door phase 2 lists "fall19", but the scene's piece is "fall58", so
    it was never driven (or its animation kept) and stood in the doorway after the door flew apart."""
    import re
    blocks = re.findall(r'(?is)obstacle_start.*?obstacle_end', txt)
    if not blocks: return txt
    have = special_names(gb)
    refs = {m.lower() for b in blocks for m in re.findall(r'(?im)^[ \t]*obj="([^"]+)"', b)}
    fam = lambda n: re.match(r'(.*?)\d+$', n)
    for n in sorted(refs):
        if n.encode('latin-1') in have or not fam(n): continue
        pre = fam(n).group(1)
        miss = [m for m in refs if fam(m) and fam(m).group(1) == pre and m.encode('latin-1') not in have]
        spare = [h.decode('latin-1') for h in have if fam(h.decode('latin-1')) and fam(h.decode('latin-1')).group(1) == pre
                 and h.decode('latin-1') not in refs]
        fams = [m for m in refs if fam(m) and fam(m).group(1) == pre]
        if len(miss) == 1 and len(spare) == 1 and len(fams) >= 8:   # a long piece list (not e.g. lights 1/2)
            txt = re.sub(r'(?im)^([ \t]*obj=")%s(")' % re.escape(n), lambda m: m.group(1) + spare[0] + m.group(2), txt)
    return txt


def obstacle_groups(gsc_path):
    """Per obstacle_start block of the .txt next to the .gsc: the set of lower-case obj= names (names repaired by
    obstacle_fix)."""
    import re
    tp = os.path.splitext(gsc_path)[0] + '.txt'
    if not gsc_path or not os.path.exists(tp): return []
    t = obstacle_fix(open(tp, 'rb').read().decode('latin-1'), open(gsc_path, 'rb').read())
    return [{m.lower().encode('latin-1') for m in re.findall(r'(?im)^[ \t]*obj="([^"]+)"', b)}
            for b in re.findall(r'(?is)obstacle_start(.*?)obstacle_end', t)]


def obstacle_play_fix(pb, ia_, gb, gsc_path, animated):
    """IABL +0x50 is the anim instance's play flags (bit 0 = play). LSW1 leaves it 0 on a few obstacle pieces whose
    siblings have 5 (LSW1's obstacle starts them itself); LSW2's does not, so they never moved: Negotiations A's
    first door fall21/fall28 (the round centre, upper and lower arcs) stayed in the doorway. Give such pieces the
    flags most of their obstacle uses (obstacles of 8+ animated pieces only). pb: bytearray, ia_: its IABL chunk offset."""
    from collections import Counter
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    rank = {inst: k for k, inst in enumerate(animated)}
    nrec = struct.unpack_from('<I', pb, ia_ + 8)[0]
    n2r = {}
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        if inst in rank and rank[inst] < nrec:
            n2r.setdefault(gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower(), rank[inst])
    fixed = []
    for g in obstacle_groups(gsc_path):
        recs = {n: n2r[n] for n in g if n in n2r}
        fl = {n: struct.unpack_from('<I', pb, ia_ + 16 + 96 * r + 0x50)[0] for n, r in recs.items()}
        common = Counter(v for v in fl.values() if v).most_common(1)
        if len(fl) < 8 or not common or common[0][1] * 2 <= len(fl): continue   # piece lists only, not switches
        import re
        fam = lambda n: (re.match(rb'(.*?)\d+$', n) or [None, None])[1]
        fams = Counter(fam(n) for n, v in fl.items() if v == common[0][0] and fam(n))
        for n, v in fl.items():
            if v == 0 and fam(n) and fams[fam(n)] >= 8:   # same numbered family as the pieces that play (fallN)
                struct.pack_into('<I', pb, ia_ + 16 + 96 * recs[n] + 0x50, common[0][0]); fixed.append(n)
    return fixed


def obstacle_names(gsc_path):
    """Lower-case names of the objects the area's obstacles animate (obj= lines of obstacle_start blocks in the
    .txt next to the .gsc, names repaired by obstacle_fix), for anim_plan: e.g. Negotiations A's first door
    fly-apart pieces fall1..33 (chain "firstdoor" phase 2), which play their LSW1 animation when the door is Forced."""
    import re
    tp = os.path.splitext(gsc_path)[0] + '.txt'
    if not gsc_path or not os.path.exists(tp): return set()
    t = obstacle_fix(open(tp, 'rb').read().decode('latin-1'), open(gsc_path, 'rb').read())
    out = set()
    for b in re.findall(r'(?is)obstacle_start(.*?)obstacle_end', t):
        out |= {m.lower().encode('latin-1') for m in re.findall(r'(?im)^[ \t]*obj="([^"]+)"', b)}
    return out


def eject_plan(gb, gsc_path):
    """LSW1 Force objects that fly off when done (type 5 with the .for eject flag: e.g. the Negotiations A door
    halves pan20/pan21) have no LSW2 equivalent; their ALIB anim gets the flight baked on (alib.eject).
    Ejectors often share one anim (six Negotiations A panels use one swing) but fly different ways, so each gets
    its own copy appended to the ALIB table and its IABL record repointed.
    -> ({new anim index: block bytes}, {IABL record: new anim index})"""
    import forcefile, alib
    fp = os.path.splitext(gsc_path)[0] + '.for'
    if not os.path.exists(fp) or os.environ.get('GEN_NO_EJECT') == '1': return {}, {}
    d = open(fp, 'rb').read()
    if len(d) < 8 or d[0] <= 6: return {}, {}
    ej = {e['name'].lower(): e for e in forcefile.read_lsw1(d) if e['eject'] and e['type'] == 5}
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    if not ej or not all(k in c for k in ('ALIB', 'IABL', 'SPEC', 'INST', 'NTBL')): return {}, {}
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gb, ip + 8)[0]
    animated = [i for i in range(ni) if struct.unpack_from('<I', gb, ip + 16 + i * 80 + 72)[0]]
    rank = {inst: k for k, inst in enumerate(animated)}
    ia = c['IABL'][0]; nrec = struct.unpack_from('<I', gb, ia + 8)[0]
    aidx = lambda r: struct.unpack_from('<I', gb, ia + 16 + 96 * r + 0x5c)[0] & 0xffff
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    a = gb[c['ALIB'][0]:c['ALIB'][0] + c['ALIB'][1]]; bl = alib.blocks(a)
    nxt = struct.unpack_from('<I', a, 8)[0]; out = {}; remap = {}
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        nm = gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower()
        r = rank.get(inst, nrec)
        if nm not in ej or r >= nrec or r in remap: continue
        k = aidx(r)
        if k not in bl: continue
        e = ej[nm]; s, t = bl[k]
        blk = alib.eject(a[s:t], e['dir'], e['speed'])
        if blk: out[nxt] = blk; remap[r] = nxt; nxt += 1
    return out, remap


def anim_plan(gb, keep_names=()):
    """Which animated instances get their IABL bound (DISP special tail word 5) and which ALIB anims to ship.
    Small ALIBs: everything. Large ones: door specials, Force objects and obstacle objects (`keep_names`: the chairs' dance,
    door shake/explode, the first door's fly-apart pieces... - the animations gameplay needs), ALIB pruned.
    -> (set of bound instance indices, set of anim indices to keep or None for all)"""
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    if 'ALIB' not in c or 'IABL' not in c or 'SPEC' not in c or os.environ.get('GEN_NO_ALIB') == '1':
        return set(), None
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gb, ip + 8)[0]
    animated = [i for i in range(ni) if struct.unpack_from('<I', gb, ip + 16 + i * 80 + 72)[0]]
    rank = {inst: k for k, inst in enumerate(animated)}
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    full = c['ALIB'][1] <= ALIB_FULL_MAX and os.environ.get('GEN_ALIB_DOORS') != '1'
    bound = set()
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        if inst not in rank: continue
        nm = gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower()
        if full or nm.startswith(b'door') or nm in keep_names: bound.add(inst)
    if full: return bound, None
    ia = c['IABL'][0]; nrec = struct.unpack_from('<I', gb, ia + 8)[0]
    keep = {struct.unpack_from('<I', gb, ia + 16 + 96 * rank[i] + 0x5c)[0] & 0xffff for i in bound if rank[i] < nrec}
    return bound, keep


# Textures kept above the default 64x64-pixel budget (index -> downscale factor, 1 = PS2 size), per scene.
# Hub (map_e): neon sign 12 (128x128), shop digits 131 (256x64), letters 132 (512x128 -> 256x64), shop tool
# icons 139 (256x128). With the budget they were cut 2-4x and the sign / shop icons looked blocky.
TEX_FACTOR = {'map_e': {12: 1, 131: 1, 132: 2, 139: 1}}


def build_scene(gsc_path, template_psc, out_path):
    """Replace MS00 + DISP (+TST0 converted) of a template PSP scene with ones generated from a PS2 scene.
    Other chunks (NTBL, SST0, INID, PORT, BNDS, IABL, TAS0, ALA3, DNO2) come from the template for now."""
    import tst0
    from nu20 import replace_chunk
    gb = open(gsc_path, 'rb').read(); pb = open(template_psc, 'rb').read()
    gc = {t: (p, s) for t, p, s in chunks(gb)[0]}
    fnames = force_names(gsc_path) | obstacle_names(gsc_path)
    disp_b, mat_recs, info = gen(gb, os.path.basename(gsc_path), keep_names=fnames)
    # keep every later chunk 16-byte aligned (IABL records are read with VFPU lv.q: misaligned = crash)
    if len(disp_b) % 16:
        disp_b = bytearray(disp_b + bytes(-len(disp_b) % 16)); struct.pack_into('<I', disp_b, 4, len(disp_b)); disp_b = bytes(disp_b)
    # chunks whose format is shared between PS2 and PSP: take the PS2 versions (consistent instance numbering)
    pb = replace_chunk(pb, 'BNDS', gen.bnds)
    from nu20 import remove_chunk
    for tag in ('ALA3', 'DNO2', 'DYNO', 'IABL', 'TAS0', 'PORT', 'INID', 'SST0'):
        if tag not in gc or tag == 'PORT': pb = remove_chunk(pb, tag)   # PS2 PORTs cull everything on PSP   # template leftovers would reference the wrong scene
    for tag in ('NTBL', 'SST0', 'INID', 'DNO2', 'DYNO', 'IABL', 'TAS0', 'ALA3'):
        tc = {t: (p, s) for t, p, s in chunks(pb)[0]}
        if tag in tc and tag in gc:
            p, s = gc[tag]; pb = replace_chunk(pb, tag, gb[p:p + s])
    # IABL: LSW1 (version 0) stores only the anim index in a record's last word; LSW2 (version 1) also has the
    # special that plays it in the high half (+0x5e, an index into DISP's 0xd0-byte specials, BOOT 0x317b4).
    # Special-bound records get it from the loader anyway (BOOT 0x25b78); fill it in for the rest too.
    if 'IABL' in gc and 'SPEC' in gc and os.environ.get('GEN_NO_IABL') != '1':
        tc = {t: (p, s) for t, p, s in chunks(pb)[0]}
        ia_ = tc['IABL'][0]; nrec = struct.unpack_from('<I', pb, ia_ + 8)[0]
        if struct.unpack_from('<I', pb, ia_ + 12)[0] == 0:
            ip_ = gc['INST'][0]; ni = struct.unpack_from('<I', gb, ip_ + 8)[0]
            animated = [i for i in range(ni) if struct.unpack_from('<I', gb, ip_ + 16 + i * 80 + 72)[0]]
            sp_ = gc['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp_ + 8)[0]
            i2s = {}
            for k in range(ns): i2s.setdefault(struct.unpack_from('<I', gb, sp_ + 16 + k * 80 + 64)[0], k)
            pb = bytearray(pb)
            for k in range(min(nrec, len(animated))):
                o = ia_ + 16 + 96 * k + 0x5c
                struct.pack_into('<I', pb, o, (i2s.get(animated[k], 0) << 16) | (struct.unpack_from('<I', pb, o)[0] & 0xffff))
            fx = obstacle_play_fix(pb, ia_, gb, gsc_path, animated)
            if fx: print('  obstacle anims set to play:', b' '.join(sorted(fx)).decode())
            struct.pack_into('<I', pb, ia_ + 12, 1); pb = bytes(pb)
    # LSW1 scene animations: the PSP loader still reads the PS2 ALIB chunk (BOOT 0x2ff8c, same anim table as ALA3)
    if 'ALIB' in gc and 'IABL' in gc and os.environ.get('GEN_NO_ALIB') != '1':
        import alib
        tc = {t: (p, s) for t, p, s in chunks(pb)[0]}
        p, s = gc['ALIB']; at = tc['IABL'][0] + tc['IABL'][1]
        _, keep = anim_plan(gb, fnames)
        repl, remap = eject_plan(gb, gsc_path)
        lib = gb[p:p + s] if keep is None and not repl else alib.prune(gb[p:p + s], keep, repl)
        if remap:   # ejectors' IABL records -> their own baked anims
            ia_ = tc['IABL'][0]; pb = bytearray(pb)
            for r, k in remap.items():
                o = ia_ + 16 + 96 * r + 0x5c
                struct.pack_into('<I', pb, o, (struct.unpack_from('<I', pb, o)[0] & 0xffff0000) | k)
            pb = bytes(pb)
        pb = bytearray(pb[:at] + lib + pb[at:]); struct.pack_into('<i', pb, 4, -len(pb)); pb = bytes(pb)
    # textures
    tp, ts = {t: (p, s) for t, p, s in chunks(pb)[0]}['TST0']
    gp, gs = gc['TST0']
    if not os.environ.get('GEN_KEEP_TEX'):
        fac = TEX_FACTOR.get(os.path.splitext(os.path.basename(gsc_path))[0].lower()) if os.environ.get('GEN_TEX_FACTOR', '1') == '1' else None
        pb = replace_chunk(pb, 'TST0', tst0.convert_ps2_to_psp(gb[gp:gp + gs], tp, factor=fac))
    # materials
    mp_, ms_ = {t: (p, s) for t, p, s in chunks(pb)[0]}['MS00']
    gp, gs = gc['MS00']
    if not os.environ.get('GEN_KEEP_TEX'):
        pb = replace_chunk(pb, 'MS00', ms00.convert(gb[gp:gp + gs], mp_))
    # DISP: patch material CALL records relative to MS00 in the final file
    cmap = {t: (p, s) for t, p, s in chunks(pb)[0]}
    old_dp = cmap['DISP'][0]
    pb = replace_chunk(pb, 'DISP', disp_b)
    cmap = {t: (p, s) for t, p, s in chunks(pb)[0]}
    dp, _ = cmap['DISP']; mp_, _ = cmap['MS00']
    pb = bytearray(pb)
    for at, mi in mat_recs:
        T = mp_ + 16 + mi * 724; v = (T - (dp + at)) & 0xffffffff
        a = dp + at
        pb[a + 2] = v >> 24; pb[a + 4] = v & 0xff; pb[a + 5] = (v >> 8) & 0xff; pb[a + 6] = (v >> 16) & 0xff
    np_ = cmap['NTBL'][0]
    for off, noff in getattr(gen, 'name_fixes', []):
        struct.pack_into('<i', pb, dp + off, (np_ + 0xc + noff) - (dp + off))
    open(out_path, 'wb').write(pb)
    print('generated', info, 'scene bytes', len(pb))


if __name__ == '__main__':
    build_scene(*sys.argv[1:4])

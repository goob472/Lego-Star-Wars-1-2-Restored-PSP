"""Convert a PS2 TT character model (.ghg, LSW1/LSW2) to the PSP format (.phg, LSW2 PSP engine).

PSP .phg layout produced (all offsets file-relative unless noted):
  0x00 header (0x90, PS2 header with version 2 and re-laid offsets)
  0x90 u32 DISP s0 (file offset), 0x94 field-relative -> DISP master list
  0x98 u32 texture offsets[nTex] -> 40-byte PSP texture records (TST0 format) + data
  materials (0x2e0 each, ms00 tail mapping) + offset table (+0x14)
  skeleton block copied from the .ghg (names .. part table) with pointers relocated, sec +0x24 inverse-bind 3x3 parts x16 (translation row unchanged)
  part table (+0x4c) + per-part scratch and per-bone geometry-object arrays
  embedded DISP (gen_disp core): one instance + special per geometry object that has meshes,
      skinned meshes (VTYPE u8 weights, s8 normal, s16 uv/pos, inline bone palette at mesh header +0x30)
  0x1f4 scratch, geometry objects {ptr scratch, 0, ptr special|0}
See PORT_NOTES.md "Characters".
"""
import os, struct, sys, math, json, hashlib
import exact
sys.path.insert(0, os.path.dirname(__file__))
import chargeom, tst0, ms00, gen_disp, emit, disp, fastlib

U = lambda b, o: struct.unpack_from('<I', b, o)[0]


def f24(x): return struct.unpack('<I', struct.pack('<f', x))[0] >> 8


def vertices(vsz, F, uv, box, n, p):
    """character vertices: s16 uv in the box (u0, size, v0, size), s8 normal, s16 position (weights left 0)"""
    import numpy as np
    out = np.zeros((len(p), vsz), 'u1'); uv = np.array(uv, float).reshape(-1, 2)
    def put(o, a, t): a = np.ascontiguousarray(a, t); out[:, o:o + a.itemsize * a.shape[1]] = a.view('u1').reshape(len(a), -1)
    t = np.stack([np.rint((uv[:, 0] - box[0]) / box[1] * 32767), np.rint((uv[:, 1] - box[2]) / box[3] * 32767)], 1)
    if not (np.abs(t) < 32768).all(): raise struct.error('uv out of range')
    put(F['uv'][0], t, '<i2')
    l = np.sqrt(sum3(n[:, 0] * n[:, 0], n[:, 1] * n[:, 1], n[:, 2] * n[:, 2])); l[l == 0] = 1.0
    put(F['n'][0], np.clip(np.rint(n / l[:, None] * 127), -127, 127), 'i1')
    put(F['p'][0], np.clip(np.rint(p), -32768, 32767), '<i2')
    return out.tobytes()


def encode_skinned(strips_all, palette):
    """strips of vertex dicts (pos PSP units, uv, n, w{bone:weight}) -> (block bytes, origin offset)."""
    nw = max(1, len(palette))
    vt = 0x322 | ((nw - 1) << 14)
    vsz, F = disp.vlayout(vt)
    us = [v['uv'][0] for s in strips_all for v in s] or [0]; vs_ = [v['uv'][1] for s in strips_all for v in s] or [0]
    u0, u1, v0, v1 = min(us), max(us), min(vs_), max(vs_); su = (u1 - u0) or 1.0; sv = (v1 - v0) or 1.0
    pts = [v['pos'] for s in strips_all for v in s]
    rad = max(math.sqrt(sum(c * c for c in p)) for p in pts) / 2048.0 if pts else 0.1
    hdr = bytearray(0x30)
    struct.pack_into('<I', hdr, 8, 0x28)            # +8 -> palette at +0x30 (field relative)
    struct.pack_into('<f', hdr, 0xc, rad)
    for b in palette: hdr += struct.pack('<i', b)
    hdr += struct.pack('<i', -1)
    hdr += bytes((-len(hdr)) % 16)
    blk = bytearray(hdr); va0 = len(blk); counts = []
    V = [v for s in strips_all for v in s]; counts = [len(s) for s in strips_all]
    rec = bytearray(vertices(vsz, F, [v['uv'] for v in V], (u0, su, v0, sv), table([v['n'] for v in V]), table(pts)))
    o, f, cnt = F['w']; put = struct.Struct(f'<{cnt}B').pack_into
    for at, v in zip(range(o, len(rec), vsz), V):
        ws = [min(128, v['w'].get(b, 0)) for b in palette]
        tot = sum(ws)
        if tot and tot != 128: ws = [int(round(x * 128 / tot)) for x in ws]
        if not tot: ws[0] = 128
        put(rec, at, *ws)
    blk += rec
    blk += bytes((-len(blk)) % 4)
    origin = len(blk)
    L = [0x48 << 24 | f24(su), 0x49 << 24 | f24(sv), 0x4a << 24 | f24(u0), 0x4b << 24 | f24(v0), 0x12000000 | vt]
    va = va0
    for n_ in counts:
        L += [0x10ff0000, 0x01000000 | ((va - origin) & 0xffffff), 0x04040000 | n_]; va += n_ * vsz
    L.append(0x0b000000)
    blk += struct.pack('<I', origin) + struct.pack(f'<{len(L)}I', *L)
    return bytes(blk), origin


def encode_rigid(batches):
    """Rigid per-bone PS2 batches -> TT-style unskinned PSP mesh (VTYPE 0x122: s16 uv, s8 normal, s16 pos
    normalized to the part's box; header +4 -> +0x28 {half xyz, 0, centre xyz, 0})."""
    strips = emit.ps2_strips(dict(batches=batches))
    if not strips: return None
    pts = [v[:3] for s in strips for v in s]
    mn = [min(p[i] for p in pts) for i in range(3)]; mx = [max(p[i] for p in pts) for i in range(3)]
    cen = [(mn[i] + mx[i]) / 2 for i in range(3)]; half = [max((mx[i] - mn[i]) / 2, 1e-5) for i in range(3)]
    hdr = bytearray(0x48)
    struct.pack_into('<I', hdr, 4, 0x24)
    struct.pack_into('<f', hdr, 0xc, max(math.sqrt(sum(c * c for c in p)) for p in pts))
    for i in range(3): struct.pack_into('<I', hdr, 0x28 + 4 * i, f24(half[i]) << 8)
    for i in range(3): struct.pack_into('<I', hdr, 0x34 + 4 * i, f24(cen[i]) << 8)
    xf = lambda x, y, z: tuple((q - cen[i]) / half[i] * 32442.0 for i, q in enumerate((x, y, z)))
    return emit.encode_mesh(strips, 0x122, bytes(hdr), xf, (cen, 1), clip=False)   # scene-only clipper layout off for characters


def f24v(x): return struct.unpack('<f', struct.pack('<I', f24(x) << 8))[0]


def sum3(a, b, c):
    """Python's sum() of three floats (it carries the rounding error along since 3.12), for arrays"""
    import numpy as np
    s = 0.0 + a; e = 0.0
    for x in (b, c):
        t = s + x; e = e + np.where(np.abs(s) >= np.abs(x), (s - t) + x, (x - t) + s); s = t
    return np.where((e != 0) & np.isfinite(e), s + e, s)


def turn(M, p):
    """for each row p of an array: [sum(p[k] * M[c][k] for k in range(3)) for c in range(3)]"""
    import numpy as np
    return np.stack([sum3(p[:, 0] * M[c][0], p[:, 1] * M[c][1], p[:, 2] * M[c][2]) for c in range(3)], 1)


def table(rows):
    import numpy as np
    return np.array(rows, float).reshape(-1, 3)


def rigid_points(strips_all, S, bone):
    """bind-space vertex dicts -> (position, normal, uv) in the bone's own space"""
    R, t = bind_matrix(S, bone)                      # p_bind = p_local . R + t (row vectors), R orthonormal
    V = [v for s in strips_all for v in s]
    L = iter(list(zip(turn(R, table([v['pos'] for v in V]) / 2048.0 - table(t)).tolist(), turn(R, table([v['n'] for v in V])).tolist(), [v['uv'] for v in V])))
    return [[next(L) for _ in s] for s in strips_all]


def rigid_box(pts):
    """(centre, half) of bone-space points, as the f24 values the GE gets"""
    mn = [min(p[i] for p in pts) for i in range(3)]; mx = [max(p[i] for p in pts) for i in range(3)]
    return [f24v((mn[i] + mx[i]) / 2) for i in range(3)], [f24v(max((mx[i] - mn[i]) / 2, 1e-5)) for i in range(3)]


def encode_rigid_bone(strips_all, S, bone, box=None):
    """Bind-space strips bound to one bone (oriented, decals lifted: the vertex dicts of rigid_to_skinned) -> TT's
    per-bone character mesh: VTYPE 0x122 (s16 uv, s8 normal, s16 pos) in the bone's own space, positions normalized to
    the mesh box by +-32442, header +4 -> {half xyz, centre xyz} (16-aligned at +0x30), +0xc radius. That is the layout
    of TT's rigid pieces (LSW2 PSP battledroid / hansolo / gonkdroid: max |s16| 32442-32443, box 16-aligned).
    The GE gets the box from the draw's matrix, not from the header: TT's matrix list before each rigid piece is
    diag(half) with the centre as translation (LSW2 PSP c3po / hansolo / gonkdroid: exactly the header's values), so
    the caller gives the piece's instance that matrix (insts 'mlist'); box = the piece's shared (centre, half).
    Returns ((block, origin), points in bone space x2048 for the instance bounds)."""
    vt = 0x122
    vsz, F = disp.vlayout(vt)
    L_ = rigid_points(strips_all, S, bone)
    pts = [p for s in L_ for p, _, _ in s]
    cen, half = box or rigid_box(pts)
    us = [uv[0] for s in L_ for _, _, uv in s]; vs_ = [uv[1] for s in L_ for _, _, uv in s]
    u0, u1, v0, v1 = min(us), max(us), min(vs_), max(vs_); su = (u1 - u0) or 1.0; sv = (v1 - v0) or 1.0
    hdr = bytearray(0x50)
    struct.pack_into('<I', hdr, 4, 0x2c)                                    # field-relative -> box at +0x30
    struct.pack_into('<f', hdr, 0xc, max(math.sqrt(sum(c * c for c in p)) for p in pts))
    for i in range(3): struct.pack_into('<I', hdr, 0x30 + 4 * i, f24(half[i]) << 8)
    for i in range(3): struct.pack_into('<I', hdr, 0x3c + 4 * i, f24(cen[i]) << 8)
    blk = bytearray(hdr); va0 = len(blk); counts = []
    V = [v for s in L_ for v in s]
    blk += vertices(vsz, F, [v[2] for v in V], (u0, su, v0, sv), table([v[1] for v in V]), (table([v[0] for v in V]) - table(cen)) / table(half) * 32442.0)
    counts = [len(s) for s in L_]
    blk += bytes((-len(blk)) % 4)
    origin = len(blk)
    L = [0x48 << 24 | f24(su), 0x49 << 24 | f24(sv), 0x4a << 24 | f24(u0), 0x4b << 24 | f24(v0), 0x12000000 | vt]
    va = va0
    for n_ in counts:
        L += [0x10ff0000, 0x01000000 | ((va - origin) & 0xffffff), 0x04040000 | n_]; va += n_ * vsz
    L.append(0x0b000000)
    blk += struct.pack('<I', origin) + struct.pack(f'<{len(L)}I', *L)
    return (bytes(blk), origin), [tuple(c * 2048 for c in p) for p in pts]


def bind_matrix(g, bone):
    """Inverse of the bone's inverse-bind matrix (skeleton section +0x24, 4x4 row-vector) -> (R rows, t)."""
    m = struct.unpack_from('<16f', g, U(g, 0x24) + 64 * bone)
    R = [[m[r * 4 + c] for c in range(3)] for r in range(3)]; t = [m[12], m[13], m[14]]
    Rt = [[R[c][r] for c in range(3)] for r in range(3)]                       # inverse rotation = transpose
    ti = [-sum(t[k] * Rt[k][c] for k in range(3)) for c in range(3)]           # -t * R^T
    return Rt, ti


def _facing(a, b, c):
    """+1 / -1: the triangle (a, b, c) faces along / against its summed vertex normals; 0 = degenerate or no normals."""
    pa, pb, pc = a['pos'], b['pos'], c['pos']
    u = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]); w = (pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2])
    gx, gy, gz = u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]
    d = gx * (a["n"][0] + b["n"][0] + c["n"][0]) + gy * (a['n'][1] + b['n'][1] + c['n'][1]) \
        + gz * (a['n'][2] + b['n'][2] + c['n'][2])
    return (d > 0) - (d < 0)


def orient_strips(strips, stats=None):
    """Facing fix (CHAR_ORIENT=0 turns it off). The PS2 never culls character triangles, so the winding of the PS2
    strips carries no meaning (rigid strips: 13% start against their normals; skinned: 1-5% of the triangles). The PSP
    engine culls by material (BOOT 0x37430: attribute bits 12-13 = 0 -> CULL on, FFACE 1), and TT's own PSP characters
    have 99.65% of their triangles wound along the vertex normals (GE strip order, right-hand rule). So every strip
    is cut into runs of triangles with the same facing against the vertex normals and each run is emitted with the
    start parity that makes it face along them (first vertex doubled when the parity has to change).
    Vertex positions must already be the final s16 values (a sliver can turn over by the rounding alone)."""
    if os.environ.get('CHAR_ORIENT', '1') != '1': return strips
    out = []
    for s in strips:
        n = len(s)
        if n < 3: out.append(s); continue
        f = [0, 0] + [(_facing(s[k - 2], s[k - 1], s[k]) if k % 2 == 0 else _facing(s[k - 1], s[k - 2], s[k]))
                      for k in range(2, n)]
        k = 2
        while k < n:
            k0 = k; sign = 0
            while k < n and (f[k] == 0 or sign == 0 or f[k] == sign):
                if f[k]: sign = f[k]
                k += 1
            sub = s[k0 - 2:k]
            # triangle k0 becomes triangle 0 of the new strip: odd k0 turns the run over once, a run against its
            # normals has to be turned over once
            if (k0 % 2 == 1) != (sign < 0): sub = [sub[0]] + sub
            out.append(sub)
            if stats is not None:
                stats['runs'] = stats.get('runs', 0) + 1
                if sign < 0: stats['runs_turned'] = stats.get('runs_turned', 0) + 1; stats['tris_turned'] = stats.get('tris_turned', 0) + sum(1 for x in f[k0:k] if x)
        if stats is not None and any(x < 0 for x in f) and any(x > 0 for x in f): stats['strips_split'] = stats.get('strips_split', 0) + 1
    return out


def rigid_to_skinned(g, batches, bone):
    """Rigid per-bone PS2 batches (bone-local, real units) -> bind-space skinned strips bound 100% to `bone`.
    Normals: the PS2 data normal of the vertex (VU program 768 float format, geom.decode_packet 8th element) turned
    into bind space; only a batch without them falls back to the direction from the part centre (the old guess for
    every vertex: rigid heads, hands, hair and droid parts were lit by a ball's normals)."""
    R, t = bind_matrix(g, bone)
    M = [[R[k][c] for k in range(3)] for c in range(3)]
    data_n = os.environ.get('CHAR_DATA_NORMALS', '1') == '1'
    strips = emit.ps2_strips(dict(batches=batches), normals=data_n)
    V = [v for s in strips for v in s]
    pts = (turn(M, table([v[:3] for v in V])) + table(t)).tolist()
    cen = [sum(p[i] for p in pts) / len(pts) for i in range(3)] if pts else [0, 0, 0]
    out = []; P = iter(pts); own = [v[6] if len(v) > 6 else (0.0, 0.0, 0.0) for v in V]; N = iter(turn(M, table(own)).tolist())
    for s in strips:
        q = []
        for vx in s:
            u, v = vx[3:5]; p = next(P); n = next(N)
            if not (len(vx) > 6 and any(vx[6])): n = [p[i] - cen[i] for i in range(3)]
            # final s16 position here, so that the facing test sees what the GE gets
            q.append(dict(pos=tuple(float(max(-32768, min(32767, int(round(c_ * 2048))))) for c_ in p), uv=(u, v), n=n, w={bone: 128}))
        out.append(q)
    return out


def bone_names(g):
    bo = U(g, 0x1c)
    return [g[U(g, bo + i * 0x60 + 0x4c):g.index(b'\x00', U(g, bo + i * 0x60 + 0x4c))].decode('latin-1') for i in range(U(g, 0x18))]


def bone_map(src, tgt):
    """src bone index -> tgt bone index: by name (last '|' component, case-insensitive), else the target bone
    whose bind position is nearest."""
    sn = [n.split('|')[-1].lower() for n in bone_names(src)]; tn = [n.split('|')[-1].lower() for n in bone_names(tgt)]
    tpos = [bind_matrix(tgt, j)[1] for j in range(len(tn))]
    m = {}
    for i, n in enumerate(sn):
        if n in tn: m[i] = tn.index(n); continue
        p = bind_matrix(src, i)[1]
        m[i] = min(range(len(tn)), key=lambda j: sum((p[k] - tpos[j][k]) * (p[k] - tpos[j][k]) for k in range(3)))
    return m


def trunc_map(g, keep):
    """bone -> bone for a skeleton cut to its first `keep` bones: dropped bones go to the kept bone with the same
    name (last '|' component), else the nearest kept bone by bind position."""
    n = [x.split('|')[-1].lower() for x in bone_names(g)]
    pos = [bind_matrix(g, j)[1] for j in range(len(n))]
    m = {i: i for i in range(keep)}
    for i in range(keep, len(n)):
        if n[i] in n[:keep]: m[i] = n[:keep].index(n[i]); continue
        m[i] = min(range(keep), key=lambda j: sum((pos[i][k] - pos[j][k]) * (pos[i][k] - pos[j][k]) for k in range(3)))
    return m


_twoside = None
def twoside():
    """{md5 of the .ghg: [materials drawn on both sides]} - made by mk_twoside.py"""
    global _twoside
    if _twoside is None:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'char_twoside.json')
        _twoside = json.load(open(p)) if os.path.exists(p) else {}
    return _twoside


def lift_decals(geoms, mats, texs, lift=4.0):
    """LSW1's characters draw prints (faces, belts, emblems) as separate layers lying EXACTLY on the base surface
    (Amidala 794 coplanar pairs, Mace Windu 267, Panaka 266; LSW2's own models offset theirs). On the PS2's deep
    depth buffer they resolve; on the PSP's 16-bit one the rounding decides pixel by pixel and the print flickers as
    the camera moves (play-test report A7). Within one geometry, a triangle of a layer whose texture has transparent texels
    lying on a triangle of another layer without them is lifted `lift` PSP units (1/2048 of a world unit) along its
    vertex normals: ~2 mm, a few depth steps at play distance. Pairs where both or neither layer is see-through are
    left alone (which one is on top is not known then). Returns the number of vertices lifted."""
    import numpy as np
    def see_through(mi):
        t = texs[mats[mi]['tex']] if 0 <= mats[mi]['tex'] < len(texs) else None
        if not t or not t.get('clut'): return False
        used = set(t['idx']); al = [t['clut'][i][3] for i in used if i < len(t['clut'])]
        return bool(al) and min(al) < 0.5 * max(al)
    lifted = 0
    groups = {}
    for gi, gx in enumerate(geoms):                 # one layer set = the geometries of one part and LOD (drawn together)
        groups.setdefault((gx.get('part'), gx.get('lod', 0)), []).append(gi)
    for key, gis in groups.items():
        ms = [(gi, mi, m) for gi in gis for mi, m in enumerate(geoms[gi]['meshes']) if m[1] != 'rigid']
        if len(ms) < 2: continue
        tris = []                                   # (layer index in PS2 draw order: geometry, then mesh, (v0, v1, v2))
        for k, (gi, mi, (mat, strips, pal)) in enumerate(ms):
            for st in strips:
                for i in range(len(st) - 2):
                    a_, b_, c_ = st[i], st[i + 1], st[i + 2]
                    if a_ is b_ or b_ is c_ or a_ is c_: continue
                    tris.append((k, (a_, b_, c_)))
        if not tris: continue
        P = np.array([[v['pos'] for v in t[1]] for t in tris], float)
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); ln = np.linalg.norm(n, axis=1); ok = ln > 1e-6
        n[ok] /= ln[ok, None]; n0 = n.copy(); ax = np.abs(n).argmax(1); sg = np.sign(n[np.arange(len(n)), ax]); sg[sg == 0] = 1
        n *= sg[:, None]; d = (n * P[:, 0]).sum(1); lo = P.min(1); hi = P.max(1)
        seet = [see_through(m[2][0]) for m in ms]
        buckets = {}
        nr, dr = np.round(n, 1).tolist(), np.floor(d / 2)
        for i in np.nonzero(ok)[0].tolist(): buckets.setdefault((tuple(nr[i]), int(dr[i])), []).append(i)
        up = set()
        if fastlib.lib:
            i4 = lambda a: np.array(a, 'i4'); at = lambda a: a.ctypes.data; mark = np.zeros(len(tris), 'u1')
            n0, lo, hi = (np.ascontiguousarray(a, 'f8') for a in (n0, lo, hi)); lay = i4([t[0] for t in tris]); mat = i4([ms[t[0]][2][0] for t in tris])
            see = np.array([seet[t[0]] for t in tris], 'u1')
            for (nk, dk), L in buckets.items():
                ix = i4(L + buckets.get((nk, dk + 1), []))
                if len(ix) > 1: fastlib.lib.lsw_prints(at(n0), at(d), at(lo), at(hi), at(lay), at(mat), at(see), at(ix), len(L), len(ix), at(mark))
            up = set(np.nonzero(mark)[0].tolist()); buckets = {}
        for (nk, dk), L in buckets.items():
            cand = L + buckets.get((nk, dk + 1), [])          # a plane on a bucket edge: its pair can sit in the next one
            for x in range(len(L)):
                for y in range(x + 1, len(cand)):
                    i, j = L[x], cand[y]; ki, kj = tris[i][0], tris[j][0]
                    # layers face the same way (back-to-back faces, e.g. vehicle panels, are not prints)
                    if ki == kj or ms[ki][2][0] == ms[kj][2][0] or exact.dot(n0[i], n0[j]) < 0.999 or abs(d[i] - d[j]) > 1.0: continue
                    if np.any(lo[i] > hi[j] + 0.5) or np.any(lo[j] > hi[i] + 0.5): continue      # not overlapping
                    if seet[ki] != seet[kj]: up.add(i if seet[ki] else j)       # the see-through one is the print
                    else: up.add(i if ki > kj else j)                          # else the one the PS2 draws later wins the tie
        moved = set()
        for i in up:
            for v in tris[i][1]:
                if id(v) in moved: continue
                moved.add(id(v)); nv = v.get('n') or (0.0, 0.0, 0.0); l_ = math.sqrt(sum(c * c for c in nv))
                if l_ < 1e-6: continue
                v['pos'] = tuple(float(round(c + lift * q / l_)) for c, q in zip(v['pos'], nv))
        lifted += len(moved)
    return lifted


_ahead = {}                       # what convert_ahead has made: arguments -> result
_key = lambda g, name, target, keep: (hashlib.sha256(g).digest(), name, target and hashlib.sha256(target).digest(), keep)


def _ahead_job(job):
    try: return _key(*job), convert(*job)
    except Exception: return None, None                  # convert() again where it is needed says what is wrong


def convert_ahead(jobs):
    """[(g, name, target, keep)]: convert these models on all CPU cores and keep the results for convert_made."""
    n = min(os.cpu_count() or 1, len(jobs), 8)
    if n < 3: return
    import workers
    for k, r in workers.each(_ahead_job, sorted(jobs, key=lambda j: -len(j[0])), n, name=lambda j: j[1]):
        if k: _ahead[k] = r


def convert_made(g, name, target=None, keep=None):
    """convert(), from convert_ahead's results when it is among them"""
    return _ahead.pop(_key(g, name, target, keep), None) or convert(g, name, target, keep)


def convert(g, name='char', target=None, keep=None):
    """target: optional .ghg whose skeleton (bones, inverse binds, locators) replaces g's; meshes are re-bound by bone name.
    keep: cut g's own skeleton to its first `keep` bones (LSW2's engine needs the animation bone count to match)."""
    nTex = U(g, 0x8); nMat = U(g, 0x10)
    S = target if target is not None else g
    bmap = bone_map(g, S) if target is not None else None
    nBone = U(S, 0x18)
    if target is None and keep and keep < nBone:
        bmap = trunc_map(g, keep); nBone = keep
    # ---------------- textures ----------------
    texs = []
    # PS2 texture blocks follow the offset table back to back: {u32 size, u32 padLen, pad, data[size]}
    starts = [U(g, U(g, 0xc) + 4 * i) for i in range(nTex)]
    p = U(g, 0xc) + 4 * nTex; blocks = {}
    while len(blocks) < nTex and p + 8 <= len(g):
        size, pad = struct.unpack_from('<II', g, p); st = p + 8 + pad
        if size == 0 or size > len(g): break
        blocks[st] = size; p = st + size
    for i in range(nTex):
        start = starts[i]; size = blocks.get(start, (starts[i + 1] - start) if i + 1 < nTex else 0x10000)
        t = tst0.decode_ps2(tst0._parse_ps2_tex(g[start:start + size]))
        if t is None: t = {'w': 8, 'h': 8, 'bpp': 4, 'idx': [0] * 64, 'clut': [(128, 128, 128, 255)] * 16}
        texs.append(tst0.downscale(t, tst0.pick_factor(t['w'], t['h'], int(os.environ.get('CHAR_TEXBUDGET', 128 * 128)))))
    # ---------------- materials ----------------
    mats_raw = [g[U(g, U(g, 0x14) + 4 * i):U(g, U(g, 0x14) + 4 * i) + 464] for i in range(nMat)]
    if os.environ.get('CHAR_NOCULL') == '1':
        # exact PS2 behaviour (no culling, both sides of every triangle drawn): attribute bits 12-13 = 2 makes the
        # PSP material list (BOOT 0x37430) emit CULL off. Off by default: TT's PSP characters keep the PS2 bits.
        mats_raw = [m[:0x16c] + struct.pack('<I', (struct.unpack_from('<I', m, 0x16c)[0] & ~0x3000) | 0x2000) + m[0x170:] for m in mats_raw]
    elif os.environ.get('CHAR_TWOSIDE', '1') == '1':
        # LSW1's models: the materials whose back faces the PS2 shows (insides of capes ...) are drawn on both sides
        both = set(twoside().get(hashlib.md5(g).hexdigest(), ()))
        mats_raw = [m[:0x16c] + struct.pack('<I', (struct.unpack_from('<I', m, 0x16c)[0] & ~0x3000) | 0x2000) + m[0x170:]
                    if i in both else m for i, m in enumerate(mats_raw)]
    mats = [dict(tex=struct.unpack_from('<i', m, 0x1a4)[0], group=struct.unpack_from('<h', m, 0x1a8)[0]) for m in mats_raw]
    # ---------------- geometry: one object per ghg geometry pointer with meshes ----------------
    P = chargeom.parts(g)
    ostats = {}
    geoms = []      # dict(ptr, part, slot, bone, meshes=[(mat, strips, palette)])
    for pi, pt in enumerate(P):
        for gm in pt['geoms']:
            ms = []
            for m in chargeom.geom_meshes(g, gm['ptr']):
                mat = U(g, m + 4)
                SB = chargeom.skinned_batches(g, m)
                if SB:
                    strips = [s for b in SB for s in b['strips']]
                    # PS2 q0.xyz / 2 -> s16: TT's PSP files truncate toward zero (99.6% of the odd coordinates of
                    # LSW2 Leia / Vader / Yoda, tools/tt_rounding.py); round() went to the even neighbour
                    if os.environ.get('CHAR_TRUNC', '1') == '1':
                        for s_ in strips:
                            for v in s_: v['pos'] = tuple(float(int(c_)) for c_ in v['pos'])
                    if bmap:                    # vertex dicts are shared between strips: remap each once
                        done_ = set()
                        for s_ in strips:
                            for v in s_:
                                if id(v) in done_: continue
                                done_.add(id(v)); w2 = {}
                                for b_, x in v['w'].items(): w2[bmap[b_]] = w2.get(bmap[b_], 0) + x
                                v['w'] = w2
                    pal = sorted({b for s in strips for v in s for b in v['w']})
                    strips = orient_strips(strips, ostats)
                else:
                    RB = chargeom.rigid_batches(g, m)
                    bone = gm['bone'] if gm['bone'] is not None else 0
                    strips = orient_strips(rigid_to_skinned(g, RB, bone), ostats) if RB else []
                    if bmap: bone = bmap[bone]; [v.update(w={bone: 128}) for s_ in strips for v in s_]
                    pal = [bone]
                if strips and len(pal) <= 8: ms.append((mat if mat < nMat else 0, strips, pal))
            tb = None if gm['bone'] is None else (bmap[gm['bone']] if bmap else gm['bone'])   # target skeleton bone
            geoms.append(dict(gm, part=pi, meshes=ms, tbone=tb))
    if os.environ.get('CHAR_DECAL_LIFT', '1') == '1':
        convert.lifted = lift_decals(geoms, mats, texs)
    # Rigid (per-bone) meshes stay per-bone geometry objects, as in TT's own PSP characters (LSW2 hansolo: head, hands
    # and hair per bone beside the skinned body; battledroid: every piece): the engine draws a part table's per-bone
    # array with that bone's matrix, and the death break-apart (BOOT 0x136834) spawns one flying piece per per-bone
    # geometry of the visible parts. They are encoded in the bone's own space (encode_rigid_bone) when the DISP is
    # built; up to then they are bind-space strips like the skinned ones (orientation and decal lift work on those).
    # Source bones that map to one target bone (bone_map / trunc_map) share that bone's geometry object.
    # RIGID_MERGE=1: the old layout, every rigid mesh merged into its part's skinned geometry (characters then had no
    # pieces to break into: issue #70, LSW1-only characters vanished when destroyed).
    rigid_slot = {}
    if os.environ.get('RIGID_MERGE', '0') != '1':
        for gx in geoms:
            if gx['tbone'] is None or not gx['meshes']: continue
            host = rigid_slot.setdefault((gx['part'], gx['lod'], gx['tbone']), gx)
            if host is not gx: host['meshes'] += gx['meshes']; gx['meshes'] = []
    else:
        for gx in geoms: gx['tbone'] = None
        for pi in range(len(P)):
            host = [gx for gx in geoms if gx['part'] == pi and gx['bone'] is None]
            if not host:      # part has only per-bone geometry: give it a synthetic skinned geometry (lod 0 single)
                if not any(gx['part'] == pi and gx['meshes'] for gx in geoms): continue
                host = [dict(lod=0, bone=None, ptr=('synth', pi), part=pi, meshes=[], tbone=None)]; geoms.append(host[0])
            for gx in geoms:
                if gx['part'] == pi and gx['bone'] is not None and gx['meshes']:
                    host[0]['meshes'] += gx['meshes']; gx['meshes'] = []
    # merge meshes of one geometry that share a material while the bone palette stays <= 8 (fewer draws;
    # the engine misbehaves with ~64 draws per character)
    if os.environ.get('MESH_MERGE', '1') == '1':
        for gx in geoms:
            merged = []
            for mat, strips, pal in gx['meshes']:
                for k, (m2, s2, p2) in enumerate(merged):
                    u = sorted(set(p2) | set(pal))
                    if m2 == mat and len(u) <= 8:
                        merged[k] = (m2, s2 + strips, u); break
                else:
                    merged.append((mat, list(strips), list(pal)))
            gx['meshes'] = merged
    live = [gx for gx in geoms if gx['meshes']]
    # scene inputs for the DISP generator: object k = geometry k, instance k = object k (dynamic), special k -> inst k
    objs = []; parts = []; obj_parts = []; norm = []
    rbox = {}                                        # rigid piece k -> (centre, half): one box for all its meshes (one matrix)
    for k, gx in enumerate(live):
        lst = []
        pts = []
        if gx['tbone'] is not None:
            rbox[k] = rigid_box([p for me in gx['meshes'] for s in rigid_points(me[1], S, gx['tbone']) for p, _, _ in s])
        for me in gx['meshes']:
            if gx['tbone'] is not None:              # per-bone rigid geometry: TT's VTYPE 0x122 in the bone's space
                mat, strips, pal = me
                blk, bp = encode_rigid_bone(strips, S, gx['tbone'], rbox[k])
                lst.append(len(parts)); parts.append(dict(obj=k, mat=mat, strips=[[0]], block=blk))
                pts += bp
            else:
                mat, strips, pal = me
                lst.append(len(parts)); parts.append(dict(obj=k, mat=mat, strips=[[0]], block=encode_skinned(strips, pal)))
                pts += [v['pos'] for s in strips for v in s]
        obj_parts.append(lst); objs.append(dict(parts=[None] * len(lst)))
        mn = [min(p[i] for p in pts) / 2048 for i in range(3)]; mx = [max(p[i] for p in pts) / 2048 for i in range(3)]
        norm.append(([(mn[i] + mx[i]) / 2 for i in range(3)], [max((mx[i] - mn[i]) / 2, 1e-4) for i in range(3)]))
    ident = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    insts = [dict(m=ident, obj=k, flags=0x25) for k in range(len(live))]
    for k, (c, h) in rbox.items():                   # the GE matrix of a rigid piece: diag(half), translation = centre (TT)
        insts[k]['mlist'] = (h[0], 0, 0, 0, 0, h[1], 0, 0, 0, 0, h[2], 0, c[0], c[1], c[2], 1)
    specs = [dict(m=ident, tail=(k, None, 0, 0)) for k in range(len(live))]
    old_float = gen_disp.FLOATPOS; gen_disp.FLOATPOS = True
    try:
        dblk, mat_recs, info = gen_disp.gen(None, name, scene=dict(objs=objs, insts=insts, mats=mats, parts=parts,
                                                                  obj_parts=obj_parts, norm=norm, specs=specs))
    finally:
        gen_disp.FLOATPOS = old_float
    # ---------------- assemble file ----------------
    out = bytearray(g[:0x90]); struct.pack_into('<I', out, 4, 2)
    out[0x18:0x48] = S[0x18:0x48]                           # skeleton / locator fields come from the skeleton source
    struct.pack_into('<I', out, 0x18, nBone)
    struct.pack_into('<II', out, 0x88, 0, 0)               # {count, ptr} block: PS2 builds it at runtime past the file end; unused here
    # +0x50: offset of a {ptr,ptr,ptr,flags} relocation list (0xff at +0xf ends it) that the PSP loader (BOOT 0x32bbc)
    # walks and relocates. The PS2 value points into the PS2 file layout (often past its end) and is never carried
    # over, so it would make the loader relocate random memory after the model (Gunship_A crash, speeder_dooku).
    struct.pack_into('<I', out, 0x50, 0)
    out += bytes(8)                                          # 0x90/0x94 patched later
    struct.pack_into('<I', out, 0xc, len(out)); tab = len(out); out += bytes(4 * nTex); out += bytes((-len(out)) % 16)
    tchunk = tst0.encode_psp(texs, len(out) - 12, swz=True)   # character textures are swizzled (TT)              # records start at chunk+12
    rec0 = len(out); out += tchunk[12:]
    for i in range(nTex): struct.pack_into('<I', out, tab + 4 * i, rec0 + 40 * i)
    out += bytes((-len(out)) % 16)
    mat_off = []
    full = ms00.convert(struct.pack('<4sII', b'MS00', 0, nMat) + bytes(4) + b''.join(mats_raw), 0)
    for i in range(nMat):
        mat_off.append(len(out)); out += full[16 + i * 724:16 + (i + 1) * 724] + bytes(0x2e0 - 724)
    struct.pack_into('<I', out, 0x14, len(out))
    for o in mat_off: out += struct.pack('<I', o)
    out += bytes((-len(out)) % 16)
    # skeleton block: [min(names, bones) .. part table) copied with relocation
    sk0 = min(U(S, 0x30), U(S, 0x1c)); sk1 = U(S, 0x4c)
    delta = len(out) - sk0
    skel = bytearray(S[sk0:sk1])
    def reloc(off_in_g):
        a = off_in_g - sk0; v = U(skel, a)
        if v: struct.pack_into('<I', skel, a, v + delta)
    for b in range(nBone): reloc(U(S, 0x1c) + b * 0x60 + 0x4c)
    for r in range(U(S, 0x40)): reloc(U(S, 0x44) + r * 0x50 + 0x40)
    s24, s24e = U(S, 0x24), U(S, 0x2c)
    for a in range(s24, min(s24e, sk1), 4):
        if ((a - s24) % 64) // 4 not in (0, 1, 2, 4, 5, 6, 8, 9, 10): continue   # only the 3x3 rotation part
        x = struct.unpack_from('<f', skel, a - sk0)[0]
        if x: struct.pack_into('<f', skel, a - sk0, x * 16.0)
    out += skel
    for k in (0x1c, 0x20, 0x24, 0x2c, 0x30, 0x3c, 0x44):
        if U(S, k): struct.pack_into('<I', out, k, U(S, k) + delta)
    # part table + scratch + per-bone arrays (geometry objects come after the DISP)
    out += bytes((-len(out)) % 4)
    nP = max(len(P), U(S, 0x48)) if target is not None else len(P)   # pad to the template's part count (txt layers)
    struct.pack_into('<I', out, 0x48, nP); struct.pack_into('<I', out, 0x4c, len(out)); ptab = len(out)
    out += bytes(20 * nP)
    gobj_slots = []          # (field offset, geom index or None)
    pt_entries = [struct.unpack_from('<5I', g, U(g, 0x4c) + i * 20) for i in range(len(P))] + [(0, 0, 0, 0, 0)] * (nP - len(P))
    live_ids = {id(gx) for gx in live}
    by_ptr = {}
    for gx in geoms: by_ptr.setdefault(gx['ptr'], gx)
    for i, e in enumerate(pt_entries):
        base = ptab + 20 * i
        scratch = len(out); out += bytes(16); struct.pack_into('<I', out, base, scratch)
        for slot, (arr, single) in enumerate(((e[1], e[2]), (e[3], e[4]))):
            if arr:
                a = len(out); out += bytes(4 * nBone); struct.pack_into('<I', out, base + 4 + 8 * slot, a)
                for b in range(nBone):                     # indexed by TARGET bone (rigid_slot), not the source's
                    gx = rigid_slot.get((i, slot, b))
                    if gx is not None and id(gx) in live_ids:      # TT leaves empty bone slots null
                        gobj_slots.append((a + 4 * b, gx))
            if not single and slot == 0 and ('synth', i) in by_ptr: single = ('synth', i)
            if single and by_ptr.get(single) is not None and id(by_ptr.get(single)) in live_ids:
                gobj_slots.append((base + 8 + 8 * slot, by_ptr.get(single)))
    out += bytes((-len(out)) % 16)
    # DISP
    dstart = len(out); out += dblk
    s0 = dstart + 8
    struct.pack_into('<I', out, 0x90, s0)
    master = dstart + 8 + 8 + struct.unpack_from('<I', dblk, 8 + 8)[0]
    struct.pack_into('<I', out, 0x94, master - 0x94)
    # character-specific DISP header values (TT): +0x88 table word 0x7fff, +0x2c first float 0, instance 0 class 6
    def drp(o):
        v = struct.unpack_from('<i', out, s0 + o)[0]; return s0 + o + v
    struct.pack_into('<I', out, drp(0x88), 0x7fff)
    struct.pack_into('<I', out, drp(0x2c), 0)
    out[drp(0x48)] = 6
    if os.environ.get('CHAR_T7C'): struct.pack_into('<I', out, drp(0x7c) + 4, int(os.environ['CHAR_T7C']))
    for r in disp.records(bytes(out[dstart:])):   # character matrix records carry flag 0xcd (TT)
        if r['type'] == 0x83: out[dstart + r['at'] + 1] = 0xcd
    for at, mi in mat_recs:          # material CALLs -> character material records (record-relative)
        T = mat_off[mi]; a = dstart + at; v = (T - a) & 0xffffffff
        out[a + 2] = v >> 24; out[a + 4] = v & 0xff; out[a + 5] = (v >> 8) & 0xff; out[a + 6] = (v >> 16) & 0xff
    # scratch + geometry objects
    scr = len(out); out += bytes(0x1f4)
    sp_tab = dstart + 8 + 0x70 + struct.unpack_from('<i', dblk, 8 + 0x70)[0]
    live_index = {id(gx): k for k, gx in enumerate(live)}
    for field, gx in gobj_slots:
        go = len(out)
        spec = (sp_tab + 0xd0 * live_index[id(gx)]) if (gx is not None and id(gx) in live_index) else 0
        out += struct.pack('<III', scr, 0, spec)
        struct.pack_into('<I', out, field, go)
    struct.pack_into('<I', out, 0, len(out))
    return bytes(out), dict(info, geoms=len(geoms), live=len(live), textures=nTex, materials=nMat, bones=nBone, orient=ostats)


if __name__ == '__main__':
    g = open(sys.argv[1], 'rb').read()
    tg = open(sys.argv[3], 'rb').read() if len(sys.argv) > 3 else None
    b, info = convert(g, os.path.basename(sys.argv[1]), tg)
    open(sys.argv[2], 'wb').write(b)
    print(info, 'bytes', len(b))

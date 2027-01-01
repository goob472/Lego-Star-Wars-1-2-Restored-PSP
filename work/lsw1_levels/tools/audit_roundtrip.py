"""Round-trip audit of the LSW1 PS2 -> PSP scene conversion (gen_disp.build_scene).

For each LSW1 .gsc: build a .psc into a scratch folder (never into work\\lsw1_levels\\build), decode its DISP back to
world-space triangles exactly as the LSW2 engine sees them, and compare with the PS2 source triangles:

  PS2 truth   OBJ0 parts decoded by geom.ps2_objects; triangles taken straight from the VIF batches (vertex k closes
              triangle k-2,k-1,k unless its ADC bit is set; strip parity gives the winding), INST matrices applied.
  PSP side    DISP header -> instance table -> recarr record indices -> 0x82 mesh record + the 0x83 matrix record in
              front of it (what BOOT 0x3404c reads) + matarr material. Mesh GE lists are walked like the load handler
              BOOT 0x34914 does: the FIRST strip is dropped when its vertex address is not 16-byte aligned (0x34b80),
              VTYPE/TEXSCALE/TEXOFFSET decoded per GE rules (s16 = q/32768), world matrix from the 0x3b uploads.

Differences are counted per class (see CLASSES) per scene; deliberate converter choices are counted in their own
classes so that "unexplained" stays a clean signal.

usage (cwd LSW1-PSP):
  python -I ..\\work\\lsw1_levels\\tools\\audit_roundtrip.py [--out DIR] [--only a,b] [--jobs N<=2] [--psc-dir DIR]
     --psc-dir: audit existing .psc files (name.psc) instead of generating them
"""
import os, sys, struct, math, glob, io, contextlib, collections, json, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
L1 = os.path.join(ROOT, 'LSW1-PSP')
sys.path.insert(0, os.path.join(L1, 'tools'))
import geom, emit, vif, obj0, disp, ms00          # noqa: E402
from nu20 import chunks                            # noqa: E402

TEMPLATE = os.path.join(L1, 'work/lsw2psp/levels/episode_iv/blockaderunner/blockaderunner_a/blockaderunner_a.psc')
SRC = os.path.join(L1, 'work/lsw1/levels')

CLASSES = [
    # PS2 side
    'ps2 tris',                      # drawn PS2 triangles (all instances)
    'ps2 degenerate tris',           # PS2 triangles with two equal positions (draw nothing on PS2 either)
    'ps2 undecoded batches',         # VU program calls whose vertex data geom.decode_packet does not decode
    'ps2 verts outside obj bounds',  # decoded vertices > 1% outside the object's OBJ0 bounding box
    'ps2 object count mismatch',     # geom.ps2_objects count != OBJ0 header count (instances would draw other objects)
    # PSP side
    'psp tris',
    'psp degenerate tris',           # draws nothing (dummy first strip, strip parity pads)
    'psp first strip dropped',       # strips the engine zeroes at load (BOOT 0x34b80); must all be dummies
    'matched tris',
    # differences
    'missing tris',                  # PS2 triangle with no PSP counterpart (unexplained)
    'extra tris',                    # PSP triangle with no PS2 counterpart (unexplained)
    'moved tris',                    # same triangle shape, displaced (decal ordering nudges)
    'decal nudge scaled by instance (order_decals, > 3 cm world)',   # nudge applied in object units on a scaled instance
    'winding flips',                 # matched, opposite facing (no effect while meshes are drawn two-sided)
    'uv changed',
    'colour changed',                # RGB differs from min(255, 2*PS2)
    'alpha changed',                 # A differs from min(255, 2*PS2)
    'material changed',              # PSP draw material (or its source for draw-order copies) != PS2 part material
    'material block mismatch',       # static 0x82 record not inside the block of its matarr material
    'alpha test: tri discarded',     # every vertex fails the engine's material alpha test (PS2 draws it)
    'alpha test: tri partly discarded',
    'alpha test: texels discarded',  # tris whose texture has PS2-visible texel alphas the PSP test rejects
    'instances dropped',             # PS2 instance with drawable triangles and no PSP draw
    'parts dropped',                 # PS2 (instance, part) with triangles and none of them on PSP
    # deliberate, explained
    'deliberate: clear helper parts dropped',   # untextured blend-1 parts with all vertex alpha 0, GS NEVER+KEEP parts
    'deliberate: scene skip draws',             # gen_disp.SCENE_SKIP_DRAWS
    'deliberate: engine-lit (colour -> material lighting)',
    'deliberate: glass colour',
    'deliberate: PS2 blend 4 (Cd*As+Cd, source RGB unused) -> white RGB + TFX ADD',
    'deliberate: alpha forced opaque (GEN_OPAQUE_A)',
    'deliberate: decal nudge (moved <= 3 cm)',
    'deliberate: LOD node -> most detailed member',
    'ps2 sprite batches (VU 772/774)',   # VU calls of the billboard programs (774 Y-axis billboards, 772 GS sprites)
    'sprites matched',
    'open: VU 772 screen sprites not ported',
    'deliberate: clear helper sprites dropped',               # PS2 sprite -> PSP billboard record (centre, size, first-of-call flag) + mesh corners
    'sprites missing',               # PS2 sprite with no PSP record (unexplained)
    'sprites extra',                 # PSP record with no PS2 sprite
    'sprite mesh mismatch',          # billboard mesh colour/uv/initial corners differ from the VU formula
    'deliberate: second draw pass',             # same triangle drawn again with a complementary alpha-test copy
    'deliberate: PS2 0x168 second pass (linked material)',   # PS2 draws the part again in its 0x168 material (MATFIX overlay)
    'duplicate draws',                          # same triangle drawn twice with the same material (unexplained)
    'hardware: GE float24 matrix precision (moved <= 4e-5 x |world pos|)',
    'info: null node instances',
    'info: material records rewritten beyond mask',   # PSP records < nmat whose bytes differ outside the masked fields
    'info: instances with matrix error > 5 mm',   # 24-bit GE matrix floats (hardware); see 'matrix err max mm'
    'matrix err max mm',
]


# ------------------------------------------------------------------ PS2 side
def ps2_scene(gb):
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    op, osz = c['OBJ0']; o = gb[op:op + osz]
    objs = geom.ps2_objects(o, op)
    ip = c['INST'][0]; ninst = struct.unpack_from('<I', gb, ip + 8)[0]
    insts = []
    for i in range(ninst):
        r = ip + 16 + i * 80
        insts.append(dict(m=struct.unpack_from('<16f', gb, r), obj=struct.unpack_from('<I', gb, r + 64)[0] & 0xffff,
                          flags=struct.unpack_from('<I', gb, r + 68)[0]))
    mp = c['MS00'][0]; nmat = struct.unpack_from('<I', gb, mp + 8)[0]
    mats = []
    for i in range(nmat):
        g = gb[mp + 16 + i * 464: mp + 16 + (i + 1) * 464]
        mats.append(dict(tex=struct.unpack_from('<i', g, 0x1a4)[0], w16c=struct.unpack_from('<I', g, 0x16c)[0],
                         blend=g[0x16c] & 0xf, rec=g))
    return o, objs, insts, mats, c


def part_tris(p):
    """PS2 triangles of a part straight from its batches: (v0, v1, v2) in drawing orientation, each vertex
    (x, y, z, u, v, (r, g, b, a))."""
    out = []
    for bt in p['batches']:
        V = bt['v']
        for k in range(2, len(V)):
            if V[k][6]: continue
            a, b, c_ = V[k - 2][:6], V[k - 1][:6], V[k][:6]
            out.append((a, b, c_) if k % 2 == 0 else (b, a, c_))
    return out


def undecoded_batches(o, p):
    """VU calls that had vertex UNPACKs before them but produced no decoded batch."""
    s, e = p['packet']; q = s; calls = 0; pending = False; sprite = 0
    while q < e:
        qwc = struct.unpack_from('<H', o, q)[0]; end = min(e, q + 16 + qwc * 16)
        for off, name, info, pl in vif.parse(o, q + 8, end):
            if name == 'UNPACK' and info['num'] > 1: pending = True
            elif name in ('MSCAL', 'MSCNT'):
                if pending: calls += 1
                if name == 'MSCAL' and info['imm'] in (772, 774): sprite += 1   # GIF tag PRIM 6 (SPRITE) programs
                pending = False
        if qwc == 0 or end <= q: break
        q = end
    return max(0, calls - len(p['batches'])), sprite   # sprite batches are decoded batches now (v = [])


def xf(m, p):
    x, y, z = p[0], p[1], p[2]
    return (x * m[0] + y * m[4] + z * m[8] + m[12], x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14])


# ------------------------------------------------------------------ PSP side
def rel(d, a):
    v = struct.unpack_from('<i', d, a)[0]
    return a + v if v else None


def f24(w):
    return struct.unpack('<f', struct.pack('<I', (w & 0xffffff) << 8))[0]


def read_matrix(d, a):
    """first GE world-matrix upload (0x3a + 12 x 0x3b) at/after a"""
    j = a
    while (struct.unpack_from('<I', d, j)[0] >> 24) != 0x3a: j += 4
    vals = [f24(struct.unpack_from('<I', d, j + 4 + 4 * k)[0]) for k in range(12)]
    return vals


def decode_mesh(d, m, abs_base):
    """-> list of strips [(prim, [(pos, uv, rgba|None, uv_quantum)])] as the GE draws them after the load handler."""
    size = struct.unpack_from('<I', d, m)[0] & 0xffffff
    j = m + 4; base = 0; ts = [1.0, 1.0, 0.0, 0.0]; vt = None; va = None; first = True; out = []; dropped = 0
    while True:
        x = struct.unpack_from('<I', d, j)[0]; j += 4; c = x >> 24; a = x & 0xffffff
        if 0x48 <= c <= 0x4b: ts[c - 0x48] = f24(x)
        elif c == 0x12: vt = a
        elif c == 0x10: base = (a >> 16) & 0xff
        elif c == 0x01:
            off = (base << 24) | a
            if off & 0x80000000: off -= 1 << 32
            va = m + off
            if first:
                first = False
                if (abs_base + va) & 0xf:          # BOOT 0x34b80: first strip zeroed when misaligned
                    j += 4; dropped += 1; continue
        elif c == 0x04:
            n = a & 0xffff; prim = (a >> 16) & 7
            vsz, F = disp.vlayout(vt); vs = []
            for k in range(n):
                r = disp.read_vert(d, va + k * vsz, vt)
                p = r['p']; pf = F['p'][1]
                pos = tuple(q / 32768.0 for q in p) if pf == 'h' else (tuple(q / 128.0 for q in p) if pf == 'b' else p)
                if 'uv' in r:
                    uf = F['uv'][1]; u, v = r['uv']
                    if uf == 'h': u, v = u / 32768.0, v / 32768.0; qn = max(ts[0], ts[1]) / 32768.0
                    elif uf == 'B': u, v = u / 128.0, v / 128.0; qn = max(ts[0], ts[1]) / 128.0
                    else: qn = 0.0
                    uv = (u * ts[0] + ts[2], v * ts[1] + ts[3], u, v)   # + raw (texture-matrix materials)
                else: uv = None; qn = 0
                col = None
                if 'c' in r:
                    w = r['c'][0]
                    if F['c'][1] == 'I': col = (w & 255, (w >> 8) & 255, (w >> 16) & 255, w >> 24)
                    else:
                        ct = (vt >> 2) & 7
                        if ct == 5: col = ((w & 31) * 255 // 31, ((w >> 5) & 63) * 255 // 63, ((w >> 11) & 31) * 255 // 31, 255)
                        elif ct == 6: col = ((w & 31) * 255 // 31, ((w >> 5) & 31) * 255 // 31, ((w >> 10) & 31) * 255 // 31, 255 if w >> 15 else 0)
                        else: col = ((w & 15) * 17, ((w >> 4) & 15) * 17, ((w >> 8) & 15) * 17, (w >> 12) * 17)
                vs.append((pos, uv, col, qn))
            out.append((prim, vs)); va += n * vsz
        elif c == 0x0b:
            break
    return out, dropped, vt


def psp_scene(pb):
    cm = {t: (p, s) for t, p, s in chunks(pb)[0]}
    dp, ds = cm['DISP']; d = pb[dp:dp + ds]
    H = 8
    nrec = struct.unpack_from('<I', d, H + 4)[0]; master = rel(d, H + 8)
    ninst = struct.unpack_from('<I', d, H + 0x10)[0]; itab = rel(d, H + 0x14)
    draws = []
    for ii in range(ninst):
        e = itab + 12 * ii; n = struct.unpack_from('<I', d, e)[0]
        ma = rel(d, e + 4); ra = rel(d, e + 8)
        for k in range(n):
            ri = struct.unpack_from('<I', d, ra + 4 * k)[0]; mi = struct.unpack_from('<I', d, ma + 4 * k)[0]
            r = master + 8 * ri
            assert d[r] == 0x82, 'recarr -> not a mesh record'
            assert d[r - 8] == 0x83, 'no matrix record before the mesh record'
            draws.append(dict(inst=ii, mat=mi, mesh=_tgt(d, r), mtx=_tgt(d, r - 8), rec=ri))
    # static list: material of each 0x82 record by the block it is in (0x80 CALL target -> MS00 index)
    mp, _ = cm['MS00']; nm = struct.unpack_from('<I', pb, mp + 8)[0]
    blockmat = {}; cur = None
    for k in range(nrec):
        r = master + 8 * k; t = d[r]
        if t == 0x80:
            tg = dp + _tgt(d, r); cur = (tg - (mp + 16)) // 724
        elif t == 0x82: blockmat[k] = cur
        elif t == 0x87 and cur is not None and k > 0 and d[r - 8] == 0x84: cur = None
    mats = [pb[mp + 16 + i * 724: mp + 16 + (i + 1) * 724] for i in range(nm)]
    return d, dp, draws, blockmat, mats, cm


def _tgt(d, r):
    v = (d[r + 2] << 24) | (d[r + 6] << 16) | (d[r + 5] << 8) | d[r + 4]
    if v >= 0x80000000: v -= 1 << 32
    return r + v


def engine_alpha_test(m, clutfmt):
    """LSW2 material GE list builder (BOOT 0x384d4..0x386f8) -> None (no test) or (func, ref) on the 0..255 scale.
    m: 724-byte PSP material, clutfmt: GE CLUT format of its texture (None = untextured)."""
    w = struct.unpack_from('<I', m, 0x270)[0]
    if m[0x2c9] in (0x81, 0x83) or (w & 0xf) == 0: return None          # 0x384d4/0x384dc, 0x384ec
    if clutfmt not in (1, 2, 3): w = (w & 0xff8fffff) | 0x100000        # 0x38534: s6 == 0 -> ATST 1
    a = (w >> 23) & 0xff
    ref = 0xff if a >= 0x80 else (0 if not w & 0x7f800000 else 2 * a - 1)
    f = (w >> 20) & 7
    return {0: ('gt', 4), 1: ('gt', 4), 2: ('lt', ref), 3: ('le', ref), 4: ('le', ref), 5: ('ge', ref),
            6: ('gt', ref), 7: ('ne', ref)}[f]


def passes(t, a):
    f, r = t
    return {'gt': a > r, 'ge': a >= r, 'lt': a < r, 'le': a <= r, 'ne': a != r}[f]


def psp_clutfmts(pb, cm):
    tp, ts = cm['TST0']; n = struct.unpack_from('<I', pb, tp + 8)[0]
    return [struct.unpack_from('<I', pb, tp + 12 + i * 40 + 8)[0] for i in range(n)]


def ps2_texel_alphas(gb, gc):
    """per PS2 texture: set of texel alphas actually used, PSP scale (min(255, 2a)); None if undecodable"""
    import tst0
    import numpy as np
    p, s = gc['TST0']; G, _ = tst0.parse_ps2(gb[p:p + s]); out = []
    for g in G:
        ups = g['uploads']
        if len(ups) < 2: out.append(None); continue
        (cw, ch), cd = ups[0]; (w, h), pd = ups[1]
        ncol = cw * ch; ca = np.frombuffer(cd[:ncol * 4], np.uint8).reshape(-1, 4)[:, 3].astype(int)
        if ncol == 256: ca = ca[[tst0._csm1(i) for i in range(256)]]
        bpp = len(pd) * 8 // (w * h) if w * h else 0
        px = np.frombuffer(pd, np.uint8)
        if bpp == 4: idx = np.stack([px & 15, px >> 4], 1).reshape(-1)[:w * h]
        elif bpp == 8: idx = px[:w * h]
        else: out.append(None); continue
        out.append({min(255, int(a) * 2) for a in np.unique(ca[np.unique(idx)])})
    return out


# ------------------------------------------------------------------ matching helpers
CELL = 0.01


def tol_of(p):
    return 2e-4 + 4e-5 * max(abs(p[0]), abs(p[1]), abs(p[2]))


class Snap:
    """world positions -> cluster ids (exact PS2 positions), PSP points snapped within tolerance"""
    def __init__(self, merge=2e-5):
        self.g = {}; self.pts = []; self.ids = {}; self.merge = merge

    def add(self, p):
        k = self.ids.get(p)
        if k is not None: return k
        k = self.find(p, self.merge)   # PS2 positions a float ulp apart are one point (two-faced quads); None = PSP tol
        if k is not None: self.ids[p] = k; return k
        k = len(self.pts); self.pts.append(p); self.ids[p] = k
        self.g.setdefault(tuple(int(math.floor(q / CELL)) for q in p), []).append(k)
        return k

    def find(self, p, t=None):
        c = [int(math.floor(q / CELL)) for q in p]; t = tol_of(p) if t is None else t; best = None; bd = t
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for k in self.g.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        q = self.pts[k]; dd = max(abs(q[0] - p[0]), abs(q[1] - p[1]), abs(q[2] - p[2]))
                        if dd <= bd: bd = dd; best = k
        return best


def normal(t):
    a, b, c = t
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2]); v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def degenerate(t):
    return t[0] == t[1] or t[1] == t[2] or t[0] == t[2]


def shape_key(t, q=0.002):
    c = [sum(p[i] for p in t) / 3 for i in range(3)]
    return tuple(sorted(tuple(int(round((p[i] - c[i]) / q)) for i in range(3)) for p in t)), c


# ------------------------------------------------------------------ audit
def expected_psp_colour(c):
    return tuple(min(255, x * 2) for x in c)


def audit(gsc, psc, verbose=False, clones=None):
    import gen_disp
    gb = open(gsc, 'rb').read(); pb = open(psc, 'rb').read()
    name = os.path.basename(gsc).lower()
    o, objs, insts, mats, gc = ps2_scene(gb)
    nmat = len(mats)
    d, dp, draws, blockmat, pmats, cm = psp_scene(pb)
    R = collections.Counter(); EX = collections.defaultdict(list)

    def ex(cls, *a):
        if len(EX[cls]) < 8: EX[cls].append(a)
    # PSP material -> PS2 source material: converted record equal except the group (draw-order copies)
    # compare the PS2 record bytes ms00 copies (PS2 0x158..0x1d0 = PSP 0x25c..0x2d4), masking the fields the converter
    # rewrites on purpose: 0x168 index, 0x16c/0x170 render-state words (ms00 MATFIX), 0x180 colour, 0x1a8 group,
    # 0x18c untextured alpha (MS_UNTEX_A)
    MASK = [(0x168, 4), (0x16c, 8), (0x180, 12), (0x18c, 4), (0x1a8, 2)]

    def masked(r):
        r = bytearray(r)
        for o_, n_ in MASK: r[o_ - 0x158:o_ - 0x158 + n_] = bytes(n_)
        return bytes(r)
    exp = [masked(m_['rec'][0x158:0x1d0]) for m_ in mats]
    pmats_k = [masked(r[0x25c:0x2d4]) for r in pmats]
    # PS2 classes: identical PS2 bytes except the draw group (render state included)
    full = [m_['rec'][0x158:0x1a8] + m_['rec'][0x1aa:0x1d0] for m_ in mats]
    strip_grp = lambda r: r
    # materials whose converted records are equal except the draw group render the same: one bucket per class
    canon = {}
    for k in range(nmat): canon.setdefault(full[k], k)
    mclass = [canon[full[k]] for k in range(nmat)]
    # PSP material i < nmat is PS2 material i (MS00 order kept); draw-order copies (appended) map by masked bytes
    srcmat = {}
    # (records < nmat keep their PS2 index; MATFIX rewrites render state beyond the mask on purpose -> info only;
    # appended copies: gen.clones (mi, src, group) from the build when available, else masked byte match)
    cl = {mi_: src_ for mi_, src_, _g in (clones or ())}
    for i, r in enumerate(pmats_k):
        if i < nmat:
            srcmat[i] = mclass[i]
            if exp[i] != r: R['info: material records rewritten beyond mask'] += 1
        elif i in cl and cl[i] < nmat: srcmat[i] = mclass[cl[i]]
        else:
            cand = [k for k in range(nmat) if exp[k] == r]
            srcmat[i] = mclass[cand[0]] if cand else -1
    P2 = []
    for k in range(nmat):
        st_ = ms00.ps2_state(mats[k]['rec'])
        P2.append((True, st_['atst'], st_['aref'], st_['afail']) if st_['ate'] else None)
    # PS2 0x168 (1-based): second-pass material the PS2 runs over the same vertices (gloss/env/ripple)
    link = {}
    for k in range(nmat):
        L = struct.unpack_from('<I', mats[k]['rec'], 0x168)[0]
        if 0 < L <= nmat: link[k] = mclass[L - 1]
    # the engine's alpha test per PSP material, and which of its texture's texel alphas it rejects
    cf = psp_clutfmts(pb, cm); talpha = ps2_texel_alphas(gb, gc)
    AT = {}; TXBAD = {}; TXA = {}
    for i, r in enumerate(pmats):
        tex = struct.unpack_from('<i', r, 0x2a8)[0]
        AT[i] = engine_alpha_test(r, cf[tex] if 0 <= tex < len(cf) else None)
        ta = talpha[tex] if 0 <= tex < len(talpha) else None
        TXBAD[i] = bool(AT[i] and ta and any(a > 4 and not passes(AT[i], a) for a in ta)); TXA[i] = ta

    nhdr = struct.unpack_from('<I', o, 8)[0]
    if nhdr != len(objs): R['ps2 object count mismatch'] += abs(nhdr - len(objs))
    for ins in insts:
        if ins['obj'] < len(objs) and objs[ins['obj']].get('node') == 'lod': R['deliberate: LOD node -> most detailed member'] += 1
        if ins['obj'] < len(objs) and objs[ins['obj']].get('node') == 'null': R['info: null node instances'] += 1
    # ---- PS2 per object: part triangles (object space)
    skip = gen_disp.SCENE_SKIP_DRAWS.get(name, set())
    obj_tris = []
    for k, ob in enumerate(objs):
        lst = []
        for pi, p in enumerate(ob['parts']):
            mi = p['material'] if p['material'] < nmat else 0
            T = part_tris(p); mi_ps2 = mi; mi = mclass[mi]
            ub, sp_ = undecoded_batches(o, p)
            R['ps2 undecoded batches'] += ub; R['ps2 sprite batches (VU 772/774)'] += sp_
            bd = ob.get('bounds')
            if bd:
                ext = max(bd[3] - bd[0], bd[4] - bd[1], bd[5] - bd[2], 1e-3) * 0.01
                for bt in p['batches']:
                    for v in bt['v']:
                        if any(v[i] < bd[i] - ext or v[i] > bd[i + 3] + ext for i in range(3)):
                            R['ps2 verts outside obj bounds'] += 1; ex('ps2 verts outside obj bounds', k, pi, v[:3], bd)
            g_ = mats[mi_ps2]['rec']
            never = g_[0x16c] & 0xf != 0 and (g_[0x16e] >> 4) & 7 == 0 and g_[0x170] & 3 in (0, 2)   # GS NEVER + KEEP/ZB_ONLY
            clear = bool(T) and ((mats[mi_ps2]['blend'] == 1 and mats[mi_ps2]['tex'] < 0 and all(v[5][3] == 0 for t in T for v in t))
                                 or never)
            lst.append(dict(mat=mi, ps2mat=mi_ps2, tris=T, clear=clear))
        obj_tris.append(lst)

    # ---- sprites: PS2 sprites per instance against the PSP billboard tables (matrix block +0xc0 descriptor)
    spr_mesh = set()
    import gen_disp as G_
    mtx_of = {}
    for dr in draws: mtx_of.setdefault(dr['inst'], dr['mtx'])
    clone_blocks = collections.defaultdict(list)   # sprite clone instances (descriptor +0xcc = 1 + original index)
    for ii_, a_ in mtx_of.items():
        if a_ + 0xd0 <= len(d) and struct.unpack_from('<I', d, a_ + 0xc0)[0] == G_.SPRITE_MAGIC:
            o_ = struct.unpack_from('<I', d, a_ + 0xcc)[0]
            if o_: clone_blocks[o_ - 1].append(a_)
    for ii, ins in enumerate(insts):
        if ins['obj'] >= len(objs): continue
        exp = []
        for pi, p in enumerate(objs[ins['obj']]['parts']):
            g_ = mats[p['material'] if p['material'] < nmat else 0]['rec']
            if g_[0x16c] & 0xf != 0 and (g_[0x16e] >> 4) & 7 == 0 and g_[0x170] & 3 in (0, 2): continue   # NEVER: dropped
            mm_ = mats[p['material'] if p['material'] < nmat else 0]
            for prog_ in (772, 774):       # clear helpers (untextured blend 1, every sprite alpha 0) are dropped
                al_ = [c_[3] for bt in p['batches'] if bt.get('prog') == prog_ for _, _, c_ in bt.get('sprites') or ()]
                if al_ and mm_['blend'] == 1 and mm_['tex'] < 0 and not any(al_): R['deliberate: clear helper sprites dropped'] += len(al_)
            for bt in p['batches']:
                al_ = [c_[3] for bt2 in p['batches'] if bt2.get('prog') == bt.get('prog') for _, _, c_ in bt2.get('sprites') or ()]
                if mm_['blend'] == 1 and mm_['tex'] < 0 and al_ and not any(al_): continue
                if bt.get('prog') == 772 and os.environ.get('GEN_SPRITES_772', '1') != '1':
                    R['open: VU 772 screen sprites not ported'] += len(bt.get('sprites') or ()); continue
                for j, (P, Z, col) in enumerate(bt.get('sprites') or ()):
                    exp.append((bt['prog'], tuple(round(q, 5) for q in P), tuple(round(q, 5) for q in Z), j == 0, tuple(col)))
        got = []
        for a in [mtx_of.get(ii)] + clone_blocks.get(ii, []):
          if a is not None and a + 0xd0 <= len(d) and struct.unpack_from('<I', d, a + 0xc0)[0] == G_.SPRITE_MAGIC:
            if a != mtx_of.get(ii) and (mtx_of.get(ii) is None or d[a + 0x80:a + 0xc0] != d[mtx_of[ii] + 0x80:mtx_of[ii] + 0xc0]):
                R['sprite mesh mismatch'] += 1; ex('sprite mesh mismatch', ii, 'clone matrix', a)
            t = a + 0xc4 + struct.unpack_from('<i', d, a + 0xc4)[0]; nt = struct.unpack_from('<I', d, a + 0xc8)[0]
            for e in range(nt):
                q = t + 48 * e
                mo = q + struct.unpack_from('<i', d, q)[0]
                vb = q + 4 + struct.unpack_from('<i', d, q + 4)[0]; vbB = q + 8 + struct.unpack_from('<i', d, q + 8)[0]
                ns, prog = struct.unpack_from('<2I', d, q + 12)
                rp = q + 20 + struct.unpack_from('<i', d, q + 20)[0]
                spr_mesh.add(mo); vsz, F = disp.vlayout(G_.SPRITE_VTYPE)
                # buffer A = what the mesh list reads statically (dummy strip + PRIMs without VADDR); B starts equal
                cmds_ = []; j_ = mo + 4
                while d[j_ + 3] != 0x0b: cmds_.append(d[j_ + 3]); j_ += 4
                va_ = None
                if cmds_.count(0x01) == 1:
                    w_ = struct.unpack_from('<I', d, mo + 4 + 4 * cmds_.index(0x01))[0] & 0xffffff
                    va_ = mo + ((0xff << 24 | w_) - (1 << 32))
                if d[vb:vb + 80 * ns] != d[vbB:vbB + 80 * ns] or va_ is None or va_ + 3 * 20 != vb or cmds_.count(0x04) != ns + 1:
                    R['sprite mesh mismatch'] += 1; ex('sprite mesh mismatch', ii, 'buffers', ns)
                W = [x for r_ in range(3) for x in ins['m'][r_ * 4:r_ * 4 + 3]]
                r = G_.sprite_r(ins['m'], (1.0, 0.0, 0.0, 0.0)); w0 = None
                for k in range(ns):
                    P = struct.unpack_from('<3f', d, rp + 24 * k); Z = struct.unpack_from('<2f', d, rp + 24 * k + 12)
                    first = struct.unpack_from('<I', d, rp + 24 * k + 20)[0] & 1
                    if first: w0 = Z[0]
                    vs = [disp.read_vert(d, vb + (4 * k + j) * vsz, G_.SPRITE_VTYPE) for j in range(4)]
                    col = vs[0]['c'][0]
                    got.append((prog, tuple(round(q, 5) for q in P), tuple(round(q, 5) for q in Z), bool(first),
                                (col & 255, (col >> 8) & 255, (col >> 16) & 255, col >> 24)))
                    # mesh check: uv corners, initial corners of the VU formula (774), colour = min(255, 2 x PS2)
                    uvs = [v_['uv'] for v_ in vs]
                    bad = uvs != [(0, 0), (32767, 0), (0, 32767), (32767, 32767)]
                    if prog == 774:
                        cs = G_.sprite774_corners(P, Z[0], Z[1], r, first, w0 if w0 is not None else Z[0])
                        bad = bad or any(max(abs(v_['p'][i] - c_[i]) for i in range(3)) > 1e-4 * (1 + max(abs(x) for x in c_)) for v_, c_ in zip(vs, cs))
                    if bad: R['sprite mesh mismatch'] += 1; ex('sprite mesh mismatch', ii, k, uvs, [v_['p'] for v_ in vs])
        E = collections.Counter((p_, P, Z, f) for p_, P, Z, f, c_ in exp)
        Gc = collections.Counter((p_, P, Z, f) for p_, P, Z, f, c_ in got)
        ecol = {(p_, P, Z, f): tuple(min(255, 2 * x) for x in c_) for p_, P, Z, f, c_ in exp}
        for k_, n_ in E.items():
            m_ = min(n_, Gc.get(k_, 0)); R['sprites matched'] += m_
            if n_ > m_: R['sprites missing'] += n_ - m_; ex('sprites missing', ii, k_)
        for k_, n_ in Gc.items():
            if n_ > E.get(k_, 0): R['sprites extra'] += n_ - E.get(k_, 0); ex('sprites extra', ii, k_)
        for p_, P, Z, f, c_ in got:
            if (p_, P, Z, f) in ecol and ecol[(p_, P, Z, f)] != c_: R['sprite mesh mismatch'] += 1; ex('sprite mesh mismatch', ii, 'colour', c_, ecol[(p_, P, Z, f)])

    # ---- PSP: decode meshes once
    mesh_cache = {}

    def mesh(m):
        if m not in mesh_cache: mesh_cache[m] = decode_mesh(d, m, dp)
        return mesh_cache[m]
    by_inst = collections.defaultdict(list)
    for dr in draws: by_inst[dr['inst']].append(dr)
    # static list material blocks
    for dr in draws:
        bm = blockmat.get(dr['rec'])
        if bm is not None and bm != dr['mat']: R['material block mismatch'] += 1

    for ii, ins in enumerate(insts):
        if ins['obj'] >= len(objs): continue
        m = ins['m']
        # PS2 triangles of this instance, bucketed by material
        isc = max(math.sqrt(m[r * 4] ** 2 + m[r * 4 + 1] ** 2 + m[r * 4 + 2] ** 2) for r in range(3))   # instance scale
        snap = Snap(); ps2 = collections.defaultdict(list)
        snap2 = Snap(merge=None)   # coarse clusters (PSP quantisation tolerance) for candidate lookup only    # mat -> [(ids, world tri, attrs, part)]
        live_parts = 0
        for pi, P in enumerate(obj_tris[ins['obj']]):
            if not P['tris']: continue
            for t in P['tris']:
                w = tuple(xf(m, v) for v in t)
                R['ps2 tris'] += 1
                if degenerate(w): R['ps2 degenerate tris'] += 1; continue
                ids = tuple(snap.add(p) for p in w); cids = tuple(snap2.add(p) for p in w)
                ps2[P['mat']].append(dict(ids=ids, cids=cids, w=w, v=t, part=pi, used=False, clear=P['clear'],
                                          skip=any(m == P['ps2mat'] and max(abs(insts[ii]['m'][12 + k] - at[k]) for k in range(3)) < .002 for at, m in skip), link=link.get(P['ps2mat']), p2=P2[P['ps2mat']]))
            live_parts += 1
        # PSP triangles
        psp = collections.defaultdict(list)
        for dr in by_inst.get(ii, []):
            W = read_matrix(d, dr['mtx'])
            # matrix check: the GE world matrix (24-bit floats) against the PS2 INST matrix; the triangles are then
            # compared through W^-1 * INST, so this quantisation is measured once here and not as moved geometry
            import numpy as np
            RW = np.array(W[:9]).reshape(3, 3); TW = np.array(W[9:12])
            RM = np.array([[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]); TM = np.array(m[12:15])
            ext = max(1.0, max(abs(q) for P in obj_tris[ins['obj']] for t in P['tris'][:50] for v in t for q in v[:3]) if any(P['tris'] for P in obj_tris[ins['obj']]) else 1.0)
            if dr is by_inst[ii][0]:
                try:
                    Wi = np.linalg.inv(RW)
                except np.linalg.LinAlgError:
                    Wi = None
                if Wi is not None and np.allclose(RW, RM, atol=1e-3, rtol=1e-3):
                    err = float(np.abs(TW - TM).max() + np.abs(RW - RM).max() * ext)
                    R['matrix err max mm'] = max(R['matrix err max mm'], int(round(err * 1000)))
                    if err > 0.005: R['info: instances with matrix error > 5 mm'] += 1
                fixW = None if Wi is None else (Wi @ RM, TM - TW @ Wi @ RM)
            if fixW is not None:
                Mx = RW @ fixW[0]; Tx = TW @ fixW[0] + fixW[1]
                W = list(Mx.reshape(-1)) + list(Tx)
            if dr['mesh'] in spr_mesh: continue     # billboards: checked above (camera-dependent corners)
            strips, dropped, vt = mesh(dr['mesh'])
            R['psp first strip dropped'] += dropped
            for prim, vs in strips:
                rng = range(len(vs) - 2) if prim == 4 else range(0, len(vs) - 2, 3)
                for k in rng:
                    t = (vs[k], vs[k + 1], vs[k + 2])
                    if prim == 4 and k % 2: t = (vs[k + 1], vs[k], vs[k + 2])
                    w = tuple((p[0][0] * W[0] + p[0][1] * W[3] + p[0][2] * W[6] + W[9],
                               p[0][0] * W[1] + p[0][1] * W[4] + p[0][2] * W[7] + W[10],
                               p[0][0] * W[2] + p[0][1] * W[5] + p[0][2] * W[8] + W[11]) for p in t)
                    R['psp tris'] += 1
                    if degenerate(tuple(p[0] for p in t)) or degenerate(w): R['psp degenerate tris'] += 1; continue
                    if pmats[dr['mat']][0x2b3]:    # texture-matrix UVs: the GE ignores TEXSCALE/TEXOFFSET
                        t = tuple((p[0], None if p[1] is None else (p[1][2], p[1][3]), p[2], 1e-6) for p in t)
                    psp[srcmat.get(dr['mat'], -1)].append(dict(w=w, v=t, vt=vt, mat=dr['mat'], at=AT.get(dr['mat']),
                                                                tx=TXA.get(dr['mat'])))
        # match per material bucket
        pending = []
        for mi in set(ps2) | set(psp):
            A = ps2.get(mi, []); B = psp.get(mi, [])
            idx = collections.defaultdict(list)
            cidx = collections.defaultdict(list)
            for a in A: idx[frozenset(a['ids'])].append(a); cidx[frozenset(a['cids'])].append(a)
            geo = lambda x, b: all(any(max(abs(q[i] - p_[i]) for i in range(3)) <= tol_of(p_) for q in x['w']) for p_ in b['w'])
            left = []
            for b in B:
                ids = tuple(snap.find(p) for p in b['w']); cids = tuple(snap2.find(p) for p in b['w'])
                cand = list(idx.get(frozenset(ids), ())) if None not in ids else []
                # + coarse clusters (layered points), geometrically checked; not when every exact candidate is already
                # drawn (then this is a further pass of it), never a dropped helper triangle
                if None not in cids and (not cand or any(not x['used'] for x in cand)):
                    cand += [x for x in cidx.get(frozenset(cids), ()) if x not in cand and not x['clear'] and geo(x, b)]
                a = None
                if cand:   # same three positions: take the candidate with the closest attributes (two-faced planes)
                    best = None
                    for x in cand:
                        if x['used']: continue
                        sc = _attr_dist(x, b, ids)
                        if best is None or sc < best: best = sc; a = x
                if a is None: left.append(b); continue
                a['used'] = True; a['draws'] = [b]; R['matched tris'] += 1
                _compare(a, b, ids, R, ex, mats[mi], name, ii)
            # position match without the snap ids: a PS2 point a little over the 2e-5 merge distance from another one
            # gets its own id, which the PSP point (quantised) does not snap to (kamino_c: two UV layers)
            if left:
                cen = collections.defaultdict(list)
                for x in A:
                    if not x['used']: cen[tuple(int(math.floor(sum(p_[i] for p_ in x['w']) / 3 / CELL)) for i in range(3))].append(x)
                still = []
                for b in left:
                    cb = [sum(p_[i] for p_ in b['w']) / 3 for i in range(3)]; c0 = [int(math.floor(q / CELL)) for q in cb]
                    best = None
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            for dz in (-1, 0, 1):
                                for x in cen.get((c0[0] + dx, c0[1] + dy, c0[2] + dz), ()):
                                    if x['used']: continue
                                    if all(any(max(abs(q[i] - p_[i]) for i in range(3)) <= tol_of(p_) for q in x['w']) for p_ in b['w']):
                                        ids_ = tuple(x['ids'][min(range(3), key=lambda j: max(abs(x['w'][j][i] - p_[i]) for i in range(3)))] for p_ in b['w'])
                                        sc = _attr_dist(x, b, ids_)
                                        if best is None or sc < best[0]: best = (sc, x, ids_)
                    if best:
                        a = best[1]; a['used'] = True; a['draws'] = [b]; R['matched tris'] += 1
                        _compare(a, b, best[2], R, ex, mats[mi], name, ii)
                    else: still.append(b)
                left = still
            # the same PS2 triangle drawn again (ms00 two-pass alpha test: second material copy)
            still = []
            for b in left:
                cids = tuple(snap2.find(p) for p in b['w'])
                ids = tuple(snap.find(p) for p in b['w'])
                hit = [x for x in idx.get(frozenset(ids), ()) if x['used']] if None not in ids else []
                if not hit and None not in cids: hit = [x for x in cidx.get(frozenset(cids), ()) if x['used'] and geo(x, b)]
                if hit:
                    a = min(hit, key=lambda x: sum(y['mat'] == b['mat'] for y in x.get('draws') or ())); a.setdefault('draws', []).append(b)
                    if any(x['mat'] != b['mat'] for x in a['draws'][:-1]): R['deliberate: second draw pass'] += 1
                    else: R['duplicate draws'] += 1; ex('duplicate draws', ii, a['part'], b['mat'])
                else: still.append(b)
            left = still
            rest = [a for a in A if not a['used']]
            # moved: same shape, displaced
            if left:   # (also with no unused PS2 triangle left: further passes of nudged triangles)
                sk = collections.defaultdict(list)
                for a in rest: sk[shape_key(a['w'])[0]].append(a)
                # draws already matched, by rounded world positions: a second pass of a nudged triangle has the
                # same (nudged) positions as its first pass
                posk = _posk
                drawn = {}
                for x in A:
                    for b0 in x.get('draws') or ():
                        drawn.setdefault(posk(b0['w']), x)
                still = []
                for b in left:
                    k_, cb = shape_key(b['w'])
                    x = drawn.get(posk(b['w']))
                    if x is not None:
                        x['draws'].append(b)
                        if any(y['mat'] != b['mat'] for y in x['draws'][:-1]): R['deliberate: second draw pass'] += 1
                        else: R['duplicate draws'] += 1; ex('duplicate draws', ii, x['part'], b['mat'])
                        continue
                    c = [x for x in sk.get(k_, []) if not x['used']]
                    if c:
                        dist = lambda x: math.sqrt(sum((cb[i] - shape_key(x['w'])[1][i]) ** 2 for i in range(3)))
                        a = min(c, key=dist); a['used'] = True; a['draws'] = [b]; dd = dist(a)
                        drawn.setdefault(posk(b['w']), a)
                        mag = max(abs(q) for p_ in a['w'] for q in p_)
                        if dd <= 0.031: R['deliberate: decal nudge (moved <= 3 cm)'] += 1
                        elif dd <= 4e-5 * mag:   # GE matrix words are float24 (15-bit mantissa): <= 2^-16 relative per term
                            R['hardware: GE float24 matrix precision (moved <= 4e-5 x |world pos|)'] += 1
                        elif dd <= 0.0031 * isc:   # 3 mm in OBJECT space, scaled up by the instance matrix
                            R['decal nudge scaled by instance (order_decals, > 3 cm world)'] += 1
                            ex('decal nudge scaled by instance (order_decals, > 3 cm world)', ii, a['part'], round(dd, 4), round(isc, 1))
                        else: R['moved tris'] += 1; ex('moved tris', ii, a['part'], round(dd, 4), round(mag, 1))
                    else: still.append(b)
                left = still
                rest = [a for a in A if not a['used']]
            for a in A:
                if a.get('draws'): _alpha_check(a, R, ex, ii)
            for a in rest:
                if a['clear']: R['deliberate: clear helper parts dropped'] += 1
                elif a['skip']: R['deliberate: scene skip draws'] += 1
                else: R['missing tris'] += 1; ex('missing tris', ii, a['part'], mi, [tuple(round(q, 3) for q in p) for p in a['w']])
            pending.append((mi, left))
        for mi, left in pending:   # after all buckets: the base draws are known
            if left:   # the PS2 0x168 second pass of a triangle of another bucket, drawn in its linked material
                byids = collections.defaultdict(list)
                for A2 in ps2.values():
                    for a in A2:
                        if a['link'] is not None:
                            byids[frozenset(a['ids'])].append(a); byids[('c', frozenset(a['cids']))].append(a)
                            for b0 in a.get('draws') or ():   # the base draw may be decal-nudged: same positions
                                byids[('p', _posk(b0['w']))].append(a)
                still = []
                for b in left:
                    ids = tuple(snap.find(p) for p in b['w'])
                    cids = tuple(snap2.find(p) for p in b['w'])
                    if ((None not in ids and any(a['link'] == mi for a in byids.get(frozenset(ids), ())))
                            or (None not in cids and any(a['link'] == mi and geo(a, b) for a in byids.get(('c', frozenset(cids)), ())))
                            or any(a['link'] == mi for a in byids.get(('p', _posk(b['w'])), ()))):
                        R['deliberate: PS2 0x168 second pass (linked material)'] += 1
                    else: still.append(b)
                left = still
            for b in left:
                # is it some PS2 triangle of another material bucket? -> material changed
                ids = tuple(snap.find(p) for p in b['w'])
                hit = None
                if None not in ids:
                    for m2, A2 in ps2.items():
                        if m2 == mi: continue
                        for a in A2:
                            if not a['used'] and frozenset(a['ids']) == frozenset(ids): hit = a; break
                        if hit: break
                if hit: hit['used'] = True; hit['draws'] = [b]; R['material changed'] += 1; ex('material changed', ii, hit['part'], mi, b['mat'])
                else: R['extra tris'] += 1; ex('extra tris', ii, mi, b['mat'], [tuple(round(q, 3) for q in p) for p in b['w']])
        # dropped instances / parts
        if ps2 and not by_inst.get(ii):
            if any(not a['clear'] and not a['skip'] for A in ps2.values() for a in A):
                R['instances dropped'] += 1; ex('instances dropped', ii, ins['obj'])
        parts_hit = collections.defaultdict(lambda: [0, 0, False])
        for A in ps2.values():
            for a in A:
                s = parts_hit[a['part']]; s[0] += 1; s[1] += a['used']; s[2] = s[2] or a['clear'] or a['skip']
        for pi, (n, u, expl) in parts_hit.items():
            if n and not u and not expl: R['parts dropped'] += 1; ex('parts dropped', ii, pi)
    for k in CLASSES: R.setdefault(k, 0)
    return R, EX


def _alpha_check(a, R, ex, ii):
    """what the engine's alpha test(s) leave of a PS2 triangle over all its PSP draws. Fragment alpha = vertex alpha x
    texel alpha (PSP scale 0..255, texel alphas of the PS2 texture, 255 if untextured). A fragment the PS2 shows
    (alpha > 4/255, PS2 GS test passes or AFAIL FB_ONLY/RGB_ONLY) must pass the test of at least one PSP draw."""
    tests = [b['at'] for b in a['draws']]
    if any(t is None for t in tests): return
    al = [255 if p[2] is None else p[2][3] for p in a['draws'][0]['v']]
    p2 = a.get('p2')     # PS2 GS test: a fragment the PS2 itself drops (test fails, AFAIL KEEP/ZB_ONLY) is no loss
    ps2vis = lambda x: (p2 is None or p2[3] in ('FB_ONLY', 'RGB_ONLY')
                        or ms00._passes(p2[1], 128 if x >= 255 else (x + 1) // 2, p2[2]))
    ok = lambda x: x <= 4 or not ps2vis(x) or any(passes(t, x) for t in tests)
    tx = a['draws'][0].get('tx') or {255}
    frag = [[x * t // 255 for t in tx] for x in al]          # per vertex: its fragment alphas
    bad = [[not ok(f) for f in fs] for fs in frag]
    vis = [[f > 4 and ps2vis(f) for f in fs] for fs in frag]
    nvis = sum(map(sum, vis)); nbad = sum(map(sum, bad))
    if not nbad: return
    if nbad == nvis:
        R['alpha test: tri discarded'] += 1; ex('alpha test: tri discarded', ii, a['part'], tests, p2, al, sorted(tx)[:8])
    elif all(any(b) for b in bad):
        R['alpha test: texels discarded'] += 1; ex('alpha test: texels discarded', ii, a['part'], tests, p2, al, sorted(tx)[:8])
    else:
        R['alpha test: tri partly discarded'] += 1; ex('alpha test: tri partly discarded', ii, a['part'], tests, p2, al, sorted(tx)[:8])


def _posk(w):
    return tuple(sorted(tuple(round(float(q), 7) for q in p_) for p_ in w))


def _order(a, b, ids):
    """PS2 vertex index for each PSP vertex: by snapped id, else by nearest position (layered points)"""
    pos = {i: k for k, i in enumerate(a['ids'])}
    order = [pos.get(i) for i in ids]
    if None in order or len(set(order)) != 3:
        d2 = lambda p, q: sum((p[i] - q[i]) ** 2 for i in range(3))
        import itertools
        order = list(min(itertools.permutations(range(3)), key=lambda pm: sum(d2(a['w'][pm[k]], b['w'][k]) for k in range(3))))
    return order


def _attr_dist(a, b, ids):
    order = _order(a, b, ids)
    s = 0.0
    for kb, ka in enumerate(order):
        va = a['v'][ka]; vb = b['v'][kb]
        if vb[1] is not None: s += abs(vb[1][0] - va[3]) + abs(vb[1][1] - va[4])
        if vb[2] is not None: s += sum(abs(x - y) for x, y in zip(vb[2], expected_psp_colour(va[5]))) / 255.0
    na = normal(a['w']); nb = normal(b['w'])
    if na[0] * nb[0] + na[1] * nb[1] + na[2] * nb[2] < 0: s += 1e-3
    return s


def _compare(a, b, ids, R, ex, mat, name, ii):
    # vertex correspondence by snapped position id
    order = _order(a, b, ids)
    na = normal(a['w']); nb = normal(b['w'])
    if na[0] * nb[0] + na[1] * nb[1] + na[2] * nb[2] < 0: R['winding flips'] += 1
    uvbad = colbad = abad = False; lit = False; glass = False; opaque = False
    for kb, ka in enumerate(order):
        va = a['v'][ka]; vb = b['v'][kb]
        if vb[1] is not None:
            q = vb[3] * 1.5 + 2e-5
            if abs(vb[1][0] - va[3]) > q or abs(vb[1][1] - va[4]) > q: uvbad = True
        e = expected_psp_colour(va[5])
        if vb[2] is None: lit = True; continue
        if vb[2][:3] != e[:3]: colbad = True
        if vb[2][3] != e[3]:
            if vb[2][3] == 255 and e[3] < 255: opaque = True
            else: abad = True
    if uvbad: R['uv changed'] += 1; ex('uv changed', ii, a['part'], [v[3:5] for v in a['v']], [v[1] for v in b['v']])
    if lit:
        R['deliberate: engine-lit (colour -> material lighting)'] += 1
        return
    if colbad and mat.get('blend') == 2 and all(max(v[5][:3]) < 0x20 for v in a['v']):
        R['deliberate: glass colour'] += 1; glass = True
    elif colbad and mat.get('blend') == 4 and all(v[2] is not None and v[2][:3] == (255, 255, 255) for v in b['v']):
        R['deliberate: PS2 blend 4 (Cd*As+Cd, source RGB unused) -> white RGB + TFX ADD'] += 1
    elif colbad:
        R['colour changed'] += 1; ex('colour changed', ii, a['part'], [v[5] for v in a['v']], [v[2] for v in b['v']])
    if opaque and not abad:
        R['deliberate: alpha forced opaque (GEN_OPAQUE_A)'] += 1
    elif abad and not glass:
        R['alpha changed'] += 1; ex('alpha changed', ii, a['part'], [v[5][3] for v in a['v']], [v[2][3] for v in b['v']])


# ------------------------------------------------------------------ driver
def build(gsc, out):
    import gen_disp
    with contextlib.redirect_stdout(io.StringIO()):
        os.environ['GEN_DEPTH_LAYERS'] = '0'     # without the depth lifts, which draw some surfaces in pieces or twice: build/test/check_lifts_212.py looks at those
        gen_disp.build_scene(gsc, TEMPLATE, out)
    return list(getattr(gen_disp.gen, 'clones', []) or [])


def job(args):
    gsc, outdir, pscdir = args
    nm = os.path.splitext(os.path.relpath(gsc, SRC))[0].replace(os.sep, '__').replace('/', '__')   # unique (two ep1_failedneg_intro1)
    psc = os.path.join(pscdir or outdir, nm + '.psc')
    t0 = time.time()
    try:
        cl = build(gsc, psc) if not pscdir else None
        t1 = time.time()
        R, EX = audit(gsc, psc, clones=cl)
        return nm, dict(R), {k: [repr(x) for x in v] for k, v in EX.items()}, round(t1 - t0, 1), round(time.time() - t1, 1), None
    except Exception as e:
        import traceback
        return nm, None, None, 0, 0, traceback.format_exc()


UNEXPLAINED = ['sprites missing', 'sprites extra', 'sprite mesh mismatch', 'duplicate draws', 'alpha test: tri discarded', 'alpha test: tri partly discarded', 'alpha test: texels discarded',
               'missing tris', 'extra tris', 'moved tris', 'decal nudge scaled by instance (order_decals, > 3 cm world)', 'uv changed', 'colour changed', 'alpha changed',
               'material changed', 'material block mismatch', 'instances dropped', 'parts dropped',
               'ps2 undecoded batches', 'ps2 verts outside obj bounds', 'ps2 object count mismatch']


def main():
    a = sys.argv[1:]
    opt = lambda k, dflt=None: a[a.index(k) + 1] if k in a else dflt
    outdir = os.path.abspath(opt('--out', os.path.join(os.environ.get('TEMP', '.'), 'lsw1_audit')))
    if os.path.normcase(os.path.abspath(outdir)).startswith(os.path.normcase(os.path.join(ROOT, 'work', 'lsw1_levels', 'build'))):
        raise SystemExit('refusing to write into work\\lsw1_levels\\build')
    os.makedirs(outdir, exist_ok=True)
    only = set(opt('--only', '').lower().split(',')) - {''}
    jobs = min(2, int(opt('--jobs', '2')))
    pscdir = opt('--psc-dir')
    files = sorted(glob.glob(os.path.join(SRC, '**', '*.gsc'), recursive=True))
    if only: files = [f for f in files if os.path.splitext(os.path.basename(f))[0].lower() in only]
    files = [f for f in files if '--skip' not in a or os.path.splitext(os.path.basename(f))[0].lower() not in opt('--skip').lower().split(',')]
    work = [(f, outdir, pscdir) for f in files]
    res = []
    if jobs > 1 and len(work) > 1:
        import multiprocessing as mp_
        with mp_.Pool(jobs) as pool:
            for r in pool.imap_unordered(job, work):
                res.append(r); _line(r)
    else:
        for w in work:
            r = job(w); res.append(r); _line(r)
    res.sort(key=lambda r: r[0])
    tot = collections.Counter()
    for nm, R, EX, *_ in res:
        if R: tot.update(R)
    print('\nTOTAL over %d scenes' % len(res))
    for k in CLASSES: print('  %-55s %d' % (k, tot[k]))
    print('  unexplained total: %d' % sum(tot[k] for k in UNEXPLAINED))
    json.dump([dict(scene=nm, counts=R, examples=EX, t_build=tb, t_audit=ta, error=err) for nm, R, EX, tb, ta, err in res],
              open(os.path.join(outdir, 'audit.json'), 'w'), indent=1)
    print('details:', os.path.join(outdir, 'audit.json'))


def _line(r):
    nm, R, EX, tb, ta, err = r
    if err: print('%-50s ERROR %s' % (nm, err.strip().splitlines()[-1])); return
    un = {k: R[k] for k in UNEXPLAINED if R.get(k)}
    print('%-50s ps2 %7d psp %7d matched %7d  %s  (build %.0fs audit %.0fs)' % (
        nm, R['ps2 tris'], R['psp tris'], R['matched tris'], ' '.join('%s=%d' % kv for kv in un.items()) or 'clean', tb, ta), flush=True)


if __name__ == '__main__':
    main()

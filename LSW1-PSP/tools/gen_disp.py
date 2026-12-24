"""Generate a PSP DISP chunk (+ matching MS00) from PS2 scene data (OBJ0 + INST + MS00).

Layout follows the engine loader (BOOT.BIN 0x30970) and the observed LSW2 files; see PORT_NOTES.md.
All pointers are relative to their own field (0 = null). Positions are written as s16 normalized per
object bounding box (VTYPE 0x116) and the per-instance matrix list re-applies centre/half-extent.

Specials (+0x6c/+0x70) are written empty for now (static geometry only).
"""
import struct, math, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import geom, emit, ms00, fastlib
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


def f24r(x):
    """GE 24-bit float (float bits >> 8) rounded to nearest instead of truncated: the instance matrix is uploaded with
    0x3b commands, whose 15-bit mantissa truncation moved far-out instances by up to a whole step toward zero
    (3 cm at 1024-2048 m: factory_intro2, temple_intro, kamino_outro2, podrace_arrival1 cut-scene sets)."""
    b = struct.unpack('<I', struct.pack('<f', x))[0]
    return min(b + 0x80, (b | 0xff) if (b >> 23) & 0xff == 0xfe else b + 0x80) >> 8


# ---------------------------------------------------------------- SPRITES (LSW1 VU 772/774 billboards)
SPRITE_MAGIC = 0x42423149          # 'I1BB' little endian: descriptor at matrix block +0xc0 (l1sprites.c)
SPRITE_VTYPE = 0x19e               # s16 uv, 8888 colour, float position (20 bytes, position at +8)


def sprite_r(m, c):
    """VU1 resident entry 8 (SLUS_210.83 resident microcode 585-618): vf30_i = row_i(m) . (c.x, 0, c.z), r = vf30 / |vf30|
    (m = instance matrix rows, c = VU mem 22 = (cos yaw, sx, -sin yaw, sy) from FUN_00163f58)"""
    v = [m[i * 4] * c[0] + m[i * 4 + 2] * c[2] for i in range(3)]
    n = math.sqrt(sum(q * q for q in v)) or 1.0
    return [q / n for q in v]


def sprite774_corners(P, w, h, r, first, w_first):
    """VU 774 (prelit program 0x312d40, 1071-1142): the 4 strip corners (ST 00, 10, 01, 11) of one sprite, object space.
    The first sprite of a VU call offsets with r (xyz); later ones with r.xz only, and their lower corners keep the
    first sprite's r.y*w (vf10.y is never rewritten in the loop)."""
    rx, ry, rz = r[0] * w, r[1] * w, r[2] * w
    if first:
        return [(P[0] - rx, P[1] - ry + h, P[2] - rz), (P[0] + rx, P[1] + ry + h, P[2] + rz),
                (P[0] - rx, P[1] - ry - h, P[2] - rz), (P[0] + rx, P[1] + ry - h, P[2] + rz)]
    dy = r[1] * w_first
    return [(P[0] - rx, P[1] + h, P[2] - rz), (P[0] + rx, P[1] + h, P[2] + rz),
            (P[0] - rx, P[1] - dy - h, P[2] - rz), (P[0] + rx, P[1] + dy - h, P[2] + rz)]


# VU 772 (prelit program 0x312d40, entry 772 -> 971..1070): GS SPRITE, corners = (clip position +- size.xy * (mem22.y,
# mem22.w) * vf12.x) / w.  mem22.y = W16 * 0.75 / (fov * 10240), mem22.w = H16 * 0.75 / (fov * 3584) (FUN_00163f58; W16 =
# 640 * 16, H16 = 224 * 16: both 0.75 / fov), vf12.x = sqrt(sum of the instance 3x3 squares / 3) (resident entry 8).
# The viewport scales are (W16 + 32) / 2 = 5136 and (H16 + 32) / 2 = 1808 GS units (FUN_00166f38), the projection is
# (aspect * cot(fov / 2), cot(fov / 2)) with aspect 0.75 (FUN_0011b400, camera +0x44), so the sprite is exactly a quad in
# the camera plane through its centre with the world half sizes size.x * S * KX, size.y * S * KY along camera right / up:
S772_VX, S772_VY, S772_ASPECT, S772_FOV0 = 5136.0, 1808.0, 0.75, 0.75


def sprite772_k(fov):
    """world half size per unit of (size * S): (KX, KY) for a camera fov (radians)"""
    cot = 1.0 / math.tan(fov / 2)
    return (0.75 / fov) / (S772_VX * S772_ASPECT * cot), (0.75 / fov) / (S772_VY * cot)


def _inv3(m):
    a = [[m[r * 4 + c] for c in range(3)] for r in range(3)]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if det == 0.0: return None
    return [[(a[(c + 1) % 3][(r + 1) % 3] * a[(c + 2) % 3][(r + 2) % 3]
              - a[(c + 1) % 3][(r + 2) % 3] * a[(c + 2) % 3][(r + 1) % 3]) / det for c in range(3)] for r in range(3)]


def sprite772_axes(m, R=(1.0, 0.0, 0.0), U=(0.0, 1.0, 0.0), fov=S772_FOV0):
    """object-space offsets (a, b) per unit of size.x / size.y for camera right R and up U (world): the hook
    (l1sprites.c l1s_fill772) recomputes them every frame; the file holds the ones of an identity camera."""
    mi = _inv3(m)
    if mi is None: return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    S = math.sqrt(sum(m[r * 4 + c] ** 2 for r in range(3) for c in range(3)) / 3.0)
    kx, ky = sprite772_k(fov)
    a = tuple(S * kx * sum(R[i] * mi[i][j] for i in range(3)) for j in range(3))
    b = tuple(S * ky * sum(U[i] * mi[i][j] for i in range(3)) for j in range(3))
    return a, b


def sprite772_corners(P, sx, sy, a, b):
    """corners ST 00 10 01 11: the VU writes ST (0,0) at centre + size (GS x right, y down) and (1,1) at centre - size"""
    return [tuple(P[i] + sx * a[i] - sy * b[i] for i in range(3)), tuple(P[i] - sx * a[i] - sy * b[i] for i in range(3)),
            tuple(P[i] + sx * a[i] + sy * b[i] for i in range(3)), tuple(P[i] - sx * a[i] + sy * b[i] for i in range(3))]


def sprite772_ext(m, recs):
    """object-space radius bound of the 772 quads of one instance for any camera orientation and fov <= 2 rad"""
    mi = _inv3(m)
    if mi is None: return 0.0
    S = math.sqrt(sum(m[r * 4 + c] ** 2 for r in range(3) for c in range(3)) / 3.0)
    kx, ky = sprite772_k(2.0)
    n = math.sqrt(sum(q * q for r in mi for q in r))
    return max(math.hypot(Z[0] * kx, Z[1] * ky) for _, Z, *_ in recs) * S * n


def encode_sprite_mesh(strips, hdr, xf, pre_, post_, rgb1x=False):
    """Billboard mesh (SPRITE_VTYPE) for the per-frame hook (work/lsw1_levels/pending/sprites/l1sprites.c).
    Vertex area: 3 dummy vertices (copies of vertex 0) + buffer A (4 vertices per sprite, ST 00 10 01 11).
    List: native fixed layout (TEXSCALE/OFFSET, VTYPE at +0x14, BASE/VADDR/PRIM at +0x18..+0x20) where the first VADDR
    is the dummy strip, which the load handler zeroes (BOOT 0x34b80: first VADDR not 16-byte aligned, always so after
    the 0x44 header); then one PRIM per sprite WITHOUT a VADDR. In game the vertex address therefore comes from the
    instance's matrix block (the hook ends each double-buffered matrix copy with a jump to BASE/VADDR of buffer A or B),
    or from the hook's BASE/VADDR appended to a 0x33600 matrix list. Read statically (no zeroing), the dummy strip is
    degenerate and the PRIMs continue into buffer A, so the file stays a valid, decodable mesh."""
    import disp
    vsz, F = disp.vlayout(SPRITE_VTYPE)
    allv = [strips[0][0]] * 3 + [v for s_ in strips for v in s_]
    us = [v[3] for v in allv]; vs_ = [v[4] for v in allv]
    u0, u1, v0, v1 = min(us), max(us), min(vs_), max(vs_); su = (u1 - u0) or 1.0; sv = (v1 - v0) or 1.0
    blk = bytearray(hdr); va0 = len(blk)
    for (x, y, z, u, v, c) in (q[:6] for q in allv):
        rec = bytearray(vsz)
        struct.pack_into('<hh', rec, F['uv'][0], int(round((u - u0) / su * 32767)), int(round((v - v0) / sv * 32767)))
        r_, g_, b_, a_ = [min(255, q * 2) for q in c]
        if rgb1x: r_, g_, b_ = c[:3]                       # OVERBRIGHT: the PS2 colour, doubled by the GE (TFUNC x2)
        struct.pack_into('<I', rec, F['c'][0], r_ | g_ << 8 | b_ << 16 | a_ << 24)
        struct.pack_into('<fff', rec, F['p'][0], *xf(x, y, z))
        blk += rec
    blk += bytes((-len(blk)) % 4)
    origin = len(blk)
    pre = ([] if os.environ.get('GEN_CULL', '0') == '1' else [0x1d000000]) + list(pre_)
    post = ([] if os.environ.get('GEN_CULL', '0') == '1' else [0x1d000001]) + list(post_)
    L = [0x48 << 24 | emit.f24(su), 0x49 << 24 | emit.f24(sv), 0x4a << 24 | emit.f24(u0), 0x4b << 24 | emit.f24(v0),
         0x12000000 | SPRITE_VTYPE, 0x10ff0000, 0x01000000 | ((va0 - origin) & 0xffffff), 0x04040003] + pre
    L += [0x04040000 | len(s_) for s_ in strips] + post + [0x0b000000]
    blk += struct.pack('<I', origin) + struct.pack('<%dI' % len(L), *L)
    return bytes(blk), origin, va0 + 3 * vsz


def sprite_parts(objs, insts, mats, parts, obj_parts, norm):
    """One billboard mesh per (instance, object part with VU 772/774 sprite batches), drawn by that instance only
    (the per-frame hook rewrites its corner positions, so instances cannot share it). Static instances stay static: BOOT
    0x13bc8 lists every visible static instance (t48 bit 0) for FUN_00033104, whose jal 0x3f590 the hook wraps; dynamic
    ones (LSW1 INST flag 0x20) are drawn through 0x33600, whose call sites the hook also wraps.
    VU 772 (screen-aligned GS sprites: 131 in 9 scenes) are quads in the camera plane (sprite772_axes), re-aimed every
    frame by the hook (l1s_fill772); GEN_SPRITES_772=0 leaves them out as before."""
    byobj = {}
    for ii, ins in enumerate(insts): byobj.setdefault(ins['obj'], []).append(ii)
    n = 0; used = set()
    for k, ob in enumerate(objs):
        if k not in byobj: continue
        for p in ob['parts']:
            bts = [bt for bt in p['batches'] if bt.get('sprites')]
            if not bts: continue
            mi = p['material'] if p['material'] < len(mats) else 0
            M = mats[mi]
            if M.get('never') and os.environ.get('GEN_KEEP_CLEAR') != '1': continue
            recs = []
            for bt in bts:
                w0 = bt['sprites'][0][1][0]
                for j, (P, Z, col) in enumerate(bt['sprites']):
                    recs.append((tuple(P), tuple(Z), j == 0, w0, tuple(col), bt['prog']))
            for prog in sorted({r_[5] for r_ in recs}):
                if prog == 772 and os.environ.get('GEN_SPRITES_772', '1') != '1': continue
                rr = [r_ for r_ in recs if r_[5] == prog]
                if (M['blend'] == 1 and M['tex'] < 0 and all(r_[4][3] == 0 for r_ in rr)): continue   # clear helper
                for ii0 in byobj[k]:
                    m = insts[ii0]['m']; ii = ii0
                    # one billboard mesh per static matrix block: the block's double-buffered copies end in a jump to
                    # BASE/VADDR of that mesh's buffer A or B (l1sprites.c), so a further sprite part of a static
                    # instance gets its own instance: a copy appended to INST, drawing only that part (33 instances,
                    # podrace crowds and cruiser_g; dynamic ones get their VADDR per draw from the 0x33600 hook)
                    if not insts[ii0]['flags'] & 0x20 and ii0 in used:
                        ii = len(insts); insts.append(dict(insts[ii0], spr_clone=ii0))
                    used.add(ii0)
                    cen, half = norm[k]
                    if FLOATPOS: sc, cen = [1.0, 1.0, 1.0], [0.0, 0.0, 0.0]
                    else: sc = [h_ * 32768.0 / NORM for h_ in half]
                    r = sprite_r(m, (1.0, 0.0, 0.0, 0.0))
                    a772, b772 = sprite772_axes(m) if prog == 772 else (None, None)
                    strips = []
                    for P, Z, first, w0, col, _ in rr:
                        if prog == 774: cs = sprite774_corners(P, Z[0], Z[1], r, first, w0)
                        else: cs = sprite772_corners(P, Z[0], Z[1], a772, b772)   # identity camera; hook: every frame
                        strips.append([c_ + (u_, v_, col) for c_, (u_, v_) in zip(cs, ((0, 0), (1, 0), (0, 1), (1, 1)))])
                    ext = max(abs(Z[0]) + abs(Z[1]) for _, Z, *_ in rr) if prog == 774 else sprite772_ext(m, rr)
                    pts = [P for P, *_ in rr]
                    bc = [(min(q[i] for q in pts) + max(q[i] for q in pts)) / 2 for i in range(3)]
                    bh = [(max(q[i] for q in pts) - min(q[i] for q in pts)) / 2 + ext for i in range(3)]
                    hdr = bytearray(0x44)
                    struct.pack_into('<f', hdr, 0x0c, math.sqrt(sum(h_ * h_ for h_ in bh)))
                    struct.pack_into('<3f', hdr, 0x24, *bc); struct.pack_into('<3f', hdr, 0x30, *bh)
                    xf = lambda x, y, z, c=cen, s_=sc: ((x - c[0]) / s_[0], (y - c[1]) / s_[1], (z - c[2]) / s_[2])
                    pre_, post_ = matfix_blend_cmds(M, SPRITE_VTYPE)
                    # sprite colours above 0x80 (cruiser_c): as OVERBRIGHT meshes, PS2 colour + TFUNC colour doubling
                    ob = (OVERBRIGHT and M['tex'] >= 0 and M.get('blend') != 4 and not any((w >> 24) == 0xc9 for w in pre_)
                          and any(max(r_[4][:3]) > 0x80 for r_ in rr))
                    if ob: pre_ = [0xc9010100] + list(pre_); post_ = list(post_) + [0xc9000100]
                    blk, org, va = encode_sprite_mesh(strips, bytes(hdr), xf, pre_, post_, rgb1x=ob)
                    vb = blk[va:va + 80 * len(rr)]
                    parts.append(dict(obj=k, mat=mi, strips=strips, block=(blk, org), only_inst=ii,
                                      sprite=dict(prog=prog, recs=[(P, Z, first) for P, Z, first, *_ in rr],
                                                  va=org - va, vbuf=vb, cen=list(cen), inv=[1.0 / q for q in sc])))
                    obj_parts[k].append(len(parts) - 1)
                    n += 1
    if n: print('  sprites: %d billboard meshes' % n)


def ge_rec(buf, rtype, cmd, target_label=None):
    """8-byte master-list record; target filled later via special fixup list"""
    at = buf.here()
    buf.b += bytes([rtype, 0, 0, 0 if cmd != 0x10 else 0x10, 0, 0, 0, cmd])
    # first word for BASE+JUMP/CALL style records carries GE BASE cmd byte at [3]
    return at


# Backdrop pieces that start hidden and that the level's intro cut shows for good: LSW1's cut start 0x178268 / per-frame
# 0x1781cc show them by the cut's object flags (0x114e50) and nothing hides them again (0x178340 does not), so they stay
# shown for the whole level. Dogfight_A: the quarter of the planet / cloud / star dome that layers 15-18 leave open
# (ep3_battleovercoruscant_intro objects; the death cut looked into it: #131). Drawn static and shown, special hidden.
SHOWN_BY_INTRO = {'dogfight_a.gsc': {b'star_bit', b'planet_bit', b'cloud_bit', b'hue_bit'}}
BACKDROP_EDGE = 500.0      # world units: Dogfight_A's planet / cloud layers have 1886-4026; level geometry stays far below


def _cut_names(src_path, _cache={}):
    """lowercased words of the LSW1 cut files (cut/*.cut beside levels/) that play in this scene: a special named there
    is moved by a cutscene. A cut plays in the scene its name carries: ep3_cruiser_outro1 in cruiser_outro1, the death
    cut ep3_dogfight_die in dogfight_a (the stem without its _a.._z area letter)."""
    if not src_path: return None
    import re
    p = src_path.replace(chr(92), '/'); k = p.lower().rfind('/levels/')
    if k < 0: return None
    root = os.path.join(p[:k], 'cut')
    if not os.path.isdir(root): return None          # cuts unknown: convert nothing
    stem = os.path.basename(p).lower()[:-4]
    stem = re.sub(r'_[a-z]$', '', stem)
    key = (root, stem)
    if key not in _cache:
        words = set()
        for f in os.listdir(root):
            if f.lower().endswith('.cut') and stem in f.lower():
                words.update(w.lower() for w in re.findall(rb'[A-Za-z0-9_]{3,}', open(os.path.join(root, f), 'rb').read()))
        _cache[key] = words
    return _cache[key]


def gen(gsc_bytes, name='generated', scene=None, keep_names=(), src_path=None):
    gen.clones = []; gen.light_pairs = []; gen.anims = {}
    gen.direct = scene is not None               # a ready scene (ghg2phg's character models): no depth_layers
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
        # environment-mapped materials need vertex normals (MATFIX 2026-12-08): the PSP maps the texture from the normals
        # only for 0x2c9 (PS2 0x1c5) 0x81/0x83 (BOOT 0x37eec, TMAP 0xc0000201). PS2 0x1af is UV animation, not env mapping
        # (the first guess, which left the hub's lock discs black). On by default; GEN_ENV_NORMALS=0 turns it off.
        env = g[0x1c5] in (0x81, 0x83) and os.environ.get('GEN_ENV_NORMALS', '1') == '1'
        mats.append(dict(tex=tex, group=grp, shadow=shadow, glass=glass, env=env, sp=g[0x1c5], col=struct.unpack_from('<3f', g, 0x180),
                         blend=g[0x16c] & 0xf,
                         # MATFIX: texture-matrix UVs (0x1af != 0, BOOT 0x37f2c) and GS alpha test NEVER/KEEP
                         uvmtx=g[0x1af] != 0,
                         never=g[0x16c] & 0xf != 0 and (g[0x16e] >> 4) & 7 == 0 and g[0x170] & 3 in (0, 2)))

    # flatten parts -> global draw-able "mesh" index
    parts = []  # (obj index, part index, material, strips)
    obj_parts = []
    for k, ob in enumerate(objs):
        lst = []
        for p in ob['parts']:
            st = emit.ps2_strips(p, normals=True)   # MATFIX: vertices carry the PS2 data normal (7th) when present
            if os.environ.get('GEN_TRIVIAL') and st:
                v = st[0][0]; st = [[v, (v[0] + 0.01,) + v[1:], (v[0], v[1] + 0.01) + v[2:]]]
            mi = p['material'] if p['material'] < nmat else 0
            if mats[mi]['shadow'] and os.environ.get('GEN_SHADOW', 'alpha') == 'drop': st = []
            # Untextured alpha-blended parts whose vertices all have alpha 0 draw nothing on PS2: LSW1's collision
            # and helper blocks (terr_cube, pick_col*, *_col, dummy*, terrnull*...). Converted they drew as solid
            # silver cubes. 442 parts in 56 scenes; textured ones (15) are kept in case their alpha changes at runtime.
            if (mats[mi]['blend'] == 1 and mats[mi]['tex'] < 0 and st and os.environ.get('GEN_KEEP_CLEAR') != '1'
                    and all(v[5][3] == 0 for s in st for v in s)): st = []   # MATFIX: v[5] (a normal may follow)
            # MATFIX: GS alpha test NEVER with AFAIL KEEP (LSW1's helper-block material 0x40001) draws nothing on PS2
            if mats[mi].get('never') and st and os.environ.get('GEN_KEEP_CLEAR') != '1': st = []
            lst.append(len(parts)); parts.append(dict(obj=k, mat=mi, strips=st))
        obj_parts.append(lst)

    mode = os.environ.get('GEN_DECAL_MODE', 'order')   # 'lift' = old behaviour (floating table-top squares)
    if os.environ.get('GEN_DECAL_PUSH', '1') != '1':
        pass
    elif mode == 'lift':      # old behaviour: lift every decal to DECAL_GAP (visible floating plates, e.g. diner tables)
        n = sum(push_decals([parts[pi] for pi in lst]) for lst in obj_parts)
        if n: print('  decals pushed off their surfaces: %d parts' % n)
    else:
        # decal thresholds are world sizes: per object, the smallest / largest scale its instances draw it at
        osc = {}
        for ins in insts:
            m_ = ins['m']; sc = max((m_[r * 4] ** 2 + m_[r * 4 + 1] ** 2 + m_[r * 4 + 2] ** 2) ** .5 for r in range(3))
            lo, hi = osc.get(ins['obj'], (sc, sc)); osc[ins['obj']] = (min(lo, sc), max(hi, sc))
        order_decals(parts, obj_parts, mats, osc)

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

    # The "parallax" special is the sky: both engines draw it centred on the camera. LSW1 builds it 0.1 units across,
    # inside the PSP's near-clip plane (podrace nearclip 0.121), so the GE clipped it into a wall over the view. LSW2
    # builds its parallax skies 10 units across; a camera-centred mesh looks the same at any scale, so it is scaled
    # x100 here to the LSW2 size (its own object only: the scale is applied once per object).
    if 'SPEC' in c and 'NTBL' in c:
        np0 = c['NTBL'][0]; sp0 = c['SPEC'][0]
        for i in range(struct.unpack_from('<I', gsc_bytes, sp0 + 8)[0]):
            r = sp0 + 16 + i * 80; no = struct.unpack_from('<I', gsc_bytes, r + 68)[0]
            if gsc_bytes[np0 + 0xc + no:gsc_bytes.index(b'\x00', np0 + 0xc + no)].lower() != b'parallax': continue
            ii = struct.unpack_from('<I', gsc_bytes, r + 64)[0]
            if ii >= len(insts): continue
            k = insts[ii]['obj']
            if any(q['obj'] == k for j, q in enumerate(insts) if j != ii): continue
            pts = [v for pi in obj_parts[k] for s in parts[pi]['strips'] for v in s]
            if not pts or max(abs(v[a]) for v in pts for a in range(3)) >= 1.0: continue
            for pi in obj_parts[k]:
                parts[pi]['strips'] = [[type(v)((v[0] * 100.0, v[1] * 100.0, v[2] * 100.0) + tuple(v[3:])) for v in s]
                                       for s in parts[pi]['strips']]

    # podrace floors: split large triangles near the race track (refine.py: the GE drops near-plane crossers)
    gen.refine = None; gen.ter = b''
    if src_path:
        import refine
        ter = os.path.splitext(src_path)[0] + '.ter'          # where one can walk (coverpatch: what a camera can see)
        if os.path.exists(ter): gen.ter = open(ter, 'rb').read()
        gen.refine = refine.refine_scene(src_path, insts, parts, obj_parts)
        if gen.refine: print('  refine: %d -> %d triangles (%d edge splits%s)' % (gen.refine['tris_before'], gen.refine['tris_after'], gen.refine['edges'], ', over budget: left as is (+%d triangles)' % gen.refine['skipped'] if gen.refine.get('skipped') else ''))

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
        if 'IABL' in c and 'ALIB' in c:              # {instance: (IABL record, its anim)} of what the engine animates
            import alib, animpose
            lib = gsc_bytes[c['ALIB'][0]:sum(c['ALIB'])]; bl = alib.blocks(lib); ia = c['IABL'][0]; nodes = {}
            nrec = struct.unpack_from('<I', gsc_bytes, ia + 8)[0]
            for k, i in enumerate([i for i, ins in enumerate(insts) if ins['anim']][:nrec]):
                n = struct.unpack_from('<H', gsc_bytes, ia + 16 + 96 * k + 0x5c)[0]
                if i not in bound or n not in bl: continue
                if n not in nodes: nodes[n] = animpose.anim_nodes(lib[slice(*bl[n])])
                if nodes[n]: gen.anims[i] = (k, nodes[n])
    # Space / sky backdrops built as specials (#131, Battle over Coruscant: the planet and cloud layers, triangle edges
    # 1886-4026 units, flags 0x2d): the special draw loop (BOOT 0x14350 -> 0x137e4 -> 0x33600) never calls the engine's
    # guard-band clipper (0x3ed4c, static pass 0x13bc8 only), and the PSP GE drops a triangle that crosses the near plane
    # whole (refine.py), so the layers under the camera left black holes; the PS2 VU clipped them. A shown special with
    # backdrop-sized triangles (an edge over BACKDROP_EDGE) that nothing animates or binds is drawn as a static instance
    # instead (clip bit, t48 = 7), and its special record starts hidden so it is not drawn twice. Left alone: the
    # camera-centred sky ("parallax"), and specials a cutscene playing in the scene moves by name (LSW1 cut/*.cut: the
    # planets of the intros, Cruiser outro 1's copy of this backdrop).
    gen.static_backdrops = []
    if specs and 'NTBL' in c and os.environ.get('GEN_BACKDROP_STATIC', '1') == '1':
        import re
        np0 = c['NTBL'][0]
        for spc in specs:
            ii, no = spc['tail'][0], spc['tail'][1]
            if ii >= len(insts) or spc.get('bind'): continue
            ins = insts[ii]
            nm = gsc_bytes[np0 + 0xc + no:gsc_bytes.index(b'\x00', np0 + 0xc + no)].lower()
            dome = nm in SHOWN_BY_INTRO.get(name.lower(), ())
            if dome and ins['flags'] & 0x20 and not ins.get('anim'):
                ins['flags'] = (ins['flags'] & ~0x20) | 1; spc['static'] = True
                # the PSP cut player binds cut objects to specials by exact name (0x4a568 -> 0x15808 / 0x532c) and shows
                # them (0x4b84c, 0x45cd0): its name becomes the empty string that ends it in NTBL, so the intro binds
                # nothing and no second, unclipped copy is drawn (an unbound cut object is skipped: 0x4485c is a stub)
                spc['name_off'] = no + len(nm)
                gen.static_backdrops.append((ii, nm.decode('latin-1'), 'shown by the intro')); continue
            if not ins['flags'] & 0x20 or not ins['flags'] & 1 or ins.get('anim'): continue
            cw = _cut_names(src_path)
            if cw is None: break
            # a cut names a special without its numbering too (ep2_droidfactory_intro2 "planet" = factory_intro2 "planet1")
            if nm in keep_names or nm.startswith(b'door') or nm == b'parallax' or nm in cw or re.sub(rb'\d+$', b'', nm) in cw: continue
            m = ins['m']; sc = max(math.sqrt(sum(m[4 * r + k] ** 2 for k in range(3))) for r in range(3))
            edge = 0.0
            for pi in obj_parts[ins['obj']]:
                for st in parts[pi]['strips']:
                    for j in range(1, len(st)):
                        edge = max(edge, math.dist(st[j - 1][:3], st[j][:3]))
                        if j >= 2: edge = max(edge, math.dist(st[j - 2][:3], st[j][:3]))
            if edge * sc <= BACKDROP_EDGE: continue
            ins['flags'] &= ~0x20; spc['static'] = True
            gen.static_backdrops.append((ii, nm.decode('latin-1'), round(edge * sc)))
        if gen.static_backdrops: print('  backdrops drawn static (clipped): ' + ', '.join('%d %s (%s)' % (i, n, ('edge %d' % e) if isinstance(e, int) else e) for i, n, e in gen.static_backdrops))
    gen.light_pairs = light_partners(src_path, gsc_bytes, c, specs, insts)
    gen.matfix = {}
    if os.environ.get('GEN_MATFIX_PASSES', '1') == '1': matfix_passes(gsc_bytes, c, mats, parts, obj_parts)   # MATFIX
    gen.clones = [(mi, M['src'], M['group']) for mi, M in enumerate(mats) if 'src' in M]
    if os.environ.get('GEN_SPRITES', '1') == '1': sprite_parts(objs, insts, mats, parts, obj_parts, norm)
    return _gen_core(name=name, objs=objs, insts=insts, mats=mats, parts=parts, obj_parts=obj_parts, norm=norm, specs=specs)


DECAL_GAP = float(os.environ.get('GEN_DECAL_GAP', '0.03'))


def _tris(strips):
    import numpy as np
    V = np.array([v[:3] for st in strips for v in st], dtype=float).reshape(-1, 3); ix = []; o = 0
    for st in strips:
        for j in range(o, o + len(st) - 2):
            ix.append((j, j + 1, j + 2) if (j - o) % 2 == 0 else (j, j + 2, j + 1))     # strip parity -> consistent winding
        o += len(st)
    return V[np.array(ix, dtype=int).reshape(-1, 3)] if ix else np.zeros((0, 3, 3))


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
DECAL_ZBIAS = float(os.environ.get('GEN_DECAL_ZBIAS', '16'))      # depth steps (of 65535) a decal is drawn nearer; 0 = off
ZPOS_ENGINE = 32767.0                                             # LSW2's viewport Z position (0x4746fffe, read from RAM)
LIT2X = os.environ.get('GEN_LIT2X', '1') == '1'                     # engine-lit textured meshes: PS2's 2x colour scale (ms00.lit_doubled)
UNTEX_1X = os.environ.get('GEN_UNTEX_1X', '1') != '0'   # untextured prelit colours 1:1 as the PS2 GS shows them (emit.encode_mesh rgb1x)
OVERBRIGHT = os.environ.get('GEN_OVERBRIGHT', '1') != '0'   # textured prelit colours > 0x80: PS2 colour + TFUNC x2 (2x texture brightening)
REFL_ZBIAS = float(os.environ.get('GEN_REFL_ZBIAS', '16'))        # depth steps a floor reflection is drawn farther; 0 = off
XDECAL_GAP = float(os.environ.get('GEN_XDECAL_GAP', '0.004'))     # cross-instance layers: planes this close (world units)
XDECAL_AREA = float(os.environ.get('GEN_XDECAL_AREA', '0.5'))     # ... and only parts up to this area (square units)
GUARD_GAP = float(os.environ.get('GEN_GUARD_GAP', '0.03'))        # front guard reach (world units); 0 = off (#57)

VIEW_CONTACT = os.environ.get('GEN_VIEW_CONTACT', '1') == '1'     # animated parts: a rank only from a contact that can be seen (#150)

MOVE_RANK = os.environ.get('GEN_MOVE_RANK', '1') == '1'           # animated parts: the rank follows the animation (moverank.py)


def floor_mirror(m):
    """LSW1's floor reflections (Dexter's Diner, Negotiations' meeting room) are extra instances of the room's objects
    mirrored in height: row 1 of the matrix points down, rows 0 and 2 stay level."""
    det = m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8])
    return det < 0 and m[5] < 0 and abs(m[4]) < 1e-3 and abs(m[6]) < 1e-3 and abs(m[1]) < 1e-3 and abs(m[9]) < 1e-3


def _tri2_overlap(t, u, eps=0.001):
    """2-D triangles (3 points each) overlap by more than eps (separating axes: every edge normal of both)"""
    for P in (t, u):
        for i in range(3):
            a, b = P[i], P[(i + 1) % 3]
            nx, ny = b[1] - a[1], a[0] - b[0]
            l = math.hypot(nx, ny)
            if l < 1e-12: continue
            nx /= l; ny /= l
            pt = [q[0] * nx + q[1] * ny for q in t]; pu = [q[0] * nx + q[1] * ny for q in u]
            if min(pt) > max(pu) - eps or min(pu) > max(pt) - eps: return False
    return True


def shapes_overlap(e, e2, ax):
    """two plane groups of depth_layers (e[6]: their world triangles) cover a common area in the plane (projected along
    the normal's main axis ax). Only such faces can z-fight; bounding boxes alone also paired a sign's number with the
    status light ring around it (#57)."""
    if fastlib.lib and len(e) > 7 and len(e2) > 7: return bool(fastlib.lib.lsw_shapes_overlap(e[7], e2[7], ax))
    o = [a for a in range(3) if a != ax]
    T = [tuple((v[o[0]], v[o[1]]) for v in t) for t in e[6]]; U = [tuple((v[o[0]], v[o[1]]) for v in t) for t in (e2[6] if isinstance(e2[6], list) else e2[6].tolist())]
    bu = [(min(q[0] for q in u), max(q[0] for q in u), min(q[1] for q in u), max(q[1] for q in u)) for u in U]
    for t in T:
        x0, x1 = min(q[0] for q in t), max(q[0] for q in t); y0, y1 = min(q[1] for q in t), max(q[1] for q in t)
        for u, (a0, a1, b0, b1) in zip(U, bu):
            if a0 >= x1 or x0 >= a1 or b0 >= y1 or y0 >= b1: continue
            if _tri2_overlap(t, u): return True
    return False


class contact_view:
    """Can the contact of a moving part with the surface it lies on be seen (issue #150)? Used by depth_layers for fronts
    that are animated instances: their rank follows them wherever the animation takes them, so it must be worth something
    where they lie. Rays from the common area of the two faces, along the normal and tilted 35 / 65 degrees around it, on
    each side: blocked by the opaque triangles of the two instances themselves (a box on a floor hides its own underside,
    two stacked bricks hide the faces between them) and of the always-drawn opaque scenery (static instances, no 0x20
    flag). A side shows the contact when a ray gets RAY away
    unblocked and the side is one a camera can be on: the side the back surface's winding faces, or one where the freed
    rays meet scenery farther on (LSW1's winding is not reliable). In doubt the contact counts as seen."""
    RAY, FAR = 1.5, 60.0

    def __init__(self, insts, parts, draws, mats):
        import numpy as np
        self.np, self.insts, self.parts = np, insts, parts
        opaque = lambda pi: not mats[parts[pi]['mat']].get('blend') and not mats[parts[pi]['mat']].get('glass')
        self.own = {}; seen = set(); st = []
        for d in draws:
            k = (d['inst'], d['part'])
            if k in seen or parts[k[1]].get('sprite') or not parts[k[1]]['strips'] or not opaque(k[1]): continue
            seen.add(k)
            ins = insts[k[0]]
            if ins.get('anim') or ins['flags'] & 0x20: self.own.setdefault(k[0], []).append(k[1])
            elif not floor_mirror(ins['m']): st.append(self.world(k[1], ins['m']))
        self.st = np.concatenate(st) if st else np.zeros((0, 3, 3))
        self.lo, self.hi = self.st.min(1), self.st.max(1)
        self.cache = {}; self.idx = {}

    def world(self, pi, m):
        m = self.np.array(m, float).reshape(4, 4)
        return _tris(self.parts[pi]['strips']) @ m[:3, :3] + m[3, :3]

    def tris(self, T, lo, hi):
        """fastlib's handle of the triangles T"""
        if id(T) not in self.idx: self.idx[id(T)] = (fastlib.tris(T, lo, hi), T)
        return self.idx[id(T)][0]

    def hit(self, P, dr, T, lo, hi, L):
        """which of the rays P + t dr, 0 < t <= L, meet a triangle of T (Moller-Trumbore)"""
        if fastlib.lib: return fastlib.hit(self.tris(T, lo, hi), P, dr, L)
        np = self.np; E = P + dr * L; out = np.zeros(len(P), bool)
        k = ((lo <= np.maximum(P, E).max(0)) & (hi >= np.minimum(P, E).min(0))).all(1)
        if not k.any(): return out
        v0, e1, e2 = T[k, 0], T[k, 1] - T[k, 0], T[k, 2] - T[k, 0]
        h = np.cross(dr, e2); a = (e1 * h).sum(1); ok = np.abs(a) > 1e-12
        v0, e1, e2, h, f = v0[ok], e1[ok], e2[ok], h[ok], 1.0 / a[ok]
        if not len(f): return out
        s = P[:, None] - v0[None]; u = f * (s * h).sum(2); q = np.cross(s, e1[None]); v = f * (q @ dr); t = f * (q * e2[None]).sum(2)
        return ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t <= L)).any(1)

    def points(self, e, e2):
        """sample points of e's triangles that lie over e2's and the reverse, on e's plane"""
        if fastlib.lib: return fastlib.points(e, e2)
        np = self.np; n = np.array(e[0]); ax = int(np.argmax(np.abs(n))); o = [a for a in range(3) if a != ax]; out = []
        w = np.array([((i + 1 / 3) / 5, (j + 1 / 3) / 5) for i in range(5) for j in range(5 - i)])
        w = np.concatenate([w, [(.02, .02), (.96, .02), (.02, .96)]]); w = np.column_stack([1 - w.sum(1), w])
        for a, b in ((e, e2), (e2, e)):
            A, B = np.array(a[6], float), np.array(b[6], float)
            S = np.einsum('sk,tkd->tsd', w, A).reshape(-1, 3); x = S[:, o]; ins = np.zeros(len(S), bool)
            for t in B[:, :, o]:
                c = [(t[(i + 1) % 3][0] - t[i][0]) * (x[:, 1] - t[i][1]) - (t[(i + 1) % 3][1] - t[i][1]) * (x[:, 0] - t[i][0]) for i in range(3)]
                ins |= ((c[0] > 0) & (c[1] > 0) & (c[2] > 0)) | ((c[0] < 0) & (c[1] < 0) & (c[2] < 0))
            out.append(S[ins])
        S = np.concatenate(out)
        if len(S) > 200: S = S[np.linspace(0, len(S) - 1, 200).astype(int)]
        return S - np.outer(S @ n - e[1], n)

    def body(self, k, m):
        """the opaque triangles of k's instance in k's pose (none for scenery, which is in st)"""
        c = k[0:1] + k[2:]
        if c not in self.cache:
            T = [self.world(q, m) for q in self.own.get(k[0], ())]
            T = self.np.concatenate(T) if T else self.np.zeros((0, 3, 3)); self.cache[c] = (T, T.min(1), T.max(1))
        return self.cache[c]

    def seen(self, k, m, e, k2, m2, e2):
        """front part k (instance, part[, 'shown']) at matrix m, its face group e; the back part's k2, m2, e2"""
        if fastlib.lib:
            return bool(fastlib.lib.lsw_seen(e[7], e2[7], self.tris(*self.body(k, m)), self.tris(*self.body(k2, m2)), self.tris(self.st, self.lo, self.hi),
                                             XDECAL_GAP + 1e-3, self.RAY, self.FAR))
        np = self.np; P = self.points(e, e2)
        if not len(P): return True                   # a sliver no sample fell into: keep the rank
        n = np.array(e[0]); own, back = self.body(k, m), self.body(k2, m2)
        a = np.eye(3)[int(np.argmin(np.abs(n)))]; a = np.cross(n, a); a /= np.linalg.norm(a); b = np.cross(n, a)
        same = 1 if float(n @ np.array(e2[0])) > 0 else -1
        for sg in (1, -1):
            face = e2[5] * same * sg >= 0            # the back surface's winding shows this side (or does not say)
            st = P + sg * n * (XDECAL_GAP + 1e-3)
            for tilt, turn in [(0, 0)] + [(t, i * math.pi / 3 + t) for t in (0.61, 1.13) for i in range(6)]:
                dr = sg * n * math.cos(tilt) + (a * math.cos(turn) + b * math.sin(turn)) * math.sin(tilt)
                free = ~self.hit(st, dr, *own, self.RAY)
                if free.any(): free[free] = ~self.hit(st[free], dr, *back, self.RAY)
                if free.any(): free[free] = ~self.hit(st[free], dr, self.st, self.lo, self.hi, self.RAY)
                if free.any() and (face or self.hit(st[free], dr, self.st, self.lo, self.hi, self.FAR).any()): return True
        return False


def zbias(r):
    """depth steps a part of rank r is drawn nearer"""
    return DECAL_ZBIAS + 4 * (r - 1) if r else 0


def plane_groups(p, m):
    """The faces of part p at matrix m, by plane: [[normal, d, lo, hi, area, facing, triangles]] (depth_layers)."""
    if fastlib.lib: return fastlib.plane_groups(p['strips'], m, XDECAL_GAP)
    def xf(m, v):
        return (v[0] * m[0] + v[1] * m[4] + v[2] * m[8] + m[12], v[0] * m[1] + v[1] * m[5] + v[2] * m[9] + m[13],
                v[0] * m[2] + v[1] * m[6] + v[2] * m[10] + m[14])
    acc = {}
    det = m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8])
    for st in p['strips']:
        W = [xf(m, v) for v in st]
        for i in range(len(W) - 2):
            A, B_, C = W[i], W[i + 1], W[i + 2]
            u = [B_[a] - A[a] for a in range(3)]; w = [C[a] - A[a] for a in range(3)]
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            l2 = n[0] * n[0] + n[1] * n[1] + n[2] * n[2]
            if l2 < 1e-14: continue
            l = math.sqrt(l2); n = (n[0] / l, n[1] / l, n[2] / l)
            # facing: the side the triangle's winding shows (strip parity, a mirrored instance reverses it), +1 = along
            # the stored normal n (below), -1 = against it; summed per plane for the front guard
            fs = (1 if i % 2 == 0 else -1) * (1 if det >= 0 else -1)
            if n[max(range(3), key=lambda a: abs(n[a]))] < 0: n = (-n[0], -n[1], -n[2]); fs = -fs
            dd = n[0] * A[0] + n[1] * A[1] + n[2] * A[2]
            key = (round(n[0], 2), round(n[1], 2), round(n[2], 2), round(dd / XDECAL_GAP))
            e = acc.get(key)
            if e is None: e = acc[key] = [n, dd, list(A), list(A), 0.0, 0, []]
            e[5] += fs; e[6].append((A, B_, C))
            for P in (A, B_, C):
                for a in range(3):
                    if P[a] < e[2][a]: e[2][a] = P[a]
                    if P[a] > e[3][a]: e[3][a] = P[a]
            e[4] += l / 2
    return list(acc.values())


def depth_layers(insts, parts, draws, mats, alike=()):
    """Coplanar layers BETWEEN instances, which order_decals (one object at a time) does not see. PS2 resolves them
    with its deep depth buffer and draw order; on the PSP's 16-bit buffer they z-fight and flicker as the camera moves:
    the Diner's door-lock lights on their sign faces, the stools' glow discs 2 mm over the floor, and every object
    touching the floor against its own reflection.
      * when faces of two instances' parts lie on one plane (XDECAL_GAP) and overlap, the one PS2 shows on top gets a
        layer rank (the rank of what it lies on + 1; order_decals' fronts count as 1): for an exact tie the later
        material in draw order (PS2's tie rule), for a gap of a few mm the part at most half the other's size; only
        parts up to XDECAL_AREA. Emission draws it DECAL_ZBIAS steps nearer (+4 per rank above 1).
      * draws of floor reflections (floor_mirror) whose part reaches the floor use copies of their parts that emission
        draws REFL_ZBIAS steps farther, so a real object always wins where it meets its reflection at the floor (parts
        wholly under the floor cannot meet their twin and keep the shared mesh).
      * an animated front only for a contact that can be seen (contact_view, #150), unless one of the two parts is ranked
        anyway: the rank is the part's own, so it goes
        wherever the animation takes it. Retake_D's portcullis gate1 got one for faces hidden inside the arch and was
        then drawn through the wall it is raised into, 4.6 mm behind the wall's face.
    alike: pairs of parts that are one object in two states (facesplit.still): no rank over each other.
    Positions in the world are unchanged. Returns (layer parts, reflection copies)."""
    root = lambda q: parts[q]['like'] if 'cut' in parts[q] else q
    def xf(m, v):
        return (v[0] * m[0] + v[1] * m[4] + v[2] * m[8] + m[12], v[0] * m[1] + v[1] * m[5] + v[2] * m[9] + m[13],
                v[0] * m[2] + v[1] * m[6] + v[2] * m[10] + m[14])
    def shown(m):
        """An animated instance can rest collapsed: the droid panels' icons (Negotiations tc14_pic4, r2_pic1, their
        tc14_static / r2_static screens) have a y scale of 1e-12 in INST and their door animation scales them to 1.
        Collapsed, their faces have no area here, so the icon got no layer over the panel's black screen and lost to
        it in the depth test whenever it showed (issue #24). Such an instance is tested in both poses (below): as it
        rests (Factory_B's coloured columns rest as discs 3 mm over their plinths and keep that layer) and as it
        shows, where a row under 1e-4 becomes the cross product of the other two, with their mean length and the
        collapsed row's own sign (identity rotation -> row 1 = (0, 1, 0)). None when there is no such pose."""
        rows = [m[0:3], m[4:7], m[8:11]]
        ln = [math.sqrt(sum(x * x for x in r)) for r in rows]
        bad = [i for i in range(3) if ln[i] < 1e-4]
        if len(bad) != 1: return None
        i = bad[0]; a, b = rows[(i + 1) % 3], rows[(i + 2) % 3]
        c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        lc = math.sqrt(sum(x * x for x in c))
        if lc < 1e-6: return None
        sc = math.sqrt(ln[(i + 1) % 3] * ln[(i + 2) % 3]) / lc
        if sum(rows[i][q] * c[q] for q in range(3)) < 0: sc = -sc      # a mirrored instance stays mirrored
        m = list(m); m[4 * i:4 * i + 3] = [x * sc for x in c]
        return m
    if fastlib.lib: fastlib.reset()
    surf = {}; tarea = {}                       # (inst, part[, 'shown']) -> [[normal, d, lo, hi, area]]; total area
    poses = []                                  # one instance's two poses never pair (k[0] / k[1]; the guard: len(k))
    for d in draws:
        m0 = insts[d['inst']]['m']; poses.append(((d['inst'], d['part']), m0))
        m1 = shown(m0) if insts[d['inst']].get('anim') else None
        if m1 is not None: poses.append(((d['inst'], d['part'], 'shown'), m1))
    for k, m in poses:
        p = parts[k[1]]
        if k in surf or p.get('sprite') or not p['strips']: continue
        if floor_mirror(m): continue
        acc = plane_groups(p, m)
        if acc: surf[k] = acc; tarea[k] = sum(e[4] for e in acc)
    # the pieces of a cut part (facesplit) count as large as the whole: which of two parts lies on the other goes by their size
    whole = {}
    for k in surf:
        if 'cut' in parts[k[1]]: w = (k[0], parts[k[1]]['like']) + k[2:]; whole[w] = whole.get(w, 0) + tarea[k]
    for k in surf:
        if 'cut' in parts[k[1]]: tarea[k] = whole[(k[0], parts[k[1]]['like']) + k[2:]]
    # coarse buckets (normal to 0.1, plane offset to 5 cm); the exact test is the distance of one face's centre to the
    # other's plane, so slightly tilted layers (the stools' glow discs: normal 0, 1, -0.01) still pair with the floor
    faces = [(k, e) for k, cl in surf.items() for e in cl]
    buckets = {}
    if not fastlib.lib:
        for k, e in faces:
            n = e[0]; buckets.setdefault((round(n[0], 1), round(n[1], 1), round(n[2], 1), round(e[1] / 0.05)), []).append((k, e))

    def contacts():
        """faces of two instances on one plane that cover a common area: (k, e, k2, e2)"""
        if fastlib.lib:
            for i, j in fastlib.depth_pairs(faces, XDECAL_GAP, GUARD_GAP): yield faces[i] + faces[j]
            return
        for bk, lst in buckets.items():
            cand = lst + [x for dk in (-1, 1) for x in buckets.get(bk[:3] + (bk[3] + dk,), ())]
            for i, (k, e) in enumerate(lst):
                for k2, e2 in cand[i + 1:]:
                    if k2[0] == k[0] or k2[1] == k[1]: continue
                    n, n2 = e[0], e2[0]
                    if abs(n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2]) < 0.995: continue
                    c = [(e[2][a] + e[3][a]) / 2 for a in range(3)]
                    if abs(n2[0] * c[0] + n2[1] * c[1] + n2[2] * c[2] - e2[1]) > XDECAL_GAP: continue
                    ax = max(range(3), key=lambda a: abs(n[a]))
                    if not all(min(e[3][a], e2[3][a]) - max(e[2][a], e2[2][a]) > 0.005 for a in range(3) if a != ax): continue
                    if shapes_overlap(e, e2, ax): yield k, e, k2, e2

    def guards():
        """faces closely in front of another part's, both facing the same side: [(k, e, k2, e2, axis along which they cover a
        common area, None when that is tested)]"""
        ok = [tarea[k] <= XDECAL_AREA for k, _e in faces]
        if fastlib.lib: return [faces[i] + faces[j] + (None,) for i, j in fastlib.depth_pairs(faces, XDECAL_GAP, GUARD_GAP, ok)]
        out = []
        for bk, lst in buckets.items():
            cand = lst + [x for dk in (-1, 1) for x in buckets.get(bk[:3] + (bk[3] + dk,), ())]
            for k, e in lst:
                if tarea[k] > XDECAL_AREA or not e[5]: continue
                for k2, e2 in cand:
                    # other parts of the same instance too (#56: the episode doors), in the same pose only
                    if k2[1] == k[1] or (k2[0] == k[0] and len(k2) != len(k)): continue
                    n, n2 = e[0], e2[0]
                    if n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2] < 0.995: continue
                    if not e2[5] or (e[5] > 0) != (e2[5] > 0): continue             # both facing the same side
                    f = 1 if e[5] > 0 else -1
                    c = [(e[2][a] + e[3][a]) / 2 for a in range(3)]
                    ahead = f * (n2[0] * c[0] + n2[1] * c[1] + n2[2] * c[2] - e2[1])    # k's face in front of k2's plane
                    if not XDECAL_GAP < ahead <= GUARD_GAP: continue
                    ax = max(range(3), key=lambda a: abs(n[a]))
                    if all(min(e[3][a], e2[3][a]) - max(e[2][a], e2[2][a]) > 0.005 for a in range(3) if a != ax): out.append((k, e, k2, e2, ax))
        return out
    gorder = {g: i for i, g in enumerate(sorted(set(m_['group'] for m_ in mats)))}
    mkey = lambda mi: (gorder.get(mats[mi]['group'], 0), mats[mi].get('ord', mi), mi)
    part_area = {}                              # part -> area at rest (the larger one, if it rests in two poses)
    for k, x in [*tarea.items(), *whole.items()]: part_area[k[1]] = max(part_area.get(k[1], 0), x)

    def front(q, e, q2, e2, aq=None, aq2=None):
        """1: face group e of part q lies on e2 of part q2, 2: the reverse, 0: left alone (see below)"""
        n, n2 = e[0], e2[0]
        gap = e[1] - e2[1] if n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2] > 0 else e[1] + e2[1]
        if abs(gap) <= 0.0005:
            ka, kb = mkey(parts[q]['mat']), mkey(parts[q2]['mat'])
            return 0 if ka == kb else 1 if ka > kb else 2
        aq, aq2 = part_area.get(q, 0) if aq is None else aq, part_area.get(q2, 0) if aq2 is None else aq2
        return 1 if aq * 2 <= aq2 else 2 if aq2 * 2 <= aq else 0
    touch = {}                       # part -> its faces that lie on another part's
    on = {}                                     # front part -> back parts
    view = None; hidden = set(); pose_m = dict(poses)
    for k, e, k2, e2 in contacts():
        ins, ins2 = insts[k[0]], insts[k2[0]]
        if ins['obj'] == ins2['obj'] and ins['m'] == ins2['m'] or alike and (insts[k[0]]['flags'] & insts[k2[0]]['flags'] & 0x20 and (root(k[1]), root(k2[1])) in alike): continue
        touch.setdefault(k[1], []).append((k, e, k2[1])); touch.setdefault(k2[1], []).append((k2, e2, k[1]))
        # which one PS2 shows. Exactly coplanar (<= 0.5 mm): its deep depth buffer ties, and the later draw
        # wins - the later material in draw order (group, then order), as order_decals decides inside an object
        # (the Diner's door signs: the purple face, material 103, over the lock plate's black field, 94/95, at
        # the same z). A real gap of a few mm: PS2 resolves it by depth; the clearly smaller part is the layer
        # on the surface's visible side (a stool's glow disc 2 mm over the floor). Otherwise left alone.
        w = front(k[1], e, k2[1], e2, tarea[k], tarea[k2])
        if not w: continue
        fr, bk_ = (k, k2) if w == 1 else (k2, k)
        if tarea[fr] > XDECAL_AREA: continue
        if insts[fr[0]].get('anim') and VIEW_CONTACT and bk_[1] not in on.get(fr[1], ()):
            if view is None: view = contact_view(insts, parts, draws, mats)
            if not view.seen(fr, pose_m[fr], e if fr is k else e2, bk_, pose_m[bk_], e2 if fr is k else e): hidden.add((fr[1], bk_[1])); continue
        on.setdefault(fr[1], set()).add(bk_[1])
    hidden = {x for x in hidden if x[1] not in on.get(x[0], ())}
    # A hidden contact is left out only where that leaves both its parts without a rank; otherwise it comes back. A back part
    # still ranked would be drawn in front of the animated part: Jedi_B's switch lamps (green_light_on2, part 472) and their
    # static plates (463) lie on each other in different planes, both hidden, but only the lamp's half is tested (its front
    # is animated), and the plate's rank hid the lamp. The parts that stay ranked keep the rank all contacts give them, so
    # their order among themselves is the same as without this test.
    allon = {fr: set(b) for fr, b in on.items()}
    for fr, b in hidden: allon.setdefault(fr, set()).add(b)
    dec = {pi for pi, p in enumerate(parts) if p.get('decal_front')}
    while True:
        back = {x for x in hidden if x[0] in on or x[1] in on or x[0] in dec or x[1] in dec}
        if not back: break
        hidden -= back
        for fr, b in back: on.setdefault(fr, set()).add(b)
    rank = {pi: 1 for pi in dec}
    for _ in range(4):
        ch = False
        for fr, backs in allon.items():
            r = min(4, max(rank.get(b, 0) for b in backs) + 1)
            if rank.get(fr, 0) < r and fr not in backs: rank[fr] = r; ch = True
        if not ch: break
    lost = {fr: rank.pop(fr) for fr in {x[0] for x in hidden} if fr in rank}     # what they had: the front guard may give it back
    depth_layers.hidden = hidden                 # for tests: (front, back) pairs left out
    if hidden: print('  depth layers: %d contacts of animated parts that cannot be seen left out' % len(hidden))
    # Front guard (issue #57). A rank biases the WHOLE part, every plane of it, not only the face that lies on the other
    # instance: the Diner's chapter-door sign face (obj 205, material 27) is ranked 3 for its back plate, coplanar with
    # the lock light's back, and its raised panel 1.5 cm behind the chapter number (obj 219..225, material 93, no rank)
    # then drew 24 steps nearer; from a few metres 1.5 cm is fewer steps than that on the 16-bit buffer, so the face hid
    # the number. A part lying in front of a ranked part (parallel faces facing the same way, overlapping, more than
    # XDECAL_GAP and at most GUARD_GAP apart) gets at least that rank: the same bias, so their real gap decides again.
    # The parts ranked as lying on a raised part are raised with it, each one rank above what it lies on, so no existing
    # layer order ties (ranks are per part, shared by all its instances); a raise that would need more than rank 4 is
    # not made. Decals of the same object lying on a raised part (order_decals: drawn after it) get at least its rank.
    # Parts of the same instance count too (#56): the episode doors' light U (material 20, a solid block whose face is
    # 1.3 cm in front of the arch) had no bias while the arch (material 18, a decal over the dark opening) had 16 steps,
    # so from a few metres the arch hid the U.
    def eff(pi):                                # the rank emission biases a part by (decal_front alone = 1)
        return max(1 if parts[pi].get('decal_front') else 0, rank.get(pi, 1) if pi in on else 0)
    raised = set()
    fronts_of = {}                              # part -> the parts ranked as lying on it (they must stay above it)
    for fr, backs in on.items():
        for b in backs: fronts_of.setdefault(b, set()).add(fr)
    # decals of the same object lying on a part (order_decals): drawn after it, so the same bias is enough for them
    dfronts_of = {pi: set(p['dfronts']) for pi, p in enumerate(parts) if p.get('dfronts')}   # overlay copies: their base's
    ovc = {}                                    # MATFIX overlay copies (matfix_overlay_copies) of each part
    for pi, p in enumerate(parts):
        if 'ovbase' in p: ovc.setdefault(p['ovbase'], []).append(pi)
    for b in list(dfronts_of):                  # a decal's overlay copies follow its back as the decal does
        dfronts_of[b] |= {c for fr in dfronts_of[b] for c in ovc.get(fr, ())}
    for b, cs in ovc.items():                   # ... and a raised part's overlay copies follow it
        for c in cs: dfronts_of.setdefault(b, set()).add(c)
    near = []
    if GUARD_GAP > XDECAL_GAP:
        near = guards()
        for _ in range(4):
            ch = False
            for k, e, k2, e2, ax in near:
                r2 = eff(k2[1])
                if r2 <= eff(k[1]): continue                                   # k must be the less biased one
                # the parts lying on k (and on those, ...) move up with it, each one rank above what it lies on;
                # not done when that would pass rank 4 (their order would tie and z-fight again)
                need = {k[1]: r2}; todo = [k[1]]; ok = True
                while todo and ok:
                    b = todo.pop()
                    for fr, up in [(q, 1) for q in fronts_of.get(b, ())] + [(q, 0) for q in dfronts_of.get(b, ())]:
                        r = need[b] + up
                        if max(need.get(fr, 0), eff(fr)) >= r: continue
                        if r > 4: ok = False; break
                        need[fr] = r; todo.append(fr)
                if not ok:
                    # a part that lost its rank above still gets one where a ranked part lies closely behind it
                    # (Kamino_F's mine04_a, 1.5 cm in front of a face of mine04_b): what it had, but below the parts
                    # that lie on it (mine04_b does, in another plane)
                    r = min([lost.get(k[1], 0)] + [eff(q) - 1 for q in fronts_of.get(k[1], ())] + [eff(q) for q in dfronts_of.get(k[1], ())])
                    if r <= eff(k[1]): continue
                    need = {k[1]: r}
                if ax is not None and not shapes_overlap(e, e2, ax): continue
                for q, r in need.items():
                    on.setdefault(q, set()); rank[q] = max(r, eff(q)); raised.add(q)
                ch = True
            if not ch: break
    for pi in on: parts[pi]['xrank'] = rank.get(pi, 1)
    depth_layers.left = {k[1] for k, _e, k2, _e2, _ax in near if eff(k2[1]) > eff(k[1])}; depth_layers.touch = touch      # parts the guard could not raise (facesplit.still)
    depth_layers.ctx = dict(surf=surf, view=view, pose_m=pose_m, front=front)      # moverank.plan
    depth_layers.pairs = {fr: set(b) for fr, b in on.items()}      # for tests (sign_layers.py): front part -> back parts
    if raised: print('  depth layers: %d parts raised to the rank of a ranked part behind them (front guard)' % len(raised))
    copies = {}
    if REFL_ZBIAS:
        for d in draws:
            m = insts[d['inst']]['m']
            if not floor_mirror(m) or parts[d['part']].get('sprite'): continue
            pi = d['part']
            if max(xf(m, v)[1] for st in parts[pi]['strips'] for v in st) < -XDECAL_GAP: continue   # wholly under the floor (y 0)
            if pi not in copies: copies[pi] = len(parts); parts.append(dict(parts[pi], refl_back=True))
            d['part'] = copies[pi]
    return len(on), len(copies)


def decal_relations(ps, gap=None):
    """Same tests as push_decals, without moving anything: [(decal a, base b, signed gap of a in front of b)]."""
    import numpy as np
    T = [_tris(p['strips']) for p in ps]
    GAP = DECAL_GAP if gap is None else gap
    # bounding boxes: pairs that cannot overlap within GAP are skipped (speed only; same result)
    BB = [(t.reshape(-1, 3).min(0) - GAP, t.reshape(-1, 3).max(0) + GAP) if len(t) else None for t in T]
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
            close = np.abs(sd) < GAP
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


def order_decals(parts, obj_parts, mats, osc=None):
    """Decals (flat parts 0-3 cm off a parallel part of the same object: inlays, signs, labels, table-top squares)
    z-fight on the PSP's 16-bit depth buffer. The engine draws the world with depth test GEQUAL, so the FRONT part of
    a pair wins wherever it is drawn AFTER the back part. Old 'lift' mode moved every decal 3 cm off its surface
    (floating table-top squares, signs standing off walls, 4-6 cm when stacked). Here LSW1's positions are kept and the
    draw list is ordered: within a material group the front part's material follows the back part's (parts sharing a
    material get a per-part rank). Pairs under DECAL_MIN apart are nudged to DECAL_MIN (3 mm). A front part in an
    EARLIER group than its back part gets a copy of its material in the back part's group; material order cycles are
    broken by per-part material copies, part cycles by splitting those parts into triangles; only circular triangle
    stacks are left to the depth buffer (unmoved, as on PS2). Nothing is lifted by DECAL_GAP any more.
    Back-to-back pairs (two faces of a thin slab) are left exactly as LSW1 has them."""
    osc = osc or {}
    def scl(pi):                                # (smallest, largest) world scale of a part's object; floor 0.25
        lo, hi = osc.get(parts[pi]['obj'], (1.0, 1.0)); return max(lo, 0.25), max(hi, 1e-6)

    def relations(lsts):
        flat = {}; pairs = {}                   # flat part -> facing normal; (front, back) -> (gap >= 0, normal)
        for lst in lsts:
            if not lst: continue
            lo, hi = scl(lst[0])
            for a, b, g, n0, s in decal_relations([parts[pi] for pi in lst], DECAL_GAP / lo):
                A, Bp = lst[a], lst[b]; flat[A] = n0
                if s < 0: continue
                if abs(g) < 0.0005 / hi:   # coplanar: PS2 resolves ties by draw order (later material wins); same rule here
                    ka, kb = (parts[A]['mat'], A), (parts[Bp]['mat'], Bp)
                    fr, bk = (A, Bp) if ka > kb else (Bp, A); n = n0   # same facing: n0 points to the viewer side
                    g = 0.0
                else:
                    fr, bk, n = (A, Bp, n0) if g >= 0 else (Bp, A, n0)
                k = (fr, bk)
                if k not in pairs or abs(g) < pairs[k][0]: pairs[k] = (abs(g), n)
        for (fr, bk) in list(pairs):            # mutual flat pairs show up twice; keep one direction
            if (bk, fr) in pairs and pairs[(bk, fr)][0] < pairs[(fr, bk)][0]: del pairs[(fr, bk)]
        return flat, pairs

    def part_cycles(pairs):
        """strongly connected sets of parts in the front/back relation (Tarjan, iterative)"""
        E = {}
        for (fr, bk) in pairs: E.setdefault(bk, []).append(fr)
        idx, low, on, st, out, c = {}, {}, set(), [], [], 0
        for v0 in list(E):
            if v0 in idx: continue
            work = [(v0, 0)]
            while work:
                v, i = work.pop()
                if i == 0: idx[v] = low[v] = c; c += 1; st.append(v); on.add(v)
                nb = E.get(v, [])
                if i < len(nb):
                    work.append((v, i + 1)); w = nb[i]
                    if w not in idx: work.append((w, 0))
                    elif w in on: low[v] = min(low[v], idx[w])
                    continue
                if low[v] == idx[v]:
                    comp = []
                    while True:
                        w = st.pop(); on.discard(w); comp.append(w)
                        if w == v: break
                    if len(comp) > 1: out.append(comp)
                if work: u = work[-1][0]; low[u] = min(low[u], low[v])
        return out

    flat, pairs = relations(obj_parts)
    # A part that is in front of one part and behind another, which is itself (indirectly) in front of the first -
    # e.g. a ribbed panel with trim strips on some ribs and under others - has no draw position as a whole. Split
    # the parts of such a cycle into single triangles (same vertices, LSW1 positions) and relate those instead.
    nexpl = 0
    for _ in range(4):
        cyc = part_cycles(pairs)
        if not cyc: break
        objs_touched = set()
        for comp in cyc:
            for pi in comp:
                P = parts[pi]; tris = []
                for st in P['strips']:
                    for j in range(len(st) - 2):
                        t = [st[j], st[j + 1], st[j + 2]] if j % 2 == 0 else [st[j], st[j + 2], st[j + 1]]
                        if len({v[:3] for v in t}) == 3: tris.append(t)
                if len(tris) < 2: continue
                P['strips'] = [tris[0]]; nexpl += 1; P.setdefault('orig', pi)
                lst = obj_parts[P['obj']]
                for t in tris[1:]:
                    lst.append(len(parts)); parts.append(dict(P, strips=[t]))
                objs_touched.add(P['obj'])
        if not objs_touched: break
        f2, p2 = relations([obj_parts[k] for k in sorted(objs_touched)])
        keep = {k: v for k, v in pairs.items() if parts[k[0]]['obj'] not in objs_touched}
        keep.update(p2); pairs = keep
        flat = {k: v for k, v in flat.items() if parts[k]['obj'] not in objs_touched}; flat.update(f2)
    grp = lambda pi: mats[parts[pi]['mat']]['group']
    # pairs whose draw order is circular (A over B over C over A: tilted single triangles a few mm apart) are left to
    # the depth buffer exactly as on PS2: no geometry is moved for them; the constraint with the LARGEST gap is the one
    # dropped, so what remains to the depth buffer is what it separates best
    split = set()
    nclone = [0]

    def clone_mat(pis, group):
        """the parts `pis` (all one material) get a copy of it in `group`: same PS2 record (texture, blend, colour),
        only the draw position differs. build_scene appends the copies to MS00 (gen.clones)."""
        src = parts[pis[0]]['mat']
        M = dict(mats[src]); M['src'] = mats[src].get('src', src); M['group'] = group; M.pop('ord', None)
        mats.append(M); nm = len(mats) - 1
        for pi in pis: parts[pi]['mat'] = nm
        nclone[0] += 1
        return nm
    # Draw schedule, group by group: a greedy topological pass over the parts that take part in a pair emits material
    # "blocks" (one material, the parts that can be drawn at that point); a material's first block in its own group
    # keeps the material, every further block gets a copy (clone_mat). A front part whose back part lives in a LATER
    # group moves to that group (copy with the later group id). Each step takes the material with the most drawable
    # parts, which keeps copies few. Same-material pairs inside a block are ordered by the per-part rank below.
    # A circular triangle stack (no part drawable) drops its largest-gap constraint to the depth buffer.
    preds, succs = {}, {}
    for (fr, bk) in pairs:
        preds.setdefault(fr, set()).add(bk); succs.setdefault(bk, set()).add(fr)
    C = set(preds) | set(succs)
    gp = {q: grp(q) for q in C}
    for _ in range(len(C) + 1):                 # group of a constrained part: at least its back parts' groups
        ch = False
        for (fr, bk) in pairs:
            if (fr, bk) not in split and gp[fr] < gp[bk]: gp[fr] = gp[bk]; ch = True
        if not ch: break
    home = {}                                   # material -> its first block placed (keeps the material index)
    seq = {}                                    # group -> [material of each block, in draw order]
    done = set(); pend = set(C)
    for g in sorted(set(gp.values())):
        while True:
            P = [q for q in pend if gp[q] == g]
            if not P: break
            byM = {}
            for q in P: byM.setdefault(parts[q]['mat'], []).append(q)
            best = None
            for M, qs in byM.items():
                S = set(); grow = True
                while grow:
                    grow = False
                    for q in qs:
                        if q in S: continue
                        if all(b_ in done or b_ in S for b_ in preds.get(q, ()) if (q, b_) not in split):
                            S.add(q); grow = True
                if S and (best is None or len(S) > len(best[1]) or (len(S) == len(best[1]) and M < best[0])): best = (M, S)
            if best is None:                    # circular stack: leave its largest-gap constraint to the depth buffer
                cand = [(pairs[(q, b_)][0], (q, b_)) for q in P for b_ in preds.get(q, ()) if (q, b_) not in split and b_ in pend]
                split.add(max(cand)[1]); continue
            M, S = best
            if M not in home and mats[M]['group'] == g:
                home[M] = True; nm = M
            else:
                nm = clone_mat(sorted(S), g)
            for q in S: parts[q]['mat'] = nm
            seq.setdefault(g, []).append(nm)
            done |= S; pend -= S
    # material order inside each group: materials with no block first (index order), then the blocks in schedule order
    inseq = {m for v in seq.values() for m in v}
    for gid in sorted({M_['group'] for M_ in mats}):
        k = 0
        for mi, M_ in enumerate(mats):
            if M_['group'] == gid and mi not in inseq: M_['ord'] = k; k += 1
        for mi in seq.get(gid, []): mats[mi]['ord'] = k; k += 1
    # per-part rank for front parts sharing their back part's material (chain depth)
    rank = {}
    for _ in range(64):
        ch = False
        for (fr, bk) in pairs:
            if (fr, bk) in split or parts[fr]['mat'] != parts[bk]['mat']: continue
            r = rank.get(bk, 0) + 1
            if rank.get(fr, 0) < r: rank[fr] = r; ch = True
        if not ch: break
    for pi, r in rank.items(): parts[pi]['drank'] = r
    for fr, bk in pairs: parts[fr]['decal_front'] = True        # depth bias at emission (DECAL_ZBIAS)
    # moves: move the flat FRONT part forward (or, if only the back part is flat, the back part backward)
    move = {}
    for (fr, bk), (gap, n) in pairs.items():
        if (fr, bk) in split: continue          # left to the depth buffer, as on PS2
        need = DECAL_MIN / scl(fr)[1] - gap          # 3 mm in the world at the object's largest instance scale
        if need <= 0: continue
        pi, d = (fr, n * need) if fr in flat else (bk, -n * need)
        if pi not in move or (move[pi] ** 2).sum() < (d ** 2).sum(): move[pi] = d
    for pi, off in move.items():
        parts[pi]['strips'] = [[(v[0] + off[0], v[1] + off[1], v[2] + off[2]) + tuple(v[3:]) for v in st]
                               for st in parts[pi]['strips']]
    # triangles split off one part that ended up with the same material and rank are one mesh again (same draw
    # position, so their order among themselves never mattered); emptied parts draw nothing
    merged = {}
    for pi, P in enumerate(parts):
        if 'orig' not in P or not P['strips']: continue
        k = (P['orig'], P['mat'], P.get('drank', 0))
        if k in merged: parts[merged[k]]['strips'] = parts[merged[k]]['strips'] + P['strips']; P['strips'] = []
        else: merged[k] = pi
    def rep_(pi):                               # the part a merged-away part's triangles went to
        P = parts[pi]
        return merged.get((P['orig'], P['mat'], P.get('drank', 0)), pi) if 'orig' in P else pi
    for (fr, bk) in pairs:                      # for depth_layers' front guard: the decals lying on each part (split
        # pairs too: they keep equal bias, the depth buffer decides as on PS2)
        if rep_(fr) != rep_(bk): parts[rep_(bk)].setdefault('dfronts', set()).add(rep_(fr))
    if os.environ.get('GEN_DECAL_DEBUG'):
        for (fr, bk) in sorted(split):
            print('    split: front part %d (obj %d mat %d grp %d) back part %d (mat %d grp %d) gap %.1f mm' % (
                fr, parts[fr]['obj'], parts[fr]['mat'], grp(fr), bk, parts[bk]['mat'], grp(bk), pairs[(fr, bk)][0] * 1000))
    big = max([float((o ** 2).sum()) ** .5 * scl(pi)[1] for pi, o in move.items()] or [0])   # world units
    st = dict(pairs=len(pairs), ordered=len(pairs) - len(split), split=len(split), clones=nclone[0], exploded=nexpl,
              free_max_mm=round(max([pairs[k][0] for k in split] or [0]) * 1000, 1), free_min_mm=round(min([pairs[k][0] for k in split] or [0]) * 1000, 1),
              nudged=sum(1 for k in pairs if k not in split and pairs[k][0] < DECAL_MIN / scl(k[0])[1]), max_move_mm=round(big * 1000, 1))
    print('  decals: %(pairs)d pairs, %(ordered)d kept in place by draw order (%(nudged)d nudged to 3 mm), '
          '%(split)d left to the depth buffer (max gap %(free_max_mm)s mm), %(clones)d material copies, %(exploded)d parts split into triangles; largest move %(max_move_mm)s mm' % st)
    order_decals.stats = st


def _inside(p, tri, n):
    import numpy as np
    a, b, c = tri
    s = (np.dot(np.cross(b - a, p - a), n), np.dot(np.cross(c - b, p - b), n), np.dot(np.cross(a - c, p - c), n))
    e = 1e-7
    return (s[0] > e and s[1] > e and s[2] > e) or (s[0] < -e and s[1] < -e and s[2] < -e)



# Draws left out on purpose, per source scene: {gsc file name: {(instance, PS2 material)}}.
SCENE_XRANK_OBJS = {'dogfight_a.gsc': (547,)}     # objects given the decal depth bias (see _gen_core, #141)
SCENE_SKIP_DRAWS = {
    # Dexter's Diner: the neon sign (mat 209, tex 12) of the window unit on the wall the camera rail runs along
    # (instance 1146, x 57.96-58.41, z 50.5). The camera sits ~0.2 m from it (measured at 58.29,0.58,50.31 in game)
    # and never looks that way, so the sign only shows as huge pink blotches. the owner 2026-12-07: remove only this copy.
    # 2026-12-09: the room the port actually plays in is the copy at the origin; its camera wall is z = -1.54 and the
    # camera (measured at -10.98,0.62,-2.43) looks in through whichever window unit the player stands at, so all
    # three signs on that wall were in front of the view: instances 1148 (mat 209), 422 and 421 (mat 17), and the
    # floor-reflection twins of the latter two (439, 438). Signs on the other walls stay.
    # A sign is three flat layers of the window unit: backing (mat 91 / 207), neon tubes (9 / 208), glow (17 / 209).
    'map_e.gsc': {(1146, 209)} | {(1148, m) for m in (207, 208, 209)} | {(i, m) for i in (422, 421, 439, 438) for m in (91, 9, 17)},
}


def _gen_core(name, objs, insts, mats, parts, obj_parts, norm, specs):
    # LOD (GEN_LOD=1): the engine's own LOD chains, as in TT's scenes (bonus_a, blockaderunner_b/d, moseisley_a/d,
    # e5vehiclebonus_a...). The visibility pass BOOT 0x13bc8 walks two indices: the LOGICAL instance (+0x48 byte,
    # BNDS record, count +0x84) and the draw ENTRY (+0x14 table, +0x18/+0x1c, +0x28 float, +0x2c, +0x30 bits, count
    # +0x10). An entry whose +0x28 float is not 0 starts/continues a chain: `while (dist2 < t28[e]) e++`, the entry
    # reached is drawn and the rest of the chain (up to the entry with 0.0) is skipped. That is LSW1's own walk
    # (0x14f610: first chain object with dist2 <= d2), so one entry per LSW1 chain object, far to near, the empty LOD
    # node first (0 parts: nothing is drawn from its distance on), t28 = the object's squared distance word.
    # From here on `insts` / `ninst` are the ENTRIES, `linsts` / `nlog` the instances of the INST chunk, and
    # ent_log[entry] = instance. Without chains the two are the same lists.
    linsts = insts; ent_log = list(range(len(insts))); lod_info = dict(chains=0, entries=0, kept_max_detail=0)
    if os.environ.get('GEN_LOD') == '1':
        spec_insts = {s['tail'][0] for s in specs} | {p['only_inst'] for p in parts if p.get('sprite') and 'only_inst' in p}   # + billboard carriers
        e_insts = []; ent_log = []
        for li, ins in enumerate(linsts):
            ch = geom.lod_chain(objs, ins['obj'])
            if ch and (ins['flags'] & 0x20 or li in spec_insts or ins.get('anim') or 'spr_clone' in ins) and os.environ.get('GEN_LOD_DYN') != '1':
                # animated / special-bound instances keep one entry: the most detailed chain object (as before).
                # TT chains such instances too (bonus_a: 136 specials point at the first entry of a chain, +0x48
                # byte 4), but which entry's matrix block the engine animates is not known: GEN_LOD_DYN=1 = untested
                lod_info['kept_max_detail'] += 1
                e_insts.append(dict(ins, obj=max((k for k, _ in ch), key=lambda k: (sum(len(s) for q in obj_parts[k] for s in parts[q]['strips']), k))))
                ent_log.append(li); continue
            if not ch: e_insts.append(ins); ent_log.append(li); continue
            lod_info['chains'] += 1; lod_info['entries'] += len(ch)
            for k, d2 in ch: e_insts.append(dict(ins, obj=k, lod_thr=d2)); ent_log.append(li)
        insts = e_insts
    else:
        # without the engine LOD: an instance whose object starts a switch-distance chain (header bit 1, LSW1 0x14f610)
        # drew the chain HEAD - the far stand-in (Negotiations A's 76 blue lights / lodGroup specials: 36 triangles for
        # 96 within 2.5 units). Dynamic / special / animated instances take the most detailed member, the rule GEN_LOD
        # uses for them (kept_max_detail); static ones keep the head (dogfight_a: +11 000 triangles; owner item C2).
        spec_insts = {s['tail'][0] for s in specs} | {p['only_inst'] for p in parts if p.get('sprite') and 'only_inst' in p}
        insts = list(insts)
        for li, ins in enumerate(linsts):
            if not (ins['flags'] & 0x20 or li in spec_insts or ins.get('anim')): continue
            ch = geom.lod_chain(objs, ins['obj'])
            if not ch: continue
            best = max((k for k, _ in ch), key=lambda k: (sum(len(s) for q in obj_parts[k] for s in parts[q]['strips']), k))
            if best != ins['obj']: insts[li] = dict(ins, obj=best); lod_info['kept_max_detail'] += 1
        linsts = insts
    nlog = len(linsts)
    ent_first = {}
    for e_, li in enumerate(ent_log): ent_first.setdefault(li, e_)
    ninst = len(insts); nmat = len(mats)
    # draws: one per (instance, part) ; sorted instances go into material blocks, dynamic into trailing list
    draws = []
    skip = {int(q) for q in os.environ.get('GEN_SKIP_INST', '').split(',') if q}   # debug: hide instances
    nodyn = {int(q) for q in os.environ.get('GEN_NODYN', '').split(',') if q}   # debug: draw these as static
    skip_part = {tuple(int(x) for x in q.split(':')) for q in os.environ.get('GEN_SKIP_PART', '').split(',') if q}
    skip_part |= SCENE_SKIP_DRAWS.get(name.lower(), set())
    dummy = {}; skipped = set()
    # INST tail word 1 bit 0 is the instance's visible flag. A static instance (no 0x20) with it clear is never drawn by
    # LSW1 (nothing can switch a static instance on), but every one used to be drawn: extra copies of objects next to
    # their visible twins (Negotiations A's ring room: 205/206, 218/219, 220/221) and floating stand-ins.
    # Dynamic ones (0x20: specials such as the Diner's minikit pieces) keep their draws; their own code shows and hides them.
    draw_hidden = os.environ.get('GEN_DRAW_HIDDEN') == '1'
    for ii, ins in enumerate(insts):
        li = ent_log[ii]            # instance number of the INST chunk (skip rules, sprites)
        if ins['obj'] >= len(objs) or li in skip: continue
        if not draw_hidden and not ins['flags'] & 0x21: continue
        live = [q for q in obj_parts[ins['obj']] if parts[q]['strips']]
        if os.environ.get('GEN_DYN_DUMMY') == '1' and ins['flags'] & 0x20 and li not in nodyn and live:
            k = ins['obj']
            if k not in dummy:   # degenerate triangle: draws nothing, takes the instance's first record
                q0 = min(live, key=lambda q: parts[q]['mat']); v = parts[q0]['strips'][0][0]
                dummy[k] = len(parts); parts.append(dict(obj=k, mat=parts[q0]['mat'], strips=[[v, v, v]]))
            draws.append(dict(inst=ii, part=dummy[k], mat=parts[dummy[k]]['mat'], dyn=True))
        for pi in sorted(obj_parts[ins['obj']], key=lambda q: (mats[parts[q]['mat']].get('ord', parts[q]['mat']),
                                                               parts[q]['mat'], parts[q].get('drank', 0))):
            if (li, parts[pi]['mat']) in skip_part: skipped.add((li, parts[pi]['mat'])); continue
            if parts[pi].get('only_inst', li) != li: continue      # SPRITES: per-instance billboard meshes
            if 'spr_clone' in ins and parts[pi].get('only_inst') != li: continue   # SPRITES: clone draws its part only
            if parts[pi]['strips']:
                draws.append(dict(inst=ii, part=pi, mat=parts[pi]['mat'],
                                  dyn=bool(ins['flags'] & 0x20) and li not in nodyn))
                # MATFIX: extra passes of the same mesh (TT's PSP layout: one more instance part, same 0x82 mesh,
                # in the pass material's block): AFAIL pass B and the PS2 0x168-linked gloss/env material
                base_draw = draws[-1]
                for pm in mats[parts[pi]['mat']].get('passes', ()):
                    draws.append(dict(base_draw, mat=pm))

    if os.environ.get('GEN_DEPTH_LAYERS', '1') == '1' and not gen.direct:   # level scenes (not ghg2phg's character models)
        import facesplit
        nl_, nc_ = facesplit.still(sys.modules[__name__], insts, parts, draws, mats, obj_parts, norm,
                                    {q for a_, b_ in getattr(gen, 'light_pairs', ()) for li in [a_, *b_] if li < len(linsts) for q in obj_parts[insts[ent_first[li]]['obj']]})
        if facesplit.still.cuts: print('  depth layers: %d still parts cut in two, for the faces in front of what lies on them' % len(facesplit.still.cuts))
        print('  depth layers: %d parts on other instances\' surfaces, %d reflection part copies' % (nl_, nc_))
    # Objects drawn with the decal depth bias (first layer, DECAL_ZBIAS steps nearer) though nothing marks them a decal
    # front: their own surface sits close in front of a biased decal_front overlay, and the bias put the overlay in
    # front of them beyond ~38 units (16 steps ~ 4.9e-4 d^2 with near 0.5). Dogfight_A: the five red shoot targets
    # (object 547, Force objects shoot_a..shoot_f) 0.45-0.96 in front of bc_crus_b's socket overlay (part 409, material
    # 71): the three on bc_crus_b only showed up close, and the ship flew into the closed hull (#141). With the same
    # bias their real gap decides, as on bc_crus_a (whose overlay part 383 is not biased).
    for ob in SCENE_XRANK_OBJS.get(name.lower(), ()):
        if ob >= len(obj_parts) or not obj_parts[ob]:
            raise SystemExit('gen_disp: %s: SCENE_XRANK_OBJS object %d has no parts' % (name, ob))
        for pi in obj_parts[ob]: parts[pi]['xrank'] = max(parts[pi].get('xrank', 0), 1)
    # A Force light's partner (light_partners: target_b for target_a1) is drawn by the engine at the light's own matrix
    # once the light is done, so it lies on whatever the light lies on, while its own instance is parked elsewhere
    # (Rescue_B/C: at x -38, by the unlit template target_a). depth_layers ranks the light against the wall socket it
    # sits in (Rescue_B target_a1: rank 3, DECAL_ZBIAS + 8 steps nearer) but not the partner, so the lit target's face
    # lost to the socket and only its rim showed: the target seemed to vanish when shot (#101). The partner takes the
    # highest rank of the lights it stands in for, part by part. The partner is the light's mesh in other colours, so a
    # partner part whose material a light part has takes at least that light part's rank (Retake_F: the light's material
    # 7 part is rank 4, its 8 and 9 parts rank 3). Its other parts (the lit colours) are shifted up together, by the gap
    # from the partner's lowest part to its lights' highest, no more than leaves its top part at rank 4. Then the layer
    # relations on the partner hold again: a decal (dfronts, order_decals) at least its base's rank, a part ranked as
    # lying on another (depth_layers.pairs) one rank above it, rank 4 at most; parts lying on a partner part from outside
    # move up with it below. The front guard's raises are not in depth_layers.pairs; the partners are parked away from
    # other geometry, so nothing is guarded on them.
    # Ranks are read from and written to the instance's drawn entry (GEN_LOD: the most detailed member).
    eff_ = lambda q: max(1 if parts[q].get('decal_front') else 0, parts[q].get('xrank', 0))
    dobj = lambda li: insts[ent_first[li]]['obj']
    lay_on = getattr(depth_layers, 'pairs', {}) if os.environ.get('GEN_DEPTH_LAYERS', '1') == '1' and not gen.direct else {}
    gen.light_ranks = []; gen.light_partner_ranks = {}
    for pi_, lis_ in getattr(gen, 'light_pairs', ()):
        if pi_ >= len(linsts): continue
        lobjs = [dobj(li_) for li_ in lis_ if li_ < len(linsts)]
        lmat = {}
        for o_ in lobjs:
            for q in obj_parts[o_]: lmat[parts[q]['mat']] = max(lmat.get(parts[q]['mat'], 0), eff_(q))
        rk = max(lmat.values() or [0])
        po = dobj(pi_); pq = list(obj_parts[po]); was = [eff_(q) for q in pq]
        if not pq: continue
        d = max(0, min(rk - min(was), 4 - max(was)))
        new = [max(w, lmat[parts[q]['mat']]) if parts[q]['mat'] in lmat else w + d for q, w in zip(pq, was)]
        at = {q: i for i, q in enumerate(pq)}
        for _ in range(len(pq) + 1):
            ch = False
            for i, q in enumerate(pq):
                for fr in parts[q].get('dfronts', ()):
                    if fr in at and new[at[fr]] < new[i]: new[at[fr]] = new[i]; ch = True
                for fr, backs in lay_on.items():
                    if q in backs and fr in at and new[at[fr]] < min(4, new[i] + 1): new[at[fr]] = min(4, new[i] + 1); ch = True
            if not ch: break
        if new == was: continue
        for q, r in zip(pq, new): parts[q]['xrank'] = r
        gen.light_partner_ranks[pi_] = (was, new)
        moved = set(pq); todo = list(moved)
        while todo:                              # parts lying on a raised part stay one rank above it
            b = todo.pop()
            for fr, backs in lay_on.items():
                if b in backs and fr not in moved and eff_(fr) <= eff_(b) and eff_(b) < 4:
                    parts[fr]['xrank'] = eff_(b) + 1; moved.add(fr); todo.append(fr)
        others = [li for li in range(len(linsts)) if li != pi_ and dobj(li) == po]
        if others:                               # ranks are per part: every instance of the object gets the bias
            print('  warning: Force light partner instance %d shares object %d with instances %s: they are biased too' % (pi_, po, others))
        gen.light_ranks.append((pi_, max(new)))
    if gen.light_ranks: print('  Force light partners given their lights\' depth rank: ' + ', '.join('instance %d rank %d' % x for x in gen.light_ranks))
    # Ranks that follow the animation (moverank.py): such a (instance, part) gets its own copy of the part when other
    # instances draw it too, as the depth command is in the mesh's list.
    zsteps = {}; gen.covers = None
    if MOVE_RANK and not gen.direct and os.environ.get('GEN_DEPTH_LAYERS', '1') == '1' and getattr(gen, 'anims', None):
        import moverank
        given = {ent_first[li] for pr in getattr(gen, 'light_pairs', ()) for li in [pr[0]] if li in ent_first}
        given |= {ii for ii, ins in enumerate(insts) if ins['obj'] in SCENE_XRANK_OBJS.get(name.lower(), ())}
        an_ = {ent_first[li]: x for li, x in gen.anims.items() if li in ent_first}; near_ = getattr(gen, 'near', 0.1); cov = None
        if os.environ.get('GEN_COVERS', '1') != '1': zsteps = moverank.plan(sys.modules[__name__], depth_layers.ctx, insts, parts, draws, mats, an_, given, near_)
        if os.environ.get('GEN_COVERS', '1') == '1':     # surfaces drawn again over a moving part closely behind them
            import coverpatch
            import facesplit                               # ... and parts of which only some faces need their steps, made two
            zsteps, cov = facesplit.plan(sys.modules[__name__], depth_layers.ctx, insts, parts, draws, mats, an_, given, near_, gen.ter, norm); gen.covers = cov
            if facesplit.plan.cuts: print('  depth layers: %d animated parts cut in two, for the faces that lie on something' % len(facesplit.plan.cuts))
        users = {}
        for d in draws: users.setdefault(d['part'], set()).add(d['inst'])
        nc_ = 0
        for (ii, pi), st_ in sorted(zsteps.items()):
            q = pi
            if users[pi] != {ii}:
                q = len(parts); parts.append(dict(parts[pi])); nc_ += 1; users[pi].discard(ii)
                for d in draws:
                    if d['inst'] == ii and d['part'] == pi: d['part'] = q
            parts[q]['zsteps'] = (gen.anims[ent_log[ii]][0], st_)
        if zsteps: print('  depth layers: %d animated parts change rank as they move (%d part copies)' % (len(zsteps), nc_))
        if cov and cov.out:
            cov.P.norm = norm
            print('  depth layers: %d bits of fixed surfaces drawn again over moving parts' % coverpatch.apply(cov.P, cov, gen.anims, ent_log)
                  + (' (left out: %s)' % ', '.join('%s %d' % (k, len(v)) for k, v in sorted(cov.odd.items())) if cov.odd else ''))
    gen.zsteps = zsteps
    miss = SCENE_SKIP_DRAWS.get(name.lower(), set()) - skipped
    if miss:      # a rule that matches nothing means the scene's numbering changed and the draw is back
        raise SystemExit('gen_disp: %s: SCENE_SKIP_DRAWS entries match no draw: %s' % (name, sorted(miss)))
    lim = int(os.environ.get('GEN_MAX_DRAWS', '0'))
    if lim: draws = draws[:lim]
    # Static backdrop domes (gen.static_backdrops) draw like a sky box. Their layers lie 300-1700 units apart at 7000-10000
    # from the camera, where one step of the PSP's 16-bit depth is ~1800-3000 units (near 0.5): the PS2's deep buffer
    # orders them, the PSP's ties, and the star sphere (drawn last of them) painted its dark texture over the atmosphere
    # and planet in patches that moved with the camera (#131). Materials used by these instances only: depth writes off
    # (GE 0xe7 ZMSK, the depth test stays on, so nearer geometry drawn earlier still covers them and later geometry still
    # draws over them), first in their group. Opaque layers go farthest first (mean world distance of their vertices from
    # the play area, the mean position of the scene's other instances: the star sphere, then the planet); blended layers
    # keep LSW1's order (a shell like the atmosphere spans near and far, so its mean distance says nothing). A material's
    # pass clones (matfix_passes, 'src') stay right after it.
    gen.sky_mats = set()
    if getattr(gen, 'static_backdrops', None):
        sky_ii = {i for i, _n, _e in gen.static_backdrops}
        def _wv(ins, v):
            m = ins['m']; return [v[0] * m[k] + v[1] * m[4 + k] + v[2] * m[8 + k] + m[12 + k] for k in range(3)]
        base_of = lambda mi: mats[mi].get('src', mi)
        used_sky, used_other = {}, set()
        for ii, ins in enumerate(insts):
            for pi in obj_parts[ins['obj']]:
                b_ = base_of(parts[pi]['mat'])
                if ii in sky_ii: used_sky.setdefault(b_, []).append((ins, pi))
                else: used_other.add(b_)
        sky = {b_: ip for b_, ip in used_sky.items() if b_ not in used_other}
        if sky:
            pts = {b_: [_wv(ins, v) for ins, pi in ip for st in parts[pi]['strips'] for v in st[::4]] for b_, ip in sky.items()}
            oth = [ins['m'][12:15] for ii, ins in enumerate(insts) if ii not in sky_ii] or [[0.0, 0.0, 0.0]]
            cen = [sum(q[k] for q in oth) / len(oth) for k in range(3)]
            dist = {b_: sum(math.dist(q, cen) for q in v) / max(1, len(v)) for b_, v in pts.items()}
            key = lambda b_: (1, mats[b_].get('ord', b_), b_) if mats[b_].get('blend') else (0, -dist[b_], b_)
            for r, b_ in enumerate(sorted(sky, key=key)):
                for mi in range(len(mats)):
                    if base_of(mi) == b_:
                        mats[mi]['ord'] = -1000 + 2 * r + (0 if mi == b_ else 1); gen.sky_mats.add(mi)
            print('  sky materials (no depth write; in draw order within their group): ' + ', '.join('%d (group %s, blend %s, %d)' % (b_, mats[b_]['group'], mats[b_].get('blend'), dist[b_]) for b_ in sorted(sky, key=key)))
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
    # GLOSSBLK (#99, see the matrix lists): instances drawing a gloss material get TT's long matrix block, whose GE loads
    # a texture matrix. Not an instance that also has a static draw in a UV-matrix material (0x1af): that material loads
    # its scroll matrix once per material block (BOOT 0x37f6c), and the texture matrix the instance's 0x83 call loaded
    # would stay for its own draw and every later one in the block. The engine rewrites only one block per instance each
    # frame (the list BOOT 0x340b4 builds from the instance's first record), so the instance cannot have a second, short
    # block either. Such an instance keeps the short block (kamino_f 6, kamino_intro2 2).
    gloss_kind = {}
    def gloss_draw(dr):
        M_ = mats[dr['mat']]
        return bool(M_.get('env')) and M_.get('sp') in (0x81, 0x83)
    if os.environ.get('GEN_GLOSSBLK', '1') == '1' and not gen.direct:
        for dr in draws:
            if gloss_draw(dr):
                gloss_kind[dr['inst']] = gloss_kind.get(dr['inst'], 0) | (4 if mats[dr['mat']]['sp'] == 0x81 else 1)
        for ii in gloss_kind:
            if gloss_kind[ii] == 5: gloss_kind[ii] = 4      # one texture matrix per instance: the 0x81 one (LSW1's gloss)
        for dr in draws:
            if not dr['dyn'] and mats[dr['mat']].get('uvmtx'): gloss_kind.pop(dr['inst'], None)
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
    B.label('t28'); [B.f32(ins.get('lod_thr', 0.0)) for ins in insts]; B.raw(bytes(16)); hptr(0x28, 't28')   # LOD chain floats (zero without GEN_LOD)
    B.label('t2c'); B.f32(20.0); B.raw(bytes(4 * ninst + 16)); hptr(0x2c, 't2c')
    # bitsets cleared by BOOT.BIN 0x102c4: sizes in 16-byte units, from #inst and #mat
    n30 = 16 * ((((ninst + 7) // 8) * 2) // 16 + 1)
    n58 = 16 * (((nmat + 7) // 8) // 16 + 1)
    B.align(16); B.label('t30'); B.raw(bytes(n30)); hptr(0x30, 't30')
    B.label('t34'); B.raw(bytes(n30)); hptr(0x34, 't34')
    B.label('t58'); B.raw(bytes(n58)); hptr(0x58, 't58')
    B.label('t5c'); B.raw(bytes(n58)); hptr(0x5c, 't5c')
    # one byte per LOGICAL instance; TT's static chain instances carry bit 3 as well (13 = 5 | 8 in blockaderunner_d)
    B.label('t48'); B.raw(bytes((4 if linsts[li]['flags'] & 0x20 else (7 if os.environ.get('GEN_CLIP', '1') == '1' else 5)) | (8 if 'lod_thr' in insts[ent_first[li]] and not linsts[li]['flags'] & 0x20 else 0) for li in range(nlog)))   # bit 1: the engine's guard-band clipper (emit.encode_mesh)
    B.align(16)   # was inside the comment above: every later table (material structs, matptrs +0x54) sat on an odd address when nlog % 4 != 0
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
        ob = linsts[ii]['obj'] if ii < nlog else 0
        cen, half = norm[ob] if ob < len(norm) else ([0, 0, 0], [1, 1, 1])
        for k in range(3): B.f32(cen[k] - half[k])
        B.f32(1.0)
        for k in range(3): B.f32(cen[k] + half[k])
        B.f32(1.0)
        for k in range(3): B.f32(cen[k])
        B.f32(math.sqrt(sum(h * h for h in half)))
        B.ptr(('instent', ent_first[ii]) if ii < nlog else None)   # entry pointer; the index below is the instance (TT: bonus_a, moseisley_a)
        if spc['tail'][1] is not None: name_fixes.append((B.here(), spc.get('name_off', spc['tail'][1])))
        B.u32(0)
        # IABL index: LSW1's IABL (version 0) has one record per animated instance (INST tail word 2 != 0),
        # in instance order; the loader (BOOT 0x25b78) turns this index into a pointer and binds the record.
        ia = sum(1 for q in linsts[:ii] if q.get('anim')) if ii < nlog and linsts[ii].get('anim') and spc.get('bind') and os.environ.get('GEN_NO_IABL') != '1' else -1
        # +0xb8 bit 1 = shown: the special draw loop (BOOT 0x14350, scenes without DISP +0x74 0x10000) draws only
        # specials with it, and show / hide (0x15f78 = LSW1 0x114e50) flips it. It starts as LSW1's INST visible flag
        # (tail word 1 bit 0): blowup debris, build pieces and templates start hidden (Negotiations A's barrel pieces,
        # door_bit*), as TT's own LSW2 scenes do (flags 4 for their deb_* / wall_bit* specials). GEN_SPECIAL_VIS=0: all shown.
        vis = ii >= nlog or linsts[ii]['flags'] & 1 or os.environ.get('GEN_SPECIAL_VIS', '1') != '1'
        if spc.get('static'): vis = False                         # drawn by the static pass (backdrops, see gen)
        B.u32(6 if vis else 4); B.ptr(('specslot', i)); B.u32(ii); B.i32(ia); B.u32(0); B.u32(0)
    hval(0x6c, len(specs)); hptr(0x70, 'specials')
    for i in range(len(specs)): B.labels[('specslot', i)] = B.here(); B.u32(0)
    B.u32(0); B.align(16)
    for ii in range(ninst): B.labels[('instent', ii)] = B.labels['insttab'] + ii * 12
    hval(0x68, sum(1 for i in linsts if not i['flags'] & 0x20))
    B.label('t80'); B.raw(bytes(416)); hptr(0x80, 't80')
    B.label('t88'); B.u32(0x00fffe00); B.raw(bytes(12 + 16 * (ninst // 128))); hptr(0x88, 't88')
    B.label('t7c'); B.u32(1); B.u32(ninst); B.raw(bytes(0x68)); hptr(0x7c, 't7c')
    B.fix.append((B.labels['t7c'] + 0x14, 't7cbuf'))
    hval(0x84, nlog)

    # ---------------- meshes ----------------
    # LSW1 scenes repeat byte-identical meshes under different parts (Bonus_A: 321 copies, 497 KB); the area arena
    # is ~5.3 MB and the level's 64-slot 0x3da00 table is allocated after the scene, so emit each mesh once and
    # point every part that uses it at the same block (GEN_DEDUP=0 restores one copy per part).
    dedup = os.environ.get('GEN_DEDUP', '1') == '1'; mesh_at = {}

    def put_mesh(pi, blk, org):
        k = (bytes(blk), org)
        if parts[pi].get('zsteps'): k = (k, pi)              # its depth command is changed in game: not shared
        if dedup and k in mesh_at and not parts[pi].get('sprite'): B.labels[('mesh', pi)] = mesh_at[k]; return
        B.align(16); base = B.here(); B.raw(blk); B.labels[('mesh', pi)] = mesh_at[k] = base + org
    # Only meshes that something draws (a 0x82 record) or a sprite table names are written. The rest were dead weight in
    # level scenes (issue #75): lower-detail LOD objects no instance uses (scene LOD is off), originals of parts that a
    # pass replaced by an edited copy (decal / depth layers), parts of hidden static instances. Nothing points at them.
    # GEN_KEEP_UNDRAWN=1 writes them all as before. Character models (gen.direct) are left as they were.
    used_parts = {d['part'] for d in draws}; zwords = []
    keep_all = gen.direct or os.environ.get('GEN_KEEP_UNDRAWN') == '1'
    for pi, p in enumerate(parts):
        if not keep_all and pi not in used_parts and not p.get('sprite'): continue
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
        if FLOATPOS: xf = emit.as_is
        # LSW2's engine discards vertices with partial alpha (a PS2 alpha of 113/128 = 226 makes the whole Dexter's
        # Diner floor vanish; 254 draws it). LSW1 gives mostly-opaque surfaces partial alpha so the reflected room
        # shows through; on PSP they would disappear, so alpha >= GEN_OPAQUE_A (PS2 scale, 0x80 = 1.0) is made
        # opaque. Faint layers (shadow/blend overlays) keep their alpha.
        # MATFIX (2026-12-08): the "discard" was the PS2 alpha test GEQUAL 0x7d + AFAIL RGB_ONLY, which the PSP has no
        # AFAIL for; ms00 now maps it, so the PS2 alpha is kept by default (GEN_OPAQUE_A=0x60 restores the old hack).
        thr = int(os.environ.get('GEN_OPAQUE_A', '0'), 0)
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
        o_ = p
        while 'like' in o_: o_ = parts[o_['like']]
        orig = o_['strips']       # a bit drawn again (coverpatch) must look the same
        cols = [v[5] for s_ in orig for v in s_]
        # all-black prelight = engine-lit (material colour). LSW1 often stores alpha 0 with it (opaque on PS2,
        # where the material decides blending), so alpha is ignored here (those floors/walls were invisible).
        if mats[p['mat']].get('shadow') and os.environ.get('GEN_SHADOW', 'alpha') == 'alpha':
            vt = 0x11e          # translucent black: 8888 colour keeps the PS2 vertex alpha
        elif all(c_[0] == 0 and c_[1] == 0 and c_[2] == 0 for c_ in cols) and M.get('fmt', 'lit') == 'lit':
            # MATFIX: only when the PS2 draws it with a lit VU program (light mode 0/1/3) or it carries a gloss/env
            # pass (matfix_passes sets fmt); black prelight under the prelit program stays black vertex colour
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
        # MATFIX: texture-matrix materials ignore TEXSCALE/TEXOFFSET (GE uses the raw UV): store the real UVs as floats
        if M.get('uvmtx') and os.environ.get('GEN_UVMTX_FLOAT', '1') == '1': vt |= 3
        orient = None
        if os.environ.get('GEN_NORMALS', 'heur') == 'heur':
            big = max(half) > float(os.environ.get('GEN_SHELL', '4.0'))
            orient = (cen, -1 if big else 1)      # environment shells face inward, props outward
        notex = mats[p['mat']]['tex'] < 0 and os.environ.get('GEN_NOTEX_TME', '0') == '1'
        pre_, post_ = matfix_blend_cmds(M, vt)       # MATFIX: PS2 blend equations the material list cannot express
        # A decal drawn after its base wins only where its 16-bit depth >= the base's (GEQUAL): with 0-3 mm between them
        # the rounding decides pixel by pixel and changes as the camera moves (the Diner's flicker). Shift the decal's
        # depth DECAL_ZBIAS steps nearer per layer for its own draw (viewport Z position, GE 0x47) and restore the
        # engine's value (32767, set once per frame with Z scale -32768 and clamp 0..65535); its position in the world is
        # unchanged. Floor reflections (depth_layers) go REFL_ZBIAS steps farther the same way.
        # (layers above the first only need to clear their neighbours' rounding: 4 steps each on top of DECAL_ZBIAS)
        r_ = max(1 if p.get('decal_front') else 0, p.get('xrank', 0))
        zb = zbias(r_) - (REFL_ZBIAS if p.get('refl_back') else 0)
        if p.get('zsteps'): zb = p['zsteps'][1][0][1]
        if zb or p.get('zsteps'):
            pre_ = [0x47 << 24 | emit.f24(ZPOS_ENGINE + zb)] + list(pre_)
            post_ = list(post_) + [0x47 << 24 | emit.f24(ZPOS_ENGINE)]
        if LIT2X and not gen.direct and M.get('fmt') == 'lit' and M.get('lit2x') and M.get('blend') != 4 and not notex:
            # LIT2X: TFUNC modulate RGBA with colour doubling for this mesh, the engine's own value (0xc9000100,
            # FUN_00037430) after it; the material colour stays on the PS2 scale (ms00.lit_doubled)
            pre_ = [0xc9010100] + list(pre_); post_ = list(post_) + [0xc9000100]
        if M.get('blend') == 4 and pre_:              # Cd*(1+As) = Cs*Cd + Cd*As with Cs = 1: white vertex RGB + TFX ADD
            p['strips'] = [[v[:5] + ((0x80, 0x80, 0x80, v[5][3]),) + v[6:] for v in s_] for s_ in p['strips']]
        # untextured prelit: the PS2 shows the vertex colour 1:1 (no texture to modulate); glass recolour and the blend-4
        # white trick are written on the doubled scale on purpose
        rgb1x = (UNTEX_1X and mats[p['mat']]['tex'] < 0 and vt not in (0x122, 0x1a2) and not glass and M.get('blend') != 4)
        # textured prelit colours above 0x80: the PS2 brightens the texture up to 2x (tex x vcol >> 7); the PSP clipped them at
        # 1.0 (factory_b / g, vader_a-c, cruiser_c, Mustafar lava). Such meshes keep the PS2 colour and draw with TFUNC colour
        # doubling (as LIT2X), unless the mesh sets its own texture function
        if (OVERBRIGHT and not rgb1x and mats[p['mat']]['tex'] >= 0 and vt not in (0x122, 0x1a2) and not glass and M.get('blend') != 4
                and not any((w >> 24) == 0xc9 for w in pre_)
                and any(max(v[5][:3]) > 0x80 for s_ in orig for v in s_)):
            rgb1x = True; pre_ = [0xc9010100] + list(pre_); post_ = list(post_) + [0xc9000100]
        if p['mat'] in gen.sky_mats:                 # sky box layer: no depth write (see gen.sky_mats), the engine's on after
            pre_ = list(pre_) + [0xe7000001]; post_ = [0xe7000000] + list(post_)
        blk, org = emit.encode_mesh(p['strips'], vt, bytes(hdr), xf, orient, notex, pre_, post_, rgb1x=rgb1x, oneside=bool(p.get('oneside')))
        put_mesh(pi, blk, org)
        if p.get('zsteps'):
            at = [o for o in range(0, len(blk) - 3, 4) if struct.unpack_from('<I', blk, o)[0] == 0x47 << 24 | emit.f24(ZPOS_ENGINE + zb)
                  and any(struct.unpack_from('<I', blk, q)[0] == 0x47 << 24 | emit.f24(ZPOS_ENGINE) for q in range(o + 4, len(blk) - 3, 4))]
            zwords.append((B.labels[('mesh', pi)] - org + at[0], p['zsteps'][0],
                           [(t, 0x47 << 24 | emit.f24(ZPOS_ENGINE + n)) for t, n in p['zsteps'][1]]))

    # SPRITES: per instance, its billboard parts (tables written after the matrix blocks)
    spr_inst = {}
    for pi, p in enumerate(parts):
        if p.get('sprite') and ('mesh', pi) in B.labels: spr_inst.setdefault(p['only_inst'], []).append(pi)
    # ---------------- matrix lists ----------------
    # GLOSSBLK (#99): an instance that draws an environment-mapped material (0x2c9 0x81/0x83, the gloss overlays) needs
    # TT's longer matrix block: header byte 1 = 4 (0x81) or 1 (0x83), two GE copies of 27 words (0x3a + 12 x 0x3b, then
    # the texture matrix 0x40 + 12 x 0x41, RET) 0x6c apart from +8, 0xdeadbeef up to +0x100, the float matrix at +0x100
    # (2157 such blocks in LSW2's scenes). Every frame the engine lists the blocks of the instances it draws (BOOT 0x340b4)
    # and FUN_00033104 writes the texture matrix of those with byte 1 & 5 (0x3fad0, rewritten with LSW1's formula by
    # l1gloss.c). With the short block (byte 1 = 0) nothing loads a texture matrix for the gloss draw: it used whatever
    # the GE held, the scrolling UV matrix of the last UV-animated material (Rescue_E's domes swept round and round).
    # GEN_GLOSSBLK=0 turns it off.
    n_gloss = 0
    for ii, ins in enumerate(insts):
        if ins['obj'] >= len(objs): continue
        cen, half = norm[ins['obj']]
        s = [h * 32768.0 / NORM for h in half]
        if FLOATPOS: s, cen = [1.0, 1.0, 1.0], [0.0, 0.0, 0.0]
        m = ins['m']
        if FLOATPOS and ins.get('mlist'): m = ins['mlist']    # a model's own draw matrix (ghg2phg: a rigid piece's box)
        # world = S(scale) * T(cen) * INST  (row-vector convention, PS2/PSP both row-major 4x3)
        R = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]; t = [m[12], m[13], m[14]]
        W = [[R[r][k] * s[r] for k in range(3)] for r in range(3)]
        T = [t[k] + sum(cen[r] * R[r][k] for r in range(3)) for k in range(3)]
        vals = [W[0][0], W[0][1], W[0][2], W[1][0], W[1][1], W[1][2], W[2][0], W[2][1], W[2][2], T[0], T[1], T[2]]
        B.align(16)
        li = ent_log[ii]
        if li in spr_inst: B.raw(bytes(0x20))   # SPRITES: ext slots A/B in front of the block (l1sprites.c)
        B.labels[('mtx', ii)] = B.here()
        gk = gloss_kind.get(ii, 0) if li not in spr_inst else 0
        if gk:      # GLOSSBLK: TT's gloss layout (texture matrix slot = identity until the engine writes it)
            n_gloss += 1; b0 = B.here()
            B.u32(0x10000000 | gk << 8); B.u32(0x08000000)
            for _ in range(2):
                B.u32(0x3a000000)
                for v in vals: B.u32(0x3b000000 | f24r(v))
                B.u32(0x40000000)
                for v in (1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0, 0, 0, 0): B.u32(0x41000000 | f24(v))
                B.u32(0x0b000000)
            while B.here() - b0 < 0x100: B.u32(0xdeadbeef)
        else:
            B.u32(0x10000000); B.u32(0x08000000)
            for _ in range(2):
                B.u32(0x3a000000)
                for v in vals: B.u32(0x3b000000 | f24r(v))
                B.u32(0x0b000000)
            B.u32(0xdeadbeef); B.u32(0xdeadbeef)
        # full-precision copy (TT's LSW2 scenes keep full floats here; only the GE words are 24-bit)
        for r in range(3):
            for k in range(3): B.f32(W[r][k])
            B.u32(0)
        for k in range(3): B.f32(T[k])
        B.f32(1.0)
        if li in spr_inst:   # SPRITES: descriptor the per-frame hook (pending/sprites/l1sprites.c) finds at block +0xc0
            B.u32(SPRITE_MAGIC); B.ptr(('sprtab', li)); B.u32(len(spr_inst[li])); B.u32(ent_first.get(ins.get('spr_clone', -1), -1) + 1)   # entry index of the base instance (= its instance index without chains)
            B.raw(bytes(0x20))                  # ext slots A/B behind it (the hook uses the pair in pb+0x40's 16 MB)
    if n_gloss: print('  gloss matrix blocks (texture matrix written every frame): %d instances' % n_gloss)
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
    # SPRITES: per instance, 48-byte entries {rel mesh origin, rel buffer A (in the mesh), rel buffer B, sprite count,
    # VU program, rel sprite records, centre xyz, 1/scale xyz} + per sprite 24 bytes {centre xyz, size xy, flags (bit 0
    # first of its VU call)} + buffer B (initially = A). Layout read by pending/sprites/l1sprites.c (L1SPR_*).
    for ii in sorted(spr_inst):
        B.align(16); B.label(('sprtab', ii))
        for pi in spr_inst[ii]:
            sp = parts[pi]['sprite']
            B.ptr(('mesh', pi)); B.ptr(('mesh', pi, 'A')); B.ptr(('sprB', pi)); B.u32(len(sp['recs'])); B.u32(sp['prog'])
            B.ptr(('sprrec', pi))
            for q in sp['cen']: B.f32(q)
            for q in sp['inv']: B.f32(q)
            B.labels[('mesh', pi, 'A')] = B.labels[('mesh', pi)] - sp['va']
        for pi in spr_inst[ii]:
            B.label(('sprrec', pi))
            for (P, Z, first) in parts[pi]['sprite']['recs']:
                for q in P: B.f32(q)
                B.f32(Z[0]); B.f32(Z[1]); B.u32(1 if first else 0)
        for pi in spr_inst[ii]:
            B.align(16); B.label(('sprB', pi)); B.raw(parts[pi]['sprite']['vbuf'])
    B.align(16)
    B.label('t7cbuf'); B.raw(bytes(4 * ninst + 16))   # runtime u32[count] buffer of the +0x7c struct
    # ZSTP: the depth commands lsw1_zsteps.c changes as an animation moves its part. Per command {u32 its offset in this
    # chunk, u16 IABL record, u16 step count}, then per step {f32 from this frame on, u32 the command}. The chunk's last 16
    # bytes point to it: 'ZSTP', u32 offset of the table, u32 number of commands, 0.
    if zwords:
        B.align(16); tab = B.here()
        for at, rec_, st_ in zwords:
            B.u32(at); B.u16(rec_); B.u16(len(st_))
            for t, w in st_: B.f32(t); B.u32(w)
        B.align(16); B.raw(b'ZSTP'); B.u32(tab); B.u32(len(zwords)); B.u32(0)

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
    gen.labels = dict(B.labels); gen.draws = draws; gen.parts = parts; gen.ent_log = ent_log; gen.lod_info = lod_info
    # PSP BNDS: one 32-byte record per instance {world centre xyz, radius, |half| xyz, 1.0}
    bn = bytearray(b'BNDS' + bytes(4) + struct.pack('<II', 0x80000001, nlog))
    for ins in linsts:    # one record per LOGICAL instance (a chain instance: its head object = the union of the chain)
        cen, half = norm[ins['obj']] if ins['obj'] < len(norm) else ([0, 0, 0], [1, 1, 1])
        bd = objs[ins['obj']].get('bounds') if ins['obj'] < len(objs) else None
        if bd: cen = [(bd[i] + bd[i + 3]) / 2 for i in range(3)]; half = [(bd[i + 3] - bd[i]) / 2 for i in range(3)]
        m = ins['m']; R = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
        wc = [m[12 + k] + sum(cen[r] * R[r][k] for r in range(3)) for k in range(3)]
        wh = [sum(abs(R[r][k]) * half[r] for r in range(3)) for k in range(3)]
        bn += struct.pack('<8f', *wc, math.sqrt(sum(h * h for h in wh)), *wh, 1.0)
    struct.pack_into('<I', bn, 4, len(bn)); gen.bnds = bytes(bn)
    return bytes(B.b), mat_recs, dict(specs=len(specs), objs=len(objs), parts=len(parts), draws=len(draws), inst=ninst, mats=nmat, groups=groups)


ALIB_FULL_MAX = int(os.environ.get('GEN_ALIB_MAX', '0x100000'), 16)   # was 0x20000 (dropped 130 animations: Factory_D / G pots, Kashyyyk_D
# boulders...); the port needs the PSP-2000's extra memory anyway, where the full libraries fit


def light_partners(src_path, gsc_bytes, c, specs, insts):
    """Force lights (LSW1 .for type 11 -> LSW2 0x8: Escape from Naboo's and Factory Fight's shooting targets, light
    switches) and the special the engine draws in their place once they are done. LSW2's Force setup (BOOT 0x1a1988,
    with 0x1a1768) names it after the light: the name up to and including its first '_', then "b" (gp-0x5be4), so
    target_a1 -> target_b; when the light is finished (0x1a3538 hides it, flag 0x100) the per-frame loop 0x1a758c draws
    that special at the light's own matrix (0x15d0c -> 0x14b58). Returns [(partner instance, [light instances])]."""
    import forcefile
    fp = os.path.splitext(src_path or '')[0] + '.for'
    if not src_path or not os.path.exists(fp) or 'NTBL' not in c: return []
    d = open(fp, 'rb').read()
    if len(d) <= 8 or d[0] <= 6: return []
    lights = {e['name'].lower() for e in forcefile.read_lsw1(d) if e['type'] == 11}
    np0 = c['NTBL'][0]; byname = {}
    for spc in specs:
        ii, no = spc['tail'][0], spc['tail'][1]
        if ii < len(insts): byname.setdefault(gsc_bytes[np0 + 0xc + no:gsc_bytes.index(b'\x00', np0 + 0xc + no)].lower(), ii)
    out = {}
    for nm in sorted(lights):
        k = nm.find(b'_'); pn = (nm[:k + 1] if k >= 0 else nm) + b'b'
        if nm in byname and pn in byname and pn != nm: out.setdefault(byname[pn], []).append(byname[nm])
    return sorted(out.items())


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


def door_loop_fix(pb, ia_, gb, gsc_path, animated):
    """LSW1's obstacle reset (0x292280, loop 0x2922e8-0x292378) clears IABL +0x50 bits 0x1 (play), 0x8 (loop) and 0x10 on
    every obj= piece of a type=door obstacle that is not ,trigger / ,anim_trigger, before the door first moves. The PSP's (0x18b094 ->
    0x1e8848) clears only 0x1 and 0x4, so such a door kept its loop: opened, its animation wrapped round for ever (open,
    shut, open: Factory_A door_1 and Factory_B door_01, #119), and the PSP's state checks skip 0x8 / 0x10 pieces
    (0x1e8b84, 0x1e86a8), so it never counted as open. 0x1 comes back: the PSP's level start (0x188880 -> 0x187e10, at
    0x188030-0x188060) sets it again on every piece whose scene record had it, which LSW1 never does, so such a door opened
    by itself (Negotiations_A field2, Kamino_C r4_door4's fields, Factory_B's droid door r2_door_06). Clear all three here as
    LSW1 does at reset; opening the door sets 0x1 (0x188408).
    pb: bytearray, ia_: its IABL chunk offset. -> ['name old->new', ...]"""
    import re
    tp = os.path.splitext(gsc_path)[0] + '.txt'
    if not gsc_path or not os.path.exists(tp): return []
    t = obstacle_fix(open(tp, 'rb').read().decode('latin-1'), gb)
    want = set()
    for b in re.findall(r'(?is)obstacle_start(.*?)obstacle_end', t):
        if not re.search(r'(?im)^[ \t]*type[ \t]*=[ \t]*door\b', b): continue
        for nm, opt in re.findall(r'(?im)^[ \t]*obj="([^"]+)"[ \t]*(,[ \t]*\w+)?', b):
            if not re.search(r'(?i)trigger', opt or ''): want.add(nm.lower().encode('latin-1'))
    return clear_play_flags(pb, ia_, gb, animated, want, 0x19)


def gadget_wait_fix(pb, ia_, gb, gsc_path, animated):
    """The same reset (0x292370) clears IABL +0x50 bit 0x1 (play) on the pieces of a type=gadget obstacle too, and only its start
    (0x2948b0: auto_start, after start_wait if it has one; its ,trigger objects; the level's own code) sets it again. The
    PSP's level start 0x187e10 sets it on each piece whose scene record had it (Force objects of type 25 / 26 excepted), so gadgets that wait ran as the area
    started (#205): Factory_D's pot fell again and again, one of Vader_A's eight plates fell 13.8 s early and the others
    never did, Kamino_C's first colour step was over before it began. Clear 0x1 on the pieces of the gadgets that wait. One
    that is auto_start without start_wait plays as soon as it is shown, in both games: its pieces keep it.
    pb: bytearray, ia_: its IABL chunk offset. -> ['name old->new', ...]"""
    import re
    tp = os.path.splitext(gsc_path)[0] + '.txt'
    if not gsc_path or not os.path.exists(tp): return []
    t = obstacle_fix(open(tp, 'rb').read().decode('latin-1'), gb)
    waits, plays = set(), set()
    for b in re.findall(r'(?is)obstacle_start(.*?)obstacle_end', t):
        if not re.search(r'(?im)^[ \t]*type[ \t]*=[ \t]*gadget\b', b): continue
        now = re.search(r'(?im)^[ \t]*auto_start\b', b) and not re.search(r'(?im)^[ \t]*start_wait[ \t]*=[ \t]*0*\.?0*[1-9]', b)
        for nm, opt in re.findall(r'(?im)^[ \t]*obj="([^"]+)"[ \t]*(,[ \t]*\w+)?', b):
            if not re.search(r'(?i)trigger', opt or ''): (plays if now else waits).add(nm.lower().encode('latin-1'))
    return clear_play_flags(pb, ia_, gb, animated, waits - plays, 0x1)


def clear_play_flags(pb, ia_, gb, animated, want, mask):
    """Clear the bits of mask in IABL +0x50 of the pieces named in want (lower-case bytes). -> ['name old->new', ...]"""
    if not want: return []
    c = {t_: (p, s_) for t_, p, s_ in chunks(gb)[0]}
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    rank = {inst: k for k, inst in enumerate(animated)}
    nrec = struct.unpack_from('<I', pb, ia_ + 8)[0]
    done = []; seen = set()
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        nm = gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower()
        if nm not in want or inst not in rank or rank[inst] >= nrec or rank[inst] in seen: continue
        seen.add(rank[inst]); o = ia_ + 16 + 96 * rank[inst] + 0x50; old = struct.unpack_from('<I', pb, o)[0]
        if old & mask:
            struct.pack_into('<I', pb, o, old & ~mask); done.append('%s %#x->%#x' % (nm.decode(), old, old & ~mask))
    return done


# IABL play flags (+0x50) set per scene and piece name, where LSW1's own value keeps a piece from ever playing on the PSP.
# maul_a right_droid_rack_b: LSW1 stores 0x10 (its mirror twin left_droid_rack_b has 5). The PSP advances an IABL anim
# only while +0x50 bit 0 is set (update ~0x31868), and showing the chain step does not set it: after the handle was
# pulled the hatch opened but the rack never slid out, and the two droids on it never left their script's Base state
# (rightdrawer.scp waits for AnimationFinished "right_droid_rack_b").
# TT's own PSP Maul_A scene stores 5 for this record (#117).
IABL_PLAY = {'maul_a': {b'right_droid_rack_b': 5}}


def iabl_play_override(pb, ia_, gb, gsc_path, animated):
    """Apply IABL_PLAY to the scene's IABL records. pb: bytearray, ia_: its IABL chunk offset. -> ['name old->new', ...]"""
    want = IABL_PLAY.get(os.path.splitext(os.path.basename(gsc_path))[0].lower())
    if not want: return []
    c = {t: (p, s) for t, p, s in chunks(gb)[0]}
    np_ = c['NTBL'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]
    rank = {inst: k for k, inst in enumerate(animated)}
    nrec = struct.unpack_from('<I', pb, ia_ + 8)[0]
    done = []
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        nm = gb[np_ + 0xc + no:gb.index(b'\x00', np_ + 0xc + no)].lower()
        if nm not in want or inst not in rank or rank[inst] >= nrec: continue
        o = ia_ + 16 + 96 * rank[inst] + 0x50; old = struct.unpack_from('<I', pb, o)[0]
        if old != want[nm]:
            struct.pack_into('<I', pb, o, want[nm]); done.append('%s %#x->%#x' % (nm.decode(), old, want[nm]))
    return done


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
    """OFF unless GEN_EJECT=1 (#26). It read LSW1's .for b5[1] as 'flies off when done' and baked a flight onto the
    anim (alib.eject): 21 Negotiations A wall vents (pan2..pan21, polySurface14150) flew out of sight. In
    LSW1 they tilt open in place and spit their studs out along the record's direction, which forcefile now writes
    to LSW2's stud direction; TT's conversions give b5[1] no flight either (Maul_A light_a1).
    Was: LSW1 Force objects that fly off when done (type 5 with the .for eject flag) have no LSW2 equivalent; their
    ALIB anim gets the flight baked on (alib.eject).
    Ejectors often share one anim (six Negotiations A panels use one swing) but fly different ways, so each gets
    its own copy appended to the ALIB table and its IABL record repointed.
    -> ({new anim index: block bytes}, {IABL record: new anim index})"""
    import forcefile, alib
    fp = os.path.splitext(gsc_path)[0] + '.for'
    if not os.path.exists(fp) or os.environ.get('GEN_EJECT') != '1': return {}, {}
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


# LSW1 vents (teleport_start blocks, #113). Both games read the block the same way, but use its 4-point spline
# differently. LSW1 (0x2757a0) holds the character at the end it entered by (p0 or p3), moves it straight to the other
# end in 2.0 s (0x3690fc) and finds the floor once, there: p1 and p2 are never stood on. The PSP (0x1823ac) walks
# p0 -> p1 into the wall, moves p1 -> p2 in 2.0 s (0x182734), then walks p2 -> p3, and on both walks sets the height
# to the floor the probe 0x13206c finds. LSW1's collision has no floor behind most vent openings (Retake_B: none
# 0.2 in), so the character dropped through, died, and left the vent locked. Here p1 / p2 are moved to VENT_EPS from
# p0 / p3 (along the original direction, at the end's height): the PSP walks stay on the opening's floor and its
# p1 -> p2 move becomes LSW1's p0 -> p3 move.
VENT_EPS = 0.05
# Ends moved outward (along p1 -> p0 / p2 -> p3) where LSW1's end leaves the PSP character stuck: the PSP does not push
# a character out of an object it lands on. Retake_D teleport_02: its p0 end lands on pad1 / f_tub_by2 (0.17 in front of
# the vent), where the character could not move; 0.25 out it walks off freely.
VENT_MARGIN = {('retake_d', 'teleport_02'): 0.25}


def vent_spline_names(txt_path):
    """spline names of the teleport_start blocks of an area .txt (comments stripped), in file order"""
    import re
    if not os.path.exists(txt_path): return []
    t = re.sub(r'//[^\n]*', '', open(txt_path, 'rb').read().decode('latin-1'))
    out = []
    for m in re.finditer(r'teleport_start(.*?)teleport_end', t, re.S | re.I):
        n = re.search(r'\bspline\s*=\s*"([^"]*)"', m.group(1), re.I)
        if n and n.group(1) not in out: out.append(n.group(1))
    return out


def sst0_splines(b):
    """{name: (offset of the first point, point count)} of a scene's SST0 (u32 count at +8; each spline u32 points,
    u32 name offset from NTBL+12, then 3 floats per point)"""
    c = {t: (p, s) for t, p, s in chunks(b)[0]}
    if 'SST0' not in c or 'NTBL' not in c: return {}
    nt = c['NTBL'][0] + 12; sp = c['SST0'][0]; n = struct.unpack_from('<I', b, sp + 8)[0]; q = sp + 16; out = {}
    for _ in range(n):
        k, no = struct.unpack_from('<II', b, q); q += 8
        out.setdefault(b[nt + no:b.index(b'\0', nt + no)].decode('latin-1'), (q, k)); q += 12 * k
    return out


def vent_plan(P, eps=VENT_EPS, margin=0.0):
    """new points for one 4-point vent spline P (list of 4 (x, y, z)); None when an end has no walk direction"""
    def unit(a, b):
        dx, dz = b[0] - a[0], b[2] - a[2]; l = math.hypot(dx, dz)
        return (dx / l, dz / l) if l > 1e-6 else None
    u = unit(P[0], P[1]); v = unit(P[3], P[2])
    if u is None or v is None: return None
    p0 = (P[0][0] - margin * u[0], P[0][1], P[0][2] - margin * u[1])
    p3 = (P[3][0] - margin * v[0], P[3][1], P[3][2] - margin * v[1])
    p1 = (p0[0] + eps * u[0], p0[1], p0[2] + eps * u[1])
    p2 = (p3[0] + eps * v[0], p3[1], p3[2] + eps * v[1])
    return [p0, p1, p2, p3]


def vent_splines(pb, gsc_path, log=print):
    """Rewrite the vent splines of a converted scene (see VENT_EPS). Same SST0 size. Returns (scene, changes)."""
    area = os.path.splitext(os.path.basename(gsc_path))[0].lower()
    names = vent_spline_names(os.path.splitext(gsc_path)[0] + '.txt')
    if not names: return pb, []
    sp = sst0_splines(pb); pb = bytearray(pb); changes = []
    for n in names:
        if n not in sp: log('  vent spline %s: not in the scene' % n); continue
        q, k = sp[n]
        if k != 4: log('  vent spline %s: %d points, left alone (the engine only accepts 4)' % (n, k)); continue
        P = [struct.unpack_from('<3f', pb, q + 12 * i) for i in range(4)]
        N = vent_plan(P, margin=VENT_MARGIN.get((area, n.lower()), 0.0))
        if N is None:
            log('  vent spline %s: an end point sits on its walk point (no direction), left alone' % n); continue
        for i in range(4): struct.pack_into('<3f', pb, q + 12 * i, *N[i])
        changes.append((n, P, N))
        log('  vent spline %s: %s -> %s' % (n, ' '.join('(%.2f,%.2f,%.2f)' % p for p in P),
                                          ' '.join('(%.2f,%.2f,%.2f)' % p for p in N)))
    return bytes(pb), changes


def build_scene(gsc_path, template_psc, out_path, near=0.1):
    """Replace MS00 + DISP (+TST0 converted) of a template PSP scene with ones generated from a PS2 scene.
    Other chunks (NTBL, SST0, INID, PORT, BNDS, IABL, TAS0, ALA3, DNO2) come from the template for now.
    near: the near clip distance the area is played with."""
    import tst0
    gen.near = near
    from nu20 import replace_chunk
    gb = open(gsc_path, 'rb').read(); pb = open(template_psc, 'rb').read()
    gc = {t: (p, s) for t, p, s in chunks(gb)[0]}
    fnames = force_names(gsc_path) | obstacle_names(gsc_path)
    disp_b, mat_recs, info = gen(gb, os.path.basename(gsc_path), keep_names=fnames, src_path=gsc_path)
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
    pb, _ = vent_splines(pb, gsc_path)                 # LSW1 vents: PSP walks stay on the openings' floor (#113)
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
            fx = door_loop_fix(pb, ia_, gb, gsc_path, animated)
            if fx: print('  door anims: play / loop / 0x10 cleared:', ' '.join(fx))
            fx = gadget_wait_fix(pb, ia_, gb, gsc_path, animated)
            if fx: print('  waiting gadget anims: play cleared:', ' '.join(fx))
            fx = iabl_play_override(pb, ia_, gb, gsc_path, animated)
            if fx: print('  anim play flags overridden:', ' '.join(fx))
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
        ms_ps2 = bytearray(gb[gp:gp + gs]); n0 = struct.unpack_from('<I', ms_ps2, 8)[0]
        cl = getattr(gen, 'clones', [])
        if cl:   # draw-order copies of materials (order_decals): appended PS2 records, own group
            assert [c[0] for c in cl] == list(range(n0, n0 + len(cl))), 'material copies must follow the originals'
            ms_ps2 = ms_ps2[:16 + n0 * 464]
            for mi, src, g in cl:
                e = bytearray(gb[gp + 16 + src * 464: gp + 16 + (src + 1) * 464]); struct.pack_into('<h', e, 0x1a8, g)
                ms_ps2 += e
            struct.pack_into('<I', ms_ps2, 8, n0 + len(cl))
        pb = replace_chunk(pb, 'MS00', ms00.convert(bytes(ms_ps2), mp_, stats=matfix_stats(bytes(ms_ps2), gb, gc), lit2x=LIT2X))   # MATFIX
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


# ---------------------------------------------------------------- MATFIX (2026-12-08, material audit)
def matfix_stats(ms_ps2, gb, gc, parts=None):
    """Per material of the (clone-extended) PS2 MS00 chunk: the alpha the PS2 alpha test sees, for ms00.convert.
    v = (min, max) PS2-scale vertex alpha over all parts (after the glass/shadow/opaque rewrites of _gen_core, which
    skip parts that no draw uses (issue #75); those still count, unrewritten: MS00 stays byte-identical to
    before in all 138 scenes, while leaving them out would change Kamino_D's and Dogfight_A's; LSW1 bakes the
    material alpha into the vertex alpha, lit parts included),
    t = {texel alpha: count} of the material's texture (None = untextured). Materials with no emitted part: v None."""
    import tst0
    parts = gen.parts if parts is None else parts
    n = struct.unpack_from('<I', ms_ps2, 8)[0]
    try:
        tp, ts = gc['TST0']; tex_a = tst0.texel_alphas(gb[tp:tp + ts])
    except Exception:
        tex_a = []
    vr = {}
    for p in parts:
        al = [v[5][3] for s_ in p.get('strips') or () for v in s_]
        if not al: continue
        lo, hi = vr.get(p['mat'], (999, -1)); vr[p['mat']] = (min(lo, min(al)), max(hi, max(al)))
    out = []
    for i in range(n):
        t = struct.unpack_from('<i', ms_ps2, 16 + i * 464 + 0x1a4)[0]
        out.append(dict(v=vr.get(i), t=(tex_a[t] if 0 <= t < len(tex_a) else None) if t >= 0 else None,
                        split=getattr(gen, 'matfix', {}).get(i)))
    return out


def matfix_blend_cmds(M, vt):
    """MATFIX-BLEND: GE commands placed in the mesh list (after the material list's state) for the PS2 ALPHA equations the
    PSP material builder has no mode for (FUN_00037430 only knows 1, 2, 3 = Cd*(1-Cs), 6). ms00 keeps ABE and the
    alpha test on (3 stays, 4 -> 2, 5 -> 1); these replace only the blend equation for this mesh:
      3  PS2 0x42 Cd - Cs*As   -> GE 0xdf0002a2 (src SRCALPHA, dst FIX, reverse subtract) + FIXB ffffff
      4  PS2 0x49 Cd*As + Cd   -> GE 0xdf000020 (src DST_COLOR, dst SRCALPHA, add) with Cs = 1: TFX ADD on white
                                  vertex colour (0xc9000104; the next material list rewrites 0xc9)
      5  PS2 0x46 Cd - Cd*As   -> GE 0xdf00003a (src FIX 0, dst INVSRCALPHA, add) + FIXA 000000
    Not used for meshes that also carry a 0x168 gloss pass (the shared mesh would override that pass too) or without
    vertex colour (blend 4 needs Cf = white)."""
    b = M.get('blend')
    split = getattr(gen, 'matfix', {})
    if os.environ.get('GEN_BLEND_CMDS', '1') != '1' or any(split.get(pm) != 'B' for pm in M.get('passes', ())):
        return (), ()       # an overlay pass shares this mesh; split B passes share the blend, so they are fine
    if b == 3: return (0xdf0002a2, 0xe1ffffff), ()
    if b == 5: return (0xdf00003a, 0xe0000000), ()
    if b == 4 and (vt >> 2) & 7: return (0xc9000104, 0xdf000020), (0xc9000100,)
    return (), ()


def matfix_passes(gb, c, mats, parts, obj_parts=None):
    """MATFIX-OVERLAY / MATFIX-SPLIT (2026-12-08). Runs in gen() after order_decals, before gen.clones is taken.
    * Overlay (MATFIX-OVCOPY): PS2 0x168 (1-based) links a material to a second-pass material; in LSW1 always a 0x1c5
      0x81 gloss material (318 links) that no part uses itself. TT's PSP scenes draw such a base mesh again as one more
      instance part in the linked material's block (dooku_intro inst 6: mats [2, 47]). The PS2 second pass runs the
      linked material's VU program 0x3161c0 (light mode 1) on the base vertices: entry 788 (MSCAL 768) writes ONE
      colour for every vertex, VU 19 = FTOI0(material 0x180/0x184/0x188/0x1a0 * 128) (FUN_00141dc8), sent PACKED (low
      8 bits per channel), and ST = n x (R^ x M) + row3 from the vertex normal (q0.w, q1.zw) - it never reads the
      prelight or the scene lights. The base pass keeps its own colours (prelight + vertex alpha), so one mesh cannot
      serve both: every overlay gets its own part (copy of the base strips, VU19 colour, PS2 data normals), appended
      to the object after the base part. The base keeps its own vertex format.
    * Split: a textured material whose PS2 test (GEQUAL/LEQUAL/... ref, AFAIL FB_ONLY/RGB_ONLY) passes for part of
      its pixels: pass A = the material itself (PS2 test, depth write), pass B = an appended copy (complementary test,
      no depth write, ms00 via matfix_stats 'split'), ordered right after A in its group. Together = the PS2 result.
    * Vertex format: 'lit' (normals, no colour) for PS2 light modes 0/1/3 and overlay bases, else 'prelit' (the PS2
      prelit VU program 0x312d40 never reads the light registers 12-17/20 nor uses the material colour: black
      prelight is drawn black with its vertex alpha). The glass recolour is superseded."""
    import tst0, ms00
    mp = c['MS00'][0]; n0 = struct.unpack_from('<I', gb, mp + 8)[0]
    rec = lambda i: gb[mp + 16 + i * 464: mp + 16 + (i + 1) * 464]
    try:
        tp, ts = c['TST0']; tex_a = tst0.texel_alphas(gb[tp:tp + ts])
    except Exception:
        tex_a = []
    vr = {}
    for p in parts:
        al = [v[5][3] for s_ in p['strips'] for v in s_]
        if al:
            lo, hi = vr.get(p['mat'], (999, -1)); vr[p['mat']] = (min(lo, min(al)), max(hi, max(al)))
    for mi in range(len(mats)):
        M = mats[mi]; src = M.get('src', mi)
        if src >= n0: continue
        g = rec(src); a = struct.unpack_from('<I', g, 0x16c)[0]; a2 = struct.unpack_from('<I', g, 0x170)[0]
        tex = struct.unpack_from('<i', g, 0x1a4)[0]; atst = (a >> 20) & 7
        M['glass'] = False
        passes = []
        M['fmt'] = 'lit' if (a >> 16) & 3 != 2 else 'prelit'
        M['lit2x'] = ms00.lit_doubled(g)                        # LIT2X: drawn with TFUNC colour doubling
        # MATFIX-OVSHARE: links to other second-pass materials (LSW1: 0x1c5 0x86 water ripple VU 0x322010, 0x87 =
        # prelit 0x312d40) read the base vertices as they are (prelight colour, UV): the base mesh serves both passes
        # (extra draw of the same mesh) unless the base needs its own blend commands in the mesh (then a plain copy)
        link = struct.unpack_from('<I', g, 0x168)[0]
        if (0 < link <= n0 and rec(link - 1)[0x1c5] not in (0x81, 0x83) and a & 15 not in (3, 4, 5)
                and os.environ.get('GEN_OVERLAY', '1') == '1'):
            passes.append(link - 1)
        if (a & 15 and tex >= 0 and a2 & 3 in (1, 3) and atst in (2, 3, 5, 6) and g[0x1c5] not in (0x81, 0x83)
                and 0 <= tex < len(tex_a) and os.environ.get('GEN_SPLIT', '1') == '1'):
            cls, _ = ms00.alpha_class(dict(v=vr.get(mi), t=tex_a[tex]), ms00.GS_ATST[atst], (a >> 23) & 0xff)
            if cls == 'mixed':
                B = dict(M); B['src'] = src; B['ord'] = M.get('ord', mi) + 0.5; B.pop('passes', None)
                mats.append(B); nb = len(mats) - 1
                passes.insert(0, nb); gen.matfix[mi] = 'A'; gen.matfix[nb] = 'B'
        if passes: M['passes'] = passes
    if os.environ.get('GEN_OVERLAY', '1') == '1' and obj_parts is not None:
        matfix_overlay_copies(gb, c, mats, parts, obj_parts)


def matfix_overlay_copies(gb, c, mats, parts, obj_parts):
    """MATFIX-OVCOPY: one more part per base part whose (source) material links (PS2 0x168) to a 0x81/0x83 material:
    same strips, every vertex coloured with the PS2 VU 19 value of the linked material, PS2 data normals (7th vertex
    element, from geom), material = the linked one. Inserted after the base part in its object."""
    mp = c['MS00'][0]; n0 = struct.unpack_from('<I', gb, mp + 8)[0]
    rec = lambda i: gb[mp + 16 + i * 464: mp + 16 + (i + 1) * 464]
    st = gen.matfix_ov = dict(copies=0, no_normals=0, links=set())
    for pi in range(len(parts)):
        P = parts[pi]
        if not P.get('strips') or P.get('ovbase') is not None: continue
        src = mats[P['mat']].get('src', P['mat'])
        if src >= n0: continue
        link = struct.unpack_from('<I', rec(src), 0x168)[0]
        if not 0 < link <= n0: continue
        L = link - 1; g = rec(L)
        if g[0x1c5] in (0x81, 0x83):
            # FUN_00141dc8: VU19 = (r, g, b, 0x1a0 alpha) * 128; VU FTOI0 truncates; GIF PACKED RGBA keeps bits 0-7
            col = tuple(int(x * 128.0) & 0xff for x in struct.unpack_from('<3f', g, 0x180) + struct.unpack_from('<f', g, 0x1a0))
            strips = [[v[:5] + (col,) + v[6:] for v in s_] for s_ in P['strips']]
        elif struct.unpack_from('<I', rec(src), 0x16c)[0] & 15 in (3, 4, 5):
            strips = [list(s_) for s_ in P['strips']]      # OVSHARE exception: the base mesh carries blend commands
            mats[L]['fmt'] = mats[P['mat']].get('fmt', 'lit')
        else:
            continue                                         # OVSHARE: extra draw of the base mesh (passes)
        st['no_normals'] += sum(1 for s_ in strips for v in s_ if len(v) < 7)
        if g[0x1c5] in (0x81, 0x83): mats[L]['fmt'] = 'prelit'
        mats[L]['glass'] = False; mats[L]['env'] = g[0x1c5] in (0x81, 0x83)
        parts.append(dict(P, mat=L, strips=strips, ovbase=pi)); q = len(parts) - 1
        lst = obj_parts[P['obj']]
        lst.insert(lst.index(pi) + 1 if pi in lst else len(lst), q)
        st['copies'] += 1; st['links'].add(L)


if __name__ == '__main__':
    build_scene(*sys.argv[1:4])

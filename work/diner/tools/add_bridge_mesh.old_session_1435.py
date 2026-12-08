"""Copy the Endor A wooden walkway (special "bridge_01") into the hub scene as a new, always-drawn, static, flat object.

usage: python add_bridge_mesh.py <hub map.psc> <endor_a.psc> <out map.psc>
           [--x 67.75] [--z -1.65] [--y Y] [--yaw 0] [--length 1.88] [--width W] [--ter map.ter] [--no-flatten]
           [--debug-no-new-draws] [--debug-data-only] [--in-group]

Offline file work only.  Run it AFTER add_bridge.py (it keeps NTBL/SST0 byte for byte).

Chunks that change: TST0 (+3 textures), MS00 (+3 materials), DISP (see below).  Everything else is copied untouched.

What is copied (all from Endor A, special bridge_01 -> its INST -> 3 parts):
  * 3 mesh blocks (GE lists + s16 vertices, copied verbatim; only the world matrix is new),
  * 3 PSP materials (MS00 724-byte records, only the texture index is re-pointed),
  * 3 textures (TST0 records + pixel/CLUT data copied verbatim, appended after the hub's textures).

How the DISP master list really works (BOOT 0x30970 loader, 0x13124 / 0x13030 per-frame builders):
  * the list is executed by the GE.  A material group is a chain of blocks [85 87 87 80 8b {83 82}*]: 0x85 is BASE+JUMP that the
    engine arms (jump over the block, to the next block's 0x85) or disarms (NOP) every frame from the "material used" bitsets,
    0x80 CALLs the material's GE list, 0x8b is a BASE+JUMP whose target the engine fills in only when the material has draws
    queued by visible instances; the 0x83/0x82 pairs behind it are NOP *anchors* (matrix list / mesh pointers, found by record
    index from the instance tables); the engine emits the real BASE+CALL draws into per-material runtime buffers.
  * the loader converts every record up to 0x8e in place: rel pointer -> absolute (byte 2 + low 24 bits of word 1), GE command
    bytes 3 / 7 are kept as written in the file; 0x80 builds the material GE list, 0x82 converts the mesh list, 0x83 patches the
    matrix list head.  Records behind the 0x8e are not converted.
  * THE BUG of the first version: its chain [87 87 80 8b 83 82] x 3 was spliced in front of the last group's RET and the old
    block's skip jump was re-pointed at it.  So it ran EVERY frame, and its 0x8b is "BASE 0 + JUMP 0" (the engine patches that
    only for materials with queued instance draws): the GE jumped to address 0 and the display list died -> black screen.
    (Its 0x83/0x82 records were also copied as NOP anchors, so nothing would have been drawn anyway, and there is no instance.)

How it is hooked in now (nothing in the master list moves, no record index changes):
  * the end record 0x8e is replaced by 10 records [80 83 82] x 3 (BASE+CALL material / matrix list / mesh, i.e. exactly what the
    engine itself emits for a draw) + a BASE+JUMP back to the old head of the last group (id 32767), then a new 0x8e.  The room
    comes from the source-path string behind the list (debug string, moved to the end of DISP, header +0 re-pointed).
  * the last group's first-record pointer (+4) now starts at the new records, so they run once per frame in front of that
    group's normal chain, no matter which materials are armed.  No 0x8b, no 0x85 guard needed.
  * 3 material structs (0x44 bytes, own dummy 0x85/0x8b that are never in a chain) + matptrs table (relocated, +3), header material
    count +3.  The last group's material range is NOT extended (use --in-group to extend it): the engine never walks the new materials.
  * NO new instance / special / BNDS / INID / PORT entry: nothing can cull or animate the object.
  * cross-chunk relative pointers (0x80 -> MS00, special names -> NTBL) are recomputed from final file positions.  If the
    input still carries the +96 byte DISP shift left by add_bridge.py this is repaired.
Debug bisection:  --debug-data-only = textures/materials/structs/meshes appended but no master-list change at all (loader never
  sees the new data);  --debug-no-new-draws = the 10 records are present (loader converts material/mesh/matrix) but their GE
  commands are NOPs (executes nothing).
"""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'), '/tmp/dl/LSW1-PSP/tools'):
    if os.path.isdir(p): sys.path.insert(0, p); break
import nu20, disp, tst0

MAT = 724
NEWMAT = 3
S0 = 8                       # DISP chunk offset of "s0"


# ----------------------------------------------------------------------------------------------- small helpers
def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def i32(b, o): return struct.unpack_from('<i', b, o)[0]
def rp(d, o):
    v = i32(d, o); return o + v if v else None
def a16(n): return (n + 15) & ~15
def f24(x): return struct.unpack('<I', struct.pack('<f', x))[0] >> 8


def rec_bytes(t, b1, base, cmd, rel):
    v = rel & 0xffffffff
    return bytes([t, b1, v >> 24, base, v & 0xff, (v >> 8) & 0xff, (v >> 16) & 0xff, cmd])


def rec_rel(r):
    v = (r[2] << 24) | (r[6] << 16) | (r[5] << 8) | r[4]
    return v - (1 << 32) if v >= 0x80000000 else v


def opt(name, default=None, cast=float):
    a = sys.argv
    return cast(a[a.index(name) + 1]) if name in a else default


def chunk_map(b):
    return {t: (p, s) for t, p, s in nu20.chunks(b)[0]}


# ----------------------------------------------------------------------------------------------- source extraction
class Src:
    """bridge_01 of an Endor-like scene: parts (material idx, mesh block bytes, origin offset), matrix, textures."""

    def __init__(self, b):
        cm = chunk_map(b); self.b = b; self.cm = cm
        dp, ds = cm['DISP']; d = self.d = b[dp:dp + ds]
        np_ = cm['NTBL'][0]
        n = u32(d, S0 + 0x6c); sp = rp(d, S0 + 0x70)
        sel = None
        for i in range(n):
            r = sp + i * 0xd0; q = rp(d, r + 0xb4)
            if q is not None:
                qa = dp + q; nm = b[qa:b.index(0, qa)]       # name lives in NTBL (other chunk): use file offsets
                if nm == b'bridge_01': sel = (i, r)
        if sel is None: raise SystemExit('bridge_01 special not found in source')
        self.spec_index, r = sel
        self.m_inst = struct.unpack_from('<16f', d, r)
        self.bmin = struct.unpack_from('<3f', d, r + 0x80); self.bmax = struct.unpack_from('<3f', d, r + 0x90)
        ii = u32(d, r + 0xc0)
        R = self.R = disp.records(d)
        ent = rp(d, S0 + 0x14) + ii * 12
        cnt = u32(d, ent); mats = rp(d, ent + 4); recs = rp(d, ent + 8)
        self.parts = []
        for k in range(cnt):
            mi = u32(d, mats + 4 * k); ri = u32(d, recs + 4 * k)
            assert R[ri - 1]['type'] == 0x83 and R[ri]['type'] == 0x82
            mo = R[ri]['tgt']; mtx = R[ri - 1]['tgt']
            m = disp.decode_mesh(d, mo)
            end = mo + 4 + 4 * len(m['words'])
            blk = bytes(d[m['hdr']:end])
            self.parts.append(dict(mat=mi, blk=blk, org=mo - m['hdr'], mtx=mtx, vtype=m['vtype'], mesh=m,
                                   ncount=sum(len(v) for _, v in m['strips'])))
            # blocks must be self contained: header pointers (+4,+8,+0x10,+0x18,+0x20) stay inside the block
            for o in (4, 8, 0x10, 0x18, 0x20):
                v = i32(blk, o)
                assert v == 0 or 0 <= o + v < len(blk), 'mesh header pointer leaves the block'
        assert len({p['mtx'] for p in self.parts}) == 1, 'parts use different matrices'
        self.mtx = self.parts[0]['mtx']
        # matrix list: 2 x (BASE JUMP 0x3a + 12 x 0x3b + RET), deadbeef x2, 3 rows of 4 floats, (T, 1.0)
        assert u32(d, self.mtx + 120) == 0xdeadbeef
        self.W = struct.unpack_from('<16f', d, self.mtx + 128)
        # object space: world = (cen + p/32768*half) . M + t  with the special's own bounds as cen/half source
        h0 = self.parts[0]
        # centre/half-extent of the object as written into the mesh header (floats before the vertex data)
        hdr = h0['blk']
        ptr = 4 + i32(hdr, 4)                 # +4 -> bounds floats {half xyz, cen xyz}
        self.half = struct.unpack_from('<3f', hdr, ptr)
        self.cen = struct.unpack_from('<3f', hdr, ptr + 12)
        # textures / materials
        mp, ms = cm['MS00']; tp, ts = cm['TST0']
        self.mats = []; self.texs = []
        T = tst0.parse_psp(b[tp:tp + ts]); self.tchunk = b[tp:tp + ts]
        order = []
        for p in self.parts:
            m = bytearray(b[mp + 16 + p['mat'] * MAT: mp + 16 + (p['mat'] + 1) * MAT])
            t = struct.unpack_from('<i', m, 0x2a8)[0]
            assert t >= 0
            if t not in order: order.append(t)
            self.mats.append((m, t))
        self.tex_order = order
        self.tex_raw = []
        for t in order:
            tx = T[t]
            assert 'raw' in tx or tx.get('bpp'), 'texture format'
            rec = struct.unpack_from('<10I', self.tchunk, 12 + t * 40)
            hdr_ = tx['hdr']
            nxt = [x['hdr'] for x in T if x['hdr'] > hdr_]
            end = min(nxt) if nxt else len(self.tchunk)
            clutabs = 12 + t * 40 + 36 + struct.unpack_from('<i', self.tchunk, 12 + t * 40 + 36)[0]
            self.tex_raw.append((bytes(self.tchunk[hdr_:end]), clutabs - hdr_, rec, tx['w'], tx['h']))

    def plank_part(self):
        """the walking surface = the part with the largest top-down (x,z) triangle area (rails/posts/ropes are thin)"""
        best, area = None, -1.0
        for part in self.parts:
            pts = self.object_points(part); k = 0; a = 0.0; i = 0
            for prim, vs in part['mesh']['strips']:
                q = pts[i:i + len(vs)]; i += len(vs)
                for j in range(len(q) - 2):
                    (x0, _, z0), (x1, _, z1), (x2, _, z2) = [(r[0], 0, r[2]) for r in q[j:j + 3]]
                    a += abs((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / 2
            if a > area: best, area = part, a
        return best

    def vertex_spans(self, part):
        """[(block offset of first vertex, count, vertex size, pos field offset)] per strip (same walk as disp.decode_mesh)"""
        blk, org = part['blk'], part['org']; j = org + 4; vt = None; va = None; out = []
        while True:
            x = u32(blk, j); j += 4; c = x >> 24; a = x & 0xffffff
            if c == 0x12: vt = a
            elif c == 0x01: va = org + ((a - (1 << 24)) if a & 0x800000 else a)
            elif c == 0x04:
                n = a & 0xffff; vsz, F = disp.vlayout(vt)
                assert (vt >> 7) & 3 == 2, 'positions are not s16'
                out.append((va, n, vsz, F['p'][0])); va += n * vsz
            elif c == 0x0b: break
        return out

    def flatten(self, bin_w=0.25):
        """Remove the plank sag: shift every vertex's y by -(plank centre line at its x - mean), re-normalise y."""
        plank = self.plank_part()
        bins = {}
        for q in self.object_points(plank): bins.setdefault(round(q[0] / bin_w), []).append(q[1])
        ks = sorted(bins); hx = [k * bin_w for k in ks]; hy = [(min(bins[k]) + max(bins[k])) / 2 for k in ks]
        hm = sum(hy) / len(hy)

        def h(x):
            if x <= hx[0]: return hy[0]
            for i in range(1, len(hx)):
                if x <= hx[i]: return hy[i - 1] + (hy[i] - hy[i - 1]) * (x - hx[i - 1]) / (hx[i] - hx[i - 1])
            return hy[-1]
        newy = []                                                  # per part: [(addr, y)]
        lo, hi = 1e9, -1e9
        for part in self.parts:
            blk = part['blk']; lst = []
            for va, n, vsz, po in self.vertex_spans(part):
                for k in range(n):
                    a = va + k * vsz + po
                    px, py, pz = struct.unpack_from('<3h', blk, a)
                    qx = self.cen[0] + px / 32768.0 * self.half[0]; qy = self.cen[1] + py / 32768.0 * self.half[1]
                    qy -= h(qx) - hm
                    lst.append((a, qy)); lo = min(lo, qy); hi = max(hi, qy)
            newy.append(lst)
        cy = (lo + hi) / 2; hh = (hi - lo) / 2 * 32768.0 / 32443.0
        for part, lst in zip(self.parts, newy):
            blk = bytearray(part['blk'])
            for a, qy in lst:
                v = int(round((qy - cy) / hh * 32768.0)); struct.pack_into('<h', blk, a + 2, max(-32767, min(32767, v)))
            ptr = 4 + i32(blk, 4)
            struct.pack_into('<f', blk, ptr + 4, hh); struct.pack_into('<f', blk, ptr + 12 + 4, cy)
            part['blk'] = bytes(blk)
            part['mesh'] = disp.decode_mesh(part['blk'], part['org'])
        ptr = 4 + i32(self.parts[0]['blk'], 4)
        self.half = struct.unpack_from('<3f', self.parts[0]['blk'], ptr); self.cen = struct.unpack_from('<3f', self.parts[0]['blk'], ptr + 12)
        self.flat_profile = (hx, hy)

    def object_points(self, part):
        """object-space float vertices (x,y,z,u,v,...) of a part"""
        out = []
        for prim, vs in part['mesh']['strips']:
            for v in vs:
                out.append(tuple(self.cen[i] + v[i] / 32768.0 * self.half[i] for i in range(3)) + tuple(v[3:]))
        return out


# ----------------------------------------------------------------------------------------------- placement
def mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def plan_transform(src, x0, y0, z0, yaw, length, width):
    """returns (A 3x3 row-vector matrix, t) mapping source object space to hub world, plus report numbers"""
    M = src.m_inst
    sc = [math.sqrt(sum(M[r * 4 + k] ** 2 for k in range(3))) for r in range(3)]       # instance scale (rows)
    pts = [p for part in src.parts for p in src.object_points(part)]
    xmin = min(p[0] for p in pts); xmax = max(p[0] for p in pts)
    zmin = min(p[2] for p in pts); zmax = max(p[2] for p in pts)
    sx = length / (xmax - xmin) if length else sc[0]
    sy = sc[1]
    sz = (width / (zmax - zmin)) if width else sc[2]
    # planks = the part with the widest footprint: used to flatten (shear y with x) and to find the deck top
    plank = src.plank_part()
    pp = src.object_points(plank)
    a = 0.0
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    # object -> local walkway frame (u along the walkway, y up, v across): rotate 180deg about y (object -x -> +u),
    # scale, shear
    Aflat = [[-sx, -sy * a, 0.0], [0.0, sy, 0.0], [0.0, 0.0, -sz]]
    Ryaw = [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]
    A = mat_mul(Aflat, Ryaw)

    def loc(p):                                              # local flat coordinates (before centring)
        return tuple(sum(p[i] * Aflat[i][k] for i in range(3)) for k in range(3))
    L = [loc(p) for p in pts]
    umin = min(q[0] for q in L); vc = (min(q[2] for q in L) + max(q[2] for q in L)) / 2
    ytop = max(loc(p)[1] for p in pp)
    o = (umin, ytop, vc)
    # world = pivot + (local - o) . Ryaw
    t = tuple((x0, y0, z0)[k] - sum(o[i] * Ryaw[i][k] for i in range(3)) for k in range(3))
    info = dict(scale=(sx, sy, sz), natural_scale=sc, shear=a, obj_extent=(xmax - xmin, zmax - zmin),
                plank_part=src.parts.index(plank))
    # residual curvature of the planks after the shear (object units * sy)
    bins = {}
    for p in pp: bins.setdefault(round(p[0] * 4), []).append(p[1])
    cl = [(min(v) + max(v)) / 2 for v in bins.values()]
    info['plank_residual'] = (max(cl) - min(cl)) * sy          # centre-line height variation along the planks
    return A, t, info


# ----------------------------------------------------------------------------------------------- matrix list
def matrix_list(src_d, mtx, W, T):
    """192-byte copy of the source matrix list with new W (3x3 rows) and T"""
    b = bytearray(src_d[mtx:mtx + 0xc0])
    vals = [W[0][0], W[0][1], W[0][2], W[1][0], W[1][1], W[1][2], W[2][0], W[2][1], W[2][2], T[0], T[1], T[2]]
    for base in (8, 8 + 56):
        assert u32(b, base) == 0x3a000000 and u32(b, base + 52) == 0x0b000000
        for k, v in enumerate(vals): struct.pack_into('<I', b, base + 4 + 4 * k, 0x3b000000 | f24(v))
    assert u32(b, 120) == 0xdeadbeef
    raw = [W[0][0], W[0][1], W[0][2], 0.0, W[1][0], W[1][1], W[1][2], 0.0, W[2][0], W[2][1], W[2][2], 0.0,
           T[0], T[1], T[2], 1.0]
    struct.pack_into('<16f', b, 128, *raw)
    return bytes(b)


# ----------------------------------------------------------------------------------------------- TST0 / MS00 append
def append_tst0(chunk, texraws):
    """chunk: hub TST0 bytes (16-aligned in file).  Adds records after the existing ones; all old data moves by `grow`."""
    n = u32(chunk, 8)
    k = len(texraws); grow = (40 * k + 15) & ~15              # k new records, padded so the data stays 16-aligned
    out = bytearray(chunk[:12 + n * 40]) + bytes(grow) + bytearray(chunk[12 + n * 40:])
    for i in range(n):                                         # field-relative pointers: target moved by +48
        ra = 12 + i * 40
        r = list(struct.unpack_from('<10I', out, ra))
        for k in (7, 8, 9):
            v = r[k] - (1 << 32) if r[k] >= 1 << 31 else r[k]
            r[k] = (v + grow) & 0xffffffff
        struct.pack_into('<10I', out, ra, *r)
    first_new = n
    for j, (raw, clutoff, rec, w, h) in enumerate(texraws):
        assert len(out) % 16 == 0
        hdr = len(out); out += raw; out += bytes((-len(out)) % 16)
        ra = 12 + (first_new + j) * 40
        r = list(rec)
        r[7] = (hdr - (ra + 28)) & 0xffffffff; r[8] = (hdr - (ra + 32)) & 0xffffffff
        r[9] = (hdr + clutoff - (ra + 36)) & 0xffffffff
        struct.pack_into('<10I', out, ra, *r)
    struct.pack_into('<4sII', out, 0, b'TST0', len(out), n + len(texraws))
    return bytes(out), n


def append_ms00(chunk, file_off, recs):
    n = u32(chunk, 8)
    out = bytearray(chunk[:16 + n * MAT])
    for r in recs: out += r
    out += bytes((-(file_off + len(out))) % 16)
    struct.pack_into('<I', out, 4, len(out)); struct.pack_into('<I', out, 8, n + len(recs))
    return bytes(out), n


# ----------------------------------------------------------------------------------------------- DISP rewrite
NREC = 10          # new master records: [80 83 82] x 3 + one BASE/JUMP back to the old chain head (the end record moves behind them)


def rewrite_disp(hub, src, A, t, new_tex0, new_mat0, mp_new, dp_new, np_, shift, mode='full', in_group=False):
    """mode: 'full' (live draw records), 'nodraw' (same records, GE commands blanked to NOPs: loader still converts everything),
    'data' (no master-record change at all: only appended data + the 3 new material structs)."""
    cm = chunk_map(hub); dp, ds = cm['DISP']; mp, ms = cm['MS00']
    d = bytearray(hub[dp:dp + ds]); od = bytes(d)
    R = disp.records(od); L0 = R[0]['at']; NR = len(R)
    assert R[-1]['type'] == 0x8e
    E = R[-1]['at']                                       # the end record: new records are written from here on
    nmat = u32(od, S0 + 0x4c)
    g = rp(od, S0 + 0x64); ng = u32(od, S0 + 0x60)
    last = g + (ng - 1) * 0x24
    head = rp(od, last + 4)                               # first record (a 0x85) of the last group's chain
    lists = mode != 'data'
    # ---- the master list stays where it is (the engine and the loader use s0+8 / record indices; nothing is shifted).
    #      the 10 new records + the end record take the room of the source-path string behind the list, which moves.
    if lists:
        sp = rp(od, S0 + 0)
        slen = od.index(0, sp) + 1 - sp
        free_end = a16(sp + slen)
        newend = E + 8 * (NREC + 1)
        assert E < sp and all(b == 0 for b in od[E + 8:sp]), 'unexpected data between the end record and the path string'
        assert newend <= free_end, 'not enough room behind the master list'
        assert all(b == 0 for b in od[sp + slen:free_end]), 'data follows the path string'
        path = bytes(od[sp:sp + slen])
    # ---- layout of appended data
    cur = a16(len(d))
    off = {}
    def alloc(name, size, align=16, skew=0):
        nonlocal cur
        c = cur
        while (c + skew) % align: c += 1
        off[name] = c; cur = c + size
    alloc('mtx', 0xc0)
    for j, p in enumerate(src.parts): alloc(('blk', j), len(p['blk']), 16, p['org'])
    alloc('scratch', NEWMAT * 0x34, 8); alloc('stub', NEWMAT * 8, 8)
    alloc('d85', NEWMAT * 8, 8); alloc('d8b', NEWMAT * 8, 8)
    alloc('m28', NEWMAT * 8, 8); alloc('m2c', NEWMAT * 8, 8)
    alloc('structs', NEWMAT * 0x44, 8)
    alloc('matptrs', (nmat + NEWMAT) * 4, 8)
    if lists: alloc('path', len(path), 4)
    total = a16(cur)
    d += bytes(total - len(d))
    # ---- matrix list + meshes
    W = [[src.half[i] * A[i][k] for k in range(3)] for i in range(3)]
    T = [sum(src.cen[i] * A[i][k] for i in range(3)) + t[k] for k in range(3)]
    d[off['mtx']:off['mtx'] + 0xc0] = matrix_list(src.d, src.mtx, W, T)
    for j, p in enumerate(src.parts):
        d[off[('blk', j)]:off[('blk', j)] + len(p['blk'])] = p['blk']
    def wptr(fo, tgt):
        struct.pack_into('<i', d, fo, tgt - fo if tgt is not None else 0)
    # ---- existing 0x80 records: MS00 moved relative to DISP (cross chunk, recomputed from the final file positions)
    n80 = 0
    for r in R:
        if r['type'] != 0x80 or r['tgt'] is None: continue
        at = r['at']; raw = bytes(od[at:at + 8])
        k = (dp + r['tgt'] - shift) - (mp + 16)
        assert k % MAT == 0 and 0 <= k // MAT < nmat, 'unexpected 0x80 target'
        d[at:at + 8] = rec_bytes(raw[0], raw[1], raw[3], raw[7], (mp_new + 16 + k) - (dp_new + at)); n80 += 1
    # ---- new records: [80 83 82] x 3, BASE/JUMP back to the old head, end record
    chain_at = None
    if lists:
        ex80 = next(r for r in R if r['type'] == 0x80); ex83 = next(r for r in R if r['type'] == 0x83)
        b80, b83 = [bytes(od[r['at']:r['at'] + 8]) for r in (ex80, ex83)]
        live = mode == 'full'
        base, call = (0x10, 0x0a) if live else (0, 0)      # BASE + CALL, or NOP NOP
        d[E:free_end] = bytes(free_end - E)               # the old end record + the old path string location
        chain_at = E
        def put(k, raw): d[E + 8 * k:E + 8 * k + 8] = raw
        for j, p in enumerate(src.parts):
            k = 3 * j; at = lambda q: E + 8 * (k + q)
            put(k + 0, rec_bytes(0x80, b80[1], base, call, (mp_new + 16 + (new_mat0 + j) * MAT) - (dp_new + at(0))))
            put(k + 1, rec_bytes(0x83, b83[1], base, call, off['mtx'] - at(1)))
            put(k + 2, rec_bytes(0x82, 0, base, call, (off[('blk', j)] + p['org']) - at(2)))
            if j == 0 and os.environ.get('DIAG_EXISTING'):
                # DIAGNOSTIC (2026-12-07): part 0 draws an EXISTING hub material + mesh through the walkway's matrix
                # list. Visible on the walkway -> the hook point works and the copied Endor data is the problem.
                e80 = next(r for r in R if r['type'] == 0x80 and r['tgt'] is not None)
                e82 = next(r for r in R if r['type'] == 0x82 and r['tgt'] is not None and r['at'] > e80['at'])
                m = ((dp + e80['tgt'] - shift) - (mp + 16)) // MAT
                put(k + 0, rec_bytes(0x80, b80[1], base, call, (mp_new + 16 + m * MAT) - (dp_new + at(0))))
                put(k + 2, rec_bytes(0x82, 0, base, call, e82['tgt'] - at(2)))
                print(' DIAG_EXISTING: part 0 -> hub material %d, mesh @0x%x' % (m, e82['tgt']))
        put(9, rec_bytes(0x85, 0, 0x10, 0x08, head - (E + 72)))   # BASE + JUMP: continue with the group's old chain
        if os.environ.get('DIAG_BREAK'):   # DIAGNOSTIC: plain JUMP 0 (loader does not relocate a 0 target) -> black screen iff executed
            d[E + 72:E + 80] = bytes([0x85, 0, 0, 0x10, 0, 0, 0, 0x08])
        put(10, bytes(od[E:E + 8]))                                  # end record 0x8e
        struct.pack_into('<I', d, S0 + 4, NR - 1 + NREC + 1)
        wptr(S0 + 0, off['path']); d[off['path']:off['path'] + len(path)] = path
        wptr(last + 4, chain_at)                                    # the group now starts with the new records
    # ---- materials: structs + matptrs (originals untouched: the list did not move)
    mt_old = rp(od, S0 + 0x54)
    sts = [rp(od, mt_old + 4 * i) for i in range(nmat)]
    mpn = off['matptrs']
    for i in range(nmat): wptr(mpn + 4 * i, sts[i])
    for j in range(NEWMAT):
        st = off['structs'] + j * 0x44
        wptr(st + 0, S0); struct.pack_into('<I', d, st + 4, nmat + j)
        wptr(st + 8, off['scratch'] + j * 0x34)
        d[off['d85'] + j * 8:off['d85'] + j * 8 + 8] = bytes([0x85, 0, 0, 0x10, 8, 0, 0, 0x08])   # never in a chain, never executed
        wptr(st + 0xc, off['d85'] + j * 8)
        d[off['d8b'] + j * 8:off['d8b'] + j * 8 + 8] = bytes([0x8b, 0, 0, 0x10, 0, 0, 0, 0x08])
        wptr(st + 0x18, off['d8b'] + j * 8)
        d[off['stub'] + j * 8:off['stub'] + j * 8 + 8] = struct.pack('<II', 0x1000008d, 0x08000000)
        wptr(st + 0x10, off['stub'] + j * 8)
        struct.pack_into('<I', d, st + 0x20, 1)
        wptr(st + 0x28, off['m28'] + j * 8); wptr(st + 0x2c, off['m2c'] + j * 8)
        struct.pack_into('<I', d, st + 0x38, 1)
        wptr(mpn + 4 * (nmat + j), st)
    struct.pack_into('<I', d, S0 + 0x4c, nmat + NEWMAT); wptr(S0 + 0x54, mpn)
    if in_group:
        w = u32(od, last + 0x20); assert (w & 0xffff) + (w >> 16) == nmat, 'last group is not the last material range'
        struct.pack_into('<I', d, last + 0x20, (w & 0xffff) + NEWMAT | (w & 0xffff0000))
    # ---- special names (NTBL, cross chunk)
    ns = u32(od, S0 + 0x6c); sp_ = rp(od, S0 + 0x70)
    for i in range(ns):
        fo = sp_ + i * 0xd0 + 0xb4
        struct.pack_into('<i', d, fo, i32(od, fo) - shift - (dp_new - dp))
    d[4:8] = struct.pack('<I', len(d))
    info = dict(mode=mode, chain_at=chain_at, records_added=NREC if lists else 0, n80=n80, disp_old=ds, disp_new=len(d),
                off=dict((str(k), v) for k, v in off.items()), W=W, T=T, old_head=head)
    return bytes(d), info


# ----------------------------------------------------------------------------------------------- floor height
def floor_y(ter_path, x0, z0):
    try:
        import terfix
        hdr, groups, tail = terfix.parse(open(ter_path, 'rb').read())
    except Exception:
        return None
    ys = []
    for gr in groups:
        for n in gr:
            a, cnt, mnx, mxx, mnz, mxz = struct.unpack_from('<hh4f', n, 0)
            if mxx < x0 - 4 or mnx > x0 or mxz < z0 - 1.5 or mnz > z0 + 1.5: continue
            for q in range(cnt):
                f_ = struct.unpack_from('<6f12f6fI', n, 20 + q * 100)
                if f_[-1] & 0xffff == 0 and f_[-1] >> 16 in (2, 3) and abs(f_[2]) < 0.1 and abs(f_[3]) < 0.1 \
                        and f_[1] >= x0 - 4 and f_[0] <= x0:
                    ys.append((f_[2] + f_[3]) / 2)
    ys.sort()
    return ys[len(ys) // 2] if ys else None


# ----------------------------------------------------------------------------------------------- main
FLAGS = ('--no-flatten', '--debug-no-new-draws', '--debug-data-only', '--in-group')


def hijack_special(out, src, info, k, x0, y0, z0, length):
    """TEST (2026-12-07): draw the walkway through EXISTING special k (its instance keeps its own materials).
    The engine fills a special's matrix list every frame: W = diag(half) . M, T_W = cen . M + T_M, so the special's
    M is the tool's placement A with translation t. Its first 3 anchor pairs' 0x82 mesh pointers go to the appended
    walkway blocks, the instance draws 3 parts, and its BNDS record gets the walkway's world bounds."""
    out = bytearray(out)
    cm = chunk_map(bytes(out)); dp, ds = cm['DISP']; d = bytearray(out[dp:dp + ds])
    W, T = info['W'], info['T']
    A = [[W[r][c] / src.half[r] for c in range(3)] for r in range(3)]
    t = [T[c] - sum(src.cen[r] * A[r][c] for r in range(3)) for c in range(3)]
    sp = rp(d, S0 + 0x70); r = sp + k * 0xd0
    M = [A[0][0], A[0][1], A[0][2], 0.0, A[1][0], A[1][1], A[1][2], 0.0, A[2][0], A[2][1], A[2][2], 0.0, t[0], t[1], t[2], 1.0]
    struct.pack_into('<16f', d, r, *M); struct.pack_into('<16f', d, r + 0x40, *M)
    sd = src.d; sr = rp(sd, S0 + 0x70) + src.spec_index * 0xd0
    d[r + 0x80:r + 0xb0] = sd[sr + 0x80:sr + 0xb0]                 # object-space bounds of bridge_01
    ii = u32(d, r + 0xc0); it = rp(d, S0 + 0x14) + 12 * ii
    cnt = u32(d, it); ra = rp(d, it + 8)
    R = disp.records(bytes(d))
    offs = {k_: v for k_, v in info['off'].items()}
    n = min(cnt, len(src.parts))
    for j in range(n):
        ri = u32(d, ra + 4 * j); rec = R[ri]; assert rec['type'] == 0x82 and R[ri - 1]['type'] == 0x83
        tgt = offs[str(('blk', j))] + src.parts[j]['org']
        at = rec['at']; old = bytes(d[at:at + 8])
        d[at:at + 8] = rec_bytes(0x82, old[1], old[3], old[7], tgt - at)
    struct.pack_into('<I', d, it, n)
    npt = rp(d, S0 + 0x18); struct.pack_into('<H', d, npt + 2 * ii, n)
    out[dp:dp + ds] = d
    bp, bs = cm['BNDS']; ninst = u32(out, bp + 12)
    assert ii < ninst
    cx, cy, cz = x0 + length / 2, y0 + 0.1, z0
    struct.pack_into('<8f', out, bp + 16 + 32 * ii, cx, cy, cz, length * 0.8, length / 2 + 0.1, 0.4, 0.6, 1.0)
    print(' HIJACK special %d (instance %d, %d draws -> %d): M translation %s' % (k, ii, cnt, n, [round(v, 3) for v in t]))
    return bytes(out)


def main():
    args = sys.argv[1:]; pos = []; i = 0
    while i < len(args):
        if args[i] in FLAGS: i += 1; continue
        if args[i].startswith('--'): i += 2; continue
        pos.append(args[i]); i += 1
    if len(pos) != 3: raise SystemExit(__doc__)
    hub = open(pos[0], 'rb').read(); srcb = open(pos[1], 'rb').read()
    x0, z0, yaw = opt('--x', 67.75), opt('--z', -1.65), opt('--yaw', 0.0)
    length, width = opt('--length', 1.88), opt('--width', None)
    ter = opt('--ter', '', str)             # no --ter: floor y 0.0
    y0 = opt('--y', None)
    fy = None
    if y0 is None:
        fy = floor_y(ter, x0, z0) if os.path.exists(ter) else None
        y0 = fy if fy is not None else 0.0
    src = Src(srcb)
    if '--no-flatten' not in args: src.flatten()
    A, t, tinfo = plan_transform(src, x0, y0, z0, yaw, length, width)
    cm = chunk_map(hub); np_ = cm['NTBL'][0]; mp, ms = cm['MS00']; tp, ts = cm['TST0']; dp, ds = cm['DISP']
    d = hub[dp:dp + ds]
    # repair the DISP shift an earlier add_bridge.py run left in the cross-chunk pointers
    R = disp.records(d)
    res = {((dp + r['tgt']) - (mp + 16)) % MAT for r in R if r['type'] == 0x80}
    if len(res) != 1: raise SystemExit('0x80 targets do not share one MS00 phase: %s' % sorted(res)[:5])
    shift = res.pop()
    if shift: print('note: input DISP cross-chunk pointers are off by %d bytes (add_bridge.py SST0 growth): repairing' % shift)
    # TST0 + MS00 appended
    new_tst, ntex = append_tst0(hub[tp:tp + ts], [(r, c, rec, w, h) for r, c, rec, w, h in src.tex_raw])
    tex_new = {t_: ntex + k for k, t_ in enumerate(src.tex_order)}
    recs = []
    for m, t_ in src.mats:
        m = bytearray(m); struct.pack_into('<i', m, 0x2a8, tex_new[t_]); recs.append(bytes(m))
    new_ms, nmat = append_ms00(hub[mp:mp + ms], mp + (len(new_tst) - ts), recs)
    ms_new_size = len(new_ms)
    dp_new = dp + (len(new_tst) - ts) + (len(new_ms) - ms)
    mp_new = mp + (len(new_tst) - ts)
    mode = 'data' if '--debug-data-only' in args else ('nodraw' if '--debug-no-new-draws' in args else 'full')
    new_disp, info = rewrite_disp(hub, src, A, t, ntex, nmat, mp_new, dp_new, np_, shift, mode, '--in-group' in args)
    new_disp = bytearray(new_disp)
    assert len(new_disp) % 16 == 0
    out = nu20.replace_chunk(hub, 'TST0', new_tst)
    out = nu20.replace_chunk(out, 'MS00', new_ms)
    out = nu20.replace_chunk(out, 'DISP', bytes(new_disp))
    cm2 = chunk_map(out); assert cm2['DISP'][0] == dp_new and cm2['MS00'][0] == mp_new
    for tag in cm:
        if tag not in ('TST0', 'MS00', 'DISP'):
            a_, s_ = cm[tag]; b_, s2 = cm2[tag]
            assert hub[a_:a_ + s_] == out[b_:b_ + s2], tag + ' changed'
    if '--hijack-special' in args:
        out = hijack_special(out, src, info, int(opt('--hijack-special', 0, int)), x0, y0, z0, length)
    open(pos[2], 'wb').write(out)
    print('bridge_01 mesh added: %s -> %s (%d -> %d bytes)' % (pos[0], pos[2], len(hub), len(out)))
    print(' placement: near end x=%.3f y=%.3f z=%.3f yaw=%.1f  (floor y %s)' % (x0, y0, z0, yaw,
          ('%.4f from ter' % fy) if fy is not None else 'default/--y'))
    sx, sy, sz = tinfo['scale']
    print(' scale (len,up,across) = %.4f %.4f %.4f (natural in Endor %s); plank centre-line height variation %.4f'
          % (sx, sy, sz, tuple(round(v, 4) for v in tinfo['natural_scale']), tinfo['plank_residual']))
    print(' textures +%d (hub %d -> %d), materials +%d (hub %d -> %d), mode %s'
          % (len(src.tex_order), ntex, ntex + len(src.tex_order), NEWMAT, nmat, nmat + NEWMAT, info['mode']))
    print(' DISP %d -> %d bytes; master list stays at 0xa0, +%d records (new chain at 0x%x, jumps back to the old head at 0x%x), %d 0x80 records re-pointed'
          % (info['disp_old'], info['disp_new'], info['records_added'], info['chain_at'] or 0, info['old_head'], info['n80']))


if __name__ == '__main__':
    main()

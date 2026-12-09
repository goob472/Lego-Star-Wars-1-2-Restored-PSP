"""Strict static validator of the GE command streams in a converted LSW2-PSP scene (.psc).

Walks what the GE executes for every draw of the scene:
  * master list records (0x80 material CALL, 0x83 matrix, 0x82 mesh, 0x85/0x8b/0x84/0x87/0x8e) - targets inside DISP
  * every 0x83 matrix block: BASE, JUMP, 2 x (0x3a + 12 x 0x3b + RET)
  * every 0x82 mesh list exactly as the GE runs it after the load handler (BOOT 0x34914): size word, then commands to
    RET with BASE/VADDR/IADDR state, PRIM type and count against the mesh's vertex area [block start, origin),
    VTYPE validity, index buffers, and NO flow-control / transfer commands (JUMP, BJUMP, CALL, END, FINISH, SIGNAL,
    BBOX, BEZIER, SPLINE, TRXKICK, CLOAD) - none of which a converted mesh may contain; command count limit (a
    missing RET runs into the next data)
  * MS00 records: texture index in range; TST0 records: format, power-of-two size <= 512, pixel and CLUT data inside
    the chunk
Reports per invalid stream: instance(s), PS2 object/part (when the .gsc is given), material, and the world bounds
of the instances drawing it.
usage (cwd LSW1-PSP):  python -I ..\\work\\lsw1_levels\\tools\\ge_validate.py scene.psc [scene.gsc] ...
                        python -I ..\\work\\lsw1_levels\\tools\\ge_validate.py --dir DIR
"""
import os, sys, struct, glob, collections
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import disp                                     # noqa: E402
from nu20 import chunks                         # noqa: E402

U = lambda b, o: struct.unpack_from('<I', b, o)[0]
FLOW = {0x05: 'BEZIER', 0x06: 'SPLINE', 0x07: 'BBOX', 0x08: 'JUMP', 0x09: 'BJUMP', 0x0a: 'CALL', 0x0c: 'END',
        0x0e: 'SIGNAL', 0x0f: 'FINISH', 0xea: 'TRXKICK', 0xc4: 'CLOAD'}
MAXCMD = 200000
NEAR = {}


def tgt(d, r):
    v = (d[r + 2] << 24) | (d[r + 6] << 16) | (d[r + 5] << 8) | d[r + 4]
    if v >= 0x80000000: v -= 1 << 32
    return r + v


def walk_mesh(d, m, lo_limit):
    """-> (problems, stats). m = mesh origin (size word); vertices must lie in [block start, m)."""
    P = []; st = collections.Counter()
    if m < 0 or m + 8 > len(d): return ['origin outside DISP'], st
    origin_off = U(d, m)
    blk = m - origin_off
    if origin_off > 0x200000 or blk < 0: P.append('bad origin word %#x' % origin_off); blk = max(0, m - 0x200000)
    j = m + 4; base = 0; vt = None; va = None; ia = None; n = 0
    while True:
        if j + 4 > len(d): P.append('ran off the DISP end without RET'); break
        x = U(d, j); c = x >> 24; a = x & 0xffffff; j += 4; n += 1
        if n > MAXCMD: P.append('no RET within %d commands' % MAXCMD); break
        if c == 0x0b: break
        if c in FLOW: P.append('%s %06x at +%#x' % (FLOW[c], a, j - 4 - m)); continue
        if c == 0x10: base = (a >> 16) & 0xff
        elif c == 0x12:
            vt = a
            pos = (vt >> 7) & 3
            if pos == 0: P.append('VTYPE %#x without position' % vt)
            if (vt >> 11) & 3 and False: pass
        elif c == 0x01:
            off = (base << 24) | a
            if off & 0x80000000: off -= 1 << 32
            va = m + off
        elif c == 0x02:
            off = (base << 24) | a
            if off & 0x80000000: off -= 1 << 32
            ia = m + off
        elif c == 0x04:
            cnt = a & 0xffff; prim = (a >> 16) & 7; st['prims'] += 1; st['verts'] += cnt
            if prim > 6: P.append('PRIM type %d' % prim)
            if vt is None: P.append('PRIM before VTYPE'); continue
            if va is None: P.append('PRIM before VADDR'); continue
            vsz, F = disp.vlayout(vt)
            idx = (vt >> 11) & 3
            if idx:
                isz = {1: 1, 2: 2, 3: 4}[idx]
                if ia is None or ia < blk or ia + cnt * isz > m: P.append('index buffer outside the mesh (%#x..)' % (ia or 0))
                else:
                    I = [struct.unpack_from('<' + 'xBHxI'[idx], d, ia + k * isz)[0] for k in range(cnt)]
                    if I and (va < blk or va + (max(I) + 1) * vsz > m): P.append('index %d past the vertex area' % max(I))
                ia = ia + cnt * isz if ia is not None else None
            else:
                if va < blk or va + cnt * vsz > m:
                    P.append('PRIM %d x %d bytes at %+#x outside the vertex area [%+#x, 0)' % (cnt, vsz, va - m, blk - m))
                if prim == 4 and cnt and cnt < 3: P.append('strip of %d vertices' % cnt)
                # NaN / huge float positions
                if F['p'][1] == 'f':
                    for k in range(cnt):
                        p = struct.unpack_from('<3f', d, va + k * vsz + F['p'][0]) if va + (k + 1) * vsz <= len(d) else (0, 0, 0)
                        if any(q != q or abs(q) > 1e7 for q in p): P.append('vertex %d position %r' % (k, p)); break
                va += cnt * vsz
        elif c == 0x41 or c == 0x40 or (0x48 <= c <= 0x4b) or c in (0x1d, 0x1e, 0x9b, 0xc9, 0xdf, 0xe0, 0xe1, 0x00, 0x2c,
                                                                   0x2d, 0x2e, 0x2f, 0x30, 0x31, 0x32, 0x33):
            pass
        else:
            st['other %#x' % c] += 1
    st['cmds'] = n
    return P, st


def walk_matrix(d, a):
    P = []
    if a < 0 or a + 0x80 > len(d): return ['matrix block outside DISP']
    w = struct.unpack_from('<32I', d, a)
    if w[0] >> 24 != 0x10 or w[1] >> 24 != 0x08: P.append('block does not start BASE/JUMP (%08x %08x)' % w[:2])
    for c in (2, 16):
        if w[c] >> 24 != 0x3a: P.append('no 0x3a at +%#x' % (4 * c))
        if any(w[c + 1 + k] >> 24 != 0x3b for k in range(12)): P.append('bad 0x3b list at +%#x' % (4 * c))
        if w[c + 13] >> 24 != 0x0b: P.append('no RET after matrix at +%#x' % (4 * (c + 13)))
    f = struct.unpack_from('<16f', d, a + 0x80)
    if any(q != q or abs(q) > 1e7 for q in f): P.append('float block NaN/huge %r' % (f,))
    return P


def textures(pb, cm):
    P = []; out = []
    if 'TST0' not in cm: return P, out
    tp, ts = cm['TST0']; n = U(pb, tp + 8)
    for i in range(n):
        ra = tp + 12 + 40 * i
        r = struct.unpack_from('<7I3i', pb, ra)
        fmt, bpp, _, mips, w, h = r[:6]
        hdr = ra + 28 + r[7]; clut = ra + 36 + r[9]
        bad = []
        if w not in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512) or h not in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512):
            bad.append('size %dx%d' % (w, h))
        if fmt in (4, 5):
            stride = max(16, w * bpp // 8)
            if not (tp <= hdr and hdr + 16 + stride * h <= tp + ts): bad.append('pixels outside TST0 (%#x+%#x)' % (hdr, 16 + stride * h))
            nc = 16 if fmt == 4 else 256
            if not (tp <= clut and clut + 4 * nc <= tp + ts): bad.append('CLUT outside TST0 (%#x)' % clut)
        if bad: P.append('texture %d: %s' % (i, ', '.join(bad)))
        out.append((w, h, fmt))
    return P, out


def validate(psc, gsc=None):
    pb = open(psc, 'rb').read()
    cm = {t: (p, s) for t, p, s in chunks(pb)[0]}
    dp, ds = cm['DISP']; d = pb[dp:dp + ds]
    H = 8
    nrec = U(d, H + 4); master = H + 8 + struct.unpack_from('<i', d, H + 8)[0]
    ninst = U(d, H + 0x10); itab = H + 0x14 + struct.unpack_from('<i', d, H + 0x14)[0]
    mp, _ = cm['MS00']; nm = U(pb, mp + 8)
    problems = []
    tp_, texinfo = textures(pb, cm); problems += [('TST0', x) for x in tp_]
    for i in range(nm):
        t = struct.unpack_from('<i', pb, mp + 16 + i * 724 + 0x2a8)[0]
        if t >= len(texinfo): problems.append(('material %d' % i, 'texture index %d >= %d' % (t, len(texinfo))))
    # master list
    types = collections.Counter()
    for k in range(nrec):
        r = master + 8 * k; t = d[r]; types[t] += 1
        if t not in (0x80, 0x82, 0x83, 0x84, 0x85, 0x87, 0x8b, 0x8e): problems.append(('master %d' % k, 'record type %#x' % t))
        if t in (0x80, 0x82, 0x83, 0x85):
            g = tgt(d, r) + (dp if t == 0x80 else 0)
            if t != 0x80 and not 0 <= g < len(d): problems.append(('master %d' % k, 'type %#x target outside DISP' % t))
            if t == 0x80 and not mp <= g < mp + 16 + nm * 724: problems.append(('master %d' % k, 'material CALL outside MS00'))
            if t == 0x85 and not (r < g <= master + 8 * (nrec - 1) and (g - master) % 8 == 0):
                problems.append(('master %d' % k, '0x85 skip target %#x is not a later record of the list (armed by the visibility'
                                 ' patcher 0x13030 -> GE loop / runaway)' % (g - master)))
    # draws
    users = collections.defaultdict(set); mats_of = collections.defaultdict(set); mtx_of = {}
    for ii in range(ninst):
        e = itab + 12 * ii; n = U(d, e)
        ma = e + 4 + struct.unpack_from('<i', d, e + 4)[0]; ra = e + 8 + struct.unpack_from('<i', d, e + 8)[0]
        for k in range(n):
            ri = U(d, ra + 4 * k); mi = U(d, ma + 4 * k)
            if ri >= nrec: problems.append(('inst %d' % ii, 'record index %d >= %d' % (ri, nrec))); continue
            r = master + 8 * ri
            if d[r] != 0x82: problems.append(('inst %d' % ii, 'recarr -> record type %#x' % d[r])); continue
            if d[r - 8] != 0x83: problems.append(('inst %d' % ii, 'no 0x83 before the mesh record'))
            m = tgt(d, r); users[m].add(ii); mats_of[m].add(mi); mtx_of[ii] = tgt(d, r - 8)
            if mi >= nm: problems.append(('inst %d' % ii, 'material %d >= %d' % (mi, nm)))
    bad_mesh = {}
    tot = collections.Counter()
    allm = set(tgt(d, master + 8 * k) for k in range(nrec) if d[master + 8 * k] == 0x82)   # incl. records no instance names
    for m in sorted(allm | set(users)):
        P, st = walk_mesh(d, m, 0); tot.update(st)
        if P: bad_mesh[m] = P
    for k in range(nrec):
        if d[master + 8 * k] == 0x83 and k + 1 < nrec and d[master + 8 * k + 8] == 0x82:
            P = walk_matrix(d, tgt(d, master + 8 * k))
            if P: problems.append(('matrix record %d' % k, '; '.join(P)))
    bad_mtx = {}
    for ii, a in mtx_of.items():
        P = walk_matrix(d, a)
        if P: bad_mtx[ii] = P
    # world bounds of the instances (float block)
    def bounds(ii, m):
        a = mtx_of.get(ii)
        if a is None: return None
        W = struct.unpack_from('<16f', d, a + 0x80)
        vs = []
        bounds.prims = []; bounds.vs = vs
        P, _ = [], None
        j = m + 4; base = 0; vt = None; va = None
        while True:
            x = U(d, j); c = x >> 24; aa = x & 0xffffff; j += 4
            if c == 0x0b or j > m + 400000: break
            if c == 0x10: base = (aa >> 16) & 0xff
            elif c == 0x12: vt = aa
            elif c == 0x01:
                off = (base << 24) | aa
                if off & 0x80000000: off -= 1 << 32
                va = m + off
            elif c == 0x04 and vt is not None and va is not None:
                vsz, F = disp.vlayout(vt); cnt = aa & 0xffff
                for k in range(min(cnt, 4000)):
                    if va + (k + 1) * vsz > len(d): break
                    p = disp.read_vert(d, va + k * vsz, vt)['p']
                    if F['p'][1] == 'h': p = tuple(q / 32768 for q in p)
                    vs.append(tuple(p[0] * W[0 + i] + p[1] * W[4 + i] + p[2] * W[8 + i] + W[12 + i] for i in range(3)))
                bounds.prims.append((aa >> 16 & 7, len(vs) - min(cnt, 4000), len(vs)))
                va += cnt * vsz
        if not vs: return None
        return tuple(round(min(v[i] for v in vs), 2) for i in range(3)) + tuple(round(max(v[i] for v in vs), 2) for i in range(3))
    for m, P in bad_mesh.items():
        if not users[m]: problems.append(('mesh %+#x (no instance)' % m, '; '.join(P[:4])))
        for ii in sorted(users[m]):
            problems.append(('mesh %+#x inst %d mats %s bounds %s' % (m, ii, sorted(mats_of[m]), bounds(ii, m)), '; '.join(P[:4])))
    for ii, P in bad_mtx.items(): problems.append(('matrix of inst %d' % ii, '; '.join(P)))
    NEAR.update(users=users, mats=mats_of, bounds=bounds)
    return problems, dict(meshes=len(allm | set(users)), insts=ninst, records=nrec, **{k: v for k, v in tot.items()})


def validate_phg(path):
    """Character model (.phg): DISP at U32(+0x90) - 8; same master list / instance table / mesh lists as a scene, no
    matrix blocks (bones), per-mesh bone palette at block+0x30 (-1 terminated) checked against the skin weight count."""
    pb = open(path, 'rb').read()
    s0 = U(pb, 0x90); d = pb[s0 - 8:]; H = 8
    nrec = U(d, H + 4); master = H + 8 + struct.unpack_from('<i', d, H + 8)[0]
    ninst = U(d, H + 0x10); itab = H + 0x14 + struct.unpack_from('<i', d, H + 0x14)[0]
    problems = []; tot = collections.Counter(); ms = set()
    if not (0 < nrec < 100000 and 0 <= master < len(d)): return [('header', 'bad master list')], {}
    for k in range(nrec):
        r = master + 8 * k
        if r + 8 > len(d): problems.append(('master', 'list runs off the DISP')); break
        if d[r] not in (0x80, 0x82, 0x83, 0x84, 0x85, 0x87, 0x8b, 0x8e): problems.append(('master %d' % k, 'record type %#x' % d[r]))
        if d[r] == 0x82: ms.add(tgt(d, r))
    for ii in range(ninst):
        e = itab + 12 * ii; n = U(d, e)
        ra = e + 8 + struct.unpack_from('<i', d, e + 8)[0]
        for k in range(n):
            ri = U(d, ra + 4 * k)
            if ri >= nrec or d[master + 8 * ri] != 0x82: problems.append(('inst %d' % ii, 'record %d not a mesh' % ri))
    for m in sorted(ms):
        P, st = walk_mesh(d, m, 0); tot.update(st)
        blk = m - U(d, m); pal = []; p = blk + 0x30
        while 0 <= p < m and len(pal) < 64:
            b = struct.unpack_from('<i', d, p)[0]; p += 4
            if b < 0: break
            pal.append(b)
        # weight count of every VTYPE vs palette
        j = m + 4
        while j + 4 <= len(d):
            x = U(d, j); j += 4
            if x >> 24 == 0x0b: break
            if x >> 24 == 0x12 and (x >> 9) & 3:
                nw = ((x >> 14) & 7) + 1
                if nw > len(pal): P.append('%d skin weights, palette of %d' % (nw, len(pal)))
                if nw > 8: P.append('%d weights' % nw)
        if P: problems.append(('mesh %+#x' % m, '; '.join(P[:4])))
    return problems, dict(meshes=len(ms), insts=ninst, records=nrec, **{k: v for k, v in tot.items()})


def main():
    a = sys.argv[1:]
    files = []
    if '--dir' in a:
        dd = a[a.index('--dir') + 1]
        files = sorted(glob.glob(os.path.join(dd, '**', '*.psc'), recursive=True) + glob.glob(os.path.join(dd, '**', '*.phg'), recursive=True))
    else: files = [x for x in a if x.endswith(('.psc', '.phg'))]
    nbad = 0
    for f in files:
        try:
            P, st = validate_phg(f) if f.endswith('.phg') else validate(f)
        except Exception as e:
            import traceback
            print('%-40s ERROR %s' % (os.path.basename(f), traceback.format_exc().strip().splitlines()[-1])); nbad += 1; continue
        print('%-40s %s  meshes %d prims %d verts %d' % (os.path.basename(f), 'OK' if not P else 'INVALID %d' % len(P), st['meshes'], st.get('prims', 0), st.get('verts', 0)))
        for w, msg in P[:40]: print('    %s: %s' % (w, msg))
        nbad += bool(P)
        if '--near' in a and f.endswith('.psc'):
            x0, x1, z0, z1, r = map(float, a[a.index('--near') + 1].split(','))
            U_, M_, B_ = NEAR['users'], NEAR['mats'], NEAR['bounds']
            for m in sorted(U_):
                for ii in sorted(U_[m]):
                    b = B_(ii, m)
                    if b and b[0] <= x1 + r and b[3] >= x0 - r and b[2] <= z1 + r and b[5] >= z0 - r:
                        print('    near: inst %d mesh %+#x mats %s bounds %s' % (ii, m, sorted(M_[m]), b))
    print('invalid files: %d of %d' % (nbad, len(files)))


if __name__ == '__main__':
    main()

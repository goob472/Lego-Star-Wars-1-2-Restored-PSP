"""Round-trip audit of the LSW1 PS2 character conversion (.ghg -> .phg, LSW1-PSP/tools/ghg2phg.convert).

For each LSW1 .ghg: convert in memory, decode the .phg's DISP back to bind-space triangles exactly as the GE gets
them (mesh GE list, VTYPE, TEXSCALE/OFFSET, inline bone palette at block +0x30, u8 weights), and compare with the
PS2 truth per geometry/material:

  PS2 truth  skinned meshes (geometry +0xc chain): every 'ret' packet of the DMA chain; vertex = two V4-16 qwords
             (pos q0.xyz/2 in PSP s16 units, uv q1.xy/4096, normal (q0.w>>8, q1.z>>8, q1.w>>8)/16, two weight slots
             q0.w&0xff / q1.z&0xff with weights b8[0]-127 / b8[1]-127 on the matrix slots the chain's ref tags load);
             index list V4-8 @131 (vertex = (x&0x7f)/3, bit 7 = ADC: triangle closing at this index not drawn),
             triangles taken straight from the index list (independent of chargeom's strip assembly), winding by
             global index parity. Rigid meshes (+8 packet): geom.decode_packet batches moved to bind space with
             the bone's bind matrix (ghg2phg.bind_matrix) - the same space the converter uses.
  PSP side   phg +0x90 -> DISP; master list 0x82 records -> mesh blocks; palette slot -> bone; triangles from the
             strips (GE strip parity per PRIM).

Classes: missing / extra triangles, moved (> s16 rounding), uv, weights (bone set or weight > 1/128 + rounding),
winding vs the PS2 vertex normals (PSP culling), meshes dropped by the converter, s16 position clamping.
usage (cwd LSW1-PSP):  python -I ..\\work\\lsw1_levels\\tools\\audit_chars.py [--only a,b] [--out DIR]
"""
import os, sys, struct, math, glob, json, collections
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
L1 = os.path.join(ROOT, 'LSW1-PSP')
sys.path.insert(0, os.path.join(L1, 'tools'))
import chargeom, ghg2phg, dmachain, vif, disp, emit   # noqa: E402

U = lambda b, o: struct.unpack_from('<I', b, o)[0]
CLASSES = ['ps2 tris', 'psp tris', 'matched tris', 'missing tris', 'extra tris', 'moved tris', 'uv changed',
           'weights changed', 'winding flips', 'winding vs normals (ps2)', 'meshes dropped (>8 bones)',
           'positions clamped (s16)', 'ps2 degenerate tris', 'psp degenerate tris', 'info: lod1 meshes',
           'info: geometry shared by parts', 'info: sliver degenerate after s16 rounding',
           'info: sliver turned over by s16 rounding']
UNEXPLAINED = ['missing tris', 'extra tris', 'winding flips', 'moved tris', 'uv changed', 'weights changed', 'meshes dropped (>8 bones)',
               'positions clamped (s16)']


def f24(w):
    return struct.unpack('<f', struct.pack('<I', (w & 0xffffff) << 8))[0]


# ------------------------------------------------------------------ PS2 truth
def ps2_skinned(g, mesh):
    """-> list of triangles; vertex = (pos(PSP units), uv, normal, {bone: w}) - independent of chargeom's strips"""
    chain = U(g, mesh + 0xc); slots = {}; tris = []; S = []; start = 0      # S = the index stream: strips run on into the next batch
    for kind, p, info, data in dmachain.walk(g, chain):
        if kind == 'ref':
            dst = [inf['addr'] for o_, nm, inf, pl in vif.parse(data, 0, len(data)) if nm == 'UNPACK']
            slots[(dst[0] - 24) if dst else len(slots)] = info['addr'] // 0x40
            continue
        if kind != 'ret': continue
        q = b8 = idx = None; nloop = 0
        for off, name, inf, pl in vif.parse(data, 0, len(data)):
            if name != 'UNPACK': continue
            f, n, a = inf['fmt'], inf['num'], inf['addr']
            if f == 'V4-16' and a == 3 and n > 2: q = [struct.unpack_from('<hhhh', pl, k * 8) for k in range(n)]
            elif f == 'V4-8' and a == 5: b8 = [tuple(pl[k * 4:k * 4 + 4]) for k in range(n)]
            elif f == 'V4-8' and a == 131: idx = list(pl[:n * 4])
            elif f == 'V4-32' and a == 210: nloop = struct.unpack_from('<Q', pl, 0)[0] & 0x7fff
        if not q or idx is None: continue
        V = []
        for k in range(len(q) // 2):
            q0, q1 = q[2 * k], q[2 * k + 1]; w8 = b8[k] if b8 else (255, 127, 127, 0)
            W = {}
            for slot, wb in ((q0[3] & 0xff, w8[0]), (q1[2] & 0xff, w8[1])):
                w = wb - 127
                if w > 0 and slot in slots: W[slots[slot]] = W.get(slots[slot], 0) + min(128, w)
            V.append(((q0[0] / 2, q0[1] / 2, q0[2] / 2), (q1[0] / 4096, q1[1] / 4096),
                      ((q0[3] >> 8) / 16, (q1[2] >> 8) / 16, (q1[3] >> 8) / 16), W))
        for x in idx[1:1 + nloop]:
            # bit 7 marks the first two indices of a strip: the triangle closing there is not drawn and the winding
            # parity restarts (checked against the PS2 vertex normals: 3.9% disagree with strip parity, 38% with a
            # parity running over the whole index list)
            i = (x & 0x7f) // 3; S.append((x & 0x80, V[i] if i < len(V) else None)); k = len(S) - 1
            if x & 0x80:
                if k == 0 or not S[k - 1][0]: start = k
                continue
            if k < 2: continue
            a, b, c = (S[j][1] for j in (k - 2, k - 1, k))
            if a is None or b is None or c is None: continue
            tris.append((a, b, c) if (k - start) % 2 == 0 else (b, a, c))
    return tris


def ps2_rigid(g, mesh, bone):
    R, t = ghg2phg.bind_matrix(g, bone)
    xf = lambda p: tuple((sum(p[k] * R[k][c] for k in range(3)) + t[c]) * 2048 for c in range(3))
    tris = []
    for bt in chargeom.rigid_batches(g, mesh):
        Vs = bt['v']
        for k in range(2, len(Vs)):
            if Vs[k][6]: continue
            a, b, c = (Vs[k - 2], Vs[k - 1], Vs[k]) if k % 2 == 0 else (Vs[k - 1], Vs[k - 2], Vs[k])
            tris.append(tuple((xf(v[:3]), (v[3], v[4]), None, {bone: 128}) for v in (a, b, c)))
    return tris


# ------------------------------------------------------------------ PSP side
def psp_tris(pb):
    s0 = U(pb, 0x90); d = pb[s0 - 8:]
    H = 8; nrec = U(d, H + 4); master = H + 8 + U(d, H + 8)
    out = collections.defaultdict(list); seen = set(); stats = collections.Counter()
    # instance table {count, matarr, recarr}: material index per 0x82 record (as BOOT 0x3404c reads it)
    rel = lambda o: o + struct.unpack_from('<i', d, o)[0]
    ninst = U(d, H + 0x10); itab = rel(H + 0x14); todo = []
    for ii in range(ninst):
        e = itab + 12 * ii; n = U(d, e); ma = rel(e + 4); ra = rel(e + 8)
        for k in range(n): todo.append((U(d, ma + 4 * k), master + 8 * U(d, ra + 4 * k), ii))
    for cur, r, ii in todo:
            tg = (d[r + 2] << 24) | (d[r + 6] << 16) | (d[r + 5] << 8) | d[r + 4]
            if tg >= 0x80000000: tg -= 1 << 32
            m = r + tg
            if (cur, m, ii) in seen: continue   # identical mesh blocks are shared (gen_disp dedup): per instance
            seen.add((cur, m, ii))
            blk = m - U(d, m)
            pal = []
            p = blk + 0x30
            while True:
                b = struct.unpack_from('<i', d, p)[0]; p += 4
                if b < 0: break
                pal.append(b)
            j = m + 4; base = 0; ts = [1.0, 1.0, 0.0, 0.0]; vt = 0; va = None
            while True:
                x = U(d, j); j += 4; c = x >> 24; a = x & 0xffffff
                if 0x48 <= c <= 0x4b: ts[c - 0x48] = f24(x)
                elif c == 0x12: vt = a
                elif c == 0x10: base = (a >> 16) & 0xff
                elif c == 0x01:
                    off = (base << 24) | a
                    if off & 0x80000000: off -= 1 << 32
                    va = m + off
                elif c == 0x04:
                    n = a & 0xffff; vsz, F = disp.vlayout(vt); V = []
                    for i in range(n):
                        rv = disp.read_vert(d, va + i * vsz, vt)
                        u, v = rv['uv']
                        W = {pal[s]: w for s, w in enumerate(rv.get('w', (128,))) if w and s < len(pal)}
                        V.append((tuple(float(q) for q in rv['p']), (u / 32768 * ts[0] + ts[2], v / 32768 * ts[1] + ts[3]),
                                  rv.get('n'), W, max(ts[0], ts[1]) / 32768))
                    for i in range(2, n):
                        out[cur].append((V[i - 2], V[i - 1], V[i]) if i % 2 == 0 else (V[i - 1], V[i - 2], V[i]))
                    va += n * vsz
                elif c == 0x0b: break
    return out


# ------------------------------------------------------------------ compare
def tnormal(t):
    a, b, c = (v[0] for v in t)
    u = [b[i] - a[i] for i in range(3)]; w = [c[i] - a[i] for i in range(3)]
    return (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])


def degenerate(t):
    n = tnormal(t); return n[0] == n[1] == n[2] == 0


def wind_bad(t):
    """True when the triangle's geometric normal points away from its vertex normals"""
    ns = [v[2] for v in t if v[2] is not None]
    if not ns: return False
    n = tnormal(t); s = [sum(x[i] for x in ns) for i in range(3)]
    return n[0] * s[0] + n[1] * s[1] + n[2] * s[2] < 0


def key(p): return tuple(int(math.floor(q + 0.5)) for q in p)


def audit_char(path):
    g = open(path, 'rb').read()
    R = collections.Counter(); EX = collections.defaultdict(list)
    ex = lambda c, *a: EX[c].append(a) if len(EX[c]) < 6 else None
    nMat = U(g, 0x10)
    mat_off = []
    pb, info = ghg2phg.convert(g, os.path.basename(path))
    for i in range(nMat): mat_off.append(U(pb, U(pb, 0x14) + 4 * i))
    offmat = {o: i for i, o in enumerate(mat_off)}
    # PS2 truth per material
    ps2 = collections.defaultdict(list)
    gseen = set()
    for pi, pt in enumerate(chargeom.parts(g)):
        for gm in pt['geoms']:
            if gm['ptr'] in gseen: R['info: geometry shared by parts'] += 1; continue   # one PSP object per pointer
            gseen.add(gm['ptr'])
            for m in chargeom.geom_meshes(g, gm['ptr']):
                mat = U(g, m + 4); mat = mat if mat < nMat else 0
                if U(g, m + 0xc):
                    T = ps2_skinned(g, m)
                    bones = {b for t in T for v in t for b in v[3]}
                    if len(bones) > 8 and T: R['meshes dropped (>8 bones)'] += 1; ex('meshes dropped (>8 bones)', pi, mat, len(bones), len(T))
                else:
                    T = ps2_rigid(g, m, gm['bone'] if gm['bone'] is not None else 0)
                if gm['lod'] == 1 and T: R['info: lod1 meshes'] += 1
                for t in T:
                    if any(abs(q) > 32767 for v in t for q in v[0]):
                        R['positions clamped (s16)'] += 1; ex('positions clamped (s16)', pi, mat, max(abs(q) for v in t for q in v[0]))
                    if degenerate(t): R['ps2 degenerate tris'] += 1; continue
                    R['ps2 tris'] += 1; R['winding vs normals (ps2)'] += wind_bad(t)
                    ps2[mat].append(t)
    psp = psp_tris(pb)
    for mi, T in psp.items():
        A = ps2.get(mi, [])
        idx = collections.defaultdict(list)     # by centroid cell (8 PSP units)
        cc = lambda t: tuple(int(math.floor(sum(v[0][i] for v in t) / 3 / 8)) for i in range(3))
        for a in A: idx[cc(a)].append(a)
        near = lambda a, t: all(any(max(abs(va[0][i] - vb[0][i]) for i in range(3)) <= 0.51 for va in a) for vb in t)
        used = set()
        for t in T:
            if degenerate(t): R['psp degenerate tris'] += 1; continue
            R['psp tris'] += 1
            c0 = cc(t)
            cand = [a for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                    for a in idx.get((c0[0] + dx, c0[1] + dy, c0[2] + dz), ()) if id(a) not in used and near(a, t)]
            if not cand:
                # within s16 rounding of a neighbour cell
                R['extra tris'] += 1; ex('extra tris', mi, [v[0] for v in t]); continue
            # best attributes
            def adist(a):
                s = 0
                for vb in t:
                    va = min(a, key=lambda v: sum((v[0][i] - vb[0][i]) ** 2 for i in range(3)))
                    s += abs(va[1][0] - vb[1][0]) + abs(va[1][1] - vb[1][1])
                    tot = sum(va[3].values()) or 1
                    s += sum(abs(va[3].get(b_, 0) * 128 / tot - vb[3].get(b_, 0)) for b_ in set(va[3]) | set(vb[3])) / 128
                return s
            def adist2(a):   # same facing first (two-sided pairs share positions)
                na_, nb_ = tnormal(a), tnormal(t)
                return (na_[0] * nb_[0] + na_[1] * nb_[1] + na_[2] * nb_[2] < 0, adist(a))
            a = min(cand, key=adist2); used.add(id(a)); R['matched tris'] += 1
            na, nb = tnormal(a), tnormal(t)
            if na[0] * nb[0] + na[1] * nb[1] + na[2] * nb[2] < 0:
                # the converter rounds positions to s16 (ghg2phg int(round())): a sliver can turn over by that alone
                ar = tuple((tuple(float(int(round(q))) for q in v[0]),) + tuple(v[1:]) for v in a)
                nr = tnormal(ar)
                if nr == (0, 0, 0) or nr[0] * nb[0] + nr[1] * nb[1] + nr[2] * nb[2] > 0:
                    R['info: sliver turned over by s16 rounding'] += 1; ex('info: sliver turned over by s16 rounding', mi, [v[0] for v in a])
                else: R['winding flips'] += 1; ex('winding flips', mi, [v[0] for v in a])
            uvb = wb = False
            for vb in t:
                va = min(a, key=lambda v: sum((v[0][i] - vb[0][i]) ** 2 for i in range(3)))
                if max(abs(va[1][0] - vb[1][0]), abs(va[1][1] - vb[1][1])) > vb[4] * 1.5 + 2e-5: uvb = True
                tot = sum(va[3].values()) or 1
                wa = {b: x * 128 / tot for b, x in va[3].items()}
                if set(wa) != set(vb[3]) or any(abs(wa[b] - vb[3].get(b, 0)) > 1.01 for b in wa): wb = True
            if uvb: R['uv changed'] += 1; ex('uv changed', mi, [v[1] for v in a], [v[1] for v in t])
            if wb: R['weights changed'] += 1; ex('weights changed', mi, [v[3] for v in a], [v[3] for v in t])
        for a in A:
            pass
        for a in A:
            if id(a) not in used and degenerate(tuple((tuple(float(round(q)) for q in v[0]),) for v in a)):
                R['info: sliver degenerate after s16 rounding'] += 1
            elif id(a) not in used: R['missing tris'] += 1; ex('missing tris', mi, [tuple(round(q, 1) for q in v[0]) for v in a], [v[3] for v in a])
    for mi, A in ps2.items():
        if mi not in psp:
            R['missing tris'] += len(A); ex('missing tris', mi, len(A))
    return R, EX


def main():
    a = sys.argv[1:]
    opt = lambda k, dflt=None: a[a.index(k) + 1] if k in a else dflt
    only = set(opt('--only', '').lower().split(',')) - {''}
    out = opt('--out')
    files = sorted(glob.glob(os.path.join(L1, 'work', 'lsw1', 'chars', '**', '*.ghg'), recursive=True))
    if only: files = [f for f in files if os.path.splitext(os.path.basename(f))[0].lower() in only]
    tot = collections.Counter(); res = []
    for f in files:
        nm = os.path.relpath(f, os.path.join(L1, 'work', 'lsw1', 'chars'))
        try:
            R, EX = audit_char(f)
        except Exception as e:
            import traceback
            print('%-40s ERROR %s' % (nm, traceback.format_exc().strip().splitlines()[-1]), flush=True)
            res.append(dict(char=nm, error=traceback.format_exc())); continue
        tot.update(R)
        un = {k: R[k] for k in UNEXPLAINED if R.get(k)}
        print('%-40s ps2 %6d psp %6d matched %6d  %s' % (nm, R['ps2 tris'], R['psp tris'], R['matched tris'],
              ' '.join('%s=%d' % kv for kv in un.items()) or 'clean'), flush=True)
        res.append(dict(char=nm, counts=dict(R), examples={k: [repr(x) for x in v] for k, v in EX.items()}))
    print('\nTOTAL over %d characters' % len(files))
    for k in CLASSES: print('  %-40s %d' % (k, tot[k]))
    print('  unexplained total: %d' % sum(tot[k] for k in UNEXPLAINED))
    if out:
        os.makedirs(out, exist_ok=True); json.dump(res, open(os.path.join(out, 'audit_chars.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()

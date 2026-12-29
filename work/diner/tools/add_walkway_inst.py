"""Make the Endor A walkway (bridge_01) VISIBLE in the hub: draw it as 3 extra parts of an existing static hub instance.

usage: python add_walkway_inst.py <hub map.psc (after add_bridge.py)> <endor_a.psc> <out map.psc>
           [--ter map.ter] [--x 67.75] [--z -1.65] [--y Y] [--yaw 0] [--length 1.88] [--width W] [--inst 257]

Why: hand-made draw records ([80 83 82] chains, add_bridge_mesh.py) run every frame but draw nothing.  The engine only
draws static geometry through its own per-material machinery: a material block [85 87 87 80 8b {83 82}*] in a material
group's chain, armed per frame when an instance that uses the material is visible; the instance tables (insttab /
nparts / starts / recarr / matarr) say which 0x82 mesh records belong to which instance.

What this does (offline, file only):
  * TST0 +3 textures, MS00 +3 materials (same code as add_bridge_mesh.py).
  * the 3 Endor meshes are re-encoded with FLOAT positions in hub world space (vtype pos bits 2 -> 3; normals rotated),
    like the hub's own static meshes, because the host instance (default 257 = the island tip, matrix identity) draws
    its parts in world space.
  * DISP: the master list is rebuilt at the END of the chunk with 3 new material blocks inserted in front of the last
    group's RET (record indices >= that point move by +21).  Every reference is remapped: header +8 (list) / +4 (count),
    group first-record pointers (+4), material struct block pointers (+0xc 0x85, +0x18 0x8b), record targets inside the
    list (0x85 skips), and every record index in recarr (draw records and the private matrix records of empty
    instances).  The old list area is reused for the new meshes.
  * the last group's material range grows by 3 (the new materials 321..323 are its last ones), 3 new material structs.
  * host instance: nparts 4 -> 7, its recarr/matarr runs grow by 3 (both arrays rebuilt at the end of DISP, every
    instance entry re-pointed, starts[] of later instances +3).
  * BNDS untouched: the host's bounds already cover the walkway.
"""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'))
import add_bridge_mesh as ABM
from add_bridge_mesh import u32, i32, rp, a16, chunk_map, rec_bytes, MAT, S0, opt
import nu20, disp

NEWMAT = 3
BLK = 7                                     # records per new material block: 85 87 87 80 8b 83 82
NNEW = BLK * NEWMAT


def inv3(A):
    a, b, c = A[0]; d, e, f = A[1]; g, h, k = A[2]
    det = a * (e * k - f * h) - b * (d * k - f * g) + c * (d * h - e * g)
    return [[(e * k - f * h) / det, (c * h - b * k) / det, (b * f - c * e) / det],
            [(f * g - d * k) / det, (a * k - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def float_block(part, W, T, A):
    """re-encode one Endor mesh block with float world positions.  returns (block bytes, origin offset, world points)"""
    blk, org = part['blk'], part['org']
    words = part['mesh']['words']
    vt = None
    for w in words:
        if w >> 24 == 0x12: vt = w & 0xffffff; break
    assert (vt >> 7) & 3 == 2, 'source positions are not s16'
    nvt = (vt & ~(3 << 7)) | (3 << 7)
    osz, OF = disp.vlayout(vt); nsz, NF = disp.vlayout(nvt)
    Ai = inv3(A); NT = [[Ai[k][i] for k in range(3)] for i in range(3)]      # inverse transpose (row vectors: n . inv(A)^T)
    # walk the GE list: collect vertex runs in order
    runs = []; va = None; j = org + 4
    while True:
        x = u32(blk, j); j += 4; c = x >> 24; a = x & 0xffffff
        if c == 0x01: va = org + ((a - (1 << 24)) if a & 0x800000 else a)
        elif c == 0x04: runs.append((va, a & 0xffff)); va += (a & 0xffff) * osz
        elif c == 0x0b: break
    HDR = 0x24
    vbase = a16(HDR)
    vbytes = bytearray(); newva = []; pts = []
    for va, n in runs:
        newva.append(vbase + len(vbytes))
        for k in range(n):
            src = blk[va + k * osz: va + (k + 1) * osz]
            v = bytearray(nsz)
            for name, (o, fmt, cnt) in OF.items():
                if name == 'p': continue
                no = NF[name][0]; sz = struct.calcsize('<' + fmt * cnt)
                v[no:no + sz] = src[o:o + sz]
            p = struct.unpack_from('<3h', src, OF['p'][0])
            q = [p[0] / 32768.0, p[1] / 32768.0, p[2] / 32768.0]
            w = [sum(q[i] * W[i][kk] for i in range(3)) + T[kk] for kk in range(3)]
            struct.pack_into('<3f', v, NF['p'][0], *w); pts.append(w)
            if 'n' in OF:
                o, fmt, cnt = OF['n']; assert fmt == 'b'
                nn = struct.unpack_from('<3b', src, o)
                m = [sum(nn[i] * NT[i][kk] for i in range(3)) for kk in range(3)]
                L = math.sqrt(sum(x * x for x in m)) or 1.0
                struct.pack_into('<3b', v, NF['n'][0], *[max(-127, min(127, int(round(x / L * 127)))) for x in m])
            vbytes += v
    origin = a16(vbase + len(vbytes))
    out = bytearray(origin)
    out[vbase:vbase + len(vbytes)] = vbytes
    cen = [(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)]
    rad = max(math.sqrt(sum((p[i] - cen[i]) * (p[i] - cen[i]) for i in range(3))) for p in pts)
    struct.pack_into('<f', out, 0x0c, rad)
    out += struct.pack('<I', origin | (u32(blk, org) & 0xff000000))
    k = 0; j = org + 4
    while True:
        x = u32(blk, j); j += 4; c = x >> 24
        if c == 0x12: x = 0x12000000 | nvt
        elif c == 0x01:
            rel = (newva[k] - origin) & 0xffffff; k += 1; x = 0x01000000 | rel
        out += struct.pack('<I', x)
        if c == 0x0b: break
    assert k == len(runs)
    return bytes(out), origin, pts


def rewrite_disp(hub, src, W, T, A, new_mat0, mp_new, dp_new, shift, host, items=None):
    """items: [(part, W, T, A)] to draw (default: every part of src with W, T, A): one new material block each"""
    blocks = [float_block(p, W_, T_, A_) for p, W_, T_, A_ in (items or [(p, W, T, A) for p in src.parts])]
    NEWMAT = len(blocks); NNEW = BLK * NEWMAT
    cm = chunk_map(hub); dp, ds = cm['DISP']; mp, ms = cm['MS00']
    od = bytes(hub[dp:dp + ds]); d = bytearray(od)
    R = disp.records(od); NR = len(R); L0 = R[0]['at']; LEND = R[-1]['at'] + 8
    idx_at = {r['at']: k for k, r in enumerate(R)}
    nmat = u32(od, S0 + 0x4c)
    g = rp(od, S0 + 0x64); ng = u32(od, S0 + 0x60); last = g + (ng - 1) * 0x24
    w20 = u32(od, last + 0x20)
    assert (w20 >> 16) + (w20 & 0xffff) == nmat, 'last group is not the last material range'
    # insertion point: the RET (0x84) that ends the last group's chain
    k = idx_at[rp(od, last + 4)]
    while R[k]['type'] != 0x84: k += 1
    INS = k
    nidx = lambda j: j if j < INS else j + NNEW
    # ---- host instance
    ninst = u32(od, S0 + 0x10); it = rp(od, S0 + 0x14)
    he = it + 12 * host; hn = u32(od, he); hmat = rp(od, he + 4); hrec = rp(od, he + 8)
    h82 = u32(od, hrec); mtx = R[h82 - 1]['tgt']
    assert R[h82 - 1]['type'] == 0x83 and R[h82]['type'] == 0x82
    m = [struct.unpack('<f', struct.pack('<I', (u32(od, mtx + 12 + 4 * q) & 0xffffff) << 8))[0] for q in range(12)]
    ident = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
    assert all(abs(a - b) < 1e-4 for a, b in zip(m, ident)), 'host instance matrix is not identity: %s' % m
    np_ = rp(od, S0 + 0x18); st_ = rp(od, S0 + 0x1c); rec_ = rp(od, S0 + 0x20); mat_ = rp(od, S0 + 0x24)
    t28 = rp(od, S0 + 0x28)
    assert u32(od, np_ + 0) is not None and struct.unpack_from('<H', od, np_ + 2 * host)[0] == hn
    hstart = struct.unpack_from('<H', od, st_ + 2 * host)[0]
    assert hrec == rec_ + 4 * hstart and hmat == mat_ + 4 * hstart, 'host arrays do not follow starts[]'
    rec_len = mat_ - rec_; mat_len = t28 - mat_
    # after an earlier insertion both arrays sit at the DISP end (recarr, then matarr) and t28 is still the old
    # neighbour: they hold one entry per part either way (4 x max(start + nparts), checked on the stock hub)
    nall = 4 * max(struct.unpack_from('<H', od, st_ + 2 * q)[0] + struct.unpack_from('<H', od, np_ + 2 * q)[0]
                   for q in range(u32(od, S0 + 0x10)))
    if mat_len != rec_len: rec_len = mat_len = nall
    assert rec_len == mat_len == nall, (rec_len, mat_len, nall)
    # ---- meshes (into the old list area if they fit, else appended)
    room = a16(L0); need = room
    for b_, o_, _ in blocks: need = a16(need) + len(b_)
    use_old = need <= LEND
    cur = a16(len(d))
    pos = {}
    def alloc(name, size, align=16):
        nonlocal cur
        cur = (cur + align - 1) // align * align; pos[name] = cur; cur += size
    if use_old:
        c = a16(L0)
        d[L0:LEND] = bytes(LEND - L0)
        for j, (b_, o_, _) in enumerate(blocks):
            c = a16(c); pos[('blk', j)] = c; c += len(b_)
    else:
        for j, (b_, o_, _) in enumerate(blocks): alloc(('blk', j), len(b_))
    alloc('list', (NR + NNEW) * 8)
    alloc('recarr', rec_len + 4 * NEWMAT, 4); alloc('matarr', mat_len + 4 * NEWMAT, 4)
    alloc('scratch', NEWMAT * 0x34, 8); alloc('stub', NEWMAT * 8, 8)
    alloc('m28', NEWMAT * 8, 8); alloc('m2c', NEWMAT * 8, 8)
    alloc('structs', NEWMAT * 0x44, 8); alloc('matptrs', (nmat + NEWMAT) * 4, 8)
    d += bytes(a16(cur) - len(d))
    for j, (b_, o_, _) in enumerate(blocks): d[pos[('blk', j)]:pos[('blk', j)] + len(b_)] = b_
    def wptr(fo, tgt): struct.pack_into('<i', d, fo, tgt - fo if tgt is not None else 0)
    LN = pos['list']; at_new = lambda j: LN + 8 * j
    # ---- copy the old records, remapping targets
    retarget = 0
    for j, r in enumerate(R):
        raw = bytes(od[r['at']:r['at'] + 8]); na = at_new(nidx(j)); t = r['tgt']
        if t is None:
            d[na:na + 8] = raw; continue
        if L0 <= t < LEND:
            assert (t - L0) % 8 == 0; ti = (t - L0) // 8
            nt = at_new(nidx(ti))
            if ti == INS and r['type'] == 0x85: nt = at_new(INS); retarget += 1    # last old block now skips to the new blocks
            newtgt = nt
        elif r['type'] == 0x80:
            kk = (dp + t - shift) - (mp + 16); assert kk % MAT == 0 and 0 <= kk // MAT < nmat
            d[na:na + 8] = rec_bytes(raw[0], raw[1], raw[3], raw[7], (mp_new + 16 + kk) - (dp_new + na)); continue
        else:
            newtgt = t
        d[na:na + 8] = rec_bytes(raw[0], raw[1], raw[3], raw[7], newtgt - na)
    assert retarget == 1, 'expected exactly one 0x85 skipping to the last RET, got %d' % retarget
    # ---- the new blocks
    ex80 = next(r for r in R if r['type'] == 0x80); ex83 = R[h82 - 1]
    b80 = od[ex80['at']:ex80['at'] + 8]; b83 = od[ex83['at']:ex83['at'] + 8]
    for jb in range(NEWMAT):
        base = INS + BLK * jb; A_ = lambda q: at_new(base + q)
        nxt = at_new(base + BLK)                                   # next block's 0x85, or the RET (at index INS+NNEW)
        d[A_(0):A_(0) + 8] = rec_bytes(0x85, 0, 0x10, 0x08, nxt - A_(0))
        d[A_(1):A_(1) + 8] = bytes([0x87, 0, 0, 0, 0, 0, 0, 0]); d[A_(2):A_(2) + 8] = bytes([0x87, 0, 0, 0, 0, 0, 0, 0])
        d[A_(3):A_(3) + 8] = rec_bytes(0x80, b80[1], b80[3], b80[7], (mp_new + 16 + (new_mat0 + jb) * MAT) - (dp_new + A_(3)))
        d[A_(4):A_(4) + 8] = bytes([0x8b, 0, 0, 0x10, 0, 0, 0, 0x08])
        d[A_(5):A_(5) + 8] = rec_bytes(0x83, b83[1], b83[3], b83[7], mtx - A_(5))
        d[A_(6):A_(6) + 8] = rec_bytes(0x82, 0, 0, 0, (pos[('blk', jb)] + blocks[jb][1]) - A_(6))
    struct.pack_into('<I', d, S0 + 4, NR + NNEW); wptr(S0 + 8, LN)
    # ---- groups
    for gi in range(ng):
        e = g + gi * 0x24; t = rp(od, e + 4)
        if t is not None and L0 <= t < LEND: wptr(e + 4, at_new(nidx((t - L0) // 8)))
    struct.pack_into('<I', d, last + 0x20, (w20 & 0xffff0000) | ((w20 & 0xffff) + NEWMAT))
    # ---- material structs (old: block pointers remapped) + new ones
    mt_old = rp(od, S0 + 0x54)
    sts = [rp(od, mt_old + 4 * i) for i in range(nmat)]
    for s in sts:
        for f in (0x0c, 0x18):
            t = rp(od, s + f)
            if t is not None and L0 <= t < LEND: wptr(s + f, at_new(nidx((t - L0) // 8)))
    mpn = pos['matptrs']
    for i in range(nmat): wptr(mpn + 4 * i, sts[i])
    for jb in range(NEWMAT):
        st = pos['structs'] + jb * 0x44; base = INS + BLK * jb
        wptr(st + 0, S0); struct.pack_into('<I', d, st + 4, nmat + jb)
        wptr(st + 8, pos['scratch'] + jb * 0x34)
        wptr(st + 0xc, at_new(base)); wptr(st + 0x18, at_new(base + 4))
        d[pos['stub'] + jb * 8:pos['stub'] + jb * 8 + 8] = struct.pack('<II', 0x1000008d, 0x08000000)
        wptr(st + 0x10, pos['stub'] + jb * 8)
        struct.pack_into('<I', d, st + 0x20, 1)
        wptr(st + 0x28, pos['m28'] + jb * 8); wptr(st + 0x2c, pos['m2c'] + jb * 8)
        struct.pack_into('<I', d, st + 0x38, 1)
        wptr(mpn + 4 * (nmat + jb), st)
    struct.pack_into('<I', d, S0 + 0x4c, nmat + NEWMAT); wptr(S0 + 0x54, mpn)
    # ---- instance arrays: recarr (record indices, remapped) / matarr, host run +3
    ins_off = 4 * (hstart + hn)                                   # byte offset inside the arrays where the 3 go
    rn = pos['recarr']; mn = pos['matarr']
    old_rec = [u32(od, rec_ + 4 * q) for q in range(rec_len // 4)]
    new_rec = [nidx(v) for v in old_rec]
    new_rec[ins_off // 4:ins_off // 4] = [INS + BLK * jb + 6 for jb in range(NEWMAT)]
    for q, v in enumerate(new_rec): struct.pack_into('<I', d, rn + 4 * q, v)
    old_mat = od[mat_:mat_ + mat_len]
    nm_ = old_mat[:ins_off] + b''.join(struct.pack('<I', nmat + jb) for jb in range(NEWMAT)) + old_mat[ins_off:]
    d[mn:mn + len(nm_)] = nm_
    wptr(S0 + 0x20, rn); wptr(S0 + 0x24, mn)
    moved = lambda o: o if o < ins_off or (o == ins_off and False) else o + 4 * NEWMAT
    for ii in range(ninst):
        e = it + 12 * ii
        ro = rp(od, e + 8) - rec_; mo = rp(od, e + 4) - mat_
        assert 0 <= ro <= rec_len and 0 <= mo <= mat_len
        if ii == host: nro, nmo = ro, mo
        else: nro = ro + (4 * NEWMAT if ro >= ins_off else 0); nmo = mo + (4 * NEWMAT if mo >= ins_off else 0)
        wptr(e + 8, rn + nro); wptr(e + 4, mn + nmo)
        s_ = struct.unpack_from('<H', od, st_ + 2 * ii)[0]
        if ii != host and 4 * s_ >= ins_off: struct.pack_into('<H', d, st_ + 2 * ii, s_ + NEWMAT)
    struct.pack_into('<I', d, he, hn + NEWMAT)
    struct.pack_into('<H', d, np_ + 2 * host, hn + NEWMAT)
    # ---- special names (NTBL, cross chunk)
    ns = u32(od, S0 + 0x6c); sp_ = rp(od, S0 + 0x70)
    for i in range(ns):
        fo = sp_ + i * 0xd0 + 0xb4
        if i32(od, fo): struct.pack_into('<i', d, fo, i32(od, fo) - shift - (dp_new - dp))
    d[4:8] = struct.pack('<I', len(d))
    pts = [p for _, _, ps in blocks for p in ps]
    info = dict(INS=INS, list_at=LN, meshes_in_old_area=use_old, mesh_bytes=sum(len(b_) for b_, _, _ in blocks),
                disp_old=ds, disp_new=len(d), host=host, host_parts=(hn, hn + NEWMAT), mtx=mtx,
                world_min=[min(p[i] for p in pts) for i in range(3)], world_max=[max(p[i] for p in pts) for i in range(3)])
    return bytes(d), info


def main():
    args = sys.argv[1:]; posn = []; i = 0
    while i < len(args):
        if args[i].startswith('--'): i += 2; continue
        posn.append(args[i]); i += 1
    if len(posn) != 3: raise SystemExit(__doc__)
    hub = open(posn[0], 'rb').read(); srcb = open(posn[1], 'rb').read()
    x0, z0, yaw = opt('--x', 67.75), opt('--z', -1.65), opt('--yaw', 0.0)
    length, width = opt('--length', 1.88), opt('--width', None)
    host = opt('--inst', 257, int)
    ter = opt('--ter', '', str); y0 = opt('--y', None); fy = None
    if y0 is None:
        fy = ABM.floor_y(ter, x0, z0) if os.path.exists(ter) else None
        y0 = fy if fy is not None else 0.0
    src = ABM.Src(srcb); src.flatten()
    A, t, tinfo = ABM.plan_transform(src, x0, y0, z0, yaw, length, width)
    W = [[src.half[i] * A[i][k] for k in range(3)] for i in range(3)]
    T = [sum(src.cen[i] * A[i][k] for i in range(3)) + t[k] for k in range(3)]
    cm = chunk_map(hub); mp, ms = cm['MS00']; tp, ts = cm['TST0']; dp, ds = cm['DISP']
    R = disp.records(hub[dp:dp + ds])
    res = {((dp + r['tgt']) - (mp + 16)) % MAT for r in R if r['type'] == 0x80}
    assert len(res) == 1; shift = res.pop()
    if shift: print('note: input DISP cross-chunk pointers are off by %d bytes: repairing' % shift)
    new_tst, ntex = ABM.append_tst0(hub[tp:tp + ts], list(src.tex_raw))
    tex_new = {t_: ntex + k for k, t_ in enumerate(src.tex_order)}
    recs = []
    for m, t_ in src.mats:
        m = bytearray(m); struct.pack_into('<i', m, 0x2a8, tex_new[t_] if t_ >= 0 else -1); recs.append(bytes(m))
    new_ms, nmat = ABM.append_ms00(hub[mp:mp + ms], mp + (len(new_tst) - ts), recs)
    dp_new = dp + (len(new_tst) - ts) + (len(new_ms) - ms); mp_new = mp + (len(new_tst) - ts)
    new_disp, info = rewrite_disp(hub, src, W, T, A, nmat, mp_new, dp_new, shift, host)
    out = nu20.replace_chunk(hub, 'TST0', new_tst)
    out = nu20.replace_chunk(out, 'MS00', new_ms)
    out = nu20.replace_chunk(out, 'DISP', new_disp)
    cm2 = chunk_map(out); assert cm2['DISP'][0] == dp_new and cm2['MS00'][0] == mp_new
    for tag in cm:
        if tag not in ('TST0', 'MS00', 'DISP'):
            a_, s_ = cm[tag]; b_, s2 = cm2[tag]
            assert hub[a_:a_ + s_] == out[b_:b_ + s2], tag + ' changed'
    open(posn[2], 'wb').write(out)
    print('walkway drawn by instance %d: %s -> %s (%d -> %d bytes)' % (host, posn[0], posn[2], len(hub), len(out)))
    print(' placement x=%.3f y=%.4f z=%.3f yaw=%.1f (floor %s)' % (x0, y0, z0, yaw, 'from ter' if fy is not None else 'default/--y'))
    print(' world bounds of the new meshes: min %s max %s' % (['%.3f' % v for v in info['world_min']], ['%.3f' % v for v in info['world_max']]))
    print(' DISP %d -> %d; master list moved to 0x%x, +%d records inserted at index %d; meshes %d bytes (%s)'
          % (info['disp_old'], info['disp_new'], info['list_at'], NNEW, info['INS'], info['mesh_bytes'],
             'in the old list area' if info['meshes_in_old_area'] else 'appended'))
    print(' host parts %d -> %d, materials %d -> %d, textures %d -> %d' % (info['host_parts'] + (nmat, nmat + NEWMAT, ntex, ntex + NEWMAT)))


if __name__ == '__main__':
    main()

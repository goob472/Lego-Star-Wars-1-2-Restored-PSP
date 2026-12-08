"""Verify add_bridge_mesh.py output and draw the check image.

usage: python3 verify_bridge_mesh.py <tool input (hub, e.g. after add_bridge.py)> <out map.psc> <endor_a.psc> <png> [clean hub map.psc]
(the optional clean hub is only used to prove the special names still resolve when the input already carries add_bridge.py's shift)
(no emulator: parses the files with nu20 / disp / tst0 and compares old vs new.)
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_bridge_mesh as M
import nu20, disp, tst0
from add_bridge_mesh import u32, i32, rp, chunk_map, MAT

old_p, new_p, src_p, png = sys.argv[1:5]
clean_p = sys.argv[5] if len(sys.argv) > 5 else old_p
ob = open(old_p, 'rb').read(); nb = open(new_p, 'rb').read(); sb = open(src_p, 'rb').read()
oc, nc, sc = chunk_map(ob), chunk_map(nb), chunk_map(sb)
ok = True
def check(c, msg):
    global ok
    print(('PASS ' if c else 'FAIL ') + msg); ok &= bool(c)

print('chunks old:', ' '.join('%s:%d' % (t, s) for t, (p, s) in oc.items()))
print('chunks new:', ' '.join('%s:%d' % (t, s) for t, (p, s) in nc.items()))
check(nu20.chunks(nb)[1] == len(nb) and struct.unpack_from('<i', nb, 4)[0] == -len(nb), 'NU20 walk reaches EOF, header size = -len')
for t in oc:
    if t not in ('TST0', 'MS00', 'DISP'):
        check(ob[oc[t][0]:oc[t][0] + oc[t][1]] == nb[nc[t][0]:nc[t][0] + nc[t][1]], '%s chunk byte identical' % t)

# ---- TST0
ot = tst0.parse_psp(ob[oc['TST0'][0]:oc['TST0'][0] + oc['TST0'][1]]); nt = tst0.parse_psp(nb[nc['TST0'][0]:nc['TST0'][0] + nc['TST0'][1]])
st = tst0.parse_psp(sb[sc['TST0'][0]:sc['TST0'][0] + sc['TST0'][1]])
same = lambda a, b: (a['w'], a['h'], a.get('idx'), a.get('clut')) == (b['w'], b['h'], b.get('idx'), b.get('clut'))
check(len(nt) == len(ot) + 3 and all(same(a, b) for a, b in zip(ot, nt)), 'TST0: %d original textures decode identically, +3 new (%d total)' % (len(ot), len(nt)))
src = M.Src(sb)
for k, t_ in enumerate(src.tex_order):
    check(same(st[t_], nt[len(ot) + k]), 'TST0: new texture %d == Endor texture %d (%dx%d)' % (len(ot) + k, t_, nt[len(ot) + k]['w'], nt[len(ot) + k]['h']))
tc = nb[nc['TST0'][0]:nc['TST0'][0] + nc['TST0'][1]]
check(all((12 + i * 40 + 28 + struct.unpack_from('<i', tc, 12 + i * 40 + 28)[0]) % 16 == (nc['TST0'][0] % 16) for i in range(len(nt))), 'TST0: all texture data 16-aligned')

# ---- MS00
oms = ob[oc['MS00'][0] + 16:oc['MS00'][0] + 16 + 321 * MAT]; nms = nb[nc['MS00'][0] + 16:nc['MS00'][0] + 16 + 324 * MAT]
check(u32(nb, nc['MS00'][0] + 8) == 324 and oms == nms[:321 * MAT], 'MS00: count 324, the 321 original records are byte identical')
for j in range(3):
    m = bytearray(nms[(321 + j) * MAT:(322 + j) * MAT]); s_m, s_t = src.mats[j]
    tn = struct.unpack_from('<i', m, 0x2a8)[0]; struct.pack_into('<i', m, 0x2a8, s_t)
    check(bytes(m) == bytes(s_m) and tn == len(ot) + src.tex_order.index(s_t), 'MS00: new material %d == Endor material %d with texture %d' % (321 + j, src.parts[j]['mat'], tn))

# ---- DISP
odp, ods = oc['DISP']; ndp, nds = nc['DISP']
od = ob[odp:odp + ods]; nd = nb[ndp:ndp + nds]
OR = disp.records(od); NR = disp.records(nd)
NO = len(OR)                                 # old record count (the end record is the last one)
added = len(NR) - NO
mode = 'data' if added == 0 else ('full' if NR[NO - 1]['cmd'] == 0x0a else 'nodraw')
print('DISP mode detected from the output: %s (%d records added)' % (mode, added))
check(added in (0, M.NREC) and u32(nd, 8 + 4) == len(NR), 'DISP: master list %d -> %d records, header count matches' % (NO, len(NR)))
L0 = OR[0]['at']
check(NR[0]['at'] == L0 == rp(nd, 8 + 8) and ndp % 16 == 0 and nds % 16 == 0 and u32(nd, 4) == nds, 'DISP: master list still at chunk offset 0x%x (header +8 unchanged), chunk 16-aligned, size field ok' % L0)
mpo, mpn = oc['MS00'][0], nc['MS00'][0]
# every original record (except the end record) is BYTE identical, except the 0x80 CALLs (cross-chunk distance to MS00 changed)
bad = 0; n80 = 0
for i in range(NO - 1):
    a, b = od[OR[i]['at']:OR[i]['at'] + 8], nd[NR[i]['at']:NR[i]['at'] + 8]
    if OR[i]['type'] == 0x80:
        n80 += 1
        ko = odp + OR[i]['tgt'] - (mpo + 16)
        if (ko % MAT) and ko >= 0: ko -= ko % MAT                  # clean input has no add_bridge phase; tolerate it on the old side
        kn = ndp + NR[i]['tgt'] - (mpn + 16)
        if not (kn % MAT == 0 and kn // MAT == ko // MAT and a[0] == b[0] and a[1] == b[1] and a[3] == b[3] and a[7] == b[7]): bad += 1
    elif a != b: bad += 1
check(bad == 0, 'DISP: all %d original records byte identical (%d 0x80 CALLs re-pointed to the same material index)' % (NO - 1, n80))
# nothing else in the old DISP bytes changed except: header, 0x80 record fields, end record / path string area (mode != data),
# the last group's +4 (and +0x20 with --in-group) and the specials' NTBL name pointers
E0 = OR[-1]['at']; PATH_END = (rp(od, 8 + 0x14))
allowed = [(0, 0x90), (L0, L0 + NO * 8 - 8)]
if mode != 'data': allowed.append((E0, PATH_END))
gl = rp(od, 8 + 0x64) + (u32(od, 8 + 0x60) - 1) * 0x24
allowed += [(gl + 4, gl + 8), (gl + 0x20, gl + 0x24)]
spo = rp(od, 8 + 0x70)
allowed += [(spo + i * 0xd0 + 0xb4, spo + i * 0xd0 + 0xb8) for i in range(u32(od, 8 + 0x6c))]
bad = [o for o in range(ods) if od[o] != nd[o] and not any(a_ <= o < b_ for a_, b_ in allowed)]
check(not bad, 'DISP: the only old bytes that differ are header / 0x80 rel fields / end record + path string area / last group +4 / special name ptrs (%d unexpected)' % len(bad))

# instance tables are untouched (no record index moved)
ninst = u32(od, 8 + 0x10); check(u32(nd, 8 + 0x10) == ninst, 'DISP: %d instances unchanged' % ninst)
ito, itn = rp(od, 8 + 0x14), rp(nd, 8 + 0x14); bad = 0
for ii in range(ninst):
    eo, en = ito + ii * 12, itn + ii * 12
    n = u32(od, eo); ro = rp(od, eo + 8); rn = rp(nd, en + 8); mo_ = rp(od, eo + 4); mn_ = rp(nd, en + 4)
    if u32(nd, en) != n or ro != rn or mo_ != mn_: bad += 1; continue
    if ro is None: continue
    for k in range(max(n, 1)):
        if u32(od, ro + 4 * k) != u32(nd, rn + 4 * k): bad += 1
check(bad == 0, 'DISP: instance table, material and record-index arrays byte identical (records did not move)')
for o in (0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c, 0x30, 0x34, 0x48, 0x58, 0x5c, 0x64, 0x70, 0x7c, 0x80, 0x88):
    pass
check(all(rp(od, 8 + o) == rp(nd, 8 + o) for o in (0x14, 0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c, 0x30, 0x34, 0x48, 0x58, 0x5c, 0x64, 0x70, 0x7c, 0x80, 0x88)), 'DISP: all other header pointers (instance tables, bitsets, groups, specials, +0x7c/+0x80/+0x88) unchanged')

# materials / groups / structs
nm_o, nm_n = u32(od, 8 + 0x4c), u32(nd, 8 + 0x4c)
check((nm_o, nm_n) == (321, 324), 'DISP: material count 321 -> 324')
mto, mtn = rp(od, 8 + 0x54), rp(nd, 8 + 0x54); bad = 0
for i in range(nm_n):
    st = rp(nd, mtn + 4 * i)
    if u32(nd, st + 4) != i or rp(nd, st) != 8: bad += 1
    if i < nm_o:
        so = rp(od, mto + 4 * i)
        if od[so:so + 0x44] != nd[st:st + 0x44] and any(rp(od, so + o) != rp(nd, st + o) for o in (0, 8, 0xc, 0x10, 0x18, 0x28, 0x2c)): bad += 1
        if so != st: bad += 1                                                   # original structs stay where they were
    else:
        for o, ty in ((0xc, 0x85), (0x18, 0x8b)):
            q = rp(nd, st + o)
            if nd[q] != ty or nd[q + 3] != 0x10: bad += 1
        if rp(nd, st + 0x10) is None or rp(nd, st + 8) is None or u32(nd, st + 0x20) != 1: bad += 1
check(bad == 0, 'DISP: 324 material structs consistent (originals untouched in place, +4 index, 3 new ones with their own dummy 0x85/0x8b, never in a chain)')
go, gn = rp(od, 8 + 0x64), rp(nd, 8 + 0x64); ng = u32(nd, 8 + 0x60)
gsum = [(i32(nd, gn + k * 0x24), u32(nd, gn + k * 0x24 + 0x20) & 0xffff, u32(nd, gn + k * 0x24 + 0x20) >> 16) for k in range(ng)]
gold = [(i32(od, go + k * 0x24), u32(od, go + k * 0x24 + 0x20) & 0xffff, u32(od, go + k * 0x24 + 0x20) >> 16) for k in range(ng)]
ingroup = gsum[-1][1] == gold[-1][1] + 3
check(gsum[:-1] == gold[:-1] and (gsum[-1] == gold[-1] or ingroup), 'DISP: groups %s%s' % (gsum[-2:], ' (last group extended by the 3 new materials)' if ingroup else ' (original group ranges unchanged; the new materials are in no group)'))
idx = {r['at']: i for i, r in enumerate(NR)}
heads = [idx[rp(nd, gn + k * 0x24 + 4)] for k in range(ng)]
heads_o = [{r['at']: i for i, r in enumerate(OR)}[rp(od, go + k * 0x24 + 4)] for k in range(ng)]
check(heads[:-1] == heads_o[:-1], 'DISP: groups 0..%d start at the same records as before' % (ng - 2))
if mode == 'data':
    check(heads == heads_o, 'DISP: (data-only) last group head unchanged')
else:
    check(heads[-1] == NO - 1, 'DISP: last group now starts at the new chain (record %d, was %d)' % (NO - 1, heads_o[-1]))

# specials + names (cross chunk, vs the clean file)
def names(b, c, d, dp):
    n = u32(d, 8 + 0x6c); sp = rp(d, 8 + 0x70); out = []
    for i in range(n):
        q = dp + rp(d, sp + i * 0xd0 + 0xb4); out.append(b[q:b.index(0, q)])
    return out
cb = open(clean_p, 'rb').read(); cc = chunk_map(cb)
a, b = names(cb, cc, cb[cc['DISP'][0]:cc['DISP'][0] + cc['DISP'][1]], cc['DISP'][0]), names(nb, nc, nd, ndp)
check(a == b and len(a) == 1161, 'DISP: all %d special names resolve to the same NTBL strings as in the clean hub' % len(a))
sp_o, sp_n = rp(od, 8 + 0x70), rp(nd, 8 + 0x70)
check(all(od[sp_o + i * 0xd0:sp_o + i * 0xd0 + 0xb0] == nd[sp_n + i * 0xd0:sp_n + i * 0xd0 + 0xb0] for i in range(1161)), 'DISP: special records (matrices/bounds) unchanged')
sp0, sp1 = rp(od, 8), rp(nd, 8)
pso, psn = rp(od, 8 + 0), rp(nd, 8 + 0)
check(od[pso:od.index(0, pso)] == nd[psn:nd.index(0, psn)], 'DISP: source path string kept (%s)' % ('moved' if pso != psn else 'in place'))
tail_zero = all(b == 0 for b in nd[NR[-1]['at'] + 8:rp(nd, 8 + 0x14)]) if mode != 'data' else True
check(tail_zero, 'DISP: nothing but zeros between the new end record and the instance table')

# ---- the new object: decoded from the OUTPUT file only
I = NO - 1
if mode != 'data':
    newr = NR[I:I + 9]
    check([r['type'] for r in newr] == [0x80, 0x83, 0x82] * 3 and NR[I + 9]['type'] == 0x85 and NR[I + 10]['type'] == 0x8e and len(NR) == I + 11,
          'new chain = [80 83 82] x 3 + 85 (BASE/JUMP) + end 8e at records %d..%d' % (I, I + 10))
    check(NR[I + 9]['tgt'] == OR[heads_o[-1]]['at'] and NR[I + 9]['cmd'] == 0x08 and nd[NR[I + 9]['at'] + 3] == 0x10, 'new chain ends in BASE+JUMP back to the old head (record %d, a 0x85)' % heads_o[-1])
    want = (0x0a, 0x10) if mode == 'full' else (0, 0)
    check(all(r['cmd'] == want[0] and nd[r['at'] + 3] == want[1] for r in newr),
          'new records carry %s' % ('BASE (0x10) + CALL (0x0a) GE commands (live draws)' if mode == 'full' else 'NOP/NOP (debug: loader still converts them, GE executes nothing)'))
    check(len({nd[r['tgt']:r['tgt'] + 0xc0] for r in newr if r['type'] == 0x83}) == 1, 'the 3 matrix CALLs share one matrix list')
    check(all(nd[r['tgt'] + 3] == 0x10 and nd[r['tgt'] + 1] & 5 == 0 for r in newr if r['type'] == 0x83), 'matrix list head is BASE/JUMP with flags&5 == 0 (loader jumps to the matrix upload, not the RET)')
    def mat_of(r): return (ndp + r['tgt'] - (mpn + 16)) // MAT
    exp_cnt = [p['ncount'] for p in src.parts]
    def world(d, rec_m, rec_s):
        mo = rec_s['tgt']; m = disp.decode_mesh(d, mo); t = rec_m['tgt']
        raw = struct.unpack_from('<16f', d, t + 128)
        W = [raw[0:3], raw[4:7], raw[8:11]]; T = raw[12:15]
        pts = []
        for prim, vs in m['strips']:
            for v in vs:
                s = 1.0 if m['posf'] else 1 / 32768.0
                pts.append(tuple(sum(v[i] * s * W[i][k] for i in range(3)) + T[k] for k in range(3)))
        return m, pts
    allp = []
    for j in range(3):
        rm, rs = NR[I + j * 3 + 1], NR[I + j * 3 + 2]
        m, pts = world(nd, rm, rs); allp += pts
        n = sum(len(v) for _, v in m['strips'])
        mo_ = rs['tgt']
        check(n == exp_cnt[j] and mat_of(NR[I + j * 3]) == 321 + j and nd[mo_ - (u32(nd, mo_) & 0xffffff) + 0x1c] & 2 == 0, 'new part %d: %d vertices (source %d), material %d, mesh block unprocessed (loader flag clear)' % (j, n, exp_cnt[j], mat_of(NR[I + j * 3])))
    bb = [(min(p[k] for p in allp), max(p[k] for p in allp)) for k in range(3)]
    print('new object world bbox: x %.3f..%.3f (len %.3f)  y %.3f..%.3f  z %.3f..%.3f (width %.3f)' % (bb[0] + (bb[0][1] - bb[0][0],) + bb[1] + bb[2] + (bb[2][1] - bb[2][0],)))
    m, pts = world(nd, NR[I + 7], NR[I + 8]); print('plank part (mat 323) world y-range: %.4f..%.4f  (deck top = floor y)' % (min(p[1] for p in pts), max(p[1] for p in pts)))
    PX, PZ = 67.75, -1.65   # placement (the owner 2026-12-07: north-east of the tip, island edge)
    check(abs(bb[0][0] - PX) < 0.02 and abs(bb[0][1] - (PX + 1.88)) < 0.04 and abs((bb[2][0] + bb[2][1]) / 2 - PZ) < 0.02, 'bbox starts at x=%.2f (island edge), ~1.88 long, centred on z=%.2f' % (PX, PZ))

# ---- picture
from PIL import Image, ImageDraw
import numpy as np
def draws(d, R, mats_raw):
    out = []
    for i in range(1, len(R)):
        if R[i]['type'] == 0x82 and R[i - 1]['type'] == 0x83: out.append((i, R[i - 1]['tgt'], R[i]['tgt']))
    return out
def ge_matrix(d, t):
    v = [struct.unpack('<f', struct.pack('<I', (u32(d, t + 12 + 4 * k) & 0xffffff) << 8))[0] for k in range(12)]
    return np.array(v[:9]).reshape(3, 3), np.array(v[9:12])
X0, X1, Z0, Z1, Y0, Y1 = 62.0, 70.0, -3.0, 3.0, -1.2, 2.2
SC = 110
def tris_world(d, mt, mo):
    m = disp.decode_mesh(d, mo); W, T = ge_matrix(d, mt); s = 1.0 if m['posf'] else 1 / 32768.0
    out = []
    for prim, vs in m['strips']:
        P = np.array([v[:3] for v in vs], float) * s @ W + T
        if prim == 4:
            for k in range(len(P) - 2): out.append(P[k:k + 3])
        elif prim == 3:
            for k in range(0, len(P) - 2, 3): out.append(P[k:k + 3])
        elif prim == 5:
            for k in range(1, len(P) - 1): out.append(np.array([P[0], P[k], P[k + 1]]))
    return out
cache = {}
allt = []
for tag, d, R in (('old', nd, NR),):
    for i, mt, mo in draws(d, R, None):
        isnew = mode != 'data' and I <= i < I + 11
        try:
            key = (mt, mo)
            if key not in cache: cache[key] = tris_world(d, mt, mo)
            T_ = cache[key]
        except Exception:
            continue
        if not T_: continue
        arr = np.array(T_)
        if arr[:, :, 0].max() < X0 or arr[:, :, 0].min() > X1 or arr[:, :, 2].max() < Z0 or arr[:, :, 2].min() > Z1: continue
        if not isnew and (arr[:, :, 1].max() - arr[:, :, 1].min() > 6 and (arr[:, :, 0].max() - arr[:, :, 0].min()) > 6): pass
        allt.append((arr, isnew))
print('triangle groups drawn:', len(allt), 'new:', sum(1 for _, n in allt if n))
W_, H_ = int((X1 - X0) * SC), int((Z1 - Z0) * SC); H2 = int((Y1 - Y0) * SC)
img = Image.new('RGB', (W_ + 20, H_ + H2 + 70), (24, 24, 28)); dr = ImageDraw.Draw(img)
def px(x, a, A0, A1, flip): return (10 + (x - X0) * SC, 30 + ((A1 - a) if flip else (a - A0)) * SC)
def paint(view):
    items = []
    for arr, isnew in allt:
        for t in arr:
            if view == 'top': dep = t[:, 1].mean()
            else: dep = -t[:, 2].mean()
            items.append((dep, t, isnew))
    items.sort(key=lambda q: q[0])
    for dep, t, isnew in items:
        if view == 'top':
            pts = [(10 + (p[0] - X0) * SC, 30 + (p[2] - Z0) * SC) for p in t]
            h = max(0.0, min(1.0, (dep + 1.5) / 3.0)); col = (int(60 + 120 * h), int(70 + 110 * h), int(80 + 100 * h))
        else:
            pts = [(10 + (p[0] - X0) * SC, 30 + H_ + 30 + (Y1 - p[1]) * SC) for p in t]
            col = (110, 120, 130)
        if isnew: col = (255, 150, 30)
        dr.polygon(pts, fill=col, outline=(255, 220, 120) if isnew else (35, 38, 44))
paint('top'); paint('side')
dr.text((10, 8), 'TOP (x right, z down): hub meshes near the island east tip; new bridge_01 walkway in orange', fill=(230, 230, 230))
dr.text((10, 30 + H_ + 8), 'SIDE (x right, y up), x=%.1f..%.1f' % (X0, X1), fill=(230, 230, 230))
for xx in range(int(X0), int(X1) + 1):
    X = 10 + (xx - X0) * SC
    dr.line([(X, 30), (X, 36)], fill=(200, 200, 200)); dr.text((X + 2, 36), str(xx), fill=(200, 200, 200))
y0px = 30 + H_ + 30 + (Y1 - 0.0) * SC
dr.line([(10, y0px), (10 + W_, y0px)], fill=(90, 200, 90)); dr.text((14, y0px - 12), 'y=0 (island floor)', fill=(90, 200, 90))
img.save(png)
print('wrote', png)
print('ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED')

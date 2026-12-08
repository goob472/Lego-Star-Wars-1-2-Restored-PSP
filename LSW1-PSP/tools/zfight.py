"""zfight.py <scene.gsc> [tex ...] : find near-coplanar overlapping triangles from different instances (z-fighting
candidates on the PSP's 16-bit depth buffer). Prints instance pairs ranked by overlap area, with their gap.
With tex ids given, only pairs where one side uses one of those textures."""
import sys, struct, os
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import nu20, geom, emit


def world_tris(gb):
    c = {t: (p, s) for t, p, s in nu20.chunks(gb)[0]}
    objs = geom.ps2_objects(gb[c['OBJ0'][0]:c['OBJ0'][0] + c['OBJ0'][1]], c['OBJ0'][0])
    mp = c['MS00'][0]
    def mtex(m): return struct.unpack_from('<i', gb, mp + 16 + m * 464 + 0x1a4)[0]
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gb, ip + 8)[0]
    names = {}
    if 'SPEC' in c:
        sp = c['SPEC'][0]; np_ = c['NTBL'][0]
        for i in range(struct.unpack_from('<I', gb, sp + 8)[0]):
            inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
            names[inst] = gb[np_ + 0xc + no:gb.index(b'\0', np_ + 0xc + no)].decode('latin-1')
    objtri = {}
    T, I, M = [], [], []
    for i in range(ni):
        r = ip + 16 + i * 80
        m = np.array(struct.unpack_from('<16f', gb, r)).reshape(4, 4); k = struct.unpack_from('<I', gb, r + 64)[0] & 0xffff
        if k >= len(objs): continue
        if k not in objtri:
            tl = []
            for p in objs[k]['parts']:
                t = mtex(p['material'])
                for s in emit.ps2_strips(p):
                    for j in range(len(s) - 2):
                        tl.append(([s[j][:3], s[j + 1][:3], s[j + 2][:3]], t))
            objtri[k] = tl
        for tri, t in objtri[k]:
            v = np.c_[np.array(tri), np.ones(3)] @ m
            T.append(v[:, :3]); I.append(i); M.append(t)
    return np.array(T), np.array(I), np.array(M), names


def main():
    gb = open(sys.argv[1], 'rb').read(); want = {int(x) for x in sys.argv[2:]}
    T, I, M, names = world_tris(gb)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); area = np.linalg.norm(n, axis=1) / 2
    ok = area > 1e-6; T, I, M, n, area = T[ok], I[ok], M[ok], n[ok], area[ok]
    n = n / (2 * area[:, None]); cen = T.mean(1); d = (n * cen).sum(1)
    # canonical normal direction so opposite-facing coplanar faces share a bucket
    flip = (n[:, 0] < -1e-6) | ((abs(n[:, 0]) <= 1e-6) & ((n[:, 1] < -1e-6) | ((abs(n[:, 1]) <= 1e-6) & (n[:, 2] < 0))))
    cn = np.where(flip[:, None], -n, n); cd = np.where(flip, -d, d)
    key = np.c_[np.round(cn * 50), np.round(cd / 0.05)].astype(int)
    from collections import defaultdict
    B = defaultdict(list)
    for t, k in enumerate(map(tuple, key)): B[k].append(t)
    pairs = defaultdict(lambda: [0.0, 9.0, None])
    for k, lst in B.items():
        cand = []
        for dn in (-1, 0, 1):          # neighbouring distance buckets
            cand += B.get(k[:3] + (k[3] + dn,), [])
        if len(cand) < 2: continue
        cand = np.array(cand); lst = np.array(lst)
        for a in lst:
            o = cand[(I[cand] != I[a])]
            if not len(o): continue
            o = o[(cn[o] @ cn[a]) > 0.998]
            gap = abs(cd[o] - cd[a]); o = o[gap < 0.02]; 
            if not len(o): continue
            # overlap test: centroid of either triangle inside the other (projected onto a's plane)
            for b in o:
                if want and M[a] not in want and M[b] not in want: continue
                if inside(cen[a], T[b], cn[a]) or inside(cen[b], T[a], cn[a]):
                    key2 = (min(I[a], I[b]), max(I[a], I[b]))
                    p = pairs[key2]; p[0] += min(area[a], area[b]); p[1] = min(p[1], abs(cd[a] - cd[b]))
                    p[2] = (cen[a], M[a] if I[a] == key2[0] else M[b], M[b] if I[a] == key2[0] else M[a])
    out = sorted(pairs.items(), key=lambda x: -x[1][0])
    print('%d instance pairs' % len(out))
    for (ia, ib), (ar, gap, (c, ta, tb)) in out[:int(os.environ.get('ZF_TOP', 60))]:
        print('inst %4d %-18s tex %3d | inst %4d %-18s tex %3d  area %.3f  gap %.4f  at %.2f %.2f %.2f' % (
            ia, names.get(ia, ''), ta, ib, names.get(ib, ''), tb, ar / 2, gap, *c))


def inside(p, tri, nrm):
    a, b, c = tri
    s = [np.dot(np.cross(b - a, p - a), nrm), np.dot(np.cross(c - b, p - b), nrm), np.dot(np.cross(a - c, p - c), nrm)]
    return all(x >= -1e-9 for x in s) or all(x <= 1e-9 for x in s)


if __name__ == '__main__':
    main()

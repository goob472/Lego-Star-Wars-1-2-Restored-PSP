r"""Static survey of the billboard ('I1BB') data in converted scenes (no emulator).

  python -I scan_sprites.py [PSC ...]        default: work/lsw1_levels/build/lsw1/psc/*.psc

Per scene: instances with an I1BB descriptor, split by t48 (static 5/7, dynamic 4, clones), billboard meshes, sprites,
and the consistency checks l1sprites.c and the engine clipper (BOOT 0x3404c -> 0x3ed4c -> 0x3ea24) rely on:
  - every part record of an instance is 0x82 and preceded by an 0x83 (0x3ed4c hangs with "Can't handle it." otherwise)
  - billboard mesh: header +0x14 == 0 and +0x18 == 0 (clipper slot count: no-op), VTYPE 0x19e at origin+0x14,
    dummy strip at origin+0x18, PRIMs without VADDR, 4 vertices each
  - one table entry per static block; block words pb[1] == 0 (plain 0x3f590 path)
"""
import os, sys, struct, glob, json
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', '..'))
U = lambda b, o: struct.unpack_from('<I', b, o)[0]
S = lambda b, o: struct.unpack_from('<i', b, o)[0]


def chunks(b):
    out = []; p = 16
    while p + 8 <= len(b):
        tag = b[p:p + 4]; sz = U(b, p + 4)
        if not tag.isalnum() or sz < 8: break
        out.append((tag.decode(), p, sz)); p += sz
    return out


def tgt(d, r): return r + struct.unpack('<i', bytes([d[r + 4], d[r + 5], d[r + 6], d[r + 2]]))[0]


def scan(path):
    b = open(path, 'rb').read()
    cm = {t: (p, s) for t, p, s in chunks(b)}
    if 'DISP' not in cm: return None
    dp, ds = cm['DISP']; d = b[dp:dp + ds]; sc = 8
    nrec = U(d, sc + 4); ninst = U(d, sc + 0x10)
    master = sc + 8 + S(d, sc + 8); itab = sc + 0x14 + S(d, sc + 0x14); t48 = sc + 0x48 + S(d, sc + 0x48)
    r = dict(name=os.path.basename(path), ninst=ninst, blocks=0, static=0, dynamic=0, clones=0, meshes=0, sprites=0,
             s774=0, s772=0, t48={}, bad=[], maxmesh_sprites=0, multi_static=0, normal_slots=0, normal_meshes=0)
    seen = set()
    for ii in range(ninst):
        e = itab + 12 * ii; n = U(d, e)
        if not n: continue
        ra = e + 8 + S(d, e + 8)
        recs = [master + 8 * U(d, ra + 4 * k) for k in range(n)]
        if not U(d, ra) or U(d, ra) >= nrec: continue
        if d[recs[0] - 8] != 0x83: continue
        pb = tgt(d, recs[0] - 8)
        if pb & 15 or pb + 0xd0 > len(d) or U(d, pb + 0xc0) != 0x42423149:
            for rc in recs:                      # survey of normal meshes: clip slot table present?
                if d[rc] == 0x82:
                    mo = tgt(d, rc); hd = mo - (U(d, mo) & 0xffffff)
                    if (mo, 0) not in seen:
                        seen.add((mo, 0)); r['normal_meshes'] += 1; r['normal_slots'] += 1 if U(d, hd + 0x14) else 0
            continue
        tv = d[t48 + ii]; r['t48'][tv] = r['t48'].get(tv, 0) + 1
        r['blocks'] += 1
        dyn = not tv & 1
        r['dynamic' if dyn else 'static'] += 1
        if U(d, pb + 0xcc): r['clones'] += 1
        if d[pb + 1]: r['bad'].append((ii, 'pb[1] = %#x' % d[pb + 1]))
        for k, rc in enumerate(recs):
            if d[rc] != 0x82 or d[rc - 8] != 0x83: r['bad'].append((ii, 'part %d record %#x after %#x' % (k, d[rc], d[rc - 8])))
            elif tgt(d, rc - 8) != pb: r['bad'].append((ii, 'part %d 0x83 targets another block' % k))
        T = pb + 0xc4 + S(d, pb + 0xc4); ne = U(d, pb + 0xc8)
        if not dyn and ne != 1: r['multi_static'] += 1; r['bad'].append((ii, 'static block with %d table entries' % ne))
        part_meshes = {tgt(d, rc) for rc in recs if d[rc] == 0x82}
        for k in range(ne):
            q = T + 48 * k; mo = q + S(d, q); A = q + 4 + S(d, q + 4); ns, prog = struct.unpack_from('<2I', d, q + 12)
            hd = mo - (U(d, mo) & 0xffffff)
            r['meshes'] += 1; r['sprites'] += ns; r['s774' if prog == 774 else 's772'] += ns
            r['maxmesh_sprites'] = max(r['maxmesh_sprites'], ns)
            if mo not in part_meshes: r['bad'].append((ii, 'table mesh is not a part of the instance'))
            if U(d, hd + 0x14) or U(d, hd + 0x18): r['bad'].append((ii, 'sprite mesh header +0x14/+0x18 = %#x/%#x' % (U(d, hd + 0x14), U(d, hd + 0x18))))
            if U(d, mo + 0x14) != 0x1200019e: r['bad'].append((ii, 'VTYPE word %#x' % U(d, mo + 0x14)))
            if U(d, mo + 0x18) >> 24 != 0x10 or U(d, mo + 0x1c) >> 24 != 0x01 or U(d, mo + 0x20) != 0x04040003:
                r['bad'].append((ii, 'dummy strip'))
            if (hd + 0x44) & 15 == 0: r['bad'].append((ii, 'first VADDR 16-aligned: the loader would not zero the dummy strip'))
            j = mo + 0x24; np_ = 0
            while U(d, j) >> 24 != 0x0b and j < mo + 0x4000:
                c = U(d, j) >> 24
                if c == 0x01 or c == 0x10: r['bad'].append((ii, 'BASE/VADDR inside the sprite mesh')); break
                if c == 0x04:
                    np_ += 1
                    if U(d, j) != 0x04040004: r['bad'].append((ii, 'PRIM %#x' % U(d, j))); break
                j += 4
            if np_ != ns: r['bad'].append((ii, 'PRIMs %d != sprites %d' % (np_, ns)))
            if A != hd + 0x44 + 60: r['bad'].append((ii, 'buffer A not after the dummy'))
    return r


def main():
    ps = sys.argv[1:] or sorted(glob.glob(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'lsw1', 'psc', '*.psc')))
    R = [x for x in (scan(p) for p in ps) if x]
    W = [x for x in R if x['blocks']]
    tot = lambda k: sum(x[k] for x in R)
    t48 = {}
    for x in R:
        for k, v in x['t48'].items(): t48[k] = t48.get(k, 0) + v
    print('scenes %d, with billboards %d; sprite instances %d (static %d of which clones %d, dynamic %d); meshes %d; sprites %d '
          '(VU 774 %d, VU 772 %d); t48 of sprite instances %s' % (len(R), len(W), tot('blocks'), tot('static'), tot('clones'),
          tot('dynamic'), tot('meshes'), tot('sprites'), tot('s774'), tot('s772'), dict(sorted(t48.items()))))
    print('normal meshes %d, with a clip slot table (header +0x14 != 0) %d' % (tot('normal_meshes'), tot('normal_slots')))
    print('max table meshes in one scene %d (L1SPR_MAXMESH 512)' % max([x['meshes'] for x in R] or [0]))
    print('%-22s %5s %6s %6s %6s %6s %7s %s' % ('scene', 'inst', 'static', 'clone', 'dyn', 'meshes', 'sprites', 'bad'))
    for x in sorted(W, key=lambda x: -x['sprites']):
        print('%-22s %5d %6d %6d %6d %6d %7d %d' % (x['name'], x['blocks'], x['static'], x['clones'], x['dynamic'], x['meshes'], x['sprites'], len(x['bad'])))
    nb = 0
    for x in R:
        for bd in x['bad'][:6]: print('BAD', x['name'], bd)
        nb += len(x['bad'])
    print('consistency errors: %d -> %s' % (nb, 'OK' if not nb else 'FAIL'))
    return 1 if nb else 0


if __name__ == '__main__':
    sys.exit(main())

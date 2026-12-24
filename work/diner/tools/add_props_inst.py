"""Place copies of an object of another level (a "special", by name) in the hub, drawn as extra parts of a static hub
instance, like add_walkway_inst.py does for the walkway (same DISP rewrite: rewrite_disp with an explicit part list).

usage: python add_props_inst.py <hub map.psc> <source .psc> <name> <out map.psc> --at X,Z,YAW[;X,Z,YAW...]
           [--ter map.ter] [--y Y] [--inst 257]

  * the object keeps its own size (the source instance's scale) and shape: no flattening or stretching.
  * each placement puts the object's footprint centre at X,Z, its bottom on the floor (--ter: the floor height there,
    else --y, else 0), turned YAW degrees about y from the object's own axes (0: as the source has it unturned, its
    long side along x).
  * every copy is one more part of the host instance per source part; copies share the texture (added once) and get
    a material each (rewrite_disp draws one material block per part).
  * the host instance's bounds (BNDS) are not changed: place copies inside them (instance 257: x 62.5..72.1,
    z -6.1..4.3 around the island tip), or they are culled with the host.
"""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'))
import add_bridge_mesh as ABM
import add_walkway_inst as AWI
from add_bridge_mesh import chunk_map, MAT, opt
import nu20, disp, exact


def placement(src, x, y, z, yaw):
    """(W, T, A) for float_block: world = (cen + q*half) . A + t"""
    M = src.m_inst
    sc = [math.sqrt(sum(M[r * 4 + k] * M[r * 4 + k] for k in range(3))) for r in range(3)]
    c, s = exact.cos(exact.radians(yaw)), exact.sin(exact.radians(yaw))
    A = [[sc[0] * c, 0.0, sc[0] * s], [0.0, sc[1], 0.0], [-sc[2] * s, 0.0, sc[2] * c]]
    pts = [p for part in src.parts for p in src.object_points(part)]
    lo = [min(p[i] for p in pts) for i in range(3)]; hi = [max(p[i] for p in pts) for i in range(3)]
    o = ((lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2)            # footprint centre, bottom
    oA = [sum(o[i] * A[i][k] for i in range(3)) for k in range(3)]
    t = [x - oA[0], y - oA[1], z - oA[2]]
    W = [[src.half[i] * A[i][k] for k in range(3)] for i in range(3)]
    T = [sum(src.cen[i] * A[i][k] for i in range(3)) + t[k] for k in range(3)]
    return W, T, A


def main():
    args = sys.argv[1:]; posn = []; i = 0
    while i < len(args):
        if args[i].startswith('--'): i += 2; continue
        posn.append(args[i]); i += 1
    if len(posn) != 4 or '--at' not in sys.argv: raise SystemExit(__doc__)
    hubp, srcp, name, outp = posn
    hub = open(hubp, 'rb').read(); srcb = open(srcp, 'rb').read()
    host = opt('--inst', 257, int); ter = opt('--ter', '', str); y_fix = opt('--y', None)
    places = [tuple(float(v) for v in a.split(',')) for a in opt('--at', '', str).split(';') if a.strip()]
    src = ABM.Src(srcb, name.encode())
    items = []
    for x, z, yaw in places:
        y = y_fix if y_fix is not None else (ABM.floor_y(ter, x, z) if os.path.exists(ter) else None)
        y = 0.0 if y is None else y
        W, T, A = placement(src, x, y, z, yaw)
        items += [(p, W, T, A) for p in src.parts]
    cm = chunk_map(hub); mp, ms = cm['MS00']; tp, ts = cm['TST0']; dp, ds = cm['DISP']
    R = disp.records(hub[dp:dp + ds])
    res = {((dp + r['tgt']) - (mp + 16)) % MAT for r in R if r['type'] == 0x80}
    assert len(res) == 1; shift = res.pop()
    new_tst, ntex = ABM.append_tst0(hub[tp:tp + ts], list(src.tex_raw))
    tex_new = {t_: ntex + k for k, t_ in enumerate(src.tex_order)}
    recs = []
    for _ in places:                                   # a material per copy and part (rewrite_disp: one block each)
        for m, t_ in src.mats:
            m = bytearray(m); struct.pack_into('<i', m, 0x2a8, tex_new[t_] if t_ >= 0 else -1); recs.append(bytes(m))
    new_ms, nmat = ABM.append_ms00(hub[mp:mp + ms], mp + (len(new_tst) - ts), recs)
    dp_new = dp + (len(new_tst) - ts) + (len(new_ms) - ms); mp_new = mp + (len(new_tst) - ts)
    new_disp, info = AWI.rewrite_disp(hub, src, None, None, None, nmat, mp_new, dp_new, shift, host, items=items)
    out = nu20.replace_chunk(hub, 'TST0', new_tst)
    out = nu20.replace_chunk(out, 'MS00', new_ms)
    out = nu20.replace_chunk(out, 'DISP', new_disp)
    cm2 = chunk_map(out); assert cm2['DISP'][0] == dp_new and cm2['MS00'][0] == mp_new
    for tag in cm:
        if tag not in ('TST0', 'MS00', 'DISP'):
            a_, s_ = cm[tag]; b_, s2 = cm2[tag]
            assert hub[a_:a_ + s_] == out[b_:b_ + s2], tag + ' changed'
    # inside the host's bounds (else culled with it)
    bp = cm2['BNDS'][0]; BX = struct.unpack_from('<8f', out, bp + 16 + 32 * host)
    lo, hi = info['world_min'], info['world_max']
    inside = BX[0] - BX[4] <= lo[0] and hi[0] <= BX[0] + BX[4] and BX[2] - BX[6] <= lo[2] and hi[2] <= BX[2] + BX[6]
    if not inside: raise SystemExit('props: %s..%s leave host %d bounds' % (lo, hi, host))
    nr = len(disp.records(out[cm2['DISP'][0]:cm2['DISP'][0] + cm2['DISP'][1]]))
    assert nr == len(R) + AWI.BLK * len(items), (nr, len(R))
    open(outp, 'wb').write(out)
    print('%d x %s (%d part(s) each) drawn by instance %d: %s -> %s' % (len(places), name, len(src.parts), host, hubp, outp))
    print(' world bounds of the new meshes: min %s max %s' % (['%.2f' % v for v in lo], ['%.2f' % v for v in hi]))
    print(' host parts %d -> %d, materials %d -> %d, textures %d -> %d, records %d -> %d'
          % (info['host_parts'] + (nmat, nmat + len(recs), ntex, ntex + len(src.tex_order), len(R), nr)))


if __name__ == '__main__':
    main()

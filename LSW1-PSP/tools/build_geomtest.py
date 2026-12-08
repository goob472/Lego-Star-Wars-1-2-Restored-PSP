"""In-engine geometry test: rebuild matched meshes of an LSW2 PSP scene from its PS2 twin's OBJ0 data,
written in place over the original mesh blocks (no growth).
usage: build_geomtest.py <gsc> <psc> <out_psc>"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import align, emit, disp
from nu20 import replace_chunk

ZERO = bytes(1)


def main(gsc, psc, out):
    P, M, pairs, errs, objs, (b, cm, dp, d) = align.align(gsc, psc)
    d = bytearray(d)
    R = disp.records(bytes(d))
    recs_by_tgt = {}
    for r in R:
        if r['type'] == 0x82:
            recs_by_tgt.setdefault(r['tgt'], []).append(r['at'])
    done = skip = toobig = 0
    for (a, bi), e in zip(pairs, errs):
        ob, part = P[a]
        m = M[bi]
        vt = m['vtype']
        if vt is None or e > 5 or not part['batches']:
            skip += 1; continue
        strips = emit.ps2_strips(part)
        mb = [v for pr, vs in m['strips'] for v in vs]
        if not strips or not mb:
            skip += 1; continue
        pa = align.part_box(ob, part, raw=True)
        tb = [min(v[i] for v in mb) for i in range(3)] + [max(v[i] for v in mb) for i in range(3)]

        def mk(i):
            s0, s1_ = pa[i], pa[i + 3]; t0, t1 = tb[i], tb[i + 3]
            k = (t1 - t0) / (s1_ - s0) if abs(s1_ - s0) > 1e-9 else 1.0
            return lambda x: (x - s0) * k + t0
        fx, fy, fz = mk(0), mk(1), mk(2)
        s1 = m['hdr']
        vstart = min(m['origin'] + ((w & 0xffffff) - (1 << 24)) for w in m['words'] if w >> 24 == 1)
        header = bytes(d[s1:vstart])
        blk, org = emit.encode_mesh(strips, vt, header, lambda x, y, z: (fx(x), fy(y), fz(z)))
        old_end = m['origin'] + 4 + 4 * len(m['words'])
        if len(blk) > old_end - s1:
            toobig += 1; continue
        d[s1:old_end] = blk + ZERO * (old_end - s1 - len(blk))
        # header pointers that leave the block keep their absolute targets (block start unchanged)
        for off in (4, 8, 0x10, 0x18, 0x20):
            if len(header) < off + 4:
                continue
            v = struct.unpack_from('<i', header, off)[0]
            if v and v != 0x77777770:
                t = s1 + off + v
                if not (s1 <= t < vstart):
                    struct.pack_into('<i', d, s1 + off, t - (s1 + off))
        for at in recs_by_tgt.get(m['origin'], []):
            emit.set_record_target(d, at, s1 + org)
        done += 1
    nb = replace_chunk(b, 'DISP', bytes(d))
    open(out, 'wb').write(nb)
    print('meshes rebuilt from PS2:', done, 'too big (kept original):', toobig, 'skipped:', skip, 'size', len(nb))


if __name__ == '__main__':
    main(*sys.argv[1:4])

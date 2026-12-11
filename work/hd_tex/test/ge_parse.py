"""ge_parse.py DUMP.ppdmp : list textured draws (PPSSPP GE frame dump v6, zstd) with texture state + first UVs."""
import struct, sys
from compression import zstd
def f24(v): return struct.unpack('<f', struct.pack('<I', (v & 0xffffff) << 8))[0]
def load(p):
    d = open(p, 'rb').read(); assert d[:8] == b'PPSSPPGE'
    ncmd, bufsz = struct.unpack_from('<II', d, 0x18); o = 0x20
    csz = struct.unpack_from('<I', d, o)[0]; cmds = zstd.decompress(d[o + 4:o + 4 + csz]); o += 4 + csz
    psz = struct.unpack_from('<I', d, o)[0]; buf = zstd.decompress(d[o + 4:o + 4 + psz])
    C = [struct.unpack_from('<BII', cmds, i * 9) for i in range(ncmd)]
    return C, buf
def draws(p):
    C, buf = load(p); st = {}; out = []; vdata = None; tex = {}
    for typ, sz, ptr in C:
        if typ == 2: vdata = buf[ptr:ptr + sz]
        elif 0x10 <= typ < 0x18: tex[typ - 0x10] = (ptr, sz)
        elif typ == 1:
            for k in range(0, sz, 4):
                w = struct.unpack_from('<I', buf, ptr + k)[0]; op = w >> 24; st[op] = w & 0xffffff
                if op == 0x04 and st.get(0x1e, 0) & 1:
                    vt = st.get(0x12, 0); tsz = st.get(0xb8, 0)
                    out.append(dict(prim=(w >> 16) & 7, n=w & 0xffff, through=bool(vt >> 23 & 1), vtype=vt,
                        tw=1 << (tsz & 15), th=1 << ((tsz >> 8) & 15), tbw=st.get(0xa8, 0) & 0xffff,
                        taddr=((st.get(0xa8, 0) >> 16) << 24) | st.get(0xa0, 0), fmt=st.get(0xc3, 0),
                        su=f24(st.get(0x48, 0)), sv=f24(st.get(0x49, 0)), ou=f24(st.get(0x4a, 0)), ov=f24(st.get(0x4b, 0)),
                        wrap=st.get(0xc7, 0), vdata=vdata, mapmode=st.get(0xc0, 0)))
    return out
def uvs(dr, nmax=4):
    vt = dr['vtype']; tc = vt & 3; col = (vt >> 2) & 7; nrm = (vt >> 5) & 3; pos = (vt >> 7) & 3; wt = (vt >> 9) & 3
    if tc == 0 or dr['vdata'] is None or (vt >> 11) & 3: return None
    # sizes/alignments
    ts = [0, 1, 2, 4][tc]; cs = [0, 0, 0, 0, 2, 2, 2, 4][col]; ns = [0, 1, 2, 4][nrm]; ps = [0, 1, 2, 4][pos]
    off = 0; al = max(ts, cs, ns, ps, [0, 1, 2, 4][wt]) or 1
    tco = off; off += 2 * ts
    off = (off + cs - 1) // cs * cs if cs else off; off += cs
    off = (off + ns - 1) // ns * ns if ns else off; off += 3 * ns
    off = (off + ps - 1) // ps * ps; off += 3 * ps
    stride = (off + al - 1) // al * al; res = []
    fmt = {1: '<BB', 2: '<HH', 4: '<ff'}[ts]
    for i in range(min(dr['n'], nmax)):
        if (i + 1) * stride > len(dr['vdata']): break
        res.append(struct.unpack_from(fmt, dr['vdata'], i * stride + tco))
    return res
if __name__ == '__main__':
    for i, dr in enumerate(draws(sys.argv[1])):
        if dr['through'] or (len(sys.argv) > 2):
            print(i, 'prim', dr['prim'], 'n', dr['n'], 'thr', dr['through'], 'tex %dx%d tbw %d addr %08x fmt %d' % (dr['tw'], dr['th'], dr['tbw'], dr['taddr'], dr['fmt']),
                  'scale %.3f %.3f off %.3f %.3f' % (dr['su'], dr['sv'], dr['ou'], dr['ov']), 'vt %06x' % dr['vtype'], 'uv', uvs(dr))

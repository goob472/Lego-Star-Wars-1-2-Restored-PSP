r"""LSW1 particle files (.ptl): the effects LSW1's program plays by itself, added to every area that can need them.

LSW1 loads stuff/general.ptl beside each area's own file; LSW2's general.ptl has other effects. LSW2's engine looks effects up by
name (BOOT table 0x254440 + all loaded types, 0x18e4c0), so an effect only has to be in the area's file. Added here (only to LSW1's
areas and the Diner, never to LSW2's): what LSW2's code still plays but LSW2's files lack (LavaDie 0x17e524, GenoGun 0x1dc724) and
what src/lsw1_fx.c plays. Files older than version 34 are brought to 34 first (as the loader 0x9973c / 0x98ce0 reads them)."""
import os, struct

ALWAYS = ('JAR_JUMP', 'YODA_HOVER_01', 'LavaDie', 'GenoGun')                # characters of any level in Free Play
BY_AREA = {'podrace_a': ('POD_DUST',), 'podrace_b': ('POD_DUST',), 'podrace_c': ('POD_DUST',), 'dooku_c': ('DOOKU_BALL',),
           'dogfight_a': ('EXPOL_02', 'JS_THRUST')}
REC = 984
_SHARED = {}


def _shared(src):
    if not _SHARED:
        d = open(os.path.join(src, 'stuff', 'general.ptl'), 'rb').read(); v, n = struct.unpack_from('<II', d)
        if v != 34 or len(d) != 8 + n * REC: raise ValueError('LSW1 stuff/general.ptl: not the known file')
        for k in range(n): r = d[8 + k * REC:8 + (k + 1) * REC]; _SHARED.setdefault(r[:16].split(b'\0')[0].lower(), r)
    return _SHARED


class _In:
    def __init__(s, d, o): s.d, s.o = d, o
    def raw(s, n): r = s.d[s.o:s.o + n]; s.o += n; assert len(r) == n; return r
    def h(s): return struct.unpack('<h', s.raw(2))[0]
    def i(s): return struct.unpack('<i', s.raw(4))[0]
    def f(s): return struct.unpack('<f', s.raw(4))[0]


def _record(r, v):
    """one type record of version v (26..34) as version 34"""
    o = [r.raw(16)]; w = lambda fmt, *a: o.append(struct.pack('<' + fmt, *a))
    if v > 27: o.append(r.raw(2 + 2 + 20))
    else:
        n = r.h(); w('h', n * 60 if n >= 1 else 60 // -n if n < 0 else 0); o.append(r.raw(2))
        for _ in range(5): w('f', r.h() / 60.0)
    kind = r.raw(4); o.append(kind)                                          # +0x2c, 2d, 2e, 2f
    o.append(r.raw(4 * 6)); o.append(r.raw(4 * 7))                           # +0x30..0x44, +0x48..0x60
    o.append(r.raw(12) if v >= 29 else bytes(12))                            # +0x64..0x6c
    o.append(r.raw(4 * 14 + 4 + 4 * 5))                                      # +0x70..0xbc
    if v >= 33: o.append(r.raw(64))
    else:
        for _ in range(8): o.append(r.raw(4)); w('4B', int(r.f()) & 255, int(r.f()) & 255, int(r.f()) & 255, 0)
    o.append(r.raw(64 + 8 + 8 + 128 + 8 + 192 + 16 + 64 + 1 + 1))            # +0x100..0x2f1
    o.append(r.raw(1) if v >= 31 else b'\3')
    o.append(r.raw(13) if v >= 32 else struct.pack('<B3f', 0, 1.0, 1.0, 1.0))
    if v >= 30: o.append(r.raw(12 + 192))
    else:
        w('3f', 1.0, 0.1, 0.0)
        for a, b in ((0.0, 1.0), (0.0, 1.0), (0.0, 1.0)): w('4f', 0.0, a, 1.0, b); o.append(bytes(48))
    n = r.raw(4); o.append(n); o.append(r.raw(24 * struct.unpack('<i', n)[0]))
    o.append(r.raw(4 + 4 + 4 + 4 + 4))                                       # +0x410, 414, 412, 41c, 418
    return b''.join(o), kind[2]


def upgrade(d):
    v, n = struct.unpack_from('<II', d)
    if v == 34: return d
    if not 26 <= v <= 33: raise ValueError('.ptl version %d' % v)
    r = _In(d, 8); recs = []; kinds = {}
    for _ in range(n): x, k = _record(r, v); recs.append(x); kinds[x[:16].split(b'\0')[0].lower()] = k
    m = r.i(); out = [struct.pack('<i', m)]
    for _ in range(m):
        out.append(r.raw(12 + 8 + 2)); out.append(struct.pack('<f', r.i() / 60.0))
        nm = r.raw(16); out.append(nm); out.append(r.raw(12 + 8 + 4 + 2))
        if v >= 27: out.append(r.raw(3))
        else: out.append(struct.pack('<HB', {2: 50000, 3: 40000, 7: 20000}.get(kinds.get(nm.split(b'\0')[0].lower()), 30000), 0))
    if any(d[r.o:]): raise ValueError('.ptl: %d bytes left' % (len(d) - r.o))
    return struct.pack('<II', 34, n) + b''.join(recs) + b''.join(out) + d[r.o:]


def add_engine(ptl, area, src):
    """(new .ptl, names added); ptl may be empty: the area has no effects of its own"""
    d = upgrade(ptl) if ptl else struct.pack('<III', 34, 0, 0)
    have = d.lower(); add = [n for n in ALWAYS + BY_AREA.get(area.lower(), ()) if n.lower().encode() + b'\0' not in have]
    sh = _shared(src); v, n = struct.unpack_from('<II', d)
    return struct.pack('<II', 34, n + len(add)) + b''.join(sh[a.lower().encode()] for a in add) + d[8:], add


if __name__ == '__main__':                                                   # check: every file of the disc
    import glob, sys
    src = sys.argv[1]
    for f in glob.glob(src + '/levels/**/*.ptl', recursive=True):
        d = open(f, 'rb').read(); v = struct.unpack_from('<I', d)[0]
        r = _In(upgrade(d), 4); n = r.i()
        for _ in range(n): _record(r, 34)
        m = r.i(); r.raw(m * (12 + 8 + 2 + 4 + 16 + 26 + 3))
        if v != 34 or r.o != len(r.d): print(os.path.basename(f), 'v%d -> 34:' % v, n, 'types', m, 'emitters, left', len(r.d) - r.o)

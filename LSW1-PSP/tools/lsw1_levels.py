"""LSW1 (PS2 SLUS_210.83) area and level tables, read from the ELF.

Area records: {path*, name*, ...} (same layout family as LSW2's). Level records point at u16 area lists.
usage: lsw1_levels.py  -> build/lsw1_areas.json (+ prints the table)
"""
import struct, json, collections
B = open('work/lsw1_SLUS_210.83.elf', 'rb').read()
SEGS = [(0x80, 0x100000, 0x278094), (0x278180, 0x3b0780, 0x27228)]


def v2o(v):
    for o, va, sz in SEGS:
        if va <= v < va + sz: return v - va + o


def o2v(o):
    for of, va, sz in SEGS:
        if of <= o < of + sz: return o - of + va


def cstr(v):
    o = v2o(v)
    if o is None: return None
    e = B.find(b'\0', o); t = B[o:e]
    return t.decode('latin-1') if 0 < len(t) < 80 and all(32 <= c < 127 for c in t) else None


def areas():
    hits = []
    lo, hi = SEGS[0][0] + 0x200000, SEGS[1][0] + SEGS[1][2]
    for o in range(lo, hi - 8, 4):
        a, b = struct.unpack_from('<II', B, o)
        sa, sb = cstr(a), cstr(b)
        if sa and sb and chr(92) in sa and sa.lower().endswith(sb.lower()):
            hits.append(dict(off=o, vaddr=o2v(o), path=sa, name=sb))
    return hits


if __name__ == '__main__':
    A = areas()
    d = collections.Counter(A[i + 1]['off'] - A[i]['off'] for i in range(len(A) - 1))
    print(len(A), d.most_common(3))
    for i, a in enumerate(A): print(i, hex(a['vaddr']), a['path'])
    json.dump(A, open('build/lsw1_areas.json', 'w'), indent=1)


def area_table():
    """Walk the 0xa8-byte area records from the first story area, both directions."""
    first = 0x362f50; out = []
    k = 0
    while True:
        o = v2o(first - 0xa8 * (k + 1))
        a, b = struct.unpack_from('<II', B, o)
        if not (cstr(a) and cstr(b)): break
        k += 1
    start = first - 0xa8 * k
    i = 0
    while True:
        v = start + 0xa8 * i; o = v2o(v)
        a, b = struct.unpack_from('<II', B, o)
        if not (cstr(a) and cstr(b)): break
        out.append(dict(index=i, vaddr=v, path=cstr(a), name=cstr(b), raw=B[o:o + 0xa8].hex())); i += 1
    return out

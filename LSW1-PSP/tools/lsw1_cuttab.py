"""LSW1 (PS2 ELF) cutscene table: 0x40-byte records {+0 'cut\name'*, +4 flags, ...}; area records point at
0xff-terminated byte lists of indices into it."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import lsw1_levels as L
B = L.B
SZ = 0x40


def table():
    o = L.v2o(0x36bf70)
    ok = lambda o: (L.cstr(struct.unpack_from('<I', B, o)[0]) or '').lower().startswith('cut')
    while ok(o - SZ): o -= SZ
    out = []
    while ok(o):
        w = struct.unpack_from('<16I', B, o)
        out.append(dict(name=L.cstr(w[0]), words=['%x' % x for x in w[1:]])); o += SZ
    return out


def area_cuts(area_raw_hex):
    w = struct.unpack('<42I', bytes.fromhex(area_raw_hex))
    if not w[10]: return []
    o = L.v2o(w[10]); r = []
    while B[o] != 0xff and len(r) < 16: r.append(B[o]); o += 1
    return r


if __name__ == '__main__':
    T = table()
    for i, t in enumerate(T): print(i, t['name'], ' '.join(t['words'][:6]))
    for a in L.area_table():
        c = area_cuts(a['raw'])
        if c: print(a['name'], [T[i]['name'] for i in c])


def streams():
    """LSW1 stream table (0x14-byte records {path*, ...}); a cut record's +4 low 16 bits index it (_L channel)."""
    o = L.v2o(0x36a4c8)
    ok = lambda o: (L.cstr(struct.unpack_from('<I', B, o)[0]) or '').lower().startswith('audio')
    while ok(o - 0x14): o -= 0x14
    T = []
    while ok(o): T.append(L.cstr(struct.unpack_from('<I', B, o)[0])); o += 0x14
    return T


def cut_audio():
    """cut name (lower) -> (track name e.g. 'Ep1_FailedNegIntro' or None, hold flag)"""
    S = streams(); out = {}
    for t in table():
        w = int(t['words'][0], 16); idx = w & 0xffff
        name = None
        if idx != 0xffff and idx < len(S):
            name = S[idx].split(chr(92))[-1]
            if name[-2:].upper() in ('_L', '_R'): name = name[:-2]
        out[t['name'].split(chr(92))[-1].lower()] = (name, bool(w & 0x10000))
    return out

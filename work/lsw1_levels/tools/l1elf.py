"""Search-based anchors for the LSW1 PS2 ELF (SLUS_210.83). LSW1-PSP hard-codes vaddrs that do not match the ELF we
have (shifted -0x1ea0, pipeline.md 0.1), so the tables are found by structure instead, each with a self-check:

  area table   stride 0xa8   rec: +0 path*, +4 name*  (path ends with name, or ends with the dir it lives in)
  cut table    stride 0x40   rec: +0 'cut\\<name>'*
  stream table stride 0x14   rec: +0 'audio\\...'*
  char table   stride 0x60   rec: +4 folder*, +8 name*
  level table  stride 0x68   rec: +16 path* ('Episode_..'), +32 code* ('e1_01')   (only for cross checks)
A table = the longest run of consecutive valid records. Self-check = expected sentinel names + sane counts; raises on
failure so a wrong ELF is never used silently.

load(elf) also points LSW1-PSP's lsw1_levels module at the ELF (program headers read from the file), so that
LSW1-PSP modules that import it (lsw1_cuttab, lsw1_chartab, install_lsw1_levels) read our ELF; install() replaces their
hard-coded table() functions by the searched ones. Call it BEFORE importing install_lsw1_levels.
"""
import os, struct, sys

B = None; SEGS = []


def load(elf):
    global B, SEGS
    B = open(elf, 'rb').read()
    if B[:4] != b'\x7fELF': raise SystemExit('not an ELF: ' + elf)
    ph = struct.unpack_from('<I', B, 28)[0]; n = struct.unpack_from('<H', B, 44)[0]
    SEGS = []
    for i in range(n):
        t, off, va, _, fsz, _, _, _ = struct.unpack_from('<8I', B, ph + 32 * i)
        if t == 1: SEGS.append((off, va, fsz))
    return B


def v2o(v):
    for o, va, sz in SEGS:
        if va <= v < va + sz: return v - va + o
    return None


def o2v(o):
    for of, va, sz in SEGS:
        if of <= o < of + sz: return o - of + va
    return None


def cstr(v):
    o = v2o(v)
    if o is None: return None
    e = B.find(b'\0', o); t = B[o:e]
    return t.decode('latin-1') if 0 < len(t) < 100 and all(32 <= c < 127 for c in t) else None


def _runs(ok, stride):
    """All (start_off, count) runs of consecutive records at 4-aligned offsets where ok(off) is true; longest first."""
    lo = SEGS[0][0]; hi = SEGS[-1][0] + SEGS[-1][2]
    best = []
    seen = set()
    for o in range(lo, hi - stride, 4):
        if o in seen or not ok(o): continue
        if ok(o - stride): continue                  # not the start of a run
        k = 0
        while ok(o + k * stride): seen.add(o + k * stride); k += 1
        best.append((o, k))
    return sorted(best, key=lambda r: -r[1])


def _ptr(o, i=0):
    return struct.unpack_from('<I', B, o + 4 * i)[0]


def area_table():
    def ok(o):
        if o < 0 or o + 8 > len(B): return False
        a, b = _ptr(o, 0), _ptr(o, 1); sa, sb = cstr(a), cstr(b)
        return bool(sa and sb and '\\' not in sb and ((('\\' in sa) and sa.lower().startswith(('episode', 'bonus', 'map'))) or sa.lower() == sb.lower()))
    runs = _runs(lambda o: ok(o), 0xa8)
    if not runs: raise SystemExit('area table not found')
    o, n = runs[0]
    out = [dict(index=i, vaddr=o2v(o + 0xa8 * i), path=cstr(_ptr(o + 0xa8 * i, 0)), name=cstr(_ptr(o + 0xa8 * i, 1)),
                raw=B[o + 0xa8 * i:o + 0xa8 * (i + 1)].hex()) for i in range(n)]
    names = {a['name'].lower() for a in out}
    if 'negotiations_a' not in names or n < 120: raise SystemExit('area table self-check failed (%d records)' % n)
    return out


def cut_table():
    ok = lambda o: o >= 0 and (cstr(_ptr(o)) or '').lower().startswith('cut\\')
    runs = _runs(ok, 0x40)
    if not runs: raise SystemExit('cut table not found')
    o, n = runs[0]
    out = []
    for i in range(n):
        w = struct.unpack_from('<16I', B, o + 0x40 * i)
        out.append(dict(name=cstr(w[0]), words=['%x' % x for x in w[1:]]))
    if n < 50: raise SystemExit('cut table self-check failed (%d)' % n)
    return out


def streams():
    ok = lambda o: o >= 0 and (cstr(_ptr(o)) or '').lower().startswith('audio\\')
    runs = _runs(ok, 0x14)
    # several tables start with 'audio\': take the one containing a _cutscenes path with _L suffix
    for o, n in runs:
        t = [cstr(_ptr(o + 0x14 * i)) for i in range(n)]
        if n > 100 and any(x.lower().endswith('_l') for x in t): return t
    raise SystemExit('stream table not found')


def chars():
    ok = lambda o: o >= 0 and bool(cstr(_ptr(o, 1)) and cstr(_ptr(o, 2)))
    runs = _runs(ok, 0x60)
    for o, n in runs:
        t = [(cstr(_ptr(o + 0x60 * i, 1)), cstr(_ptr(o + 0x60 * i, 2))) for i in range(n)]
        if any(x[1].lower() == 'tc14' for x in t if x[1]): return t
    raise SystemExit('char table not found')


def area_cuts(raw_hex, cuts_n=None):
    """cut indices of an area record (+0x28 pointer to an 0xff-terminated byte list)."""
    w = struct.unpack('<42I', bytes.fromhex(raw_hex))
    if not w[10]: return []
    o = v2o(w[10]); r = []
    while B[o] != 0xff and len(r) < 16: r.append(B[o]); o += 1
    return r


def install(elf):
    """Load the ELF and patch LSW1-PSP's modules (must run before `import install_lsw1_levels`). Needs LSW1-PSP/tools on
    sys.path and cwd = a tree with work/lsw1 (LSW1-PSP/work)."""
    load(elf)
    import lsw1_levels as L1, lsw1_cuttab, lsw1_chartab
    L1.B = B; L1.SEGS = SEGS
    for m in (lsw1_cuttab, lsw1_chartab): m.B = B
    AT = area_table(); CT = cut_table(); ST = streams(); CH = chars()
    L1.area_table = lambda: AT
    lsw1_cuttab.table = lambda: CT
    lsw1_cuttab.streams = lambda: ST
    lsw1_chartab.table = lambda: CH
    return AT, CT, ST, CH


def levels():
    """LSW1 level records (stride 0x68): {path, code, text (name id), crawl (first of 5 crawl paragraph ids),
    ltype, areas (indices into area_table, u16 list at +0), chars (u16 list +4, 0x100 flag = playable/resident),
    residents (u16 list +8)}.  Same decoding as install_lsw1_levels.lsw1_levels()."""
    ok = lambda o: o >= 0 and bool((cstr(_ptr(o, 4)) or '').lower().startswith(('episode', 'bonus', 'map')))
    runs = _runs(ok, 0x68)
    if not runs: raise SystemExit('level table not found')
    o, n = runs[0]

    def u16list(v, stop=(255,)):
        if not v or v2o(v) is None: return []
        p = v2o(v); r = []
        while True:
            x = struct.unpack_from('<H', B, p + 2 * len(r))[0]
            if x in stop or x >= 0x8000 or len(r) > 60: break
            r.append(x)
        return r
    out = []
    for i in range(n):
        w = struct.unpack_from('<26I', B, o + 0x68 * i)
        out.append(dict(path=cstr(w[4]), code=cstr(w[8]) or '', text=w[11] & 0xffff, crawl=w[12] & 0xffff,
                        ltype=(w[12] >> 16) & 0xff, areas=u16list(w[0], ()), chars=u16list(w[1]), residents=u16list(w[2])))
    if n < 15 or not any(l['code'] == 'e1_01' for l in out): raise SystemExit('level table self-check failed')
    return out

"""dat_diff.py MAIN.dat HD.dat HD_MODS BASE_MODS: compare every archive entry; every difference must be an HD file
(byte-identical to HD_MODS), and every BASE_MODS file must read back identical from HD.dat."""
import hashlib, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import ttdat
main_p, hd_p, hdm, basem = sys.argv[1:5]
def entries(p): return {e[0]: (e[1], e[3]) for e in ttdat.read_toc(p)}
def rd(f, off, size): f.seek(off); return f.read(size)
em, eh = entries(main_p), entries(hd_p)
def files(d):
    out = {}
    for dp, _, fs in os.walk(d):
        for fn in fs: out[os.path.relpath(os.path.join(dp, fn), d).replace(os.sep, '/')] = os.path.join(dp, fn)
    return out
hdf, basef = files(hdm), files(basem)
assert set(em) == set(eh), 'entry lists differ'
diff, bad = [], []
with open(main_p, 'rb') as fm, open(hd_p, 'rb') as fh:
    for p in sorted(em):
        a = rd(fm, *em[p]); b = rd(fh, *eh[p])
        if a != b:
            diff.append(p)
            if p not in hdf or open(hdf[p], 'rb').read() != b: bad.append(p)
        if p in basef and open(basef[p], 'rb').read() != b: bad.append('BASE MOD MISSING/CHANGED: ' + p)
print('entries: %d; different: %d; HD files: %d; HD files not different: %s' % (len(em), len(diff), len(hdf), sorted(set(hdf) - set(diff))))
print('base mod files checked: %d' % len(basef))
print('problems: %d %s' % (len(bad), bad[:20]))

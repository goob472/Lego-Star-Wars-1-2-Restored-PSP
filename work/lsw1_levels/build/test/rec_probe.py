import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def show(f, t): print(t, 'loaded', f.read_u32(S['lsw1_save_loaded']), 'recs', [f.read(S['lsw1_save_levels'] + 12 * i, 4).hex() for i in range(6)], 'lsw2', [f.read(0x36ea20 + 12 * i, 4).hex() for i in range(4)], 'pct', f.read(0x36ec50, 4).hex(), 'studs', f.read_u32(0x36ec4c), flush=True)
_p = C.Fast.press; n = [0]
def press(self, k, *a, **kw):
    r = _p(self, k, *a, **kw); n[0] += 1
    if n[0] < 14: show(self, 'press %d %s' % (n[0], k))
    return r
C.Fast.press = press
f = C.start(); show(f, 'hub'); __import__('killmine').killmine()

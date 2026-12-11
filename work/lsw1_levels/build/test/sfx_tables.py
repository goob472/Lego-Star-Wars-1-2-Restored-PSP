"""Sample / file tables in the running game: counts, order, samples whose file index the load mask rejects (>= 930)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
f = C.start(); U = f.read_u32; cs = lambda p, n=64: f.read(p, n).split(bytes(1))[0].decode('latin-1') if 0x08800000 <= (p if p > 0x08000000 else p + 0x08804000) < 0x0c000000 else hex(p)
pre, files, names, samples = U(0x25b5b0), U(0x25b598), U(0x25b59c), U(0x25b5a0); print('pre-registered', pre, 'files', files, 'names', names, 'samples', samples)
rec = f.read(0x329c30, files * 0x14); sm = f.read(0x31b2c0, samples * 0x40)
for i in (0, 1, pre - 1, pre, pre + 1, 929, 930, 931, files - 1):
    if 0 <= i < files: r = struct.unpack_from('<5I', rec, i * 0x14); print(i, cs(r[0]), [hex(x) for x in r])
hi = [(struct.unpack_from('<I', sm, i * 0x40)[0], struct.unpack_from('<I', sm, i * 0x40 + 4)[0] & 0x7fff) for i in range(samples)]
bad = [(cs(n, 40), k) for n, k in hi if k >= 930]; print('samples with file index >= 930:', len(bad)); print(bad[:12], '...', bad[-5:])
print('counter table 0x2b6acc', [hex(U(0x2b6acc + 4 * i)) for i in (0, 1, 2, 560, 900)])
__import__('killmine').killmine()

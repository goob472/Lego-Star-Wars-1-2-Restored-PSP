"""Dump the hub DISP master list / instance tables (walkway instance work, 2026-12-07)."""
import struct, sys
from collections import Counter
sys.path.insert(0, 'LSW1-PSP/tools')
import nu20, disp

b = open(sys.argv[1], 'rb').read()
c = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}
dp, ds = c['DISP']; d = b[dp:dp + ds]; S0 = 8
u = lambda o: struct.unpack_from('<I', d, o)[0]
i = lambda o: struct.unpack_from('<i', d, o)[0]
rp = lambda o: o + i(o) if i(o) else None
R = disp.records(d)
print('records', len(R), 'header count', u(S0 + 4), 'master@', hex(rp(S0 + 8)))
ninst = u(S0 + 0x10); it = rp(S0 + 0x14); np_ = rp(S0 + 0x18); st = rp(S0 + 0x1c)
print('ninst', ninst, 'nmat', u(S0 + 0x4c), 'ngroups', u(S0 + 0x60), 'nspec', u(S0 + 0x6c))
for k in list(range(3)) + list(range(ninst - 4, ninst)):
    cnt = u(it + 12 * k); m = rp(it + 12 * k + 4); r = rp(it + 12 * k + 8)
    recs = [u(r + 4 * j) for j in range(cnt)]; mats = [u(m + 4 * j) for j in range(cnt)]
    mtx = [R[x - 1]['tgt'] for x in recs if R[x - 1]['type'] == 0x83]
    W = struct.unpack_from('<16f', d, mtx[0] + 128) if mtx else None
    print('inst', k, 'cnt', cnt, 'recs', recs[:5], 'mats', mats[:5],
          'nparts', struct.unpack_from('<H', d, np_ + 2 * k)[0], 'start', struct.unpack_from('<H', d, st + 2 * k)[0],
          'mtx', sorted({hex(x) for x in mtx})[:2], 'W', [round(v, 2) for v in W] if W else None)
print(Counter(r['type'] for r in R))
print('last 14 records:', [(hex(r['at']), hex(r['type'])) for r in R[-14:]])
g = rp(S0 + 0x64); ng = u(S0 + 0x60)
for k in (0, 1, ng - 1):
    e = g + k * 0x24
    print('group', k, 'id', i(e), 'first rec @', hex(rp(e + 4)), 'mat range', hex(u(e + 0x20)))
print('header +0x7c +0x80 +0x88:', [hex(u(S0 + o)) for o in (0x7c, 0x80, 0x84, 0x88, 0x8c)])
idx84 = [k for k, r in enumerate(R) if r['type'] == 0x84]
print('0x84 (group RET) indices:', idx84[:3], '...', idx84[-3:])
last84 = idx84[-1]
print('records after last group RET:', len(R) - last84 - 1, 'types', Counter(r['type'] for r in R[last84 + 1:]))
it = rp(S0 + 0x14)
trail = 0; inblk = 0
t48 = rp(S0 + 0x48)
dyn = Counter(d[t48 + k] for k in range(ninst))
print('t48 values (4=dyn,5=static):', dyn)
for k in range(ninst):
    cnt = u(it + 12 * k); r = rp(it + 12 * k + 8)
    recs = [u(r + 4 * j) for j in range(cnt)]
    if recs and min(recs) > last84: trail += 1
    elif recs: inblk += 1
print('instances drawn from trailing list:', trail, 'from material blocks:', inblk)
for nm in ('BNDS', 'INID', 'PORT', 'IABL'):
    p, s = c[nm]; print(nm, 'size', s, 'words', [hex(x) for x in struct.unpack_from('<4I', b, p + 4)])

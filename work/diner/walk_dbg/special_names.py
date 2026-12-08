import struct, sys
from collections import Counter
sys.path.insert(0, 'LSW1-PSP/tools'); import nu20
b = open(sys.argv[1], 'rb').read(); c = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}
dp, ds = c['DISP']; d = b[dp:dp + ds]; S0 = 8
u = lambda o: struct.unpack_from('<I', d, o)[0]; i = lambda o: struct.unpack_from('<i', d, o)[0]
rp = lambda o: o + i(o) if i(o) else None
ns = u(S0 + 0x6c); sp = rp(S0 + 0x70); it = rp(S0 + 0x14)
names = []
for k in range(ns):
    r = sp + k * 0xd0; no = r + 0xb4
    nm = b[dp + no + i(no):].split(b'\0')[0].decode('latin-1') if i(no) else ''
    ii = u(r + 0xc0); cnt = u(it + 12 * ii)
    names.append((k, nm, ii, cnt, u(r + 0xb8), i(r + 0xc4)))
cand = [n for n in names if any(w in n[1].lower() for w in ('default', 'test', 'dummy', 'null', 'temp', 'string'))]
print(len(names)); print('candidates:', cand[:40])
print('types +0xb8:', Counter(n[4] for n in names))

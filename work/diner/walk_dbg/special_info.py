"""Dump DISP special records (0xd0 each) of a .psc: matrix, bounds, tail words, name. usage: special_info.py <psc> [name...]"""
import struct, sys
sys.path.insert(0, 'LSW1-PSP/tools')
import nu20

b = open(sys.argv[1], 'rb').read()
c = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}
dp, ds = c['DISP']; d = b[dp:dp + ds]; S0 = 8
u = lambda o: struct.unpack_from('<I', d, o)[0]
i = lambda o: struct.unpack_from('<i', d, o)[0]
rp = lambda o: o + i(o) if i(o) else None
ns = u(S0 + 0x6c); sp = rp(S0 + 0x70)
want = [w.lower() for w in sys.argv[2:]]
print('nspec', ns, 'table @', hex(sp), 'ninst', u(S0 + 0x10))
for k in range(ns):
    r = sp + k * 0xd0
    no = r + 0xb4; nm = b[dp + no + i(no):].split(b'\0')[0].decode('latin-1') if i(no) else ''
    if want and nm.lower() not in want and str(k) not in want: continue
    m = struct.unpack_from('<16f', d, r)
    print('special', k, repr(nm))
    print('  M', [round(v, 3) for v in m])
    print('  0x40..0xd0 words', [hex(u(r + o)) for o in range(0x40, 0xd0, 4)])

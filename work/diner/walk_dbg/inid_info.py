import struct, sys
sys.path.insert(0, 'LSW1-PSP/tools'); import nu20
b = open(sys.argv[1], 'rb').read(); c = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}
dp, ds = c['DISP']; d = b[dp:dp + ds]; S0 = 8
u = lambda o: struct.unpack_from('<I', d, o)[0]; i = lambda o: struct.unpack_from('<i', d, o)[0]
rp = lambda o: o + i(o) if i(o) else None
ip, isz = c['INID']; print('INID head', [hex(x) for x in struct.unpack_from('<4I', b, ip)])
inid = struct.unpack_from('<%dH' % ((isz - 12) // 2), b, ip + 12)
bp, _ = c['BNDS']; ninst = struct.unpack_from('<I', b, bp + 12)[0]
sp = rp(S0 + 0x70)
def spec_inst(k): return u(sp + k * 0xd0 + 0xc0)
print('INID len', len(inid), 'first', inid[:12])
near = []
for ii in range(ninst):
    cx, cy, cz = struct.unpack_from('<3f', b, bp + 16 + 32 * ii)
    if cx > 60 and -8 < cz < 5: near.append((ii, round(cx, 1), round(cz, 1)))
print('instances near the tip (BNDS centre):', near[:20])
for ii in [557] + [n[0] for n in near[:8]]:
    print('inst', ii, 'INID[ii]?', inid[ii] if ii < len(inid) else None, 'INID[ii+2]', inid[ii + 2] if ii + 2 < len(inid) else None, 't48', d[rp(S0 + 0x48) + ii])

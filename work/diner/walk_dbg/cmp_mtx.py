import struct, sys
sys.path.insert(0, 'LSW1-PSP/tools'); import nu20, disp
b = open(sys.argv[1], 'rb').read(); c = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}
dp, ds = c['DISP']; d = b[dp:dp + ds]; S0 = 8
u = lambda o: struct.unpack_from('<I', d, o)[0]; i = lambda o: struct.unpack_from('<i', d, o)[0]
rp = lambda o: o + i(o) if i(o) else None
R = disp.records(d); sp = rp(S0 + 0x70); it = rp(S0 + 0x14)
for k in [int(x) for x in sys.argv[2:]]:
    r = sp + k * 0xd0; M = struct.unpack_from('<16f', d, r); ii = u(r + 0xc0)
    cnt = u(it + 12 * ii); recs = [u(rp(it + 12 * ii + 8) + 4 * j) for j in range(cnt)]
    mt = R[recs[0] - 1]['tgt']; W = struct.unpack_from('<16f', d, mt + 128)
    print('special', k, 'inst', ii, 'b0->insttab entry?', rp(r + 0xb0) == it + 12 * ii)
    print('  M', [round(v, 3) for v in M]); print('  W', [round(v, 3) for v in W])
    print('  rec types', [hex(R[x - 1]['type']) + '/' + hex(R[x]['type']) + ' cmd ' + hex(R[x]['cmd']) for x in recs][:3])

"""Check add_walkway_inst.py output against its input (file only, no emulator).

usage: python verify_walkway_inst.py <input map.psc> <output map.psc> [--inst 257]
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'))
import add_bridge_mesh as ABM
from add_bridge_mesh import u32, i32, rp, chunk_map, MAT, S0
import nu20, disp, tst0

ip, op = sys.argv[1:3]
host = int(sys.argv[sys.argv.index('--inst') + 1]) if '--inst' in sys.argv else 257
ib = open(ip, 'rb').read(); ob = open(op, 'rb').read()
ic, oc = chunk_map(ib), chunk_map(ob)
ok = True
def check(c, msg):
    global ok
    print(('PASS ' if c else 'FAIL ') + msg); ok &= bool(c)

check(nu20.chunks(ob)[1] == len(ob), 'NU20 walk reaches EOF')
for t in ic:
    if t not in ('TST0', 'MS00', 'DISP'):
        check(ib[ic[t][0]:ic[t][0] + ic[t][1]] == ob[oc[t][0]:oc[t][0] + oc[t][1]], '%s byte identical' % t)
it_ = tst0.parse_psp(ib[ic['TST0'][0]:sum(ic['TST0'])]); ot_ = tst0.parse_psp(ob[oc['TST0'][0]:sum(oc['TST0'])])
check(len(ot_) == len(it_) + 3, 'TST0 +3 textures (%d)' % len(ot_))
nm_i = u32(ib, ic['MS00'][0] + 8); nm_o = u32(ob, oc['MS00'][0] + 8)
check(nm_o == nm_i + 3 and ib[ic['MS00'][0] + 16:ic['MS00'][0] + 16 + nm_i * MAT] == ob[oc['MS00'][0] + 16:oc['MS00'][0] + 16 + nm_i * MAT],
      'MS00 +3, old records identical')
idp, ids = ic['DISP']; odp, ods = oc['DISP']
idd = ib[idp:idp + ids]; odd = ob[odp:odp + ods]
IR = disp.records(idd); OR = disp.records(odd)
NNEW = len(OR) - len(IR)
check(NNEW == 21 and u32(odd, S0 + 4) == len(OR), 'master list +21 records, header count %d' % len(OR))
# find the insertion: first index where the type sequences differ
INS = next(k for k in range(len(IR)) if IR[k]['type'] != OR[k]['type'] or k == len(IR) - 1)
INS = next(k for k in range(len(IR)) if [r['type'] for r in OR[k:k + 1]] != [IR[k]['type']])
nidx = lambda j: j if j < INS else j + NNEW
seq_ok = all(IR[j]['type'] == OR[nidx(j)]['type'] and IR[j]['cmd'] == OR[nidx(j)]['cmd'] for j in range(len(IR)))
check(seq_ok, 'all %d old records present in order (types/cmds), inserted block at %d' % (len(IR), INS))
check([r['type'] for r in OR[INS:INS + NNEW]] == [0x85, 0x87, 0x87, 0x80, 0x8b, 0x83, 0x82] * 3 and IR[INS]['type'] == 0x84,
      'inserted = 3 x [85 87 87 80 8b 83 82] in front of the last group RET')
L0i, LEi = IR[0]['at'], IR[-1]['at'] + 8; L0o, LEo = OR[0]['at'], OR[-1]['at'] + 8
oidx = lambda a: (a - L0o) // 8
bad = 0; cross = 0
for j, r in enumerate(IR):
    s = OR[nidx(j)]; t = r['tgt']
    if t is None: bad += s['tgt'] is not None; continue
    if L0i <= t < LEi:
        want = nidx((t - L0i) // 8)
        if (t - L0i) // 8 == INS and r['type'] == 0x85: want = INS
        bad += oidx(s['tgt']) != want
    elif r['type'] == 0x80:
        ki = (idp + t) - (ic['MS00'][0] + 16); ko = (odp + s['tgt']) - (oc['MS00'][0] + 16)
        cross += 1; bad += ki != ko
    else:
        bad += s['tgt'] != t
check(bad == 0, 'every old record target remapped correctly (%d material pointers checked)' % cross)
for jb in range(3):
    b = INS + 7 * jb
    nxt = oidx(OR[b]['tgt']); check(nxt == (b + 7 if jb < 2 else INS + NNEW) and OR[INS + NNEW]['type'] == 0x84, 'new block %d skip -> record %d' % (jb, nxt))
    k = ((odp + OR[b + 3]['tgt']) - (oc['MS00'][0] + 16)) // MAT
    check(k == nm_i + jb, 'new block %d material %d' % (jb, k))
# groups / material structs
g = rp(odd, S0 + 0x64); ng = u32(odd, S0 + 0x60); gi = rp(idd, S0 + 0x64)
gok = all(oidx(rp(odd, g + 0x24 * q + 4)) == nidx((rp(idd, gi + 0x24 * q + 4) - L0i) // 8) for q in range(ng))
w = u32(odd, g + 0x24 * (ng - 1) + 0x20)
check(gok and (w & 0xffff) + (w >> 16) == nm_o, 'group heads remapped, last group range %d..%d' % (w >> 16, (w >> 16) + (w & 0xffff) - 1))
mt = rp(odd, S0 + 0x54); mti = rp(idd, S0 + 0x54)
sok = True
for mi in range(nm_o):
    st = rp(odd, mt + 4 * mi)
    b85, b8b = oidx(rp(odd, st + 0xc)), oidx(rp(odd, st + 0x18))
    sok &= OR[b85]['type'] == 0x85 and OR[b8b]['type'] == 0x8b and u32(odd, st + 4) == mi
    if mi < nm_i:
        sti = rp(idd, mti + 4 * mi)
        sok &= b85 == nidx((rp(idd, sti + 0xc) - L0i) // 8) and b8b == nidx((rp(idd, sti + 0x18) - L0i) // 8)
check(sok and u32(odd, S0 + 0x4c) == nm_o, 'material structs: %d, block pointers valid and remapped' % nm_o)
# instances
ni = u32(odd, S0 + 0x10); it = rp(odd, S0 + 0x14); iti = rp(idd, S0 + 0x14)
npo = rp(odd, S0 + 0x18); sto = rp(odd, S0 + 0x1c); reco = rp(odd, S0 + 0x20); mato = rp(odd, S0 + 0x24)
npi = rp(idd, S0 + 0x18); recai = rp(idd, S0 + 0x20); matai = rp(idd, S0 + 0x24)
iok = True; msg = ''; badi = []
for ii in range(ni):
    n = u32(odd, it + 12 * ii); ni_ = u32(idd, iti + 12 * ii)
    ra = rp(odd, it + 12 * ii + 8); ma = rp(odd, it + 12 * ii + 4)
    rai = rp(idd, iti + 12 * ii + 8); mai = rp(idd, iti + 12 * ii + 4)
    s = struct.unpack_from('<H', odd, sto + 2 * ii)[0]
    if n: iok &= ra == reco + 4 * s and ma == mato + 4 * s and struct.unpack_from('<H', odd, npo + 2 * ii)[0] == n
    old_r = [nidx(u32(idd, rai + 4 * q)) for q in range(max(ni_, 1))]
    new_r = [oidx(OR[0]['at'] + 8 * u32(odd, ra + 4 * q)) for q in range(max(n, 1))]
    old_m = [u32(idd, mai + 4 * q) for q in range(ni_)]; new_m = [u32(odd, ma + 4 * q) for q in range(n)]
    if ii == host:
        iok &= n == ni_ + 3 and new_r[:ni_] == old_r and new_m[:ni_] == old_m and new_m[ni_:] == [nm_i, nm_i + 1, nm_i + 2]
        iok &= new_r[ni_:] == [INS + 6, INS + 13, INS + 20]
        msg = 'host %d: parts %d -> %d, records %s, materials %s' % (host, ni_, n, new_r, new_m)
    else:
        iok &= n == ni_ and new_r == old_r and new_m == old_m
    for q in range(n): iok &= (OR[new_r[q] - 1]['type'], OR[new_r[q]]['type']) in ((0x83, 0x82), (0x90, 0x8f))
    if not iok and not badi: badi.append((ii, n, ni_, s, (ra - reco) // 4, (ma - mato) // 4, struct.unpack_from('<H', odd, npo + 2 * ii)[0], old_r[:4], new_r[:4]))
if badi: print('  first bad instance (ii, n, n_in, start, rec idx, mat idx, nparts, old recs, new recs):', badi[0])
check(iok, 'all %d instances: arrays/starts/nparts consistent, record indices remapped; %s' % (ni, msg))
# new meshes
_bp = {t: p for t, p, _ in nu20.chunks(ob)[0]}['BNDS']; BX = struct.unpack_from('<8f', ob, _bp + 16 + 32 * host)
mtx = OR[INS + 5]['tgt']; hm = OR[nidx(u32(idd, rai + 0)) - 1]['tgt'] if False else None
for jb in range(3):
    m = disp.decode_mesh(odd, OR[INS + 7 * jb + 6]['tgt'])
    pts = [v for _, vs in m['strips'] for v in vs]
    lo = [min(p[i] for p in pts) for i in range(3)]; hi = [max(p[i] for p in pts) for i in range(3)]
    # inside the host instance's bounds (BNDS entry: centre xyz, radius, half extents xyz): what the engine culls by
    check(m['posf'] and BX[0] - BX[4] <= lo[0] and hi[0] <= BX[0] + BX[4] and BX[2] - BX[6] <= lo[2] and hi[2] <= BX[2] + BX[6],
          'new mesh %d: vtype %x float positions, %d verts, x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f'
          % (jb, m['vtype'], len(pts), lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
host_mtx = OR[OR.index(next(r for r in OR if r['type'] == 0x82)) - 1]
print('ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED')
sys.exit(0 if ok else 1)

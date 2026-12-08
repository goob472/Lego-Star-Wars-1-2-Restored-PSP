r"""TEST ONLY (2026-12-07): draw the walkway through an existing, unreferenced special (PSP_only_temp, special 195,
instance 557) to prove the "special" approach. Input: a hub map.psc made by add_bridge_mesh.py --debug-data-only
(walkway meshes appended, no hand-made records) + its info (W/T) recomputed here from the Endor special.

usage: python hijack_test.py <data-only hub psc> <endor_a.psc> <out psc>
Keeps the special's own materials (wrong textures expected); only geometry/placement is being tested.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import nu20, disp
import add_bridge_mesh as ABM

hub_p, endor_p, out_p = sys.argv[1:4]
SPEC = 195
hub = bytearray(open(hub_p, 'rb').read()); endor = open(endor_p, 'rb').read()
ch = {t: (p, s) for t, p, s in nu20.chunks(bytes(hub))[0]}; dp, ds = ch['DISP']
d = hub[dp:dp + ds]; S0 = 8
u = lambda b, o: struct.unpack_from('<I', b, o)[0]; i = lambda b, o: struct.unpack_from('<i', b, o)[0]
rp = lambda b, o: o + i(b, o) if i(b, o) else None

# --- Endor special: M and its matrix list W -> row scales D and object-space centre c (W = D*M rows, T_W = c.M + T_M)
ech = {t: (p, s) for t, p, s in nu20.chunks(endor)[0]}; edp, eds = ech['DISP']; ed = endor[edp:edp + eds]
src = ABM.Source(ed) if hasattr(ABM, 'Source') else None
eR = disp.records(ed); esp = rp(ed, S0 + 0x70)
ek = next(k for k in range(u(ed, S0 + 0x6c)) if (lambda no: ed[no + i(ed, no):].split(b'\0')[0] if i(ed, no) else b'')(esp + k * 0xd0 + 0xb4) == b'bridge_01')
er = esp + ek * 0xd0; eM = struct.unpack_from('<16f', ed, er)
eit = rp(ed, S0 + 0x14); eii = u(ed, er + 0xc0); erecs = [u(ed, rp(ed, eit + 12 * eii + 8) + 4 * j) for j in range(u(ed, eit + 12 * eii))]
eW = struct.unpack_from('<16f', ed, eR[erecs[0] - 1]['tgt'] + 128)
Mr = [eM[0:3], eM[4:7], eM[8:11]]; Wr = [eW[0:3], eW[4:7], eW[8:11]]
D = [sum(Wr[k][j] * Mr[k][j] for j in range(3)) / sum(Mr[k][j] ** 2 for j in range(3)) for k in range(3)]
# c . M_lin = T_W - T_M  -> solve 3x3
import numpy as np
c = np.linalg.solve(np.array(Mr).T, np.array(eW[12:15]) - np.array(eM[12:15]))
print('Endor row scales D', [round(x, 3) for x in D], 'centre c', [round(x, 3) for x in c])

# --- the new W/T the tool chose: read it from the tool's own matrix list in the hub (data-only keeps 'mtx' block)
# The data-only output has no records pointing at it, so recompute exactly like the tool does.
info = ABM.compute_placement(bytes(hub), endor) if hasattr(ABM, 'compute_placement') else None

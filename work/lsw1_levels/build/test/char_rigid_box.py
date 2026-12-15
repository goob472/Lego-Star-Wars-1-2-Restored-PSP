"""Rigid character pieces are drawn at their own size (glitched C-3PO, waitress and other Diner guests after #70).

A rigid (per-bone) character mesh, VTYPE 0x122, keeps s16 positions normalized to its box (header +4 -> half xyz,
centre xyz); the GE gets that box only from the matrix drawn with it: in TT's characters the matrix list (0x83) in
front of each rigid draw is diag(half) with the centre as translation, exactly the header's values (LSW2 PSP c3po,
hansolo, gonkdroid). ghg2phg wrote an identity matrix there, so every converted rigid piece (heads, hands, droid
parts of the 55 Diner guests) was drawn ~15x too large and off-centre.
Static check of the built archive (no emulator): every .phg in pspdat.dat, TT's and converted; for every 0x122 draw,
the last 0x83 matrix before it must equal its header box.
PASS: no mismatch, no model it cannot read, and the converted guests (l1*.phg) have rigid draws to check.
usage: python char_rigid_box.py   (LSW_DAT = another pspdat.dat)"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'LSW1-PSP', 'tools'))
from ttdat import TTDat
import disp
U = lambda b, o: struct.unpack_from('<I', b, o)[0]
gef = lambda w: struct.unpack('<f', struct.pack('<I', (w & 0xffffff) << 8))[0]
dat = TTDat(os.environ.get('LSW_DAT', os.path.expanduser('~/dev/lsw-out/LSW1-2-Restored/PSP_GAME/USRDIR/pspdat.dat')))
n = dict(models=0, draws=0, l1draws=0, bad=0, l1bad=0, skipped=0)
for name in sorted(dat.names.values()):
    if not name.lower().endswith('.phg') or not name.lower().startswith('chars/'): continue
    b = dat.read(name)
    try:
        s0 = U(b, 0x90); d = b[s0 - 8:]; recs = disp.records(d)
    except Exception:
        n['skipped'] += 1; continue
    n['models'] += 1; last = None; l1 = os.path.basename(name).lower().startswith('l1')
    for r in recs:
        if r['type'] == 0x83: last = r['tgt']
        if r['type'] != 0x82: continue
        dm = disp.decode_mesh(d, r['tgt'])
        if dm['vtype'] != 0x122: continue
        n['draws'] += 1; n['l1draws'] += l1
        h = dm['hdr']; o = h + 4 + U(d, h + 4); box = struct.unpack_from('<6f', d, o)
        m = [gef(U(d, last + 4 * k)) for k in range(3, 15)] if last else [0] * 12
        want = [box[0], 0, 0, 0, box[1], 0, 0, 0, box[2], box[3], box[4], box[5]]
        if max(abs(a - c) for a, c in zip(m, want)) > 1e-5:
            n['bad'] += 1; n['l1bad'] += l1
            if n['bad'] <= 5: print('  mismatch %s: matrix %s, box %s' % (name, ['%.3f' % x for x in m], ['%.3f' % x for x in want]))
print(n)
ok = n['bad'] == 0 and n['skipped'] == 0 and n['l1draws'] > 0
print('RESULT: %s' % ('PASS' if ok else 'FAIL'))

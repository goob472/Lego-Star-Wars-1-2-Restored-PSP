"""Issue #112: every LSW1 object gets the material its OBJ0 header names. PASS/FAIL, no emulator.

LSW1 has two object header layouts (geom.walk_obj0). In the second one ({0,0,0,0,2, nparts,0,0} then per part
{material, flag, ., size}) the first part's material is header word 8, not word 14. geom.ps2_objects read word 14,
and for a header too short for it gave material 0, when the second layout sat behind LOD node headers or had another
third word: Retake_Intro1's grass and fern billboards (665 sprites) drew with material 0, an opaque one, as solid grey
and blue panels over the background; also Gungan_Intro2 and Kamino_D.

The expected materials come from the OBJ0 records themselves (geom.walk_obj0's records, not geom.ps2_objects' rule):
each part walk_obj0 reads as the second layout must have the material walk_obj0 read for it, and the first part of every
object whose raw record header (after its LOD / null node headers) is the second layout (geom._is_layout2) must have that
header's word 8. Parts are matched to geom.ps2_objects' output by their DMA packet. Every material index must also be
one the scene has.
  tools/venv/Scripts/python.exe work/lsw1_levels/tools/audit_obj_materials.py [LSW1 levels dir]
"""
import glob, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import geom
from nu20 import chunks

src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels')
scenes = sorted(glob.glob(os.path.join(src, '**', '*.gsc'), recursive=True))
if not scenes: sys.exit('no LSW1 scenes under %s' % src)
bad = []; checked = 0; nscenes = 0
for p in scenes:
    d = open(p, 'rb').read(); c = {t: (o, s) for t, o, s in chunks(d)[0]}
    if 'OBJ0' not in c or 'MS00' not in c: continue
    nscenes += 1; sn = os.path.basename(p)
    o = d[c['OBJ0'][0]:c['OBJ0'][0] + c['OBJ0'][1]]
    nmat = struct.unpack_from('<I', d, c['MS00'][0] + 8)[0]
    # expected material per part (DMA packet start), from the raw records
    want = {}; start = True
    for r in geom.walk_obj0(o)[0]:
        if 'mat' in r: want[r['pk']] = r['mat']                 # second layout, read part by part by walk_obj0
        elif start:
            _, k = geom._node_headers(r['hdrwords']); h = r['hdrwords'][k:]
            if geom._is_layout2(h): want[r['pk']] = h[8]        # second layout behind node headers / other third word
        tr = r['trailer']
        start = tr is not None and not (tr[1] == 0x70 and tr[0] == 0)   # bounds trailer: the next record opens an object
    got = {}
    for k, ob in enumerate(geom.ps2_objects(o, c['OBJ0'][0])):
        for pr in ob['parts']:
            got.setdefault(pr['packet'][0], (k, pr['material']))
            if pr['material'] >= nmat: bad.append('%s obj %d: material %d of %d' % (sn, k, pr['material'], nmat))
    for pk, m in sorted(want.items()):
        checked += 1
        if pk not in got: bad.append('%s packet %#x: no object part' % (sn, pk))
        elif got[pk][1] != m: bad.append('%s obj %d: material %d, header names %d' % (sn, got[pk][0], got[pk][1], m))
print('scenes %d, second-layout parts checked %d, problems %d' % (nscenes, checked, len(bad)))
for b in bad[:40]: print('  ' + b)
print('PASS' if not bad else 'FAIL')
sys.exit(1 if bad else 0)

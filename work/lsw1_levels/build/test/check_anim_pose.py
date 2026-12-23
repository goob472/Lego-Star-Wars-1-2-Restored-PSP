"""Do LSW1-PSP/tools/animpose.py's poses match the game's? Sets every scene animation of an area to a few of its frames, lets
the game make the matrices (0x316cc, IABL record +0x00), and compares them. PASS/FAIL from memory, no screenshot.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_anim_pose.py [area]
"""
import os, sys, struct, glob
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
import numpy as np, alib, animpose
from nu20 import chunks
lt = C.lt; AREA = sys.argv[1] if len(sys.argv) > 1 else 'grievous_a'
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
gb = open(glob.glob(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', AREA, AREA + '.gsc'), recursive=True)[0], 'rb').read()
c = {t: (o, s) for t, o, s in chunks(gb)[0]}; lib = gb[c['ALIB'][0]:sum(c['ALIB'])]; bl = alib.blocks(lib)
n = struct.unpack_from('<I', gb, c['INST'][0] + 8)[0]
inst = [struct.unpack_from('<16f4I', gb, c['INST'][0] + 16 + 80 * i) for i in range(n)]
inst = [i for i in inst if i[18]]
try:
    f = C.start(); U = f.read_u32; aid = C.AREA[AREA]['id']
    f.write_u32(0x08804000 + S['from_diner'], next(l['id'] for l in C.man['levels'] if aid in l['areas'])); f.write_u32(lt.NEXT_LEVEL, aid)
    for k in range(1500):
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(60)
    # the scene: found by its DISP chunk, whose IABL chunk follows
    raw = f.read(0x08800000, 0x03800000); p = -1; best = None
    while True:
        p = raw.find(b'IABL', p + 1)
        if p < 0: break
        if struct.unpack_from('<I', raw, p + 8)[0] == len(inst): best = p
    rec = 0x08800000 + best + 16; print('records at', hex(rec), len(inst), flush=True)
    rows = []
    idx = [struct.unpack('<H', f.read(rec + 96 * k + 0x5c, 2))[0] for k in range(len(inst))]
    nodes = {a: animpose.anim_nodes(lib[slice(*bl[a])]) for a in set(idx) if a in bl}
    for frac in (0.2, 0.45, 0.7, 1.0):
        want = {}
        for k, a in enumerate(idx):
            if not nodes.get(a): continue
            last = max(z[0] for _d, ch in nodes[a] for ks in ch.values() for z in ks) if any(ch for _d, ch in nodes[a]) else 0
            if last <= 1: continue
            t = max(1.0, round(last * frac)); want[k] = t
            f.write_u32(rec + 96 * k + 0x50, U(rec + 96 * k + 0x50) & ~1); f.write(rec + 96 * k + 0x4c, struct.pack('<f', t)); f.write_u32(rec + 96 * k + 0x58, 0)
        f.wait_frames(4)
        got = f.read(rec, 96 * len(inst))
        for k, t in want.items():
            if struct.unpack_from('<f', got, 96 * k + 0x58)[0] != t: continue       # not made (hidden, or moved on)
            rows.append((k, idx[k], t, np.array(struct.unpack_from('<16f', got, 96 * k)).reshape(4, 4)))
    bad = []; npos = 0
    for k, a, t, G in rows:
        if not np.isfinite(G).all(): continue            # a scale key that is not a number (Jedi_B, Kamino_D)
        M = animpose.pose_matrix(np.array(inst[k][:16], float).reshape(4, 4), animpose.pose_at(nodes[a], t)); npos += 1
        if np.abs(M - G).max() > 0.01: bad.append((round(float(np.abs(M - G).max()), 3), 'record %d anim %d frame %g' % (k, a, t)))
    for b in sorted(bad, reverse=True)[:12]: print('  ', b)
    ok = npos > 20 and not bad
    print('RESULT: %s (%d of %d poses match)' % ('PASS' if ok else 'FAIL', npos - len(bad), npos), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if ok else 1)

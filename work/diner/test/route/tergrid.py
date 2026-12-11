r"""Live: dump the terrain grid cells and where group N sits.  usage: tergrid.py <game> [group]"""
import os, struct, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'harness'))
from fast import Fast
game = os.path.abspath(sys.argv[1]); G = int(sys.argv[2]) if len(sys.argv) > 2 else 219
f = Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=180, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(100)
    T = f.read_u32(0x25db14); hdr = f.read(T, 0x1c00)
    w = lambda o: struct.unpack_from('<I', hdr, o)[0]
    groups, ncell, idxp = w(0), w(0x6ec * 4), w(0x6ed * 4)
    print('T', hex(T), 'groups@', hex(groups), 'cells', ncell, 'idx@', hex(idxp), 'world bounds 0x4c..0x51', [round(struct.unpack_from('<f', hdr, i * 4)[0], 2) for i in range(0x4b, 0x52)])
    cells = []
    for c in range(ncell):
        st, cnt = struct.unpack_from('<hh', hdr, 0x798 + c * 0x14); bb = struct.unpack_from('<4f', hdr, 0x79c + c * 0x14)
        cells.append((st, cnt, bb))
    idx = struct.unpack_from('<%dh' % 600, f.read(idxp, 1200))
    for c, (st, cnt, bb) in enumerate(cells):
        mem = idx[st:st + cnt]
        if G in mem or (bb[0] <= 69 and bb[2] >= 67 and bb[1] <= -1 and bb[3] >= -2):
            print('cell', c, 'bbox', [round(v, 2) for v in bb], 'n', cnt, 'has G' if G in mem else '', sorted(mem)[-6:])
    for g in (G, 203, 218):
        gb = struct.unpack_from('<14f', f.read(groups + g * 0x38, 0x38))
        print('group', g, [round(v, 2) for v in gb[:11]], hex(struct.unpack_from('<I', f.read(groups + g * 0x38 + 0x2c, 4))[0]))
    print('in any cell:', any(G in idx[st:st + cnt] for st, cnt, bb in cells))
finally:
    f.kill()

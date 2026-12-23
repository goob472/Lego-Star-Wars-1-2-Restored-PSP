"""Issue #150: Retake_D's raised portcullis is drawn without a depth bias. PASS/FAIL from GE frame dumps, no pictures.

gate1 (obstacle "vent", behind pad1) rests in its arch and is raised into the wall above, 4.6 mm behind the wall's face. Its
draws carried a bias of 16 depth steps (viewport Z, GE 0x47: 32783 instead of 32767) in every pose, which put it in front
of the wall. Its twin gate2 never had one. The gates' meshes are told by their strips (7 of 4 vertices, then 5 6 4 5 6).
The anims' frames are set in memory: 1 at rest, 40 on the way, 64 raised.
usage: python check_gate_draw_150.py     (with a build from before the fix it must FAIL)"""
import base64, os, struct, sys
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C, ge_dump
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
AREA = C.AREA['retake_d']['id']; SIG = [4] * 7 + [5, 6, 4, 5, 6]
F = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]
bad = False


def gates():
    """viewport Z positions of the gate meshes in one frame"""
    ps = ge_dump.prims(base64.b64decode(f.call('gpu.record.dump')['uri'].split(',', 1)[1]))
    n = [R[4] & 0xffff for R in ps]
    return Counter(ge_dump.f24(ps[i][0x47]) for i in range(len(n) - 12) if n[i:i + 12] == SIG)


try:
    f.write_u32(0x08804000 + S['from_diner'], next(l['id'] for l in C.man['levels'] if AREA in l['areas'])); f.write_u32(lt.NEXT_LEVEL, AREA)
    for k in range(1500):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(200)
    o = U(U(U(lt.CUR_AREA) + 0x250) + 4 * 2)                   # third obstacle: pad1, gate1, gate2
    if C.cstr(f, o, 16) != 'vent': sys.exit('obstacle 2 is not the vent: %r' % C.cstr(f, o, 16))
    pos = struct.unpack('<3f', f.read(o + 0x10, 12)); gr = U(o + 0x20)
    an = [U(U(gr + 0x14) + 28 * q + 12) for q in range(3)]
    for frame in (1.0, 40.0, 64.0):
        got = Counter()
        for dx, dz in ((-2.0, 1.0), (0.3, -1.2), (0.0, 0.0), (0.3, -4.0), (-2.0, 1.0)):       # until the camera has them in view
            C.safe(f); f.teleport(pos[0] + dx, pos[1] + 0.3, pos[2] + dz, hold=0.1); f.wait_frames(30)
            for q in (1, 2): f.write_u32(an[q] + 0x4c, F(frame)); f.write_u32(an[q] + 0x50, U(an[q] + 0x50) & ~1)
            f.wait_frames(3); got += gates()
            if sum(got.values()) >= 6: break
        good = sum(got.values()) >= 6 and set(got) == {32767.0}; bad |= not good
        print('gate frame %2d: draws by depth position %s  %s' % (frame, dict(got), 'ok' if good else 'WRONG'), flush=True)
    print('RESULT: %s' % ('FAIL' if bad else 'PASS'), flush=True)
finally: __import__('killmine').killmine()
sys.exit(1 if bad else 0)

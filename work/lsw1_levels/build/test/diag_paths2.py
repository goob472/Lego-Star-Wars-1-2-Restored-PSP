"""find the path-distance float: dump P1 char floats 0x5c0..0x700 at the start of Gungan_B and after small moves
along +x (staying on path 1); print fields that changed"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA['gungan_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
p = f.read_u32(0x2498dc); x, y, z = (f.read_f32(p + o) for o in (0x6c, 0x70, 0x74))
LO, HI = 0x400, 0x900
snap = lambda: struct.unpack('<%df' % ((HI - LO) // 4), f.read(p + LO, HI - LO))
rows = [('start', snap(), struct.unpack('b', f.read(p + 0x641, 1))[0])]
for dx in (1.0, 2.0, 3.0, 4.0):
    f.teleport(x, y + 0.3, z - dx); f.wait_frames(30)
    rows.append(('x+%.2f' % dx, snap(), struct.unpack('b', f.read(p + 0x641, 1))[0]))
print('path idx', [(r[0], r[2]) for r in rows])
for i in range((HI - LO) // 4):
    v = [r[1][i] for r in rows]
    if max(v) - min(v) > 0.05 and all(abs(a) < 1e4 for a in v):
        print('+0x%03x' % (LO + 4 * i), ['%.3f' % a for a in v])
__import__('killmine').killmine()

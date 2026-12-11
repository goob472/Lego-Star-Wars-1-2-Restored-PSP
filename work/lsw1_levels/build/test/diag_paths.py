"""diagnostic: player path fields (+0x641 spline index, +0x66c distance, +0x20c flags) in Gungan_B while the player
is teleported forward along the level (memory only), to verify the LSW1 +0x5e1/+0x60c -> PSP +0x641/+0x66c mapping."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
area_name = sys.argv[1] if len(sys.argv) > 1 else 'gungan_b'
aid = C.AREA[area_name]['id']
f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
def show(tag):
    for k in range(2):
        p = f.read_u32(0x2498dc + 4 * k)
        if not p: continue
        idx = struct.unpack('b', f.read(p + 0x641, 1))[0]
        print(tag, 'p%d' % k, 'type', (f.read_u32(p + 0xf20) >> 16) & 0xffff, 'flags20c %08x' % f.read_u32(p + 0x20c),
              'path', idx, 'dist %.3f' % f.read_f32(p + 0x66c), 'pos', [round(f.read_f32(p + o), 2) for o in (0x6c, 0x70, 0x74)])
show('start')
p = f.read_u32(0x2498dc); x, y, z = (f.read_f32(p + o) for o in (0x6c, 0x70, 0x74))
for dx in (1, 2, 3, 4):
    f.teleport(x + dx, y + 0.3, z); f.wait_frames(30); show('x+%d' % dx)
for dz in (1, 2, 3):
    f.teleport(x, y + 0.3, z + dz); f.wait_frames(30); show('z+%d' % dz)
__import__('killmine').killmine()

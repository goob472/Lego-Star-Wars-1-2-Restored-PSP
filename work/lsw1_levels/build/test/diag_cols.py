"""Gungan_B: positions of column1..4 gizmos (+0x10) and P1; char +0x640..0x644 bytes"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA['gungan_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
a = f.read_u32(lt.CUR_AREA); arr = f.read_u32(a + 0x250); n = f.read_u32(a + 0x1cc)
for k in range(min(n, 500)):
    g = f.read_u32(arr + 4 * k); nm = C.cstr(f, g, 32)
    print('%-20s %s' % (nm, [round(f.read_f32(g + 0x10 + 4 * i), 2) for i in range(3)]))
p = f.read_u32(0x2498dc)
print('P1', [round(f.read_f32(p + o), 2) for o in (0x6c, 0x70, 0x74)], 'b640', f.read(p + 0x640, 4).hex())
__import__('killmine').killmine()

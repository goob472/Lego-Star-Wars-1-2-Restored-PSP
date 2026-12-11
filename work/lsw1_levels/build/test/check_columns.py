"""Gungan_B column check: move P1 (Jar Jar, +0x20c & 0x80) along the path toward -z in 1-unit steps, print path
distance +0x66c and column1..4 gizmo state +0x24; PASS if all four leave state 0"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA['gungan_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
a = f.read_u32(lt.CUR_AREA); arr = f.read_u32(a + 0x250); n = f.read_u32(a + 0x1cc)
cols = {}
for k in range(min(n, 500)):
    g = f.read_u32(arr + 4 * k); nm = C.cstr(f, g, 32)
    if nm.startswith('column'): cols[nm] = g
p = f.read_u32(0x2498dc); x, y, z = (f.read_f32(p + o) for o in (0x6c, 0x70, 0x74))
ok = False
for step in range(1, 22):
    f.teleport(x, y + 0.3, z - step, hold=0.4); f.wait_frames(30)
    st = {k: f.read_u32(g + 0x24) for k, g in sorted(cols.items())}
    print('z %.1f path %d dist %.3f pos %s cols %s' % (z - step, struct.unpack('b', f.read(p + 0x641, 1))[0], f.read_f32(p + 0x66c),
          [round(f.read_f32(p + o), 2) for o in (0x6c, 0x70, 0x74)], st), flush=True)
    if len(st) == 4 and all(v != 0 for v in st.values()): ok = True; break
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL')

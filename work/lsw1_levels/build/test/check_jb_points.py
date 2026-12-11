"""Jedi_B ring points (memory only): jb_ngp should be ~70-80 (was 2 before nooddspreg); all points inside r=8."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['jedi_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0))
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
f.wait_frames(120)
n = f.read_u32(S['jb_ngp']); print('jb_ngp', n)
bad = 0; pts = []
for i in range(min(n, 200)):
    b = f.read(S['jb_gp_'] + 0x60 * i, 0x10)
    x, y, z, _ = struct.unpack('<4f', b); pts.append((round(x, 2), round(y, 2), round(z, 2)))
    if x * x + z * z >= 64: bad += 1
print('outside r8:', bad); print('first', pts[:6])
print('RESULT', 'PASS' if 40 <= n <= 120 and bad == 0 else 'FAIL')
__import__('killmine').killmine()

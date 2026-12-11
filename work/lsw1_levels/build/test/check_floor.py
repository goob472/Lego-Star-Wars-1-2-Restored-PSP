"""Teleport P1's pod to track spots and window-capture (floor hole check). usage: check_floor.py <outprefix>"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, wincap
lt = C.lt; pre = sys.argv[1]
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(8)
for k, (x, z) in enumerate([(91.0, 170.5), (-11.0, 139.0), (150.0, 168.0), (200.0, 128.0)]):
    p1 = f.read_u32(0x2498dc)
    for _ in range(12): f.write(p1 + 0x6c, struct.pack('<3f', x, 0.2, z)); time.sleep(0.1)
    time.sleep(1.2)
    m = struct.unpack('<16f', f.read(0x2dbda0, 64)); p = struct.unpack('<3f', f.read(p1 + 0x6c, 12))
    wincap.grab('%s_%d.png' % (pre, k), 0.5)
    print(k, 'P1', [round(v, 1) for v in p], 'cam', [round(v, 1) for v in m[12:15]], 'hw %#x' % f.read_u32(0x262868 - 0x55cc), flush=True)
print('alive', lt.area(f) == aid)
__import__('killmine').killmine()

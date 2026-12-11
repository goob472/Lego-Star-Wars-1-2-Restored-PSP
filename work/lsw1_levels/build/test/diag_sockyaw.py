import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
p1 = f.read_u32(0x2498dc); R = S['R']
pin = f.read(p1 + 0x6c, 12)
for k in range(12):
    f.write(p1 + 0x6c, pin)
    blk = f.read(p1 + 0x640, 0x40)
    s16 = struct.unpack('<32h', blk)
    b = R + 0x20
    pa = struct.unpack('<3f', f.read(b + 0x30, 12)); va = struct.unpack('<3f', f.read(b + 0x40, 12))
    print('el %.2f p1+0x640..: %s  sockix %d d %.2f | pod0 vel %s yaw %d' % (struct.unpack('<f', f.read(R + 4, 4))[0],
          ' '.join('%04x' % (x & 0xffff) for x in s16), struct.unpack('<b', blk[1:2])[0], struct.unpack('<f', blk[0x2c:0x30])[0],
          [round(v, 2) for v in va], f.read_u32(b + 0x74) & 0xffff), flush=True)
    time.sleep(0.5)
__import__('killmine').killmine()

import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 275); lt.wait_area(f, 275, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and U(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(.3)
if len(sys.argv) < 2: f.write_u32(C.FREEPLAY, 1)
t0 = time.time()
while time.time() - t0 < 40:
    p = [U(0x2498dc + 4 * k) for k in range(2)]; print('P %.1f' % (time.time() - t0), lt.area(f), hex(U(lt.NEXT_LEVEL)), [([round(x, 2) for x in struct.unpack('<3f', f.read(q + 0x6c, 12))], f.read(q + 0x29b, 1)[0], f.read(q + 0xf35, 1)[0], 'flag %x' % U(q + 0x20c), 'team', f.read(q + 0x290, 1)[0]) for q in p if 0x08800000 < q < 0x0c000000], flush=True); [f.write(q + 0xed0, struct.pack('<f', 5.0)) for q in p]; time.sleep(.5)
    if lt.area(f) != 275: break
__import__('killmine').killmine()

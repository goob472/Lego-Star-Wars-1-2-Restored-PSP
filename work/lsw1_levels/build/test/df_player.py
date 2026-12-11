import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 268); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 268 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
for _ in range(28):
    p = U(0x2498dc); h = struct.unpack('<3h', f.read(p + 0x288, 6)); s = struct.unpack('<2h', f.read(p + 0x664, 4)); m = struct.unpack('<12f', f.read(p + 0xc8, 48)); v = struct.unpack('<3f', f.read(p + 0x78, 12)); l = math.sqrt(sum(x * x for x in v)) or 1
    print('t %.0f' % (time.time() - t0), 'idx', struct.unpack('<b', f.read(p + 0x641, 1))[0], 'seg', struct.unpack('<h', f.read(p + 0x642, 2))[0], 'pitch/yaw/roll', h, 'sock', s, 'fwd.vel %.2f' % (-sum(a * b for a, b in zip(m[8:11], v)) / l / (math.sqrt(sum(x * x for x in m[8:11])) or 1)), 'spd %.1f' % l, 'dead', f.read(p + 0x29b, 1)[0], 'hp', f.read(p + 0xf35, 1)[0], 'path %.0f' % struct.unpack('<f', f.read(p + 0x66c, 4))[0], 'mode', f.read(p + 0xf30, 1)[0], flush=True); time.sleep(1.2)
__import__('killmine').killmine()

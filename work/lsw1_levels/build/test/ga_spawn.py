import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 205); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 205 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
F = lambda a: struct.unpack('<f', f.read(a, 4))[0]
for k in range(4):
    time.sleep(6); p0 = U(0x2498dc); out = []
    base, n = U(0x25c104) if len(sys.argv) < 2 else int(sys.argv[1], 16), 0
    # the engine's character array: step 0xf68 from player 1's block both ways
    for i in range(-12, 40):
        p = p0 + i * 0xf68
        if not 0x08800000 < p < 0x0bfff000: continue
        fl = U(p + 0x20c)
        if fl & 1 and U(p + 0x64) > 0x08800000: out.append((struct.unpack('<h', f.read(p + 0xf22, 2))[0], 'y', round(F(p + 0x70), 2), 'above ground', round(F(p + 0x70) + F(p + 0xec0) * F(p + 0xb8) - F(p + 0x22c), 2)))
    print('A', k, len(out), out[:14], flush=True)
__import__('killmine').killmine()

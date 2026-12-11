"""Cruiser_C: Dooku's ForceFreeze, sampled 4 times a second (dense polling slows the emulator to a crawl)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; b1 = lambda a: f.read(a, 1)[0]; v3 = lambda a: struct.unpack('<3f', f.read(a, 12))
f.write_u32(lt.NEXT_LEVEL, 272); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 272 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
time.sleep(10); arr = U(0x25c558); P = [U(0x2498dc), U(0x2498e0)]; d = None
for i in range(40):
    c = arr + i * 0xf68
    if c not in P and 0x08800000 <= U(c + 0x64) < 0x0c000000 and b1(c + 0xf35) == 6: d = c
cr = U(d + 4); print('Dooku', hex(d), flush=True); f.write(d + 0xf35, bytes([5])); t0 = time.time(); last = None; holds = []; h0 = None; aims = 0; lh = t0
while time.time() - t0 < 120:
    time.sleep(0.25); t = time.time() - t0; blk = f.read(P[0] + 0xd7d, 1)[0]; b2 = b1(P[1] + 0xd7d); fx = U(d + 0xc40); hp = b1(d + 0xf35); nm = C.cstr(f, U(U(cr + 8) + 24), 40)
    k = (nm, hp, hex(fx) if fx else 0, hex(blk), b2 == 0x1f)
    if (nm, bool(fx), hp, 0x1f in (blk, b2)) != last: print('%.1f' % t, k, 'timer %.1f' % struct.unpack('<f', f.read(cr + 0x24, 4))[0], flush=True); last = (nm, bool(fx), hp, 0x1f in (blk, b2))
    fr = 0x1f in (blk, b2)
    if fr and h0 is None: h0 = t
    if not fr and h0 is not None: holds.append(round(t - h0, 2)); h0 = None
    if time.time() - lh > 6:
        lh = time.time()
        for p in P: f.write(p + 0xf35, bytes([4]))
        if hp < 5: f.write(d + 0xf35, bytes([5]))
        x, y, z = v3(d + 0x6c); q = v3(P[0] + 0x6c)
        if abs(q[0] - x) + abs(q[2] - z) > 2 and not fr: f.teleport(x + 0.6, y + 0.05, z, hold=0.05)
print('RESULT holds', holds); __import__('killmine').killmine()

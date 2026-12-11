"""Which AI scripts the characters of an area run (LSW1 areas: l1attack / l1storm / old_defend; LSW2 areas: attack / storm / defend)."""
import os, sys, struct, time, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; ok = lambda a: 0x08800000 < a < 0x0c000000
F = lambda a: struct.unpack('<f', f.read(a, 4))[0]
s = lambda a: f.read(a, 24).split(b'\0')[0].decode('latin1') if ok(a) else '?'
try:
    for a in [int(x) for x in sys.argv[1:]]:
        t0 = time.time()
        while time.time() - t0 < 60 and not (U(lt.NEXT_LEVEL) == 0xffffffff and abs(F(0x25cf80) + 0.1) < 1e-3): time.sleep(.4)
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 90 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(3); seen = collections.Counter(); c = U(0x25bea4) if False else 0
        base = U(0x2498dc); n = U(0x25de9c) if False else 60
        for i in range(n):
            r = base + i * 0xf68
            if not ok(r + 0xf68): break
            p = U(r + 0x2b8 + 4)
            if ok(p) and ok(U(p + 8)): seen[s(U(p + 8)).lower()] += 1
        print(a, 'now', lt.area(f), dict(seen), flush=True)
finally: __import__('killmine').killmine()

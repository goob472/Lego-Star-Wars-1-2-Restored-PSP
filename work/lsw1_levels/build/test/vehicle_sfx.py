"""Sounds of the LSW1 vehicles: the numbers in the character's record and whether the sample is loaded. usage: vehicle_sfx.py AREA.."""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start(); B = 0x08804000
OFF = dict(a.split('=') for a in sys.argv[1].split(','))
def name(x):
    q = f.read_u32(B + 0x31b2c0 + 0x40 * x); return f.read(q, 30).split(bytes(1))[0].decode('latin1') if 0x08800000 < q < 0x0c000000 else hex(q)
try:
    for a in [int(x) for x in sys.argv[2:]]:
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(5); print('AREA', a, 'now', lt.area(f))
        mask = f.read(B + 0x2c12bc, 0x76); h = struct.unpack('<930h', f.read(f.read_u32(B + 0x25d3a4), 1860)); seen = set()
        base = f.read_u32(B + 0x25c558); tab = f.read_u32(f.read_u32(B + 0x25bec8) + 0x20)
        for i in range(8):
            c = f.read_u32(B + 0x2498dc + 4 * i)
            if c: seen.add(struct.unpack('<h', f.read(c + 0xf22, 2))[0])
        for n in sorted(seen | {int(x) for x in os.environ.get('IDS', '').split(',') if x}):
            p = f.read_u32(tab + 0x48 * n + 0x20); r = {}
            for k, o in OFF.items():
                x = struct.unpack('<h', f.read(p + int(o, 16), 2))[0]
                if x < 0: r[k] = None; continue
                q = f.read_u32(B + 0x31b2c0 + 0x40 * x + 4) & 0x7fff
                r[k] = (name(x), 'loaded' if q < 930 and mask[q >> 3] >> (q & 7) & 1 and h[q] != -1 else 'SILENT')
            print('  character', n, r)
finally: __import__('killmine').killmine()

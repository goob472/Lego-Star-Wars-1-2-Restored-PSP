"""names_loaded.py AREA:Name,Name AREA:Name.. : are these samples loaded in the area"""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start(); B = 0x08804000; bad = 0
try:
    ids = None
    for arg in sys.argv[1:]:
        a, ns = arg.split(':'); a = int(a); f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(4)
        if ids is None:
            t = f.read(B + 0x31b2c0, 0x40 * 1000); ids = {}
            for i in range(1000):
                q = struct.unpack_from('<I', t, 0x40 * i)[0]
                if 0x08800000 < q < 0x0c000000: ids.setdefault(f.read(q, 40).split(bytes(1))[0].decode('latin1').lower(), struct.unpack_from('<I', t, 0x40 * i + 4)[0] & 0x7fff)
            print(len(ids), 'sounds known')
        mask = f.read(B + 0x2c12bc, 0x76); h = struct.unpack('<930h', f.read(f.read_u32(B + 0x25d3a4), 1860))
        r = {}
        for n in ns.split(','):
            q = ids.get(n.lower()); r[n] = 'UNKNOWN' if q is None else 'loaded' if q < 930 and mask[q >> 3] >> (q & 7) & 1 and h[q] != -1 else 'SILENT'; bad += r[n] != 'loaded'
        print('AREA', a, 'now', lt.area(f), r)
    print('RESULT', 'PASS' if not bad else 'FAIL')
finally: __import__('killmine').killmine()

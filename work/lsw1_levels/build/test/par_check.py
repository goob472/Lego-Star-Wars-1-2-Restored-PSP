"""Flying debris (.par) and haze in the running game: every area that has one of them."""
import os, sys, struct, time, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start(); B = 0x08804000
try:
    for a in [int(x) for x in sys.argv[1:]]:
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 90 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(2); p = f.read_u32(lt.CUR_AREA)
        ty = f.read(B + 0x342988, 0xdc * 0x40)
        names = [(ty[i * 0xdc:i * 0xdc + 16].split(b'\0')[0].decode('latin1'), ty[i * 0xdc + 0x2a]) for i in range(64) if ty[i * 0xdc] and ty[i * 0xdc + 0x2b] == 1]
        print(a, 'now', lt.area(f), 'par', struct.unpack('<i', f.read(p + 0x898, 4))[0], 'slots', struct.unpack('<8i', f.read(B + 0x347168, 32)), 'types', names,
              'haze', [round(x, 1) for x in struct.unpack('<6f', f.read(B + 0x36ec88, 24))], flush=True)
finally: __import__('killmine').killmine()

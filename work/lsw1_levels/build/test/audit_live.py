"""Audit: True Jedi targets per level, droid door flags, obstacle sounds, in the running game"""
import os, sys, struct, time, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
lt = C.lt; f = C.start(); S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
T = S['lsw1_level_table']; s = lambda a, n=24: f.read(a, n).split(b'\0')[0].decode('latin1') if 0x08800000 < a < 0x0c000000 else hex(a)
try:
    for l in list(range(0, 4)) + list(range(28, 51)):
        r = struct.unpack('<28I', f.read(T + 0x70 * l, 0x70)); print('level', l, s(r[0]), '|', s(r[1]), 'story', r[12], 'free', r[13])
    for a in (199, 245):
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(3); ar = f.read_u32(lt.CUR_AREA); n = f.read_u32(ar + 0x1cc); p = f.read_u32(ar + 0x250); print('area', a, 'obstacles', n)
        for i in range(min(n, 60)):
            o = f.read_u32(p + 4 * i); d = f.read(o, 0xb0); print('  ', d[:16].split(b'\0')[0].decode('latin1'), d[0x18:0x60].hex())
finally: __import__('killmine').killmine()

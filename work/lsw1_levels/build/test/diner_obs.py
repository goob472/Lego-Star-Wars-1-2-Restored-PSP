"""Diner: list the obstacles (doors) with their state and lock bits."""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
lt = C.lt; f = C.start(); S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def s(a):
    return f.read(a, 24).split(b'\0')[0].decode('latin-1') if 0x08800000 <= a < 0x0c000000 else hex(a)
try:
    f.press('start'); f.wait_frames(50)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); t0 = time.time()
    while time.time() - t0 < 60 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(2); a = f.read_u32(lt.CUR_AREA)
    import struct
    n = f.read_u32(a + 0x1cc); l = f.read_u32(a + 0x250); print('count', n)
    for i in range(n):
        o = f.read_u32(l + 4 * i); print(i, hex(o), s(o), 'state', f.read_u32(o + 0x24), 'flags', hex(f.read(o + 0x8b, 1)[0]), hex(f.read_u32(o + 0x88)))
finally: __import__('killmine').killmine()

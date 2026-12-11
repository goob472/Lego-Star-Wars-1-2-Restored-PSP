"""Icon table entries of LSW2's custom characters 162 / 163 in the Cantina, a LSW2 level and the Diner"""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
lt = C.lt; f = C.start(); S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def show(tag):
    a = f.read_u32(lt.CUR_AREA); t = f.read_u32(a + 0x1148); ents = f.read_u32(f.read_u32(0x25bec8) + 0x20); print(tag, 'area', lt.area(f), 'table', hex(t))
    for c in (18, 162, 163, 164):
        ic = f.read_u32(ents + c * 0x48 + 0x3c) >> 16; e = struct.unpack('<4I', f.read(t + 16 * ic, 16)) if t and ic < 0x400 else None
        print('  char', c, C.cstr(f, f.read_u32(ents + c * 0x48 + 0xc), 24), 'icon', hex(ic), [hex(x) for x in e] if e else None, 'raw', f.read(ents + c * 0x48 + 0x38, 12).hex())
try:
    time.sleep(4); show('Cantina')
    f.press('start'); f.wait_frames(50)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); t0 = time.time()
    while time.time() - t0 < 60 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(2); show('Diner')
finally: __import__('killmine').killmine()

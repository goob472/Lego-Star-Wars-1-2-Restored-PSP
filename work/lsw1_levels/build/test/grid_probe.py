import os, sys, time, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f = C.start()
s = lambda a: f.read(a, 24).split(b'\0')[0].decode('latin-1') if 0x08800000 < a < 0x0c000000 else '-'
try:
    def look(tag):
        ents = f.read_u32(f.read_u32(0x25bec8) + 0x20); a = f.read_u32(lt.CUR_AREA); t = f.read_u32(a + 0x1148); print(tag, 'area', lt.area(f), 'scene 154', hex(f.read_u32(a + 0x154)))
        for c in (162, 163, 18, 0, 304):
            e = ents + c * 0x48; ic = f.read_u32(e + 0x3c) >> 16; ie = struct.unpack('<4I', f.read(t + 16 * ic, 16)); print('  ', c, s(f.read_u32(e + 0xc)), hex(ic), [hex(x) for x in ie], 'char scene', hex(f.read_u32(S['lsw1_chars_models'] + 4 * c)))
    look('cantina'); f.press('start'); f.wait_frames(50)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); t0 = time.time()
    while time.time() - t0 < 90 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(3); look('diner')
finally: __import__('killmine').killmine()

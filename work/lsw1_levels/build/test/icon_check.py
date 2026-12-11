"""Which characters of Dexter's list have no HUD icon model loaded in the Diner."""
import os, sys, time, struct, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
try:
    f.press('start'); f.wait_frames(50); idx = f.read_u32(S['lsw1_pd_index'])
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(30); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(3); B = 0x08804000; a = f.read_u32(lt.CUR_AREA); ic = f.read_u32(a + 0x1148)
    nm = {r['char_id']: r['name'] for r in json.load(open(os.path.join(HERE, '..', 'chars_lsw1.json')))['lsw1_roster']}
    st = lambda p: f.read(p, 24).split(b'\0')[0].decode('latin1') if p else None
    for k in range(f.read_u32(0x25e28c) or 31):
        i = struct.unpack('<H', f.read(S['lsw1_shop_grid'] + 16 * k, 2))[0]; e = f.read_u32(S['lsw1_chars_table'] + i * 0x48 + 0x3c); x = e >> 16
        if x == 0xffff: print(i, nm.get(i), 'NO ICON'); continue
        t = [f.read_u32s([S['lsw1_icon_table'] + 8 * (x + d), S['lsw1_icon_table'] + 8 * (x + d) + 4]) for d in (0, 1)]
        h = [f.read(ic + 16 * (x + d), 16).hex() for d in (0, 1)]
        ld = [h[d][28:30] != '00' for d in (0, 1)]
        print(i, nm.get(i), x, [(q[0], st(q[1])) for q in t], 'loaded', ld)
finally: __import__('killmine').killmine()

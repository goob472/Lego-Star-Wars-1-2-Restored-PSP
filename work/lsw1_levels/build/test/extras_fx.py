"""LSW1's ten extras: pause page through real presses, weapon models, silhouettes. env SHOTDIR, AREAS"""
import os, sys, time, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.'); R = {}
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
shot = lambda n: wincap.grab(os.path.join(D, n + '.png'), 0.6)
NAMES = 'invincible silhouettes purple moustaches detector cups brushes big classic silly'.split()
ROW2 = {0: 10, 2: 8, 3: 2, 4: 16}; ICON0 = 0x220 + 12
bits = lambda: f.read_u32(S['lsw1_extras_bits'])
def flag2(i): a = 0x24a984 + ROW2[i] * 0x14 + 2; return f.read_u32(a & ~3) >> 8 * (a & 3) & 0xff
on = lambda i: bool(flag2(i)) if i in ROW2 else bool(bits() >> i & 1)
def menu(o, n=4):
    a = 0x34aac0 + f.menu_depth() * 0xe4 + o; v = f.read_u32(a & ~3)
    return v >> 8 * (a & 3) & 0xffff if n == 2 else v
def press(b, n=20): f.press(b, 4); f.wait_frames(n)
def open_page():
    press('start', 50); press('down', 15); press('down', 15); press('cross', 40); print('menu type', menu(0x14, 2), 'depth', f.menu_depth()); return f.menu_depth() == 2
def close_page():
    for _ in range(5):
        if not f.menu_depth(): break
        press('circle' if f.menu_depth() > 1 else 'start', 30)
    f.wait_frames(30)
def goto(i):
    for _ in range(60):
        c = menu(0x34)
        if c == i: return True
        press('down' if c < i else 'up', 12)
    return False
first = True
for a in os.environ.get('AREAS', 'negotiations_a').split(','):
    aid = int(a) if a.isdigit() else C.AREA[a]['id']; f = C.start()
    try:
        f.write_u32(S['lsw1_save_shop'] + 4, 0x3ff << 16)
        f.write_u32(lt.NEXT_LEVEL, aid); ok = lt.wait_area(f, aid, 200, presses_max=0); time.sleep(6)
        ic = f.read_u32(f.read_u32(lt.CUR_AREA) + 0x1148); rec = [struct.unpack('<4I', f.read(ic + (ICON0 + k) * 16, 16)) for k in range(5)]
        print(a, 'reached', ok, 'scene', hex(f.read_u32(S['lsw1_chars_models'] + 4 * 255)), 'models', [hex(r[2]) for r in rec], 'free', f.read_u32(0x25c420), flush=True)
        R[a + ' models loaded'] = all(r[2] for r in rec)
        R[a + ' page opens'] = open_page(); shot('x_%s_page' % a)
        if first and 'NOPAGE' not in os.environ:
            print('rows', menu(0x10, 2), menu(0x12, 2), menu(0x90), 'cur', menu(0x34))
            for i in range(10):
                goto(i); b4 = on(i); press('cross'); R['toggle ' + NAMES[i]] = on(i) != b4
                print(NAMES[i], b4, '->', on(i), hex(bits()), flush=True)
            R['one blaster'] = bits() >> 7 & 7 == 4; shot('x_%s_allon' % a)
            for i in range(10):
                if on(i): goto(i); press('cross')
            R['all off'] = not any(on(i) for i in range(10))
            f.write_u32(S['lsw1_save_shop'] + 4, 0x3f7 << 16); goto(3); press('cross'); R['not owned stays off'] = not on(3); f.write_u32(S['lsw1_save_shop'] + 4, 0x3ff << 16)
            # an LSW2 row below ours: row 11 of the page = LSW2 row (1+24)%25 = 0
            o2 = f.read_u32(0x36ec40); f.write_u32(0x36ec40, o2 | 1); goto(11); v = f.read_u32(0x24a984) >> 16 & 0xff; press('cross'); w = f.read_u32(0x24a984) >> 16 & 0xff
            R['LSW2 row toggles'] = v != w; shot('x_%s_lsw2row' % a); press('cross'); f.write_u32(0x36ec40, o2)
        close_page(); shot('x_%s_none' % a)
        for i in (1, 5, 6, 7, 8, 9):
            if a in os.environ.get('SABRE', 'negotiations_a') and i > 6: continue
            f.write_u32(S['lsw1_extras_bits'], 1 << i); f.wait_frames(6); f.press('square', 4); f.wait_frames(8); shot('x_%s_%s' % (a, NAMES[i])); f.wait_frames(40); shot('x_%s_%s_2' % (a, NAMES[i]))
        f.write_u32(S['lsw1_extras_bits'], 0); R[a + ' alive'] = f.player() > 0x08800000
    finally: __import__('killmine').killmine(); time.sleep(2)
    first = False
for k, v in R.items(): print(k, 'OK' if v else 'BAD')
print('RESULT', 'PASS' if all(R.values()) else 'FAIL')

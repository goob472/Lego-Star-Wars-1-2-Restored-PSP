"""Extras, part 2: gun models on a stormtrooper, shared extras across LSW1 <-> LSW2 areas, models in the Diner, new-game reset. env SHOTDIR"""
import os, sys, time, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.'); R = {}
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
shot = lambda n: wincap.grab(os.path.join(D, n + '.png'), 0.6)
f = C.start(); bits = lambda: f.read_u32(S['lsw1_extras_bits'])
INV = 0x24aa4c     # row 10: u16 text, u8 on at +2
def inv(v=None):
    w = f.read_u32(INV)
    if v is not None: f.write_u32(INV, w & ~0xff0000 | v << 16)
    return f.read_u32(INV) >> 16 & 0xff
def enter_diner():
    f.press('start'); f.wait_frames(50)
    n = f.read_u32(S['lsw1_pd_index']); print('pause index', hex(n), 'depth', f.menu_depth(), flush=True); shot('g_pause')
    for _ in range(min(n, 8)): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(30); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(4); return lt.area(f) == 59
def models(): ic = f.read_u32(f.read_u32(lt.CUR_AREA) + 0x1148); return all(f.read_u32(ic + (0x22c + k) * 16 + 8) for k in range(5))
try:
    assert INV == 0x24a984 + 200
    R['cantina: no weapon scene'] = f.read_u32(S['lsw1_chars_models'] + 1020) == 0
    f.write_u32(S['lsw1_save_shop'] + 4, 0x3ff << 16); f.write_u32(S['lsw1_extras_bits'], 1 << 0)
    a = C.AREA['rescue_a']['id']; f.write_u32(lt.NEXT_LEVEL, a); lt.wait_area(f, a, 200, presses_max=0); time.sleep(6)
    R['invincible comes on in LSW1'] = inv() == 1
    p0 = f.player(); f.press('triangle', 4); f.wait_frames(40); print('player', hex(p0), hex(f.player()), hex(f.read_u32(f.player() + 0xf20)))
    for n, b in (('plain', 0), ('cups', 32), ('big', 128), ('classic', 256), ('silly', 512)):
        f.write_u32(S['lsw1_extras_bits'], b); f.wait_frames(6); f.press('square', 4); f.wait_frames(10); shot('g_' + n); f.wait_frames(50)
    f.write_u32(S['lsw1_extras_bits'], 1 << 7); f.write_u32(lt.NEXT_LEVEL, 2); print('lsw2 area', lt.wait_area(f, 2, 200, presses_max=0), lt.area(f), flush=True); time.sleep(5)
    print('cantina', inv(), hex(bits()), flush=True); R['off in LSW2, remembered'] = inv() == 0 and bits() == 0x81
    R['cantina again: scene freed'] = f.read_u32(S['lsw1_chars_models'] + 1020) == 0; shot('g_cantina')
    R['diner reached'] = enter_diner(); print('diner', inv(), hex(bits()), models()); R['diner: on again'] = inv() == 1; R['diner: models'] = models(); shot('g_diner')
    print('free KB', (f.read_u32(0x25c0a8) - f.read_u32(0x25c0a4)) // 1024)
finally: __import__('killmine').killmine(); time.sleep(2)
for k, v in R.items(): print(k, 'OK' if v else 'BAD')
print('RESULT', 'PASS' if all(R.values()) else 'FAIL')

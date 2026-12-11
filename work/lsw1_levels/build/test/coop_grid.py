"""Co-op: Dexter's Diner with the crowd, shop data, door info and kit viewer. Guest starts with an empty shop / no LSW1 unlocks: the host's count.
usage: coop_diner.py OUT (both clients launched by coop.py launch)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "coop_checks.py"), encoding="utf-8").read()
setup, rest = src.split("def lobby(f):", 1); join = rest.split("# ---- A: bounty table", 1)[0]
exec(compile(setup, "setup", "exec"))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
SHOP, UNL = S['lsw1_save_shop'], S['lsw1_save_unl']
REC = lambda l: S['lsw1_save_levels'] + 12 * (l - 32) if l >= 32 else 0x36ea20 + 12 * l
LV = [32, 33, 34, 35, 36, 50, 37, 38, 39, 40, 51, 41, 42, 43, 44, 45, 52]
for k, f in enumerate(ps):
    f.write(SHOP, struct.pack('<2I', *((5, 0x10081) if k == 0 else (0, 0)))); f.write(UNL, (b'\xff' if k == 0 else b'\0') * 32)
    for i, l in enumerate(LV): f.write(REC(l), bytes([1, 1, i < 5, 0, 0, 7]) if k == 0 else bytes(6))
exec(compile("def lobby(f):" + join, "join", "exec"))
def same(a, n): x = [bytes(f.read(a, n)) for f in ps]; return x[0] == x[1], x[0][:16].hex(), x[1][:16].hex()
log('shop', same(SHOP, 8), 'unlocks', same(UNL, 32)); R['shop_host'] = all(f.read_u32(SHOP) == 5 and f.read_u32(SHOP + 4) == 0x10081 for f in ps)
R['unl_host'] = all(f.read(UNL, 16) == b'\xff' * 16 for f in ps); R['levels_same'] = same(S['lsw1_save_levels'], 12 * 14)[0]
def warp():
    for f in ps: f.write_u32(NEXT, 59)
def people(f):
    b = f.read_u32(0x25c558); n = f.read_u32(0x25de9c); return [(f.read_u32(b + i * 0xf68 + 0xf20) >> 16,) + tuple(round(f.read_f32(b + i * 0xf68 + o), 2) for o in (0x6c, 0x74)) for i in range(n) if f.read_u32(b + i * 0xf68 + 0x20c) & 1]
def compare(tag):
    z = []; ok = synced(lambda: z.extend([people(p1), people(p2)]), tag); R['same_' + tag] = bool(ok and z[0] == z[1]); log(tag, len(z[0]) if z else None, 'people; first', z[0][:4] if z else None)
    if z and z[0] != z[1]: log('  differ', [(a, b) for a, b in zip(*z) if a != b][:5])
def tele(pa, pb):
    for f in ps:
        b = f.read_u32(0x25c558)
        for i, q in enumerate((pa, pb)):
            c = b + i * 0xf68; blk = bytearray(f.read(c + 0x6c, 0x48))
            for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c:off - 0x6c + 12] = struct.pack("<3f", *q)
            f.write(c + 0x6c, bytes(blk))
def objs(f):
    sc = f.read_u32(f.read_u32(CUR_AREA) + 0x144); ds = f.read_u32(sc + 0x1b8); n = f.read_u32(ds + 0x6c); t = f.read_u32(ds + 0x70); o = {}
    for i in range(n):
        e = t + i * 0xd0; o[f.read(f.read_u32(e + 0xb4), 40).split(b'\0')[0].decode('latin1').lower()] = e
    return o
try:
    time.sleep(4)
    for _ in range(5):
        p1.press('start')
        if until(lambda: all(f.menu_depth() > 0 for f in ps), 5, 'paused'): break
    R['paused'] = p1.menu_depth() > 0; assert R['paused'], 'no pause menu'; time.sleep(1); idx = p1.read_u32(S['lsw1_pd_index']); log('Diner entry', [f.read_u32(S['lsw1_pd_index']) for f in ps])
    for _ in range(min(idx, 9)): p1.press('down'); p1.wait_frames(18)
    log('selected', [f.read_u32(0x25de90) for f in ps]) if 0 else None; shot('pause'); p1.press('cross'); R['arrive'] = until(lambda: all(area(f) == 59 and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 for f in ps), 120, 'both in the Diner')
    assert R['arrive'], 'not in the Diner'
    time.sleep(12)
    def grid(f):
        p = f.read_u32(0x24a48c); n = f.read_u32(0x24a490) >> 16; raw = f.read(p, 16 * n); ids = [struct.unpack_from('<h', raw, 16 * i)[0] for i in range(n)]
        w = struct.unpack('<2h', f.read(0x3839f8, 4)); return dict(page=f.read_u32(S['lsw1_grid_page']), n=n, state=f.read_u32(0x25d788), who=w, cur=struct.unpack('<2i', f.read(0x2c0e48, 8)), conf=struct.unpack('<2i', f.read(0x2c0e50, 8)), act=f.read(0x3839fc, 2).hex(), on=[ids[0], ids[-1]])
    def check(tag, page, **w):
        time.sleep(1.2); g = [grid(f) for f in ps]; ok = g[0] == g[1] and g[0]['page'] == page; R[tag] = ok; log(tag, 'OK' if ok else 'WRONG', g[0], '' if g[0] == g[1] else g[1]); return g[0]
    P = [57.03, .05, 53.78]; R['tele'] = synced(lambda: tele((P[0], P[1], P[2]), (P[0] + .25, P[1], P[2])), 'door'); time.sleep(3)
    for f in ps: f.stick(0, 1)
    until(lambda: all(f.menu_depth() > 0 for f in ps), 12, 'door menu on both')
    for f in ps: f.stick(0, 0)
    time.sleep(1); p1.press('down'); time.sleep(.6); p1.press('cross'); R['open'] = until(lambda: all(f.read_u32(0x25d788) == 1 for f in ps), 15, 'grid on both'); g = check('opened', 1)
    R['two_players'] = g['act'] == '0101'
    p2.press('rtrigger'); check('guest R', 0); p1.press('ltrigger'); check('host L', 1)
    p2.press('right'); time.sleep(.5); g = check('guest moved', 1); p2.press('rtrigger'); check('guest R 2', 0); p2.press('ltrigger'); g2 = check('guest L 2', 1); R['guest_cursor_back'] = g2['who'][1] == g['who'][1]
    p1.press('cross'); g = check('host confirmed', 1); R['host_confirmed'] = g['conf'][0] == 1
    p1.press('rtrigger'); check('host R does nothing', 1); p2.press('rtrigger'); g2 = check('guest R, host keeps', 0); R['host_kept'] = g2['who'][0] == g['who'][0]; shot('grid')
    p1.press('circle'); g2 = check('host takes it back', 0); R['host_on_page'] = g2['conf'][0] == 0 and g2['who'][0] < 242
    p1.press('cross'); time.sleep(.8); p2.press('cross'); time.sleep(.8); g = check('both confirmed', 0); p1.press('cross'); time.sleep(.6); p2.press('cross')
    R['level'] = until(lambda: all(area(f) not in (59, -1) and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 for f in ps), 130, 'level on both'); time.sleep(8)
    z = [[struct.unpack('<h', f.read(f.read_u32(0x2498dc + 4 * i) + 0xf22, 2))[0] for i in range(2)] for f in ps]; R['picks'] = z[0] == z[1] == list(g['who']); log('party', z, 'area', [area(f) for f in ps]); R['healthy'] = healthy()
except Exception as e:
    import traceback; traceback.print_exc(); R['exc'] = False
log('RESULT', 'PASS' if all(v for k, v in R.items() if k != 'unlock_data_equal') else 'FAIL', R)

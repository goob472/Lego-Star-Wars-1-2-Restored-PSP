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
    p1.press('start'); until(lambda: all(f.menu_depth() > 0 for f in ps), 10, 'paused'); time.sleep(1); idx = p1.read_u32(S['lsw1_pd_index']); log('Diner entry', [f.read_u32(S['lsw1_pd_index']) for f in ps])
    for _ in range(min(idx, 9)): p1.press('down'); p1.wait_frames(18)
    log('selected', [f.read_u32(0x25de90) for f in ps]) if 0 else None; shot('pause'); p1.press('cross'); R['arrive'] = until(lambda: all(area(f) == 59 and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 for f in ps), 120, 'both in the Diner')
    time.sleep(12); compare('t10'); shot('diner'); time.sleep(30); compare('t40'); R['healthy_crowd'] = healthy(); R['guests'] = all(f.read_u32(S['lsw1_crowd_loaded']) > 3 for f in ps); log('guests', [f.read_u32(S['lsw1_crowd_loaded']) for f in ps], net())
    o = objs(p1); k = [n for n in o if n.startswith('control')]; e = next(o[n] for n in k if '1_1' in n or '1_01' in n); p = tuple(p1.read_f32(e + 0x70 + 4 * j) for j in range(3)); log('panel', p, k[:3])
    R['tele_panel'] = synced(lambda: tele((p[0], p[1] + .05, p[2]), (p[0] + 1.2, p[1] + .05, p[2])), 'panel')
    R['viewer_both'] = until(lambda: all(f.menu_depth() > 0 for f in ps), 12, 'viewer on both'); time.sleep(1.5); shot('viewer'); log(net())
    p1.press('circle'); R['viewer_closed'] = until(lambda: all(f.menu_depth() == 0 for f in ps), 10, 'viewer closed'); compare('after_viewer')
    R['shop_both'] = False
    for k, (x, z) in enumerate(((-7.8, .6), (-7.2, .6), (-8.4, .6), (-7.8, .2), (-7.8, 1.1))):
        R['tele_shop'] = synced(lambda: tele((x, .05, z), (-9.6, .05, -.8)), 'shop %d' % k)
        tr = []
        for _ in range(12):
            tr.append(people(p1)[0][1:]); time.sleep(.25)
            if all(f.menu_depth() > 0 for f in ps): break
        log('try', k, 'host', tr, 'people', people(p1)[2:])
        if until(lambda: all(f.menu_depth() > 0 for f in ps), 3, 'shop on both'): R['shop_both'] = True; break
    time.sleep(2); shot('shop'); log(net())
    for f in ps[:1]: f.press('circle')
    until(lambda: all(f.menu_depth() == 0 for f in ps), 10, 'shop closed'); time.sleep(3); compare('after_shop'); R['shop_data_same'] = same(SHOP, 8)[0]; R['healthy'] = healthy()
except Exception as e:
    import traceback; traceback.print_exc(); R['exc'] = False
log('RESULT', 'PASS' if all(v for k, v in R.items() if k != 'unlock_data_equal') else 'FAIL', R)

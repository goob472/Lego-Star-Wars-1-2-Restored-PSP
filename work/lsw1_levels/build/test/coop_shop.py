"""Where do the worlds part around the shop? argv OUT diner|cantina. Co-op: Dexter's Diner with the crowd, shop data, door info and kit viewer. Guest starts with an empty shop / no LSW1 unlocks: the host's count.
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
WHERE = sys.argv[2]; v3 = lambda f, a: struct.unpack('<3f', f.read(a, 12)); NOTE = len(sys.argv) > 3
MENU = lambda f: struct.unpack('<h', f.read(0x34aac0 + f.read_u32(0x25b988) * 0xe4 + 0x14, 2))[0]
def step(tag):
    z = []; ok = synced(lambda: z.extend([(people(f), f.menu_depth(), hex(f.read_u32(0x382178)), hex(f.read_u32(0x25de28)), [f.read_u32(0x2430b8 + 28 * MENU(f)) if MENU(f) >= 0 else None]) for f in ps]), tag)
    log(tag, 'SAME' if ok and z[0] == z[1] else 'DIFFERENT', [x[1:] for x in z], [(a, b) for a, b in zip(z[0][0], z[1][0]) if a != b][:3] if z else None); return bool(ok and z[0][0] == z[1][0])
def wait_shop(n=12):
    return until(lambda: all(f.menu_depth() > 0 for f in ps), n, 'shop on both')
try:
    if WHERE == 'diner':
        p1.press('start'); until(lambda: all(f.menu_depth() > 0 for f in ps), 10, 'paused'); time.sleep(1); idx = p1.read_u32(S['lsw1_pd_index'])
        for _ in range(min(idx, 9)): p1.press('down'); p1.wait_frames(18)
        p1.press('cross'); until(lambda: all(area(f) == 59 and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 for f in ps), 120, 'both in the Diner'); time.sleep(10)
        synced(lambda: tele((-7.8, .05, .6), (-9.6, .05, -.8)), 'shop'); wait_shop()
    else:
        c, t = v3(p1, p1.read_u32(0x25df78)), v3(p1, p1.read_u32(0x25df7c)); dx, dz = t[0] - c[0], t[2] - c[2]; hit = 0
        for k in (0, .25, .5, -.25, -.5, .75, 1.0, -1.0):
            for q in (0, .4, -.4, .8, -.8):
                x, z = c[0] + dx * k - dz * q, c[2] + dz * k + dx * q; synced(lambda: tele((x, c[1] - .4, z), (-.05, 0, 1.75)), 'try'); time.sleep(.7)
                if p1.read(p1.player() + 0x295, 1)[0] == 0xe or p1.menu_depth(): hit = 1; log('counter', x, z); break
            if hit: break
        wait_shop()
    step('open+0'); time.sleep(3); step('open+3'); time.sleep(5); R['open'] = step('open+8'); shot(WHERE + '_open')
    if NOTE:                                             # change the save as a purchase does, so that leaving saves
        synced(lambda: [f.write_u32(0x36e880 + 0x3f8, f.read_u32(0x36e880 + 0x3f8) ^ 1) for f in ps], 'changed')
    p1.press('circle'); time.sleep(.4); step('close+0')
    for k in range(6): time.sleep(2); last = step('close+%d' % (2 * k + 2))
    R['closed'] = last; shot(WHERE + '_closed'); log(net())
    for k in range(3):
        if any(f.menu_depth() for f in ps): p1.press('cross'); time.sleep(3); step('cross %d' % k)
    time.sleep(6); R['end'] = step('end'); R['healthy'] = healthy(); log(net()); shot(WHERE + '_end')
except Exception as e:
    import traceback; traceback.print_exc(); R['exc'] = False
log('RESULT', R)

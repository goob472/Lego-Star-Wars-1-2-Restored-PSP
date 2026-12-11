# ---- B / C: the real door route with networked stick input; characters are only placed while paused
# (appended to coop_checks.py by exec: uses its ps, p1, p2, R, log, until, paused, healthy, poss, net, area, shot, NEXT)
import math
ROOT_ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT_, 'LSW1-PSP', 'tools')); sys.path.insert(0, os.path.join(ROOT_, 'tools', 'harness'))
import splines
from ttdat import TTDat
DAT = TTDat(os.path.join(os.environ['COOP_GAME'], 'PSP_GAME', 'USRDIR', 'pspdat.dat'))


def door(psc, name):
    for n, fl, pts in splines.splines(DAT.read(psc)):
        if n.lower() == name.lower(): return pts
    raise KeyError(name)


def cpos(f, i):
    b = f.read_u32(0x25c558); return tuple(f.read_f32(b + i * 0xf68 + o) for o in (0x6c, 0x70, 0x74))


def place(pa, pb):
    def w():
        for f in ps:
            b = f.read_u32(0x25c558)
            for i, q in enumerate((pa, pb)):
                c = b + i * 0xf68; blk = bytearray(f.read(c + 0x6c, 0x48))
                for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c:off - 0x6c + 12] = struct.pack("<3f", *q)
                f.write(c + 0x6c, bytes(blk))
    paused(w, "place")


def sticks(x, y):
    for f in ps: f.stick(x, y)


def changed(a0): return any(area(f) != a0 or f.read_u32(NEXT) != 0xffffffff for f in ps)


def cross(psc, name, a0, done=None):
    """Walk both players through door `name` of the current area a0 (done(): alternative success test, e.g. a
    same-area door or a menu). Tries both sides of the trigger plane."""
    done = done or (lambda: changed(a0))
    pts = door(psc, name); cx = sum(q[0] for q in pts[:4]) / 4; cz = sum(q[2] for q in pts[:4]) / 4
    dx, dz = pts[4][0] - cx, pts[4][2] - cz; L = math.hypot(dx, dz) or 1.0; dx, dz = dx / L, dz / L
    y = pts[4][1] + 0.08
    for side in (1, -1):                       # start on the side of the extra points first, walk through the plane
        sx, sz = cx + dx * 0.7 * side, cz + dz * 0.7 * side
        place((sx, y, sz), (sx + dx * 0.45 * side, y, sz + dz * 0.45 * side)); time.sleep(0.8)
        want = (-dx * side, -dz * side); best = None
        for vx, vy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p0 = cpos(p1, 0); sticks(vx, vy); time.sleep(0.22); sticks(0, 0); time.sleep(0.15); q = cpos(p1, 0)
            d = (q[0] - p0[0]) * want[0] + (q[2] - p0[2]) * want[1]
            if best is None or d > best[0]: best = (d, vx, vy)
            if done(): break
        if not done():
            sticks(best[1], best[2]); t = time.time()
            while time.time() - t < 5 and not done(): time.sleep(0.1)
            sticks(0, 0)
        if done():
            log("door %s fired (side %d, stick %s) next %s" % (name, side, best[1:] if best else None, [hex(f.read_u32(NEXT)) for f in ps])); return True
        log("door %s: no trigger from side %d, pos %s" % (name, side, tuple(round(v, 2) for v in cpos(p1, 0))))
    return False


def arrive(aid, tag, secs=150, settle=6):
    ok = until(lambda: all(area(f) == aid and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000 for f in ps), secs, "both in area %d" % aid)
    time.sleep(settle); a, b = poss(p1), poss(p2); h = healthy()
    log(tag, "arrived", ok, "healthy", h, "pos match", a == b, net()); return bool(ok and h), a == b


ME = 'levels/episode_iv/moseisley/'
ok = True
try:
    ok = cross('levels/map/map/map.psc', 'door_bridge', 176) and arrive(20, 'mos_eisley_a')[0]
    shot("B0_mos_eisley_a")
    if ok:                                     # A -> D as the single-player route test does (the game's next-area global), on both consoles
        def w():
            for f in ps: f.write_u32(NEXT, 23)
        synced(w, 'next area 23')
        ok = arrive(23, 'mos_eisley_d', settle=8)[0]
    if ok:                                     # area D: the door inside the Falcon leads to the Diner (area 59)
        ok = cross('levels/episode_iv/moseisley_fr/moseisley_d/moseisley_d.psc', 'door_finish_in', 23)
        if ok: R['diner'], R['diner_pos_match'] = arrive(59, 'B_diner', settle=12)
    shot("B_diner")
    if R.get('diner'):
        E = 'levels/episode_iv/ending/episode4ending_a/episode4ending_a.psc'
        cross(E, 'door_to_E1_01', 59, done=lambda: changed(59) or any(f.menu_depth() > 0 for f in ps))
        time.sleep(2); log("after level door", net()); shot("C0_level_door")
        t = time.time()
        while time.time() - t < 170 and not all(area(f) == 199 and f.read_u32(NEXT) == 0xffffffff for f in ps):
            if any(f.menu_depth() > 0 for f in ps): p1.press("cross"); time.sleep(1.5)
            elif all(area(f) in (197, 198) for f in ps): p1.press("start"); time.sleep(2.0)
            time.sleep(0.5)
        R['negotiations_a'], R['negotiations_a_pos_match'] = arrive(199, 'C_negotiations_a', secs=30, settle=20)
    shot("C_negotiations_a")
except Exception as e:
    import traceback
    log("EXC", str(e)[:200]); traceback.print_exc(); shot("X_exception")
log("RESULT", R)

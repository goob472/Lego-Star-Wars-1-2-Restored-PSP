"""Issue #174: the right stick (PS Vita, PPSSPP "Extended PSP" controls) moves the camera a little, as in LSW2 on the PS2.
PASS/FAIL from memory.

In one area, player 1 standing still:
1. stick in the middle: the camera's stick angles (camera +0x204..+0x218) are under 0.1 degree;
2. full right / left / up / down: the pad has the stick (+0x90 / +0x91), the camera turns to 15 degrees sideways or 10 up / down
   times the level's cam_look_rot_mul (PS2 0x259420), the drawn camera's direction with it (if the camera does
   not move by itself);
3. let go: it is back;
4. a little push (0.25, inside the PS2's dead zone of 42 of 128) does nothing;
5. a machine without a right stick (l1rs_off: the bytes read as 0, as on a PSP) does nothing.
A scene that holds the camera meanwhile is reported: the stick does nothing until it is over.
usage: python check_rstick_174.py [AREA id]      (default 176, the Cantina; 59 the Diner)"""
import os, sys, struct, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = int(sys.argv[1]) if len(sys.argv) > 1 else 176
CAM, MTX, PADS = 0x36ed00, 0x2dbda0, 0x36d080
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n))
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    if AREA != lt.area(f):
        lv = next((l for l in C.man['levels'] if AREA in l['areas']), None)
        for k in range(900):
            if k % 120 == 0:
                if lv: f.write_u32(G(S['from_diner']), lv['id'])
                f.write_u32(lt.NEXT_LEVEL, AREA)
            if lt.area(f) == AREA: break
            f.wait_frames(5)
    cam = G(CAM); still = 0; old = None                  # until the camera stands still
    for k in range(100):
        m = F(G(MTX), 16)
        good = lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000
        still = still + 1 if good and old and max(abs(a - b) for a, b in zip(m, old)) < 0.002 else 0; old = m
        if still >= 8: break
        if k % 8 == 7 and not good: f.press('start')
        f.wait_frames(20)
    MOVES = still < 8; print('camera', 'moves by itself: only the stick\'s angles are judged' if MOVES else 'stands still', '| after', k, flush=True)
    lev = U(U(G(0x262868 - 0x63c8)) + 0x12c); mul = F(lev + 0x6c, 2); lim = struct.unpack('<2i', f.read(G(0x25c218), 8))
    print('area', lt.area(f), 'cam_look_rot_mul x, y', [round(m, 3) for m in mul], 'degrees up/down, sideways', lim, flush=True)
    pad = U(G(PADS)); DEG = 360 / 65536

    def drawn():                                        # direction the drawn camera looks: yaw, pitch in degrees
        m = F(G(MTX), 16); return math.degrees(math.atan2(m[8], m[10])), math.degrees(math.asin(max(-1, min(1, m[9]))))

    off = [0]

    def push(x, y):
        """the stick held until the camera has turned to where it wants to be (at most a minute); a scene that holds the camera meanwhile is waited for"""
        f.call('input.analog.send', stick='right', x=float(x), y=float(y)); f.wait_frames(30); held = 0
        full = max(abs(x), abs(y)) == 1 and not off[0]
        for k in range(120):
            a = F(cam + 0x204, 6); t = [v * DEG for v in a[4:6]]
            if full != (max(map(abs, a[:2])) > 100): held += 1                      # the camera does not take what the pad has
            elif max(abs(p - q * DEG) for p, q in zip(t, a[:2])) < 0.03: break       # there: a scene can stop it half way
            f.wait_frames(30)
        if held > 2: print('   a scene held the camera for', held * 30, 'frames: the stick did nothing', flush=True)
        return dict(pad=tuple(f.read(pad + 0x90, 2)), want=[round(v, 2) for v in a[:2]], turn=[round(v, 2) for v in t],
                    drawn=[round(v, 2) for v in drawn()])
    diff = lambda a, b: (a - b + 180) % 360 - 180
    mid = push(0, 0)
    check('1. middle: nothing', max(map(abs, mid['turn'])) < 0.1 and mid['pad'] == (128, 128), **mid)   # 128 is 0.5 off the game's 127.5
    for name, x, y in (('right', 1, 0), ('left', -1, 0), ('up', 0, 1), ('down', 0, -1)):
        r = push(x, y); k = 0 if y else 1; full = lim[k] * mul[k]
        sign = x or -y                                      # right: +, up: - ; the drawn pitch counts the other way
        good = r['pad'] == (0x80 + (127 if x > 0 else -128 if x else 0), 0x80 + (127 if y < 0 else -128 if y else 0)) and abs(sign * r['turn'][k] - full) < 0.03 * full + 0.05 and abs(r['turn'][1 - k]) < 0.2 and full > 1
        a = mid; b = mid = push(0, 0); still = max(abs(diff(a['drawn'][i], b['drawn'][i])) for i in (0, 1)) < 0.3   # else it follows the player
        d = [diff(r['drawn'][i], b['drawn'][i]) for i in (0, 1)]
        check('2. %s: turns by %.1f%s' % (name, full, ', drawn too' if still and not MOVES else ''), good and (MOVES or not still or abs((x or y) * d[k ^ 1] - full) < 0.05 * full + 0.3), drawn_turned=[round(v, 2) for v in d], **r)
        check('3. let go: back', max(map(abs, b['turn'])) < 0.02 * full + 0.1, **b)
    r = push(0.25, 0)
    check('4. inside the dead zone: nothing', max(map(abs, r['turn'])) < 0.1 and r['pad'] == (128, 128), **r)
    push(0, 0)
    f.write(G(S['l1rs_off']), b'\x01'); off[0] = 1; r = push(1, 0)
    check('5. no right stick (a PSP): nothing', max(map(abs, r['turn'])) < 0.1 and r['pad'] == (128, 128), **r)
    print('PASS' if all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)

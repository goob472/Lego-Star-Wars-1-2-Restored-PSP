"""Issue #122: coming back to Factory_D does not play the bucket scene again. PASS/FAIL from memory.

Factory_D (area 256): targets target_a1 / target_a2 each start a gadget (pot_shot1 / pot_shot2, the bucket pot_a) with a
3.5 s camera (shot1_cam / shot2_cam). A played gadget is saved as played when the area is left and comes back at its end
without its camera, as in LSW1 (src/lsw1_obsfx.c, #122); one not played yet still plays. Factory_E (257) is next door.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_factory_bucket_122.py [control]
  control: the new save rule is switched off in memory; the test must then fail
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
D, E, CAM_END = 256, 257, 0x25df48          # CAM_END: length of the spline camera's shot, written by 0x10640c as it starts
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-58s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def area_in(a, warp=True):
    for k in range(1200):
        if warp and k % 240 == 0 and lt.area(f) != a: f.write_u32(lt.NEXT_LEVEL, a)
        if lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: return True
        f.wait_frames(4)
    return False


def gadget(i):
    """i = 1, 2: (obstacle, its target's Force record, time of pot_shot<i>, mode, state)"""
    o = U(U(U(0x25c4a0) + 0x250) + 4 * i); own = U(U(o + 0x20) + 0x14)
    return o, U(U(U(U(o + 0x1c) + 0x14) + 0x18) + 0x28), f.read_f32(U(own + 0xc) + 0x4c), f.read(o + 0x77, 1)[0], U(o + 0x24)


def hit(i):
    r = gadget(i)[1]; f.write(r + 0x20, struct.pack('<H', struct.unpack('<H', f.read(r + 0x20, 2))[0] | 0x100))


def camera(i, frames):
    """target i is hit: does a camera shot start within this many frames?"""
    f.write_u32(CAM_END, 0); hit(i)
    for k in range(frames // 10):
        f.wait_frames(10)
        if U(CAM_END): return True
    return False


def round_trip():
    blk = U(U(0x25c4a0) + 0x138); area_in(E); bits = U(blk + 0x40); f.write_u32(CAM_END, 0); f.wait_frames(20)
    e_cam = U(CAM_END) != 0; ok = area_in(D)
    shot = U(CAM_END) != 0
    for k in range(12):
        f.wait_frames(10); shot = shot or U(CAM_END) != 0
    return ok, bits, e_cam, shot


try:
    if 'control' in sys.argv: a = G(S['lsw1_obs_saved_post']); f.write_u32(a, 0x03e00008); f.write_u32(a + 4, 0)     # jr ra
    lv = next(l for l in C.man['levels'] if D in l['areas'])
    f.write_u32(G(S['from_diner']), lv['id'])
    check('Factory_D entered', area_in(D), area=lt.area(f)); f.wait_frames(30)
    check('target 1 hit: its bucket plays with the camera', camera(1, 60)); f.wait_frames(240)
    ok, bits, ec, shot = round_trip(); g1, g2 = gadget(1), gadget(2)
    check('left and back: gadget 1 saved as played, 2 not', ok and bits & 6 == 2, bits=hex(bits))
    check('... no camera, in Factory_E or on the way back', not ec and not shot)
    check('... gadget 1 at its end, not startable; 2 waits', g1[2] == 37.0 and g1[3] == 0 and g2[2] == 1.0 and g2[3] == 5, g1=g1[2:], g2=g2[2:])
    check('target 2 hit now: its bucket plays with the camera', camera(2, 700)); f.wait_frames(240)
    ok, bits, ec, shot = round_trip(); g1, g2 = gadget(1), gadget(2)
    check('left and back again: both saved as played', ok and bits & 6 == 6, bits=hex(bits))
    check('... no camera', not ec and not shot)
    check('... both at their ends', g1[2] == 37.0 and g2[2] == 37.0, g1=g1[2:], g2=g2[2:])
finally:
    __import__('killmine').killmine()
good = all(res) and len(res) == 9
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)

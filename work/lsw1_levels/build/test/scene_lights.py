"""Issues #20 / #29: no engine-lit scenery in LSW1's areas is drawn with the HUD's default light set.

That set (ambient 0x7f7f7f, three directional lights 0x7f7fff / 0x7fff7f / 0xff7f7f, fixed to the camera) is what the
HUD icons are lit with. Scenery drawn with it changes colour as the camera turns: the Diner's door signs went lavender,
pink or green, and their number plates and arch bands were hidden. LSW1 lights scenery with the area's own lights
(lsw1_flow.c, lsw1_static_lights_pre; the object draw 0x40828 is the path fixed for #20).

Each place: a GE frame dump (gpu.record.dump) and a count of the lit draws (GE 0x17) that run with the default set.
  diner_booth : Dexter's Diner, looking at the episode doors through the booth window (where #20 showed it);
  diner_room  : the Diner's main room;
  negotiations_c : Negotiations C (area 201, #29) where the player arrives;
  negotiations_hangar : its hangar side (x 7, z -15), among the area's animated lit objects.
PASS: every place has lit draws and none of them uses the default set.
FIX=0: lsw1_object_lit = 0 (this fix off: the object draw 0x40828 takes the global set again).
usage: python scene_lights.py"""
import os, sys, base64
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'shop_pages.py'), encoding='utf-8').read()
exec(src[:src.index("try:\n    enter_diner()")])
import ge_dump
FIX = os.environ.get('FIX', '1') != '0'
DEFAULT = (0x7f7f7f, (0x7f7fff, 0x7fff7f, 0xff7f7f))
res = {}


def count(name):
    r = f.call('gpu.record.dump'); uri = r.get('uri', '') if isinstance(r, dict) else ''
    if not uri: print(name, 'no dump', str(r)[:200], flush=True); res[name] = False; return
    ps = ge_dump.prims(base64.b64decode(uri.split(',', 1)[1]))
    # lit 3D draws: lighting on, not through mode (2D: the GE ignores lighting), with normals
    lit = [R for R in ps if R[0x17] & 1 and not R[0x12] & 0x800000 and (R[0x12] >> 5) & 3]
    bad = [R for R in lit if R[0x5c] == DEFAULT[0] and tuple(R[0x90 + 3 * n] for n in range(3)) == DEFAULT[1]]
    res[name] = bool(lit) and not bad
    print('%-15s draws %5d  lit %5d  with the default set %4d  %s' % (name, len(ps), len(lit), len(bad), 'ok' if res[name] else 'WRONG'), flush=True)


try:
    if not FIX: f.write_u32(S['lsw1_object_lit'], 0)
    enter_diner()
    f.teleport(-10.9, 0.05, -1.0, hold=0.5); f.wait_frames(60); count('diner_booth')
    f.teleport(0.0, 0.05, -4.0, hold=0.5); f.wait_frames(60); count('diner_room')
    __import__('killmine').killmine()
    f = C.start()                                      # a fresh start: a warp from the Diner leaves no player 1 here
    if not FIX: f.write_u32(S['lsw1_object_lit'], 0)
    f.write_u32(S['from_diner'], next(l['id'] for l in C.man['levels'] if 201 in l['areas']))   # as from a Diner door
    f.write_u32(lt.NEXT_LEVEL, 201)
    for k in range(900):
        if lt.area(f) == 201: break
        f.wait_frames(5)
    for k in range(400):                               # the area is set up (+0x848); skip an opening crawl
        a_ = f.read_u32(lt.CUR_AREA)
        if a_ and f.read_u32(a_ + 0x848) and 0x08800000 < f.player() < 0x0c000000: break
        if k % 10 == 9: f.press('start')
        f.wait_frames(5)
    f.wait_frames(120); count('negotiations_c')
    f.teleport(7.0, -1.0, -15.0, hold=0.5); f.wait_frames(90); count('negotiations_hangar')
finally:
    __import__('killmine').killmine()
ok = len(res) == 4 and all(res.values())
print('RESULT', 'PASS' if ok else 'FAIL', res, flush=True)
sys.exit(0 if ok else 1)

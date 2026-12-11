r"""Hub and Mos Eisley A: how level counters (char+0x744 -> u32) relate to the saved totals 0x383880/84."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
R.out = os.path.join(R.ROOT, 'work/diner/test/route/studprobe'); os.makedirs(R.out, exist_ok=True)
f = R.Fast.launch(game=game)
def st(tag):
    p = f.player(); cp = f.read_u32(p + 0x744)
    print(tag, 'area', R.area(f), 'counter@', hex(cp), '=', f.read_u32(cp), 'totals', f.read_u32(0x383880), f.read_u32(0x383884), 'carry', f.read_u32(0x3707d0), flush=True)
    return cp
try:
    f.wait_frames(1000, timeout=120); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn")
    f.wait_frames(100); cp = st('hub start')
    f.write_u32(cp, 500); f.wait_frames(30); st('hub after counter=500')
    door = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/bridge5/map.psc'), 'door_bridge')
    for k in range(3):
        if R.walk_across(f, door[0][0], (door[0][2] + door[2][2]) / 2, +1, R.MOS_A, 'door') == R.MOS_A: break
    R.wait_area(f, R.MOS_A, 110); cp = st('Mos A start')
    f.write_u32(cp, f.read_u32(cp) + 700); f.wait_frames(30); st('Mos A after counter+=700')
finally:
    f.kill()

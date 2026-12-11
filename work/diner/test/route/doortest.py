r"""Smallest door test: New Game -> hub, walk across door_bridge with sign (+1 east / -1 west). ~90 s."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game, out, sign = os.path.abspath(sys.argv[1]), sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
sys.argv = sys.argv[:1]
import route as R
R.out = out
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    door = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/bridge4/map.psc'), 'door_bridge')
    dx = door[0][0]; dz = (door[0][2] + door[2][2]) / 2
    nl = R.walk_across(f, dx, dz, sign, R.MOS_A, 'door_sign%d' % sign)
    print('sign', sign, 'next_level', nl, 'pos', R.pos(f), 'area', R.area(f))
finally:
    f.kill()

r"""Stand on the walkway deck and take screenshots (no door crossing). ~70 s."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game, out = os.path.abspath(sys.argv[1]), sys.argv[2]; sys.argv = sys.argv[:1]; os.makedirs(out, exist_ok=True)
import route as R
R.out = out
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    for x, z in ((67.4, -1.65), (68.6, -1.65), (67.0, -0.4), (67.0, -2.9)):
        f.teleport(x, 0.05, z, hold=0.4); f.wait_frames(90); R.shot(f, 'at_%.1f_%.1f' % (x, z))
finally:
    f.kill()

r"""Drop test on the walkway deck: New Game -> hub, teleport to points at y=0.4, read the landing height.
usage: probe.py <game> <outdir>"""
import json, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'harness'))
from fast import Fast
game, out = os.path.abspath(sys.argv[1]), sys.argv[2]; os.makedirs(out, exist_ok=True)
f = Fast.launch(game=game); res = []
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=180, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(200)
    for x in [float(v) for v in os.environ.get("XS","67.3 67.9 68.3 68.8 69.3").split()]:
        f.teleport(x, 0.4, -1.65, hold=0.3); f.wait_frames(40)
        p = f.player(); y = f.read_f32(p + 0x70); res.append((x, round(y, 3)))
        pass
        if y < -0.5: f.teleport(66.5, 0.4, 0.0, hold=0.3); f.wait_frames(90)
finally:
    f.kill()
print(json.dumps(res))

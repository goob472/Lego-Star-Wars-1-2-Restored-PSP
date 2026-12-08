r"""Load Game -> Cantina -> BH menu spot: check the BH menu opens (menu depth > 0) and take screenshots. ~70 s, normal speed."""
import os, sys
RT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'test', 'route')
sys.path.insert(0, RT)
game, out = os.path.abspath(sys.argv[1]), sys.argv[2]; sys.argv = sys.argv[:1]; os.makedirs(out, exist_ok=True)
import route as R
R.out = out
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150); R.shot(f, 'cantina_spawn')
    f.teleport(23.701, 0.211, -20.829, hold=0.3)
    f.wait_until(lambda: f.menu_depth() > 0, timeout=20, desc="menu depth > 0", fast_after=None)
    f.wait_frames(45); R.shot(f, 'bh_menu'); print('BH menu open, depth', f.menu_depth(), flush=True)
finally:
    f.kill()

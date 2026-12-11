r"""Measure emulated frame rate (game frames per real second) at normal speed: New Game -> hub, stand at a spot, 20 s."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); spot = [float(v) for v in sys.argv[2].split(',')]; sys.argv = sys.argv[:1]
import route as R
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=120); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn")
    f.wait_frames(200); f.teleport(*spot, hold=0.4); f.wait_frames(60)
    # game frame counter: vblank-based ticks don't show slowdown; use the game's own frame counter if present, else ticks
    t0 = time.time(); k0 = f.ticks(); time.sleep(20); t1 = time.time(); k1 = f.ticks()
    emu_speed = (k1 - k0) / 222e6 / (t1 - t0)
    print(os.path.basename(game), 'spot', spot, 'emulation speed %.0f%%' % (emu_speed * 100))
finally:
    f.kill()

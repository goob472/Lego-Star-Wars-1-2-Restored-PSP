"""hud_shot.py GAME_DIR TAG : boot -> Load Game -> Cantina, wait (OSD gone), capture of the frame
(PPSSPP window capture, on the virtual display) -> TAG_hud.png (full) + TAG_hud_zoom.png (top HUD strip x3)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
game, tag = sys.argv[1], sys.argv[2]
f = Fast.launch(game=game, port=45021, ini=os.path.join(HERE, "phd.ini"))
try:
    f.wait_frames(1000, timeout=90); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2],
                 timeout=120, poll=0, desc="hub spawn", fast_after=0)
    f.wait_frames(900)
    import time; time.sleep(15)   # let PPSSPP's on-screen messages (real-time timers) fade out
    im = f.capture().convert("RGB"); im.save(os.path.join(HERE, tag + "_hud.png"))
    s = im.width / 480.0; c = im.crop((0, 0, im.width, int(60 * s)))
    c.resize((c.width * 3 // max(1, round(s)), c.height * 3 // max(1, round(s))), Image.NEAREST).save(os.path.join(HERE, tag + "_hud_zoom.png"))
    print("OK", im.size)
finally:
    f.kill()

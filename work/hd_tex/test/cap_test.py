"""cap_test.py GAME : window (PrintWindow) vs internal capture of PPSSPP, mean brightness of each."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
from PIL import ImageStat
HERE = os.path.dirname(os.path.abspath(__file__))
f = Fast.launch(game=sys.argv[1], port=45021, ini=os.path.join(HERE, "phd.ini"))
try:
    f.wait_frames(1000, timeout=90)
    for k in range(3):
        a = f.capture(); a.save(os.path.join(HERE, "cap_window_%d.png" % k))
        print("window", a.size, "mean", round(sum(ImageStat.Stat(a.convert("RGB")).mean) / 3, 1)); time.sleep(2)
    b = f.capture_internal(); b.save(os.path.join(HERE, "cap_internal.png"))
    print("internal", b.size, "mean", round(sum(ImageStat.Stat(b.convert("RGB")).mean) / 3, 1))
finally:
    f.kill()

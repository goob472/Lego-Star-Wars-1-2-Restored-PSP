"""level_look.py GAME_DIR TAG [AREA=20] : Cantina -> warp to an area (writes the next-area global gp-0x6448, as in
LSW1-PSP tools/warp.py; 20 = Mos Eisley A) -> skip crawl/intro -> shots while turning/walking -> TAG_lvl_*.png"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
import scenarios as S
HERE = os.path.dirname(os.path.abspath(__file__))
game, tag = sys.argv[1], sys.argv[2]; area = int(sys.argv[3]) if len(sys.argv) > 3 else 20
GP = 0x8a66868; CUR, NXT = GP - 0x644c, GP - 0x6448
def wait_lit(f, timeout=60, thresh=30):
    """like scenarios.wait_lit, but with the window capture (no PPSSPP screenshot file / OSD notice)."""
    def lit():
        f.wait_frames(20, fast=False); im = f.capture().convert("L")
        im = im.crop((0, int(im.height * 0.15), im.width, im.height)).resize((48, 24)); px = im.tobytes()
        return sum(px) / len(px) > thresh
    return f.wait_until(lit, timeout, poll=0, desc="screen to light up", fast_after=0.5)


f = Fast.launch(game=game, port=45021, ini=os.path.join(HERE, "phd.ini"))
def cur(): return struct.unpack('<i', f.read(CUR, 4))[0]
def shot(n): p = os.path.join(HERE, "%s_lvl_%s.png" % (tag, n)); f.shot(p, width=960, method="window"); print("shot", p, flush=True)
try:
    f.wait_frames(1000, timeout=90); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2],
                 timeout=120, poll=0, desc="hub spawn", fast_after=0)
    f.wait_frames(60); hub = cur(); print("hub area", hub)
    f.write(NXT, struct.pack('<i', area))
    f.wait_until(lambda: cur() == area, timeout=60, desc="area %d" % area, fast_after=None)
    print("area now", cur(), flush=True)
    hp = f.player()
    for k in range(40):                 # START through crawl / intro until a level player exists
        f.press("start"); f.wait_frames(60)
        if f.player() > 0x08800000 and f.player() != hp: break
    f.wait_until(lambda: f.player() > 0x08800000, timeout=60, desc="level player", fast_after=0.5)
    wait_lit(f, timeout=60); f.wait_frames(120); shot("1_start")
    f.walk(0.0, -1.0, 120); f.wait_frames(30); shot("2_walk")
    f.walk(1.0, 0.0, 120); f.wait_frames(30); shot("3_right")
    f.walk(0.0, 1.0, 150); f.wait_frames(30); shot("4_back")
    f.walk(-1.0, 0.0, 200); f.wait_frames(30); shot("5_left")
    f.check(); print("RESULT OK", flush=True)
except Exception as e:
    print("RESULT FAIL %r" % e)
    try: shot("fail")
    except Exception: pass
finally:
    f.kill()

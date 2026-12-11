"""sp_smoke.py GAME_DIR TAG : single-player smoke test of a build (HD vs normal comparison).
Boot -> title -> Load Game -> Cantina (shots over ~25 s, crowd) -> BH mission 1 (a level) -> play a few seconds.
Own PPSSPP_fast instance on port 45021 (work\\hd_tex\\test\\phd.ini, PSPModel=1 = PSP-2000/3000).
Run with tools\\venv\\Scripts\\python.exe.  Shots: work\\hd_tex\\test\\TAG_*.png"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
import scenarios as S

HERE = os.path.dirname(os.path.abspath(__file__))
game, tag = sys.argv[1], sys.argv[2]
PORT = 45021
def wait_lit(f, timeout=60, thresh=30):
    """like scenarios.wait_lit, but with the window capture (no PPSSPP screenshot file / OSD notice)."""
    def lit():
        f.wait_frames(20, fast=False); im = f.capture().convert("L")
        im = im.crop((0, int(im.height * 0.15), im.width, im.height)).resize((48, 24)); px = im.tobytes()
        return sum(px) / len(px) > thresh
    return f.wait_until(lit, timeout, poll=0, desc="screen to light up", fast_after=0.5)


f = Fast.launch(game=game, port=PORT, ini=os.path.join(HERE, "phd.ini"))
log = []


def note(m):
    print(m, flush=True); log.append(m)


def set100(f):
    import struct
    B = 0x36e880
    b = bytearray(f.read(B, 0x408))
    def W(addr, data): b[addr - B:addr - B + len(data)] = data
    for i in range(32):
        r = 0x36ea20 + 12 * i
        for k in range(8): b[r - B + k] = 1
        b[r - B + 5] = 10
        W(r + 8, struct.pack('<f', 1.0))
    for lv in range(194): W(0x36e892 + 2 * lv, struct.pack('<H', 0xffff))
    for base in (0x36ec00, 0x36ec20): W(base, bytes([255]) * 30)
    b[0x36ec1e - B:0x36ec20 - B] = struct.pack('<H', 0x03ff)
    b[0x36ec3e - B:0x36ec40 - B] = bytes(2)
    W(0x36ec40, struct.pack('<I', 0x1ffffff)); W(0x36ec44, struct.pack('<Q', (1 << 61) - 1))
    W(0x36ebd0, bytes([255]) * 8)
    for i in range(3): b[0x36ebac - B + 16 * i] = 1
    f.write(B, bytes(b)); note("unlocked all (RAM only)")


def shot(name):
    p = os.path.join(HERE, "%s_%s.png" % (tag, name)); f.shot(p, width=960, method="window"); note("shot " + p)


try:
    note("booted in %.1fs, game %s" % (f.boot_seconds, f.game))
    f.wait_frames(1000, timeout=90)
    shot("1_title")
    f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2],
                 timeout=120, poll=0, desc="hub spawn", fast_after=0)
    note("in Cantina")
    f.wait_frames(150); shot("2_cantina_0s")
    for i, fr in enumerate((600, 900)):            # let the crowd stream in, walk a bit
        f.walk(0.0, -1.0, 60)
        f.wait_frames(fr); shot("3_cantina_%d" % (i + 1))
    # BH mission 1 = a level (run with work/harness/save100 swapped into the PPSSPP_fast memstick, restored after)
    f.wait_frames(30)  # save100 save: Han + Greedo unlocked
    if "--set100" in sys.argv: set100(f); f.wait_frames(30)   # RAM-only unlock instead of swapping the save
    f.teleport(*S.BH_SPOT, hold=0.3)
    f.wait_until(lambda: f.menu_depth() > 0, timeout=15, desc="BH menu", fast_after=None)
    f.wait_frames(30); shot("4_bh_menu")
    f.press("cross")
    f.wait_until(lambda: f.flag() == 1, timeout=30, desc="mission flag", fast_after=None)
    hub_player = f.player(); f.wait_frames(S.CRAWL_SKIP_FRAMES)
    for k in range(20):                         # START until the crawl is skipped and the hub player is gone
        f.press("start"); f.wait_frames(60)
        if f.player() != hub_player: break
    note("crawl skipped after %d START presses, player %s" % (k + 1, hex(f.player())))
    f.wait_until(lambda: f.player() > 0x08800000, timeout=60, desc="level player", fast_after=0.5)
    wait_lit(f, timeout=60)
    f.wait_frames(60); shot("5_level_0s")
    f.walk(1.0, 0.0, 90); f.wait_frames(30); shot("6_level_walk1")
    f.walk(0.0, 1.0, 120); f.press("square"); f.wait_frames(60); shot("7_level_walk2")
    f.wait_frames(300); shot("8_level_10s")
    f.check()
    note("RESULT OK: no crash")
except Exception as e:
    note("RESULT FAIL: %r" % e)
    try: shot("fail")
    except Exception: pass
finally:
    open(os.path.join(HERE, "%s_log.txt" % tag), "w").write("\n".join(log) + "\n")
    f.kill()

"""coop_hd.py GAME1 GAME2 TAG [--level AREA] [--lobby-only]
Two PPSSPP instances (work\\harness\\PPSSPP = P1 with the built-in ad-hoc server on localhost, PPSSPP2 = P2),
configs hdc1.ini / hdc2.ini here (PSP-2000/3000, own MAC + nickname). Both load the save -> Cantina; P1 hosts
(START > Wireless Lobby > Create Game), P2 joins; ~30 s together; then P1 warps to AREA (next-area global, as in
level_look.py) and both play ~30 s. Logs lobby state (0x3ace18), error code (0x3ace4c) and area of both.
Shots: TAG_p1_*.png / TAG_p2_*.png (window capture). Both instances are closed at the end."""
import os, sys, struct, time
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
HERE = os.path.dirname(os.path.abspath(__file__))
HDIR = os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'work', 'harness')
g1, g2, tag = sys.argv[1], sys.argv[2], sys.argv[3]
area = int(sys.argv[sys.argv.index("--level") + 1]) if "--level" in sys.argv else 20
lobby_only = "--lobby-only" in sys.argv
GP = 0x8a66868; CUR, NXT = GP - 0x644c, GP - 0x6448
LST, LTG, LERR = 0x3ace18, 0x3ace1c, 0x3ace4c
P = []


def log(m): print(time.strftime("%H:%M:%S ") + m, flush=True)
def i32(f, a): return struct.unpack('<i', f.read(a, 4))[0]
def st(f): return dict(lobby=f.read_u32(LST), target=f.read_u32(LTG), err=f.read_u32(LERR), area=i32(f, CUR),
                       player=hex(f.player()))
def both(): return " | ".join("P%d %s" % (k + 1, st(f)) for k, f in enumerate(P))
def shot(name):
    for k, f in enumerate(P):
        p = os.path.join(HERE, "%s_p%d_%s.png" % (tag, k + 1, name)); f.shot(p, width=960, method="window")
    log("shots %s" % name)
def frames(f, n): f.wait_frames(n, fast=False, timeout=60)
def both_wait(sec):
    end = time.time() + sec
    while time.time() < end:
        for f in P: f.check()
        time.sleep(0.5)
def place(k, f):
    """P1 -> left half, P2 -> right half of the 1920x1080 virtual display (SetWindowPos, no z-order change)."""
    import ctypes
    ctypes.windll.user32.ShowWindow(f.hwnd, 9)                       # SW_RESTORE (in case it maximized)
    ctypes.windll.user32.SetWindowPos(f.hwnd, 0, 960 * k, 0, 960, 1080, 0x0004 | 0x0010)  # NOZORDER|NOACTIVATE
def place_all():
    for k, f in enumerate(P): place(k, f)
def safe(k, f, fn):
    try: return fn()
    except Exception as e: return "P%d ERROR %r" % (k + 1, e)
def to_hub(f):
    frames(f, 900); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), frames(f, 45), f.player() > 0x08800000)[2],
                 timeout=180, poll=0, desc="hub spawn", fast_after=None)
def lobby(f):
    f.press("start"); frames(f, 30)
    for _ in range(3): f.press("down"); frames(f, 8)
    f.press("cross"); frames(f, 30)


try:
    for n, g in ((1, g1), (2, g2)):
        exe = os.path.join(HDIR, "PPSSPP" if n == 1 else "PPSSPP2", "PPSSPPWindows64.exe")
        f = Fast.launch(game=g, port=45000 + n, ini=os.path.join(HERE, "hdc%d.ini" % n), exe=exe, timeout=90)
        f.fast_ok = False; P.append(f); place(n - 1, f); log("P%d booted %s" % (n, f.game)); time.sleep(5)
    place_all()
    for f in P: to_hub(f)
    place_all()                                             # again, in case PPSSPP resized itself on boot
    log("both in Cantina: " + both()); both_wait(8); shot("1_cantina")
    lobby(P[0])
    P[0].wait_until(lambda: P[0].read_u32(LST) in (2, 5), timeout=120, poll=0.5, desc="P1 lobby list", fast_after=None)
    log("P1 lobby: " + both()); shot("2_p1_lobby")
    P[0].press("cross"); frames(P[0], 60)                  # Create Game (entry 0)
    log("P1 create: " + both())
    lobby(P[1])
    P[1].wait_until(lambda: P[1].read_u32(LST) in (2, 5), timeout=120, poll=0.5, desc="P2 lobby list", fast_after=None)
    both_wait(6); shot("3_p2_lobby"); log("P2 lobby: " + both())
    if lobby_only: raise SystemExit
    P[1].press("down"); frames(P[1], 10); P[1].press("cross")  # first listed game
    t0 = time.time()
    while time.time() - t0 < 90:
        s = [st(f) for f in P]
        if all(x["lobby"] == 4 for x in s) or any(x["lobby"] == 5 for x in s): break
        both_wait(2)
    log("after join: " + both()); both_wait(8); shot("4_joined")
    # ~30 s together in the Cantina
    for k in range(3):
        P[0].stick(0.0, -1.0); P[1].stick(1.0, 0.0); both_wait(4); P[0].stick(0, 0); P[1].stick(0, 0)
        P[0].stick(-1.0, 0.0); P[1].stick(0.0, 1.0); both_wait(4); P[0].stick(0, 0); P[1].stick(0, 0); both_wait(2)
    log("cantina 30 s: " + both()); shot("5_cantina_30s")
    for _ in range(3):                                      # leave any menu the walk opened (hints shelf etc.)
        for f in P: f.press("circle", wait=False)
        both_wait(1.5)
    shot("5b_before_warp"); log("before warp: " + both())
    P[0].write(NXT, struct.pack('<i', area)); log("P1 warp -> %d" % area)
    t0 = time.time()
    while time.time() - t0 < 60:
        s = [safe(k, f, lambda f=f: st(f)) for k, f in enumerate(P)]
        log("  warp poll: %s" % s)
        if any(isinstance(x, str) for x in s): raise RuntimeError("player lost during warp: %s" % s)
        if all(x["area"] == area for x in s): break
        time.sleep(3)
    log("after warp: " + both())
    for k in range(30):                                     # START through crawl/intro on both
        for f in P: f.press("start", wait=False)
        both_wait(1.0)
        if all(f.player() > 0x08800000 for f in P) and k > 4 and all(i32(f, CUR) == area for f in P): break
    both_wait(8); log("level: " + both()); shot("6_level_0s")
    for k in range(3):
        P[0].stick(0.0, -1.0); P[1].stick(0.0, -1.0); both_wait(4); P[0].stick(0, 0); P[1].stick(0, 0)
        P[0].stick(1.0, 0.0); P[1].stick(-1.0, 0.0); both_wait(4); P[0].stick(0, 0); P[1].stick(0, 0)
        P[0].press("square", wait=False); P[1].press("square", wait=False); both_wait(2)
    log("level 30 s: " + both()); shot("7_level_30s")
    log("RESULT OK (no crash)")
except SystemExit:
    log("lobby-only done")
except Exception as e:
    log("RESULT FAIL %r" % e)
    for k, f in enumerate(P):
        log("P%d alive=%s state=%s" % (k + 1, safe(k, f, f.alive), safe(k, f, lambda f=f: st(f))))
        try:
            p = os.path.join(HERE, "%s_p%d_fail.png" % (tag, k + 1)); f.shot(p, width=960, method="window"); log("shot " + p)
        except Exception as e2: log("P%d fail shot: %r" % (k + 1, e2))
finally:
    for f in P:
        try: f.kill()
        except Exception: pass

"""Scenarios for fast.py:   fast.py [--port N] [--dry] run SCENARIO [ARGS...]

  hub_state          boot -> Load Game -> hub (Cantina) -> save state 'hub'
  bh_mission N       load state 'hub' -> teleport to the BH menu -> pick mission N (1..10) -> start ->
                     skip crawl -> wait flag==1 -> shot -> force win -> wait flag==2 -> shot -> timings
  smoke              read-only checks (also what --dry runs for every scenario)

A scenario is a function  fn(f, args, t)  where f is a Fast, t a Timer (t.step("name") marks timings).
Raise AssertionError / HarnessError to fail.  Add new ones with @scenario.
"""
import os, sys, time

import fast as F
from fast import Fast, HarnessError, A_FLAG, A_MENU, A_PLAYER, SHOTS, STATES

SCENARIOS = {}

# BH menu teleport spot (Cantina), from the task description
BH_SPOT = (23.701, 0.211, -20.829)
BH_MISSIONS = 10
CRAWL_SKIP_FRAMES = 230               # frames after the cross until the crawl accepts START


def scenario(fn):
    SCENARIOS[fn.__name__] = fn
    return fn


class Timer:
    def __init__(self):
        self.t0 = self.last = time.time()
        self.rows = []

    def step(self, name):
        now = time.time()
        self.rows.append((name, now - self.last))
        print(f"  [{now - self.t0:6.2f}s] +{now - self.last:5.2f}s  {name}", flush=True)
        self.last = now

    def report(self):
        print("timings: " + ", ".join(f"{n} {d:.2f}s" for n, d in self.rows) + f"; total {time.time() - self.t0:.2f}s")


def snap(f, name):
    os.makedirs(SHOTS, exist_ok=True)
    p = os.path.join(SHOTS, time.strftime("%H%M%S_") + name + ".png")
    f.shot(p)
    print("  shot", p)
    return p


def screen_lit(f, thresh=30):
    """True when the picture (below the notification strip) is no longer near-black."""
    im = f.capture_internal().convert("L")
    im = im.crop((0, int(im.height * 0.15), im.width, im.height)).resize((48, 24))
    px = im.tobytes()
    return sum(px) / len(px) > thresh


def wait_lit(f, timeout=20):
    return f.wait_until(lambda: (f.wait_frames(20, fast=False), screen_lit(f))[1], timeout, poll=0,
                        desc="screen to light up", fast_after=0.5)


# ------------------------------------------------------------------ scenarios
@scenario
def smoke(f, args, t):
    """Read-only: memory reads, capture, state discovery, symbol lookup, crash check."""
    st = f.call("cpu.status")
    f.check(st)
    t.step("cpu.status + crash check")
    vals = dict(flag=f.flag(), player=f.player(), menu=f.menu_depth())
    t.step(f"memory reads {vals}")
    p = snap(f, "smoke")
    assert os.path.getsize(p) > 1000, "empty screenshot"
    t.step("capture")
    print("  game:", f.game)
    print("  slot file:", f._slot_file(0), "exists" if os.path.exists(f._slot_file(0)) else "missing")
    print("  states dir:", STATES, [n for n in os.listdir(STATES)] if os.path.isdir(STATES) else "(none yet)")
    print("  bh_debug_cmd @", hex(f.debug_cmd_addr()), "build", F.build_stamp())
    t.step("discovery")


@scenario
def hub_state(f, args, t):
    # fresh boot: from a running instance, reset the game so frame counts are deterministic
    if f.ticks() > 30 * 222e6:
        f.call("game.reset")
        time.sleep(0.3)
    t.step("boot")
    f.wait_frames(max(0, 1000 - int(f.ticks() / F.TICKS_PER_FRAME)), timeout=60)   # logos -> title menu
    t.step("title menu")
    snap(f, "hub_title")
    f.press("cross")                      # Load Game (default cursor)
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2],
                 timeout=90, poll=0, desc="hub spawn (load, ok, autosave notice)", fast_after=0)
    t.step("load game -> hub")
    f.wait_frames(150)                    # let the hub settle
    snap(f, "hub")
    assert f.flag() == 0 and f.player() > 0x08800000
    path = f.save_state("hub")
    t.step(f"save state ({os.path.getsize(path) / 1e6:.1f} MB)")


@scenario
def bh_mission(f, args, t):
    n = int(args[0]) if args else 1
    assert 1 <= n <= BH_MISSIONS, "mission 1..10"
    f.load_state("hub")
    t.step("load state hub")
    assert f.player() > 0x08800000, "player not spawned after state load"
    f.teleport(*BH_SPOT, hold=0.3)
    t.step("teleport to BH menu spot")
    f.wait_until(lambda: f.menu_depth() > 0, timeout=10, desc="menu depth > 0", fast_after=None)
    t.step("menu open")
    f.wait_frames(30)                     # let the menu finish fading in
    sel_addr = None
    try:
        sel_addr = f.sym("bh_menu_sel")   # current menu cursor (0-based), from this build's symbols
    except KeyError:
        pass

    def select():
        if sel_addr is not None:
            cur = f.read_u32(sel_addr)
            if cur < BH_MISSIONS:
                d = (n - 1) - cur
                f.press_seq(["right" if d > 0 else "left"] * abs(d), frames=4, gap=4)
                f.wait_frames(10)
                return f.read_u32(sel_addr) == n - 1
        return False
    if not select():                      # no symbol / unexpected value: reset cursor to R2-D2 blindly
        f.press_seq(["left"] * (BH_MISSIONS - 1), frames=4, gap=4)
        f.press_seq(["right"] * (n - 1), frames=4, gap=4)
        f.wait_frames(10)
        if sel_addr is not None:
            assert f.read_u32(sel_addr) == n - 1, f"menu cursor is {f.read_u32(sel_addr)}, wanted {n - 1}"
    snap(f, f"bh{n}_select")
    t.step(f"select mission {n}")
    f.press("cross")
    f.wait_until(lambda: f.flag() == 1, timeout=10, desc="flag == 1 (mission started)", fast_after=None)
    t.step("flag==1 (mission started, crawl)")
    f.wait_frames(CRAWL_SKIP_FRAMES)      # 'Press START' prompt shows ~175 frames after the cross
    f.press("start")                      # skip crawl (once: a 2nd press in-game would pause)
    wait_lit(f, timeout=20)               # level fades in (screen leaves the black/starfield crawl)
    f.wait_frames(60)                     # HUD/timer up
    assert f.flag() == 1 and f.menu_depth() == 0, f"unexpected state after crawl skip: flag={f.flag()} menu={f.menu_depth()}"
    t.step("crawl skipped, mission running")
    snap(f, f"bh{n}_running")
    cmd = f.debug_cmd_addr()
    f.write_u32(cmd, 2)                   # force win via debug switch
    t.step(f"force win (bh_debug_cmd @ {cmd:#x})")
    f.wait_until(lambda: f.flag() == 2, timeout=30, desc="flag == 2 (win)")
    t.step("win (flag==2)")
    f.wait_frames(240)                    # win banner / results transition
    snap(f, f"bh{n}_win")


# ------------------------------------------------------------------ runner
def run(name, args, port=F.DEFAULT_PORT, dry=False):
    if name not in SCENARIOS:
        print("unknown scenario; have:", ", ".join(SCENARIOS))
        return 2
    try:
        f = Fast.attach(port=port)
    except Exception:
        if dry:
            print("FAIL: no instance on port", port)
            return 1
        print(f"no instance on port {port}: launching")
        f = Fast.launch(port=port)
    t = Timer()
    fn = SCENARIOS[name]
    if dry:
        print(f"--dry: running read-only smoke checks instead of '{name}' (no input, no state load)")
        f.shot_method = "window"
        fn = SCENARIOS["smoke"]
    try:
        fn(f, args, t)
    except (HarnessError, AssertionError) as e:
        t.step("FAILED")
        try:
            snap(f, name + "_fail")
        except Exception:
            pass
        print(f"FAIL {name}: {type(e).__name__}: {e}")
        return 1
    finally:
        try:
            if f.fast_on:
                f.fast(False)
        except Exception:
            pass
    t.report()
    print(f"PASS {name}")
    return 0

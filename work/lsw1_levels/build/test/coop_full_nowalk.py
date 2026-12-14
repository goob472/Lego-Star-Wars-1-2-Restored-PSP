"""coop_full_test.py SYMFILE MISSION [kill]: full two-player test with both players active.
Clients already launched (coop.py launch).  Load 100% save -> co-op (P1 hosts, P2 joins) -> P1 presses START to
drop in -> teleport both characters on both consoles into the BH room -> menu -> mission N (P1 selects) ->
run 60 s -> report.  With 'kill': close P2 afterwards and time how long P1 takes to show the error."""
import os, sys, time, struct, subprocess, json
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
SH = os.path.join(ROOT, r"work\harness\shots")
syms = {l.split()[1]: int(l.split()[0], 16) for l in open(sys.argv[1]) if len(l.split()) == 2}
N = int(sys.argv[2]); KILL = "kill" in sys.argv
ps = [Fast.attach(45001), Fast.attach(45002)]; p1, p2 = ps
T0 = time.time()
LAG = [a for a in sys.argv if a.startswith("lag=")]
if LAG:   # lag=DELAY,JITTER,LOSS_PERMILLE  (test-only lagsim build)
    d, j, l = (int(x) for x in LAG[0][4:].split(","))
    for f in ps:
        f.write_u32(syms["lagsim_delay_ms"], d); f.write_u32(syms["lagsim_jitter_ms"], j); f.write_u32(syms["lagsim_loss_permille"], l)
    print("lagsim one-way delay", d, "jitter", j, "loss/1000", l, flush=True)
def lagstats(): return [{k: f.read_u32(syms[k]) for k in ("lagsim_sent", "lagsim_dropped", "lagsim_overflow", "lagsim_max_queued")} for f in ps] if "lagsim_sent" in syms else None
def log(*a): print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)
def st(): return [dict(flag=f.flag(), menu=f.menu_depth(), want=f.read_u32(0x3ace1c), err=f.read_u32(0x3ace4c),
                       maxw=f.read_u32(syms["net_sync_max_ms"]) if "net_sync_max_ms" in syms else None) for f in ps]
def shot(tag):
    for i, f in enumerate(ps): f.shot(os.path.join(SH, time.strftime("%H%M%S") + f"_full_{tag}_p{i+1}.png"), method="window")
def until(pred, secs, what):
    t = time.time()
    while time.time() - t < secs:
        if pred(): log("ok:", what, f"{time.time()-t:.1f}s"); return True
        time.sleep(0.3)
    log("TIMEOUT:", what, st()); return False

for f in ps:
    for _ in range(40):
        if f.player(): break
        f.press("cross", 6); f.wait_frames(60)
time.sleep(5)
if "opt=1" in sys.argv:   # turn the co-op input delay option on after the save load (1 = Auto in the LSW1 build; it was 2 frames before the input stream) (its UI is tested by opt_test.py)
    for f in ps: f.write(0x36e88d, bytes([1]))
    log("option set on both")
def lobby(f):
    f.press("start", 6); f.wait_frames(30)
    for _ in range(3): f.press("down", 6); f.wait_frames(8)
    f.press("cross", 6); f.wait_frames(90)
lobby(p1); p1.press("cross", 6); p1.wait_frames(180)
lobby(p2); p2.wait_frames(120); p2.press("down", 6); p2.wait_frames(10); p2.press("cross", 6)
until(lambda: p1.read_u32(0x3ace18) == 3 and p2.read_u32(0x3ace18) == 4 and p1.menu_depth() == 0 and p2.menu_depth() == 0, 60, "co-op connected")
time.sleep(8)
p1.press("start"); time.sleep(3)            # host drops in (or opens pause if already in)
if p1.menu_depth() > 0:
    p1.press("cross"); time.sleep(2)        # pause menu -> Resume
shot("dropin"); log("dropped in", st())
# determinism check: both players walk by real (networked) input, then both consoles must agree on positions
def poss(f):
    b = f.read_u32(0x25c558)
    return [tuple(round(f.read_f32(b + i * 0xf68 + o), 3) for o in (0x6c, 0x74)) for i in range(2)]
fr = p1.read_u32(0x25c0e4); t = time.time()
p1.stick(0, 1); time.sleep(0.6); p1.stick(0, 0); time.sleep(2)   # short walk only: the long one reached the shop counter in this build
log(f"walk fps {(p1.read_u32(0x25c0e4) - fr) / (time.time() - t):.1f}")
a, b = poss(p1), poss(p2)
log("DETERMINISM", "MATCH" if a == b else "MISMATCH", a, b)
base = p1.read_u32(0x25c558)
end = time.time() + 0.8
while time.time() < end:
    for f in ps:
        for i, (x, z) in enumerate(((23.2, -20.6), (23.701, -20.829))):
            c = base + i * 0xf68; blk = bytearray(f.read(c + 0x6c, 0x48))
            for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c:off - 0x6c + 12] = struct.pack("<3f", x, 0.211, z)
            f.write(c + 0x6c, bytes(blk))
until(lambda: p1.menu_depth() > 0 and p2.menu_depth() > 0, 20, "BH menu on both")
time.sleep(1)
for _ in range(N - 1): p1.press("right"); time.sleep(0.5)
shot("menu"); owner = p1; p1.press("cross"); time.sleep(3)
if p1.flag() != 1:
    owner = p2; p2.press("cross")
log("menu owner", "P1" if owner is p1 else "P2")
until(lambda: p1.flag() == 1 and p2.flag() == 1, 30, "both in mission")
time.sleep(4); owner.press("start")
t = time.time(); fr0 = p1.read_u32(0x25c0e4)
while time.time() - t < 60:
    time.sleep(10); log("mission", st())
log(f"mission frame rate {(p1.read_u32(0x25c0e4) - fr0) / (time.time() - t):.1f} frames/s", "lagsim", lagstats())
shot("running"); log("after 60 s", st())
if KILL:
    pid2 = json.load(open(os.path.join(ROOT, r"work\harness\session.json")))["players"][1]["pid"]
    subprocess.run(["taskkill", "/PID", str(pid2), "/F"], capture_output=True)
    log("P2 killed"); t = time.time()
    while time.time() - t < 60:
        time.sleep(1)
        w = p1.read_u32(0x3ace1c)
        if w == 5: log(f"P1 error state after {time.time()-t:.1f}s err={p1.read_u32(0x3ace4c)}"); break
    time.sleep(5)
    p1.shot(os.path.join(SH, time.strftime("%H%M%S") + "_full_afterkill_p1.png"), method="window")
    log("P1 after kill", p1.flag(), p1.menu_depth(), p1.read_u32(0x3ace1c))
log("DONE")

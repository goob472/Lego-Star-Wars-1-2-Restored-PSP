"""crowd_sync_test.py SYMS [lag=a,b,c] [opt=1]: co-op in the Cantina, then compare the character table (ids and
positions) on both consoles every 15 s for 90 s.  Prints frame rate too."""
import os, sys, time
sys.path.insert(0, r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\tools\harness")
from fast import Fast
syms = {l.split()[1]: int(l.split()[0], 16) for l in open(sys.argv[1]) if len(l.split()) == 2}
ps = [Fast.attach(45001), Fast.attach(45002)]; p1, p2 = ps
T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)
LAG = [a for a in sys.argv if a.startswith("lag=")]
if LAG and "lagsim_delay_ms" in syms:
    d, j, l = (int(x) for x in LAG[0][4:].split(","))
    for f in ps:
        f.write_u32(syms["lagsim_delay_ms"], d); f.write_u32(syms["lagsim_jitter_ms"], j); f.write_u32(syms["lagsim_loss_permille"], l)
SM = [a for a in sys.argv if a.startswith("smooth=")]
if SM and "net_smooth_enable" in syms:
    for f in ps: f.write_u32(syms["net_smooth_enable"], int(SM[0][7:]))
for f in ps:
    for _ in range(40):
        if f.player(): break
        f.press("cross", 6); f.wait_frames(60)
time.sleep(5)
OPT = [a for a in sys.argv if a.startswith("opt=")]
if OPT:   # option byte: 1 = 2 frames, 2 = 3 frames, 3 = 4 frames (BH build); LSW1 build: any nonzero = Auto
    for f in ps: f.write(0x36e88d, bytes([int(OPT[0][4:])]))
def lobby(f):
    f.press("start", 6); f.wait_frames(30)
    for _ in range(3): f.press("down", 6); f.wait_frames(8)
    f.press("cross", 6); f.wait_frames(90)
lobby(p1); p1.press("cross", 6); p1.wait_frames(180)
lobby(p2); p2.wait_frames(120); p2.press("down", 6); p2.wait_frames(10); p2.press("cross", 6)
t = time.time()
while time.time() - t < 60 and not (p1.read_u32(0x3ace18) == 3 and p2.read_u32(0x3ace18) == 4): time.sleep(0.5)
log("connected", p1.read_u32(0x3ace18), p2.read_u32(0x3ace18), "lobby", p1.read(0x3acdf8 + 0x6c, 8), p2.read(0x3acdf8 + 0x6c, 8))
def table(f):
    b = f.read_u32(0x25c558); n = f.read_u32(0x25de9c)
    return [(f.read_u32(b + i * 0xf68 + 0xf20) >> 16, round(f.read_f32(b + i * 0xf68 + 0x6c), 2), round(f.read_f32(b + i * 0xf68 + 0x74), 2)) for i in range(n)]
def hz(f): return [f.read_u32(syms[k]) for k in ("net_frames", "net_hitches", "net_frame_max_ms")] if "net_hitches" in syms else None
time.sleep(10)
for f in ps:
    for k in ("net_frames", "net_hitches", "net_frame_max_ms"):
        if k in syms: f.write_u32(syms[k], 0)
for k in range(7):
    fr = p1.read_u32(0x25c0e4); t = time.time(); time.sleep(15)
    a, b = table(p1), table(p2)
    same = a == b
    log(f"fps {(p1.read_u32(0x25c0e4)-fr)/(time.time()-t):.1f}", "chars", len(a), len(b), "SYNC" if same else "DIFF",
        "frames/hitches>50ms/max_ms", hz(p1), hz(p2))
    if not same:
        ida, idb = [x[0] for x in a], [x[0] for x in b]
        log("  ids p1", ida); log("  ids p2", idb)
        diffs = [(x, y) for x, y in zip(a, b) if x != y][:4]; log("  first diffs", diffs)
for i, f in enumerate(ps): f.shot(os.path.join(r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\harness\shots", f"crowd_sync_p{i+1}.png"), method="window")

"""net_stream_test.py SYMFILE OPT LABEL: two-player co-op under simulated network conditions (TEST-ONLY lag simulator
build: NET_LAGSIM=1 sh work/lsw1_levels/build_lsw1.sh).  Both clients already launched (tools/harness/coop.py launch).
OPT = the Co-op Input Delay option byte for both consoles (0 Off; in input-stream builds any other value = Auto, the menu stores 1),
written after the save load and before the lobby, so both pick the same lobby.  Then: connect, drop in, and for each
network profile both players walk for 20 s by real (networked) stick input; reported per profile: frames per second,
the longest wait for the other console, the network counters, and whether both consoles agree on both characters'
positions afterwards (lockstep must stay identical).  Output lines "PROFILE ..." and "RESULT PASS/FAIL"."""
import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'harness'))
from fast import Fast
syms = {l.split()[1]: int(l.split()[0], 16) for l in open(sys.argv[1]) if len(l.split()) == 2}
OPT = int(sys.argv[2]); LABEL = sys.argv[3]
PROFILES = [(0, 0, 0), (35, 10, 0), (35, 10, 10), (75, 15, 20), (120, 20, 20), (35, 10, 50), (20, 5, 100), (0, 0, 0)]   # one-way ms, +- jitter ms, loss per 1000 (each console)
IDLE = os.environ.get('NET_IDLE')   # no stick changes during a profile: shows whether the harness's own calls cause gaps
if os.environ.get('NET_PROFILES'):                 # e.g. NET_PROFILES="35,10,50 20,5,100"
    PROFILES = [tuple(int(x) for x in p.split(',')) for p in os.environ['NET_PROFILES'].split()]
ps = [Fast.attach(45001), Fast.attach(45002)]; p1, p2 = ps; T0 = time.time()
FRAME_CTR = 0x25c0e4
def log(*a): print("[%6.1fs]" % (time.time() - T0), *a, flush=True)
def net(): return [dict(state=f.read_u32(0x3ace18), want=f.read_u32(0x3ace1c), err=f.read_u32(0x3ace4c), active=f.read_u32(0x3ace34)) for f in ps]
def healthy(): return all(x['err'] == 0 and x['want'] != 5 and x['active'] == 1 for x in net())
def poss(f):
    b = f.read_u32(0x25c558)
    return [tuple(round(f.read_f32(b + i * 0xf68 + o), 3) for o in (0x6c, 0x70, 0x74)) for i in range(2)] if b else None
def until(pred, secs, what):
    t = time.time()
    while time.time() - t < secs:
        if pred(): log("ok:", what, "%.1fs" % (time.time() - t)); return True
        time.sleep(0.3)
    log("TIMEOUT:", what, net()); return False
def stats(f):
    s = dict(sync_max_ms=f.read_u32(syms['net_sync_max_ms']))
    if 'ns_stat' in syms:
        v = [f.read_u32(syms['ns_stat'] + 4 * i) for i in range(14)]
        s.update(sent=v[0], recv=v[1], frames_in=v[2], old_epoch=v[3], bad=v[4], resent=v[5], max_bytes=v[6], rtt=v[7], rttvar=v[8],
                 gaps25=v[10], gaps50=v[11], gap_max_ms=v[12], worst_second_fps=v[13] if v[13] != 0xffffffff else None,
                 delay=f.read_u32(syms['net_delay_now']), changes=f.read_u32(syms['net_delay_changes']))
    return s

for f in ps:
    for _ in range(40):
        if f.player(): break
        f.press("cross", 6); f.wait_frames(60)
time.sleep(5)
for f in ps: f.write(0x36e88d, bytes([OPT]))
log("option byte", OPT, "on both")
def lobby(f):
    f.press("start", 6); f.wait_frames(30)
    for _ in range(3): f.press("down", 6); f.wait_frames(8)
    f.press("cross", 6); f.wait_frames(90)
lobby(p1); p1.press("cross", 6); p1.wait_frames(180)
lobby(p2); p2.wait_frames(120); p2.press("down", 6); p2.wait_frames(10); p2.press("cross", 6)
ok = until(lambda: p1.read_u32(0x3ace18) == 3 and p2.read_u32(0x3ace18) == 4 and p1.menu_depth() == 0 and p2.menu_depth() == 0, 60, "co-op connected")
if not ok: print("RESULT FAIL (no connection)"); sys.exit(1)
time.sleep(8); p1.press("start"); time.sleep(3)
if p1.menu_depth() > 0: p1.press("cross"); time.sleep(2)
log("dropped in", net(), poss(p1), poss(p2))
verdict = []
WALK = [((1, 0), (0, 1)), ((0, 1), (-1, 0)), ((-1, 0), (0, -1)), ((0, -1), (1, 0))]
for d, j, l in PROFILES:
    for f in ps:
        f.write_u32(syms['lagsim_delay_ms'], d); f.write_u32(syms['lagsim_jitter_ms'], j); f.write_u32(syms['lagsim_loss_permille'], l)
    for f in ps:                                         # measured from the moment the link changes (Auto adapting included)
        f.write_u32(syms['net_sync_max_ms'], 0)
        if 'ns_stat' in syms:
            for i in (10, 11, 12): f.write_u32(syms['ns_stat'] + 4 * i, 0)
            f.write_u32(syms['ns_stat'] + 4 * 13, 0xffffffff)
    fr0, t0 = p1.read_u32(FRAME_CTR), time.time()
    def pacing(f):                                       # the game's own frame pacing counters (input-stream builds)
        v = [f.read_u32(syms['ns_stat'] + 4 * i) for i in (11, 12, 13)]
        return dict(gaps50=v[0], gap_max_ms=v[1], worst_second_fps=v[2] if v[2] != 0xffffffff else None)
    def pacing_reset():
        for f in ps:
            for i in (10, 11, 12): f.write_u32(syms['ns_stat'] + 4 * i, 0)
            f.write_u32(syms['ns_stat'] + 4 * 13, 0xffffffff)
    adapt = None
    if IDLE:
        p1.stick(1, 0); p2.stick(0, 1); time.sleep(20)
    else:
        for k in range(10):                              # 20 s: both players walk, a new direction every 2 s
            if k == 3 and 'ns_stat' in syms:             # the first 6 s: Auto adapting to the new link; then steady play
                adapt = [pacing(f) for f in ps]; pacing_reset()
            a, b = WALK[k % 4]; p1.stick(*a); p2.stick(*b); time.sleep(2)
    fps = (p1.read_u32(FRAME_CTR) - fr0) / (time.time() - t0)
    p1.stick(0, 0); p2.stick(0, 0)
    for f in ps:
        f.write_u32(syms['lagsim_delay_ms'], 0); f.write_u32(syms['lagsim_jitter_ms'], 0); f.write_u32(syms['lagsim_loss_permille'], 0)
    time.sleep(3)
    a, b = poss(p1), poss(p2); same = a == b; h = healthy()
    log("PROFILE %s oneway=%d jitter=%d loss=%d/1000: fps %.1f same_positions %s healthy %s" % (LABEL, d, j, l, fps, same, h))
    if adapt: log("   first 6 s (adapting):", adapt)
    if 'ns_stat' in syms: log("   last 14 s (steady):", [pacing(f) for f in ps])
    log("   stats P1", stats(p1)); log("   stats P2", stats(p2))
    if not same: log("   positions", a, b)
    verdict.append(same and h)
print("RESULT", "PASS" if all(verdict) else "FAIL", flush=True)

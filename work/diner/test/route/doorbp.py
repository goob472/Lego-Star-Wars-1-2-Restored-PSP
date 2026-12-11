r"""Breakpoint on the door handler 0x125d3c while walking east across door_bridge. ~2 min max."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
f = R.Fast.launch(game=game)
BP = 0x125d3c + 0x08804000
def name_at(a):
    b = f.read(a, 32); return b.split(b'\0')[0].decode('latin-1', 'replace')
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    door = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/bridge4/map.psc'), 'door_bridge')
    dx = door[0][0]; dz = (door[0][2] + door[2][2]) / 2
    f.teleport(dx - 0.4, 0.05, dz, hold=0.4); f.wait_frames(10)
    best = None
    for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
        p0 = R.pos(f); f.walk(sx, sy, 6); p1 = R.pos(f)
        g = (p1[0] - p0[0]) - abs(p1[2] - p0[2]) * 0.5
        f.teleport(dx - 0.4, 0.05, dz, hold=0.2); f.wait_frames(5)
        if best is None or g > best[0]: best = (g, sx, sy)
    print('dir', best)
    f.pausing = True
    print(f.call("cpu.breakpoint.add", address=BP, enabled=True))
    hits = []; t = time.time(); f.stick(best[1], best[2]); last = 0
    while time.time() - t < 8 and len(hits) < 12:
        st = f.call("cpu.status")
        if st.get("stepping"):
            a0 = f.call("cpu.getReg", name="a0")["uintValue"]
            hits.append((hex(st.get("pc", 0)), name_at(a0) if 0x08800000 <= a0 < 0x0a000000 else hex(a0)))
            f.call("cpu.resume")
        time.sleep(0.03)
    f.stick(0, 0)
    f.call("cpu.breakpoint.remove", address=BP)
    print('hits', len(hits), hits[:12])
    print('pos', R.pos(f), 'next', hex(f.read_u32(R.NEXT_LEVEL)))
finally:
    try: f.call("cpu.breakpoint.remove", address=BP); f.call("cpu.resume")
    except Exception: pass
    f.kill()

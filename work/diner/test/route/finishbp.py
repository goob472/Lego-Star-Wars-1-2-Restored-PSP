r"""Route to the Falcon finish door, then log every write to the next-area global (0x25c420): pc, ra, value."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
R.out = os.path.join(R.ROOT, 'work/diner/test/route/finishbp'); os.makedirs(R.out, exist_ok=True)
f = R.Fast.launch(game=game); B = 0x08804000
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    door = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/bridge5/map.psc'), 'door_bridge')
    for k in range(3):
        if R.walk_across(f, door[0][0], (door[0][2] + door[2][2]) / 2, +1, R.MOS_A, 'door') == R.MOS_A: break
    print('mos a', R.wait_area(f, R.MOS_A, 110)); f.write_u32(R.NEXT_LEVEL, R.MOS_D); print('mos d', R.wait_area(f, R.MOS_D, 110))
    fin = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/fr/levels/episode_iv/moseisley_fr/moseisley_d/moseisley_d.psc'), 'door_finish_in')
    cx = sum(p[0] for p in fin[:4]) / 4; cz = sum(p[2] for p in fin[:4]) / 4; y = min(p[1] for p in fin[:4]) + 0.05
    ax = sum(p[0] for p in fin[4:]) / 4; az = sum(p[2] for p in fin[4:]) / 4; bx, bz = 2 * cx - ax, 2 * cz - az
    f.pausing = True
    print(f.call("memory.breakpoint.add", address=B + 0x25c420, size=4, write=True, read=False, enabled=True))
    import threading
    hits = []
    def watch():
        t = time.time()
        while time.time() - t < 25 and len(hits) < 8:
            try:
                st = f.call("cpu.status")
                if st.get("stepping"):
                    ra = f.call("cpu.getReg", name="ra")["uintValue"]
                    hits.append((hex(st['pc'] - B), hex(ra - B))); f.call("cpu.resume")
            except Exception as e: hits.append(('err', str(e)[:40])); break
            time.sleep(0.05)
    f.teleport(bx, y, bz, hold=0.4); f.wait_frames(20)
    f.stick(0, 0)
    th = threading.Thread(target=watch); th.start()
    import math
    vx, vz = ax - bx, az - bz; L = math.hypot(vx, vz)
    # walk: try directions until next area changes (3 tries)
    for k in range(8):
        sx, sy = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
        f.stick(sx, sy); time.sleep(0.6); f.stick(0, 0)
        if hits: break
        f.teleport(bx, y, bz, hold=0.2)
    th.join()
    print('writes to next-area:', hits)
finally:
    try: f.call("memory.breakpoint.remove", address=B + 0x25c420, size=4); f.call("cpu.resume")
    except Exception: pass
    f.kill()

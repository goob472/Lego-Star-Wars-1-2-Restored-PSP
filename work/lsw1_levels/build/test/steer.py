"""Closed-loop walk: steer the stick toward a world target, re-estimating the stick->world rotation from actual movement."""
import math, time
def walk(f, ppos, target, done, secs=10, log=None):
    ang = None; t0 = time.time(); guess = [0.0, math.pi / 2, math.pi, -math.pi / 2]; gi = 0
    while time.time() - t0 < secs and not done():
        p = ppos(); wx, wz = target[0] - p[0], target[1] - p[2]
        if math.hypot(wx, wz) < 0.05: break
        want = math.atan2(wz, wx); rot = ang if ang is not None else guess[gi % 4]
        a = want - rot; sx, sy = math.cos(a), math.sin(a)
        f.stick(sx, sy); time.sleep(0.25); q = ppos(); mx, mz = q[0] - p[0], q[2] - p[2]
        if math.hypot(mx, mz) > 0.03: ang = math.atan2(mz, mx) - a          # world angle = stick angle + rot
        else: gi += 1; ang = None
        if log: log.append((round(q[0], 2), round(q[2], 2)))
    f.stick(0, 0); return done()

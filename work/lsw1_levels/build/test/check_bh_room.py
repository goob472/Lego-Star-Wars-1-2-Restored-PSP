import os
"""Enter the Cantina's bounty / boss-door room through its real door (stick input) and watch who is in it.
Client already launched by tools/harness/coop.py launch (port 45001), save loaded here. usage: check_bh_room.py OUT.png [secs]"""
import sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
f = Fast.attach(45001); secs = float(sys.argv[2]) if len(sys.argv) > 2 else 90
for _ in range(40):
    if f.player(): break
    f.press("cross", 6); f.wait_frames(60)
time.sleep(4)
def ppos(): return struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
start, target = (4.0, 0.05, -4.3), (5.05, -4.85)              # main-bar side of door_from_in2, plane centre
f.teleport(*start, hold=0.4); time.sleep(0.6)
want = (target[0] - start[0], target[1] - start[2]); best = None
for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
    p0 = ppos(); f.stick(sx, sy); time.sleep(0.2); f.stick(0, 0); time.sleep(0.15); p = ppos()
    d = (p[0] - p0[0]) * want[0] + (p[2] - p0[2]) * want[1]
    if best is None or d > best[0]: best = (d, sx, sy)
    if p[0] > 15: break
    f.teleport(*start, hold=0.25); time.sleep(0.2)
if ppos()[0] < 15:
    f.stick(best[1], best[2]); t = time.time()
    while time.time() - t < 6 and ppos()[0] < 15: time.sleep(0.1)
    f.stick(0, 0)
print('through the door:', ppos()[0] > 15, 'player at', [round(v, 2) for v in ppos()], flush=True)
def room():
    b = f.read_u32(0x25c558); n = f.read_u32(0x25de9c); o = []
    for k in range(min(n, 80)):
        c = b + k * 0xf68; fl = f.read_u32(c + 0x20c)
        if not (fl & 1) or not (fl & 0x1000): continue
        x, y, z = struct.unpack('<3f', f.read(c + 0x6c, 12))
        if 15.0 < x < 32.0 and -28.0 < z < -14.0: o.append((f.read_u32(c + 0xf20) >> 16, round(x, 1), round(z, 1), 'P' if fl & 0x80 else ''))
    return o
jab = []  # jabba positions
t0 = time.time(); seen = set(); first = None; mx = {28: 0.0, 165: 0.0}; peak = 0
while time.time() - t0 < secs:
    b = f.read_u32(0x25c558); r = room(); seen |= {t for t, *_ in r}; peak = max(peak, len(r))
    s = {}
    for k in range(80):
        c = b + k * 0xf68
        if f.read_u32(c + 0xf20) >> 16 in (28, 165) and f.read_u32(c + 0x20c) & 1 and not f.read_u32(c + 0x20c) & 0x80:
            p = struct.unpack('<3f', f.read(c + 0x6c, 12))
            if 23 < p[0] < 26 and -22.5 < p[2] < -19.5: s[f.read_u32(c + 0xf20) >> 16] = p
    if time.time() - t0 > 22 and len(s) == 2:
        if first is None: first = s
        for t in s: mx[t] = max(mx[t], max(abs(a - b) for a, b in zip(s[t], first[t])))
    jb = [(x, z) for t, x, z, _ in r if t == 178]
    if jb: jab.append(jb[0])
    if int(time.time() - t0) % 30 == 5: print('t=%2d s in the room:' % (time.time() - t0), r, flush=True); time.sleep(1)
    time.sleep(0.5)
b = f.read_u32(0x25c558)
for k in range(80):
    c = b + k * 0xf68
    if f.read_u32(c + 0xf20) >> 16 == 178 and f.read_u32(c + 0x20c) & 1: print('Jabba yaw %.0f deg (heading = atan2(dx, dz)), pos' % (struct.unpack('<H', f.read(c + 0x28a, 2))[0] * 360 / 65536), [round(v, 2) for v in struct.unpack('<3f', f.read(c + 0x6c, 12))])
print('Jabba first', jab[:1], 'last', jab[-1:], 'distinct', sorted(set(jab))[:8])
print('RESULT types seen in the room:', sorted(seen), '| most characters at once:', peak, '| Han/Greedo largest move from seat:', {t: round(v, 3) for t, v in mx.items()}, '| sitters seated:', first is not None)
f.shot(sys.argv[1], method='window', width=960)

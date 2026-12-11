"""LSW1 door-trigger check (memory + teleport only, no presses): area, door, pad.
P1 is teleported onto one pad; the partner AI must walk onto the other pad (jedi.scp: PlayerOnDoorTrigger ->
GoToDoorTrigger) and the door must unlock/open. Prints pad +0x24 states, door +0x8b (locked bit 2) / +0x24.
usage: check_doortrig.py [area door pad [time]]  (default negotiations_a mini_door1 mini_pad_1 40)"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
area, door, pad = (sys.argv[1:4] if len(sys.argv) > 3 else ('negotiations_a', 'mini_door1', 'mini_pad_1'))
limit = float(sys.argv[4]) if len(sys.argv) > 4 else 40
def gizmo(f, name):
    a = f.read_u32(lt.CUR_AREA); arr = f.read_u32(a + 0x250); n = f.read_u32(a + 0x1cc)
    for k in range(min(n, 500)):
        g = f.read_u32(arr + 4 * k)
        if C.cstr(f, g, 32).lower() == name.lower(): return g
def gpos(f, g):
    sub = f.read_u32(g + 0x20)
    return [f.read_f32(g + 0x10 + 4 * i) for i in range(3)], sub
f = C.start()
aid = C.AREA[area]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(90)
d = gizmo(f, door); p = gizmo(f, pad)
print('door', hex(d or 0), 'pad', hex(p or 0))
if not d or not p: print('RESULT: FAIL (gizmo missing)'); sys.exit(1)
st = lambda g: (f.read_u32(g + 0x24), (f.read_u32(g + 0x88) >> 24) & 0xff)
pos, sub = gpos(f, p); print('pad pos', [round(x, 2) for x in pos], 'sub', hex(sub), 'door', st(d), 'pad', st(p))
f.teleport(pos[0], pos[1] + 0.2, pos[2], hold=1.0)
t0 = time.time(); ok = False
while time.time() - t0 < limit:
    f.teleport(pos[0], pos[1] + 0.2, pos[2], hold=0.3)   # keep P1 on the pad (a player would stand there)
    print('t=%2d door %s pad %s' % (time.time() - t0, st(d), st(p)), flush=True)
    if st(d)[0] != 0 or not (st(d)[1] & 2): ok = True; break
    time.sleep(1)
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL')

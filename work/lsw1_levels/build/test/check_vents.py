"""Issue #26: Negotiations A's wall vents (pan2..pan24, LSW1 type 5) tilt open in place under the Force and throw their
studs out of the wall, as in LSW1.

Before: the converter baked a flight onto 21 vents' animations (pan2..pan21, polySurface14150: LSW1's .for byte b5[1]
read as 'flies off') and gave them the blow-up flag, so a Forced vent flew out of the hallway, dropped to y-200 and was
hidden. Now the vent plays its own swing and stays, and LSW1's record direction is LSW2's stud direction (static +44,
AddForcePickups 0x1a16ec).

Per vent: P1 (a Jedi) faces it and holds circle until its record is done. Then: the studs were paid (AddForcePickups
sets record byte 0 bit 0x8, 0x1a173c) from the record's place (+108, at the vent) along LSW1's direction (static +44);
the vent is still shown (special +0xb8 bit 2) and within 0.6 of where it rests.
usage: python check_vents.py [vent,vent,...]"""
import os, sys, struct, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, special_vis as SV
from door_walk import walk
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
import forcefile
lt = C.lt
VENTS = sys.argv[1].split(',') if len(sys.argv) > 1 else ['pan21', 'pan2', 'polySurface14150', 'pan7']   # all had the flight (pan20: another target near it can take the aim)
B = 0x08804000
L1 = {e['name'].decode(): e for e in forcefile.read_lsw1(open(glob.glob(os.path.join(
    C.ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', 'negotiations_a.for'), recursive=True)[0], 'rb').read())}

f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f.write_u32(S['from_diner'], next(l['id'] for l in C.man['levels'] if 199 in l['areas']))
f.write_u32(lt.NEXT_LEVEL, 199); print('reached', lt.wait_area(f, 199, 300, presses_max=0), flush=True); f.wait_frames(200)
base = U(C.CHARS)                                          # test assist: enemies out of play
for i in range(min(U(C.NCHARS), 64)):
    c = base + i * C.CSTRIDE
    if U(c + 0x208) & 1:
        f.write_u32(c + 0x20c, U(c + 0x20c) & ~1)
        for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, struct.pack('<3f', 0.0, -500.0, 0.0))
a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
rec = {C.cstr(f, U(bp + 200 * i + 8), 20): bp + 200 * i for i in range(bn)}
SP = SV.specials(f)
done = lambda r: struct.unpack('<H', f.read(r + 0x20, 2))[0] & 0x101 != 0
def where(n):
    q = U(SP[n][2] + 0xc4)
    return struct.unpack('<3f', f.read(q + 48, 12)) if 0x08800000 < q < 0x0c000000 else SP[n][1]

def force(n):
    """hold the Force on vent n from the side it faces until its record is done"""
    r = rec[n]; p = SP[n][1]; dr = L1[n]['dir']
    ux, uz = dr[0], dr[2]; l = (ux * ux + uz * uz) ** .5; ux, uz = ux / l, uz / l
    for st, gl in ((1.1, 0.5), (0.8, 0.15), (1.4, 0.9), (0.6, 0.0)):   # a few ways up to it: one faces it
        walk(f, (p[0] + st * ux, p[1] - 0.25, p[2] + st * uz), (p[0] + gl * ux, p[2] + gl * uz), frames=36)
        f.hold('circle')
        for _ in range(40):
            f.wait_frames(6)
            if done(r) or struct.unpack('<H', f.read(r + 0x20, 2))[0] & 2: break
        while struct.unpack('<H', f.read(r + 0x20, 2))[0] & 2 and not done(r): f.wait_frames(6)   # being Forced: finish
        f.hold('circle', False)
        if done(r): break

res = []
for n in VENTS:
    rest = SP[n][1]; d1 = L1[n]['dir']; l = sum(x * x for x in d1) ** .5; d1 = [x / l for x in d1]
    force(n); f.wait_frames(150)
    r = rec[n]; st = U(r + 64)
    now = where(n); shown = U(SP[n][2] + 0xb8) & 2 != 0
    moved = sum((now[k] - rest[k]) ** 2 for k in range(3)) ** .5
    paid = f.read(r, 1)[0] & 8 != 0
    at = struct.unpack('<3f', f.read(r + 108, 12)); off = sum((at[k] - rest[k]) ** 2 for k in range(3)) ** .5
    d2 = struct.unpack('<3f', f.read(st + 44, 12)); dot = sum(d2[k] * d1[k] for k in range(3))
    ok = done(r) and paid and off < 0.8 and dot > 0.99 and shown and moved < 0.6
    res.append(ok)
    print('%-6s done %s paid %s from %.2f off the vent, dir %s (LSW1 %s), shown %s, moved %.2f %s' % (
        n, done(r), paid, off, [round(x, 2) for x in d2], [round(x, 2) for x in d1], shown, moved, 'ok' if ok else 'WRONG'), flush=True)
__import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL')

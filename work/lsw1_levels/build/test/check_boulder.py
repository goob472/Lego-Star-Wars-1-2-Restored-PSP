"""Kashyyyk_D: an AI party member in the Boulders trigger runs BoulderSection: mover target = leader's creature record, speed 1.0, comes to P1."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; v3 = lambda a: struct.unpack('<3f', f.read(a, 12)); P = (-29.84, -1.9, -43.07)
f.write_u32(lt.NEXT_LEVEL, 285); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 285 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.4)
time.sleep(8); p1 = f.player(); ok = lambda p: 0x08800000 <= p < 0x0c000000; arr = U(0x25c558)
pt = [q for q in (U(0x2498dc + 4 * i) for i in range(8)) if ok(q)]; print('party', [hex(x) for x in pt], 'P1', hex(p1), [round(x, 2) for x in v3(p1 + 0x6c)], flush=True)
f.teleport(*P, hold=1.5); time.sleep(1.0); seen = 0; D = []
ai = [c for c in pt if c != p1]
for c in ai:                                  # put the follower inside the trigger too, 1.5 units off
    f.write(c + 0x6c, struct.pack('<3f', P[0] + 1.5, P[1] + 0.2, P[2]))
for k in range(40):
    time.sleep(0.5); row = []
    for c in ai:
        cr = U(c + 4)
        if not ok(cr) or not ok(U(cr + 8)): continue
        st = C.cstr(f, U(U(cr + 8) + 24), 24); lead = U(p1 + 4); m = f.read(cr + 0x1ac, 24) == f.read(lead + 0x13c, 24)
        a, b = v3(c + 0x6c), v3(p1 + 0x6c); d = sum((x - y) ** 2 for x, y in zip(a, b)) ** .5; sp = struct.unpack('<f', f.read(cr + 0x164, 4))[0]
        row.append((st, 'record', m, 'speed', round(sp, 2), 'dist', round(d, 2))); 
        if st == 'BoulderSection': seen += 1; D.append((m, sp, d))
    if k % 4 == 0: print('%.1f' % (k * .5), [round(x, 2) for x in v3(p1 + 0x6c)], row, flush=True)
print('RESULT in state', seen, 'record match', sum(x[0] for x in D), 'speed 1.0', sum(abs(x[1] - 1) < 1e-3 for x in D), 'dist first/last/min', [round(x, 2) for x in (D[0][2], D[-1][2], min(x[2] for x in D))] if D else None, flush=True)
__import__('killmine').killmine()

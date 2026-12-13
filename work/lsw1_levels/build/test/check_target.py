"""Escape from Naboo's blaster targets (#40). PASS/FAIL.

LSW1: the targets are type-11 Force records whose hit bytes say "shot only" (.for v5 bytes Force / melee / shot = 0, 0, 1;
LSW1's hit handler 0x2b5df0 tests them as static +52 bits). Rescue_B's target_a1 (the balcony, area 215) is the trigger
of its obstacle ExitGate (sfx_open HitTarget); Rescue_C's ExitGate (area 216) needs target_a3..a6 on the courtyard wall.
forcefile.convert now carries those bytes into the LSW2 flag bytes (byte 0 Force, 1 melee, 2 shot -> static +0xc bits
1, 2, 4), as TT's own conversions do (Dooku_C blaster targets 0, 0, 1). Bit 4 is what the PSP tests for a bolt to
finish a record (0x1aa97c via 0x1aab9c; the bolt sweep 0x1ab410 mode 1 at 0x1ab614) and for the auto-aim to pick one
(0x1abad4 at 0x1abe94 -> 0x163c08: aim point and pitch). Before, the type template made the targets Force lights: no
aim, and no shot could finish them.
The check: P1 tags a party member with a blaster (triangle) and fires (square) at each target from the given sides.
Control first: with the flags the old conversion gave (Force-able, not shootable) no shot may use any record. Then with
the installed flags: PASS when shots use every record (+0x20 & 0x101) and the gate gizmo plays.
env: TG_AREA (default 215), TG_NAME (default target_a1; a comma list needs all of them: 216 target_a3,target_a4,
target_a5,target_a6), TG_GATE (default ExitGate), TG_DIRS / TG_RADII / TG_FRAMES (sides in eighths of a turn from +x,
distances, frames of fire at each: Rescue_C's targets hang on a wall facing -x, behind the courtyard gates: 4,3,5 at
3.5,5,6.5 for 160), TG_DIAG (where each bolt ended), TG_TRIES (party members to try)."""
import os, sys, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, special_vis as SV
from door_walk import walk
lt = C.lt; f = C.start(); U = f.read_u32
AREA = int(os.environ.get('TG_AREA', '215')); NAMES = os.environ.get('TG_NAME', 'target_a1').split(','); GATE = os.environ.get('TG_GATE', 'ExitGate')
f.write_u32(lt.NEXT_LEVEL, AREA); print('reached', lt.wait_area(f, AREA, 150, presses_max=0), flush=True); f.wait_frames(240)
base = U(C.CHARS); k = 0                                   # test assist: enemies out of play so the shots are not interrupted
for i in range(min(U(C.NCHARS), 64)):
    c = base + i * C.CSTRIDE
    if U(c + 0x208) & 1:
        f.write_u32(c + 0x20c, U(c + 0x20c) & ~1)
        for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, struct.pack('<3f', 0.0, -500.0, 0.0))
        k += 1
print('enemies cleared', k, flush=True)
a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
rec = {C.cstr(f, U(bp + 200 * i + 8), 20): bp + 200 * i for i in range(min(bn, 300))}
n = min(U(a + 0x1cc), 500); gz = [g for g in struct.unpack('<%dI' % n, f.read(U(a + 0x250), 4 * n)) if C.cstr(f, g, 16) == GATE]
SP = SV.specials(f); sp = [SP.get(n) for n in NAMES]
used1 = lambda n: U(rec[n] + 0x20) & 0x101 != 0
used = lambda: all(used1(n) for n in NAMES)
ok_ = lambda x: 0x08800000 <= x < 0x0c000000
gate = lambda: [U(g + 0x24) for g in gz]
DIRS = [int(x) for x in os.environ.get('TG_DIRS', '2,6,0,4,1,3,5,7').split(',')]           # sides, in eighths of a turn from +x
RADII = [float(x) for x in os.environ.get('TG_RADII', '1.5,2.5,3.5').split(',')]
FRAMES = int(os.environ.get('TG_FRAMES', '64'))
SHOOTERS = (93, 72, 71, 74, 73)                            # Captain Panaka, Padme (battle / plain / geo / clawed): blasters
print('targets', NAMES, 'records', [n in rec for n in NAMES], 'pos', [[round(x, 2) for x in q[1]] if q else None for q in sp], 'gate', gate(), flush=True)
ok = all(n in rec for n in NAMES) and None not in sp and len(gz) == 1 and not any(used1(n) for n in NAMES)
PJ = 0x385610                                              # GAMEL1K_projs: 32 bolts x 0x124, +0xfa active, +0xf6 hit id
def fire(n=64):
    """square tapped every 16 frames for n frames; returns the bolts that ended (hit id, last position)"""
    pa = [0] * 32; ph = [None] * 32; pp = [None] * 32; dead = []
    for k in range(n):
        if k % 16 == 0: f.hold('square', True)
        if k % 16 == 8: f.hold('square', False)
        raw = f.read(PJ, 32 * 0x124)
        for i in range(32):
            r = raw[i * 0x124:(i + 1) * 0x124]
            if pa[i] and not r[0xfa]: dead.append((ph[i], tuple(round(x, 1) for x in pp[i])))
            pa[i] = r[0xfa]; ph[i] = struct.unpack_from('<h', r, 0xf6)[0]; pp[i] = struct.unpack_from('<3f', r, 132)
        f.wait_frames(1)
    f.hold('square', False); return dead
def ptype(c): return struct.unpack('<h', f.read(c + 0xf22, 2))[0]
def tag(ty):
    """P1 becomes the party member of character type ty: stand next to it and tap triangle (crowd.py)"""
    for t in range(12):
        cs = [c for c in (U(0x2498dc + 4 * j) for j in range(1, 8)) if ok_(c) and ptype(c) == ty]
        if not cs or ptype(U(0x2498dc)) == ty: break
        x, y, z = struct.unpack('<3f', f.read(cs[0] + 0x6c, 12)); an = t * 2.4
        f.teleport(x + .35 * math.sin(an), y + .03, z + .35 * math.cos(an), hold=0.05)
        f.hold('triangle'); f.wait_frames(6); f.hold('triangle', False); f.wait_frames(30)
    return ptype(U(0x2498dc)) == ty
def attempt():
    """for each target not yet used, from the sides TG_DIRS at the distances TG_RADII: walk up to it (facing it) and fire;
    True once every record is used"""
    for n, q in zip(NAMES, sp):
        p = q[1]
        for d in DIRS:
            if used1(n): break
            for r in RADII:
                ang = d * math.pi / 4; ux, uz = math.cos(ang), math.sin(ang)
                walk(f, (p[0] + (r + 0.5) * ux, p[1] + 0.1, p[2] + (r + 0.5) * uz), (p[0] + r * ux, p[2] + r * uz), frames=24)
                if U(lt.CUR_AREA) != a or lt.area(f) != AREA:
                    print('  left the area at', n, d, r, 'now area', lt.area(f), 'P1', lt.pos(f), flush=True); return False
                e = fire(FRAMES)
                if os.environ.get('TG_DIAG'):
                    print('   %s d%d r%.1f' % (n, d, r), 'P1', tuple(round(x, 1) for x in struct.unpack('<3f', f.read(U(0x2498dc) + 0x6c, 12))),
                          sorted(set(e))[:3], ['%x' % U(rec[m] + 0x20) for m in NAMES], flush=True)
                if used1(n): break
    return used()
hit = ctl = False; who = None
if ok:
    sts = sorted({U(rec[n] + 64) for n in NAMES}); new = [struct.unpack('<H', f.read(st + 12, 2))[0] for st in sts]
    party = [ptype(U(0x2498dc))] + [ptype(c) for c in (U(0x2498dc + 4 * j) for j in range(1, 8)) if ok_(c)]
    shooters = [t for t in party if t in SHOOTERS] + [t for t in party if t not in SHOOTERS]
    print('party', party, 'static flags', ['%x' % v for v in new], flush=True)
    for ty in shooters[:int(os.environ.get('TG_TRIES', '9'))]:
        if not tag(ty): print('  could not tag', ty, flush=True); continue
        old = [v & ~0x6 | 0x41 for v in new]               # control: the flags the old conversion gave (Force-able, byte 6)
        for st, v in zip(sts, old): f.write(st + 12, struct.pack('<H', v))
        attempt(); ctl = not any(used1(n) for n in NAMES)
        for st, v in zip(sts, new): f.write(st + 12, struct.pack('<H', v))
        print('  type', ty, 'with the old flags', ['%x' % v for v in old], 'any used:', not ctl, flush=True)
        if not ctl: break
        if attempt(): hit = True; who = ty; break
        print('  type', ty, 'no hit', flush=True)
    f.wait_frames(120)
print('used', [used1(n) if n in rec else None for n in NAMES], 'by type', who, 'gate', gate(), flush=True)
res = ok and ctl and hit and any(s != 0 for s in gate())
__import__('killmine').killmine()
print('RESULT:', 'PASS' if res else 'FAIL', flush=True)

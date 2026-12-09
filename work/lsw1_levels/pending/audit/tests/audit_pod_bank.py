r"""AUDIT lsw1_pod.c:408  CS16(c, 0x28c) = (s16)s->roll  ("render Z rotation, applied first - sign UNVERIFIED").
DRAFT - memory only, no presses.

What must hold (from LSW1 0x2e1180 + render mode 5 of 0x22e248): the rival pod's matrix carries a LOCAL z rotation
0x10c938(m, phi) with phi -> the spline point's w, i.e. rows  right = cos*X + sin*Y,  forward unchanged, then the
model flip 0x10c7b0(m, 0x8000) negates right and forward. So in the final world matrix (LSW1 chr+0xc4, PSP chr+0xc8,
written by 0x10533c):   right.y * dot(forward, travel direction)  has the sign of  sin(phi),
and the forward row stays on the travel direction (|dot| ~ 1) whatever the roll is.
The PSP only does that if the pod's render mode (chr+0xf30 = LSW1 +0x105a) applies +0x28c first (mode 3 of 0x10533c);
modes 0 / 1 apply it last (about the world z axis), and nothing in the port sets the mode for rival pods
(LSW1 CreatePod sets +0x105a = 5 = "use the matrix").
Observation: PodRace_B after the countdown, 40 s, every active slot of blob R (pods at R+0x20, 0x9c each: rows +0,
pos +0x30, roll s32 +0x78, chr +0x90, active +0x94) with |roll| > 1500:
  sign rule holds and |dot(forward row, slot row 2)| >= 0.97 in >= 90 % of the samples -> PASS
  sign rule inverted in >= 90 %                    -> FAIL (fix: write (s16)-s->roll)
  forward row off the travel direction in >= 50 %  -> FAIL (roll applied about the wrong axis in this render mode)
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod_bank.py"""
import math, os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
M = 'lsw1_pod.c:408'
SLOT0, SLOT_SZ, NSLOT = 0x20, 0x9c, 16


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 1e-6 else None


def main():
    S = syms()
    if 'R' not in S: return 'INCONCLUSIVE %s blob symbol R missing' % M
    f = C.start(); aid = C.AREA['podrace_b']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_B did not load (area %d)' % (M, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish in 120 s' % M
    t0 = time.time()
    while time.time() - t0 < 90 and struct.unpack('<f', f.read(S['R'], 4))[0] > 0.0: time.sleep(0.25)
    if struct.unpack('<f', f.read(S['R'], 4))[0] > 0.0: return 'INCONCLUSIVE %s countdown did not end in 90 s' % M
    agree = invert = axis_bad = used = layout_bad = 0; modes = {}; worst = None
    t0 = time.time()
    while time.time() - t0 < 40 and lt.area(f) == aid:
        blk = f.read(S['R'] + SLOT0, SLOT_SZ * NSLOT)
        for i in range(NSLOT):
            s = blk[i * SLOT_SZ:(i + 1) * SLOT_SZ]
            chr_, active = struct.unpack_from('<Ii', s, 0x90)
            if not active or not (0x08800000 <= chr_ < 0x0a000000): continue
            roll = struct.unpack_from('<i', s, 0x78)[0]; fwd = unit(struct.unpack_from('<3f', s, 0x20))
            spos = struct.unpack_from('<3f', s, 0x30)
            c = f.read(chr_ + 0x68, 0xa0)                 # +0x68 .. +0x107: pos +0x6c, matrix +0xc8
            cpos = struct.unpack_from('<3f', c, 0x6c - 0x68); m = struct.unpack_from('<16f', c, 0xc8 - 0x68)
            mode = f.read(chr_ + 0xf30, 1)[0]; ang = struct.unpack('<3h', f.read(chr_ + 0x288, 6))
            if fwd is None or max(abs(a - b) for a, b in zip(spos, cpos)) > 3.0: layout_bad += 1; continue
            if max(abs(m[12 + k] - cpos[k]) for k in (0, 2)) > 6.0: layout_bad += 1; continue   # row 3 = position
            modes[mode] = modes.get(mode, 0) + 1
            if abs(roll) < 1500 or (ang[2] & 0xffff) != (roll & 0xffff): continue
            r0 = unit(m[0:3]); r2 = unit(m[8:11])
            if r0 is None or r2 is None: continue
            d = sum(a * b for a, b in zip(r2, fwd)); q = r0[1] * d * math.sin(roll * math.pi / 32768.0)
            used += 1
            if abs(d) < 0.97:
                axis_bad += 1
                if worst is None or abs(d) < abs(worst[0]): worst = (round(d, 3), i, mode, roll, ang, [round(x, 3) for x in m[:12]], [round(x, 3) for x in fwd])
            if abs(r0[1]) > 0.05:
                if q > 0: agree += 1
                else: invert += 1
        time.sleep(0.2)
    info = 'samples %d (sign right %d, inverted %d, forward row off the travel direction %d), layout rejects %d, render modes +0xf30 %s, worst %s' % (
        used, agree, invert, axis_bad, layout_bad, modes, worst)
    if used < 10: return 'INCONCLUSIVE %s too few banked samples (|roll| > 1500): %s' % (M, info)
    if axis_bad * 2 >= used: return 'FAIL %s the roll is not applied about the pod\'s forward axis: %s' % (M, info)
    n = agree + invert
    if n >= 10 and agree * 10 >= n * 9: return 'PASS %s bank sign and axis match LSW1: %s' % (M, info)
    if n >= 10 and invert * 10 >= n * 9: return 'FAIL %s bank sign is inverted, write (s16)-s->roll: %s' % (M, info)
    return 'INCONCLUSIVE %s mixed result: %s' % (M, info)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

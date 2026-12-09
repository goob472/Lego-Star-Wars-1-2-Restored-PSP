r"""AUDIT lsw1_pod.c:532 (same value at :694 and :928)  sd = P1 +0x66c assumed to be LSW1 DAT_0054765c.
DRAFT - memory only, no presses.

Static result: DAT_0054765c is NOT a player field. It is +0x2c of the CAMERA's sock record: LSW1 camera 0x5475b0,
record at +0x80 = 0x547630 (0x232c80 -> 0x1f90c8(socks, players, ..., cam+0x80)). PSP twin: camera 0x36ed00 with the
record at +0 (0x107ac8 -> 0xebce8(socks, ..., cam)), so the value is f32 0x36ed2c (sock index s8 0x36ed01).
This run measures how far P1's own value is from it (single player, PodRace_B, 25 s after the countdown):
  same sock index and |P1+0x66c - *0x36ed2c| < 0.25 in every sample -> PASS (P1's value is a harmless stand-in here)
  otherwise -> FAIL (triggers 65 / 85 / 182 / 195 and the mine spacing shift by that much; read 0x36ed2c instead)
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod_sockdist.py"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
M = 'lsw1_pod.c:532'
CAM = 0x0036ed00
P1 = 0x002498dc


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def main():
    S = syms()
    if 'R' not in S: return 'INCONCLUSIVE %s blob symbol R missing' % M
    f = C.start(); aid = C.AREA['podrace_b']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_B did not load (area %d)' % (M, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish in 120 s' % M
    t0 = time.time()                                    # R: countdown f32 +0, elapsed f32 +4
    while time.time() - t0 < 90 and struct.unpack('<f', f.read(S['R'], 4))[0] > 0.0: time.sleep(0.25)
    if struct.unpack('<f', f.read(S['R'], 4))[0] > 0.0: return 'INCONCLUSIVE %s countdown did not end in 90 s' % M
    rows = []; t0 = time.time()
    while time.time() - t0 < 25:
        p1 = f.read_u32(P1)
        if lt.area(f) != aid or p1 < 0x08800000: break
        if f.read(p1 + 0x29b, 1)[0]: break               # P1 died: stop sampling
        a = struct.unpack('<f', f.read(p1 + 0x66c, 4))[0]
        c = struct.unpack('<f', f.read(CAM + 0x2c, 4))[0]
        b = struct.unpack('<f', f.read(p1 + 0x66c, 4))[0]
        ip = struct.unpack('<b', f.read(p1 + 0x641, 1))[0]; ic = struct.unpack('<b', f.read(CAM + 1, 1))[0]
        rows.append((time.time() - t0, a, c, b, ip, ic)); time.sleep(0.2)
    if len(rows) < 20: return 'INCONCLUSIVE %s only %d samples before P1 died / the area changed' % (M, len(rows))
    if max(r[2] for r in rows) - min(r[2] for r in rows) < 1.0 and max(r[1] for r in rows) - min(r[1] for r in rows) < 1.0:
        return 'INCONCLUSIVE %s neither value moved (pod not driving): first %s last %s' % (M, rows[0], rows[-1])
    idx_bad = [r for r in rows if r[4] != r[5]]
    lo = lambda r: min(r[1], r[3]) - 0.25
    hi = lambda r: max(r[1], r[3]) + 0.25
    bad = [r for r in rows if not (lo(r) <= r[2] <= hi(r))]
    d = [r[2] - (r[1] + r[3]) * 0.5 for r in rows]
    info = 'samples %d camera-P1 min %.3f max %.3f, sock index differs in %d, first %s last %s' % (
        len(rows), min(d), max(d), len(idx_bad), tuple(round(x, 3) for x in rows[0]), tuple(round(x, 3) for x in rows[-1]))
    if not bad and not idx_bad: return 'PASS %s P1 +0x66c equals the camera sock value 0x36ed2c here: %s' % (M, info)
    return 'FAIL %s P1 +0x66c is not the camera sock value 0x36ed2c (%d samples off): %s' % (M, len(bad) + len(idx_bad), info)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

r"""AUDIT lsw1_pod.c:208  g_area_time (own timer from l1pod_init) assumed equal to LSW1 DAT_005478a0.
DRAFT - memory only, no presses.

Static result: DAT_005478a0 is the first play timer of 0x2396a8 (+= dt while not paused, zeroed by 0x23a3b8 at area
start). PSP twin: timer record 0x36ecc0 {time, previous, fraction, frames} (0x1d8cf0 -> 0x1d8c90(0x36ecc0) while
0x25c2c4 == 0; zeroed in 0x1149cc right after 0x11080c; same 2.5 s fmod user 0x260fc0 = 0x140ecc).
Observation: PodRace_B, sample blob g_area_time and f32 0x36ecc0 for 25 s from the end of the load.
  |g_area_time - *0x36ecc0| < 0.1 s in every sample -> PASS (own timer is equivalent; LSW1 gates are 1.0 / 3.0 / 6.0 s)
  otherwise -> FAIL (use the engine timer: g_area_time -> *(volatile float *)0x0036ecc0)
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod_area_time.py"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
M = 'lsw1_pod.c:208'
ENGINE_T = 0x0036ecc0


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def main():
    S = syms()
    if 'g_area_time' not in S: return 'INCONCLUSIVE %s blob symbol g_area_time missing' % M
    f = C.start(); aid = C.AREA['podrace_b']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_B did not load (area %d)' % (M, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish in 120 s' % M
    rows = []; t0 = time.time()
    while time.time() - t0 < 25:
        g = struct.unpack('<f', f.read(S['g_area_time'], 4))[0]
        e = struct.unpack('<f', f.read(ENGINE_T, 4))[0]
        g2 = struct.unpack('<f', f.read(S['g_area_time'], 4))[0]      # bracket: both reads are not atomic
        rows.append((time.time() - t0, g, e, g2)); time.sleep(0.25)
    if lt.area(f) != aid: return 'INCONCLUSIVE %s area changed during the sample (now %d)' % (M, lt.area(f))
    if rows[-1][2] - rows[0][2] < 5.0:
        return 'INCONCLUSIVE %s engine timer 0x36ecc0 advanced only %.2f s in 25 s (paused / cut?) first %s last %s' % (
            M, rows[-1][2] - rows[0][2], rows[0], rows[-1])
    # a sample disagrees only if the engine value is outside [g - 0.1, g2 + 0.1]
    bad = [r for r in rows if not (r[1] - 0.1 <= r[2] <= r[3] + 0.1)]
    d = [r[2] - r[1] for r in rows]
    info = 'samples %d engine-own min %.3f max %.3f first (t %.1f own %.3f engine %.3f) last (t %.1f own %.3f engine %.3f)' % (
        len(rows), min(d), max(d), rows[0][0], rows[0][1], rows[0][2], rows[-1][0], rows[-1][1], rows[-1][2])
    if not bad: return 'PASS %s own timer tracks the engine area timer: %s' % (M, info)
    return 'FAIL %s own timer differs from the engine area timer in %d samples: %s' % (M, len(bad), info)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

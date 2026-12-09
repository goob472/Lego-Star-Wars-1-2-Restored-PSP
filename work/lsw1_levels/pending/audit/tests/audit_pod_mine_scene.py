r"""AUDIT lsw1_pod.c:103  AREA_SCENE2 = *(area+0x14c) assumed to be LSW1 *(level+0x1c8).   DRAFT - memory only, no presses.

Static result: LSW1 level+0x1c8 is the scene of stuff\vehicle_things.gsc (0x2521b0), whose PSP twin is the global
u32 0x25c080 (0x127ae8 / 0x110b5c type 3), not area+0x14c (0x1283e4: result of 0x55c88, only for area flag 8).
This run shows what the shipped code really gets in PodRace_A: where the "mine" special handle came from.
  g_mine_h[0] (scene the special was found in) == *(area+0x14c)  -> PASS  (assumption right)
  g_mine_h all 0, or [0] == *(area+0x144) (fallback), or == *(0x25c080) -> FAIL (assumption wrong; mines/Sebulba
  throws are off when all 0)
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod_mine_scene.py"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
M = 'lsw1_pod.c:103'
VTHINGS = 0x0025c080


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def main():
    S = syms()
    if 'g_mine_h' not in S: return 'INCONCLUSIVE %s blob symbol g_mine_h missing' % M
    f = C.start(); aid = C.AREA['podrace_a']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_A did not load (area %d)' % (M, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish in 120 s' % M
    time.sleep(3)
    area = f.read_u32(lt.CUR_AREA)
    s2 = f.read_u32(area + 0x14c); s1 = f.read_u32(area + 0x144); vt = f.read_u32(VTHINGS)
    flags = f.read_u32(f.read_u32(area + 300) + 4)
    h = struct.unpack('<3I', f.read(S['g_mine_h'], 12))
    r = struct.unpack('<f', f.read(S['g_mine_r'], 4))[0] if 'g_mine_r' in S else None
    info = 'area+0x14c %08x area+0x144 %08x vthings %08x area flags %08x g_mine_h %08x %08x %08x g_mine_r %s' % (
        (s2, s1, vt, flags) + h + (r,))
    if not (h[1] or h[2]):
        return 'FAIL %s "mine" special not found at all (mines and Sebulba throws are off): %s' % (M, info)
    if h[0] == s2 and s2 not in (s1, vt): return 'PASS %s mine found in *(area+0x14c): %s' % (M, info)
    if h[0] == s1: return 'FAIL %s mine found only by the area+0x144 fallback, +0x14c is not the scene: %s' % (M, info)
    if h[0] == vt: return 'FAIL %s mine found in the vehicle_things global 0x25c080, not area+0x14c: %s' % (M, info)
    return 'INCONCLUSIVE %s handle scene matches none of the three candidates: %s' % (M, info)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

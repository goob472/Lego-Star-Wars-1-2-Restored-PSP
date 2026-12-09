r"""AUDIT lsw1_pod.c:789 (sniper bolt: which PSP bolt-type field takes LSW1's second float 3.0). DRAFT - not run.

Static result (AUDIT.md): LSW1 0x23cda0(50.0, 3.0, ..., type 6) stores 3.0 in bolt +0xc8 (life term) and takes the
radius 1.0 from 0x3606fc with scale +0xbc = 1.0. PSP 0x1db210 copies type+0x10 -> bolt+0xc8 (speed),
type+0x14 -> bolt+0xcc (= LSW1 +0xc8), type+0x1c -> bolt+0xd0 (radius), type+0x20 -> bolt+0xc0 (radius scale =
LSW1 +0xbc). The port lends type 0 with +0x20 = 3.0, so the bolt gets scale 3.0 / radius 0.375 and life term 2.0.
This script confirms it in the running game (and re-checks after the fix).

Memory only: PodRace_C (225), lap 1. Bolt pool 0x385610, 32 x 0x124: +0xfa in use, +0xfb type, +0xc8 speed,
+0xc0 scale, +0xd0 radius * scale. A sniper bolt is the only type-0 bolt with speed 50.0.
  PASS: scale 1.0 (LSW1 value)     FAIL: scale 3.0 (the 3.0 landed in the radius scale)
No presses. Phase 1 (60 s): nothing is written. Phase 2 (20 s, only if no sniper fired): P1 is held on sniper 0's
centre point (blob g_snp[0].ctr) so that it is in range.
usage (from the project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod2_sniperbolt.py"""
import os, sys, time, struct
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'tools'))
import check_level_end as C
lt = C.lt
TAG = 'lsw1_pod.c:789'
POOL, STRIDE, NSLOT = 0x385610, 0x124, 32


def syms():
    return {l.split()[1]: int(l.split()[0], 16)
            for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def sniper_bolts(f):
    blk = f.read(POOL, STRIDE * NSLOT); out = []
    for i in range(NSLOT):
        r = blk[i * STRIDE:(i + 1) * STRIDE]
        speed, life = struct.unpack('<2f', r[0xc8:0xd0]); scale = struct.unpack('<f', r[0xc0:0xc4])[0]
        rad = struct.unpack('<f', r[0xd0:0xd4])[0]
        if r[0xfb] == 0 and abs(speed - 50.0) < 0.01: out.append((i, r[0xfa], round(scale, 4), round(rad, 4), round(life, 4)))
    return out


def main():
    S = syms()
    for n in ('g_nsnp', 'g_snp', 'R'):
        if n not in S: return 'INCONCLUSIVE %s blob symbol %s missing' % (TAG, n)
    f = C.start(); aid = C.AREA['podrace_c']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_C did not load (area %d)' % (TAG, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish' % TAG
    t0 = time.time(); nsnp = 0
    while time.time() - t0 < 30:
        nsnp = struct.unpack('<i', f.read(S['g_nsnp'], 4))[0]
        if nsnp > 0: break
        time.sleep(0.5)
    if nsnp <= 0: return 'INCONCLUSIVE %s g_nsnp = %d (no Sniper1 spline found: snipers never fire)' % (TAG, nsnp)
    seen = []; t0 = time.time()
    while time.time() - t0 < 60 and not seen:          # phase 1: natural run
        if lt.area(f) != aid: return 'INCONCLUSIVE %s left PodRace_C (area %d)' % (TAG, lt.area(f))
        seen = sniper_bolts(f); time.sleep(0.1)
    if not seen:                                        # phase 2: hold P1 on sniper 0's centre
        ctr = struct.unpack('<3f', f.read(S['g_snp'] + 12, 12)); p1 = f.read_u32(0x2498dc)
        if p1 < 0x08800000: return 'INCONCLUSIVE %s no player 1' % TAG
        t0 = time.time()
        while time.time() - t0 < 20 and not seen:
            for off in (0x6c, 0x90, 0x9c, 0xa8): f.write(p1 + off, struct.pack('<3f', *ctr))
            seen = sniper_bolts(f); time.sleep(0.05)
    if not seen: return 'INCONCLUSIVE %s no type-0 bolt with speed 50 in 80 s (g_nsnp %d)' % (TAG, nsnp)
    i, used, scale, rad, life = seen[0]
    if abs(scale - 1.0) < 0.001:
        return 'PASS %s sniper bolt slot %d: scale +0xc0 = %s, radius +0xd0 = %s, life +0xcc = %s (3.0 is not in the scale)' % (TAG, i, scale, rad, life)
    if abs(scale - 3.0) < 0.001:
        return 'FAIL %s sniper bolt slot %d: scale +0xc0 = 3.0, radius +0xd0 = %s (LSW1: 1.0 x 1.0), life +0xcc = %s: the 3.0 went to the radius scale; lend type+0x14 instead' % (TAG, i, rad, life)
    return 'INCONCLUSIVE %s sniper bolt slot %d: unexpected scale %s radius %s life %s' % (TAG, i, scale, rad, life)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (TAG, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

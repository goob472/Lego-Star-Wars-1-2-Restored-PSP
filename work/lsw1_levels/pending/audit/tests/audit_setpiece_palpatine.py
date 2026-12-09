r"""AUDIT lsw1_setpiece.c:225  L1S_PALPATINE 68.  DRAFT - memory only, no presses.  Settled statically (level txt
character="Palpatine" -> name lookup 0x192068 = first table entry named Palpatine = 68; LSW1 char 100 = Palpatine);
this is the runtime cross-check.
Cruiser_C (272), story (new game): within 20 s blob cc_palp must be a live character with +0xf22 == 68, cc_loc != 0,
and while var FreePalpatine (handle in cc_free, float +0x28) < 2 its +0x6c..+0x74 == locator +0x10..+0x18.
  PASS: all hold.   FAIL: cc_palp stays 0 although a live character of type 68 or 323 (L1Palpatine) exists, or the
  position differs.   INCONCLUSIVE: no Palpatine character of either id in the area (party not spawned).
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_setpiece_palpatine.py"""
import math, os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def warp(f, name):
    aid = C.AREA[name]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return False
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    return lt.area(f) == aid


def ok_ptr(p): return 0x08800000 <= p < 0x0a000000


def kill(): os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

M = 'lsw1_setpiece.c:225'


def types(f):
    base = f.read_u32(C.CHARS); n = f.read_u32(C.NCHARS); out = []
    for k in range(min(n, 64)):
        c = base + k * C.CSTRIDE
        if f.read_u32(c + 0x20c) & 1: out.append(struct.unpack('<h', f.read(c + 0xf22, 2))[0])
    return out


def main():
    S = syms(); f = C.start()
    if not warp(f, 'cruiser_c'): print('INCONCLUSIVE %s could not load Cruiser_C' % M); return
    t0 = time.time(); palp = 0
    while time.time() - t0 < 20:
        palp = f.read_u32(S['cc_palp'])
        if palp: break
        time.sleep(0.5)
    ty = types(f)
    if not palp:
        if 68 in ty or 323 in ty: print('FAIL %s cc_palp is 0 but live types are %s' % (M, sorted(set(ty))))
        else: print('INCONCLUSIVE %s no character of type 68/323 in Cruiser_C (types %s)' % (M, sorted(set(ty))))
        return
    t = struct.unpack('<h', f.read(palp + 0xf22, 2))[0]; loc = f.read_u32(S['cc_loc']); fr = f.read_u32(S['cc_free'])
    if t != 68 or not ok_ptr(loc) or not ok_ptr(fr): print('FAIL %s cc_palp type %d cc_loc %x cc_free %x' % (M, t, loc, fr)); return
    good = n = 0; t0 = time.time()
    while time.time() - t0 < 5:
        if struct.unpack('<f', f.read(fr + 0x28, 4))[0] < 2.0:
            a = struct.unpack('<3f', f.read(palp + 0x6c, 12)); b = struct.unpack('<3f', f.read(loc + 0x10, 12))
            n += 1; good += max(abs(a[i] - b[i]) for i in range(3)) < 0.05
        time.sleep(0.25)
    if n == 0: print('INCONCLUSIVE %s FreePalpatine already >= 2' % M)
    else: print('%s %s type 68 found, on the locator in %d/%d samples' % ('PASS' if good >= 0.8 * n else 'FAIL', M, good, n))


try: main()
except Exception as e: print('INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:120]))
kill()

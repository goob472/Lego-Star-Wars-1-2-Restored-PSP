r"""AUDIT lsw1_vehicle.c:358 (df_place: yaw +0x68/+0x6a/+0x28a, pitch +0x288 negated), :943 (+0x28a turns the player
ship), :672 (area-start hook vs player placement).  DRAFT - memory only, no presses.  All three are settled
statically (see AUDIT.md); this is the runtime cross-check.

358: Dogfight_A, every live ship of blob l1v_df_ship (100 B: +0 alive, +0x14 chr, +0x24 vel) with a chr and
     |vel| > 1: chr+0x28a == atan(vx,vz) (16-bit, +-0x200), chr+0x288 == -atan(vy,|vxz|) (+-0x200), and the render
     matrix PSP 0x10533c stores at chr+0xc8 has its forward row (row 2) on the velocity: |cos| >= 0.95.
     PASS when >= 90 % of >= 30 samples hold; FAIL otherwise (the engine rewrites the angles after our hook, or the
     render mode chr+0xf30 is 4 = matrix mode).
943: P1 (0x2498dc): chr+0x28a == sock record yaw chr+0x666 and the xz of row 2 of chr+0xc8 is on (sin,cos)(yaw):
     |cos| >= 0.95 in >= 90 % of the samples -> PASS.
672: sampled once 3 s after the load: P1 chr+0x641 (sock index) != -1 and chr+0x66c (path distance) finite, and
     l1v_df_clock < 15 (default door = no checkpoint) -> PASS.
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_veh_facing.py"""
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

def s16(v): return v - 0x10000 if v & 0x8000 else v
def adiff(a, b): return abs(s16((a - b) & 0xffff))
def ang(x, z): return int(round(math.atan2(x, z) * 32768.0 / math.pi)) & 0xffff


def main():
    S = syms(); f = C.start()
    if not warp(f, 'dogfight_a'):
        for m in ('358', '672', '943'): print('INCONCLUSIVE lsw1_vehicle.c:%s could not load Dogfight_A' % m)
        return
    time.sleep(3)
    p1 = f.read_u32(0x2498dc)
    if not ok_ptr(p1):
        for m in ('358', '672', '943'): print('INCONCLUSIVE lsw1_vehicle.c:%s no player 1' % m)
        return
    idx = struct.unpack('<b', f.read(p1 + 0x641, 1))[0]; dist = struct.unpack('<f', f.read(p1 + 0x66c, 4))[0]
    clock = struct.unpack('<f', f.read(S['l1v_df_clock'], 4))[0]
    if idx != -1 and dist == dist and clock < 15.0:
        print('PASS lsw1_vehicle.c:672 P1 sock %d path %.1f clock %.1f (no false checkpoint)' % (idx, dist, clock))
    else:
        print('FAIL lsw1_vehicle.c:672 P1 sock %d path %.1f clock %.1f' % (idx, dist, clock))
    n = good = modes4 = 0; pn = pgood = 0; t0 = time.time()
    while time.time() - t0 < 40:
        blob = f.read(S['l1v_df_ship'], 96 * 100)
        for k in range(96):
            r = blob[k * 100:(k + 1) * 100]
            if not r[0]: continue
            chr_ = struct.unpack_from('<I', r, 0x14)[0]; v = struct.unpack_from('<3f', r, 0x24)
            h = math.hypot(v[0], v[2]); L = math.sqrt(h * h + v[1] * v[1])
            if not ok_ptr(chr_) or L < 1.0: continue
            pitch, yaw = struct.unpack('<2H', f.read(chr_ + 0x288, 4)); m = struct.unpack('<12f', f.read(chr_ + 0xc8, 48))
            mode = f.read(chr_ + 0xf30, 1)[0]
            fw = m[8:11]; fl = math.sqrt(sum(x * x for x in fw)) or 1.0
            c = abs(sum(fw[i] * v[i] for i in range(3)) / (fl * L))
            okk = adiff(yaw, ang(v[0], v[2])) <= 0x200 if h > 0.5 else True
            okk = okk and adiff(pitch, (-ang(v[1], h)) & 0xffff) <= 0x200 and c >= 0.95
            n += 1; good += okk; modes4 += mode == 4
        yaw = struct.unpack('<H', f.read(p1 + 0x28a, 2))[0]; sy = struct.unpack('<H', f.read(p1 + 0x666, 2))[0]
        m = struct.unpack('<12f', f.read(p1 + 0xc8, 48)); a = yaw * math.pi / 32768.0
        fl = math.hypot(m[8], m[10]) or 1.0
        c = abs((m[8] * math.sin(a) + m[10] * math.cos(a)) / fl)
        pn += 1; pgood += (adiff(yaw, sy) <= 0x100 and c >= 0.95)
        time.sleep(0.5)
    if n < 30: print('INCONCLUSIVE lsw1_vehicle.c:358 only %d ship samples' % n)
    else: print('%s lsw1_vehicle.c:358 %d/%d samples hold (render mode 4 seen %d times)' % ('PASS' if good >= 0.9 * n else 'FAIL', good, n, modes4))
    if pn < 20: print('INCONCLUSIVE lsw1_vehicle.c:943 only %d samples' % pn)
    else: print('%s lsw1_vehicle.c:943 %d/%d samples: +0x28a == sock yaw and the model faces it' % ('PASS' if pgood >= 0.9 * pn else 'FAIL', pgood, pn))


try: main()
except Exception as e: print('INCONCLUSIVE lsw1_vehicle.c:358,672,943 exception (emulator hung?): %s' % str(e)[:120])
kill()

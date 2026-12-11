"""Podrace section / lap handover: in each area place P1 once on the sock_mid spline shortly before the exit door and
let the pod drive itself through. Assists (test only): hp 4, invulnerability timer, lap timer held. Memory only."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
ROOT = C.ROOT; sys.path.insert(0, os.path.join(ROOT, 'tools', 'harness'))
import splines
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
PTS = {i: splines.find(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'lsw1', 'psc', n + '.psc'), 'sock_mid_00') for i, n in ((224, 'podrace_b'), (225, 'podrace_c'), (226, 'podrace_a'))}
BACK = int(os.environ.get('BACK', 14))
f = C.start(); f.write_u32(lt.NEXT_LEVEL, 224); lt.wait_area(f, 224, 150, presses_max=0)
seq = []; t00 = time.time(); res = 'FAIL'
def lap(): return f.read_u32(S['l1pod_lap'])
def assist(p1):
    f.write(p1 + 0xf35, bytes([4])); f.write(p1 + 0xed0, struct.pack('<f', 10.0))
    if struct.unpack('<f', f.read(S['R'] + 4, 4))[0] > 15.0: f.write(S['R'] + 4, struct.pack('<f', 3.0))
try:
    while time.time() - t00 < float(os.environ.get('SECS', 1500)):
        a = lt.area(f)
        if a in (227, 228, 229): seq.append((a, lap())); print('REACHED outro/status', a, flush=True); res = 'PASS'; break
        if a not in PTS or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5); continue
        t0 = time.time()
        while time.time() - t0 < 60:                      # wait until the pod is released (countdown / camera fly-in)
            p1 = f.read_u32(0x2498dc)
            if p1 > 0x08800000 and struct.unpack('<f', f.read(p1 + 0xd08, 4))[0] > 0.0 and f.read(S['g_death_st'], 1)[0] == 0: break
            time.sleep(0.3)
        time.sleep(3.0); p1 = f.read_u32(0x2498dc); q = PTS[a][-BACK]; q2 = PTS[a][-BACK + 1]
        print('area %d lap %d: place at %s (door side %s)' % (a, lap(), tuple(round(v) for v in q), tuple(round(v) for v in PTS[a][-1])), flush=True)
        seq.append((a, lap()))
        end = time.time() + 0.6
        while time.time() < end:
            for off in (0x6c, 0x90, 0x9c, 0xa8): f.write(p1 + off, struct.pack('<3f', q[0], q[1] + 0.3, q[2]))
            assist(p1)
        t0 = time.time(); moved = False
        while time.time() - t0 < 160:
            p1 = f.read_u32(0x2498dc)
            if lt.area(f) != a or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: moved = True; break
            if p1 > 0x08800000:
                assist(p1)
                if int(time.time() - t0) % 10 == 0:
                    print('   t %.0f pos %s seg %d dead %d death_st %d' % (time.time() - t0, tuple(round(v) for v in struct.unpack('<3f', f.read(p1 + 0x6c, 12))), struct.unpack('<h', f.read(p1 + 0x642, 2))[0], f.read(p1 + 0x29b, 1)[0], f.read(S['g_death_st'], 1)[0]), flush=True); time.sleep(1)
            time.sleep(0.2)
        print('   left area: %s next %#x after %.0f s' % (moved, f.read_u32(lt.NEXT_LEVEL), time.time() - t0), flush=True)
        if not moved: break
        t0 = time.time()
        while time.time() - t0 < 120 and (f.read_u32(lt.NEXT_LEVEL) != 0xffffffff or lt.area(f) in (0, 0xffffffff)): time.sleep(0.5)
except Exception as e: print('EXC', str(e)[:200], flush=True)
print('RESULT', res, 'sequence (area, lap):', seq)
__import__('killmine').killmine()

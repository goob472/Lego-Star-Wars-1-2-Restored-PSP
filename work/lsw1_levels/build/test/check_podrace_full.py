"""Full podrace progression B1->C1->A1->B2->...->A3->outro with memory-only assists (hp top-up, speed factor 1.0).
No button presses. Logs area changes, lap, elapsed, crashes."""
import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
sys.path.insert(0, os.path.join('tools', 'harness'))
import splines
PTS = {i: splines.find('work/lsw1_levels/build/lsw1/psc/%s.psc' % n, 'sock_mid_00') for i, n in ((224, 'podrace_b'), (225, 'podrace_c'), (226, 'podrace_a'))}
t0 = time.time(); last = None; areas = []; g_slow = {224: int(os.environ.get('SLOW_B', 100)), 225: int(os.environ.get('SLOW_C', 999)), 226: int(os.environ.get('SLOW_A', 999))}
try:
    while time.time() - t0 < float(os.environ.get('SECS', 900)):
        p1 = f.read_u32(0x2498dc); a = lt.area(f)
        if p1 > 0x08800000 and a in (224, 225, 226):
            f.write(p1 + 0xf35, bytes([4]))
            f.write(p1 + 0xed0, struct.pack('<f', 10.0))   # assist: invulnerability timer (teleport steps read as wall hits)
            if struct.unpack('<f', f.read(S['R'] + 4, 4))[0] > 20.0: f.write(S['R'] + 4, struct.pack('<f', 5.0))   # assist: the lap timer never runs out
            if struct.unpack('<f', f.read(p1 + 0xd08, 4))[0] > 0.0:
                f.write(p1 + 0xd08, struct.pack('<f', 1.0))
                if struct.unpack('<b', f.read(p1 + 0x641, 1))[0] != -1:      # in a sock: autopilot along it
                    pt = struct.unpack('<3f', f.read(p1 + 0x648, 12)); yaw = struct.unpack('<H', f.read(p1 + 0x666, 2))[0] * 2 * math.pi / 65536
                    cur = struct.unpack('<3f', f.read(p1 + 0x6c, 12))
                    seg = struct.unpack('<h', f.read(p1 + 0x642, 2))[0]; P = PTS[a]
                    q = P[min(max(seg, 0) + 2, len(P) - 1)]          # two points ahead on the area's own sock_mid spline (stays inside the track tube at bends)
                    f.write(p1 + 0x6c, struct.pack('<3f', q[0], cur[1], q[2]))
        st = (a, f.read_u32(S['l1pod_lap']), f.read(S['g_death_st'], 1)[0])
        if os.environ.get('TRACE') and p1 > 0x08800000 and int((time.time() - t0) * 10) % 30 == 0:
            print('   pos %s seg %d frac %.2f d %.1f sockix %d' % (tuple(round(x) for x in struct.unpack('<3f', f.read(p1 + 0x6c, 12))), struct.unpack('<h', f.read(p1 + 0x642, 2))[0],
                  struct.unpack('<f', f.read(p1 + 0x644, 4))[0], struct.unpack('<f', f.read(p1 + 0x66c, 4))[0], struct.unpack('<b', f.read(p1 + 0x641, 1))[0]), flush=True)
        if st != last:
            print('t=%5.1f area %d lap %d death_st %d next %x elapsed %.1f' % ((time.time() - t0,) + st + (f.read_u32(lt.NEXT_LEVEL), struct.unpack('<f', f.read(S['R'] + 4, 4))[0])), flush=True)
            last = st
            if not areas or areas[-1] != a: areas.append(a)
        if a in (227, 228, 229): print('REACHED outro/status', a); break
        time.sleep(0.1)
    print('RESULT areas', areas)
except Exception as e:
    print('RESULT CRASH/HANG', str(e)[:80], 'last', last, 'areas', areas)
__import__('killmine').killmine()

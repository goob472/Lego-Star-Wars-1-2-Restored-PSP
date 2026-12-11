"""PodRace_B natural run, no presses: P1 speed, hits, death -> pod-explode cut -> restart, no crash (90 s)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA[os.environ.get('POD_AREA', 'podrace_b')]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
t0 = time.time(); seen = set(); last = None
try:
    while time.time() - t0 < 100:
        p1 = f.read_u32(0x2498dc)
        st = (f.read(S['g_death_st'], 1)[0], f.read(p1 + 0x29b, 1)[0] if p1 else -1, f.read(p1 + 0xf35, 1)[0] if p1 else -1, lt.area(f))
        pos = struct.unpack('<3f', f.read(p1 + 0x6c, 12)) if p1 else None
        line = 't=%5.1f death_st %d dead %d hp %d area %d elapsed %.1f pos %s' % ((time.time() - t0,) + st + (struct.unpack('<f', f.read(S['R'] + 4, 4))[0], tuple(round(x) for x in pos) if pos else None))
        if S.get('l1pm_last') is not None:
            line += ' | cue last %d ids %s mstate %d cued %d' % (struct.unpack('<i', f.read(S['l1pm_last'], 4))[0], struct.unpack('<4i', f.read(S['l1pm_id'], 16)), struct.unpack('<h', f.read(0x242d00, 2))[0], struct.unpack('<h', f.read(0x242d02, 2))[0])
        if st != last or int(time.time() - t0) % 10 == 0 and abs((time.time() - t0) % 10) < 0.26: print(line, flush=True); last = st
        seen.add(st[0]); time.sleep(0.25)
    print('RESULT alive; death states seen', sorted(seen))
except Exception as e:
    print('RESULT CRASH/HANG', str(e)[:80], 'last', last)
__import__('killmine').killmine()

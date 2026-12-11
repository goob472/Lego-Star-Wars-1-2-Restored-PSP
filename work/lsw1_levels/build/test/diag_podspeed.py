"""PodRace_B P1 speed terms each 2 s (no presses)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
fl = lambda a: struct.unpack('<f', f.read(a, 4))[0]
v3 = lambda a: struct.unpack('<3f', f.read(a, 12))
p1 = f.read_u32(0x2498dc)
cd = f.read_u32(f.read_u32(p1 + 0x64) + 0x20); mv = f.read_u32(p1 + 0xbb0)
print('def +0x10 %.3f +0x40 %.3f +0x44 %.3f  mv %x' % (fl(cd + 0x10), fl(cd + 0x40), fl(cd + 0x44), mv))
last = None
for i in range(20):
    p = v3(p1 + 0x6c); fr = f.read_u32(0x25c0a4)
    sp = (sum((a - b) ** 2 for a, b in zip(p, last)) ** 0.5 / 2.0) if last else 0
    print('t=%2d race_scale %.3f sockspeed %.2f speedf %.3f area_t %.1f vel %s pos %s -> %.2f u/s  wall %d  pad %x stick %.2f'
          % (2 * i, fl(S['g_race_scale']), fl(S['g_sockspeed']), fl(p1 + 0xd08), fl(S['g_area_time']),
             tuple(round(x, 2) for x in v3(p1 + 0x78)), tuple(round(x, 1) for x in p), sp, f.read(p1 + 0xf2e, 1)[0],
             f.read_u32(mv + 4) if mv else 0, fl(mv + 0x2c) if mv else 0), flush=True)
    last = p; time.sleep(2)
__import__('killmine').killmine()

"""PodRace_B: pin P1 at a point (x,y,z) for 25 s; mode pod|nopod (nopod: port's pod code off via g_area). No presses."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
DBGM = int(os.environ.get('POD_DBG', '0'), 0)
mode = sys.argv[1]; pt = tuple(map(float, sys.argv[2].split(',')))
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(6)
if mode == 'nopod': f.write_u32(S['g_area'], 0xfffffffb)
p1 = f.read_u32(0x2498dc); t0 = time.time(); k = 0
f.write_u32(S['l1pod_dbg'], DBGM)
try:
    while time.time() - t0 < 25:
        if mode == 'nopod': f.write_u32(S['g_area'], 0xfffffffb)
        if os.environ.get('POD_HP'): f.write(p1 + 0xf35, bytes([int(os.environ['POD_HP'])]))
        if k % 20 == 0: print('hp', f.read(p1 + 0xf34, 2).hex(), flush=True)
        f.write(p1 + 0x6c, struct.pack('<3f', *pt)); f.write(p1 + 0x78, struct.pack('<3f', 0, 0, 0))
        if k % 20 == 0: print('t=%.1f pos %s' % (time.time() - t0, struct.unpack('<3f', f.read(p1 + 0x6c, 12))), flush=True)
        k += 1; time.sleep(0.05)
    print('RESULT alive', mode, pt, hex(DBGM))
except Exception as e:
    print('RESULT HANG', mode, pt, hex(DBGM), 'after %.1f s' % (time.time() - t0))
__import__('killmine').killmine()

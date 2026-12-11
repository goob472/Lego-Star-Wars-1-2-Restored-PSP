"""Podrace hang bisect: nopace = keep g_pace 0 (no pacemaker arrow glow); nolap = LAP banner records off; none."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
mode = sys.argv[1]; secs = float(sys.argv[2]) if len(sys.argv) > 2 else 60
f = C.start(); aid = C.AREA[os.environ.get('POD_AREA', 'podrace_b')]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True)
t0 = time.time(); last = 0; pin = None
while time.time() - t0 < secs:
    if mode == 'nopace': f.write_u32(S['g_pace'], 0)
    if mode == 'nopod' and time.time() - t0 > 2: f.write_u32(S['g_area'], 0xfffffffb)
    if mode == 'nopodlate' and struct.unpack('<f', f.read(S['R'] + 4, 4))[0] > 1.0: f.write_u32(S['g_area'], 0xfffffffb)
    if mode == 'pinp1':
        p1 = f.read_u32(0x2498dc)
        if p1:
            if pin is None: pin = f.read(p1 + 0x6c, 12)
            f.write(p1 + 0x6c, pin)
    if mode == 'norivals':
        for i in range(16): f.write_u32(S['R'] + 0x20 + i * 0x9c + 0x94, 0)
    if mode == 'nohint': f.write_u32(S['g_hint_shown'], 1)
    if mode == 'nolap':
        for i in range(3): f.write(S['g_lap_rec'] + 16 * i + 0xe, bytes(1))
    if time.time() - last > 5:
        last = time.time()
        print('t=%4.1f area %d elapsed %.2f pace %x' % (time.time() - t0, lt.area(f), struct.unpack('<f', f.read(S['R'] + 4, 4))[0], f.read_u32(S['g_pace'])), flush=True)
    time.sleep(0.05)
print('RESULT alive after %ds' % secs)
__import__('killmine').killmine()

"""Cruiser_C Dooku check (memory only): once DookuFight == 1, take one hit point off Dooku (type 98, +0xf35) every
`step` s; watch the ForceFreeze stand-in (g_ai ff) and DookuFight; PASS when level.scp sets DookuFight = 2."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
step = float(sys.argv[1]) if len(sys.argv) > 1 else 6
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['cruiser_c']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0))
def dooku():
    base = f.read_u32(C.CHARS); n = f.read_u32(C.NCHARS)
    for k in range(min(n, 64)):
        c = base + k * C.CSTRIDE
        if f.read_u32(c + 0x20c) & 1 and (f.read_u32(c + 0xf20) >> 16) & 0xffff == 98: return c
t0 = time.time(); last = None; tl = 0; ok = False
while time.time() - t0 < 300:
    hv = f.read_u32(S['cc'] + 4); fight = f.read_f32(hv + 0x28) if hv else None
    d = dooku(); hp = (f.read_u32(d + 0xf34) >> 8) & 0xff if d else None
    ffs = [(f.read_u32(S['g_ai'] + i * 0x28 + 0x1c) & 0xff) for i in range(24) if f.read_u32(S['g_ai'] + i * 0x28)]
    line = 'fight %s dooku %s hp %s ff %s area %d' % (fight, '%x' % d if d else None, hp, ffs, lt.area(f))
    if line != last: print('t=%3d %s' % (time.time() - t0, line), flush=True); last = line
    if fight == 2.0: ok = True; break
    if fight == 1.0 and d and hp and time.time() - tl > step:
        w = f.read_u32(d + 0xf34); f.write_u32(d + 0xf34, (w & 0xffff00ff) | ((hp - 1) << 8)); tl = time.time()
    time.sleep(0.5)
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL')

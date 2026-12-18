"""PSP gameplay near clip per LSW1 area (issue #115). PASS/FAIL from memory.

lsw1_install.psp_nearclip raises LSW1's gameplay near clip (0.021) to 0.1 on the PSP's 16-bit depth buffer, and to the
value of PSP_NEARCLIP for the areas listed there: Retake_D 0.5, where the raised portcullis gate1 stops 4.6 mm behind the
wall above its archway (one depth step at ~5.5 units with 0.1, at ~12 units with 0.5) and showed through it as a
flickering lattice. Reads the live value (*(0x25e258) + 0x34, set from the area's settings) in play.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_nearclip.py [area=value ...]
default: 235=0.5 (Retake_D) 234=0.1 (Retake_C)
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
want = [(int(a), float(v)) for a, v in (x.split('=') for x in (sys.argv[1:] or ['235=0.5', '234=0.1']))]
res = []
for area, v in want:
    f = C.start(); U = f.read_u32
    try:
        lv = next(l for l in C.man['levels'] if area in l['areas'])
        for k in range(900):
            if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        for k in range(12):
            if U(G(0x25c49c)) != 1 and k > 1: break
            f.press('start'); f.wait_frames(30)
        for k in range(400):
            if f.player() > 0x08800000: break
            f.wait_frames(5)
        f.wait_frames(120)
        nc = struct.unpack('<f', f.read(U(G(0x25e258)) + 0x34, 4))[0] if U(G(0x25e258)) else None
        good = lt.area(f) == area and nc is not None and abs(nc - v) < 1e-4
        print('area %d: near clip %s (want %g) %s' % (lt.area(f), nc, v, 'ok' if good else 'WRONG'), flush=True)
        res.append(good)
    finally:
        __import__('killmine').killmine()
print('PASS' if all(res) else 'FAIL')
sys.exit(0 if all(res) else 1)

"""PSP gameplay near clip per LSW1 area (issue #115). PASS/FAIL from memory.

lsw1_install.psp_nearclip raises LSW1's gameplay near clip (0.021) to 0.1 on the PSP's 16-bit depth buffer, and to the
value of PSP_NEARCLIP for the areas listed there (tools/audit_nearclip.py: where a door, gate, pad, lift or Force piece
comes to rest a few mm from a parallel surface; Retake_D 0.5, where the raised portcullis gate1 stops 4.6 mm behind
the wall above its archway and showed through it as a flickering lattice). Reads the live value (*(0x25e258) + 0x34,
set from the area's settings) in play.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_nearclip.py [area=value ...]
default: every PSP_NEARCLIP area with its value (by the manifest's lsw1_name) and Rescue_B (215) at 0.1. The Diner
(map_e) keeps 0.1 and is not an LSW1 area of the manifest.
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
def table():
    """lsw1_install.PSP_NEARCLIP, read from its source (the installer imports the whole toolchain)."""
    import ast, re
    src = open(os.path.join(HERE, '..', '..', 'tools', 'lsw1_install.py'), encoding='latin-1').read()
    return ast.literal_eval(re.search(r'(?ms)^PSP_NEARCLIP\s*=\s*(\{.*?\})\s*$', src).group(1))
def default():
    ids = {a.get('lsw1_name', '').lower(): a['id'] for a in C.man['areas'] if a.get('kind') == 'play'}
    return ['%d=%g' % (ids[an], v) for an, v in sorted(table().items()) if an in ids] + ['215=0.1']
want = [(int(a), float(v)) for a, v in (x.split('=') for x in (sys.argv[1:] or default()))]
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

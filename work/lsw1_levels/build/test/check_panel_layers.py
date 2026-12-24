"""Issue #24: the droid panels' icons are drawn over the panel's black screen.

A panel's icon (tc14_pic*, r2_pic*) lies on the panel's round screen, and gen_disp.depth_layers gives it a layer rank
so it is drawn in front. tc14_pic4 and r2_pic1 rest collapsed in LSW1 (INST y scale 1e-12; the door animation scales
them to 1), so before the fix they had no faces in the test and lost to the screen in the depth test: blank screens.
This generates the Negotiations_A scene (no emulator) and checks that every part of each icon special has a layer.
usage: python check_panel_layers.py [scene] [icon,icon,...]"""
import os, sys, glob, io, contextlib, struct
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
for v in ('GEN_LOD', 'GEN_DEPTH_LAYERS'): os.environ.pop(v, None)   # the default build's layout (draw 'inst' = INST index)
import gen_disp, nu20

scene = sys.argv[1] if len(sys.argv) > 1 else 'negotiations_a'
icons = sys.argv[2].split(',') if len(sys.argv) > 2 else ['tc14_pic1', 'tc14_pic2', 'tc14_pic3', 'tc14_pic4', 'r2_pic1']
g = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', scene + '.gsc'), recursive=True)[0]
gb = open(g, 'rb').read()
c = {t: (q, s) for t, q, s in nu20.chunks(gb)[0]}
sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gb, sp + 8)[0]; nt = c['NTBL'][0]; inst_of = {}
for k in range(ns):
    inst, no = struct.unpack_from('<II', gb, sp + 16 + k * 80 + 64)
    inst_of[gb[nt + 0xc + no:gb.index(b'\0', nt + 0xc + no)].decode('latin-1')] = inst

got = {}
orig = gen_disp.depth_layers
def spy(insts, parts, draws, mats, *alike):
    r = orig(insts, parts, draws, mats, *alike); got.clear()       # the last run counts (facesplit.still)
    for d in draws:
        got.setdefault(d['inst'], {})[d['part']] = parts[d['part']].get('xrank')
    return r
gen_disp.depth_layers = spy
try:
    with contextlib.redirect_stdout(io.StringIO()):
        gen_disp.gen(gb, scene, src_path=g)
finally:
    gen_disp.depth_layers = orig

ok = True
for nm in icons:
    ranks = got.get(inst_of.get(nm), {})
    good = bool(ranks) and all(ranks.values())
    ok &= good
    print('%-10s instance %s parts %s %s' % (nm, inst_of.get(nm), ranks, 'ok' if good else 'NO LAYER'), flush=True)
print('RESULT:', 'PASS' if ok else 'FAIL')

"""Issues #57 / #56: the depth-layer front guard (LSW1-PSP/tools/gen_disp.py, depth_layers) ties or inverts no layer
pair in any LSW1 scene. No emulator: every LSW1 .gsc is converted in memory, nothing is written.

A layer pair is tied or inverted when depth_layers' front part is not biased above its back part, or a same-object
decal (order_decals pair, drawn after its back) is biased less than its back. The script runs itself with
GEN_GUARD_GAP=0 (no guard) and compares: PASS when the guard adds no such pair in any scene.
Lane tieall of regress_all.sh (two conversions of every scene, each with N=4 processes: about 10 minutes).
usage: python layer_ties_all.py"""
import os, sys, glob, io, contextlib, json, subprocess
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import gen_disp

orig = gen_disp.depth_layers; CAP = []
def capture(insts, parts, draws, mats, *alike):
    r = orig(insts, parts, draws, mats, *alike); CAP.append(parts); return r
gen_disp.depth_layers = capture


def scene(f):
    CAP.clear(); name = os.path.relpath(f, os.path.join(ROOT, 'LSW1-PSP', 'work'))
    with contextlib.redirect_stdout(io.StringIO()): gen_disp.gen(open(f, 'rb').read(), name=os.path.basename(f)[:-4])
    if not CAP: return name, []
    P = CAP[-1]; eff = lambda pi: max(1 if P[pi].get('decal_front') else 0, P[pi].get('xrank', 0))
    return name, sorted([[fr, b] for fr, bs in gen_disp.depth_layers.pairs.items() for b in bs if eff(b) >= eff(fr)] +
                        [[fr, b, 'd'] for b, p in enumerate(P) for fr in p.get('dfronts', ()) if eff(b) > eff(fr)])


def ties():
    files = sorted(glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', '*.gsc'), recursive=True), key=os.path.getsize, reverse=True)
    with Pool(int(os.environ.get('N', 4))) as p: return dict(sorted(p.imap_unordered(scene, files)))


if __name__ == '__main__':
    if os.environ.get('TIES_ONLY'):
        print('TIES', json.dumps(ties())); sys.exit(0)
    env = dict(os.environ, GEN_GUARD_GAP='0', TIES_ONLY='1')
    p = subprocess.Popen([sys.executable, os.path.abspath(__file__)], env=env, stdout=subprocess.PIPE, text=True)
    mine = ties()
    base = json.loads(next(l for l in p.communicate()[0].splitlines() if l.startswith('TIES '))[5:])
    new = fixed = 0
    for k in sorted(mine):
        A = {tuple(x) for x in base.get(k, [])}; B = {tuple(x) for x in mine[k]}
        if B - A: print('  %-50s WRONG %d new: %s' % (k, len(B - A), sorted(B - A)[:5]))
        new += len(B - A); fixed += len(A - B)
    print('scenes %d, pairs tied by the guard %d, tied pairs it separates %d' % (len(mine), new, fixed))
    print('RESULT', 'PASS' if mine and not new else 'FAIL')

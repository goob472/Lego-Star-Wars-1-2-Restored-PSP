"""Issue #113: LSW1 vents (teleport_start blocks) after gen_disp.vent_splines. PASS/FAIL, no emulator.

For every LSW1 area .txt with teleport blocks, the spline each block names is read from the area's .gsc (whose SST0 is
what build_scene copies into the .psc) and rewritten as build_scene does. Lists every vent spline before and after and
checks: 4 points (a name the scene lacks is listed, not failed: neither game makes a record for it, e.g. Dooku_B);
the PSP's walks p0 -> p1 and p2 -> p3 are at most VENT_EPS long and level; p0 / p3 stay where LSW1 has them except
for the VENT_MARGIN entries (moved out by exactly the margin); the SST0 chunk keeps its size; nothing else in the scene
changes. With a built .psc directory as the 2nd argument, also checks the built scenes hold the
rewritten points.
Entry test (both games, LSW1 finder 0x275558 / PSP 0x15fe50): squared 3D distance from the character's centre (feet
+ half its height: 0.21 for young Anakin) to p0 or p3, below range^2 (block range=, record +8 with flag 2) or else
below (2 x radius)^2 (0.2 for young Anakin). No height window. Listed per vent; checked: the rewrite keeps the end
heights (so the entry distance is LSW1's), and a VENT_MARGIN end (moved out sideways) needs a range= that still
reaches a character standing at the old end.
  tools/venv/Scripts/python.exe work/lsw1_levels/tools/audit_vent_splines.py [LSW1 levels dir] [built psc dir]
"""
import glob, math, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import gen_disp
from nu20 import chunks

src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels')
built = sys.argv[2] if len(sys.argv) > 2 else None
EPS = gen_disp.VENT_EPS
DEFAULT_REACH = 0.2     # no range=: 2 x radius (young Anakin 0.1, LSW1 chars/anakin_boy radius=0.1)


def vent_ranges(txt):
    """{spline name: largest range= of the teleport_start blocks naming it, or None}; two blocks may share a spline
    (Factory_B: one without range=, one with range=1.0) and the finder takes either"""
    import re
    t = re.sub(r'//[^\n]*', '', open(txt, 'rb').read().decode('latin-1')); out = {}
    for m in re.finditer(r'teleport_start(.*?)teleport_end', t, re.S | re.I):
        n = re.search(r'\bspline\s*=\s*"([^"]*)"', m.group(1), re.I)
        r = re.search(r'\brange\s*=\s*([-0-9.]+)', m.group(1), re.I)
        if not n: continue
        v = float(r.group(1)) if r else None
        old = out.get(n.group(1), None)
        out[n.group(1)] = v if old is None else (old if v is None else max(old, v))
    return out


bad = []; nspl = 0
fmt = lambda P: ' '.join('(%.3f,%.3f,%.3f)' % tuple(p) for p in P)
for txt in sorted(glob.glob(os.path.join(src, '**', '*.txt'), recursive=True)):
    names = gen_disp.vent_spline_names(txt)
    gsc = os.path.splitext(txt)[0] + '.gsc'
    if not names or not os.path.exists(gsc): continue
    area = os.path.splitext(os.path.basename(txt))[0].lower()
    gb = open(gsc, 'rb').read()
    out, changes = gen_disp.vent_splines(gb, gsc, log=lambda *a: None)
    c0 = {t: (p, s) for t, p, s in chunks(gb)[0]}; c1 = {t: (p, s) for t, p, s in chunks(out)[0]}
    if len(out) != len(gb) or c0['SST0'] != c1['SST0']: bad.append('%s: SST0 or scene size changed' % area)
    sp = gen_disp.sst0_splines(gb)
    diff = [i for i in range(len(gb)) if gb[i] != out[i]] if len(out) == len(gb) else []
    lo = min(q for q, k in sp.values()); hi = max(q + 12 * k for q, k in sp.values())
    if any(not lo <= i < hi for i in diff): bad.append('%s: bytes outside the splines changed' % area)
    done = {n for n, P, N in changes}
    rng = vent_ranges(txt)
    print('%s (%s)' % (area, ', '.join(names)))
    for n in names:
        if n not in sp:      # LSW1 0x29ec18 and PSP 0x19834c both make no record: no vent in either game
            print('  %s: not in the scene (no record in either game)' % n); continue
        if n not in done:
            print('  %s: %d points, left alone' % (n, sp[n][1]))
            bad.append('%s %s: not rewritten' % (area, n)); continue
    for n, P, N in changes:
        nspl += 1; m = gen_disp.VENT_MARGIN.get((area, n.lower()), 0.0)
        w1 = math.dist(N[0], N[1]); w2 = math.dist(N[3], N[2])
        e0 = math.dist(P[0], N[0]); e3 = math.dist(P[3], N[3])
        ok = (w1 <= EPS + 1e-4 and w2 <= EPS + 1e-4 and abs(N[0][1] - N[1][1]) < 1e-5
              and abs(N[3][1] - N[2][1]) < 1e-5 and abs(e0 - m) < 1e-4 and abs(e3 - m) < 1e-4)
        reach = rng.get(n) or DEFAULT_REACH
        same_y = abs(N[0][1] - P[0][1]) < 1e-5 and abs(N[3][1] - P[3][1]) < 1e-5
        reach_ok = m == 0.0 or reach > m + DEFAULT_REACH     # +0.2: allowance for the centre-to-end height (3D test)
        print('  %-12s entry reach %.2f (%s), end heights %s%s' % (
            n, reach, 'range=' if rng.get(n) else 'no range=: 2 x radius', 'kept' if same_y else 'CHANGED',
            '' if reach_ok else ', margin %.2f OUT OF REACH' % m))
        if not same_y: bad.append('%s %s: end heights changed' % (area, n))
        if not reach_ok: bad.append('%s %s: margin out of entry reach' % (area, n))
        print('  %-12s before %s' % ('', fmt(P)))
        print('  %-12s after  %s' % ('', fmt(N)))
        print('  %-12s walks %.3f / %.3f (were %.2f / %.2f), ends moved %.3f / %.3f (margin %.2f) %s' % (
            '', w1, w2, math.dist(P[0], P[1]), math.dist(P[3], P[2]), e0, e3, m, 'ok' if ok else 'WRONG'))
        if not ok: bad.append('%s %s: wrong points' % (area, n))
        if built:
            psc = os.path.join(built, area + '.psc')
            if os.path.exists(psc):
                pb = open(psc, 'rb').read(); q = gen_disp.sst0_splines(pb).get(n)
                got = [struct.unpack_from('<3f', pb, q[0] + 12 * i) for i in range(4)] if q and q[1] == 4 else None
                same = got is not None and all(math.dist(got[i], N[i]) < 1e-4 for i in range(4))
                print('  %-12s built  %s %s' % ('', fmt(got) if got else '-', 'ok' if same else 'NOT REWRITTEN'))
                if not same: bad.append('%s %s: built scene not rewritten' % (area, n))
print('%d vent splines' % nspl)
for b in bad: print('FAIL', b)
print('RESULT:', 'PASS' if nspl and not bad else 'FAIL')
sys.exit(0 if nspl and not bad else 1)

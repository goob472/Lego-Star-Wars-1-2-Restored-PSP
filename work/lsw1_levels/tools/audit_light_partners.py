"""Issue #101: every Force light's partner gets its lights' depth rank. PASS/FAIL, no emulator.

LSW1's shooting targets and light switches are Force lights (.for type 11). Once one is done the engine draws its
partner (the light's name up to its first '_' + "b": target_a1 -> target_b) at the light's own matrix, so the partner
must win over whatever the light lies on exactly as the light does. gen_disp.light_partners pairs them and _gen_core
gives the partner the highest depth rank (DECAL_ZBIAS layers) of its lights.

For each LSW1 scene whose .for has type-11 records: run gen_disp on it (into a temporary file) and check every pair:
every partner part has at least the rank of its lights' parts of the same material, and a decal on a partner part at
least that part's rank; the parts lying on a partner part (depth_layers.pairs) still rank above it. Lists each pair with
its ranks before and after, so the levels the fix changes can be read off ("raised").
  tools/venv/Scripts/python.exe work/lsw1_levels/tools/audit_light_partners.py [LSW1 levels dir]
"""
import contextlib, glob, io, os, struct, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
os.chdir(os.path.join(ROOT, 'LSW1-PSP'))                     # install_lsw1_levels reads work/ relative to LSW1-PSP
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import forcefile, gen_disp
import install_lsw1_levels as I

src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels')
cap = {}
core = gen_disp._gen_core
def spy(name, objs, insts, mats, parts, obj_parts, norm, specs):
    cap.update(insts=insts, parts=parts, obj_parts=obj_parts)
    return core(name, objs, insts, mats, parts, obj_parts, norm, specs)
gen_disp._gen_core = spy

rank = lambda p: max(1 if p.get('decal_front') else 0, p.get('xrank', 0))
bad = []; npairs = 0; scenes = 0
tmp = os.path.join(tempfile.gettempdir(), 'audit_light_partners.psc')
for g in sorted(glob.glob(os.path.join(src, '**', '*.gsc'), recursive=True)):
    fp = os.path.splitext(g)[0] + '.for'
    if not os.path.exists(fp): continue
    d = open(fp, 'rb').read()
    if len(d) <= 8 or d[0] <= 6 or not any(e['type'] == 11 for e in forcefile.read_lsw1(d)): continue
    scenes += 1; cap.clear()
    with contextlib.redirect_stdout(io.StringIO()): gen_disp.build_scene(g, I.TEMPLATE, tmp)
    P, OP, IN = cap['parts'], cap['obj_parts'], cap['insts']
    raised = dict(getattr(gen_disp.gen, 'light_ranks', ()))
    for pi, lis in gen_disp.gen.light_pairs:
        npairs += 1
        want = max([rank(P[q]) for li in lis for q in OP[IN[li]['obj']]] or [0])
        have = max([rank(P[q]) for q in OP[IN[pi]['obj']]] or [0])
        was, now = gen_disp.gen.light_partner_ranks.get(pi, (None, None))
        st = 'ok' if have >= want else 'LOW'
        lm = {}
        for li in lis:
            for q in OP[IN[li]['obj']]: lm[P[q]['mat']] = max(lm.get(P[q]['mat'], 0), rank(P[q]))
        pq = OP[IN[pi]['obj']]
        for q in pq:                                   # each part at least the light's part of its material
            if P[q]['mat'] in lm and rank(P[q]) < lm[P[q]['mat']]:
                st = 'LOW part %d mat %d: %d < %d' % (q, P[q]['mat'], rank(P[q]), lm[P[q]['mat']])
            for fr in P[q].get('dfronts', ()):           # a decal on a partner part at least its rank
                if fr in pq and rank(P[fr]) < rank(P[q]): st = 'DECAL part %d below base %d' % (fr, q)
        if st != 'ok': bad.append((os.path.basename(g), pi))
        print('%-16s partner inst %4d  lights %-24s rank %d (lights %d)%s %s' % (os.path.basename(g), pi, ','.join(map(str, lis))[:24], have, want,
              (' raised %s -> %s' % (was, now)) if pi in raised else '', st))
        if have < want: bad.append((os.path.basename(g), pi))
        # the shift keeps every layer order on the partner: parts lying on its parts stay above them
        pp = set(OP[IN[pi]['obj']])
        for fr, backs in getattr(gen_disp.depth_layers, 'pairs', {}).items():
            for b in backs & pp:
                if rank(P[fr]) <= rank(P[b]) and rank(P[b]) < 4:
                    print('%-16s part %d lies on partner part %d but ranks %d <= %d TIE' % (os.path.basename(g), fr, b, rank(P[fr]), rank(P[b])))
                    bad.append((os.path.basename(g), pi))
try: os.remove(tmp)
except OSError: pass
print('scenes with Force lights %d, light partners %d, too low %d' % (scenes, npairs, len(bad)))
print('PASS' if scenes and not bad else 'FAIL')
sys.exit(0 if scenes and not bad else 1)

"""Audit: run gen_disp's scene parse + decal handling on every LSW1 scene the installer converts and report every
part whose vertices the converter MOVES away from LSW1's positions (floating geometry). No game, no screenshots.
usage (cwd = LSW1-PSP): python -I ../work/lsw1_levels/tools/audit_geom_moves.py [out.json]"""
import os, sys, json, glob
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import gen_disp, struct
from multiprocessing import Pool
REAL_OD = gen_disp.order_decals

def one(g):
    import io, contextlib
    res = dict(scene=g, moved=[])
    orig = {}
    real_od = REAL_OD
    def od(parts, obj_parts, mats):
        before = [[list(v[:3]) for st in p['strips'] for v in st] for p in parts]
        real_od(parts, obj_parts, mats)
        for i, p in enumerate(parts):
            after = [list(v[:3]) for st in p['strips'] for v in st]
            if after and after != before[i]:
                d = max(sum((a[k] - b[k]) ** 2 for k in range(3)) ** .5 for a, b in zip(after, before[i]))
                res['moved'].append(dict(part=i, obj=p['obj'], mat=p['mat'], grp=mats[p['mat']]['group'],
                                         blend=mats[p['mat']]['blend'], mm=round(d * 1000, 2), nv=len(after)))
        res['stats'] = getattr(real_od, 'stats', None)
    gen_disp.order_decals = od
    gen_disp._gen_core = lambda **k: b''
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            gen_disp.gen(open(g, 'rb').read(), name=os.path.basename(g))
    except Exception as e:
        res['error'] = repr(e)
    return res

if __name__ == '__main__':
    scenes = sorted(glob.glob('work/lsw1/levels/**/*.gsc', recursive=True))
    if os.environ.get('AUDIT_ONLY'): scenes = [g for g in scenes if os.path.basename(g)[:-4] in os.environ['AUDIT_ONLY'].split(',')]
    with Pool(int(os.environ.get('AUDIT_JOBS', os.cpu_count()))) as p:
        R = p.map(one, scenes)
    out = sys.argv[1] if len(sys.argv) > 1 else 'geom_moves.json'
    json.dump(R, open(out, 'w'), indent=1)
    tot = [m for r in R for m in r['moved']]
    print('scenes %d, errors %d, moved parts %d (>=10 mm: %d, 3-10 mm: %d, <3 mm: %d)' % (
        len(R), sum('error' in r for r in R), len(tot), sum(m['mm'] >= 10 for m in tot),
        sum(3 < m['mm'] < 10 for m in tot), sum(m['mm'] <= 3 for m in tot)))
    for r in R:
        big = [m for m in r['moved'] if m['mm'] >= 10]
        if big or 'error' in r: print(os.path.basename(r['scene']), r.get('error', ''), r.get('stats'), 'big moves', len(big), 'max', max([m['mm'] for m in big] or [0]))

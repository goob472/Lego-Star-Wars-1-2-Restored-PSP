"""Batch-convert every LSW1 PS2 character (.ghg) to a PSP .phg (build/lsw1chars/<rel path>.phg)."""
import sys, os, glob, traceback, json
sys.path.insert(0, os.path.dirname(__file__))
import ghg2phg
src = 'work/lsw1/chars'; dst = 'build/lsw1chars'
ok = []; bad = []
for f in sorted(glob.glob(src + '/**/*.ghg', recursive=True)):
    rel = os.path.relpath(f, src)[:-4] + '.phg'
    try:
        b, info = ghg2phg.convert(open(f, 'rb').read(), os.path.basename(f))
        o = os.path.join(dst, rel); os.makedirs(os.path.dirname(o), exist_ok=True); open(o, 'wb').write(b)
        ok.append((rel, len(b), info.get('live'), info.get('bones')))
    except Exception as e:
        bad.append((rel, repr(e)[:160], traceback.extract_tb(e.__traceback__)[-1].lineno))
json.dump(dict(ok=ok, bad=bad), open(dst + '/report.json', 'w'), indent=1)
print('converted', len(ok), 'failed', len(bad))
from collections import Counter
print(Counter((b[1][:60], b[2]) for b in bad).most_common(15))

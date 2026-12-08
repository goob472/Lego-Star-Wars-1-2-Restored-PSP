r"""Retarget the Diner's map_e doors to the manifest's area names (runs AFTER diner_install.py).

diner_install.py leaves the map_e door targets as LSW1 spells them (level="negotiations_a", "gungan_a", ... "maul_a",
"dooku_b", "vader_a", "bonus_a"). New areas carry the LSW1 name except where it collides with an LSW2 area name
(Bonus_*: manifest name L1Bonus_*), so only those doors change today; the mapping is read from the manifest, nothing is
hard-coded. Patched COPIES are produced (diner build files are never edited in place); put them LAST in add_files.py's
list (lsw1_install.py does this itself when given --diner, via pairs_lsw1.txt).

  python -I ..\work\lsw1_levels\tools\diner_retarget.py <diner out dir> <outdir> [manifest.json]
    -> <outdir>\files\...  <outdir>\pairs_diner_retarget.txt
Doors whose target is not a manifest area (native Maul/Dooku/Vader areas, which keep LSW2's own names) are listed.
"""
import os, re, sys, json
sys.dont_write_bytecode = True
BS = chr(92)
AREA_DIR = 'levels/episode_iv/ending/episode4ending_a'
AREA = 'episode4ending_a'
LV = re.compile(r'(?im)^(\s*(?:other_)?level\s*=\s*")([^"]+)(")')


def mapping(man):
    return {a['lsw1_name'].lower(): a['name'].lower() for a in man['areas']}


def retarget_dir(diner, man, ren=None):
    """-> [(archive rel path, new bytes, report)] for the Diner files that change."""
    m = mapping(man); out = []; left = set(); root = os.path.join(diner, 'files', *AREA_DIR.split('/'))
    t = os.path.join(root, AREA + '.txt')
    if not os.path.exists(t): print('  diner_retarget: %s missing (diner_install not run?)' % t); return out
    s = open(t, 'rb').read().decode('latin-1'); n = [0]

    def sub(mm):
        tgt = mm.group(2).lower()
        if tgt == AREA or tgt == 'map_e': return mm.group(0)
        if tgt in m:
            if m[tgt] != tgt: n[0] += 1
            return mm.group(1) + m[tgt] + mm.group(3)
        left.add(tgt); return mm.group(0)
    s2 = LV.sub(sub, s)
    if s2 != s: out.append((AREA_DIR + '/' + AREA + '.txt', s2.encode('latin-1'), '%d door targets renamed' % n[0]))
    if ren:        # script names / other references inside the Diner's ai scripts
        rx = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(re.escape(k) for k in ren) + r')(?![A-Za-z0-9_])', re.I)
        for f in sorted(os.listdir(os.path.join(root, 'ai'))) if os.path.isdir(os.path.join(root, 'ai')) else []:
            if f.endswith(('.scp', '.txt')):
                d = open(os.path.join(root, 'ai', f), 'rb').read().decode('latin-1'); d2 = rx.sub(lambda mm: ren[mm.group(1).lower()], d)
                if d2 != d: out.append((AREA_DIR + '/ai/' + f, d2.encode('latin-1'), 'script names renamed'))
    if left: print('  diner_retarget: door targets not in the manifest (native LSW2 areas or LSW1-only): %s' % sorted(left))
    if not out: print('  diner_retarget: no door names change (all manifest names = LSW1 names)')
    return out


if __name__ == '__main__':
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    diner, outd = sys.argv[1], sys.argv[2]
    mf = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'manifest.json')
    man = json.load(open(mf))
    ren = {a['lsw1_name'].lower(): a['name'].lower() for a in man['areas'] if a['lsw1_name'].lower() != a['name'].lower()}
    pr = []
    for rel, data, rp in retarget_dir(diner, man, ren):
        p = os.path.join(outd, 'files', rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pr.append('%s=%s' % (rel.replace('/', BS), os.path.abspath(p))); print(rel, rp)
    open(os.path.join(outd, 'pairs_diner_retarget.txt'), 'w').write('\n'.join(pr) + '\n')

"""Pick an LSW2 template (skeleton + animation folder) for every LSW1 character by bone-name overlap."""
import sys, os, glob, struct, json
sys.path.insert(0, os.path.dirname(__file__))
import ghg2phg, fpk
BS = chr(92)


def names(g):
    return [n.split('|')[-1].lower() for n in ghg2phg.bone_names(g)]


def registry():
    """LSW2 registered characters: lower-case name -> (folder path as in charstxt.fpk, exact txt name)."""
    reg = {}
    for e in fpk.read(open('work/lsw2psp/chars/charstxt.fpk', 'rb').read())['files']:
        parts = e['name'].split(BS)
        reg[parts[-1][:-4].lower()] = (BS.join(parts[:-1]), parts[-1][:-4])
    return reg


def main():
    T = {}
    for f in glob.glob('work/lsw2ps2/chars/**/*.ghg', recursive=True):
        g = open(f, 'rb').read()
        try:
            T[os.path.relpath(f, 'work/lsw2ps2/chars').replace(BS, '/')] = names(g)
        except Exception:
            pass
    reg = registry()
    out = {}
    for f in sorted(glob.glob('work/lsw1/chars/**/*.ghg', recursive=True)):
        rel = os.path.relpath(f, 'work/lsw1/chars').replace(BS, '/')
        base = os.path.basename(f)[:-4].lower()
        g = open(f, 'rb').read(); sn = names(g)
        best = None
        for t, tn in T.items():
            tb = os.path.basename(t)[:-4].lower()
            if tb not in reg:
                continue
            miss = len([n for n in sn if n not in tn]); extra = len([n for n in tn if n not in sn])
            score = (tb == base and miss <= 1, -miss, -extra)
            if best is None or score > best[0]:
                best = (score, t, miss, extra)
        out[rel] = dict(template=best[1], same_name=best[0][0], missing=best[2], extra=best[3], nbones=len(sn))
    json.dump(out, open('build/lsw1chars/templates.json', 'w'), indent=1)
    good = [k for k, v in out.items() if v['missing'] <= 1]
    print('LSW1 chars', len(out), 'templated with <=1 missing bone', len(good),
          'same-name', sum(v['same_name'] for v in out.values()))
    for k, v in out.items():
        if v['missing'] > 1:
            print('  poor:', k, v)


if __name__ == '__main__':
    main()

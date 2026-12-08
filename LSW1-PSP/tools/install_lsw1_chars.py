"""Install converted LSW1 characters into the LSW2 PSP archive layout.

For every LSW1 .ghg with a good LSW2 template (tools/char_templates.py, <=1 unmatched bone, both >= MINB bones):
  * same name as the template  -> the LSW2 model file is replaced (mesh re-bound onto LSW2's skeleton)
  * otherwise                  -> a variant in the template's folder: <name>.phg, <name>.txt (txt_file= template
                                  plus the LSW1 layer lines), <name>.fpk (copy of the template folder's anim pack),
                                  and a registry entry in chars/charstxt.fpk.
Outputs build/lsw1chars/install/... and build/lsw1chars/pairs.txt (archive name=path lines for pack.py).
Characters without a usable template are listed in build/lsw1chars/pending.json (need their own skeleton + anims).
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import ghg2phg, fpk, char_templates
from ttdat import TTDat
BS = chr(92)
MINB = 10
OUT = 'build/lsw1chars/install'


def main():
    T = json.load(open('build/lsw1chars/templates.json'))
    reg = char_templates.registry()
    dat = TTDat('work/lsw2_pspdat.dat'); names = {n: i for i, n in enumerate(dat.names)}
    reg_fpk = fpk.read(open('work/lsw2psp/chars/charstxt.fpk', 'rb').read())
    files = {f['name'].lower(): f for f in reg_fpk['files']}
    pairs = {}; pending = {}; done = []

    def put(arc, data):
        p = os.path.join(OUT, arc.replace('/', os.sep)); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[arc] = p

    for rel, v in sorted(T.items()):
        name = os.path.basename(rel)[:-4].lower()
        tb = os.path.basename(v['template'])[:-4].lower()
        tgt = open('work/lsw2ps2/chars/' + v['template'], 'rb').read()
        tn = len(ghg2phg.bone_names(tgt))
        if v['missing'] > 1 or v['nbones'] < MINB or tn < MINB:
            pending[rel] = v; continue
        if name in reg and name != tb:          # name taken by another LSW2 character: replace that one instead
            pending[rel] = dict(v, reason='name collision with ' + reg[name][0]); continue
        if name != tb and not os.path.exists('work/lsw1/chars/' + rel[:-4] + '.txt'):
            pending[rel] = dict(v, reason='no LSW1 txt (unused model)'); continue
        folder, tname = reg[tb]
        arcdir = folder.replace(BS, '/').lower()
        g = open('work/lsw1/chars/' + rel, 'rb').read()
        b, info = ghg2phg.convert(g, name, tgt)
        put(arcdir + '/' + name + '.phg', b)
        if name != tb:
            lsw1txt = open('work/lsw1/chars/' + rel[:-4] + '.txt', 'rb').read().decode('latin-1')
            layers = [l.strip() for l in lsw1txt.splitlines() if l.strip().lower().startswith('layers_')]
            txt = ('txt_file="%s"\r\n\r\n' % tname + '\r\n'.join(layers) + '\r\n').encode('latin-1')
            put(arcdir + '/' + name + '.txt', txt)
            tf = arcdir + '/' + tname.lower() + '.fpk'
            if tf in names:
                put(arcdir + '/' + name + '.fpk', dat.raw(names[tf]))
            files[(folder + BS + name + '.txt').lower()] = dict(name=folder + BS + name + '.txt', data=txt)
        done.append((rel, arcdir + '/' + name, 'replace' if name == tb else 'variant of ' + tname, info['live']))
    # registry: TT keeps it sorted by name, descending
    regs = sorted(files.values(), key=lambda f: f['name'].upper(), reverse=True)
    put('chars/charstxt.fpk', fpk.write([dict(name=f['name'], data=f['data']) for f in regs], reg_fpk['x']))
    open('build/lsw1chars/pairs.txt', 'w').write('\n'.join('%s=%s' % kv for kv in sorted(pairs.items())) + '\n')
    json.dump(pending, open('build/lsw1chars/pending.json', 'w'), indent=1)
    json.dump(done, open('build/lsw1chars/installed.json', 'w'), indent=1)
    print('installed', len(done), '(replace %d, variant %d)' % (sum(d[2] == 'replace' for d in done),
                                                              sum(d[2] != 'replace' for d in done)),
          'pending', len(pending), 'archive files', len(pairs))


if __name__ == '__main__':
    main()

"""Install LSW1 characters natively: own skeleton, original LSW1 animations (.ani version 2 is still accepted by
LSW2's engine, loaded under the .an3 name), LSW1 .bsa, LSW1 .txt, an animation .fpk and a charstxt.fpk registry entry.

usage: install_lsw1_native.py [name ...]     (no names = every LSW1 character)
Outputs build/lsw1native/files/... + build/lsw1native/pairs.txt (pack.py list) + report.json.
LSW2 registry entries with the same character name are replaced (removed, then re-added at the LSW1 folder).
"""
import sys, os, glob, json, struct, collections
sys.path.insert(0, os.path.dirname(__file__))
import ghg2phg, fpk
from ttdat import TTDat
_D = None


def TTDat_raw(name):
    global _D
    if _D is None:
        _D = TTDat('work/lsw2_pspdat.dat'); _D.idx = {n.lower(): i for i, n in _D.names.items()}
    i = _D.idx.get(name.lower())
    return _D.raw(i) if i is not None else None
BS = chr(92)
SRC = 'work/lsw1/chars'
OUT = 'build/lsw1native/files'


def characters():
    """(folder, name) for every LSW1 character = a .ghg with a .txt next to it (or at chars root)."""
    out = []
    for g in sorted(glob.glob(SRC + '/*/*.ghg')):
        folder = os.path.basename(os.path.dirname(g)); name = os.path.basename(g)[:-4]
        txt = g[:-4] + '.txt'
        if not os.path.exists(txt):
            txt = os.path.join(SRC, name + '.txt')
        if os.path.exists(txt):
            out.append((folder, name, txt))
    return out


def main(only):
    reg_fpk = fpk.read(open('work/lsw2psp/chars/charstxt.fpk', 'rb').read())
    reg = {f['name'].split(BS)[-1][:-4].lower(): f for f in reg_fpk['files']}
    pairs = {}; report = []; skipped = []
    lsw2 = {n.lower() for n in TTDat('work/lsw2_pspdat.dat').names.values()}
    lsw2_reg = set(reg)
    import anim_actions   # action= lines: LSW2's engine loads only the animations a .txt declares (#68)
    tt = TTDat('work/lsw2_pspdat.dat')
    tt_txt = {}
    for n in tt.names.values():
        q = n.lower().split('/')
        if len(q) == 3 and q[0] == 'chars' and q[2] == q[1] + '.txt': tt_txt[q[1]] = tt.read(n).decode('latin-1')
    l1_anims = {os.path.basename(d).lower(): {os.path.basename(x)[:-4].lower() for x in glob.glob(d + '/*.ani')}
                for d in glob.glob(SRC + '/*')}
    amap, actions = anim_actions.tt_map(tt_txt, l1_anims)
    poses = anim_actions.script_poses('work/lsw1/levels')   # names LSW1's scripts play by name (#182)
    no_action = {}

    def put(arc, data, force=False):
        if arc.lower() in lsw2 and not force:      # never overwrite LSW2's own files
            skipped.append(arc); return
        p = os.path.join(OUT, arc.replace('/', os.sep)); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[arc.lower()] = p

    def lsw2_template(folder, g):
        """LSW2 registered character in chars/<folder> (with a PS2 .ghg for its skeleton) whose bones best match g."""
        sn = [n.split('|')[-1].lower() for n in ghg2phg.bone_names(g)]; best = None
        for k, f in reg.items():
            parts = f['name'].split(BS)
            if len(parts) != 3 or parts[1].lower() != folder.lower(): continue
            gp = 'work/lsw2ps2/chars/%s/%s.ghg' % (folder.lower(), k)
            if not os.path.exists(gp): continue
            t = open(gp, 'rb').read(); tn = [n.split('|')[-1].lower() for n in ghg2phg.bone_names(t)]
            sc = (-len([n for n in sn if n not in tn]), -abs(len(tn) - len(sn)))
            if best is None or sc > best[0]: best = (sc, k, parts, t)
        return best

    def shared_template(folder, g):
        """the LSW2 character whose skeleton g takes: in a folder shared with LSW2 animations"""
        if any(a.startswith('chars/%s/' % folder.lower()) and a.endswith('.an3') for a in lsw2): return lsw2_template(folder, g)

    def skeleton(folder, txt):
        """-> animations, model whose skeleton is borrowed (None: its own), how many bones to keep"""
        anims = sorted(glob.glob(os.path.join(SRC, folder, '*.ani')))
        target = None
        if not anims:                       # LSW1 'variant=<group>': borrow that folder's animations + skeleton
            tl = open(txt, 'rb').read().decode('latin-1').lower()
            var = [l.split('=', 1)[1].strip() for l in tl.splitlines() if l.startswith('variant=')]
            vf = os.path.join(SRC, var[0]) if var else None
            if vf and os.path.isdir(vf) and glob.glob(vf + '/*.ani'):
                anims = sorted(glob.glob(vf + '/*.ani'))
                cnt = collections.Counter(struct.unpack_from('<H', open(a, 'rb').read(), 0x10)[0] for a in anims)
                nb = cnt.most_common(1)[0][0]
                models = [m for m in sorted(glob.glob(vf + '/*.ghg'))
                          if struct.unpack_from('<I', open(m, 'rb').read(), 0x18)[0] == nb]
                models.sort(key=lambda m: os.path.basename(m)[:-4].lower() != var[0])
                if models:
                    target = open(models[0], 'rb').read()
                else:
                    anims = []
        cnt = collections.Counter(struct.unpack_from('<H', open(a, 'rb').read(), 0x10)[0] for a in anims)
        return anims, target, cnt.most_common(1)[0][0] if cnt else None     # cut trailing bones the animations never drive

    chosen = [(folder, name, txt) for folder, name, txt in characters() if not only or name.lower() in only]
    ahead = []                                  # the conversions the loop below asks for, on all cores
    for folder, name, txt in chosen:
        if name.lower() in lsw2_reg: continue
        g = open(os.path.join(SRC, folder, name + '.ghg'), 'rb').read(); tp = shared_template(folder, g)
        ahead.append((g, name, tp[3], None) if tp else (g, name) + skeleton(folder, txt)[1:])
    ghg2phg.convert_ahead(ahead)

    anim_done = set()
    for folder, name, txt in chosen:
        if name.lower() in lsw2_reg:               # LSW2 already ships TT's own PSP version: keep it
            report.append(dict(name=name, folder=folder, native_lsw2=reg[name.lower()]['name'])); continue
        g = open(os.path.join(SRC, folder, name + '.ghg'), 'rb').read()
        tp = shared_template(folder, g)         # folder shared with LSW2 animations: re-bind onto its skeleton
        if tp:
            _, tname, parts, tg = tp
            try:
                b, info = ghg2phg.convert_made(g, name, target=tg)
            except Exception as e:
                report.append(dict(name=name, folder=folder, error=repr(e))); continue
            arcdir = 'chars/' + folder.lower()
            tl = open(txt, 'rb').read().decode('latin-1')
            layers = [l.strip() for l in tl.splitlines() if l.strip().lower().startswith('layers_')]
            import char_lod_txt   # LSW1's own LOD distances (the template's txt would give LSW2's)
            own_l = layers + char_lod_txt.psp_lines(tl)
            # the engine follows one txt_file only: a template that is itself 'txt_file=<other> + lines' (LSW2's ShaakTi.txt
            # is txt_file="kiadimundi") left the character on the default box, 0.5 above the floor (#124: Jedi_B's generic
            # Jedi bob). Follow the chain as lsw1_chars_install.py does for the copies (#83).
            tfile, extra = parts[2][:-4], []
            for _ in range(4):
                ent = reg.get(tfile.lower())
                if not ent: break
                rl = [l.strip() for l in ent['data'].decode('latin-1').splitlines() if l.strip()]
                nx = [l.split('"')[1] for l in rl if l.lower().startswith('txt_file="')]
                if not nx or nx[0].lower() not in reg: break
                have = {l.split('=')[0].lower() for l in own_l + extra if '=' in l}
                extra = [l for l in rl if not l.lower().startswith('txt_file="') and l.split('=')[0].lower() not in have] + extra
                tfile = reg[nx[0].lower()]['name'].split(BS)[-1][:-4]
            tdata = ('txt_file="%s"\r\n\r\n' % tfile + '\r\n'.join(extra + own_l) + '\r\n').encode('latin-1')
            put(arcdir + '/' + name.lower() + '.phg', b); put(arcdir + '/' + name.lower() + '.txt', tdata)
            tf = TTDat_raw(arcdir + '/' + tname + '.fpk')
            if tf: put(arcdir + '/' + name.lower() + '.fpk', tf)
            reg[name.lower()] = dict(name=parts[0] + BS + parts[1] + BS + name + '.txt', data=tdata)
            report.append(dict(name=name, folder=folder, size=len(b), template=tname, live=info['live'],
                               bones=info['bones']))
            continue
        anims, target, keep = skeleton(folder, txt)
        try:
            b, info = ghg2phg.convert_made(g, name, target=target, keep=keep)
        except Exception as e:
            report.append(dict(name=name, folder=folder, error=repr(e))); continue
        arcdir = 'chars/' + folder.lower()
        put(arcdir + '/' + name.lower() + '.phg', b)
        import char_lod_txt   # swapdist lines as LSW1's keyword handlers leave them (PSP handlers differ)
        ttxt, _, miss = anim_actions.add(char_lod_txt.fix(open(txt, 'rb').read().decode('latin-1')),
                                         [os.path.basename(x)[:-4] for x in anims], amap, actions, poses)
        if miss: no_action[name] = miss
        tdata = ttxt.encode('latin-1')
        put(arcdir + '/' + name.lower() + '.txt', tdata)
        entries = []
        for a in anims:
            an = os.path.basename(a)[:-4]
            data = open(a, 'rb').read()
            if keep and struct.unpack_from('<H', data, 0x10)[0] > keep:   # extra trailing bones (weapons): trim, else
                data = bytearray(data); struct.pack_into('<H', data, 0x10, keep); data = bytes(data)  # LSW2 skips it
            entries.append(dict(name='chars' + BS + folder + BS + an + '.an3', data=data))
            if (folder, an) not in anim_done:
                put(arcdir + '/' + an.lower() + '.an3', data)
                bsa = a[:-4] + '.bsa'
                if os.path.exists(bsa):
                    put(arcdir + '/' + an.lower() + '.bsa', open(bsa, 'rb').read())
                anim_done.add((folder, an))
        entries.sort(key=lambda f: f['name'].upper(), reverse=True)
        put(arcdir + '/' + name.lower() + '.fpk', fpk.write(entries, 0))
        old = reg.get(name.lower())
        reg[name.lower()] = dict(name='chars' + BS + folder + BS + name + '.txt', data=tdata)
        report.append(dict(name=name, folder=folder, size=len(b), anims=len(anims),
                           anim_bytes=sum(len(e['data']) for e in entries),
                           replaced=old['name'] if old else None, live=info['live'], bones=info['bones'],
                           borrowed=target is not None))
    # models without a .txt (cutscene props such as macewindu/lightsabre): model only, no registry entry
    if not only:
        have = {(r['folder'], r['name']) for r in report}
        for gpath in sorted(glob.glob(SRC + '/*/*.ghg')):
            folder = os.path.basename(os.path.dirname(gpath)); name = os.path.basename(gpath)[:-4]
            if (folder, name) in have: continue
            try:
                b, info = ghg2phg.convert(open(gpath, 'rb').read(), name)
                put('chars/' + folder.lower() + '/' + name.lower() + '.phg', b)
                report.append(dict(name=name, folder=folder, size=len(b), model_only=True))
            except Exception as e:
                report.append(dict(name=name, folder=folder, error=repr(e), model_only=True))
    # reg is keyed by file name, so of two LSW2 entries with the same name in different folders only the last was kept
    # (#83: chars\MosEisleyCitizen\CantinaAliens.txt among 6; character 197 then had no settings, radius 0.5): keep
    # every original entry (LSW1 characters whose name LSW2 registers are skipped above, so none is meant to go)
    have = {f['name'].lower() for f in reg.values()}
    regs = sorted(list(reg.values()) + [f for f in reg_fpk['files'] if f['name'].lower() not in have],
                  key=lambda f: f['name'].upper(), reverse=True)
    put('chars/charstxt.fpk', force=True, data=fpk.write([dict(name=f['name'], data=f['data']) for f in regs], reg_fpk['x']))
    os.makedirs('build/lsw1native', exist_ok=True)
    open('build/lsw1native/pairs.txt', 'w').write('\n'.join('%s=%s' % kv for kv in sorted(pairs.items())) + '\n')
    json.dump(report, open('build/lsw1native/report.json', 'w'), indent=1)
    json.dump(no_action, open('build/lsw1native/no_action.json', 'w'), indent=1)   # animations no action maps to (not loaded)
    errs = [r for r in report if 'error' in r]
    print('characters', len(report) - len(errs), 'errors', len(errs), 'replaced LSW2 entries',
          sum(1 for r in report if r.get('replaced')), 'files', len(pairs), 'registry', len(regs))
    for r in errs: print('  ', r)
    print('kept LSW2 native', sum(1 for r in report if r.get('native_lsw2')), 'templated',
          sum(1 for r in report if r.get('template')), 'LSW2 files left untouched', len(skipped))


if __name__ == '__main__':
    main({a.lower() for a in sys.argv[1:]})

r"""Workstream C: install every LSW1-only character (ids 242.., build/chars_lsw1.json) plus Dexter and WA-7 as NEW
characters from the user's own LSW1 disc (nothing copyrighted is shipped; this runs on the owner's PC at install time).

Like work/diner/tools/diner_chars.py (not edited), it uses LSW1-PSP's install_lsw1_native (ghg -> phg with ghg2phg,
own skeleton + LSW1 animations, or re-bound onto an LSW2 skeleton when the LSW1 folder shares LSW2 animations), with
NO donor replacement: every name here is absent from LSW2's table, LSW2's own files are never overwritten (its put()
skips them) and the registry (chars\charstxt.fpk) is rewritten as LSW2's entries + these.  Dexter/WA-7 are included
so the single charstxt.fpk this writes holds all three groups (it supersedes the Diner's pairs_chars.txt for the
LSW1 build; the Diner-only build keeps using diner_chars.py).

Run from the LSW1-PSP folder after its extract steps (work\lsw1\chars, work\lsw2psp\chars\charstxt.fpk and
work\lsw2_pspdat.dat must exist, as for diner_chars.py):
    cd LSW1-PSP
    python ..\work\lsw1_levels\tools\lsw1_chars_install.py ..\work\lsw1_levels\build\lsw1chars
  -> <out>\pairs_chars.txt  'archive\path=local file' lines for work\diner\tools\add_files.py
     <out>\chars.json       {lower name: [registry folder, registry name]} - read by tools/gen_chars.py at build time
                            so the table's folder/name strings equal the registry entry
     <out>\report.json      per character: installed / template / skipped LSW2-named files / error
Then rebuild (gen_chars.py picks up chars.json):  sh work/lsw1_levels/build_lsw1.sh
and add the files:  python work\diner\tools\add_files.py <in pspdat.dat> <out pspdat.dat> @<out>\pairs_chars.txt [...]
(order: the LSW1 levels' pairs and this file's pairs in one add_files call, or this one last; both write
charstxt.fpk only here).

E1 (notes/E1.md): the LSW1 OWN entries of LSW2-named roster characters (json kind "copy", ids 304..: Qui-Gon,
Padme, Gonk ...) get LSW1's own model too, under a new registry name 'L1'+LSW2 name (e.g. chars\QuiGonJinn\
L1QuiGonJinn.txt / l1quigonjinn.phg) so LSW2's files are never touched. The LSW1 .ghg (work\lsw1\chars\<LSW1
folder>\<LSW1 name>.ghg) is converted with ghg2phg and re-bound onto the skeleton of the LSW2 entry it copies (its
PS2 .ghg in work\lsw2ps2\chars, or the best bone match in that LSW2 folder, as install_lsw1_native's template path),
so it plays with that LSW2 character's animations (.txt = txt_file="<LSW2 txt>" + LSW1 layers, .fpk = the LSW2
character's animation pack). A copy whose LSW1 .ghg is missing or does not convert is NOT installed: chars.json has
no entry for it and gen_chars.py keeps the copy on the LSW2 character's own model files (listed in report.json under
copies_lsw2_model).
"""
import os, sys, json
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
HERE = os.path.dirname(os.path.abspath(__file__))
CHARS_JSON = os.path.join(HERE, '..', 'build', 'chars_lsw1.json')
BS = chr(92)


def main():
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
    if not os.path.isdir('work/lsw1/chars'): raise SystemExit('run from the LSW1-PSP folder (work/lsw1/chars missing)')
    import install_lsw1_native as N, fpk
    js = json.load(open(CHARS_JSON))
    want = ['dexter', 'wa7'] + [c['name'].lower() for c in js['chars'] if c.get('kind', 'lsw1') == 'lsw1']
    N.main(set(want))
    rep = json.load(open('build/lsw1native/report.json'))
    got = {r['name'].lower(): r for r in rep if 'error' not in r and not r.get('model_only')}
    bad = {r['name'].lower(): r.get('error') for r in rep if 'error' in r}
    for w in want:
        # LSW2 PSP already ships TT's own files + a registry entry for some LSW1 names that are NOT in its 240-entry
        # table (dexter, darthsidious, droidstarfighter, spaceman). install_lsw1_native keeps those LSW2 files and
        # the new table entry points at them (as the Diner's Dexter, work/diner/test/results.md 'Build notes'):
        # no LSW2 slot or file changes, so that is not a collision. Only a 'replaced' LSW2 entry is.
        if w in got and got[w].get('native_lsw2') and not got[w].get('replaced'):
            print('  %s: uses the LSW2 native files %s' % (w, got[w]['native_lsw2'])); continue
        if w in got and (got[w].get('native_lsw2') or got[w].get('replaced')):
            raise SystemExit('lsw1_chars_install: %s collides with an LSW2 character (%s)' % (w, got[w]))
    # registry folder/name exactly as written into charstxt.fpk (template-bound characters use LSW2's folder spelling)
    reg = {}
    for f in fpk.read(open('build/lsw1native/files/chars/charstxt.fpk', 'rb').read())['files']:
        p = f['name'].split(BS)
        if len(p) == 3: reg[p[2][:-4].lower()] = [p[1], p[2][:-4]]
    missing = [w for w in want if w not in got or w not in reg]
    pairs = {}
    for ln in open('build/lsw1native/pairs.txt'):
        if '=' not in ln: continue
        arc, p = ln.strip().split('=', 1)
        pairs[arc.replace('/', BS).lower()] = os.path.abspath(p)
    copies = [c for c in js['chars'] if c.get('kind') == 'copy']
    creg, cdone, cfail = install_copies(copies, out, pairs)
    reg.update(creg)
    open(os.path.join(out, 'pairs_chars.txt'), 'w').write(''.join('%s=%s\n' % kv for kv in sorted(pairs.items())))
    json.dump(dict({w: reg[w] for w in want if w in reg}, **creg), open(os.path.join(out, 'chars.json'), 'w'), indent=1)
    json.dump(dict(installed=sorted(w for w in want if w in got), missing=missing, errors=bad,
                   detail={w: got[w] for w in want if w in got}, copies_lsw1_model=cdone, copies_lsw2_model=cfail),
              open(os.path.join(out, 'report.json'), 'w'), indent=1)
    print('lsw1_chars_install: %d of %d characters installed, %d LSW1 copies with LSW1 models (%d on LSW2 models), '
          '%d archive files -> %s' % (len(want) - len(missing), len(want), len(cdone), len(cfail), len(pairs), out))
    if cfail:
        print('  LSW1 copies kept on the LSW2 model files: %s' % ', '.join('%s (%s)' % kv for kv in sorted(cfail.items())))
    if missing:
        print('  NOT installed (no .ghg/.txt on the disc, or conversion error; their table entries stay but the engine '
              'cannot load them): %s' % ', '.join(missing))


# LSW1's hovering Yoda (src/lsw1_moves.c): LSW1 animation -> LSW2 action and the settings of LSW1's yoda.txt
YODA_HOVER = [('hoverin', 'hoverup', 'no_headturn cycle=off blend_in=0'), ('hover', 'idle2', ''), ('hoverforward', 'fly', ''),
              ('hoverout', 'hoverdown', 'no_headturn blend_in=0 cycle=off'), ('hoverland', 'land4', 'cycle=off'),
              ('hoveruseforce', 'extra_idle', 'no_headturn')]


def yoda_hover(reg, put, pairs, files_dir, D, idx, fpk):
    """Both Yodas (LSW2's entry, which LSW1's Story levels use, and LSW1's own) get LSW1's hover animations. The skeleton is
    the same in both games. LSW2 never plays these actions for Yoda."""
    src = 'work/lsw1/chars/yoda/'; arc = 'chars/yoda/yoda.fpk'            # archive names use '/'
    miss = [n for n, _, _ in YODA_HOVER if not os.path.exists(src + n + '.ani')]
    if 'yoda' not in reg or arc not in idx or miss: raise SystemExit('yoda_hover: registry %s, archive %s, missing %s' % ('yoda' in reg, arc in idx, miss))
    nl = chr(13) + chr(10)
    txt = ''.join('anim_start="%s"' % n + nl + 'action="%s"' % a + nl + ''.join(w + nl for w in o.split()) + 'anim_end' + nl + nl
                  for n, a, o in YODA_HOVER)
    reg['yoda'] = dict(reg['yoda'], data=reg['yoda']['data'].rstrip() + (nl + nl + txt).encode('latin-1'))
    old = fpk.read(D.raw(idx[arc])); folder = old['files'][0]['name'].split(BS)[1]
    ent = [dict(name=f['name'], data=f['data']) for f in old['files']]
    for n, _, _ in YODA_HOVER:
        data = open(src + n + '.ani', 'rb').read()
        ent.append(dict(name=BS.join(('chars', folder, n + '.an3')), data=data))
        put('chars/yoda/' + n + '.an3', data); put('chars/yoda/' + n + '.bsa', open(src + n + '.bsa', 'rb').read())
    ent.sort(key=lambda f: f['name'].upper(), reverse=True)
    pack = fpk.write(ent, old['x'])
    for name in ('yoda.fpk', 'l1yoda.fpk'):
        p = os.path.join(files_dir, 'chars', 'yoda', name); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(pack); pairs['chars' + BS + 'yoda' + BS + name] = os.path.abspath(p)
    print('  yoda hover: %d animations' % len(YODA_HOVER))


# Yoda's hover chair (#163, src/lsw1_moves.c lsw1_yoda_chair): LSW1 draws the Saucer's model with Yoda's animation state
# while he plays one of the Saucer's five animations (its class list 0x3512d8), so its animations take Yoda's actions above.
# The settings are those of LSW1's saucer.txt (hoveridle / hoverland have no file and stay without an action, as before).
SAUCER_HOVER = [('hoverin', 'hoverup', 'cycle=off'), ('hover', 'idle2', ''), ('hoverforward', 'fly', ''),
                ('hoverout', 'hoverdown', 'blend_in=0 cycle=off'), ('hoveruseforce', 'extra_idle', '')]


def saucer_hover(reg):
    """Adds blocks only (merge_shared.merge_fpk takes an entry that differs between registries only when one extends the
    other): a block for each animation that has no action yet. LSW1's own blocks without an action stay; the engine drops
    those (slot -1, BOOT 0x195b7c), so each animation is loaded once, by its new block."""
    import re
    if 'saucer' not in reg: raise SystemExit('saucer_hover: no registry entry for the Saucer')
    nl = chr(13) + chr(10)
    txt = reg['saucer']['data'].decode('latin-1')
    have = {m.group(1).lower() for m in re.finditer(r'(?is)anim_start\s*=\s*"([^"]*)"((?:(?!anim_end).)*)anim_end', txt)
            if re.search(r'(?im)^\s*action\s*=', m.group(2))}
    add = [(n, a, o) for n, a, o in SAUCER_HOVER if n not in have]
    if not add: return
    if not txt.endswith(nl): txt += nl
    txt += nl + ''.join('anim_start="%s"' % n + nl + 'action="%s"' % a + nl + ''.join(w + nl for w in o.split()) + 'anim_end' + nl + nl
                        for n, a, o in add)
    reg['saucer'] = dict(reg['saucer'], data=txt.encode('latin-1'))
    print('  saucer: %d hover animations take Yoda\'s actions' % len(add))


# sounds LSW1's program plays for vehicles LSW2 has not got; LSW2 reads such sounds from the character's entry. Pods: hit 0x25bcc0,
# destroyed 0x26d0e8 (both for the flag "pod"); guns: the red Episode III starfighter 0x283800. The yellow one
# and the gunship are LSW2's own entries: lsw1_moves.c sets their sound in LSW1's levels. The green gunship has none (0x23cda0: only number 0x39)
def vehicle_sounds(reg, lsw2):
    n = 0
    for f in reg.values():
        if f['name'].lower() in lsw2 or b'sfx_' in f['data']: continue
        words = {l.strip().lower() for l in f['data'].decode('latin-1').splitlines()}; name = f['name'].split(BS)[-1][:-4].lower()
        add = []
        if 'pod' in words: add = ['sfx_hurt="PodX_Collide"', 'sfx_die="PodX_Crash"']
        elif name == 'republicgunship_green': add = ['sfx_die="GC_GunshipDeath"']
        elif name == 'jedistarfighter_red_ep3': add = ['sfx_shoot="Dog_JediStFighterGun"']
        if add: f['data'] = ('\r\n'.join(add) + '\r\n').encode('latin-1') + f['data']; n += 1
    print('  vehicle sounds: %d characters' % n)


# LSW1's player ships fire from their class update (gunship 0x28cf98 fire block 0x28d14c, Episode III starfighters 0x28b330),
# which the .txt line big_vehicle does not switch on. On the PSP the ships run the X-Wing class (0x1778b4; gen_chars.py gives
# it to 209 and 216 too), and that fires only with can_fire (+4 & 0x10000000, tested at 0x1779fc). The Episode III starfighters
# have it through blaster (0x193300); both gunships have neither (#135). LSW2 never uses its own gunship entry.
def ship_fire(reg):
    for name in ('republicgunship', 'republicgunship_green'):
        if name not in reg: raise SystemExit('ship_fire: no %s in the registry' % name)
        data = reg[name]['data']; nl = b'\r\n' if b'\r\n' in data else b'\n'     # the file's own line ending
        words = {l.strip().lower() for l in data.decode('latin-1').splitlines()}
        if 'can_fire' not in words: reg[name] = dict(reg[name], data=b'can_fire' + nl + data)
    print('  ship fire: can_fire for both gunships')


def install_copies(copies, out, pairs):
    """E1: LSW1 models for the LSW1 copies (see the docstring). Writes <out>/files/chars/..., adds the archive
    pairs, and rewrites chars\\charstxt.fpk = install_lsw1_native's registry + the copies. Returns
    ({lower registry name: [folder, name]}, {copy: template}, {copy: reason it stays on the LSW2 model})."""
    import glob, ghg2phg, fpk
    from ttdat import TTDat
    D = TTDat('work/lsw2_pspdat.dat'); idx = {n.lower(): i for i, n in D.names.items()}
    lsw2 = set(idx)
    reg_path = pairs.get('chars' + BS + 'charstxt.fpk')
    if not reg_path: raise SystemExit('lsw1_chars_install: install_lsw1_native wrote no chars\\charstxt.fpk')
    reg_fpk = fpk.read(open(reg_path, 'rb').read())
    reg = {f['name'].split(BS)[-1][:-4].lower(): f for f in reg_fpk['files']}
    ghgs = {}                                            # (folder, name) and name, lower -> LSW1 .ghg path
    for g in sorted(glob.glob('work/lsw1/chars/*/*.ghg'), key=lambda p: p.upper().replace('/', chr(92)).split(chr(92))):        # NTFS order on every system
        f, n = os.path.basename(os.path.dirname(g)).lower(), os.path.basename(g)[:-4].lower()
        ghgs[(f, n)] = g; ghgs.setdefault(n, g)
    files_dir = os.path.join(out, 'files'); creg, done, fail = {}, {}, {}

    def put(arc, data):
        if arc.lower() in lsw2: raise SystemExit('lsw1_chars_install: %s would overwrite an LSW2 file' % arc)
        p = os.path.join(files_dir, arc.replace('/', os.sep)); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[arc.replace('/', BS).lower()] = os.path.abspath(p)

    def template(folder, refname, g):
        """the copied LSW2 character's PS2 skeleton, else the best bone match in its folder (install_lsw1_native)"""
        gp = 'work/lsw2ps2/chars/%s/%s.ghg' % (folder.lower(), refname.lower())
        if os.path.exists(gp): return refname.lower(), open(gp, 'rb').read()
        sn = [n.split('|')[-1].lower() for n in ghg2phg.bone_names(g)]; best = None
        for k, f in reg.items():
            parts = f['name'].split(BS)
            if len(parts) != 3 or parts[1].lower() != folder.lower(): continue
            gp = 'work/lsw2ps2/chars/%s/%s.ghg' % (folder.lower(), k)
            if not os.path.exists(gp): continue
            t = open(gp, 'rb').read(); tn = [n.split('|')[-1].lower() for n in ghg2phg.bone_names(t)]
            sc = (-len([n for n in sn if n not in tn]), -abs(len(tn) - len(sn)))
            if best is None or sc > best[0]: best = (sc, k, t)
        return (best[1], best[2]) if best else (None, None)

    for c in copies:
        out_name = c['name']                             # 'L1' + LSW2 name (gen_chars.py)
        ref = reg.get(c['ref_name'].lower())
        if ref is None or len(ref['name'].split(BS)) != 3:
            fail[out_name] = 'LSW2 %s has no registry entry' % c['ref_name']; continue
        _, folder, _ = ref['name'].split(BS)
        gpath = ghgs.get((c['lsw1_folder'].lower(), c['lsw1_name'].lower())) or ghgs.get(c['lsw1_name'].lower())
        if not gpath: fail[out_name] = 'no LSW1 .ghg for %s' % c['lsw1_name']; continue
        g = open(gpath, 'rb').read()
        tname, tg = template(folder, c['ref_name'], g)
        if tg is None: fail[out_name] = 'no LSW2 PS2 skeleton in chars/%s' % folder; continue
        try:
            b, info = ghg2phg.convert(g, out_name, target=tg)
        except Exception as e:
            fail[out_name] = 'ghg2phg: %r' % e; continue
        treg = reg[tname]['name'].split(BS)[2][:-4]
        txt = gpath[:-4] + '.txt'
        if not os.path.exists(txt): txt = os.path.join('work/lsw1/chars', os.path.basename(gpath)[:-4] + '.txt')
        layers = []
        if os.path.exists(txt):
            layers = [l.strip() for l in open(txt, 'rb').read().decode('latin-1').splitlines()
                      if l.strip().lower().startswith('layers_')]
            import char_lod_txt   # LSW1-PSP/tools: LSW1's own LOD distances (the LSW2 txt would give LSW2's)
            layers += char_lod_txt.psp_lines(open(txt, 'rb').read().decode('latin-1'))
        # the engine follows one txt_file only (the second one was ignored: 20 copies kept the default box, 0.5 above the
        # floor). An LSW2 file that is itself 'txt_file=<other> + a few lines' is therefore taken apart here.
        extra = []
        for _ in range(4):
            rl = [l.strip() for l in reg[treg.lower()]['data'].decode('latin-1').splitlines() if l.strip()]
            nx = [l.split('"')[1] for l in rl if l.lower().startswith('txt_file="')]
            if not nx: break
            own = {l.split('=')[0].lower() for l in layers + extra if '=' in l}
            extra = [l for l in rl if not l.lower().startswith('txt_file="') and l.split('=')[0].lower() not in own] + extra
            treg = reg[nx[0].lower()]['name'].split(BS)[2][:-4]
        tdata = ('txt_file="%s"\r\n\r\n' % treg + ''.join(l + '\r\n' for l in extra + layers)).encode('latin-1')
        arcdir = 'chars/' + folder.lower()
        put(arcdir + '/' + out_name.lower() + '.phg', b); put(arcdir + '/' + out_name.lower() + '.txt', tdata)
        i = idx.get((arcdir + '/' + tname + '.fpk').lower())
        if i is not None: put(arcdir + '/' + out_name.lower() + '.fpk', D.raw(i))
        reg[out_name.lower()] = dict(name='chars' + BS + folder + BS + out_name + '.txt', data=tdata)
        creg[out_name.lower()] = [folder, out_name]
        done[out_name] = dict(template=tname, lsw1=gpath, bones=info.get('bones'), live=info.get('live'))
    before = {k: f['data'] for k, f in reg.items()}
    yoda_hover(reg, put, pairs, files_dir, D, idx, fpk)
    saucer_hover(reg)
    vehicle_sounds(reg, {f['name'].lower() for f in fpk.read(open('work/lsw2psp/chars/charstxt.fpk', 'rb').read())['files']})
    ship_fire(reg)
    # the game takes the values from charstxt.fpk but reads the animation list from the .txt file itself: keep both equal
    for k, f in reg.items():
        if f['data'] == before.get(k): continue
        arc = f['name'].lower(); p = os.path.join(files_dir, *arc.split(BS)); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(f['data']); pairs[arc] = os.path.abspath(p)
    # reg is keyed by file name: keep the entries it shadows (the same name in another folder, #83)
    have = {f['name'].lower() for f in reg.values()}
    regs = sorted(list(reg.values()) + [f for f in reg_fpk['files'] if f['name'].lower() not in have],
                  key=lambda f: f['name'].upper(), reverse=True)
    p = os.path.join(files_dir, 'chars', 'charstxt.fpk'); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(fpk.write([dict(name=f['name'], data=f['data']) for f in regs], reg_fpk['x']))
    pairs['chars' + BS + 'charstxt.fpk'] = os.path.abspath(p)
    return creg, done, fail


if __name__ == '__main__':
    main()

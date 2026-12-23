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


# LSW1 animations the copies' LSW2 .txt files never declare (#182). Copies (and LSW2's entries in LSW1's Story levels) read
# their animations from LSW2's .txt, so an animation of the LSW1 class (SLUS class tables, entries {name, slot}, 0x1fde40)
# that LSW2's .txt has no block for is never loaded. Two kinds matter:
#  - poses LSW1's level scripts put on by name (OverrideAnimation "to=<name>", anim_actions.script_poses): the droids
#    powered down (Negotiations_A, Maul_A / Maul_D, Kashyyyk_C) or sitting (Negotiations_B), the Jedi and Padme tied up
#    (Jedi_B), Obi-Wan captive (Factory_G), Anakin with no hand (Dooku_C), Palpatine in his chair (Cruiser_C), the Naboo
#    guards under guard (Retake_G), the PK droid carrying (Negotiations_A). They take a free extra_ action.
#  - animations LSW1's class code plays whose LSW2 action (TT's own map, anim_actions.tt_map) the .txt lacks: the bosses'
#    takehit, Qui-Gon's swipe behind, Obi-Wan's sabre idle, young Anakin's and young Boba's jumps into and out of a vent
#    (LSW1 class slots 48 / 49 in the vent state; TT left the blocks commented out, action "in" / "out"; young Boba's
#    "in" is his crawl, so his bobin takes a free extra_ one). src/lsw1_moves.c lsw1_vent_in / _out plays them.
#    (The Geonosian's and Jango's are there: LSW2's .txt declares them, Jango's land is his thrusterland.)
# The file is LSW2's own where its pack has it (TT shipped these, undeclared), else LSW1's .ani: as it is where the LSW1
# skeleton has LSW2's bones in LSW2's order (as Yoda's hover animations), else retargeted onto the LSW2 skeleton
# (LSW1-PSP/tools/ani_retarget.py; no .bsa, LSW2 ships many animations without one): the stormtrooper walking backwards
# (LSW1 class slot walkbackwards), the Rebel trooper pushed by the Force, Leia's second idle. Where LSW2 already has its
# own animation for the move, that one stays: Vader's swipe behind and one-hand force (weaponback, force2), the
# stormtrooper's zip up (his grapple up), the Rebel trooper's and Leia's gun idle and idle fire (gunidle, gunshoot).
# (LSW2 .txt, animation, LSW2 action or None = a free extra_ one, LSW1 folder of the .ani when LSW2's files lack it
#  [, LSW1 skeleton to retarget from])
CLASS_ANIMS = [
    ('obiwankenobi', 'tiedup', None, None), ('obiwankenobi', 'captive', None, None),
    ('obiwankenobi', 'sabreidle', 'weaponidle', None),
    ('padme', 'tiedup', None, None),
    ('anakin_jedi', 'tiedup', None, 'anakin'), ('anakin_jedi', 'nohandidle', None, 'anakin'),
    ('palpatine', 'struggleinchair', None, None),
    ('captainpanaka', 'sittingunderguard', None, None), ('royalguard', 'sittingunderguard', None, 'royalguard'),
    ('battledroid', 'powereddownidle', None, 'battledroid'), ('battledroid', 'sit', None, 'battledroid'),
    ('pkdroid', 'runcarry', None, 'pkdroid'),
    ('darthmaul', 'takehit', 'takehit', None), ('grievous', 'takehit', 'takehit', None),
    ('countdooku', 'takehit', 'takehit', 'countdooku'),
    ('quigonjinn', 'swipebehind', 'weaponback', None),
    ('stormtrooper', 'walkbackwards', 'walkbackwards', 'clone', 'stormtrooper'),
    ('rebelscum', 'forcepushed', 'pushed', 'royalguard', 'rebelscum'),
    ('princessleia', 'idle2', 'idle2', 'padme', 'princessleia'),
    ('anakin_boy', 'jumpdowntube', 'in', None), ('anakin_boy', 'jumpoutoftube', 'out', None),
    ('bobafett_boy', 'bobin', None, None), ('bobafett_boy', 'bobout', 'out', None),
]


def class_anims(reg, put, pairs, files_dir, D, idx, fpk):
    import re, glob, anim_actions, ani_retarget
    nl = chr(13) + chr(10)
    nxt = lambda k: (re.findall(r'(?i)txt_file\s*=\s*"([^"]+)"', reg[k]['data'].decode('latin-1')) or [None])[0]

    def final(k):
        for _ in range(6):
            n = nxt(k)
            if not n or n.lower() not in reg: return k
            k = n.lower()
        return k

    def lsw1_opts(folder, anim, first=None):
        """the settings of LSW1's own block for the animation (its .txt in that folder, first= tried first), action
        lines left out"""
        txts = sorted(glob.glob('work/lsw1/chars/%s/*.txt' % folder))
        if first: txts.sort(key=lambda t: os.path.basename(t).lower() != first + '.txt')
        for t in txts:
            m = re.search(r'(?is)anim_start\s*=\s*"%s"(.*?)anim_end' % re.escape(anim), open(t, 'rb').read().decode('latin-1'))
            if m: return [l.strip() for l in m.group(1).splitlines() if l.strip() and not l.strip().lower().startswith('action')]
        return []
    added = 0
    for tk, anim, act, l1, *rt in CLASS_ANIMS:
        rt = rt[0] if rt else None
        if tk not in reg or final(tk) != tk: raise SystemExit('class_anims: %s is not an LSW2 .txt of its own' % tk)
        txt = reg[tk]['data'].decode('latin-1'); used = anim_actions.declared(txt)
        if re.search(r'(?is)anim_start\s*=\s*"%s"\s*[\r\n]+\s*action\s*=' % re.escape(anim), txt): continue
        act = act or anim_actions.free_extra(used)
        if not act or act.lower() in used: raise SystemExit('class_anims: %s %s: action %s is taken' % (tk, anim, act))
        folder = reg[tk]['name'].split(BS)[1]
        if l1:
            src = 'work/lsw1/chars/%s/%s' % (l1, anim)
            data = open(src + '.ani', 'rb').read()
            if rt:
                rd = lambda p: open(p, 'rb').read()
                data = ani_retarget.retarget(data, rd('work/lsw1/chars/%s/%s.ghg' % (l1, rt)),
                                             rd('work/lsw2ps2/chars/%s/%s.ghg' % (folder.lower(), tk)))
            put('chars/%s/%s.an3' % (folder.lower(), anim), data)
            if not rt and os.path.exists(src + '.bsa'):
                put('chars/%s/%s.bsa' % (folder.lower(), anim), open(src + '.bsa', 'rb').read())
        else:
            i = idx.get('chars/%s/%s.an3' % (folder.lower(), anim))
            if i is None: raise SystemExit('class_anims: LSW2 has no chars/%s/%s.an3' % (folder, anim))
            data = D.read(i)
        # every pack whose entry reads this .txt (the entry itself, LSW2 entries with txt_file= to it, the LSW1 copies)
        for k, f in reg.items():
            if final(k) != tk: continue
            kf = f['name'].split(BS)[1]
            arc = BS.join(('chars', kf, k + '.fpk')).lower()
            if arc in pairs: raw = open(pairs[arc], 'rb').read()
            elif arc.replace(BS, '/') in idx: raw = D.raw(idx[arc.replace(BS, '/')])
            else: continue                                  # no pack: the engine reads the loose files (Grievous)
            old = fpk.read(raw); pf = old['files'][0]['name'].split(BS)[1]
            if any(e['name'].split(BS)[-1].lower() == anim + '.an3' for e in old['files']): continue
            ent = [dict(name=e['name'], data=e['data']) for e in old['files']] + [dict(name=BS.join(('chars', pf, anim + '.an3')), data=data)]
            ent.sort(key=lambda e: e['name'].upper(), reverse=True)
            p = os.path.join(files_dir, 'chars', kf.lower(), k + '.fpk'); os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(fpk.write(ent, old['x'])); pairs[arc] = os.path.abspath(p)
        opts = lsw1_opts(l1 or folder.lower(), anim, rt)
        block = 'anim_start="%s"' % anim + nl + 'action="%s"' % act + nl + ''.join(o + nl for o in opts) + 'anim_end' + nl + nl
        reg[tk] = dict(reg[tk], data=(txt.rstrip() + nl + nl + block).encode('latin-1')); added += 1
    print('  LSW1 class animations: %d added to LSW2 .txt files' % added)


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
# Sounds LSW1 gives by kind when the .txt has none: "variant=padme" is hurt and dies with Amidala's voice (0x25c4fc, 0x26d168;
# three of Padme's outfits have no lines of their own), "big_vehicle" goes like a droid (0x26d1c8, flag 0x4000). LSW2 knows neither
# (big_vehicle is no word of its parser): no voice, and FallApart01. The entries with these words are used by LSW1's levels alone.
def vehicle_sounds(reg, lsw2):
    n = 0; kinds = []
    for f in reg.values():
        if f['name'].lower() in lsw2 or b'sfx_' in f['data']: continue
        words = {l.strip().lower() for l in f['data'].decode('latin-1').splitlines()}; name = f['name'].split(BS)[-1][:-4].lower()
        add = []
        if 'pod' in words: add = ['sfx_hurt="PodX_Collide"', 'sfx_die="PodX_Crash"']
        elif name == 'republicgunship_green': add = ['sfx_die="GC_GunshipDeath"']
        elif name == 'jedistarfighter_red_ep3': add = ['sfx_shoot="Dog_JediStFighterGun"']
        if add: f['data'] = ('\r\n'.join(add) + '\r\n').encode('latin-1') + f['data']; n += 1
    for f in reg.values():
        data = f['data']; words = {l.strip().lower() for l in data.decode('latin-1').splitlines()}; name = f['name'].split(BS)[-1][:-4].lower()
        add = []
        if 'variant=padme' in words and b'sfx_hurt' not in data and b'sfx_die' not in data: add = ['sfx_hurt="Ami_Hurt"', 'sfx_die="Ami_Death"']
        elif 'big_vehicle' in words and b'sfx_die' not in data and name != 'republicgunship': add = ['sfx_die="DroidDie01"']
        if add: f['data'] = ('\r\n'.join(add) + '\r\n').encode('latin-1') + data; kinds.append(name)
    print('  vehicle sounds: %d characters' % n)
    print('  sounds by kind: %s' % ' '.join(sorted(kinds)))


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


# A character's own sounds (R2-D2's hover, Grievous' slams, the droideka's shield) are its sfx_misc lines, six at most. A file
# with txt_file= and no sfx_misc of its own loses the first one it takes over: the parser clears it (PSP 0x19528c-0x19529c, "none
# in this file" -> record +0xd4 = -1), and the area's sound choice (0x15c5fc) stops at the first empty one, so none of the six is
# loaded and each plays only where another character brings it (#152: R2-D2 and R4-P17 hovered in silence). Such a file gets the
# lines it takes over written out. The other LSW2 characters keep what LSW2 made of them.
LSW2_IN_LSW1 = ('r4_p17', 'wookie')
def inherit_misc(reg, copies):
    import re
    line = re.compile(rb'(?i)sfx_misc="[^"\r\n]*"'); n = []
    for k in sorted(set(copies) | set(LSW2_IN_LSW1)):
        data = reg[k]['data']; m = re.search(rb'(?i)txt_file\s*=\s*"([^"]+)"', data)
        if not m or line.search(data): continue
        base = reg.get(m.group(1).decode('latin-1').lower())
        got = line.findall(base['data']) if base else []
        if not got: continue
        nl = b'\r\n' if b'\r\n' in data else b'\n'
        reg[k] = dict(reg[k], data=data.rstrip() + nl + nl + b''.join(g + nl for g in got[:6])); n.append(k)
    print('  own sounds taken over: %s' % ' '.join(n))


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

    source = lambda c: ghgs.get((c['lsw1_folder'].lower(), c['lsw1_name'].lower())) or ghgs.get(c['lsw1_name'].lower())
    ahead = []                                           # the conversions the loop below asks for, on all cores
    for c in copies:
        ref = reg.get(c['ref_name'].lower()); gpath = source(c)
        if ref is None or len(ref['name'].split(BS)) != 3 or not gpath: continue
        g = open(gpath, 'rb').read(); tg = template(ref['name'].split(BS)[1], c['ref_name'], g)[1]
        if tg is not None: ahead.append((g, c['name'], tg, None))
    ghg2phg.convert_ahead(ahead)
    for c in copies:
        out_name = c['name']                             # 'L1' + LSW2 name (gen_chars.py)
        ref = reg.get(c['ref_name'].lower())
        if ref is None or len(ref['name'].split(BS)) != 3:
            fail[out_name] = 'LSW2 %s has no registry entry' % c['ref_name']; continue
        _, folder, _ = ref['name'].split(BS)
        gpath = source(c)
        if not gpath: fail[out_name] = 'no LSW1 .ghg for %s' % c['lsw1_name']; continue
        g = open(gpath, 'rb').read()
        tname, tg = template(folder, c['ref_name'], g)
        if tg is None: fail[out_name] = 'no LSW2 PS2 skeleton in chars/%s' % folder; continue
        try:
            b, info = ghg2phg.convert_made(g, out_name, target=tg)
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
    class_anims(reg, put, pairs, files_dir, D, idx, fpk)
    saucer_hover(reg)
    vehicle_sounds(reg, {f['name'].lower() for f in fpk.read(open('work/lsw2psp/chars/charstxt.fpk', 'rb').read())['files']})
    ship_fire(reg)
    inherit_misc(reg, creg)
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

r"""LSW1 levels, ADDITIVELY (workstream B of work/lsw1_levels; SPEC.md).

Converts every LSW1 level listed in build/manifest.json into NEW files under the manifest's files_dir (levels\lsw1\...),
for new level/area ids that sit after LSW2's. Nothing of LSW2 is replaced, deleted or re-slotted (except REPLACE_LSW2: the
title screen's logo #138, the Royal Naboo starship's scene #120, the save icon #139; and TEXT_REPLACE: text 20, the save
title, #139); no legal/hub screens, no character slots.

Run from the LSW1-PSP folder on the PC, after LSW1-PSP's extract steps (work\lsw1, work\lsw2psp, build\musicaudio,
build\lsw2_disc_audio.json) and AFTER work\diner's steps (see notes\B.md for the exact order):

  cd LSW1-PSP
  python -I ..\work\lsw1_levels\tools\lsw1_install.py --diner ..\work\diner\build\diner [options]

Options (all paths relative to the cwd = LSW1-PSP, or absolute):
  --manifest F     default ..\work\lsw1_levels\build\manifest.json (else build\sample_manifest.json, with a warning)
  --build D        where pairs_lsw1.txt / area_caps.json go, default ..\work\lsw1_levels\build
  --out D          converted files + scratch, default <build>\lsw1  (files\ = the new archive files)
  --elf F          LSW1 PS2 ELF, default work\lsw1_SLUS_210.83.elf (anchors are SEARCHED, see l1elf.py)
  --diner D        the Diner's output dir (diner_install.py's <out>): its files are scanned for sound samples and its
                   map_e door targets are retargeted to the manifest area names (see diner_retarget.py)
  --chars-fpk F..  extra charstxt.fpk files (workstream C, Diner's is found through --diner) to merge into ONE registry
  --text-add F..   JSON {"<new text id>": "string" | {"english": "..", ..}} additions from other workstreams (merged
                   into stuff\text\<lang>.txt in the same pass)
  --boot F         LSW2 BOOT.BIN (area names collision check), default ..\work\inject\in\BOOT.BIN if it exists
  --only e1_01,..  only these level codes (testing)      --jobs N     gen_disp worker processes
  --no-psc         skip the (slow) .gsc -> .psc conversion (testing only)
  --template F     PSP scene template for gen_disp, default work\lsw2psp\levels\episode_iv\blockaderunner\...
  --no-hint-remap  keep SetHint ids as LSW1 wrote them (they would show LSW2 hint texts)
  --cutaudio       convert the cutscene audio tracks that are missing (needs ffmpeg + patched atracdenc)

Outputs:  <out>\files\...   <build>\pairs_lsw1.txt (add_files.py list)   <build>\area_caps.json   <out>\audio_files.txt
          <out>\report.json  <out>\text_add.json

Reused from LSW1-PSP/tools/install_lsw1_levels.py by import (already parameterised): gen_psc, ptl_add_shared, anm_filter,
install_globals, install_sfx (scan dir swapped), install_music, level MUSIC table, CUTS / CUT_AUDIO (searched anchors),
plus forcefile.convert/blowups, terfix.door_unlink/terlist_needed/platform_count, gen_disp.obstacle_fix.
Copied + modified (they hard-code LSW2 slots / LSW2 files): main() (area-record assignment, `dels`, ldir = LSW2 slot
path, level_txt, level_text). Every one of those differences is listed in notes\B.md.
"""
import os, sys, re, json, glob, shutil, struct, warnings
sys.dont_write_bytecode = True
warnings.filterwarnings('ignore', category=SyntaxWarning)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import ptlfile
BS = chr(92)
CR, LF = chr(13), chr(10)
CHAR_ALIAS = {'anakin_vader': 'darthvader'}      # as install_lsw1_levels.CHAR_ALIAS
# characters LSW1 code loads itself (not in its level table): chris.c's Dogfight_A wave splines fly DroidStarFighter
# (26 of 170 splines); the PSP only loads what the level .txt lists
EXTRA_RESIDENTS = {'e3_01': ['DroidStarFighter']}
P2_SHARE = set()                              # Podrace: player 2 shares player 1's pod; total flagged chars <= 7
VEHICLE_SCENES = ('mtt', 'att', 'gunganbongo', 'royalnaboostarship')   # chars/<name>/<name>.gsc -> .psc (main)
LEVEL_TEMPLATE = 'work/lsw2psp/levels/episode_iv/blockaderunner/blockaderunner.txt'   # any ONE LSW2 story level txt
LANGS = ['english', 'french', 'german', 'italian', 'spanish', 'danish', 'dutch', 'japanese', 'polish', 'russian']
# archive files this tool may write although LSW2 has them (shared, merged supersets of LSW2's file)
SHARED = {'audio/audio.cfg', 'audio/music.txt', 'scripts/script.txt', 'chars/charstxt.fpk'} | \
         {'stuff/text/%s.txt' % l for l in LANGS}
# LSW2 files this installer replaces on purpose (the overwrite guard lets only these and SHARED through): files LSW2
# itself never loads, so nothing in LSW2 changes. #120: TT's leftover Royal Naboo starship hull (LSW2's vehicle-scene
# loader 0xff2c0 knows only the Falcon, Slave I and the shuttle); LSW1's own hull is drawn in its cuts instead.
REPLACE_LSW2 = {'chars/royalnaboostarship/royalnaboostarship.psc'}
# #138: the title screen's logo becomes the "LSW1+2" logo (install_titles); the scenes the engine loads for the title
# (0x12ee98: English, and French / Spanish / German / Italian by the language).
TITLE_LANGS = ('', '_french', '_spanish', '_german', '_italian')
REPLACE_LSW2 |= {'levels/titles/titles%s.psc' % x for x in TITLE_LANGS}
# #139: the save data icon (BOOT 0x4d4c8 loads it at boot for the savedata utility's ICON0) = the XMB's LSW1+2 icon,
# exactly as large as LSW2's (LSW1-PSP/tools/xmb_art.py); the save title (text id 20, the save's PARAM.SFO TITLE)
# where it is LSW2's own. The save folder name (BOOT's ULUS10155 + USER%3u) is unchanged, so every save is still found.
REPLACE_LSW2 |= {'stuff/psp_icon0.png'}
TEXT_REPLACE = {20: ('LEGO Star Wars II', 'LEGO Star Wars I+II')}


def install_titles(put):
    """#138, from the player's two discs (LSW1-PSP/tools/title.py): the title screen's "LSW1+2" logo over LSW2's
    titles scenes, and the game select screen's two pictures (src/lsw1_gamesel.c): stuff/lsw1/gamesel_lsw1<lang>.psc =
    LSW2's titles scene with LSW1's logo, gamesel_lsw2<lang>.psc = LSW2's titles scene as it is. A language LSW1 has no
    logo for takes the English one."""
    import title
    n = 0
    for x in TITLE_LANGS:
        psc = 'work/lsw2psp/levels/titles/titles%s.psc' % x
        if not os.path.exists(psc):
            if not x: raise SystemExit('no %s: LSW2 extract incomplete' % psc)
            continue
        gsc = lsw1_src('levels/titles/titles%s.gsc' % x)
        if not os.path.exists(gsc): gsc = lsw1_src('levels/titles/titles.gsc')
        if not os.path.exists(gsc): raise SystemExit('no %s: LSW1 extract incomplete' % gsc)
        p, g = open(psc, 'rb').read(), open(gsc, 'rb').read()
        put('levels/titles/titles%s.psc' % x, title.combined(p, g))
        put('stuff/lsw1/gamesel_lsw1%s.psc' % x, title.build(p, g))
        put('stuff/lsw1/gamesel_lsw2%s.psc' % x, p)
        n += 1
    print('titles: LSW1+2 logo and game select pictures, %d languages' % n)


def install_save_icon(put):
    """#139: stuff/psp_icon0.png = the LSW1+2 icon (xmb_art.lsw12, the same picture as the XMB's ICON0.PNG)."""
    import xmb_art
    psc, gsc = 'work/lsw2psp/levels/titles/titles.psc', lsw1_src('levels/titles/titles.gsc')
    old = 'work/lsw2psp/stuff/psp_icon0.png'
    if os.path.exists(old) and os.path.getsize(old) != xmb_art.SAVE_ICON_SIZE:
        raise SystemExit('%s is %d bytes, expected %d' % (old, os.path.getsize(old), xmb_art.SAVE_ICON_SIZE))
    put('stuff/psp_icon0.png', xmb_art.lsw12(open(psc, 'rb').read(), open(gsc, 'rb').read())['psp_icon0.png'])
    print('save icon: LSW1+2 (%d bytes)' % xmb_art.SAVE_ICON_SIZE)


def install_memcard_icon(put, out):
    """#88: stuff/lsw1/ps2_bits_l1.psc = LSW1's stuff/ps2_bits.gsc (its "mem_card": the Yoda head, LSW1's autosave icon) as a
    PSP scene, from the player's disc, with the level scenes' converter. src/lsw1_memcard.c loads it beside LSW2's at boot."""
    import install_lsw1_levels as I
    gsc = lsw1_src('stuff/ps2_bits.gsc')
    if not os.path.exists(gsc): raise SystemExit('no %s: LSW1 extract incomplete' % gsc)
    tmp = os.path.join(out, 'psc', 'ps2_bits_l1.psc')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    psc, st = I.gen_psc((gsc, tmp))
    if st.startswith('error'): raise SystemExit('ps2_bits_l1.psc: ' + st)
    data = open(psc, 'rb').read()
    if b'mem_card\0' not in data: raise SystemExit('ps2_bits_l1.psc: no mem_card object')
    put('stuff/lsw1/ps2_bits_l1.psc', data)
    print('autosave icon: LSW1 Yoda (%d bytes, %s)' % (len(data), st))


def arg(argv, name, default=None, multi=False):
    if name not in argv: return [] if multi else default
    i = argv.index(name); out = []
    j = i + 1
    while j < len(argv) and not argv[j].startswith('--'):
        out.append(argv[j]); j += 1
        if not multi: break
    return out if multi else (out[0] if out else default)


def kind_of(a):
    if a.get('kind') in ('play', 'cut', 'status'): return a['kind']      # manifest says so (A1)
    f = a.get('flags', 0xe); n = a['name'].lower()
    if f & 0x40 or n.endswith('_status'): return 'status'
    if f == 0x2e or (f & 0x20): return 'cut'
    return 'play'


def lsw1_src(rel):
    return 'work/lsw1/' + rel


def main():
    argv = sys.argv[1:]
    if not argv and False: raise SystemExit(__doc__)
    if '-h' in argv or '--help' in argv: raise SystemExit(__doc__)
    build = os.path.abspath(arg(argv, '--build', os.path.join(HERE, '..', 'build')))
    out = os.path.abspath(arg(argv, '--out', os.path.join(build, 'lsw1')))
    mf = arg(argv, '--manifest', os.path.join(build, 'manifest.json'))
    if not os.path.exists(mf):
        mf = os.path.join(build, 'sample_manifest.json')
        print('WARNING: manifest.json missing, using the hand-written sample', mf)
    man = json.load(open(mf))
    elf = arg(argv, '--elf', 'work/lsw1_SLUS_210.83.elf')
    only = set(arg(argv, '--only', '').split(',')) - {''}
    jobs = int(arg(argv, '--jobs', os.cpu_count() or 1))
    no_psc = '--no-psc' in argv; hint_remap = '--no-hint-remap' not in argv
    diner = arg(argv, '--diner'); chars_fpk = arg(argv, '--chars-fpk', multi=True); text_add = arg(argv, '--text-add', multi=True)
    boot = arg(argv, '--boot', os.path.join('..', 'work', 'inject', 'in', 'BOOT.BIN'))

    import l1elf
    AT, CT, ST, CH = l1elf.install(elf)               # BEFORE importing install_lsw1_levels (patches its anchors)
    import install_lsw1_levels as I
    import forcefile, terfix, gen_disp, cnsfile
    if arg(argv, '--template'): I.TEMPLATE = arg(argv, '--template')
    ELV = l1elf.levels()
    elv = {l['path'].lower(): l for l in ELV}
    elf_area = {a['name'].lower(): a for a in AT}

    files = os.path.join(out, 'files')
    if os.path.isdir(files): shutil.rmtree(files)
    os.makedirs(files); pairs = {}; report = {'warnings': [], 'levels': []}

    def warn(m): print('  WARNING:', m); report['warnings'].append(m)

    def put(rel, data):
        rel = rel.lower().replace(BS, '/')
        p = os.path.join(files, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[rel] = os.path.abspath(p)

    def put_file(rel, srcf):
        put(rel, open(srcf, 'rb').read())             # copied (not referenced): the scan dir and Windows paths stay simple

    # ---- manifest checks -------------------------------------------------------------------------------------------
    areas = {a['id']: a for a in man['areas']}
    levels = [l for l in man['levels'] if not l.get('native') and (not only or l['code'] in only)]
    if len({a['name'].lower() for a in man['areas']}) != len(man['areas']): raise SystemExit('manifest: duplicate area names')
    if os.path.exists(boot):
        import lsw2_levels as L2
        lsw2names = {(a['name'] or '').lower() for a in L2.areas(L2.load(boot))}
        bad = [a['name'] for a in man['areas'] if a['name'].lower() in lsw2names]
        if bad: raise SystemExit('manifest area names collide with LSW2 area names (need the L1 prefix): %s' % bad)
        print('manifest names: no collision with %d LSW2 area names' % len(lsw2names))
    else: warn('no BOOT.BIN (%s): LSW2 area-name collision check skipped' % boot)
    ren = {a['lsw1_name'].lower(): a['name'].lower() for a in man['areas'] if a['lsw1_name'].lower() != a['name'].lower()}
    rx = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(re.escape(n) for n in sorted(ren, key=len, reverse=True)) + r')(?![A-Za-z0-9_])', re.I) if ren else None

    def fix(data):
        return data if rx is None else rx.sub(lambda m: ren[m.group(1).lower()], data.decode('latin-1')).encode('latin-1')

    def fix_scp(data):
        """AI scripts name areas only in BeenToLevel "..."; elsewhere the same words are path-node names (Gungan_C
        SetPathCnxFlag "from=bonus_a" "to=bonus_b": renamed, the BONUS_A-BONUS_B link was never blocked)."""
        if rx is None: return data
        t = data.decode('latin-1')
        return re.sub(r'(?i)(BeenToLevel\s*")([^"]*)(")', lambda m: m.group(1) + rx.sub(lambda k: ren[k.group(1).lower()], m.group(2)) + m.group(3), t).encode('latin-1')

    # ---- source locations (ELF area record -> LSW1 dir) ------------------------------------------------------------
    plan = []
    for l in levels:
        e = elv.get((l.get('lsw1_path') or (l['dir'].split(BS, 1)[1] if l['dir'].lower().startswith('lsw1' + BS) else l['dir'])).lower())
        if e is None: raise SystemExit('level %s: no LSW1 level record for dir %s' % (l['code'], l['dir']))
        alist = []
        for aid in l['areas']:
            a = areas[aid]; ea = elf_area.get(a['lsw1_name'].lower())
            if ea is None: raise SystemExit('area %s: not in the LSW1 ELF area table' % a['lsw1_name'])
            sd = ('work/lsw1/' + a['src_dir'].lower().replace(BS, '/')) if a.get('src_dir') else 'work/lsw1/levels/' + ea['path'].lower().replace(BS, '/')
            alist.append(dict(a=a, ea=ea, sd=sd, an=a['lsw1_name'].lower(), rn=a['name'].lower(), kind=kind_of(a),
                              rdir=a['files_dir'].lower().replace(BS, '/')))
            if alist[-1]['rdir'].rsplit('/', 1)[-1] != alist[-1]['rn']:
                raise SystemExit('area %s: files_dir must end with the area name' % a['name'])
            if not alist[-1]['rdir'].startswith('levels/lsw1/'): raise SystemExit('area %s: files_dir outside levels\\lsw1' % a['name'])
        plan.append(dict(l=l, e=e, areas=alist, chap='work/lsw1/levels/' + e['path'].lower().replace(BS, '/')))

    pl = {p['l']['code']: p for p in plan}

    # ---- psc (gen_disp, parallel) ----------------------------------------------------------------------------------
    os.makedirs(out + '/psc', exist_ok=True)
    jl = []
    for p in plan:
        for x in p['areas']:
            if x['kind'] == 'status': continue
            g = os.path.join(x['sd'], x['an'] + '.gsc')
            if not os.path.exists(g):
                if no_psc: warn('no .gsc for %s (%s)' % (x['a']['name'], g)); continue
                raise SystemExit('no .gsc for %s (%s): LSW1 extract incomplete' % (x['a']['name'], g))
            jl.append((g, '%s/psc/%s.psc' % (out, x['rn']), scene_near(os.path.splitext(g)[0] + '.txt', x['an'])))
    if no_psc: print('psc: skipped (--no-psc)')
    else:
        import workers
        bad = 0; rough = []
        # The scenes converted one by one further down go through the pool too (gen_psc then finds them made), and the biggest
        # start first: a big one started last would run on alone. The Diner's is the one diner_install.py has just made.
        dpsc = out + '/psc/diner_episode4ending_a.psc'
        if diner: I.reuse_psc(os.path.join(diner, 'psc', 'episode4ending_a.raw.psc'), dpsc)
        extra = ([(lsw1_src('stuff/vehicle_things.gsc'), out + '/psc/lsw1_vehicle_things.psc'),
                  (lsw1_src('levels/bonus/mini_runner/mini_runner.gsc'), out + '/psc/mini_runner.psc')] +
                 [(lsw1_src('chars/%s/%s.gsc' % (c, c)), out + '/psc/char_%s.psc' % c) for c in VEHICLE_SCENES] +
                 ([] if only else [(lsw1_src('stuff/ps2_bits.gsc'), out + '/psc/ps2_bits_l1.psc')]) +
                 ([(I.HUB_SRC + '/map_e.gsc', dpsc)] if diner else []))
        todo = sorted(jl + [j for j in extra if os.path.exists(j[0])], key=lambda j: -os.path.getsize(j[0]))
        for o, s in workers.each(I.gen_psc, todo, jobs):
            if s.startswith('error'): print('  psc', o, s); bad += 1
            if s.endswith(I.ROUGH): rough.append(os.path.basename(o)[:-4])
        print('psc: %d scenes, %d errors' % (len(jl), bad))
        if bad: raise SystemExit('psc conversion errors')
        if rough: print('NOTE: %d scenes were made without the depth lifts worked out for them (tools/make_lifts.py): parts may show through there: %s' % (len(rough), ' '.join(sorted(rough))))
        # LSW1's stuff\vehicle_things (HUD models lap1..lap3 + arrow for the podrace LAP banner / pacemaker glow) as a
        # NEW file; src/lsw1_pod.c l1pod_level_hook loads it for the podrace level. LSW2's stuff\vehicle_things.psc stays.
        vt = lsw1_src('stuff/vehicle_things.gsc')
        if not os.path.exists(vt): raise SystemExit('no %s: LSW1 extract incomplete' % vt)
        vpsc, st = I.gen_psc((vt, out + '/psc/lsw1_vehicle_things.psc'))
        if st.startswith('error'): raise SystemExit('lsw1_vehicle_things psc: ' + st)
        put('stuff/lsw1_vehicle_things.psc', open(vpsc, 'rb').read())
        print('stuff/lsw1_vehicle_things.psc: LSW1 vehicle_things (%s)' % st)
        # the superkit (17 pieces) of the True Jedi status page; src/lsw1_statuskits.c loads it
        rs = lsw1_src('levels/bonus/mini_runner/mini_runner.gsc')
        if not os.path.exists(rs): raise SystemExit('no %s: LSW1 extract incomplete' % rs)
        vpsc, st = I.gen_psc((rs, out + '/psc/mini_runner.psc'))
        if st.startswith('error'): raise SystemExit('mini_runner psc: ' + st)
        put('chars/minikits/mini_runner/mini_runner.psc', open(vpsc, 'rb').read())
        print('chars/minikits/mini_runner: LSW1 superkit (%s)' % st)
        # LSW1's vehicle character scenes (whole bodies: the MTT's hull ...): src/lsw1_charscn.c loads them where LSW1's
        # area flags ask for them (issue #30, tools/mk_charscn.py); no area loads republicgunship. royalnaboostarship (#120):
        # LSW1's own hull too, over TT's .psc in the LSW2 archive. LSW2 never loads that file (its vehicle-scene loader
        # 0xff2c0 knows only the Falcon, Slave I and the shuttle), and drawn in the port's cuts it showed pink stripes and
        # left out the engine pods and parts of the underside; LSW1's converts like the others (one gloss instance).
        for cn in VEHICLE_SCENES:
            cg = lsw1_src('chars/%s/%s.gsc' % (cn, cn))
            if not os.path.exists(cg): raise SystemExit('no %s: LSW1 extract incomplete' % cg)
            cpsc, st = I.gen_psc((cg, out + '/psc/char_%s.psc' % cn))
            if st.startswith('error'): raise SystemExit('%s psc: %s' % (cn, st))
            put('chars/%s/%s.psc' % (cn, cn), open(cpsc, 'rb').read())
            print('chars/%s/%s.psc: LSW1 vehicle scene (%s)' % (cn, cn, st))
        # LSW1's six ship HUD icons (pods, starfighters, gunships) as icon scenes the engine loads per character
        import mk_ship_icons as SI
        for nm, data in SI.build(open(os.path.join('work/lsw2psp', SI.TEMPLATE), 'rb').read(), open(vt, 'rb').read()).items():
            put('stuff/icons/%s.psc' % nm, data)
        print('stuff/icons: %d LSW1 ship icons' % len(SI.ICONS))
        # the weapon models of LSW1's extras (mug, brush, three blasters): one scene, src/lsw1_extras.c loads it
        import mk_weapons
        put('stuff/icons/lsw1_extras.psc', mk_weapons.build(lsw1_src('stuff/things.gsc'), out + '/psc/lsw1_extras.psc'))
        print('stuff/icons/lsw1_extras.psc: %s' % ' '.join(mk_weapons.MODELS))

    # ---- SetHint remap: LSW1 hint ids 600-659 are LSW2 hints' ids; give LSW1's hints NEW text ids ------------------
    hint_ids = set()
    hrx = re.compile(rb'(?:(?:SetHint|SetHintComplete|CancelHint)\s+"id=|(?:HintAvailable|HintComplete)\s+"|CurrentHintId\s*[!=]=\s*"?)(\d+)\b', re.I)
    for p in plan:
        for src in [x['sd'] + '/ai' for x in p['areas']] + [p['chap'] + '/ai']:
            for f in sorted(glob.glob(src + '/*.scp'), key=lambda p: p.upper().replace('/', chr(92)).split(chr(92))):
                hint_ids |= {int(v) for v in hrx.findall(open(f, 'rb').read())}
    hint_ids |= set(range(624, 638)) | {640, 652} | set(range(665, 673))   # Dexter's shop: its 13 hints and the names of its 10 extras
    hint_ids |= {0x26a, 0x275, 0x27e}     # hints shown by LSW1 area CODE (Dogfight_A, Gungan_B JarJarHint, PodRace_B):
                                          # src/lsw1_hud.c finds their new ids in build/lsw1/lsw1_hint_map.h
    # ---- text additions (computed here: needs LSW2 english ids to find free ids) ----------------------------------
    lsw2_ids = {}
    for lang in LANGS:
        pth = 'work/lsw2psp/stuff/text/%s.txt' % lang
        ids = set()
        if os.path.exists(pth):
            for ln in open(pth, 'rb').read().decode('utf-8-sig', 'replace').split(LF):
                m = re.match(r'\s*(\d+)\b', ln)
                if m: ids.add(int(m.group(1)))
        lsw2_ids[lang] = ids
    used_new = set()
    for l in levels:
        if l['name_text'] >= 0: used_new.update([l['name_text']])
        if l['crawl_text'] >= 0: used_new.update(range(l['crawl_text'], l['crawl_text'] + 5))
    extra_add = {}
    for f in text_add:
        for k, v in json.load(open(f)).items(): extra_add[int(k)] = v
    used_new |= set(extra_add)
    hint_map = {}
    # LSW1's episode names / titles drawn atop a chapter's crawl (src/lsw1_flow.c, #65; 571/572: the bonus level's).
    # They take ids after every hint, so the hints keep their ids. They share the map (l1_hint_text) only.
    title_ids = [500, 501, 530, 531, 560, 561, 571, 572]
    if hint_remap and hint_ids:
        taken = lsw2_ids['english'] | used_new
        # free ids inside LSW2's 600-699 hint block first, then any free id below 1550: the text loader 0x15873c only
        # loads ids 1..1549 (lsw1_manifest.TEXT_MAX), so ids from 1550 up never had a text (and never showed)
        nxt = iter([i for i in range(600, 700) if i not in taken] + [i for i in range(1000, 1550) if i not in taken])
        for h in sorted(hint_ids) + [t for t in title_ids if t not in hint_ids]:
            try: hint_map[h] = next(nxt)
            except StopIteration: raise SystemExit('no free text id below 1550 left for LSW1 hint %d' % h)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'lsw1_hint_map.h'), 'w') as f:   # read by src/lsw1_hud.c (#include ../build/lsw1/...)
        f.write('/* generated by tools/lsw1_install.py: {LSW1 hint text id, installed text id} */' + chr(10) +
                '#define L1_HINT_MAP_ROWS ' + ''.join('{%d,%d},' % (h, n) for h, n in sorted(hint_map.items())) + chr(10))
    hint_text = {}
    text_add_all = {}                              # id -> {lang: str}
    en1 = I.charnames.lsw1_text('english')
    for lang in LANGS:
        l1 = I.charnames.lsw1_text(lang) or {}
        for l in levels:
            e = pl[l['code']]['e']
            o_name = l['lsw1_name_text'] if l.get('lsw1_name_text', -1) >= 0 else e['text']
            o_crawl = l['lsw1_crawl_text'] if l.get('lsw1_crawl_text', -1) >= 0 else e['crawl']
            pairs_t = ([(l['name_text'], o_name)] if l['name_text'] >= 0 else []) + \
                      ([(l['crawl_text'] + k, o_crawl + k) for k in range(5)] if l['crawl_text'] >= 0 else [])
            for new, old in pairs_t:
                v = l1.get(old) if old in l1 else en1.get(old)
                text_add_all.setdefault(new, {})[lang] = v if v is not None else ''
        for h, n in hint_map.items():
            v = l1.get(h) if h in l1 else en1.get(h)
            text_add_all.setdefault(n, {})[lang] = v if v is not None else ''
    for k, v in extra_add.items():
        text_add_all[k] = {lang: (v if isinstance(v, str) else v.get(lang, v.get('english', ''))) for lang in LANGS}
    existing = {i for i in text_add_all if i in lsw2_ids['english']}
    if existing and lsw2_ids['english']:
        raise SystemExit('text ids %s already exist in LSW2 stuff/text/english.txt: they would show LSW2 text. Re-run '
                         'lsw1_manifest.py with --text <LSW2 english.txt> so it allocates ids above LSW2\'s max' % sorted(existing)[:12])
    json.dump({str(k): v for k, v in sorted(text_add_all.items())}, open(out + '/text_add.json', 'w'), indent=1, ensure_ascii=False)
    # every hint command takes the new id (SetHint / SetHintComplete / CancelHint "id=N", HintAvailable / HintComplete "N",
    # CurrentHintId == "N"): LSW1's 601.. are LSW2's own hints on the PSP (SetHintComplete marked those complete in the save)
    # CurrentHintId is compared quoted or bare, with == or != (Negotiations A level1.scp)
    hrepl = (lambda d: re.sub(rb'((?:SetHint|SetHintComplete|CancelHint)\s+"id=|(?:HintAvailable|HintComplete)\s+"|CurrentHintId\s*[!=]=\s*"?)(\d+)(\b)',
                              lambda m: m.group(1) + str(hint_map.get(int(m.group(2)), int(m.group(2)))).encode() + m.group(3), d, flags=re.I)) \
        if hint_map else (lambda d: d)

    # ---- per level / area files -------------------------------------------------------------------------------------
    cut_used = {}; cut_level = {}; level_intro = set(); audio = {}; caps = {}
    cuts_table = I.CUTS
    for p in plan:
        l = p['l']; ldir = 'levels/' + l['dir'].lower().replace(BS, '/')
        rep = dict(code=l['code'], dir=l['dir'], areas=[x['a']['name'] for x in p['areas']])
        for x in p['areas']:
            a = x['a']; sd = x['sd']; an = x['an']; rn = x['rn']; rdir = x['rdir']
            cuts = [cuts_table[i]['name'].split(BS)[-1].lower() for i in l1elf.area_cuts(x['ea']['raw'])] if cuts_table else []
            if x['kind'] == 'status': continue                        # the global status scene is used; no files
            for c in cuts: cut_used.setdefault(c, True); cut_level.setdefault(c, l)
            if cuts and x['kind'] == 'cut': level_intro.add(cuts[0])  # auto-play on area entry (LSW2 keyword)
            psc = '%s/psc/%s.psc' % (out, rn)
            if os.path.exists(psc): pairs['%s/%s.psc' % (rdir, rn)] = os.path.abspath(psc)   # referenced in place (big)
            rd = lambda e: open(os.path.join(sd, an + '.' + e), 'rb').read() if os.path.exists(os.path.join(sd, an + '.' + e)) else b''
            ptl0 = rd('ptl')
            ptl_aug, added = I.ptl_add_shared(ptlfile.upgrade(ptl0) if ptl0 else ptl0, rd('anm'))
            if x['kind'] != 'cut': ptl_aug, eng = ptlfile.add_engine(ptl_aug, an, os.path.join('work', 'lsw1'))     # what LSW1's program plays
            if added: print('  %s.ptl: +LSW1 shared %s' % (an, b', '.join(added).decode()))
            gscp = os.path.join(sd, an + '.gsc')
            gsc = open(gscp, 'rb').read() if os.path.exists(gscp) else b''
            for ext in ('anm', 'cns', 'for', 'par', 'ptl', 'rtl', 'ter', 'txt'):      # par: flying debris, every old version still loads (0xbf090)
                f = os.path.join(sd, an + '.' + ext)
                d = open(f, 'rb').read() if os.path.exists(f) else (b'' if ext == 'txt' and cuts else None)
                if ext == 'ptl': d = ptl_aug or None
                if d is None: continue
                if ext == 'rtl':
                    d2 = haze(d, rd('txt'))
                    if d2 != d: print('  %s.rtl: +distance haze' % an); d = d2
                if ext == 'cns': d, np = cnsfile.convert(d); report.setdefault('pickups', {})[a['name']] = np   # LSW2 ignores .cns other than v1
                if ext == 'for': d, _ = forcefile.convert(d, an)   # LSW2 rejects .for newer than v6
                if ext == 'anm':
                    d = I.anm_filter(d, gsc, an, ptl_aug)
                    if d is None: continue
                if ext == 'ter' and gsc: d, _ = terfix.door_unlink(d, gsc); d, _ = terfix.unrotate_platforms(d, gsc)
                if ext == 'txt':
                    d = fix(d)
                    # a door to "map" ends the level in LSW1 (door handler 0x250a88: target 0x7b -> level end); our
                    # "map" is the Cantina, so send it to the level's status area like the cuts' goto_level below
                    # (story: status area; free play: the PSP door handler 0x125d3c ends the level, flag 0x20)
                    if not l.get('is_ending') and l.get('status_area', -1) >= 0:
                        sn = areas[l['status_area']]['name']
                        t0 = d.decode('latin-1')
                        t1 = re.sub(r'(?is)(door_start.*?door_end)',
                                    lambda m: re.sub(r'(?i)(\blevel\s*=\s*)"map"', lambda k: k.group(1) + '"%s"' % sn, m.group(1)), t0)
                        if t1 != t0:
                            d = t1.encode('latin-1'); print('  %s.txt: door level="map" -> "%s"' % (an, sn))
                            report.setdefault('door_map_status', {})[a['name']] = sn
                    d = obstacle_words(d.decode('latin-1')).encode('latin-1')
                    d = obstacle_cut_names(d.decode('latin-1'), cuts_table, an).encode('latin-1')
                    d = psp_nearclip(d, an)
                    if gsc:
                        d2 = gen_disp.obstacle_fix(d.decode('latin-1'), gsc).encode('latin-1')
                        if d2 != d: print('  %s.txt: obstacle obj names repaired' % an); d = d2
                    ff = os.path.join(sd, an + '.for')
                    if os.path.exists(ff):
                        bu = forcefile.blowups(open(ff, 'rb').read(), an, d.decode('latin-1'))
                        if bu:
                            print('  %s.txt: +blowup %s' % (an, re.findall(r'force_name="([^"]+)"', bu)))
                            d = d.rstrip() + b'\r\n\r\n' + bu.encode('latin-1')
                    if a['name'].lower() in AREA_MUSIC:
                        d = ''.join('%s="%s"' % t + CR + LF for t in zip(('music', 'music_other'), AREA_MUSIC[a['name'].lower()])).encode() + d
                    if cuts:      # LSW2 declares an area's cutscenes in its .txt (LSW1 kept them in the ELF)
                        d = ('cutscenes_start' + CR + LF + ''.join(chr(9) + 'cutscene="lsw1' + BS + c + '"' + CR + LF for c in cuts) +
                             'cutscenes_end' + CR + LF + CR + LF).encode('latin-1') + d
                put('%s/%s.%s' % (rdir, rn, ext), d)
            # terrain capacities for the area record (A1 reads area_caps.json)
            tf = os.path.join(sd, an + '.ter')
            if os.path.exists(tf):
                tb = open(tf, 'rb').read()
                caps[a['name']] = dict(terlist=terfix.terlist_needed(tb),
                                       # every type-1 entry is bound (0x56aa4) and counts against the cap; platform_count
                                       # misses entries its position match cannot find (Retake_F: 160 found, 178 entries)
                                       platforms=max(128, (max(terfix.platform_count(tb, gsc), sum(1 for q in terfix.platform_blocks(tb) if q[3] == 1)) + 15) // 16 * 16) if gsc else 128)
            aid = os.path.join(sd, 'ai')
            if os.path.isdir(aid):
                have = set()
                for f in sorted(glob.glob(aid + '/*')):
                    b = os.path.basename(f).lower()
                    if b == an + '.ai2': b = rn + '.ai2'
                    d = open(f, 'rb').read()
                    if b.endswith(('.scp', '.txt')): d = script_words(hrepl(fix_scp(d) if b.endswith('.scp') else fix(d)))
                    d = scp_patch(an, b, d)
                    if b == rn + '.ai2': d = ai2_from_lsw2(an, d)
                    put('%s/ai/%s' % (rdir, b), d); have.add(b)
                for f in sorted(glob.glob(p['chap'] + '/ai/*')):      # chapter-level scripts as fallback
                    b = os.path.basename(f).lower()
                    if b.endswith('.ai2'):
                        if b != an + '.ai2' or rn + '.ai2' in have: continue
                        b = rn + '.ai2'
                    if b in have: continue
                    d = open(f, 'rb').read()
                    if b.endswith(('.scp', '.txt')): d = script_words(hrepl(fix_scp(d) if b.endswith('.scp') else fix(d)))
                    put('%s/ai/%s' % (rdir, b), d)
            cai = os.path.join(p['chap'], 'ai', an + '.ai2')
            if os.path.exists(cai): put('%s/ai/%s.ai2' % (ldir, rn), open(cai, 'rb').read())
        # level root: chapter scripts, then the generated level txt (ONE LSW2 story level txt is the template)
        for f in sorted(glob.glob(p['chap'] + '/*.scp') + glob.glob(p['chap'] + '/script.txt')):
            put('%s/%s' % (ldir, os.path.basename(f).lower()), script_words(hrepl((fix_scp if f.lower().endswith('.scp') else fix)(open(f, 'rb').read()))))
        for f in sorted(glob.glob(p['chap'] + '/ai/*.scp') + glob.glob(p['chap'] + '/ai/script.txt')):
            put('%s/ai/%s' % (ldir, os.path.basename(f).lower()), script_words(hrepl((fix_scp if f.lower().endswith('.scp') else fix)(open(f, 'rb').read()))))
        lt = arg(argv, '--level-template', LEVEL_TEMPLATE)
        lt = open(lt, 'rb').read().decode('latin-1') if os.path.exists(lt) else None
        if lt is None: warn('level template missing: level txt built without LSW2 base keys (PC has it)'); lt = 'characters_start\r\ncharacters_end\r\n'
        put('%s/%s.txt' % (ldir, l['file'].lower()), level_txt(lt, l, p['areas'], I).encode('latin-1'))
        report['levels'].append(rep)

    # ---- cutscenes (.cut identical format; txt filtered; audio converted by tools/cutaudio.py on the PC) ------------
    cut_tracks = set()
    need_audio = {}
    # LSW1 cut record +0x3c bits 0-1 = a cutscene (camera, players held); 0 = played in the game world (podrace avalanche /
    # mushroom1 / mushroom2, Factory_B's conveyor). The PSP's cut keyword in_game (0x19f07c) clears the same bits (+0x48 &=
    # ~3): without it those cuts took the camera and the players.
    in_game = {e['name'].split('\\')[-1].lower() for e in CT if not int(e['words'][14], 16) & 3}
    for c in sorted(cut_used):
        src = lsw1_src('cut/' + c)
        if not os.path.exists(src + '.cut'): print('  missing cut', c); continue
        put_file('cut/lsw1/%s.cut' % c, src + '.cut')
        t = open(src + '.txt', 'rb').read().decode('latin-1') if os.path.exists(src + '.txt') else ''
        # fpsec= stays: the PSP reads it too (0x19effc -> record +0x50, default 30.0 at 0x19f504); a 24 fps cut played at 30 (#95)
        lines = [ln for ln in t.replace(CR, '').split(LF) if not re.match(r'\s*(actor=|draw_world)', ln, re.I)]
        if c in level_intro: lines.insert(0, 'level_intro')
        if c.lower() in in_game: lines.append('in_game'); report.setdefault('cut_in_game', []).append(c)
        track, hold = I.CUT_AUDIO.get(c, (None, False))
        if hold: lines.append('holdaudio')               # the next chained cut keeps this cut's audio playing
        if track: need_audio[track] = True
        t = (CR + LF).join(lines)
        t = psp_nearclip(fix(t.encode('latin-1'))).decode('latin-1')     # its near clip goes before the area's (0x1e745c)
        # LSW1 ends a level with goto_level="map" (its hub). In LSW2 "map" is the Cantina, which our flow sends
        # straight back to the Diner: no status screen, no completion. LSW2's own level-ending cuts name the
        # level's status area (goto_level="moseisley_status"); do the same for every non-ending LSW1 level.
        lv = cut_level.get(c)
        if lv and not lv.get('is_ending') and lv.get('status_area', -1) >= 0 and \
                re.search(r'(?im)^\s*goto_level\s*=\s*"map"\s*$', t):
            sn = areas[lv['status_area']]['name'].lower()
            t = re.sub(r'(?im)^(\s*goto_level\s*=\s*)"map"(\s*)$', lambda m: m.group(1) + '"%s"' % sn + m.group(2), t)
            report.setdefault('cut_goto_status', {})[c] = sn
        put('cut/lsw1/%s.txt' % c, t.encode('latin-1')); report.setdefault('cut_tracks', {})[c] = track
    if '--cutaudio' in argv:
        missing = [tr for tr in need_audio if not os.path.exists('build/cutaudio/%s.at3' % tr.lower())]
        try:
            import cutaudio                                # LSW1-PSP: ffmpeg + patched atracdenc (ATRACDENC / FFMPEG env)
            os.makedirs(cutaudio.OUT, exist_ok=True)
            for r in cutaudio.convert_all([tr.lower() for tr in missing], max(1, jobs)): print('  cutaudio', r)
        except Exception as ex: raise SystemExit('cutscene audio conversion failed: %r' % ex)      # the cutscenes would be silent
    for c in sorted(cut_used):
        track, _ = I.CUT_AUDIO.get(c, (None, False))
        if not os.path.exists(lsw1_src('cut/' + c) + '.cut'): continue
        if track and os.path.exists('build/cutaudio/%s.at3' % track.lower()):
            ct = open(os.path.join(files, 'cut/lsw1/%s.txt' % c), 'rb').read().decode('latin-1')
            if 'sfx=' not in ct: ct = ct.rstrip() + CR + LF + 'sfx="%s"' % track + CR + LF; put('cut/lsw1/%s.txt' % c, ct.encode('latin-1'))
            cut_tracks.add(track)
            if track.lower() not in I.lsw2_disc_audio()['_cutscenes']:   # keep LSW2's own streams
                audio['audio/_cutscenes/%s.at3' % track] = os.path.abspath('build/cutaudio/%s.at3' % track.lower())
        elif track: warn('no cutscene audio for %s (%s): cut plays silent (run cutaudio.py)' % (c, track))

    # ---- shared files, ONE pass: music.txt, audio.cfg (+ .vag), script.txt (+ global scp/ats) ----------------------
    scan = out + '/_scan'
    if os.path.isdir(scan): shutil.rmtree(scan)
    for root in [files] + ([os.path.join(diner, 'files')] if diner and os.path.isdir(os.path.join(diner, 'files')) else []):
        for f in glob.glob(root + '/**/*', recursive=True):
            if os.path.isfile(f) and f.lower().endswith(('.txt', '.scp', '.ai2', '.sfx', '.pad', '.par')):
                q = os.path.join(scan, os.path.relpath(f, root)); os.makedirs(os.path.dirname(q), exist_ok=True); shutil.copyfile(f, q)
    os.makedirs(os.path.join(scan, '_src'), exist_ok=True)    # sample names only the port's C code plays (+ l1_sfx_preload_tab.h)
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', '*.[ch]')):
        shutil.copyfile(f, os.path.join(scan, '_src', os.path.basename(f)))
    I.FILES = scan                                           # install_sfx scans this dir for the sample names used
    if os.path.exists('work/lsw2psp/audio/audio.cfg') and os.path.isdir('work/lsw1/audio'):
        I.install_sfx(put, put_file)
        I.install_music(put, audio, cut_tracks)
        I.install_globals(put, put_file)
    else: warn('work/lsw2psp or work/lsw1/audio missing: audio.cfg / music.txt / script.txt NOT merged (test tree)')
    with open(out + '/audio_files.txt', 'w') as f:
        for k in sorted(audio): f.write('%s=%s\n' % (k, audio[k]))

    # ---- charstxt.fpk (one registry) and stuff/text (one set of language files) -----------------------------------
    import merge_shared
    fpks = list(chars_fpk)
    if diner and os.path.exists(os.path.join(diner, 'pairs_chars.txt')):
        for ln in open(os.path.join(diner, 'pairs_chars.txt')):
            k, _, v = ln.strip().partition('=')
            if k.lower().replace('/', BS) == 'chars' + BS + 'charstxt.fpk' and os.path.exists(v): fpks.append(v)
    if fpks:
        base = 'work/lsw2psp/chars/charstxt.fpk'
        if os.path.exists(base):
            data, rp = merge_shared.merge_fpk(base, fpks); put('chars/charstxt.fpk', data)
            report['charstxt'] = rp; print('charstxt.fpk: %s' % rp)
        else: warn('work/lsw2psp/chars/charstxt.fpk missing: registry not merged')
    if text_add_all or TEXT_REPLACE:
        n = merge_shared.write_text(text_add_all, 'work/lsw2psp/stuff/text', LANGS, put, replace=TEXT_REPLACE)
        print('text: %d ids appended to %d language files' % (len(text_add_all), n))

    # ---- the Diner's doors -> manifest area names ------------------------------------------------------------------
    if diner:
        import diner_retarget
        for rel, data, rp in diner_retarget.retarget_dir(diner, man, ren):
            put(rel, data); report.setdefault('diner_retarget', []).append(rp); print('diner:', rp)
        # The Diner scene again, with this run's gen_disp (2026-12-07 decal fix: decals kept in place by draw order
        # instead of lifted 3 cm, e.g. the floating table-top squares). Same steps as work\diner\tools\diner_install.py;
        # pairs_lsw1.txt is added last, so this replaces the copy in the Diner archive / Diner pair list.
        if not no_psc:
            dpsc, st = I.gen_psc((I.HUB_SRC + '/map_e.gsc', out + '/psc/diner_episode4ending_a.psc'))
            if st.startswith('error'): raise SystemExit('Diner psc: ' + st)
            dtmp = out + '/psc/diner_episode4ending_a.named.psc'
            shutil.copyfile(dpsc, dtmp); I.hub_special_names(dtmp)
            put('levels/episode_iv/ending/episode4ending_a/episode4ending_a.psc', open(dtmp, 'rb').read())
            print('diner: scene regenerated (%s)' % st)
        # LSW1's own .ai2 (diner_install.py adds Dexter and WA-7 as standing creatures): src/lsw1_crowd.c brings them in as LSW1 does
        put('levels/episode_iv/ending/episode4ending_a/ai/episode4ending_a.ai2', open(I.HUB_SRC + '/ai/map_e.ai2', 'rb').read())
        # The Diner's effects again, as diner_install.py makes them (issue #136): a Diner archive built before that step
        # (2026-12-11) lacks what LSW1's program plays there, e.g. YODA_HOVER_01, the dust under Yoda while he hovers
        # (src/lsw1_fx.c), and JAR_JUMP. Only effects are added, so the Diner's .anm (filtered against its .ptl) stays valid.
        dptl, _ = I.ptl_add_shared(open(I.HUB_SRC + '/map_e.ptl', 'rb').read(),
                                   open(I.HUB_SRC + '/map_e.anm', 'rb').read() if os.path.exists(I.HUB_SRC + '/map_e.anm') else b'')
        dptl, eng = ptlfile.add_engine(dptl, 'map_e', os.path.join('work', 'lsw1'))
        put('levels/episode_iv/ending/episode4ending_a/episode4ending_a.ptl', dptl)
        print('diner: effects %s' % ', '.join(eng))
        # Its Force objects again (#167): a Diner archive built earlier has them all skip the line-of-sight test.
        put('levels/episode_iv/ending/episode4ending_a/episode4ending_a.for', forcefile.convert(open(I.HUB_SRC + '/map_e.for', 'rb').read())[0])

    if not only: install_titles(put)            # the title screen (#138)
    if not only: install_save_icon(put)         # the save data icon (#139)
    if not only: install_memcard_icon(put, out) # LSW1's autosave icon (#88)

    # ---- checks + outputs -------------------------------------------------------------------------------------------
    lsw2_files = set()
    if os.path.exists('work/lsw2psp_files.txt'):
        lsw2_files = {ln.split()[0].lower() for ln in open('work/lsw2psp_files.txt', encoding='latin-1') if ln.strip()}
    diner_pairs = set()
    if diner and os.path.exists(os.path.join(diner, 'pairs_diner.txt')):
        diner_pairs = {ln.split('=')[0].lower().replace(BS, '/') for ln in open(os.path.join(diner, 'pairs_diner.txt')) if '=' in ln}
    # An LSW1 sample at a path the LSW2 archive also has: LSW2's recording stays when LSW2's audio.cfg plays that file. When
    # it does not (five footstep recordings, FS_JWalkS2 ...: LSW2 left them out of its sound list), it is a leftover only
    # LSW1's areas play, so it is LSW1's own recording that goes there (#121: different takes, 0.5x to 2.8x as loud).
    # Without LSW2's audio.cfg (a test tree), nothing is known to be unplayed: every shared sample keeps LSW2's recording.
    l2_cfg = 'work/lsw2psp/audio/audio.cfg'
    l2_played = ({m.lower().replace(BS, '/') + '.vag' for m in re.findall(r'(?i)\bfname\s+"([^"]+)"',
                  open(l2_cfg, 'rb').read().decode('latin-1'))} if os.path.exists(l2_cfg) else None)
    shared_sfx = [k for k in pairs if k in lsw2_files and k.startswith('audio/_soundfx/') and k not in SHARED and k not in diner_pairs]
    keep_lsw2 = sorted(k for k in shared_sfx if l2_played is None or k in l2_played)
    lsw1_takes = sorted(k for k in shared_sfx if l2_played is not None and k not in l2_played)
    for k in keep_lsw2: del pairs[k]
    if keep_lsw2:
        report['sfx_kept_lsw2'] = keep_lsw2
        print('sfx: %d LSW1 samples share a path with LSW2 samples: LSW2 kept' % len(keep_lsw2))
    if lsw1_takes:
        report['sfx_lsw1_takes'] = lsw1_takes
        print('sfx: %d LSW1 recordings over LSW2 files its sound list never plays' % len(lsw1_takes))
    clash = sorted(k for k in pairs if k in lsw2_files and k not in SHARED and k not in REPLACE_LSW2 and k not in diner_pairs and k not in lsw1_takes)
    if clash: raise SystemExit('REFUSING: would overwrite LSW2 files: %s' % clash[:10])
    os.makedirs(build, exist_ok=True)
    with open(os.path.join(build, 'pairs_lsw1.txt'), 'w') as f:
        for k in sorted(pairs): f.write('%s=%s\n' % (k.replace('/', BS), pairs[k]))
    json.dump(caps, open(os.path.join(build, 'area_caps.json'), 'w'), indent=1)
    json.dump(report, open(out + '/report.json', 'w'), indent=1)
    print('LSW1 levels: %d levels, %d areas, %d files -> %s (no deletes, %d shared files merged)'
          % (len(plan), sum(len(p['areas']) for p in plan), len(pairs), os.path.join(build, 'pairs_lsw1.txt'),
             len([k for k in pairs if k in SHARED])))


FOG_LEN = 0x4c                                       # a fog entry of a .rtl (32 of them)


# The near clip of the play areas. LSW1 has 0.021 and 24 bits of depth; the PSP has 16 bits, and a depth step is the smaller the
# farther the near clip: 3 mm at 10 units with 0.5, 10 mm with 0.15, 15 mm with 0.1. With a small one more surfaces a few mm
# apart need the depth lifts (LSW1-PSP/tools/lifts.py, #89, #212; Retake_D's raised portcullis behind the wall over its archway,
# #115), which are worked out for the area's near clip. With a big one what stands right before the camera is cut away. So each area
# has the biggest that cuts nothing its cameras see, in play (build/test/check_near_view_212.py) and in its cutscenes: 0.5 where nothing
# comes nearer than 0.53, 0.3 where nothing comes nearer than 0.35, Vader_C 0.25 (0.28), else 0.15, the engine's own; LSW1's where its own is higher (the podrace
# 0.121, Gunship_A 0.35, Kashyyyk_A 0.3, Dogfight_A 0.5). At 0.15 a camera that passes through a wall still sees into it for a moment, as in LSW2's
# levels. Negotiations_A's .txt has no settings block: psp_nearclip adds one. The Diner (map_e, the hub) has 0.1.
# Scenes whose cutscene has a near clip of its own (0.021, so 0.1 here), which goes before the area's (0x1e745c); this area names none
CUT_NEAR = 'retake_intro1',
PSP_NEARCLIP = {
    'bonus_a': 0.15, 'bonus_b': 0.15, 'cruiser_a': 0.3, 'cruiser_b': 0.15, 'cruiser_c': 0.15, 'cruiser_d': 0.5,
    'cruiser_e': 0.3, 'cruiser_f': 0.15, 'cruiser_g': 0.5, 'dogfight_a': 0.5, 'dooku_b': 0.5, 'dooku_c': 0.15,
    'factory_a': 0.5, 'factory_b': 0.5, 'factory_d': 0.5, 'factory_e': 0.5, 'factory_f': 0.5, 'factory_g': 0.5,
    'grievous_a': 0.15, 'gungan_a': 0.15, 'gungan_b': 0.5, 'gungan_c': 0.15, 'gungan_e': 0.15, 'gunship_a': 0.35,
    'gunship_b': 0.5, 'jedi_b': 0.5, 'kamino_a': 0.3, 'kamino_c': 0.15, 'kamino_d': 0.15, 'kamino_e': 0.15,
    'kamino_f': 0.5, 'kashyyyk_a': 0.3, 'kashyyyk_b': 0.15, 'kashyyyk_c': 0.3, 'kashyyyk_d': 0.15, 'maul_a': 0.5,
    'maul_b': 0.15, 'maul_d': 0.15, 'maul_e': 0.3, 'maul_f': 0.15, 'negotiations_a': 0.15, 'negotiations_b': 0.15,
    'negotiations_c': 0.5, 'podrace_a': 0.121, 'podrace_b': 0.121, 'podrace_c': 0.121, 'rescue_a': 0.15, 'rescue_b': 0.3,
    'rescue_c': 0.15, 'rescue_e': 0.3, 'retake_a': 0.15, 'retake_b': 0.15, 'retake_d': 0.15, 'retake_e': 0.15,
    'retake_f': 0.15, 'retake_g': 0.15, 'temple_a': 0.15, 'temple_b': 0.15, 'temple_c': 0.15, 'vader_a': 0.5,
    'vader_b': 0.15, 'vader_c': 0.25}


def psp_nearclip(txt, area=''):
    """LSW1's gameplay near clip (0.021 in 65 areas) on the PSP's 16-bit depth buffer: one depth step is ~7 cm at 10 units,
    so near-coplanar surfaces z-fight. TT's own PSP port of LSW1's Maul levels (LSW2 maul_b / maul_d / maul_e.txt) uses
    nearclip=0.1 in the gameplay settings and keeps 0.021 only in the cut_scene_only block; the same here, and the value of
    PSP_NEARCLIP for the areas listed there. The PSP engine reads the first block only (0x197d38) and does not know
    cut_scene_only, so an area has one near clip, in its cutscenes as well, unless the cutscene's own .txt names one."""
    t = txt.decode('latin-1')
    lo = PSP_NEARCLIP.get((area or '').lower(), 0.1)
    def one(m):
        b = m.group(0)
        if re.search(r'(?im)^\s*cut_scene_only\s*$', b): return b
        return re.sub(r'(?im)^(\s*nearclip\s*=\s*)(-?[\d.]+)', lambda k: k.group(1) + ('%g' % lo if float(k.group(2)) < lo else k.group(2)), b)
    if not re.search(r'(?i)settings_start', t) and (area or '').lower() in PSP_NEARCLIP:
        # Negotiations_A: no settings block, it plays with the engine's 0.15. The parser (0x197d38) sets only what a block names
        t = t.rstrip() + '\r\n\r\nsettings_start=1\r\n\tnearclip=%g\r\nsettings_end\r\n' % lo
    return re.sub(r'(?is)settings_start.*?settings_end', one, t).encode('latin-1')


def scene_near(path, area):
    """The near clip the area is played with (gen_disp: how deep its depth steps reach). What belongs to no area is seen in all: the smallest"""
    if area.lower() in CUT_NEAR or area.lower() in VEHICLE_SCENES: return 0.1      # those have a .txt too, but no near clip of their own
    if not os.path.exists(path): return 0.1
    t = psp_nearclip(open(path, 'rb').read(), area).decode('latin-1')
    v = [float(x) for b in re.findall(r'(?is)settings_start.*?settings_end', t) if not re.search(r'(?im)^\s*cut_scene_only\s*$', b)
         for x in re.findall(r'(?im)^\s*nearclip\s*=\s*(-?[\d.]+)', b)]
    return min(max(min(v), 0.1), 1.0) if v else 0.15          # the engine keeps it between .05 and 1 (0x192698); .15 where nothing is set


def haze(rtl, txt):
    """LSW1 keeps an area's distance haze in the settings of its .txt (only with the word use_fog, 0x2aa6a0 / 0x224208); LSW2 keeps
    it in the light file, as a fog entry with a place and a range (0xaba38). Same values, one entry for the whole area."""
    s = re.sub(r'//[^\r\n]*', '', txt.decode('latin-1'))
    at = {(3, 0x2c84): 0x2304, (4, 0x4f84): 0x4604, (5, 0x4f84): 0x4604}.get((rtl[0], len(rtl)))     # version 3: before the loader (0xa87e4) moves them
    if at is None or not re.search(r'(?i)(?<!\w)use_fog(?!\w)', s): return rtl
    v = [re.search(r'(?i)(?<!\w)fog%s=\s*(-?[\d.]+)' % k, s) for k in ('near', 'far', 'r', 'g', 'b', 'a')]
    if not all(v): return rtl
    near, far = float(v[0].group(1)), float(v[1].group(1)); col = [max(0, min(255, int(float(x.group(1))))) for x in v[2:]]
    col[3] = min(col[3], 127)
    if not col[3] or far <= near or any(struct.unpack_from('<I', rtl, at + i * FOG_LEN + 0x14)[0] for i in range(32)): return rtl
    e = bytearray(FOG_LEN); struct.pack_into('<2f4B', e, 0, near, far, *col)
    struct.pack_into('<I', e, 0x14, 1); struct.pack_into('<4f', e, 0x1c, 100000.0, 0.0, 0.0, 0.0)
    return rtl[:at] + bytes(e) + rtl[at + FOG_LEN:]


def obstacle_cut_names(t, table, an):
    """An obstacle's cut_scene="..." is the first cut of LSW1's table (0x36a0d0, 0x40 a record) whose name contains it, in any
    case (LSW1 0x29dc5c: 0x106930 is a case-insensitive substring search). The PSP does not read cut_scene= in obstacles (only in
    doors, 0x198c60): the port's area code plays these cuts (Gungan_A's rescue: lsw1_area_ep1.c, #95). The full name written here
    is the one that code and the scripts use (Gungan_A: "ep1_invasionofnaboo_gungana_outro" -> ..._outro1)."""
    names = [e['name'].split('\\')[-1] for e in table or []]
    def one(m):
        w = m.group(2); lw = w.lower()
        if not names or any(n.lower() == lw for n in names): return m.group(0)
        hit = next((n for n in names if lw in n.lower()), None)
        if hit is None: return m.group(0)
        print('  %s.txt: obstacle cut_scene "%s" -> "%s" (LSW1 substring match)' % (an, w, hit.lower()))
        return m.group(1) + hit.lower() + m.group(3)
    t = re.sub(r'(?i)(\bcut_scene\s*=\s*")([^"]*)(")', one, t)
    # the area code finds the gadget by name (0x187a1c compares the obstacle's name=): one without a name gets its first obj
    def named(m):
        blk = m.group(0); live = re.sub(r'//[^\r\n]*', '', blk)
        if not re.search(r'(?i)\bcut_scene\s*=', live) or re.search(r'(?im)^\s*name\s*=', live): return blk
        o = re.search(r'(?im)^([ \t]*)obj\s*=\s*"([^"]+)"', live)
        if not o: return blk
        print('  %s.txt: cut gadget obj "%s" gets name="%s"' % (an, o.group(2), o.group(2)))
        return re.sub(r'(?i)(obstacle_start[^\r\n]*\r?\n)', lambda k: k.group(1) + o.group(1) + 'name="%s"' % o.group(2) + '\r\n', blk, count=1)
    return re.sub(r'(?is)obstacle_start.*?obstacle_end', named, t)


def obstacle_words(t):
    """LSW1 obstacle words -> LSW2's, as TT did it in the levels both games have (maul_a / maul_d.txt).
    lock=interface (LSW1 flag 0x10): an astromech's panel, with "protocol" (0x600) a protocol droid's (test 0x285b10). LSW2 lets
    every droid in when neither astromech_droid nor protocol_droid is there (0x169dec).
    anim_trigger -> trigger, stay_open -> play_once (TT, all cases). An obstacle without a type (platforms that drop when stood
    on, LSW1 0x292e70) moves once; LSW2's default is open and close.
    auto_start (LSW1 +0x18 0x40000) starts only a type=gadget (+0x22 == 2) whose chain step is next (LSW1 0x291ff4); LSW2
    starts any type, so a locked door with it opened itself at area start (Maul_A hatch_1, Maul_D left / right_circle):
    commented out unless the obstacle is a gadget, as TT did in its maul_a / maul_d.txt."""
    def one(m):
        b = m.group(0)
        live = re.sub(r'//[^\r\n]*', '', b)
        w = 'protocol_droid' if re.search(r'(?im)^\s*protocol\s*$', live) else 'astromech_droid'
        b = re.sub(r'(?i)lock\s*=\s*interface', w, b)
        b = re.sub(r'(?i),(\s*)anim_trigger', r',\1trigger', b)
        b = re.sub(r'(?i)(?<![A-Za-z_])stay_open', 'play_once', b)
        if not re.search(r'(?i)type=gadget', live):
            b = re.sub(r'(?im)^([ \t]*)(auto_start)', r'\1//\2', b)
        if not re.search(r'(?i)type=(door|gadget)', live) and 'play_' not in re.sub(r'//[^\r\n]*', '', b):
            b = re.sub(r'(?i)obstacle_end$', lambda k: 'play_once\r\n' + k.group(0), b)
        return b
    return re.sub(r'(?is)obstacle_start.*?obstacle_end', one, t)


def lsw1_idle_time(m):
    """An Idle line with more words than its time: a trailing // comment (Negotiations_A doorattack.scp: Idle "1.5"
    //Wait for the Intruder Alert to sound). Both games read the comment words as arguments. LSW1's Idle (0x203f20)
    evaluates argv[0] for every plain argument (0x204104: lw s2, 0(s5)), so the time stays "1.5"; the PSP's (0xcdea8)
    evaluates each argument in turn, so the last word wins: "sound" reads 0, and 0 idles for good (#22: the hallway
    droids stayed in Base and never attacked). The line keeps only its first word, as LSW1 reads it (a first word
    of 0 becomes 0.01 s, as LSW1 turns a time of 0 with no mintime / maxtime, 0x204244)."""
    words = re.findall(rb'"([^"]*)"|(\S+)', m.group(2))
    words = [q if q or not u else u for q, u in words]
    if len(words) < 2 or any(re.search(rb'(?i)mintime|maxtime', w) for w in words): return m.group(0)
    w = words[0]
    if re.fullmatch(rb'[-+]?0*\.?0*', w) and w.strip(b'+-.'): w = b'0.01'
    return m.group(1) + b'Idle "%s"' % w


# Per-area script edits, (LSW1 area name, file) -> [(regex, replacement)], each regex must match exactly once.
# maul_a, from TT's own PSP port of this fight (LSW2's maul_a/ai, #117):
#  - mauldroid.scp Base jumps to a state Attack the script does not have; TT's goes to Approach.
#  - darthmaul.scp Base: TT turns the PSP's time-based character update off for Maul (UseTimeBasedUpdate, a PSP command
#    LSW1 does not have). TT's other edit there (EndLoopingAnimation -> SetObstacleRepeating) is not needed: the port
#    has LSW1's EndLoopingAnimation (lsw1_cmds2.c l1a2_end_looping).
SCP_PATCH = {
    ('maul_a', 'mauldroid.scp'): [(rb'(if PreviousResult == 0 goto )Attack\b', rb'\1Approach')],
    ('maul_a', 'darthmaul.scp'): [(rb'(state Base \{\s*Conditions \{\s*\}\s*Actions \{(\r?\n))', rb'\1\t\tUseTimeBasedUpdate "FALSE"\2')],
}


def scp_patch(area, name, d):
    for rx, rep in SCP_PATCH.get((area, name), ()):
        d, n = re.subn(rx, rep, d)
        if n != 1: raise SystemExit('script patch %s/%s: %d matches for %r' % (area, name, n, rx))
    return d


# Per-area AI maps (.ai2) taken from TT's own PSP port of the same LSW1 area (LSW2 PSP disc, work/lsw2psp), #168.
# vader_b: TT's file (format version 17) differs from LSW1's mainly in one node, plus small locator adjustments (CELL
# moved by about 0.01-0.02) and a few link lengths. PLAT1_B, the walkway node past the door, rides on obstacle object
# "door_1" in LSW1; TT attaches it to "door_1a" (flags 6: starts disabled), moved onto door_1a's floor, and recomputes
# its two link lengths. The PSP (0xd63fc) disables a node whose object is not visible (instance +0xb8 bit 2), and when
# the walkway finishes unfolding, chain 3 hides door_1 and shows door_1a (0x18ddd0). With LSW1's node, the walkway node
# is off from then on, the partner has no route past the door, and GoToLocator "Wait2" (party.scp Part2) never moves
# him. TT's eight other LSW1 area maps (maul_a/b/d/e/f, vader_a/c, maul_b's maul_.ai2) differ from LSW1's in no node
# that matters, so they stay LSW1's.
AI2_FROM_LSW2 = {
    'vader_b': 'work/lsw2psp/levels/vader/vader_b/ai/vader_b.ai2',
}


def ai2_from_lsw2(area, d):
    f = AI2_FROM_LSW2.get(area)
    if not f: return d
    if not os.path.isfile(f): raise SystemExit('%s missing (LSW2 PSP extract): needed for %s.ai2' % (f, area))
    return open(f, 'rb').read()


def script_words(d):
    """CycleCharacter: LSW1 really looks for the misspelt "Catagory=" (0x2c44d8), LSW2 for "Category" (0x1c2324).
    LSW1's condition IAm (0x2c6c50 / 0x2c6c80) is not registered on the PSP: the port adds it as L1IAm (lsw1_cmds2.c)
    and LSW1's scripts use that name, so LSW2's own scripts keep the PSP's behaviour. Idle lines: lsw1_idle_time.
    ForceComplete -> ForceFinished (the PSP's name for LSW1's test)."""
    d = re.sub(rb'(?im)^([ \t]*)Idle\b([^\r\n]*//[^\r\n]*)', lsw1_idle_time, d)
    d = re.sub(rb'(?i)\bCatagory\s*=', b'Category=', d)
    d = re.sub(rb'(?<![A-Za-z0-9_])StuckTime(?![A-Za-z0-9_])', b'L1StuckTime', d)    # not registered on the PSP (lsw1_cmds2.c)
    # LSW1's ForceComplete (0x2c7538) tests the object's +0x20 bit 0x1: the PSP's ForceFinished (0x1b6ba8, same resolver
    # 0x1b6b58). The PSP's ForceComplete (0x1b6b78) tests 0x100 instead, which the LSW1 objects need not set: Gungan_B
    # jarjarbinks.scp never left Base for JumpPrompt after the mosaic was built, so Jar Jar did not go to the jump spot (#96).
    d = re.sub(rb'(?<![A-Za-z0-9_])ForceComplete(?![A-Za-z0-9_])', b'ForceFinished', d)
    return re.sub(rb'(?i)\bIAm(?=\s*")', b'L1IAm', d)


# Areas whose track is not their chapter's first one (LSW1 area record +0x30); Kamino_A has two (src/lsw1_music.c chooses)
AREA_MUSIC = {'gungan_a': ['Ep1_2_Action'], 'kamino_a': ['Ep2_1_QuietA_F', 'Ep2_1_QuietB_E'], 'kamino_c': ['Ep2_1_QuietB_E'],
              'kamino_d': ['Ep2_1_QuietB_E'], 'kamino_e': ['Ep2_1_ActionB_E'], 'kamino_f': ['Ep2_1_ActionA_F'],
              'cruiser_d': ['Ep3_2_Action'], 'bonus_a': ['Ep4_Bonus_Action']}


def level_txt(lt, l, alist, I):
    """Level .txt: ONE LSW2 story-level txt as template; characters_start/streaming_start blocks regenerated from the
    manifest (names, not LSW1 table indices); music= LSW1's track when its .at3 exists. Copied from
    install_lsw1_levels.level_txt, which resolves LSW1 char indices and LSW2 slot area names."""
    nm = lambda n: CHAR_ALIAS.get(n.lower(), n)
    party = list(l.get('party', [])); res = list(l.get('residents', [])); cut = list(l.get('cutscene', []))
    res += [c for c in EXTRA_RESIDENTS.get(l['code'], []) if c not in res]
    if l['code'] in P2_SHARE and len(party) > 1:
        print('  %s: player 2 %s -> %s (shared model)' % (l['code'], party[1], party[0])); party[1] = party[0]
    over = (len(party) + len(res)) - 7
    if l['code'] in P2_SHARE and over > 0:
        print('  %s: dropping residents %s (7-character limit)' % (l['code'], res[-over:])); res = res[:-over]
    lines = ['characters_start']
    lines += ['\tcharacter="%s",player' % nm(c) for c in party] + ['']
    lines += ['\tcharacter="%s",resident' % nm(c) for c in res] + ['']
    lines += ['\tcharacter="%s",cutscene' % nm(c) for c in cut]
    lines.append('characters_end')
    seq = [x['rn'] for x in alist]
    st = ['streaming_start']
    for i, n in enumerate(seq[:-1]):
        nxt = [seq[i + 1]]
        prev = [seq[i - 1]] if i > 0 and alist[i]['kind'] == 'play' and alist[i - 1]['kind'] == 'play' else []
        st.append('\tstreaming=' + ','.join('"%s"' % x for x in [n] + prev + nxt))
    st.append('streaming_end')
    lt = re.sub(r'characters_start.*?characters_end', lambda m: (CR + LF).join(lines), lt, flags=re.S)
    lt = re.sub(r'streaming_start.*?streaming_end', lambda m: (CR + LF).join(st), lt, flags=re.S)
    if 'streaming_start' not in lt: lt += CR + LF + (CR + LF).join(st) + CR + LF
    if 'characters_start' not in lt: lt += CR + LF + (CR + LF).join(lines) + CR + LF
    code = l['code']
    if code in I.MUSIC and I.music_available(I.MUSIC[code]):
        m = 'music="%s"' % I.disc_spelling(I.MUSIC[code])     # as music.txt lists it (#61)
        lt = re.sub(r'(?m)^music=.*$', m, lt) if re.search(r'(?m)^music=', lt) else m + CR + LF + lt
    else: lt = re.sub(r'(?m)^music=[^\r\n]*[\r\n]*', '', lt)      # episode endings: none, the cutscenes bring their own
    # True Jedi targets: LSW1's level table; the template's are its own level's. Episode endings have none (0 = no meter).
    for key in ('story_coins', 'freeplay_coins'):
        v = int(l.get(key) or 0); line = '%s=%d' % (key, v)
        lt = re.sub(r'(?m)^%s=[^\r\n]*' % key, line, lt) if re.search(r'(?m)^%s=' % key, lt) else line + CR + LF + lt
    return lt


if __name__ == '__main__':
    main()

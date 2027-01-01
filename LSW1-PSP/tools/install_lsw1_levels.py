"""Install every LSW1 story level into LSW2-PSP's level slots.

usage: install_lsw1_levels.py [in BOOT] [out BOOT] [--no-cutscenes] [--only e1_01,...] [--jobs N]
  -> build/lsw1levels/files/... + build/lsw1levels/pairs.txt (pack.py list) + map.json, patched BOOT.

How it works
* LSW1 level records (SLUS ELF, 0x68 bytes from vaddr 0x368678) give each level's area list and character lists
  (u16 = 0x100 flag | LSW1 character index; flagged and in the resident list = resident, flagged otherwise = player,
  unflagged = cutscene-only).
* Each LSW1 level takes over one LSW2 level slot (MAP). Its areas take over LSW2 area records - the slot's own
  records first, then records of LSW2 bonus levels nobody uses. Files are installed under the record's path/name
  (LSW2 loads levels\\<path>\\<name>.*), references between areas inside .txt/.scp are renamed to match.
* LSW2 already ships PSP builds of LSW1's Darth Maul / Count Dooku / Darth Vader levels (levels\\maul, dooku, vader,
  area records 177-193, unreferenced). Those slots are pointed at them as they are.
* BOOT: the u16 area lists are rebuilt in their packed region, per-area LSW2 code hooks (+8..+0x20) are cleared on
  re-used records, the end-of-level flags are recomputed, native slots get their level path/name strings.
* Level names: the slot's text id gets LSW1's level name (all languages) in build/lsw1text (after charslots.py).
"""
import sys, os, re, json, struct, glob, shutil
sys.path.insert(0, os.path.dirname(__file__))
import workers, lsw1_levels as L1, lsw1_chartab, lsw1_cuttab, lsw2_levels as L2, charslots, charnames, terfix, forcefile, gen_disp
from ttdat import TTDat
BS = chr(92)
OUT = 'build/lsw1levels'
FILES = OUT + '/files'
TEMPLATE = 'work/lsw2psp/levels/episode_iv/blockaderunner/blockaderunner_a/blockaderunner_a.psc'
LIST0, LIST1 = 0x24bedc, 0x24c136           # packed u16 area lists (all levels + the unused maul/dooku/vader ones)

# LSW1 level path -> (LSW2 level slot, native LSW2 level folder or None)
MAP = [
    ('episode_i\\chapter_01', 0, None), ('episode_i\\chapter_02', 1, None), ('episode_i\\chapter_03', 2, None),
    ('episode_i\\chapter_04', 3, None), ('episode_i\\chapter_05', 4, None), ('episode_i\\chapter_07', 5, 'Maul'),
    ('episode_ii\\chapter_02', 9, None), ('episode_ii\\chapter_04', 10, None), ('episode_ii\\chapter_05', 11, None),
    ('episode_ii\\chapter_06', 12, None), ('episode_ii\\chapter_07', 13, 'Dooku'),
    ('episode_iii\\chapter_01', 18, None), ('episode_iii\\chapter_02', 19, None), ('episode_iii\\chapter_04', 20, None),
    ('episode_iii\\chapter_05', 21, None), ('episode_iii\\chapter_06', 22, None), ('episode_iii\\chapter_07', 23, 'Vader'),
    ('episode_i\ending', 6, None), ('episode_ii\ending', 15, None), ('episode_iii\ending', 24, None),
    ('bonus', 27, None),
]
CUTS = lsw1_cuttab.table()
CUT_AUDIO = lsw1_cuttab.cut_audio()   # cut name -> (LSW1 stream name, hold); tracks from tools/cutaudio.py
# Level music: LSW1's own tracks (tools/cutaudio.py --music -> build/musicaudio, shipped as audio\_music\<Name>.at3
# and registered in audio\music.txt). LSW2-PSP only kept Ep1_7/Ep2_5/Ep3_6 (Maul/Dooku/Vader); every other slot
# named a track that is not on the disc, so the levels were silent. Chapter -> LSW1 track number follows LSW1's
# order (LSW2's music.txt labels Ep1_7 Maul, Ep2_5 Dooku, Ep3_6 Vader). Quiet track where there is one.
MUSIC = {'e1_01': 'Ep1_1_Quiet', 'e1_02': 'Ep1_2_Quiet', 'e1_03': 'Ep1_3_Quiet', 'e1_04': 'Ep1_4_Action',
         'e1_05': 'Ep1_5_Quiet', 'e2_01': 'Ep2_1_QuietA_F', 'e2_02': 'Ep2_2_Quiet', 'e2_03': 'Ep2_3_Action',
         'e2_04': 'Ep2_4_Action', 'e3_01': 'Ep3_1_Action', 'e3_02': 'Ep3_2_Quiet', 'e3_03': 'Ep3_3_Action',
         'e3_04': 'Ep3_4_Quiet', 'e3_05': 'Ep3_5_Quiet', 'e4_01': 'Ep4_Bonus_Quiet',
         'e1_06': 'Ep1_7_Quiet', 'e2_05': 'Ep2_5_Quiet', 'e3_06': 'Ep3_6_Action'}
HUB_MUSIC = ('DexInside', 'DexOutside')      # map.txt music= / music_other=
MUSIC_DIR = 'build/musicaudio'


def music_names():
    """LSW1 track names as LSW1 spells them (its ELF's Audio\_Music\<name>_L table), for converted tracks."""
    D = open('work/lsw1_SLUS_210.83.elf', 'rb').read()
    out = {}
    disc = lsw2_disc_audio()['_music']            # LSW1 tracks the LSW2 disc already ships (ep1_1_*, credits2m, ...)
    for m in re.finditer(rb'Audio\\_Music\\([A-Za-z0-9_]+)_L\x00', D):
        n = m.group(1).decode()
        if os.path.exists('%s/%s.at3' % (MUSIC_DIR, n.lower())) or n.lower() in disc: out[n.lower()] = n
    return out


def music_pairs():
    """(quiet track, action track, switch points): LSW1's table 0x367a70, 0x1c each, stream numbers of the list 0x367cf0"""
    D = open('work/lsw1_SLUS_210.83.elf', 'rb').read()
    import lsw1elf; to = lsw1elf.at(D); n = struct.unpack_from('<H', D, 44)[0]; ph = struct.unpack_from('<I', D, 28)[0]
    seg = [s for s in (struct.unpack_from('<8I', D, ph + 32 * i) for i in range(n)) if s[0] == 1]
    at = lambda a: next(a - s[2] + s[1] for s in seg if s[2] <= a < s[2] + s[4])
    def name(i):
        a = at(struct.unpack_from('<I', D, at(to(0x367cf0) + 0x14 * i))[0])
        return D[a:D.index(b'\0', a)].decode('latin-1').split(chr(92))[-1][:-2]
    out, a = [], to(0x367a70)
    while struct.unpack_from('<h', D, at(a))[0] != -1:
        q, x, n = struct.unpack_from('<hhi', D, at(a))
        out.append((name(q), name(x), ['%05.2f' % t for t in struct.unpack_from('<%df' % n, D, at(a) + 8)])); a += 0x1c
    return out


def music_available(name):
    """A track the game can play: converted by cutaudio, or already on the LSW2 disc."""
    return os.path.exists('%s/%s.at3' % (MUSIC_DIR, name.lower())) or name.lower() in lsw2_disc_audio()['_music']


def lsw2_disc_audio():
    """Lower-case names (no extension) of the loose audio files on the original LSW2 PSP disc, per folder
    ('_music', '_cutscenes'). LSW2 already ships some LSW1 tracks there (ep1_1_*, credits2m, the Maul/Dooku/Vader
    music and cutscene streams), Sony-encoded with loop chunks: those are kept, never replaced."""
    cache = 'build/lsw2_disc_audio.json'
    if os.path.exists(cache): return {k: set(v) for k, v in json.load(open(cache)).items()}
    import pycdlib
    iso = pycdlib.PyCdlib(); iso.open('isos/lsw2_psp.iso'); out = {}
    for d in ('_music', '_cutscenes'):
        for _, _, files in iso.walk(iso_path='/PSP_GAME/USRDIR/audio/' + d):
            out[d] = sorted(f.rsplit('.', 1)[0].lower() for f in files); break
    iso.close(); json.dump(out, open(cache, 'w'))
    return {k: set(v) for k, v in out.items()}


def install_globals(put, put_file):
    """LSW1 global AI scripts and animated-texture scripts that LSW2-PSP does not ship (same formats: the files the
    two games share are byte-identical). LSW1 level .ai2/.scp files call NonJedi, Droid, GenericDefend,
    FreePlayDefend, DisguisedClone and CommanderPatrol, which LSW2 lacks; they are added to scripts\script.txt.
    Shared names keep LSW2's version; the three that differ are added under other names for the LSW1 areas."""
    CR, LF = chr(13), chr(10)
    have = {n.lower() for n in [l.split()[0] for l in open('work/lsw2psp_files.txt', encoding='latin-1') if l.strip()]}
    added = []
    for d, ext in (('scripts', '.scp'), ('ats', '.ats')):
        for f in sorted(glob.glob('work/lsw1/%s/*%s' % (d, ext))):
            n = '%s/%s' % (d, os.path.basename(f).lower())
            if n not in have: put_file(n, f); added.append(n)
    t2 = open('work/lsw2psp/scripts/script.txt', 'rb').read().decode('latin-1')
    names2 = {l.strip().lower() for l in t2.replace(CR, '').split(LF) if l.strip()}
    t1 = open('work/lsw1/scripts/script.txt', 'rb').read().decode('latin-1').replace(CR, '').split(LF)
    extra = [l.strip() for l in t1 if l.strip() and l.strip().lower() not in names2]
    # Attack and Storm differ (a commander's own fight in LSW1), Defend is another script; LSW2's disc still has LSW1's as
    # old_defend.scp. LSW1 areas get these three through lsw1_obsfx.c lsw1_script_name.
    for n in ('attack', 'storm'): put_file('scripts/l1%s.scp' % n, 'work/lsw1/scripts/%s.scp' % n)
    extra += ['l1attack', 'l1storm', 'old_defend']
    put('scripts/script.txt', (t2.rstrip() + CR + LF + (CR + LF).join(extra) + CR + LF).encode('latin-1'))
    print('  globals: %d files (%s), script.txt +%s' % (len(added), ', '.join(sorted({a.split('/')[0] for a in added})), extra))


SFX_MAX = 929   # sample table capacity (~933 slots), with a small margin


# Samples of LSW1's list that neither its program nor any of its files names: no use for the port, and the table is small.
DEAD_SFX = set("""NegA_CoinMLoop NegX_PlasmaLp GunC_StCubeDown GunX_Wind_Lp GunX_MTTEngLp ResX_PlatRiseLp PodX_Crowd_Lp PodX_CrowdBoo
PodX_CrowdCheer PodX_CrowdOoh PodX_WhtCanEject PodX_WhtCanBnce PodX_BouldBnce PodX_BouldBnce3 PodX_BouldRoll_Lp Ep1_5_BluePanelSlide
Ep1_5_ExtPalaceDoorOpen Ep1_5_ReleasePrisoner Ep1_7_MaulForceLeviLp Kam_CloneMachRotate Kam_ForceFieldLp Kam_JangoFloorPanel
Kam_PodsRising Kam_BubbleLp Fac_GeoFFieldLp Jed_BDroid_MarchLp GC_DwrfSpiderGun GC_DwrfSpiderWalkLp GC_HailfireMissileFire
GC_ForceFieldLp GC_ForceFieldPwrDown GC_FedShieldLp GC_FedShieldPwrDown Ep3_1_ProtoXWingBlaster Cru_CeilingSteamVentLp Cru_LightSteamLp
Cru_SparkLp Kas_FireLoop Kas_FireflyLoop Kas_DarkInsectLp Tem_ForceFieldLp Tem_ForceFieldOff Tem_SwitchFinal Bonus_GasCylPop""".lower().split())


# Sounds both games name, with other recordings behind them (LSW2's up to 9 times as loud, for lower volumes): LSW1's own come
# in as L1_<name>, with LSW1's line, for LSW1's areas and the Diner (src/lsw1_variants.c own[], issue #152).
OWN_TAKES = ('FS_JWalkM FS_JWalkS FS_JLandM FS_JLandS FS_DWalkM FS_DWalkS FS_DLandM FS_DLandS FS_PWalkM FS_WaterWade FS_WaterJump '
             'FS_WaterOut').lower().split()


def install_sfx(put, put_file):
    """LSW1's own sound effects. LSW2-PSP's audio.cfg (pspdat audio\audio.cfg) has 573 samples; 366 LSW1 sample
    names are missing (object/level sounds such as NegA_ChairDance, LSW1 vehicles, extra footstep/saber variants),
    so those sounds were silent. Their PS2 VAGs are the same ADPCM the PSP plays (header sample rate differs only),
    shipped unchanged at their fname path. They are added WITHOUT the GLOBAL flag: LSW2 trimmed its resident set
    for memory (LSW1's 54 global extras are variants LSW2 dropped on purpose), non-global ones load per level.
    LSW1 Group lines are added when the group's leader is a new sample.
    A new sample that is another recording of a sound LSW2 has (an LSW1 Group whose leader LSW2 lists, e.g. FS_JWalkS2 of
    FS_JWalkS) plays with LSW2's settings for that sound: its own fname and pitch, the rest (volume, volume_rnd, pitch_rnd,
    near, far, PRI) from LSW2's line. src/lsw1_variants.c picks among all recordings in LSW1's areas, so with LSW1's
    settings every other footstep played at full volume and carried further than LSW2's (volume 5000-6000, Near 1 Far 5-6):
    footsteps too loud in the Diner and LSW1's levels (issue #64)."""
    BS = chr(92); CR, LF = chr(13), chr(10)
    rx = re.compile(r'\s*Sample\s+name\s+"([^"]+)"\s+fname\s+"([^"]+)"(.*)', re.I)
    t2 = open('work/lsw2psp/audio/audio.cfg', 'rb').read().decode('latin-1')
    l2 = {m.group(1).lower(): m.group(3) for l in t2.replace(CR, '').split(LF) for m in [rx.match(l)] if m}
    have = set(l2)
    t1 = open('work/lsw1/audio/audio.cfg', 'rb').read().decode('latin-1').replace(CR, '').split(LF)
    lead = {}                       # another recording of a sound LSW2 lists -> LSW2's sample name
    for l in t1:
        q = re.findall(r'"([^"]+)"', l.split(';')[0]) if re.match(r'\s*Group\b', l, re.I) else []
        if q and q[0].lower() in have:
            for v in q[1:]: lead.setdefault(v.lower(), q[0].lower())
    def as_lsw2(l, name):
        """the sample line with LSW2's settings of its sound (lead[name]); its own name, fname and pitch kept"""
        m = rx.match(l); own = re.search(r'(?i)(?<![\w.])pitch\s+(-?[\d.]+)', m.group(3))
        rest = re.sub(r'(?i)(?<![\w.])pitch\s+-?[\d.]+|(?<![\w.])(GLOBAL|group)(?![\w.])', '', l2[lead[name]].split(';')[0])
        return 'Sample name "%s" fname "%s"%s %s' % (m.group(1), m.group(2), ' pitch ' + own.group(1) if own else '', ' '.join(rest.split()))
    add = ['', '; ---- LSW1 (LEGO Star Wars: The Video Game) samples, added by install_lsw1_levels.py']
    # The sample table is a fixed .bss array (0x40-byte slots, BOOT 0x9e0ec parser, no bounds check): slot ~934
    # runs into the next table and boot crashes in the parser (0x9e46c). LSW1's GLOBAL extras are mostly variants
    # nothing names (LSW2 commented them out of its groups): only those named by a shipped level file are kept.
    used = ''
    for f in glob.glob(FILES + '/**/*', recursive=True):
        if f.lower().endswith(('.txt', '.scp', '.ai2', '.sfx', '.pad', '.par', '.c', '.h')):
            used += open(f, 'rb').read().decode('latin-1').lower()
    new = set(); size = 0
    for l in t1:
        m = rx.match(l)
        if not m or m.group(1).lower() in have or m.group(1).lower() in new: continue
        if re.search(r'\bGLOBAL\b', m.group(3), re.I) and not re.search(r'(?<![a-z0-9_])%s(?![a-z0-9_])' % re.escape(m.group(1).lower()), used):
            continue
        if m.group(1).lower() in DEAD_SFX and not re.search(r'(?<![a-z0-9_])%s(?![a-z0-9_])' % re.escape(m.group(1).lower()), used): continue
        src = 'work/lsw1/' + m.group(2).replace(BS, '/').lower() + '.vag'
        if not os.path.exists(src): continue
        put_file(m.group(2).replace(BS, '/').lower() + '.vag', src); size += os.path.getsize(src)
        n = m.group(1).lower()
        add.append(as_lsw2(l, n) if n in lead else re.sub(r'\s+GLOBAL\b', '', l.rstrip(), flags=re.I)); new.add(n)
    # LSW1's recordings of the steps, landings and water sounds, beside LSW2's
    own = set()
    for l in t1:
        m = rx.match(l); n = m.group(1).lower() if m else None
        if n not in OWN_TAKES or n not in have or n in own: continue
        src = 'work/lsw1/' + m.group(2).replace(BS, '/').lower() + '.vag'
        if not os.path.exists(src): continue
        fn = 'Audio' + BS + '_SoundFX' + BS + 'L1FS' + BS + m.group(2).split(BS)[-1]
        put_file(fn.replace(BS, '/').lower() + '.vag', src); size += os.path.getsize(src)
        rest = re.sub(r'(?i)(?<![\w.])(GLOBAL|group)(?![\w.])', '', m.group(3).split(';')[0])
        add.append('Sample name "L1_%s" fname "%s" %s' % (m.group(1), fn, ' '.join(rest.split()))); own.add(n)
    # Group lines: only where the leader is a new sample. The leaders both games have keep LSW2's group (or none) in LSW2's
    # levels; src/lsw1_variants.c picks among all of LSW1's variants in LSW1's.
    for l in t1:
        q = re.findall(r'"([^"]+)"', l.split(';')[0]) if re.match(r'\s*Group\b', l, re.I) else []
        if q and q[0].lower() in new: add.append(l.split(';')[0].rstrip())
    # the trailing count line ("Audio 1.00 <n>") is not required by the parser: samples are counted as read
    total = len(have) + len(new) + len(own)
    if total > SFX_MAX: raise ValueError('audio.cfg: %d samples > %d' % (total, SFX_MAX))
    put('audio/audio.cfg', (t2.rstrip() + CR + LF + (CR + LF).join(add) + CR + LF).encode('latin-1'))
    print('  sfx: %d LSW1 samples (%d KB), %d of them LSW1\'s recordings of sounds LSW2 has too; %d in all'
          % (len(new) + len(own), size // 1024, len(own), total))


def disc_spelling(name):
    """How music.txt and the levels must spell a track: as its file is named on the disc. LSW2 ships some LSW1 tracks
    without listing them in its music.txt (ep1_1_*, credits2m), and spells those files in lower case
    (audio/_music/ep1_1_quiet.at3); the player opens audio/_music/<name as listed>.at3, and PPSSPP finds ISO files
    case-sensitively, so a listed "Ep1_1_Quiet" left Negotiations without music. Other names are unchanged."""
    k = name.lower()
    txt = open('work/lsw2psp/audio/music.txt', 'rb').read().decode('latin-1')
    listed = {m.lower() for m in re.findall(r'(?im)^\s*music\s+"([^"]+)"', txt)}
    return k if k in lsw2_disc_audio()['_music'] and k not in listed else name


def install_music(put, audio, cut_tracks=()):
    """Add LSW1's tracks to LSW2's music.txt (music, quiet/action pairs with LSW1's switch points, quiet/ambience pairs)
    and list their .at3 for the disc tree."""
    names = {k: disc_spelling(v) for k, v in music_names().items()}
    CR, LF = chr(13), chr(10)
    txt = open('work/lsw2psp/audio/music.txt', 'rb').read().decode('latin-1')
    have = {m.lower() for m in re.findall(r'(?im)^\s*music\s+"([^"]+)"', txt)}
    add = ['', '; ---- LSW1 (LEGO Star Wars: The Video Game) tracks, added by install_lsw1_levels.py']
    disc = lsw2_disc_audio()['_music']
    for k in sorted(names):
        if k in have: continue   # LSW2 lists it (Maul/Dooku/Vader, Titles, StatusScreen): keep LSW2's file + entry
        if k not in disc: audio['audio/_music/%s.at3' % names[k]] = '%s/%s.at3' % (MUSIC_DIR, k)
        add.append('music "%s"' % names[k])     # on the disc but unlisted (ep1_1_*, credits2m): register only
    for k in sorted(names):
        for q, a in (('quiet', 'ambience'), ('quieta_f', 'ambiencea_f'), ('quietb_e', 'ambienceb_e')):
            if k.endswith('_' + q):
                amb = k[:-len(q)] + a
                if amb in names and k not in have: add.append('quiambpair "%s" "%s"' % (names[k], names[amb]))
        if k.endswith('_action') and k[:-6] + 'quiet' not in names and k[:-6] + 'ambience' in names and k not in have:
            add.append('quiambpair "%s" "%s"' % (names[k], names[k[:-6] + 'ambience']))
        if k == 'dexinside' and 'dexinside_ambience' in names:
            add.append('quiambpair "DexInside" "DexInside_Ambience"')
        if k == 'dexoutside' and 'dexoutside_ambience' in names:
            add.append('quiambpair "DexOutside" "DexOutside_Ambience"')
    for q, x, pts in music_pairs():
        if q.lower() not in have and q.lower() in names and x.lower() in names:
            add.append('quiactpair "%s" "%s"  %s' % (names[q.lower()], names[x.lower()], ' '.join(pts)))
    # cutscene streams are looked up in the same list: a cut's sfx="X" plays only if music.txt has cutscene "X"
    listed = {m.lower() for m in re.findall(r'(?im)^\s*cutscene\s+"([^"]+)"', txt)}
    add += ['cutscene "%s"' % t for t in sorted(cut_tracks, key=str.lower) if t.lower() not in listed]
    txt = txt.rstrip() + CR + LF + (CR + LF).join(add) + CR + LF
    put('audio/music.txt', txt.encode('latin-1'))
    print('  music: %d LSW1 tracks' % len(names))
    return names


SPARE_LEVELS = [7, 8, 16, 17, 25, 26]       # LSW2 character/vehicle bonus levels: records lent to overflowing levels
# LSW2 ending slots follow each episode's six levels; LSW1's episode endings go on their own ending records
ENDING_AREAS = {6: [59], 15: [118], 24: [168, 169]}
NATIVE_AREAS = {'Maul': range(177, 184), 'Dooku': range(184, 189), 'Vader': range(189, 194)}


def lsw1_levels():
    B = L1.B; A = L1.area_table(); out = []

    def u16list(v, stop=(255,)):
        if v < 0x300000: return []
        o = L1.v2o(v); r = []
        while True:
            x = struct.unpack_from('<H', B, o + 2 * len(r))[0]
            if x in stop or x >= 0x8000 or len(r) > 60: break
            r.append(x)
        return r
    v = 0x368678
    while L1.cstr(struct.unpack_from('<I', B, L1.v2o(v - 0x68) + 16)[0]): v -= 0x68
    while True:
        w = struct.unpack_from('<26I', B, L1.v2o(v))
        p = L1.cstr(w[4])
        if not p: break
        areas = [A[i] for i in u16list(w[0], ())]
        out.append(dict(path=p, code=L1.cstr(w[8]), text=w[11] & 0xffff, crawl=w[12] & 0xffff, ltype=(w[12] >> 16) & 0xff, areas=areas,
                        chars=u16list(w[1]), residents=u16list(w[2])))
        v += 0x68
    return out


def kind(name):
    n = name.lower()
    if n.endswith('_status'): return 'status'
    if re.search(r'intro|outro|midtro|arrival|ending', n): return 'cut'
    return 'play'


def src_dir(a):
    return 'work/lsw1/levels/' + a['path'].lower().replace(BS, '/')


def _lock_names():
    """LSW1 hub progress specials -> the names LSW2's hub code shows/hides by progress (BOOT strings lock_4_on ..
    lock_6_7_on, lock_b_on). LSW1 episodes I-III sit in LSW2's IV-VI slots; LSW1's "?" door lock (lock_4) is the
    bonus door (lock_b). Same lengths, so the NTBL is edited in place. Order matters (lock_4 -> lock_b first)."""
    out = [(b'lock_4_', b'lock_b_')]
    for e, n in ((3, 6), (2, 5), (1, 4)):
        out.append((b'lock_%d_' % e, b'lock_%d_' % n))
    return out


def hub_special_names(path):
    """Rename the hub's progress-light specials (episode roundels lock_N_on/off, chapter lights lock_E_C_on/off) to
    LSW2's names. LSW1's hub code hid one of each on/off pair; LSW2's code looks only for its own names, so both
    copies were drawn on the same surface and z-fought (black roundels/lights from some camera positions)."""
    import nu20
    d = bytearray(open(path, 'rb').read())
    ch = {t: (p, s) for t, p, s in nu20.chunks(bytes(d))[0]}
    p, s = ch['NTBL']; n = 0
    if not re.search(rb'\x00lock_[6b]_(?:\d_)?o', bytes(d[p:p + s])):        # not yet renamed (cached psc)
        for old, new in _lock_names():
            pat = re.compile(rb'(?<=\x00)' + re.escape(old) + rb'(?:\d_)?(?:on|off)\d?(?=\x00)')
            for m in list(pat.finditer(bytes(d[p:p + s]))):
                q = p + m.start(); d[q:q + len(new)] = new; n += 1
    # The show/hide call (BOOT 0x15f78) flips bit 0 of the instance's DISP visibility byte (header +0x48 table)
    # only when DISP header +0x74 has 0x10000 (set by 6 LSW2 scenes); without it the generated dynamic draws
    # ignore it. HUB_SPECIAL_VIS=1 sets the flag and starts dynamic instances visible (5; gen_disp writes 4).
    # Off by default: with it the engine also hid the door panels, tube lights and neon sign.
    H = ch['DISP'][0] + 8
    fl = struct.unpack_from('<I', d, H + 0x74)[0]
    if not fl & 0x10000 and os.environ.get('HUB_SPECIAL_VIS') == '1':
        struct.pack_into('<I', d, H + 0x74, fl | 0x10000)
        ninst = struct.unpack_from('<I', d, H + 0x10)[0]; t48 = H + 0x48 + struct.unpack_from('<i', d, H + 0x48)[0]
        k = sum(1 for i in range(ninst) if d[t48 + i] == 4)
        for i in range(ninst):
            if d[t48 + i] == 4: d[t48 + i] = 5
        print('  hub DISP: special visibility on (%d dynamic instances)' % k); n += 1
    if n:
        open(path, 'wb').write(d)
        print('  hub specials: progress-light names -> LSW2')


def reuse_psc(made, out):
    """A scene another step has converted: a copy with its date, so that gen_psc(out) makes it again when it is out of date."""
    if os.path.exists(made) and os.path.exists(made + '.near'):
        for e in ('.near', ''): shutil.copy2(made + e, out + e)


ROUGH = ', without the depth lifts made for it'


def gen_psc(job):
    import lifts
    gsc, out = job[:2]; near = job[2] if len(job) > 2 else 0.1       # near: the area's near clip in game (lifts)
    # stale when the source scene or the generator itself (gen_disp / tst0 / nu20) is newer than the cached psc;
    # the area .txt too: its teleport blocks name the vent splines gen_disp.vent_splines rewrites (#113); the .ter: where one can walk (lifts), and the lifts worked out beforehand
    deps = [gsc] + [os.path.join(os.path.dirname(os.path.abspath(__file__)), m) for m in ('gen_disp.py', 'exact.py', 'disp.py', 'tst0.py', 'nu20.py', 'geom.py', 'emit.py', 'ms00.py', 'obj0.py', 'vif.py', 'refine.py', 'lifts.py', 'animpose.py', 'fastlib.py', 'terfix.py')] + [os.environ.get('LSW_FASTLIB', '')] + [os.path.splitext(gsc)[0] + e for e in ('.fsp', '.for', '.txt', '.ter')] + [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'forcefile.py')] + lifts.files(os.path.basename(gsc))
    mark = out + '.near'; old = open(mark).read() if os.path.exists(mark) else ''     # and when it was made for another near clip
    if os.path.exists(out) and old == '%g' % near and os.path.getmtime(out) > max(os.path.getmtime(d) for d in deps if os.path.exists(d)):
        return out, 'cached'
    import io, contextlib, gen_disp
    try:
        if os.path.exists(mark): os.remove(mark)
        lifts.rough.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            gen_disp.build_scene(gsc, TEMPLATE, out + '.part', near)
        os.replace(out + '.part', out)
        with open(mark, 'w') as h: h.write('%g' % near)
        return out, 'ok' + (ROUGH if lifts.rough else '')
    except (Exception, SystemExit) as e:
        return out, 'error %r' % e


def main():
    argv = [a for a in sys.argv[1:]]
    cut = '--no-cutscenes' not in argv
    only = None; jobs = os.cpu_count()
    if '--only' in argv: only = set(argv[argv.index('--only') + 1].split(','))
    if '--jobs' in argv: jobs = int(argv[argv.index('--jobs') + 1])
    pos = [a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or argv[i - 1] not in ('--only', '--jobs'))]
    src = pos[0] if pos else 'build/eboot_lsw1.bin'; dst = pos[1] if len(pos) > 1 else 'build/eboot_lsw1_levels.bin'
    B = bytearray(open(src, 'rb').read())
    A2 = L2.areas(B); LV2 = L2.levels(B)
    chartab = lsw1_chartab.table()
    lv1 = {l['path'].lower(): l for l in lsw1_levels()}
    dat = TTDat('work/lsw2_pspdat.dat'); arc = sorted(set(dat.names.values()))
    if os.path.isdir(FILES): shutil.rmtree(FILES)
    pairs = {}; dels = set(); report = []

    def put(name, data):
        name = name.lower().replace(BS, '/')
        p = os.path.join(FILES, name); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[name] = p

    def put_file(name, path):
        name = name.lower().replace(BS, '/'); pairs[name] = path

    # ---- area record assignment
    # pass 1: each level fills its own slot's records; pass 2: overflow takes spare-level records, then records
    # other slots left unused (each in its own directory, so ai\ folders never mix)
    spare = [i for l in SPARE_LEVELS for i in LV2[l]['areas']]
    # records LSW2 code special-cases by index: 68 = HothBattle_A starts a 3-2-1 countdown over the starfield and
    # never shows the area (BOOT 0x1135b4/0x115444/0x11569c/0x1166b4 test 0x44 / 0x46 / 0x48); 70/72 play fine
    used = {68}; plan = []; todo = []
    slots = {slot for _, slot, _ in MAP}
    for lpath, slot, native in MAP:
        l1 = lv1[lpath.lower()]
        if only and l1['code'] not in only and str(slot) not in only: continue
        if native:
            recs = list(NATIVE_AREAS[native])
            plan.append(dict(l1=l1, slot=slot, native=native, areas=[(None, r) for r in recs])); continue
        own = list(ENDING_AREAS.get(slot, LV2[slot]['areas']))
        st = [i for i in own if kind(A2[i]['name']) == 'status']
        free = [i for i in own if i not in st]
        out = []
        for a in l1['areas']:
            k = kind(a['name'])
            if k == 'status': out.append([a, st[0] if st else None]); continue
            if k == 'cut' and not cut: continue
            out.append([a, None])
        plan.append(dict(l1=l1, slot=slot, native=None, areas=out, free=free))
    dirs = {}
    for i, r in enumerate(A2):
        if r['path']: dirs.setdefault(r['path'].lower(), []).append(i)

    def take(a, cands):
        has_ai = os.path.isdir(os.path.join(src_dir(a), 'ai'))
        cands = [i for i in cands if i not in used]
        for i in cands:                 # an area with its own ai\ needs a directory nobody else uses
            if not has_ai or all(j == i or j not in used for j in dirs[A2[i]['path'].lower()]):
                used.add(i); return i
        return None
    for p in plan:
        if p['native']: continue
        for e in p['areas']:
            if e[1] is None: e[1] = take(e[0], p['free'])
    later = spare + [i for p in plan if not p['native'] for i in p['free']]
    for p in plan:
        if p['native']: continue
        for e in p['areas']:
            if e[1] is None:
                e[1] = take(e[0], later)
                if e[1] is None: raise RuntimeError('no free area record for ' + e[0]['name'])
        p['areas'] = [tuple(e) for e in p['areas']]
    # a record borrowed from another level keeps that level's folder in its path, and the engine also derives the
    # current level from it (E4CharacterBonus\.. -> timed character bonus: 3-2-1 countdown, area never shown).
    # Re-home borrowed records under the owning level's folder (string written by patch_boot).
    for p in plan:
        if p['native']: continue
        lvp = LV2[p['slot']]['path']
        for a, r in p['areas']:
            if r is None or r in LV2[p['slot']]['areas']: continue
            # LSW2 treats an area whose name ends in _Status as the level-complete stud screen (starfield + counter)
            if a is not None and kind(a['name']) != 'status' and A2[r]['name'].lower().endswith('_status'):
                A2[r]['newname'] = A2[r]['name'][:-len('_Status')] + '_Sts'; A2[r]['name'] = A2[r]['newname']
                A2[r]['newpath'] = lvp + BS + A2[r]['name']; A2[r]['path'] = A2[r]['newpath']
                continue
            if A2[r]['path'].lower().split(BS)[:-1] != lvp.lower().split(BS):
                A2[r]['newpath'] = lvp + BS + A2[r]['name']; A2[r]['path'] = A2[r]['newpath']

    # ---- psc generation (parallel)
    os.makedirs(OUT + '/psc', exist_ok=True)
    jobs_ = []
    for p in plan:
        for a, r in p['areas']:
            if a is None or kind(a['name']) == 'status': continue
            g = os.path.join(src_dir(a), a['name'].lower() + '.gsc')
            jobs_.append((g, '%s/psc/%s.psc' % (OUT, a['name'].lower())))
    st = {}
    for out, s in workers.each(gen_psc, jobs_, jobs):
        st[out] = s
        if s.startswith('error'): print('  psc', out, s)
    print('psc:', len(jobs_), 'errors', sum(1 for s in st.values() if s.startswith('error')))

    # ---- files
    cut_used = {}; level_intro = set(); audio = {}
    for p in plan:
        l1 = p['l1']; lv = LV2[p['slot']]
        if p['native']:
            report.append(dict(lsw1=l1['path'], slot=p['slot'], native=p['native'])); continue
        ren = {}
        for a, r in p['areas']:
            if a is not None and r is not None: ren[a['name'].lower()] = A2[r]['name'].lower()
        names = sorted(ren, key=len, reverse=True)
        rx = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(re.escape(n) for n in names) + r')(?![A-Za-z0-9_])', re.I) if names else None

        def fix(data):
            if rx is None: return data
            s = data.decode('latin-1')
            return rx.sub(lambda m: ren[m.group(1).lower()], s).encode('latin-1')
        first_cut = [None]
        ldir = 'levels/' + lv['path'].lower().replace(BS, '/')
        chap = 'work/lsw1/levels/' + l1['path'].lower().replace(BS, '/')
        written_dirs = set()
        for a, r in p['areas']:
            if a is None or r is None or kind(a['name']) == 'status': continue
            rec = A2[r]; rdir = 'levels/' + rec['path'].lower().replace(BS, '/'); rn = rec['name'].lower()
            sd = src_dir(a); an = a['name'].lower()
            psc = '%s/psc/%s.psc' % (OUT, an)
            if os.path.exists(psc): put_file('%s/%s.psc' % (rdir, rn), psc)
            cuts = [CUTS[i]['name'].split(BS)[-1].lower() for i in lsw1_cuttab.area_cuts(a['raw'])]
            for c in cuts: cut_used.setdefault(c, ren)
            if cuts and kind(a['name']) == 'cut': level_intro.add(cuts[0])   # auto-play on area entry (LSW2 keyword)
            rd = lambda e: open(os.path.join(sd, an + '.' + e), 'rb').read() if os.path.exists(os.path.join(sd, an + '.' + e)) else b''
            ptl_aug, added = ptl_add_shared(rd('ptl'), rd('anm'))
            if added: print('  %s.ptl: +LSW1 shared %s' % (an, b', '.join(added).decode()))
            for ext in ('anm', 'cns', 'for', 'ptl', 'rtl', 'ter', 'txt'):
                f = os.path.join(sd, an + '.' + ext)
                d = open(f, 'rb').read() if os.path.exists(f) else (b'' if ext == 'txt' and cuts else None)
                if d is None: continue
                if ext == 'ptl': d = ptl_aug
                if ext == 'for': d, _ = forcefile.convert(d)       # LSW2 rejects .for newer than v6
                if ext == 'anm':
                    gsc = os.path.join(sd, an + '.gsc')
                    d = anm_filter(d, open(gsc, 'rb').read() if os.path.exists(gsc) else b'', an, ptl_aug)
                    if d is None: continue
                if ext == 'ter' and os.path.exists(os.path.join(sd, an + '.gsc')):
                    g_ = open(os.path.join(sd, an + '.gsc'), 'rb').read(); d, _ = terfix.door_unlink(d, g_); d, _ = terfix.unrotate_platforms(d, g_)
                if ext == 'txt':
                    d = fix(d)
                    g = os.path.join(sd, an + '.gsc')
                    if os.path.exists(g):
                        d2 = gen_disp.obstacle_fix(d.decode('latin-1'), open(g, 'rb').read()).encode('latin-1')
                        if d2 != d: print('  %s.txt: obstacle obj names repaired' % an); d = d2
                    ff = os.path.join(sd, an + '.for')
                    if os.path.exists(ff):
                        fd = open(ff, 'rb').read()
                        bu = forcefile.blowups(fd, an, d.decode('latin-1'))
                        if bu:
                            print('  %s.txt: +blowup %s' % (an, re.findall(r'force_name="([^"]+)"', bu)))
                            d = d.rstrip() + b'\r\n\r\n' + bu.encode('latin-1')
                    if cuts:      # LSW2 declares an area's cutscenes in its .txt (LSW1 kept them in the ELF)
                        CR = chr(13) + chr(10)
                        d = ('cutscenes_start' + CR + ''.join(chr(9) + 'cutscene="lsw1' + BS + c + '"' + CR for c in cuts) +
                             'cutscenes_end' + CR + CR).encode('latin-1') + d
                put('%s/%s.%s' % (rdir, rn, ext), d)
            aid = os.path.join(sd, 'ai')
            if os.path.isdir(aid):
                have = set()
                for f in sorted(glob.glob(aid + '/*')):
                    b = os.path.basename(f).lower()
                    if b == an + '.ai2': b = rn + '.ai2'
                    put('%s/ai/%s' % (rdir, b), fix(open(f, 'rb').read()) if b.endswith(('.scp', '.txt')) else open(f, 'rb').read())
                    have.add(b)
                for f in sorted(glob.glob(chap + '/ai/*')):      # chapter-level scripts as fallback
                    b = os.path.basename(f).lower()
                    if b.endswith('.ai2'):
                        if b != an + '.ai2' or rn + '.ai2' in have: continue
                        b = rn + '.ai2'
                    if b in have: continue
                    put('%s/ai/%s' % (rdir, b), fix(open(f, 'rb').read()) if b.endswith(('.scp', '.txt')) else open(f, 'rb').read())
            written_dirs.add(rdir)
            pdir = rdir.rsplit('/', 1)[0]
            cai = os.path.join(chap, 'ai', an + '.ai2')
            if os.path.exists(cai): put('%s/ai/%s.ai2' % (pdir, rn), open(cai, 'rb').read())
        # level root: chapter scripts + generated level txt
        for f in sorted(glob.glob(chap + '/*.scp') + glob.glob(chap + '/script.txt')):
            put('%s/%s' % (ldir, os.path.basename(f).lower()), fix(open(f, 'rb').read()))
        for f in sorted(glob.glob(chap + '/ai/*.scp') + glob.glob(chap + '/ai/script.txt')):
            put('%s/ai/%s' % (ldir, os.path.basename(f).lower()), fix(open(f, 'rb').read()))
        base = os.path.basename(lv['path']).lower()
        lt = open('work/lsw2psp/%s/%s.txt' % (ldir, base), 'rb').read().decode('latin-1') \
            if os.path.exists('work/lsw2psp/%s/%s.txt' % (ldir, base)) else 'characters_start\r\ncharacters_end\r\n'
        put('%s/%s.txt' % (ldir, base), level_txt(lt, l1, p['areas'], A2, chartab).encode('latin-1'))
        # remove LSW2 leftovers in every directory we took over (+ the level root's own scripts)
        for n in arc:
            if n in pairs: continue
            if any(n.startswith(d + '/') for d in written_dirs): dels.add(n)
            elif n.startswith(ldir + '/') and (n.count('/') == ldir.count('/') + 1 or
                                               (n.startswith(ldir + '/ai/') and n.count('/') == ldir.count('/') + 2)):
                dels.add(n)
        if first_cut[0]: level_intro.add(first_cut[0])
        report.append(dict(lsw1=l1['path'], code=l1['code'], slot=p['slot'], lsw2=lv['name'],
                           areas=[(a['name'] if a else None, A2[r]['path'] + BS + A2[r]['name'] if r is not None else None)
                                  for a, r in p['areas']]))

    # ---- hub: LSW1's Dexter's Diner (map\map_e) replaces LSW2's cantina on area record 176 (map\map). Doors name the
    # area they lead to, so every LSW1 area name is renamed to the record it now uses (natives keep their names).
    if not only:
        install_hub(plan, A2, put, put_file, arc, pairs, dels)
        install_title(put)

    # ---- cutscenes: LSW1 .cut files are the format LSW2-PSP itself plays (its Maul/Dooku/Vader .cut files are
    # byte-identical to LSW1's), installed as cut\lsw1\<name>.cut + .txt (area names renamed, LSW1-only lines dropped)
    cut_tracks = set()
    for c, ren in sorted(cut_used.items()):
        src = 'work/lsw1/cut/' + c
        if not os.path.exists(src + '.cut'): print('  missing cut', c); continue
        put_file('cut/lsw1/%s.cut' % c, src + '.cut')
        t = open(src + '.txt', 'rb').read().decode('latin-1') if os.path.exists(src + '.txt') else ''
        CR, LF = chr(13), chr(10)
        # fpsec= stays: the PSP reads it too (0x19effc -> record +0x50, default 30.0 at 0x19f504); a 24 fps cut played at 30 (#95)
        lines = [l for l in t.replace(CR, '').split(LF) if not re.match(r'\s*(actor=|draw_world)', l, re.I)]
        if c in level_intro: lines.insert(0, 'level_intro')
        track, hold = CUT_AUDIO.get(c, (None, False))
        if hold: lines.append('holdaudio')               # the next chained cut keeps this cut's audio playing
        if track and os.path.exists('build/cutaudio/%s.at3' % track.lower()):
            lines.append('sfx="%s"' % track); cut_tracks.add(track)
            if track.lower() not in lsw2_disc_audio()['_cutscenes']:   # keep LSW2's own Maul/Dooku/Vader streams
                audio['audio/_cutscenes/%s.at3' % track] = 'build/cutaudio/%s.at3' % track.lower()
        t = (CR + LF).join(lines)
        for n in sorted(ren, key=len, reverse=True):
            t = re.sub(r'(?<![A-Za-z0-9_])' + re.escape(n) + r'(?![A-Za-z0-9_])', ren[n], t, flags=re.I)
        put('cut/lsw1/%s.txt' % c, t.encode('latin-1'))
    install_music(put, audio, cut_tracks)
    install_sfx(put, put_file)
    install_globals(put, put_file)
    # cutscene audio streams live outside pspdat.dat (PSP_GAME/USRDIR/audio/_cutscenes): list for the disc tree
    with open(OUT + '/audio_files.txt', 'w') as f:
        for k in sorted(audio): f.write('%s=%s\n' % (k, audio[k]))
    print('cutscenes', len(cut_used), 'with audio', len(audio))

    # ---- BOOT patches
    patch_boot(B, plan, A2, LV2)
    level_text(plan, LV2)
    open(dst, 'wb').write(B)
    with open(OUT + '/pairs.txt', 'w') as f:
        for k in sorted(pairs): f.write('%s=%s\n' % (k, pairs[k]))
        for k in sorted(dels): f.write('%s=-\n' % k)
    json.dump(report, open(OUT + '/map.json', 'w'), indent=1)
    print('levels', len(plan), 'files', len(pairs), 'deleted', len(dels), '->', dst)


HUB_SRC = 'work/lsw1/levels/map/map_e'
HUB_DIR = 'levels/map/map'


def install_title(put):
    """Title screen logo: LSW2's titles*.psc with LSW1's logo texture (tools/title.py). Localized LSW2 scenes take
    the matching LSW1 logo; Danish (no LSW1 version) takes the English one."""
    import title
    for psc in sorted(glob.glob('work/lsw2psp/levels/titles/titles*.psc')):
        n = os.path.basename(psc)[:-4]
        gsc = 'work/lsw1/levels/titles/%s.gsc' % n
        if not os.path.exists(gsc): gsc = 'work/lsw1/levels/titles/titles.gsc'
        put('levels/titles/%s.psc' % n, title.build(open(psc, 'rb').read(), open(gsc, 'rb').read()))
    print('title: %d logo scenes' % len(glob.glob('work/lsw2psp/levels/titles/titles*.psc')))
    install_legal(put)


def install_legal(put):
    """Boot legal/credits screen: LSW2's stuff/psp_legal*.psc with LSW1's legal_<lang> texture (tools/legal.py)."""
    import legal
    n = 0
    for name, src in legal.LANGS.items():
        psc = 'work/lsw2psp/stuff/%s.psc' % name; gsc = 'work/lsw1/stuff/%s.gsc' % src
        if os.path.exists(psc) and os.path.exists(gsc):
            put('stuff/%s.psc' % name, legal.build(open(psc, 'rb').read(), open(gsc, 'rb').read())); n += 1
    print('legal: %d scenes' % n)


def install_hub(plan, A2, put, put_file, arc, pairs, dels):
    ren = {'map_e': 'map'}
    for p in plan:
        for a, r in p['areas']:
            if a is not None and r is not None: ren[a['name'].lower()] = A2[r]['name'].lower()
    names = sorted(ren, key=len, reverse=True)
    rx = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(re.escape(n) for n in names) + r')(?![A-Za-z0-9_])', re.I)

    def fix(data):
        return rx.sub(lambda m: ren[m.group(1).lower()], data.decode('latin-1')).encode('latin-1')
    gsc = HUB_SRC + '/map_e.gsc'
    out, st = gen_psc((gsc, OUT + '/psc/map_e.psc'))
    if st.startswith('error'): print('  hub psc', st); return
    hub_special_names(out)
    written = set()
    hub_ptl, added = ptl_add_shared(open(HUB_SRC + '/map_e.ptl', 'rb').read(), open(HUB_SRC + '/map_e.anm', 'rb').read()
                                    if os.path.exists(HUB_SRC + '/map_e.anm') else b'')
    if added: print('  map_e.ptl: +LSW1 shared %s' % b', '.join(added).decode())
    for d in (HUB_DIR, 'levels/map'):          # LSW2 ships the hub files twice (area dir + level root)
        put_file(d + '/map.psc', out); written.add(d + '/map.psc')
        for ext in ('cns', 'for', 'par', 'ptl', 'rtl', 'ter', 'txt', 'anm'):
            f = '%s/map_e.%s' % (HUB_SRC, ext)
            if not os.path.exists(f): continue
            data = open(f, 'rb').read() if ext != 'ptl' else hub_ptl
            if ext == 'txt':
                data = fix(data)
                if not re.search(rb'(?im)^\s*music\s*=', data) and os.path.exists('%s/%s.at3' % (MUSIC_DIR, HUB_MUSIC[0].lower())):
                    data = ('music="%s"\r\nmusic_other="%s"\r\n' % HUB_MUSIC).encode() + data
            if ext == 'for': data, _ = forcefile.convert(data)   # LSW2 rejects .for newer than v6
            if ext == 'ter': g_ = open(gsc, 'rb').read(); data, _ = terfix.door_unlink(data, g_); data, _ = terfix.unrotate_platforms(data, g_)   # doors, rotated platforms: see terfix
            if ext == 'ter' and os.environ.get('HUB_TER_EXP'):         # experiment: disable named platforms
                data, k = terfix.unlink_named(data, open(gsc, 'rb').read(), os.environ['HUB_TER_EXP'].encode())
                print('  HUB_TER_EXP: %d platforms off' % k)
            if ext == 'anm':
                data = anm_filter(data, open(gsc, 'rb').read(), 'map_e', hub_ptl)
                if data is None: continue
            put('%s/map.%s' % (d, ext), data); written.add('%s/map.%s' % (d, ext))
    for f in sorted(glob.glob(HUB_SRC + '/ai/*')):
        b = os.path.basename(f).lower()
        if b == 'map_e.ai2': b = 'map.ai2'
        data = open(f, 'rb').read()
        if b == 'map.ai2': data = hub_creatures(data)   # Dexter, WA-7 (see HUB_CREATURES)
        if b == 'script.txt' and b'level1' not in data.lower():
            data = data.rstrip(bytes([13, 10])) + bytes([13, 10]) + b'level1' + bytes([13, 10])
        put('%s/ai/%s' % (HUB_DIR, b), fix(data) if b.endswith(('.scp', '.txt')) else data)
        written.add('%s/ai/%s' % (HUB_DIR, b))
    put('%s/ai/level1.scp' % HUB_DIR, hub_hints()); written.add('%s/ai/level1.scp' % HUB_DIR)
    # LSW2 cantina leftovers (its scripts, sfx, burnout); tube.psc stays (hover-tube model, LSW1 hub has tubes)
    for n in arc:
        if n in pairs or n in written: continue
        if (n.startswith(HUB_DIR + '/') or re.match(r'levels/map/map\.[a-z0-9]+$', n)) and not n.endswith('tube.psc'):
            dels.add(n)
    print('hub: map_e -> area 176 (%d door targets renamed)' % len(ren))


def _ai2_locator(d, name):
    """Position of a named locator record (name[16], pos[3], 14 more bytes = 42) in an LSW1 .ai2."""
    i = d.find(name.encode() + b'\0')
    return struct.unpack_from('<3f', d, i + 16) if i >= 0 else None


# LSW1's ELF spawns Dexter and the WA-7 waitress in the diner (dexter.scp / waitress.scp); LSW2's hub code only
# spawns its own barman (BOOT 0x1526ec, char 16, and only if char 16's model is loaded: it never is in our hub).
# Written as ordinary .ai2 creatures: {name, script, char, type}[16 each], pos, then the parameter block of a plain
# LSW1 creature with no locator list (copied from Negotiations A "Creature18"). Their models are loaded by
# hub_residents (the hub never parses a characters_start block in its .txt, so the model list is extended in BOOT).
HUB_CREATURES = [('Dexter', 'dexter', 'dexter', 'DEXTER_ORIGIN', (0, 0, 0)),
                 ('Waitress', 'waitress', 'wa7', 'COUNTERA_1', (0.5, 0, 0))]
_CREATURE_TAIL = bytes.fromhex('0000010201000000cdcc4c3ecdcc4c3e00000000000110000000000000000000'
                               '0000000000000000000000000000000001000000000000000000000000000000'
                               '0000c040000040400000003f000000bf00000000')
assert len(_CREATURE_TAIL) == 0xa0 - 0x4c


def hub_creatures(d):
    if b'Dexter\0' in d: return d
    # creature count follows the locator list: last locator in LSW1's diner is DROIDEKA_OUT (42-byte record)
    end = d.find(b'DROIDEKA_OUT\0') + 42
    if end < 42 or struct.unpack_from('<I', d, end)[0] != 0:
        print('  hub ai2: creature section not found, Dexter/WA-7 not added'); return d
    recs = b''
    for name, scp, char, loc, off in HUB_CREATURES:
        p = _ai2_locator(d, loc)
        r = bytearray(0xa0)
        for k, s in enumerate((name, scp, char, '')): r[k * 16:k * 16 + len(s)] = s.encode()
        struct.pack_into('<3f', r, 0x40, *(a + b for a, b in zip(p, off)))
        r[0x4c:0x4c + len(_CREATURE_TAIL)] = _CREATURE_TAIL
        struct.pack_into('<h', r, 0x4c, -2)
        recs += bytes(r)
    print('  hub ai2: + %s' % ', '.join(c[0] for c in HUB_CREATURES))
    rest = d[end + 4:]
    if os.environ.get('HUB_SEAT_EXP'):          # experiment: drop the seat records (stool sit points)
        n = struct.unpack_from('<I', rest, 0)[0]; o = 4
        for _ in range(n): o += 28 + 1 + rest[o + 28] + 12     # pos, radius, dir, u32, name (u8 len), offset
        print('  HUB_SEAT_EXP: %d seats dropped' % n)
        rest = struct.pack('<I', 0) + rest[o:]
    return d[:end] + struct.pack('<I', len(HUB_CREATURES)) + recs + rest


# characters whose models the hub loads besides the party (hub_residents)
HUB_RESIDENTS = ['dexter', 'wa7']


def anm_filter(d, gsc, area, ptl=b''):
    """Scene-object animation file (v6: {ver, n} + n records {object[0x14], k, ..} of 0x2c + 0x28k + 0xc bytes,
    each sub-entry naming a particle effect at +0). LSW2's loader (BOOT 0x74c2c) dereferences null for an object
    missing from the scene's specials or an effect missing from the loaded particle files (LSW1 skipped them;
    Kamino A crashed / hung on the loading starfield). Keep only what resolves: objects in the scene, effects in
    the area .ptl or LSW2's stuff/general.ptl / char.ptl (LSW1's shared general/char effects don't exist there)."""
    if len(d) < 8 or struct.unpack_from('<I', d, 0)[0] != 6: return d
    known = (ptl + _anm_globals()).lower(); low = gsc.lower()
    n = struct.unpack_from('<I', d, 4)[0]; o = 8; keep = []
    for _ in range(n):
        k = struct.unpack_from('<I', d, o + 0x14)[0]; sz = 0x2c + 0x28 * k + 0xc
        nm = d[o:o + 0x14].split(b'\0')[0]
        subs = [d[o + 0x2c + 0x28 * j:o + 0x2c + 0x28 * (j + 1)] for j in range(k)]
        good = [x for x in subs if x[:0x10].split(b'\0')[0].lower() in known]
        if b'\0' + nm.lower() + b'\0' not in low:
            print('  %s.anm: dropping %s (not in scene)' % (area, nm.decode('latin-1')))
        elif not good:
            print('  %s.anm: dropping %s (effects missing)' % (area, nm.decode('latin-1')))
        else:
            if len(good) < k: print('  %s.anm: %s keeps %d/%d effects' % (area, nm.decode('latin-1'), len(good), k))
            head = bytearray(d[o:o + 0x2c]); struct.pack_into('<I', head, 0x14, len(good))
            keep.append(bytes(head) + b''.join(good) + d[o + 0x2c + 0x28 * k:o + sz])
        o += sz
    if not keep: return None
    return struct.pack('<II', 6, len(keep)) + b''.join(keep) + d[o:]


_L1SHARED = {}


def ptl_add_shared(ptl, anm):
    """LSW1 shared particle effects (stuff/general.ptl, char.ptl: v34, fixed 984-byte records) that this area's .anm
    names but LSW2's general/char lack (spark1, tree_dust, js_thrust, podexplode, ...): their records are inserted
    right after the area .ptl's {ver, n} header (area records vary in length; the effect list and emitter sections
    follow them and refer to types by name). Returns the new .ptl and the names added."""
    if not ptl or not anm or len(ptl) < 8 or struct.unpack_from('<I', ptl, 0)[0] != 34: return ptl, []
    if len(anm) < 8 or struct.unpack_from('<I', anm, 0)[0] != 6: return ptl, []
    if not _L1SHARED:
        for f in ('work/lsw1/stuff/general.ptl', 'work/lsw1/stuff/char.ptl'):
            d = open(f, 'rb').read(); v, n = struct.unpack_from('<II', d)
            if v != 34 or len(d) != 8 + n * 984: continue
            for k in range(n):
                r = d[8 + k * 984:8 + (k + 1) * 984]
                _L1SHARED.setdefault(r[:16].split(b'\0')[0].lower(), r)
    known = (ptl + _anm_globals()).lower()
    n = struct.unpack_from('<I', anm, 4)[0]; o = 8; want = []
    for _ in range(n):
        k = struct.unpack_from('<I', anm, o + 0x14)[0]
        for j in range(k):
            e = anm[o + 0x2c + 0x28 * j:o + 0x2c + 0x28 * j + 0x10].split(b'\0')[0].lower()
            if e and e in _L1SHARED and e not in known and e not in want: want.append(e)   # same test as anm_filter
        o += 0x2c + 0x28 * k + 0xc
    if not want: return ptl, []
    v, cnt = struct.unpack_from('<II', ptl)
    return struct.pack('<II', v, cnt + len(want)) + b''.join(_L1SHARED[e] for e in want) + ptl[8:], want


_ANMG = []


def _anm_globals():
    if not _ANMG:
        _ANMG.append(b''.join(open(f, 'rb').read() for f in ('work/lsw2psp/stuff/general.ptl', 'work/lsw2psp/stuff/char.ptl')
                              if os.path.exists(f)))
    return _ANMG[0]


CHAR_ALIAS = {'anakin_vader': 'darthvader'}     # LSW1 characters not ported -> LSW2's own equivalent
# Podrace loads 22 character models (7 pods + 15 cutscene actors). The last ones (RoyalNabooStarship, Mawhonic)
# ran past LSW2-PSP's character memory into the area heap: the status screen's scene overwrote them and freeing
# Mawhonic's model on the way back to the hub crashed (BOOT 0x31dc8, list pointer at model+0x3c). Player 2's green
# pod is a second 888 KB copy of the same model; player 2 uses player 1's pod instead (loaded once).
P2_SHARE = {'e1_04'}
# area pairs (LSW2 area names) never streamed together. Empty: the Bonus crash first looked like a streaming
# overflow, but the area arena (~5.3 MB) holds one area; it was the scene size (fixed by gen_disp mesh dedup).
NO_STREAM = set()


def level_txt(lt, l1, areas, A2, chartab):
    nm = lambda i: CHAR_ALIAS.get(chartab[i & 0xff][1].lower(), chartab[i & 0xff][1])
    res = set(l1['residents']); extra = []
    if not res:          # vehicle levels list no residents: the first two flagged entries are players 1/2
        fl = [c for c in l1['chars'] if c & 0x100]
        res = set(fl[2:])
        # big vehicle models: 8 pods overran LSW2-PSP's character memory (render list corrupted -> crash); 7 fit
        extra = fl[7:]
    if extra: print('  %s: dropping residents %s (7-character limit)' % (l1['path'], [nm(c) for c in extra]))
    res -= set(extra)
    drop = set(extra)
    lines = ['characters_start']
    players = [c for c in l1['chars'] if c & 0x100 and c not in res and c not in drop]
    if l1['code'] in P2_SHARE and len(players) > 1:
        print('  %s: player 2 %s -> %s (shared model)' % (l1['path'], nm(players[1]), nm(players[0])))
        players[1] = players[0]
    for c in players: lines.append('\tcharacter="%s",player' % nm(c))
    lines.append('')
    for c in l1['chars']:
        if c & 0x100 and c in res: lines.append('\tcharacter="%s",resident' % nm(c))
    lines.append('')
    for c in l1['chars']:
        if not c & 0x100: lines.append('\tcharacter="%s",cutscene' % nm(c))
    lines.append('characters_end')
    seq = [(a, A2[r]['name'].lower()) for a, r in areas if r is not None]
    st = ['streaming_start']
    for i, (a, n) in enumerate(seq[:-1]):
        nxt = [seq[i + 1][1]]
        prev = [seq[i - 1][1]] if i > 0 and kind(a['name']) == 'play' and kind(seq[i - 1][0]['name']) == 'play' else []
        # streamed neighbours stay resident with the area (see NO_STREAM)
        for x in [y for y in prev + nxt if frozenset((n, y)) in NO_STREAM]:
            print('  %s: not streaming %s with %s' % (l1['path'], x, n))
        prev = [y for y in prev if frozenset((n, y)) not in NO_STREAM]
        nxt = [y for y in nxt if frozenset((n, y)) not in NO_STREAM]
        st.append('\tstreaming=' + ','.join('"%s"' % x for x in [n] + prev + nxt))
    st.append('streaming_end')
    lt = re.sub(r'characters_start.*?characters_end', lambda m: '\r\n'.join(lines), lt, flags=re.S)
    lt = re.sub(r'streaming_start.*?streaming_end', lambda m: '\r\n'.join(st), lt, flags=re.S)
    if 'streaming_start' not in lt: lt += '\r\n' + '\r\n'.join(st) + '\r\n'
    if l1['code'] in MUSIC and os.path.exists('%s/%s.at3' % (MUSIC_DIR, MUSIC[l1['code']].lower())):
        m = 'music="%s"' % disc_spelling(MUSIC[l1['code']])
        lt = re.sub(r'(?m)^music=.*$', m, lt) if re.search(r'(?m)^music=', lt) else m + chr(13) + chr(10) + lt
    return lt


DISC_ID = 'LSWT00001'          # new disc ID (PARAM.SFO / UMD_DATA.BIN via build_iso.py); also the save-data name
GAME_NAME = 'LEGO Star Wars'   # text id 20 (save title); XMB title is set in build_iso.py


# Default (new-game) hub party. LSW2 hard-codes character-table indices 18 PrincessLeia + 202 CaptainAntilles:
# globals 0x24a4b0/0x24a4b4 are set at 0x11022c/0x110230 and 0x118d18/0x118d24, passed to the party setup
# (0x117b20) at 0x127c34/0x127c40/0x127c6c/0x127c70, compared at 0x100164/0x10016c, and listed at 0x24a37c.
# LSW1 starts in Dexter's Diner as Qui-Gon Jinn (99) + Obi-Wan Kenobi (0).
HUB_PARTY = (99, 0)
HUB_PARTY_SITES = {0x100164: 0, 0x10016c: 1, 0x11022c: 0, 0x110230: 1, 0x118d18: 0, 0x118d24: 1,
                   0x127c34: 0, 0x127c40: 0, 0x127c6c: 0, 0x127c70: 1}


def hub_party(B, OFF):
    old = (18, 202)
    for a, k in HUB_PARTY_SITES.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if (w >> 26) != 13 or (w & 0xffff) not in (old[k], HUB_PARTY[k]):   # ori rt, zero, imm
            raise ValueError('hub party site %x: unexpected %08x' % (a, w))
        struct.pack_into('<I', B, OFF + a, (w & 0xffff0000) | HUB_PARTY[k])
    if struct.unpack_from('<hh', B, OFF + 0x24a37c) in (old, HUB_PARTY):
        struct.pack_into('<hh', B, OFF + 0x24a37c, *HUB_PARTY)
    print('  hub party -> %s' % (HUB_PARTY,))


# Stud payouts: AddPickups (BOOT 0x1d2b10; Mac _AddPickups) takes a "random coin types" flag in $t3. Set, it draws
# coin types at random (GetRandomCoinType 0x1d2a94) until the value is paid -> many small studs, like the PS2.
# Clear, it pays largest-first (0x1d2aec) -> the fewest stud objects. These callers set it; all forced to 0 here.
# (0x1a1718 = AddForcePickups, data flag .for byte 7, also cleared by forcefile.convert; 0x138328 = ObjHitObj.)
GREEDY_STUD_SITES = {0x104bbc: 0x340b0001, 0x104f80: 0x340b0001, 0x10502c: 0x340b0001, 0x123f44: 0x340b0001,
                     0x13807c: 0x340b0001, 0x1381ac: 0x340b0001, 0x138328: 0x00ab5824, 0x1a1718: 0x000b59c2,
                     0x1d3618: 0x340b0001, 0x1d365c: 0x340b0001, 0x1f31e8: 0x340b0001, 0x201318: 0x340b0001}


def greedy_studs(B, OFF):
    for a, old in GREEDY_STUD_SITES.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if w not in (old, 0x340b0000): raise ValueError('stud payout site %x: unexpected %08x' % (a, w))
        struct.pack_into('<I', B, OFF + a, 0x340b0000)          # ori $t3, $zero, 0
    print('  stud payouts: largest coins first at %d sites' % len(GREEDY_STUD_SITES))


def _clamp_patch(N, S, R, D, Nd, P, orig):
    """One nav-spot clamp block, rewritten in place. N = the FPU-hazard nop before its bc1t, S = clamp start,
    R/D = radius/distance FP regs, Nd = node base GPR, P = the "use the player's position" path, orig = LSW2 words
    S..S+0x34. New: if 4.0 < distance the node is stale (teleported) -> take P; else the original clamp."""
    fop = lambda fn, fd, fs, ft: 0x46000000 | ft << 16 | fs << 11 | fd << 6 | fn
    lwc1 = lambda ft, off, base: 0xC4000000 | base << 21 | ft << 16 | off
    swc1 = lambda ft, off, base: 0xE4000000 | base << 21 | ft << 16 | off
    new = [0x44817000,                                    # mtc1  at, f14
           lwc1(12, 0x1c, 29),                            # lwc1  f12, 0x1c(sp)
           0x46000000 | D << 16 | 14 << 11 | 0x3C,        # c.lt.s f14, D   (4.0 < distance)
           lwc1(13, 0x24, 29),                            # lwc1  f13, 0x24(sp)
           0x45010000 | (((P - (S + 0x14)) >> 2) & 0xffff),  # bc1t P
           fop(3, 14, R, D),                              # div.s f14, R, D (delay slot, harmless)
           fop(2, 12, 12, 14), fop(2, 13, 13, 14),        # mul.s f12/f13 by radius/distance
           lwc1(14, 4, Nd), fop(0, 12, 12, 14), swc1(12, 0x154, 17),
           lwc1(14, 0xc, Nd), fop(0, 13, 13, 14), swc1(13, 0x15c, 17)]
    d = {N: (0x00000000, 0x3c014080)}                     # nop -> lui at, 0x4080 (4.0f)
    for i, w in enumerate(new): d[S + 4 * i] = (orig[i], w)
    return d


PARTNER_FIX = {}
for _blk in (   # N, S, radius, distance, node reg, player path, LSW2 words
        (0xd7030, 0xd7054, 22, 20, 19, 0xd703c, [0xc7ac001c, 0xc7ad0024, 0x46166302, 0x46146303, 0x46166b42, 0x46146b43,
            0xe62c0154, 0xc66e0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc66c000c, 0x460c6b00, 0xe62c015c]),
        (0xd72ec, 0xd7310, 22, 28, 19, 0xd72f8, [0xc7ac001c, 0xc7ad0024, 0x46166302, 0x461c6303, 0x46166b42, 0x461c6b43,
            0xe62c0154, 0xc66e0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc66c000c, 0x460c6b00, 0xe62c015c]),
        (0xd754c, 0xd7570, 24, 22, 23, 0xd7558, [0xc7ac001c, 0xc7ad0024, 0x46186302, 0x46166303, 0x46186b42, 0x46166b43,
            0xe62c0154, 0xc6ee0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc6ec000c, 0x460c6b00, 0xe62c015c])):
    PARTNER_FIX.update(_clamp_patch(*_blk))


def partner_follow_fix(B, OFF):
    """AI partner after an in-area teleport door (LSW1 hub: episode doors, corridor doors). Each character's nav
    tracker keeps a "reachable spot" at obj+0x40c (BOOT 0xd72e8): the player's own position inside the current
    path node's radius, else a point clamped to that node. The node is only ever advanced to linked neighbours, so a
    door teleport leaves it in the hub (LSW2 has no such doors) and the spot pins to the hub entrance; the partner's
    FollowPlayer copies it as its target (0xdb124) and runs at the wall in that direction. Rewritten clamp block:
    farther than 4 units from the node = teleported, use the real position (same instruction count, in place)."""
    for a, (old, new) in PARTNER_FIX.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if w not in (old, new): raise ValueError('partner fix %x: unexpected %08x' % (a, w))
        struct.pack_into('<I', B, OFF + a, new)
    print('  partner follow fix: %d words' % len(PARTNER_FIX))


PTL_ZERO_FIX = {   # BOOT 0x98e5c..: particle-type loader, "interval = min(interval, 1 / count)"
    0x98e5c: (0xc60c001c, 0x10800008),   # lwc1 f12,0x1c(s0)  -> beq a0,zero,0x98e80 (count 0: keep the file's interval)
    0x98e60: (0x46806b60, 0xc60c001c),   # cvt.s.w f13,f13    -> lwc1 f12,0x1c(s0)   (delay slot)
    0x98e64: (0x460da383, 0x46806b60),   # div.s f14,f20,f13  -> cvt.s.w f13,f13
    0x98e68: (0x460e603c, 0x460da383),   # c.lt f12,f14       -> div.s f14,f20,f13
    0x98e6c: (0x00000000, 0x460e603c),   # nop                -> c.lt f12,f14
    0x98e70: (0x45000003, 0x00000000),   # bc1f 0x98e80       -> nop
    0x98e74: (0x00000000, 0x45030001),   # nop                -> bc1tl 0x98e7c
    0x98e78: (0x460da303, 0x46007306),   # div.s f12,f20,f13  -> mov.s f12,f14 (likely slot), then swc1 f12,0x1c(s0)
}


def ptl_zero_count_fix(B, OFF):
    """LSW1 particle types with a particle count of 0 (sound-only emitters such as Negotiations' PlasmaSFX and
    Copy161) got interval = 1/0 = +inf from LSW2's loader; the emitter update (BOOT 0x6b494) then wraps its timer
    with `while (t > limit) t -= interval` on inf/NaN and never returns: the game hangs ~1 s into the Negotiations
    intro (PPSSPP and hardware). Count 0 now keeps the file's interval; other types are computed as before."""
    for a, (old, new) in PTL_ZERO_FIX.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if w not in (old, new): raise ValueError('ptl fix %x: unexpected %08x' % (a, w))
        struct.pack_into('<I', B, OFF + a, new)
    print('  particle count-0 fix: %d words' % len(PTL_ZERO_FIX))


def hub_residents(B, OFF, ids):
    """Load extra character models in the hub (Dexter, WA-7). The hub's model list is a 10-byte .bss buffer
    (seg-1 0x1271b8: {party0,1, party1,1, -1}) that BOOT 0x10006c fills from the current party; 0x127a84 hands it
    to the list loader (0xf742c). It can't grow in place (0x1271c8 is another variable), so the five LO16/HI16
    relocations that address it are retargeted to an 18-byte buffer in the .rodata pool, pre-filled with
    {_,1,_,1, ids[0],1, ids[1],1, -1}; the filler still writes the party into its first 8 bytes and its -1 store
    at +8 (0x1000a0) becomes a nop. Relocations stay paired (each HI16 keeps its following LO16)."""
    S = place_bytes(B, struct.pack('<9h', 0, 1, 0, 1, ids[0], 1, ids[1], 1, -1), 4)
    hi, lo = (S + 0x8000) >> 16, S & 0xffff
    sites = {0x100074: 5, 0x10007c: 6, 0x100084: 6, 0x10009c: 6, 0x127a8c: 5, 0x127a90: 6, 0x127ac8: 5, 0x127acc: 6}
    R0, RN = 0x25d230, 0x649b8 // 8             # .rel.text
    rel = {struct.unpack_from('<I', B, R0 + 8 * k)[0]: R0 + 8 * k + 4 for k in range(RN)}
    for a, t in sites.items():
        e = rel[a]; info = struct.unpack_from('<I', B, e)[0]
        if info & 0xff != t or (info >> 16) & 0xff not in (0, 1): raise ValueError('hub list reloc %x: %x' % (a, info))
        struct.pack_into('<I', B, e, info & 0xff00ffff)          # target segment 0
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if (w & 0xffff) not in ((0x12, 0x71b8)[t == 6], (hi, lo)[t == 6]): raise ValueError('hub list %x: %08x' % (a, w))
        struct.pack_into('<I', B, OFF + a, (w & 0xffff0000) | (lo if t == 6 else hi))
    o = OFF + 0x1000a0                            # sh a0,8(a1): the old -1 terminator
    if struct.unpack_from('<I', B, o)[0] not in (0xa4a40008, 0): raise ValueError('hub list filler changed')
    struct.pack_into('<I', B, o, 0)
    print('  hub residents -> %s (list at %x)' % (ids, S))


PRX_PATH = 'disc0:/PSP_GAME/USRDIR/lsw1.prx'


def prx_loader(B, OFF):
    """Start-up hook: the jal to main (BOOT 0x214) goes to a cave in the .rodata pool that loads and starts
    USRDIR/lsw1.prx (prx/main.c: runtime code patches) with the game's load base as its argument, then jumps
    on to main with the original a0/a1/ra. Uses the game's own ModuleMgrForUser imports (never called by
    LSW2). If the module is missing the game just starts as before."""
    LOAD, START, MAIN, JAL = 0x2188f8, 0x2188e8, 0x2092c4, 0x214
    ins = struct.unpack_from('<I', B, OFF + JAL)[0]
    if ins != 0x0c000000 | MAIN >> 2:
        print('  prx loader: already hooked'); return
    path = place_str(B, PRX_PATH)
    R = dict(zero=0, v0=2, a0=4, a1=5, a2=6, a3=7, t0=8, s0=16, t9=25, sp=29, ra=31)
    def I(op, rs, rt, imm): return op << 26 | R[rs] << 21 | R[rt] << 16 | imm & 0xffff
    def Rr(rs, rt, rd, fn): return R[rs] << 21 | R[rt] << 16 | R[rd] << 11 | fn
    def li32(r, v): return [I(0x0f, 'zero', r, v >> 16), I(0x0d, r, r, v)]
    def jalr(): return [R['t9'] << 21 | 31 << 11 | 9]
    # units are placed whole; the free pool is in <=88-byte pieces, chained with "b next; nop".
    # A unit is a function of the placement map (label -> address) returning its words.
    U = [('entry', lambda A: [I(0x09, 'sp', 'sp', -32), I(0x2b, 'sp', 'ra', 28), I(0x2b, 'sp', 'a0', 24),
                              I(0x2b, 'sp', 'a1', 20), I(0x2b, 'sp', 's0', 16)]),
         ('bal', lambda A: [0x04110001, 0]),                                     # bal +1 -> ra = bal + 8
         (None, lambda A: li32('t0', A['bal'] + 8) + [Rr('ra', 't0', 's0', 0x23)]),   # s0 = load base
         (None, lambda A: li32('t0', path) + [Rr('s0', 't0', 'a0', 0x21), Rr('zero', 'zero', 'a1', 0x21),
                                              Rr('zero', 'zero', 'a2', 0x21)]),
         (None, lambda A: li32('t9', LOAD) + [Rr('s0', 't9', 't9', 0x21)]),
         (None, lambda A: jalr() + [0]),                                         # sceKernelLoadModule
         ('bltz', lambda A: [I(0x01, 'v0', 'zero', (A['skip'] - A['bltz'] - 4) >> 2), 0]),
         (None, lambda A: [I(0x2b, 'sp', 's0', 8), Rr('v0', 'zero', 'a0', 0x21), I(0x09, 'zero', 'a1', 4),
                           I(0x09, 'sp', 'a2', 8), I(0x09, 'sp', 'a3', 12)]),
         (None, lambda A: li32('t9', START) + [Rr('s0', 't9', 't9', 0x21)]),
         (None, lambda A: jalr() + [Rr('zero', 'zero', 't0', 0x21)]),            # sceKernelStartModule
         ('skip', lambda A: li32('t9', MAIN) + [Rr('s0', 't9', 't9', 0x21)]),
         (None, lambda A: [I(0x23, 'sp', 'ra', 28), I(0x23, 'sp', 'a0', 24), I(0x23, 'sp', 'a1', 20),
                           I(0x23, 'sp', 's0', 16), R['t9'] << 21 | 8, I(0x09, 'sp', 'sp', 32)])]
    size = [len(f({'bal': 0, 'skip': 0, 'bltz': 0})) * 4 for _, f in U]
    A, at, piece, cur, end = {}, [], None, 0, 0
    for k, (lab, f) in enumerate(U):
        tail = 0 if k == len(U) - 1 else 8          # room for the "b next; nop" link
        if piece is None or cur + size[k] + tail > end:
            q = next((q for q in _POOL if q[1] - (-q[0] % 4) >= size[k] + tail), None)
            if q is None: raise RuntimeError('string pool full')
            nxt = q[0] + (-q[0] % 4)
            if piece is not None:
                at.append((cur, 'b', nxt)); piece[0] = cur + 8; piece[1] = end - cur - 8
            piece, cur, end = q, nxt, q[0] + q[1]
            q[0], q[1] = end, 0                     # claimed whole; the rest is handed back when left
        if lab: A[lab] = cur
        at.append((cur, k, None)); cur += size[k]
    piece[0] = cur; piece[1] = end - cur
    for c, k, tgt in at:
        if k == 'b':
            struct.pack_into('<II', B, OFF + c, 0x10000000 | ((tgt - c - 4) >> 2) & 0xffff, 0)
        else:
            w = U[k][1](A); struct.pack_into('<%dI' % len(w), B, OFF + c, *w)
    C = A['entry']
    struct.pack_into('<I', B, OFF + JAL, 0x0c000000 | C >> 2)           # R_MIPS_26 reloc at 0x214 adds the base
    print('  prx loader: cave at %x (%d pieces) -> %s' % (C, sum(1 for x in at if x[1] == 'b') + 1, PRX_PATH))


def patch_boot(B, plan, A2, LV2):
    OFF = L2.OFF
    partner_follow_fix(B, OFF)
    slot = {e['name'].lower(): e['slot'] for e in json.load(open('build/charslots.json'))['assign']}
    hub_residents(B, OFF, [slot[c] for c in HUB_RESIDENTS])
    prx_loader(B, OFF)
    ptl_zero_count_fix(B, OFF)
    # save-data game name: the US entry of the region table (next to ULES00479) is the sceUtilitySavedata gameName,
    # so saves go to ms0:/PSP/SAVEDATA/LSWT00001USER### instead of mixing with real LSW2 saves
    n = 0
    for m in list(re.finditer(rb'ULUS10155\x00', bytes(B))):
        B[m.start():m.start() + 9] = DISC_ID.encode(); n += 1
    print('  disc id %s in BOOT: %d' % (DISC_ID, n))
    # new-game "story so far" movie (LSW2's prequel recap, played on entering area 0xb0): beq a0,a1 -> b (never)
    o = OFF + 0xf5fdc
    if struct.unpack_from('<I', B, o)[0] == 0x10850011: struct.pack_into('<I', B, o, 0x10000011)
    hub_party(B, OFF)
    greedy_studs(B, OFF)
    lists = {}
    for i, l in enumerate(LV2):
        w0 = struct.unpack_from('<I', B, OFF + L2.LEVEL + i * L2.LSZ)[0]
        if LIST0 <= w0 < LIST1: lists[i] = list(l['areas'])
    for p in plan:
        lists[p['slot']] = [r for a, r in p['areas'] if r is not None]
    # the engine finds the current level by searching level area lists for the area: a reused record left in an
    # untouched (timed character/vehicle bonus) level's list made that story area start as a 3-2-1 bonus challenge
    owned = {p['slot'] for p in plan}
    used = {r for p in plan for a, r in p['areas'] if r is not None}
    for i in lists:
        if i not in owned: lists[i] = [r for r in lists[i] if r not in used]
    # rebuild the packed region
    o = LIST0; buf = bytearray()
    ptr = {}
    for i in sorted(lists):
        ptr[i] = LIST0 + len(buf)
        for x in lists[i]: buf += struct.pack('<h', x)
        buf += struct.pack('<h', -1)
    if LIST0 + len(buf) > LIST1: raise RuntimeError('area lists do not fit')
    B[OFF + LIST0:OFF + LIST1] = buf + b'\xff' * (LIST1 - LIST0 - len(buf))
    # the pointer's R_MIPS_32 relocation must be against section 0 like the packed lists: LSW2's empty ending slots
    # 6/15 point into section 1 (info 0x10002), and the repointed list then landed in garbage - the boot-time
    # level scan (BOOT 0x114418, u8 index) looped forever = black screen
    rinfo = {struct.unpack_from('<I', B, 0x2c78f8 + 8 * k)[0]: 0x2c78f8 + 8 * k + 4 for k in range(0xa368 // 8)}
    for i, v in ptr.items():
        struct.pack_into('<I', B, OFF + L2.LEVEL + i * L2.LSZ, v)
        e = rinfo.get(L2.LEVEL + i * L2.LSZ)
        if e is not None: struct.pack_into('<I', B, e, struct.unpack_from('<I', B, e)[0] & 0xff00ffff)
    # re-used records: clear LSW2 per-area code hooks, recompute flags. Non-null hook fields carry R_MIPS_32
    # relocations (.rel.data, file 0x2c78f8, {offset, info}); a zeroed field would become the module base, so
    # their relocation entries are turned into R_MIPS_NONE.
    R0, RS = 0x2c78f8, 0xa368
    rel = {struct.unpack_from('<I', B, R0 + 8 * i)[0]: R0 + 8 * i for i in range(RS // 8)}
    for p in plan:
        # level type (high half of word 11): 0x10 on foot | 0x01 vehicle | 0x20 flying (LSW2 space levels 0x31;
        # LSW1 marks those 0x02) | 0x08 (shared by LSW1 Grievous and LSW2 Speeder Chase) - from the LSW1 level
        lo = OFF + L2.LEVEL + p['slot'] * L2.LSZ + 4 * 11
        w11 = struct.unpack_from('<I', B, lo)[0]
        # LSW2's own "bonus" slot is type 0x0c: its party list (BOOT 0x127a84 -> 0xf71e0) is never filled for a
        # story-style level and the loader walked off an unterminated list (Bonus A crash) -> make it a story level
        if ((w11 >> 16) & 0x10 or ((w11 >> 16) & 0xff) == 0x0c) and 'ltype' in p['l1']:
            t1 = p['l1']['ltype']
            t2 = 0x10 | (t1 & 0x08) | (0x21 if t1 & 0x02 else 0)   # vehicle bit alone (Podrace) crashed: keep on foot
            struct.pack_into('<I', B, lo, (w11 & 0xff00ffff) | (t2 << 16))
        if p['native']:
            # point the slot at levels\<native>\<native>.txt
            s = place_str(B, p['native'])
            struct.pack_into('<II', B, OFF + L2.LEVEL + p['slot'] * L2.LSZ + 4, s, s)
            continue
        seq = [(a, r) for a, r in p['areas'] if r is not None]
        for a, r in seq:
            if A2[r].get('newpath'):
                struct.pack_into('<I', B, OFF + L2.AREA + r * L2.ASZ, place_str(B, A2[r]['newpath']))
            if A2[r].get('newname'):
                struct.pack_into('<I', B, OFF + L2.AREA + r * L2.ASZ + 4, place_str(B, A2[r]['newname']))
        for j, (a, r) in enumerate(seq):
            o = OFF + L2.AREA + r * L2.ASZ
            k = kind(a['name'])
            if k != 'status':
                for q in range(2, 9):
                    struct.pack_into('<I', B, o + 4 * q, 0)
                    e = rel.get(L2.AREA + r * L2.ASZ + 4 * q)
                    if e is not None: struct.pack_into('<I', B, e + 4, 0)
            # the real record starts 8 bytes before the path word (table base 0x24c15c): its own flags word sits at
            # path-4, i.e. the last word of the previous 0x80 block. 0x40 = level-complete stud screen,
            # 0x2e = cutscene, 0x0e = play (also LSW2 midtros), 0x40e = gallery. Writing them one record late
            # turned whatever record followed a "last" area into a stud screen (Retake F, Temple C, Kamino A).
            if k == 'status': fl = 0x40
            elif k == 'cut' and 'midtro' not in a['name'].lower(): fl = 0x2e
            else: fl = 0xe
            struct.pack_into('<I', B, o - 4, fl)
            set_terlist(B, o, os.path.join(src_dir(a), a['name'].lower() + '.ter'))
    # hub: LSW1 map_e (400 terrain groups) on record 176
    set_terlist(B, OFF + L2.AREA + 176 * L2.ASZ, HUB_SRC + '/map_e.ter')
    set_hub_door_names(B)


def set_terlist(B, o, ter):
    """Area record (path word at o, real record at o-8): u16 +0x4c = maxterlist, the terrain loader's scratch
    capacity (256 in LSW2). Areas with more terrain groups lose their first world groups (floors) to an
    overflow, and the party falls through them forever (see terfix.py)."""
    if not os.path.exists(ter): return
    need = terfix.terlist_needed(open(ter, 'rb').read())
    cur = struct.unpack_from('<H', B, o + 0x44)[0]
    if need > cur:
        struct.pack_into('<H', B, o + 0x44, need)
        print('  terrain list %s: %d -> %d' % (os.path.basename(ter), cur, need))
    # u16 +0x4a = max_ter_platforms (default 128; LSW1 .txt files never set it): platform entries past it get no
    # collision (the hub's benches, counter doors, cups and seats)
    gsc = ter[:-4] + '.gsc'
    if os.path.exists(gsc):
        need = terfix.platform_count(open(ter, 'rb').read(), open(gsc, 'rb').read())
        cur = struct.unpack_from('<H', B, o + 0x42)[0]
        if need > cur:
            need = (need + 15) // 16 * 16
            struct.pack_into('<H', B, o + 0x42, need)
            print('  terrain platforms %s: %d -> %d' % (os.path.basename(ter), cur, need))


_POOL = None


def set_hub_door_names(B):
    """Level entry +0xc names the slot's hub door obstacle (LSW2: "e4_01".."e6_07"). The hub only lets a level door
    warp when the target level is the one whose obstacle the player stands at (BOOT 0x157538 sets gp-0x4798 from
    the obstacle's range flag; 0x126020 resets the next area to -1 otherwise). LSW1's hub names them E<ep>_<nn>
    in chapter order, and its own "E4_01" is the Episode IV teaser door in the diner, so every chapter door
    cancelled its warp. Point each slot at the LSW1 obstacle of the level it now holds."""
    k = {}
    for lpath, slot, _ in MAP:
        m = re.match(r'episode_(i+)\\chapter_\d+$', lpath)
        if not m: continue
        ep = len(m.group(1)); k[ep] = k.get(ep, 0) + 1
        struct.pack_into('<I', B, L2.OFF + L2.LEVEL + slot * L2.LSZ + 0xc, place_str(B, 'e%d_%02d' % (ep, k[ep])))
    print('  hub door obstacles: %d slots renamed' % sum(k.values()))


def place_bytes(B, data, align=1):
    """Like place_str, for raw (aligned) data in the same .rodata pool."""
    place_str(B, '') if _POOL is None else None
    for p in _POOL:
        pad = -p[0] % align
        if p[1] >= pad + len(data):
            a = p[0] + pad; B[L2.OFF + a:L2.OFF + a + len(data)] = data
            p[0] = a + len(data); p[1] -= pad + len(data); return a
    raise RuntimeError('string pool full')


def place_str(B, s):
    """Write s into the .rodata debug-message pool, after what charslots.py used (finds a free tail by content)."""
    global _POOL
    if _POOL is None:
        _POOL = []
        for a, n in charslots.pool(B):
            _POOL.append([a, n])
    need = len(s) + 1
    for p in _POOL:
        if p[1] >= need:
            a = p[0]; B[L2.OFF + a:L2.OFF + a + need] = s.encode('latin-1') + b'\0'
            p[0] += need; p[1] -= need; return a
    raise RuntimeError('string pool full')


HUB_HINTS = {631: 680, 632: 681, 634: 682}     # PSP hint id -> LSW1 text id
# LSW2 episode titles (crawl header, level select, episode complete) -> LSW1's: IV/V/VI slots hold LSW1 I/II/III
EPISODE_TEXT = {500: 500, 501: 501, 510: 573, 520: 530, 521: 531, 530: 574, 540: 560, 541: 561, 550: 575}


def lsw1_hint_ids():
    out = set()
    for f in sorted(glob.glob('work/lsw1/levels/**/*.scp', recursive=True), key=lambda p: p.upper().replace('/', chr(92)).split(chr(92))):
        out |= {int(x) for x in re.findall(rb'SetHint "id=(\d+)"', open(f, 'rb').read())}
    return sorted(h for h in out if 600 <= h < 660)


def hub_hints():
    """Hub level script (ai/level1.scp): LSW1's opening hub hint ("Go through the Episode I door ...") once per
    visit. LSW1 drew it from ELF code; LSW2 runs an area's level/level1 scripts."""
    h = [k for k, v in HUB_HINTS.items() if v == 680][0]
    CR = chr(13) + chr(10)
    return CR.join([
        'state Base {', '	Conditions {', '	}', '	Actions {', '		SetHint "id=%d"' % h,
        '		SetState "Done"', '	}', '}', '',     # (HintAvailable is 0 for hub hints: show once per visit)
        'state Done {', '	Conditions {', '	}', '	Actions {', '	}', '}', '']).encode('latin-1')


def level_text(plan, LV2):
    """Slot level-name text id <- LSW1 level name (every language), on top of charslots' text files."""
    ids = {}
    for p in plan:
        w6 = int(LV2[p['slot']]['words'][6], 16)
        if w6 != 0xffffffff:
            ids[w6 & 0xffff] = p['l1']['text']
            c2, c1 = w6 >> 16, p['l1'].get('crawl', 0)
            if 300 <= c2 < 0x7000 and 395 < c1 < 600:          # opening text crawl: 5 paragraph ids each
                for k in range(5): ids[c2 + k] = c1 + k
    # hints: LSW1's level scripts use hint ids 600-659 (SetHint "id=N"), whose LSW2 texts are LSW2's own hints;
    # put LSW1's wording there. The hub's hints (LSW1 680-682, drawn by LSW1's ELF code; 660-699 are LSW2's
    # extras names) go to hint ids LSW2's code never references (HUB_HINTS), shown by the hub script hub_hints().
    for h in lsw1_hint_ids(): ids.setdefault(h, h)
    ids.update(HUB_HINTS)
    ids.update(EPISODE_TEXT)
    if not ids: return
    for lang in charnames.LANGS:
        out = os.path.join('build/lsw1text', lang + '.txt')
        if not os.path.exists(out): continue
        raw = open(out, 'rb').read(); bom = raw.startswith(b'\xef\xbb\xbf')
        lines = raw.decode('utf-8-sig').split('\n')
        l1 = charnames.lsw1_text(lang) or {}; en = charnames.lsw1_text('english')
        CR = chr(13)
        for i, l in enumerate(lines):
            m = re.match(r'\s*(\d+)([ \t]*)("|' + CR + '?$)', l)
            if m and int(m.group(1)) in ids:
                k = ids[int(m.group(1))]
                v = l1.get(k) if k in l1 else en.get(k)
                cr = CR if l.endswith(CR) else ''
                if v: lines[i] = '%s%s"%s"%s' % (m.group(1), m.group(2) or ' ', v.replace('"', "'"), cr)
                elif k >= 395: lines[i] = m.group(1) + cr      # empty crawl paragraph, as LSW2 writes it
            elif m and int(m.group(1)) == 20:                  # game name (save-data title on the PSP save list)
                lines[i] = '%s%s"%s"%s' % (m.group(1), m.group(2) or ' ', GAME_NAME, CR if l.endswith(CR) else '')
        open(out, 'wb').write((b'\xef\xbb\xbf' if bom else b'') + '\n'.join(lines).encode('utf-8'))


if __name__ == '__main__':
    main()

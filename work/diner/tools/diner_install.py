r"""Convert LSW1's Dexter's Diner (map\\map_e) into area record 59 (episode_iv\\Ending\\Episode4Ending_A), ALONGSIDE
the Cantina (the owner, 2026-12-07). Adapted from LSW1-PSP's install_lsw1_levels.install_hub, which instead REPLACES
the Cantina (area 176) and deletes its scripts; nothing of the Cantina is touched here.

Run from the LSW1-PSP folder after its extract steps (work/lsw1 from the LSW1 PS2 GAME.DAT, work/lsw2psp from our
pspdat.dat; see LSW1-PSP README), e.g.:
    cd LSW1-PSP && python ..\\work\\diner\\tools\\diner_install.py ..\\work\\diner\\build\\diner
  -> <out>/files/... + <out>/pairs_diner.txt (for add_files.py)

Differences from install_hub:
  * files go to levels\\episode_iv\\ending\\episode4ending_a\\episode4ending_a.* (area 59 = Diner).
  * the Diner's episode doors keep pointing nowhere (the owner: locations come later): no LSW1 level renames.
  * Dexter / WA-7 are added as .ai2 creatures (hub_creatures). They are NEW characters 240/241 (gen_chars_ext.py,
    diner_chars.py), not LSW2 slots. --no-creatures leaves them out.
  * no Cantina deletes, no title/legal screens, no LSW1 level text/hint ids.
  * ambient support the Diner needs is installed additively (nothing of LSW2's is replaced):
      - LSW1 global AI scripts / animated textures LSW2 lacks (+ scripts\script.txt entries)   install_globals
      - LSW1 sound samples named by the Diner's files, appended to audio\audio.cfg              install_sfx
      - the Diner music DexInside/DexOutside (+ ambience pairs) in audio\music.txt; the .at3
        streams live outside pspdat (USRDIR\audio\_music): listed in <out>/audio_files.txt  install_music
        (needs LSW1-PSP's `tools/cutaudio.py --music` output in build/musicaudio)
"""
import os, re, shutil, sys
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import install_lsw1_levels as I
import forcefile, terfix
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lsw1_levels', 'tools'))
import ptlfile

AREA_DIR = 'levels/episode_iv/ending/episode4ending_a'
AREA = 'episode4ending_a'



# Issue #71: map_e holds all the Diner's rooms far apart (map_e.ai2 boxes, the rooms of lsw1_crowd's room_change):
# MAINROOM at the origin, EPISODE_1 (59.6, 52.2), EPISODE_2 (-41.0, 83.8), EPISODE_3 (-94.7, 24.9) and OUTSIDE
# (196.9, 2.1), 80-200 units apart; no geometry lies 20-80 units from the main room, and LSW1's fog ends at 30. With
# LSW1's farclip of 218 every other room in front of the camera passes the visibility test (BOOT 0x13bc8) and is drawn
# behind the walls: facing Dexter's counter (+x, towards OUTSIDE) 10 600 of 12 300 visible strips, 21 000 GE draws.
# A far clip of 60 drops the other rooms and keeps the room the camera is in: no room's geometry reaches farther than
# 18.3 units from its box (OUTSIDE: 47.6).
# Gameplay settings only (cut_scene_only blocks keep theirs), as psp_nearclip.
DINER_FARCLIP = 60.0


def diner_farclip(txt):
    t = txt.decode('latin-1')
    def one(m):
        b = m.group(0)
        if re.search(r'(?im)^\s*cut_scene_only\s*$', b): return b
        return re.sub(r'(?im)^(\s*farclip\s*=\s*)(-?[\d.]+)', lambda k: k.group(1) + ('%g' % min(float(k.group(2)), DINER_FARCLIP)), b)
    return re.sub(r'(?is)settings_start.*?settings_end', one, t).encode('latin-1')

def main():
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    out = sys.argv[1]; creatures = '--no-creatures' not in sys.argv
    files = os.path.join(out, 'files'); pairs = {}
    src = I.HUB_SRC                                   # work/lsw1/levels/map/map_e

    def put(rel, data):
        p = os.path.join(files, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[rel.replace('/', '\\')] = os.path.abspath(p)
    ren = {'map_e': AREA}
    rx = re.compile(r'(?<![A-Za-z0-9_])(map_e)(?![A-Za-z0-9_])', re.I)
    fix = lambda d: rx.sub(AREA, d.decode('latin-1')).encode('latin-1')

    gsc = src + '/map_e.gsc'
    raw, st = I.gen_psc((gsc, os.path.join(out, 'psc', AREA + '.raw.psc')))      # lsw1_install.py uses it again
    if st.startswith('error'): raise SystemExit('Diner psc: ' + st)
    psc = os.path.join(out, 'psc', AREA + '.psc'); shutil.copyfile(raw, psc)
    I.hub_special_names(psc)
    put('%s/%s.psc' % (AREA_DIR, AREA), open(psc, 'rb').read())
    ptl, _ = I.ptl_add_shared(open(src + '/map_e.ptl', 'rb').read(),
                              open(src + '/map_e.anm', 'rb').read() if os.path.exists(src + '/map_e.anm') else b'')
    ptl, _ = ptlfile.add_engine(ptl, 'map_e', os.path.join('work', 'lsw1'))
    for ext in ('cns', 'for', 'par', 'ptl', 'rtl', 'ter', 'txt', 'anm'):
        f = '%s/map_e.%s' % (src, ext)
        if not os.path.exists(f): continue
        data = open(f, 'rb').read() if ext != 'ptl' else ptl
        if ext == 'txt':
            data = fix(data)
            import lsw1_install; data = lsw1_install.psp_nearclip(data)          # TT's PSP gameplay near clip (0.1)
            data = diner_farclip(data)                                          # issue #71: the other rooms (60)
            if not re.search(rb'(?im)^\s*music\s*=', data) and os.path.exists('%s/%s.at3' % (I.MUSIC_DIR, I.HUB_MUSIC[0].lower())):
                data = ('music="%s"\r\nmusic_other="%s"\r\n' % I.HUB_MUSIC).encode() + data
        if ext == 'for': data, _ = forcefile.convert(data)
        if ext == 'ter': g_ = open(gsc, 'rb').read(); data, _ = terfix.door_unlink(data, g_); data, _ = terfix.unrotate_platforms(data, g_)
        if ext == 'anm':
            data = I.anm_filter(data, open(gsc, 'rb').read(), 'map_e', ptl)
            if data is None: continue
        put('%s/%s.%s' % (AREA_DIR, AREA, ext), data)
    for f in sorted(os.listdir(src + '/ai')) if os.path.isdir(src + '/ai') else []:
        b = f.lower(); data = open(os.path.join(src, 'ai', f), 'rb').read()
        if b == 'map_e.ai2':
            b = AREA + '.ai2'
            if creatures: data = I.hub_creatures(data)
        put('%s/ai/%s' % (AREA_DIR, b), fix(data) if b.endswith(('.scp', '.txt')) else data)
    # ---- shared ambient support (additive; LSW2 entries are kept)
    def put_file(rel, srcf): put(rel, open(srcf, 'rb').read())
    I.FILES = files                       # install_sfx scans these files for the sample names they use
    I.install_globals(put, put_file)
    I.install_sfx(put, put_file)
    audio = {}
    all_names = I.music_names
    I.music_names = lambda: {k: v for k, v in all_names().items() if k.startswith('dex')}   # Diner tracks only
    I.install_music(put, audio)
    with open(os.path.join(out, 'audio_files.txt'), 'w') as f:
        for k in sorted(audio): f.write('%s=%s\n' % (k, os.path.abspath(audio[k])))
    with open(os.path.join(out, 'pairs_diner.txt'), 'w') as f:
        for k in sorted(pairs): f.write('%s=%s\n' % (k, pairs[k]))
    print('Diner -> area 59 (%s): %d files' % (AREA_DIR, len(pairs)))
    # map_e has more terrain groups/platforms than LSW2's defaults (256/128): fr_mode.c raises area 59's record
    # fields at FR start; build with -DDINER_TERLIST=<n> -DDINER_PLATFORMS=<n> if these differ from its defaults.
    t = os.path.join(files, AREA_DIR, AREA + '.ter')
    if os.path.exists(t):
        tb = open(t, 'rb').read()
        print('DINER_TERLIST =', terfix.terlist_needed(tb),
              ' DINER_PLATFORMS =', (terfix.platform_count(tb, open(gsc, 'rb').read()) + 15) // 16 * 16)


if __name__ == '__main__':
    main()

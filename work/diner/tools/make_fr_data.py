"""Build the free-roam (FR) copy of Mos Eisley used while walking from the Cantina to Dexter's Diner.

usage: python make_fr_data.py <extracted pspdat root> <out root>
  in : <root>/levels/episode_iv/moseisley/{moseisley.txt, moseisley_d/*}
  out: <out>/levels/episode_iv/moseisley_fr/moseisley.txt              (level txt, unchanged copy by default)
       <out>/levels/episode_iv/moseisley_fr/moseisley_d/moseisley_d.*  (area D: falcon door -> Diner)
       <out>/pairs_fr.txt  (archive path = file, for add_files.py)

fr_mode.c points level 2's path and area 23 (MosEisley_D) at these copies only while FR is active, so the
real Mos Eisley level is untouched. Changes in the FR copy of area D:
  * door_finish_in (the Millennium Falcon) leads to "Episode4Ending_A" (area 59 = the Diner) instead of the outro.
  * ai/level.scp: the Hangar trigger no longer starts the hangar fight (its waves wait on the spy, who is not
    spawned in FR). Nothing else in the scripts changes; enemy creatures are stopped by fr_mode.c's spawn gate.
Options: --chars=<out>/chars.json  Dexter/WA-7 names from diner_chars.py (default dexter, wa7); always added as residents
         --strip-residents  also drop SandTrooper/ATST/imperialspy from the level's resident list (saves memory;
         off by default until a test shows the level loads without them).
"""
import json, os, re, sys

SRC_LEVEL = 'levels/episode_iv/moseisley'
DST_LEVEL = 'levels/episode_iv/moseisley_fr'
DINER_AREA = 'Episode4Ending_A'
ENEMY_RESIDENTS = ('SandTrooper', 'ATST', 'imperialspy')


def fr_add_diner_chars(t, names):
    # Dexter / WA-7 (table ids 240/241, see gen_chars_ext.py): residents of the FR level so the Diner (area 59,
    # loaded under this level) has their models; added after the last resident line.
    add = ''.join('\tcharacter="%s",resident // Diner (LSW1)\r\n' % n for n in names
                  if not re.search(r'(?im)^[ \t]*character="%s"' % re.escape(n), t))
    m = list(re.finditer(r'(?im)^[ \t]*character="[^"]*",resident[^\n]*\n', t))
    if not m: raise SystemExit('level txt: no resident lines')
    return t[:m[-1].end()] + add + t[m[-1].end():]


def fr_level_txt(t, strip):
    if not strip: return t
    for n in ENEMY_RESIDENTS:
        t, k = re.subn(r'(?im)^[ \t]*character="%s",resident[^\n]*\n' % re.escape(n), '', t)
        if k != 1: raise SystemExit('resident %s: %d matches' % (n, k))
    return t


def fr_area_d_txt(t):
    rx = re.compile(r'(door_start\s+spline="door_finish_in"\s+level=")([^"]+)(")', re.I)
    t, k = rx.subn(lambda m: m.group(1) + DINER_AREA + m.group(3), t)
    if k != 1: raise SystemExit('door_finish_in: %d matches' % k)
    return t


def fr_level_scp(t):
    # Update state: drop the two "Hangar" branches (StartHangarFight / StartFight_Phase1).
    pat = (r'[ \t]*if FreePlay == 0 and\s*\r?\n\s*if Message "HangarFight" == 0 and\s*\r?\n'
           r'\s*if EitherPlayerInTriggerArea "Hangar" == 1 goto StartHangarFight[^\n]*\n\s*\r?\n?'
           r'[ \t]*if Message "HangarFight" == 0 and\s*\r?\n'
           r'\s*if EitherPlayerInTriggerArea "Hangar" == 1 goto StartFight_Phase1[^\n]*\n')
    t, k = re.subn(pat, '\t\t// FR (free roam): no hangar fight\r\n', t)
    if k != 1: raise SystemExit('level.scp hangar branches: %d matches' % k)
    return t


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    strip = '--strip-residents' in sys.argv
    if len(a) != 2: raise SystemExit(__doc__)
    src, out = a
    pairs = {}

    def put(rel, data):
        p = os.path.join(out, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data); pairs[rel.replace('/', '\\')] = os.path.abspath(p)
    rd = lambda rel: open(os.path.join(src, rel), 'rb').read()
    cj = [x.split('=', 1)[1] for x in sys.argv[1:] if x.startswith('--chars=')]
    names = [v[1] for v in json.load(open(cj[0])).values()] if cj else ['dexter', 'wa7']
    put(DST_LEVEL + '/moseisley.txt',
        fr_add_diner_chars(fr_level_txt(rd(SRC_LEVEL + '/moseisley.txt').decode('latin-1'), strip), names).encode('latin-1'))
    d_src = os.path.join(src, SRC_LEVEL, 'moseisley_d')
    for root, _, files in os.walk(d_src):
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), d_src).replace(os.sep, '/')
            data = open(os.path.join(root, f), 'rb').read()
            # door_finish_in keeps the story target (MosEisley_outro1): the owner wants the Falcon outro, and fr_mode.c's
            # level-end hook (0x1180b8) plays Outro1-3 and then loads the Diner (area 59) instead of the Status screen.
            if rel.lower() == 'moseisley_d.txt' and os.environ.get('FR_FINISH_TO_DINER'): data = fr_area_d_txt(data.decode('latin-1')).encode('latin-1')
            if rel.lower() == 'ai/level.scp': data = fr_level_scp(data.decode('latin-1')).encode('latin-1')
            put(DST_LEVEL + '/moseisley_d/' + rel, data)
    # Area C: story copy without its cutscenes block (the Obi-Wan/Chewie midtro); its level.scp only reacts once that
    # cutscene has finished, so it simply never switches party in FR. fr_mode.c swaps area 22's path to this copy.
    c_src = os.path.join(src, SRC_LEVEL, 'moseisley_c')
    for root, _, files in os.walk(c_src):
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), c_src).replace(os.sep, '/')
            data = open(os.path.join(root, f), 'rb').read()
            if rel.lower() == 'moseisley_c.txt':
                t, k = re.subn(r'(?is)cutscenes_start.*?cutscenes_end[^\n]*\n?', '', data.decode('latin-1'))
                if k != 1: raise SystemExit('moseisley_c.txt: %d cutscene blocks' % k)
                data = t.encode('latin-1')
            put(DST_LEVEL + '/moseisley_c/' + rel, data)
    with open(os.path.join(out, 'pairs_fr.txt'), 'w') as f:
        for k in sorted(pairs): f.write('%s=%s\n' % (k, pairs[k]))
    print('FR data: %d files, %d bytes -> %s' % (len(pairs), sum(os.path.getsize(v) for v in pairs.values()), out))


if __name__ == '__main__':
    main()

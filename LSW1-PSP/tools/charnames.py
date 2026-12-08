"""Names and HUD portraits for the LSW1 characters placed in donor slots by charslots.py.

* name: slot +0 is a text id. The donor's own name id is reused (its text is rewritten); donors without one
  (id -1: vehicles, cannons, creatures) get an id of an LSW2-only text (bounty-hunter mission texts, OT hints).
  Texts come from LSW1's language files where LSW1 named the character (same language), else English below.
* portrait: halfword slot +0x3e indexes the icon-name table (BOOT .data 0x24acd8, 8-byte {flags, name*}); the HUD
  loads stuff\\icons\\<name>.psc (it holds <name> and <name>1). LSW1 drew portraits only for playable characters,
  which LSW2 already has, so: Darth Sidious gets LSW2's existing darth_sidious_icon (the donor's icon entry is
  re-pointed), everything else the neutral silhouette (index 293).
"""
import re, os, struct
ICON_TAB = 0x24acd8
SILHOUETTE = 293
SPARE_IDS = [301, 303, 304, 306, 307, 310, 312, 313, 315, 316, 318, 319, 322, 325, 328, 330, 95, 96, 97, 401, 404,
             405, 406, 407, 410]
# character -> LSW1 text id (int) or English name (str)
NAME = {
    'bob': 'Jedi', 'darthsidious': 117, 'captaintarpals': 124, 'clonearc': 'Clone (ARC)', 'gungan': 'Gungan',
    'padmepilot': 'Padmé (Pilot)', 'padmeuptheduff': 'Padmé (Episode III)', 'mawhonic': 'Mawhonic',
    'zamwesell': 111, 'speederbiketrooper': 'Clone (Speeder Bike)', 'kamino': 'Kaminoan', 'lamasu': 191,
    'taunwe': 192, 'dexter': 174, 'spaceman': 'Spaceman', 'sebulba': 142, 'watto': 136, 'gasgano': 141,
    'bossnass': 139, 'babyluke': 'Baby Luke', 'babyleia': 'Baby Leia', 'medic': 'Medical Droid',
    'pitdroid': 'Pit Droid', 'kaminoandroid': 'Kaminoan Droid', 'wa7': 'WA-7', 'buzzdroid': 'Buzz Droid',
    'battledroidcomp': 'Battle Droid (Pilot)', 'droidstarfighter': 'Droid Starfighter',
    'droidtrifighter': 'Droid Tri-Fighter', 'jedistarfighter': 108, 'jedistarfighter_ep3': 185,
    'jedistarfighter_red_ep3': 'Jedi Starfighter (Red)', 'naboostarfighter': 131,
    'naboostarfighter_blue': 'Naboo Starfighter (Blue)', 'naboostarfighter_lime': 'Naboo Starfighter (Green)',
    'vulturedroid': 'Vulture Droid', 'republicgunship_green': 'Republic Gunship (Green)',
    'anakinsspeeder': "Anakin's Speeder", 'zamsspeeder': 153, 'saucer': 'Saucer', 'gunganbongo': 115,
    'speeder': 'Speeder', 'repteer': 'Repteer', 'anakinspod': "Anakin's Pod", 'anakinspod_green': "Anakin's Pod (Green)",
    'sebulbaspod': 133, 'gasganospod': 134, 'miscpod': 'Podracer', 'miscpod2': 'Podracer',
    'anothermiscpod': 'Podracer', 'anothermiscpod2': 'Podracer', 'flashspeeder': 109,
    'speeder_dooku': "Dooku's Speeder Bike", 'stap': 123, 'wheelbike': 'Wheel Bike', 'republicatte': 181,
    'aat': 130, 'att': 'Tank', 'hailfiredroid': 'Hailfire Droid', 'dwarfspiderdroid': 'Dwarf Spider Droid',
    'jumbohomingdroid': 'Homing Spider Droid', 'mtt': 129, 'kaadu': 140, 'boga': 'Boga', 'falumpaset': 143,
    'tradefederationlandingship': 132, 'republiccruiser_undercarriage': 149, 'gunganball': 'Gungan Energy Ball',
}
LANGS = ['english', 'french', 'german', 'italian', 'spanish', 'danish', 'dutch', 'japanese', 'polish', 'russian']


def lsw1_text(lang):
    p = 'work/lsw1/stuff/%s.txt' % lang
    out = {}
    if os.path.exists(p):
        for l in open(p, 'rb').read().decode('cp1252', 'replace').splitlines():
            m = re.match(r'\s*(\d+)\s+"(.*)"', l)
            if m: out[int(m.group(1))] = m.group(2)
    return out


def apply(B, OFF, TAB, ESZ, assign, pool_place):
    """Patch name ids / icon indices in BOOT bytearray B. Returns {text id: char} for the text files."""
    ids = [struct.unpack_from('<I', B, OFF + TAB + k * ESZ)[0] for k in range(240)]
    spare = list(SPARE_IDS); text = {}
    for a in assign:
        o = OFF + TAB + a['slot'] * ESZ
        tid = ids[a['slot']]
        if tid == 0xffffffff or ids.count(tid) > 1 or tid in text:
            tid = spare.pop(0)
        struct.pack_into('<I', B, o, tid); text[tid] = a['char']; a['text_id'] = tid
        icon = struct.unpack_from('<h', B, o + 0x3e)[0]
        if a['char'] == 'darthsidious' and icon >= 0:
            for j, n in ((icon, 'darth_sidious_icon'), (icon + 1, 'darth_sidious_icon1')):
                struct.pack_into('<I', B, OFF + ICON_TAB + 8 * j + 4, pool_place(n))
        else:
            struct.pack_into('<h', B, o + 0x3e, SILHOUETTE)
    return text


def text_files(text, src_dir='work/lsw2psp/stuff/text', out_dir='build/lsw1text'):
    """Rewrite `id "..."` lines for the given ids in every language file; returns pack pairs."""
    os.makedirs(out_dir, exist_ok=True); pairs = []
    en1 = lsw1_text('english')
    for lang in LANGS:
        p = os.path.join(src_dir, lang + '.txt')
        if not os.path.exists(p): continue
        raw = open(p, 'rb').read(); bom = raw.startswith(b'\xef\xbb\xbf')
        s = raw.decode('utf-8-sig', 'replace')
        l1 = lsw1_text(lang)
        lines = s.split('\n'); seen = set()
        for i, l in enumerate(lines):
            m = re.match(r'\s*(\d+)(\s+)"', l)
            if m and int(m.group(1)) in text:
                tid = int(m.group(1)); ch = text[tid]; nm = NAME[ch]
                v = (l1.get(nm) or en1.get(nm)) if isinstance(nm, int) else nm
                lines[i] = '%d%s"%s"%s' % (tid, m.group(2), v.replace('"', "'"), '\r' if l.endswith('\r') else '')
                seen.add(tid)
        for tid in sorted(set(text) - seen):          # id not present in this language: append it
            nm = NAME[text[tid]]
            v = (l1.get(nm) or en1.get(nm)) if isinstance(nm, int) else nm
            lines.append('%d\t"%s"\r' % (tid, v))
        out = os.path.join(out_dir, lang + '.txt')
        open(out, 'wb').write((b'\xef\xbb\xbf' if bom else b'') + '\n'.join(lines).encode('utf-8'))
        pairs.append('stuff/text/%s.txt=%s' % (lang, out))
    return pairs

r"""Workstream C generator: LSW2's character table extended with Dexter/WA-7 (240/241, as work/diner) and every
LSW1-only character (242..), plus the free-play/shop grid and Dexter's LSW1 shop list. Copied from and extending
work/diner/tools/gen_chars_ext.py (that file is not edited).
E1 (notes/E1.md): every LSW1 roster character has its own LSW1 entry (LSW2-named ones as copies 304..358, json kind
"copy"), id 255 is an unused placeholder (0xff = "none" in scripts; SebulbasPod moved 255 -> 303), the grid holds all
56 roster entries (182 records, layout from grid_layout(); post_chars.py reads OUT/gen/chars_lsw1_post.json).

Run by build_lsw1.sh as:   python work/lsw1_levels/tools/gen_chars.py BOOT.BIN OUT        (cwd = project root)
Writes  OUT/gen/chars_lsw1_gen.h      counts + declarations (included by src/chars_lsw1.c)
        OUT/gen/chars_lsw1_table.c    the table (BOOT .data 0x245414 copied word for word, relocated words kept as
                                      GAME_seg0/1 + offset), the grid (0x24992c copy + LSW1 records), Dexter's shop list
and, only if it does not exist yet (stable ids!), work/lsw1_levels/build/chars_lsw1.json from the LSW1 ELF
(LSW1-PSP/work/lsw1_SLUS_210.83.elf) and BOOT.BIN.  `--refresh` rewrites it (keeps the ids of names already listed).

Inputs it reads when present:
  work/lsw1_levels/build/manifest.json       (A1) level ids: LSW1 shop gates -> our level ids, story level list
  work/diner/build/diner/chars.json          Dexter/WA-7 registry folder/name (as gen_chars_ext.py)
  work/lsw1_levels/build/lsw1chars/chars.json  (tools/lsw1_chars_install.py) registry folder/name of each LSW1 character

BOOT facts used (see notes/C.md): table 0x245414 240 x 0x48 (+0 text id, +8 folder*, +0xc name*, +0x14/+0x18 class
callbacks, +0x3c hi16 icon); grid pointer word 0x24a480 -> 0x24992c, 126 x 0x10 records {s16 id, u8 type, s8 level,
u32 price, u32 code hash, char *code} terminated by id -1 (type 0 buy, 1 story/unlock bit, 2 buy after level, 3 all
episodes, 4 unlock bit only (prequel chars), 5 special); the engine counts at most 128 grid records (0x114144).
LSW1 ELF facts: char table 0x60 records (+4 folder*, +8 name*), shop/free-play list 0x35f5b8: 12-byte records
{u8 char index, u8 type (1 story, 0 buy, 2 buy after level, 3 special), u8 LSW1 level index or 0xff, u8, u32 price}.
"""
import os, sys, json, struct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pspelf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mk_ship_icons

JSON = os.path.join(HERE, '..', 'build', 'chars_lsw1.json')
MANIFEST = os.path.join(HERE, '..', 'build', 'manifest.json')
DINER_JSON = os.path.join(ROOT, 'work', 'diner', 'build', 'diner', 'chars.json')
INSTALL_JSON = os.path.join(HERE, '..', 'build', 'lsw1chars', 'chars.json')
LSW1_ELF = os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1_SLUS_210.83.elf')

TAB, N2, ESZ, W = 0x245414, 240, 0x48, 0x48 // 4
GRID_PTR, GRID_MAX = 0x24a480, 128
CODE_NONE = 0x228c10                     # "------" (the code string of every grid record without a cheat code)
R32 = 2
FIRST = 242
DINER = [('dexter', 'dexter', 167), ('wa7', 'wa7', 179)]   # ids 240/241 exactly as work/diner (cantinaband, BomarrMonk)

# class -> (template LSW2 table index, override text id/icon to -1). Class letters from LSW1-PSP charslots.WANT
# (pairs of behaviour callbacks at table +0x14/+0x18). J and V have no NPC entry in LSW2: their template is a
# playable entry whose text id / icon are cleared.
TEMPLATE = {'H': (164, False), 'K': (167, False), 'D': (179, False), 'G': (10, False), 'T': (129, False),
            'W': (13, False), 'A': (42, True), 'C': (101, False), 'P': (173, False), 'V': (31, True), 'J': (1, True)}
CLASS = {
    'bob': 'J', 'darthsidious': 'J', 'captaintarpals': 'H', 'clonearc': 'H', 'gungan': 'H', 'padmepilot': 'H',
    'padmeuptheduff': 'H', 'mawhonic': 'H', 'zamwesell': 'H', 'kamino': 'H', 'lamasu': 'H', 'taunwe': 'H',
    'spaceman': 'H', 'sebulba': 'K', 'watto': 'K', 'gasgano': 'K', 'bossnass': 'K', 'babyluke': 'K', 'babyleia': 'K',
    'medic': 'D', 'pitdroid': 'D', 'kaminoandroid': 'D', 'buzzdroid': 'D',
    'droidstarfighter': 'V', 'droidtrifighter': 'V', 'jedistarfighter': 'V', 'jedistarfighter_red_ep3': 'V',
    'naboostarfighter': 'V', 'naboostarfighter_blue': 'V', 'naboostarfighter_lime': 'V', 'vulturedroid': 'V',
    'republicgunship_green': 'V', 'anakinsspeeder': 'V', 'zamsspeeder': 'V', 'saucer': 'V', 'gunganbongo': 'V',
    'repteer': 'V', 'anakinspod': 'G', 'anakinspod_green': 'G', 'sebulbaspod': 'G', 'gasganospod': 'G',
    'miscpod': 'G', 'miscpod2': 'G', 'anothermiscpod': 'G', 'anothermiscpod2': 'G', 'flashspeeder': 'G',
    'speeder_dooku': 'G', 'stap': 'G', 'wheelbike': 'G', 'republicatte': 'A', 'aat': 'W', 'att': 'W',
    'hailfiredroid': 'W', 'dwarfspiderdroid': 'W', 'jumbohomingdroid': 'W', 'mtt': 'T', 'kaadu': 'C', 'boga': 'C',
    'falumpaset': 'C', 'tradefederationlandingship': 'P', 'republiccruiser_undercarriage': 'P',
}
# LSW1's ship HUD icons (mk_ship_icons.py): character -> entry of the icon list, which gen_icons.py extends from
# ICON_N entries (LSW2's, 0x24acd8) by a pair {name, name1} per ship icon. Two of the ships are LSW2 table entries
# (209 republicgunship, 216 jedistarfighter_yellow_ep3) that LSW2 never uses and that have no icon there.
ICON_N = 0x220
# LSW2 entries LSW1's levels drive as player ships (Gunship_A/B P1, Dogfight_A P1): class callbacks of entry 31 (XWing)
SHIP_CLASS, SHIP_CLASS_FROM = {'republicgunship', 'jedistarfighter_yellow_ep3'}, 31
# name under the player's portrait in the pause HUD (0x142f40) for LSW1's player ships, LSW2's own lines for them (its minikit
# vehicle names): 588 "Republic Gunship", 593 "Jedi Starfighter (Episode III)". LSW1's table has none for these (-1) and LSW1's
# HUD draws no names; the PSP's drew its "?" placeholder (#128, #135). Text id +0 is read for names only, never for menus.
SHIP_NAME = {'republicgunship': 588, 'republicgunship_green': 588, 'jedistarfighter_yellow_ep3': 593,
             'jedistarfighter_red_ep3': 593}
SHIP_ICON = {n.lower(): ICON_N + 2 * i for i, (_, n) in enumerate(mk_ship_icons.ICONS)}
# Playable LSW1-only characters keep their template's text id and icon (darthsidious = theemperor: same person;
# a "Darth Sidious" text id needs a new text line, see notes/C.md).
KEEP_IDENTITY = {'darthsidious'}
# LSW1 level-table index -> level code (LSW1 ELF level table, 22 records; endings/map have no code)
L1_LEVEL_CODES = ['e1_01', 'e1_02', 'e1_03', 'e1_04', 'e1_05', 'e1_06', None, 'e2_01', 'e2_02', 'e2_03', 'e2_04',
                  'e2_05', None, 'e3_01', 'e3_02', 'e3_03', 'e3_04', 'e3_05', 'e3_06', None, 'e4_01', None]
L1_SHOP = 0x35f5b8       # LSW1 shop / free-play list (ELF vaddr of our ELF; LSW1-PSP's dev ELF: +0x1ea0)


# ------------------------------------------------------------------------------------------------ BOOT helpers
class Boot:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        self.info = pspelf.parse(self.d)
        self.off0 = self.info['ph'][0]['off']
        self.ptr = {}                                   # vaddr (seg0) of an R_MIPS_32 word -> target segment
        for r in self.info['relocs']:
            if r['type'] == R32 and r['ofs_seg'] == 0: self.ptr[r['off']] = r['addr_seg']

    def u32(self, a): return struct.unpack_from('<I', self.d, self.off0 + a)[0]

    def cstr(self, a):                                  # seg0 string
        o = self.off0 + a; e = self.d.index(b'\0', o); return self.d[o:e].decode('latin-1')

    def words_c(self, addr, n, override=None):
        """C initialiser of n words at addr; relocated words -> GAME_segN + value."""
        out = []
        for j in range(n):
            if override and j in override: out.append(override[j]); continue
            a = addr + 4 * j; v = self.u32(a)
            if a in self.ptr:
                if self.ptr[a] not in (0, 1): sys.exit('gen_chars: word at 0x%x points into segment %d' % (a, self.ptr[a]))
                out.append('GAME_seg%d + 0x%x' % (self.ptr[a], v))
            else:
                out.append('(void *)0x%xu' % v)
        return out

    def table(self):
        t = []
        for k in range(N2):
            w = [self.u32(TAB + k * ESZ + 4 * j) for j in range(W)]
            nm = self.cstr(w[3]) if TAB + k * ESZ + 12 in self.ptr and self.ptr[TAB + k * ESZ + 12] == 0 else ''
            fo = self.cstr(w[2]) if TAB + k * ESZ + 8 in self.ptr and self.ptr[TAB + k * ESZ + 8] == 0 else ''
            t.append(dict(k=k, w=w, name=nm, folder=fo))
        return t

    def grid(self):
        base = self.u32(GRID_PTR); g = []
        while True:
            a = base + 16 * len(g)
            cid, typ, lvl = struct.unpack_from('<hBb', self.d, self.off0 + a)
            if cid == -1: break
            g.append(dict(addr=a, id=cid, type=typ, level=lvl, price=self.u32(a + 4)))
        return base, g


# ------------------------------------------------------------------------------------------------ LSW1 ELF
def lsw1_lists(elf):
    B = open(elf, 'rb').read()
    ph = struct.unpack_from('<I', B, 28)[0]; n = struct.unpack_from('<H', B, 44)[0]; segs = []
    for i in range(n):
        t, off, va, _, fsz, _, _, _ = struct.unpack_from('<8I', B, ph + 32 * i)
        if t == 1: segs.append((off, va, fsz))

    def v2o(v):
        for o, va, sz in segs:
            if va <= v < va + sz: return v - va + o

    def cstr(v):
        o = v2o(v)
        if o is None: return None
        e = B.find(b'\0', o); s = B[o:e]
        return s.decode('latin-1') if 0 < len(s) < 80 and all(32 <= c < 127 for c in s) else None
    # char table: longest run of 0x60 records {+4 folder*, +8 name*} that contains TC14 (search-based, ELF-layout proof)
    best = None
    for o, va, sz in segs:
        x = o
        while x < o + sz - 0x60:
            f, nm = struct.unpack_from('<II', B, x + 4)
            if cstr(f) and cstr(nm):
                y = x; run = []
                while y < o + sz - 0x60:
                    f2, n2 = struct.unpack_from('<II', B, y + 4)
                    if not (cstr(f2) and cstr(n2)): break
                    run.append((cstr(f2), cstr(n2))); y += 0x60
                if any(r[1].lower() == 'tc14' for r in run) and (best is None or len(run) > len(best[1])):
                    best = (x - o + va, run)
                x = y + 4 if len(run) > 1 else x + 4
            else:
                x += 4
    if not best or len(best[1]) != 133: sys.exit('gen_chars: LSW1 char table not found (expected 133 records)')
    chars = best[1]
    # shop list: 12-byte records up to char index 0xff; locate by its first record (quigonjinn = index 3, type 1)
    sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools')); import lsw1elf
    so = v2o(lsw1elf.at(B)(L1_SHOP))
    if so is None or B[so] != 3 or B[so + 1] != 1: sys.exit('gen_chars: LSW1 shop list not at 0x%x' % L1_SHOP)
    shop = []
    while B[so + 12 * len(shop)] != 0xff:
        r = so + 12 * len(shop)
        shop.append(dict(lsw1_char=B[r], type=B[r + 1], gate=B[r + 2], price=struct.unpack_from('<I', B, r + 4)[0]))
    if len(shop) != 56: sys.exit('gen_chars: LSW1 shop list has %d records, expected 56' % len(shop))
    return chars, shop


# E1: ids that must never hold a real character. 255 == 0xff is "none" for the script slot functions (0x1ad7c4,
# 0x1ad604) and the model callback 0x1ad8ec, so it is an unused placeholder entry (no model, never in any list).
RESERVED = (255,)
PLACEHOLDER = dict(folder='lsw1_unused', name='lsw1_unused_255', template=127)   # 127 'bat': text/icon -1, NPC
# E1 (the owner): every LSW1 roster character gets its OWN entry (unlock state in the LSW1 save block). For an LSW2-named
# roster character the entry is a copy of the LSW2 entry `ref` (class callbacks, text id, icon, flags) whose
# folder/name point at LSW1's converted model (tools/lsw1_chars_install.py, registry name 'L1'+LSW2 name) or, when
# that is not installed, at the LSW2 entry's own model files.  LSW2's anakin_vader (212) is a cutscene-only entry
# (class callbacks 0, text/icon -1): its copy takes darthvader (35) as ref so it is playable and named.
COPY_REF = {'anakin_vader': 'darthvader'}
LAYOUT_COLS, LAYOUT_SCALE = 20, 0.5675    # 0x24a48c +4 (columns) and gp-0x66cc (0x25c19c) scale of the char list


def grid_layout(n):
    """Free-play character grid layout for n records (draw 0xffb78: rows = n/cols + 1, column step 0.15*scale,
    row step 0.2*scale, icon 0.16*scale). Keeps LSW2's on-screen footprint (126 records: 20 x 7 at 0.5675) and
    picks the column count that loses the least icon size."""
    w0 = (LAYOUT_COLS - 1) * 0.15 * LAYOUT_SCALE
    h0 = (126 // LAYOUT_COLS) * 0.2 * LAYOUT_SCALE
    best = None
    for c in range(LAYOUT_COLS, 41):
        r = n // c + 1
        s = min(LAYOUT_SCALE, w0 / ((c - 1) * 0.15), h0 / ((r - 1) * 0.2) if r > 1 else LAYOUT_SCALE)
        if best is None or s > best[1] + 1e-9: best = (c, s)
    return best


def make_json(boot, old=None):
    t = boot.table()
    lsw2 = {e['name'].lower(): e['k'] for e in t}
    chars, shop = lsw1_lists(LSW1_ELF)

    def key(c):
        return c.get('key') or c['name'].lower()
    ids = {key(c): c['id'] for c in (old or {}).get('chars', []) if c['id'] >= FIRST and c['id'] not in RESERVED}
    used = set(ids.values()) | set(RESERVED)

    def get_id(k):
        if k not in ids:
            i = FIRST
            while i in used: i += 1
            ids[k] = i; used.add(i)
        return ids[k]
    out = []
    for folder, name in chars:                          # LSW1-only characters, LSW1 table order
        ln = name.lower()
        if ln in lsw2 or ln in ('dexter', 'wa7'): continue
        cls = CLASS.get(ln)
        if cls is None: sys.exit('gen_chars: no class for LSW1 character %s (add it to CLASS)' % name)
        out.append(dict(id=get_id(ln), kind='lsw1', name=name, folder=folder, cls=cls, template=TEMPLATE[cls][0],
                        template_name=t[TEMPLATE[cls][0]]['name']))
    byname = {c['name'].lower(): c for c in out}
    roster = []
    for i, s in enumerate(shop):
        folder, name = chars[s['lsw1_char']]; ln = name.lower()
        rule = {1: 'story', 0: 'shop', 2: 'shop_after_level', 3: 'shop_all_chapters'}.get(s['type'], 'type%d' % s['type'])
        gate = L1_LEVEL_CODES[s['gate']] if s['gate'] < len(L1_LEVEL_CODES) else None
        if ln in byname:
            cid = byname[ln]['id']; byname[ln].update(lsw1_price=s['price'], unlock=rule, gate_code=gate)
        elif ln in lsw2:                                 # LSW2-named: own LSW1 entry (copy), after the LSW1-only ones
            k = 'l1copy:' + ln
            ref = lsw2[COPY_REF.get(ln, ln)]
            c = dict(id=None, key=k, kind='copy', name='L1' + t[lsw2[ln]]['name'], lsw1_folder=folder, lsw1_name=name,
                     lsw2_id=lsw2[ln], lsw2_name=t[lsw2[ln]]['name'], ref=ref, ref_name=t[ref]['name'],
                     unlock=rule, lsw1_price=s['price'], gate_code=gate)
            out.append(c); cid = None
        else:
            sys.exit('gen_chars: LSW1 roster character %s is neither LSW1-only nor in LSW2' % name)
        roster.append(dict(lsw1_index=i, name=name, char_id=cid, lsw2_id=lsw2.get(ln), rule=rule, lsw1_type=s['type'],
                           lsw1_gate_level=None if s['gate'] == 0xff else s['gate'], gate_code=gate,
                           lsw1_price=s['price']))
    for c in out:                                       # copies get their ids after every LSW1-only id
        if c['kind'] == 'copy': c['id'] = get_id(c['key'])
    for r in roster:
        if r['char_id'] is None: r['char_id'] = ids['l1copy:' + r['name'].lower()]
    out.append(dict(id=RESERVED[0], key='placeholder', kind='placeholder', name=PLACEHOLDER['name'],
                    folder=PLACEHOLDER['folder'], template=PLACEHOLDER['template'], unlock='none', lsw1_price=None))
    for c in out:
        c.setdefault('unlock', 'none'); c.setdefault('lsw1_price', None)
    out.sort(key=lambda c: c['id'])
    _, grid = boot.grid(); gtype = {g['id']: g['type'] for g in grid}
    for r in roster:                     # LSW2 grid type of the same-name LSW2 character (4 = prequel, unlock bit only)
        r['lsw2_grid_type'] = gtype.get(r['lsw2_id']) if r['lsw2_id'] is not None else None
    return dict(note='generated by tools/gen_chars.py from the LSW1 ELF + BOOT.BIN; ids are stable (do not reorder). '
                     'kind: lsw1 = LSW1-only character, copy = LSW1 own entry of an LSW2-named roster character (E1), '
                     'placeholder = id 255 (0xff = "none" in scripts), never a real character. '
                     'unlock: none = not playable in LSW1 (resident/cutscene/vehicle only), shop* = bought at '
                     "Dexter's counter, story = unlocked by finishing a level (manifest 'unlocks'). "
                     'lsw1_roster char_id = the LSW1 entry (unlock/shop state in the LSW1 save block); lsw2_id = the '
                     'same-name LSW2 entry, never written by LSW1 play.',
                first=FIRST, reserved=list(RESERVED),
                diner=[dict(id=240 + i, name=n, folder=f, template=tp, unlock='npc') for i, (f, n, tp) in enumerate(DINER)],
                chars=out, lsw1_roster=roster)


# ------------------------------------------------------------------------------------------------ main
def main(boot_path, out_dir, refresh=False):
    boot = Boot(boot_path)
    old = json.load(open(JSON)) if os.path.exists(JSON) else None
    if old is None or refresh or 'reserved' not in old:      # 'reserved' missing = pre-E1 json: migrate (ids kept)
        if not os.path.exists(LSW1_ELF): sys.exit('gen_chars: %s missing/outdated and no %s' % (JSON, LSW1_ELF))
        js = make_json(boot, old); os.makedirs(os.path.dirname(JSON), exist_ok=True)
        json.dump(js, open(JSON, 'w'), indent=1); print('gen_chars: wrote', os.path.relpath(JSON, ROOT))
    else:
        js = old
    t = boot.table()
    new = js['chars']
    for i, c in enumerate(new):
        if c['id'] != FIRST + i: sys.exit('gen_chars: chars_lsw1.json ids not contiguous at %s' % c['name'])
        if (c['id'] in RESERVED) != (c['kind'] == 'placeholder'): sys.exit('gen_chars: id %d must be the placeholder' % c['id'])
    total = FIRST + len(new)
    reg = {}
    for p in (DINER_JSON, INSTALL_JSON):
        if os.path.exists(p): reg.update({k.lower(): v for k, v in json.load(open(p)).items()})
    man = json.load(open(MANIFEST)) if os.path.exists(MANIFEST) else {'levels': []}
    code2id = {l['code']: l['id'] for l in man.get('levels', []) if l.get('code')}
    story_levels = [l['id'] for l in man.get('levels', [])                  # LSW1 story chapters (no endings/bonus)
                    if not l.get('is_ending') and l.get('code') and not l['code'].startswith('e4')]
    byid = {c['id']: c for c in new}
    for r in js['lsw1_roster']:
        if r['char_id'] is None or r['char_id'] < FIRST or byid[r['char_id']]['kind'] == 'placeholder':
            sys.exit('gen_chars: roster %s does not map to an LSW1 entry (E1: LSW1 unlocks are LSW1-only)' % r['name'])

    gen = os.path.join(out_dir, 'gen'); os.makedirs(gen, exist_ok=True)
    # ---------------- table
    c = ['/* generated by work/lsw1_levels/tools/gen_chars.py from BOOT.BIN - do not edit */',
         '#include "chars_lsw1_gen.h"', 'extern char GAME_seg0[], GAME_seg1[];', '']
    allnew = [dict(id=240 + i, kind='diner', folder=f, name=n, template=tp) for i, (f, n, tp) in enumerate(DINER)] + new
    strs = {}                                           # id -> (folder, name) strings to emit, or None = keep words
    copies_lsw1, copies_lsw2 = [], []
    for e in allnew:
        if e['kind'] == 'copy':
            f_n = reg.get(e['name'].lower())                # installed: LSW1's own converted model (registry entry)
            (copies_lsw1 if f_n else copies_lsw2).append(e['lsw1_name'] if f_n else e['ref_name'])
            strs[e['id']] = tuple(f_n) if f_n else None     # else: the ref entry's own folder/name words (LSW2 model)
        else:
            strs[e['id']] = tuple(reg.get(e['name'].lower(), (e['folder'], e['name'])))
        if strs[e['id']]:
            c.append('static char s%d_f[] = "%s", s%d_n[] = "%s";' % (e['id'], strs[e['id']][0], e['id'], strs[e['id']][1]))
    c += ['', '/* 240 LSW2 entries (BOOT 0x245414) + Dexter 240, WA-7 241 (work/diner) + LSW1 242.. (LSW1-only, 255 =',
          '   unused placeholder, then LSW1 own copies of LSW2-named roster characters) */',
          'struct lsw1_char_entry lsw1_chars_table[LSW1_CHARS_TOTAL] __attribute__((aligned(16))) = {']
    for k in range(N2):
        ic = SHIP_ICON.get(t[k]['name'].lower())
        if ic is not None and t[k]['w'][15] >> 16 != 0xffff: sys.exit('gen_chars: %s already has an icon' % t[k]['name'])
        ov = {} if ic is None else {15: '(void *)0x%xu' % (t[k]['w'][15] & 0xffff | ic << 16)}
        if t[k]['name'].lower() in SHIP_CLASS:
            # LSW1's player ships that are LSW2 entries without a class (+0x14/+0x18 = 0: the engine's default 0x17da08,
            # which never fires): the X-Wing's class, as LSW1's own copies of them (template 31) already have (#135)
            if t[k]['w'][5] or t[k]['w'][6]: sys.exit('gen_chars: %s already has class callbacks' % t[k]['name'])
            xw = boot.words_c(TAB + SHIP_CLASS_FROM * ESZ, W)
            ov[5], ov[6] = xw[5], xw[6]
        if t[k]['name'].lower() in SHIP_NAME: ov[0] = '(void *)0x%xu' % SHIP_NAME[t[k]['name'].lower()]
        c.append('  {{ %s }},' % ', '.join(boot.words_c(TAB + k * ESZ, W, ov)))
    for e in allnew:
        cid = e['id']
        ov = {2: 's%d_f' % cid, 3: 's%d_n' % cid} if strs[cid] else {}
        tp = e['ref'] if e['kind'] == 'copy' else e['template']
        tw = t[tp]['w']
        if e['kind'] == 'diner':
            if tw[0] != 0xffffffff: sys.exit('gen_chars: Diner template %d is not an NPC entry' % tp)
        elif e['kind'] == 'copy':
            if tw[5] == 0: sys.exit('gen_chars: copy ref %d %s has no class callbacks' % (tp, t[tp]['name']))
        elif e['kind'] == 'placeholder' or (e['name'].lower() not in KEEP_IDENTITY and TEMPLATE[e['cls']][1]):
            ov[0] = '(void *)0xffffffffu'                                   # no name text (+0 is read for names only)
            ov[15] = '(void *)0x%xu' % ((tw[15] & 0xffff) | 0xffff0000)      # icon index (hi16 of +0x3c) = -1
        if e['name'].lower() in SHIP_ICON:
            ov[15] = '(void *)0x%xu' % (tw[15] & 0xffff | SHIP_ICON[e['name'].lower()] << 16)
        if e['name'].lower() in SHIP_NAME: ov[0] = '(void *)0x%xu' % SHIP_NAME[e['name'].lower()]
        what = {'copy': 'LSW1 copy of %d %s, words of %d %s' % (e.get('lsw2_id', -1), e.get('lsw2_name'), tp, t[tp]['name']),
                'placeholder': 'UNUSED placeholder (0xff = none)'}.get(e['kind'], 'template %d %s' % (tp, t[tp]['name']))
        c.append('  {{ %s }},  /* %d %s (%s) */' % (', '.join(boot.words_c(TAB + tp * ESZ, W, ov)), cid, e['name'], what))
    c += ['};', '/* BH code reads the table and the per-character state array by these names (game_syms_all.txt); they',
          '   are dropped from the syms (src/syms_drop.txt) and defined here as aliases into the moved arrays. */',
          '__asm__(".globl GAME_char_table\\n.set GAME_char_table, lsw1_chars_table\\n");', '']
    # ---------------- grid (0x24a480 -> copy of the 126 LSW2 records + every LSW1 roster entry, type 4)
    gbase, grid = boot.grid()
    extra = [dict(id=r['char_id'], name=byid[r['char_id']]['name']) for r in js['lsw1_roster']]
    if len({e['id'] for e in extra}) != len(extra): sys.exit('gen_chars: duplicate roster ids')
    # 0x24a48c (character list, built by 0x127644 from the grid: records whose table +4 lacks 0x2000)
    def flags(cid):
        if cid < N2: return t[cid]['w'][1]
        e = byid[cid]; return t[e['ref'] if e['kind'] == 'copy' else e['template']]['w'][1]
    nlist = sum(1 for g in grid if not flags(g['id']) & 0x2000) + sum(1 for e in extra if not flags(e['id']) & 0x2000)
    cols, scale = LAYOUT_COLS, LAYOUT_SCALE    # stock layout (the owner): 20 columns, stock scale; the grid just grows in rows
    c += ['/* Free-play grid: LSW2 records (0x%x) unchanged and in order (shop item indices and save bits stay' % gbase,
          '   valid), then every LSW1 roster entry (ids >= 242, LSW1 order) as type 4 (unlock bit only: never in the',
          '   Cantina shop, never counted in LSW2 totals; available once lsw1_char_unlocked/bought). More than the',
          '   stock 128 records: the cap (0x114144/0x1141bc) and the draw position array are raised (notes/E1.md). */',
          'struct lsw1_grid_rec lsw1_grid[LSW1_GRID_COUNT + 1] __attribute__((aligned(16))) = {']
    for g in grid:
        w = boot.words_c(g['addr'], 4)
        c.append('  { .w = { %s } },  /* %d */' % (', '.join(w), g['id']))
    for e in extra:
        c.append('  { .w = { (void *)0x%xu, (void *)0u, (void *)0u, GAME_seg0 + 0x%x } },  /* %d %s */'
                 % (((0xff << 24) | (4 << 16) | e['id']), CODE_NONE, e['id'], e['name']))
    c += ['  { .w = { (void *)0xffffffffu, 0, 0, 0 } }', '};', '',
          '/* draw positions of the grid (0xffb78 writes vec2 per list index; was 0x381630, 128 entries) */',
          'float lsw1_grid_pos[LSW1_GRID_COUNT * 2] __attribute__((aligned(16)));', '']
    # ---------------- Dexter's shop list (LSW1 roster entries that are bought, LSW1 order and prices)
    shop = []
    for r in js['lsw1_roster']:
        if not r['rule'].startswith('shop'): continue
        if r['rule'] == 'shop': typ, lvl = 0, -1
        elif r['rule'] == 'shop_after_level':
            lvl = code2id.get(r['gate_code'], -1); typ = 2 if lvl >= 0 else 0
        else: typ, lvl = 6, -1                                             # 6 = all LSW1 chapters (our type)
        shop.append((r['char_id'], typ, lvl, r['lsw1_price'], r['name']))
    c += ["/* Dexter's counter (Diner, area 59): LSW1's buyable characters in LSW1 order, LSW1 prices, LSW1 ids. Same",
          '   record layout as the grid; type 0 = buy, 2 = buy after level <lvl> story, 6 = after every LSW1 chapter. */',
          'struct lsw1_grid_rec lsw1_shop_grid[LSW1_SHOP_COUNT + 1] __attribute__((aligned(16))) = {']
    for cid, typ, lvl, price, name in shop:
        c.append('  { .w = { (void *)0x%xu, (void *)%du, (void *)0u, GAME_seg0 + 0x%x } },  /* %d %s */'
                 % (((lvl & 0xff) << 24) | (typ << 16) | cid, price, CODE_NONE, cid, name))
    copies = [e for e in new if e['kind'] == 'copy']
    c += ['  { .w = { (void *)0xffffffffu, 0, 0, 0 } }', '};', '',
          '/* LSW1 story chapters (manifest, endings excluded): type 6 = all of them story-complete */',
          'const signed char lsw1_story_levels[LSW1_STORY_LEVELS + 1] = { %s-1 };' % ''.join('%d, ' % x for x in story_levels),
          '', '/* LSW2 id of a roster name -> its LSW1 own entry (story unlocks by name, notes/E1.md); -1 end */',
          'const short lsw1_copy_map[LSW1_COPIES + 1][2] = { %s{ -1, -1 } };'
          % ''.join('{ %d, %d }, ' % (e['lsw2_id'], e['id']) for e in copies)]
    open(os.path.join(gen, 'chars_lsw1_table.c'), 'w').write('\n'.join(c) + '\n')
    h = ['/* generated by work/lsw1_levels/tools/gen_chars.py - do not edit */', '#ifndef CHARS_LSW1_GEN_H',
         '#define CHARS_LSW1_GEN_H',
         '#define LSW1_CHARS_LSW2      %d   /* LSW2 entries */' % N2,
         '#define LSW1_CHARS_FIRST     %d   /* first LSW1 id (240 Dexter, 241 WA-7) */' % FIRST,
         '#define LSW1_CHARS_N         %d   /* LSW1 entries (LSW1-only + placeholder + copies) */' % len(new),
         '#define LSW1_CHARS_TOTAL     %d' % total,
         '#define LSW1_CHAR_UNUSED     %d   /* placeholder id (0xff = none in scripts) */' % RESERVED[0],
         '#define LSW1_COPIES          %d' % len(copies),
         '#define LSW1_GRID_LSW2       %d' % len(grid),
         '#define LSW1_GRID_COUNT      %d' % (len(grid) + len(extra)),
         '#define LSW1_SHOP_COUNT      %d' % len(shop),
         '#define LSW1_STORY_LEVELS    %d' % len(story_levels),
         '#define LSW1_WEAPON_ICON     0x%x   /* icon list entry of the first extras weapon model (gen_icons.py) */' % (ICON_N + 2 * len(mk_ship_icons.ICONS)),
         'struct lsw1_char_entry { void *w[18]; };   /* BOOT 0x245414 layout, 0x48 bytes */',
         'struct lsw1_grid_rec { void *w[4]; };      /* {s16 id,u8 type,s8 level}, price, code hash, char *code */',
         'extern struct lsw1_char_entry lsw1_chars_table[LSW1_CHARS_TOTAL];',
         'extern struct lsw1_grid_rec lsw1_grid[LSW1_GRID_COUNT + 1];',
         'extern float lsw1_grid_pos[LSW1_GRID_COUNT * 2];',
         'extern struct lsw1_grid_rec lsw1_shop_grid[LSW1_SHOP_COUNT + 1];',
         'extern const signed char lsw1_story_levels[LSW1_STORY_LEVELS + 1];',
         'extern const short lsw1_copy_map[LSW1_COPIES + 1][2];', '#endif']
    open(os.path.join(gen, 'chars_lsw1_gen.h'), 'w').write('\n'.join(h) + '\n')
    # values for tools/post_chars.py (count sites, grid cap, layout)
    json.dump(dict(total=total, grid_count=len(grid) + len(extra), list_count=nlist, cols=cols, scale=scale),
              open(os.path.join(gen, 'chars_lsw1_post.json'), 'w'), indent=1)
    print('gen_chars: %d entries (240 LSW2 + Dexter/WA-7 + %d LSW1: %d copies, placeholder %d), grid %d+%d '
          '(layout %d cols, scale %.4f), Dexter shop %d, story levels %d'
          % (total, len(new), len(copies), RESERVED[0], len(grid), len(extra), cols, scale, len(shop), len(story_levels)))
    print('gen_chars: LSW1 copies with LSW1 model installed: %d%s; with LSW2 model files (no LSW1 install yet): %d'
          % (len(copies_lsw1), '' if copies_lsw1 else '', len(copies_lsw2)))


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '--refresh']
    if len(a) != 2: sys.exit(__doc__)
    main(a[0], a[1], '--refresh' in sys.argv)

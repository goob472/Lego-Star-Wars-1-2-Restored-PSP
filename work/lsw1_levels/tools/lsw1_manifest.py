r"""LSW1 levels manifest (workstream A1): LSW1 PS2 ELF (+ LSW2 PSP BOOT.BIN for name collisions) -> build/manifest.json.

usage: python -I work/lsw1_levels/tools/lsw1_manifest.py [--elf LSW1_ELF] [--boot BOOT.BIN] [--map MAP_E.TXT]
                                                         [--text LSW2_english.txt] [--out manifest.json]
defaults (from the project root): LSW1-PSP/work/lsw1_SLUS_210.83.elf, work/inject/in/BOOT.BIN,
          LSW1-PSP/work/lsw1/levels/map/map_e/map_e.txt, work/lsw1_levels/build/manifest.json

Schema: work/lsw1_levels/SPEC.md ("Manifest"). Extra keys (documented in notes/A1.md): levels[].lsw1_index,
lsw1_name_text/lsw1_crawl_text (LSW1's own text ids, for the text installer), lsw1_type, dropped, chapter_list;
areas[].kind/src_dir/lsw1_index; top level: lsw1_order, new_game_unlocked, first_story_unlocks, text_ids.

LSW1 ELF tables (found by structure, not by the LSW1-PSP hard-coded vaddrs, which are 0x1ea0 off for this ELF):
  level table  stride 0x68 (22 records incl. 3 endings, bonus and the map):
               +0x00 u16* area list (0xffff end) +0x04 u16* character list (0x100 = playable/resident flag, 0xff end)
               +0x08 u16* resident list (same coding) +0x0c u8* story-unlock character list (0xff end)
               +0x10 char* path +0x20 char* door code ("e1_01") +0x2c u16 name text id
               +0x30 u16 crawl text id | u8 type << 16 (LSW1 type: 1 vehicle, 2 flying, 8 chase, 4 ending)
               +0x18/+0x1c u32 story / free play coin targets
  area table   stride 0xa8 (127 records): +0 char* path, +4 char* name
  char table   stride 0x60 (133 records): +4 char* folder, +8 char* name
  episode tab  stride 0x10 (3 records): +4 s8[] level indices, -1 end   (LSW1 0x367148 in this ELF)
LSW1 story flow (ELF code read here): new game unlocks episode 0's first level only (0x23a328..0x23a344);
results 0x2625b0..0x26260c unlock the next level of the episode list (chapter -> next chapter, chapter 6 -> the
episode ending, ending -> nothing) and, on a story completion (res+5 == 0), the first level of episodes II and III.
"""
import os, re, sys, json, struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
FIRST_LEVEL, FIRST_AREA = 32, 197
MAX_AREAS = 12                     # LSW2 per-level cap (runtime array 0x3890c0 x 12, slti 12 sites; tables.md 4.6)
NATIVE = {}                        # LSW1 chapters played on LSW2's own level (none any more)
# Maul, Dooku and Vader also exist in LSW2 (levels 29-31), but without minikits and with other studs, fights and looks. LSW1's
# own versions were added later: they come last, so every older level and area number (and saved game) stays valid.
LATE = ('episode_i\\chapter_07', 'episode_ii\\chapter_07', 'episode_iii\\chapter_07')
LSW2_AREA_TAB, LSW2_NAREA = 0x24c15c, 197   # BOOT .data, 0x80 records (+8 path*, +0xc name*)
TPL_PLATFORMS, TPL_TERLIST = 128, 256       # LSW2 area record +0x4a / +0x4c defaults (identical in every record)
TEXT_MAX = 1550                    # text loader 0x15873c accepts ids 1..1549 only (slti 1550 at 0x1587b0 etc.)
TEXT_FALLBACK = 1460               # first id of the fallback block when no LSW2 text file is given (UNVERIFIED)
BS = '\\'


# ---------------------------------------------------------------- LSW1 ELF
class Elf:
    def __init__(self, path):
        self.B = B = open(path, 'rb').read()
        if B[:4] != b'\x7fELF': sys.exit('not an ELF: ' + path)
        ph = struct.unpack_from('<I', B, 28)[0]; n = struct.unpack_from('<H', B, 44)[0]
        self.segs = []
        for i in range(n):
            t, off, va, _, fsz, _, _, _ = struct.unpack_from('<8I', B, ph + 32 * i)
            if t == 1: self.segs.append((off, va, fsz))

    def v2o(self, v):
        for o, va, sz in self.segs:
            if va <= v < va + sz: return v - va + o
        return None

    def o2v(self, o):
        for of, va, sz in self.segs:
            if of <= o < of + sz: return o - of + va
        return None

    def w(self, v, k=1):
        return struct.unpack_from('<%dI' % k, self.B, self.v2o(v))

    def cstr(self, v):
        o = self.v2o(v) if v else None
        if o is None: return None
        e = self.B.find(b'\0', o); t = self.B[o:e]
        return t.decode('latin-1') if 0 < len(t) < 80 and all(32 <= c < 127 for c in t) else None

    def find_ptr(self, s):
        """vaddrs of words that point at the NUL-terminated string s."""
        out = []
        for m in re.finditer(re.escape(b'\0' + s.encode() + b'\0'), self.B):
            v = self.o2v(m.start() + 1)
            if v is None: continue
            for p in re.finditer(re.escape(struct.pack('<I', v)), self.B):
                if p.start() % 4 == 0 and self.o2v(p.start()) is not None: out.append(self.o2v(p.start()))
        return out

    def run(self, v0, stride, ok):
        """longest run of records around v0 that satisfy ok(v)."""
        v = v0
        while ok(v - stride): v -= stride
        out = []
        while ok(v): out.append(v); v += stride
        return out

    def u16list(self, v, stop):
        if not v: return None
        o = self.v2o(v); r = []
        while len(r) < 64:
            x = struct.unpack_from('<H', self.B, o + 2 * len(r))[0]
            if x in stop: return r
            r.append(x)
        raise SystemExit('unterminated list at 0x%x' % v)

    def u8list(self, v):
        if not v: return []
        o = self.v2o(v); r = []
        while self.B[o + len(r)] != 0xff and len(r) < 64: r.append(self.B[o + len(r)])
        return r


def lsw1_tables(E):
    # level table: record whose +0x10 path is episode_i\chapter_01 and +0x20 code is e1_01
    lv0 = [v - 0x10 for v in E.find_ptr('episode_i\\chapter_01') if E.cstr(E.w(v + 0x10)[0]) == 'e1_01']
    if len(lv0) != 1: sys.exit('LSW1 level table not found (%d candidates)' % len(lv0))
    lvl = E.run(lv0[0], 0x68, lambda v: E.v2o(v) is not None and E.cstr(E.w(v + 0x10)[0]) is not None
                and E.w(v)[0] != 0)
    # area table: record whose name is Ep1_FailedNeg_Intro1 (first LSW1 area)
    a0 = [v - 4 for v in E.find_ptr('Ep1_FailedNeg_Intro1')
          if E.cstr(E.w(v - 4)[0]) and E.cstr(E.w(v - 4)[0]).lower().startswith('episode_i\\')]
    if len(a0) != 1: sys.exit('LSW1 area table not found (%d candidates)' % len(a0))
    are = E.run(a0[0], 0xa8, lambda v: E.v2o(v) is not None and E.cstr(E.w(v)[0]) is not None
                and E.cstr(E.w(v + 4)[0]) is not None)
    # character table: record whose name is TC14
    c0 = [v - 8 for v in E.find_ptr('TC14') if E.cstr(E.w(v - 4)[0])]
    if not c0: sys.exit('LSW1 character table not found')
    cht = E.run(c0[0], 0x60, lambda v: E.v2o(v) is not None and E.cstr(E.w(v + 4)[0]) is not None
                and E.cstr(E.w(v + 8)[0]) is not None)
    # episode table: s8 level lists 0..6 / 7..12 / 13..19 (stride 0x10, list at +4)
    m = [x.start() for x in re.finditer(re.escape(bytes([0, 1, 2, 3, 4, 5, 6, 0xff])), E.B)]
    eps = None
    for o in m:
        v = E.o2v(o) - 4
        if v and E.B[o + 0x10:o + 0x17] == bytes([7, 8, 9, 10, 11, 12, 0xff]):
            eps = [E.u8list(v + 4 + 0x10 * k) for k in range(3)]
    if eps is None: sys.exit('LSW1 episode table not found')
    # self-checks (pipeline.md 0.1: 22 levels, 127 areas, 133 characters)
    if (len(lvl), len(are), len(cht)) != (22, 127, 133):
        sys.exit('LSW1 table sizes %d/%d/%d, expected 22/127/133' % (len(lvl), len(are), len(cht)))
    print('LSW1 ELF: level table 0x%x x%d, area table 0x%x x%d, char table 0x%x x%d, episode lists %s'
          % (lvl[0], len(lvl), are[0], len(are), cht[0], len(cht), eps))
    return lvl, are, cht, eps


def kind(name):
    """As LSW1-PSP install_lsw1_levels.kind(): status record, cutscene-only area or play area."""
    n = name.lower()
    if n.endswith('_status'): return 'status'
    if re.search(r'intro|outro|midtro|arrival|ending', n): return 'cut'
    return 'play'


def area_flags(name):
    """LSW2 area record +4 (PORT_NOTES round 2 / install_lsw1_levels.patch_boot): 0x40 status (stud tally),
    0x2e cutscene, 0x0e play (also midtros)."""
    k = kind(name)
    if k == 'status': return 0x40
    if k == 'cut' and 'midtro' not in name.lower(): return 0x2e
    return 0x0e


def lsw2_type(lsw1_type, is_ending):
    """LSW2 level +0x2e. Story levels: install_lsw1_levels.patch_boot's rule 0x10 | (t&8) | (0x21 if t&2):
    LSW1 flying (2) -> 0x31 like LSW2's space battles, chase (8) -> 0x18, flying chase (0xb, Dogfight) -> 0x39;
    the plain vehicle bit (1, Podrace) stays on foot 0x10 (0x11 crashed Podrace in LSW1-PSP, PORT_NOTES).
    Endings: 0x10, NOT 0x02 (save_flow.md 3.2/3.3: the cutscene-end code 0x1a0c4c sends type&2 levels to the
    status/credits areas 0xc4/0xc3 and reaches LSW2's episode-ending logic; type&6 is also special-cased at boot
    0x114738 and 0x114338). As 0x10 an ending ends like a story level (0x118088 -> status -> 0x147288), which our
    return-to-Diner hook handles; is_ending marks it for A2 (no story credit, no status tally if wanted)."""
    if is_ending: return 0x10
    return 0x10 | (lsw1_type & 0x08) | (0x21 if lsw1_type & 0x02 else 0)


def lsw2_area_ids(boot):
    """LSW2 area name (lower case) -> first area id. Pointer words carry R_MIPS_32 relocations; a word relocated
    against segment 1 holds an offset from 0x25a878 (area 176's name "Map" is one), so the segment comes from the
    relocation, not from the value. File offset: seg0 vaddr + 0x74, seg1 offset + 0x25a8e8 (tables.md)."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import pspelf
    d = open(boot, 'rb').read(); info = pspelf.parse(d)
    seg = {r['off']: r['addr_seg'] for r in info['relocs'] if r['type'] == 2 and r['ofs_seg'] == 0}
    base = [p['off'] for p in info['ph'][:2]]
    out = {}
    for i in range(LSW2_NAREA):
        a = LSW2_AREA_TAB + 0x80 * i + 0xc
        w = struct.unpack_from('<I', d, a + base[0])[0]
        o = w + base[seg.get(a, 0)]
        out.setdefault(d[o:d.find(b'\0', o)].decode('latin-1').lower(), i)
    if out.get('bonus_a') != 174 or out.get('map') != 176: sys.exit('LSW2 area names not readable from ' + boot)
    return out


def doors(path):
    """map_e.txt door records: spline door_to_E<ep>_<nn> -> level= area name (lower case)."""
    t = open(path, 'rb').read().decode('latin-1')
    out = {}
    for m in re.finditer(r'door_start(.*?)door_end', t, re.S):
        s = re.search(r'spline="([^"]+)"', m.group(1)); l = re.search(r'level="([^"]+)"', m.group(1))
        if s and l and re.match(r'door_to_E\d_\d\d$', s.group(1), re.I): out[s.group(1)] = l.group(1).lower()
    return out


def text_ids(n, text_file):
    """Free text ids below TEXT_MAX from LSW2's english.txt. Returns (allocator, note): allocator(k) hands out k
    consecutive free ids (a level's name = 1, its crawl = 5), taking the highest free runs first. LSW2 has no free
    block of n consecutive ids below 1550, so the ids are spread over several gaps. Without a text file: the old
    fallback block (marked unverified)."""
    if text_file:
        used = set()
        for l in open(text_file, 'rb').read().decode('utf-8-sig', 'replace').split('\n'):
            m = re.match(r'\s*(\d+)', l)
            if m: used.add(int(m.group(1)))
        runs = []; s0 = None                                  # free runs [start, end) of ids 1..TEXT_MAX-1
        for i in range(1, TEXT_MAX + 1):
            if i < TEXT_MAX and i not in used:
                if s0 is None: s0 = i
            elif s0 is not None: runs.append([s0, i]); s0 = None
        runs.sort(key=lambda r: -r[0])                        # highest runs first, ascending inside a run
        given = []
        def alloc(k):
            for r in runs:
                if r[1] - r[0] >= k:
                    v = r[0]; r[0] += k; given.extend(range(v, v + k)); return v
            sys.exit('no %d consecutive free text ids below %d left (%d given so far)' % (k, TEXT_MAX, len(given)))
        alloc.given = given
        return alloc, 'free in %s (max used id %d), spread over gaps' % (os.path.basename(text_file), max(used))
    if TEXT_FALLBACK + n > TEXT_MAX: sys.exit('fallback text block too small')
    nxt = [TEXT_FALLBACK]; given = []
    def alloc(k):
        v = nxt[0]; nxt[0] += k; given.extend(range(v, v + k)); return v
    alloc.given = given
    return alloc, 'UNVERIFIED fallback block (run with --text <LSW2 stuff/text/english.txt>)'


def build(elf, boot, mapf, text_file):
    E = Elf(elf)
    lvl, are, cht, eps = lsw1_tables(E)
    A = [dict(index=i, path=E.cstr(E.w(v)[0]), name=E.cstr(E.w(v + 4)[0]), party=E.u8list(v + 0x2c)[:8])
         for i, v in enumerate(are)]          # +0x2c: the area's own party (LSW1 char indices, 0xff end)
    C = [E.cstr(E.w(v + 8)[0]) for v in cht]
    L = []
    for i, v in enumerate(lvl):
        w = E.w(v, 26)
        L.append(dict(index=i, path=E.cstr(w[4]), code=E.cstr(w[8]), areas=E.u16list(w[0], (0xffff,)) or [],
                      chars=E.u16list(w[1], (0xff,)) or [], res=E.u16list(w[2], (0xff,)),
                      unlocks=E.u8list(w[3]), name_text=w[11] & 0xffff, crawl=w[12] & 0xffff,
                      ltype=(w[12] >> 16) & 0xff, coins=(w[6], w[7])))
    L = [l for l in L if l['path'].lower() != 'map']          # LSW1 hub: Dexter's Diner = LSW2 area 59 (work/diner)
    l2ids = lsw2_area_ids(boot); l2names = set(l2ids)
    dmap = doors(mapf)

    # ---- level ids: chapters in LSW1 order, then the 3 endings, the bonus level and the LATE ones
    def is_end(l): return l['path'].lower().endswith('\\ending')
    def is_bonus(l): return l['path'].lower() == 'bonus'
    late = [l for l in L if l['path'].lower() in LATE]
    order = [l for l in L if not is_end(l) and not is_bonus(l) and l['path'].lower() not in NATIVE and l not in late] + \
            [l for l in L if is_end(l)] + [l for l in L if is_bonus(l)] + late
    lid = {l['index']: FIRST_LEVEL + k for k, l in enumerate(order)}
    for l in L:
        if l['path'].lower() in NATIVE: lid[l['index']] = NATIVE[l['path'].lower()]
    by1 = {l['index']: l for l in L}
    ntext = sum(6 for l in order if l['name_text'] != 0xffff)
    alloc, tnote = text_ids(ntext, text_file)

    # ---- areas
    areas = []; aid = {}; nid = FIRST_AREA; problems = []
    for l in order:
        if len(l['areas']) > MAX_AREAS:
            problems.append('%s has %d areas > %d' % (l['path'], len(l['areas']), MAX_AREAS))
        for ai in l['areas']:
            a = A[ai]; name = a['name']
            if name.lower() in l2names: name = 'L1' + name       # e.g. Bonus_A -> L1Bonus_A (LSW2 areas 174/175)
            ep_dir, ch_dir = level_dirs(l['path'])
            p = 'lsw1' + BS + ep_dir + (BS + ch_dir if ch_dir else '') + BS + name
            aid[ai] = nid
            areas.append(dict(id=nid, name=name, lsw1_name=a['name'].lower(), level=lid[l['index']], path=p,
                              files_dir='levels' + BS + p.lower(), flags=area_flags(a['name']),
                              terlist=TPL_TERLIST, platforms=TPL_PLATFORMS, kind=kind(a['name']),
                              src_dir='levels' + BS + a['path'].lower(), lsw1_index=ai,
                              lsw1_party=[C[c] for c in a['party'] if c < len(C)]))
            nid += 1
    if problems: sys.exit('area cap exceeded: ' + '; '.join(problems))
    lownames = [a['name'].lower() for a in areas]
    dup = {n for n in lownames if lownames.count(n) > 1}
    if dup: sys.exit('duplicate new area names: %s' % sorted(dup))

    # ---- doors: map_e door_to_E<ep>_<nn> -> the LSW1 level that lists the level= area
    area_level = {A[ai]['name'].lower(): l['index'] for l in L for ai in l['areas']}
    door_of = {}; native_doors = {}
    for dn, an in sorted(dmap.items()):
        li = area_level.get(an)
        if li is None: sys.exit('door %s -> %s: no LSW1 level lists that area' % (dn, an))
        if lid[li] < FIRST_LEVEL or li in door_of: native_doors[dn] = lid[li]   # second door of a chapter (E1_07 = Maul)
        door_of.setdefault(li, dn)                         # first door in name order (E1_06 before E1_07 for Maul)

    # ---- next level (LSW1 episode lists: chapter -> next, last chapter -> ending, ending -> none)
    nxt = {}
    for lst in eps:
        for k, li in enumerate(lst): nxt[li] = lid[lst[k + 1]] if k + 1 < len(lst) else -1

    def chars(l):
        """install_lsw1_levels.level_txt's classification (u16 = 0x100 flag | LSW1 char index)."""
        nm = lambda c: C[c & 0xff]
        res = set(l['res'] or []); drop = []
        if not l['res']:                    # vehicle levels have no resident list: flagged 1-2 = players
            fl = [c for c in l['chars'] if c & 0x100]
            res = set(fl[2:]); drop = []                # LSW1 loads every pod (the old 7-character cap is gone: faithful)
        res -= set(drop)
        party = [nm(c) for c in l['chars'] if c & 0x100 and c not in res and c not in drop]
        resid = [nm(c) for c in l['chars'] if c & 0x100 and c in res]
        cut = [nm(c) for c in l['chars'] if not c & 0x100]
        return party, resid, cut, [nm(c) for c in drop]

    levels = []
    for l in L:                                             # LSW1 order (info table order)
        i = lid[l['index']]; native = i < FIRST_LEVEL
        end = is_end(l); ep_dir, ch_dir = level_dirs(l['path'])
        party, resid, cut, drop = chars(l)
        # #163 players 1-2 are the first two of the level party. LSW1 spawns each area's own party (area record +0x2c)
        # and nothing else of the level list; e3_04 lists Saucer (LSW1 char 73) second, though no Kashyyyk area has it
        # (all four: Yoda, Chewbacca, Wookie), so player 2 was the Saucer and could be tagged to. Party members no area
        # of the level lists go after the ones that are listed; lsw1_area_party_drop (gen_lsw1_tables.py) then keeps
        # them out of every area, as LSW1 does.
        own = {C[c].lower() for ai in l['areas'] for c in A[ai]['party'] if c < len(C)}
        if own: party = [n for n in party if n.lower() in own] + [n for n in party if n.lower() not in own]
        ep = 4 if is_bonus(l) else len(re.match(r'episode_(i+)', l['path'].lower()).group(1))
        ch = 1 if is_bonus(l) else eps[ep - 1].index(l['index']) + 1      # endings: 7 (after 6 chapters)
        st = [a['id'] for a in areas if a['level'] == i and a['kind'] == 'status']
        if native:
            nl = [a for a in A if a['index'] in l['areas']]
            ids = [l2ids[a['name'].lower()] for a in nl]
            st = [l2ids[a['name'].lower()] for a in nl if kind(a['name']) == 'status']
        has_text = l['name_text'] != 0xffff and not native
        rec = dict(id=i, code=l['code'] or 'e%d_ending' % ep, ep=ep, chapter=ch,
                   dir='lsw1' + BS + ep_dir + (BS + ch_dir if ch_dir else ''),
                   file=(ch_dir or ep_dir), type=(0x40 if native else lsw2_type(l['ltype'], end)),
                   name_text=alloc(1) if has_text else -1, crawl_text=-1,
                   areas=ids if native else [aid[x] for x in l['areas']],
                   status_area=st[0] if st else -1, door=door_of.get(l['index']),
                   next_level=nxt.get(l['index'], -1), is_ending=end, native=native,
                   party=party, residents=resid, cutscene=cut, unlocks=[C[c] for c in l['unlocks']],
                   lsw1_index=l['index'], lsw1_path=l['path'], lsw1_type=l['ltype'],
                   lsw1_name_text=l['name_text'] if l['name_text'] != 0xffff else -1,
                   lsw1_crawl_text=l['crawl'] if l['crawl'] != 0xffff else -1,
                   story_coins=l['coins'][0], freeplay_coins=l['coins'][1], dropped=drop)
        if native:
            rec['dir'] = rec['file'] = {29: 'maul', 30: 'dooku', 31: 'vader'}[i]
        if has_text: rec['crawl_text'] = alloc(5)           # 5 crawl paragraphs (LSW2 level +0x1a)
        levels.append(rec)
    out = dict(
        comment='generated by work/lsw1_levels/tools/lsw1_manifest.py from the LSW1 ELF - do not edit',
        first_level=FIRST_LEVEL, num_levels=len(order), first_area=FIRST_AREA, num_areas=len(areas),
        levels=levels, areas=areas, native_doors=native_doors,
        lsw1_order=[lv['id'] for lv in levels],
        new_game_unlocked=[lid[eps[0][0]]],
        first_story_unlocks=[lid[eps[1][0]], lid[eps[2][0]]],
        text_ids=dict(first=min(alloc.given) if alloc.given else -1, count=len(alloc.given), ids=sorted(alloc.given), note=tnote),
    )
    check(out)
    return out


def level_dirs(p):
    """LSW1 level path -> (episode dir, chapter dir) lower case: episode_i\\chapter_01, episode_i\\ending, bonus."""
    parts = p.lower().split(BS)
    if parts[0] == 'bonus': return 'bonus', ''
    return parts[0], parts[1]


def check(m):
    L = [l for l in m['levels'] if not l['native']]
    ids = [l['id'] for l in L]
    assert sorted(ids) == list(range(FIRST_LEVEL, FIRST_LEVEL + len(L))), ids
    assert max(ids) < 128
    aids = [a['id'] for a in m['areas']]
    assert aids == list(range(FIRST_AREA, FIRST_AREA + len(aids)))
    for l in L:
        assert 0 < len(l['areas']) <= MAX_AREAS, l['code']
        assert all(m['areas'][a - FIRST_AREA]['level'] == l['id'] for a in l['areas'])
        if not l['is_ending']: assert l['status_area'] >= 0 and l['door'], l['code']
    assert sum(len(l['areas']) for l in L) == len(aids)
    assert len(m['levels']) == 21 and len(L) == 21 and len(aids) == 106 + 17, (len(m['levels']), len(L), len(aids))
    for d, i in m['native_doors'].items(): assert i in ids, d
    assert all(len(a['name']) < 64 and len(a['path']) < 128 for a in m['areas'])


def main():
    a = sys.argv[1:]

    def opt(k, d):
        return a[a.index(k) + 1] if k in a else d
    elf = opt('--elf', os.path.join(ROOT, 'LSW1-PSP/work/lsw1_SLUS_210.83.elf'))
    boot = opt('--boot', os.path.join(ROOT, 'work/inject/in/BOOT.BIN'))
    mapf = opt('--map', os.path.join(ROOT, 'LSW1-PSP/work/lsw1/levels/map/map_e/map_e.txt'))
    out = opt('--out', os.path.join(ROOT, 'work/lsw1_levels/build/manifest.json'))
    m = build(elf, boot, mapf, opt('--text', None))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(m, open(out, 'w'), indent=1)
    for l in m['levels']:
        print('  level %2d %-9s %-24s type 0x%02x areas %-11s status %4d next %3d door %-14s party %s'
              % (l['id'], l['code'], l['dir'], l['type'],
                 '%d-%d' % (l['areas'][0], l['areas'][-1]), l['status_area'], l['next_level'], l['door'],
                 ','.join(l['party'])))
    ren = [a['name'] for a in m['areas'] if a['name'].lower() != a['lsw1_name']]
    print('manifest: %d new levels (%d..%d), %d new areas (%d..%d), native doors %s, renamed %s, text ids %d.. (%s)'
          % (m['num_levels'], FIRST_LEVEL, FIRST_LEVEL + m['num_levels'] - 1, m['num_areas'], FIRST_AREA,
             FIRST_AREA + m['num_areas'] - 1, m['native_doors'], ren, m['text_ids']['first'], m['text_ids']['note']))
    print('->', out)


if __name__ == '__main__':
    main()

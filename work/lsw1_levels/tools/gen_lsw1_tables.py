r"""Build generator (workstream A1): moved + extended LSW2 area and level tables for the LSW1 levels.

usage (build_lsw1.sh runs it): python work/lsw1_levels/tools/gen_lsw1_tables.py <BOOT.BIN> <OUT>
inputs : work/lsw1_levels/build/manifest.json (tools/lsw1_manifest.py), optional build/area_caps.json
         {"<AreaName>": {"terlist": N, "platforms": N}} (data pipeline B)
outputs: <OUT>/gen/lsw1_tables.c, <OUT>/gen/lsw1_gen.h

What it emits (tables.md 4.2, gen_chars_ext.py style):
* lsw1_area_table  = LSW2 area table (BOOT .data 0x24c15c, 197 x 0x80) copied word for word, every word that
  carries an R_MIPS_32 relocation re-emitted as GAME_seg0/GAME_seg1 + offset (the injector relocates it again),
  then one new record per manifest area (template = LSW2 area 0's record: +0x2c..+0x7f engine defaults, hooks
  +0x10..+0x28 = 0 with no relocation, +0 = -1, +4 = flags, +8 path*, +0xc name*, +0x4a platforms, +0x4c terlist).
* lsw1_level_table = LSW2 level table (0x2523dc, 32 x 0x70) copied the same way, then one record per new level:
  +0 s16 area list* (blob, -1 end), +4 dir*, +8 file*, +0xc/+0x10/+0x14/+0x1c 0 (no LSW2 hub door), +0x18 name
  text, +0x1a crawl text, +0x20 0.0, +0x24 0 (no callback), +0x28 0 (story unlocks are handled by our own code,
  LSW1 block), +0x2c -1 (no minikit vehicle), +0x2e type. Runtime part PRE-FILLED exactly as the boot loop
  0x1143e8..0x114668 would for a type 0x10 level outside the episode table (that loop stays at 32):
  +0x30 story coins, +0x34 free play coins, +0x38 u16 600, +0x3a -1, +0x3b area count, +0x3c/+0x3d -1,
  +0x3e status area (area flag 0x40) or -1, +0x40 = &lsw1_save_levels[level-32] (A2's 12-byte records),
  +0x68 0, +0x6c -1.
* GAME_area_table / GAME_level_table (names used by work/diner/src/fr_mode.c, dropped from the game syms by
  src/syms_drop.txt) as aliases lsw1_area_table+8 / lsw1_level_table, defined by top-level asm in THIS
  translation unit (a separate .S cannot `.set` a symbol to an undefined one: lld reports it undefined).
* lsw1_levels[] info table (LSW1 order, native 29-31 rows included) and the lsw1_gen.h header (SPEC.md).
"""
import os, sys, json, struct

HERE = os.path.dirname(os.path.abspath(__file__))
L1 = os.path.abspath(os.path.join(HERE, '..'))
ROOT = os.path.abspath(os.path.join(L1, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pspelf

AT, NA, ASZ = 0x24c15c, 197, 0x80        # LSW2 area table (record start; path word at +8)
LT, NL, LSZ = 0x2523dc, 32, 0x70         # LSW2 level table (ends at 0x2531dc = GAME_start_spline_name)
HOOK_SLOTS = {5: 'start', 6: 'init', 7: 'frame', 8: 'f20', 9: 'f24', 10: 'hud'}   # word index -> name (record +4*k)
TPL_AREA = 0                             # template record for new areas (no hooks; +0x2c.. as every record)
R32 = 2


def cstr_c(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('"', '\\"')


def main(boot, out):
    mf = os.path.join(L1, 'build', 'manifest.json')
    if not os.path.exists(mf): sys.exit('gen_lsw1_tables: %s missing (run tools/lsw1_manifest.py)' % mf)
    M = json.load(open(mf))
    caps_f = os.path.join(L1, 'build', 'area_caps.json')
    caps = {k.lower(): v for k, v in json.load(open(caps_f)).items()} if os.path.exists(caps_f) else {}
    FL, FA = M['first_level'], M['first_area']
    new_levels = sorted([l for l in M['levels'] if not l['native']], key=lambda l: l['id'])
    areas = sorted(M['areas'], key=lambda a: a['id'])
    if [l['id'] for l in new_levels] != list(range(NL, NL + len(new_levels))) or FL != NL:
        sys.exit('manifest level ids are not %d.. contiguous' % NL)
    if [a['id'] for a in areas] != list(range(NA, NA + len(areas))) or FA != NA:
        sys.exit('manifest area ids are not %d.. contiguous' % NA)
    if NL + len(new_levels) > 128: sys.exit('level ids must stay < 128 (s8 at area +0x30)')

    d = open(boot, 'rb').read()
    info = pspelf.parse(d)
    off0 = info['ph'][0]['off']
    if off0 != 0x74 or info['ph'][1]['vaddr'] != 0x25a878: sys.exit('unexpected BOOT layout (not LSW2 ULUS10155?)')
    ptr = {}                                  # vaddr of a relocated word -> target segment
    for r in info['relocs']:
        if r['ofs_seg'] == 0 and (AT <= r['off'] < AT + NA * ASZ or LT <= r['off'] < LT + NL * LSZ):
            if r['type'] != R32: sys.exit('relocation type %d at 0x%x inside a table' % (r['type'], r['off']))
            if r['addr_seg'] not in (0, 1): sys.exit('table word at 0x%x points into segment %d' % (r['off'], r['addr_seg']))
            ptr[r['off']] = r['addr_seg']
    # sanity: level 0 = blockaderunner, record 32 = start-spline buffer (not a level), area 176's name = "Map"
    def word(v): return struct.unpack_from('<I', d, off0 + v)[0]
    if ptr.get(LT + 4) != 0 or ptr.get(AT + 176 * ASZ + 0xc) != 1:
        sys.exit('BOOT table relocations not as expected (tables.md 1/2)')

    S = {}                                    # string -> C name
    def sname(s):
        if s not in S: S[s] = 'lsw1_s%d' % len(S)
        return S[s]

    def copied(base, n, sz, tag):
        rows = []
        for i in range(n):
            ws = []
            for k in range(sz // 4):
                v = base + i * sz + 4 * k; w = word(v)
                ws.append('GAME_seg%d + 0x%x' % (ptr[v], w) if v in ptr else '(void *)0x%xu' % w)
            rows.append('  /* %s %3d */ %s,' % (tag, i, ', '.join(ws)))
        return rows

    # ---- new area records
    tpl = [word(AT + TPL_AREA * ASZ + 4 * k) for k in range(ASZ // 4)]
    if any((AT + TPL_AREA * ASZ + 4 * k) in ptr for k in range(4, 11)): sys.exit('template area has hooks')
    arows = []; weak = []
    for a in areas:
        w = list(tpl)
        w[0] = 0xffffffff                                   # +0 (boot 0x11467c clamps it to 1)
        w[1] = a['flags']                                   # +4 flags 0x40 / 0x2e / 0x0e
        for k in range(4, 11): w[k] = 0                     # +0x10..+0x28 per-area code hooks: see below
        c = caps.get(a['name'].lower(), {})
        plat, ter = int(c.get('platforms', a['platforms'])), int(c.get('terlist', a['terlist']))
        if not (0 < plat < 0x10000 and 0 < ter < 0x10000): sys.exit('bad capacities for ' + a['name'])
        w[18] = (w[18] & 0xffff) | (plat << 16)            # +0x4a u16 max terrain platforms
        w[19] = (w[19] & 0xffff0000) | ter                 # +0x4c u16 maxterlist
        ws = ['(void *)0x%xu' % x for x in w]
        ws[2] = sname(a['path']); ws[3] = sname(a['name'])  # +8 path*, +0xc name*
        # per-area code (LSW1's area callbacks ported to C, src/lsw1_area_*.c): weak references, 0 when not defined
        for k, slot in HOOK_SLOTS.items():
            nm = 'lsw1_a%d_%s' % (a['id'], slot); weak.append(nm); ws[k] = '(void *)%s' % nm
        arows.append('  /* area %3d %s */ %s,' % (a['id'], a['name'], ', '.join(ws)))

    # ---- new level records
    lists = []; lrows = []
    for l in new_levels:
        k = l['id'] - NL
        if not 0 < len(l['areas']) <= 12: sys.exit('level %d: %d areas' % (l['id'], len(l['areas'])))
        lists.append('static const short lsw1_list%d[] = { %s, -1 };   /* level %d %s */'
                     % (l['id'], ', '.join(str(x) for x in l['areas']), l['id'], l['code']))
        name_t = l['name_text'] if l['name_text'] >= 0 else 1    # boot changes -1 to 1 (0x114508)
        crawl_t = l['crawl_text'] & 0xffff
        sc = l.get('story_coins') or 10000; fc = l.get('freeplay_coins') or 20000
        st = l['status_area'] & 0xffff
        w = [None] * (LSZ // 4)
        w[0] = '(void *)lsw1_list%d' % l['id']
        w[1] = sname(l['dir']); w[2] = sname(l['file'])
        w[3] = w[4] = w[5] = '(void *)0x0u'                      # hub door / control / mini cam: none
        w[6] = '(void *)0x%xu' % ((name_t & 0xffff) | crawl_t << 16)
        w[7] = '(void *)0x0u'                                    # +0x1c hub lock prefix: none
        w[8] = w[9] = w[10] = '(void *)0x0u'                     # +0x20 float 0, +0x24 callback, +0x28 unlocks
        w[11] = '(void *)0x%xu' % (0xffff | (l['type'] & 0xff) << 16)   # +0x2c minikit veh -1, +0x2e type, +0x2f 0
        w[12] = '(void *)0x%xu' % sc                             # +0x30 story coins
        w[13] = '(void *)0x%xu' % fc                             # +0x34 free play coins
        w[14] = '(void *)0x%xu' % (600 | 0xff << 16 | len(l['areas']) << 24)   # +0x38 u16 600, +0x3a -1, +0x3b count
        w[15] = '(void *)0x%xu' % (0xff | 0xff << 8 | st << 16)  # +0x3c ep -1, +0x3d -1, +0x3e status area
        w[16] = '(void *)lsw1_save_levels[%d]' % k               # +0x40 per-level save record (A2)
        for j in range(17, 26): w[j] = '(void *)0x0u'            # +0x44..+0x67 hub/runtime handles
        w[26] = '(void *)0x0u'                                   # +0x68 parsed character list buffer
        w[27] = '(void *)0xffffu'                                # +0x6c s16 music -1, +0x6e 0
        lrows.append('  /* level %d %s */ %s,' % (l['id'], l['code'], ', '.join(w)))

    # ---- info table (LSW1 order incl. native rows)
    irows = []
    for l in M['levels']:
        irows.append('  { %d, %d, %d, %d, %d, %d, %d, %s },   /* %s %s */'
                     % (l['id'], l['ep'], l['chapter'], l['next_level'], int(l['is_ending']), int(l['native']),
                        l['status_area'], sname(l['door']) if l['door'] else '0', l['code'], l['dir']))

    na, nl = NA + len(areas), NL + len(new_levels)
    c = ['/* generated by work/lsw1_levels/tools/gen_lsw1_tables.py from BOOT.BIN + build/manifest.json - do not edit */',
         '#define LSW1_GEN_TABLES_C',
         '#include "lsw1_gen.h"',
         'extern char GAME_seg0[], GAME_seg1[];',
         '/* A2 (src/lsw1_save.c) defines the real per-level records; this weak default only links when it does not. */',
         '__attribute__((weak)) unsigned char lsw1_save_levels[32][12];', '']
    for s, n in S.items(): c.append('static char %s[] = %s;' % (n, cstr_c(s)))
    c.append('/* per-area code hooks (record +0x14 start, +0x18 init, +0x1c frame, +0x20, +0x24, +0x28 hud): weak */')
    for nm in weak: c.append('extern void %s(void) __attribute__((weak));' % nm)
    c.append('')
    c += lists
    c.append('')
    c.append('/* LSW2 area table 0x24c15c (197 x 0x80) + %d LSW1 areas; --move 0x24c15c:0x6280=lsw1_area_table */' % len(areas))
    c.append('void *lsw1_area_table[%d * 32] __attribute__((aligned(16))) = {' % na)
    c += copied(AT, NA, ASZ, 'area') + arows
    c.append('};')
    c.append('')
    c.append('/* LSW2 level table 0x2523dc (32 x 0x70) + %d LSW1 levels; --move 0x2523dc:0xe00=lsw1_level_table */' % len(new_levels))
    c.append('void *lsw1_level_table[%d * 28] __attribute__((aligned(16))) = {' % nl)
    c += copied(LT, NL, LSZ, 'level') + lrows
    c.append('};')
    c.append('')
    c.append('/* fr_mode.c and other blob code keep their names: GAME_area_table = path word of record 0 (record + 8). */')
    c.append('__asm__(".globl GAME_area_table\\n\\t.set GAME_area_table, lsw1_area_table + 8\\n\\t"')
    c.append('        ".globl GAME_level_table\\n\\t.set GAME_level_table, lsw1_level_table\\n");')
    c.append('')
    c.append('const lsw1_level_info lsw1_levels[] = {')
    c += irows
    c.append('};')
    c.append('const int lsw1_levels_count = %d;' % len(M['levels']))

    # #103 the area's own party (LSW1 area record +0x2c): LSW1 spawns those characters only; LSW2 spawns the level's
    # whole "player" list in every area (0x101220). Per area, the level party members (after players 1-2) LSW1 does
    # not spawn there, as PSP character ids: chars_lsw1.json's, else the index in LSW2's static table 0x245414
    # (240 x 0x48, +0xc name*). Read by lsw1_party_list_hook (lsw1_flow.c).
    cid = {}
    for k in range(240):
        e = 0x245414 + k * 0x48; nm_ = struct.unpack_from('<I', d, off0 + e + 0xc)[0]
        z = d.index(b'\0', off0 + nm_); cid.setdefault(d[off0 + nm_:z].decode('latin-1').lower(), k)   # the id is the index (+0 = text id)
    cj = os.path.join(L1, 'build', 'chars_lsw1.json')
    if os.path.exists(cj):
        for x in json.load(open(cj))['chars']: cid[x['name'].lower()] = x['id']
    lv_by = {l['id']: l for l in M['levels']}
    drop_rows = []; add_rows = []
    for a in areas:
        if a.get('kind') != 'play' or 'lsw1_party' not in a: continue
        l = lv_by.get(a['level'])
        if not l: continue
        own = {n.lower() for n in a['lsw1_party']}
        lp = {n.lower() for n in l.get('party', [])}
        drop = [n for n in l.get('party', [])[2:] if n.lower() not in own]
        add = [n for n in a['lsw1_party'] if n.lower() not in lp]   # #126: the area's own party members the level lacks
        for nm_, lst, rows in (('drop', drop, drop_rows), ('add', add, add_rows)):
            if not lst: continue
            ids = []
            for n in lst:
                if n.lower() not in cid: sys.exit('gen_lsw1_tables: party member %s of %s has no character id' % (n, a['name']))
                ids.append(cid[n.lower()])
            rows.append('  %d, %d, %s,   /* %s: %s */' % (a['id'], len(ids), ', '.join(map(str, ids)), a['name'], ', '.join(lst)))
    c.append('')
    c.append('/* #103 per area: {area id, n, n PSP character ids} the level party has but LSW1 does not spawn there; -1 end */')
    c.append('const short lsw1_area_party_drop[] = {')
    c += drop_rows
    c.append('  -1')
    c.append('};')
    c.append('/* #126 per area: {area id, n, n PSP character ids} of the area\'s own LSW1 party the level party lacks (LSW1 makes')
    c.append('   them party members: Jedi_B\'s prisoners, Kashyyyk\'s Wookie, the bonus levels\' C3PO); -1 end */')
    c.append('const short lsw1_area_party_add[] = {')
    c += add_rows
    c.append('  -1')
    c.append('};')

    h = ['/* generated by work/lsw1_levels/tools/gen_lsw1_tables.py - do not edit */',
         '#ifndef LSW1_GEN_H', '#define LSW1_GEN_H',
         '#define LSW1_FIRST_LEVEL %d' % NL, '#define LSW1_NUM_LEVELS %d' % len(new_levels),
         '#define LSW1_FIRST_AREA %d' % NA, '#define LSW1_NUM_AREAS %d' % len(areas),
         '#define LSW1_LEVEL_TOTAL %d   /* records in lsw1_level_table */' % nl,
         '#define LSW1_AREA_TOTAL %d    /* records in lsw1_area_table */' % na,
         '#define LSW1_TEXT_FIRST %d   /* text ids used by the new level records: %d.. (%d ids) */'
         % (M['text_ids']['first'], M['text_ids']['first'], M['text_ids']['count']),
         'typedef struct { signed char level; signed char ep; signed char chapter; signed char next_level;',
         '                 unsigned char is_ending; unsigned char native; short status_area; const char *door; } lsw1_level_info;',
         'extern const lsw1_level_info lsw1_levels[];   /* LSW1 chapters incl. native 29-31 rows, in LSW1 order */',
         'extern const int lsw1_levels_count;',
         'extern const short lsw1_area_party_drop[];   /* {area, n, ids...}..., -1: party members LSW1 does not spawn there (#103) */',
         'extern const short lsw1_area_party_add[];    /* {area, n, ids...}..., -1: area party members the level lacks (#126) */',
         'extern unsigned char lsw1_save_levels[][12];  /* A2: 12-byte LSW2-format record per level >= 32 */',
         '#ifndef LSW1_GEN_TABLES_C',
         'extern unsigned char lsw1_area_table[];   /* LSW1_AREA_TOTAL x 0x80 (record start; path word at +8) */',
         'extern unsigned char lsw1_level_table[];  /* LSW1_LEVEL_TOTAL x 0x70 */',
         '#define LSW1_AREA_REC(i)  (lsw1_area_table + (i) * 0x80)',
         '#define LSW1_LEVEL_REC(i) (lsw1_level_table + (i) * 0x70)',
         '#endif',
         '#endif', '']
    os.makedirs(os.path.join(out, 'gen'), exist_ok=True)
    open(os.path.join(out, 'gen', 'lsw1_tables.c'), 'w').write('\n'.join(c) + '\n')
    open(os.path.join(out, 'gen', 'lsw1_gen.h'), 'w').write('\n'.join(h))
    print('gen_lsw1_tables: areas %d+%d, levels %d+%d, %d relocated words copied, %d strings, caps overrides %d -> %s/gen'
          % (NA, len(areas), NL, len(new_levels), len(ptr), len(S),
             sum(1 for a in areas if a['name'].lower() in caps), out))


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*sys.argv[1:])

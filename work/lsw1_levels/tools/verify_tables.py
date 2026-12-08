r"""Offline verifier (workstream A1) for the moved/extended area and level tables in a built EBOOT/BOOT.

usage: python -I work/lsw1_levels/tools/verify_tables.py [IN_BOOT] [OUT_EBOOT]
       defaults: work/inject/in/BOOT.BIN  work/inject/out_lsw1/EBOOT.BIN   (blob_symbols.txt next to OUT_EBOOT)

Checks (exit 1 on any failure):
 1. references: every relocated HI16/LO16 pair and R_MIPS_32 of the ORIGINAL that targets the old area table
    [0x24c15c, 0x2523dc) or level table [0x2523dc, 0x2531dc) is found (expected 52 / 88 LO16 sites, tables.md 3.1),
    and in the output the same instructions target lsw1_area_table / lsw1_level_table + the same offset
    (relocated against segment 2). No relocated reference of the output (code or data, any segment) still targets
    the old ranges.
 2. copies: the first 197 area / 32 level records of the blob tables equal the originals after relocation: a word
    with an R_MIPS_32 in the original has one in the copy with the same target segment and value; every other
    word is byte-identical and carries no relocation.
 3. new records: area +8/+0xc strings = manifest path/name, flags, hooks 0 without relocation unless a ported
    lsw1_a<id>_<slot> exists (then a seg2-relocated pointer to it), caps;
    level +0 list = manifest areas (-1 end), +4/+8 strings, type, +0x3b count, +0x3e status area, +0x40 points
    into the blob (12-byte save record, distinct per level), runtime part as pre-filled.
 4. count sites (post_counts.py) carry the new totals; kept sites (0x12fde4, 0x15bd00, 0x114664) are unchanged.
 5. aliases: GAME_area_table = lsw1_area_table + 8, GAME_level_table = lsw1_level_table (blob_symbols.txt).
"""
import os, sys, json, struct

HERE = os.path.dirname(os.path.abspath(__file__))
L1 = os.path.abspath(os.path.join(HERE, '..'))
ROOT = os.path.abspath(os.path.join(L1, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pspelf

AT, AEND = 0x24c15c, 0x2523dc
LT, LEND = 0x2523dc, 0x2531dc
R32, HI16, LO16 = 2, 5, 6
FAIL = []


def bad(msg):
    FAIL.append(msg)
    if len(FAIL) <= 40: print('FAIL:', msg)


def s16(x): return x - 0x10000 if x & 0x8000 else x


class Img:
    def __init__(self, path):
        self.d = open(path, 'rb').read(); self.info = pspelf.parse(self.d)
        self.ph = self.info['ph']
        self.R = [r for r in self.info['relocs']]
        self.r32 = {}                                   # (ofs_seg, off) -> addr_seg
        for r in self.R:
            if r['type'] == R32: self.r32[(r['ofs_seg'], r['off'])] = r['addr_seg']

    def u32(self, seg, off): return struct.unpack_from('<I', self.d, self.ph[seg]['off'] + off)[0]

    def va(self, seg, off): return self.ph[seg]['vaddr'] + off

    def cstr(self, seg, off):
        o = self.ph[seg]['off'] + off
        return self.d[o:self.d.index(b'\0', o)].decode('latin-1')

    def pairs(self):
        """LO16 relocation -> (lui seg/off, target vaddr). The lui is the nearest preceding `lui` of the LO16's base
        register with a HI16 relocation entry (same pairing rule as inject.py for straight-line code; table order
        HI16 as fallback)."""
        hi_at = {(r['ofs_seg'], r['off']): r for r in self.R if r['type'] == HI16}
        prev = {}; last = None
        for r in self.R:
            if r['type'] == HI16: last = r
            elif r['type'] == LO16: prev[r['entoff']] = last
        out = []
        for r in self.R:
            if r['type'] != LO16 or r['ofs_seg'] != 0: continue
            w = self.u32(0, r['off']); rs = (w >> 21) & 31; h = None
            for back in range(1, 400):
                o = r['off'] - 4 * back
                if o < 0: break
                x = self.u32(0, o)
                if (x >> 26) == 0xf and ((x >> 16) & 31) == rs:
                    h = hi_at.get((0, o)); break
            if h is None:
                t = prev.get(r['entoff'])
                if t is not None and ((self.u32(0, t['off']) >> 16) & 31) == rs: h = t
            if h is None or h['addr_seg'] != r['addr_seg']: continue
            hv = self.u32(0, h['off']) & 0xffff
            out.append((r, h, self.va(r['addr_seg'], 0) + (hv << 16) + s16(w & 0xffff)))
        return out


def main():
    a = sys.argv[1:]
    inp = a[0] if a else os.path.join(ROOT, 'work/inject/in/BOOT.BIN')
    outp = a[1] if len(a) > 1 else os.path.join(ROOT, 'work/inject/out_lsw1/EBOOT.BIN')
    M = json.load(open(os.path.join(L1, 'build', 'manifest.json')))
    caps_f = os.path.join(L1, 'build', 'area_caps.json')
    caps = {k.lower(): v for k, v in json.load(open(caps_f)).items()} if os.path.exists(caps_f) else {}
    syms = {}
    for l in open(os.path.join(os.path.dirname(outp), 'blob_symbols.txt')):
        p = l.split()
        if len(p) >= 2: syms[p[1]] = int(p[0], 16)
    I, O = Img(inp), Img(outp)
    s2v = O.ph[2]['vaddr']
    NA, NL = M['first_area'] + M['num_areas'], M['first_level'] + M['num_levels']
    ta, tl = syms['lsw1_area_table'], syms['lsw1_level_table']

    # ---- 5. aliases
    if syms.get('GAME_area_table') != ta + 8: bad('GAME_area_table alias is not lsw1_area_table+8')
    if syms.get('GAME_level_table') != tl: bad('GAME_level_table alias is not lsw1_level_table')

    # ---- 1. references
    pin = I.pairs(); pout = {r['entoff']: (r, h, t) for r, h, t in O.pairs()}
    old = {'area': [], 'level': []}
    for r, h, t in pin:
        k = 'area' if AT <= t < AEND else 'level' if LT <= t < LEND else None
        if k: old[k].append((r, h, t))
    print('original: %d LO16 references into the area table, %d into the level table'
          % (len(old['area']), len(old['level'])))
    if (len(old['area']), len(old['level'])) != (52, 88): bad('expected 52 / 88 table references (tables.md 3.1)')
    for k, base, nbase in (('area', AT, ta), ('level', LT, tl)):
        for r, h, t in old[k]:
            q = pout.get(r['entoff'])
            if q is None: bad('%s ref LO16 0x%x: no pair in output' % (k, r['off'])); continue
            ro, ho, to = q
            if ro['addr_seg'] != 2 or ho['addr_seg'] != 2 or ho['off'] != h['off']:
                bad('%s ref LO16 0x%x: not relocated against the blob' % (k, r['off']))
            if to != nbase + (t - base):
                bad('%s ref LO16 0x%x: target 0x%x, expected 0x%x' % (k, r['off'], to, nbase + (t - base)))
    for r, h, t in pout.values():
        if AT <= t < LEND: bad('output LO16 0x%x (seg%d) still targets the old tables (0x%x)' % (r['off'], r['addr_seg'], t))
    n32 = 0
    for r in O.R:
        if r['type'] == R32 and r['addr_seg'] == 0:
            v = O.u32(r['ofs_seg'], r['off'])
            if AT <= v < LEND and not (r['ofs_seg'] == 0 and AT <= r['off'] < LEND):
                bad('R_MIPS_32 at seg%d+0x%x targets the old tables (0x%x)' % (r['ofs_seg'], r['off'], v)); n32 += 1
    for r in I.R:              # tables.md: no R_MIPS_32 of the original points into the tables either
        if r['type'] == R32 and r['addr_seg'] == 0 and AT <= I.u32(r['ofs_seg'], r['off']) < LEND \
                and not (r['ofs_seg'] == 0 and AT <= r['off'] < LEND):
            bad('original R_MIPS_32 at 0x%x points into a table (not handled)' % r['off'])

    # ---- 2. copies
    ncopy = 0
    for base, n, sz, nb in ((AT, 197, 0x80, ta), (LT, 32, 0x70, tl)):
        for k in range(n * sz // 4):
            iv = I.u32(0, base + 4 * k); ir = I.r32.get((0, base + 4 * k))
            ov = O.u32(2, nb - s2v + 4 * k); orr = O.r32.get((2, nb - s2v + 4 * k))
            if iv != ov or ir != orr:
                bad('copy word 0x%x: in %08x/%s, out %08x/%s' % (base + 4 * k, iv, ir, ov, orr))
            ncopy += ir is not None
    print('copies: 197 area + 32 level records compared, %d relocated words kept' % ncopy)

    # ---- 3. new records
    def ptr(off):                               # blob pointer word -> blob offset (must be seg2-relocated)
        if O.r32.get((2, off)) != 2: return None
        return O.u32(2, off)
    for x in M['areas']:
        o = ta - s2v + x['id'] * 0x80
        w = [O.u32(2, o + 4 * k) for k in range(32)]
        p, n = ptr(o + 8), ptr(o + 0xc)
        if p is None or O.cstr(2, p) != x['path']: bad('area %d path' % x['id'])
        if n is None or O.cstr(2, n) != x['name']: bad('area %d name' % x['id'])
        if w[0] != 0xffffffff or w[1] != x['flags']: bad('area %d +0/+4' % x['id'])
        if w[4] or (2, o + 0x10) in O.r32: bad('area %d +0x10 hook' % x['id'])
        for k, slot in ((5, 'start'), (6, 'init'), (7, 'frame'), (8, 'f20'), (9, 'f24'), (10, 'hud')):
            want = syms.get('lsw1_a%d_%s' % (x['id'], slot))      # ported LSW1 area code (src/lsw1_area_*.c)
            if want is None:
                if w[k] or (2, o + 4 * k) in O.r32: bad('area %d hook +0x%x set without a port' % (x['id'], 4 * k))
            elif O.r32.get((2, o + 4 * k)) != 2 or w[k] + s2v != want and w[k] != want:
                bad('area %d hook +0x%x != %s' % (x['id'], 4 * k, 'lsw1_a%d_%s' % (x['id'], slot)))
        c = caps.get(x['name'].lower(), {})
        if w[18] >> 16 != int(c.get('platforms', x['platforms'])) or w[19] & 0xffff != int(c.get('terlist', x['terlist'])):
            bad('area %d capacities' % x['id'])
        tpl = [I.u32(0, AT + 4 * k) for k in range(32)]
        if [w[k] for k in range(11, 32) if k not in (18, 19)] != [tpl[k] for k in range(11, 32) if k not in (18, 19)]:
            bad('area %d engine words differ from the template' % x['id'])
    saves = set()
    for l in M['levels']:
        if l['native']: continue
        o = tl - s2v + l['id'] * 0x70
        w = [O.u32(2, o + 4 * k) for k in range(28)]
        lp = ptr(o)
        lst = [] if lp is None else [s16(struct.unpack_from('<H', O.d, O.ph[2]['off'] + lp + 2 * j)[0]) for j in range(len(l['areas']) + 1)]
        if lst != l['areas'] + [-1]: bad('level %d area list %s' % (l['id'], lst))
        if ptr(o + 4) is None or O.cstr(2, ptr(o + 4)) != l['dir']: bad('level %d dir' % l['id'])
        if ptr(o + 8) is None or O.cstr(2, ptr(o + 8)) != l['file']: bad('level %d file' % l['id'])
        if (w[11] >> 16) & 0xff != l['type'] or w[11] & 0xffff != 0xffff: bad('level %d type/minikit' % l['id'])
        if (w[14] >> 24) != len(l['areas']) or w[14] & 0xffff != 600: bad('level %d +0x38/+0x3b' % l['id'])
        if s16(w[15] >> 16) != l['status_area'] or w[15] & 0xffff != 0xffff: bad('level %d +0x3c..+0x3e' % l['id'])
        if any(w[k] for k in (3, 4, 5, 7, 8, 9, 10)) or any((2, o + 4 * k) in O.r32 for k in (3, 4, 5, 7, 8, 9, 10)):
            bad('level %d hub/callback/unlock words not zero' % l['id'])
        if w[26] != 0 or w[27] != 0xffff: bad('level %d +0x68/+0x6c' % l['id'])
        sp = ptr(o + 0x40)
        if sp is None or not (0 <= sp < O.ph[2]['memsz']) or ta - s2v <= sp < tl - s2v + NL * 0x70: bad('level %d +0x40' % l['id'])
        saves.add(sp)
        nt = l['name_text'] if l['name_text'] >= 0 else 1
        if w[6] != (nt & 0xffff) | (l['crawl_text'] & 0xffff) << 16: bad('level %d text ids' % l['id'])
    if len(saves) != M['num_levels'] or max(saves) - min(saves) != 12 * (M['num_levels'] - 1):
        bad('save record pointers are not 12 bytes apart: %s' % sorted(saves))
    print('new records: %d areas, %d levels checked' % (M['num_areas'], M['num_levels']))

    # ---- 4. counts
    sites = {0x11478c: NA, 0x1173f4: NA, 0x198a38: NA, 0x19f3a0: NA, 0x1b7c70: NA, 0x127998: NA,
             0x1146b0: NL, 0x19d188: NL, 0x198bd0: NL, 0x12fde4: 197, 0x15bd00: 196, 0x114664: 32}
    for s, v in sites.items():
        wi, wo = I.u32(0, s), O.u32(0, s)
        if wo != (wi & 0xffff0000) | v or (wi >> 26) != 0x0a: bad('count site 0x%x: %08x -> %08x (want imm %d)' % (s, wi, wo, v))
    print('count sites: area -> %d, level -> %d' % (NA, NL))

    if FAIL: print('VERIFY FAILED: %d problem(s)' % len(FAIL)); sys.exit(1)
    print('VERIFY OK: %s' % outp)


if __name__ == '__main__':
    main()

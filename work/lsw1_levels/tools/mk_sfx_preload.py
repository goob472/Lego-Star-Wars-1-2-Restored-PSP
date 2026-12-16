#!/usr/bin/env python3
"""LSW1's per-area sound preload list (ELF 0x26d4d8) -> l1_sfx_preload_tab.h for l1_sfx_preload.c.  Read-only inputs:
work/dump_lsw1/0026d4d8.c (Ghidra), the LSW1 ELF (string addresses), work/lsw1_levels/build/manifest.json (LSW1 area
index -> PSP area id, LSW1 level index -> PSP level id).

    python work/lsw1_levels/tools/mk_sfx_preload.py [--print]

LSW1 0x26d4d8(area):  list = the area's own sample ids (area+0x1944, count +0x1d38: the level files' names);
  if !(area record flags & 0x4000):   level (area+0x19c) 8 and area 0x42 / level 3 / level 10 / level 16 lists,
                                      then switch (area id +0x198) lists
  else (status screens):              the status list, + one more for area 0x7a
  then per loaded character type (0x26d200), then 0x1db810(list, mark) ; sfxremove mask.
"""
import os, re, sys, json, struct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
DEC = os.path.join(ROOT, 'work', 'dump_lsw1', '0026d4d8.c')
ELF = os.path.join(ROOT, 'work', 'lsw1_SLUS_210.83.elf')
if not os.path.exists(ELF): ELF = os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1_SLUS_210.83.elf')
MAN = os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')
OUT = os.path.join(HERE, '..', 'src', 'l1_sfx_preload_tab.h')
# LSW1 areas that are not in the manifest but have a place in the port: LSW1's hub map_e (area 0x7b) is Dexter's Diner,
# LSW2's area 59 (fr_mode.c / lsw1_flow.c). Its list holds the shop's sounds and WA-7's (#87: the shop's purchase
# sound was silent, as no list asked for it while the Diner loaded).
PORT_AREAS = {0x7b: dict(id=59, name='DexterDiner')}


def elf_strings():
    d = open(ELF, 'rb').read()
    phoff = struct.unpack_from('<I', d, 0x1c)[0]; phnum = struct.unpack_from('<H', d, 0x2c)[0]
    segs = []
    for i in range(phnum):
        t, off, va, pa, fs, ms = struct.unpack_from('<6I', d, phoff + i * 32)
        if t == 1: segs.append((va, off, fs))

    def cstr(a):
        for va, off, fs in segs:
            if va <= a < va + fs:
                p = off + a - va; return d[p:d.index(b'\0', p)].decode('latin-1')
        raise ValueError(hex(a))
    return cstr


def parse():
    """-> dict(level={lsw1 level: [names]}, area={lsw1 area: [names]}, status=[names], status_area={area: [names]})"""
    cstr = elf_strings()
    L = [l.strip() for l in open(DEC)]
    rx = re.compile(r'(?:FUN_001d8e90\(|uVar3 = )0x(3c[0-9a-f]{4})\b')

    def find(pat, start=0):
        for i in range(start, len(L)):
            if re.search(pat, L[i]): return i
        raise ValueError('anchor not found: ' + pat)

    def names(a, b):
        out = []
        for l in L[a:b]:
            m = rx.search(l)
            if m:
                n = cstr(int(m.group(1), 16))
                if n not in out: out.append(n)
        return out

    r = dict(level={}, area={}, status=[], status_area={})
    a42 = find(r'\+ 0x198\) == 0x42\)'); g1 = find(r'goto LAB_0026da4c;', a42)
    r['area'][0x42] = names(a42, g1)                                   # level 8 and area 0x42
    n3 = find(r'if \(iVar5 != 3\)', g1); s3 = find(r'goto LAB_0026da80;', n3) + 1
    e10 = find(r'else if \(iVar5 == 10\)', s3)
    r['level'][3] = names(s3, e10)
    n16 = find(r'if \(iVar5 != 0x10\)', e10)
    r['level'][10] = names(e10, n16)
    s16 = find(r'goto LAB_0026da80;', n16) + 1; lab = find(r'^LAB_0026da4c:', s16)
    r['level'][16] = names(s16, lab)
    sw = find(r'^switch\(uVar1\)', lab); st = find(r'^else \{', sw)
    cases = []; i = sw + 1
    while i < st:
        m = re.match(r'case (\w+):', L[i])
        if m:
            cases.append(int(m.group(1), 0)); j = i + 1
            while j < st and not re.match(r'(case \w+:|default:)', L[j]) and L[j] != 'break;': j += 1
            if j < st and re.match(r'case \w+:', L[j]) and not names(i, j): i = j; continue      # shared label
            ns = names(i, j)
            for c in cases: r['area'].setdefault(c, []).extend(n for n in ns if n not in r['area'].get(c, []))
            cases = []; i = j
        else: i += 1
    v = find(r'if \(iVar5 != 0x7a\)', st)
    r['status'] = names(st, v)
    r['status_area'][0x7a] = names(v, find(r'^switchD_0026daa0_caseD_5:', v))
    return r


def main():
    r = parse()
    man = json.load(open(MAN))
    a_by = {a['lsw1_index']: a for a in man['areas']}
    lv = {l['lsw1_index']: l['id'] for l in man['levels']}
    per = {}       # PSP area id -> (name, [sample names])

    def add(a, ns):
        e = per.setdefault(a['id'], (a['name'], []))
        for n in ns:
            if n not in e[1]: e[1].append(n)
    unmapped = []
    for a in man['areas']:
        if a['kind'] == 'status':
            add(a, r['status']); add(a, r['status_area'].get(a['lsw1_index'], []))
            continue
        for k, ns in r['level'].items():
            if lv.get(k) == a['level']: add(a, ns)
        add(a, r['area'].get(a['lsw1_index'], []))
    for k, a in PORT_AREAS.items(): add(a, r['area'].get(k, []))
    for k in sorted(r['area']):
        if k in PORT_AREAS: continue
        if k not in a_by: unmapped.append((k, r['area'][k]))
        elif a_by[k]['kind'] == 'status': unmapped.append((k, r['area'][k]))
    if '--print' in sys.argv:
        for k in sorted(per):
            if per[k][1]: print(k, per[k][0], ' '.join(per[k][1]))
        for k, ns in unmapped: print('UNMAPPED LSW1 area 0x%x (%d): %s' % (k, k, ' '.join(ns)))
        return
    names = []
    for k in sorted(per):
        for n in per[k][1]:
            if n not in names: names.append(n)
    o = ['/* GENERATED by mk_sfx_preload.py from LSW1 0x26d4d8 + manifest.json. Do not edit. */',
         'static const char *const l1sp_name[] = {']
    for i in range(0, len(names), 6): o.append('    ' + ' '.join('"%s",' % n for n in names[i:i + 6]))
    o += ['};', '#define L1SP_NAMES %d' % len(names),
          '/* { PSP area id, index into l1sp_name } ; sorted by area id */',
          'static const struct { u16 area; u16 name; } l1sp_tab[] = {']
    n = 0
    for k in sorted(per):
        if not per[k][1]: continue
        o.append('    /* %d %s */ ' % (k, per[k][0]) + ' '.join('{%d,%d},' % (k, names.index(x)) for x in per[k][1])); n += len(per[k][1])
    o += ['};', '#define L1SP_ROWS %d' % n]
    for k, ns in unmapped:
        o.append('/* not in the manifest (LSW2-native level, hub or unused): LSW1 area 0x%x (%d): %s */' % (k, k, ' '.join(ns)))
    open(OUT, 'w', newline='\n').write('\n'.join(o) + '\n')
    print('wrote %s: %d names, %d rows, %d areas; %d LSW1 areas unmapped' % (OUT, len(names), n, sum(1 for k in per if per[k][1]), len(unmapped)))


if __name__ == '__main__':
    main()

#!/usr/bin/env python
"""pspelf.py - parse and print a PSP ELF/PRX (BOOT.BIN style, unencrypted).

Usage: python pspelf.py BOOT.BIN [--relocs] [--caves N]

Importable: parse(data) -> dict with ehdr, phdrs, shdrs, modinfo, relocs.
"""
import struct, sys

ET = {2: 'EXEC', 0xFFA0: 'PRX (ET_SCE_PRX, relocatable)', 0xFFA1: 'ET_SCE_PRX2'}
RT = {0: 'R_MIPS_NONE', 1: 'R_MIPS_16', 2: 'R_MIPS_32', 3: 'R_MIPS_REL32', 4: 'R_MIPS_26',
      5: 'R_MIPS_HI16', 6: 'R_MIPS_LO16', 7: 'R_MIPS_GPREL16'}
PT_LOAD = 1
PT_SCE_RELA = 0x700000A0
PT_SCE_RELA2 = 0x700000A1
SHT_SCE_REL = 0x700000A0


def parse(d):
    if d[:4] != b'\x7fELF':
        raise ValueError('not ELF')
    (e_type, e_machine, e_version, e_entry, e_phoff, e_shoff, e_flags, e_ehsize,
     e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from('<HHIIIIIHHHHHH', d, 16)
    eh = dict(type=e_type, machine=e_machine, entry=e_entry, phoff=e_phoff, shoff=e_shoff,
              flags=e_flags, phentsize=e_phentsize, phnum=e_phnum, shentsize=e_shentsize,
              shnum=e_shnum, shstrndx=e_shstrndx)
    ph = []
    for i in range(e_phnum):
        t, off, va, pa, fs, ms, fl, al = struct.unpack_from('<IIIIIIII', d, e_phoff + i * e_phentsize)
        ph.append(dict(idx=i, type=t, off=off, vaddr=va, paddr=pa, filesz=fs, memsz=ms, flags=fl, align=al))
    sh = []
    for i in range(e_shnum):
        n, t, fl, ad, off, sz, lk, inf, al, es = struct.unpack_from('<IIIIIIIIII', d, e_shoff + i * e_shentsize)
        sh.append(dict(idx=i, name_off=n, type=t, flags=fl, addr=ad, off=off, size=sz, link=lk, info=inf,
                       align=al, entsize=es))
    if e_shstrndx < len(sh):
        s = sh[e_shstrndx]
        strtab = d[s['off']:s['off'] + s['size']]
        for x in sh:
            x['name'] = strtab[x['name_off']:strtab.index(b'\0', x['name_off'])].decode('latin1')
    # SCE module info: lives at physical address in ph[0].paddr (offset in file) for PRX
    mi = None
    if ph:
        p = ph[0]['paddr'] & 0x7fffffff
        if 0 < p < len(d) - 52:
            attr, ver, name = struct.unpack_from('<HH28s', d, p)
            gp, ent, entend, stub, stubend = struct.unpack_from('<IIIII', d, p + 32)
            mi = dict(file_off=p, attr=attr, version=ver, name=name.split(b'\0')[0].decode('latin1'),
                      gp=gp, ent_top=ent, ent_btm=entend, stub_top=stub, stub_btm=stubend)
    # relocations (section-based .rel.* of type 0x700000A0, or PT_SCE_RELA program header)
    relocs = []
    for s in sh:
        if s['type'] == SHT_SCE_REL or s['type'] == 9:
            for j in range(s['size'] // 8):
                o, inf = struct.unpack_from('<II', d, s['off'] + j * 8)
                relocs.append(dict(sec=s['idx'], off=o, type=inf & 0xff, ofs_seg=(inf >> 8) & 0xff,
                                   addr_seg=(inf >> 16) & 0xff, raw=inf, entoff=s['off'] + j * 8))
    return dict(eh=eh, ph=ph, sh=sh, mi=mi, relocs=relocs)


def caves(d, info, minlen=16):
    """Find runs of zero bytes inside file-backed PT_LOAD segments."""
    out = []
    for p in info['ph']:
        if p['type'] != PT_LOAD:
            continue
        seg = d[p['off']:p['off'] + p['filesz']]
        i = 0
        n = len(seg)
        while i < n:
            if seg[i] == 0:
                j = i
                while j < n and seg[j] == 0:
                    j += 1
                if j - i >= minlen:
                    out.append((p['idx'], p['off'] + i, p['vaddr'] + i, j - i))
                i = j
            else:
                i += 1
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 1
    d = open(a[0], 'rb').read()
    info = parse(d)
    eh = info['eh']
    print('File: %s  size=%d (0x%x)' % (a[0], len(d), len(d)))
    print('ELF type 0x%04x = %s, machine %d (%s), entry 0x%x, flags 0x%08x' % (
        eh['type'], ET.get(eh['type'], '?'), eh['machine'], 'MIPS' if eh['machine'] == 8 else '?', eh['entry'], eh['flags']))
    print('phoff=%d phnum=%d shoff=%d shnum=%d shstrndx=%d' % (eh['phoff'], eh['phnum'], eh['shoff'], eh['shnum'], eh['shstrndx']))
    print('\nProgram headers:')
    for p in info['ph']:
        print('  [%d] type=0x%x off=0x%x vaddr=0x%x paddr=0x%x filesz=0x%x memsz=0x%x flags=%s align=0x%x' % (
            p['idx'], p['type'], p['off'], p['vaddr'], p['paddr'], p['filesz'], p['memsz'],
            ''.join(c if p['flags'] & b else '-' for c, b in (('R', 4), ('W', 2), ('X', 1))), p['align']))
    print('\nSections:')
    for s in info['sh']:
        print('  [%2d] %-14s type=0x%08x flg=0x%x addr=0x%08x off=0x%07x size=0x%07x link=%d info=%d al=%d es=%d' % (
            s['idx'], s.get('name', ''), s['type'], s['flags'], s['addr'], s['off'], s['size'], s['link'], s['info'], s['align'], s['entsize']))
    mi = info['mi']
    if mi:
        print('\nSCE module info @file 0x%x: name=%r attr=0x%04x ver=0x%04x gp=0x%x ent=[0x%x,0x%x] stub=[0x%x,0x%x]' % (
            mi['file_off'], mi['name'], mi['attr'], mi['version'], mi['gp'], mi['ent_top'], mi['ent_btm'], mi['stub_top'], mi['stub_btm']))
    rl = info['relocs']
    print('\nRelocation entries: %d' % len(rl))
    from collections import Counter
    c = Counter((r['sec'], r['type']) for r in rl)
    for (sec, t), n in sorted(c.items()):
        nm = info['sh'][sec].get('name', sec)
        print('  section %s: type %d (%s): %d' % (nm, t, RT.get(t, '?'), n))
    if '--relocs' in a:
        for r in rl[:50]:
            print('   off=0x%x type=%d ofs_seg=%d addr_seg=%d' % (r['off'], r['type'], r['ofs_seg'], r['addr_seg']))
    n = 40
    if '--caves' in a:
        n = int(a[a.index('--caves') + 1])
    cv = caves(d, info, 16)
    print('\nZero runs >=16 bytes inside file-backed LOAD segments: %d (total %d bytes); largest:' % (len(cv), sum(x[3] for x in cv)))
    for seg, off, va, ln in sorted(cv, key=lambda x: -x[3])[:10]:
        print('  seg%d off=0x%x vaddr=0x%x len=0x%x' % (seg, off, va, ln))
    # tail info
    last = max(s['off'] + s['size'] for s in info['sh'] if s['type'] != 8)
    print('\nEnd of last section data: 0x%x; section table at 0x%x; file end 0x%x' % (last, eh['shoff'], len(d)))
    return 0


if __name__ == '__main__':
    sys.exit(main())

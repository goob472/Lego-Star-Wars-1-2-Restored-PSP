r"""Give the finished EBOOT.BIN the layout a real PSP can load (#12).

    python tools/prxlayout.py EBOOT.BIN OUT.BIN     (writes the new file, then checks it)
    python tools/prxlayout.py check EBOOT.BIN

tools/inject.py appends our code as a third PT_LOAD segment with a new program header table at the end of the file.
PPSSPP loads that. The PSP's own loader does not, for two reasons (modulemgr.prx / loadcore.prx):
  * it reads the first 512 bytes of the file alone and looks the program headers up in them. A table 4 MB further on is
    not there: "unsupported PRX type" (80020148).
  * the file is loaded into the memory block the module will use, and each segment is moved to its place in order.
    Only the LAST segment's memory beyond its file size (.bss) is set to zero. The game's 1.3 MB of .bss, now in the
    middle, would start out with what was left of the file there (relocation tables).
layout() returns the same module with two segments and the program headers right after the ELF header, as in the
original BOOT.BIN: the second one holds .data, .bss (as zeros) and our code in one piece. Relocation entries of our code
now refer to that segment. The file sizes of all segments equal their memory sizes, so nothing is left to be cleared.
check() simulates both loaders and requires the same memory, byte for byte, as PPSSPP made of the old layout.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pspelf                                                   # noqa: E402

REL = 0x700000A0
R32, R26, HI16, LO16 = 2, 4, 5, 6
PEEK = 512                       # what modulemgr reads before it knows the module
BASES = (0x08804000, 0x08900100, 0x0880FF00)


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def p32(b, o, v): struct.pack_into('<I', b, o, v & 0xffffffff)
def s16(x): return (x & 0x7fff) - (x & 0x8000)
def up(x, a): return (x + a - 1) // a * a


def rel_tables(i):
    """The relocation sections the loader applies, in its order: those of sections that are in memory."""
    return [s for s in i['sh'][1:] if s['type'] == REL and i['sh'][s['info']]['flags'] & 2]


def entries(d, s):
    """[file offset of the entry, offset, type, segment it is in, segment it points into]"""
    return [[o, u32(d, o), d[o + 4], d[o + 5], d[o + 6]] for o in range(s['off'], s['off'] + s['size'], 8)]


def is_done(d):
    i = pspelf.parse(d)
    return i['eh']['phoff'] + 32 * len(i['ph']) <= PEEK and all(p['filesz'] == p['memsz'] for p in i['ph'][:-1])


def layout(d):
    """The module in the layout described above. A module that is in order already (the original) comes back as it is."""
    d = bytes(d)
    if is_done(d): return d
    i = pspelf.parse(d); ph = i['ph']
    if len(ph) != 3 or any(p['type'] != 1 for p in ph): raise ValueError('not a module written by tools/inject.py')
    a, b, c = ph
    move = c['vaddr'] - b['vaddr']                              # our code's place in the joined segment
    if not b['memsz'] <= move: raise ValueError('segments overlap')
    w = bytearray(d)                                            # relocations first, at the old places
    at = lambda seg, off: ph[seg]['off'] + off
    for s in rel_tables(i):
        es = entries(d, s); k = 0
        while k < len(es):
            o, off, typ, seg, to = es[k]
            if to == 2 and typ in (R32, R26):
                x = at(seg, off); v = u32(d, x)
                p32(w, x, v + move if typ == R32 else (v & 0xfc000000) | ((v & 0x3ffffff) + (move >> 2)) & 0x3ffffff)
            elif to == 2 and typ == HI16:                       # its high half needs the carry of the LO16 right after it
                n = es[k + 1]
                if n[2] != LO16 or n[4] != 2: raise ValueError('HI16 at 0x%x has no LO16 of its own' % off)
                x = at(seg, off); v = u32(d, x)
                full = ((v & 0xffff) << 16) + s16(u32(d, at(n[3], n[1]))) + move
                p32(w, x, (v & 0xffff0000) | ((full + 0x8000) >> 16) & 0xffff)
            elif to == 2 and typ == LO16:
                x = at(seg, off); v = u32(d, x)
                p32(w, x, (v & 0xffff0000) | (v + move) & 0xffff)
            elif to == 2: raise ValueError('relocation type %d' % typ)
            p32(w, o, off + (move if seg == 2 else 0)); w[o + 5] = min(seg, 1); w[o + 6] = min(to, 1)
            k += 1
    seg1 = bytes(w[b['off']:b['off'] + b['filesz']]).ljust(move, b'\0') + bytes(w[c['off']:c['off'] + c['filesz']]).ljust(c['memsz'], b'\0')
    out = bytearray(w[:b['off']])                               # ELF header, program headers (2, at the old place), segment 0
    if i['eh']['phentsize'] != 32 or a['off'] < 52 + 64: raise ValueError('no room for the program headers')
    p32(out, 28, 52); struct.pack_into('<H', out, 44, 2)
    struct.pack_into('<8I', out, 52, *[a[k] for k in ('type', 'off', 'vaddr', 'paddr', 'filesz', 'memsz', 'flags', 'align')])
    struct.pack_into('<8I', out, 84, 1, b['off'], b['vaddr'], b['paddr'], len(seg1), len(seg1), b['flags'] | c['flags'], max(b['align'], c['align']))
    out += seg1
    new = {}                                                    # what follows: the tables, at new places
    for s in i['sh']:
        if not s['size'] or s['flags'] & 2: continue
        out += bytes(up(len(out), 16) - len(out)); new[s['idx']] = len(out); out += w[s['off']:s['off'] + s['size']]
    out += bytes(up(len(out), 16) - len(out)); shoff = len(out)
    for s in i['sh']:
        h = bytearray(w[i['eh']['shoff'] + 40 * s['idx']:][:40])
        if s['idx'] in new: p32(h, 16, new[s['idx']])
        elif s['flags'] & 2 and s['addr'] >= b['vaddr']: p32(h, 16, b['off'] + s['addr'] - b['vaddr'])
        out += h
    p32(out, 32, shoff)
    return bytes(out)


def relocate(buf, i, at, addr, strict):
    """Apply the relocation sections to buf. at(seg, off) -> place in buf; addr[seg]: the run-time addresses. strict: as
    loadcore.prx does: a HI16 takes its carry from the next entry that is not a HI16, which must be its LO16."""
    size = [p['filesz'] for p in i['ph']]
    src = bytes(buf)
    for s in rel_tables(i):
        if strict and not s['entsize']: raise ValueError('relocation section without an entry size')
        es = entries(src, s)
        for k, (o, off, typ, seg, to) in enumerate(es):
            if seg >= len(addr) or to >= len(addr) or off >= size[seg]: raise ValueError('bad relocation entry at 0x%x' % o)
            x = at(seg, off); v = u32(buf, x); base = addr[to]
            if strict and x % 4: raise ValueError('relocation at an odd address 0x%x' % off)
            if typ == R32: p32(buf, x, v + base)
            elif typ == R26: p32(buf, x, (v & 0xfc000000) | (((v & 0x3ffffff) << 2) + base >> 2) & 0x3ffffff)
            elif typ == LO16: p32(buf, x, (v & 0xffff0000) | (v + base) & 0xffff)
            elif typ == HI16:
                n = k + 1
                while n < len(es) and es[n][2] == HI16:
                    if strict and (es[n][4] != to or (u32(src, at(es[n][3], es[n][1])) ^ v) & 0xffff):
                        raise ValueError('HI16 at 0x%x: a PSP gives the whole run of HI16 the first one\'s value' % off)
                    n += 1
                if strict and n < len(es) and es[n][2] != LO16: raise ValueError('HI16 at 0x%x is not followed by a LO16' % off)
                while n < len(es) and es[n][2] != LO16: n += 1
                if n == len(es): raise ValueError('HI16 at 0x%x without a LO16' % off)
                full = ((v & 0xffff) << 16) + s16(u32(src, at(es[n][3], es[n][1]))) + base
                p32(buf, x, (v & 0xffff0000) | ((full + 0x8000) >> 16) & 0xffff)
            elif typ: raise ValueError('relocation type %d' % typ)


def load_ppsspp(d, base):
    """The module's memory after PPSSPP's loader: segments copied, the rest zero, then relocated in place."""
    i = pspelf.parse(d); ph = i['ph']; mem = bytearray(max(p['vaddr'] + p['memsz'] for p in ph))
    for p in ph: mem[p['vaddr']:p['vaddr'] + p['filesz']] = d[p['off']:p['off'] + p['filesz']]
    n = len(mem); buf = mem + d                                 # the tables are read from the file, behind the memory
    for s in i['sh']: s['off'] += n
    relocate(buf, i, lambda seg, off: ph[seg]['vaddr'] + off, [base + p['vaddr'] for p in ph], False)
    return bytes(buf[:n])


def load_psp(d, base):
    """The same after the PSP's own loader (modulemgr.prx, loadcore.prx; after the uofw sources). Raises where it gives up."""
    phoff, n = u32(d, 28), struct.unpack_from('<H', d, 44)[0]
    if d[:4] != b'\x7fELF' or struct.unpack_from('<H', d, 16)[0] != 0xffa0: raise ValueError('80020148: not a PRX')
    if phoff + 32 * n > PEEK: raise ValueError('80020148: the program headers are not in the first %d bytes' % PEEK)
    i = pspelf.parse(d); ph = [p for p in i['ph'] if p['type'] == 1]
    if not ph or len(ph) != n or len(ph) >= 4: raise ValueError('80020148: segments')
    if ph[0]['vaddr'] == ph[0]['paddr']: raise ValueError('80020148: no module info')
    if any(p['off'] + p['filesz'] > 0x2000000 for p in ph): raise ValueError('80020148: too large')
    if i['eh']['shstrndx'] >= len(i['sh']) or not i['sh'][i['eh']['shstrndx']]['off']: raise ValueError('80020148: section names')
    names = i['sh'][i['eh']['shstrndx']]['size']
    if any(s['name_off'] > names or s['off'] + s['size'] >= 0x2000000 for s in i['sh']): raise ValueError('80020148: section header')
    size = max(p['vaddr'] + p['memsz'] for p in ph)
    buf = bytearray(d).ljust(max(len(d), size), b'\xa5')        # the file, read to where the module will be; the rest is not clean
    addr = [base + p['vaddr'] for p in ph]
    relocate(buf, i, lambda seg, off: ph[seg]['off'] + off, addr, True)
    for k, p in enumerate(ph):
        buf[p['vaddr']:p['vaddr'] + p['filesz']] = buf[p['off']:p['off'] + p['filesz']]
        if k == len(ph) - 1: buf[p['vaddr'] + p['filesz']:p['vaddr'] + p['memsz']] = bytes(p['memsz'] - p['filesz'])
    return bytes(buf[:size])


def check(new, old=None):
    """The PSP's loader must accept new and make the same memory of it as PPSSPP makes of old (default: of new)."""
    for base in BASES:
        got, want = load_psp(new, base), load_ppsspp(old or new, base)
        gaps = bytearray(len(want))                             # the bytes between two segments belong to neither
        for x in (new, old or new):
            ph = pspelf.parse(x)['ph']
            for p, q in zip(ph, ph[1:]): gaps[p['vaddr'] + p['memsz']:q['vaddr']] = b'\1' * max(0, q['vaddr'] - p['vaddr'] - p['memsz'])
        if len(got) != len(want): raise ValueError('module size 0x%x, expected 0x%x' % (len(got), len(want)))
        if got != want:
            bad = next((k for k in range(len(got)) if got[k] != want[k] and not gaps[k]), None)
            if bad is not None: raise ValueError('memory differs at 0x%x (loaded at 0x%x)' % (bad, base))


def odd_frames(d):
    """Our code's stack frames (addiu sp, sp, N) that are not a multiple of 16: the game's lv.q/sv.q would stop a PSP there."""
    p = pspelf.parse(d)['ph'][-1]
    return [a for a in range(p['off'], p['off'] + p['filesz'] - 3, 4) if u32(d, a) >> 16 == 0x27bd and u32(d, a) & 15]


def final(d):
    """layout() and check() in one: the EBOOT.BIN that goes into the game."""
    new = layout(d); check(new, d); odd = odd_frames(d)
    if odd: raise ValueError('%d stack frames that are not a multiple of 16 (old code: tools/make_release_data.py)' % len(odd))
    return new


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'check':
        try: check(open(a[1], 'rb').read())
        except ValueError as e: sys.exit('a PSP cannot load this: %s' % e)
        print('loads on a PSP: yes')
    elif len(a) == 2:
        d = final(open(a[0], 'rb').read()); open(a[1], 'wb').write(d); print('%s: %d bytes, loads on a PSP: yes' % (a[1], len(d)))
    else: sys.exit(__doc__)

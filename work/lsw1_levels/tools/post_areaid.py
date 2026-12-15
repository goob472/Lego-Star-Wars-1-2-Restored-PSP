r"""Fixed area and level numbers in LSW2's code, for LSW1's own Darth Maul, Count Dooku and Darth Vader (areas 303-319, levels 50-52).

LSW2 has the same three levels (areas 177-193, levels 29-31) and about 25 places in its code that do something special there:
what breaks a thrown droid rack, the cameras of the last fights, hearts and partner changes on Mustafar, the collapsing roof.
src/lsw1_areaid.c keeps "the area / level this one behaves as" in two free words of the area record, +0x12ec and +0x12f0
(the same as +0x11c / +0x120 for every other area). Free: no instruction addresses them or a word near them directly, and they keep a
value written at the record's set-up through loading and play (issue #63: +0x1158 / +0x115c, used before, are cleared on
every area load after the set-up, so every test below read 0, the Cantina's hit rules included). This tool finds the loads of +0x11c / +0x120 that are only compared with
constants, one of them a number of those levels, and lets them read the new words: nothing is added to the per-frame cost.

  python post_areaid.py BOOT.BIN EBOOT.BIN [-v]      (the built files; patched in place)"""
import os, struct, sys
from post_baseid import Img, follow, const_of, CODE_END
AREA, LEVEL, A_AREA, A_LEVEL = 0x11c, 0x120, 0x12ec, 0x12f0
AREAS, LEVELS = set(range(177, 194)), {29, 30, 31}
# a jump table over 178-186 (0x1120dc: a thrown object breaks) and a register the checker thinks a call reads (0x19eae8): read by hand
TABLE = {0x1120e8, 0x19eb18}


def patches(img):
    out, left = {}, []
    for v in range(0xe0000, CODE_END, 4):
        w = img.w(v)
        if w >> 26 != 0x23 or w & 0xffff not in (AREA, LEVEL) or (w >> 21 & 31) == 29: continue
        want, new = (AREAS, A_AREA) if w & 0xffff == AREA else (LEVELS, A_LEVEL)
        reg = w >> 16 & 31; u = follow(img, v, reg)
        if u is None: left.append('%06x not followed' % v); continue
        consts, other = [], []
        for a, x in u:
            op = x >> 26
            if op in (4, 5, 0x14, 0x15):
                o = x >> 16 & 31 if (x >> 21 & 31) == reg else x >> 21 & 31
                c = const_of(img, a, o)
                if c is None: other.append(a)
                else: consts.append(c)
            elif op in (0xa, 0xb, 0xe): consts.append(x & 0xffff)
            elif op == 0 and x & 63 in (0x2a, 0x2b):
                c = const_of(img, a, x >> 16 & 31 if (x >> 21 & 31) == reg else x >> 21 & 31)
                if c is None: other.append(a)
                else: consts.append(c)
            else: other.append(a)
        if not set(consts) & want and not (v in TABLE): continue
        if other and v not in TABLE: left.append('%06x %s also used at %s, constants %s' % (v, hex(w & 0xffff), ' '.join('%06x' % a for a in other), sorted(set(consts)))); continue
        out[v] = w & 0xffff0000 | new
        if '-v' in sys.argv: print('%06x %s: %s' % (v, 'area ' if new == A_AREA else 'level', sorted(set(consts))))
    return out, left


def main():
    here = os.path.dirname(os.path.abspath(__file__)); org = Img(os.path.join(here, '..', '..', 'inject', 'in', 'BOOT.BIN'))
    out, left = patches(org)
    for p in [a for a in sys.argv[1:] if a != '-v']:
        b = bytearray(open(p, 'rb').read()); n, bad = 0, []
        for v, new in out.items():
            cur = struct.unpack_from('<I', b, v + 0x74)[0]
            if cur == new: continue
            if cur != org.w(v): bad.append('%06x' % v); continue
            struct.pack_into('<I', b, v + 0x74, new); n += 1
        open(p, 'wb').write(b)
        print('post_areaid: %s: %d of %d loads; changed elsewhere: %s' % (os.path.basename(p), n, len(out), ' '.join(bad) or 'none'))
    if '-v' in sys.argv: print(*left, sep=chr(10))


if __name__ == '__main__': main()

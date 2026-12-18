"""Post patch: the pause HUD (0x142f40) draws no name for a character without one, as its own test meant to.

The test at 0x1431dc..0x1431e4 skips the name when the table entry's text id (+0) is -1, but the boot loop 0xf7190..0xf71a8
turns every -1 into 1, and text 1 is the "?" placeholder (the text reset 0x1586c0 points entries 0 and 1 at it), so it never
skipped: unnamed characters showed "?" under their portrait (#128, #135). The test now compares with 1: an unnamed character
(LSW2 has 64 entries with -1, e.g. atst, tauntaun) shows no name. LSW1's HUD (0x25f708) draws no names at all.

usage: python work/lsw1_levels/tools/post_noname.py [--check] BOOT.BIN EBOOT.BIN     (in place)"""
import struct, sys
A, OLD, NEW = 0x1431dc, 0x2405ffff, 0x24050001                     # li a1,-1 -> li a1,1


def patch(path, check):
    b = bytearray(open(path, 'rb').read()); w = struct.unpack_from('<I', b, A + 0x74)[0]
    if w != NEW and (w != OLD or check): sys.exit('%s: 0x%x is %08x' % (path, A, w))
    struct.pack_into('<I', b, A + 0x74, NEW)
    if not check: open(path, 'wb').write(b)
    print('%s: no "?" name in the pause HUD' % path)


chk = '--check' in sys.argv
for f in [x for x in sys.argv[1:] if x != '--check']: patch(f, chk)

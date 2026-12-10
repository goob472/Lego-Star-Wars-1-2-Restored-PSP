"""Post patch: the per-area HUD model table (area+0x1148, 16 bytes per entry of the icon list 0x24acd8) gets room for the
LSW1 ship icons that gen_icons.py appends. It is allocated, cleared and filled in 0x110b5c and walked in 0x110d5c.

usage: python work/lsw1_levels/tools/post_icons.py [--check] BOOT.BIN EBOOT.BIN     (in place)"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mk_ship_icons, mk_weapons

N = 0x220; M = N + 2 * len(mk_ship_icons.ICONS) + len(mk_weapons.MODELS)
SITES = [(0x110b84, 0x24842200, M * 16, 'allocation'), (0x110bbc, 0x34062200, M * 16, 'clear'),
         (0x110d24, 0x2a240220, M, 'fill loop'), (0x110dfc, 0x2aa40220, M, 'texture loop')]


def patch(path, check):
    b = bytearray(open(path, 'rb').read()); done = 0
    for a, old, imm, what in SITES:
        new = old & 0xffff0000 | imm; w = struct.unpack_from('<I', b, a + 0x74)[0]
        if w == new: done += 1
        elif w != old or check: sys.exit('%s: 0x%x (%s) is %08x, expected %08x' % (path, a, what, w, new if check else old))
        struct.pack_into('<I', b, a + 0x74, new)
    if not check: open(path, 'wb').write(b)
    print('%s: icon table %d entries (%d sites, %d already done)' % (path, M, len(SITES), done))


chk = '--check' in sys.argv
for f in [x for x in sys.argv[1:] if x != '--check']: patch(f, chk)

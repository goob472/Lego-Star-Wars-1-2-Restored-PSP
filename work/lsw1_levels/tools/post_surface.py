"""Post patch: LSW2's obstacle parser (0x189008) takes "ter_type=" only below 32; LSW1's platforms that start when somebody stands on them
use 50..55 (Gungan B / C / E, Cruiser G, Factory B). The limit becomes 128 (LSW2's own files use 9..24, so nothing changes there).

usage: python work/lsw1_levels/tools/post_surface.py [--check] BOOT.BIN EBOOT.BIN     (in place)"""
import struct, sys
A, OLD, NEW = 0x189f24, 0x28850020, 0x28850080                     # slti a1,a0,0x20


def patch(path, check):
    b = bytearray(open(path, 'rb').read()); w = struct.unpack_from('<I', b, A + 0x74)[0]
    if w != NEW and (w != OLD or check): sys.exit('%s: 0x%x is %08x' % (path, A, w))
    struct.pack_into('<I', b, A + 0x74, NEW)
    if not check: open(path, 'wb').write(b)
    print('%s: surface numbers up to 127' % path)


chk = '--check' in sys.argv
for f in [x for x in sys.argv[1:] if x != '--check']: patch(f, chk)

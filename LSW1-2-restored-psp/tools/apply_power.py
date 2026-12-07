"""apply_power.py BOOT.BIN [EBOOT.BIN]: set the scePower import entry's function count (Ghidra 0x00218b16, +0xa
of the entry at 0x00218b0c) from 1 to 2, to go with bh_power.c (the NID/stub arrays it points at hold 2 entries).
Idempotent.  File offset = address + 0x74 (segment 0 file offset)."""
import struct, sys
OFF = 0x218b16 + 0x74
for p in sys.argv[1:]:
    b = bytearray(open(p, 'rb').read())
    name, = struct.unpack_from('<I', b, 0x218b0c + 0x74)
    fc, = struct.unpack_from('<H', b, OFF)
    if fc not in (1, 2) or name != 0x218d48:
        sys.exit('%s: unexpected scePower import entry (name %#x, count %d)' % (p, name, fc))
    struct.pack_into('<H', b, OFF, 2)
    open(p, 'wb').write(b)
    print('%s: scePower import count %d -> 2' % (p, fc))

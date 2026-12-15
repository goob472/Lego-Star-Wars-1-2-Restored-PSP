"""TT PSP .fpk bundle: header {u32 0x1234567a, u32 count, u32 total_size, u32 checksum}, entries 28 B
{0, 0, name_off, data_off, size, align(0x10), 0}, NUL-terminated names, data (16-aligned).
checksum = 0x12345678 + the sum of every byte of the file with this word as 0 (32 bits). The game's loader (BOOT 0x80d8,
sum 0x805c) refuses a bundle whose checksum is wrong (#68), so write() always computes it."""
import struct, sys
def read(b):
    magic, n, total, x = struct.unpack_from('<4I', b, 0)
    assert magic == 0x1234567a, hex(magic)
    out = []
    for i in range(n):
        e = struct.unpack_from('<7I', b, 0x10 + 28 * i)
        name = b[e[2]:b.index(b'\0', e[2])].decode('latin-1')
        out.append(dict(name=name, data=b[e[3]:e[3] + e[4]], raw=e))
    return dict(x=x, files=out, total=total)
def checksum(b):
    """the header word +0xc the loader expects (BOOT 0x82b4: zero it, sum the bytes, compare)"""
    return (sum(b[:12]) + sum(b[16:]) + 0x12345678) & 0xffffffff
def write(files, x=None):
    """x: ignored (the old header word of a bundle being rebuilt); the checksum is computed"""
    n = len(files); hdr = 0x10 + 28 * n
    names = bytearray(); noff = []
    pad0 = 8                                    # TT leaves 8 zero bytes after the table
    for f in files:
        noff.append(hdr + pad0 + len(names)); names += f['name'].encode('latin-1') + b'\0'
    p = hdr + pad0 + len(names); p += (-p) % 16
    out = bytearray(p); doff = []
    for f in files:
        out += bytes([0xcc]) * ((-len(out)) % 16); doff.append(len(out)); out += f['data']
    struct.pack_into('<4I', out, 0, 0x1234567a, n, len(out), 0)
    for i, f in enumerate(files):
        struct.pack_into('<7I', out, 0x10 + 28 * i, 0, 0, noff[i], doff[i], len(f['data']), 0x10, 0)
    out[hdr + pad0:hdr + pad0 + len(names)] = names
    struct.pack_into('<I', out, 12, checksum(out))
    return bytes(out)
if __name__ == '__main__':
    F = read(open(sys.argv[1], 'rb').read())
    print(hex(F['x']), hex(F['total']), len(F['files']))
    for f in F['files'][:int(sys.argv[2]) if len(sys.argv) > 2 else 10]: print(f['name'], len(f['data']), [hex(v) for v in f['raw']])

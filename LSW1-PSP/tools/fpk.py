"""TT PSP .fpk bundle: header {u32 0x1234567a, u32 count, u32 total_size, u32 x}, entries 28 B
{0, 0, name_off, data_off, size, align(0x10), 0}, NUL-terminated names, data (16-aligned)."""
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
def write(files, x=0):
    n = len(files); hdr = 0x10 + 28 * n
    names = bytearray(); noff = []
    pad0 = 8                                    # TT leaves 8 zero bytes after the table
    for f in files:
        noff.append(hdr + pad0 + len(names)); names += f['name'].encode('latin-1') + b'\0'
    p = hdr + pad0 + len(names); p += (-p) % 16
    out = bytearray(p); doff = []
    for f in files:
        out += bytes([0xcc]) * ((-len(out)) % 16); doff.append(len(out)); out += f['data']
    struct.pack_into('<4I', out, 0, 0x1234567a, n, len(out), x)
    for i, f in enumerate(files):
        struct.pack_into('<7I', out, 0x10 + 28 * i, 0, 0, noff[i], doff[i], len(f['data']), 0x10, 0)
    out[hdr + pad0:hdr + pad0 + len(names)] = names
    return bytes(out)
if __name__ == '__main__':
    F = read(open(sys.argv[1], 'rb').read())
    print(hex(F['x']), hex(F['total']), len(F['files']))
    for f in F['files'][:int(sys.argv[2]) if len(sys.argv) > 2 else 10]: print(f['name'], len(f['data']), [hex(v) for v in f['raw']])

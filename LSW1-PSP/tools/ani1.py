"""LSW1 .ani reader: per bone 9 channels [sx sy sz tx ty tz rx ry rz], each constant or Hermite keys."""
import struct, sys
def read(b):
    tag = struct.unpack_from('<I', b, 4)[0] & 0xffff0000
    P = lambda x: (x - tag) if (x & 0xffff0000) == tag or tag <= x < tag + len(b) else None
    U = lambda o: struct.unpack_from('<I', b, o)[0]
    F = lambda o: struct.unpack_from('<f', b, o)[0]
    ver = U(0); nframes = F(0xc); nb = struct.unpack_from('<H', b, 0x10)[0]
    rec = P(U(0x18))
    bones = []
    for i in range(nb):
        ch = []
        for k in range(9):
            o = rec + 36 * i + 4 * k - 8   # records start 8 bytes before the table pointer target
            x = U(o); p = P(x)
            if p is None:
                ch.append(F(o))
            else:
                t = p - 0x20; keys = []
                f0 = F(t + 0xc); q = t + 0x10
                while True:
                    inv, val, tan, f1 = struct.unpack_from('<3fI', b, q)
                    keys.append((f0, val, tan))
                    if inv == 0: break
                    f0 = struct.unpack('<f', struct.pack('<I', f1))[0]; q += 16
                ch.append(keys)
        bones.append(ch)
    return dict(ver=ver, frames=nframes, bones=bones, flags=b[P(U(0x1c)):P(U(0x1c)) + 9 * nb] if U(0x1c) else None)
if __name__ == '__main__':
    A = read(open(sys.argv[1], 'rb').read())
    print('frames', A['frames'], 'bones', len(A['bones']))
    for i, ch in enumerate(A['bones']):
        print(i, ['%.4g' % c if not isinstance(c, list) else 'K%d[%g..%g]' % (len(c), c[0][0], c[-1][0]) for c in ch])

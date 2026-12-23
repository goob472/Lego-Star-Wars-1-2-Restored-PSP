"""RNC ProPack method 2 decompressor (used by LSW1 PS2 GAME.DAT).
2026-12-08: table CRC and slice copies for non-overlapping matches (same output, ~several times faster)."""
import struct
import fastlib

_CRC = []
for _i in range(256):
    _c = _i
    for _ in range(8): _c = (_c >> 1) ^ 0xA001 if _c & 1 else _c >> 1
    _CRC.append(_c)


def crc16(b):
    c = 0; t = _CRC
    for x in b: c = (c >> 8) ^ t[(c ^ x) & 0xFF]
    return c


def unpack(src):
    assert src[:3] == b'RNC' and src[3] == 2, 'not RNC2'
    usize, psize, ucrc, pcrc = struct.unpack('>IIHH', src[4:16])
    if fastlib.lib:
        out = fastlib.rnc2(bytes(src), usize)
        if out is not None: return out               # else: the same error from here
    p = 18; out = bytearray(); bb = 0; bc = 0

    def bit():
        nonlocal p, bb, bc
        if bc == 0: bb = src[p]; p += 1; bc = 8
        bc -= 1; return (bb >> bc) & 1

    def byte():
        nonlocal p
        v = src[p]; p += 1; return v

    def moff():
        o = 0
        if bit():
            o = bit()
            if bit():
                o = ((o << 1) | bit()) | 4
                if not bit(): o = (o << 1) | bit()
            elif not o: o = bit() + 2
        return ((o << 8) | byte()) + 1

    def copy(n, o):
        s = len(out) - o
        if o >= n: out.extend(out[s:s + n])           # source fully behind the end: one slice
        else:
            for _ in range(n): out.append(out[-o])    # overlapping run: byte by byte (repeats the pattern)
    bit(); bit()
    while len(out) < usize:
        if not bit(): out.append(byte()); continue
        if bit():
            if bit():
                if bit():
                    n = byte() + 8
                    if n == 8: bit(); continue
                else: n = 3
                copy(n, moff())
            else:
                o = byte() + 1; copy(2, o)
        else:
            n = bit() + 4
            if bit(): n = ((n - 1) << 1) + bit()
            if n != 9: copy(n, moff())
            else:
                n = (((bit() << 3) | (bit() << 2) | (bit() << 1) | bit()) << 2) + 12
                out += src[p:p + n]; p += n
    out = bytes(out[:usize])
    if crc16(out) != ucrc: raise ValueError('RNC CRC mismatch')
    return out

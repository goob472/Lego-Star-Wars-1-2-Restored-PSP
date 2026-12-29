"""Minimal reader of PPSSPP GE frame dumps (gpu.record.dump, .ppdmp versions 5-6, zstd): replays the register writes
(the INIT snapshot first) and returns one record per PRIM with the GE registers in force (R[0..255], 24-bit values).
Enough for state questions (lighting, lights, depth, blend); vertices are not decoded.
R[256] = the world matrix loaded last (0x3a, 0x3b), 12 numbers, the last three its place; None before the first."""
import struct
try:
    import compression.zstd as _z
    _unz = _z.decompress
except ImportError:                                    # Python < 3.14
    import zstandard as _z
    _unz = lambda b: _z.ZstdDecompressor().decompressobj().decompress(b)

# GPUState.cpp contextCmdRanges: the registers an INIT snapshot holds, in order, from word 17 on
RANGES = [(0x00, 0x02), (0x10, 0x10), (0x12, 0x28), (0x2c, 0x33), (0x36, 0x38), (0x42, 0x4d), (0x50, 0x51), (0x53, 0x58),
          (0x5b, 0xb5), (0xb8, 0xc3), (0xc5, 0xd0), (0xd2, 0xe9), (0xeb, 0xec), (0xee, 0xee), (0xf0, 0xf6), (0xf8, 0xf9)]


def f24(v): return struct.unpack('<f', struct.pack('<I', (v & 0xffffff) << 8))[0]


def prims(data):
    assert data[:8] == b'PPSSPPGE', 'not a GE dump'
    assert struct.unpack_from('<I', data, 8)[0] >= 5, 'dump version < 5 (snappy) not supported'
    o = 24; n, _ = struct.unpack_from('<II', data, o); o += 8
    blocks = []
    for _ in range(2):
        L = struct.unpack_from('<I', data, o)[0]; blocks.append(_unz(data[o + 4:o + 4 + L])); o += 4 + L
    cmds, buf = blocks
    R = [0] * 256 + [None]; W3 = [0.0] * 12; at = 0; out = []
    for i in range(n):
        typ, sz, ptr = struct.unpack_from('<BII', cmds, i * 9)
        if typ == 0:                                   # INIT: register snapshot
            W = struct.unpack_from('<512I', buf + bytes(2048), ptr); k = 17
            for a, b in RANGES:
                for c in range(a, b + 1): R[c] = W[k] & 0xffffff; k += 1
        elif typ == 1:                                 # REGISTERS: the commands as executed
            for w in struct.unpack_from('<%dI' % (sz // 4), buf, ptr):
                R[w >> 24] = w & 0xffffff
                if w >> 24 == 0x3a: at = w & 15
                elif w >> 24 == 0x3b:
                    if at < 12: W3[at] = f24(w); R[256] = tuple(W3)
                    at += 1
                if w >> 24 == 0x04: out.append(list(R))
    return out

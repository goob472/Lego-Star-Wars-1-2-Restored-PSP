"""Where the tables of LSW1's program lie in each release of the disc (#185).

The tools give addresses of the first US release (SLUS-21083 version 1.01). Greatest Hits (2.00) and Europe (SLES-53194) hold the same
tables with the same contents, a little further on or back, because code was changed before them. Compared word by word: what
differs is the save menus, the picture rate, and in 2.00 one more script command. Only .data (the tables) is given here.

    at(elf bytes) -> f(address in 1.01) = the address in this release"""
import struct

# .data starts at; from this address (1.01) on: this much further. Between the entries nothing moves.
RELEASES = {
    0x33b100: ('SLUS-21083 1.01', ((0, 0),)),
    0x33cf80: ('SLUS-21083 2.00', ((0, 0x1e80), (0x343bf0, 0x1e84), (0x343bf4, 0x1e8c), (0x343c00, 0x1e90), (0x343da4, 0x1e94), (0x343da8, 0x1e9c),
                                   (0x343dbc, 0x1e90), (0x3447e0, 0x1e98), (0x344b98, 0x1ea0), (0x3721ac, 0x1e80))),
    0x33b080: ('SLES-53194 1.00', ((0, -0x80), (0x367a18, -0x70), (0x3721c0, -0x80)))}


def data_start(b):
    so, = struct.unpack_from('<I', b, 32); n, sx = struct.unpack_from('<2H', b, 48); S = [struct.unpack_from('<6I', b, so + 40 * i) for i in range(n)]
    return next((s[3] for s in S if b[S[sx][4] + s[0]:].startswith(b'.data\0')), None) if b[:4] == b'\x7fELF' else None


def at(b):
    r = RELEASES.get(data_start(b))
    if not r: raise SystemExit('LSW1\'s program is of a release that is not known here')
    return lambda a: a + next(d for start, d in reversed(r[1]) if a >= start)

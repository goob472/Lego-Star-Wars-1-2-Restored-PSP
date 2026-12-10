"""LSW1 pickup files (.cns version 9: placed studs, hearts, minikits) -> LSW2 PSP format (version 1).

The PSP loader (BOOT 0x1d09fc) accepts version 1 only and ignores any other file without a word, so an LSW1 area with its
own .cns had no placed pickup at all.
  LSW1 record (reader SLUS 0x2cf5d0), 34 bytes: u8 active  u8 type  u8 surface  f32 x y z  f32 ground y  s16 slope x, z
       s32 prev, next  s16 group  u8 flags      (active is set to 1 again at area start, 0x2cfca0)
  PSP  record, 16 bytes: u8 type  f32 x y z  s16 group  u8 flags      (ground height and slope are found by the engine)
Types: LSW1 table 0x36c280 (Silver, Gold, Blue, NULL TYPE, Health, Minikit), PSP table 0x256274 (Silver, Gold, Blue, Health,
Minikit, Red Brick ...). Flag bit 0 (keep the height in the file) and bits 2..4 mean the same; LSW1's bit 5 is dropped:
no code of either game tests it and no stock PSP file has it. File order is kept: the collected bits go by index, and both
engines need the records grouped by type."""
import struct

TYPES = {0: 0, 1: 1, 2: 2, 4: 3, 5: 4}


def convert(d):
    """-> (bytes, number of pickups); a file that is version 1 already, or empty, is returned unchanged"""
    if len(d) < 8: return d, 0
    v, n = struct.unpack_from('<2i', d, 0)
    if v == 1: return d, n
    if v < 9: return struct.pack('<2i', 1, 0), 0          # LSW1 refuses these as well (0x2cf5d0: version must be 9)
    if v != 9 or len(d) < 8 + 34 * n: raise ValueError('cns version %d, %d records, %d bytes' % (v, n, len(d)))
    if n > 256: raise ValueError('cns: %d pickups > 256' % n)
    rec = [struct.unpack_from('<3B4f2h2ihB', d, 8 + 34 * k) for k in range(n)]
    ts = [TYPES[r[1]] for r in rec]
    if any(ts[k] != ts[k - 1] and ts[k] in ts[:k] for k in range(1, n)): raise ValueError('cns: records not grouped by type')
    out = struct.pack('<2i', 1, n)
    for t, r in zip(ts, rec): out += struct.pack('<B3fhB', t, r[3], r[4], r[5], r[11], r[12] & 0x1f)
    return out, n


if __name__ == '__main__':
    import sys
    for p in sys.argv[1:]: print(p, convert(open(p, 'rb').read())[1])

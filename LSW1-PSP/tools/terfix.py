"""LSW .ter (terrain/collision) tools.

File: u32 header, then groups until the u32 0x12345678 marker (a wall/edge section follows).
A group is a chain of nodes { s16 a (>=0), s16 count, f32 minx,maxx,minz,maxz, count x 100-byte quads },
ended by u32 0xffffffff. Quad = bbox(minx,maxx,miny,maxy,minz,maxz), 4 verts, 2 normals, u32 flags.

LSW2-PSP's terrain loader (terrain.c, BOOT 0x55c88, called from 0x128444) gives every group a cell of a
7x7 grid using five scratch arrays sized by the area record's u16 at +0x4c ("maxterlist", 256 in every LSW2
area). With more groups than that, the bounds of groups 256+ overwrite the cell indices of the first groups,
so world groups near the start of the file (often big floors) end up in no grid cell. The player's terrain
cache (0x58a9c) only looks at listed groups, so the party falls through the floor in a loop while AI (nav
data) stands fine. Retake_F (263 groups) and the hub map_e (400) exceed it; install_lsw1_levels raises +0x4c
for such areas (terlist_needed()). Some node variants are not understood yet: count() returns None for them
(all such LSW1 files stop parsing well below 256 groups, near their end)."""
import struct, sys

MARK = 0x12345678
END = 0xffffffff


def parse(b):
    """-> (header u32, [group = [node bytes...]], tail bytes) or None."""
    pos = 4; groups = []
    while pos + 4 <= len(b):
        if struct.unpack_from('<I', b, pos)[0] == MARK:
            return struct.unpack_from('<I', b, 0)[0], groups, b[pos:]
        nodes = []
        while True:
            a, cnt = struct.unpack_from('<hh', b, pos)
            if a < 0: pos += 4; break
            if cnt <= 0 or pos + 20 + 100 * cnt > len(b): return None
            nodes.append(b[pos:pos + 20 + 100 * cnt]); pos += 20 + 100 * cnt
        if not nodes: return None
        groups.append(nodes)
    return None


def build(hdr, groups, tail):
    out = [struct.pack('<I', hdr)]
    for g in groups:
        out += g; out.append(struct.pack('<I', END))
    return b''.join(out) + tail


def count(b):
    p = parse(b)
    return None if p is None else len(p[1])


def terlist_needed(b, base=256):
    """value for the area record's +0x4c (maxterlist) so all groups fit; base if already enough/unknown."""
    n = count(b)
    return base if not n or n <= base else (n + 15) // 16 * 16


if __name__ == '__main__':
    for p in sys.argv[1:]: print(p, count(open(p, 'rb').read()))


def door_unlink(ter, gsc):
    """LSW1 doors (e.g. Dexter's Diner episode/chapter doors) are collision platforms tied to an IABL-animated
    instance: LSW1 moved the collision with the door's animation. LSW2 never drives platforms from IABL animations
    (its platform specials have no IABL), so the collision stays shut while the door visibly opens. Disable those
    platform entries (tail entry type +0x14 -> -1, which the loader at BOOT 0x55a20 skips along with its data).
    Tail entries are 0x34 bytes {u32 @0, u32 size (halfwords) @4, f32 pos[3] @8, s16 type @0x14, s16 instance
    @0x16, ..}; an entry is matched exactly by its door instance's position + instance number.
    Returns (new ter, number disabled)."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from nu20 import chunks
    c = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    if any(k not in c for k in ('SPEC', 'INST', 'NTBL')) or parse(ter) is None: return ter, 0
    np_ = c['NTBL'][0]; ip = c['INST'][0]; ni = struct.unpack_from('<I', gsc, ip + 8)[0]
    sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gsc, sp + 8)[0]
    b = bytearray(ter); n = 0
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gsc, sp + 16 + i * 80 + 64)
        nm = gsc[np_ + 0xc + no:gsc.index(b'\0', np_ + 0xc + no)].lower()
        if not (nm.startswith(b'door') and inst < ni and struct.unpack_from('<I', gsc, ip + 16 + inst * 80 + 72)[0]):
            continue
        key = gsc[ip + 16 + inst * 80 + 48:ip + 16 + inst * 80 + 60]      # INST translation row
        j = 0
        while True:
            j = ter.find(key, j + 1)
            if j < 0: break
            typ, ii = struct.unpack_from('<hh', ter, j + 12)
            if j >= 8 and typ in (0, 1) and ii == inst:
                struct.pack_into('<h', b, j + 12, -1); n += 1
    return bytes(b), n


def platform_count(ter, gsc):
    """Number of terrain platform entries (tail entries of type 0/1 bound to a scene instance, matched by the
    instance's INST translation row, as in door_unlink). LSW2 caps them per area with the record's u16 +0x4a
    (max_ter_platforms, default 128; LSW2's own hub sets 160 in its .txt). LSW1 .txt files never set it, and
    entries past the cap get no collision (Dexter's Diner has 184: stools, benches, cups, counter doors)."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from nu20 import chunks
    c = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    if 'INST' not in c: return 0
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gsc, ip + 8)[0]; n = 0
    for inst in range(ni):
        key = gsc[ip + 16 + inst * 80 + 48:ip + 16 + inst * 80 + 60]
        j = 0
        while True:
            j = ter.find(key, j + 1)
            if j < 0: break
            typ, ii = struct.unpack_from('<hh', ter, j + 12)
            if j >= 8 and typ in (0, 1) and ii == inst: n += 1
    return n


def unlink_named(ter, gsc, prefix):
    """Disable (type -1) the platform entries of every special whose name starts with `prefix` (lower case)."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from nu20 import chunks
    c = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    np_ = c['NTBL'][0]; ip = c['INST'][0]; sp = c['SPEC'][0]; ns = struct.unpack_from('<I', gsc, sp + 8)[0]
    b = bytearray(ter); n = 0
    for i in range(ns):
        inst, no = struct.unpack_from('<II', gsc, sp + 16 + i * 80 + 64)
        if not gsc[np_ + 0xc + no:gsc.index(b'\0', np_ + 0xc + no)].lower().startswith(prefix.lower()): continue
        key = gsc[ip + 16 + inst * 80 + 48:ip + 16 + inst * 80 + 60]; j = 0
        while True:
            j = ter.find(key, j + 1)
            if j < 0: break
            typ, ii = struct.unpack_from('<hh', ter, j + 12)
            if j >= 8 and typ in (0, 1) and ii == inst: struct.pack_into('<h', b, j + 12, -1); n += 1
    return bytes(b), n

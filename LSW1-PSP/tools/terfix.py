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
import math, struct, sys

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
    # Kept by default since 2026-12-12: LSW2 binds a platform to its special's IABL record (BOOT 0x56c1c-0x56c80) and
    # collides with it only while the special is shown (0x59880), so LSW1's own door collision works as authored, end-of-
    # animation poses included. build/test/door_walk.py (Negotiations A, stick walk re-measured as the camera turns): the
    # shut locked C3PO_door_02 stops the player, the open door_03 lets them through. The earlier "kept platforms block
    # nothing" was found while only 128 platforms per area had collision (3338eb4 raised it to 192).
    # LSW1_UNLINK_DOOR_TER=1: the old deletion, to be used with the slab doors of lsw1_obsfx.c (-DLSW1_DOORCOL).
    if os.environ.get('LSW1_UNLINK_DOOR_TER') != '1': return ter, 0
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


def platform_blocks(ter):
    """[(directory entry offset, data offset, data bytes, type, instance)]: the directory (header u32 @0 x2) has one
    0x34-byte entry per data block (u32 size in halfwords @4, f32 pos[3] @8, s16 type @0x14, s16 instance @0x16), and the
    blocks follow one another from offset 4 in directory order."""
    d0 = struct.unpack_from('<I', ter, 0)[0] * 2; out = []; e = d0; off = 4
    while e + 0x34 <= len(ter):
        size, = struct.unpack_from('<I', ter, e + 4)
        if size == 0 or off + size * 2 > d0: break
        ty, ii = struct.unpack_from('<hh', ter, e + 0x14)
        out.append((e, off, size * 2, ty, ii)); off += size * 2; e += 0x34
    return out


def _used(b, qo):
    """the vertices of a quad that lie inside its stored bounds: triangles leave the 4th at (0, 0, 0), outside them"""
    bx = struct.unpack_from('<6f', b, qo); e = 1e-3
    return [v for v in (struct.unpack_from('<3f', b, qo + 24 + 12 * i) for i in range(4))
            if bx[0] - e <= v[0] <= bx[1] + e and bx[2] - e <= v[1] <= bx[3] + e and bx[4] - e <= v[2] <= bx[5] + e]


def _quad_block_ok(b, off, end):
    """True if [off, end) is only quad nodes {s16 a >= 0, s16 count, f32 minx, maxx, minz, maxz, count x 100-byte quads},
    then the u32 end marker, and the stored bounds match the vertices (so rewriting them cannot hit anything else)."""
    p = off
    while p < end:
        if p + 4 == end and struct.unpack_from('<I', b, p)[0] == END: return True     # the group's end marker
        if p + 20 > end: return False
        a, cnt = struct.unpack_from('<hh', b, p)
        if a < 0 or cnt <= 0 or p + 20 + 100 * cnt > end: return False
        nb = struct.unpack_from('<4f', b, p + 4)
        for q in range(cnt):
            qo = p + 20 + q * 100
            vs = _used(b, qo)
            if len(vs) < 3: return False
            bx = struct.unpack_from('<6f', b, qo)
            want = (min(v[0] for v in vs), max(v[0] for v in vs), min(v[1] for v in vs), max(v[1] for v in vs),
                    min(v[2] for v in vs), max(v[2] for v in vs))
            if any(abs(x - y) > 1e-3 for x, y in zip(bx, want)): return False
            if want[0] < nb[0] - 1e-3 or want[1] > nb[1] + 1e-3 or want[4] < nb[2] - 1e-3 or want[5] > nb[3] + 1e-3: return False
        p += 20 + 100 * cnt
    return True


def unrotate_platforms(ter, gsc):
    """LSW1 stores a platform's quads in world orientation, relative to its instance's position; LSW2's engine applies the
    instance's whole matrix to them (binding 0x56aa4 -> platform matrix), so every platform of a rotated instance came out
    rotated twice (Negotiations A: the doors turned 90 degrees are collision boxes thin along the wrong axis). Not true
    for every platform (see below). Turn those quads back by the inverse of the instance's rotation (vertices, normals, quad and node
    bounds), so LSW2's one rotation puts them where LSW1 has them. Identity instances are left alone.
    Returns (new ter, number of platforms changed)."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from nu20 import chunks
    # Off by default: in Negotiations A it fixed some rotated platforms (arm_02, a barrel) and broke others (the meeting
    # chairs), so LSW1 does not store all rotated platforms the same way (build/test/rot_platforms.py). LSW1_UNROTATE=1.
    if os.environ.get('LSW1_UNROTATE') != '1': return ter, 0
    c = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    if 'INST' not in c: return ter, 0
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gsc, ip + 8)[0]
    b = bytearray(ter); n = 0
    for e, off, size, ty, ii in platform_blocks(ter):
        if ty not in (0, 1) or not 0 <= ii < ni: continue
        if ty == 0 and ii == 0: continue                                  # static block, not bound to an instance
        m = struct.unpack_from('<16f', gsc, ip + 16 + ii * 80)
        R = [m[0:3], m[4:7], m[8:11]]                                     # rows: local axes in the world
        if all(abs(R[i][j] - (1.0 if i == j else 0.0)) < 1e-4 for i in range(3) for j in range(3)): continue
        s2 = [sum(v * v for v in r) for r in R]
        if min(s2) < 1e-8: continue
        loc = lambda v: tuple(sum(v[k] * R[a][k] for k in range(3)) / s2[a] for a in range(3))   # world offset -> local (R^-1)
        def nrm(v):
            l_ = [sum(v[k] * R[a][k] for k in range(3)) for a in range(3)]; d = math.sqrt(sum(x * x for x in l_)) or 1.0
            return tuple(x / d for x in l_)
        if not _quad_block_ok(b, off, off + size): continue           # not plain quad nodes: leave it alone
        p = off; end = off + size; ok = True
        while p + 20 <= end:
            a, cnt = struct.unpack_from('<hh', b, p)
            if a < 0 or cnt <= 0 or p + 20 + 100 * cnt > end: break
            xs = []; zs = []
            for q in range(cnt):
                qo = p + 20 + q * 100
                use = [loc(v) for v in _used(b, qo)]                  # bounds from the real corners only (triangles)
                for i in range(4): struct.pack_into('<3f', b, qo + 24 + 12 * i, *loc(struct.unpack_from('<3f', b, qo + 24 + 12 * i)))
                for k in range(2): struct.pack_into('<3f', b, qo + 72 + 12 * k, *nrm(struct.unpack_from('<3f', b, qo + 72 + 12 * k)))
                vs = use
                bx = [min(v[0] for v in vs), max(v[0] for v in vs), min(v[1] for v in vs), max(v[1] for v in vs),
                      min(v[2] for v in vs), max(v[2] for v in vs)]
                struct.pack_into('<6f', b, qo, *bx); xs += bx[0:2]; zs += bx[4:6]
            struct.pack_into('<4f', b, p + 4, min(xs), max(xs), min(zs), max(zs))
            p += 20 + 100 * cnt
        n += 1
    return bytes(b), n

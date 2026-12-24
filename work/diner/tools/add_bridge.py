"""Add the Cantina-island bridge's loading zone to the hub (area 176, levels\\map\\map).

usage: python add_bridge.py <map.psc> <map.ter> <map.txt> <out dir> [--x X] [--z Z] [--len L] [--width W] [--yaw DEG]
                                [--fence H] [--door-at U] [--walls "x0,z0,x1,z1,h,ix,iz;..."]
  writes <out>/map.psc, map.ter, map.txt (inputs untouched).

What it adds (positions are a PROPOSAL until confirmed: default = east tip of the island, x~68 z~0, heading +x):
  * map.ter : one new collision group, a flat walkable deck from the island edge across the pit (flags 0x30000,
              the same as the island's own flat floor quads). Group count stays well under maxterlist (256).
  * map.psc : spline "door_bridge" (8 points like every hub door: 4-point trigger plane + 4 arrival points) at the
              deck's far end. NTBL gets the name (fits in the chunk's padding); SST0 grows by one record.
  * map.txt : door_start spline="door_bridge" level="map" 1_way door_end. fr_mode.c intercepts this door
              by name, so the level= target only has to parse.
Visible bridge geometry (DISP mesh) is NOT added here yet; see README "Bridge visuals".
"""
import math, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'LSW1-PSP', 'tools'))
import nu20, terfix, disp, exact

DOOR = b'door_bridge'
TRIGGER_IN = 0.35          # trigger plane distance from the island edge along the walkway
FLAT_FLAGS = 0x30000


def opt(name, default):
    return float(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def frame(x, z, yaw):
    c, s = exact.cos(exact.radians(yaw)), exact.sin(exact.radians(yaw))
    return lambda u, v, y=0.0: (x + u * c - v * s, y, z + u * s + v * c)   # u along the bridge, v across


def quad(p0, p1, p2, p3):
    """100-byte quad: bbox(minx,maxx,miny,maxy,minz,maxz), v0..v3, two normals, flags. Two triangles (v0,v1,v2)
    and (v1? see island quads: shared edge v1-v2), flat => both normals +y."""
    vs = (p0, p1, p2, p3)
    xs, ys, zs = [p[0] for p in vs], [p[1] for p in vs], [p[2] for p in vs]
    b = struct.pack('<6f', min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
    b += b''.join(struct.pack('<3f', *p) for p in vs)
    b += struct.pack('<6f', 0, 1, 0, 0, 1, 0) + struct.pack('<I', FLAT_FLAGS)
    assert len(b) == 100
    return b


WALL_FLAGS = 0x3020000      # the hub's own vertical wall quads


def wall_quad(a, b, height, inward):
    """vertical quad from ground points a to b, up to height: the hub's wall layout (v0 a low, v1 a high, v2 b low,
    v3 b high; normal = (v2-v0) x (v1-v0)), turned so the normal faces `inward` (a point on the deck)"""
    def sub(p, q): return [p[i] - q[i] for i in range(3)]
    def cross(p, q): return [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]]
    def up(p): return (p[0], p[1] + height, p[2])
    v = [a, up(a), b, up(b)]
    nrm = cross(sub(v[2], v[0]), sub(v[1], v[0]))
    if sum(nrm[i] * (inward[i] - a[i]) for i in range(3)) < 0:
        a, b = b, a; v = [a, up(a), b, up(b)]; nrm = cross(sub(v[2], v[0]), sub(v[1], v[0]))
    ln = math.sqrt(sum(x * x for x in nrm)); nrm = [x / ln for x in nrm]
    xs, ys, zs = [p[0] for p in v], [p[1] for p in v], [p[2] for p in v]
    q = struct.pack('<6f', min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
    q += b''.join(struct.pack('<3f', *p) for p in v) + struct.pack('<6f', *(nrm + nrm)) + struct.pack('<I', WALL_FLAGS)
    assert len(q) == 100
    return q


def deck_group(F, length, width, step=1.0, fence=0.0, walls=()):
    qs = []; n = max(1, int(math.ceil(length / step))); h = width / 2
    for i in range(n):
        u0, u1 = length * i / n, length * (i + 1) / n
        # same vertex order as the island's flat quads: (far,+v) (near,+v) (far,-v) (near,-v)
        qs.append(quad(F(u1, h), F(u0, h), F(u1, -h), F(u0, -h)))
    if fence > 0:       # walls along both sides and across the far end, so nobody walks off the deck (2026-12-15)
        mid = F(length / 2, 0)
        for i in range(n):
            u0, u1 = length * i / n, length * (i + 1) / n
            qs.append(wall_quad(F(u0, h), F(u1, h), fence, mid))
            qs.append(wall_quad(F(u0, -h), F(u1, -h), fence, mid))
        qs.append(wall_quad(F(length, h), F(length, -h), fence, mid))
    # extra walls (x0, z0, x1, z1, height, side x, side z): e.g. the fences at the island edge beside the bridge
    for x0, z0, x1, z1, wh, ix, iz in walls:
        y0 = F(0, 0)[1]
        qs.append(wall_quad((x0, y0, z0), (x1, y0, z1), wh, (ix, y0, iz)))
    pts = [F(u, v) for u in (0, length) for v in (-h, h)]
    for x0, z0, x1, z1, *_ in walls: pts += [(x0, 0.0, z0), (x1, 0.0, z1)]
    node = struct.pack('<hh4f', 0, len(qs), min(p[0] for p in pts), max(p[0] for p in pts),
                       min(p[2] for p in pts), max(p[2] for p in pts)) + b''.join(qs)
    return [node]


def add_ter(ter, F, length, width, host=None, fence=0.0, walls=()):
    """Add the deck as one more node of an existing STATIC terrain group (default: the static group whose bounds
    are nearest the deck = the island tip, group 203 in the hub).

    .ter layout (BOOT 0x55874): u32 @0 = HALFWORD offset of the group directory (hub 0x346d0*2 = 0x68da0, inside the
    tail).  Directory: one 0x34-byte entry per data block, in file order {+0 s16 count (first entry only),
    +4 u32 size in halfwords, +8 f32 pos[3], +0x14 s16 type (0 static group, 1 platform group at pos/instance,
    2 MARK block), +0x16 s16 instance, ...}.  The loader walks the data ONLY through the directory, so a group
    that is just appended (first version) is never loaded: no collision, and the stale header word made the
    players invisible.  Growing an existing static group keeps the group count and every index unchanged."""
    hdr, groups, tail = terfix.parse(ter)
    d = hdr * 2; n = struct.unpack_from('<h', ter, d)[0]
    ents = [ter[d + i * 0x34:d + i * 0x34 + 0x34] for i in range(n)]
    gidx = [i for i, e in enumerate(ents) if struct.unpack_from('<h', e, 0x14)[0] in (0, 1)]
    if len(gidx) != len(groups) or gidx != list(range(len(groups))):
        raise SystemExit('ter: directory does not map 1:1 onto the %d groups' % len(groups))
    deck = deck_group(F, length, width, fence=fence, walls=walls)[0]
    _, _, x0, x1, z0, z1 = struct.unpack_from('<hh4f', deck)
    if host is None:
        best = None
        for i, g in enumerate(groups):
            if struct.unpack_from('<h', ents[i], 0x14)[0] != 0: continue       # static groups only
            bb = [struct.unpack_from('<hh4f', nd)[2:] for nd in g]
            gx0, gx1 = min(b[0] for b in bb), max(b[1] for b in bb); gz0, gz1 = min(b[2] for b in bb), max(b[3] for b in bb)
            dist = max(0, gx0 - x1, x0 - gx1) + max(0, gz0 - z1, z0 - gz1)
            if best is None or dist < best[0]: best = (dist, i)
        host = best[1]
    if struct.unpack_from('<h', ents[host], 0x14)[0] != 0: raise SystemExit('ter: group %d is not static' % host)
    groups[host] = groups[host] + [deck]
    e = bytearray(ents[host]); struct.pack_into('<I', e, 4, struct.unpack_from('<I', e, 4)[0] + len(deck) // 2)
    out = bytearray(terfix.build(hdr, groups, tail))
    delta = len(out) - len(ter); assert delta == len(deck) and delta % 2 == 0
    nd = d + delta
    struct.pack_into('<I', out, 0, nd // 2)                       # header word moves with the directory
    out[nd + host * 0x34:nd + host * 0x34 + 0x34] = e              # host entry: size += deck node
    # check: walking the directory reaches it exactly, and every block other than the host is byte identical
    pos = 4
    for i in range(n):
        sz = struct.unpack_from('<I', out, nd + i * 0x34 + 4)[0] * 2
        if i != host and out[pos:pos + sz] != ter[pos - (delta if i > host else 0):pos - (delta if i > host else 0) + sz]:
            raise SystemExit('ter: block %d moved wrongly' % i)
        pos += sz
    assert pos == nd, (hex(pos), hex(nd))
    print('  ter: deck node added to static group %d (directory entry size +%d bytes, header 0x%x -> 0x%x)'
          % (host, len(deck), hdr, nd // 2))
    return bytes(out)


def extend_outline(ter, x0, x1, za, zb, door_x, margin=0.02):
    """Hub island outline (the first MARK block of the .ter: u32 0x12345678, u32 n, n points x,y,z: a closed loop
    players cannot leave).  The y slots hold bounding boxes, one per run of 16 points (xmin, xmax, zmin, zmax in the
    y of the run's first four points), and 2^31 at the start of a short last run.  The stock loop crosses the bridge
    at x 69.44, so players stopped there, short of a door further out (2026-12-15).
    The loop edge crossing the deck's side lines z = za and z = zb (just outside the side walls) is pushed out to the
    deck's far end x1: its two ends move to (x1, za) and (x1, zb).  Same point count and block size; the boxes of the
    runs holding the moved points are recomputed (the stock boxes are checked against the same rule first).
    Only when the door (x door_x) lies beyond the loop: a door the players reach inside it (the default deck, door
    TRIGGER_IN along it) needs no change, and the map is returned as it is."""
    hdr, groups, tail = terfix.parse(ter)
    d = hdr * 2; n = struct.unpack_from('<h', ter, d)[0]
    pos = 4; sz = None
    for i in range(n):
        sz = struct.unpack_from('<I', ter, d + i * 0x34 + 4)[0] * 2
        if struct.unpack_from('<h', ter, d + i * 0x34 + 0x14)[0] == 2: break
        pos += sz
    assert struct.unpack_from('<I', ter, pos)[0] == 0x12345678
    cnt = struct.unpack_from('<I', ter, pos + 4)[0]; assert 8 + 12 * cnt == sz
    P = [list(struct.unpack_from('<3f', ter, pos + 8 + 12 * j)) for j in range(cnt)]
    def boxes(P):
        out = []
        for c in range(0, cnt, 16):
            run = P[c:c + 16]
            if len(run) >= 4:
                xs = [p[0] for p in run]; zs = [p[2] for p in run]
                out.append((c, (min(xs), max(xs), min(zs), max(zs))))
        return out
    for c, bx in boxes(P):                                   # the convention, on the stock data
        assert all(abs(P[c + k][1] - bx[k]) < 1e-3 for k in range(4)), 'outline: run %d box is not %s' % (c, bx)
    za, zb = za + margin, zb - margin                       # za > zb
    def cross(z):
        best = None
        for j in range(cnt - 1):
            (ax, az), (bx_, bz) = (P[j][0], P[j][2]), (P[j + 1][0], P[j + 1][2])
            if (az - z) * (bz - z) > 0 or az == bz: continue
            x = ax + (bx_ - ax) * (z - az) / (bz - az)
            if x0 - 3 <= x <= x1 and (best is None or abs(x - x0) < abs(best[1] - x0)): best = (j, x)
        assert best, 'outline: no edge crosses z=%.2f near x=%.2f' % (z, x0)
        return best
    (ja, xa), (jb, xb) = cross(za), cross(zb)
    if door_x + margin < min(xa, xb):
        print('  island outline: unchanged (the door at x %.2f is inside it, crossed at x %.2f / %.2f)' % (door_x, xa, xb))
        return ter
    assert abs(ja - jb) == 1, 'outline: the side lines cross edges %d and %d, not two neighbours' % (ja, jb)
    j = max(ja, jb)                                         # edge j..j+1 lies between the side lines: move its ends
    zs_new = (za, zb) if ja < jb else (zb, za)
    old = [(P[j][0], P[j][2]), (P[j + 1][0], P[j + 1][2])]
    assert 0 < j and j + 1 < cnt - 1
    P[j][0], P[j][2] = x1 + margin, zs_new[0]
    P[j + 1][0], P[j + 1][2] = x1 + margin, zs_new[1]
    for c, bx in boxes(P):
        for k in range(4): P[c + k][1] = bx[k]
    blk = struct.pack('<II', 0x12345678, cnt) + b''.join(struct.pack('<3f', *p) for p in P)
    assert len(blk) == sz
    print('  island outline: points %d, %d (%.2f, %.2f) (%.2f, %.2f) -> (%.2f, %.2f) (%.2f, %.2f)'
          % (j, j + 1, old[0][0], old[0][1], old[1][0], old[1][1], P[j][0], P[j][2], P[j + 1][0], P[j + 1][2]))
    return ter[:pos] + blk + ter[pos + sz:]


def add_psc(psc, F, length, width, door_at=None):
    c, end = nu20.chunks(psc); ch = {t: (p, s) for t, p, s in c}
    np_, ns = ch['NTBL']; nlen = struct.unpack_from('<I', psc, np_ + 8)[0]
    names = psc[np_ + 12:np_ + 12 + nlen]
    if b'\0' + DOOR + b'\0' in b'\0' + names: raise SystemExit('psc already has door_bridge')
    name_off = nlen
    nlen2 = nlen + len(DOOR) + 1
    if 12 + nlen2 > ns: raise SystemExit('NTBL padding too small (%d free)' % (ns - 12 - nlen))
    b = bytearray(psc)
    b[np_ + 12 + nlen:np_ + 12 + nlen2] = DOOR + b'\0'
    struct.pack_into('<I', b, np_ + 8, nlen2)
    sp, ss = ch['SST0']
    cnt, dsz = struct.unpack_from('<II', b, sp + 8)
    # the transition fires right after the player steps onto the walkway (far end stays just out of view)
    h = width / 2 - 0.02; u = min(TRIGGER_IN if door_at is None else door_at, length - 0.1)
    # Point order sets the plane normal. The door is 1_way, and LSW2 fires a 1_way door only when the player goes
    # from the normal's negative side to its positive side (BOOT 0x12debc): this order fires it when walking OUT
    # onto the walkway (the first version's order fired only when walking back toward the island).
    plane = [F(u, h, -0.02), F(u, h, 0.55), F(u, -h, 0.55), F(u, -h, -0.02)]
    arrive = [F(-0.6, -0.15), F(-0.6, 0.15), F(-0.9, -0.15), F(-0.9, 0.15)]   # unused (1-way), on the island
    rec = struct.pack('<HHI', 8, 0xc, name_off) + b''.join(struct.pack('<3f', *p) for p in plane + arrive)
    body = bytes(b[sp + 16:sp + 16 + dsz]) + rec          # SST0 = tag, size, count, datasize, records
    size = 16 + len(body); size += (-size) % 16
    sst = b'SST0' + struct.pack('<III', size, cnt + 1, len(body)) + body
    sst += bytes(size - len(sst))
    out = nu20.replace_chunk(bytes(b), 'SST0', sst)
    return fix_disp_cross(out, ch['DISP'][0])


def fix_disp_cross(b, old_dp):
    """SST0 sits before DISP, so growing it moves DISP. DISP's own pointers are chunk-relative, but two sets point
    into OTHER chunks with self-relative offsets: the master list's 0x80 records (-> MS00 materials) and each
    special's name (+0xb4 -> NTBL). Shift both back so they still reach the same file positions."""
    dp, ds = {t: (p, s) for t, p, s in nu20.chunks(b)[0]}['DISP']; delta = dp - old_dp
    if not delta: return b
    b = bytearray(b); d0 = dp
    def i32(o): return struct.unpack_from('<i', b, o)[0]
    n80 = 0
    for r in disp.records(bytes(b[d0:d0 + ds])):
        if r['type'] != 0x80 or r['tgt'] is None: continue
        a = d0 + r['at']; v = (b[a + 2] << 24) | (b[a + 6] << 16) | (b[a + 5] << 8) | b[a + 4]
        v = (v - delta) & 0xffffffff
        b[a + 2], b[a + 6], b[a + 5], b[a + 4] = v >> 24, (v >> 16) & 0xff, (v >> 8) & 0xff, v & 0xff; n80 += 1
    ns = struct.unpack_from('<I', b, d0 + 8 + 0x6c)[0]; sp = d0 + 8 + 0x70 + i32(d0 + 8 + 0x70)
    for i in range(ns):
        fo = sp + i * 0xd0 + 0xb4
        if i32(fo): struct.pack_into('<i', b, fo, i32(fo) - delta)
    print('  DISP moved %+d bytes: %d material calls and %d special names re-pointed' % (delta, n80, ns))
    return bytes(b)


def add_txt(txt):
    t = txt.decode('latin-1')
    if 'door_bridge' in t: raise SystemExit('map.txt already has door_bridge')
    # level="map" (the hub itself), like the hub's own doors: a door whose target is another LEVEL is only active
    # once that level is unlocked (BOOT 0x12debc, door +0x85/+0x86), so "MosEisley_A" did nothing on a new game.
    # fr_mode.c's door hook catches door_bridge by name and sends the player to Mos Eisley A in FR mode.
    rec = '\r\ndoor_start\r\n\tspline="door_bridge"\r\n\tlevel="map"\r\n\t1_way\r\ndoor_end\r\n'
    k = t.find('///////////////doors')
    if k < 0: raise SystemExit('map.txt: doors section not found')
    k = t.find('\n', k) + 1
    return (t[:k] + rec + t[k:]).encode('latin-1')


def main():
    args = sys.argv[1:]; pos = []; i = 0
    while i < len(args):
        if args[i].startswith('--'): i += 2; continue
        pos.append(args[i]); i += 1
    if len(pos) != 4: raise SystemExit(__doc__)
    psc, ter, txt, out = pos
    F = frame(opt('--x', 67.75), opt('--z', -1.65), opt('--yaw', 0.0))
    L, W = opt('--len', 1.88), opt('--width', 0.56)     # Endor A walkway bridge_01 laid flat (the chosen model)
    fence = opt('--fence', 0.0)                         # wall height along both sides and the far end (0: none)
    door_at = opt('--door-at', None) if '--door-at' in sys.argv else None   # distance of the door along the deck
    # --walls "x0,z0,x1,z1,height,ix,iz;...": walls from (x0,z0) to (x1,z1), facing the point (ix,iz)
    walls = [tuple(float(v) for v in w.split(',')) for w in sys.argv[sys.argv.index('--walls') + 1].split(';')
             if w.strip()] if '--walls' in sys.argv else []
    os.makedirs(out, exist_ok=True)
    tb = add_ter(open(ter, 'rb').read(), F, L, W, fence=fence, walls=walls)
    door_x = F(min(TRIGGER_IN if door_at is None else door_at, L - 0.1), 0)[0]   # as add_psc places it
    if opt('--yaw', 0.0) == 0: tb = extend_outline(tb, F(0, 0)[0], F(L, 0)[0], F(0, W / 2)[2], F(0, -W / 2)[2], door_x)
    open(os.path.join(out, 'map.ter'), 'wb').write(tb)
    open(os.path.join(out, 'map.psc'), 'wb').write(add_psc(open(psc, 'rb').read(), F, L, W, door_at))
    open(os.path.join(out, 'map.txt'), 'wb').write(add_txt(open(txt, 'rb').read()))
    print('bridge: deck %.2f x %.2f from (%.2f, %.2f) yaw %.0f -> %s' % (L, W, opt('--x', 67.75), opt('--z', -1.65), opt('--yaw', 0.0), out))


if __name__ == '__main__':
    main()

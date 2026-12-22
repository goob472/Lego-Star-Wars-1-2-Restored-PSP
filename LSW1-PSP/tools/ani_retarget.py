"""Retarget an LSW1 .ani (version 2) onto an LSW2 skeleton (issue #182).

A few LSW1 animations have no LSW2 version for the LSW2 character that stands in for the LSW1 one (the stormtrooper's
walkbackwards, the rebel trooper's forcepushed, Leia's idle2). LSW2's engine still plays version-2 .ani files, but it
reads their bone records by index, and the LSW2 skeletons differ from LSW1's:
  - the legs hang under upperTorso instead of the root (upperTorso has no rest rotation and no animated rotation);
  - elbowLength sits between elbow and hand, a weapon bone under each hand, a visor under the rebel trooper's head;
  - the head (and Leia's hair) has another rest rotation J;
  - LSW1's helmet and Leia's fourth hair bone are gone.

File layout: header 0x24 bytes (+0x10 u16 bone count; +0x18 / +0x1c / +0x20 tagged pointers to the records, the
channel flags and the bone flags), then 9 channel words per bone (tx ty tz rx ry rz sx sy sz: a float, or a tagged
pointer to a key block), 9 channel flag bytes per bone (0 constant, 1 float keys, 2 quantized keys), one flag byte
per bone, then the key blocks. Tagged pointer = (file tag & 0xffff0000) + file offset + 0x20 (so files stay under
64 KB). Whether a channel is keyed is its flag byte (PSP 0x1b13c passes it to 0x1a9b8: jump table 0x21bb48).
  float keys (flag 1, 0x1ab74): see the end of this note; quantized keys (flag 2, 0x1ae48): 3 pointers (key-frame bits,
  bucket table, data), slope scale and value scale floats, 4-byte keys (s16 q, s8 slope, u8 frame): value = q * value
  scale, slope = slope byte * slope scale per frame, Hermite as the float keys; then the bits (bit = frame) and the
  bucket table.
Bone flag bits: 0x01 a rotation channel is not zero, 0x02 set on every bone LSW1's files have, 0x20 the bone's rest
rotation J is applied
(PSP 0x1b4b8 -> 0xf9e4; set on exactly the bones whose J is not the identity).

Engine pose (PSP 0x1afa4): local = E * J * T with row vectors, E = Rx * Ry * Rz built from the rotation channels
(0xf8b8), J the skeleton record's 3x3 (0xf9e4 multiplies E by J, checked in the emulator), T the translation channels
in the parent's frame; world = local * parent world (GAMEK_mul 0xfab4).

The mesh follows bone b by inverse(rest world) * world. Keeping that the same for every bone gives, with G = J * G of
the parent (the rest world rotation): E2 = C * E1 * C^-1, C = G2 * G1^T. C is a quarter or half turn for the head and
the hair, and a 6.5-degree turn for the hands (LSW2's inserted elbowLength has that rest rotation). Constant rotations
are turned exactly; when C is an axis permutation that keeps the x, y, z order or only one axis moves, each channel
moves to its new axis with its sign (exact, the key blocks are kept); otherwise the bone's rotation is resampled at
every frame into new float key blocks (exact at the frames, both key kinds read as the engine's Hermite curves).
Translations keep their offset from the rest pose: the LSW2 rest offset (the inverse-bind offset in the parent's
frame, z negated) minus LSW1's, the legs less upperTorso's constant, the hands measured from the end of elbowLength.
The offset is added to the values (a quantized block that needs one is rewritten as float keys at the same frames);
a keyed translation under the turned elbowLength keeps its axes (off by its distance from rest times 6.5 degrees).
Float key blocks: 3 pointers (key-frame bits, bucket table, first key), keys of 4 floats (time, 1 / time to the next
key, value, slope), one bit per frame (bit = time - 1), then one u16 per 32 frames: the number of keys before it.
"""
import struct

U = lambda b, o: struct.unpack_from('<I', b, o)[0]
f32 = lambda v: struct.unpack('<f', struct.pack('<I', v))[0]
u32 = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]


def _mm(a, b): return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]
def _tr(a): return [list(x) for x in zip(*a)]
def _ident(a, eps=1e-3): return all(abs(a[r][c] - (r == c)) < eps for r in range(3) for c in range(3))


def skeleton(g):
    """names (lower case), parents, J rows, rest rotations G, rest offsets in animation space"""
    import ghg2phg
    bo, n = U(g, 0x1c), U(g, 0x18)
    names = [x.split('|')[-1].lower() for x in ghg2phg.bone_names(g)]
    par = [U(g, bo + i * 0x60 + 0x50) & 0xff for i in range(n)]
    J = [[list(struct.unpack_from('<3f', g, bo + i * 0x60 + 16 * r)) for r in range(3)] for i in range(n)]
    G = []
    for i in range(n): G.append(_mm(J[i], G[par[i]]) if par[i] != 0xff else J[i])
    B = [ghg2phg.bind_matrix(g, i) for i in range(n)]
    rest = []
    for i in range(n):
        p = par[i]
        if p == 0xff: rest.append([0.0, 0.0, 0.0]); continue
        ow = [B[i][1][k] - B[p][1][k] for k in range(3)]
        ol = [sum(ow[k] * B[p][0][c][k] for k in range(3)) for c in range(3)]
        rest.append([ol[0], ol[1], -ol[2]])
    return dict(names=names, par=par, J=J, G=G, rest=rest)


def euler(x, y, z):
    """PSP 0xf8b8: rows of Rx * Ry * Rz (row vectors)"""
    import math
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    return [[cy * cz, cy * sz, -sy], [sx * sy * cz - cx * sz, sx * sy * sz + cx * cz, sx * cy],
            [cx * sy * cz + sx * sz, cx * sy * sz - sx * cz, cx * cy]]


def axis_map(C):
    """signed axis permutation C -> [(target channel, sign)] for source channels x, y, z"""
    out = []
    for k in range(3):
        col = [C[r][k] for r in range(3)]
        r = max(range(3), key=lambda i: abs(col[i]))
        if abs(abs(col[r]) - 1) > 1e-3 or any(abs(col[i]) > 1e-3 for i in range(3) if i != r):
            raise ValueError('rest rotations differ by a turn that is not a quarter turn')
        out.append((r, 1 if col[r] > 0 else -1))
    if sorted(t for t, _ in out) != [0, 1, 2]: raise ValueError('not a permutation')
    P = [[0.0] * 3 for _ in range(3)]
    for k, (t, s) in enumerate(out): P[t][k] = float(s)
    for k, (t, s) in enumerate(out):                  # one moving axis: E2 must be P * E1 * P^T exactly
        a = [0.0, 0.0, 0.0]; a[k] = 0.7; b = [0.0, 0.0, 0.0]; b[t] = 0.7 * s
        want = _mm(_mm(P, euler(*a)), _tr(P)); got = euler(*b)
        assert max(abs(want[i][j] - got[i][j]) for i in range(3) for j in range(3)) < 1e-6, (C, k)
    return out


def decompose(E, near):
    """x, y, z with Rx * Ry * Rz = E, each nearest the angle in near (no jumps of a full turn)"""
    import math
    y = math.asin(max(-1.0, min(1.0, -E[0][2])))
    x, z = math.atan2(E[1][2], E[2][2]), math.atan2(E[0][1], E[0][0])
    fix = lambda v, n: v + 2 * math.pi * round((n - v) / (2 * math.pi))
    return [fix(x, near[0]), fix(y, near[1]), fix(z, near[2])]


def keys_of(a, w, kind):
    """[(frame, value, slope per frame)] of a key block (the channel word w, flag kind): float keys (PSP 0x1ab74) are
    time = frame + 1, value, slope; quantized keys (0x1ae48) are s16 q, s8 slope, u8 frame, value = q * value scale
    (data +4), slope = slope byte * slope scale (data +0)"""
    o = (w & 0xffff) - 0x20; p = [(U(a, o + 4 * j) & 0xffff) - 0x20 for j in range(3)]
    if kind == 1:
        return [(t - 1, v, s) for q in range(p[2], p[0], 16) for t, _, v, s in [struct.unpack_from('<4f', a, q)]]
    if kind == 2:
        ss, vs = struct.unpack_from('<2f', a, p[2])
        return [(fr, q * vs, sb * ss) for o2 in range(p[2] + 8, p[0], 4) for q, sb, fr in [struct.unpack_from('<hbB', a, o2)]]
    raise ValueError('channel kind %d' % kind)


def channel(a, w, kind):
    """(value at frame f, last frame) of a channel word with its flag: a constant, or Hermite curves between the keys
    (both kinds, slopes per frame)"""
    if not kind: v = f32(w); return (lambda f: v), 0
    keys = keys_of(a, w, kind)

    def ev(f):
        if f <= keys[0][0]: return keys[0][1]
        for (t0, v0, s0), (t1, v1, s1) in zip(keys, keys[1:]):
            if f > t1: continue
            dt = t1 - t0; u = (f - t0) / dt
            return ((2 * u ** 3 - 3 * u ** 2 + 1) * v0 + (u ** 3 - 2 * u ** 2 + u) * s0 * dt
                    + (3 * u ** 2 - 2 * u ** 3) * v1 + (u ** 3 - u ** 2) * s1 * dt)
        return keys[-1][1]
    return ev, int(round(keys[-1][0]))


def float_block(keys, tag, pos):
    """a float key block of keys [(frame, value, slope)], placed at file offset pos"""
    n = len(keys); W = int(keys[-1][0]) // 32 + 1
    kp, bits, tab = pos + 12, pos + 12 + 16 * n, pos + 12 + 16 * n + 4 * W
    out = struct.pack('<3I', tag + bits + 0x20, tag + tab + 0x20, tag + kp + 0x20)
    for i, (f, v, s) in enumerate(keys):
        out += struct.pack('<4f', f + 1.0, 1.0 / (keys[i + 1][0] - f) if i < n - 1 else 0.0, v, s)
    words = [0] * W
    for f, _, _ in keys: words[int(f) // 32] |= 1 << (int(f) % 32)
    out += b''.join(struct.pack('<I', x) for x in words)
    out += struct.pack('<%dH' % W, *[sum(1 for f, _, _ in keys if f < 32 * b) for b in range(W)])
    return out + b'\0' * (-len(out) % 4)


def retarget(a, g1, g2, log=None):
    s1, s2 = skeleton(g1), skeleton(g2)
    assert U(a, 0) == 2, 'not a version 2 .ani'
    tag = U(a, 4) & 0xffff0000
    assert len(a) < 0x10000 - 0x20, 'over 64 KB: tagged pointers carry into the tag'
    off = lambda w: (w & 0xffff) - 0x20
    nb = struct.unpack_from('<H', a, 0x10)[0]
    if nb != len(s1['names']): raise ValueError('%d bones, the LSW1 skeleton has %d' % (nb, len(s1['names'])))
    rec0, cf0, bf0 = off(U(a, 0x18)), off(U(a, 0x1c)), off(U(a, 0x20))
    assert (rec0, cf0, bf0) == (0x24, 0x24 + 36 * nb, 0x24 + 45 * nb), 'unexpected layout'
    d0 = (bf0 + nb + 3) & ~3
    recs = [[U(a, rec0 + 36 * i + 4 * k) for k in range(9)] for i in range(nb)]
    chf = [list(a[cf0 + 9 * i:cf0 + 9 * i + 9]) for i in range(nb)]
    bfl = list(a[bf0:bf0 + nb])
    n1, n2 = s1['names'], s2['names']
    const = lambda i, k: None if chf[i][k] else f32(recs[i][k])  # keyed or not: the flag bytes, as the engine reads them

    out_rec, out_cf, out_bf, edits = [], [], [], {}      # edits: block offset -> (sign, add), every kept block
    for j, n in enumerate(n2):
        J2 = s2['J'][j]
        p2 = s2['par'][j]
        if n not in n1:                                  # inserted: rest pose
            out_rec.append([u32(x) for x in s2['rest'][j]] + [0] * 3 + [u32(1.0)] * 3)
            out_cf.append([0] * 9); out_bf.append(0x02 | (0 if _ident(J2) else 0x20)); continue
        i = n1.index(n); w = list(recs[i]); cf = list(chf[i]); sign = [1] * 9
        C = _mm(s2['G'][j], _tr(s1['G'][i]))
        if not _ident(C):
            try: m = axis_map(C)
            except ValueError: m = None
            if m:
                C = [[0.0] * 3 for _ in range(3)]
                for k, (t, s) in enumerate(m): C[t][k] = float(s)
            moving = [k for k in (3, 4, 5) if recs[i][k] & 0x7fffffff]
            keyed = [k for k in (3, 4, 5) if chf[i][k]]
            if not keyed:                                # constant: exact
                E = _mm(_mm(C, euler(*[f32(recs[i][k]) for k in (3, 4, 5)])), _tr(C))
                w[3:6], cf[3:6] = [u32(x) for x in decompose(E, [f32(recs[i][k]) for k in (3, 4, 5)])], [0] * 3
                if log: log('  %s: constant rotation turned' % n)
            elif m and (len(moving) <= 1 or [t for t, _ in m] == [0, 1, 2]):   # same order: channels move, exact
                w[3:6], cf[3:6], sign[3:6] = [None] * 3, [None] * 3, [None] * 3
                for k, (t, s) in enumerate(m):
                    w[3 + t], cf[3 + t], sign[3 + t] = recs[i][3 + k], chf[i][3 + k], s
                if log: log('  %s: rotation channels %s' % (n, ' '.join('xyz'[k] + '->' + '-+'[s > 0] + 'xyz'[t]
                                                                        for k, (t, s) in enumerate(m))))
            else:                                        # resampled at every frame
                ev = [channel(a, recs[i][k], chf[i][k]) for k in (3, 4, 5)]
                last = max(e[1] for e in ev)
                at = lambda t, near: decompose(_mm(_mm(C, euler(*[e[0](t) for e in ev])), _tr(C)), near)
                rows, slopes = [], []
                for fr in range(last + 1):
                    r = at(fr, rows[-1] if rows else [e[0](0) for e in ev])
                    lo, hi = at(fr - 0.05, r), at(fr + 0.05, r)        # the slope of the turned curve itself
                    rows.append(r); slopes.append([(hi[k] - lo[k]) / 0.1 for k in range(3)])
                for k in range(3):
                    vals = [r[k] for r in rows]
                    if max(vals) - min(vals) < 1e-7: w[3 + k], cf[3 + k] = u32(vals[0]), 0
                    else: w[3 + k], cf[3 + k] = ('new', [(f, vals[f], slopes[f][k]) for f in range(len(vals))]), 1
                if log: log('  %s: rotation resampled at %d frames' % (n, last + 1))
        # translation offset from the rest pose
        pn2 = n2[p2] if p2 != 0xff else None
        p1 = s1['par'][i]; pn1 = n1[p1] if p1 != 0xff else None
        if pn2 == pn1:
            d = [s2['rest'][j][k] - s1['rest'][i][k] for k in range(3)]
        elif pn2 in n1 and s1['par'][n1.index(pn2)] == p1:   # moved under a sibling (legs under upperTorso)
            q = n1.index(pn2)
            if any(const(q, k) is None for k in range(6)) or any(abs(const(q, k)) > 1e-6 for k in (3, 4, 5)):
                raise ValueError('%s moves under %s, which this animation moves' % (n, pn2))
            d = [-const(q, k) for k in range(3)]
        elif pn2 not in n1 and s2['par'][p2] != 0xff and n2[s2['par'][p2]] == pn1:   # under an inserted bone
            x = p2; Jx = s2['J'][x]
            comb = [s2['rest'][x][c] + sum(s2['rest'][j][k] * Jx[k][c] for k in range(3)) for c in range(3)]
            d = [s2['rest'][j][k] - comb[k] for k in range(3)]
        else:
            raise ValueError('%s: parent %s in LSW2, %s in LSW1' % (n, pn2, pn1))
        for k in range(9):
            add = d[k] if k < 3 else 0.0
            if abs(add) <= 1e-7: add = 0.0
            if isinstance(w[k], tuple): continue                 # new
            if not cf[k]:
                if sign[k] != 1 or add: w[k] = u32(f32(w[k]) * sign[k] + add)   # (untouched keeps -0.0)
            elif cf[k] == 2 and add:                             # quantized + offset: rewritten as float keys
                w[k], cf[k] = ('new', [(f, v * sign[k] + add, sl * sign[k]) for f, v, sl in keys_of(a, w[k], 2)]), 1
            else:
                o = off(w[k]); e = (sign[k], add)
                if edits.get(o, e) != e: raise ValueError('key block 0x%x shared by channels with different edits' % o)
                edits[o] = e
        rot = any(isinstance(w[k], tuple) or cf[k] or w[k] & 0x7fffffff for k in (3, 4, 5))
        out_rec.append(w); out_cf.append(cf)
        out_bf.append((bfl[i] & ~0x21) | (0x01 if rot else 0) | (0 if _ident(J2) else 0x20))

    nb2 = len(n2)
    cf2, bf2 = 0x24 + 36 * nb2, 0x24 + 45 * nb2
    d2 = (bf2 + nb2 + 3) & ~3
    d2 += (d0 - d2) % 16                                 # keep the data's 16-byte alignment
    delta = d2 - d0
    blocks = {off(recs[i][k]) for i in range(nb) for k in range(9) if chf[i][k]}
    data = bytearray(a[d0:])
    for o in blocks:                                     # each key block's 3 pointers move with the data
        for q in range(3): struct.pack_into('<I', data, o - d0 + 4 * q, U(a, o + 4 * q) + delta)
    for o, (s, add) in edits.items():
        if (s, add) == (1, 0.0): continue
        b = o - d0; p = [U(a, o + 4 * k) for k in range(3)]
        first, last = off(p[2]), off(p[0])
        kind = {chf[i][k] for i in range(nb) for k in range(9) if chf[i][k] and off(recs[i][k]) == o}
        if kind == {1}:
            for q in range(first, last, 16):              # the keys end where the key-frame bits start
                v, sl = struct.unpack_from('<2f', a, q + 8)
                struct.pack_into('<2f', data, q + 8 - d0, v * s + add, sl * s)
        elif kind == {2} and not add:                      # slope scale and value scale
            ss, vs = struct.unpack_from('<2f', a, first)
            struct.pack_into('<2f', data, first - d0, ss * s, vs * s)
        else:
            raise ValueError('key block 0x%x: channel kinds %s' % (o, kind))

    for r, c in zip(out_rec, out_cf):                    # new channels: float key blocks at the end
        for k in range(9):
            if isinstance(r[k], tuple):
                pos = d2 + len(data); data += float_block(r[k][1], tag, pos)
                r[k] = tag + pos + 0x20
            elif c[k]: r[k] += delta
    assert d2 + len(data) < 0x10000 - 0x20, 'too big for 16-bit tagged pointers'

    hdr = bytearray(a[:0x24])
    struct.pack_into('<H', hdr, 0x10, nb2)
    struct.pack_into('<3I', hdr, 0x18, tag + 0x24 + 0x20, tag + cf2 + 0x20, tag + bf2 + 0x20)
    body = b''.join(struct.pack('<9I', *r) for r in out_rec)
    out = bytes(hdr) + body + bytes(sum(out_cf, [])) + bytes(out_bf)
    out += b'\0' * (d2 - len(out)) + bytes(data)
    return out


if __name__ == '__main__':
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    ani, g1, g2, dst = sys.argv[1:5]
    r = retarget(open(ani, 'rb').read(), open(g1, 'rb').read(), open(g2, 'rb').read(), log=print)
    open(dst, 'wb').write(r); print('wrote %s (%d bytes)' % (dst, len(r)))

"""Poses of LSW1 scene animations (ALIB) without the game: the values of an anim's nine channels at a frame, the poses it
holds, and an instance's matrix there. Channels 0-2: offset from the instance's position; 3-5: angles; 6-8: signed scale."""
import math, struct
import numpy as np
import exact

FLT_MAX = 3.0e38


def anim_nodes(blk):
    """ALIB anim block -> [(defaults[9], {channel: [(time, value, slope, stepped)]})] per node (first element of each node;
    a node covers 32 frames)."""
    U = lambda o: struct.unpack_from('<I', blk, o)[0]
    R = lambda o: o + struct.unpack_from('<i', blk, o)[0] if U(o) else None
    out = []; arr = R(0xc)
    for i in range(U(8)):
        N = R(arr + 4 * i)
        X = R(R(N + 8)) if U(N) else None
        if X is None or blk[X + 0xc] != 9: out.append(((3.5e38,) * 9, {})); continue      # nothing in it; keeps its place
        d = struct.unpack_from('<9f', blk, R(X + 4)); C = R(X + 8); ch = {}
        for q in range(9):
            Y = R(C + 4 * q) if C is not None else None
            if Y is None: continue
            ko = R(Y + 4)
            ks = [struct.unpack_from('<4f', blk, ko + 16 * z) for z in range(U(Y + 8))]
            fl = blk[Y + 0xc]                                    # bit 0: no curve, bit 1: the nearer key instead of the last
            if ks: ch[q] = [(k[0], k[3], k[2], fl & 3 if fl & 1 else 0) for k in ks]
        out.append((d, ch))
    return out


def _val(keys, t):
    """a channel's value at frame t (PSP 0x1a7b8): a cubic through the keys with their slopes, or steps"""
    if t <= keys[0][0]: return keys[0][1]
    for (t0, v0, m0, step), (t1, v1, m1, _s) in zip(keys, keys[1:]):
        if not t0 <= t < t1: continue
        if step: return v1 if step & 2 and t - t0 > t1 - t else v0
        u, m0, m1 = (t - t0) / (t1 - t0), m0 * (t1 - t0), m1 * (t1 - t0)
        return v0 + u * (m0 + u * (3 * (v1 - v0) - 2 * m0 - m1 + u * (2 * (v0 - v1) + m0 + m1)))
    return keys[-1][1]


def _values(d, ch, t):
    v = [_val(ch[q], t) if q in ch else math.nan for q in range(9)]
    return [x if math.isfinite(x) else y if y < FLT_MAX else None for x, y in zip(v, d)]


def held_poses(nodes):
    """-> [(node, time, values[9])]: the rest pose (first key of node 0) first, then every held pose."""
    out = []
    for ni, (d, ch) in enumerate(nodes):
        if not ch: continue
        ts = sorted({k[0] for ks in ch.values() for k in ks})
        val = lambda t: _values(d, ch, t)
        for i, t in enumerate(ts):
            v = val(t)
            if i + 1 < len(ts):
                v2 = [val(ts[i + 1]), val((t + ts[i + 1]) / 2)]              # the curve between two equal keys may leave them
                if any(a is not None and b is not None and abs(a - b) > 1e-5 for w in v2 for a, b in zip(v, w)): continue
            out.append((ni, t, v))
        if not any(n[1] for n in nodes[:ni]): out.insert(0, (ni, ts[0], val(ts[0])))
    return out


def _rot(e):
    cx, sx, cy, sy, cz, sz = (f(a) for a in e for f in (exact.cos, exact.sin))
    rx = np.array([[1, 0, 0], [0, cx, sx], [0, -sx, cx]]); ry = np.array([[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]])
    rz = np.array([[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]])
    return exact.dot(exact.dot(rx, ry), rz)                  # row vectors: x first, then y, then z


def pose_matrix(m, v):
    """The matrix (4x4, row vectors) the engine makes (PSP 0x1c184, 0x31bb0) for an instance of matrix m when its anim's
    channels have the values v (None: neither keyed nor given a value). Not a change from the rest pose: scale, then the
    angles about x, y and z in this order, then the offset, the whole of it mirrored in z (0x1c3c4: LSW1's files have z the
    other way round), at the instance's position. Checked against the game's own matrices by build/test/check_anim_pose.py."""
    g = lambda q, dflt: dflt if v[q] is None or not math.isfinite(v[q]) or v[q] >= FLT_MAX else v[q]
    Z = np.diag([1.0, 1.0, -1.0]); out = np.eye(4)
    out[:3, :3] = exact.dot(exact.dot(Z * [[g(6 + i, 1.0)] for i in range(3)], _rot([g(3 + i, 0.0) for i in range(3)])), Z)
    out[3, :3] = m[3, :3] + np.array([g(0, 0.0), g(1, 0.0), -g(2, 0.0)])
    return out


def pose_at(nodes, t):
    """the nine channel values at frame t (None: neither keyed nor given a value). Every 32 frames have a node of their own
    (PSP 0x1a47c), with the keys around them. A few scale keys (Kamino_D, Jedi_B) are not a number: as if not keyed."""
    if not nodes: return [None] * 9
    d, ch = nodes[min(max(int(t) - 1 >> 5 if t > 1 else 0, 0), len(nodes) - 1)]
    return _values(d, ch, t)


def spans(nodes):
    """[(from, to, values)]: the stretches of frames in which nothing moves; the last one is open-ended. First the rest pose's
    frame; a pose that is only touched (a key between two movements) counts as a stretch of one frame."""
    ts = sorted({k[0] for _d, ch in nodes for ks in ch.values() for k in ks}); out = []
    if not ts: return out
    v = [pose_at(nodes, t) for t in ts]; mid = [pose_at(nodes, (a + b) / 2) for a, b in zip(ts, ts[1:])]
    eq = lambda a, b: all(x is None or y is None or abs(x - y) <= 1e-5 for x, y in zip(a, b))
    i = 0
    while i < len(ts):
        j = i
        while j + 1 < len(ts) and eq(v[i], v[j + 1]) and eq(v[i], mid[j]): j += 1
        out.append((-FLT_MAX if i == 0 else ts[i], FLT_MAX if j == len(ts) - 1 else ts[j], v[i])); i = j + 1
    return out

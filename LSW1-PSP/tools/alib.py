"""LSW1 PS2 ALIB (scene animation library): "ALIB", size, count, 0, then count self-relative u32 offsets (0 = none)
to anim blocks. A block holds only self-relative pointers into itself (checked by blocks()), so blocks can be
moved / dropped. Layout per anim (relocated by BOOT 0x2ff8c): +8 node count, +0xc -> node ptr array; node: +0 count,
+8 -> element ptr array; element: +4 -> defaults, +8 -> channel ptr array (u8 count @+0xc); channel: +4 -> keys."""
import struct


def blocks(a):
    """-> {anim index: (start, end)} offsets into the chunk bytes; raises if a pointer leaves its block."""
    n = struct.unpack_from('<I', a, 8)[0]
    U = lambda o: struct.unpack_from('<I', a, o)[0]
    R = lambda o: (o + struct.unpack_from('<i', a, o)[0]) if U(o) else None
    st = {k: R(0x10 + 4 * k) for k in range(n) if U(0x10 + 4 * k)}
    order = sorted(set(st.values())) + [len(a)]
    out = {}
    for k, s in st.items():
        e = order[order.index(s) + 1]; ptrs = []
        cnt = struct.unpack_from('<i', a, s + 8)[0]; arr = R(s + 0xc); ptrs.append(arr)
        for i in range(cnt):
            N = R(arr + 4 * i); ptrs.append(N)
            m = struct.unpack_from('<i', a, N)[0]; x8 = R(N + 8); ptrs.append(x8)
            for j in range(m):
                X = R(x8 + 4 * j); ptrs.append(X)
                if X is None: continue
                ptrs += [R(X + 4), R(X + 8)]
                C = R(X + 8)
                if C is None: continue
                for q in range(a[X + 0xc]):
                    Y = R(C + 4 * q)
                    if Y is not None: ptrs += [Y, R(Y + 4)]
        if any(p is not None and not s <= p < e for p in ptrs): raise ValueError('anim %d points outside its block' % k)
        out[k] = (s, e)
    return out


def prune(a, keep, repl=None):
    """ALIB chunk with only the anims in `keep` (None = all; others -> 0); blocks compacted, 16-aligned.
    `repl` {anim index: block bytes built for a 16-aligned start} replaces those blocks."""
    n = struct.unpack_from('<I', a, 8)[0]; bl = blocks(a); repl = repl or {}
    if keep is None: keep = set(bl)
    keep = set(keep) | {k for k in repl if k >= n}      # indices past the table: new anims, appended
    n2 = max([n] + [k + 1 for k in repl])
    head = bytearray(a[:0x10] + bytes(4 * n2)); head += bytes(-len(head) % 16)
    struct.pack_into('<I', head, 8, n2)
    body = bytearray(); base = len(head)
    for k in sorted(k for k in keep if k in bl or k in repl):
        if k in repl: s, blk = 0, repl[k]
        else: s, e = bl[k]; blk = a[s:e]
        if (s % 16) != ((base + len(body)) % 16): body += bytes((s - base - len(body)) % 16)
        struct.pack_into('<i', head, 0x10 + 4 * k, base + len(body) - (0x10 + 4 * k))
        body += blk
    out = head + body; out += bytes(-len(out) % 16)
    struct.pack_into('<I', out, 4, len(out))
    return bytes(out)


FLT_MAX = 3.4028234663852886e38


def parse_simple(blk):
    """One-node, one-element anim block -> (length, node words, elem word0, defaults[9], {channel: (flags, keys)}),
    keys = [(time, slope, value)]; None for any other shape."""
    U = lambda o: struct.unpack_from('<I', blk, o)[0]
    R = lambda o: o + struct.unpack_from('<i', blk, o)[0]
    ln = struct.unpack_from('<f', blk, 0)[0]
    if U(8) != 1: return None
    node = R(R(0xc))
    if U(node) != 1: return None
    el = R(R(node + 8))
    nch = blk[el + 0xc]
    if nch != 9: return None
    dflt = list(struct.unpack_from('<9f', blk, R(el + 4)))
    carr = R(el + 8); ch = {}
    for c in range(9):
        if not U(carr + 4 * c): continue
        C = R(carr + 4 * c); fl = U(C); ko = R(C + 4); kn = U(C + 8)
        ch[c] = (fl, [(lambda t, i, s, v: (t, s, v))(*struct.unpack_from('<4f', blk, ko + 16 * k)) for k in range(kn)])
    return ln, [U(node + 4 * i) for i in range(5)], U(el), dflt, ch


def build_simple(ln, node_w, el0, dflt, ch):
    """Inverse of parse_simple: block bytes laid out from a 16-aligned start (all pointers self-relative)."""
    out = bytearray(0x10); struct.pack_into('<fIII', out, 0, ln, 0, 1, 0)
    def rel(at, to): struct.pack_into('<i', out, at, to - at)
    def grow(n): o = len(out); out.extend(bytes(n)); return o
    na = grow(4); rel(0xc, na)
    node = grow(20); rel(na, node)
    for i, w in enumerate(node_w): struct.pack_into('<I', out, node + 4 * i, w)
    ea = grow(4); rel(node + 8, ea)
    el = grow(16); rel(ea, el); struct.pack_into('<I', out, el, el0); struct.pack_into('<I', out, el + 0xc, 9)
    carr = grow(36); rel(el + 8, carr)
    grow(-len(out) % 16)
    cpos = {}
    for c in sorted(ch):
        C = grow(16); cpos[c] = C; rel(carr + 4 * c, C)
    for c in sorted(ch):
        fl, keys = ch[c]; C = cpos[c]
        ko = grow(16 * len(keys)); struct.pack_into('<I', out, C, fl); rel(C + 4, ko); struct.pack_into('<I', out, C + 8, len(keys))
        for k, (t, s, v) in enumerate(keys):
            nt = keys[k + 1][0] if k + 1 < len(keys) else None
            inv = 1.0 / (nt - t) if nt is not None and nt > t else 0.0
            struct.pack_into('<4f', out, ko + 16 * k, t, inv, s, v)
    d = grow(36); rel(el + 4, d); struct.pack_into('<9f', out, d, *dflt)
    grow(-len(out) % 16)
    return bytes(out)


def _at(keys, t, default):
    """Channel value at time t (linear keys (time, slope, value))."""
    if not keys: return default
    k = keys[0]
    for q in keys:
        if q[0] <= t: k = q
    return k[2] + k[1] * (t - k[0])


def eject(blk, direction, speed, fps=60.0, gravity=20.0, frames=45, spin=(9.0, 0.0, 6.0), gone=-200.0):
    """LSW1 Force 'eject' (record flag b5[1]): after the object's own anim, it flies off along `direction` at
    `speed` units/s under gravity, spinning, then drops out of sight. Baked here as extra keys on the anim
    (translation channels are world-space offsets from the instance position, rotations absolute Euler).
    Anims with no block shape we understand -> None (left as they are)."""
    p = parse_simple(blk) if blk else None
    if p is None: return None
    ln, node_w, el0, dflt, ch = p
    t0 = max(ln, 1.0); end = t0 + frames
    new = {}
    for c in range(9):
        fl, keys = ch.get(c, (0x8001, []))
        keys = [k for k in keys if k[0] <= t0]
        base = _at(keys, t0, 0.0 if c < 3 else (dflt[c] if dflt[c] != FLT_MAX else 0.0))
        keys = [(k[0], k[2]) for k in keys] or [(1.0, base)]
        if keys[-1][0] < t0: keys.append((t0, base))
        if c < 3:
            # sample the parabola every 3 frames (keys are linear), then jump far below
            pts = [(t0 + f, base + direction[c] * speed * (f / fps) - (0.5 * gravity * (f / fps) * (f / fps) if c == 1 else 0.0))
                   for f in range(3, frames + 1, 3)]
            keys = keys + pts
            keys.append((end + 0.01, gone if c == 1 else keys[-1][1]))
        elif c < 6:
            keys.append((end, base + spin[c - 3] / fps * frames))
        elif keys[-1][0] < end:
            keys.append((end, keys[-1][1]))
        # slopes from consecutive values
        ks = []
        for i, (t, v) in enumerate(keys):
            if i + 1 < len(keys) and keys[i + 1][0] > t: s = (keys[i + 1][1] - v) / (keys[i + 1][0] - t)
            else: s = 0.0
            ks.append((t, s, v))
        new[c] = (fl, ks)
    d2 = [FLT_MAX if c < 6 else dflt[c] for c in range(9)]
    for c in range(6, 9):
        if c in ch: d2[c] = FLT_MAX
    return build_simple(end + 0.01, node_w, el0, d2, new)

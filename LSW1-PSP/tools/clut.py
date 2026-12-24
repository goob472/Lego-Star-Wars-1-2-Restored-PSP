"""quantize(im): an RGBA picture -> (indices, palette) with at most 256 colours, the same on every system.

Pillow's quantize() orders colours that are used equally often by the C library's qsort, so its palette (and the picture)
differs between Windows and macOS. This one uses whole numbers only and breaks every tie by the colours' own order: the
colours are split into boxes (always the box and channel with the most error, at the mean), then every colour goes to
the nearest box mean a few times over (k-means). Its error is smaller than Pillow's FASTOCTREE's (tools/check_same_82.py)."""


def quantize(im, n=256, rounds=12):
    """-> (bytes: one index per pixel, [(r, g, b, a)] * n: unused entries are (0, 0, 0, 0))"""
    import numpy as np
    px = np.frombuffer(im.convert('RGBA').tobytes(), '>u4')
    u, inv, cnt = np.unique(px, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1); cnt = cnt.astype(np.int64)
    c = np.stack([u >> s & 255 for s in (24, 16, 8, 0)], 1).astype(np.int64)

    def box(ix):                                  # (error, channel, its sum, pixels, the colours)
        w = cnt[ix]; k = int(w.sum()); v = c[ix]; s1 = (v * w[:, None]).sum(0); s2 = (v * v * w[:, None]).sum(0)
        e = [int((k * int(b) - int(a) * int(a)) // k) for a, b in zip(s1, s2)]
        i = e.index(max(e)); return e[i], i, int(s1[i]), k, ix
    boxes = [box(np.arange(len(u)))]
    while len(boxes) < min(n, len(u)):
        j = max(range(len(boxes)), key=lambda q: (len(boxes[q][4]) > 1, boxes[q][0], -q))
        e, i, s, k, ix = boxes[j]
        if len(ix) < 2: break
        low = c[ix, i] * k <= s
        if low.all():                             # one value in the widest channel after rounding: split by order
            low = np.arange(len(ix)) < len(ix) // 2
        boxes[j] = box(ix[low]); boxes.append(box(ix[~low]))

    def means(lab, old):
        w = np.zeros(len(old), np.int64); np.add.at(w, lab, cnt); m = old.copy()
        for i in range(4):
            s = np.zeros(len(old), np.int64); np.add.at(s, lab, c[:, i] * cnt); q = w > 0
            m[q, i] = (2 * s[q] + w[q]) // (2 * w[q])
        return m
    lab = np.zeros(len(u), np.int64)
    for j, b in enumerate(boxes): lab[b[4]] = j
    pal = means(lab, np.zeros((len(boxes), 4), np.int64))
    for _ in range(rounds):
        d = np.zeros((len(u), len(pal)), np.int32)
        for i in range(4): d += (c[:, i, None] - pal[None, :, i]).astype(np.int32) ** 2
        new = d.argmin(1)                         # the first of equals
        if (new == lab).all(): break
        lab = new; pal = means(lab, pal)
    idx = lab[inv].astype('uint8').tobytes()
    return idx, [tuple(int(x) for x in p) for p in pal] + [(0, 0, 0, 0)] * (n - len(pal))

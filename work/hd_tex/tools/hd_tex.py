"""hd_tex.py - rebuild a LSW2 PSP scene (.psc) with the higher-resolution textures of the matching PS2 scene (.gsc).

All work happens at build time from the user's own discs; nothing here ships game art.

For each texture index (PS2 and PSP TST0 lists are in the same order when their counts match) the PS2 texture
replaces the PSP one only when it is a pure upscale: same aspect ratio, larger by a power of two, at most
MAX_DIM on each side, and its image matches the PSP image when shrunk back (so a reordered list can't swap
textures). Everything else is copied byte-for-byte. The PSP swizzle state of each texture is still detected
(for the image match), but new textures are always written swizzled: the draw code turns GE swizzle on for every
textured 3D draw (frame dump), and a 16-byte-wide original cannot show which layout it has. The palette keeps the
PS2 colours (alpha 0..0x80 -> 0..255, 256-colour CLUT un-swizzled) and the PS2 indices, so there is no
re-quantization.

--mode append (default): TST0 keeps its size and position; the new data goes in a trailing HDT0 chunk and only
the upgraded records are re-pointed, so no other chunk moves (growing TST0 in place, --mode inplace, broke the HUD
and placed objects wrongly in game). New textures are always swizzled (the game draws them with GE swizzle on).

  python hd_tex.py PSP.psc PS2.gsc OUT.psc [--max 256] [--only 4-99,104] [--mode append|inplace|padtest]
"""
import argparse, os, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tst0
from nu20 import chunks, replace_chunk

MAX_DIM = 256
ALWAYS_SWIZZLE = True   # see encode_new


def unswizzle(data, stride, h):
    out = bytearray(stride * h); bw = stride // 16; p = 0
    for by in range(0, h, 8):
        for bx in range(bw):
            for r in range(8):
                y = by + r
                if y < h: out[y * stride + bx * 16:y * stride + bx * 16 + 16] = data[p:p + 16]
                p += 16
    return bytes(out)


def psp_records(ch):
    n = struct.unpack_from('<I', ch, 8)[0]; out = []
    for i in range(n):
        ra = 12 + i * 40; r = struct.unpack_from('<7I3i', ch, ra)
        out.append(dict(i=i, rec=r, hdr=ra + 28 + r[7], clut=ra + 36 + r[9]))
    for k, o in enumerate(out):  # raw span: header .. next texture's header (or chunk end)
        nxt = [x['hdr'] for x in out if x['hdr'] > o['hdr']]
        o['end'] = min(nxt) if nxt else len(ch)
    return out


def psp_pixels(ch, o, swz):
    tf, bpp, _, _, w, h = o['rec'][:6]
    stride = max(16, w * bpp // 8); raw = ch[o['hdr'] + 16:o['hdr'] + 16 + stride * h]
    if swz:
        if h % 8: return None
        raw = unswizzle(ch[o['hdr'] + 16:o['hdr'] + 16 + stride * ((h + 7) // 8 * 8)], stride, h)
    ncol = 16 if bpp == 4 else 256
    cl = [tuple(ch[o['clut'] + j * 4:o['clut'] + j * 4 + 4]) for j in range(ncol)]
    px = []
    for y in range(h):
        row = raw[y * stride:(y + 1) * stride]
        for x in range(w): px.append(cl[((row[x >> 1] >> (4 * (x & 1))) & 15) if bpp == 4 else row[x]])
    return px


_cache = {}
def pspimg(ch, o):
    """[linear, swizzled] decodes of a PSP texture as float arrays (swizzled only if possible)."""
    k = (id(ch), o['i'])
    if k not in _cache:
        w, h = o['rec'][4:6]; out = []
        for s in (False, True):
            px = psp_pixels(ch, o, s)
            if px: out.append(np.array(px, np.float32).reshape(h, w, 4))
        _cache[k] = out
    return _cache[k]


def ps2_array(t):
    if 'arr' not in t:
        t['arr'] = np.array(t['clut'], np.float32)[np.array(t['idx'])].reshape(t['h'], t['w'], 4)
    return t['arr']


def ps2_pixels_scaled(t, f):
    a = ps2_array(t); h, w = t['h'] // f, t['w'] // f
    return a.reshape(h, f, w, f, 4).mean(axis=(1, 3))


def diff(a, b):
    return float(np.abs(a - b).mean())


def shrink(t, f):
    """Box-filter a palettized texture down by f, mapping each pixel to the nearest colour of its own PS2
    palette (palette unchanged)."""
    a = ps2_pixels_scaled(t, f); cl = np.array(t['clut'], np.float32)
    h, w = a.shape[:2]; flat = a.reshape(-1, 4)
    idx = np.empty(len(flat), np.int64)
    for k in range(0, len(flat), 4096):
        blk = flat[k:k + 4096]; idx[k:k + 4096] = ((blk[:, None, :] - cl[None]) ** 2).sum(-1).argmin(1)
    return dict(t, w=w, h=h, idx=idx.tolist(), arr=None) if False else {'w': w, 'h': h, 'bpp': t['bpp'], 'idx': idx.tolist(), 'clut': t['clut']}


def _rows(t, w, h, bpp, idx):
    stride = max(16, w * bpp // 8); pix = bytearray()
    for y in range(h):
        row = bytearray(stride); r = idx[y * w:(y + 1) * w]
        if bpp == 4:
            for x in range(0, w, 2): row[x >> 1] = (r[x] & 15) | ((r[x + 1] & 15) << 4 if x + 1 < w else 0)
        else: row[:w] = bytes(r)
        pix += row
    return bytes(pix), stride


def encode_new(t, swz, mips=1):
    """bytes of one texture: 16-byte header {16, mip1 offset, mip2 offset, 0} (offsets from the header, as in
    TT's PSP files), level 0 then each mip level (rows padded to 16 bytes, each level swizzled on its own when
    the original was), then the 32-bit CLUT. Returns (bytes, clut offset, levels written)."""
    w, h, bpp = t['w'], t['h'], t['bpp']; levels = [t]
    while len(levels) < min(mips, 3) and w >> len(levels) >= 8 and h >> len(levels) >= 8:
        levels.append(shrink(levels[-1], 2))
    body = bytearray(16); offs = []
    for lv in levels:
        offs.append(len(body)); pix, stride = _rows(lv, lv['w'], lv['h'], bpp, lv['idx'])
        # Always swizzled: a GE frame dump (Cantina, HUD + level + characters) shows every textured 3D draw
        # with TEXMODE swizzle on, whatever the size. Detection cannot tell for one-block-wide originals
        # (16-byte rows: linear == swizzled), which picked linear and drew the 2x heart as a 2x2 tile.
        body += tst0.swizzle(pix, stride, lv['h']) if ALWAYS_SWIZZLE or (swz and lv['h'] % 8 == 0) else pix
    struct.pack_into('<4I', body, 0, 16, *(offs[1:] + [0, 0, 0])[:3])
    clut_rel = len(body); ncol = 16 if bpp == 4 else 256
    cl = list(t['clut']) + [(0, 0, 0, 0)] * (ncol - len(t['clut']))
    for c in cl[:ncol]: body += bytes(c)
    return bytes(body), clut_rel, len(levels)


def build(psc, gsc, max_dim=MAX_DIM, only=None, tol=24.0, log=print, mode='append'):
    c = {t: (p, s) for t, p, s in chunks(psc)[0]}; tp, ts = c['TST0']; ch = psc[tp:tp + ts]
    g = {t: (p, s) for t, p, s in chunks(gsc)[0]}; gp, gs = g['TST0']
    G, _ = tst0.parse_ps2(gsc[gp:gp + gs]); P = psp_records(ch)
    _cache.clear()
    D = [tst0.decode_ps2(gt) for gt in G]
    same_order = len(G) == len(P)
    plan = []  # (record, new texture or None, swizzle)
    used = set()
    for o in P:
        i = o['i']; tf, bpp, _, _, w, h = o['rec'][:6]
        d = D[i] if same_order else None
        if d is not None and tf in (4, 5) and not (d['w'] > w and d['w'] * h == d['h'] * w and d['w'] % w == 0
                and diff(ps2_pixels_scaled(d, d['w'] // w), min(pspimg(ch, o), key=lambda a: diff(ps2_pixels_scaled(d, d['w'] // w), a))) <= tol):
            d = None
        if d is None:  # lists differ or this index does not match: look for the PS2 texture whose shrunk image matches, nearest index first
            d = None
            if tf in (4, 5):
                cands = sorted((abs(j - i), j) for j, x in enumerate(D) if x and j not in used and x['w'] > w and x['w'] * h == x['h'] * w and x['w'] % w == 0 and x['h'] % h == 0)
                best = None
                for _, j in cands[:400]:
                    f = D[j]['w'] // w; ref = ps2_pixels_scaled(D[j], f)
                    sc = min(diff(ref, px) for px in pspimg(ch, o))
                    if best is None or sc < best[0]: best = (sc, j)
                    if sc < 3: break
                if best and best[0] <= tol: d = D[best[1]]; used.add(best[1])
        why = None
        if only is not None and i not in only: why = 'not selected'
        elif tf not in (4, 5): why = 'PSP direct-colour'
        elif d is None: why = 'no matching PS2 texture'
        elif d['w'] <= w or d['w'] * h != d['h'] * w or d['w'] % w: why = 'PS2 not a larger same-shape copy'
        elif max(d['w'], d['h']) > max_dim:
            f = 1
            while max(d['w'], d['h']) // f > max_dim: f *= 2
            if d['w'] // f <= w: why = 'over %d' % max_dim
            else: d = shrink(d, f)
        if why is None:
            f = d['w'] // w; ref = ps2_pixels_scaled(d, f)
            scores = [(diff(ref, pspimg(ch, o)[k]), s) for k, s in enumerate((False, True)) if k < len(pspimg(ch, o))]
            best, swz = min(scores)
            if best > tol: why = 'image differs (%.1f)' % best
        if why:
            plan.append((o, None, False))
            if why != 'not selected': log('  %3d keep: %s' % (i, why))
        else:
            plan.append((o, d, swz)); log('  %3d %dx%d -> %dx%d bpp%d%s (match %.1f)' % (i, w, h, d['w'], d['h'], d['bpp'], ' swz' if swz else '', best))
    if mode == 'padtest':
        out = bytearray(ch) + bytes(0x10000); struct.pack_into('<I', out, 4, len(out))
        return replace_chunk(psc, 'TST0', bytes(out)), 0, 0x10000
    if mode == 'append':
        if not any(d is not None for _, d, _ in plan): return psc, 0, 0
        out = bytearray(ch); base = len(psc); tail = bytearray(b'HDT0\0\0\0\0')
        tail += bytes((-(base + len(tail))) % 16)
        for o, d, swz in plan:
            if d is None: continue
            ra = tp + 12 + o['i'] * 40  # record's file offset
            hdr = base + len(tail); body, clut_rel, nlev = encode_new(d, swz, o['rec'][6]); tail += body
            tail += bytes((-(base + len(tail))) % 16)
            r = [4 if d['bpp'] == 4 else 5, d['bpp'], 3, 1, d['w'], d['h'], nlev, 0, 0, 0]; clut = hdr + clut_rel
            r[7] = hdr - (ra + 28); r[8] = hdr - (ra + 32); r[9] = clut - (ra + 36)
            struct.pack_into('<7I3i', out, 12 + o['i'] * 40, *r)
        struct.pack_into('<I', tail, 4, len(tail))
        nb = bytearray(replace_chunk(psc, 'TST0', bytes(out)) + bytes(tail)); struct.pack_into('<i', nb, 4, -len(nb))
        return bytes(nb), sum(1 for _, d, _ in plan if d is not None), len(tail)
    n = len(P); out = bytearray(ch[:12 + n * 40])
    for o, d, swz in plan:
        ra = 12 + o['i'] * 40
        out += bytes((-(tp + len(out))) % 16); hdr = len(out)
        if d is None:
            out += ch[o['hdr']:o['end']]
            # strip the original's trailing alignment pad (it is re-added before the next texture)
            r = list(o['rec']); clut = hdr + (o['clut'] - o['hdr'])
        else:
            body, clut_rel, nlev = encode_new(d, swz, o['rec'][6]); out += body
            r = [4 if d['bpp'] == 4 else 5, d['bpp'], 3, 1, d['w'], d['h'], nlev, 0, 0, 0]; clut = hdr + clut_rel
        r[7] = hdr - (ra + 28); r[8] = hdr - (ra + 32); r[9] = clut - (ra + 36)
        struct.pack_into('<7I3i', out, ra, *r)
    out += bytes((-(tp + len(out))) % 16)
    struct.pack_into('<I', out, 4, len(out))
    new = replace_chunk(psc, 'TST0', bytes(out))
    return new, sum(1 for _, d, _ in plan if d is not None), len(out) - ts


def parse_only(s):
    if not s: return None
    out = set()
    for part in s.split(','):
        a, _, b = part.partition('-'); out.update(range(int(a), int(b or a) + 1))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('psc'); ap.add_argument('gsc'); ap.add_argument('out')
    ap.add_argument('--max', type=int, default=MAX_DIM); ap.add_argument('--only', default='')
    ap.add_argument('--mode', default='append', choices=('append', 'inplace', 'padtest'))
    a = ap.parse_args()
    psc = open(a.psc, 'rb').read(); gsc = open(a.gsc, 'rb').read()
    new, nrep, grow = build(psc, gsc, a.max, parse_only(a.only), mode=a.mode)
    open(a.out, 'wb').write(new)
    print('wrote %s: %d textures upgraded, TST0 %+d bytes, file %d -> %d' % (a.out, nrep, grow, len(psc), len(new)))

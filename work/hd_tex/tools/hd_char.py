"""hd_char.py - give a LSW2 PSP character model (.phg) the textures of the matching PS2 model (.ghg).

Texture records stay where they are; new texture data is APPENDED at the end of the file and each record's
field-relative offsets are pointed at it, so no other byte of the model moves (bones, parts, display lists and
the loader's relocation list keep their offsets). Header +0 (file size) is updated. Same match rules as
hd_tex.py: same shape, larger by a power of two, image must match the PSP one when shrunk, PS2 palette kept,
swizzle state and mip count of the original kept.

  python hd_char.py PSP.phg PS2.ghg OUT.phg [--max 256]
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import tst0, hd_tex

U = lambda b, o: struct.unpack_from('<I', b, o)[0]


def ps2_textures(g):
    nTex = U(g, 0x8); starts = [U(g, U(g, 0xc) + 4 * i) for i in range(nTex)]
    p = U(g, 0xc) + 4 * nTex; blocks = {}
    while len(blocks) < nTex and p + 8 <= len(g):
        size, pad = struct.unpack_from('<II', g, p); st = p + 8 + pad
        if size == 0 or size > len(g): break
        blocks[st] = size; p = st + size
    out = []
    for i in range(nTex):
        st = starts[i]; size = blocks.get(st, (starts[i + 1] - st) if i + 1 < nTex else 0x10000)
        try: out.append(tst0.decode_ps2(tst0._parse_ps2_tex(g[st:st + size])))
        except Exception: out.append(None)
    return out


def psp_records(b):
    """[(record file offset, dict like hd_tex.psp_records)] using a 'chunk' = whole file."""
    nTex = U(b, 0x8); out = []
    for i in range(nTex):
        ra = U(b, U(b, 0xc) + 4 * i); r = struct.unpack_from('<7I3i', b, ra)
        out.append(dict(i=i, ra=ra, rec=r, hdr=ra + 28 + r[7], clut=ra + 36 + r[9]))
    return out


def build(phg, ghg, max_dim=256, tol=24.0, log=print):
    hd_tex._cache.clear()
    P = psp_records(phg); D = ps2_textures(ghg)
    out = bytearray(phg); n = 0; grow0 = len(phg)
    for o in P:
        i = o['i']; tf, bpp, _, _, w, h, mips = o['rec'][:7]
        if tf not in (4, 5): log('  %d keep: PSP direct-colour' % i); continue
        # same index first, else any PS2 texture whose shrunk image matches
        cands = ([i] if i < len(D) else []) + [j for j in range(len(D)) if j != i]
        pick = None
        for j in cands:
            d = D[j]
            if not d or d['w'] <= w or d['w'] * h != d['h'] * w or d['w'] % w or d['h'] % h: continue
            f = d['w'] // w; ref = hd_tex.ps2_pixels_scaled(d, f)
            sc, swz = min((hd_tex.diff(ref, a), k == 1) for k, a in enumerate(hd_tex.pspimg(phg, o)))
            if sc <= tol: pick = (d, swz, sc); break
        if not pick: log('  %d keep: no larger matching PS2 texture' % i); continue
        d, swz, sc = pick
        if max(d['w'], d['h']) > max_dim:
            f = 1
            while max(d['w'], d['h']) // f > max_dim: f *= 2
            if d['w'] // f <= w: log('  %d keep: over %d' % (i, max_dim)); continue
            d = hd_tex.shrink(d, f)
        body, clut_rel, nlev = hd_tex.encode_new(d, swz, mips)
        out += bytes((-len(out)) % 16); hdr = len(out); out += body
        ra = o['ra']
        struct.pack_into('<7I3i', out, ra, 4 if d['bpp'] == 4 else 5, d['bpp'], 3, 1, d['w'], d['h'], nlev,
                         hdr - (ra + 28), hdr - (ra + 32), hdr + clut_rel - (ra + 36))
        n += 1; log('  %d %dx%d -> %dx%d%s (match %.1f)' % (i, w, h, d['w'], d['h'], ' swz' if swz else '', sc))
    if n:
        out += bytes((-len(out)) % 16)
        if U(phg, 0) == len(phg): struct.pack_into('<I', out, 0, len(out))
    return bytes(out), n, len(out) - grow0


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('phg'); ap.add_argument('ghg'); ap.add_argument('out')
    ap.add_argument('--max', type=int, default=256); a = ap.parse_args()
    new, n, grow = build(open(a.phg, 'rb').read(), open(a.ghg, 'rb').read(), a.max)
    open(a.out, 'wb').write(new); print('wrote %s: %d textures, +%d bytes' % (a.out, n, grow))

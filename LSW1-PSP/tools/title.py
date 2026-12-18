"""Title screen logos, made at install time from the player's own files (no game art is kept in the repository).

Both games' titles scenes carry exactly one 512x256 texture: the game logo, framed the same way, so only TST0
changes. LSW2-PSP's is 16-bit RGBA4444 (PSP texture format 2, swizzled, pixels at its header + 16); LSW1's PS2 logo
is 8-bit CLUT. A new logo is written as a swizzled PSP CLUT8 texture (the format all converted scenes use). The new
TST0 is padded to the original chunk size so every later chunk (MS00, DISP, ...) keeps its offset; DISP refers to
MS00 by relative offsets.

  build(psc, gsc)      LSW2's titles scene with LSW1's logo (the game select screen's LSW1 picture)
  combined(psc, gsc)   LSW2's titles scene with the "LSW1+2" logo (issue #138): LSW2's silver LEGO block and STAR WARS,
                       then "I + II" made from LSW2's "II" plate, and LSW1's subtitle THE VIDEO GAME below

title.py <lsw2 titles.psc> <lsw1 titles.gsc> <out.psc> [--combined] [--png out.png]"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tst0
from nu20 import chunks, replace_chunk

W, H = 512, 256


def _tst0(psc):
    c = {t: (p, s) for t, p, s in chunks(psc)[0]}
    tp, ts = c['TST0']
    old = tst0.parse_psp(psc[tp:tp + ts])
    if len(old) != 1 or (old[0]['w'], old[0]['h']) != (W, H):
        raise ValueError('unexpected LSW2 title textures: %r' % [(t['w'], t['h']) for t in old])
    return tp, ts, old[0]


def _put(psc, tex):
    """psc with its one logo texture replaced by tex (dict w, h, bpp 8, idx, clut rgba)"""
    tp, ts, _ = _tst0(psc)
    new = bytearray(tst0.encode_psp([tex], file_off=tp, swz=True))
    if len(new) > ts:
        raise ValueError('new TST0 (%d) larger than the original (%d)' % (len(new), ts))
    new += bytes(ts - len(new)); struct.pack_into('<I', new, 4, ts)
    out = replace_chunk(psc, 'TST0', bytes(new))
    assert len(out) == len(psc)
    return out


def lsw1_logo(gsc):
    """LSW1's PS2 logo texture (dict w, h, bpp 8, idx, clut)"""
    g = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    gp, gs = g['TST0']
    G, _ = tst0.parse_ps2(gsc[gp:gp + gs])
    logo = tst0.decode_ps2(G[0])
    if not logo or (logo['w'], logo['h']) != (W, H):
        raise ValueError('unexpected LSW1 logo %r' % ((logo['w'], logo['h']) if logo else None))
    return logo


def build(psc, gsc):
    """LSW2's titles scene with LSW1's logo, narrowed by LSW2_XSTRETCH into LSW2's texture space (centred): the engine
    draws the texture that much wider, and LSW1's is stored at the logo's real proportions, so as it was it showed
    1.45x too wide (the game select screen, src/lsw1_gamesel.c; the standalone LSW1 build's title)"""
    from PIL import Image
    im = _image_lsw1(gsc)
    n = im.resize((round(W / LSW2_XSTRETCH), H), Image.LANCZOS)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0)); out.alpha_composite(n, ((W - n.width) // 2, 0))
    return _put(psc, _clut8(out))


# ---------------------------------------------------------------- pictures (Pillow)
def _image_lsw1(gsc):
    from PIL import Image
    t = lsw1_logo(gsc)
    im = Image.new('RGBA', (W, H)); im.putdata([tuple(t['clut'][i]) for i in t['idx']])
    return im


def _image_lsw2(psc):
    """LSW2-PSP's logo: RGBA4444, swizzled in 16-byte x 8-row blocks"""
    from PIL import Image
    tp, ts, t = _tst0(psc)
    if t['rec'][:3] != (1, 0, 2): raise ValueError('LSW2 title texture is not RGBA4444: %r' % (t['rec'],))
    data = psc[tp + t['hdr'] + 16:tp + t['hdr'] + 16 + W * H * 2]
    stride = W * 2; lin = bytearray(len(data)); k = 0
    for by in range(0, H, 8):
        for bx in range(stride // 16):
            for r in range(8):
                o = (by + r) * stride + bx * 16; lin[o:o + 16] = data[k:k + 16]; k += 16
    px = bytearray()
    for v in struct.unpack('<%dH' % (W * H), bytes(lin)):
        px += bytes(((v & 15) * 17, ((v >> 4) & 15) * 17, ((v >> 8) & 15) * 17, ((v >> 12) & 15) * 17))
    return Image.frombytes('RGBA', (W, H), bytes(px))


def _bbox(im, cut=40):
    b = im.getchannel('A').point(lambda a: 255 if a > cut else 0).getbbox()
    if not b: raise ValueError('logo part is empty')
    return im.crop(b)


# LSW2-PSP's logo texture is drawn about 1.45x as wide as it is stored (the engine stretches the title quad; its own
# disc ICON0 keeps the stored proportions); LSW1's PS2 texture is stored at the logo's real proportions. Measured on
# the subtitles, the same serif face in both: "T" 0.786 / 0.545 and "H" 0.929 / 0.636 of the cap height (1.44, 1.46).
LSW2_XSTRETCH = 1.45


def _gap_rows(im, lo=150, hi=235):
    import numpy as np
    a = np.array(im)[:, :, 3] > 40
    rows = [y for y in np.nonzero(a.sum(1) == 0)[0] if lo < y < hi]
    if not rows: raise ValueError('logo: no empty rows above the subtitle')
    run = [rows[0]]
    for y in rows[1:]:
        if y != run[-1] + 1: break
        run.append(y)
    return run[0], run[-1]


# #171: the middle of the "+" retouched by hand, so its two bars are one shape: the pixels that differ from the plus
# combined_image makes (its size, left/top of the table, a letter = colour A, B, ... of the list, '.' = as made).
PLUS_SIZE, PLUS_AT = (76, 108), (17, 43)
PLUS_COLOURS = (
    'b4e4e2 bce4e2 bde4e2 bfe4e2 c0e4e2 c1e4e2 c3e4e2 cae4e2 cbe4e2 cce4e2 dae9ed daeae8 dbeae8 dceae8 '
    'dfe7f0 dfefee e0f0ee e0f0ef e1ecf0 e2eeee e5eeee f1ffff f8ffff faffff fcfdfd fcfdfe fcfefe fcffff '
    'fdfefe fdffff fefefe ffffff ').split()
PLUS_PIXELS = (
    'AB.EFDCG.HIIJ...............ABFEFDCGIHIIJ',
    'VWdbX.....efff.f.........e.fVWdbX........',
    '.........fcfff.f...........ffff..........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........cfff.f...........fff...........',
    '..........cfff.f...........fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '..........efff.f.........e.fff...........',
    '.cc..aaZZ..YYf.f.........e.fcc....ZZYYYY.',
    '...........fff.f.........e.fff...........',
    '.UUTPQRSOKLMN...............UUTPQRSOKLMN.',)


def _retouch_plus(plus):
    if plus.size != PLUS_SIZE: print('LSW1+2 logo: the plus is %r, not %r: not retouched' % (plus.size, PLUS_SIZE)); return plus
    px = plus.load()
    for y, row in enumerate(PLUS_PIXELS, PLUS_AT[1]):
        for x, c in enumerate(row, PLUS_AT[0]):
            if c != '.':
                h = PLUS_COLOURS[ord(c) - (65 if c < 'a' else 71)]
                px[x, y] = (int(h[:2], 16), int(h[2:4], 16), int(h[4:], 16), 255)
    return plus


def combined_image(psc, gsc, real=False):
    """The "LSW1+2" logo: LSW2's silver LEGO block, STAR WARS and "II", with an "I" and a "+" made from its "II" put
    before it, all at LSW2's own size, and LSW1's subtitle THE VIDEO GAME below, at the height of LSW2's subtitle.
    Composed in LSW2's texture space (as stored: the engine draws it LSW2_XSTRETCH wider, so it shows like LSW2's own
    logo); real=True: widened by LSW2_XSTRETCH to the logo's real proportions (the XMB pictures, drawn 1:1)."""
    from PIL import Image
    import numpy as np
    l1, l2 = _image_lsw1(gsc), _image_lsw2(psc)
    g2 = _gap_rows(l2)                                             # LSW2: STAR WARS II above, THE ORIGINAL TRILOGY below
    g1 = _gap_rows(l1)
    sub = _bbox(l1.crop((0, g1[1], W, H)))
    sub2 = _bbox(l2.crop((0, g2[1], W, H)))
    # LSW2's "II": the last two runs of full-height columns of its logo (the two strokes; the "TM" after them is low)
    cols = (np.array(l2)[:, :, 3] > 40)[:g2[0]].sum(0)
    full = cols >= 0.8 * cols[W // 2:].max()
    runs = []; x = W // 2
    while x < W:
        if full[x]:
            s0 = x
            while x < W and full[x]: x += 1
            runs.append((s0, x))
        x += 1
    if len(runs) < 2 or runs[-1][1] - runs[-1][0] < 8: raise ValueError('LSW2 logo: "II" not found (%r)' % runs)
    (a0, a1), (b0, b1) = runs[-2], runs[-1]
    top = l2.crop((0, 0, W, g2[0]))
    ys = np.nonzero((np.array(top)[:, :, 3] > 40).sum(1))[0]; top = top.crop((0, ys[0], W, ys[-1] + 1))
    T = np.array(top); al = T[:, :, 3] > 40; bright = al & (T[:, :, :3].astype(int).sum(2) > 150)
    # The "II" is one silver plate with a slot; its outline is joined to STAR WARS (the R and S lie over its left edge), so
    # it is not cut out as it is. STAR WARS: up to the plate's first full stroke column, keeping in the columns just
    # before it only the pixels joined to the letters (a row whose run does not start left of them is the plate's edge).
    keep = al.copy(); keep[:, a0:] = False; x0 = a0 - 20
    for y in range(T.shape[0]):
        x = x0
        if not al[y, x0 - 1]: keep[y, x0:a0] = False; continue
        seen_dark = False                                          # silver again after the S's outline: the plate's serif
        while x < a0 and al[y, x]:
            if not bright[y, x]: seen_dark = True
            elif seen_dark: break
            x += 1
        keep[y, x:a0] = False
    mk = lambda m: Image.fromarray(np.where(m[:, :, None], T, 0).astype(np.uint8), 'RGBA')
    xs = np.nonzero(keep.sum(0))[0]
    left = mk(keep).crop((xs[0], 0, xs[-1] + 1, top.height))        # LEGO block + STAR WARS
    # the plate's right half from the middle of its right stroke (clean outline and serifs; the "TM" beside it, not
    # joined to it, dropped), mirrored for the left edge: "I" = mirror + half, "II" = mirror + the plate from the middle
    # of its left stroke on
    def joined(x1, x2, seed):
        m = np.zeros(al.shape, bool); m[:, x1:x2] = al[:, x1:x2]; out = np.zeros(al.shape, bool)
        st = [seed]; out[seed] = True
        while st:
            cy, cx = st.pop()
            for yy, xx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= yy < m.shape[0] and 0 <= xx < m.shape[1] and m[yy, xx] and not out[yy, xx]:
                    out[yy, xx] = True; st.append((yy, xx))
        return out
    cl, cr = (a0 + a1) // 2, (b0 + b1) // 2
    pl = joined(cl, W, (T.shape[0] // 2, cr))
    for y in range(T.shape[0]):                                    # right of the stroke only what runs on from it (the
        x = b1                                                     # serifs), not the "TM" that touches it
        while x < W and pl[y, x]: x += 1
        pl[y, x:] = False
        if not bright[y, b1 - 1]:                                  # past the stroke's outline: silver again is the "TM"
            bx = np.nonzero(bright[y, b1:x])[0]
            if len(bx): pl[y, b1 + bx[0]:] = False
    ex = np.nonzero(pl.sum(0))[0][-1] + 1
    half = mk(pl).crop((cr, 0, ex, top.height))
    mir = half.transpose(Image.FLIP_LEFT_RIGHT)
    def cat(*ims):
        out = Image.new('RGBA', (sum(i.width for i in ims), top.height), (0, 0, 0, 0)); x = 0
        for i in ims: out.alpha_composite(i, (x, 0)); x += i.width
        return out
    one = cat(mir, half.crop((1, 0, half.width, half.height)))
    ii = cat(mir, mk(pl).crop((cl + 1, 0, ex, top.height)))
    # the plus: the silver inside the right stroke (no outline), a bar of it down and one across, then one outline round
    # both, as thick as the plate's (so no outline runs through the cross)
    ow = 0
    while ow < (b1 - b0) // 3 and T[T.shape[0] // 2, b0 + ow, :3].astype(int).sum() < 3 * 70: ow += 1
    ow = max(2, ow)
    lh = int(np.nonzero(pl[:, cr])[0][-1] - np.nonzero(pl[:, cr])[0][0] + 1)
    silver = top.crop((b0 + ow, lh // 3, b1 - ow, lh * 2 // 3))
    ps = int(lh * 0.5); sw = max(3, round(silver.width * 0.75))
    v = silver.resize((sw, ps), Image.LANCZOS)
    # the bar across, in texture space: as long and as thick on screen as the down bar (the engine widens x)
    hbar = silver.rotate(90, expand=True).resize((max(sw, round(ps / LSW2_XSTRETCH)), max(2, round(sw * LSW2_XSTRETCH))), Image.LANCZOS)
    pw, ph = hbar.width + 2 * ow, ps + 2 * ow
    plus = Image.new('RGBA', (pw, ph), (0, 0, 0, 0))
    plus.alpha_composite(hbar, ((pw - hbar.width) // 2, (ph - hbar.height) // 2)); plus.alpha_composite(v, ((pw - v.width) // 2, (ph - v.height) // 2))
    pa = plus.getchannel('A').point(lambda q: 255 if q > 128 else 0)
    from PIL import ImageFilter
    edge = pa.filter(ImageFilter.MaxFilter(2 * ow + 1))
    dark = tuple(int(c) for c in np.median(T[:, :, :3][al & (T[:, :, :3].astype(int).sum(2) < 3 * 50)], axis=0)) if (al & (T[:, :, :3].astype(int).sum(2) < 150)).any() else (0, 0, 0)
    back = Image.new('RGBA', (pw, ph), dark + (255,)); back.putalpha(edge)
    back.alpha_composite(plus); plus = _retouch_plus(back)
    oy = np.nonzero((np.array(one)[:, :, 3] > 40).sum(1))[0][0]
    gx = max(3, round(lh * 0.04))
    pieces = [(left, 0, 0), (one, gx * 2, 0), (plus, gx // 2, oy + (lh - plus.height) // 2), (ii, gx // 2, 0)]
    width = sum(p.width + d for p, d, _ in pieces)
    row = Image.new('RGBA', (width, top.height), (0, 0, 0, 0)); x = 0
    for p, d, y in pieces:
        x += d; row.alpha_composite(p, (x, y)); x += p.width
    # LSW1's subtitle in LSW2's texture space: narrowed by LSW2_XSTRETCH, as tall as LSW2's subtitle
    sh = sub2.height
    s = sub.resize((max(1, round(sub.width * sh / sub.height / LSW2_XSTRETCH)), sh), Image.LANCZOS)
    sgap = g2[1] - g2[0] + 1                                       # LSW2's own space above its subtitle
    total_w = max(row.width, s.width); total_h = row.height + sgap + s.height
    f = min(1.0, (W - 8) / total_w, (H - 4) / total_h)
    if f < 1:
        row = row.resize((max(1, round(row.width * f)), max(1, round(row.height * f))), Image.LANCZOS)
        s = s.resize((max(1, round(s.width * f)), max(1, round(s.height * f))), Image.LANCZOS)
        sgap = round(sgap * f); total_h = row.height + sgap + s.height
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0)); y0 = (H - total_h) // 2
    out.alpha_composite(row, ((W - row.width) // 2, y0))
    out.alpha_composite(s, ((W - s.width) // 2, y0 + row.height + sgap))
    if real:
        out = out.resize((round(W * LSW2_XSTRETCH), H), Image.LANCZOS)
    return out


def _clut8(im):
    """RGBA picture -> dict(w, h, bpp 8, idx, clut) (256 colours, alpha kept)"""
    from PIL import Image
    q = im.quantize(256, method=Image.Quantize.FASTOCTREE)
    pal = q.getpalette('RGBA')[:256 * 4]
    pal += [0] * (1024 - len(pal))
    return dict(w=im.width, h=im.height, bpp=8, idx=list(q.tobytes()),
                clut=[tuple(pal[i * 4:i * 4 + 4]) for i in range(256)])


def combined(psc, gsc):
    return _put(psc, _clut8(combined_image(psc, gsc)))


if __name__ == '__main__':
    av = sys.argv[1:]
    a = [x for i, x in enumerate(av) if not x.startswith('--') and not (i and av[i - 1] == '--png')]
    psc, gsc = open(a[0], 'rb').read(), open(a[1], 'rb').read()
    if '--png' in sys.argv:
        combined_image(psc, gsc).save(sys.argv[sys.argv.index('--png') + 1])
    out = combined(psc, gsc) if '--combined' in sys.argv else build(psc, gsc)
    open(a[2], 'wb').write(out); print('wrote', a[2], len(out))

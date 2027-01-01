"""XMB artwork.

LSW1+2 (issue #139, used by tools/full_build.py), from the player's own discs, nothing kept in the repository:
  lsw12(psc, gsc, pic1=None, frame=None) -> {'ICON0.PNG', 'psp_icon0.png'[, 'PIC1.PNG']} (PNG bytes):
    ICON0.PNG      144x80, the "LSW1+2" logo of title.py (combined_image, real=True: LSW2's silver lettering at the
                   logo's real proportions) on opaque black, the style of LSW2's own icon
    psp_icon0.png  the save data icon (archive stuff/psp_icon0.png): ICON0, padded with a tEXt chunk to exactly the
                   size of LSW2's file (18149 bytes). The game loads it at boot into its boot heap with an allocation
                   of that size, so every later allocation stays where it was.
    PIC1.PNG       480x272 background, no logo (the XMB shows ICON0 beside it): LSW1 and LSW2 split on a diagonal.
                   Left, a frame of LSW1's intro movie (frame: an RGB picture of movies/ntsc/demointro.pss at
                   LSW1_MOVIE's time, see lsw1_frame), its dark ceiling stretched to fill the height, toned to LSW2's
                   background; right, the LSW2 disc's own PIC1.PNG (pic1), moved a little to the right (#219).
                   Only made when both are given (the caller keeps the disc's PIC1 otherwise).
  No PIC0: LSW2's disc has none, and the logo is the icon's.
  PNGs are 8-bit RGB / RGBA, not interlaced (what the PSP's XMB and savedata utility read).
  xmb_art.py --lsw12 <lsw2 titles.psc> <lsw1 titles.gsc> <out dir> [<lsw2 PIC1.PNG> <lsw1 demointro.pss>]

Old standalone LSW1 ISO (tools/lsw1_setup.py, build_iso.py): main(). Preferred source: the user-supplied images in
assets/xmb/ (background.webp = fan-art backdrop, icon.png = title logo on a starfield), scaled and centre-cropped to
PIC1.PNG 480x272 and ICON0.PNG 144x80. Fallback (when those are missing): LSW1's own title logo texture
(levels/titles/titles.gsc), the logo fit on a transparent ICON0 and over a generated black starfield for PIC1.
xmb_art.py [titles.gsc] [out dir]"""
import os, random, sys
from PIL import Image, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tst0
from nu20 import chunks


def logo(gsc):
    c = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    p, s = c['TST0']
    G, _ = tst0.parse_ps2(gsc[p:p + s])
    t = tst0.decode_ps2(G[0])
    im = Image.new('RGBA', (t['w'], t['h']))
    im.putdata([tuple(t['clut'][i]) for i in t['idx']])
    if im.getbbox() is None or im.getchannel('A').getextrema()[1] == 0:
        raise ValueError('logo decoded fully transparent')
    return im.crop(im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox())


def fit(im, w, h):
    f = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)


# ---------------------------------------------------------------- LSW1+2 (#139)
SAVE_ICON_SIZE = 18149          # LSW2's stuff/psp_icon0.png (= its disc ICON0.PNG)


def png(im, **kw):
    import io
    b = io.BytesIO(); im.save(b, 'PNG', **kw); return b.getvalue()


def pad_png(data, size):
    """data with a tEXt chunk before IEND so the file is exactly size bytes (None if it cannot be: too big, or
    1..19 bytes short, less than the smallest tEXt chunk)"""
    import struct, zlib
    need = size - len(data)
    if need == 0: return data
    if need < 20: return None
    assert data[-12:] == b'\0\0\0\0IEND\xaeB`\x82'
    body = b'Comment\0' + b' ' * (need - 20)
    chunk = struct.pack('>I', len(body)) + b'tEXt' + body + struct.pack('>I', zlib.crc32(b'tEXt' + body) & 0xffffffff)
    out = data[:-12] + chunk + data[-12:]
    assert len(out) == size
    return out


# demointro.pss, by the height of its pictures (US 448, Europe 512: a longer cut of the same movie at 25 pictures a second): when
# Qui-Gon and Obi-Wan stand in the Theed hangar, both lightsabers lit, and the rows of the picture inside the letterbox. The
# rows hold the same picture in both, so both are drawn with the US shape (448 lines shown 4:3).
LSW1_MOVIE = {448: (10.65, (45, 403)), 512: (35.14, (77, 435))}
LSW1_LINES = 448


def lsw1_movie(root):
    """the intro movie in the unpacked LSW1 data: movies/ntsc, on the European disc movies/pal"""
    P = [os.path.join(root, 'movies', x, 'demointro.pss') for x in ('ntsc', 'pal')]
    return next((p for p in P if os.path.isfile(p)), P[0])


def movie_height(pss):
    """from the first sequence header of the MPEG-2 stream"""
    with open(pss, 'rb') as f: b = f.read(1 << 20)
    i = b.find(b'\0\0\1\xb3'); h = (b[i + 5] & 15) << 8 | b[i + 6] if i >= 0 else 0
    if h not in LSW1_MOVIE: raise ValueError('%s: %d lines, not a movie that is known here' % (pss, h))
    return h


def find_ffmpeg():
    """an FFmpeg that can decode the PS2 movie (MPEG-2): $FFMPEG_MOVIE (the Mac app's own; its $FFMPEG is vag2wav),
    $FFMPEG if it is one, the Windows or Mac checkout's own, or one on PATH; None if there is none"""
    import shutil
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for c in (os.environ.get('FFMPEG_MOVIE'), os.environ.get('FFMPEG'),
              os.path.join(here, 'tools', 'downloads', 'ffmpeg', 'ffmpeg-n9.1-latest-win64-gpl-9.1', 'bin', 'ffmpeg.exe'),
              os.path.join(here, 'build_setup', 'mac', 'bin', 'ffmpeg'), shutil.which('ffmpeg')):
        if c and os.path.isfile(c) and os.path.basename(c).lower().startswith('ffmpeg'): return c
    return None


def lsw1_frame(pss, ffmpeg=None):
    """the frame (LSW1_MOVIE) of LSW1's intro movie as an RGB picture, or None: no FFmpeg, no movie"""
    import io, subprocess
    ff = ffmpeg or find_ffmpeg()
    if not ff or not os.path.isfile(pss): return None
    # exact decoding and colour conversion: FFmpeg's fast ones give other pixels on Windows than on macOS
    t = LSW1_MOVIE[movie_height(pss)][0]
    r = subprocess.run([ff, '-v', 'error', '-flags:v', '+bitexact', '-idct', 'simple', '-ss', '%g' % t, '-i', pss,
                        '-frames:v', '1', '-sws_flags', 'bicubic+accurate_rnd+full_chroma_int+full_chroma_inp+bitexact',
                        '-pix_fmt', 'rgb24', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
    if r.returncode or not r.stdout: raise RuntimeError('%s could not read %s (%d): %s' % (ff, pss, r.returncode, r.stderr.decode('utf-8', 'replace')[-400:]))
    return Image.open(io.BytesIO(r.stdout)).convert('RGB')


def _tone(src, ref, k=0.75):
    """src's colours moved k of the way to ref's (per channel mean and spread): LSW2's background is a pale blue wash"""
    import math, numpy as np
    def stat(x):                                  # from whole sums: the same on every system
        x = x.astype(np.int64); n = x.size; s = int(x.sum()); q = int((x * x).sum())
        return s / n, math.sqrt((q * n - s * s) / (n * n))
    s8, r8 = np.asarray(src), np.asarray(ref); a = s8.astype(float); out = a.copy()
    for i in range(3):
        (am, ad), (rm, rd) = stat(s8[..., i]), stat(r8[..., i])
        out[..., i] = (a[..., i] - am) / (ad + 1e-6) * rd + rm
    return Image.fromarray(np.clip(a * (1 - k) + out * k, 0, 255).astype('uint8'))


LSW1_SIZE = 231                 # height the LSW1 picture is drawn at: Qui-Gon and Obi-Wan both fit left of the seam (#219)
LSW1_LEFT = 75                  # columns cut off its left edge: Qui-Gon's lightsaber hilt is then just inside the picture's edge
LSW1_CEILING = 48               # its top rows, dark ceiling above the lightsabers, stretched to fill the height
LSW2_RIGHT = 38                 # columns the LSW2 picture is moved to the right: Han is clear of the seam, Luke's hand fits


def pic1_split(frame, pic1):
    """480x272: the LSW1 frame (Qui-Gon, Obi-Wan) left of a diagonal from (180, 0) to (300, 272), the LSW2 picture (Han,
    Leia, Luke, Vader) right of it, the edge softened over a few pixels"""
    from PIL import ImageDraw, ImageFilter
    W, H = 480, 272
    l2 = pic1.convert('RGB')
    if l2.size != (W, H): l2 = ImageOps.fit(l2, (W, H), Image.LANCZOS)
    a, b = LSW1_MOVIE[frame.height][1]; c = frame.crop((0, a, frame.width, b)); k = LSW1_SIZE / c.height
    w = round(k * (4 / 3) * LSW1_LINES)                                              # the movie is shown 4:3
    top = H - round(k * (c.height - LSW1_CEILING))
    p = Image.new('RGB', (w, H))
    p.paste(c.crop((0, 1, c.width, LSW1_CEILING)).resize((w, top), Image.BICUBIC), (0, 0))      # row 0 is darkened by the letterbox
    p.paste(c.crop((0, LSW1_CEILING, c.width, c.height)).resize((w, H - top), Image.LANCZOS), (0, top))
    c = _tone(p.crop((LSW1_LEFT, 0, w, H)), l2)
    left, right = Image.new('RGB', (W, H)), Image.new('RGB', (W, H))
    left.paste(c, (0, 0)); right.paste(l2, (LSW2_RIGHT, 0))
    assert c.width > 300 + 8 and LSW2_RIGHT < 180 - 8                                    # no empty edge at the seam
    m = Image.new('L', (W, H), 0)
    ImageDraw.Draw(m).polygon([(0, 0), (180, 0), (300, H), (0, H)], fill=255)
    return Image.composite(left, right, m.filter(ImageFilter.GaussianBlur(1.2)))


def lsw12(psc, gsc, pic1=None, frame=None):
    import title
    L = title.combined_image(psc, gsc, real=True)
    L = L.crop(L.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox())
    icon = Image.new('RGBA', (144, 80), (0, 0, 0, 255))
    s = fit(L, 140, 76); icon.alpha_composite(s, ((144 - s.width) // 2, (80 - s.height) // 2))
    icon = icon.convert('RGB')
    out = {'ICON0.PNG': png(icon, optimize=True)}
    if pic1 is not None and frame is not None:
        out['PIC1.PNG'] = png(pic1_split(frame, pic1), optimize=True)
    for kw in [dict(optimize=True)] + [dict(compress_level=c) for c in range(9, 0, -1)]:
        save = pad_png(png(icon, **kw), SAVE_ICON_SIZE)
        if save: break
    else: raise ValueError('save icon: no encoding fits %d bytes' % SAVE_ICON_SIZE)
    out['psp_icon0.png'] = save
    for k, v in out.items():                                           # check what the PSP reads
        im = Image.open(__import__('io').BytesIO(v)); im.load()
        want = (480, 272) if k == 'PIC1.PNG' else (144, 80)
        if im.size != want or im.info.get('interlace') or im.mode not in ('RGB', 'RGBA'):
            raise ValueError('%s: %r %s %r' % (k, im.size, im.mode, im.info))
    return out


def main_lsw12(psc, gsc, out, pic1=None, pss=None):
    os.makedirs(out, exist_ok=True)
    fr = lsw1_frame(pss) if pss else None
    p1 = Image.open(pic1) if pic1 else None
    for k, v in lsw12(open(psc, 'rb').read(), open(gsc, 'rb').read(), p1, fr).items():
        open(os.path.join(out, k), 'wb').write(v); print('wrote', os.path.join(out, k), len(v))


ASSETS = os.environ.get('LSW1_XMB_ASSETS') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'xmb')


def main(gsc='work/lsw1/levels/titles/titles.gsc', out='build/xmb'):
    os.makedirs(out, exist_ok=True)
    bg, ic = os.path.join(ASSETS, 'background.webp'), os.path.join(ASSETS, 'icon.png')
    if os.path.exists(bg) and os.path.exists(ic):
        ImageOps.fit(Image.open(bg).convert('RGB'), (480, 272), Image.LANCZOS).save(os.path.join(out, 'PIC1.PNG'))
        ImageOps.fit(Image.open(ic).convert('RGBA'), (144, 80), Image.LANCZOS).save(os.path.join(out, 'ICON0.PNG'))
        print('wrote', out, 'from', ASSETS)
        return
    L = logo(open(gsc, 'rb').read())
    icon = Image.new('RGBA', (144, 80), (0, 0, 0, 0))
    s = fit(L, 140, 76); icon.alpha_composite(s, ((144 - s.width) // 2, (80 - s.height) // 2))
    icon.save(os.path.join(out, 'ICON0.PNG'))
    bg = Image.new('RGBA', (480, 272), (0, 0, 0, 255)); r = random.Random(1977)
    for _ in range(420):
        x, y, v = r.randrange(480), r.randrange(272), r.choice((70, 110, 160, 220, 255))
        bg.putpixel((x, y), (v, v, min(255, v + 20), 255))
    s = fit(L, 300, 120); bg.alpha_composite(s, ((480 - s.width) // 2, 34))
    bg.convert('RGB').save(os.path.join(out, 'PIC1.PNG'))
    print('wrote', out, 'logo', L.size)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--lsw12']: main_lsw12(*sys.argv[2:7])
    else: main(*sys.argv[1:])

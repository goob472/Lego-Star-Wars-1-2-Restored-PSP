"""XMB artwork.

Preferred source: the user-supplied images in assets/xmb/ (background.webp = fan-art backdrop, icon.png = title
logo on a starfield), scaled and centre-cropped to PIC1.PNG 480x272 and ICON0.PNG 144x80.
Fallback (when those are missing): LSW1's own title logo texture (levels/titles/titles.gsc), the logo fit on a
transparent ICON0 and over a generated black starfield for PIC1.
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
    main(*sys.argv[1:])

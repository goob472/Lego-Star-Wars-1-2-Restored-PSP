"""Boot legal screen: put LSW1's legal/credits screen into LSW2-PSP's psp_legal*.psc scenes (build time).

LSW2-PSP's `stuff/psp_legal*.psc` hold one 512x512 CLUT8 texture drawn full screen; LSW1's `stuff/legal_<lang>.gsc`
hold one 1024x1024 CLUT8 texture with the same full-screen framing. The LSW1 image is area-resampled to 512x512
(Lanczos, so the small print stays readable), re-quantized to 256 colours and written as a swizzled PSP CLUT8 TST0,
padded to the original chunk size so every later chunk keeps its offset (as title.py does).

legal.py <lsw2 psp_legal.psc> <lsw1 legal.gsc> <out.psc>"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tst0
from nu20 import chunks, replace_chunk

# LSW2-PSP scene -> LSW1 source (LSW1 has no German legal screen; its English one is used)
LANGS = {'psp_legal': 'legal_english', 'psp_legal_english': 'legal_english', 'psp_legal_danish': 'legal_danish',
         'psp_legal_french': 'legal_french', 'psp_legal_german': 'legal_english',
         'psp_legal_italian': 'legal_italian', 'psp_legal_spanish': 'legal_spanish'}


def _image(gsc):
    from PIL import Image
    g = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    G, _ = tst0.parse_ps2(gsc[g['TST0'][0]:g['TST0'][0] + g['TST0'][1]])
    t = tst0.decode_ps2(G[0])
    im = Image.new('RGBA', (t['w'], t['h'])); im.putdata([tuple(t['clut'][i]) for i in t['idx']])
    return im


def build(psc, gsc):
    from PIL import Image
    c = {t: (p, s) for t, p, s in chunks(psc)[0]}
    tp, ts = c['TST0']
    old = tst0.parse_psp(psc[tp:tp + ts])
    if len(old) != 1 or (old[0]['w'], old[0]['h']) != (512, 512):
        raise ValueError('unexpected LSW2 legal textures: %r' % [(t['w'], t['h']) for t in old])
    im = _image(gsc)
    if im.size[0] != im.size[1]: raise ValueError('unexpected LSW1 legal size %r' % (im.size,))
    im = im.resize((512, 512), Image.LANCZOS)
    q = im.quantize(256, method=Image.FASTOCTREE)
    pal = q.getpalette('RGBA')[:256 * 4]
    clut = [tuple(pal[i * 4:i * 4 + 4]) for i in range(len(pal) // 4)]
    new = bytearray(tst0.encode_psp([dict(w=512, h=512, bpp=8, idx=list(q.getdata()), clut=clut)], file_off=tp, swz=True))
    if len(new) > ts: raise ValueError('new TST0 (%d) larger than the original (%d)' % (len(new), ts))
    new += bytes(ts - len(new)); struct.pack_into('<I', new, 4, ts)
    out = replace_chunk(psc, 'TST0', bytes(new))
    assert len(out) == len(psc)
    return out


if __name__ == '__main__':
    out = build(open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read())
    open(sys.argv[3], 'wb').write(out); print('wrote', sys.argv[3], len(out))

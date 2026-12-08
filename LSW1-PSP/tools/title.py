"""Title screen: put LSW1's logo into LSW2-PSP's title scene.

Both games' titles scenes carry exactly one 512x256 texture: the game logo, framed the same way, so only
TST0 changes. LSW2's is 16-bit 5551 (swizzled); LSW1's PS2 logo is 8-bit CLUT, which is written as a swizzled
PSP CLUT8 texture (the format all converted scenes use). The new TST0 is padded to the original chunk size so
every later chunk (MS00, DISP, ...) keeps its offset; DISP refers to MS00 by relative offsets.

title.py <lsw2 titles.psc> <lsw1 titles.gsc> <out.psc>"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tst0
from nu20 import chunks, replace_chunk


def build(psc, gsc):
    c = {t: (p, s) for t, p, s in chunks(psc)[0]}
    tp, ts = c['TST0']
    old = tst0.parse_psp(psc[tp:tp + ts])
    if len(old) != 1 or (old[0]['w'], old[0]['h']) != (512, 256):
        raise ValueError('unexpected LSW2 title textures: %r' % [(t['w'], t['h']) for t in old])
    g = {t: (p, s) for t, p, s in chunks(gsc)[0]}
    gp, gs = g['TST0']
    G, _ = tst0.parse_ps2(gsc[gp:gp + gs])
    logo = tst0.decode_ps2(G[0])
    if (logo['w'], logo['h']) != (512, 256):
        raise ValueError('unexpected LSW1 logo size %dx%d' % (logo['w'], logo['h']))
    new = bytearray(tst0.encode_psp([logo], file_off=tp, swz=True))
    if len(new) > ts:
        raise ValueError('new TST0 (%d) larger than the original (%d)' % (len(new), ts))
    new += bytes(ts - len(new)); struct.pack_into('<I', new, 4, ts)
    out = replace_chunk(psc, 'TST0', bytes(new))
    assert len(out) == len(psc)
    return out


if __name__ == '__main__':
    out = build(open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read())
    open(sys.argv[3], 'wb').write(out); print('wrote', sys.argv[3], len(out))

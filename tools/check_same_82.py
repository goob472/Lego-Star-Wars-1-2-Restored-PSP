#!/usr/bin/env python
"""Issue #82: the parts of the build that once gave other bytes on Windows than on macOS, on made-up input (no discs needed).
The expected values are the same on both. About 10 seconds.

    python tools/check_same_82.py [atracdenc]     (default: this system's own, tools/full_build.py tools_env)"""
import hashlib, io, os, subprocess, sys, tempfile, wave
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), 'LSW1-PSP', 'tools'), HERE]
import numpy as np                                                      # noqa: E402
from PIL import Image                                                   # noqa: E402
import clut, exact                                                      # noqa: E402

WANT = dict(clut='f4cd4db2f42b8d7c', small='95760e17cc27cdc5', png='c2eb6cbac0c3b6ca', maths='d682bb11a936ab82', sound='40954a6c0585c9a2')
h = lambda b: hashlib.sha256(b).hexdigest()[:16]


def noise(n, seed):
    """n whole numbers 0..65535 (xorshift: the same everywhere)"""
    out = np.empty(n, np.int64); x = seed
    for i in range(n):
        x ^= x << 13 & 0xffffffff; x ^= x >> 17; x ^= x << 5 & 0xffffffff; out[i] = x & 0xffff
    return out


def picture():
    y, x = np.mgrid[0:128, 0:128]; n = noise(128 * 128, 7).reshape(128, 128) % 9
    return Image.fromarray(np.stack([x * 2, y * 2, (x * y // 64 + n) % 256, np.where(x + y < 60, 0, 255 - n * 3)], 2).astype('uint8'), 'RGBA')


def triangle(t, period, amp):
    return abs((t % period) * 4 - 2 * period) * amp // period - amp


def sound(path):
    """6 s of stereo: quiet steady and sliding tones with noise (whole numbers only). The encoder with each system's own sine
    functions gave four other frames here on macOS than on Windows."""
    t = np.arange(44100 * 6, dtype=np.int64); n = noise(len(t), 99) - 32768
    left = triangle(t, 100, 900) + triangle(t * (1000 + t // 500) // 1000, 143, 450) + triangle(t, 301, 300) + n // 200
    right = triangle(t, 107, 900) + triangle(t, 154, 450) + n[::-1] // 200
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes(np.clip(np.stack([left, right], 1), -32768, 32767).astype('<i2').tobytes())


def main():
    bad = 0; got = {}
    im = picture(); idx, pal = clut.quantize(im); got['clut'] = h(idx + bytes(v for c in pal for v in c))
    a = np.asarray(im).astype(int); ours = np.asarray(pal)[np.frombuffer(idx, 'u1')].reshape(a.shape)
    pil = np.asarray(im.quantize(256, method=Image.Quantize.FASTOCTREE).convert('RGBA')).astype(int)
    e, f = ((ours - a) ** 2).mean() ** .5, ((pil - a) ** 2).mean() ** .5
    print('%s colours: error %.2f, Pillow %.2f' % ('ok  ' if e < f else 'FAIL', e, f)); bad += e >= f
    few = Image.fromarray(np.asarray(im) // 128 * 128); idx, pal = clut.quantize(few)
    ok = (np.asarray(pal)[np.frombuffer(idx, 'u1')].reshape(a.shape) == np.asarray(few)).all(); bad += not ok
    print('%s a picture with few colours stays exact' % ('ok  ' if ok else 'FAIL'))
    small = im.resize((97, 61), Image.LANCZOS); got['small'] = h(small.tobytes())             # as the logos are made smaller,
    b = io.BytesIO(); small.convert('RGB').save(b, 'PNG', optimize=True); got['png'] = h(b.getvalue())      # and ICON0.PNG and PIC1.PNG written
    x = (noise(20000, 5) - 32768) / 4096.0; f = exact; ang = [v for a, b in zip(x[::2].tolist(), x[1::2].tolist())
                                                             for v in (f.sin(a), f.cos(a), f.tan(a), f.atan2(a, b), f.asin(a / 8), f.hypot(a, b))]
    v = x[:19998].reshape(-1, 3); ang += exact.dot(v, v[0]).tolist() + exact.dot(v, v[1:4]).ravel().tolist() + np.linalg.norm(v, axis=1).tolist() + v.mean(1).tolist()
    ang += [sum(v[:, 0].tolist()), float(v.sum()), float(v.mean())]
    got['maths'] = h(np.array(ang, '<f8').tobytes())
    enc = sys.argv[1] if len(sys.argv) > 1 else None
    if not enc:
        import full_build as FB
        enc = FB.Build.tools_env(None)['ATRACDENC']
    with tempfile.TemporaryDirectory() as d:
        w, r = os.path.join(d, 'a.wav'), os.path.join(d, 'a.raw'); sound(w)
        subprocess.run([enc, '-e', 'atrac3plus', '--container', 'raw', '-i', w, '-o', r], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, AT3P_FRAMESZ='744'))
        got['sound'] = h(open(r, 'rb').read())
    for k, v in got.items():
        ok = v == WANT[k]; bad += not ok; print('%s %s: %s%s' % ('ok  ' if ok else 'FAIL', k, v, '' if ok else ', expected ' + WANT[k]))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL')); sys.exit(bool(bad))


if __name__ == '__main__': main()

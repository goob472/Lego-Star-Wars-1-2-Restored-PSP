"""LSW1's intro movie as a PSP movie (issue #218), from the player's disc, nothing kept in the repository.

  pmf(pss, ffmpeg=None, atracdenc=None, check=None) -> bytes of a .pmf (PSMF 0014), or None: no FFmpeg, no movie, no C library
    picture  MPEG-2, 640x448 (Europe 640x512) shown 4:3, letterboxed (xmb_art.LSW1_MOVIE): read by FFmpeg, scaled to the PSP's width, 8 lines of
             288 cut off at the top and at the bottom, H.264 by lswfast.c (lsw_h264_*), which writes what LSW2's movies hold
    sound    16-bit PCM (48000 Hz, private stream 1, SShd header), to 44100 Hz, ATRAC3plus by our atracdenc, 744 bytes
             a frame (128 kbit/s) as in LSW2's movies
    file     packs of 2048 bytes laid out like LSW2's: a system header and the sizes of the pictures before every whole picture,
             a time stamp at the first picture that starts in a pack 16 or more after the last one, sound frames with their 8-byte header
  pmf.py <demointro.pss> <out.pmf>"""
import ctypes, os, struct, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image

W, H, GOP, QP = 480, 272, 59, 24
TICK, START = 3003, 90000                      # one picture in 1/90000 s; the first picture's time
ADELAY = 4931                                  # the sound coder's delay, 2416 samples, in 1/90000 s; a sound frame has 2048 samples
MOST = 2000000                                 # bits a second and bits of buffer, what the pictures' own header promises
ASIZE = 744                                    # bytes of a sound frame


def _packets(d):
    p, n = 0, len(d)
    while p + 9 < n:
        if d[p:p + 3] != b'\0\0\1': p = d.find(b'\0\0\1', p + 1); p = n if p < 0 else p; continue
        i = d[p + 3]
        if i == 0xba: p += 14 + (d[p + 13] & 7); continue
        if i == 0xb9: break
        k = 6 + struct.unpack_from('>H', d, p + 4)[0]
        if i == 0xbd: yield d[p + 9 + d[p + 8]:p + k]
        p += k


def sound(d):
    """the movie's PCM: (rate, int16 [samples, 2])"""
    a = b''.join(x[4:] for x in _packets(d))
    if a[:4] != b'SShd' or a[32:36] != b'SSbd': raise ValueError('no PCM sound in the movie')
    kind, rate, ch, step = struct.unpack_from('<4I', a, 8); size = struct.unpack_from('<I', a, 36)[0]
    if kind != 1 or ch != 2: raise ValueError('the movie\'s sound is of another kind (%d, %d channels)' % (kind, ch))
    b = a[40:40 + size]; n = len(b) // (2 * step)
    return rate, np.frombuffer(b[:n * 2 * step], '<i2').reshape(-1, 2, step // 2).transpose(0, 2, 1).reshape(-1, 2)


def to_44100(x):
    """48000 -> 44100 Hz (147 : 160), a windowed sinc in whole numbers: the same on every system"""
    import math
    L, M, half = 147, 160, 24; taps = 2 * half; fc = .5 * L / M * .96 * 2
    c = np.zeros((L, taps), 'i8')
    for p in range(L):
        for k in range(taps):
            t = k - half + 1 - p / L; w = .42 + .5 * math.cos(math.pi * t / half) + .08 * math.cos(2 * math.pi * t / half) if abs(t) < half else 0
            c[p, k] = math.floor((fc if t == 0 else math.sin(math.pi * fc * t) / (math.pi * t)) * w * 32768 + .5)
        c[p, half - 1 + (p > L // 2)] += 32768 - c[p].sum()                      # every phase passes a constant unchanged
    n = len(x) * L // M; at = np.arange(n, dtype='i8') * M; i, ph = at // L, at % L
    y = np.pad(x.astype('i8'), ((half, half + 1), (0, 0))); o = np.zeros((n, 2), 'i8')
    for k in range(taps): o += y[i + k + 1] * c[ph, k][:, None]
    return np.clip((o + 16384) >> 15, -32768, 32767).astype('<i2')


def atrac3plus(x, exe=None):
    """[sound frames of ASIZE bytes] of 44100 Hz stereo x"""
    import wave
    exe = exe or os.environ.get('ATRACDENC')
    with tempfile.TemporaryDirectory() as t:
        w = wave.open(os.path.join(t, 'a.wav'), 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(x.tobytes()); w.close()
        r = subprocess.run([exe, '-e', 'atrac3plus', '-i', 'a.wav', '-o', 'a.oma'], cwd=t, capture_output=True, env=dict(os.environ, AT3P_FRAMESZ=str(ASIZE)))
        if r.returncode or not os.path.isfile(os.path.join(t, 'a.oma')): raise RuntimeError('atracdenc failed: %s' % r.stderr.decode('utf-8', 'replace')[-300:])
        with open(os.path.join(t, 'a.oma'), 'rb') as f: b = f.read()
    if b[:3] != b'EA3' or b[32] != 1: raise RuntimeError('atracdenc made no ATRAC3plus')
    size = ((struct.unpack_from('>H', b, 34)[0] & 0x3ff) + 1) * 8; b = b[96:]
    if size != ASIZE: raise RuntimeError('atracdenc made frames of %d bytes, not %d' % (size, ASIZE))
    return [b[i:i + size] for i in range(size, len(b) - size + 1, size)]          # without the first frame: then the delay is LSW2's


def pictures(pss, ffmpeg):
    """the movie's pictures as planar 4:2:0, full range (what LSW2's movies are), W x H"""
    import io, xmb_art
    from concurrent.futures import ThreadPoolExecutor
    lines = xmb_art.movie_height(pss); top, bot = xmb_art.LSW1_MOVIE[lines][1]
    def one(png):
        im = Image.open(io.BytesIO(png)).convert('RGB'); h = round((bot - top) * (4 / 3) ** -1 * W / xmb_art.LSW1_LINES)
        im = im.crop((0, top, im.width, bot)).resize((W, h), Image.BICUBIC).crop((0, (h - H) // 2, W, (h - H) // 2 + H))
        a = np.asarray(im).astype('i4'); r, g, b = a[..., 0], a[..., 1], a[..., 2]
        y = (19595 * r + 38470 * g + 7471 * b + 32768) >> 16
        half = lambda p: p[::2, ::2] + p[1::2, ::2] + p[::2, 1::2] + p[1::2, 1::2]
        r, g, b = half(r), half(g), half(b)                                      # four times the mean
        u = (-11059 * r - 21709 * g + 32768 * b + (128 << 18) + (1 << 17) - 1) >> 18; v = (32768 * r - 27439 * g - 5329 * b + (128 << 18) + (1 << 17) - 1) >> 18
        return b''.join(np.clip(p, 0, 255).astype('u1').tobytes() for p in (y, u, v))
    err = tempfile.TemporaryFile()                                               # not a pipe: nobody reads it before the end
    r = subprocess.Popen([ffmpeg, '-v', 'error', '-flags:v', '+bitexact', '-idct', 'simple', '-i', pss, '-sws_flags', 'bicubic+accurate_rnd+full_chroma_int+full_chroma_inp+bitexact',
                          '-pix_fmt', 'rgb24', '-compression_level', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], stdout=subprocess.PIPE, stderr=err)
    def pngs():
        f = r.stdout
        while True:
            h = f.read(8)
            if not h: return
            o = [h]
            while True:
                c = f.read(8)
                if len(c) < 8: return                                            # cut short: reported below
                n = struct.unpack('>I', c[:4])[0]; o += [c, f.read(n + 4)]
                if c[4:] == b'IEND': break
            yield b''.join(o)
    try:
        with ThreadPoolExecutor(os.cpu_count() or 4) as ex: out = list(ex.map(one, pngs()))
        bad = r.wait()
    finally:
        if r.poll() is None: r.kill(); r.wait()
        r.stdout.close(); err.seek(0); text = err.read().decode('utf-8', 'replace'); err.close()
    if bad or not out: raise RuntimeError('%s could not read %s: %s' % (ffmpeg, pss, text[-400:]))
    if lines == 512: out = [out[n * 1001 // 1200] for n in range(len(out) * 1200 // 1001)]      # 25 a second to 30000 / 1001: one in five or six is shown twice
    return out


def h264(pics, check=None):
    """[bytes of each picture]; every GOP-th is a whole one. check: a list that gets the decoded pictures"""
    import fastlib
    from concurrent.futures import ThreadPoolExecutor
    L = fastlib.lib
    def group(g, first=QP):
        part = pics[g * GOP:(g + 1) * GOP]; buf = ctypes.create_string_buffer(1 << 20); rec = ctypes.create_string_buffer(W * H * 3 // 2); used = ctypes.c_int64()
        for qp in range(first, 52):
            e = L.lsw_h264_open(); out = []; dec = []
            for k, p in enumerate(part):
                n = L.lsw_h264_picture(e, p, k, k == 0, k or (GOP if g else 0), g, qp, len(buf), buf, len(buf), ctypes.byref(used), rec)
                out.append(buf.raw[:n]); dec.append(rec.raw if check is not None else None)
            L.lsw_h264_close(e)
            if sum(map(len, out)) * 8 * 90000 <= MOST * TICK * len(part): break
        return out, dec, qp
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex: r = list(ex.map(group, range((len(pics) + GOP - 1) // GOP)))
    full = MOST; g = 0                                                           # the decoder's buffer, full after the first second: never empty
    while g < len(r):
        level = full
        for x in r[g][0]:
            level -= len(x) * 8
            if level < 0: break
            level = min(MOST, level + MOST * TICK // 90000)
        if level < 0 and r[g][2] < 51: r[g] = group(g, r[g][2] + 1); continue
        full = level; g += 1
    if check is not None: check.extend(x for _, d, _q in r for x in d)
    return [x for o, _, _q in r for x in o]


def _atime(k): return START - ADELAY + k * 2048 * 100 // 49        # sound frame k, 1/90000 s (44100 Hz)


def _stamp(t, mark): return bytes([mark << 4 | (t >> 30 & 7) << 1 | 1, t >> 22 & 255, (t >> 15 & 127) << 1 | 1, t >> 7 & 255, (t & 127) << 1 | 1])


def _pack(t):                                  # pack header; t in 1/27000000 s, 10 Mbit/s
    b, x = divmod(t, 300); r = 25000
    v = 1 << 46 | (b >> 30 & 7) << 43 | 1 << 42 | (b >> 15 & 32767) << 27 | 1 << 26 | (b & 32767) << 11 | 1 << 10 | x << 1 | 1
    return b'\0\0\1\xba' + v.to_bytes(6, 'big') + (r << 2 | 3).to_bytes(3, 'big') + b'\xf8'


SYSTEM = bytes.fromhex('000001bb000c80c35180f07fb9e0fbbde008')      # rate, one picture and one sound stream and their buffers


def mux(aus, snd):
    """PSMF of pictures aus (every GOP-th whole) and sound frames snd"""
    V = b''.join(aus); start = [0]
    for a in aus: start.append(start[-1] + len(a))
    size = len(snd[0]); head = bytes([0x0f, 0xd0]) + (1 << 13 | 2 << 10 | (size // 8 - 1)).to_bytes(2, 'big') + bytes(4)
    A = b''.join(head + f for f in snd); size += 8
    out = []; marks = []; vp = ap = 0; au = 0; stamped = -99; t = 30054 * 300; step = 2048 * 27000000 // 1250000
    dts = lambda k: (START - TICK + k * TICK) * 300
    while vp < len(V) or ap < len(A):
        while au + 1 < len(aus) and start[au + 1] <= vp: au += 1                 # the picture at vp
        gone = max(0, min(len(aus), (t // 300 - START) // TICK + 2)); vfull = vp - start[gone]
        afull = ap - max(0, (t // 300 - START + ADELAY) * 49 // 204800 + 1) * size
        v = vp < len(V) and vfull + 2048 <= 251 * 1024 and dts(au) - t < 27000000
        a = ap < len(A) and afull + 2048 <= 4 * 1024
        if v and a: v = dts(au) <= _atime(ap // size) * 300
        if not v and not a: t += step; continue
        if not vp: v = True                                                      # the first pack is the picture's
        b = _pack(t); t += step
        if v:
            whole = au % GOP == 0 and start[au] == vp; end = min(len(V), next((start[k] for k in range((au // GOP + 1) * GOP, len(aus), GOP)), len(V)))
            if whole: marks.append((len(out), au)); b += SYSTEM + bytes(260)
            room = 2048 - len(b) - 9; first = next((k for k in range(au, min(au + 200, len(aus))) if start[k] >= vp), None)
            here = first is not None and start[first] < min(end, vp + room - 10) and (whole or first - stamped >= 16)
            ext = b''
            if here: ext = _stamp(START + first * TICK, 3) + _stamp(START - TICK + first * TICK, 1); stamped = first
            if whole: ext += b'\x1e\x60\xfb'
            n = min(room - len(ext), end - vp); rest = room - len(ext) - n; stuff = rest if rest < 8 else 0; rest -= stuff
            b += b'\0\0\1\xe0' + (3 + len(ext) + stuff + n).to_bytes(2, 'big') + bytes([0x81, (0xc0 if here else 0) | whole, len(ext) + stuff]) + ext + b'\xff' * stuff + V[vp:vp + n]; vp += n
        else:
            k = -(-ap // size); to = k * size - ap                                # the first frame that starts in this pack, and where
            stamp = k * size < len(A) and to < 2048 - len(b) - 18; ext = _stamp(_atime(k), 2) if stamp else b''
            if not ap: ext += b'\x1e\x60\x04'
            room = 2048 - len(b) - 13 - len(ext); n = min(room, len(A) - ap); rest = room - n; stuff = rest if rest < 8 else 0; rest -= stuff
            b += b'\0\0\1\xbd' + (7 + len(ext) + stuff + n).to_bytes(2, 'big') + bytes([0x81, 0x80 * stamp | (not ap), len(ext) + stuff]) + ext + b'\xff' * stuff
            b += bytes(2) + (to if stamp else 0xffff).to_bytes(2, 'big') + A[ap:ap + n]; ap += n
        if rest: b += b'\0\0\1\xbe' + (rest - 6).to_bytes(2, 'big') + b'\xff' * (rest - 6)
        assert len(b) == 2048, len(b)
        out.append((b, v, vp))
    packs = [bytearray(p[0]) for p in out]
    for at, g in marks:                                                          # the pictures of the group: in which pack the first four end, all sizes
        n = min(GOP, len(aus) - g); ends = []
        for k in range(g + 1, g + 1 + min(4, n)): ends.append(next(i for i in range(at, len(out)) if out[i][1] and out[i][2] >= start[k]) - at)
        e = b'\0\0\1\xbf\0\xfe\x01\xe0' + struct.pack('>4H', *(ends + [0] * 4)[:4]) + bytes(4) + struct.pack('>HH', 4 * GOP + 2, n)
        e += b''.join((0x800000 | len(aus[g + k])).to_bytes(4, 'big') for k in range(n)); packs[at][32:292] = e.ljust(260, b'\0')
    body = b''.join(packs); last = START + len(aus) * TICK
    h = b'PSMF0014' + struct.pack('>II', 2048, len(body)) + bytes(64) + _head(last)
    return h.ljust(2048, b'\0') + body


def _head(last):
    b = struct.pack('>I', 78) + (START).to_bytes(6, 'big') + last.to_bytes(6, 'big') + struct.pack('>II', 25000, START) + b'\x02\x01' + struct.pack('>I', 52)
    b += START.to_bytes(6, 'big') + last.to_bytes(6, 'big') + b'\0\1' + struct.pack('>I', 34) + b'\0\2'
    b += bytes([0xe0, 0, 0x20, 0xfb]) + bytes(8) + bytes([W // 16, H // 16, 0, 0]) + bytes([0xbd, 0, 0x20, 0x04]) + bytes(10) + b'\x02\x02'
    return b.ljust(96, b'\0')


def pmf(pss, ffmpeg=None, atracdenc=None, check=None):
    import fastlib, xmb_art
    ff = ffmpeg or xmb_art.find_ffmpeg()
    if not ff or not fastlib.lib or not os.path.isfile(pss): return None
    with open(pss, 'rb') as f: d = f.read()
    rate, x = sound(d); x = to_44100(x) if rate == 48000 else x
    aus = h264(pictures(pss, ff), check); snd = atrac3plus(x, atracdenc)
    n = -(-(len(aus) * TICK + ADELAY) * 49 // 204800)
    return mux(aus, snd[:n])


if __name__ == '__main__':
    b = pmf(sys.argv[1]); print(b and len(b))
    if b: open(sys.argv[2], 'wb').write(b)

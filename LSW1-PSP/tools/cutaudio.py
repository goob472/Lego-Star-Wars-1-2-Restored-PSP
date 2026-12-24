"""LSW1 cutscene audio (PS2 stereo pair <name>_l.vag/_r.vag, 44.1 kHz) -> LSW2-PSP ATRAC3plus .at3.

usage: cutaudio.py [--music] [name ...]   (no names = every pair) -> build/cutaudio/<name>.at3
       --music: LSW1 level/hub music (audio/_music) -> build/musicaudio/<name>.at3

ffmpeg decodes/joins the VAGs; ext/atracdenc (patched: AT3P_FRAMESZ) encodes raw ATRAC3plus with 744-byte frames
(LSW2's own cutscene streams use exactly that: ~132 kbit/s); the RIFF header is LSW2's layout (fmt 0x34 with the
Sony codec-config bytes 0x28,0x5c that the PSP decoder reads: frame size = ((cfg & 0x3ff) + 1) * 8).
"""
import sys, os, glob, struct, subprocess, threading
from multiprocessing.pool import ThreadPool
SRC = 'work/lsw1/audio/_cutscenes/pl2_ps2'
OUT = 'build/cutaudio'
ENC = os.environ.get('ATRACDENC') or os.path.abspath('ext/atracdenc/build/src/atracdenc.exe')
FFMPEG = os.environ.get('FFMPEG') or 'ffmpeg'
MUSIC_SRC = 'work/lsw1/audio/_music'
MUSIC_OUT = 'build/musicaudio'
if os.environ.get('CUTAUDIO_MUSIC') == '1': SRC, OUT = MUSIC_SRC, MUSIC_OUT
FRAME = 744
SAMPLES = 2048


DELAY = 0x800   # samples of encoder delay at the stream start (fact word 2, loop start)


def riff(raw, nframes, loop=None):
    """LSW2-PSP RIFF/ATRAC3plus wrapper. loop (music): a 'smpl' chunk looping the whole track, as LSW2's own
    music files have; its streaming player does not start a music track without one (silent levels)."""
    if loop is None: loop = os.environ.get('CUTAUDIO_MUSIC') == '1'
    cfg = 0x2800 | (FRAME // 8 - 1)
    fmt = struct.pack('<HHIIHHHHI16s', 0xFFFE, 2, 44100, FRAME * 44100 // SAMPLES, FRAME, 0, 0x22, 0x800, 3,
                      bytes.fromhex('bfaa23e958cb7144a119fffa01e4ce62'))
    fmt += struct.pack('<H', 1) + struct.pack('>H', cfg) + bytes(8)      # version 1, config (big-endian), reserved
    # fact sample count: sceAtracSetData rejects a header whose count + start delay + 368 (ATRAC3plus decoder
    # tail) runs past the encoded frames (ATRAC_BAD_CODEC_PARAMS 0x80630008: silent music and cutscenes).
    # Sony's own files: music leaves exactly that 368, LSW2's cutscene streams declare two frames less.
    total = nframes * SAMPLES - DELAY - 368 if loop else (nframes - 2) * SAMPLES
    fact = struct.pack('<II', total, DELAY)
    body = b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'fact' + struct.pack('<I', len(fact)) + fact
    if loop:   # layout copied from LSW2's music files (sample period 1/44100 s, unity note 60, one forward loop)
        smpl = struct.pack('<9I', 0, 0, 0x5894, 60, 0, 0, 0, 1, 0x18) + \
               struct.pack('<6I', 0, 0, DELAY, DELAY + total - 1, 0, 0)
        body += b'smpl' + struct.pack('<I', len(smpl)) + smpl
    body += b'data' + struct.pack('<I', len(raw)) + raw
    return b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WAVE' + body


_running = set(); _lock = threading.Lock(); _failed = threading.Event()


def run(cmd, **k):
    """a program to its end. Once one track has failed those of the others are stopped, and no more start"""
    with _lock:
        if _failed.is_set(): raise RuntimeError('stopped')
        p = subprocess.Popen(cmd, **k); _running.add(p)
    rc = p.wait()
    with _lock: _running.discard(p)
    if rc: raise subprocess.CalledProcessError(rc, cmd)


def stop():
    with _lock:
        _failed.set()
        for p in _running: p.kill()


def write(path, d):
    """whole or not at all: one that is there counts as done in the next run"""
    with open(path + '.part', 'wb') as f: f.write(d)
    os.replace(path + '.part', path)


def rewrap(path, loop):
    """Rewrite an existing .at3's header (e.g. add the music loop) without re-encoding."""
    d = open(path, 'rb').read(); i = 12
    while i < len(d) - 8:
        t = d[i:i + 4]; n = struct.unpack_from('<I', d, i + 4)[0]
        if t == b'data': raw = d[i + 8:i + 8 + n]; break
        i += 8 + n + (n & 1)
    write(path, riff(raw, len(raw) // FRAME, loop))


def convert(name):
    out = os.path.join(OUT, name + '.at3')
    l, r = os.path.join(SRC, name + '_l.vag'), os.path.join(SRC, name + '_r.vag')
    if os.path.exists(out) and os.path.getmtime(out) > os.path.getmtime(l): return name, 'cached'
    wav, rawp = (os.path.join(OUT, '%s.%d.%s' % (name, os.getpid(), e)) for e in ('wav', 'raw'))      # not those of a killed run's encoder
    if os.path.basename(FFMPEG).lower().startswith('vag2wav'):   # macOS Setup: our own decoder, same samples (tools/mac/check_vag2wav.py)
        run([FFMPEG, l, r, wav])
    else: run([FFMPEG, '-v', 'error', '-y', '-i', l, '-i', r, '-filter_complex',
                    '[0:a][1:a]join=inputs=2:channel_layout=stereo[a]', '-map', '[a]', '-ar', '44100',
                    '-c:a', 'pcm_s16le', wav])
    env = dict(os.environ, AT3P_FRAMESZ=str(FRAME))
    run([ENC, '-e', 'atrac3plus', '--container', 'raw', '-i', os.path.abspath(wav), '-o',
                    os.path.abspath(rawp)], env=env, stdout=subprocess.DEVNULL)
    with open(rawp, 'rb') as f: raw = f.read()
    if len(raw) % FRAME: raise RuntimeError('%s: %d encoded bytes, not a whole number of frames' % (name, len(raw)))
    write(out, riff(raw, len(raw) // FRAME))
    os.remove(wav); os.remove(rawp)
    return name, 'ok %d frames' % (len(raw) // FRAME)


def longest_first(todo):
    """A long track started last would keep one core busy while the others have nothing left to do."""
    size = lambda n: os.path.getsize(os.path.join(SRC, n + '_l.vag')) if os.path.exists(os.path.join(SRC, n + '_l.vag')) else 0
    return sorted(todo, key=size, reverse=True)


def convert_all(todo, n=None):
    """yields convert()'s results; the first one that fails ends all"""
    for f in glob.glob(glob.escape(OUT) + '/*.*.wav') + glob.glob(glob.escape(OUT) + '/*.*.raw'):      # left by a killed run
        try: os.remove(f)
        except OSError: pass                           # Windows: its encoder is still at it
    with ThreadPool(n or os.cpu_count()) as p:         # the work is done by the programs it starts
        try: yield from p.imap_unordered(convert, longest_first(todo))
        except BaseException: stop(); raise


def names():
    return sorted({os.path.basename(p)[:-6] for p in glob.glob(SRC + '/*_l.vag')})


if __name__ == '__main__':
    if '--music' in sys.argv:
        sys.argv.remove('--music'); SRC = MUSIC_SRC; OUT = MUSIC_OUT
        os.environ['CUTAUDIO_MUSIC'] = '1'   # riff()
    os.makedirs(OUT, exist_ok=True)
    if '--rewrap' in sys.argv:   # headers only (music loop chunk), no re-encode
        for f in sorted(glob.glob(OUT + '/*.at3')): rewrap(f, OUT == MUSIC_OUT)
        print('rewrapped', OUT); sys.exit()
    todo = sys.argv[1:] or names()
    for n, s in convert_all(todo): print(n, s)

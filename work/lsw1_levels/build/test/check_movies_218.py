"""Issue #218: LSW1's intro movie among LSW2's (src/lsw1_movies.c, LSW1-PSP/tools/pmf.py).

  check_movies_218.py list    the Trailers list: five movies by name, each entry plays its own, a button skips it, New Game / Load Game / .. is back (as in LSW2)
  check_movies_218.py title   left alone, the title screen shows LSW1's or LSW2's intro: both come up, a button skips them
  check_movies_218.py menu    the same from the list New Game / Load Game / ..
  check_movies_218.py full    LSW1's intro to its end: how long it takes, and its sound, recorded, against the disc's at five places
env SHOTDIR: pictures; MOVIE_PSS (full): LSW1's movies/ntsc/demointro.pss, of the European disc movies/pal/demointro.pss"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import clean_save, lt, emuclock as time
from fast import Fast
mode = (sys.argv[1:] or ['list'])[0]; D = os.environ.get('SHOTDIR'); R = {}
if mode == 'full': import tempfile; WAV = os.path.join(D or tempfile.mkdtemp(), 'movie.wav'); PSS = os.environ['MOVIE_PSS']; os.environ['PPSSPP_ARGS'] = (os.environ.get('PPSSPP_ARGS', '') + ' --dump-audio=' + WAV).strip()
DEPTH, STACK = 0x25b988, 0x34aac0                       # menu depth, menu stack (0xe4 a level, +0x14 s16 record)
f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(HERE, os.environ.get('PTEST_INI', 'ptest.ini'))); U = f.read_u32; t0 = time.wall.time(); was = None
while time.wall.time() - t0 < 40:                       # the loader sits at pc 0x8000000 for a while
    st = f.call('cpu.status')
    if was is not None and st['ticks'] != was and st.get('pc') != 0x8000000: break
    was = st['ticks']; time.wall.sleep(0.1)
f._last_tick = None; time.bind(f)
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ.get('LT_SYMBOLS') or lt.fast.SYMBOLS) if len(l.split()) == 2}
TEXT, LAST = 0x36ef68, S['lsw1_movie_last']
def shot(n):
    if D: __import__('wincap').grab(os.path.join(D, 'm_%s.png' % n))          # a movie's picture is written in strips of 32 lines: a shot can hold two pictures
def menu(): a = STACK + U(DEPTH) * 0xe4; return a, struct.unpack('<h', f.read(a + 0x14, 2))[0]
def forget(): f.write_u32(LAST, 0xffffffff)
def last(): return struct.unpack('<i', f.read(LAST, 4))[0]
def began(want=None, tries=60):
    for _ in range(tries):
        if last() != -1: return last()
        f.wait_frames(5)
    return None
def skip(back):
    """a button ends the movie: the menu of before is back and takes buttons"""
    f.wait_frames(60); f.press('cross', 8)
    for _ in range(40):
        f.wait_frames(10)
        if back(): return True
    return False
try:
    f.wait_frames(1000, timeout=90)
    if mode in ('title', 'menu'):
        if mode == 'menu': f.press('cross'); f.wait_frames(240)
        top = menu()[1]; seen = []
        for k in range(14):
            forget(); f.write(menu()[0], struct.pack('<f', 29.5))           # seconds without a button; the movie comes at 30
            n = began(); seen.append(n)
            if k < 2: f.wait_frames(150); shot('%s%d' % (mode, k))
            if n is None or not skip(lambda: menu()[1] == top): R['back after a skip'] = False; break
            f.wait_frames(20 + 7 * k)
            if k > 5 and {0, 22} <= set(seen): break
        print('shown', seen); R['both, nothing else'] = set(seen) == {0, 22}; R.setdefault('back after a skip', True)
    else:
        f.press('cross'); f.wait_frames(240)
        first = menu()[1]
        for _ in range(3): f.press('down'); f.wait_frames(15)
        shot('titles'); f.press('cross'); f.wait_frames(60); m, top = menu(); R['trailers list'] = top != first; shot('list')
        L = struct.unpack('<12h', f.read(S['lsw1_trailers'], 24)); names = [f.read(U(TEXT + 4 * t), 40).split(b'\0')[0].decode('latin1').strip('"') for t in L[1:10:2]]
        print('list', names, 'count', U(0x25df9c)); R['five, by name'] = U(0x25df9c) == 5 and names == sorted(names, key=str.lower) and names[1:3] == ['LEGO Star Wars', 'LEGO Star Wars II']
        if mode == 'list':
            for i in range(5):
                for _ in range(8 if i else 0):                                     # it takes no buttons while it fades in; the skip's own press may have opened the list
                    if menu()[1] == top: break
                    f.press('cross'); f.wait_frames(45)
                f.wait_frames(30); R['list opens again'] = R.get('list opens again', True) and menu()[1] == top
                if i: f.press('down'); f.wait_frames(15)                          # the list remembers its row
                forget(); f.press('cross'); n = began(); f.wait_frames(420); shot('row%d' % i); ok = n == L[2 * i] and skip(lambda: menu()[1] == first); print(i, names[i], 'movie', n, 'back', ok, 'menu', menu()[1], flush=True)
                R[names[i]] = ok; f.wait_frames(90)
        else:
            f.press('down'); f.wait_frames(20); forget(); f.press('cross'); n = began(); t = time.time(); R['LSW1'] = n == 22
            sys.path.append(os.path.join(lt.ROOT, 'LSW1-PSP', 'tools')); import pmf; rate, x = pmf.sound(open(PSS, 'rb').read()); long = len(x) / rate      # 42.7 s, in Europe 63.1
            while time.time() - t < 80 and menu()[1] == top: f.wait_frames(5)
            sec = (time.time() - t) * 1.5;                 # the test's clock counts 333 MHz, a movie runs at 222
            f.wait_frames(40)
            shot('after'); print('seconds', round(sec, 1), 'the movie', round(long, 1)); R['plays to its end, then the title list'] = long - 1 < sec < long + 6 and menu()[1] == first
except BaseException as e: print('EXC', repr(e)[:300]); R['exc'] = False
finally: __import__('killmine').killmine()
if mode == 'full' and R.get('LSW1'):
    import wave, numpy as np; sys.path.append(os.path.join(lt.ROOT, 'LSW1-PSP', 'tools')); import pmf
    src = pmf.to_44100(pmf.sound(open(PSS, 'rb').read())[1])[:, 0].astype('f8'); w = wave.open(WAV)
    m = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2)[:, 0].astype('f8'); at = []
    for s in [3 + int((long - 5.7) * k / 4) for k in range(5)]:                              # where in the recording two seconds of the disc's sound are, and how alike
        q = src[s * 44100:(s + 2) * 44100]; N = 1 << (len(m) + len(q)).bit_length(); c = np.fft.irfft(np.fft.rfft(m, N) * np.conj(np.fft.rfft(q, N)), N)[:len(m) - len(q)]
        e = np.cumsum(np.r_[0, m * m]); z = c / np.sqrt(np.maximum(e[len(q):] - e[:-len(q)], 1))[:len(c)] / np.sqrt((q * q).sum()); k = int(z.argmax()); at.append((round(k / 44100 - s, 3), round(float(z[k]), 3)))
    w.close(); print('sound: (starts at, likeness)', at)
    if not D: os.remove(WAV); os.rmdir(os.path.dirname(WAV))
    R['the sound is the disc\'s, no drift'] = max(a for a, _ in at) - min(a for a, _ in at) < .02 and min(b for _, b in at) > .9
print('RESULT', 'PASS' if R and all(R.values()) else 'FAIL', R)

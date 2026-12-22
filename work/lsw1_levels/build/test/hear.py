"""Hear the game: record what the headless emulator really outputs and recognise the sounds in it.

PPSSPP's --dump-audio writes the mixed output (what the speakers would get, 44100 Hz stereo) to a WAV file. Every sound start
(0x9c398, once it is known to be in range) is logged with the game's own audio clock (0x25b130: one tick per 256 output samples), so each sound's place in
the recording is known. There the known recordings (the .vag files, resampled over the random pitch range) are compared with
the output by normalised correlation. When to listen comes from the game's log, the answer from the output:
which recording it is, how sure (0..1), how loud (dBFS), and how far it stands above everything else playing at that moment.

    ear = hear.launch(wav)                   # starts the emulator; ear.f is the harness object
    ear.mute_streams()                       # optional, right after launch: music and cutscene streams silent, effects as they are
    ear.start(); ... play ...; ev = ear.stop()
    for h in ear.identify(ev, 'fs_jwalks', takes): print(h)

  LSW_DAT=<out>/PSP_GAME/USRDIR/pspdat.dat LT_GAME=<out>.iso [LT_SYMBOLS=...] \
      tools/venv-mac/bin/python work/lsw1_levels/build/test/hear.py WAV [--music] [title] [diner] [199] [exit] [176] ...
prints every sound recognised at each place (quiet ones under louder ones are not: solo() them to measure), and with --music the track playing. Routes: see go().
"""
import collections, concurrent.futures, os, re, struct, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
import gen_sfxset as T
lt = C.lt
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
from ttdat import TTDat
RATE, TICK = 44100, 256
DELAY = 778                                        # samples from the emulator's clock to the output (its buffers): 772..790 measured
B = 0x08804000; G = lambda x: x + B
TAB, CLOCK = 0x31b2c0, 0x25b130
FILTER = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))       # Sony ADPCM
SYM = os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(SYM) if len(l.split()) == 2}
lt.fast.SYMBOLS = SYM
Heard = collections.namedtuple('Heard', 'at take sure level above pitch left right scores place shared')
db = lambda v: round(20 * float(np.log10(max(v, 1e-3) / 32768)), 1)


def vag(data):
    """samples of a .vag file"""
    b = data[0x30:]; a = c = 0.0; out = []
    for i in range(0, len(b) - 15, 16):
        if b[i + 1] == 7: break
        sh, (p, q) = 4096 / 2 ** (b[i] & 15), FILTER[min(b[i] >> 4, 4)]
        for x in b[i + 2:i + 16]:
            for n in (x & 15, x >> 4):
                v = (n - 16 if n > 7 else n) * sh + (a * p + c * q) / 64; c = a; a = max(-32768.0, min(32767.0, v)); out.append(a)
    return np.array(out, dtype=np.float32)


def disc_take(game, sample):
    """(samples, pitch in Hz) of a sample as the game's own disc has it; game = 'lsw1' or 'lsw2psp'"""
    root = os.path.join(C.ROOT, 'LSW1-PSP', 'work', game)
    for l in T.lines(os.path.join(root, 'audio', 'audio.cfg')):
        m = T.RX.match(l)
        if m and m.group(1).lower() == sample.lower():
            f = os.path.join(root, m.group(2).replace('\\', '/').lower() + '.vag')
            return vag(open(f, 'rb').read()), pitch(m.group(3))
    raise KeyError(sample)


def pitch(rest):
    m = re.search(r'(?i)(?<![\w.])pitch\s+([\d.]+)', rest)
    return float(m.group(1)) if m else 22050.0


def loudest(x, win=RATE // 20):
    """RMS of the loudest 50 ms"""
    e = np.concatenate([[0], np.cumsum(x.astype(np.float64) ** 2)]); n = min(win, len(x))
    return float(np.sqrt((e[n:] - e[:-n]).max() / n)) if n else 0.0


def stretch(x, hz):
    r = hz / RATE
    return np.interp(np.arange(int((len(x) - 1) / r)) * r, np.arange(len(x)), x).astype(np.float32)


def find(seg, x, hz, spread=0.27, last=None):
    """where in seg (mono) the recording x starts: (correlation, start, pitch factor). Compared without the low end (first
    difference), which is mostly music and rumble. last: latest start allowed"""
    d = np.diff(seg); e = np.concatenate([[0], np.cumsum(d.astype(np.float64) ** 2)])
    size = 1 << int(np.ceil(np.log2(len(seg) + len(x) * RATE / hz / (1 - spread) + 1))); F = np.fft.rfft(d, size)

    def at(k):
        t = np.diff(stretch(x, hz * (1 + k))); n = len(t); m = len(d) - n
        if m < 1: return (0.0, 0, k)
        c = np.fft.irfft(F * np.conj(np.fft.rfft(t, size)), size)[:m]
        p = e[n:n + m] - e[:m]
        q = np.where(p > 4 * n, c / np.sqrt(np.maximum(p, 1) * float(t @ t)), 0); q = q if last is None else q[:last + 1]
        i = int(np.argmax(q))                                              # near silence is no match
        return (float(q[i]), i, k)
    best = max(at(k) for k in np.arange(-spread, spread, 0.002))
    return max([best] + [at(best[2] + j) for j in np.arange(-0.002, 0.002, 0.00025)])


class Ear:
    def __init__(self, f, wav):
        self.f, self.wav, self.log, self.off = f, wav, [], None
        self.asked, self.faint = [], []      # every sound asked for in range, played or not (no voice, not loaded)
        self.dat = TTDat(os.environ['LSW_DAT']); self.low = {n.lower(): n for n in self.dat.names.values()}
        self.cfg = {m.group(1).lower(): m for l in self.dat.read('audio/audio.cfg').decode('latin-1').replace('\r', '').split('\n')
                    for m in [T.RX.match(l)] if m}
        self.takes = {}

    def mute_streams(self):
        """volume 0 for the stream player's three outputs (0x5115c, 0x512ec; `or a1,fp,zero` / `or a2,s7,zero`)"""
        for a in (0x51158, 0x512e8, 0x51314): self.f.write_u32(G(a), 0x00002825)
        for a in (0x51160, 0x512f0, 0x5131c): self.f.write_u32(G(a), 0x00003025)

    def take(self, name):
        """the recording the build's sound list has for a name"""
        name = name.lower()
        if name not in self.takes:
            m = self.cfg[name]
            self.takes[name] = vag(self.dat.read(self.low[m.group(2).replace('\\', '/').lower() + '.vag'])), pitch(m.group(3))
        return self.takes[name]

    def listen(self):
        """log every sound asked for and every voice started from here on (needs the sound table: after the first area has loaded)"""
        f = self.f; raw = f.read(G(TAB), 1000 * 64); self.name = {}
        for i in range(1000):
            p = struct.unpack_from('<I', raw, i * 64)[0]
            if G(0) < p < 0x0a000000: self.name[i] = f.read(p, 32).split(b'\0')[0].decode('latin-1').lower()
        self.half = {i: sum(struct.unpack_from('<2f', raw, i * 64 + 0x24)) / 2 for i in self.name}
        note = f._note

        def hear(m):
            x = m.get('message', '') if m.get('event') == 'log' else ''
            if 'HEAR ' in x:
                w = x.split('HEAR ')[1].split(); i = (int(w[0], 16) - G(TAB)) // 64; self.asked.append(self.name.get(i, '?'))
                # its distance from the camera, against the middle of its fade from near to far: beyond, under half its volume
                self.faint.append(int(w[1], 16) != 0 and self.half.get(i, 0) > 0 and float(w[2]) > self.half[i] ** 2)
            elif 'VOICE ' in x and self.asked: self.log.append((self.asked[-1], int(x.split('VOICE ')[1].split()[0], 16), len(self.asked)))
            note(m)
        f._note = hear
        f.call('log.channel.set', channel='JIT', enabled=True, level='notice')
        f.call('cpu.breakpoint.add', address=G(0x9c5b4), enabled=False, log=True, logFormat='HEAR {s2:x} {s0:x} {f15:f}')
        f.call('cpu.breakpoint.add', address=G(0x505b0), enabled=False, log=True, logFormat='VOICE {[0x%x]:x}' % G(CLOCK))   # it got a voice

    def solo(self, sounds):
        """volume 0 for every other sample from now on (sounds=None: all as they were)"""
        f = self.f; raw = f.read(G(TAB), 1000 * 64)
        if getattr(self, 'volume', None) is None: self.volume = {i: struct.unpack_from('<H', raw, i * 64 + 0x12)[0] for i in self.name}
        for i, n in self.name.items():
            v = self.volume[i] if sounds is None or n in sounds else 0
            if struct.unpack_from('<H', raw, i * 64 + 0x12)[0] != v: f.write(G(TAB) + i * 64 + 0x12, struct.pack('<H', v))
        if sounds is None: self.volume = None        # the next area may have other volumes

    def blank(self, name):
        """a sample's loaded data made silent: it still gets its voice, but nothing is heard (block flags kept: it ends as before)"""
        f = self.f; i = next(k for k, v in self.name.items() if v == name.lower())
        n = f.read_u32(G(TAB) + i * 64 + 4) & 0x7fff; b = struct.unpack('<h', f.read(f.read_u32(G(0x25d3a4)) + 2 * n, 2))[0]
        at = f.read_u32(f.read_u32(G(0x25b120)) + b * 16 + 4)
        size = len(self.dat.read(self.low[self.cfg[name.lower()].group(2).replace('\\', '/').lower() + '.vag'])) - 0x30
        d = bytearray(f.read(at, size))
        for k in range(0, len(d) - 15, 16): d[k] = 0; d[k + 2:k + 16] = bytes(14)
        f.write(at, bytes(d))

    def start(self): del self.log[:], self.asked[:], self.faint[:]

    def stop(self, faint=True):
        """the sounds played since start(): [(name, clock)]; waits until they are in the file. self.asked then holds those asked
        for in the same time (cut at the same request, or a step during the wait would count as asked for but not played). faint=False: without those so far off that they
        play at under half their volume"""
        n = len(self.asked); self.f.wait_frames(150); keep = [faint or not x for x in self.faint[:n]]
        self.asked[:] = [a for a, k in zip(self.asked[:n], keep) if k]
        return [e[:2] for e in self.log if e[2] <= n and keep[e[2] - 1]]

    def audio(self, a, b):
        """output samples a..b, stereo"""
        a = max(0, a); n = max(0, b - a)
        d = np.fromfile(self.wav, dtype='<i2', count=2 * n, offset=44 + 4 * a)
        return d[:len(d) // 2 * 2].reshape(-1, 2).astype(np.float32)

    def calibrate(self, ev=()):
        """samples between the game's audio clock and the recording. The recording runs on emulated time (44100 samples a second
        from the start), which the emulator tells: no guessing. (Matching sounds alone can be a whole step off: a walk is
        periodic.) Then, if ev has sounds that are recognised beyond doubt, the output buffers' delay from those."""
        f = self.f; o = []
        for _ in range(5):
            a = self.clock(); us = f.call('cpu.status')['us']; b = self.clock(); o.append(us * RATE // 1000000 - (a + b) * TICK // 2)
        self.off = base = int(np.median(o)); seen = []
        for n, t in ev:
            if n not in self.cfg or re.search(r'(?i)\bloop\b', self.cfg[n].group(3)) or len(seen) >= 12: continue
            x, hz = self.take(n)
            if not 0.1 < len(x) / hz < 1.5: continue
            at = t * TICK + base - 3000; q, i, k = find(self.audio(at, at + 6000 + int(len(x) * RATE / hz / 0.72)).mean(1), x, hz)
            if q > 0.7: seen.append(at + i - t * TICK)
        seen = [v for v in seen if abs(v - base - DELAY) < 100]                # others are a different occurrence
        self.off = int(np.median(seen)) if seen else base + DELAY
        self.spread = (base, seen); return self.off

    def identify(self, ev, takes, sounds=None, slack=300):
        """for each logged start (of `sounds`), which of takes {label: (samples, Hz)} is in the output there, one answer a start.
        scores: how well each take fits (LSW2's take of a step is nearly LSW1's first one, only louder: 0.95 to 0.99 alike, so the
        lead over the runner-up counts, not the score alone). shared: another start was answered with the same place"""
        if self.off is None: self.calibrate(ev)

        def one(e):
            at = e[1] * TICK + self.off - slack; best = None; scores = {}
            for lab, (x, hz) in takes.items():
                n = int(len(x) * RATE / hz / 0.72); s = self.audio(at, at + 2 * slack + n)
                if len(s) < n: continue
                q, i, k = find(s.mean(1), x, hz, last=2 * slack); scores[lab] = round(q, 3)
                if best is None or q > best[0]: best = (q, i, k, lab, s, stretch(x, hz * (1 + k)))
            if best is None: return Heard(e[1], None, 0.0, -150.0, -150.0, 1.0, 0.0, 0.0, scores, at, False)     # past the end
            q, i, k, lab, s, t = best; place = at + i; s = s[i:i + len(t)]; t = t[:len(s)]
            g = (s * t[:, None]).sum(0) / float(t @ t); fit = t[:, None] * g; both = np.sqrt((g ** 2).mean())
            rest = np.sqrt(((s - fit) ** 2).mean()); own = np.sqrt((fit ** 2).mean())
            return Heard(e[1], lab, round(q, 2), db(loudest(t) * both), round(20 * float(np.log10((own + .1) / (rest + .1))), 1), round(float(1 + k), 3),
                         round(float(g[0]), 3), round(float(g[1]), 3), scores, place, False)
        with concurrent.futures.ThreadPoolExecutor(4) as ex:
            out = list(ex.map(one, [e for e in ev if sounds is None or e[0] in sounds]))
        # one occurrence in the output is not two sounds: starts so close that they found the same place are marked
        for a in range(len(out)):
            if any(b != a and abs(out[b].place - out[a].place) < 64 for b in range(len(out))): out[a] = out[a]._replace(shared=True)
        return out

    def loudness(self, a, b):
        """(RMS dBFS, peak dBFS, clipped samples) between two clock values"""
        s = self.audio(a * TICK + (self.off or 0), b * TICK + (self.off or 0))
        return (db(float(np.sqrt((s ** 2).mean()))), db(float(np.abs(s).max())), int((np.abs(s) >= 32767).sum())) if len(s) else None

    def music(self, tracks=None, seconds=4.0, at=None):
        """which stream is in the output now (or from clock value `at`): the best three of (sure, file, second of the track).
        tracks: file names without .at3 (default: all in the build's audio\\_music and _cutscenes folders). Silence the effects
        first (solo(())) for a clean answer. Needs ffmpeg."""
        game = os.path.join(os.path.dirname(os.environ['LSW_DAT']), 'audio'); have = {}
        for d in ('_music', '_cutscenes'):
            for n in sorted(os.listdir(os.path.join(game, d))) if os.path.isdir(os.path.join(game, d)) else []:
                if n.lower().endswith('.at3'): have[n[:-4].lower()] = os.path.join(game, d, n)
        if at is None: at = self.clock(); self.f.wait_frames(int(seconds * 60) + 60)
        a = at * TICK + self.off; s = self.audio(a, a + int(seconds * RATE)).mean(1)[::4].copy()       # 11 kHz is plenty
        if not len(s) or np.abs(s).max() < 8: return []
        s -= s.mean(); out = []

        def one(n):
            raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', have[n], '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'], capture_output=True).stdout
            t = np.frombuffer(raw, dtype='<i2').astype(np.float32)
            if len(t) < 4 * len(s): return (0.0, n, 0.0)
            best = (0.0, n, 0.0); e = float(s @ s)
            for ph in range(4):                                  # the four ways to take every fourth sample
                u = t[ph::4]; size = 1 << int(np.ceil(np.log2(len(u) + len(s))))
                c = np.fft.irfft(np.fft.rfft(u, size) * np.conj(np.fft.rfft(s, size)), size)[:len(u) - len(s) + 1]
                p = np.concatenate([[0], np.cumsum(u.astype(np.float64) ** 2)]); p = p[len(s):] - p[:-len(s)]
                q = np.abs(c) / np.sqrt(np.maximum(p[:len(c)], 1e4) * e); i = int(np.argmax(q))
                if q[i] > best[0]: best = (round(float(q[i]), 2), n, round((i * 4 + ph) / RATE, 2))
            return best
        with concurrent.futures.ThreadPoolExecutor(4) as ex:
            return sorted(ex.map(one, [n.lower() for n in (tracks or have) if n.lower() in have]), reverse=True)[:3]

    def clock(self): return self.f.read_u32(G(CLOCK))


def launch(wav, music=True):
    if ' ' in wav or not wav.endswith('.wav'): raise ValueError('the recording: a .wav path without spaces (PPSSPP_ARGS is split at them)')
    TTDat(os.environ['LSW_DAT'])                    # fails here, not with the emulator running
    if os.path.exists(wav): os.remove(wav)
    keep = os.environ.get('PPSSPP_ARGS', ''); os.environ['PPSSPP_ARGS'] = (keep + ' --dump-audio=' + wav).strip()
    try: lt.stage_launch()
    finally: os.environ['PPSSPP_ARGS'] = keep
    f = None
    try:
        f = lt.attach(); lt.time.bind(f); ear = Ear(f, wav)
        if not music: ear.mute_streams()
        return ear
    except BaseException:
        if f: f.kill()
        else: __import__('killmine').killmine()
        raise


def new_game(f, lsw1=False):
    """the title's menu, New Game; the game select screen: LSW1 starts in the Diner, LSW2 in the Cantina"""
    f.wait_frames(1000, timeout=90)
    f.press('cross'); f.wait_frames(240); f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(60)
    for k in range(400):
        if f.player() > 0x08800000: break
        if f.read_u32(G(S['lsw1_gs_state'])) == 1 and f.read_u32(G(S['lsw1_gs_sel'])) != (0 if lsw1 else 1): f.press('left' if lsw1 else 'right', wait=False)
        elif k % 3 == 0: f.press('cross', wait=False)
        f.wait_frames(12)
    f.wait_frames(150)


def go(f, where):
    """title: already there (new_game lsw1); diner: the Cantina's pause menu; exit: from an LSW1 area back to the Diner; a number:
    that area"""
    U = f.read_u32; area = lt.DINER

    def menu():
        for _ in range(6):                             # the menu may miss a press: its index is -1 until it is open
            f.press('start'); f.wait_frames(50); idx = U(G(S['lsw1_pd_index']))
            if idx < 20: break
        else: return
        for _ in range(idx): f.press('down'); f.wait_frames(15)
        f.press('cross')
    if where == 'diner': menu()
    elif where == 'exit': f.write_u32(lt.NEXT_LEVEL, 176)      # as every exit does; lsw1_commit_hook makes it 59
    elif where != 'title': area = int(where)
    for k in range(150):
        if where.isdigit() and lt.area(f) != area:
            if area >= 197: f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if area in l['areas']))
            if k % 25 == 0: f.write_u32(lt.NEXT_LEVEL, area)
        f.wait_frames(40)
        if where == 'diner' and k % 20 == 19 and lt.area(f) != area and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: menu()     # a press was missed
        if lt.area(f) == area and f.player() > 0x08800000 and U(lt.NEXT_LEVEL) == 0xffffffff: break
        if k % 3 == 2 and lt.area(f) == area: f.press('start', wait=False)
    else: return False
    f.wait_frames(300)
    for _ in range(4):                                 # a start press meant for a scene may have opened the pause menu
        if not f.menu_depth(): break
        f.press('start'); f.wait_frames(60)
    f.wait_frames(60)
    f.home = struct.unpack('<3f', f.read(f.player() + 0x6c, 12)), lt.area(f); return True


def home(f):
    """back to where player 1 came in, in the hub only: a walk straight on from there ends at a door, and beyond it"""
    if lt.area(f) == lt.DINER == f.home[1]: f.teleport(*f.home[0], hold=0.05)


def names(f):
    """{character number: file name in the build}"""
    t = f.read_u32(G(0x25bec8)); tab = f.read_u32(t + 0x20)
    return {i: C.cstr(f, f.read_u32(tab + i * 0x48 + 0xc), 40).lower() for i in range(f.read_u32(t))}


def people(f):
    """[(character, file name)] of everybody in the area"""
    nm = names(f); b, n = f.read_u32(G(0x25c558)), f.read_u32(G(0x25de9c)); c = [b + i * 0xf68 for i in range(min(n, 64))]
    return [(x, nm.get(struct.unpack('<h', f.read(x + 0xf22, 2))[0])) for x in c if f.read_u32(x + 0x20c) & 1]


def become(f, who, tries=50):
    """player 1 controls one of `who` (file names) in this area; waits until the character answers the stick (cutscenes are
    skipped). Returns the character or 0"""
    P = G(0x2498dc); U = f.read_u32; at = lambda c: struct.unpack('<3f', f.read(c + 0x6c, 12))
    for k in range(tries):
        c = next((c for c, n in people(f) if n in who), 0) if f.player() > 0x08800000 else 0
        if c:
            old = U(P)
            if old != c:
                f.write_u32(old + 0x20c, U(old + 0x20c) & ~0x80); f.write_u32(c + 0x20c, U(c + 0x20c) | 0x80)
                f.write_u32(c + 0xbb0, U(old + 0xbb0)); f.write_u32(P, c); f.wait_frames(20)
            a = at(c); f.stick(*((1, 0) if k % 2 else (0, 1))); f.wait_frames(25); f.stick(0, 0); f.wait_frames(10); b = at(c)
            if 0.02 < abs(a[0] - b[0]) + abs(a[2] - b[2]) < 3: f.wait_frames(40); return c
        if not c or k % 4 == 3: f.press('start', wait=False)
        f.wait_frames(30)
    return 0


def buy(f, who):
    """LSW1 characters (file names l1...) bought: they come to the Diner as guests (before going there)"""
    for i, n in names(f).items():
        if n in who and i >= 242: a = S['lsw1_save_bought'] + ((i - 242) >> 3); f.write(a, bytes([f.read(a, 1)[0] | 1 << ((i - 242) & 7)]))


def tag(f, who):
    """player 1 takes over a guest of the hub by the game's own swap (triangle). Guests walk about, so for that press the search for
    the one in front (0x17dee0) answers with him wherever he is. Returns the character or 0"""
    look = G(0x17dee0); was = f.read(look, 12)
    for k in range(20):
        c = next((c for c, n in people(f) if n == who), 0)
        for b in range(10):                            # the same press may have opened the shop
            if not f.menu_depth(): break
            f.press(('circle', 'cross')[b % 2], frames=6); f.wait_frames(45)
        if c and f.player() == c: home(f); f.wait_frames(60); return c
        if not c: f.wait_frames(240); continue         # gone out of the door: another comes in
        f.write(look, struct.pack('<3I', 0x3c020000 | c >> 16, 0x03e00008, 0x34420000 | c & 0xffff))      # lui v0 ; jr ra ; ori v0
        f.press('triangle'); f.wait_frames(20); f.write(look, was); f.wait_frames(40)
    print('   not taken over: area %d, player %x, guest %x, menus %d' % (lt.area(f), f.player(), c, f.menu_depth())); return 0


def walk(f, frames=700, jump=True):
    """straight legs of 50 frames, each way in turn, with jumps"""
    for k in range(frames // 100):
        if k % 2 == 0: home(f)
        f.stick(*((1, 0), (0, 1), (-1, 0), (0, -1))[k % 4]); f.wait_frames(50)
        if jump: f.press('cross', frames=4, wait=False)
        f.wait_frames(50)
    f.stick(0, 0); f.wait_frames(20)


def circle(f, turns=3, frames=240):
    """walk in circles: keeps moving where walking straight ends at a wall"""
    for k in range(turns * 16):
        if k % 16 == 0: home(f)
        a = k * 2 * np.pi / 16; f.stick(float(np.cos(a)), float(np.sin(a))); f.wait_frames(frames // 16)
    f.stick(0, 0); f.wait_frames(20)


def main():
    a = sys.argv[1:]; music = '--music' in a; a = [x for x in a if x != '--music']; places = a[1:] or ['title']
    ear = launch(a[0], music); f = ear.f
    try:
        new_game(f, places[0] == 'title'); ear.listen()
        for w in places:
            if not go(f, w): print(w, 'not reached'); continue
            f.wait_frames(60); t0 = ear.clock(); ear.start(); walk(f); t1 = ear.clock(); ev = ear.stop(); print('== %s: %d sounds started' % (w, len(ev)), flush=True)
            for n in sorted({e[0] for e in ev}):
                if n not in ear.cfg or len(ear.take(n)[0]) / ear.take(n)[1] > 3: continue
                h = ear.identify(ev, {n: ear.take(n)}, (n,))
                ok = [x for x in h if x.sure >= 0.5]
                print('  %-22s started %3d, recognised %3d, level %s' % (n, len(h), len(ok), '%.0f..%.0f dB' % (min(x.level for x in ok), max(x.level for x in ok)) if ok else '-'), flush=True)
            if music: ear.calibrate(ev); ear.solo(()); print('  music:', ear.music()); ear.solo(None)
            print('  loudness (RMS, peak dBFS, clipped):', ear.loudness(t0, t1))
    finally: f.kill()


if __name__ == '__main__': main()

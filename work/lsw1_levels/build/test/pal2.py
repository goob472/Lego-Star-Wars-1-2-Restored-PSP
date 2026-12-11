"""Palpatine's Force rule with the real Palpatine: he is in the story party of Cruiser_E (274). There the area is given the Temple's
number for a moment and two of its Force objects get a name, one 'dark_pullout', one not: only the first may react."""
import sys; sys.argv = ['x']
exec(open('newrules.py').read().split("for a in sys.argv[1:]")[0])
import itertools
for a in (274, 275, 270, 273):
    if not warp(a): continue
    b0, n0 = U(0x25c558), struct.unpack('<i', f.read(0x25de9c, 4))[0]
    print(a, 'Force objects', U(0x25e238), 'party', [(S16(b0 + CS * i + 0xf22), S8(b0 + CS * i + 0x290), hex(U(b0 + CS * i + 0x20c))) for i in range(min(n0, 8))], flush=True)
    pal = [b0 + CS * i for i in range(n0) if S16(b0 + CS * i + 0xf22) == 68]
    if pal and U(0x25e238): break
c = pal[0]; n = U(0x25e238)
for k in range(8):                                                       # tag him
    p = P(0)
    if p == c or U(c + 0x20c) & 0x80: break
    for j in (0, 4, 8): WF(c + 0x6c + j, F(p + 0x6c + j) + (0.35 if j == 0 else 0)); WF(c + 0x90 + j, F(p + 0x90 + j) + (0.35 if j == 0 else 0))
    time.sleep(.3); f.press('triangle', 6); time.sleep(1)
print('played by', S8(c + 0x290), hex(U(c + 0x20c)), 'P0', S16(P(0) + 0xf22))
th = [U(0x3a3068 + 4 * i) for i in range(n)]
print([(f.read(U(t + 8), 20).split(b'\0')[0], hex(S16(t + 0x20) & 0xffff), round(F(t + 0x68) ** .5, 1)) for t in th])
f.write(SYM['win'], b'dark_pullout\0\0\0\0'); fake = SYM['win'] + 0x08804000
ar = U(0x25c4a0)
def attempt(t, named):
    old = U(t + 8); fl = S16(t + 0x20); spot = [F(t + 0x6c + 4 * k) for k in range(3)]; log = []
    if named: W(t + 8, fake)
    df = U(t + 0x40); w0 = U(df + 0xc); W(df + 0xc, w0 | 8)                   # an object for the dark side, as the four handles are
    import math; y = (S16(c + 0x6a) & 0xffff) / 65536 * 2 * math.pi; off = {0: -.8 * math.sin(y), 2: -.8 * math.cos(y)}
    W(ar + 0x11c, 291); t0 = time.time()
    while time.time() - t0 < 5:
        if time.time() - t0 < 1.2:
            for k in (0, 2): WF(c + 0x6c + 4 * k, spot[k] + off[k]); WF(c + 0x90 + 4 * k, spot[k] + off[k])
            WF(c + 0x70, spot[1] + .05); WF(c + 0x7c, 0)
        else: f.hold('circle', True)
        v = (S8(c + 0xd7d), U(c + 0xbbc) == t, hex(S16(t + 0x20) & 0xffff))
        if not log or log[-1] != v: log.append(v)
        time.sleep(.1)
    f.hold('circle', False); W(ar + 0x11c, a); W(t + 8, old); W(df + 0xc, w0); time.sleep(.6); return log[:7]
for t in th:
    print(f.read(U(t + 8), 14), 'type', hex(U(U(t + 0x40) + 4)), 'flags', hex(U(U(t + 0x40) + 0xc) & 0xffff), end=' ')
    print('plain name ', attempt(t, False)); print('dark_pullout', attempt(t, True), flush=True)
print('DONE'); __import__('killmine').killmine()

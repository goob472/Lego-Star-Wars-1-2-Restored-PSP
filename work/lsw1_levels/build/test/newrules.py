"""New LSW1 rules, read from memory: blur | hearts | looks | windows | pal | floor (argument: the ones to run)"""
import os, sys, time, struct, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]; W = f.write_u32; WF = lambda a, v: f.write_u32(a, struct.unpack('<I', struct.pack('<f', v))[0])
SYM = dict((m[1], int(m[0], 16)) for m in (l.split() for l in open(os.path.join(C.ROOT, 'work/lsw1_levels/build/image_symbols.txt'))) if len(m) == 2 and re.match(r'^[0-9a-f]{8}$', m[0]))
S16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
P = lambda i: U(0x2498dc + 4 * i)
def warp(a, party=None):
    t = time.time()
    while time.time() - t < 60 and not (U(lt.NEXT_LEVEL) == 0xffffffff and abs(F(0x25cf80) + 0.1) < 1e-3): time.sleep(0.4)
    if party:
        s = struct.pack('<6h', *(list(party) + [-1] * 6)[:6])
        for k in range(3): W(0x381a70 + 4 * k, struct.unpack_from('<I', s, 4 * k)[0])
    W(lt.NEXT_LEVEL, a); t = time.time()
    while time.time() - t < 90:
        if lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff: time.sleep(6); return True
        time.sleep(0.4)
    print('area', a, 'not reached, in', lt.area(f)); return False
def fps():
    n, t = U(0x25b104), time.time(); time.sleep(3); return round((U(0x25b104) - n) / (time.time() - t), 1)
CS = 0xf68
def bad():
    b, n = U(0x25c558), struct.unpack('<i', f.read(0x25de9c, 4))[0]; out = []
    for i in range(max(0, min(n, 60))):
        c = b + CS * i
        if U(c + 0x208) & 1 and f.read(c + 0x29b, 1)[0] == 0 and S8(c + 0x290) == -1 and c not in (P(0), P(1)): out.append(c)
    return out
S8 = lambda a: struct.unpack('<b', f.read(a, 1))[0]
def blur():
    for a in (224, 226):
        if not warp(a): continue
        for k in range(12):
            time.sleep(2); print(a, 'alpha %.1f speed %.2f centre %.0f %.0f scale %.2f copy after %d fps %s' % (F(SYM['bl_a']), F(SYM['bl_speed']), F(SYM['bl_cx']), F(SYM['bl_cy']), F(SYM['g_race_scale']),
                  struct.unpack('<i', f.read(0x25ad38, 4))[0], fps() if k % 4 == 3 else ''), flush=True)
            if k in (3, 7, 11): lt.shot(f, 'blur_%d_%d' % (a, k))
def hearts():
    for a in (265, 268):
        if not warp(a): continue
        n0 = U(SYM['l1v_heart_n']) & 0xff; t = time.time(); seen = {}
        print(a, 'party', [(S16(P(i) + 0xf22), lt.pos(f)) for i in range(2) if P(i)], 'chars', [(S16(c + 0xf22), f.read(c + 0xf35, 1)[0]) for c in bad()], flush=True)
        while time.time() - t < 90:
            for i in range(2):
                if P(i): f.write(P(i) + 0xf35, bytes([2]))
            p = P(0); v = [F(p + 0x90 + 4 * k) for k in range(3)]; fw = [F(0x2dbdc0 + 4 * k) for k in range(3)]
            e = bad(); alive = len(e)
            for j, c in enumerate(e[:2] if a == 268 else []):
                f.write(c + 0xf35, bytes([1]))
                for k in range(3): WF(c + 0x6c + 4 * k, v[k] + fw[k] * (6 + 3 * j)); WF(c + 0x90 + 4 * k, v[k] + fw[k] * (6 + 3 * j))
            if a == 265:                                     # a ring of enemies, whatever way the gunship shoots
                for j, c in enumerate(e[:8]):
                    f.write(c + 0xf35, bytes([1])); q = [v[0] + 5 * [1, .7, 0, -.7, -1, -.7, 0, .7][j], v[1], v[2] + 5 * [0, .7, 1, .7, 0, -.7, -1, -.7][j]]
                    for k in range(3): WF(c + 0x6c + 4 * k, q[k]); WF(c + 0x90 + 4 * k, q[k])
            f.press('square', 4) if int(time.time() * 4) % 2 else None
            b = U(0x25b104)
            for i in range(6):
                q = SYM['l1v_heart'] + 20 * i; p = U(q)
                if p and U(p + 0x1b4) == SYM['l1v_heart_move'] + 0x08804000:
                    c = U(q + 4); d = sum((F(p + 0x30 + 4 * k) - F(c + 0x90 + 4 * k)) ** 2 for k in range(3)) ** .5; seen.setdefault((p, i), []).append((round(F(p + 0x100), 2), round(d, 2)))
            time.sleep(0.05)
        print(a, 'alive now', alive, 'hearts made', (U(SYM['l1v_heart_n']) & 0xff) - n0, 'health', [f.read(P(i) + 0xf35, 1)[0] for i in range(2) if P(i)], list(seen.values())[:3], flush=True)
def looks():
    if warp(262):
        base, n = U(0x25d5a0) if 0 else 0, 0
        out = []
        for o in range(0, 0): pass
        tab = U(0x2498d4) if 0 else None
        print('see jedib test')
def pal():
    """Palpatine first in the Temple's story party: his Force must reach the dark handles and nothing else"""
    real = os.environ.get('REAL')
    if real:                                                 # free play, Palpatine himself
        t = time.time()
        while time.time() - t < 60 and not (U(lt.NEXT_LEVEL) == 0xffffffff and abs(F(0x25cf80) + 0.1) < 1e-3): time.sleep(0.4)
        W(C.FREEPLAY, 0); W(lt.NEXT_LEVEL, 291); t = time.time(); n = 0        # story; the level's own list, changed as soon as it is read
        while time.time() - t < 25:
            if U(0x388150) == 69 | 1 << 16 or S16(0x388150) == 69: f.write(0x388150, struct.pack('<h', 68)); n += 1
            time.sleep(0.03)
        print('changed', n, 'list', [S16(0x388150 + 4 * k) for k in range(5)], [S16(0x388150 + 2 * k) for k in range(8)]); t = time.time()
        while time.time() - t < 60 and not (P(0) and S16(P(0) + 0xf22)): time.sleep(1)
        print('area', lt.area(f), hex(U(lt.NEXT_LEVEL)), 'waited %.0f' % (time.time() - t)); time.sleep(6)
    elif not warp(291): return
    if not real: f.write(P(0) + 0xf64, struct.pack('<h', 68))
    who = [(i, S16(P(i) + 0xf22), S16(P(i) + 0xf64)) for i in range(8) if P(i)]; print('party', who)
    b0, n0 = U(0x25c558), struct.unpack('<i', f.read(0x25de9c, 4))[0]
    print('all', [(i, S16(b0 + CS * i + 0xf22), S8(b0 + CS * i + 0x290), hex(U(b0 + CS * i + 0x20c)), hex(U(U(b0 + CS * i + 0x64) + 0x10) if U(b0 + CS * i + 0x64) else 0)) for i in range(min(n0, 20))])
    me = [P(i) for i, t, b in who if b == 68]
    if not me: return
    c = me[0]; n = U(0x25e238); th = {}
    for i in range(n):
        t = U(0x3a3068 + 4 * i); s = U(t + 8); th[t] = f.read(s, 24).split(b'\0')[0].decode('latin1')
    home = lt.pos(f); print('handles', [(th[x], hex(U(U(x + 0x40) + 4)), hex(U(U(x + 0x40) + 0xc) & 0xffff)) for x in th if 'dark' in th[x]]); print('controlled by a player', S8(c + 0x290), 'at', home)
    for want in ('dark_pullout', 'dark_pullout1', 'dark_pullout2', 'dark_pullout3', 'switch_4', 'pull_out_4d'):
        t = [x for x in th if th[x] == want][0]; spot = [F(t + 0x6c + 4 * k) for k in range(3)]; r = F(t + 0x68) ** .5
        t0 = time.time(); fl0 = S16(t + 0x20); log = []
        while time.time() - t0 < 7:
            fw = [spot[0] + min(r, 1.2) * 0.5, spot[1], spot[2] + min(r, 1.2) * 0.5]
            if time.time() - t0 < 1.5:
                for k in (0, 2): WF(c + 0x6c + 4 * k, fw[k]); WF(c + 0x90 + 4 * k, fw[k])
                WF(c + 0x70, fw[1] + .05)
            if time.time() - t0 > 1.5: f.hold('circle', True)
            v = (S8(c + 0xd7d), hex(S16(t + 0x20) & 0xffff), round(F(U(t + 0x40) + 0x14), 2) if 0x08800000 < U(t + 0x40) < 0x0c000000 else None)
            if not log or log[-1] != v: log.append(v)
            time.sleep(0.1)
        f.hold('circle', False); print(want, 'reach %.2f' % r, 'done' if S16(t + 0x20) & 0x100 else 'not moved', log[:4], '..', log[-2:], flush=True); time.sleep(.5)
for a in sys.argv[1:]: globals()[a]()
print('DONE'); __import__('killmine').killmine()

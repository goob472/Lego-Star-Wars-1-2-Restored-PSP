"""Issue #159: the Force piles whose targets changed (some of their parts are no target in LSW1) still build. PASS/FAIL from memory.

For each pile of PILES (LSW1's group numbers) player 1, one with the Force, stands beside a part that is a target, turned to it, and
holds circle, from up to eight sides, four distances and every target (LSW1's reach is 3):
1. the pile has a target and is not built yet; 2. he never aims at a part that is none (static +0xc & 0x800);
3. he uses the Force on it, nobody else does, and the whole pile gets built.
usage: python check_piles_159.py [area ...] [group=N]"""
import os, sys, math, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; res = []; G = lambda x: x + 0x08804000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
PILES = {'kamino_c': (4, 5, 6, 7, 8, 10, 11), 'kamino_e': (1, 2, 3, 4, 5, 6), 'jedi_b': (2, 3, 4, 5, 6), 'l1dooku_b': (0, 2), 'temple_b': (14, 15)}
args = [a for a in sys.argv[1:] if '=' not in a]; only = {int(a[6:]) for a in sys.argv[1:] if a.startswith('group=')}
f = C.start(); U = f.read_u32
H = lambda a: struct.unpack('<H', f.read(a, 2))[0]
FL = lambda a, n: struct.unpack('<%df' % n, f.read(a, 4 * n))
JEDI = lambda c: U(U(U(G(0x25bec8)) + 0x20) + H(c + 0xf22) * 0x48 + 0x14) == G(0x185ce8)      # his update is the Jedi's


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def go(name):
    a = C.AREA[name]['id']; f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if a in l['areas']))
    for k in range(1500):
        if k % 240 == 0 and lt.area(f) != a: f.write_u32(lt.NEXT_LEVEL, a)
        if lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(4)
    for k in range(200):
        if U(U(lt.CUR_AREA) + 0x848): break
        if k % 10 == 0: f.press('start')
        f.wait_frames(5)
    for k in range(60):
        a0 = FL(f.player() + 0x6c, 3); f.stick(1, 0); f.wait_frames(15); f.stick(0, 0); f.wait_frames(15)
        if math.dist(a0, FL(f.player() + 0x6c, 3)) > .05: return True
        if k % 4 == 3: f.press('start'); f.wait_frames(10)
    return False


def parts(g):
    """[(record, name, flags, middle of its box in the world)]"""
    t = U(U(G(0x25c4a0)) + 0x808) + g * 0x350; n = U(t + 0x340); out = []
    for i in range(n if n <= 208 else 0):
        r = U(t + 4 * i); h1, h2 = U(r + 0x10), U(r + 0x14)
        if h2: v = U(h2 + 0xc4); m = FL(h2 + 0x40 if v in (0, 0xffffffff) else v, 16); c = [(a + b) / 2 for a, b in zip(FL(h2 + 0x80, 3), FL(h2 + 0x90, 3))]
        elif h1: inst = U(h1 + 0x40); m = FL(U(inst + 0x48) or inst, 16); c = FL(U(U(U(r + 0xc) + 0x14) + 4 * H(inst + 0x40)) + 0x34, 3)
        else: continue
        out.append((r, C.cstr(f, U(r + 8), 20).lower(), H(U(r + 0x40) + 0xc), [c[0] * m[j] + c[1] * m[4 + j] + c[2] * m[8 + j] + m[12 + j] for j in range(3)]))
    return out


def safe():
    """nobody shoots at him"""
    base = U(G(0x25c558)); p = f.player(); f.write_u32(p + 0xf34, U(p + 0xf34) & 0xffff00ff | 0x400)


try:
    f.write(G(0x1af190), struct.pack('<2I', 0x03e00008, 0x00001021))              # nobody looks for an opponent
    for name in args or PILES:
        ok = go(name); f.wait_frames(60); who = None
        for k in range(17):                                       # Jedi_B starts as R2-D2: tag to one with the Force, standing beside him and turned to him
            me = f.player()
            if JEDI(me): who = me; break
            o = [c for c in (U(G(0x2498dc) + 4 * i) for i in range(8)) if c > 0x08800000 and c != me and JEDI(c)]
            if not o: break
            x, y, z = FL(o[0] + 0x6c, 3); dx, dz = ((.3, 0), (-.3, 0), (0, .3), (0, -.3))[k % 4]; f.teleport(x + dx, y + .02, z + dz, hold=.1); f.wait_frames(30)
            f.write(me + 0x6a, struct.pack('<H', int(math.atan2(-dx, -dz) / math.pi * 32768) & 0xffff)); f.wait_frames(5); f.press('triangle', 6); f.wait_frames(40)
        check('%s: player 1 has the Force' % name, ok and who)
        for g in PILES[name]:
            if only and g not in only: continue
            ps = parts(g + 8); aim = [q for q in ps if q[2] & 9 and not q[2] & 0x800]; no = {q[0]: q[1] for q in ps if q[2] & 0x800}
            built = lambda: all(H(q[0] + 0x20) & 0x101 == 0x101 for q in ps); done = early = built(); seen = set(); his = set(); others = set(); tries = 0; p = f.player(); recs = {q[0] for q in ps}
            mates = [c for c in (U(G(0x2498dc) + 4 * i) for i in range(8)) if c > 0x08800000 and c != p]
            for q in aim:
                for d in (.7, 1.2, 2.0, 2.7):
                    for s in range(8):
                        if done: break
                        an = s * math.pi / 4; dx, dz = d * math.sin(an), d * math.cos(an); tries += 1; safe()
                        f.teleport(q[3][0] + dx, q[3][1] + .2, q[3][2] + dz, hold=.2); f.write(p + 0x6a, struct.pack('<H', int(math.atan2(-dx, -dz) / math.pi * 32768) & 0xffff)); y = None
                        for k in range(40):                  # he has to stand when the button goes down
                            f.wait_frames(5); was, y = y, FL(p + 0x70, 1)[0]
                            if was is not None and abs(was - y) < .003: break
                        f.hold('circle', True)
                        for k in range(120):
                            f.wait_frames(3); t = U(p + 0xc3c); seen.add(t); his |= {U(p + 0xbbc)} & recs; others |= {U(c + 0xbbc) for c in mates} & recs; done = built()
                            if done or k > 15 and t not in {x[0] for x in ps}: break
                        f.hold('circle', False); f.wait_frames(15)
            check('%s pile %d: %d parts, %d targets' % (name, g, len(ps), len(aim)), aim and done and not early and his and not others and not seen & set(no), built=done, used=sorted(q[1] for q in ps if q[0] in his), by_others=len(others), tries=tries, no_target=sorted(no.values())[:4], aimed_at_those=[no[x] for x in seen & set(no)], **({} if done else dict(state=[hex(H(x[0] + 0x20)) for x in ps][:8], target=[(q[1], [round(v, 2) for v in q[3]]) for q in aim][:3], seen=len(seen), him=[round(v, 2) for v in FL(p + 0x6c, 3)])))
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if res and all(res) else 1)

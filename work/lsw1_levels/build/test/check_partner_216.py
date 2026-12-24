"""Issue #216: does the computer's partner follow the player as in LSW1? PASS/FAIL from memory.

  yoda    Kashyyyk_B, the player as Chewbacca, then as the Wookiee. Nobody looks for opponents (0x1af190 returns at once), so it
          is the following alone: the player runs, walks, jumps and stands along the area's path, then beside the clone walker.
          Yoda hovers, but for what LSW1 has him do on foot (the same code in both games): the seconds after he fought or was shot at
          (+0xdb0, PSP 0x1b1d8c.. = LSW1 0x2b9ddc..: his sabre is out), a leap onto a ledge, and changing back into the hover after
          them (+0xd7d 0, 2, 6, 20; at most 25 samples). He stops where LSW1's script says. Then with the enemies: LSW1's own jedi.scp takes over
          (Caution follows at 1; Defend stands guard within 2.5 of the player; Engage), and once all have forgotten each other he hovers again
  party   Retake_D (party.scp: 1.5, Jedi 0.75) and Retake_F (no script in the level: 0.75), five partners: each wants the
          script's distance and stops within it. LSW2 adds 0.2 more for each partner after the first (0x1c73b8): lsw1_follow_range
  scripts the script each partner runs, as LSW1 chooses it (0x23ad00), in areas with and without scripts of their own, and in
          Free Play; in the Diner `party` as before. The PSP gives LSW2's GeneralParty wherever the level has none for him:
          lsw1_party_script
  lsw2    LSW2 areas with several partners on foot: they keep LSW2's script and its 0.2 more for each one after the first
The distance a character wants is in its AI packet (character +0x2b8, +0x1a8), written by FollowPlayer (0xda018).
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_partner_216.py yoda|party|scripts|lsw2
"""
import os, sys, math, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; MODE = sys.argv[1] if len(sys.argv) > 1 else 'yoda'
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
P1, SCAN = G(0x2498dc), G(0x1af190)
YODA, CHEWBACCA, WOOKIEE, WALKER = 5, 11, 67, 13
JEDI = (0, 5, 99)                                            # numbers behaved as: Obi-Wan, Yoda, Qui-Gon
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    fl3 = lambda a: struct.unpack('<3f', f.read(a, 12))
    kind = lambda c: s16(c + 0xf64)
    party = lambda: [p for p in (U(P1 + 4 * i) for i in range(8)) if p > 0x08800000 and U(p + 0x20c) & 1]
    scan_code = f.read(SCAN, 8)

    def scan(on): f.write(SCAN, scan_code if on else struct.pack('<2I', 0x03e00008, 0x00001021))      # jr ra ; move v0,zero

    def chars():
        base, n = U(G(0x25c558)), U(G(0x25de9c))
        return [c for c in (base + i * 0xf68 for i in range(min(n, 128))) if U(c + 0x20c) & 1]

    def name(c):
        tab = U(U(G(0x25bec8)) + 0x20); return C.cstr(f, U(tab + s16(c + 0xf22) * 0x48 + 0xc), 24)

    def script(c):
        """the name of the script c runs"""
        return C.cstr(f, U(U(c + 0x2b8) + 8), 24)

    def go(area, lsw1=True, freeplay=0):
        lv = next((l for l in C.man['levels'] if area in l['areas']), None)
        f.write_u32(C.FREEPLAY, freeplay)
        for k in range(900):
            if k % 120 == 0:
                if lsw1: f.write_u32(G(S['from_diner']), lv['id'])
                f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        for k in range(12):
            if U(G(0x25c49c)) != 1 and k > 1: break
            f.press('start'); f.wait_frames(30)
        for k in range(1200):
            if lt.area(f) == area and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(5)
        f.wait_frames(240)
        for k in range(40):                                  # cut scenes hold him: wait until the stick moves him
            a0 = fl3(U(P1) + 0x6c); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20); a1 = fl3(U(P1) + 0x6c)
            if abs(a1[0] - a0[0]) + abs(a1[2] - a0[2]) > 0.01: break
            if k % 4 == 3: f.press('start'); f.wait_frames(30)
        f.wait_frames(120); return lt.area(f) == area

    def tag(c, tries=16):
        """player 1 takes over c with triangle, from beside it"""
        for k in range(tries):
            if U(P1) == c: return True
            dx, dz = [(0.15, 0), (-0.15, 0), (0, 0.15), (0, -0.15)][k % 4]
            q = fl3(c + 0x6c); f.teleport(q[0] + dx, q[1] + 0.05, q[2] + dz, hold=0.1); f.wait_frames(4)
            f.press('triangle')
            for _ in range(12):
                f.wait_frames(5)
                if U(P1) == c: break
        return U(P1) == c

    def snap(cs):
        """the party's records in one read: each call to the debugger costs a frame"""
        lo = min(cs); b = f.read(lo, max(cs) + 0xf68 - lo); r = {}
        for c in cs:
            o = c - lo; g = lambda x: struct.unpack_from('<f', b, o + x)[0]; w = lambda x: struct.unpack_from('<I', b, o + x)[0]
            r[c] = dict(p=(g(0x6c), g(0x70), g(0x74)), v=math.hypot(g(0x78), g(0x80)), hover=b[o + 0xd69] == 1, sabre=g(0xc64) > 0.5,
                        opp=w(0x378) != 0, state=w(0x2c0), move=struct.unpack_from('b', b, o + 0xd7d)[0], armed=g(0xdb0) > 0, want=round(g(0x2b8 + 0x1a8), 2))
        return r

    def paths(c):
        """the nav graph c walks on: its nodes and who is linked to whom"""
        g = U(c + 0x3f4); nn, nl = struct.unpack('<HH', f.read(g + 0x10, 4)); at, links = U(g + 0x7c), f.read(U(g + 0x80), 0x24 * nl)
        nd = [struct.unpack('<8f', f.read(at + i * 0x58, 32))[1:4] for i in range(nn)]; adj = {}
        for k in range(nl):
            r = links[0x24 * k:0x24 * k + 0x24]
            if r[16] < nn and r[17] < nn and r[16] != r[17] and not (r[20] & 0xf0 or r[21] or r[22]): adj.setdefault(r[16], set()).add(r[17]); adj.setdefault(r[17], set()).add(r[16])
        return nd, adj

    def route(nd, adj, p, n):
        s = min(range(len(nd)), key=lambda i: math.dist(p, nd[i])); r = [s]
        while len(r) < n:
            o = [x for x in adj.get(r[-1], ()) if x not in r]
            if not o: break
            r.append(max(o, key=lambda i: (any(j not in r for j in adj.get(i, ())), math.dist(nd[i], nd[r[-1]]))))
        return r + r[-2::-1]

    def walk(budget=420, n=9):
        """player 1 follows the path there and back: two legs running, one walking, jumps on every fourth, a stop after every third"""
        ps = party(); me = U(P1); nd, adj = paths(me); log = []; rot = None; turn = 0; last = None
        for leg, x in enumerate(route(nd, adj, fl3(me + 0x6c), n)):
            if len(log) > budget: break
            for i in range(45):
                q = snap(ps); log.append((False, q)); p = q[me]['p']
                if math.hypot(p[0] - nd[x][0], p[2] - nd[x][2]) < 0.4: break
                if last:                                     # the stick's turn against the world, from how he moved
                    m = (p[0] - last[0][0], p[2] - last[0][2])
                    if math.hypot(*m) > 0.03: rot = math.atan2(m[1], m[0]) - last[1]
                    else: turn += 1; rot = None if turn % 6 == 5 else rot
                a = math.atan2(nd[x][2] - p[2], nd[x][0] - p[0]) - (rot if rot is not None else [0, math.pi / 2, math.pi, -math.pi / 2][turn // 6 % 4])
                tilt = 0.45 if leg % 3 == 2 else 1.0; f.stick(tilt * math.cos(a), tilt * math.sin(a)); last = (p, a)
                if leg % 4 == 3 and i % 10 == 5: f.press('cross')
                f.wait_frames(3)
            if leg % 3 == 2: f.stick(0, 0); f.wait_frames(120); log.append((True, snap(ps))); last = None
        f.stick(0, 0); f.wait_frames(150); log.append((True, snap(ps))); return me, log

    def figures(me, log, c):
        d = lambda q: math.dist(q[me]['p'], q[c]['p'])
        return dict(samples=len(log), hovering=sum(q[c]['hover'] for _, q in log), sabre=sum(q[c]['sabre'] for _, q in log), fight=sum(q[c]['opp'] for _, q in log),
                    far=round(max(d(q) for _, q in log), 2), stops=[round(d(q), 2) for s, q in log if s], speed=round(max(q[c]['v'] for _, q in log), 2),
                    want=sorted({q[c]['want'] for _, q in log}), moved=round(max(math.dist(log[0][1][me]['p'], q[me]['p']) for _, q in log), 1))

    def on_foot(log, c):
        """-> samples he is on foot with LSW1's reason for it, samples without"""
        good = bad = since = 0
        for _, q in log:
            x = q[c]; since = 0 if x['hover'] or x['armed'] else since + 1
            if x['hover']: continue
            if x['armed'] or x['move'] in (-1, 0, 2, 6, 20) and since <= 25: good += 1
            else: bad += 1; print('   on foot without a reason:', x, flush=True)
        return good, bad

    if MODE == 'yoda':
        scan(False); check('in Kashyyyk_B', go(283), area=lt.area(f)); y = next(c for c in party() if kind(c) == YODA)
        for who, k in (('Chewbacca', CHEWBACCA), ('the Wookiee', WOOKIEE)):
            me = next((c for c in party() if kind(c) == k), 0); check('player 1 takes over %s' % who, me and tag(me)); f.wait_frames(120)
            me, log = walk(); r = figures(me, log, y); print('  Yoda:', r, flush=True)
            check('  the player got about', r['moved'] > 3, moved=r['moved'])
            good, bad = on_foot(log, y); check('  Yoda hovers, on foot only for a reason LSW1 has', not bad and r['hovering'] > 0.6 * r['samples'] and not r['fight'], hovering=r['hovering'], of=r['samples'], reason=good, none=bad)
            check('  he wants to be as near as the script says (0.75)', r['want'] == [0.75], want=r['want'])
            check('  he is there at every stop, not left behind', max(r['stops']) < 1.3 and r['far'] < 7, stops=r['stops'], far=r['far'])
        w = next((c for c in chars() if kind(c) == WALKER), 0); check('a clone walker', w)
        for k in range(3):                                   # beside it, by the path nodes nearest to it
            nd, _ = paths(me); q = fl3(w + 0x6c); x = sorted(nd, key=lambda n: math.dist(n, q))[k]
            f.teleport(x[0], x[1] + 0.1, x[2], hold=0.1); f.wait_frames(30)
            f.stick(1, 0); f.wait_frames(40); f.stick(0, 0)
            for _ in range(40):
                f.wait_frames(30)
                if math.dist(fl3(y + 0x6c), fl3(me + 0x6c)) < 1.3 and f.read(y + 0xd69, 1)[0] == 1: break
            s = snap([me, y]); d = math.dist(s[me]['p'], s[y]['p'])
            check('beside the walker, place %d: he came along, hovering' % (k + 1), d < 1.3 and s[y]['hover'], distance=round(d, 2), walker=round(math.dist(s[me]['p'], fl3(w + 0x6c)), 1))
        scan(True)                                           # the enemies count again
        for _ in range(100):
            f.wait_frames(10)
            if U(y + 0x378): break
        me, log = walk(); r = figures(me, log, y); st = {}
        for _, q in log: st[q[y]['state']] = st.get(q[y]['state'], 0) + 1
        st = {C.cstr(f, U(k + 0x18), 24): v for k, v in st.items() if k > 0x08800000}; print('  Yoda with the enemies there:', r, st, flush=True)
        check('with enemies: his sabre is out', r['fight'] > 0 and r['sabre'] > 0, fight=r['fight'], sabre=r['sabre'], of=r['samples'])
        check("  the states are LSW1's jedi.scp's", set(st) <= {'Base', 'Caution', 'Defend', 'Engage'} and script(y) == 'Jedi', states=st, script=script(y))
        check('  he keeps about to the 2.5 of that script', max(r['stops']) < 3 and r['far'] < 6, stops=r['stops'], far=r['far'])
        scan(False)                                          # nobody finds an opponent, and all forget the one they have (one who still has
        def forget():                                        # him goes on shooting at him, and his sabre stays out)
            for c in chars(): f.write_u32(c + 0x378, 0); f.write_u32(c + 0x380, 0)
            f.wait_frames(10); return f.read(y + 0xd69, 1)[0] == 1
        for k in range(120):
            if forget(): break
        hov = sum(forget() for _ in range(30)); s = snap([me, y])
        check('the fight over: he hovers beside the player again', hov >= 24 and math.dist(s[me]['p'], s[y]['p']) < 1.3, rounds=k, hovering='%d of 30' % hov, distance=round(math.dist(s[me]['p'], s[y]['p']), 2))
    elif MODE == 'party':
        scan(False)
        for area, want in ((235, lambda c: 0.75 if kind(c) in JEDI else 1.5), (237, lambda c: 0.75)):
            check('in area %d' % area, go(area), area=lt.area(f)); me, log = walk(); ps = [c for c in party() if c != me]
            check('  five partners, the player got about', len(ps) == 5 and figures(me, log, ps[0])['moved'] > 1.5, moved=figures(me, log, ps[0])['moved'])
            for c in ps:
                r = figures(me, log, c)
                check('  %s wants %.2f and stops there' % (name(c), want(c)), r['want'] == [want(c)] and max(r['stops']) < want(c) + 0.3, want=r['want'], stops=r['stops'], far=r['far'])
    elif MODE == 'scripts':
        D, J, N = 'Droid', 'Jedi', 'NonJedi'; f.press('start', 6); f.wait_frames(60)      # the Diner, from the Cantina's pause menu
        for _ in range(min(U(G(S['lsw1_pd_index'])), 9)): f.press('down'); f.wait_frames(15)
        f.press('cross')
        for k in range(1200):
            if lt.area(f) == 59 and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(5)
        f.wait_frames(300); got = {name(c): script(c) for c in party()}; check('in the Diner', lt.area(f) == 59 and U(G(S['lsw1_moves_on'])), area=lt.area(f))
        check('  its partners run its own script', len(got) > 1 and {v.lower() for v in list(got.values())[1:]} == {'party'}, got=got); scan(False)
        for area, fp, want in ((283, 0, {'Yoda': J, 'Chewbacca': N, 'Wookie': N}),                                          # nothing in the level
                               (237, 0, {'QuiGonJinn': J, 'captainpanaka': N, 'PadmeBattle': N, 'r2d2': D, 'Anakin_Boy': N}),
                               (214, 0, {'Amidala': N, 'captainpanaka': N, 'QuiGonJinn': J}),                               # the level's nonjedi.scp and jedi.scp
                               (254, 0, {'anakin_padawan': J, 'PadmeGeo': N, 'r2d2': 'R2D2', 'C3PO': 'C3PO'}),              # the level's by name
                               (282, 0, {'Yoda': 'party', 'Chewbacca': 'party', 'Wookie': 'Wookie'}),                       # the level's party.scp and wookie.scp
                               (283, 1, 'Freeplay'),                                                                        # Free Play: the level's freeplay.scp
                               (316, 0, 'party'), (317, 1, 'party')):                                                       # Vader_B has none: its party.scp in Free Play too
            check('in area %d%s' % (area, ', Free Play' if fp else ''), go(area, True, fp), area=lt.area(f)); got = {name(c): script(c) for c in party()}
            check('  the scripts are the ones LSW1 chooses', got and ({v.lower() for v in got.values()} == {want.lower()} if isinstance(want, str) else all(got.get(k, '').lower() == v.lower() for k, v in want.items())), got=got)
    else:
        for area in (38, 43):                                # five partners each, on foot, LSW2's GeneralParty (distance 1) for all
            check('in LSW2 area %d' % area, go(area, False), area=lt.area(f)); check("  LSW1's rules are off there", not U(G(S['lsw1_moves_on'])))
            ps = party()[1:]; got = {name(c): (script(c), round(f.read_f32(c + 0x2b8 + 0x1a8), 2)) for c in ps}
            for _ in range(400):                             # until each has been told to follow
                if sorted(w for _, w in got.values()) == [1.0, 1.2, 1.4, 1.6, 1.8]: break
                f.wait_frames(5); got = {name(c): (script(c), round(f.read_f32(c + 0x2b8 + 0x1a8), 2)) for c in ps}
            check("  five partners run LSW2's script", len(ps) == 5 and {s for s, _ in got.values()} == {'GeneralParty'}, got=got)
            check('  they want 1, 1.2, 1.4, 1.6 and 1.8', sorted(w for _, w in got.values()) == [1.0, 1.2, 1.4, 1.6, 1.8])
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)

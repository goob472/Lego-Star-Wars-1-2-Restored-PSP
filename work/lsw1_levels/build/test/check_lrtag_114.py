"""Issue #114: L and R tag the previous / next party member in story, in both games' levels. PASS/FAIL from memory.

  story   Retake_D (six in the party): R goes through everybody in the order they were made and comes round, L goes back; each
          switch is the game's own tag: compared with Triangle beside a party member, the same calls in the same order (swap
          0x16172c, sound 0x9c9fc, trails of light 0x190040 from the old character to the new one)
  story2  the same in LSW2's story (area 43)
  rules   as story: one switch in half a second; it works while he runs, not in the air; the hearts stay with the
          player; never somebody with a script's "no tag" bit or whom the other player drives
  brink   the same place, on the brink of the pit
  yoda    Kashyyyk_B: Yoda hovers (never "on the ground") and R tags from there, and back to him while he hovers by himself
  two     Grievous_A, two in the party: R and L both go to the other one; with a second player as the other one, nothing
  option  off on a new game; the row in the Options menu: Back, Accept, next to Force Sparkles, and into the next level
  far     Negotiations_A: TC-14, who waits 16 away, is in the round, and each press works although the two Jedi jump at the closed
          door; Factory_B: R2-D2, 18 away, is passed over until he is found
  ride    the player rides the clone walker of Kashyyyk_B: he stays on it
  speeder LSW2's speeder bike chase: on foot R tags, but not the partner's bike; riding, the player stays on his own
  sarlacc LSW2's Han and Chewbacca before their rescue are passed over, even beside the player
  bounty  a Bounty Hunter mission: nobody is tagged
  freeplay, cantina, diner, pod, vehicle   where nobody may be tagged, with somebody beside the player who could be: Free Play
          (L / R change the character, as before), the two hubs, the podrace, a vehicle level of LSW2
Two consoles: coop_lrtag_114.py
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_lrtag_114.py story|story2|rules|brink|yoda|two|option|far|ride|speeder|sarlacc|bounty|freeplay|cantina|diner|pod|vehicle
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; MODE = sys.argv[1] if len(sys.argv) > 1 else 'story'
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
VEH = int(os.environ.get('VEH', 72))                          # an area of a level with the vehicle flag
P1 = G(0x2498dc)                                             # party slots
res, calls = [], []


def check(name, good, **kw):
    res.append(bool(good)); print('%-72s %s %s' % (name, 'ok' if good else 'WRONG', kw if kw else ''), flush=True)


try:
    f = C.start(); U = f.read_u32
    OPT = 0x36e890                                           # saved option byte: bit 1 = L/R Character Switch on (off by default)
    if MODE != 'option': f.write(OPT, bytes([f.read(OPT, 1)[0] | 2]))
    lo = U(G(0x19005c)) & 0xffff                             # the trails (bss, as the loaded code has it): +0 from whom, +0x34 their time, 0 .. 0.5
    TRAIL = ((U(G(0x190050)) & 0xffff) << 16) + lo - (lo >> 15 << 16)
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    fl = lambda a: struct.unpack('<f', f.read(a, 4))[0]
    fl3 = lambda a: struct.unpack('<3f', f.read(a, 12))
    dist3 = lambda p, q: sum((x - y) ** 2 for x, y in zip(p, q)) ** .5
    dist = lambda a, b: dist3(fl3(a + 0x6c), fl3(b + 0x6c))
    party = lambda: [p for p in (U(P1 + 4 * i) for i in range(8)) if p > 0x08800000 and U(p + 0x20c) & 1]
    ground = lambda c: f.read(c + 0x291, 1)[0]

    def name(c):
        tab = U(U(G(0x25bec8)) + 0x20); return C.cstr(f, U(tab + s16(c + 0xf22) * 0x48 + 0xc), 24)

    def go(area, lsw1=True, freeplay=0):
        lv = next((l for l in C.man['levels'] if area in l['areas']), None)
        f.write_u32(C.FREEPLAY, 0)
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
        if freeplay: f.write_u32(C.FREEPLAY, 1)              # only now: the loader waits for ever for a Free Play party that was not chosen
        f.wait_frames(120); return lt.area(f) == area

    def listen():
        """log the calls the tag makes (who, whom): the swap 0x16172c, the sound 0x9c9fc "SwChar", the trails 0x190040"""
        note = f._note

        def hear(m):
            x = m.get('message', '') if m.get('event') == 'log' else ''
            if 'TAG ' in x: calls.append(x.split('TAG ')[1].split())
            note(m)
        f._note = hear
        f.call('log.channel.set', channel='JIT', enabled=True, level='notice')
        f.call('cpu.breakpoint.add', address=G(0x187598), enabled=False, log=True, logFormat='TAG swap {s0:x} {s1:x}')
        f.call('cpu.breakpoint.add', address=G(0x1875b0), enabled=False, log=True, logFormat='TAG sound {s0:x} {s1:x}')
        f.call('cpu.breakpoint.add', address=G(0x187610), enabled=False, log=True, logFormat='TAG trails {s0:x} {s1:x}')

    def press(b, wait=45):
        """press and say what happened: (who was played, who is now, the calls)"""
        a = U(P1); del calls[:]; f.press(b); f.wait_frames(wait); return a, U(P1), [tuple(c) for c in calls]

    own = lambda a, b: [(w, '%08x' % a, '%08x' % b) for w in ('swap', 'sound', 'trails')]

    def still(n=60):
        f.release_all(); f.wait_frames(n)
        for _ in range(60):
            if ground(U(P1)): break
            f.wait_frames(5)

    home = []

    def gather():
        """everybody beside the player; he himself back where he was at first (they push him about, and there is a pit near)"""
        if home and dist3(home, fl3(U(P1) + 0x6c)) > 0.2: f.teleport(*home, hold=0.1); f.wait_frames(10)
        p = fl3(U(P1) + 0x6c)
        if not home: home.extend(p)
        up = lambda c: c != U(P1) and (not ground(c) or f.read(c + 0x29b, 1)[0] or dist(c, U(P1)) > 2)
        for _ in range(12):                                  # until all of them stand there: one may drop off another's head or into the pit
            for i, c in enumerate(x for x in party() if x != U(P1)):
                if dist(c, U(P1)) > 1 or up(c): f.write(c + 0x6c, struct.pack('<3f', p[0] + 0.3 * (i % 3 - 1), p[1] + 0.05, p[2] + 0.3 + 0.2 * (i // 3)))
            f.wait_frames(20)
            if not any(up(c) for c in party()): break

    lit = lambda a: U(TRAIL) == a and 0 < fl(TRAIL + 0x34) <= 0.5          # the trails of player 1 come from a

    if MODE in ('story', 'story2', 'rules', 'brink'):
        AREA = 43 if MODE == 'story2' else 235
        check('in LSW2 area 43' if AREA == 43 else 'in Retake_D', go(AREA, AREA != 43), area=lt.area(f)); listen()
        for c in party(): f.write(c + 0xed0, struct.pack('<f', 600.0))       # nobody is hurt
        ps = sorted(party()); print('   party', [(name(c), round(dist(c, U(P1)), 2), hex(U(c + 0xdcc) & 0x200000)) for c in ps])
        check('a party of three or more', len(ps) >= 3, n=len(ps)); still()

        gather(); near = [c for c in ps if dist(c, U(P1)) < 2.5]; check('all of them near', near == ps)
    if MODE in ('story', 'story2'):
        for b, d in (('rtrigger', 1), ('ltrigger', -1)):
            seen, right, same, light = [], True, True, True
            for _ in range(len(ps) + 1):
                gather(); a, z, log = press(b, 12); seen.append(name(z))
                right &= z == ps[(ps.index(a) + d) % len(ps)]; same &= log == own(a, z)
                light &= lit(a); f.wait_frames(45)
            check('%s: everybody in order, and round' % b[0].upper(), right, seen=seen)
            check("%s: the game's own swap, sound and trails" % b[0].upper(), same and light, last=log)
        tri = None
        for k in range(24):
            gather(); o = next(c for c in party() if c != U(P1)); q = fl3(o + 0x6c); dx, dz = [(0.15, 0), (-0.15, 0), (0, 0.15), (0, -0.15)][k % 4]
            f.teleport(q[0] + dx, q[1] + 0.05, q[2] + dz, hold=0.1); f.wait_frames(4); a, z, log = press('triangle', 12)
            if z != a: tri = log == own(a, z) and lit(a); break
            f.wait_frames(40)
        check('Triangle still tags, with the same calls', tri, last=log)
    elif MODE == 'rules':
        still(); gather()
        a = U(P1); del calls[:]; f.press('rtrigger', frames=3); f.wait_frames(6); f.press('rtrigger', frames=3); f.wait_frames(8); n1 = sum(c[0] == 'swap' for c in calls)
        check('a second press within half a second does nothing', n1 == 1, swaps=n1); f.wait_frames(60)
        hp = f.read(U(P1) + 0xf35, 1)[0]; f.write(U(P1) + 0xf35, bytes([2])); gather(); a, z, log = press('rtrigger')
        check('the hearts stay with the player', z != a and f.read(z + 0xf35, 1)[0] == 2, now=f.read(z + 0xf35, 1)[0]); f.write(z + 0xf35, bytes([hp]))
        still(); gather(); f.press('cross', frames=6); f.wait_frames(6); up = not ground(U(P1)); a, z, log = press('rtrigger', 6)
        check('not in the air', up and a == z and not log, in_air=up); still(90)
        gather(); a = U(P1); i = ps.index(a); nxt, after = ps[(i + 1) % len(ps)], ps[(i + 2) % len(ps)]
        for what, off, bit in (("a script's no-tag bit", 0xdcc, 0x200000), ('driven by the other player', 0x20c, 0x80)):
            gather(); a = U(P1); i = ps.index(a); nxt, after = ps[(i + 1) % len(ps)], ps[(i + 2) % len(ps)]
            addr, was = nxt + off, U(nxt + off) & bit
            f.write_u32(addr, U(addr) | bit); a, z, log = press('rtrigger', 8)
            f.write_u32(addr, U(addr) & ~bit | was); check('left out: %s' % what, z == after, got=name(z)); f.wait_frames(60)
        gather(); a = U(P1); i = ps.index(a); nxt, after = ps[(i + 1) % len(ps)], ps[(i + 2) % len(ps)]
        for dx, dz in ((3.5, 0), (-3.5, 0), (0, 3.5), (0, -3.5), (2.5, 2.5), (-2.5, 2.5), (2.5, -2.5), (-2.5, -2.5)):
            p = fl3(a + 0x6c); f.write(nxt + 0x6c, struct.pack('<3f', p[0] + dx, p[1] + 0.02, p[2] + dz)); f.wait_frames(4); far = ground(nxt) and not f.read(nxt + 0x29b, 1)[0] and dist(a, nxt) > 3.1
            if far: break
            gather()
        d = dist(a, nxt); a, z, log = press('rtrigger', 3); check('alone, one 3.4 away is tagged too', far and z == nxt, away=round(d, 2), got=name(z)); f.wait_frames(120)
        still(); gather(); a = U(P1); p = fl3(a + 0x6c); f.write(a + 0x6c, struct.pack('<3f', p[0], p[1] + 2.4, p[2])); f.wait_frames(14); vy = fl(a + 0x7c); near = [o for o in party() if o != a and dist(o, a) < 2.9 and ground(o)]
        del calls[:]; f.press('rtrigger', frames=3, wait=False); f.wait_frames(5); check('not while he falls, with the others in reach', near and vy < -0.3 and not ground(a) and U(P1) == a and not calls, speed=round(vy, 2), state=struct.unpack('b', f.read(a + 0xd7d, 1))[0]); f.wait_frames(90)
        r2 = next(c for c in ps if name(c) == 'r2d2')
        for _ in range(8):
            if U(P1) == r2: break
            still(30); gather(); press('rtrigger')
        still(); gather(); f.hold('cross'); f.wait_frames(6); f.hold('cross', False); f.wait_frames(4); f.hold('cross'); f.wait_frames(12); up = not ground(r2); a, z, log = press('rtrigger', 3); up &= not ground(r2); f.hold('cross', False)
        check('not while R2-D2 is in the air, his button held', a == r2 and up and z == a and not log, in_air=up)
        # it works while he runs; from the same place each time: there is a pit a few steps away
        ran = []
        for k in range(12):
            still(30); gather(); f.stick(*(((1, 0), (-1, 0), (0, 1), (0, -1))[k % 4])); f.wait_frames(8); a, z, log = press('rtrigger', 8); f.stick(0, 0); ran.append(z != a and log == own(a, z)); f.wait_frames(40)
        check('R while he runs, twelve times', all(ran) and lt.area(f) == 235, ran=ran)
    elif MODE == 'brink':
        # the brink of the pit: the floor under his feet is the pit's already, and "on the ground" flickers
        still(); gather(); below = lambda: fl3(U(P1) + 0x6c)[1] - fl(U(P1) + 0x22c); got, off = [], 0

        def put(u, r):
            f.teleport(home[0] + u[0] * r, home[1] + 0.005, home[2] + u[1] * r, hold=0.05); f.wait_frames(3)
            return below()
        for u in ((-.7, .7), (-1, 0), (0, 1), (0, -1), (1, 0), (-.7, -.7), (.7, .7), (.7, -.7)):
            lo, hi = 0, next((r / 5 for r in range(1, 12) if put(u, r / 5) > 1), 0)
            if not hi: continue
            for _ in range(5): m = (lo + hi) / 2; lo, hi = (lo, m) if put(u, m) > 1 else (m, hi)
            for r in [hi + .005 * k for k in range(10)]:
                if len(got) >= 4 and off or len(got) >= 12: break
                f.wait_frames(20)
                if f.read(U(P1) + 0x29b, 1)[0]: f.wait_frames(120)
                for o in party():
                    if o != U(P1): f.write(o + 0x6c, struct.pack('<3f', home[0], home[1] + 0.02, home[2]))
                put(u, r); f.wait_frames(10); a = U(P1); g = []
                for _ in range(8): g.append(ground(a)); f.wait_frames(1)
                if not (below() > 1 and abs(fl3(a + 0x6c)[1] - home[1]) < 0.05 and 0 in g): continue
                if f.read(a + 0x29b, 1)[0]: print('   ', u, round(r, 3), 'he is dying (+0x29b), speed %.2f: not counted' % fl(a + 0x7c)); continue
                vy = fl(a + 0x7c); x, z, log = press('rtrigger', 4); drop = home[1] - fl3(a + 0x6c)[1]; stood = z != x or drop < 0.05      # not tagged and sunk: he was slipping off
                print('   ', u, round(r, 3), 'ground', g, 'speed %.2f' % vy, 'tagged', z != x, 'drop %.3f after, speed %.2f' % (drop, fl(a + 0x7c))); f.wait_frames(40)
                if stood: got.append(z != x); off += not any(g)
            if len(got) >= 4 and off: break
        check('R on the brink, the ground flag flickering', len(got) >= 2 and all(got) and off, presses=len(got), flag_off_all_the_time=off)
        # a partner in that state: one who stands still is not worked out again, so what is written here stays until the press
        took = []
        for k in range(4):
            still(20); gather(); f.wait_frames(40); a = U(P1); i = ps.index(a); nxt = ps[(i + 1) % len(ps)]
            f.write(nxt + 0x291, bytes([0])); f.write(nxt + 0x22c, struct.pack('<f', fl3(nxt + 0x6c)[1] - 2.37))
            f.press('rtrigger', wait=False); f.wait_frames(2); kept = ground(nxt) == 0 or U(P1) == nxt; f.wait_frames(8); took.append((kept, U(P1) == nxt)); f.wait_frames(40)
        check('R to a partner on the brink', all(k and t for k, t in took), flag_off_and_tagged=took); fell = []
        for k in range(4):                                   # and one who really falls, from 2.4 up
            still(20); gather(); f.wait_frames(40); a = U(P1); i = ps.index(a); nxt = ps[(i + 1) % len(ps)]; q = fl3(nxt + 0x6c)
            [f.write(nxt + o, struct.pack('<3f', q[0], q[1] + 2.4, q[2])) for o in (0x6c, 0x90, 0x9c, 0xa8)]
            for _ in range(20):                              # until he is well on his way down
                f.wait_frames(1)
                if fl(nxt + 0x7c) < -0.5: break
            f.press('rtrigger', frames=3, wait=False); f.wait_frames(3); h, v = fl3(nxt + 0x6c)[1] - q[1], fl(nxt + 0x7c); f.wait_frames(5); fell.append((h, v, U(P1) not in (a, nxt))); f.wait_frames(60)
        check('one who falls from higher up is passed over', all(h > 1.2 and v < -0.5 and t for h, v, t in fell), height_speed_passed=[(round(h, 2), round(v, 2), t) for h, v, t in fell])
    elif MODE == 'yoda':
        check('in Kashyyyk_B', go(283), area=lt.area(f)); listen(); y = next(c for c in party() if s16(c + 0xf64) == 5)
        for c in party(): f.write(c + 0xed0, struct.pack('<f', 600.0))
        hov = lambda: f.read(y + 0xd69, 1)[0] == 1 and not ground(y)

        def hover():
            """Yoda is the player, his sabre away, and hovers after a jump"""
            still(); f.write_u32(y + 0xc64, 0); f.write(y + 0xd6a, bytes(1)); f.press('cross', wait=False); f.stick(0, 1); f.wait_frames(50); f.stick(0, -1); f.wait_frames(50); f.stick(0, 0); f.wait_frames(40)
        check('Yoda is the player', U(P1) == y); hover(); gather(); h = hov(); a, z, log = press('rtrigger', 8)
        check('R while he hovers', h and z != a and log == own(a, z) and lit(a), hovers=h, now=name(z))
        for _ in range(60):
            if hov(): break
            f.wait_frames(10)
        h = hov(); still(); gather(); h = hov(); a, z, log = press('ltrigger', 8); check('L back to him while he hovers by himself', h and z == y and log == own(a, z), hovers=h, now=name(z))
    elif MODE == 'two':
        check('in Grievous_A', go(280), area=lt.area(f)); listen(); still(); ps = party(); check('a party of two', len(ps) == 2, party=[name(c) for c in ps])
        for c in ps: f.write(c + 0xed0, struct.pack('<f', 600.0))
        for b in ('rtrigger', 'rtrigger', 'ltrigger', 'ltrigger'):
            still(); gather(); a, z, log = press(b); check('%s goes to the other one' % b[0].upper(), z != a and z in ps and log == own(a, z), now=name(z))
        still(); gather(); o = next(c for c in ps if c != U(P1)); [f.write_u32(G(x), 0) for x in (0x25cab0, 0x25cab4, 0x25cab8)]; f.write_u32(o + 0x20c, U(o + 0x20c) | 0x80); a, z, log = press('rtrigger', 8); f.write_u32(o + 0x20c, U(o + 0x20c) & ~0x80)
        check('with the other one driven by a second player: nothing, not even the request to swap', a == z and not log and not any(U(G(x)) for x in (0x25cab0, 0x25cab4, 0x25cab8)))
    elif MODE == 'option':
        # the row in the Options menu of the pause menu; off until it is chosen
        check('in Retake_D', go(235), area=lt.area(f)); listen(); still(); EDIT = 0x36ef54; M = G(0x34aac0)
        top = lambda: M + f.menu_depth() * 0xe4; idx = lambda: U(top() + 0x34); last = lambda: struct.unpack('<h', f.read(top() + 0x12, 2))[0]
        on = lambda: bool(f.read(OPT, 1)[0] & 2); label = lambda: C.cstr(f, G(S['lr_row']), 40)

        def works():
            still(); gather(); return [press(b)[:2] for b in ('rtrigger', 'ltrigger')]
        check('off on a new game', not on()); q = works(); check('off: R and L do nothing', all(a == z for a, z in q))

        def options():
            """the pause menu's Options; its rows: Music, Co-op Input Delay, Force Sparkles, L/R Character Switch, Accept"""
            f.press('start'); f.wait_frames(60)
            for k in range(1, 5):
                while idx() < k and idx() < last(): f.press('down'); f.wait_frames(20)
                d = f.menu_depth(); f.press('cross'); f.wait_frames(60)
                if f.menu_depth() == d + 1 and last() == 4: return True
                while f.menu_depth() > d: f.press('circle'); f.wait_frames(60)
            return False

        def leave():
            for _ in range(6):                               # Back out of Options, then the pause menu's first row
                if f.menu_depth() < 2: break
                f.press('circle'); f.wait_frames(45)
            for _ in range(4):
                if not f.menu_depth(): break
                to(0); f.press('cross'); f.wait_frames(60)

        def to(k):
            for _ in range(8):
                if idx() == k: return
                f.press('down' if idx() < k else 'up'); f.wait_frames(30)
        check('the Options menu has the row', options()); to(3); t0 = label(); f.press('cross'); f.wait_frames(40); t1 = label(); spark = f.read(EDIT, 1)[0] & 1
        check('the row goes from Off to On', (t0, t1) == ('L/R Character Switch: Off', 'L/R Character Switch: On') and not on(), texts=(t0, t1))
        leave(); check('Back leaves it off', not on() and not f.menu_depth()); options(); to(3)
        if not f.read(EDIT, 1)[0] & 2: f.press('cross'); f.wait_frames(40)
        to(4); f.press('cross'); f.wait_frames(60); leave(); check('Accept turns it on, Force Sparkles stays', on() and f.read(OPT, 1)[0] & 1 == spark, byte=f.read(OPT, 1)[0])
        q = works(); check('on: R and L switch', all(a != z for a, z in q)); options(); to(2); f.press('cross'); f.wait_frames(40); to(4); f.press('cross'); f.wait_frames(60); leave()
        check('Force Sparkles changes alone', on() and f.read(OPT, 1)[0] & 1 != spark, byte=f.read(OPT, 1)[0]); q = works(); check('and L/R still switches', all(a != z for a, z in q))
        check('on in the next level too', go(283) and on()); still(); a, z, log = press('rtrigger'); check('R switches there', a != z)
    elif MODE == 'far':
        check('in Negotiations_A', go(199), area=lt.area(f)); listen(); still(); ps = sorted(party()); tc = next(c for c in ps if 'tc14' in name(c).lower())
        check('TC-14 waits far away', len(ps) == 3 and dist(tc, U(P1)) > 10, away=round(dist(tc, U(P1)), 1))
        for b, d in (('rtrigger', 1), ('ltrigger', -1)):
            seen = []; right = True
            for k in range(9):
                f.wait_frames(50)
                for _ in range(60):                          # the level shows a scene when TC-14 is tagged for the first time; no button counts then
                    if not U(G(0x25de98)): break
                    f.wait_frames(10)
                a, z, log = press(b, 12); right &= z == ps[(ps.index(a) + d) % 3] and log == own(a, z) and lit(a); seen.append(name(z))
            check('%s: nine presses, nine switches, TC-14 among them' % b[0].upper(), right and seen.count(name(tc)) == 3, seen=seen)
        check('in Factory_B', go(255), area=lt.area(f)); still(); r2 = next(c for c in party() if s16(c + 0xf64) == 3); seen = []
        for b in ('rtrigger', 'rtrigger', 'ltrigger', 'ltrigger'): f.wait_frames(50); a, z, log = press(b, 12); seen.append((name(z), z != a and z != r2))
        check('R2-D2 is passed over before he is found', all(x[1] for x in seen) and dist(r2, U(P1)) > 10, away=round(dist(r2, U(P1)), 1), seen=[x[0] for x in seen])
        v = U(U(G(0x25c06c)) + 0x10)                         # the script variable his script sets when a player comes near
        while v > 0x08800000 and C.cstr(f, v + 8, 32) != 'met_R2D2': v = U(v)
        f.write(v + 0x28, struct.pack('<f', 1.0)); got = []
        for k in range(3): f.wait_frames(50); a, z, log = press('rtrigger', 12); got.append(z)
        check('and belongs to the round afterwards', r2 in got, seen=[name(c) for c in got])
    elif MODE == 'ride':
        # the clone walker of Kashyyyk_B with LSW2's setting put back (check_walker_165.py): Triangle beside it boards it
        check('in Kashyyyk_B', go(283), area=lt.area(f)); listen(); still(); me = U(P1); f.write(me + 0xed0, struct.pack('<f', 600.0))
        a = U(U(U(G(0x25bec8)) + 0x20) + 13 * 0x48 + 0x20) + 0x9c; f.write_u32(a, U(a) | 0x40)
        base = U(G(0x25c558)); w = next(c for c in (base + i * 0xf68 for i in range(min(U(G(0x25de9c)), 128))) if s16(c + 0xf22) == 13 and U(c + 0x20c) & 1)
        for _ in range(20):
            x, y, z = fl3(w + 0x6c); dx, dz = fl(me + 0xe00), fl(me + 0xe08); f.teleport(x - 0.7 * dx, y + 0.1, z - 0.7 * dz, hold=0.2); f.wait_frames(3); f.press('triangle'); f.wait_frames(50)
            if U(w + 0xbe4) or U(P1) == w: break
        f.wait_frames(60); v = U(P1); check('the player rides the walker', v == w and U(w + 0xbe4) == me and U(me + 0xbe4) == w)
        quiet = True; near = []
        for b in ('rtrigger', 'ltrigger', 'rtrigger', 'ltrigger'):
            o = [c for c in party() if c not in (v, me)]; p = fl3(v + 0x6c)
            for i, c in enumerate(o): f.write(c + 0x6c, struct.pack('<3f', p[0] + 0.9, p[1] + 0.05, p[2] + 0.5 * i))
            f.wait_frames(20); near.append(sum(dist(c, v) < 2.9 and ground(c) > 0 for c in o)); x, z, log = press(b); quiet &= x == z == w and not log
        check('R and L: he stays on it, with partners in reach', quiet and all(near), near=near, on_ground=ground(w))
        o = [c for c in party() if c not in (v, me)]; p = fl3(v + 0x6c)
        for i, c in enumerate(o): f.write(c + 0x6c, struct.pack('<3f', p[0] + 0.9, p[1] + 0.05, p[2] + 0.5 * i))
        f.wait_frames(20); f.write_u32(w + 0xbe4, 0); f.write_u32(me + 0xbe4, 0); x, z, log = press('rtrigger', 3)
        check('the same press takes him off once the link of the two is taken away', x == w and z in o, now=name(z))
    elif MODE == 'speeder':
        # LSW2's speeder bike chase (area 140): a player in the trigger area Start calls the two bikes; the computer's partner gets
        # on one by himself (ai/party.scp), and the chase begins when both ride (ai/level.scp)
        f.write_u32(C.FREEPLAY, 0); f.write_u32(lt.NEXT_LEVEL, 140)
        for w in range(300):                                 # the scene before it
            f.wait_frames(20)
            if w % 6 == 5: f.press('start'); f.wait_frames(10)
            if f.menu_depth(): f.press('start'); f.wait_frames(10)
            if f.player() > 0x08800000 and lt.area(f) == 140 and ground(U(P1)): break
        allc = lambda: [c for c in (U(G(0x25c558)) + i * 0xf68 for i in range(min(U(G(0x25de9c)), 80))) if U(c + 0x20c) & 1]
        bikes = lambda: [c for c in allc() if 'speederbike' in name(c).lower()]; rides = lambda c: U(c + 0xbe4)
        listen(); still(); me = U(P1); mate = next(c for c in party() if c != me); check('in the speeder chase, two in the party', lt.area(f) == 140 and len(party()) == 2, party=[name(c) for c in party()])
        x, z, log = press('rtrigger'); check('on foot R tags the partner', z == mate and log == own(x, z)); f.wait_frames(40); x, z, log = press('ltrigger'); check('and L goes back', z == me and log == own(x, z))
        keep = lambda: [f.write(c + 0xed0, struct.pack('<f', 600.0)) for c in (me, mate)]
        keep(); f.write(mate + 0x6c, struct.pack('<3f', 56.9, 0.1, -75.0)); f.teleport(56.7, 0.1, -75.5, hold=0.4)
        for w in range(160):                                 # the bikes come, their riders are thrown off
            f.wait_frames(15); keep()
            if rides(mate): break
        print('   after', w, 'bikes', [(round(dist(b, me), 1), hex(rides(b))) for b in bikes()], 'partner rides', hex(rides(mate)), 'others', [(name(c), round(dist(c, me), 1)) for c in allc() if c not in (me, mate) and dist(c, me) < 15][:6])
        b2 = rides(mate); check("the partner is on his bike, the player is not", b2 and not rides(me) and U(P1) == me)
        q = fl3(b2 + 0x6c) if b2 else fl3(me + 0x6c); f.teleport(q[0] + 1.2, q[1] + 0.1, q[2], hold=0.1); still(20); keep(); d = dist(me, b2 or me); x, z, log = press('rtrigger')
        check('on foot beside him: R does not take his bike', d < 2.9 and ground(me) and x == z == me and not log, away=round(d, 2))
        for _ in range(24):
            b1 = next((b for b in bikes() if not rides(b)), 0)
            if not b1 or rides(me): break
            x, y, z = fl3(b1 + 0x6c); dx, dz = fl(me + 0xe00), fl(me + 0xe08); keep()
            def put(): [f.write(me + o, struct.pack('<3f', x - 0.3 * dx, y - 0.05, z - 0.3 * dz)) for o in (0x6c, 0x90, 0x9c, 0xa8)]
            for _ in range(5): put(); f.wait_frames(1)
            f.press('triangle', frames=8, wait=False)        # held beside it until the press counts: the bike pushes him off
            for _ in range(14):
                if f.read(me + 0xd7d, 1)[0] == 62: break
                put(); f.wait_frames(1)
            for _ in range(40):                              # getting on (state 62) takes a while
                if rides(me) or f.read(me + 0xd7d, 1)[0] != 62: break
                f.wait_frames(5)
            f.wait_frames(20)
        v = U(P1); check('the player is on the other bike', v in bikes() and rides(me) == v and rides(v) == me)
        rows = []; quiet = True; f.stick(0, 1)               # (the bikes' hearts are filled up again before every press)
        for k in range(16):
            f.stick(*((0, 1), (1, 0), (0, -1), (-1, 0))[k // 4]); f.wait_frames(25); keep(); m = rides(mate) or mate; [f.write(b + 0xf35, f.read(b + 0xf34, 1)) for b in {v, m}]; p0 = fl3(v + 0x6c)
            q = fl3(v + 0x6c); [f.write(m + o, struct.pack('<3f', q[0] + 0.8, q[1], q[2] + 0.4)) for o in (0x6c, 0x90, 0x9c, 0xa8)]; near = dist(m, v)      # he keeps up
            x, z, log = press('rtrigger' if k % 2 else 'ltrigger', 1); speed = dist3(p0, fl3(v + 0x6c)) * 60 / 10
            if not log and (f.read(v + 0x29b, 1)[0] or f.read(me + 0x29b, 1)[0]): print('   crashed at press', k + 1, '- the ride is over, no swap was made'); break
            if not (x == z == v and not log and rides(me) == v): print('   press', k + 1, 'WRONG', hex(x), hex(z), 'bike', hex(v), 'rider', hex(me), log)
            quiet &= x == z == v and not log and rides(me) == v; rows.append((round(speed, 1), round(near, 1)))
        f.stick(0, 0); check('on the bike: R and L at full speed, partner beside him, he stays on it', quiet and sum(s_ > 15 and d < 2.9 for s_, d in rows) >= 10, presses=len(rows), speed_and_partner=rows)
        check('the partner still rides his own', rides(mate) and rides(mate) != v, rides=hex(rides(mate)))
    elif MODE == 'sarlacc':
        # LSW2 area 134: Han and Chewbacca wait for their rescue, by their script's NotWithParty alone
        check('in the Sarlacc level', go(134, False), area=lt.area(f)); listen(); still(); ps = party()
        held = [c for c in ps if U(c + 0xdd0) & 0x200000]; check('Han and Chewbacca wait, and could be tagged by every other rule', len(held) == 2 and not any(U(c + 0xdcc) & 0x200000 for c in held), held=[name(c) for c in held])
        seen = []
        for b in ('rtrigger', 'rtrigger', 'ltrigger', 'ltrigger'):
            still(20); p = fl3(U(P1) + 0x6c)
            for i, c in enumerate(held): f.write(c + 0x6c, struct.pack('<3f', p[0] + 0.3 + 0.3 * i, p[1] + 0.05, p[2]))
            f.wait_frames(15); d = [round(dist(c, U(P1)), 1) for c in held]; f_ = [hex(U(c + 0x20c) & 0x1081) for c in held]; x, z, log = press(b); seen.append((name(z), d, f_, z != x and z not in held))
        check('R and L pass them over, though they stand beside the player', all(q[3] and max(q[1]) < 2.9 and q[2] == ['0x1001'] * 2 for q in seen), seen=[q[:3] for q in seen])
    elif MODE == 'bounty':
        # a Bounty Hunter mission from the table in the Cantina (check_bounty.py); everybody unlocked, so several hunters come
        f.wait_frames(150); f.write(G(0xff7a0), struct.pack('<2I', 0x03e00008, 0x24020001)); f.wait_frames(30); f.teleport(23.701, 0.211, -20.829, hold=0.4)
        for _ in range(200):
            if f.menu_depth(): break
            f.wait_frames(5)
        f.wait_frames(30); f.press('cross')
        for _ in range(200):
            if f.flag() == 1: break
            f.wait_frames(5)
        f.wait_frames(240); f.press('start')
        for _ in range(700):
            if lt.area(f) not in (176, 0, 0xffffffff) and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(5)
        f.wait_frames(300); listen(); still()
        check('in a mission, not in Free Play', f.flag() == 1 and U(G(S['bh_mode'])) == 1 and U(C.FREEPLAY) == 0, area=lt.area(f), party=[name(c) for c in party()])
        for b in ('rtrigger', 'ltrigger'):
            gather(); a = U(P1); near = [c for c in party() if c != a and dist(c, a) < 2.9 and (U(c + 0x20c) & 0x1081) == 0x1001 and ground(c)]; x, z, log = press(b)
            check('%s tags nobody, with hunters beside the player' % b[0].upper(), near and ground(a) and x == z and not log, near=[name(c) for c in near])
    else:
        for what, area, lsw1, fp in [dict(pod=('the podrace', 226, True, 0), freeplay=('Free Play', 283, True, 1), cantina=('the Cantina', 176, False, 0), vehicle=('a vehicle level of LSW2', VEH, False, 0), diner=('the Diner', 59, True, 0))[MODE]]:
            if area == 59:
                for _ in range(5):
                    f.press('start', 6); f.wait_frames(60)
                    if f.menu_depth(): break
                for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
                f.press('cross')
                for _ in range(1200):
                    if lt.area(f) == 59 and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
                    f.wait_frames(5)
                f.wait_frames(300); there = lt.area(f) == 59
            else: there = go(area, lsw1, fp)
            check('in %s' % what, there, area=lt.area(f), freeplay=U(C.FREEPLAY), party=[name(c) for c in party()])
            listen()
            if MODE == 'diner': f.write_u32(C.FREEPLAY, 0)      # the Diner's own rule is tested, not Free Play's
            for b in ('rtrigger', 'ltrigger'):
                if MODE in ('pod', 'vehicle'): f.wait_frames(60)
                else: still(); gather()
                if fp: f.write(G(0xff7a0), struct.pack('<2I', 0x03e00008, 0x24020003))          # everybody is unlocked: jr ra ; li v0,3
                a = U(P1); cand = [o for o in party() if o != a and dist(o, a) < 2.9 and (U(o + 0x20c) & 0x1081) == 0x1001 and not U(o + 0xdcc) & 0x200000]
                if MODE == 'vehicle':                        # they fly, and not side by side
                    o = next(x for x in party() if x != a); q = fl3(a + 0x6c); f.write(o + 0x6c, struct.pack('<3f', q[0] + 1, q[1], q[2])); check('the partner is beside the player in a vehicle level', U(G(0x25df20)) == 1 and dist(o, a) < 2.9, partner=name(o))
                else: check('somebody is beside the player', cand and ground(a), near=[name(o) for o in cand])
                k0 = s16(U(P1) + 0xf22); a, z, log = press(b); k1 = s16(U(P1) + 0xf22)
                check('%s: %s tags nobody' % (what, b[0].upper()), a == z and not log)
                check('%s: the character %s' % (what, 'changes' if fp else 'stays'), (k0 != k1) == bool(fp), was=k0, now=k1)
            if MODE in ('cantina', 'diner'):                    # L and R first, then Triangle from the same spot, which does tag
                silent, tagged = True, False
                for k in range(16):
                    still(20); c = U(P1); o = next(x for x in party() if x != c); p = fl3(c + 0x6c); dx, dz = [(0.3, 0), (-0.3, 0), (0, 0.3), (0, -0.3)][k % 4]
                    f.write(o + 0x6c, struct.pack('<3f', p[0] + dx, p[1] + 0.02, p[2] + dz)); f.wait_frames(3)
                    for b in ('rtrigger', 'ltrigger'): x, z, log = press(b, 3); silent &= x == z and not log
                    f.write(o + 0x6c, struct.pack('<3f', p[0] + dx, p[1] + 0.02, p[2] + dz)); f.wait_frames(3); x, z, log = press('triangle', 12)
                    if z != x: tagged = True; break
                    for b in ('circle', 'start', 'circle', 'start'):     # Triangle may have opened the shop
                        if not f.menu_depth(): break
                        f.press(b); f.wait_frames(40)
                check('L and R nothing, Triangle tags from the same spot', silent and tagged and U(C.FREEPLAY) == 0, silent=silent, triangle=tagged)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)

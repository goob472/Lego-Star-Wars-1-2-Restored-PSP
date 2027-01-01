"""Issue #145: the characters unlocked in either game walk about in both hubs, each only once. PASS/FAIL from memory.

Unlocked here: in LSW1 alone Qui-Gon Jinn, Mace Windu, The Emperor (DarthSidious) and Darth Vader (L1anakin_vader), in LSW2 alone Luke (Tatooine) and a
Gamorrean Guard, in both R2-D2 and Yoda; in LSW2 also a Droideka, which LSW1 keeps out of its crowd, and the minikit model of one level.
  cantina  the models loaded and everybody seen in the Cantina while it is left and entered again: LSW2's selves of all of them
  player   the same with the players as LSW1's Qui-Gon and Emperor: LSW2's stay away. (Before, their numbers were written behind the picker's list, the
           Emperor's over its return address.)
  freeplay Qui-Gon, locked in LSW2, is taken over in the Cantina and left as the partner: Free Play of an LSW2 level takes LSW1's Qui-Gon instead
  freeplayme   the same with Qui-Gon as the player who opens the list: he starts on an unlocked character of it
  diner    Dexter's Diner: LSW1's selves, LSW2's for those unlocked only there
  allcantina, alldiner   every character of both games unlocked, in and out many times: all kinds of them come, nobody twice, no vehicle
Nobody is there twice, nobody who is locked, and the unlock bits of both games are the same afterwards: the shops and lists read those.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_hub_guests_145.py cantina|player|freeplay|freeplayme|diner|allcantina|alldiner
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; MODE = sys.argv[1] if len(sys.argv) > 1 else 'cantina'
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
BITS2, BITS1 = 0x36ec00, S['lsw1_save_unl']                  # the save's characters of LSW2 (bit = number) and of LSW1 (bit = number - 242)
LIST, COUNT, LEVELS, SAVE = 0x24a37c, 0x25df18, 0x2523dc, 0x36e880       # what LSW2 asks (0xff7a0): its list of unlocked ones; minikit models by level
FREE = ('freeplay', 'freeplayme'); ALL = MODE.startswith('all')                                 # everybody of both games
ONLY1, ONLY2, BOTH, KEPT = (304, 242, 327, 318), (23, 97), (311, 320), (60, )
TWIN = {304: 99, 242: 1, 327: 35, 311: 3, 320: 5, 318: 57}
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-76s %s %s' % (name, 'ok' if good else 'WRONG', kw if kw else ''), flush=True)


try:
    f = C.start(); U = f.read_u32; s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    num = lambda: U(U(G(0x25bec8)))

    def name(i): return C.cstr(f, U(U(U(G(0x25bec8)) + 0x20) + i * 0x48 + 0xc), 40)
    def people():
        """(number, a player) of everybody there, read at once: the place of one who leaves is all 0, and 0 is Obi-Wan Kenobi"""
        raw = f.read(U(G(0x25c558)), min(U(G(0x25de9c)), 64) * 0xf68); return [(struct.unpack_from('<h', raw, o + 0xf22)[0], raw[o + 0x290] < 2) for o in range(0, len(raw), 0xf68) if raw[o + 0x20c] & 1]

    def unlock():
        b2, b1 = bytearray(32), bytearray(32); two = ONLY2 + KEPT[:1] + tuple(TWIN[i] for i in BOTH)
        for i in two: b2[i >> 3] |= 1 << (i & 7)
        f.write(LIST, struct.pack('<%dh' % (len(two) + 1), *two, -1)); f.write_u32(COUNT, len(two))
        mini = [s16(G(LEVELS) + 112 * k + 44) for k in range(32)]; k = next(k for k in range(32) if mini[k] >= 105); f.write(SAVE + 0x1a4 + 12 * k, bytes([1]))
        for i in ONLY1 + BOTH: b1[i - 242 >> 3] |= 1 << (i - 242 & 7)
        f.write(BITS2, bytes(b2)); f.write(BITS1, bytes(b1))
    def unlock_all():
        """everybody in the character list, LSW2's vehicles (flag 0x2000) too; returns who may come"""
        names = {name(i).lower(): i for i in range(240)}
        for i in range(242, num()):
            if s16(S['lsw1_chars_state'] + i * 0x11c + 0xec) != -1 and i not in TWIN: TWIN[i] = names[name(i)[2:].lower()]
        T = U(U(G(0x25bec8)) + 0x20); on = [i for i in range(240) if s16(S['lsw1_chars_state'] + i * 0x11c + 0xec) != -1 and i not in (0xa2, 0xa3)]
        cars = [i for i in on if U(T + i * 0x48 + 4) & 0x2000]; two = [i for i in on if i not in cars]
        u = (cars + [i for i in two if i not in TWIN.values()])[:126]
        f.write(LIST, struct.pack('<%dh' % (len(u) + 1), *u, -1)); f.write_u32(COUNT, len(u)); f.write(BITS1, b'\xff' * 16); check('the vehicles of the character list are unlocked too', len(cars) >= 10, n=len(cars)); return set(two)
    bits = lambda: (f.read(BITS2, 64), f.read(BITS1, 64), f.read(LIST, 256), U(COUNT))

    def arrive(area):
        for _ in range(1500):
            if lt.area(f) == area and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(4)
        f.wait_frames(60); return lt.area(f) == area

    def again():
        """out of the hub, by way of an LSW2 level, and into the Cantina: other guests"""
        for area in (43, 176):
            f.write_u32(C.FREEPLAY, 0); f.write_u32(lt.NEXT_LEVEL, area); f.wait_frames(60); arrive(area)
    seen, twice = set(), []

    def watch(frames, want):
        """who is there, and whether anybody is there twice (a character and his self from the other game are one)"""
        same = {b: a for a, b in TWIN.items()}; who = lambda i: same.get(i, i)
        new = 0
        for k in range(frames // 30):
            f.wait_frames(30); p = people(); n_ = len(seen); ids = [i for i, _ in p if i not in (0xa4, 0xc5, 0xa1)]      # (Mos Eisley's citizens, aliens and womp rats come in numbers)
            seen.update(i for i, pl in p if not pl); w = [who(i) for i in ids]; twice.extend(i for i in set(w) if w.count(i) > 1)
            new = k if len(seen) > n_ else new
            if want <= seen or k - new > 40: break
    two = unlock_all() if ALL else unlock(); before = bits(); EXTRA = {0x10, 0xb2, 0xa4, 0xc5, 0xa1, 10, 240, 241}   # barman, Jabba, citizens, aliens, womp rat, the parked landspeeder, Dexter, WA-7
    if ALL:
        hub = 176 if 'cantina' in MODE else 59; other = 176
        for turn in range(10):
            if hub == 59:
                for _ in range(5):
                    f.press('start', 6); f.wait_frames(60)
                    if f.menu_depth(): break
                for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
                f.press('cross'); arrive(59)
            there = lt.area(f) == hub; watch(3000, {-1}); again()
        era = {i for i in seen if i in TWIN or i in TWIN.values()}
        check('in the hub, many of both games came', there and len(era) >= 15 and len(seen - era - EXTRA) >= 5, lsw1=len(era), lsw2_only=len(seen - era - EXTRA), seen=sorted(seen))
        allowed = two | set(TWIN) | set(TWIN.values()) | (EXTRA if hub == 176 else {240, 241})
    elif MODE in FREE:
        P = lambda k: U(G(0x2498dc) + 4 * k); pid = lambda k: s16(P(k) + 0xf22); fl3 = lambda a: struct.unpack('<3f', f.read(a, 12)); txt = lambda a: f.read(a, 32).split(b'\0')[0].decode('latin-1')
        for l in range(18): f.write(0x36ea20 + 12 * l, bytes([1, 1, 1, 0, 0, 0]))         # LSW2's levels are done: Free Play is offered

        def guest(i):
            base = U(G(0x25c558)); return next((c for c in (base + k * 0xf68 for k in range(min(U(G(0x25de9c)), 64))) if U(c + 0x20c) & 1 and s16(c + 0xf22) == i), 0)

        def take(i, tries=40):
            for k in range(tries):
                c = guest(i)
                if pid(0) == i: return True
                if not c: f.wait_frames(60); continue
                q = fl3(c + 0x6c); dx, dz = [(.15, 0), (-.15, 0), (0, .15), (0, -.15)][k % 4]; f.teleport(q[0] + dx, q[1] + .05, q[2] + dz, hold=.1); f.wait_frames(4); f.press('triangle'); f.wait_frames(45)
                while f.menu_depth(): f.press('circle'); f.wait_frames(40)
            return pid(0) == i
        for turn in range(14):
            watch(3000, {99})
            if 99 in seen: break
            again()
        mate = pid(1); check('player 1 takes over Qui-Gon, who is locked in LSW2', take(99), lsw2=[name(i) for i in struct.unpack('<8h', f.read(LIST, 16)) if 0 <= i < 240])
        for _ in range(8 if MODE == 'freeplay' else 0):      # (another guest may stand nearer than the one meant)
            if pid(1) == 99 or not (take(99) and take(pid(1))): break
        if MODE == 'freeplay': check('and then his partner: Qui-Gon is the partner now', pid(1) == 99, players=[name(pid(0)), name(pid(1))])
        ar = U(lt.CUR_AREA); base = U(ar + 0x1c0); D = {txt(base + i * 0xa0): base + i * 0xa0 for i in range(U(ar + 0x1c4))}
        n = next(x for x in D if '4' in x and ('01' in x or '_1' in x)); q = U(U(D[n] + 0x60) + 8); Q = [fl3(q + 12 * k) for k in range(8)]; x, z = (sum(v[a] for v in Q[:4]) / 4 for a in (0, 2))
        ax = max(v[0] for v in Q[:4]) - min(v[0] for v in Q[:4]) > max(v[2] for v in Q[:4]) - min(v[2] for v in Q[:4])
        for sg, d in [(sg, d) for sg in (-1, 1) for d in ((0, 1), (0, -1), (1, 0), (-1, 0))] * 4:
            f.teleport(x + (0 if ax else .45 * sg), Q[0][1] + .05, z + (.45 * sg if ax else 0), hold=.3); f.wait_frames(40); f.walk(*d, 40); f.wait_frames(50)
            if f.menu_depth(): break
        STATE, IDS, ACTIVE = G(0x25d788), G(0x3839f8), G(0x3839fc); f.wait_frames(60); f.press('down'); f.wait_frames(40); f.press('cross'); f.wait_frames(150); ids = struct.unpack('<2h', f.read(IDS, 4))
        check("LSW2's character list is open, player 2 takes no part", U(STATE) == 1 and f.read(ACTIVE, 2)[1] == 0, door=n, state=U(STATE))
        free = set(struct.unpack('<%dh' % U(COUNT), f.read(LIST, 2 * U(COUNT))))
        if MODE == 'freeplay': check("Qui-Gon's place is taken by his LSW1 self", ids[1] == 304 and ids[0] != 99, chosen=[name(i) for i in ids])
        else: check('the player starts on an unlocked character, not on Qui-Gon or the partner', ids[0] in free and ids[0] != ids[1], chosen=[name(i) for i in ids])
        for _ in range(1500):
            if lt.area(f) == 176 and U(lt.NEXT_LEVEL) == 0xffffffff and _ % 15 == 0: f.press('cross')                 # the choice, then the start
            if lt.area(f) not in (176, 0, 0xffffffff) and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
            f.wait_frames(4)
        f.wait_frames(300); ps = [s16(P(k) + 0xf22) for k in range(8) if P(k) > 0x08800000]
        check("in the level: " + ("LSW1's Qui-Gon, not LSW2's" if MODE == 'freeplay' else "the player's choice, and LSW2's Qui-Gon is not there"), lt.area(f) not in (176, 0) and U(C.FREEPLAY) == 1 and (304 if MODE == 'freeplay' else ids[0]) in ps and 99 not in ps, area=lt.area(f), party=[name(i) for i in ps])
    elif MODE in ('cantina', 'player'):
        me = [s16(U(G(0x2498dc) + 4 * k) + 0xf22) for k in (0, 1)]; want = {TWIN[i] for i in ONLY1 + BOTH} | set(ONLY2)
        if MODE == 'player':                                 # the hub's pair, and in anew: they arrive as these, with their models
            be = lambda: f.write(G(0x24a4b0), struct.pack('<2i', 304, 242)); again_ = again

            def again():
                f.write_u32(C.FREEPLAY, 0); f.write_u32(lt.NEXT_LEVEL, 43); f.wait_frames(60); arrive(43); be(); f.write_u32(lt.NEXT_LEVEL, 176); f.wait_frames(60); arrive(176)
            again(); me = [s16(U(G(0x2498dc) + 4 * k) + 0xf22) for k in (0, 1)]; check("the players are LSW1's Qui-Gon and Emperor", me == [304, 242], players=[name(i) for i in me]); want -= {99, 1}
        want -= set(me)
        for turn in range(14):                               # not all of them fit in at once: in again
            watch(6000, want)
            if want <= seen: break
            again()
        check('in the Cantina', lt.area(f) == 176, players=[name(i) for i in me])
        check("everybody unlocked in either game comes in, as LSW2's self", want <= seen, missing=[name(i) for i in want - seen], seen=[name(i) for i in sorted(seen)])
        allowed = want | EXTRA | set(me) | {60, 304, 242}
        if MODE == 'player': check("LSW2's Qui-Gon and Emperor stay away from players who are LSW1's", not {99, 1} & seen)
    else:
        want = set(ONLY1) | set(BOTH) | set(ONLY2); me = []
        for turn in range(14):
            for _ in range(5):
                f.press('start', 6); f.wait_frames(60)
                if f.menu_depth(): break
            for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
            f.press('cross'); there = arrive(59)
            if not there: break
            me += [s16(U(G(0x2498dc) + 4 * k) + 0xf22) for k in (0, 1)]; watch(5000, want)
            if want <= seen: break
            again()
        check("in Dexter's Diner", there, turns=turn + 1)
        check("everybody unlocked in either game comes in, LSW1's self first", want <= seen | set(me), missing=[name(i) for i in want - seen], seen=[name(i) for i in sorted(seen)])
        allowed = want | {240, 241} | set(me)                # (of those who belong to the hubs only Dexter and WA-7 are the Diner's)
    if MODE not in FREE: check('nobody is there twice', not twice, twice=[name(i) for i in set(twice)])
    if MODE not in FREE: check('nobody else', seen <= allowed, others=[(i, name(i)) for i in seen - allowed])
    check("both games' unlock bits are as before", bits() == before)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)

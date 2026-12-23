"""Issue #200: does the computer's Yoda walk about with his lightsabre out? PASS/FAIL from memory.

LSW1 0x2b9ddc..0x2ba0d4: he has it out for the same reasons as everybody else (a fight, a script), else it is away and he
hovers. LSW2's rule "Yoda in a party slot always has it out" (PSP 0x1b1ee8) must not count in the Diner or LSW1's levels.
  diner  the Diner: a Yoda guest is tagged, then the party member, which leaves Yoda to the computer in the party slot
  level  Kashyyyk_A: Yoda is player 1 and tags his partner
  dooku  Dooku_C, the Count Dooku fight: there LSW1 never lets him hover by himself (0x2ba010, area 0x51). Dooku is taken
         out of play, or Yoda would have his sabre out for the fight and not hover for that reason; with it away he must stay on
         his feet
Then the player walks about and stands; every 5 frames: his sabre (+0xc64, +0xd6a), hover (+0xd69), distance to the player.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_yoda_200.py diner|level|dooku
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; MODE = sys.argv[1] if len(sys.argv) > 1 else 'diner'
AREA = 312 if MODE == 'dooku' else 282
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
P1, P2 = G(0x2498dc), G(0x2498e0)
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    u8 = lambda a: f.read(a, 1)[0]
    fl3 = lambda a: struct.unpack('<3f', f.read(a, 12))
    dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(fl3(a + 0x6c), fl3(b + 0x6c))) ** .5

    def wait_area(area):
        for k in range(1200):
            if lt.area(f) == area and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: return True
            f.wait_frames(5)
        return False

    def tag(c, tries=32):
        """player 1 takes over c with triangle, from beside it"""
        for k in range(tries):
            if U(P1) == c: return True
            dx, dz = [(0.15, 0), (-0.15, 0), (0, 0.15), (0, -0.15)][k % 4]
            q = fl3(c + 0x6c); f.teleport(q[0] + dx, q[1] + 0.05, q[2] + dz, hold=0.1); f.wait_frames(4)
            f.press('triangle')
            for _ in range(12):                              # the swap takes a moment; a second press would undo it
                f.wait_frames(5)
                if U(P1) == c: break
            for b in ('circle', 'start', 'circle', 'start'):     # beside the counter triangle opens the shop: close it
                if not f.menu_depth(): break
                f.press(b); f.wait_frames(40)
        return U(P1) == c

    if MODE == 'diner':
        tab = U(U(G(0x25bec8)) + 0x20)
        yid = next(i for i in range(U(U(G(0x25bec8)))) if C.cstr(f, U(tab + i * 0x48 + 0xc), 24).lower() == 'l1yoda')
        a = S['lsw1_save_bought'] + ((yid - 242) >> 3); f.write(a, bytes([u8(a) | (1 << ((yid - 242) & 7))]))   # bought: a guest
        for _ in range(5):
            f.press('start', 6); f.wait_frames(60)
            if f.menu_depth(): break
        for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
        f.press('cross'); check('in the Diner', wait_area(59), area=lt.area(f)); f.wait_frames(300)
        base, n = U(G(0x25c558)), U(G(0x25de9c))
        y = next((base + i * 0xf68 for i in range(min(n, 64)) if U(base + i * 0xf68 + 0x20c) & 1 and s16(base + i * 0xf68 + 0xf22) == yid), 0)
        check('a Yoda guest', y); check('player 1 takes over Yoda', y and tag(y), menu=f.menu_depth())
    else:
        lv = next(l for l in C.man['levels'] if AREA in l['areas'])
        for k in range(900):
            if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
            if lt.area(f) == AREA: break
            f.wait_frames(5)
        for k in range(12):
            if U(G(0x25c49c)) != 1 and k > 1: break
            f.press('start'); f.wait_frames(30)
        check('in the area', wait_area(AREA), area=lt.area(f)); f.wait_frames(240); y = U(P1)
        for k in range(40):                                  # his intro cuts hold him: wait until the stick moves him
            a0 = fl3(U(P1) + 0x6c); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20); a1 = fl3(U(P1) + 0x6c)
            if abs(a1[0] - a0[0]) + abs(a1[2] - a0[2]) > 0.01: break
            if k % 4 == 3: f.press('start'); f.wait_frames(30)
        if MODE == 'dooku':                                  # Obi-Wan and Anakin start the fight, Yoda waits outside the party
            base, n = U(G(0x25c558)), U(G(0x25de9c)); C_ = [base + i * 0xf68 for i in range(min(n, 64)) if U(base + i * 0xf68 + 0x20c) & 1]
            y = next((c for c in C_ if s16(c + 0xf64) == 5), 0); DOOKU = next((c for c in C_ if s16(c + 0xf22) == 98), 0)
            check('Yoda and Count Dooku', y and DOOKU)
            # his script (party.scp) keeps him still until the message ActivateYoda, which Dooku's sends later in the fight. A
            # message is a script variable: found by its name (0xdd17c: name +8, value f32 +0x28)
            ctx = U(G(0x25c06c)); v = U(ctx + 0x10)
            for _ in range(200):
                if v < 0x08800000 or C.cstr(f, v + 8, 32) == 'ActivateYoda': break
                v = U(v)
            check('the message ActivateYoda', v > 0x08800000)
            if v > 0x08800000: f.write(v + 0x28, struct.pack('<f', 1.0))
            f.wait_frames(120); check('player 1 takes over Yoda', y and tag(y))
            f.write_u32(DOOKU + 0x20c, U(DOOKU + 0x20c) & ~1); f.wait_frames(240)
        check('Yoda is there', s16(y + 0xf64) == 5)
    slot_of = lambda: struct.unpack('b', f.read(y + 0x290, 1))[0]
    for _ in range(4):                                       # another guest may stand nearer than the one meant: again
        if U(P1) != y: tag(y)
        mate = next((p for p in (U(P1 + 4 * i) for i in range(1, 8)) if p > 0x08800000 and p != y), 0)
        if mate and tag(mate) and slot_of() != -1: break
    check('he tags the party member', mate and U(P1) == mate, slots=[hex(U(P1 + 4 * i)) for i in range(4)])
    slot = slot_of()
    check('Yoda is in the party, driven by the computer', slot != -1 and not U(y + 0x20c) & 0x80, slot=slot)
    p = U(P1); f.release_all(); f.wait_frames(120); rows = []
    for x, yy, frames in [(1, 0, 90), (0, 0, 180), (-1, 0, 90), (0, 0, 180), (0, 1, 90), (0, 0, 180), (0, -1, 90), (0, 0, 180)]:
        f.stick(x, yy)
        for _ in range(frames // 5):
            f.wait_frames(5)
            rows.append((f.read_f32(y + 0xc64), u8(y + 0xd6a), u8(y + 0xd69), struct.unpack('b', f.read(y + 0xd7d, 1))[0], s16(y + 0x4e),
                         round(dist(y, p), 2), U(y + 0x378) != 0, U(y + 0xdcc) & 4))
    f.release_all(); n = len(rows)
    out = sum(r[0] > 0.5 for r in rows); hov = sum(r[2] == 1 for r in rows)
    acts = {}
    for r in rows: acts[r[4]] = acts.get(r[4], 0) + 1
    print('  samples %d: sabre out %d, hovering %d, with an opponent %d, script keeps it out %d; actions %s; distance %.2f..%.2f'
          % (n, out, hov, sum(r[6] for r in rows), sum(r[7] != 0 for r in rows), acts, min(r[5] for r in rows), max(r[5] for r in rows)), flush=True)
    check('his sabre is away (at least 9 samples of 10)', out <= n // 10, out=out, of=n)
    if MODE == 'dooku': check('and he never hovers by himself', hov == 0, hovering=hov, of=n)
    else: check('he hovers (at least 8 samples of 10)', hov >= n * 8 // 10, hovering=hov, of=n)
    far = 6 if MODE == 'dooku' else 3                        # the script there follows at more of a distance
    check('he keeps up with the player', sum(r[5] < far for r in rows) >= n * 8 // 10, near=sum(r[5] < far for r in rows), of=n)
    other = next((p for p in (U(P1 + 4 * i) for i in range(8)) if p > 0x08800000 and p != y), 0); top = 0.0
    # an opponent alone (+0x378), not attacking him. The engine clears the field each frame, so reading it back proves nothing;
    # that it counts: the same writes draw the sabre in a level, and in the Diner without lsw1_crowd_weapon
    for _ in range(60):
        f.write_u32(y + 0x378, other); f.wait_frames(2); top = max(top, f.read_f32(y + 0xc64))
    f.write_u32(y + 0x378, 0)
    if MODE == 'diner': check('an opponent alone: stays away in the Diner (LSW1 0x2b9e28)', top == 0, sabre=top)
    else: check('an opponent alone: drawn in a level', top == 1.0, sabre=top)
    f.wait_frames(300)
    f.write_u32(y + 0xdcc, U(y + 0xdcc) | 4); f.wait_frames(150)      # what a script's KeepWeaponOut sets
    check('told to keep it out: drawn, no hovering', f.read_f32(y + 0xc64) > 0.5 and u8(y + 0xd69) != 1, sabre=f.read_f32(y + 0xc64), hover=u8(y + 0xd69))
    f.write_u32(y + 0xdcc, U(y + 0xdcc) & ~4)
    for k in range(120):                                     # put away, then hoverup, then he hovers
        f.wait_frames(5)
        if f.read_f32(y + 0xc64) == 0 and (u8(y + 0xd69) == 1 or MODE == 'dooku' and k > 60): break
    f.wait_frames(120)                                       # and stays so
    want = 0 if MODE == 'dooku' else 1
    check('told no longer: away again, ' + ('hovering' if want else 'on his feet'), f.read_f32(y + 0xc64) < 0.5 and u8(y + 0xd69) == want, sabre=f.read_f32(y + 0xc64), hover=u8(y + 0xd69), after=5 * k)
    if MODE == 'dooku':                                      # control: with the exception's area number changed he does hover
        at = G(S['lsw1_yoda_ai']); code = struct.unpack('<160I', f.read(at, 640))
        hit = [i for i, w in enumerate(code) if w & 0xffff == 312 and w >> 26 in (8, 9, 13, 14)]      # addi(u) / ori / xori with 312
        for i in hit: f.write_u32(at + 4 * i, code[i] + 1000)
        for k in range(120):
            f.wait_frames(5)
            if u8(y + 0xd69) == 1: break
        check('control: without the exception he hovers', len(hit) == 1 and u8(y + 0xd69) == 1, hover=u8(y + 0xd69), patched=len(hit))
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)

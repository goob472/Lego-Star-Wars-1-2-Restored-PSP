"""Issue #63: LSW2's own Cantina brawl, as LSW2 has it, and the area numbers LSW2's code tests (post_areaid.py).

The damage function 0x137694 skips its side rules in LSW2's hub (area 0xb0) by testing the area record's "behaves as"
copy of the area number (post_areaid.py; lsw1_areaid.c writes it). It was kept in words the engine clears after the set-up
(+0x1158 / +0x115c), so the Cantina read area 0 there: a player's blow on a patron did nothing, as did every other test
post_areaid.py moved (LSW1's Darth Maul / Dooku / Vader included).
  area words : in the Cantina the record's copy is 176 / 28; in LSW1's Darth Maul intro (area 303, level 50) 177 / 29;
  blows      : player 1's sword swings (hit kind 0x4c through the test hook, lsw1_flow.c) on patrons deal damage after the
               side rules (0x137c54), a patron takes "TakenHitFromPlayer" (0x137cb4) and one is broken (gone from its
               slot right after the blow: LSW2 breaks a hit patron whatever its health byte reads);
  brawl      : the patrons' blows land on player 1 with damage.
usage: python cantina_brawl.py"""
import os, sys, json
import time as rt
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("def s(a")])
CHARS, NCHARS, STRIDE, B = 0x25c558, 0x25de9c, 0xf68, 0x08804000
A_AREA, A_LEVEL = 0x12ec, 0x12f0
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-44s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def s16(a): return int.from_bytes(f.read(a, 2), 'little', signed=True)
def chars():
    base, n = f.read_u32(CHARS), f.read_u32(NCHARS)
    return [base + i * STRIDE for i in range(min(n, 64)) if base and f.read_u32(base + i * STRIDE + 0x20c) & 1]
def cid(c): return s16(c + 0xf22)
def hp(c): return f.read(c + 0xf35, 1)[0]
def players(): return [f.read_u32(0x2498dc + 4 * k) for k in range(8)]
def jedi(c): return f.read_u32(f.read_u32(c + 0x64) + 4) & 8 != 0
def patron(c): return f.read(c + 0x290, 1)[0] == 0xff and c not in players()


def log(secs, arm=None):
    """damage after the side rules (0x137c54: attacker s4, victim s0, damage s2, the victim's health) and the victims
    that took "TakenHitFromPlayer" (0x137cb4) for secs of real time; arm() runs once the breakpoints are set"""
    dmg, react = [], []
    f.pausing = True
    for a in (0x137c54, 0x137cb4): f.call('cpu.breakpoint.add', address=B + a, enabled=True)
    rt.sleep(0.3)                                  # the JIT applies new breakpoints at its next block check: arm after that
    if arm: arm()
    t0 = rt.time(); f.ws.settimeout(1)
    while rt.time() - t0 < secs:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        if m.get('pc') == B + 0x137c54:
            d = g['s2'] - (1 << 32) if g['s2'] >> 31 else g['s2']; dmg.append((g['s4'], g['s0'], d, f.read(g['s0'] + 0xf35, 1)[0]))
        else: react.append(g['s0'])
        f._send('cpu.resume', {})
    for a in (0x137c54, 0x137cb4): f.call('cpu.breakpoint.remove', address=B + a)
    f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    return dmg, react


try:
    ar = f.read_u32(lt.CUR_AREA)
    w = (f.read_u32(ar + 0x11c), f.read_u32(ar + 0x120), f.read_u32(ar + A_AREA), f.read_u32(ar + A_LEVEL))
    check('Cantina: area words', w[0] == 176 and w[2:] == w[:2], area_level_as=w)
    f.wait_frames(300)
    p1 = f.read_u32(0x2498dc); f.write_u32(S['lsw1_test_hit_kind'], 0x4c)
    hurt, broke, reacted, on_p1, tries = [], [], [], [], []
    for k in range(6):
        pick = sorted((c for c in chars() if patron(c) and not jedi(c) and cid(c) not in hurt), key=lambda c: -hp(c))
        if not pick: f.wait_frames(120); continue
        c = pick[0]; id_ = cid(c); x, y, z = (f.read_f32(c + o) for o in (0x6c, 0x70, 0x74))
        f.teleport(x + 0.6, y + 0.05, z, hold=0.3); f.wait_frames(20)     # beside it, as in play: the brawl comes to player 1
        dmg, react = log(2.5, lambda: (f.write_u32(S['lsw1_test_hit_by'], p1), f.write_u32(S['lsw1_test_hit'], c)))
        mine = [(d, h) for a, v, d, h in dmg if a == p1 and v == c]
        if any(d > 0 for d, h in mine): hurt.append(id_)
        if c in react: reacted.append(id_)
        on_p1 += [(cid(a) if a else 0, d) for a, v, d, h in dmg if v == p1 and a != p1]
        gone = cid(c) != id_ or c not in chars() or f.read(c + 0x29b, 1)[0]
        if gone and any(d > 0 for d, h in mine): broke.append(id_)     # broken by that blow (a walk out takes longer)
        tries.append((id_, [d for d, h in mine], 'gone' if gone else hp(c)))
        if hurt and broke and reacted and any(d > 0 for a, d in on_p1): break
    check("player 1's blows hurt patrons", len(hurt) > 0, patrons=hurt, tried=tries)
    check('a patron is broken by a blow', len(broke) > 0, patrons=broke)
    check('patrons take TakenHitFromPlayer', len(reacted) > 0, patrons=reacted)
    check("the brawl's blows hurt player 1", any(d > 0 for a, d in on_p1), hits=on_p1[:8])
    aid = C.AREA['l1darthmaul_intro']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
    lt.wait_area(f, aid, 150, presses_max=0); f.wait_frames(240); ar = f.read_u32(lt.CUR_AREA)
    w = (f.read_u32(ar + 0x11c), f.read_u32(ar + 0x120), f.read_u32(ar + A_AREA), f.read_u32(ar + A_LEVEL))
    check('LSW1 Darth Maul intro: area words', w == (303, 50, 177, 29), area_level_as=w)
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

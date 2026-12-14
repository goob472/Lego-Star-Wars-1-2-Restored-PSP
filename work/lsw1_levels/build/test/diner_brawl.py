"""Issue #43: the Diner's guests behave as the Cantina's patrons when hit (lsw1_crowd.c hit hooks + the Cantina's states
in the Diner's party.scp, hub_ambient.py); Dexter, WA-7 and player 2's bot are left out.

Hits are real: the port's test hook (lsw1_test_hit / _by / _kind, lsw1_flow.c) calls the damage function 0x137694 with
player 1 as the attacker and the hit kind of player 1's sword swing (0x4c), as a swing does. Script states are read
from the character's AI block (the pointer to the current state's name); calls are logged with breakpoints.
  guests    : (not Jedi: Jedi block the hit, type flag 8, as in the Cantina) lose health from swings, react as in the
              Cantina (0x137cb4 reached: the script's "TakenHitFromPlayer"), and one is destroyed;
  Dexter    : no damage;   WA-7: no damage;   player 2's bot (AI-driven player slot): never in a brawl state (its
              damage rules are the Diner's own, unchanged);
  after     : 25 s after the blows no character is still on side "goodiebaddie" (+0x208 0x10000) and the bot deals no
              blow for 8 s (reopened #43: it kept attacking guests left hostile).
Before the fix: guests' health never moves and nobody reacts.
usage: python diner_brawl.py"""
import os, sys, json
import time as rt
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
CHARS, NCHARS, STRIDE = 0x25c558, 0x25de9c, 0xf68
DEXTER, WA7 = 240, 241
STATES = ('TakenHitFromPlayer', 'EnterBrawl', 'GeneralEnterBrawl', 'NeutralEnterBrawl', 'Brawl', 'FightBack', 'Restart',
          'Base', 'PartyUpdate', 'NormalUpdate', 'Kill')
BRAWL = {'TakenHitFromPlayer', 'EnterBrawl', 'GeneralEnterBrawl', 'NeutralEnterBrawl', 'Brawl', 'FightBack'}
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-38s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def s16(a): return int.from_bytes(f.read(a, 2), 'little', signed=True)
def chars():
    base, n = f.read_u32(CHARS), f.read_u32(NCHARS)
    return [base + i * STRIDE for i in range(min(n, 64)) if base and f.read_u32(base + i * STRIDE + 0x20c) & 1]
def cid(c): return s16(c + 0xf22)
def hp(c): return f.read(c + 0xf35, 1)[0]
def dead(c): return f.read(c + 0x29b, 1)[0] != 0
def gone(c, id_): return c not in chars() or cid(c) != id_ or dead(c)
def players(): return [f.read_u32(0x2498dc + 4 * k) for k in range(8)]
def jedi(c): return f.read_u32(f.read_u32(c + 0x64) + 4) & 8 != 0
def is_guest(c):
    return cid(c) not in (DEXTER, WA7) and f.read(c + 0x290, 1)[0] == 0xff and f.read(c + 0x3c0, 1)[0] == 0xff and c not in players()


def state(c):
    """name of the AI's current state (as crowd.py reads it: (char +0x2b8 +0x10) -> +0x18)"""
    st = f.read_u32(c + 0x2b8 + 0x10)
    return C.cstr(f, f.read_u32(st + 0x18), 24) if 0x08800000 < st < 0x0c000000 else None


REACT = []   # victims whose script took "TakenHitFromPlayer": 0x137cb4 (jal 0xd2ccc) runs only after that state change


def attacks(secs, arm=None):
    """(attacker, victim) pairs of every call of the damage function 0x137694 in secs of real time; arm() runs once
    the breakpoints are set (a blow armed before could be dealt before the log starts). Also logs into REACT the
    victim (s0) each time 0x137cb4 runs (the call after the victim's script took "TakenHitFromPlayer")"""
    B = 0x08804000; out = []
    f.pausing = True; f.call('cpu.breakpoint.add', address=B + 0x137694, enabled=True); f.call('cpu.breakpoint.add', address=B + 0x137cb4, enabled=True)
    rt.sleep(0.3)                                  # the JIT applies new breakpoints at its next block check: arm after that
    if arm: arm()
    t0 = rt.time(); f.ws.settimeout(1)
    while rt.time() - t0 < secs:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        r = f.call('cpu.getAllRegs'); g_ = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        if m.get('pc') == B + 0x137694: out.append((g_['a0'], g_['a1']))
        elif m.get('pc') == B + 0x137cb4: REACT.append(g_['s0'])
        f._send('cpu.resume', {})
    f.call('cpu.breakpoint.remove', address=B + 0x137694); f.call('cpu.breakpoint.remove', address=B + 0x137cb4); f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    return out


def hit(c, n=1, gap=60):
    """n blows from player 1, gap frames apart (a character hit is briefly invulnerable, +0xed0)"""
    for _ in range(n):
        f.write_u32(S['lsw1_test_hit_by'], f.read_u32(0x2498dc)); f.write_u32(S['lsw1_test_hit'], c); f.wait_frames(gap)


def beside(c):
    """player 1 next to the character (as in play: the Cantina's fight back lasts 2 s)"""
    x, y, z = (f.read_f32(c + o) for o in (0x6c, 0x70, 0x74)); f.teleport(x + 0.6, y + 0.05, z, hold=0.3); f.wait_frames(20)


try:
    a = S['lsw1_save_unl']                         # characters unlocked: the crowd only uses unlocked ones
    for k in range(8): f.write_u32(a + 4 * k, 0xffffffff)
    for k in range(5):
        f.press('start', 6); f.wait_frames(60)
        if f.menu_depth(): break
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); t0 = time.time()
    while time.time() - t0 < 90 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(4)
    check('into the Diner', lt.area(f) == 59, area=lt.area(f))
    home = [f.read_f32(f.player() + o) for o in (0x6c, 0x70, 0x74)]   # the main room (Dexter and WA-7 are there only)
    sturdy = lambda: [c for c in chars() if is_guest(c) and not jedi(c) and hp(c) >= 2]
    t0 = time.time(); g = []
    while time.time() - t0 < 240 and not g: f.wait_frames(60); g = sturdy()
    check('a guest (not a Jedi, health >= 2) in the room', len(g) > 0, ids=[(cid(c), hp(c)) for c in g])
    p2 = f.read_u32(0x2498e0); bot = p2 if p2 > 0x08800000 and not (f.read_u32(p2 + 0x20c) & 0x80) else 0
    dx = [c for c in chars() if cid(c) == DEXTER]; wa = [c for c in chars() if cid(c) == WA7]
    p1 = f.read_u32(0x2498dc)
    blow = lambda c: attacks(1.5, lambda: (f.write_u32(S['lsw1_test_hit_by'], p1), f.write_u32(S['lsw1_test_hit'], c)))
    # Every blow below is a sword swing of player 1's: hit kind 0x4c, as the swing calls the damage function (0x138850,
    # logged at 0x138a48). The kind matters: the Diner's side rules cancel kind 4 on a spawned character (+0x208 0x400),
    # so a blow of the attacker's default kind went through even before the fix. Pressing the attack button lands only
    # with exact placement in the emulator (the Diner's camera turns the stick), so the swing is dealt through the hook.
    f.write_u32(S['lsw1_test_hit_kind'], 0x4c)
    # A session of blows from player 1 on up to four guests (up to 8 each, 1.5 s apart): guests walk off, Jedi block and the
    # brawl hits them too, so each effect is counted over the session. Damage and destruction count only for the guest
    # under player 1's blow; "TakenHitFromPlayer": 0x137cb4 reached with the guest as the victim.
    hurt, react, broke, tries, on_p1, on_bot = [], [], [], [], 0, 0
    staff = []
    done_ = set()
    for k in range(4):                                # guests walk off: a fresh one from the room each time
        pick = [x for x in g if x in chars() and cid(x) not in done_] + \
               sorted((x for x in chars() if is_guest(x) and not jedi(x) and cid(x) not in done_), key=lambda x: -hp(x))
        t0 = time.time()
        while not pick and time.time() - t0 < 30:
            f.wait_frames(60); pick = [x for x in chars() if is_guest(x) and not jedi(x) and cid(x) not in done_]
        if not pick: break
        c = pick[0]; id_ = cid(c); done_.add(id_); hps = [hp(c)]; guests = {x for x in chars() if is_guest(x)}
        for n in range(8):
            if cid(c) != id_ or c not in chars(): hps.append('left'); break
            last = hp(c); del REACT[:]; beside(c); at = blow(c); got = any(a == p1 and v == c for a, v in at)
            on_p1 += sum(1 for a, v in at if a in guests and v == p1); on_bot += sum(1 for a, v in at if a in guests and v == bot)
            staff += [(n, cid(v), hex(a)) for a, v in at if v in dx + wa]
            if c in REACT: react.append(id_)
            if cid(c) != id_ or c not in chars():         # removed right after player 1's blow at health 1, after blows that
                if got and last == 1 and id_ in hurt: broke.append(id_); hps.append('removed by the blow')   # lowered it
                else: hps.append('left')
                break
            h = hp(c); hps.append(h)
            if got and (h < last or dead(c)): hurt.append(id_)
            if dead(c) or h == 0: broke.append(id_); break
            if got and last == 1 and h > last and id_ in hurt: broke.append(id_); break   # broken at 1, rebuilt in its slot
        tries.append((id_, hps))
        if hurt and react and broke: break
    check('guests lose health from blows', len(hurt) > 0, guests=sorted(set(hurt)), tried=tries)
    check('guests react as in the Cantina (TakenHitFromPlayer)', len(react) > 0, guests=sorted(set(react)), guest_hits_on_p1=on_p1, guest_hits_on_bot=on_bot)
    check('a guest is destroyed by the blows', len(broke) > 0, guests=broke)
    print('  hits on Dexter / WA-7 during the session:', staff[:10], flush=True)
    if bot:
        bs = []
        for _ in range(10): f.wait_frames(15); bs.append(state(bot))
        check('bot never in a brawl state', not any(x in BRAWL for x in bs), states=sorted(set(map(str, bs))))
    # After the brawl (#43, reopened): a brawl lasts 10-15 s (GeneralEnterBrawl / NeutralEnterBrawl timer), then Brawl ends
    # in Restart, which puts the guest's own side back (SetSide "default"; 0x1cb428). Before, a neutral guest stayed on
    # side "goodiebaddie" (+0x208 bit 0x10000, hostile to the players), and player 2's bot went on attacking it.
    f.teleport(*home, hold=0.3); f.wait_frames(60 * 25)
    hostile = [(cid(c), state(c)) for c in chars() if f.read_u32(c + 0x208) & 0x10000]
    check('after the brawl: nobody left hostile', not hostile, guests=hostile)
    if bot:
        at = attacks(8)
        check("after the brawl: player 2's bot attacks nobody", not any(a == bot for a, v in at),
              victims=sorted({cid(v) for a, v in at if a == bot}))
    # Entering another room of the Diner (a blow beside a guest there) clears the room's characters, Dexter and WA-7
    # included, and only the main room has them (lsw1_crowd.c room_change, as LSW1): back to it, then find them again.
    f.teleport(*home, hold=0.3)
    for _ in range(20):       # again (slots are reused), waiting up to 10 s for both
        dx = [c for c in chars() if cid(c) == DEXTER]; wa = [c for c in chars() if cid(c) == WA7]
        if dx and wa: break
        f.wait_frames(30)
    for name, lst in (('Dexter', dx), ('WA-7', wa), ("player 2's bot", [bot] if bot else [])):
        if not lst: check('%s present' % name, False); continue
        c = lst[0]; i0 = cid(c); h0 = hp(c); s0 = state(c); hit(c, 3)
        if cid(c) != i0: check('%s stays in its slot' % name, False, id=(i0, cid(c))); continue
        if c == bot:      # the Diner's own rules for the party member (unchanged by #43): only its script is checked here (a
                          # brawl's blows may have knocked it out: the guests' blows can still land on it while they fight)
            check("player 2's bot: no brawl state", state(c) not in BRAWL, hp=(h0, hp(c)), state=(s0, state(c)))
        else:
            check('%s takes no damage' % name, hp(c) == h0 and not dead(c), hp=(h0, hp(c)), state=(s0, state(c)))
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

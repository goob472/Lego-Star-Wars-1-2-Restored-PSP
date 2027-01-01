"""Issue #69: in the Diner no guest takes a player as its opponent, so player 2's bot is never threatened and never fires.

LSW1's opponent scan (0x2b88b8) never makes a character hostile to a player in its Diner (area 123; 0x2b8a40, 0x2b8ce4),
so the "baddie" guests (Battle Droids: side word 0x443) never target the party member, and its GenericDefend
(`GotOpponent == 1 and OpponentIsAThreat == 1`) never starts. Before the fix the
PSP scan paired them: the bot took a Battle Droid as its opponent, the droid took the bot or player 1, and the party
script's GenericDefend made the bot fire right after arriving.
Steps: new game in the Cantina, every character unlocked (the crowd only uses unlocked ones), the Diner through the
pause menu; a few guests are made "baddies" (side word bit 0x1, as
a Battle Droid's); then for 12 s: every 0.5 s the opponents (char +0x378 = AI +0xc0) of everybody, and for 4 s the
blaster bolts fired (0x1db210, a0 = owner).
PASS: no guest ever has a player as its opponent, no player ever has the threat bit (AI +0x1c8 bit 0x800, char +0x480),
the bot fires no bolt.
usage: python diner_opponents.py"""
import os, sys, json
import time as rt
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("def obs():")])
B, CHARS, NCHARS, STRIDE = 0x08804000, 0x25c558, 0x25de9c, 0xf68
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-50s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def s16(a): return int.from_bytes(f.read(a, 2), 'little', signed=True)
def chars():
    base, n = f.read_u32(CHARS), f.read_u32(NCHARS)
    return [base + i * STRIDE for i in range(min(n, 64)) if base and f.read_u32(base + i * STRIDE + 0x20c) & 1]
def players(): return [p for p in (f.read_u32(0x2498dc + 4 * k) for k in range(8)) if p]
def is_player(c): return c in players()      # (not by +0x290: the place of a guest who has just left is all 0)


def bolts(secs):
    out = []; f.pausing = True; f.call('cpu.breakpoint.add', address=B + 0x1db210, enabled=True); rt.sleep(0.3)
    t0 = rt.time(); f.ws.settimeout(1)
    while rt.time() - t0 < secs and len(out) < 60:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        out.append(g['a0']); f._send('cpu.resume', {})
    f.call('cpu.breakpoint.remove', address=B + 0x1db210)
    for k in range(20):         # a hit can still be queued from the last resume: let the CPU run before leaving pause mode
        try:
            while True: f.ws.recv()
        except Exception: pass
        if not f.call('cpu.status').get('stepping'): break
        f._send('cpu.resume', {}); rt.sleep(0.2)
    f.ws.settimeout(10); f.pausing = False
    return out


try:
    for k in range(8): f.write_u32(S['lsw1_save_unl'] + 4 * k, 0xffffffff)
    enter()
    check('in the Diner', lt.area(f) == 59, area=lt.area(f))
    pl = players(); bot = pl[1] if len(pl) > 1 else 0
    check('player 2 is AI-driven', bot and not f.read_u32(bot + 0x20c) & 0x80, bot=hex(bot))
    bad_p, bad_g, made, n = [], [], set(), 0
    t0 = rt.time()
    while rt.time() - t0 < 12:
        for c in chars():
            if not is_player(c) and s16(c + 0xf22) not in (240, 241) and len(made) < 4 and c not in made:
                f.write_u32(c + 0x208, f.read_u32(c + 0x208) | 1); made.add(c)        # a "baddie" guest, as a Battle Droid
            o = f.read_u32(c + 0x378)
            if is_player(c):
                if f.read_u32(c + 0x480) & 0x800: bad_p.append((s16(c + 0xf22), s16(o + 0xf22) if o > 0x08800000 else 0))
            elif o > 0x08800000 and is_player(o): bad_g.append((s16(c + 0xf22), s16(o + 0xf22)))
        n += 1; f.wait_frames(30)
    check('baddie guests there', len(made) > 0, made=len(made))
    check('no guest has a player as opponent', not bad_g, seen=sorted(set(bad_g))[:6], polls=n)
    check('no player is threatened (threat bit 0x800)', not bad_p, seen=sorted(set(bad_p))[:6])
    bl = bolts(4)
    check("player 2's bot fires no bolt", bot and bl.count(bot) == 0, bot_bolts=bl.count(bot), all_bolts=len(bl))
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

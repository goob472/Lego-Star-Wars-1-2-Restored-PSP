"""Issues #38 and #137: the pause screen's counters in Dexter's Diner: the stud total alone, as LSW1's Diner.

The HUD draw 0x142f40 calls the gold brick counter 0x14ee14 (hub level number), the minikit count 0x1def28 (level
record with minikits) and the True Jedi bar 0x13f444 behind the stud total (level record with a stud target). The
Diner is loaded under a real level's record, so it drew all three; LSW1 has no gold bricks, and its Diner shows the
stud total with no meter. Counted with execution breakpoints for about 3 s each while the pause menu is open:
  Cantina pause : gold bricks drawn, minikits and True Jedi bar not (LSW2's own hub: unchanged);
  Diner pause   : none of the three;
  LSW1 chapter pause (Invasion of Naboo, from its Diner door): minikits drawn, gold bricks not (the bar as the game
  draws it: the HUD leaves it off while a chapter is paused).
FIX=0 writes lsw1_dinerpause_on = 0 (the state before #137): the Diner pause then draws the gold bricks and the bar.
usage: python pause_counters.py"""
import os, sys, json
import time as rt
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
B = 0x08804000
GOLD, MINIKIT, BAR = 0x14ee14, 0x1def28, 0x13f444
res = []


def check(n, ok, **kw):
    res.append(bool(ok)); print('%-34s %s %s' % (n, 'ok' if ok else 'WRONG', kw), flush=True)


def settled(cond, secs=120):
    t0 = time.time()
    while time.time() - t0 < secs and not (cond() and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(4)


def pause():
    for _ in range(5):                               # the pause press is sometimes eaten right after a load
        f.press('start', 6); f.wait_frames(60)
        if f.menu_depth(): return True
    return False


def unpause():
    f.press('start', 6); f.wait_frames(60)


def calls(secs=3.0):
    """execution breakpoints on both counter draws: how often each runs in secs of real time (the game is paused)"""
    n = {GOLD: 0, MINIKIT: 0, BAR: 0}
    f.pausing = True
    for a in n: f.call('cpu.breakpoint.add', address=B + a, enabled=True)
    t0 = rt.time(); f.ws.settimeout(1)
    while rt.time() - t0 < secs:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        pc = m.get('pc', 0) - B
        if pc in n: n[pc] += 1
        f._send('cpu.resume', {})
    for a in n: f.call('cpu.breakpoint.remove', address=B + a)
    f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    return dict(gold=n[GOLD], minikit=n[MINIKIT], bar=n[BAR])


FIX = os.environ.get('FIX', '1') != '0'          # FIX=0: the #137 part off (the #38 state: gold bricks and the bar)
if not FIX: f.write_u32(B + S['lsw1_dinerpause_on'], 0)
try:
    for l in [32, 33, 34, 35, 36, 50, 37, 38, 39, 40, 51, 41, 42, 43, 44, 45, 52]: f.write(REC(l), bytes([1, 1, 1, 0, 0, 7]))
    check('Cantina pause open', pause(), area=lt.area(f))
    c = calls(); check('Cantina: gold bricks only', c['gold'] > 0 and c['minikit'] == 0 and c['bar'] == 0, **c)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); settled(lambda: lt.area(f) == 59, 120)
    check('into the Diner', lt.area(f) == 59, area=lt.area(f))
    check('Diner pause open', pause())
    c = calls()
    if FIX: check('Diner: no gold bricks, minikits, bar', c['gold'] == 0 and c['minikit'] == 0 and c['bar'] == 0, **c)
    else: check('FIX=0 Diner: gold bricks and bar', c['gold'] > 0 and c['minikit'] == 0 and c['bar'] > 0, **c)
    unpause()
    P = door('door_to_E1_02'); x = sum(p[0] for p in P[:4]) / 4; z = sum(p[2] for p in P[:4]) / 4
    xs = [p[0] for p in P[:4]]; zs = [p[2] for p in P[:4]]; ax = max(xs) - min(xs) > max(zs) - min(zs)
    for sg in (-1, 1):
        for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            f.teleport(x + (0 if ax else .45 * sg), P[0][1] + .05, z + (.45 * sg if ax else 0), hold=.3); f.wait_frames(50); f.walk(*d, 70); f.wait_frames(60)
            if f.menu_depth(): break
        if f.menu_depth(): break
    f.wait_frames(90); f.press('up'); f.wait_frames(20); f.press('cross', 6)   # Replay Story
    settled(lambda: lt.area(f) not in (59, -1, 0), 150)
    cut = {x['id'] for x in C.man['areas'] if x['flags'] & 0x20}      # the chapter's opening crawl and cutscene areas
    for _ in range(60):                              # (Gungan_Intro2) play first: skip them to the first playable area
        if f.read_u32(B + 0x25c49c) != 1 and lt.area(f) not in cut | {59, -1, 0} and f.player() > 0x08800000 \
                and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: break
        f.press('start', 6); f.wait_frames(60)
    f.wait_frames(300)
    check('chapter started', lt.area(f) not in (59, -1, 0), area=lt.area(f))
    check('chapter pause open', pause())
    c = calls(); check('chapter: minikits, no gold bricks', c['minikit'] > 0 and c['gold'] == 0, **c)   # bar: as the game draws it
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

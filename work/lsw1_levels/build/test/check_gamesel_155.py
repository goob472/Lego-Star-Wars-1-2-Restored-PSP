"""Issue #155: picking LSW1 on the title's game select loads Dexter's Diner first, with no Cantina in between. PASS/FAIL
from memory.

New Game -> the game select (src/lsw1_gamesel.c) -> LSW1. From the confirm on, every few frames: the current area
(the engine's number gp-0x644c, 0x25c41c; the area record's +0x11c is 0 while it loads) and the next one (0x25c420). PASS: no area other than the title (194) and the Diner (59) is entered or
asked for, the Diner arrives with two players, and they are LSW1's new-game pair Qui-Gon Jinn and Obi-Wan Kenobi (LSW1
0x23a298: types 3 and 4) in the players' slots and the HUD's party (GAME_slot_char 0x3839f8).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_gamesel_155.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
TITLE, DINER = 194, 59
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-44s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    __import__('killmine').killmine(); C.port_free(lt.fast.DEFAULT_PORT)
    f = lt.Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini'))
    t0 = time.wall.time(); last = None
    while time.wall.time() - t0 < 40:
        st = f.call('cpu.status')
        if last is not None and st['ticks'] != last and st.get('pc') != 0x8000000: break
        last = st['ticks']; time.wall.sleep(0.1)
    f._last_tick = None; time.bind(f); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(lt.fast.SYMBOLS) if len(l.split()) == 2}
    f.wait_frames(1000, timeout=90); f.press('cross'); f.wait_frames(240)
    f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(60)
    for k in range(60):                                     # New Game's own screens, until the game select is open
        if U(S['lsw1_gs_state']) == 1: break
        f.press('cross'); f.wait_frames(45)
    check('game select open', U(S['lsw1_gs_state']) == 1)
    if U(S['lsw1_gs_sel']) != 0: f.press('left'); f.wait_frames(30)
    f.wait_frames(30); f.press('cross', wait=False)
    seen = []; t0 = time.time()
    while time.time() - t0 < 120:
        a, n = struct.unpack('<2i', f.read(0x25c41c, 8))           # current area, next (0x25c420)
        for x in (a, n):
            if x >= 0 and x not in seen: seen.append(x)
        if a == DINER and n == -1 and f.player() > 0x08800000: break
        f.wait_frames(3)
    print('areas entered or asked for:', seen, flush=True)
    check('only the title and the Diner', set(seen) <= {TITLE, DINER} and DINER in seen, seen=seen)
    f.wait_frames(120)
    ents = U(U(0x25bec8) + 0x20)
    name = lambda cid: C.cstr(f, U(ents + cid * 0x48 + 0xc), 24) if cid >= 0 else None
    pl = [U(0x2498dc + 4 * k) for k in range(2)]
    ids = [struct.unpack('<h', f.read(p + 0xf22, 2))[0] if 0x08800000 < p < 0x0c000000 else -1 for p in pl]
    slots = list(struct.unpack('<2h', f.read(0x3839f8, 4)))
    names = [name(i) for i in ids]
    check('two players in the Diner', all(i >= 0 for i in ids), ids=ids)
    check('Qui-Gon Jinn and Obi-Wan Kenobi', names[0] and 'quigon' in names[0].lower() and names[1] and 'obiwan' in names[1].lower(), names=names)
    check('HUD party = the players', slots == ids, slots=slots)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

"""Issue #177: Dexter's Diner loaded from the title gets the hub's P1 / P2 icon fly-in, as the Cantina does. PASS/FAIL
from a CPU breakpoint, no screenshot.

After the area load (jal 0x127ae8 at 0x12e5f4) the level start runs a block for the Cantina only (0x12e5fc: current
area 0xb0): the hub pair's portraits (0xf71e0), then, coming from the title (area left 0xc2) and a few other places, the
fly-in: 0x214f0(matrix), 0x1e6f5c("icons" 0x230d10, 0; 0.3), gp-0x58a4 = 1. lsw1_flow.c lsw1_diner_icons_post runs the
same for the Diner. The drawer takes its two portraits from GAME_hub_chars (0x13eb5c at 0x1e712c / 0x1e7160, a1 0x1c7
/ 0x1c5); in the Diner lsw1_diner_icon1_pre / 2_pre give it the players' characters. Each run: New Game -> the game
select -> a game, with a breakpoint on 0x1e6f5c, then on 0x13eb5c for the drawer's two calls (by their return
addresses); PASS:
  - LSW II: the Cantina's own fly-in (0x1e6f5c with "icons") before the Cantina is up (the reference), drawing the
    characters the Cantina's players then are;
  - then, from the Cantina, the pause menu's "Dexter's Diner" entry: the Diner's fly-in, with its players;
  - LSW1: the same for the Diner (Qui-Gon Jinn and Obi-Wan Kenobi, the players), and the Diner has two players.
  tools/venv-mac/bin/python work/lsw1_levels/build/test/check_diner_icons_177.py
"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
B = 0x08804000                                          # PSP code/data base (G(x) = x + B)
ANIM, ICONS, PORTRAIT = 0x1e6f5c, 0x230d10, 0x13eb5c
CUR, DINER, CANTINA = 0x25c41c, 59, 176
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-44s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def launch():
    __import__('killmine').killmine(); C.port_free(lt.fast.DEFAULT_PORT)
    f = lt.Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini'))
    t0 = time.wall.time(); last = None
    while time.wall.time() - t0 < 40:
        st = f.call('cpu.status')
        if last is not None and st['ticks'] != last and st.get('pc') != 0x8000000: break
        last = st['ticks']; time.wall.sleep(0.1)
    f._last_tick = None; time.bind(f)
    return f


def run(sel):
    f = launch(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(lt.fast.SYMBOLS) if len(l.split()) == 2}
    gs = lambda: U(S['lsw1_gs_state'])
    tag, hub = ('LSW II', CANTINA) if sel else ('LSW1', DINER)
    f.wait_frames(1000, timeout=90); f.press('cross'); f.wait_frames(240)
    if gs() != 1:                                       # without a save the first press already opens the game select
        f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(60)  # New Game
    for k in range(60):                                 # its screens, until the game select is open
        if gs() == 1: break
        f.press('cross')
        for j in range(9):                              # look often: the next cross would confirm the select
            f.wait_frames(5)
            if gs() == 1: break
    if U(S['lsw1_gs_sel']) != sel: f.press('right' if sel else 'left'); f.wait_frames(30)
    f.wait_frames(30)
    fly(f, U, S, tag, hub, lambda: f.press('cross', wait=False))   # confirm the game; a new game has no autosave notice
    if sel:                                             # #177: the Cantina's pause entry "Dexter's Diner" shows it too
        f.press('start'); f.wait_frames(50)
        idx = U(S['lsw1_pd_index'])
        for k in range(idx): f.press('down'); f.wait_frames(15)
        fly(f, U, S, 'Cantina -> Diner (pause entry)', DINER, lambda: f.press('cross', wait=False))


def fly(f, U, S, tag, hub, go):
    ws = f.ws; ws.settimeout(90)

    stops = []                                          # stops that came in while waiting for another reply: not lost

    def tx(ev, **p): ws.send(json.dumps(dict(p, event=ev, ticket=ev)))

    def rx(ev):
        if ev == 'cpu.stepping' and stops: return stops.pop(0)
        while True:
            m = json.loads(ws.recv())
            if m.get('event') == ev: return m
            if m.get('event') == 'cpu.stepping': stops.append(m)

    def regs():
        tx('cpu.getAllRegs'); c = rx('cpu.getAllRegs')['categories'][0]
        return dict(zip(c['registerNames'], c['uintValues']))
    tx('cpu.breakpoint.add', address=B + ANIM, enabled=True); rx('cpu.breakpoint.add')
    go()
    a0, area = None, None
    try:
        rx('cpu.stepping'); a0 = regs()['a0'] - B
        area = struct.unpack('<i', f.read(CUR, 4))[0]
    except Exception as e:                              # no call while the hub loads (the socket times out)
        print('no fly-in call:', e, flush=True)
    tx('cpu.breakpoint.remove', address=B + ANIM); rx('cpu.breakpoint.remove')
    drawn = {}                                          # the drawer's two portrait calls (return 0x1e7134 / 0x1e7168): character ids
    if a0 == ICONS:
        # The emulator mostly steps over a breakpoint hit again right after a stop at the same address, and the second call
        # comes right after the first: so stop at the first call, then where it returns to, then at the second.
        def stop(at):
            tx('cpu.breakpoint.add', address=B + at, enabled=True); rx('cpu.breakpoint.add')
            tx('cpu.resume'); rx('cpu.stepping'); R = regs()
            tx('cpu.breakpoint.remove', address=B + at); rx('cpu.breakpoint.remove')
            return R
        for k in range(20):
            R = stop(PORTRAIT)
            if R['ra'] - B not in (0x1e7134, 0x1e7168): continue
            drawn[R['ra'] - B] = struct.unpack('<i', struct.pack('<I', R['a0']))[0]
            if len(drawn) == 2: break
            if R['ra'] - B == 0x1e7134: stop(0x1e7134)
    tx('cpu.resume')
    f._last_tick = None
    check(tag + ': the fly-in starts as the hub loads', a0 == ICONS and area == hub,
          a0=hex(a0) if a0 is not None else None, area=area)
    if a0 is None: return
    t0 = time.time()
    while time.time() - t0 < 120:
        if struct.unpack('<i', f.read(CUR, 4))[0] == hub and U(0x25c420) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(120)
    pl = [U(0x2498dc + 4 * k) for k in range(2)]                    # the players; +0xf22 s16 character id
    ids = [struct.unpack('<h', f.read(p + 0xf22, 2))[0] if 0x08800000 < p < 0x0c000000 else -1 for p in pl]
    check(tag + ': ... then the hub with two players', struct.unpack('<i', f.read(CUR, 4))[0] == hub and all(i >= 0 for i in ids),
          ids=ids)
    got = [drawn.get(0x1e7134), drawn.get(0x1e7168)]
    check(tag + ': the fly-in drew those two', got == ids, drawn=got, ids=ids)

try:
    for sel in (1, 0): run(sel)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) and res else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

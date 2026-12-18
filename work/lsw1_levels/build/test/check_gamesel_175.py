"""Issue #175: Back (circle) on the title's game select returns to the title menu, not a black screen. PASS/FAIL from
memory, no screenshot.

The game select opens when menu 2's stock update commits New Game or Load Game (next level 0xb0), and takes that commit
back. Load's commit also sets menu 2's brightness to 0 (GAMEGS_menu_bright 0x25df94, gp-0x48d4, at 0x10efd4): the
title logo (0x118fa8) and the list's rows (0x10c1a4) are drawn times it, and only menu 2's opening fades it in again.
Both commits set gp-0x675c (GAMEGS_hub_entry 0x25c10c) to 2 for the next level's start, and New Game's commit sets
its start flag gp-0x65e8 (GAMEGS_newgame_flag 0x25c280) to 1. Back puts them all back.
shop_save.py runs first and leaves a save on the test memory stick, so Load Game is the list's default entry. PASS:
  - Load Game -> game select -> Back: game select closed, menu 2 (record 28) on top, brightness 1, gp-0x675c 0, still on
    the title; then Load Game again opens the game select again;
  - New Game -> game select -> Back: the same, and the start flag 0; then New Game again (from the New Game row, which
    Back keeps; the select is New Game's: gp-0x65dc 1) and LSW1: Dexter's Diner (59) with two players.
  tools/venv-mac/bin/python work/lsw1_levels/build/test/check_gamesel_175.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
DEPTH, STACK = 0x25b988, 0x34aac0                       # menu depth, menu stack (0xe4 a level, +0x14 s16 record)
BRIGHT, ENTRY, NGFLAG, NGB, CUR, NEXT = 0x25df94, 0x25c10c, 0x25c280, 0x25c28c, 0x25c41c, 0x25c420
TITLE, DINER, MENU2 = 194, 59, 28
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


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


def run(new):
    f = launch(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(lt.fast.SYMBOLS) if len(l.split()) == 2}
    tag = 'New Game' if new else 'Load Game'
    gs = lambda: U(S['lsw1_gs_state'])

    def to_select(up):                                  # from the title list: the entry, then its own screens
        if up: f.press('up'); f.wait_frames(15)         # New Game is the row above Load Game (the default with a save)
        f.press('cross'); f.wait_frames(60)
        for k in range(60):
            if gs() == 1: return True
            f.press('cross')
            for j in range(9):                          # look often: the next cross would confirm the select
                f.wait_frames(5)
                if gs() == 1: return True
        return gs() == 1

    f.wait_frames(1000, timeout=90); f.press('cross'); f.wait_frames(240)
    check(tag + ': game select open', to_select(new))
    f.wait_frames(40); f.press('circle'); f.wait_frames(90)
    d = U(DEPTH); top = struct.unpack('<h', f.read(STACK + d * 0xe4 + 0x14, 2))[0]
    bright = struct.unpack('<f', f.read(BRIGHT, 4))[0]
    area, nxt = struct.unpack('<2i', f.read(CUR, 8))
    check(tag + ': Back -> the title menu', gs() == 0 and top == MENU2 and area == TITLE and nxt == -1,
          gs_state=gs(), top_menu=top, area=area, next=nxt)
    check(tag + ': ... drawn (brightness 1)', abs(bright - 1.0) < 1e-3, bright=round(bright, 3))
    check(tag + ': ... hub entry put back (0)', U(ENTRY) == 0, hub_entry=U(ENTRY))
    check(tag + ': ... new-game start flag 0', U(NGFLAG) == 0, flag=U(NGFLAG))
    if not new:
        check(tag + ': Load Game again opens the select', to_select(False))
        return
    check(tag + ': New Game again opens the select (from New Game)', to_select(False) and U(NGB) == 1, newgame_b=U(NGB))
    if U(S['lsw1_gs_sel']) != 0: f.press('left'); f.wait_frames(30)
    f.wait_frames(30); f.press('cross', wait=False)
    t0 = time.time()
    while time.time() - t0 < 120:
        if gs() == 3: f.press('cross'); f.wait_frames(30)   # #88's autosave notice, when the save flow asks for it
        if struct.unpack('<i', f.read(CUR, 4))[0] == DINER and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(120)
    pl = [U(0x2498dc + 4 * k) for k in range(2)]
    ids = [struct.unpack('<h', f.read(p + 0xf22, 2))[0] if 0x08800000 < p < 0x0c000000 else -1 for p in pl]
    check(tag + ': ... LSW1 -> the Diner with two players', struct.unpack('<i', f.read(CUR, 4))[0] == DINER and all(i >= 0 for i in ids),
          area=struct.unpack('<i', f.read(CUR, 4))[0], ids=ids)


try:
    import subprocess
    out = subprocess.run([sys.executable, '-u', os.path.join(HERE, 'shop_save.py')], capture_output=True, text=True, timeout=900).stdout
    check('a save on the memory stick (shop_save.py)', 'saved True' in out, line=[l for l in out.splitlines() if l.startswith('saved')][:1])
    for new in (False, True): run(new)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

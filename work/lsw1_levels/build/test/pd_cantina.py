"""Issues #37, #162: the pause menu of Dexter's Diner.

"Mos Eisley Cantina" (LSW2 text 55, directly below Wireless Lobby) loads the Cantina at once, no confirm, as "Dexter's Diner"
does in the Cantina. Quit, the last entry, opens the confirm "Quit Game?" (menu 9, as the Cantina's Quit): No goes back
to the pause, Yes to the title (lsw1_pausediner.c).
Steps: new game, Diner by the pause entry; (1) pause, the Cantina entry, nothing else pressed -> Cantina (176), free roam off;
(2) back into the Diner; pause, Quit: the confirm's text (read from the draw's stack buffer), No -> still the Diner; Quit, Yes ->
title (194), free roam off; (3) from there a new game with LSW1 reaches the Diner with two players (#155 after a quit);
its Quit, Yes -> the title; (4) a new game with LSW II reaches the Cantina, and its Quit asks the same text.
usage: python pd_cantina.py      env SHOTDIR: capture the Diner's Quit confirm to look at"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
CANTINA, DINER, TITLE = 176, 59, 194
TEXT = 0x36ef68                                    # text id -> string pointer
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-34s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def settled(want):
    f.wait_until(lambda: lt.area(f) in (want, TITLE) and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff
                 and (lt.area(f) == TITLE or f.player() > 0x08800000), timeout=180, desc='area %d' % want)
    f.wait_frames(200)
    return lt.area(f)


def pause():
    f.press('start'); f.wait_frames(50)
    return f.read_u32(S['lsw1_pd_index']), f.read_u32(S['lsw1_pd_cantina'])


def choose(idx):                                    # from the top entry (Resume) down to idx, then Cross
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(40)


def yes():                                          # the confirm: Yes is the upper entry
    f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(30)


def to_diner():
    idx, cant = pause()
    check('Cantina pause: Dexter\'s Diner entry', idx < 100 and cant == 0, index=idx, cantina=cant)
    choose(idx)
    return settled(DINER)


def confirm_text():                                 # 0x10d064 copies the question into a buffer on its stack
    st = [t['initialStack'] for t in f.call('hle.thread.list')['threads'] if t['name'] == 'user_main'][0]
    found = set()
    for _ in range(12):
        m = f.read(st, 0x10000)
        found |= {t for t in ('Quit Game?', 'Exit to Mos Eisley Cantina?') if t.encode() + b'\0' in m}
        f.wait_frames(3)
    return sorted(found)


def quit_confirm(where):
    idx, _ = pause(); d = f.menu_depth()
    choose(idx + 1); txt = confirm_text()
    check(where + ' Quit: asks "Quit Game?"', f.menu_depth() == d + 1 and txt == ['Quit Game?'], depth=(d, f.menu_depth()), text=txt)
    return d


def new_game(sel, hub):                              # from the title (after a quit): New Game, the game select -> sel
    gs, gsel = S['lsw1_gs_state'], S['lsw1_gs_sel']
    f.wait_frames(600); f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(60)   # New Game
    for k in range(60):                              # its screens, until the game select is open
        if f.read_u32(gs) == 1: break
        f.press('cross')
        for j in range(9):                           # look often: the next cross would confirm the select
            f.wait_frames(5)
            if f.read_u32(gs) == 1: break
    if f.read_u32(gsel) != sel: f.press('right' if sel else 'left'); f.wait_frames(30)
    f.wait_frames(30); f.press('cross', wait=False)
    f.wait_until(lambda: (f.read_u32(gs) == 3 and (f.press('cross'), f.wait_frames(30)), lt.area(f) == hub and f.player() > 0x08800000)[1],
                 timeout=180, desc='hub %d' % hub)    # gs 3: #88's autosave notice, when the save flow asks for it
    f.wait_frames(120)


f = C.start()
try:
    a = to_diner(); check('into the Diner', a == DINER, area=a)
    idx, cant = pause()
    txt = C.cstr(f, f.read_u32(TEXT + 4 * 55), 40)
    check('Diner pause: Cantina entry', idx < 100 and cant == 1 and txt == 'Mos Eisley Cantina', index=idx, text=txt)
    choose(idx); a = settled(CANTINA)                # no other press: no confirm
    check('entry -> Cantina at once', a == CANTINA, area=a)
    check('free roam off in the Cantina', f.read_u32(S['fr_active']) == 0, fr_active=f.read_u32(S['fr_active']))
    a = to_diner(); check('into the Diner again', a == DINER, area=a)
    d = quit_confirm('Diner')
    if os.environ.get('SHOTDIR'): __import__('wincap').grab(os.path.join(os.environ['SHOTDIR'], 'diner_quit.png'), 0.6)
    f.press('down'); f.wait_frames(15); f.press('cross'); f.wait_frames(40)
    check('No -> back in the pause', f.menu_depth() == d and lt.area(f) == DINER and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff, depth=f.menu_depth(), area=lt.area(f))
    f.press('cross'); f.wait_frames(40); yes()       # Quit is still the selected entry
    a = settled(TITLE); check('Yes -> the title', a == TITLE, area=a)
    check('free roam off at the title', f.read_u32(S['fr_active']) == 0, fr_active=f.read_u32(S['fr_active']))
    new_game(0, DINER)
    pl = [f.read_u32(0x2498dc + 4 * k) for k in range(2)]           # the players; +0xf22 s16 character id
    ids = [struct.unpack('<h', f.read(p + 0xf22, 2))[0] if 0x08800000 < p < 0x0c000000 else -1 for p in pl]
    check('title -> LSW1 -> the Diner, two players', lt.area(f) == DINER and all(i >= 0 for i in ids), area=lt.area(f), ids=ids)
    quit_confirm('Diner after the title'); yes()
    a = settled(TITLE); check('Yes -> the title again', a == TITLE, area=a)
    new_game(1, CANTINA)
    check('a new game from there (LSW II)', lt.area(f) == CANTINA and f.player() > 0x08800000, area=lt.area(f))
    quit_confirm('Cantina')
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

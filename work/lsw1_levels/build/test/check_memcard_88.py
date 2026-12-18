"""Issue #88: the autosave icon is LSW1's Yoda head in the Diner and LSW1's areas, LSW2's Vader helmet elsewhere, and the
save flow's "Autosave will now use the Memory Stick" notice opens after the game select, with the chosen game's icon.
PASS/FAIL from memory, no screenshot.

src/lsw1_memcard.c loads LSW1's converted stuff/ps2_bits (stuff\\lsw1\\ps2_bits_l1.psc) beside LSW2's at boot
(lsw1_mc_l1 / lsw1_mc_l2), sets the scene word 0x25c078 by the area's game and looks the area's HUD slot "mem_card" (area
+0x1148 -> +0x60, u32[3]: scene, node, instance; 0x110b5c fills it at area load) up again from it. The notice and the
saving icon draw that slot. The title's save flows open the notice (menu 0x3f2): Load Game (0x3f4 -> 0x3f2: the save's slot becomes the
autosave slot), and New Game when the stock flow asks for it; when New Game clears the slot (0xc33a8) it comes with the
first save in the game instead. So shop_save.py
runs first and leaves a save on the test memory stick (leaving Dexter's shop saves), then two runs load it, LSW1 then
LSW II on the title's game select. PASS:
  - both scenes loaded, different;
  - when the game select opens, the save flow's notice is held back (lsw1_mc_notice), not open;
  - after the choice it opens (lsw1_gs_state 3, menu 0x3f2 on top of the stack) and the title's "mem_card" slot is the
    chosen game's (slot +0 = its scene, instance found), the scene word too;
  - closing it loads the game's hub (59 / 176) and there the slot and the scene word are that game's;
  - a third run: Back on the game select drops the held notice (lsw1_mc_notice 0).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_memcard_88.py      env SHOTDIR: capture each notice to look at
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
SCENE, DEPTH, STACK = 0x25c078, 0x25b988, 0x34aac0      # scene word, menu depth, menu stack (0xe4 a level, +0x14 s16 record)
NOTICE_IX = (0x2431d0 - 0x2430b8) // 0x1c                # menu 0x3f2's record in the menu table 0x2430b8 (0x1c each): 10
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


def run(lsw1):
    f = launch(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(lt.fast.SYMBOLS) if len(l.split()) == 2}
    tag = 'LSW1' if lsw1 else 'LSW II'
    top = lambda: struct.unpack('<h', f.read(STACK + U(DEPTH) * 0xe4 + 0x14, 2))[0]
    def slot():                                                     # the current area's "mem_card" slot: scene, instance
        a = U(lt.CUR_AREA); h = U(a + 0x1148) if a else 0
        return (U(h + 0x60), U(h + 0x68)) if h else (0, 0)
    f.wait_frames(1000, timeout=90); f.press('cross'); f.wait_frames(240)
    f.press('cross'); f.wait_frames(60)                             # Load Game (the default entry with a save), slot 1
    for k in range(60):
        if U(S['lsw1_gs_state']) == 1: break
        f.press('cross'); f.wait_frames(45)
    l1, l2 = U(S['lsw1_mc_l1']), U(S['lsw1_mc_l2']); game = l1 if lsw1 else l2
    check(tag + ': both scenes loaded, different', l1 and l2 and l1 != l2, l1=hex(l1), l2=hex(l2))
    check(tag + ': game select open, notice held back', U(S['lsw1_gs_state']) == 1 and U(S['lsw1_mc_notice']) == 1 and top() != NOTICE_IX,
          held=U(S['lsw1_mc_notice']), top_menu=top())
    if U(S['lsw1_gs_sel']) != (0 if lsw1 else 1): f.press('left' if lsw1 else 'right'); f.wait_frames(30)
    f.wait_frames(30); f.press('cross'); f.wait_frames(40)
    st, tp, sc, sl = U(S['lsw1_gs_state']), top(), U(SCENE), slot()
    if os.environ.get('SHOTDIR'):                                   # to look at only (env SHOTDIR): the notice, window capture
        import wincap; f.wait_frames(30); wincap.grab(os.path.join(os.environ['SHOTDIR'], 'notice_%s.png' % ('lsw1' if lsw1 else 'lsw2')), 0.6)
    check(tag + ': notice open after the choice', st == 3 and tp == NOTICE_IX and lt.area(f) == 194, gs_state=st, top_menu=tp)
    check(tag + ': ... with the chosen game\'s icon', sc == game and sl[0] == game and sl[1] != 0, scene=hex(sc), slot=[hex(x) for x in sl])
    f.press('cross'); t0 = time.time(); hub = 59 if lsw1 else 176
    while time.time() - t0 < 120 and not (lt.area(f) == hub and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): f.wait_frames(10)
    f.wait_frames(120)
    sc, sl = U(SCENE), slot()
    check(tag + ': closing it loads the hub', lt.area(f) == hub, area=lt.area(f))
    check(tag + ': hub icon is the game\'s', sc == game and sl[0] == game and sl[1] != 0, scene=hex(sc), slot=[hex(x) for x in sl])


def run_back():
    """Load Game, then Back on the game select: the notice it owed is dropped (Back then New Game showed it, #169 review)."""
    f = launch(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(lt.fast.SYMBOLS) if len(l.split()) == 2}
    f.wait_frames(1000, timeout=90); f.press('cross'); f.wait_frames(240)
    f.press('cross'); f.wait_frames(60)
    for k in range(60):
        if U(S['lsw1_gs_state']) == 1: break
        f.press('cross'); f.wait_frames(45)
    held = U(S['lsw1_mc_notice'])
    f.wait_frames(30); f.press('circle'); f.wait_frames(40)
    check('Back: the held notice is dropped', held == 1 and U(S['lsw1_gs_state']) == 0 and U(S['lsw1_mc_notice']) == 0,
          held_before=held, gs_state=U(S['lsw1_gs_state']), held_after=U(S['lsw1_mc_notice']))


try:
    import subprocess
    out = subprocess.run([sys.executable, '-u', os.path.join(HERE, 'shop_save.py')], capture_output=True, text=True, timeout=900).stdout
    check('a save on the memory stick (shop_save.py)', 'saved True' in out, line=[l for l in out.splitlines() if l.startswith('saved')][:1])
    for lsw1 in (True, False): run(lsw1)
    run_back()
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

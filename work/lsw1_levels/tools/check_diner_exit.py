r"""Rigid check: the Diner's pause menu entry "Mos Eisley Cantina" (text 55) returns the player to the Cantina.

All checks read game state through the PPSSPP debugger (no screenshots):
  area id (lt.area), menu depth (fast A_MENU), menu cursor = u32 at menu struct +0x34 (0x08b4eba4, found by diffing the
  struct across Down presses), free-roam flag fr_active (blob symbol), player pointer.
Also: real studs are collected in free-roam Mos Eisley A on the way (teleport onto entries of the area stud list, area+0x10d8/+0x1100,
stride 0x34; gain = player 1 counter delta). PASS needs SAVE+0x3cc (persistent total) = before + gain after the exit. Steps: walkway route to the Diner (precondition: area 59 and fr_active 1, else exit 2) -> START -> cursor to 3 (checked)
-> Cross (depth 2 = "Exit to Mos Eisley Cantina?") -> for each dialog index (cursor checked) Cross until a level change
starts -> wait for area 176. PASS = area 176, fr_active 0, player present.
usage: tools\venv\Scripts\python.exe work\lsw1_levels\tools\check_diner_exit.py
"""
import os, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test'))
import lt
from fast import Fast

MENU = 0x08b4eba4 - 0x08804000
def sym(name):
    for ln in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
        p = ln.split()
        if len(p) >= 2 and p[1] == name: return int(p[0], 16)
    raise SystemExit('no symbol ' + name)
FR = sym('fr_active')

os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1'); time.sleep(2)
f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini')); lt.attach = lambda: f
import struct
BANK = 0x0036e880 + 0x3cc                      # SAVE+0x3cc persistent stud total
def studs():
    p = f.read_u32(0x002498dc)
    if not (0x08800000 <= p < 0x0c000000): return None
    c = f.read_u32(p + 0x744)
    return f.read_u32(c) if 0x08800000 <= c < 0x0c000000 else None
pick = {}
_wait_area = lt.wait_area
def wait_area_collect(f_, want, timeout, presses_max=3):
    ok = _wait_area(f_, want, timeout, presses_max)
    if ok and want == lt.MOS_A and not pick:        # real pickups in free-roam Mos Eisley A (area stud list, stride 0x34)
        area = f.read_u32(0x0025c4a0); L = f.read_u32(area + 0x10d8); N = f.read_u32(area + 0x1100)
        pick['bank0'] = f.read_u32(BANK); c0 = studs()
        for k in range(min(N, 30)):
            x, y, z = struct.unpack_from('<3f', f.read(L + k * 0x34, 12), 0)
            f.teleport(x, y + 0.02, z, hold=0.6); f.wait_frames(40)
            if studs() - c0 >= 500: break
        pick['gain'] = studs() - c0
        lt.note('Mos Eisley A pickups', pick['gain'] > 0, bank_before=pick['bank0'], counter_before=c0, gain=pick['gain'], list_count=N)
    return ok
lt.wait_area = wait_area_collect
lt.stage_newgame()
for attempt in range(2):
    lt.stage_todiner(); f.wait_frames(120)
    if lt.area(f) == lt.DINER and f.read_u32(FR) == 1: break
    f.write_u32(lt.NEXT_LEVEL, lt.HUB); lt.wait_area(f, lt.HUB, 120, presses_max=0)
if not (lt.area(f) == lt.DINER and f.read_u32(FR) == 1):
    print('RESULT: PRECONDITION FAILED (area %d, fr %d)' % (lt.area(f), f.read_u32(FR))); sys.exit(2)
cur = lambda: f.read_u32(MENU + 0x34)
def to_index(i, tries=8, get=None):
    get = get or cur
    for _ in range(tries):
        c = get()
        if c == i: return True
        f.press('down' if c < i else 'up'); f.wait_frames(15)
    return get() == i

def state(tag):
    lt.note(tag, True, area=lt.area(f), menu=f.menu_depth(), cursor=cur(), fr=f.read_u32(FR),
            next=f.read_u32(lt.NEXT_LEVEL), player=hex(f.player()), studs=studs(),
            total=[f.read_u32(0x00383880 + 4 * k) for k in range(2)], carry=[f.read_u32(0x003707d0 + 4 * k) for k in range(2)])

if pick.get('gain', 0) <= 0:
    print('RESULT: PRECONDITION FAILED (no stud collected in Mos Eisley A)'); sys.exit(2)
bank0, gain = pick['bank0'], pick['gain']
f.press('start'); f.wait_frames(40); state('pause open')
assert f.menu_depth() == 1, 'pause menu did not open'
assert to_index(3), 'cursor did not reach entry 3'
f.press('cross'); f.wait_frames(40); state('entry 3 chosen')
assert f.menu_depth() == 2, 'no confirmation dialog'
# The dialog's cursor is not reliably readable (0x25de24 changed meaning between runs), so each choice is tried and
# the RESULT is measured: Yes starts a level change (NEXT_LEVEL set / area changes), No returns to the pause menu.
for d in ('up', 'down', 'up', 'down'):
    if f.menu_depth() == 1:
        if not to_index(3): break
        f.press('cross'); f.wait_frames(40)                       # reopen the dialog from entry 3
    if f.menu_depth() != 2: continue
    f.press(d); f.wait_frames(15); f.press('cross'); f.wait_frames(60); state('dialog %s+cross' % d)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff or lt.area(f) != lt.DINER: break
for k in range(12):
    f.wait_frames(20); state('transition %d' % k)
    if lt.area(f) == lt.HUB and f.player() > 0x08800000: break
ok = lt.wait_area(f, lt.HUB, 150, presses_max=0)
state('end')
f.wait_frames(120); bank1 = f.read_u32(BANK)
lt.note('studs banked', bank1 == bank0 + gain, bank_before=bank0, gain=gain, bank_after=bank1)
res = ok and f.read_u32(FR) == 0 and f.player() > 0x08800000 and bank1 == bank0 + gain
os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
print('RESULT:', 'PASS' if res else 'FAIL'); sys.exit(0 if res else 1)

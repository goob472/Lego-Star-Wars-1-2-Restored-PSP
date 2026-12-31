"""Issue #217: Dexter's shop saves on leaving only after a change, like the Cantina's.

LSW2's shop compares the save (0x36e880) with the copy taken on opening and asks to save when they differ. Free roam
makes the Diner an area of Mos Eisley, so Episode IV's play time (SAVE+0x320) ran there and always made a difference
(fr_mode.c fr_episode_time_hook).
  1. the clock: stands in the Diner and in free-roam Mos Eisley, still runs in LSW2's own Mos Eisley;
  2. Diner: left unchanged, twice, and after opening every page: no save; after a hint, an extra or a character is
     bought or a code is entered: save; left unchanged after that: no save;
  3. Cantina: left unchanged: no save."""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shop_pages.py'), encoding='utf-8').read()
exec(src[:src.index("try:\n    enter_diner()")])
SAVE, OPEN, EP4 = 0x36e880, 0x25ce80, 0x36e880 + 0x320
def clock():
    a = f.read_f32(EP4); f.wait_frames(90); return round(f.read_f32(EP4) - a, 2)
def to_area(n):
    f.write_u32(lt.NEXT_LEVEL, n); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == n and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(3); return lt.area(f) == n
def go_shop(spots):
    for x, y, z in spots:
        f.teleport(x, y, z, hold=0.4); f.wait_frames(90)
        if f.read_u32(OPEN): f.wait_frames(60); return
    raise SystemExit('the shop did not open')
SD = os.path.join(clean_save._savedata(), clean_save.N)
stamp = lambda: max([os.stat(os.path.join(SD, n)).st_mtime_ns for n in os.listdir(SD)] or [0]) if os.path.isdir(SD) else 0
def leave(away):
    """close the shop -> did it save: the first time through the save menu (answered here), then silently by itself"""
    t = stamp()
    for _ in range(6):
        press('circle', 20)
        if not f.read_u32(OPEN): break
    else: raise SystemExit('the shop did not close')
    asked = False
    for k in range(60):
        f.wait_frames(10)
        if f.menu_depth(): asked = True; press('circle' if stamp() != t else 'cross', 25)      # save; back from "Save completed"
        elif k > 25: break
    if f.menu_depth(): raise SystemExit('the save menu did not close')
    if asked and stamp() == t: raise SystemExit('the save menu opened but nothing was saved')
    f.teleport(*away, hold=0.4); f.wait_frames(90); return stamp() != t
DINER = [(-7.8, .05, .6), (-7.2, .05, .6), (-8.4, .05, .6), (-7.8, .05, .2), (-7.8, .05, 1.1)]; OUT = (-9.6, .05, -.8)
def visit(name, want, act=None):
    go_shop(DINER); s0 = (studs(), save())
    if act: act()
    changed = (studs(), save()) != s0; saved = leave(OUT); print(name, 'changed', changed, 'saved', saved, flush=True); R[name] = saved == want and changed == want
# each visit starts on hints; characters, extras and codes follow to the right. Within a visit the main menu keeps its place
def look():
    for _ in range(4): press('cross', 40); press('right', 25); press('left', 25); press('circle', 40); press('right', 25)
def hint():
    press('cross', 40)
    for _ in range(14):
        if not item(0x3a8540, f.read_u32(0x3ab410 + 12))[2]: break
        press('right', 30)
    press('cross', 30); press('circle', 40)
def character(): press('right', 25); press('cross', 60); press('cross', 60); press('circle', 40)      # the first one: Gonk
def extra(): press('right', 25); press('right', 25); press('cross', 40); press('cross', 30); press('circle', 40)
def enter_code(): [press('right', 25) for _ in range(3)]; press('cross', 40); code('SF321Y'); f.wait_frames(60); press('circle', 40)
try:
    cam, to = (struct.unpack('<3f', f.read(f.read_u32(a), 12)) for a in (0x25df78, 0x25df7c)); dx, dz = to[0] - cam[0], to[2] - cam[2]
    home = [f.read_f32(f.player() + o) for o in (0x90, 0x94, 0x98)]
    go_shop([(cam[0] + dx * k - dz * s, cam[1] - .4, cam[2] + dz * k + dx * s) for k in (0, .25, .5, -.25, -.5, .75, 1., -1.) for s in (0, .4, -.4, .8, -.8)])
    R['cantina unchanged'] = not leave(home); print('cantina', R)
    R['LSW2 Mos Eisley'] = to_area(20) and f.read_u32(S['fr_active']) == 0; R['its clock runs'] = any(clock() > 1 for _ in range(20)); to_area(176)
    enter_diner(); R['diner'] = lt.area(f) == 59; R['diner clock stands'] = clock() == 0
    f.write_u32(0x36ec4c, 3000000)
    visit('unchanged 1', False); visit('unchanged 2', False); visit('opened every page', False, look)
    visit('hint', True, hint); visit('extra', True, extra); visit('character', True, character); visit('code', True, enter_code); visit('unchanged after', False)
    R['spaceport'] = to_area(20) and f.read_u32(S['fr_active']) == 1; R['spaceport clock stands'] = clock() == 0
except BaseException as e: print('EXC', repr(e)[:300]); R['exc'] = False
finally: __import__('killmine').killmine()
print('RESULT', 'PASS' if R and all(R.values()) else 'FAIL', R)

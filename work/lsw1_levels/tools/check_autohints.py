r"""Rigid check: LSW2's automated tutorial hints (text ids 600-611) never become active in an LSW1 level or the Diner
while the fix is on, and do become active with it off (A/B in the same session, so the check proves it can fail).

Reads only game state through the PPSSPP debugger (no screenshots):
  0x0025c6fc  pointer to the active hint record (0 = none), record +0 = s16 text id   (set by 0x140bac)
  lsw1_autohint_off (blob symbol)  1 = fix on (default), 0 = off
Phases per place: fix on 600 frames -> fix off up to 900 frames -> fix on 600 frames (first 60 frames ignored).

usage: tools\venv\Scripts\python.exe work\lsw1_levels\tools\check_autohints.py      exit 0 = PASS
"""
import os, struct, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test'))
import lt
from fast import Fast

HINT_PTR = 0x0025c6fc
AUTO = range(600, 612)


def sym(name):
    for ln in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
        p = ln.split()
        if len(p) >= 2 and p[1] == name: return int(p[0], 16)
    raise SystemExit('symbol %s not in blob_symbols.txt' % name)


def hint_id(f):
    p = f.read_u32(HINT_PTR)
    return struct.unpack('<h', f.read(p, 2))[0] if 0x08800000 <= p < 0x0c000000 else None


def sample(f, frames, skip=0):
    seen = set(); n = 0
    while n < frames:
        f.wait_frames(10); n += 10
        if n > skip: seen.add(hint_id(f))
    return seen


def ab(f, place):
    flag = sym('lsw1_autohint_off')
    f.write_u32(flag, 1); on1 = sample(f, 600, skip=60)
    f.write_u32(flag, 0); off = set(); n = 0
    while n < 900 and not (off & set(AUTO)):
        off |= sample(f, 60); n += 60
    f.write_u32(flag, 1); on2 = sample(f, 600, skip=60)
    ids = lambda s_: sorted(x for x in s_ if x is not None)
    b1 = [i for i in on1 if i in AUTO]; b2 = [i for i in on2 if i in AUTO]; ctrl = [i for i in off if i in AUTO]
    ok = not b1 and not b2 and bool(ctrl)
    lt.note('autohints ' + place, ok, phase1_fix_on=ids(on1), phase2_fix_off=ids(off), phase3_fix_on_again=ids(on2),
            auto_phase1=b1, auto_phase3=b2, control_ok=bool(ctrl))
    return ok


def launch():
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1'); time.sleep(2)
    f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini')); lt.attach = lambda: f
    lt.stage_newgame(); return f


results = []
f = launch()
f.write_u32(lt.NEXT_LEVEL, 199)
results.append(lt.wait_area(f, 199, 150, presses_max=0) and ab(f, 'Negotiations A (199)'))
f = launch()
lt.stage_todiner()
results.append(lt.area(f) == lt.DINER and ab(f, 'Dexter\'s Diner (59)'))
os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
print('RESULT:', 'PASS' if all(results) else 'FAIL', flush=True)
sys.exit(0 if all(results) else 1)

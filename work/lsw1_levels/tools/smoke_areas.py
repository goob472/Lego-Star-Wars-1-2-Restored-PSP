r"""Smoke test: warp into every LSW1 play area of the current test game and check it loads with a player.

One emulator (the project's PPSSPP via lt.py, normal speed, 1080p). Per area: write NEXT_LEVEL, wait up to 120 s for
the area + a player, wait 2 s, screenshot. A hang or crash is logged and the emulator is relaunched (new game) before
the next area. No button presses while in a level (session rule), except START on the title/new-game screens.

usage: tools\venv\Scripts\python.exe work\lsw1_levels\tools\smoke_areas.py [area ids...]   (default: every 'play' area)
output: work\lsw1_levels\build\test\smoke\<area>_<name>.png and smoke.jsonl
"""
import json, os, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test'))
import lt
from fast import Fast

OUT = os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test', 'smoke'); os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(OUT, 'smoke.jsonl')
man = json.load(open(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')))
areas = {a['id']: a for a in man['areas']}
todo = [int(x) for x in sys.argv[1:]] or [a['id'] for a in man['areas'] if a['kind'] == 'play']


def log(**kw):
    kw['t'] = time.strftime('%H:%M:%S'); line = json.dumps(kw); print(line, flush=True); open(LOG, 'a').write(line + '\n')


def start():
    for _ in range(3):
        os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1'); time.sleep(2)
        try:
            f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini'))
            lt.attach = lambda: f
            lt.stage_newgame()
            if lt.area(f) == lt.HUB: return f
        except Exception as e:
            log(event='launch failed', err=str(e)[:200])
    raise SystemExit('could not start the game 3 times')


f = start()
for aid in todo:
    a = areas[aid]; t0 = time.time()
    try:
        f.write_u32(lt.NEXT_LEVEL, aid)
        ok = lt.wait_area(f, aid, 120, presses_max=0)
        if ok: f.wait_frames(120)
        lt.SHOTS = OUT; lt.shot(f, '%d_%s' % (aid, a['name']))
        log(area=aid, name=a['name'], level=a['level'], ok=bool(ok), now=lt.area(f), pos=lt.pos(f), s=round(time.time() - t0))
        if not ok: f = start()
    except Exception as e:
        log(area=aid, name=a['name'], level=a['level'], ok=False, err=str(e)[:200], s=round(time.time() - t0))
        f = start()
os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
print('done', flush=True)

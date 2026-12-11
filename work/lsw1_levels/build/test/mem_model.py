"""Load every playable LSW1 area under a given PPSSPP model ini and record level-pool / heap globals.
usage: python mem_model.py <ini> <out.jsonl> [area ...]"""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
from fast import Fast
lt = C.lt
INI, OUT = sys.argv[1], sys.argv[2]
names = sys.argv[3:] or [a['name'].lower() for a in C.man['areas']
         if not any(k in a['name'] for k in ('Intro', 'Outro', 'Status', 'Arrival', 'Ending'))]
def log(**k):
    k['t'] = time.strftime('%H:%M:%S'); print(json.dumps(k), flush=True)
    open(OUT, 'a').write(json.dumps(k) + '\n')
def start():
    for _ in range(3):
        __import__('killmine').killmine(); time.sleep(2)
        try:
            f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, INI))
            lt.attach = lambda: f; lt.stage_newgame()
            if lt.area(f) == lt.HUB: return f
        except Exception as e: log(event='launch failed', err=str(e)[:200])
    raise SystemExit('no start')
def glob(f):
    return {hex(a): hex(f.read_u32(a)) for a in (0x25c0a4, 0x25c0a8, 0x25c0ac, 0x25c0b0, 0x25c0b4, 0x25de5c, 0x25de60)}
f = start(); log(area='hub', g=glob(f))
for n in names:
    aid = C.AREA[n]['id']
    try:
        f.write_u32(lt.NEXT_LEVEL, aid)
        ok = lt.wait_area(f, aid, 150, presses_max=0); t0 = time.time()
        while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
        loaded = lt.area(f) == aid and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff
        f.wait_frames(300, timeout=60)
        alive = lt.area(f) == aid
        g = glob(f); cur, end = int(g['0x25c0a4'], 16), int(g['0x25c0a8'], 16)
        log(area=n, ok=bool(ok and loaded and alive), pool_free=end - cur, g=g)
    except Exception as e:
        log(area=n, ok=False, err=str(e)[:200]); f = start()
__import__('killmine').killmine()

"""Issue #42: the pause entry's load from the Cantina (hub level 0x1c) into the Diner shows no loading screen and starts
no title theme, as LSW1 never does on the way into its hub (lsw1_flow.c, hooks 0x12e4c8 / 0x12e508, shared with
#21's crawl test).

Logged with breakpoints during the load: the loading loop 0x12e338 taking its loading-screen way (0x12e798) or the
plain one (0x12e5f4), the level being left there (0x25debc, put back to 0x1c), and every music start (0x9dc5c, track
names from the music list 0x25b5ac). Before the fix: the loading-screen way and "Titles_L", cut by the Diner's music.
usage: python diner_transition.py"""
import os, sys, json
import time as rt
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
B = 0x08804000
SITES = {0x9dc5c: 'music', 0x12e798: 'loading screen', 0x12e5f4: 'no loading screen'}
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-34s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def track(i):
    lst = f.read_u32(0x25b5ac)
    return C.cstr(f, f.read_u32(lst + i * 0x14), 40).split('\\')[-1] if lst and 0 <= i < 400 else str(i)


try:
    check('in the Cantina', lt.area(f) == 176, area=lt.area(f))
    for k in range(5):
        f.press('start', 6); f.wait_frames(60)
        if f.menu_depth(): break
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    log = []
    f.pausing = True
    for a in SITES: f.call('cpu.breakpoint.add', address=B + a, enabled=True)
    f.press('cross', 6, wait=False); t0 = rt.time(); f.ws.settimeout(0.5)
    while rt.time() - t0 < 40 and not any(x[0] == 'music' and x[1] == 'DexInside_L' for x in log):
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        what = SITES.get(m['pc'] - B)
        log.append((what, track(g['a0']) if what == 'music' else f.read_u32(0x25debc)))
        f._send('cpu.resume', {})
    for a in SITES: f.call('cpu.breakpoint.remove', address=B + a)
    f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    print('log:', log, flush=True)
    t0 = rt.time()
    while rt.time() - t0 < 60 and not (lt.area(f) == 59 and f.player() > 0x08800000): rt.sleep(.5)
    check('into the Diner', lt.area(f) == 59, area=lt.area(f))
    ways = [x for x in log if x[0] != 'music']
    check('no loading screen on the way in', ways and all(x[0] == 'no loading screen' for x in ways), ways=ways)
    check('level being left put back (0x1c)', ways and all(x[1] == 0x1c for x in ways), ways=ways)
    music = [x[1] for x in log if x[0] == 'music']
    check('no title theme, the Diner music', 'Titles_L' not in music and 'DexInside_L' in music, music=music)
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))

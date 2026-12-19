"""Issue #166: Kashyyyk_C's battle droids arrive in crates again, as in LSW1. PASS/FAIL from CPU breakpoints.

The battle droid commanders' CreateCreatures (ai/commander_left.scp / commander_right.scp: crate_height=3, crate_delay=1)
drop a crate over every droid they call in (LSW1 0x2c2444 -> 0x257e38; LSW2 0x1cd834 -> 0x132ddc). LSW2's crate is
icon list entry 518 (model "crate", area model list +0x2060), which LSW2's things scene does not have, so 0x132ddc
returned at once and the droids appeared where the player could see them. src/lsw1_extras.c (lsw1_crate_pre) gives
that entry LSW1's crate (mk_weapons.py puts it in stuff\\icons\\lsw1_extras.psc).
Two boots into Kashyyyk_C (area 284), lsw1_crate_on = 0 then 1; breakpoints on the crate call 0x132ddc and on the
return of its object spawn (0x132f04, v0 = the crate) for the first droids called in:
  - off: crate calls, no crate made (the bug);
  - on: every crate call makes a crate.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_crate_166.py
"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
B = 0x08804000
G = lambda x: x + B
AREA = 284
CALL, MADE = 0x132ddc, 0x132f04
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-50s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def run(on):
    """boot, crate fix on/off, into Kashyyyk_C: (crate calls, crates made) over the first droids"""
    f = C.start(); U = f.read_u32
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    f.write_u32(G(S['lsw1_crate_on']), on)
    ws = f.ws

    def tx(ev, **p): ws.send(json.dumps(dict(p, event=ev, ticket=ev)))

    def rx(ev):
        while True:
            m = json.loads(ws.recv())
            if m.get('event') == ev: return m

    def regs():
        tx('cpu.getAllRegs'); c = rx('cpu.getAllRegs')['categories'][0]
        return dict(zip(c['registerNames'], c['uintValues']))
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
    ws.settimeout(120)
    for a in (CALL, MADE): tx('cpu.breakpoint.add', address=B + a, enabled=True); rx('cpu.breakpoint.add')
    calls = made = 0
    try:
        while calls < 6:                                # the commanders' first calls (a group of 2-3 each)
            rx('cpu.stepping'); R = regs()
            if R['pc'] - B == CALL: calls += 1
            elif R['pc'] - B == MADE and R['v0']: made += 1
            tx('cpu.resume')
    except Exception as e:
        print('stopped waiting:', e, flush=True)
    ws.settimeout(10)
    try:                                                # the spawn of the last call
        rx('cpu.stepping'); R = regs()
        if R['pc'] - B == MADE and R['v0']: made += 1
    except Exception: pass
    for a in (CALL, MADE): tx('cpu.breakpoint.remove', address=B + a); rx('cpu.breakpoint.remove')
    tx('cpu.resume')
    area = lt.area(f)
    __import__('killmine').killmine()
    return calls, made, area


try:
    calls, made, area = run(0)
    check('fix off: crate calls, no crate (the bug)', area == AREA and calls > 0 and made == 0, calls=calls, made=made, area=area)
    calls, made, area = run(1)
    check('fix on: every crate call makes a crate', area == AREA and calls > 0 and made == calls, calls=calls, made=made, area=area)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

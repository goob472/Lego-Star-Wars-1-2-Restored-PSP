"""Issue #164: Yoda's green lightsabre lit Kashyyyk_A's rope bridges bright green. PASS/FAIL from a CPU breakpoint.

A character's draw (0xe6580) makes its own light set current in the global (0x367d4's set) and leaves it there; with
Yoda's sabre swinging that set holds the sabre's green point light. Engine-lit level objects drawn after it (static
lists, their 0x367d4 call at 0x15078) took that leftover set. src/lsw1_flow.c counts the character's model draws
(wraps 0xe70d0 / 0xe70f0) and gives a static list outside them that still sees the last character's set the scene's
lights instead (lsw1_static_lights_pre). This loads Kashyyyk_A (area 282, Yoda is player 1), swings his sabre and
stops on every static list's 0x367d4 call for a while, twice:
  - with the fix off (lsw1_char_lit = 0): some static list outside a character draw gets a set with the sabre's green;
  - with it on: none does, while inside a character draw some set still holds it (characters keep their lights).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_sabre_light_164.py
"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
B = 0x08804000
G = lambda x: x + B
LIGHTS = 0x58                       # the set's lights, +0x38 .. +0x90 (SL_LO .. SL_HI in lsw1_flow.c)
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-52s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def green(raw):
    """a light colour (+0x68 / +0x74 / +0x80 of the set) with green far over red and blue: the sabre's"""
    for o in (0x30, 0x3c, 0x48):
        r, g, b = struct.unpack_from('<3f', raw, o)
        if g > 0.6 and g > 3 * r and g > 3 * b: return True
    return False


try:
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    AREA = 282; lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(12):                                 # the level's intro: skipped
        if U(G(0x25c49c)) != 1 and k > 1: break
        f.press('start'); f.wait_frames(30)
    for k in range(600):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(240)
    p = U(0x2498dc)
    for k in range(40):                                 # until Yoda answers the stick (the intro is over)
        a0 = struct.unpack('<3f', f.read(p + 0x6c, 12)); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20)
        a1 = struct.unpack('<3f', f.read(p + 0x6c, 12))
        if abs(a1[0] - a0[0]) + abs(a1[2] - a0[2]) > 0.01: break
        if k % 4 == 3: f.press('start'); f.wait_frames(30)
    check('in Kashyyyk_A', lt.area(f) == AREA, area=lt.area(f))
    ws = f.ws

    def tx(ev, **p): ws.send(json.dumps(dict(p, event=ev, ticket=ev)))

    def rx(ev):
        while True:
            m = json.loads(ws.recv())
            if m.get('event') == ev: return m

    def regs():
        tx('cpu.getAllRegs'); c = rx('cpu.getAllRegs')['categories'][0]
        return dict(zip(c['registerNames'], c['uintValues']))

    def run(fix):
        """the sabre swinging; every static list's light call (0x367d4 from 0x15078, return 0x15080) for a while:
        (green sets inside a character draw, green sets outside one, calls outside one)"""
        f.write_u32(G(S['lsw1_char_lit']), fix)
        for k in range(6): f.press('square'); f.wait_frames(6)
        f.press('square', wait=False)
        ws.settimeout(60)
        ins = out_green = out = 0
        tx('cpu.breakpoint.add', address=B + 0x367d4, enabled=True); rx('cpu.breakpoint.add')
        for k in range(1200):
            rx('cpu.stepping'); R = regs()
            g = R['a1']
            if R['ra'] - B == 0x15080 and 0x08800000 < g < 0x0a000000:
                gr = green(f.read(g + 0x38, LIGHTS))
                if U(G(S['char_drawing'])): ins += gr
                else: out += 1; out_green += gr
            tx('cpu.resume')
        tx('cpu.breakpoint.remove', address=B + 0x367d4); rx('cpu.breakpoint.remove')
        tx('cpu.resume'); rx('cpu.resume')            # the stop that came while removing it: drained
        f.crashed = None; f._last_tick = None
        f.wait_frames(60)
        return ins, out_green, out
    ins, og, out = run(0)
    check('fix off: level objects lit by the sabre (the bug)', og > 0, inside=ins, outside_green=og, outside=out)
    ins, og, out = run(1)
    check('fix on: the sabre lights a character (its own set)', ins > 0, inside=ins)
    check('fix on: no level object lit by the sabre', out > 0 and og == 0, outside_green=og, outside=out)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()

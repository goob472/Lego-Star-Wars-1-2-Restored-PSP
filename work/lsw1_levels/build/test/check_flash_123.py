"""Issue #123: Triangle's colour flash stays on the character. PASS/FAIL from the GE's draw lists (gpu.record.dump).

While the name and icon flash, the engine multiplies player 1's lights (0x1d4c5c). The area's own lit parts that the GE
draws after the characters took that set (Factory_D's machines and moving platforms). With the fix they keep the area's
lights (src/lsw1_flow.c, lsw1_relight_hook). Factory_D, area 256, at the machines beside the door to Factory_E.
The area's lit parts have float positions in the GE's vertex type (0x1a2), the characters' 16-bit ones (0x122, 0x322 ...).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_flash_123.py [control]
  control: the fix and #164's (the scene's lights sent again after a character, lsw1_char_lit) are switched off in memory;
           the test must then fail
"""
import os, sys, base64
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C, ge_dump
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA = 256
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-58s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def lights():
    """(light sets of the characters' draws, of the scenery's), as counters"""
    ps = ge_dump.prims(base64.b64decode(f.call('gpu.record.dump')['uri'].split(',', 1)[1]))
    lit = [R for R in ps if R[0x17] & 1 and not R[0x12] & 0x800000 and (R[0x12] >> 5) & 3]
    scenery = lambda R: (R[0x12] >> 7) & 3 == 3
    key = lambda R: (R[0x5c],) + tuple(R[0x90 + 3 * n] for n in range(3) if R[0x18 + n] & 1)
    return (Counter(key(R) for R in lit if not scenery(R)), Counter(key(R) for R in lit if scenery(R)))


try:
    if 'control' in sys.argv: f.write_u32(G(S['lsw1_relight']), 0); f.write_u32(G(S['lsw1_char_lit']), 0)
    f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if AREA in l['areas']))
    for k in range(1200):
        if k % 240 == 0 and lt.area(f) != AREA: f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(4)
    f.teleport(52.3, 1.0, -10.4, hold=0.4); f.wait_frames(90)
    ch0, sc0 = lights()
    flash = set(); seen = Counter(); scn = Counter(); n = 0
    for press in range(4):                             # the flash blinks: a press's few dumps can all miss it
        f.press('triangle')
        for k in range(7):
            f.wait_frames(4); ch, sc = lights(); n += sum(sc.values())
            new = set(ch) - set(ch0) - set(sc0)        # sets the characters have only now: the flash
            flash |= new; seen.update({s: ch[s] for s in new}); scn.update(sc)
        if flash: break
        f.wait_frames(60)
    bad = sum(v for s, v in scn.items() if s in flash)
    check('scenery is lit here', sum(sc0.values()) > 1000, draws=sum(sc0.values()))
    check('no scenery with a character\'s set before Triangle', not set(sc0) & set(ch0), shared=sum(sc0[s] for s in set(sc0) & set(ch0)))
    check('the character flashes', sum(seen.values()) > 0, draws=sum(seen.values()), sets=[hex(s[0]) for s in flash])
    check('no scenery flashes with it', bad == 0, flashing=bad, of=n)
    check('the scenery has the same lights as before', set(scn) == set(sc0), sets=[[hex(x) for x in s] for s in scn])
finally:
    __import__('killmine').killmine()
good = len(res) == 5 and all(res)
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)
